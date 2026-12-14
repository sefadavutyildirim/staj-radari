# Staj Radarı - Ajan Kullanım Yönergesi

Bu klasör sıfır kullanıcı bilgisiyle dağıtılmak üzere tasarlanmıştır.

## Temel kurallar
- Kullanıcı verileri yalnız `data/` klasöründe (SQLite veritabanı, profil JSON, CV dosyaları, `.eml` taslaklar) ve yerel `.env` dosyasında tutulur.
- Koda veya belgelere gerçek kişi adı, telefon, e-posta, CV içeriği veya şifre yazma.
- Başkasına paylaşmadan önce `python scripts/paketle.py` ile temiz zip oluştur (`data/`, `.env`, `.venv/`, `.git/` otomatik hariç tutulur).

## Çalıştırma
- Yerel web arayüzü: `python app.py` (varsayılan adres `http://127.0.0.1:8765`)
- Testler: `python -m unittest discover -s tests`
