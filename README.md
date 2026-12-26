# Staj Radarı

Üniversite öğrencilerinin Türkiye'de (özellikle İstanbul ve teknopark ekosisteminde) hızlıca staj veya giriş seviyesi iş bulması için tasarlanmış, sıfır kullanıcı bilgisiyle gelen, tamamen yerel çalışan başvuru ve takip aracı.

## Neler Yapar?

Program tarayıcıda tek menülü bir site gibi açılır. Menü her sayfada solda (telefonda üstte) aynı yerde durur:

| Sayfa | Adres | Ne için |
|---|---|---|
| Özet | `/` | Sıradaki iş, sayılar, yanıt gelenler, hatırlatma yazılacaklar |
| CV yükle | `/cv` | PDF, Word ya da TXT CV'yi vermek |
| Bilgilerim ve CV'lerim | `/profil` | Bilgileri düzeltmek, genel CV ve alan CV'lerini çıkarmak |
| İlanlar | `/ilanlar` | Tarama yapmak, mail adresi bulmak |
| Başvur | `/basvuru` | Maili okuyup göndermek. Mail yalnız buradan gider ve önce sorulur |
| Başvurularım | `/basvurularim` | Durum, yanıt ve hatırlatma takibi |
| Bağlantılar ve ayarlar | `/baglantilar` | Yapay zeka anahtarı, mail şifresi, ilk komutlar, temiz zip, silme |
| Tanıtım | `/tanitim` | Altı adım, bilgilerin nereye gittiği, sık sorulanlar |

1. **CV yükle:** Mevcut PDF, Word (`.docx`) veya TXT özgeçmişini sürükle-bırak ile yüklersin; iletişim, okul, bölüm, hedef roller, yetkinlikler, projeler ve deneyimler "Bilgilerim ve CV'lerim" sayfasındaki forma otomatik aktarılır.
2. **Bilgilerim ve CV'lerim (Harvard / Jake's Resume + Google XYZ):**
   - CV'ni otomatik eleme sistemleri (ATS) ve **Google XYZ başarı formülü** (`[X sonucunu], [Y ölçütüyle], [Z yöntemiyle] başardım`) açısından denetler.
   - Onay kutulu iyileştirme önerileri sunar; onayladıklarını uygular ve tek sütun, 1 sayfalık profesyonel dosya adlı **hem PDF hem Word (`.docx`)** CV üretir.
   - İstersen tek genel CV kullan, istersen her şirket için ayrı **pozisyona özel CV** üret.
   - **Alanına göre ayrı CV'ler:** En çok 5 alan yaz (örneğin Veri Analizi, Yazılım); her biri için o alana uyan proje ve araçların başa geldiği ayrı PDF ve Word çıkar. Yalnız başlık ve özet yazılır, CV'nde olmayan bir şey eklenmez. Özeti düzeltip dosyayı yenileyebilirsin.
3. **İlanlar (5 kanallı ücretsiz tarama):**
   - **LinkedIn (Canlı):** Türkçe ve İngilizce hedef rollerle doğrudan canlı ilan ve detay açıklaması çeker.
   - **Teknopark & Teknoloji Şirketleri:** Doğrudan İK başvurusu için İstanbul (Avrupa/Anadolu yakası öncelikli) teknoloji ve teknopark firmalarını listeler.
   - **Youthall & Techcareer:** Genç yetenek ve teknoloji staj ilanlarını doğrudan canlı çeker.
   - **Eleman.net & Yenibiriş:** Türkiye ilanlarını canlı tarar ve alakasız ilanları filtreler.
   - **Indeed / Uzaktan Global:** Global ve uzaktan fırsatları tarar.
   - Tüm ilanları profiline göre 100 üzerinden (TR/EN eş anlamlı sözlüğü ve ilçe/yaka bilgisiyle) puanlar.
4. **Ücretsiz Şirket İK / Info E-Posta Bulucu:** İlanı açan şirketin resmi web sitesini tespit eder; `staj@`, `ik@`, `kariyer@`, `hr@`, `info@`, `bilgi@` adreslerini çıkarır ve alan adının e-posta kabul ettiğini (MX kaydı) doğrular.
5. **Esnek Gönderim, Çok Kanallı Takip ve Mülakat Hazırlığı:**
   - **Şifresiz Taslak Kipi:** Her başvuru için ekinde PDF CV hazır `.eml` dosyası, tek tıkla Gmail Web / Outlook Web taslağı, kopyalama ve 250 karakterlik **LinkedIn kısa bağlantı notu** üretir.
   - **Doğrudan Gönderim ve Yanıt Takibi (İsteğe Bağlı):** Kendi e-posta uygulama şifreni girersen günlük spam koruması ile doğrudan gönderir; gelen kutusundan (IMAP) şirketlerin cevaplarını okuyup ret, görüşme daveti, kabul ya da bilgi isteği olarak işler.
   - **Mülakat Hazırlığı:** Her şirket için adayın projelerine ve ilana özel 6 mülakat sorusu + STAR/XYZ cevap stratejisi + şirkete sorulacak 3 soru üretir.

6. **Başvurularım:** Başvurduğun her yer tek listede ve kilitli durur. Formdan ya da ilan sitesinden başvurduklarını "Başvurdum" ile işaretlersin; taslaktan gönderdiklerin ve gelen yanıtlar mail ayarı varsa kendiliğinden işlenir. "Mail kutumdan güncelle" hem gönderilenlere hem gelenlere bakar; ret, görüşme daveti ya da kabul varsa durumu değiştirir ve mailin o cümlesini gösterir. Yorum bilgisayarın içinde sabit kurallarla yapılır (`src/yanit.py`), emin olunmayan mail yalnız "Yanıt geldi" olur, elle seçtiğin durumu eski mail değiştirmez. Otomatik "aldık" mailleri yanıt sayılmaz, geri dönen mail "Mail ulaşmadı" diye görünür.
7. **Başvur:** Mail gönderilen tek yer. İlanlar sayfasındaki "Başvur" o yeri, bu sayfadaki "İlanlardaki yeni yerleri ekle" bütün yeni yerleri en uygun CV ve mail metniyle buraya koyar. Alan CV'n yoksa genel CV kullanılır. Yerleri uygunluk grubu, yaka ve biliniyorsa uzaklığa göre sıralar. Her kartta gerekçe, risk, harita, düzenlenebilir mail ve eklenecek CV durur. Gönder ikinci onay ister, sunucu da onaysız gönderme isteğini reddeder; "Mail kutuma taslak koy" CV ekli taslak bırakır. Yanıt gelmeyen yere hatırlatma maili de buradan, aynı soruyla gider. Tahmini adrese gönderim kapalıdır. Başvurulan yerler ayrı bölümde salt okunur durur; taslaktan gönderilenler açılışta Gönderilenler klasöründen bulunup işlenir. Liste `opportunities.basvuru` alanından okunur, kişisel içerik yalnız `data/` içinde kalır.

8. **Bağlantılar ve ayarlar:** API anahtarı ve uygulama şifresinin ne olduğunu, nereden alınacağını hiç bilmeyen birine göre anlatır. Bilgiler aynı sayfada girilir ve hemen denenir. Claude, ChatGPT, Gemini penceresi ya da Claude Code, Codex, Antigravity terminali için hazır ilk mesaj da burada.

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
| **Google Gemini** *(Önerilen)* | Ücretsiz katman var | Çok yüksek, Türkçe çok iyi | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | `gemini-3.8-flash` |
| **Groq** | Ücretsiz katman var | Çok hızlı | [console.groq.com/keys](https://console.groq.com/keys) | `openai/gpt-oss-120b` |
| **Ollama** | %100 Ücretsiz, internetsiz | Kendi bilgisayarında çalışır | [ollama.com/download](https://ollama.com/download) | `llama3.2` |
| **OpenAI** | Ücretli (kredi gerekir) | Çok yüksek | [platform.openai.com/api-keys](https://platform.openai.com/api-keys) | `gpt-6-luna` |

### 1. Google Gemini API Anahtarı Alma (Ücretsiz, 1 Dakika)
1. [Google AI Studio API Key sayfasına](https://aistudio.google.com/apikey) tıkla ve Google hesabınla giriş yap.
2. **"Create API key"** (API anahtarı oluştur) düğmesine bas.
3. Oluşan anahtarı kopyala.
4. Staj Radarı'nda **Bağlantılar ve ayarlar** sayfasını aç, **Google Gemini** seç, anahtarı yapıştır ve **Kaydet ve dene**'ye bas.

### 2. Groq API Anahtarı Alma (Ücretsiz, Çok Hızlı)
1. [Groq Console Keys sayfasına](https://console.groq.com/keys) tıkla ve ücretsiz hesapla giriş yap.
2. **"Create API Key"** düğmesine basıp bir ad ver (örn. `staj-radari`).
3. Oluşan `gsk_...` ile başlayan anahtarı kopyala.
4. Aynı sayfada **Groq** seç, anahtarı yapıştır ve **Kaydet ve dene**'ye bas.

### 3. OpenAI API Anahtarı Alma (İsteğe Bağlı, Ücretli)
1. [OpenAI API Keys sayfasına](https://platform.openai.com/api-keys) giriş yap (hesapta bakiye gerekir).
2. **"Create new secret key"** düğmesine basıp oluşan `sk-...` anahtarını kopyala.
3. Aynı sayfada **OpenAI** seç, anahtarı yapıştır ve **Kaydet ve dene**'ye bas.

### 4. Ollama ile Internetsiz, %100 Ücretsiz Kullanım
1. [ollama.com/download](https://ollama.com/download) adresinden Ollama'yı kur.
2. Terminalde `ollama run llama3.2` komutunu bir kez çalıştır.
3. Aynı sayfada **Ollama** seç ve **Kaydet ve dene**'ye bas (API anahtarı gerekmez).

---

## E-Posta Doğrudan Gönderim ve Yanıt Takibi (İsteğe Bağlı)

Şifre vermek istemezsen hiçbir ayar yapmadan her şirket için ekinde PDF CV bulunan `.eml` taslağı indirebilir veya Gmail/Outlook Web'de tek tıkla taslak açabilirsin.

Kendi Gmail hesabından doğrudan göndermek ve gelen kutusundan yanıtları takip etmek istersen:
1. Google Hesabım > Güvenlik altından **2 Adımlı Doğrulama**'yı aç.
2. [Google Uygulama Şifreleri](https://myaccount.google.com/apppasswords) sayfasına git ve `"Staj Radarı"` adıyla 16 haneli şifre oluştur.
3. **Bağlantılar ve ayarlar** sayfasında mail adresini ve bu 16 haneli uygulama şifresini girip **Kaydet ve kendime deneme maili gönder** ile doğrula.

Hotmail ve Outlook adresleri bu yolla bağlanmaz, Microsoft uygulama şifresini kabul etmiyor. Yandex ve iCloud adreslerinde sunucu bilgisi kendiliğinden seçilir.

---

## Gizlilik ve Arkadaşlarına Paylaşma

- Tüm kişisel bilgilerin, CV dosyaların, başvuru veritabanın ve anahtarların **yalnızca kendi bilgisayarındaki `data/` klasöründe** saklanır. Projenin kendi sunucusu yoktur, geliştiriciye hiçbir bilgi gelmez.
- Yapay zeka bağlarsan CV metni ve ilan bilgisi yalnız seçtiğin sağlayıcıya gider. Gitmeden önce ad, telefon, e-posta, TC kimlik numarası ve LinkedIn/GitHub bağlantıları metinden çıkarılır; "Bilgilerim ve CV'lerim" sayfasında adını yazıp kaydetmeden hiçbir metin gönderilmez. Bilgiler yazılışından tanınır, alışılmadık yazılmış bir numara kaçabilir. Doğum tarihi, açık adres, sağlık bilgisi ve referans kişilerin adları çıkarılmaz, varsa yüklemeden önce sil. Google, ücretsiz Gemini kullanımında gönderilen metinleri ürün geliştirmede kullanır ([koşullar](https://ai.google.dev/gemini-api/terms)). Hiçbir metin çıkmasın istersen yapay zekayı kapalı tut ya da Ollama kullan.
- Claude, ChatGPT, Gemini gibi ayrı bir yapay zekaya kendin yazdıkların o şirkete olduğu gibi gider, programın gizleme koruması orada çalışmaz. Terminalden açılan yapay zeka bu klasördeki dosyaları da okuyabilir.
- Mail kutun bağlıysa program gelen maillerin göndereni ve başlığına bilgisayarında bakar, yalnız başvurduğun şirketten geleni açıp `data/` içine kaydeder. Mail metni yapay zekaya gitmez.
- Başvuru maili senin hesabından, yalnız onayladığın adrese gider. İlan taramasında sitelere arama kelimesi, şehir ve şirket adı gönderilir.
- Anahtar ve uygulama şifresi `data/` içinde şifrelenmeden durur; klasörü başkasına kopyalama, temiz zip kullan.
- Uygulama yalnız kendi sayfasından gelen isteği kabul eder, tarayıcıda açık başka bir site onu kullanamaz ve kendi içinde açamaz.
- Mail sunucusuna bağlanırken sunucunun kimliği doğrulanır; doğrulanamazsa şifre gönderilmez.
- Bir mail tek alıcıya, ekranda gördüğün CV ile gider. Günlük sınır en fazla 60'tır.
- İlan ve şirket bağlantıları açılırken ev ya da okul ağındaki adresler açılmaz.
- Yeni sürümü indirdiğinde paketler açılışta kendiliğinden yenilenir.
- Kullandıktan sonra klasörü arkadaşına göndermek istersen **`ARKADASA_GONDER_ZIP.bat`** dosyasına çift tıkla (veya "Bağlantılar ve ayarlar" sayfasında **Temiz zip indir**'e bas). Senin CV, profil ve şifre dosyaların otomatik dışarıda bırakılarak tertemiz bir paylaşım zipi üretilir.

## Testleri Çalıştırma
```bash
python -m unittest discover -s tests -v
```
