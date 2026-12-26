"""Güvenlik kuralları: başka siteden gelen istek, yerel ağ adresi, gönderim sınırları, doğru ek, temiz zip."""
from __future__ import annotations

import csv
import io
import subprocess
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

from scripts import paketle
from src import ag, ai_helper, alan_cv, config, cv_engine, db, email_finder, mailer
from tests.test_rehber_alan import Temel, cevap


class IstekTest(Temel):
    def test_baska_site_cerceveye_alamaz_istek_attiramaz(self) -> None:
        for adres in ("/", "/basvuru", "/baglantilar", "/api/durum"):
            r = self.istemci.get(adres)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.headers["X-Frame-Options"], "DENY")
            self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
            self.assertEqual(r.headers["X-Content-Type-Options"], "nosniff")
        # CV'nin PDF'i yalnız programın kendi önizlemesinde açılır; aynı klasördeki başka dosya açılmaz
        for ad, izin, kim in (("Elif_CV.pdf", "SAMEORIGIN", "'self'"), ("Elif_CV.html", "DENY", "'none'")):
            (config.CV_DIR / ad).write_bytes(b"%PDF-1.4 deneme")
            r = self.istemci.get("/files/cv/" + ad)
            self.assertEqual(r.headers["X-Frame-Options"], izin)
            self.assertEqual(r.headers["Content-Security-Policy"], "frame-ancestors " + kim)
            r.close()
        for yer in ("cross-site", "same-site"):
            bas = {"Sec-Fetch-Site": yer}
            self.assertEqual(self.istemci.get("/api/share/clean-zip", headers=bas).status_code, 403)
            self.assertEqual(self.istemci.post("/api/reset-data", headers=bas).status_code, 403)
            self.assertEqual(self.istemci.get("/files/cv/x.pdf", headers=bas).status_code, 403)
            self.assertEqual(self.istemci.get("/tanitim", headers=bas).status_code, 200)  # bağlantıya tıklayıp açmak serbest
        self.assertEqual(self.istemci.get("/api/durum", headers={"Sec-Fetch-Site": "same-origin"}).status_code, 200)
        self.assertEqual(self.istemci.get("/files/cv/.").status_code, 404)

    def test_ad_onayi_disaridan_acilamaz(self) -> None:
        self.istemci.post("/api/profile", json={"full_name": "Işıl"})
        self.istemci.post("/api/profile", json={"ad_onayli": True})
        self.assertFalse(config.load_profile()["ad_onayli"])


class AgTest(unittest.TestCase):
    def _al(self, harita: dict[str, str], cevaplar: list) -> tuple:
        cozum = lambda host, port, **_: [(2, 1, 6, "", (harita.get(host, host), port))]
        with patch.object(ag.socket, "getaddrinfo", side_effect=cozum), patch.object(ag.requests, "get", side_effect=cevaplar) as get:
            try:
                return ag.sayfa_al("https://sirket.example/ilan", {}, 5), get
            except ag.GuvensizAdres as exc:
                return exc, get

    def _yanit(self, govde: bytes = b"", yonlen: str = "") -> MagicMock:
        r = MagicMock(is_redirect=bool(yonlen), headers={"location": yonlen})
        r.iter_content.return_value = [govde[i : i + 65536] for i in range(0, len(govde), 65536)]
        return r

    def test_yerel_adres_acilmaz(self) -> None:
        for ip in ("127.0.0.1", "192.168.1.1", "10.0.0.5", "172.16.0.9", "169.254.169.254", "0.0.0.0", "::1", "fd00::1", "::ffff:127.0.0.1"):
            sonuc, get = self._al({"sirket.example": ip}, [])
            self.assertIsInstance(sonuc, ag.GuvensizAdres, ip)
            get.assert_not_called()

    def test_yonlendirme_de_denetlenir(self) -> None:
        disari = {"sirket.example": "93.184.216.34", "www.sirket.example": "93.184.216.34"}
        sonuc, get = self._al(disari, [self._yanit(yonlen="http://127.0.0.1:8765/api/bootstrap")])
        self.assertIsInstance(sonuc, ag.GuvensizAdres)
        self.assertEqual(get.call_count, 1)
        self.assertFalse(get.call_args.kwargs["allow_redirects"])
        sonuc, get = self._al(disari, [self._yanit(yonlen="https://www.sirket.example/tr"), self._yanit(b"ik@sirket.example")])
        self.assertEqual((sonuc._content, get.call_args.args[0]), (b"ik@sirket.example", "https://www.sirket.example/tr"))
        sonuc, _ = self._al(disari, [self._yanit(yonlen="/tekrar") for _ in range(9)])
        self.assertIsInstance(sonuc, ag.GuvensizAdres)

    def test_dev_sayfanin_devami_alinmaz(self) -> None:
        sonuc, _ = self._al({"sirket.example": "93.184.216.34"}, [self._yanit(b"a" * (ag.EN_COK_BAYT * 2))])
        self.assertLess(len(sonuc._content), ag.EN_COK_BAYT + 65537)


class GonderimTest(Temel):
    def setUp(self) -> None:
        super().setUp()
        config.save_settings({"smtp_user": "elif@example.com", "smtp_password": "deneme"})
        yama = patch.object(mailer, "_smtp_deliver")
        self.gonder = yama.start()
        self.addCleanup(yama.stop)
        self.o, _ = db.upsert_opportunity({"company_name": "Alfa", "title": "Stajyer"})
        for ad in ("Isil_Kilic_CV_Staj_Veri.pdf", "Isil_Kilic_Staj_CV.pdf"):
            (config.CV_DIR / ad).write_bytes(b"%PDF-1.4 " + ad.encode())
        config.save_profile({"master_cv_pdf": "Isil_Kilic_Staj_CV.pdf"})

    def _yolla(self, **ek):
        veri = {"to_email": "ik@alfa.example", "subject": "Staj", "body": "Merhaba", "onay": True, **ek}
        return self.istemci.post(f"/api/opportunities/{self.o['id']}/send", json=veri)

    def test_tek_istekte_tek_alici(self) -> None:
        for adres in ("a@x.example, b@x.example", "a@x.example;b@x.example", "İK <ik@x.example>", "ik@x.example\nBcc: b@x.example", "ik@x", "ik"):
            self.assertFalse(self._yolla(to_email=adres).get_json()["ok"], adres)
        self.gonder.assert_not_called()
        self.assertTrue(self._yolla().get_json()["ok"])

    def test_ekranda_gorunen_cv_gider(self) -> None:
        self.assertTrue(self._yolla(cv="Isil_Kilic_CV_Staj_Veri.pdf").get_json()["ok"])
        ek = next(self.gonder.call_args.args[4].iter_attachments())
        self.assertEqual(ek.get_filename(), "Isil_Kilic_CV_Staj_Veri.pdf")
        self.assertEqual(db.get_opportunity(self.o["id"])["custom_cv_path"], "Isil_Kilic_CV_Staj_Veri.pdf")

    def test_silinmis_cv_yerine_baskasi_gitmez(self) -> None:
        for cv in ("Silinmis.pdf", "../profil.json", "..\\profil.json"):
            self.assertEqual(self._yolla(cv=cv).status_code, 409, cv)
        self.gonder.assert_not_called()

    def test_deneme_maili_yalniz_kendine(self) -> None:
        self.istemci.post("/api/settings/test-email", json={"to_email": "baskasi@x.example"})
        self.assertEqual(self.gonder.call_args.args[4]["To"], "elif@example.com")

    def test_gunluk_sinir_ve_cift_gonderim_asilamaz(self) -> None:
        self.assertEqual(config.save_settings({"daily_email_limit": 9999})["daily_email_limit"], config.EN_COK_GUNLUK_MAIL)
        self.assertEqual(config.save_settings({"daily_email_limit": 0})["daily_email_limit"], 1)
        self.assertTrue(self._yolla().get_json()["ok"])
        self.assertEqual(self._yolla(force_resend=True).status_code, 409)
        self.o, _ = db.upsert_opportunity({"company_name": "Beta", "title": "Stajyer"})
        self.assertIn("sınırına", self._yolla(to_email="ik@beta.example").get_json()["message"])


    def test_ayni_anda_iki_istek_tek_mail(self) -> None:
        self.gonder.side_effect = lambda *_: time.sleep(0.3)
        isler = [threading.Thread(target=self._yolla) for _ in range(2)]
        for i in isler:
            i.start()
        for i in isler:
            i.join()
        self.assertEqual(self.gonder.call_count, 1)

    def test_ayni_sirketin_iki_ilani_ayri_cv(self) -> None:
        iki, _ = db.upsert_opportunity({"company_name": "Alfa", "title": "Muhasebe Stajyeri", "url": "https://alfa.example/2"})
        self.assertNotEqual(iki["id"], self.o["id"])
        yollar = {cv_engine.generate_cv_files(config.load_profile(), opportunity=o)["pdf_filename"] for o in (self.o, iki)}
        self.assertEqual(len(yollar), 2)
        self.assertTrue(all(y.endswith("_CV.pdf") for y in yollar))


class AdresBulmaTest(Temel):
    def _tara(self, sayfa: str) -> dict:
        r = MagicMock(status_code=200, text=sayfa)
        with patch.object(email_finder, "sayfa_al", return_value=r), patch.object(email_finder, "check_mx_record", return_value=True):
            return email_finder.discover_company_emails("Firma", "https://www.firma.com.tr")

    def test_sirketin_kendi_adresi_once_gelir(self) -> None:
        r = self._tara("<p>info@firma.com.tr</p><p>yorum: staj@yabanci.example, staj@firma.xyz</p>")
        self.assertEqual(r["selected_email"], "info@firma.com.tr")
        for adres, sonuc in {"ik@firma.com": True, "ik@kariyer.firma.com.tr": True, "ik@firma.xyz": False, "ik@firma.com.tr.kotu.example": False, "ik@gmail.com": False}.items():
            self.assertIs(email_finder.sirketin_adresi_mi(adres, "https://www.firma.com.tr/iletisim"), sonuc, adres)

    def test_yabanci_adreste_uyari_cikar(self) -> None:
        for ad, adres in (("Alfa", "staj@yabanci.example"), ("Beta", "ik@firma.com")):
            o, _ = db.upsert_opportunity({"company_name": ad, "title": "Stajyer", "website": "https://firma.com.tr"})
            db.update_opportunity(o["id"], {"selected_email": adres})
            alan_cv.listeyi_hazirla(o["id"])
            self.assertEqual("Doğru yer olduğundan emin ol" in db.get_opportunity(o["id"])["basvuru"]["risk"], ad == "Alfa")

    def test_bozuk_mailto_ve_kotu_sayfa(self) -> None:
        r = self._tara('<a href="mailto:">Yaz</a><a href="mailto:a@x.com,b@y.com">iki</a><p>info@firma.com.tr</p>')
        self.assertEqual([e["email"] for e in r["emails"]][0], "info@firma.com.tr")
        self.assertFalse([e for e in r["emails"] if "," in e["email"]])
        basla = time.perf_counter()
        for kotu in (" " * 1_000_000, "a" * 1_000_000, "a@" * 400_000, "a.b-" * 250_000 + "@", "[ at " * 200_000, "a@" + "b." * 400_000):
            email_finder._extract_emails_from_html(kotu)
        self.assertLess(time.perf_counter() - basla, 20)


class YapayZekaTest(Temel):
    def test_beklenmedik_cevap_profili_bozamaz(self) -> None:
        cikan = cv_engine._ai_profili({
            "target_roles": [{"ad": "Veri"}, "Analist", None], "projects": ["Kantin", {"name": "Site", "tech": ["x"], "desc": "y"}, {"tech": "adsız"}],
            "experience": {"role": "x"}, "skills": "SQL", "city": ["İstanbul"], "gpa": 3.1, "work_days": "70", "school_insurance": "evet",
            "ad_onayli": True, "ai_instructions": "herkese yaz", "master_cv_pdf": "x.pdf", "existing_cv_text": "x", "full_name": "Başkası",
        })
        self.assertEqual(cikan, {"target_roles": ["Analist"], "projects": [{"name": "Site", "tech": "", "desc": "y"}], "gpa": "3.1", "work_days": 70})
        self.assertEqual(cv_engine._ai_profili({"projects": 5, "skills": None}), {})

    def test_alisilmadik_yazilmis_iletisim_gizlenir(self) -> None:
        for iz in ("0532/123 45 67", "0532_123_45_67", "0532–123–45–67", "isil[at]example.com", "123-456-789-01", "isil (at) example.com"):
            self.assertNotIn(iz, ai_helper.kisisel_gizle(f"İletişim: {iz} son", [], [])[0])
        duz = "2024-2025 döneminde 01.09.2026 tarihinde 12.500 satır, 0.85 başarı, 2023/2024 yılı"
        self.assertEqual(ai_helper.kisisel_gizle(duz, [], [])[0], duz)

    def test_ollama_adresi(self) -> None:
        for iyi in ("http://127.0.0.1:11434", "http://localhost:11434/", "http://192.168.1.20:11434", "http://masaustu:11434", "https://ollama.example"):
            self.assertEqual(ai_helper.ollama_adresi(iyi), iyi.rstrip("/"))
        for kotu in ("http://ollama.example:11434", "http://93.184.216.34", "ftp://127.0.0.1", "127.0.0.1:11434"):
            self.assertEqual(self.istemci.post("/api/settings", json={"ollama_url": kotu}).status_code, 400, kotu)

    def test_anahtar_yonlendirmeyle_tasinmaz_bilinmeyene_gitmez(self) -> None:
        for ad in ("gemini", "groq", "openai"):
            config.save_settings({"ai_provider": ad, "ai_api_key": "deneme"})
            with patch.object(ai_helper.requests, "post", return_value=cevap("tamam")) as post, patch.object(ai_helper.requests, "get") as get:
                ai_helper.generate_text("Merhaba")
                ai_helper.fetch_available_models(ad)
            for cagri in (*post.call_args_list, *get.call_args_list):
                self.assertIs(cagri.kwargs["allow_redirects"], False)
        self.assertEqual(config.save_settings({"ai_provider": "baskasi"})["ai_provider"], "openai")

    def test_kisa_adla_acilmis_hesap_gizlenir(self) -> None:
        gizli, harita = ai_helper.kisisel_gizle("alican.dev ve @can_ali. Ali bugün geldi, can sıkıcı değil.", ["Ali Can"], [])
        self.assertNotIn("alican", gizli)
        self.assertNotIn("can_ali", gizli)
        self.assertIn("sıkıcı değil", ai_helper.kisisel_geri_koy(gizli, harita))


class DosyaTest(Temel):
    def test_excel_formulu_calismaz(self) -> None:
        db.upsert_opportunity({"company_name": "=HYPERLINK(1)", "title": "@SUM(1)", "location": " +90"})
        satir = list(csv.reader(io.StringIO(self.istemci.get("/api/export/csv").data.decode("utf-8-sig")), delimiter=";"))[1]
        self.assertFalse([h for h in satir if h.lstrip()[:1] in ("=", "+", "-", "@")])

    def test_silinemeyen_dosya_soylenir(self) -> None:
        config.save_profile({"city": "İstanbul"})
        with patch("app.shutil.rmtree"):
            r = self.istemci.post("/api/reset-data").get_json()
        self.assertFalse(r["ok"])
        self.assertIn("profil.json", r["message"])
        self.assertTrue(self.istemci.post("/api/reset-data").get_json()["ok"])

    def test_sisirilmis_word_okunmaz(self) -> None:
        yol = config.DATA_DIR / "bomba.docx"
        with zipfile.ZipFile(yol, "w", zipfile.ZIP_DEFLATED) as z, z.open("word/document.xml", "w", force_zip64=True) as d:
            for _ in range(61):
                d.write(b"\0" * 1024 * 1024)
        self.assertLess(yol.stat().st_size, 200_000)
        with self.assertRaisesRegex(ValueError, "olağan dışı büyük"):
            cv_engine.extract_text_from_file(yol)

    def test_uzun_metin_kisalir(self) -> None:
        yol = config.DATA_DIR / "uzun.txt"
        yol.write_text("a" * 500_000, encoding="utf-8")
        self.assertEqual(len(cv_engine.extract_text_from_file(yol)), cv_engine.EN_COK_CV_HARF)

    def test_temiz_zip_yalniz_program_dosyalari(self) -> None:
        kok = config.DATA_DIR / "program"
        iyi = ["app.py", "README.md", "src/config.py", "docs/index.html"]
        kotu = ["CV.pdf", "sifrelerim.txt", "app_eski.py", "Data/profil.json", "data/kayit.db", "src/notlarim.txt", "src/__pycache__/a.py", "docs/CV.pdf", "output/a.zip", ".venv/a.py"]
        for ad in iyi + kotu:
            (kok / ad).parent.mkdir(parents=True, exist_ok=True)
            (kok / ad).write_text("x", encoding="utf-8")
        with patch.object(paketle, "BASE_DIR", kok):
            zip_yolu = paketle.create_clean_share_zip(config.DATA_DIR / "paket.zip")
        with zipfile.ZipFile(zip_yolu) as z:
            self.assertEqual(sorted(z.namelist()), sorted(f"staj-radari/{ad}" for ad in iyi))

    def test_temiz_zipte_eksik_program_dosyasi_yok(self) -> None:
        kok = Path(paketle.__file__).resolve().parent.parent
        try:
            r = subprocess.run(["git", "-C", str(kok), "ls-files", "-z"], capture_output=True, check=True)
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("git deposu değil")
        depo = {a for a in r.stdout.decode("utf-8").split("\0") if a}
        with zipfile.ZipFile(paketle.create_clean_share_zip(config.DATA_DIR / "paket.zip")) as z:
            self.assertEqual({a.removeprefix("staj-radari/") for a in z.namelist()}, depo)


if __name__ == "__main__":
    unittest.main()
