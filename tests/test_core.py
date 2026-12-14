"""Staj Radarı uçtan uca birim ve API testleri."""
from __future__ import annotations

import email
import tempfile
import unittest
import zipfile
from pathlib import Path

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
        self.assertEqual(prof["full_name"], "Örnek Öğrenci")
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


if __name__ == "__main__":
    unittest.main()
