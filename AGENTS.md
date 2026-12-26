# Staj Radarı - Ajan Kullanım Yönergesi

Bu klasör sıfır kullanıcı bilgisiyle dağıtılmak üzere tasarlanmıştır.

## Temel kurallar
- Kullanıcı verileri yalnız `data/` klasöründe (SQLite veritabanı, profil JSON, CV dosyaları, `.eml` taslaklar) ve yerel `.env` dosyasında tutulur.
- Koda veya belgelere gerçek kişi adı, telefon, e-posta, CV içeriği veya şifre yazma.
- Başkasına paylaşmadan önce `python scripts/paketle.py` ile temiz zip oluştur (`data/`, `.env`, `.venv/`, `.git/` otomatik hariç tutulur).

- Yapay zekaya giden her metin `ai_helper.generate_text` içinden geçer; kişisel bilgi orada gizlenir. Kullanıcının adı CV'den tahmin edilmez, yalnız kendi kaydettiği ad (`ad_onayli`) kullanılır; o yoksa metin gönderilmez. Sağlayıcıya başka yoldan istek atma.
- Alan CV'sine kullanıcının vermediği araç, proje ya da sayı eklenmez (`alan_cv.py`).
- Şirketten gelen maili yalnız `src/yanit.py` yorumlar, sabit kurallarla; mail metnini yapay zekaya gönderme. Kural eklerken `tests/test_yanit.py` içine hem yakalaması hem yakalamaması gereken cümle ekle. Emin olunmayan mail "yanit" kalır. Posta kutusu hep salt okunur açılır.
- Gizlilik sözlerini (`templates/tanitim.html`, "Bilgilerin nereye gidiyor?") değiştiren her kod değişikliğinde o sayfayı ve README'yi de güncelle.
- Menü ve sayfa adresleri yalnız `app.py` içindeki `SAYFALAR` listesinden çıkar; her sayfa `templates/temel.html`i genişletir.
- Şirkete mail yalnız Başvur sayfasından (`static/basvuru.js`), kullanıcı "Evet, şimdi gönder" deyince gider. Sunucu `onay` bilgisi olmayan gönderme isteğini reddeder; bu korumayı kaldırma, başka gönderme yolu ekleme.
- İlandan, arama sonucundan ya da kullanıcının yapıştırdığı bağlantıdan gelen adres yalnız `src/ag.py` içindeki `sayfa_al` ile açılır; `requests.get` ile açma. Mail kutusuna yalnız `mailer._kutuyu_ac` ile bağlan (sunucunun kimliğini doğrular).
- Güvenlik kuralının sınaması `tests/test_guvenlik.py` içindedir. Programa yeni bir kök dosya ya da klasör eklersen `scripts/paketle.py` listesine de yaz, yoksa temiz zip'e girmez.

## Kullanıcıya yardım ederken
- `data/` klasörünü ve `.env` dosyasını açma, listeleme, içeriğini sohbete yazma. İçlerinde CV, başvuru listesi, anahtar ve mail şifresi var.
- Kullanıcı adına mail gönderme, `/api/opportunities/<id>/send` adresine istek atma. Maili kullanıcı Başvur sayfasından kendisi gönderir.
- Şifre, anahtar ya da kimlik numarası isteme. Kullanıcı bunları yalnız "Bağlantılar ve ayarlar" sayfasındaki kutulara yazar.
- Karşındaki büyük ihtimalle yazılım bilmiyor: Türkçe ve sade yaz, her seferinde tek adım söyle, dosya değiştirmeden ya da silmeden önce sor.

## Çalıştırma
- Yerel web arayüzü: `python app.py` (varsayılan adres `http://127.0.0.1:8765`)
- Testler: `python -m unittest discover -s tests`
