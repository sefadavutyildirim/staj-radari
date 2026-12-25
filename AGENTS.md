# Staj Radarı - Ajan Kullanım Yönergesi

Bu klasör sıfır kullanıcı bilgisiyle dağıtılmak üzere tasarlanmıştır.

## Temel kurallar
- Kullanıcı verileri yalnız `data/` klasöründe (SQLite veritabanı, profil JSON, CV dosyaları, `.eml` taslaklar) ve yerel `.env` dosyasında tutulur.
- Koda veya belgelere gerçek kişi adı, telefon, e-posta, CV içeriği veya şifre yazma.
- Başkasına paylaşmadan önce `python scripts/paketle.py` ile temiz zip oluştur (`data/`, `.env`, `.venv/`, `.git/` otomatik hariç tutulur).

- Yapay zekaya giden her metin `ai_helper.generate_text` içinden geçer; kişisel bilgi orada gizlenir. Kullanıcının adı CV'den tahmin edilmez, yalnız kendi kaydettiği ad (`ad_onayli`) kullanılır; o yoksa metin gönderilmez. Sağlayıcıya başka yoldan istek atma.
- Alan CV'sine kullanıcının vermediği araç, proje ya da sayı eklenmez (`alan_cv.py`).
- Rehberdeki (`templates/rehber.html`) gizlilik sözlerini değiştiren her kod değişikliğinde rehberi ve README'yi de güncelle.

## Çalıştırma
- Yerel web arayüzü: `python app.py` (varsayılan adres `http://127.0.0.1:8765`)
- Testler: `python -m unittest discover -s tests`
