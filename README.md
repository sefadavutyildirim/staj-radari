# Staj Radarı

Üniversite öğrencilerinin Türkiye'de (özellikle İstanbul ve teknopark ekosisteminde) hızlıca staj veya giriş seviyesi iş bulması için tasarlanmış, sıfır kullanıcı bilgisiyle gelen, tamamen yerel çalışan başvuru ve takip aracı.

## Neler Yapar?

1. **1. Sekme - Özgeçmiş (CV) Yükle ve Otomatik Ayrıştır:** Mevcut PDF, Word (`.docx`) veya TXT özgeçmişini sürükle-bırak ile yüklersin; ad, iletişim, okul, bölüm, hedef roller, yetkinlikler, projeler ve deneyimler 2. sekmeye otomatik aktarılır.
2. **2. Sekme - Harvard / Jake's Resume + Google XYZ CV Merkezi:**
   - CV'ni otomatik eleme sistemleri (ATS) ve **Google XYZ başarı formülü** (`[X sonucunu], [Y ölçütüyle], [Z yöntemiyle] başardım`) açısından denetler.
   - Onay kutulu iyileştirme önerileri sunar; onayladıklarını uygular ve tek sütun, 1 sayfalık profesyonel dosya adlı **hem PDF hem Word (`.docx`)** CV üretir.
   - İstersen tek genel CV kullan, istersen her şirket için ayrı **pozisyona özel CV** üret.
3. **3. Sekme - 5 Kanallı Ücretsiz İlan & Şirket Radarı:**
   - **LinkedIn (Canlı):** Türkçe ve İngilizce hedef rollerle doğrudan canlı ilan ve detay açıklaması çeker.
   - **Teknopark & Teknoloji Şirketleri:** Doğrudan İK başvurusu için İstanbul (Avrupa/Anadolu yakası öncelikli) teknoloji ve teknopark firmalarını listeler.
   - **Youthall & Techcareer:** Genç yetenek ve teknoloji staj ilanlarını doğrudan canlı çeker.
   - **Eleman.net & Yenibiriş:** Türkiye ilanlarını canlı tarar ve alakasız ilanları filtreler.
   - **Indeed / Uzaktan Global:** Global ve uzaktan fırsatları tarar.
   - Tüm ilanları profiline göre 1 ile 5 arası (TR/EN eş anlamlı sözlüğü ve ilçe/yaka bilgisiyle) puanlar.
4. **Ücretsiz Şirket İK / Info E-Posta Bulucu:** İlanı açan şirketin resmi web sitesini tespit eder; `staj@`, `ik@`, `kariyer@`, `hr@`, `info@`, `bilgi@` adreslerini çıkarır ve alan adının e-posta kabul ettiğini (MX kaydı) doğrular.
5. **Esnek Gönderim, Çok Kanallı Takip ve Mülakat Hazırlığı:**
   - **Şifresiz Taslak Kipi:** Her başvuru için ekinde PDF CV hazır `.eml` dosyası, tek tıkla Gmail Web / Outlook Web taslağı, kopyalama ve 250 karakterlik **LinkedIn kısa bağlantı notu** üretir.
   - **Doğrudan Gönderim ve Yanıt Takibi (İsteğe Bağlı):** Kendi e-posta uygulama şifreni girersen günlük spam koruması ile doğrudan gönderir ve gelen kutusundan (IMAP) yanıtları eşleştirir.
   - **Mülakat Hazırlığı:** Her şirket için adayın projelerine ve ilana özel 6 mülakat sorusu + STAR/XYZ cevap stratejisi + şirkete sorulacak 3 soru üretir.

6. **4. Sekme - Başvurularım:** Başvurduğun her yer tek listede ve kilitli durur. Formdan ya da ilan sitesinden başvurduklarını "Başvurdum" ile işaretlersin; Gmail taslağından gönderdiklerin ve gelen yanıtlar mail ayarı varsa kendiliğinden işlenir. Otomatik onaylar yanıt sayılmaz.
7. **Başvuru Sayfası (`/basvuru`):** Elle doğrulanmış yerleri uygunluk grubu, yaka ve uzaklığa göre sıralar. Her kartta gerekçe, risk, harita, düzenlenebilir mail ve eklenecek CV durur. Gönder ikinci onay ister; "Gmail'e taslak koy" CV ekli taslak bırakır. Tahmini adrese gönderim kapalıdır. Başvurulan yerler ayrı bölümde salt okunur durur; Gmail taslağından gönderilenler açılışta Gönderilenler klasöründen bulunup işlenir. Liste `opportunities.basvuru` alanından okunur, kişisel içerik yalnız `data/` içinde kalır.

---

## 3 Adımda Kurulum (Windows / Mac / Linux)

> Gereksinim: Bilgisayarında [Python 3.10+](https://www.python.org/downloads/) kurulu olmalıdır (Windows kurulumunda **"Add Python to PATH"** kutusunu işaretle).

### Windows
1. Bu depoyu yeşil **Code > Download ZIP** düğmesinden indir ve klasöre çıkar.
2. Klasördeki **`BASLAT.bat`** dosyasına çift tıkla.
3. İlk açılışta gerekli paketler otomatik kurulur ve tarayıcı `http://127.0.0.1:8765` adresinde kendiliğinden açılır.

### Mac / Linux
```bash
chmod +x baslat.sh
./baslat.sh
```

---

## Hangi Yapay Zeka İçin Nasıl API Anahtarı (Token) Alınır ve Sisteme Girilir?

> **Önemli:** Yapay zeka bağlantısı **zorunlu değildir**. Hiçbir anahtar girmeden de dahili ücretsiz Türkçe ayrıştırıcı ve şablon motoruyla tüm özellikler çalışır. Ancak aşağıdaki **ücretsiz** seçeneklerden birini 2 dakikada bağlarsan CV ayrıştırma, Google XYZ iyileştirme önerileri, şirkete özel e-postalar ve mülakat hazırlığı çok daha derin hale gelir.

| Sağlayıcı | Ücret Durumu | Hız / Kalite | Resmi Anahtar Alma Sayfası | Önerilen Model |
|---|---|---|---|---|
| **Google Gemini** *(Önerilen)* | Ücretsiz katman var | Çok yüksek, Türkçe çok iyi | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | `gemini-2.5-flash` |
| **Groq** | Ücretsiz katman var | Çok hızlı | [console.groq.com/keys](https://console.groq.com/keys) | `llama-3.3-70b-versatile` |
| **Ollama** | %100 Ücretsiz, internetsiz | Kendi bilgisayarında çalışır | [ollama.com/download](https://ollama.com/download) | `llama3.2` |
| **OpenAI** | Ücretli (kredi gerekir) | Çok yüksek | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) | `gpt-4o-mini` |

### 1. Google Gemini API Anahtarı Alma (Ücretsiz, 1 Dakika)
1. [Google AI Studio API Key sayfasına](https://aistudio.google.com/apikey) tıkla ve Google hesabınla giriş yap.
2. **"Create API key"** (API anahtarı oluştur) düğmesine bas.
3. Oluşan `AIza...` ile başlayan anahtarı kopyala.
4. Staj Radarı uygulamasında **1. Özgeçmiş (CV) Yükle** (veya **5. Gönderim & Paylaşım**) sekmesindeki **Yapay Zeka Sağlayıcısı** menüsünden **Google Gemini API** seç, anahtarı yapıştır ve **Kaydet**'e bas.

### 2. Groq API Anahtarı Alma (Ücretsiz, Çok Hızlı)
1. [Groq Console Keys sayfasına](https://console.groq.com/keys) tıkla ve ücretsiz hesapla giriş yap.
2. **"Create API Key"** düğmesine basıp bir ad ver (örn. `staj-radari`).
3. Oluşan `gsk_...` ile başlayan anahtarı kopyala.
4. Uygulamada sağlayıcıyı **Groq API** seç, anahtarı yapıştır ve **Kaydet**'e bas.

### 3. OpenAI API Anahtarı Alma (İsteğe Bağlı, Ücretli)
1. [OpenAI API Keys sayfasına](https://platform.openai.com/api-keys) giriş yap (hesapta bakiye gerekir).
2. **"Create new secret key"** düğmesine basıp oluşan `sk-...` anahtarını kopyala.
3. Uygulamada sağlayıcıyı **OpenAI API** seç, anahtarı yapıştır ve **Kaydet**'e bas.

### 4. Ollama ile Internetsiz, %100 Ücretsiz Kullanım
1. [ollama.com/download](https://ollama.com/download) adresinden Ollama'yı kur.
2. Terminalde `ollama run llama3.2` komutunu bir kez çalıştır.
3. Uygulamada sağlayıcıyı **Yerel Ollama** seç, adres olarak `http://127.0.0.1:11434` bırak ve **Kaydet**'e bas (API anahtarı gerekmez).

---

## E-Posta Doğrudan Gönderim ve Yanıt Takibi (İsteğe Bağlı)

Şifre vermek istemezsen hiçbir ayar yapmadan her şirket için ekinde PDF CV bulunan `.eml` taslağı indirebilir veya Gmail/Outlook Web'de tek tıkla taslak açabilirsin.

Kendi Gmail hesabından doğrudan göndermek ve gelen kutusundan yanıtları takip etmek istersen:
1. Google Hesabım > Güvenlik altından **2 Adımlı Doğrulama**'yı aç.
2. [Google Uygulama Şifreleri](https://myaccount.google.com/apppasswords) sayfasına git ve `"Staj Radarı"` adıyla 16 haneli şifre oluştur.
3. Uygulamada **5. Gönderim & Paylaşım** sekmesine e-posta adresini ve bu 16 haneli uygulama şifresini girip **Kendime Test E-Postası Gönder** ile doğrula.

---

## Gizlilik ve Arkadaşlarına Paylaşma

- Tüm kişisel bilgilerin, CV dosyaların, başvuru veritabanın ve anahtarların **yalnızca kendi bilgisayarındaki `data/` klasöründe** saklanır; hiçbir üçüncü parti sunucuya gönderilmez.
- Kullandıktan sonra klasörü arkadaşına göndermek istersen **`ARKADASA_GONDER_ZIP.bat`** dosyasına çift tıkla (veya 6. sekmeden **Temiz Zip İndir**'e bas). Senin CV, profil ve şifre dosyaların otomatik dışarıda bırakılarak tertemiz bir paylaşım zipi üretilir.

## Testleri Çalıştırma
```bash
python -m unittest discover -s tests -v
```
