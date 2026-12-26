"""Şirketten gelen mailin anlaşılması: cümle örnekleri ve sahte mail kutusuyla uçtan uca."""
from __future__ import annotations

import email.utils
import ssl
import time
import unittest
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from unittest.mock import patch

from src import ai_helper, config, db, mailer
from src.yanit import mail_metni, yeni_kisim, yorumla
from tests.test_rehber_alan import Temel

ORNEKLER = {
    "red": [
        "Merhaba Elif Hanım,\n\nBaşvurunuz için teşekkür ederiz. Değerlendirmelerimiz sonucunda başvurunuzu olumlu sonuçlandıramadığımızı üzülerek bildiririz. İlerleyen dönemlerde açılacak pozisyonlarda sizinle görüşmek isteriz.",
        "Merhaba,\nMaalesef şu an stajyer alımımız bulunmamaktadır.\nİyi çalışmalar",
        "2027 bahar dönemi staj kontenjanımız dolmuştur.",
        "Bu süreçte farklı bir adayla ilerleme kararı aldık.",
        "Süreçte sizinle devam edemeyeceğimizi belirtmek isteriz.",
        "Profiliniz aradığımız kriterlerle eşleşmemektedir.",
        "Staj başvurunuz kabul edilmemiştir.",
        "Görüşme için zaman ayırdığınız için teşekkür ederiz. Değerlendirme sonucunuz maalesef olumsuz.",
        "Şirketimizde zorunlu staj imkanı sunamıyoruz.",
        "Ekibimizde boş kontenjan kalmadı.",
        "Ön lisans öğrencilerini staja kabul edemiyoruz.",
        "Unfortunately we have decided to move forward with other candidates.",
        "At this time we are not hiring interns.",
    ],
    "mulakat": [
        "CV'ni inceledik. Seninle kısa bir online görüşme yapmak isteriz. Müsait olduğunuz bir saat var mı?",
        "Başvurunuz olumlu değerlendirildi, sizi mülakata davet ediyoruz.",
        "İK görüşmeniz 5 Ocak Salı 11:00 olarak planlanmıştır.",
        "Yarın 15.00 gibi telefonla konuşabilir miyiz?",
        "Maalesef bu hafta yoğunuz, haftaya salı görüşme yapabiliriz.",
        "Toplantı bağlantısı: https://teams.microsoft.com/l/meetup-join/abc",
        "We would like to invite you to an interview next week.",
    ],
    "teklif": [
        "Staj başvurunuz kabul edilmiştir. Belgelerinizi iletmenizi rica ederiz.",
        "Sizi 1 Şubat itibarıyla stajyer olarak aramızda görmekten mutluluk duyarız.",
        "Zorunlu stajınızı şirketimizde yapabilirsiniz.",
        "We are pleased to offer you an internship position.",
    ],
    "olumlu": ["Başvurunuz olumlu değerlendirildi."],
    "istek": ["Stajınız toplam kaç gün?", "Okulunuzdan alacağınız staj belgesini iletebilir misiniz?", "Ekteki formu doldurup bize iletin lütfen."],
    # Emin olunmayan mailde karar verilmez
    "yanit": [
        "CV'nizi ilgili ekibe ilettik, inceleyip size döneceğiz.",
        "Başvurunuzun olumsuz olması durumunda ayrıca bilgi verilmeyecektir.",
        "Uygun bulunan adaylar görüşmeye davet edilecektir.",
        "Başvurunuz uygun görülürse sizinle görüşme planlanacaktır.",
        "Stajyer alımımız şu an yok ama yine de sizinle tanışmak isteriz.",
        "Staj başvurunuzu web sitemizden yapabilirsiniz.",
        "Yıllık izindeyim, 4 Ocak'ta döneceğim.",
    ],
}
BENIM_MAILIM = "Merhaba Örnek Ekibi,\n\nSizinle 10 dakikalık kısa bir tanışma görüşmesi yapmaktan mutluluk duyarım."


class YorumTest(unittest.TestCase):
    def test_ornek_cumleler(self) -> None:
        for beklenen, metinler in ORNEKLER.items():
            for metin in metinler:
                with self.subTest(metin=metin):
                    self.assertEqual(yorumla(yeni_kisim(metin), BENIM_MAILIM)[0], beklenen)

    def test_otomatik_mailde_kabul_soylenmez(self) -> None:
        self.assertEqual(yorumla("Başvurunuz sistemimize kabul edilmiştir. Uygun görülmeniz halinde size ulaşacağız.", otomatik=True)[0], "otomatik")
        self.assertEqual(yorumla("Başvurunuzu inceledik ancak süreç olumsuz sonuçlanmıştır.", otomatik=True)[0], "red")

    def test_kendi_mailim_sirketin_sozu_sanilmaz(self) -> None:
        alinti = "> " + BENIM_MAILIM.replace("\n", "\n> ")
        for ek in (
            f"Elif Örnek <elif@example.com>, 21 Ara 2026 Pzt, 14:05 tarihinde şunu\nyazdı:\n\n{alinti}",
            f"21 Ara 2026 Pzt 14:05 tarihinde Elif Örnek <elif@example.com> şunu yazdı:\n\n{BENIM_MAILIM}",
            f"Kimden: Elif Örnek\nKonu: Staj\n\n{BENIM_MAILIM}",
            BENIM_MAILIM,
        ):
            self.assertEqual(yorumla(yeni_kisim(f"Teşekkürler, ilettim.\n\n{ek}"), BENIM_MAILIM), ("yanit", "Teşekkürler, ilettim."))
        altta = f"On Mon, Dec 21, 2026 at 2:05 PM Elif <elif@example.com> wrote:\n{alinti}\n\nMaalesef stajyer alamıyoruz."
        self.assertEqual(yorumla(yeni_kisim(altta), BENIM_MAILIM)[0], "red")

    def test_uzun_noktasiz_metin_programi_kilitlemez(self) -> None:
        bas = time.perf_counter()
        for metin in ("staj " * 60_000, "başvuru " * 30_000, "görüşme " * 30_000, "profil " * 30_000, "olumsuz " * 30_000, " " * 300_000 + "a", "a. " * 100_000):
            yorumla(yeni_kisim(metin))
        self.assertLess(time.perf_counter() - bas, 15)
        self.assertEqual(yorumla("bilgi " * 400 + "kontenjanımız dolmuştur")[0], "red")  # uzun metnin sonu da okunur

    def test_html_mail_okunur(self) -> None:
        m = EmailMessage()
        m.set_content(f"<style>p{{}}</style><p>Merhaba,</p><p>Kontenjanımız dolmuştur.</p><div class='gmail_quote'>{BENIM_MAILIM}</div>", subtype="html")
        self.assertEqual(yorumla(yeni_kisim(mail_metni(m)))[:2], ("red", "Kontenjanımız dolmuştur."))


class SahteKutu:
    """Gönderilenler ve gelen kutusu bellekte duran IMAP sunucusu. Okuma dışında bir şey istenirse hata verir."""

    gelen: list[EmailMessage] = []
    giden: list[EmailMessage] = []
    gelis = ""  # kutuya geliş zamanı, ör. "26-Dec-2026 10:00:00 +0300"
    okurken = None  # mailler okunurken olan biteni taklit eder

    def __init__(self, *_, **__) -> None:
        self.acik: list[EmailMessage] = []

    def __enter__(self):
        return self

    def __exit__(self, *_) -> None:
        pass

    def login(self, *_) -> None:
        pass

    def list(self):
        return "OK", [b'(\\HasNoChildren) "/" "INBOX"', b'(\\Sent) "/" "[Gmail]/Sent Mail"']

    def select(self, klasor: str, readonly: bool = False) -> None:
        assert readonly, "posta kutusu yalnız okunur açılmalı"
        self.acik = self.gelen if klasor == "INBOX" else self.giden

    def search(self, *_):
        return "OK", [b" ".join(str(i + 1).encode() for i in range(len(self.acik)))]

    def fetch(self, nolar: bytes, ne: str):
        assert "PEEK" in ne, "mail okundu diye işaretlenmemeli"
        if SahteKutu.okurken and "HEADER" not in ne:
            SahteKutu.okurken()
        bas = b" (INTERNALDATE \"%s\" X" % self.gelis.encode() if self.gelis else b" (X"
        ham = [(no, self.acik[int(no) - 1]) for no in nolar.split(b",")]
        return "OK", [x for no, m in ham for x in ((no + bas, m if isinstance(m, bytes) else m.as_bytes()), b")")]


def mail(kimden: str, kime: str, konu: str, metin: str, once: float = 1, **ek: str) -> EmailMessage:
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = kimden, kime, konu
    m["Date"] = email.utils.format_datetime(datetime.now(timezone.utc) - timedelta(hours=once))
    for k, v in ek.items():
        m[k.replace("_", "-")] = v
    m.set_content(metin)
    return m


class KutuTest(Temel):
    def setUp(self) -> None:
        super().setUp()
        config.save_settings({"smtp_user": "elif@example.com", "smtp_password": "deneme"})
        yama = patch.object(mailer.imaplib, "IMAP4_SSL", SahteKutu)
        yama.start()
        self.addCleanup(yama.stop)
        SahteKutu.gelen, SahteKutu.giden, SahteKutu.gelis, SahteKutu.okurken = [], [], "", None

    def _basvuru(self, ad: str, once: float = 48, **alan) -> dict:
        o, _ = db.upsert_opportunity({"company_name": ad, "title": "Stajyer"})
        gitti = (datetime.now() - timedelta(hours=once)).isoformat(timespec="seconds")
        return db.update_opportunity(o["id"], {"status": "gonderildi", "sent_at": gitti, "basvuru_yolu": "mail", "selected_email": f"ik@{ad.lower()}.example", "draft_body": BENIM_MAILIM, **alan})

    def _durum(self, o: dict) -> tuple[str, str]:
        y = db.get_opportunity(o["id"])
        return y["status"], y["yanitlar"][-1]["sonuc"] if y["yanitlar"] else ""

    def test_her_cevap_dogru_duruma_islenir(self) -> None:
        a, b, c, d, e = (self._basvuru(ad) for ad in ("Alfa", "Beta", "Gama", "Delta", "Epsilon"))
        SahteKutu.giden = [mail("elif@example.com", "ik@delta.example", "Staj", BENIM_MAILIM, 47, Message_ID="<d1@example.com>")]
        SahteKutu.gelen = [
            mail("İK <ik@alfa.example>", "elif@example.com", "Re: Staj", "Maalesef kontenjanımız dolmuştur."),
            mail("İK <ik@beta.example>", "elif@example.com", "Re: Staj", "Sizinle online görüşme yapmak isteriz."),
            mail("İK <ik@gama.example>", "elif@example.com", "Re: Staj", "Staj başvurunuz kabul edilmiştir."),
            mail("Can <can@holding.example>", "elif@example.com", "Staj hk.", "Stajınız kaç gün?", In_Reply_To="<d1@example.com>"),
            mail("Mail Delivery <mailer-daemon@googlemail.com>", "elif@example.com", "Delivery Status Notification (Failure)", "Address not found", X_Failed_Recipients="ik@epsilon.example"),
            mail("Yabancı <biri@baska.example>", "elif@example.com", "Re: Staj", "Maalesef kontenjanımız dolmuştur."),
        ]
        with patch.object(ai_helper, "generate_text", side_effect=AssertionError("mail yapay zekaya gitmemeli")):
            r = self.istemci.post("/api/applications/sync", json={}).get_json()
        self.assertEqual([self._durum(x) for x in (a, b, c, d, e)], [("red", "red"), ("mulakat", "mulakat"), ("teklif", "teklif"), ("yanit_geldi", "istek"), ("gonderildi", "ulasmadi")])
        self.assertEqual(r["changed"], 5)
        for parca in ("Gönderilenler: yeni başvuru yok.", "Gelenler: 5 yeni dönüş", "Alfa: olumsuz", "Gama: kabul"):
            self.assertIn(parca, r["message"])
        self.assertEqual(db.get_dashboard_stats()["replies"], 4)
        self.assertEqual(self.istemci.post("/api/applications/sync", json={}).get_json()["changed"], 0)

    def test_sonraki_cevap_da_gorulur(self) -> None:
        o = self._basvuru("Alfa")
        SahteKutu.gelen = [mail("ik@alfa.example", "elif@example.com", "Re: Staj", "Maalesef olumlu dönüş yapamıyoruz.", 1), mail("ik@alfa.example", "elif@example.com", "Re: Staj", "Sizi mülakata davet ediyoruz.", 20)]
        mailer.check_imap_replies()
        self.assertEqual(self._durum(o)[0], "red")  # kutudaki sıra ters olsa da son söz geçerli
        b = self._basvuru("Beta")
        SahteKutu.gelen = [mail("ik@beta.example", "elif@example.com", "Re: Staj", "Sizi mülakata davet ediyoruz.", 20)]
        mailer.check_imap_replies()
        SahteKutu.gelen.append(mail("ik@beta.example", "elif@example.com", "Re: Staj", "Belgeler ulaştı, teşekkürler.", 1))
        mailer.check_imap_replies()
        self.assertEqual(self._durum(b), ("mulakat", "yanit"))  # sıradan mail, daveti silmez

    def test_elle_verilen_karar_ezilmez(self) -> None:
        o = self._basvuru("Alfa")
        SahteKutu.gelen = [mail("ik@alfa.example", "elif@example.com", "Re: Staj", "Kontenjanımız dolmuştur.", 5)]
        self.istemci.patch(f"/api/opportunities/{o['id']}", json={"status": "teklif"})
        mailer.check_imap_replies()
        self.assertEqual(self._durum(o), ("teklif", "red"))  # cevap görünür, durum senin dediğin
        eski = self._basvuru("Beta", status="mulakat")  # bu özellikten önce elle işaretlenmiş
        SahteKutu.gelen = [mail("ik@beta.example", "elif@example.com", "Re: Staj", "Kontenjanımız dolmuştur.", 5)]
        mailer.check_imap_replies()
        self.assertEqual(self._durum(eski)[0], "mulakat")

    def test_bozuk_mail_otekileri_durdurmaz(self) -> None:
        a, b, c = (self._basvuru(ad) for ad in ("Alfa", "Beta", "Gama"))
        simdi = email.utils.format_datetime(datetime.now(timezone.utc)).encode()
        ham = lambda kimden, tarih, ek=b"", govde=b"x": b"From: " + kimden + b"\r\nTo: elif@example.com\r\nSubject: Re: Staj\r\nDate: " + tarih + b"\r\n" + ek + b"\r\n" + govde
        SahteKutu.gelen = [
            *(ham(b"biri@baska.example", t) for t in (b"Thu, 01 Jan 1970 00:00:00 +0000", b"Fri, 31 Dec 9999 23:59:59 -1200", b"Mon, 01 Jan 3500 00:00:00 +0000", b"dun", b"")),
            *(ham(k, simdi) for k in (b"<", b'"', b"a@", b'"a"@', b"(" * 3000, b"", b"=?utf-7?q?+2D0-?= <a@b.example>")),
            ham(b"ik@beta.example", simdi, b"Content-Type: text/plain; charset=utf-7\r\n", b"+2D0-"),
            ham(b"ik@gama.example", simdi, b"Content-Type: text/plain; charset=yok-boyle\r\n", b"Kontenjan yok"),
            mail("ik@alfa.example", "elif@example.com", "Re: Staj", "Maalesef kontenjanımız dolmuştur."),
        ]
        r = mailer.check_imap_replies()
        self.assertTrue(r["ok"], r["message"])
        self.assertEqual(self._durum(a), ("red", "red"))
        self.assertEqual([self._durum(x)[0] for x in (b, c)], ["yanit_geldi", "red"])  # içi okunamayan mail de görünür

    def test_cok_mailde_eski_karar_geri_gelmez(self) -> None:
        o = self._basvuru("Alfa")
        metinler = ["Kontenjanımız dolmuştur.", "Sizi mülakata davet ediyoruz."] + ["Belgeler ulaştı, teşekkürler."] * 12
        SahteKutu.gelen = [mail("ik@alfa.example", "elif@example.com", f"Re: Staj {i}", m, 40 - i) for i, m in enumerate(metinler)]
        self.assertEqual(mailer.check_imap_replies()["matched"], 14)
        self.assertEqual(self._durum(o)[0], "mulakat")
        self.assertEqual(mailer.check_imap_replies()["matched"], 0)
        self.assertEqual(self._durum(o)[0], "mulakat")

    def test_okurken_secilen_durum_ezilmez(self) -> None:
        o = self._basvuru("Alfa")
        SahteKutu.gelen = [mail("ik@alfa.example", "elif@example.com", "Re: Staj", "Kontenjanımız dolmuştur.", 5)]
        SahteKutu.okurken = lambda: self.istemci.patch(f"/api/opportunities/{o['id']}", json={"status": "teklif"})
        mailer.check_imap_replies()
        self.assertEqual(self._durum(o), ("teklif", "red"))
        self.assertTrue(db.get_opportunity(o["id"])["durum_at"])

    def test_tarihi_ileride_mail_gelis_zamaniyla_islenir(self) -> None:
        o = self._basvuru("Alfa")
        SahteKutu.gelis = (datetime.now().astimezone() - timedelta(hours=5)).strftime("%d-%b-%Y %H:%M:%S %z")
        SahteKutu.gelen = [mail("ik@alfa.example", "elif@example.com", "Re: Staj", "Kontenjanımız dolmuştur.", -9000)]
        self.istemci.patch(f"/api/opportunities/{o['id']}", json={"status": "teklif"})
        mailer.check_imap_replies()
        self.assertEqual(self._durum(o), ("teklif", "red"))
        self.assertLess(db.get_opportunity(o["id"])["yanitlar"][0]["zaman"], datetime.now().isoformat())

    def test_hangi_sirket_belirsizse_durum_degismez(self) -> None:
        ret = "Kontenjanımız dolmuştur."
        a, b = self._basvuru("Alfa", selected_email="ik@teknokent.example"), self._basvuru("Beta", selected_email="info@teknokent.example")
        SahteKutu.gelen = [mail("ik@teknokent.example", "elif@example.com", "Re: Staj", ret)]
        mailer.check_imap_replies()
        self.assertEqual([self._durum(a), self._durum(b)], [("red", "red"), ("gonderildi", "")])
        c, e = self._basvuru("Gama", selected_email="ik@park.example"), self._basvuru("Delta", selected_email="info@park.example")
        y = self._basvuru("Yapı Kurgu")
        i = self._basvuru("Işık Kurgu")
        SahteKutu.gelen = [
            mail("can@park.example", "elif@example.com", "Re: Staj", ret),
            mail("Yapı Kurgu Yayınları <iletisim@yayin.example>", "elif@example.com", "Re: Staj", ret),
            mail("IŞIK KURGU İnsan Kaynakları <no-reply@basvuru.example>", "elif@example.com", "Staj başvurunuz", ret),
        ]
        mailer.check_imap_replies()
        self.assertEqual([self._durum(x) for x in (c, e, y)], [("yanit_geldi", "yanit")] * 3)
        self.assertEqual(self._durum(i), ("red", "red"))

    def test_sifre_kimligi_dogrulanmayan_sunucuya_gitmez(self) -> None:
        self._basvuru("Alfa")
        o, _ = db.upsert_opportunity({"company_name": "Beta", "title": "Stajyer"})
        db.update_opportunity(o["id"], {"status": "taslak", "selected_email": "ik@beta.example", "draft_subject": "Staj"})
        cv = config.DATA_DIR / "cv.pdf"
        cv.write_bytes(b"%PDF-1.4")
        for is_ in (mailer.check_imap_replies, mailer.sync_sent_from_mailbox, lambda: mailer.save_mailbox_draft("ik@beta.example", "Staj", "Merhaba", str(cv))):
            with patch.object(mailer.imaplib, "IMAP4_SSL", side_effect=ssl.SSLCertVerificationError("self-signed")) as ac:
                sonuc = is_()
            ayar = ac.call_args.kwargs["ssl_context"]
            self.assertEqual((ayar.verify_mode, ayar.check_hostname), (ssl.CERT_REQUIRED, True))
            self.assertFalse(sonuc["ok"])
            self.assertIn("şifren gönderilmedi", sonuc["message"])

    def test_ilgilenmiyorum_suzgeci(self) -> None:
        self._basvuru("Alfa", status="red")
        o, _ = db.upsert_opportunity({"company_name": "Beta", "title": "Stajyer"})
        db.update_opportunity(o["id"], {"status": "red"})
        r = self.istemci.get("/api/opportunities?status=ilgilenmiyorum").get_json()
        self.assertEqual([x["company_name"] for x in r["items"]], ["Beta"])


if __name__ == "__main__":
    unittest.main()
