"""Sayfalar, alan CV'leri, başvuru listesi ve gizlilik sözlerinin sınamaları."""
from __future__ import annotations

import io
import json
import re
import smtplib
import unittest
from unittest.mock import MagicMock, patch

import requests

from src import ai_helper, alan_cv, config, cv_engine, db, job_finder, mailer
from tests import test_core

PROFIL = {
    "completed": True,
    "full_name": "Işıl Kılıç",
    "ad_onayli": True,
    "email": "isil.ornek@example.com",
    "phone": "0500 000 00 00",
    "linkedin": "https://linkedin.com/in/isil-ornek",
    "portfolio": "https://isilornek.dev",
    "university": "Örnek Üniversitesi",
    "department": "Yönetim Bilişim Sistemleri",
    "grade": "3. Sınıf",
    "target_roles": ["Veri Analisti Stajyeri", "Yazılım Stajyer"],
    "skills": ["React", "Excel", "SQL", "Figma"],
    "projects": [
        {"name": "Randevu Sitesi", "tech": "React, Node", "desc": "Kuaför için web sitesi"},
        {"name": "Satış Raporu", "tech": "SQL, Excel", "desc": "12 aylık satış tablosu"},
    ],
}
BOS_AYAR = {"ai_provider": "none", "ai_api_key": "", "ai_model": "", "smtp_user": "", "smtp_password": ""}


def cevap(metin: str) -> MagicMock:
    r = MagicMock(status_code=200)
    r.json.return_value = {"candidates": [{"content": {"parts": [{"text": metin}]}}]}
    return r


def hata(kod: int) -> MagicMock:
    r = MagicMock(status_code=kod)
    r.raise_for_status.side_effect = requests.HTTPError(response=r)
    return r


class Temel(unittest.TestCase):
    tearDown = test_core.StajRadariCoreTest.tearDown

    def setUp(self) -> None:
        test_core.StajRadariCoreTest.setUp(self)
        # Bilgisayardaki gerçek ayar sınamaya karışmasın
        varsayilan = patch.dict(config.DEFAULT_SETTINGS, BOS_AYAR)
        varsayilan.start()
        self.addCleanup(varsayilan.stop)
        config.save_profile(PROFIL)
        import app as app_mod

        self.istemci = app_mod.app.test_client()


class GizlilikTest(Temel):
    def test_kisisel_bilgi_gizlenir_ve_geri_konur(self) -> None:
        metin = "IŞIL KILIÇ\nisil.ornek@example.com | +90 500 000 00 00 | 12345678901 | linkedin.com/in/isil-ornek | isilornek.dev\nSQL 2024"
        gizli, harita = ai_helper.kisisel_gizle(metin, ["Işıl Kılıç"], ["https://isilornek.dev"])
        for iz in ("IŞIL", "KILIÇ", "example.com", "500", "12345678901", "isil-ornek", "isilornek"):
            self.assertNotIn(iz, gizli)
        self.assertIn("SQL 2024", gizli)
        geri = ai_helper.kisisel_geri_koy(gizli, harita)
        self.assertIn("Işıl Kılıç", geri)
        self.assertIn("isil.ornek@example.com", geri)
        self.assertIsNone(ai_helper.kisisel_geri_koy("Saygılarımla AD_SOYAD_1", {}))

    def test_yapay_zekaya_giden_istekte_kimlik_yok(self) -> None:
        config.save_settings({"ai_provider": "gemini", "ai_api_key": "deneme-anahtar"})
        opp, _ = db.upsert_opportunity({"company_name": "Firma", "title": "Veri Stajyeri"})
        with patch.object(ai_helper.requests, "post", return_value=cevap("Merhaba, ben [AD_SOYAD_1].")) as post:
            mail = mailer.draft_application_email(config.load_profile(), opp)
            cv_engine.extract_structured_profile_from_cv("Işıl Kılıç\nisil.ornek@example.com\n0500 000 00 00\nSQL")
        self.assertIn("ben Işıl Kılıç.", mail["body"])
        self.assertEqual(post.call_count, 2)
        for cagri in post.call_args_list:
            govde = json.dumps(cagri.kwargs["json"], ensure_ascii=False)
            for iz in ("Işıl", "isil.ornek", "0500 000"):
                self.assertNotIn(iz, govde)

    def _yukle(self, metin: str) -> tuple[dict, str]:
        """CV'yi gerçek yükleme ucundan geçirir; (cevap, yapay zekaya giden gövde) döner."""
        with patch.object(ai_helper.requests, "post", return_value=cevap('{"profile": {}, "suggestions": []}')) as post:
            r = self.istemci.post("/api/cv/upload", data={"file": (io.BytesIO(metin.encode()), "cv.txt")}).get_json()
        return r, "\n".join(json.dumps(c.kwargs["json"], ensure_ascii=False) for c in post.call_args_list)

    BASLANGICLAR = (
        "ÖZGEÇMİŞ\nIşıl Kılıç", "CURRICULUM VITAE\nIŞIL KILIÇ", "Kişisel Bilgiler\nAd Soyad: Işıl Kılıç", "KİŞİSEL BİLGİLER\nAdı Soyadı   Işıl Kılıç",
        "Yabancı Diller\nİngilizce\nIŞIL\nKILIÇ", "Takım Çalışması\nExcel\nIşıl Nur\nKılıç\nTakım Çalışması", "Işıl Kılıç Bilgisayar Mühendisi\nTakım Çalışması",
        "Sosyal Medya\n" + "Ofis Programları\n" * 20 + "Işıl Kılıç", "Sosyal Medya\nışıl kılıç", "Kılıç\nIşıl", "Kılıç, Işıl",
        "Işıl Kılıç - Öğrenci", "Işıl Nur Kılıç | İstanbul", "Veri Meraklısı\nIşıl Kılıç", "CV\nAdı: Işıl\nSoyadı: Kılıç", "I Ş I L   K I L I Ç", "Isil Kilic",
    )
    KUYRUK = "\nYetkinlikler\nSQL\nReferanslar\nMurat Demir\nmurat.demir@example.com\nKılıç, Işıl ve Işıl N. Kılıç"

    def test_kaydedilen_ad_cv_nasil_yazilirsa_yazilsin_gitmez(self) -> None:
        config.save_settings({"ai_provider": "gemini", "ai_api_key": "deneme"})
        self.istemci.post("/api/profile", json={"full_name": "Işıl Kılıç", "department": "YBS"})
        for posta in ("isil.kilic@example.com", "kodcu42@example.com"):
            for bas in self.BASLANGICLAR:
                with self.subTest(posta=posta, bas=bas):
                    r, giden = self._yukle(f"{bas}\n{posta}{self.KUYRUK}")
                    self.assertIn("SQL", giden)
                    duz = ai_helper._duz(giden)
                    for iz in ("isil", "kilic", "i s i l", "k i l i c"):
                        self.assertNotIn(iz, duz)
                    self.assertEqual((r["profile"]["full_name"], r["profile"]["ad_onayli"]), ("Işıl Kılıç", True))  # referansın adıyla ezilmez

    def test_ad_kaydedilmeden_hicbir_metin_gitmez(self) -> None:
        config.save_settings({"ai_provider": "gemini", "ai_api_key": "deneme"})
        for eski in ("", "Takım Çalışması"):  # eski sürümün CV'den kendi yazdığı ad da onaylı sayılmaz
            config.save_profile({"full_name": eski, "ad_onayli": False})
            for bas in self.BASLANGICLAR:
                r, giden = self._yukle(f"{bas}\nisil.kilic@example.com{self.KUYRUK}")
                self.assertEqual((giden, r["profile"]["full_name"]), ("", eski))
                self.assertIn("göndermedim", r["message"])
            with patch.object(ai_helper.requests, "post", return_value=cevap("tamam")) as post:
                self.assertIsNone(ai_helper.generate_text("Işıl Kılıç"))
                post.assert_not_called()
                self.assertIn("adını ve soyadını", ai_helper.dene_ai()["message"])
        self.assertFalse(self.istemci.get("/api/durum").get_json()["ai_hazir"])
        # Başlığa benzeyen soyadı da kaydedilince kabul edilir; adsız kısmi kayıt onayı bozmaz
        self.istemci.post("/api/profile", json={"full_name": "Işıl Mühendisoğlu"})
        self.istemci.post("/api/profile", json={"department": "YBS"})
        self.assertTrue(ai_helper.ad_kesin_mi())
        self.istemci.post("/api/profile", json={"full_name": "Işıl"})
        self.assertFalse(ai_helper.ad_kesin_mi())

    def test_ad_bosken_cv_ve_mail_cikmaz(self) -> None:
        opp, _ = db.upsert_opportunity({"company_name": "Firma", "title": "Veri Stajyeri", "selected_email": "ik@firma.example"})
        yollar = ["/api/cv/generate-master", "/api/cv/apply-suggestions", *(f"/api/opportunities/{opp['id']}/{u}" for u in ("send", "prepare-draft", "mailbox-draft", "tailor-cv"))]
        config.save_profile({"full_name": " ", "ad_onayli": False})
        with patch.object(mailer.smtplib, "SMTP") as smtp:
            for yol in yollar:
                r = self.istemci.post(yol, json={"to_email": "ik@firma.example", "subject": "Staj", "body": "Merhaba"})
                self.assertEqual((r.status_code, "adını ve soyadını" in r.get_json()["message"]), (400, True), yol)
            smtp.assert_not_called()
        self.istemci.post("/api/profile", json={"full_name": "Işıl Kılıç", "department": "YBS"})
        self.assertTrue(self.istemci.post(yollar[0]).get_json()["ok"])

    def test_numara_ve_hesap_bicimleri(self) -> None:
        for iz in (
            "0212 345 67 89", "(212) 345 67 89", "+44 7700 900123", "053 212 345 67", "+90 (500) 000 00 00", "05000000000", "123 456 789 01", "12345678901",
            "linkedin.com/in/ornek-kisi", "/in/ornek-kisi", "ornekkisi.github.io", "https://www.github.com/ornekkisi", "instagram.com/ornekkisi", "isilkilic.dev", "@isil_kilic",
        ):
            with self.subTest(iz=iz):
                gizli, harita = ai_helper.kisisel_gizle(f"Bilgi: {iz} | SQL", ["Işıl Kılıç"])
                self.assertNotIn(iz, gizli)
                self.assertEqual(ai_helper.kisisel_geri_koy(gizli, harita), f"Bilgi: {iz} | SQL")
        self.assertNotIn("ornekkisi", ai_helper.kisisel_gizle("LinkedIn: ornekkisi | GitHub: ornekkisi")[0])
        for kalan in ("01.09.2024-01.02.2025", "2021-2025", "Başarı 0.85 2023 2024 2025", "12 aylık satış, %40 artış", "GitHub: sürüm kontrolü bilirim", "veren, gösteren"):
            self.assertEqual(ai_helper.kisisel_gizle(kalan, ["Eren Kaya"])[0], kalan)

    def test_baska_makinedeki_ollama_yerel_sayilmaz(self) -> None:
        config.save_settings({"ai_provider": "ollama", "ollama_url": "http://10.0.0.5:11434"})
        r = MagicMock(status_code=200)
        r.json.return_value = {"message": {"content": "tamam"}}
        with patch.object(ai_helper.requests, "post", return_value=r) as post:
            ai_helper.generate_text("Ben Işıl Kılıç")
            config.save_settings({"ollama_url": "http://127.0.0.1:11434"})
            ai_helper.generate_text("Ben Işıl Kılıç")
        uzak, yerel = (json.dumps(c.kwargs["json"], ensure_ascii=False) for c in post.call_args_list)
        self.assertNotIn("Işıl", uzak)
        self.assertIn("Işıl", yerel)

    def test_kapanan_modelde_yedege_gecer(self) -> None:
        config.save_settings({"ai_provider": "gemini", "ai_api_key": "deneme", "ai_model": "eski-model"})
        with patch.object(ai_helper.requests, "post", side_effect=[hata(404), cevap("tamam")]) as post:
            self.assertEqual(ai_helper.generate_text("x"), "tamam")
        self.assertIn("eski-model", post.call_args_list[0].args[0])
        self.assertIn(ai_helper.DEFAULT_MODELS["gemini"], post.call_args_list[1].args[0])

    def test_baglanti_denemesi_sade_mesaj_verir(self) -> None:
        self.assertFalse(ai_helper.dene_ai()["ok"])
        config.save_settings({"ai_provider": "gemini", "ai_api_key": "yanlis"})
        with patch.object(ai_helper.requests, "post", return_value=hata(400)):
            self.assertIn("Anahtar kabul edilmedi", ai_helper.dene_ai()["message"])
        with patch.object(ai_helper.requests, "post", return_value=cevap("tamam")):
            self.assertTrue(ai_helper.dene_ai()["ok"])

    def test_anahtar_baska_saglayiciya_gitmez(self) -> None:
        config.save_settings({"ai_provider": "gemini", "ai_api_key": "google-anahtari"})
        with patch.object(ai_helper.requests, "get") as get:
            ai_helper.fetch_available_models("groq")
            get.assert_not_called()
        config.save_settings({"ai_provider": "groq", "ai_api_key": ""})
        self.assertEqual(config.load_settings()["ai_api_key"], "")

    def test_baska_site_istek_atamaz(self) -> None:
        self.assertEqual(self.istemci.post("/api/reset-data", headers={"Origin": "https://kotu.example"}).status_code, 403)
        self.assertEqual(self.istemci.get("/api/bootstrap", headers={"Host": "kotu.example"}).status_code, 403)
        self.assertEqual(config.load_profile()["full_name"], "Işıl Kılıç")
        self.assertEqual(self.istemci.post("/api/settings", json={}, headers={"Origin": "http://localhost"}).status_code, 200)

    def test_durum_sir_dondurmez(self) -> None:
        config.save_settings({"ai_provider": "gemini", "ai_api_key": "cok-gizli", "smtp_user": "a@gmail.com", "smtp_password": "abcd efgh ijkl mnop"})
        ham = self.istemci.get("/api/durum").get_data(as_text=True)
        self.assertNotIn("cok-gizli", ham)
        self.assertNotIn("abcd", ham)
        self.assertTrue(json.loads(ham)["mail"])


class MailAyariTest(Temel):
    def test_sifre_bosluklari_ve_sunucu(self) -> None:
        config.save_settings({"smtp_user": "a@gmail.com", "smtp_password": "abcd\u00a0efgh ijkl mnop"})
        self.assertEqual(config.load_settings()["smtp_password"], "abcdefghijklmnop")
        config.save_settings({"smtp_user": "a@yandex.com", "smtp_host": "smtp.gmail.com", "smtp_port": "587"})
        s = config.load_settings()
        self.assertEqual((s["smtp_host"], s["smtp_port"], s["imap_host"]), ("smtp.yandex.com", 465, "imap.yandex.com"))
        self.assertEqual(s["smtp_password"], "")  # Gmail şifresi Yandex'e gitmesin
        config.save_settings({"smtp_password": "yandex-sifresi"})
        config.save_settings({"smtp_user": "b@yandex.com", "smtp_host": "smtp.yandex.com", "daily_email_limit": "10"})
        self.assertEqual(config.load_settings()["smtp_password"], "yandex-sifresi")
        config.save_settings({"smtp_user": "a@sirket.example", "smtp_host": "mail.sirket.example"})
        self.assertEqual(config.load_settings()["smtp_host"], "mail.sirket.example")

    def test_hata_mesajlari(self) -> None:
        red = smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")
        self.assertIn("16 harfli", mailer.mail_hatasi(red, "a@gmail.com"))
        self.assertIn("Hotmail", mailer.mail_hatasi(red, "a@hotmail.com"))
        self.assertIn("İnternetini", mailer.mail_hatasi(TimeoutError(), "a@gmail.com"))


class AlanCvTest(Temel):
    def test_kural_ile_siralar_eklemez(self) -> None:
        r = self.istemci.post("/api/cv/alanlar", json={"alanlar": alan_cv.onerilen_alanlar(config.load_profile())}).get_json()
        veri, yazilim = r["items"]
        self.assertEqual((veri["alan"], yazilim["alan"]), ("Veri Analisti", "Yazılım"))
        self.assertEqual((veri["projeler"][0], yazilim["projeler"][0]), ("Satış Raporu", "Randevu Sitesi"))
        self.assertEqual((veri["yetkinlikler"][0], yazilim["yetkinlikler"][0]), ("Excel", "React"))
        for k in r["items"]:
            self.assertEqual(sorted(k["yetkinlikler"]), sorted(PROFIL["skills"]))
            metin = cv_engine.extract_text_from_file(config.CV_DIR / k["pdf"])
            self.assertIn("Işıl Kılıç", metin)
            self.assertIn(k["alan"], metin)
        self.assertEqual(sorted(self.istemci.get("/api/basvuru").get_json()["cvs"]), sorted(k["pdf"] for k in r["items"]))

    def test_yapay_zeka_uydurursa_kabul_edilmez(self) -> None:
        config.save_settings({"ai_provider": "gemini", "ai_api_key": "deneme"})
        gelen = {"alanlar": [
            {"alan": "Veri", "baslik": "Veri Analizi Stajyeri", "ozet": "Satış Raporu projesinde SQL kullandım.", "yetkinlikler": ["SQL", "Tableau"], "projeler": ["Satış Raporu", "Uydurma Proje"]},
            {"alan": "Yazılım", "baslik": "Yazılımcı", "ozet": "Satışları %340 artırdım.", "yetkinlikler": [], "projeler": []},
        ]}
        with patch.object(ai_helper.requests, "post", return_value=cevap(json.dumps(gelen, ensure_ascii=False))) as post:
            veri, yazilim = alan_cv.alan_cvleri_uret(["Veri", "Yazılım", "veri"])
        self.assertEqual(post.call_count, 1)
        self.assertTrue(veri["ai"])
        self.assertEqual(veri["yetkinlikler"], ["SQL", "Excel", "React", "Figma"])
        self.assertEqual(veri["projeler"], ["Satış Raporu", "Randevu Sitesi"])
        self.assertFalse(yazilim["ai"])
        self.assertNotIn("340", yazilim["ozet"])

    def test_duzeltme_dosyaya_islenir(self) -> None:
        alan_cv.alan_cvleri_uret(["Veri"])
        r = self.istemci.patch("/api/cv/alanlar", json={"alan": "Veri", "baslik": "Yeni unvan", "ozet": "Kendi cümlem burada."}).get_json()
        self.assertTrue(r["ok"])
        self.assertIn("Kendi cümlem", cv_engine.extract_text_from_file(config.CV_DIR / r["items"][0]["pdf"]))
        self.assertEqual(self.istemci.patch("/api/cv/alanlar", json={"alan": "Veri", "baslik": "x", "ozet": " "}).status_code, 400)


class ListeTest(Temel):
    def _yer(self, ad, baslik, **ek):
        o, _ = db.upsert_opportunity({"company_name": ad, "title": baslik, "source": "linkedin", "url": f"https://{ad.lower()}.example/ilan", "location": "Kadıköy, İstanbul"})
        puan, neden = job_finder.score_opportunity(o, config.load_profile())
        return db.update_opportunity(o["id"], {"score": puan, "score_reasons": neden, **ek})

    def test_liste_hazirlanir_elle_yazilana_dokunulmaz(self) -> None:
        self.assertFalse(alan_cv.listeyi_hazirla()["ok"])
        alan_cv.alan_cvleri_uret(["Veri Analizi", "Yazılım"])
        veri = self._yer("Verici", "Veri Analisti Stajyeri", selected_email="ik@verici.example")
        kod = self._yer("Kodcu", "Yazılım Stajyeri", selected_email="ik@kodcu.example", found_emails=[{"email": "ik@kodcu.example", "is_guess": True}])
        elle = self._yer("Elle", "Veri Stajyeri", basvuru={"puan": [40, 20, 20, 5]}, draft_body="Elle yazdım")
        taslak = self._yer("Taslak", "Veri Stajyeri", status="taslak", draft_body="Düzelttim")
        giden = self._yer("Giden", "Veri Stajyeri", status="gonderildi", sent_at="2026-12-20T10:00:00", draft_body="Gitti")
        with patch.object(ai_helper.requests, "post") as post:
            self.assertEqual(self.istemci.post("/api/basvuru/hazirla").get_json()["count"], 2)
            post.assert_not_called()
        veri, kod = db.get_opportunity(veri["id"]), db.get_opportunity(kod["id"])
        self.assertIn("Veri_Analizi", veri["custom_cv_path"])
        self.assertIn("Yazilim", kod["custom_cv_path"])
        self.assertIn("Satış Raporu", veri["draft_body"])
        self.assertIn("Randevu Sitesi", kod["draft_body"])
        self.assertEqual(veri["basvuru"]["yaka"], "anadolu")
        self.assertIn("tahmini", kod["basvuru"]["risk"])
        for o in (elle, taslak, giden):
            self.assertEqual(db.get_opportunity(o["id"])["draft_body"], o["draft_body"])
            self.assertEqual(db.get_opportunity(o["id"])["basvuru"], o["basvuru"])
        self.assertEqual(len(self.istemci.get("/api/basvuru").get_json()["items"]), 3)

    def test_elle_secilen_cv_yenilemede_korunur(self) -> None:
        alan_cv.alan_cvleri_uret(["Veri Analizi", "Yazılım"])
        o = self._yer("Verici", "Veri Analisti Stajyeri")
        alan_cv.listeyi_hazirla()
        diger = next(k["pdf"] for k in config.load_profile()["alan_cvleri"] if k["alan"] == "Yazılım")
        db.update_opportunity(o["id"], {"custom_cv_path": diger})
        alan_cv.listeyi_hazirla()
        self.assertEqual(db.get_opportunity(o["id"])["custom_cv_path"], diger)



class SiteTest(Temel):
    def _yer(self, ad: str, **alan) -> dict:
        o, _ = db.upsert_opportunity({"company_name": ad, "title": "Veri Stajyeri", "source": "elle", "url": f"https://{ad.lower()}.example/ilan"})
        return db.update_opportunity(o["id"], alan) if alan else o

    def test_sekiz_sayfa_ayni_menuyu_tasir(self) -> None:
        import app as app_mod

        self.assertEqual([m["adres"] for m in app_mod.MENU], ["/", "/cv", "/profil", "/ilanlar", "/basvuru", "/basvurularim", "/baglantilar", "/tanitim"])
        for m in app_mod.MENU:
            yanit = self.istemci.get(m["adres"])
            self.assertEqual(yanit.status_code, 200, m["adres"])
            html = yanit.get_data(as_text=True)
            menu = html[html.index('<nav class="nav"'):html.index("</nav>")]
            self.assertEqual(re.findall(r'href="([^"]+)"', menu), [x["adres"] for x in app_mod.MENU])
            self.assertEqual(re.findall(r'data-tab="(\w+)" aria-current="page"', menu), [m["kod"]])
            self.assertEqual(html.count("<h1"), html.count('class="tab-panel') or 1)
            self.assertNotRegex(html, r"\d\. ?[Ss]ekme")

    def test_tanitim_dosyalari_ve_eski_rehber(self) -> None:
        yanit = self.istemci.get("/rehber")
        self.assertEqual((yanit.status_code, yanit.headers["Location"]), (302, "/tanitim"))
        for yol, kod in (("gorsel/masa.webp", 200), ("yazi/sg-latin.woff2", 200), ("gorsel/../index.html", 404), ("gorsel/%2e%2e/%2e%2e/app.py", 404), ("data/profil.json", 404)):
            yanit = self.istemci.get(f"/tanitim/{yol}")
            self.assertEqual(yanit.status_code, kod, yol)
            yanit.close()

    def test_onaysiz_mail_gitmez(self) -> None:
        config.save_settings({"smtp_user": "ogrenci@example.com", "smtp_password": "deneme"})
        yeni = self._yer("Yeni", selected_email="ik@yeni.example")
        giden = self._yer("Giden", status="gonderildi", sent_at="2026-12-01T10:00:00", basvuru_yolu="mail", selected_email="ik@giden.example")
        veri = {"to_email": "ik@yeni.example", "subject": "Konu", "body": "Metin"}
        with patch.object(mailer, "_smtp_deliver") as gonder:
            for ek in ({}, {"onay": "evet"}, {"onay": 1}, {"is_followup": True}, {"force_resend": True}):
                self.assertEqual(self.istemci.post(f"/api/opportunities/{yeni['id']}/send", json={**veri, **ek}).status_code, 400)
            self.assertEqual(self.istemci.post(f"/api/opportunities/{giden['id']}/send", json={**veri, "is_followup": True}).status_code, 400)
            # Hatırlatma, başvurulmamış yere onayla da gitmez
            self.assertEqual(self.istemci.post(f"/api/opportunities/{yeni['id']}/send", json={**veri, "is_followup": True, "onay": True}).status_code, 400)
            gonder.assert_not_called()
            self.assertTrue(self.istemci.post(f"/api/opportunities/{yeni['id']}/send", json={**veri, "onay": True}).get_json()["ok"])
            gonder.assert_called_once()

    def test_tek_yer_genel_cv_ile_eklenir(self) -> None:
        secilen, diger = self._yer("Secilen", selected_email="ik@secilen.example"), self._yer("Diger")
        self.assertFalse(self.istemci.post("/api/basvuru/hazirla", json={"id": 9999}).get_json()["ok"])
        yanit = self.istemci.post("/api/basvuru/hazirla", json={"id": secilen["id"]}).get_json()
        self.assertEqual((yanit["ok"], yanit["count"]), (True, 1))
        o = db.get_opportunity(secilen["id"])
        genel = config.load_profile()["master_cv_pdf"]
        self.assertTrue(genel and o["custom_cv_path"] == genel and (config.CV_DIR / genel).exists())
        self.assertTrue(o["draft_subject"] and o["draft_body"])
        self.assertFalse(db.get_opportunity(diger["id"])["basvuru"])
        liste = self.istemci.get("/api/basvuru").get_json()
        self.assertIn(genel, liste["cvs"])
        self.assertEqual([x["id"] for x in liste["items"]], [secilen["id"]])

    def test_tek_yer_ekleme_elle_yazilana_dokunmaz(self) -> None:
        elle = self._yer("Elle", basvuru={"puan": [40, 20, 20, 5]}, draft_subject="Benim konum", draft_body="Elle yazdım")
        giden = self._yer("Giden", status="gonderildi", sent_at="2026-12-20T10:00:00", draft_body="Gitti")
        yazili = self._yer("Yazili", status="taslak", draft_subject="Konum", draft_body="Düzelttim")
        for o in (elle, giden):
            self.assertEqual(self.istemci.post("/api/basvuru/hazirla", json={"id": o["id"]}).get_json()["count"], 0)
            self.assertEqual(db.get_opportunity(o["id"]), o)
        self.istemci.post("/api/basvuru/hazirla", json={"id": yazili["id"]})
        o = db.get_opportunity(yazili["id"])
        self.assertEqual((o["draft_subject"], o["draft_body"], o["status"]), ("Konum", "Düzelttim", "taslak"))
        self.assertTrue(o["basvuru"])

    def test_toplam_iki_ekranda_ayni(self) -> None:
        for i, (durum, tarih) in enumerate((("gonderildi", "2026-12-25T10:00:00"), ("red", "2026-12-02T10:00:00"), ("red", ""), ("mulakat", "2026-12-03T10:00:00"), ("yeni", ""))):
            self._yer(f"Yer{i}", status=durum, sent_at=tarih)
        stats = self.istemci.get("/api/bootstrap").get_json()["stats"]
        items = self.istemci.get("/api/applications").get_json()["items"]
        self.assertEqual((stats["sent_total"], len(items)), (3, 3))
        self.assertEqual(stats["replies"], 2)


if __name__ == "__main__":
    unittest.main()
