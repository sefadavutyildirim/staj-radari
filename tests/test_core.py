"""Staj Radarı uçtan uca birim ve API testleri."""
from __future__ import annotations

import email
import email.policy
import email.utils
import tempfile
import unittest
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from src import config, cv_engine, db, email_finder, job_finder, mailer


class StajRadariCoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        tmp_path = Path(self.tmp.name)
        config.DATA_DIR = tmp_path / "data"
        config.CV_DIR = config.DATA_DIR / "cv"
        config.UPLOAD_DIR = config.DATA_DIR / "yuklenen"
        config.DRAFTS_DIR = config.DATA_DIR / "taslaklar"
        config.DB_PATH = config.DATA_DIR / "staj_radari.db"
        config.PROFILE_PATH = config.DATA_DIR / "profil.json"
        config.SETTINGS_PATH = config.DATA_DIR / "ayarlar.json"

        config.ensure_dirs()
        db.init_db()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_zero_user_data_defaults(self) -> None:
        profile = config.load_profile()
        self.assertFalse(profile["completed"])
        self.assertEqual(profile["full_name"], "")
        self.assertEqual(profile["email"], "")

    def test_cv_audit_apply_and_turkish_pdf(self) -> None:
        profile = config.save_profile(
            {
                "completed": True,
                "full_name": "Örnek Öğrenci",
                "email": "ogrenci@example.edu.tr",
                "phone": "0555 111 22 33",
                "university": "İstanbul Üniversitesi",
                "department": "Bilgisayar Mühendisliği",
                "grade": "2. Sınıf",
                "target_roles": ["Yazılım Stajyeri", "Backend"],
                "skills": ["Python", "SQL", "Git"],
                "internship_type": "zorunlu",
                "school_insurance": True,
                "term": "Bahar Dönemi",
                "work_days": 20,
                "city": "İstanbul",
                "district_pref": "Avrupa Yakası",
                "projects": [{"name": "Kütüphane Takip", "tech": "Python, SQLite", "desc": "120 kitaplık hızlı arama aracı"}],
            }
        )
        # Kısa, eksik bir CV metni denetle
        audit = cv_engine.analyze_cv(profile, "Örnek Öğrenci Bilgisayar öğrencisiyim Python biliyorum.")
        self.assertTrue(audit["has_cv"])
        sug_ids = [s["id"] for s in audit["suggestions"]]
        self.assertIn("add_sgk_badge", sug_ids)
        self.assertIn("add_contact", sug_ids)

        updated = cv_engine.apply_approved_suggestions(profile, ["add_sgk_badge", "add_internship_window"])
        files = cv_engine.generate_cv_files(updated, opportunity=None)
        pdf_path = Path(files["pdf_path"])
        html_path = Path(files["html_path"])
        self.assertTrue(pdf_path.exists())
        self.assertTrue(html_path.exists())

        # Üretilen PDF'i pypdf ile geri okuyup Türkçe içeriği doğrula
        extracted = cv_engine.extract_text_from_file(pdf_path)
        self.assertIn("SGK", extracted)
        self.assertIn("Bahar", extracted)
        self.assertIn("Python", extracted)

        # Pozisyona özel CV üret
        opp = {
            "id": 7,
            "company_name": "TeknoGirişim AŞ",
            "title": "Backend Stajyeri",
            "description": "Python ve SQL ile mikroservis geliştirme stajı.",
        }
        tailored = cv_engine.generate_cv_files(updated, opportunity=opp)
        tailored_text = cv_engine.extract_text_from_file(Path(tailored["pdf_path"]))
        self.assertIn("TeknoGiri", tailored_text)

    def test_scoring_and_email_priority(self) -> None:
        profile = {
            "department": "Bilgisayar Mühendisliği",
            "target_roles": ["Yazılım Stajyeri"],
            "skills": ["Python", "SQL"],
            "city": "İstanbul",
            "district_pref": "Avrupa Yakası",
            "company_priorities": ["Teknopark"],
        }
        opp = {
            "company_name": "Arı Yazılım",
            "title": "Yazılım Stajyeri (Bahar Dönemi)",
            "location": "İstanbul, Maslak, İTÜ ARI Teknokent",
            "description": "Python ve SQL kullanan öğrenci stajyer arıyoruz.",
            "company_type": "Teknopark",
        }
        score, reasons = job_finder.score_opportunity(opp, profile)
        self.assertGreaterEqual(score, 4.5)
        self.assertTrue(len(reasons) >= 3)

        # HTML içinden e-posta ayıklama ve öncelik sıralaması
        sample_html = """
        <a href="mailto:info@ornekfirma.com.tr">Bilgi</a>
        <p>Staj için staj@ornekfirma.com.tr veya ik@ornekfirma.com.tr adresine yazın.</p>
        <img src="logo@2x.png"><span>noreply@ornekfirma.com.tr</span>
        """
        found = email_finder._extract_emails_from_html(sample_html)
        self.assertIn("staj@ornekfirma.com.tr", found)
        self.assertIn("ik@ornekfirma.com.tr", found)
        self.assertIn("info@ornekfirma.com.tr", found)
        self.assertNotIn("noreply@ornekfirma.com.tr", found)

        p_staj, _ = email_finder._email_priority("staj@ornekfirma.com.tr", "ornekfirma.com.tr")
        p_ik, _ = email_finder._email_priority("ik@ornekfirma.com.tr", "ornekfirma.com.tr")
        p_info, _ = email_finder._email_priority("info@ornekfirma.com.tr", "ornekfirma.com.tr")
        self.assertGreater(p_staj, p_ik)
        self.assertGreater(p_ik, p_info)

    def test_eml_draft_with_pdf_attachment(self) -> None:
        profile = config.save_profile(
            {
                "full_name": "Test Aday",
                "email": "aday@example.com",
                "university": "Yıldız Teknik Üniversitesi",
                "department": "Endüstri Mühendisliği",
                "grade": "2. Sınıf",
                "internship_type": "zorunlu",
                "school_insurance": True,
                "term": "Bahar Dönemi",
                "work_days": 30,
            }
        )
        cv_files = cv_engine.generate_cv_files(profile)
        opp, _ = db.upsert_opportunity({"company_name": "Örnek Firma", "title": "Stajyer", "selected_email": "ik@ornekfirma.com"})

        draft = mailer.draft_application_email(profile, opp)
        self.assertIn("SGK", draft["body"])
        self.assertIn("Örnek Firma", draft["body"])

        eml_path = mailer.create_eml_draft(
            opp_id=opp["id"],
            company_name=opp["company_name"],
            sender_email=profile["email"],
            to_email="ik@ornekfirma.com",
            subject=draft["subject"],
            body=draft["body"],
            attachment_path=cv_files["pdf_path"],
        )
        raw_msg = email.message_from_bytes(Path(eml_path).read_bytes())
        self.assertEqual(raw_msg["X-Unsent"], "1")
        attachments = [part.get_filename() for part in raw_msg.walk() if part.get_filename()]
        self.assertTrue(any(name.endswith(".pdf") for name in attachments))

        # Takip e-postası da üretilebilmeli
        followup = mailer.draft_application_email(profile, opp, is_followup=True)
        self.assertIn("Hatırlatma", followup["subject"])

    def test_clean_share_zip_excludes_user_data(self) -> None:
        from scripts.paketle import create_clean_share_zip

        out_zip = Path(self.tmp.name) / "temiz.zip"
        create_clean_share_zip(out_zip)
        self.assertTrue(out_zip.exists())
        with zipfile.ZipFile(out_zip, "r") as zf:
            names = zf.namelist()
            self.assertTrue(any("app.py" in n for n in names))
            self.assertTrue(any("BASLAT.bat" in n for n in names))
            self.assertFalse(any("/data/" in n or "\\data\\" in n for n in names))
            self.assertFalse(any(n.endswith("/.env") or n.endswith("\\.env") for n in names))
            self.assertFalse(any(".venv" in n for n in names))


class StajRadariApiTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        tmp_path = Path(self.tmp.name)
        config.DATA_DIR = tmp_path / "data"
        config.CV_DIR = config.DATA_DIR / "cv"
        config.UPLOAD_DIR = config.DATA_DIR / "yuklenen"
        config.DRAFTS_DIR = config.DATA_DIR / "taslaklar"
        config.DB_PATH = config.DATA_DIR / "staj_radari.db"
        config.PROFILE_PATH = config.DATA_DIR / "profil.json"
        config.SETTINGS_PATH = config.DATA_DIR / "ayarlar.json"

        config.ensure_dirs()
        db.init_db()

        import app as app_mod

        self.app_mod = app_mod
        app_mod.app.config["TESTING"] = True
        self.client = app_mod.app.test_client()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_full_api_workflow(self) -> None:
        # 1. Ana sayfa ve sıfır bootstrap
        r = self.client.get("/")
        self.assertEqual(r.status_code, 200)
        b = self.client.get("/api/bootstrap").get_json()
        self.assertFalse(b["profile"]["completed"])

        # 2. Profil kaydet
        p = self.client.post(
            "/api/profile",
            json={
                "full_name": "Deneme Öğrenci",
                "email": "deneme@example.com",
                "university": "İTÜ",
                "department": "Yazılım Mühendisliği",
                "grade": "2. Sınıf",
                "target_roles": "Yazılım Stajyeri, Backend",
                "skills": "Python, Flask, SQL",
                "internship_type": "zorunlu",
                "school_insurance": True,
                "term": "Bahar Dönemi",
                "work_days": 20,
                "city": "İstanbul",
            },
        ).get_json()
        self.assertTrue(p["ok"])
        self.assertTrue(p["profile"]["completed"])

        # 3. Genel Ana CV üret (Harvard/ATS PDF + Word .docx)
        cv_res = self.client.post("/api/cv/generate-master").get_json()
        self.assertTrue(cv_res["ok"])
        pdf_name = cv_res["files"]["pdf_filename"]
        docx_name = cv_res["files"]["docx_filename"]
        self.assertTrue(pdf_name.endswith("_Staj_CV.pdf"))
        self.assertTrue(docx_name.endswith("_Staj_CV.docx"))
        self.assertEqual(self.client.get(f"/files/cv/{pdf_name}").status_code, 200)
        self.assertEqual(self.client.get(f"/files/cv/{docx_name}").status_code, 200)

        # 4. Manuel şirket ekle
        opp_res = self.client.post(
            "/api/opportunities/manual",
            json={
                "company_name": "İstanbul Teknoloji AŞ",
                "title": "Backend Stajyeri",
                "location": "İstanbul, Maslak",
                "selected_email": "ik@istanbulteknoloji.example",
                "auto_find_email": False,
            },
        ).get_json()
        self.assertTrue(opp_res["ok"])
        opp_id = opp_res["opportunity"]["id"]

        # 5. Pozisyona özel CV üret
        tailor = self.client.post(f"/api/opportunities/{opp_id}/tailor-cv").get_json()
        self.assertTrue(tailor["ok"])

        # 6. Taslak & .eml üret (TR + EN + LinkedIn notu) ve mülakat hazırlığı
        draft = self.client.post(
            f"/api/opportunities/{opp_id}/prepare-draft",
            json={"cv_choice": "custom", "lang": "tr"},
        ).get_json()
        self.assertTrue(draft["ok"])
        self.assertIn("mail.google.com", draft["links"]["gmail_web"])
        self.assertTrue(len(draft["linkedin_note"]) <= 250)
        self.assertEqual(self.client.get(f"/files/drafts/{draft['eml_filename']}").status_code, 200)

        draft_en = self.client.post(
            f"/api/opportunities/{opp_id}/prepare-draft",
            json={"cv_choice": "custom", "lang": "en"},
        ).get_json()
        self.assertEqual(draft_en["lang"], "en")
        self.assertIn("Hi ", draft_en["body"])

        prep = self.client.post(f"/api/opportunities/{opp_id}/interview-prep").get_json()
        self.assertTrue(prep["ok"])
        self.assertEqual(len(prep["prep"]["questions"]), 6)
        self.assertEqual(len(prep["prep"]["ask_them"]), 3)

        # 7. CSV dışa aktarımı
        csv_resp = self.client.get("/api/export/csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("İstanbul Teknoloji", csv_resp.data.decode("utf-8"))

        # 8. Temiz sıfırlama
        reset = self.client.post("/api/reset-data").get_json()
        self.assertTrue(reset["ok"])
        b2 = self.client.get("/api/bootstrap").get_json()
        self.assertFalse(b2["profile"]["completed"])

    def test_cv_upload_auto_populates_all_fields_and_ai_patch(self) -> None:
        sample_cv = """Örnek Öğrenci
Bilgisayar Mühendisliği Öğrencisi | Zorunlu Staj Adayı
İstanbul · 0 555 123 45 67 · ornek@example.com · ornekportfolyo.com · linkedin.com/in/ornek · github.com/ornek

PROFİL
Örnek Teknik Üniversitesi Bilgisayar Mühendisliği programında 2. sınıf öğrencisiyim. Bahar döneminde 20 iş günü zorunlu staj arıyorum.
Staj yapmak istediğim alanlar: veri analizi, yazılım geliştirme, yapay zeka otomasyonu.

EĞİTİM
Örnek Teknik Üniversitesi · Bilgisayar Mühendisliği, Lisans 2025 - 2029

YETKİNLİKLER
Bildiğim: Python, Java (temel, OOP), SQL, MySQL, Excel

PROJELER
• Veri Paneli (Python, SQL): 1000 satırlık satış verisini analiz eden raporlama aracı.

DENEYİM
• Teknoloji Kulübü · Proje Üyesi 2025 - 2026
Öğrenci ekibiyle veri görselleştirme aracı geliştirdik.

KURSLAR VE DİL
Kurslar: SQL Uzmanlığı | Dil: Türkçe (ana dil), İngilizce (B1)
"""
        import io

        resp = self.client.post(
            "/api/cv/upload",
            data={"file": (io.BytesIO(sample_cv.encode("utf-8")), "ornek_cv.txt")},
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.get_json()
        self.assertTrue(body["ok"])
        prof = body["profile"]
        self.assertEqual(prof["full_name"], "")  # adı kullanıcı kendisi yazar
        self.assertIn("adını ve soyadını", body["message"])
        self.assertEqual(prof["email"], "ornek@example.com")
        self.assertEqual(prof["university"], "Örnek Teknik Üniversitesi")
        self.assertIn("Bilgisayar", prof["department"])
        self.assertEqual(prof["grade"], "2. Sınıf")
        self.assertEqual(prof["city"], "İstanbul")
        self.assertIn("Python", prof["skills"])
        self.assertIn("Java (temel, OOP)", prof["skills"])
        self.assertTrue(len(prof["target_roles"]) >= 2)
        self.assertTrue(len(prof["projects"]) >= 1)
        self.assertTrue(len(prof["experience"]) >= 1)

        # AI önerisi yaması onaylanınca profil gerçekten güncellenmeli
        config.save_profile(
            {
                "ai_cv_suggestions": [
                    {
                        "id": "ai_1",
                        "severity": "yuksek",
                        "category": "AI · Yetkinlik",
                        "title": "Power BI ekle",
                        "detail": "Veri analizi ilanlarında çok aranır.",
                        "auto_applicable": True,
                        "patch_field": "skills",
                        "patch_value": ["Power BI"],
                        "source": "ai",
                    }
                ],
                "ai_cv_powered": True,
            }
        )
        self.client.post("/api/profile", json={"full_name": "Örnek Öğrenci"})
        apply_res = self.client.post("/api/cv/apply-suggestions", json={"approved_ids": ["ai_1"]}).get_json()
        self.assertTrue(apply_res["ok"])
        self.assertIn("Power BI", apply_res["profile"]["skills"])

    def test_multi_city_limit_ai_instructions_and_models(self) -> None:
        # 1. 82 seçenekli il listesi (İstanbul Anadolu + Avrupa + 80 il)
        b = self.client.get("/api/bootstrap").get_json()
        cities = b["all_cities"]
        self.assertEqual(len(cities), 82)
        self.assertEqual(cities[0], "İstanbul (Anadolu Yakası)")
        self.assertEqual(cities[1], "İstanbul (Avrupa Yakası)")

        # 2. En fazla 5 il sınırı
        six_cities = ["İstanbul (Anadolu Yakası)", "Ankara", "İzmir", "Kocaeli", "Bursa", "Antalya"]
        p = self.client.post(
            "/api/profile",
            json={
                "full_name": "Çoklu İl Aday",
                "department": "Bilgisayar Mühendisliği",
                "target_roles": "Yazılım Stajyer",
                "target_cities": six_cities,
            },
        ).get_json()
        self.assertTrue(p["ok"])
        self.assertEqual(len(p["profile"]["target_cities"]), 5)
        self.assertNotIn("Antalya", p["profile"]["target_cities"])

        # 3. Çoklu il puanlama testi (Ankara seçili illerde -> yüksek puan)
        sc_ank, _ = job_finder.score_opportunity(
            {"company_name": "Ankara Yazılım", "title": "Yazılım Stajyer", "location": "Ankara, Çankaya"},
            p["profile"],
        )
        sc_ant, _ = job_finder.score_opportunity(
            {"company_name": "Antalya Yazılım", "title": "Yazılım Stajyer", "location": "Antalya"},
            p["profile"],
        )
        self.assertGreater(sc_ank, sc_ant)

        # 4. AI özel talimat kaydetme
        inst = self.client.post(
            "/api/ai/apply-instructions",
            json={"ai_instructions": "Sadece veri analizi ve yazılım olsun, çağrı merkezi olmasın."},
        ).get_json()
        self.assertTrue(inst["ok"])

        # 5. Otomatik model listesi ve (Önerilen) etiketi
        m_res = self.client.post("/api/ai/models", json={"ai_provider": "gemini"}).get_json()
        self.assertTrue(m_res["ok"])
        self.assertTrue(len(m_res["models"]) >= 2)
        self.assertTrue(any("Önerilen" in m["label"] for m in m_res["models"]))


class BasvuruTest(unittest.TestCase):
    def setUp(self) -> None:
        StajRadariCoreTest.setUp(self)
        config.save_profile({"full_name": "Örnek Öğrenci"})  # ad boşken mail ve CV uçları kapalı

    tearDown = StajRadariCoreTest.tearDown

    def _ekle(self, ad, puan, yaka, km, **ek):
        opp, _ = db.upsert_opportunity({"company_name": ad, "title": "Staj"})
        return db.update_opportunity(opp["id"], {"basvuru": {"puan": puan, "yaka": yaka, "km": km}, **ek})

    def test_siralama_grup_yaka_uzaklik(self) -> None:
        db.upsert_opportunity({"company_name": "Listede olmayan", "title": "Staj"})
        self._ekle("Zayif yakin", [30, 10, 5, 5], "anadolu", 0.1)
        self._ekle("Iyi avrupa", [40, 25, 25, 10], "avrupa", 2)
        self._ekle("Iyi uzak", [35, 20, 15, 5], "anadolu", 20)
        self._ekle("Iyi yakin", [35, 20, 15, 5], "anadolu", 1)
        self._ekle("Iyi belirsiz", [35, 20, 15, 5], "belirsiz", None)
        self.assertEqual([o["company_name"] for o in db.list_basvuru()], ["Iyi yakin", "Iyi uzak", "Iyi belirsiz", "Iyi avrupa", "Zayif yakin"])

    def test_eski_veritabani_yukseltilir(self) -> None:
        with db._connect() as conn:
            conn.execute("ALTER TABLE opportunities DROP COLUMN basvuru")
            conn.commit()
        db.init_db()
        db.init_db()
        self.assertEqual(self._ekle("A", [1], "anadolu", 1)["basvuru"]["km"], 1)

    def test_gonderim_korumalari_ve_dogru_ek(self) -> None:
        config.save_settings({"smtp_user": "ogrenci@example.com", "smtp_password": "deneme"})
        cv = config.CV_DIR / "Ornek_CV_Staj_Veri.pdf"
        cv.write_bytes(b"%PDF-1.4 deneme")
        opp = self._ekle("Firma", [40], "anadolu", 1, found_emails=[{"email": "ik@firma.example", "is_guess": True}])
        with patch.object(mailer, "_smtp_deliver") as gonder:
            r = mailer.send_opportunity_email(opp, "IK@firma.example", "Konu", "Metin", str(cv))
            self.assertFalse(r["ok"])
            gonder.assert_not_called()
            self.assertTrue(mailer.send_opportunity_email(opp, "info@firma.example", "Konu", "Metin", str(cv))["ok"])
            ek = next(gonder.call_args.args[4].iter_attachments())
            self.assertEqual((ek.get_filename(), ek.get_content()), (cv.name, b"%PDF-1.4 deneme"))
            self.assertFalse(mailer.send_opportunity_email(opp, "info@firma.example", "Konu", "Metin", str(cv))["ok"])
            self.assertEqual(gonder.call_count, 1)

    def test_basvurulmus_yer_kilitli(self) -> None:
        config.save_settings({"smtp_user": "ogrenci@example.com", "smtp_password": "deneme"})
        opp = self._ekle("Firma", [40], "anadolu", 1, status="gonderildi", sent_at="2026-12-22T10:00:00")
        import app as app_mod

        istemci = app_mod.app.test_client()
        veri = {"to_email": "baska@firma.example", "subject": "Konu", "body": "Metin"}
        with patch.object(mailer, "_smtp_deliver") as gonder, patch.object(mailer.imaplib, "IMAP4_SSL") as kutu:
            for yol in ("send", "mailbox-draft"):
                self.assertEqual(istemci.post(f"/api/opportunities/{opp['id']}/{yol}", json={**veri, "onay": True}).status_code, 409)
            gonder.assert_not_called()
            kutu.assert_not_called()
            istemci.post(f"/api/opportunities/{opp['id']}/send", json={**veri, "is_followup": True, "onay": True})
            gonder.assert_called_once()

    def test_taslaktan_gonderilen_bulunur(self) -> None:
        config.save_settings({"smtp_user": "ogrenci@example.com", "smtp_password": "deneme"})
        a = self._ekle("Giden", [40], "anadolu", 1, status="taslak", selected_email="bilgi@giden.example", draft_subject="Staj başvurusu")
        b = self._ekle("Bekleyen", [40], "anadolu", 2, status="taslak", selected_email="ik@bekleyen.example", draft_subject="Staj başvurusu")
        msg = mailer._build_message("ogrenci@example.com", "ik@giden.example", "Staj başvurusu", "Son metin")
        msg["Date"] = email.utils.format_datetime(datetime.now(timezone.utc) - timedelta(hours=2))
        baska = mailer._build_message("ogrenci@example.com", "ik@bekleyen.example", "Başka konu", "x")
        with patch.object(mailer.imaplib, "IMAP4_SSL") as sunucu:
            kutu = sunucu.return_value.__enter__.return_value
            kutu.list.return_value = ("OK", [b'(\\Sent) "/" "[Gmail]/G&APY-nderilmi&AV8-"'])
            kutu.search.return_value = ("OK", [b"1 2"])
            kutu.fetch.side_effect = lambda no, ne: ("OK", [(b"1 (X", msg.as_bytes()), b")", (b"2 (X", baska.as_bytes()), b")"] if "HEADER" in ne else [(b"1 (X", msg.as_bytes()), b")"])
            self.assertEqual(mailer.sync_sent_from_mailbox(), {"ok": True, "found": [a["id"]]})
            self.assertEqual(mailer.sync_sent_from_mailbox()["found"], [])
            self.assertTrue(kutu.select.call_args.kwargs["readonly"])
        yeni = db.get_opportunity(a["id"])
        self.assertEqual((yeni["status"], yeni["selected_email"], yeni["draft_body"]), ("gonderildi", "ik@giden.example", "Son metin"))
        self.assertTrue(db.has_sent_to_email("ik@giden.example"))
        self.assertEqual(db.get_opportunity(b["id"])["status"], "taslak")

    def _istemci(self):
        import app as app_mod

        return app_mod.app.test_client()

    def test_basvurdum_ve_geri_al(self) -> None:
        c = self._istemci()
        opp, _ = db.upsert_opportunity({"company_name": "Genel", "title": "Staj", "selected_email": "ik@genel.example"})
        yol = f"/api/opportunities/{opp['id']}"
        self.assertEqual(c.post(yol + "/applied", json={"basvuru_yolu": "kargo"}).status_code, 400)
        self.assertEqual(c.post(yol + "/applied", json={"basvuru_yolu": "form", "tarih": "2999-01-01"}).status_code, 400)
        r = c.post(yol + "/applied", json={"basvuru_yolu": "form", "tarih": "2026-12-20"}).get_json()["opportunity"]
        self.assertEqual((r["sent_at"], r["basvuru_yolu"], r["status"]), ("2026-12-20T00:00:00", "form", "gonderildi"))
        self.assertEqual(db.list_opportunities(status="basvurulmamis"), [])
        # kilit: içerik ve alıcı değişmez, ikinci mail ve yeni CV yok; durum ve not değişir
        for son, veri in (("/send", {"to_email": "x@genel.example", "onay": True}), ("/prepare-draft", {}), ("/tailor-cv", {}), ("/find-email", {}), ("/applied", {"basvuru_yolu": "ilan"})):
            self.assertEqual(c.post(yol + son, json=veri).status_code, 409, son)
        c.patch(yol, json={"status": "mulakat", "notes": "salı", "draft_body": "DEĞİŞTİ", "sent_at": ""})
        k = c.get("/api/applications").get_json()["items"][0]
        self.assertEqual((k["status"], k["notes"], k["draft_body"], k["sent_at"], k["geri_alinabilir"]), ("mulakat", "salı", "", "2026-12-20T00:00:00", True))
        self.assertEqual(c.patch(yol, json={"status": "yeni"}).status_code, 409)
        self.assertEqual(c.post(yol + "/applied/undo").get_json()["opportunity"]["status"], "yeni")
        self.assertEqual(len(db.list_opportunities(status="basvurulmamis")), 1)
        # gerçekten mail gitmiş kayıt geri alınamaz
        db.mark_applied(opp["id"], "mail", "2026-12-20")
        db.log_send(opp["id"], "ik@genel.example", "Konu", "ilk", "ok")
        self.assertEqual(c.post(yol + "/applied/undo").status_code, 409)

    def test_baska_yerden_basvuru_eklenir(self) -> None:
        c = self._istemci()
        veri = {"company_name": "Dışarıdan", "title": "Stajyer", "url": "https://ornek.example/ilan", "basvuru_yolu": "ilan", "tarih": "2026-12-21"}
        self.assertTrue(c.post("/api/applications/manual", json=veri).get_json()["ok"])
        self.assertEqual(c.post("/api/applications/manual", json=veri).status_code, 409)
        self.assertEqual(c.post("/api/applications/manual", json={**veri, "url": "javascript:x"}).status_code, 400)
        self.assertEqual([o["company_name"] for o in db.list_applications()], ["Dışarıdan"])

    def test_takip_taslagi_giden_maili_ezmez(self) -> None:
        opp = self._ekle("Firma", [1], "anadolu", 1, status="gonderildi", sent_at="2026-12-15T10:00:00", draft_body="İlk mail", draft_subject="İlk konu")
        r = self._istemci().post(f"/api/opportunities/{opp['id']}/prepare-draft", json={"is_followup": True}).get_json()
        self.assertTrue(r["ok"])
        self.assertNotEqual(r["body"], "İlk mail")
        self.assertEqual(db.get_opportunity(opp["id"])["draft_body"], "İlk mail")

    def test_eski_yol_bilgisi_tasinir(self) -> None:
        a = self._ekle("Form", [1], "anadolu", 1, status="gonderildi", sent_at="2026-12-22T00:00:00")
        db.update_opportunity(a["id"], {"basvuru": {**a["basvuru"], "basvuru_yolu": "form"}})
        b, _ = db.upsert_opportunity({"company_name": "Mail", "title": "Staj"})
        db.update_opportunity(b["id"], {"status": "yanit_geldi", "sent_at": "2026-12-15T00:00:00"})
        db.log_send(b["id"], "ik@mail.example", "Konu", "ilk", "ok")
        with db._connect() as conn:
            conn.execute("ALTER TABLE opportunities DROP COLUMN basvuru_yolu")
            conn.commit()
        db.init_db()
        self.assertEqual({o["company_name"]: o["basvuru_yolu"] for o in db.list_applications()}, {"Form": "form", "Mail": "mail"})

    def test_ortak_alan_adinda_tam_adres_aranir(self) -> None:
        config.save_settings({"smtp_user": "ogrenci@example.com", "smtp_password": "deneme"})
        self._ekle("A", [1], "anadolu", 1, status="taslak", selected_email="afirma@gmail.com", draft_subject="Staj")
        b = self._ekle("B", [1], "anadolu", 1, status="taslak", selected_email="bfirma@gmail.com", draft_subject="Staj")
        msg = mailer._build_message("ogrenci@example.com", "bfirma@gmail.com", "Staj", "x")
        msg["Date"] = email.utils.format_datetime(datetime.now(timezone.utc) - timedelta(hours=2))
        with patch.object(mailer.imaplib, "IMAP4_SSL") as sunucu:
            kutu = sunucu.return_value.__enter__.return_value
            kutu.list.return_value = ("OK", [])
            kutu.search.return_value = ("OK", [b"1"])
            kutu.fetch.return_value = ("OK", [(b"1 (X", msg.as_bytes()), b")"])
            self.assertEqual(mailer.sync_sent_from_mailbox()["found"], [b["id"]])

    def test_yanit_bulten_ve_otomatik_onay_ayrimi(self) -> None:
        config.save_settings({"smtp_user": "ogrenci@example.com", "smtp_password": "deneme"})
        ortak = {"status": "gonderildi", "sent_at": "2026-12-20T12:00:00"}
        for ad in ("Yanit", "Bulten", "Eski", "Onay"):
            self._ekle(ad, [1], "anadolu", 1, selected_email=f"ik@{ad.lower()}.example", **ortak)
        self._ekle("Aday Sistemi (TR)", [1], "anadolu", 1, **ortak)

        def posta(kimden, konu, gun, **ek):
            m = mailer.EmailMessage()
            m["From"], m["Subject"], m["Date"] = kimden, konu, f"{gun} Dec 2026 15:00:00 +0300"
            for k, v in ek.items():
                m[k.replace("_", "-")] = v
            return (b"1 (X", m.as_bytes())

        gelen = [
            posta("Ayşe <ayse@mail.yanit.example>", "Re: Staj", 21),
            posta("Bülten <haber@bulten.example>", "Yılbaşı fırsatları", 21, List_Unsubscribe="<https://x.example>"),
            posta("Eski <ik@eski.example>", "Re: Staj", 19),
            posta("Sahte <ik@baskayanit.example>", "Re: Staj", 21),
            posta("Onay <noreply@onay.example>", "Başvurunuzu aldık", 21),
            posta("Aday Sistemi <noreply@sistem.example>", "Başvurunuz alındı", 21),
        ]
        with patch.object(mailer.imaplib, "IMAP4_SSL") as sunucu:
            kutu = sunucu.return_value.__enter__.return_value
            kutu.list.return_value = ("OK", [])
            kutu.search.return_value = ("OK", [b"1 2"])
            kutu.fetch.return_value = ("OK", gelen)
            r = mailer.check_imap_replies()
            self.assertEqual((r["matched"], r["auto"]), (1, 2))
            self.assertTrue(kutu.select.call_args.kwargs["readonly"])
            son = {o["company_name"]: (o["status"], o["reply_snippet"][:13]) for o in db.list_applications()}
            self.assertEqual(son["Yanit"][0], "yanit_geldi")
            self.assertEqual((son["Bulten"][1], son["Eski"][1]), ("", ""))
            self.assertEqual((son["Onay"][1], son["Aday Sistemi (TR)"][1]), ("Otomatik yanı", "Otomatik yanı"))
            self.assertNotEqual(son["Onay"][0], "yanit_geldi")
            # yanlış yanıt elle düzeltilirse aynı mail yeniden işlenmez
            y = next(o for o in db.list_applications() if o["company_name"] == "Yanit")
            db.update_opportunity(y["id"], {"status": "gonderildi"})
            self.assertEqual(mailer.check_imap_replies()["matched"], 0)

    def test_taslak_kutusu(self) -> None:
        config.save_settings({"smtp_user": "ogrenci@example.com", "smtp_password": "deneme"})
        cv = config.CV_DIR / "Ornek_CV_Staj_Veri.pdf"
        cv.write_bytes(b"%PDF-1.4 deneme")
        with patch.object(mailer.imaplib, "IMAP4_SSL") as sunucu:
            kutu = sunucu.return_value.__enter__.return_value
            kutu.list.return_value = ("OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\Drafts \\HasNoChildren) "/" "[Gmail]/Taslaklar"'])
            kutu.append.return_value = ("OK", [b""])
            self.assertTrue(mailer.save_mailbox_draft("ik@firma.example", "Konu ğüş", "Metin", str(cv))["ok"])
            klasor, bayrak, _, ham = kutu.append.call_args.args
            self.assertEqual((klasor, bayrak), ('"[Gmail]/Taslaklar"', "(\\Draft)"))
            self.assertEqual(next(email.message_from_bytes(ham, policy=email.policy.default).iter_attachments()).get_filename(), cv.name)
            self.assertFalse(mailer.save_mailbox_draft("ik@firma.example", "Konu", "Metin", "")["ok"])
            self.assertEqual(kutu.append.call_count, 1)


if __name__ == "__main__":
    unittest.main()
