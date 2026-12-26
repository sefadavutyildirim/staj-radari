"""İsteğe bağlı yapay zeka istemcisi (Gemini, Groq, OpenAI, Ollama).
Anahtar girilmemişse None döner ve sistem dahili Türkçe kural/şablon motoruyla çalışır.
"""
from __future__ import annotations

import ipaddress
import json
import re
import unicodedata
from typing import Any, Iterable
from urllib.parse import urlsplit

import requests

from .config import load_profile, load_settings


DEFAULT_MODELS = {
    "gemini": "gemini-3.8-flash",
    "groq": "openai/gpt-oss-120b",
    "openai": "gpt-6-luna",
    "ollama": "llama3.2",
}

# Kapanış tarihleri sağlayıcıların resmi sayfalarından 2026-12-26'da kontrol edildi
CURATED_MODELS: dict[str, list[dict[str, Any]]] = {
    "gemini": [
        {"id": "gemini-3.8-flash", "label": "gemini-3.8-flash (Önerilen - Ücretsiz katmanda var)", "recommended": True},
        {"id": "gemini-3.5-flash-lite", "label": "gemini-3.5-flash-lite (Daha hafif ve hızlı)", "recommended": False},
        {"id": "gemini-3.6-flash", "label": "gemini-3.6-flash", "recommended": False},
    ],
    "groq": [
        {"id": "openai/gpt-oss-120b", "label": "gpt-oss-120b (Önerilen - Ücretsiz katmanda var)", "recommended": True},
        {"id": "openai/gpt-oss-20b", "label": "gpt-oss-20b (Daha hafif ve hızlı)", "recommended": False},
    ],
    "openai": [
        {"id": "gpt-6-luna", "label": "gpt-6-luna (Önerilen)", "recommended": True},
        {"id": "gpt-4o-mini", "label": "gpt-4o-mini (14 Ocak 2027'de kapanıyor)", "recommended": False},
    ],
    "ollama": [
        {"id": "llama3.2", "label": "llama3.2 (Önerilen - Hafif ve hızlı)", "recommended": True},
        {"id": "qwen2.5:7b", "label": "qwen2.5:7b (Türkçe çok güçlü)", "recommended": False},
        {"id": "gemma3:4b", "label": "gemma3:4b (Düşük RAM dostu)", "recommended": False},
    ],
}


def fetch_available_models(
    provider: str,
    api_key: str = "",
    ollama_url: str = "http://127.0.0.1:11434",
) -> dict[str, Any]:
    """Seçilen AI sağlayıcısı için uygun modelleri getirir; anahtar geçerliyse canlı API'den doğrular ve önerileni işaretler."""
    prov = (provider or "none").strip().lower()
    if prov == "none" or prov not in CURATED_MODELS:
        return {"provider": prov, "live": False, "models": []}

    cfg = load_settings(mask_secrets=False)
    # Kayıtlı anahtar yalnız kendi sağlayıcısına gider, başka şirkete gönderilmez
    kayitli = (cfg.get("ai_api_key") or "").strip() if cfg.get("ai_provider") == prov else ""
    key = (api_key or "").strip() or kayitli
    curated = [dict(m) for m in CURATED_MODELS[prov]]
    curated_ids = {m["id"]: m for m in curated}

    live_ids: list[str] = []
    live_ok = False
    try:
        if prov == "gemini" and key:
            r = requests.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                headers={"x-goog-api-key": key},
                timeout=8,
                allow_redirects=False,  # anahtar başka adrese taşınmasın
            )
            if r.status_code == 200:
                live_ok = True
                for m in (r.json().get("models") or []):
                    methods = m.get("supportedGenerationMethods") or []
                    name = str(m.get("name") or "").replace("models/", "")
                    if "generateContent" in methods and "gemini" in name.lower() and not any(x in name.lower() for x in ("embedding", "aqa", "vision-only", "tts", "image")):
                        live_ids.append(name)

        elif prov in ("groq", "openai") and key:
            url = "https://api.groq.com/openai/v1/models" if prov == "groq" else "https://api.openai.com/v1/models"
            r = requests.get(url, headers={"Authorization": f"Bearer {key}"}, timeout=8, allow_redirects=False)
            if r.status_code == 200:
                live_ok = True
                for m in (r.json().get("data") or []):
                    mid = str(m.get("id") or "")
                    low = mid.lower()
                    if any(skip in low for skip in ("whisper", "tts", "dall-e", "embedding", "moderation", "guard", "audio", "transcribe", "realtime", "sora")):
                        continue
                    if prov == "openai" and not re.match(r"gpt-[4-9]", low):
                        continue
                    live_ids.append(mid)

        elif prov == "ollama":
            r = requests.get(f"{ollama_adresi(ollama_url or cfg.get('ollama_url') or '')}/api/tags", timeout=4, allow_redirects=False)
            if r.status_code == 200:
                live_ok = True
                for m in (r.json().get("models") or []):
                    name = str(m.get("name") or "")
                    if name:
                        live_ids.append(name)
    except Exception:
        live_ok = False

    if live_ok and live_ids:
        ordered: list[dict[str, Any]] = []
        seen: set[str] = set()
        # Önce küratörlü (bu iş için en uygun) modellerden canlı hesapta bulunanları öne al
        for cm in curated:
            if cm["id"] in live_ids:
                ordered.append(cm)
                seen.add(cm["id"])
        # Canlı hesaptaki diğer uygun modelleri ekle
        for mid in sorted(live_ids):
            if mid not in seen:
                ordered.append({"id": mid, "label": mid, "recommended": False})
                seen.add(mid)
            if len(ordered) >= 12:
                break
        # Hiç önerilen işaretlenmediyse ilk modeli önerilen yap
        if ordered and not any(m.get("recommended") for m in ordered):
            ordered[0]["recommended"] = True
            ordered[0]["label"] = f"{ordered[0]['id']} (Önerilen)"
        return {"provider": prov, "live": True, "models": ordered}

    return {"provider": prov, "live": False, "models": curated}


def ai_is_configured(settings: dict[str, Any] | None = None) -> bool:
    cfg = settings or load_settings(mask_secrets=False)
    provider = (cfg.get("ai_provider") or "none").strip().lower()
    if provider == "none":
        return False
    if provider == "ollama":
        return bool((cfg.get("ollama_url") or "").strip())
    return bool((cfg.get("ai_api_key") or "").strip())


# ----------------- KİŞİSEL BİLGİ GİZLEME -----------------

_DUZ = str.maketrans("İIıŞşĞğÜüÖöÇçÂâÎîÛû", "iiissgguuooccaaiiuu")
_ESLER = ("iıİI", "sşSŞ", "gğGĞ", "uüUÜûÛ", "oöOÖ", "cçCÇ", "aâAÂ")
_BAGLANTI_SITELERI = r"linkedin\.com/(?:in|pub)|(?:github|gitlab|dribbble|kaggle|medium|instagram|facebook|twitter|x|youtube)\.com|behance\.net|t\.me|wa\.me"
_GIZLI_DESENLER = (
    ("EPOSTA", re.compile(r"[\w.%+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("EPOSTA", re.compile(r"[\w.%+-]{1,64}\s?[\[(]\s?(?:at|@)\s?[\])]\s?[\w-]+(?:\.[\w-]+)+", re.I)),
    ("BAGLANTI", re.compile(rf"(?<![\w.-])(?:https?://)?(?:[\w-]+\.)?(?:{_BAGLANTI_SITELERI})/[^\s,;|)<>\"']+", re.I)),
    ("BAGLANTI", re.compile(r"(?<![\w.-])(?:https?://)?[\w-]+\.(?:github|gitlab)\.io[^\s,;|)<>\"']*", re.I)),
    ("BAGLANTI", re.compile(r"(?<![\w.])/in/[\w%-]+", re.I)),
    ("TELEFON", re.compile(r"(?<!\d)(?:\+?90|0)?[\s./_(\u2010-\u2015-]{0,2}[2-5]\d{2}[\s)./_\u2010-\u2015-]{0,2}\d{3}[\s./_\u2010-\u2015-]?\d{2}[\s./_\u2010-\u2015-]?\d{2}(?!\d)")),
    # Yurt dışı ve alışılmadık gruplanmış numaralar; tarih (01.09.2026) ve ondalık sayı (0.85) telefon sayılmaz
    ("TELEFON", re.compile(r"(?<![\w.,/-])(?!\d{2}[./-]\d{2}[./-]\d{2})(?!0[.,]\d)(?:\+\d{1,3}|0)(?:[ \u00a0().-]{0,2}\d){8,13}(?!\d)")),
    ("KIMLIK", re.compile(r"(?<!\d)[1-9](?:[ \u00a0-]?\d){10}(?!\d)")),
)
# "LinkedIn: kullanici" gibi yalnız kullanıcı adı yazılmış satırlar
_HESAP = re.compile(
    r"(\b(?:linkedin|github|gitlab|instagram|twitter|behance|kaggle|medium)\b[ ]*(?:adresi|hesabı|profili)?[ ]*:[ ]*)([\w@./-]{3,})(?=[ ]*(?:$|[|,;·•]))",
    re.I | re.M,
)
_ETIKET = re.compile(r"\[?\b(?:AD_SOYAD|EPOSTA|BAGLANTI|KIMLIK|TELEFON|KISISEL)_\d+\b\]?")

# CV'nin ilk satırlarında ad sanılabilecek başlık, unvan ve bölüm sözleri (Türkçe harfsiz)
_AD_OLMAYAN_KOK = tuple(
    "ozgecmis curricul vitae resume kisisel bilgiler iletisim profil hakkimda egitim deneyim ogrenci stajyer muhendis gelistirici "
    "universit fakulte yuksekokul bolum yazilim analist yetkinlik proje referans sertifika telefon adres eposta tarih dogum bilgisayar "
    "yonetim bilisim sistem teknoloji tasarim lisans sinif isletme iktisat endustri makine elektr insaat ekonomi muhasebe pazarlama "
    "student engineer developer analyst intern education experience contact personal department istanbul turkiye ozet".split()
)
_AD_OLMAYAN = {"cv", "veri", "data", "mail", "web", "ui", "ux", "beceri", "beceriler", "becerilerim", "name", "surname", "ad", "adi", "soyad", "soyadi", "isim", "soyisim"}
_AD_SATIRI = re.compile(r"^(?:adi?\W{0,4}(?:ve\W{1,3})?soyadi?|isim\W{0,4}(?:ve\W{1,3})?soy ?isim|full name|name\W{0,3}surname)\W+(?=\w)")
_YALNIZ_AD = re.compile(r"^(?:adi?|isim|first name|name)\s*:\s*(?=\w)")
_YALNIZ_SOYAD = re.compile(r"^(?:soyadi?|soy ?isim|last name|surname)\s*:\s*(?=\w)")


def _duz(metin: str) -> str:
    """Türkçe harfsiz, küçük harfli karşılık; uzunluk değişmez."""
    return metin.translate(_DUZ).lower()


def _baslik_gibi(ad: str) -> bool:
    return any(k in _AD_OLMAYAN or k.startswith(_AD_OLMAYAN_KOK) for k in _duz(ad).split())


def _harfli(s: str) -> bool:
    """Her kelimesi büyük harfle başlayan, yalnız harften oluşan kısa satır mı?"""
    kelimeler = s.split()
    return 1 <= len(kelimeler) <= 5 and all(re.fullmatch(r"[^\W\d_](?:[^\W\d_]|['’.-])*", k) and k[0].isupper() for k in kelimeler)


def _postadaki_kelimeler(ad: str, metin: str) -> set[str]:
    """Adın, metindeki e-posta adreslerinin @ öncesinde geçen kelimeleri."""
    posta = " ".join(_duz(m) for m in re.findall(r"([\w.%+-]{1,64})@", metin))
    return {k for k in _duz(ad).split() if len(k) >= 3 and k in posta}


def ad_adaylari(cv_metni: str) -> tuple[list[str], list[str]]:
    """CV'de ad olabilecek yazılar; (güçlü ipuçları, zayıf tahminler) döner.

    Yalnız gizlenecekleri çoğaltmak için kullanılır. Hiçbiri kullanıcının adı sayılmaz: başlık, yan sütun
    ya da e-postası yazılı bir referans kişi olabilir. Kullanıcının adını yalnız kendisi yazar.
    """
    metin = unicodedata.normalize("NFC", cv_metni or "")
    satirlar = []
    for s in (s.strip() for s in metin.splitlines()):
        if re.fullmatch(r"\S(?: \S){3,}(?:\s{2,}\S(?: \S)*)*", s):  # "I Ş I L   K I L I Ç" gibi aralıklı yazım
            s = " ".join("".join(k.split()) for k in re.split(r"\s{2,}", s))
        if s:
            satirlar.append(s[:200])

    etiketli: list[str] = []
    ilk, soy = "", ""
    for s in satirlar[:60]:
        d = _duz(s)
        if d.startswith("referans"):
            break  # buradan sonrası başkalarının adı
        if m := _AD_SATIRI.match(d):
            etiketli.append(re.split(r"[|·•,;(]|\s[-–—]\s|\s{3,}|\t", s[m.end():])[0].strip())
        elif m := _YALNIZ_AD.match(d):
            ilk = ilk or s[m.end():].strip()
        elif m := _YALNIZ_SOYAD.match(d):
            soy = soy or s[m.end():].strip()
    if ilk:
        etiketli.append(f"{ilk} {soy}".strip())

    postali, birlesik, tahmin = [], [], []
    for i, s in enumerate(satirlar):
        if m := re.fullmatch(r"([^\W\d_]+),\s*([^\W\d_]+(?: [^\W\d_]+)?)", s):  # "Soyad, Ad"
            s = f"{m[2]} {m[1]}"
        parca = re.split(r"[|·•,;(]|\s[-–—]\s|\s{3,}|\t", s)[0].strip()
        if not _harfli(parca):
            continue
        gecen = _postadaki_kelimeler(parca, metin)
        kelimeler = parca.split()
        unvan = next((n for n, k in enumerate(kelimeler) if _baslik_gibi(k)), len(kelimeler))
        if unvan >= 2:
            kelimeler = kelimeler[:unvan]  # "Işıl Kılıç Bilgisayar Mühendisi" -> "Işıl Kılıç"
        ad = " ".join(kelimeler)
        if gecen and len(kelimeler) >= 2:
            postali.append(ad)
        elif len(kelimeler) >= 2 and i < 15 and not _baslik_gibi(ad):
            tahmin.append(ad)
        # Ad ve soyad ayrı satırlarda olabilir; komşu satır da gizlensin
        for komsu in (satirlar[i + 1] if i + 1 < len(satirlar) else "", satirlar[i - 1] if i else ""):
            if not gecen or not _harfli(komsu) or len(komsu.split()) > 2 or _baslik_gibi(komsu):
                continue
            tahmin.append(komsu)
            if len(kelimeler) + len(komsu.split()) <= 4 and (len(kelimeler) == 1 or _postadaki_kelimeler(komsu, metin) - gecen):
                birlesik.append(f"{ad} {komsu}")
    dogru = [a for a in etiketli if len(a) >= 3 and not _baslik_gibi(a)]
    # Etiketten sonra: iki parçası da adreste geçen, sonra satır sırası
    dogru += sorted(birlesik + postali, key=lambda a: -len(_postadaki_kelimeler(a, metin)))
    dogru = list(dict.fromkeys(dogru))
    return dogru, [a for a in dict.fromkeys(tahmin) if a not in dogru]


def _harf(h: str, buyuk: bool = False) -> str:
    grup = next((g for g in _ESLER if h in g), h.lower() + h.upper())
    if buyuk:
        grup = "".join(c for c in grup if c.isupper()) or grup
    return f"[{re.escape(grup)}]"


def kisisel_gizle(metin: str, adlar: Iterable[str] = (), diger: Iterable[str] = ()) -> tuple[str, dict[str, str]]:
    """Kişiyi tanıtan bilgileri etiketle değiştirir; (metin, etiket->asıl) döner.

    adlar: hem tam yazılışı hem tek tek kelimeleri gizlenir. diger: yalnız tam geçtiği yerde gizlenir.
    """
    metin = unicodedata.normalize("NFC", metin)
    harita: dict[str, str] = {}

    def koy(tur: str, asil: str) -> str:
        for etiket, deger in harita.items():
            if deger == asil:
                return etiket
        etiket = f"[{tur}_{sum(k.startswith(f'[{tur}_') for k in harita) + 1}]"
        harita[etiket] = asil
        return etiket

    for tur, desen in _GIZLI_DESENLER:
        metin = desen.sub(lambda m, tur=tur: koy(tur, m.group(0)), metin)
    metin = _HESAP.sub(lambda m: m.group(1) + koy("BAGLANTI", m.group(2)), metin)

    tam = lambda kelimeler: r"\s+".join(" ?".join(_harf(h) for h in k) for k in kelimeler)
    for d in diger:
        d = re.sub(r"^https?://(www\.)?", "", unicodedata.normalize("NFC", d).strip().rstrip("/"))
        if len(d) >= 3:
            metin = re.sub(rf"(?<!\w){tam(d.split())}(?!\w)", lambda m: koy("KISISEL", m.group(0)), metin)

    for ad in adlar:
        kelimeler = unicodedata.normalize("NFC", ad).split()
        if not kelimeler:
            continue
        if len(kelimeler) >= 2:
            # Büyük harfle yazılmış ad da profildeki yazılışıyla geri gelsin
            metin = re.sub(rf"(?<!\w){tam(kelimeler)}(?!\w)", lambda m, k=kelimeler: koy("AD_SOYAD", " ".join(k)), metin)
            ara = r"(?: +[A-ZÇĞİÖŞÜ][\w.'-]{0,20}){1,2} +"  # araya ikinci ad ya da baş harf girmiş yazım
            metin = re.sub(rf"(?<!\w){tam(kelimeler[:1])}{ara}{tam(kelimeler[-1:])}(?!\w)", lambda m: koy("AD_SOYAD", m.group(0)), metin)
        for k in kelimeler:
            if len(k.strip(".")) >= 2:
                desen = _harf(k[0], True) + "".join(_harf(h) for h in k[1:])
                metin = re.sub(rf"(?<!\w){desen}(?!\w)", lambda m: koy("AD_SOYAD", m.group(0)), metin)
        # Adın geçtiği kullanıcı adı ve site adresleri (isilkilic.dev, @isil_kilic)
        uzun = [_duz(k) for k in kelimeler if len(k) >= 4]
        # Kısa adlar tek tek aranmaz (ali, can her yerde geçer) ama bitişik yazılmışı kişiyi gösterir (alican.dev)
        sade = [re.sub(r"[^a-z0-9]", "", _duz(k)) for k in (kelimeler[0], kelimeler[-1])] if len(kelimeler) >= 2 else ["", ""]
        bitisik = [b for b in ("".join(sade), "".join(reversed(sade))) if len(b) >= 5]

        def hesap(m: re.Match[str]) -> str:
            d = _duz(m.group(0))
            if any(b in re.sub(r"[^a-z0-9]", "", d) for b in bitisik):
                return koy("KISISEL", m.group(0))
            gecen = sum(k in d for k in uzun)
            return koy("KISISEL", m.group(0)) if gecen >= 2 or (gecen and re.search(r"[./@_\d-]", d.strip(".:-/"))) else m.group(0)

        metin = re.sub(r"(?<![\[\w@./:%-])[\w@./:%-]+", hesap, metin)
    return metin, harita


def kisisel_geri_koy(metin: str, harita: dict[str, str]) -> str | None:
    """Etiketleri asıl bilgiyle değiştirir; çözülemeyen etiket kalırsa None (yarım metin kimseye gitmesin)."""
    for etiket, asil in reversed(harita.items()):
        metin = metin.replace(etiket, asil)
    return None if _ETIKET.search(metin) else metin


def _yerel_mi(cfg: dict[str, Any]) -> bool:
    """Metin bu bilgisayarda mı kalıyor? Başka makinedeki Ollama yerel sayılmaz."""
    if (cfg.get("ai_provider") or "").strip().lower() != "ollama":
        return False
    return urlsplit(cfg.get("ollama_url") or "http://127.0.0.1:11434").hostname in ("127.0.0.1", "localhost", "::1")


def ollama_adresi(adres: str) -> str:
    """Adresi düzeltip döner. Şifresiz http yalnız bu bilgisayar ya da ev ağı içinse kabul edilir, yoksa ValueError."""
    adres = (adres or "http://127.0.0.1:11434").strip().rstrip("/")
    p = urlsplit(adres)
    host = p.hostname or ""
    try:
        yakin = not ipaddress.ip_address(host).is_global
    except ValueError:
        yakin = "." not in host or host.endswith((".local", ".lan", ".home"))
    if not host or p.scheme not in ("http", "https") or (p.scheme == "http" and not yakin):
        raise ValueError("Ollama adresi http://127.0.0.1:11434 gibi olmalı. İnternetteki bir sunucu için adres https:// ile başlamalı, yoksa metin yolda okunabilir.")
    return adres


def _gizlenecekler(cv_metni: str = "", site: str = "") -> tuple[list[str], list[str]]:
    """(kelime kelime gizlenecek adlar, tam geçtiği yerde gizlenecekler) döner."""
    profil = load_profile()
    kayitli = (profil.get("full_name") or "").strip()
    cv = cv_metni or profil.get("existing_cv_text") or ""
    dogru, tahmin = ad_adaylari(cv)
    adlar = [kayitli, *dogru[:3]]
    diger = [*dogru[3:], *tahmin, site, profil.get("portfolio") or ""]
    return list(dict.fromkeys(adlar)), [d for d in diger if d not in adlar]


def ad_kesin_mi() -> bool:
    """Kullanıcı adını kendisi yazıp kaydetti mi? Kaydetmediyse ad gizlenemez, hiçbir metin dışarı gönderilmez."""
    profil = load_profile()
    return bool(profil.get("ad_onayli") and (profil.get("full_name") or "").strip())


def ai_gonderebilir() -> bool:
    """Yapay zekaya metin gidebilir mi? Bağlı olması yetmez: metin bu bilgisayarda kalmalı ya da ad gizlenebilmeli."""
    cfg = load_settings(mask_secrets=False)
    return ai_is_configured(cfg) and (_yerel_mi(cfg) or ad_kesin_mi())


# ----------------- METİN ÜRETİMİ -----------------


def _cagir(cfg: dict[str, Any], model: str, prompt: str, system_prompt: str, timeout: int) -> str:
    """Tek modele tek istek atar; hata olursa istisna fırlatır."""
    provider = (cfg.get("ai_provider") or "none").strip().lower()
    api_key = (cfg.get("ai_api_key") or "").strip()
    if provider == "gemini":
        resp = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json={
                "system_instruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"temperature": 0.4},
            },
            timeout=timeout,
            allow_redirects=False,
        )
        resp.raise_for_status()
        candidates = resp.json().get("candidates") or []
        parts = (candidates[0].get("content", {}).get("parts") or []) if candidates else []
        return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()

    messages = [{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}]
    if provider == "ollama":
        resp = requests.post(f"{ollama_adresi(cfg.get('ollama_url') or '')}/api/chat", json={"model": model, "stream": False, "messages": messages}, timeout=timeout, allow_redirects=False)
        resp.raise_for_status()
        return (resp.json().get("message", {}).get("content") or "").strip()

    if provider not in ("groq", "openai"):
        raise ValueError(f"Bilinmeyen yapay zeka: {provider}")
    govde: dict[str, Any] = {"model": model, "messages": messages}
    if provider == "groq":
        govde["temperature"] = 0.4  # OpenAI'nin yeni modelleri bu ayarı her zaman kabul etmiyor
    resp = requests.post(
        "https://api.groq.com/openai/v1/chat/completions" if provider == "groq" else "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=govde,
        timeout=timeout,
        allow_redirects=False,
    )
    resp.raise_for_status()
    choices = resp.json().get("choices") or []
    return (choices[0].get("message", {}).get("content") or "").strip() if choices else ""


def _modeller(cfg: dict[str, Any]) -> list[str]:
    """Seçili model, sonra yedeği: model kapanmış ya da kotası dolmuşsa iş durmasın."""
    provider = (cfg.get("ai_provider") or "none").strip().lower()
    secili = (cfg.get("ai_model") or "").strip() or DEFAULT_MODELS.get(provider, "")
    if provider == "ollama":
        return [secili]
    return [secili, *[m["id"] for m in CURATED_MODELS.get(provider, []) if m["id"] != secili][:2]]


def _durum_kodu(exc: Exception) -> int:
    return getattr(getattr(exc, "response", None), "status_code", 0) or 0


def generate_text(
    prompt: str,
    system_prompt: str = "Sen Türkiye'deki üniversite öğrencilerinin staj bulmasına yardım eden pratik bir kariyer uzmanısın. Kısa, net ve doğal Türkçe yaz.",
    timeout: int = 25,
    cv_metni: str = "",
    site: str = "",
) -> str | None:
    """Yapılandırılmış sağlayıcıdan metin alır; kapalıysa veya hata oluşursa None döner.

    Dışarı giden metinden ad, e-posta, telefon, TC no ve profil bağlantıları çıkarılır, gelen cevaba geri konur.
    Kullanıcı adını kendisi kaydetmediyse hiçbir şey gönderilmez. cv_metni: henüz profile kaydedilmemiş CV.
    """
    cfg = load_settings(mask_secrets=False)
    if not ai_is_configured(cfg):
        return None

    harita: dict[str, str] = {}
    if not _yerel_mi(cfg):
        if not ad_kesin_mi():
            return None
        prompt, harita = kisisel_gizle(prompt, *_gizlenecekler(cv_metni, site))
        if harita:
            system_prompt += " Köşeli parantezli etiketleri (örneğin [AD_SOYAD_1]) hiç değiştirmeden aynen kullan."

    for model in _modeller(cfg):
        try:
            cevap = _cagir(cfg, model, prompt, system_prompt, timeout)
            return (kisisel_geri_koy(cevap, harita) or None) if cevap else None
        except Exception as exc:
            if _durum_kodu(exc) not in (404, 410, 429):
                return None
    return None


def dene_ai() -> dict[str, Any]:
    """Kayıtlı anahtarla kısa bir deneme yapar, sonucu sade Türkçe söyler."""
    cfg = load_settings(mask_secrets=False)
    if not ai_is_configured(cfg):
        return {"ok": False, "message": "Önce bir yapay zeka seçip anahtarını yapıştır."}
    kod, hata = 0, None
    for model in _modeller(cfg):
        try:
            if _cagir(cfg, model, "Yalnız 'tamam' yaz.", "Kısa cevap ver.", 25):
                ek = "" if ai_gonderebilir() else " Kullanmaya başlamak için \"Bilgilerim ve CV'lerim\" sayfasında adını ve soyadını yazıp kaydet. O zamana kadar hiçbir metin gönderilmez."
                return {"ok": True, "model": model, "message": f"Yapay zeka bağlandı ve cevap verdi.{ek}"}
        except Exception as exc:
            kod, hata = _durum_kodu(exc), exc
            if kod not in (404, 410, 429):
                break
    if kod in (400, 401, 403):
        mesaj = "Anahtar kabul edilmedi. Baştan sona eksiksiz kopyaladığından ve doğru yapay zekayı seçtiğinden emin ol."
    elif kod == 429:
        mesaj = "Anahtar doğru ama kullanım hakkın şu an dolu. Biraz sonra ya da yarın yeniden dene."
    elif kod in (404, 410):
        mesaj = "Anahtar çalışıyor ama seçili model artık yok. Aşağıdaki Ayarlar bölümünde Modelleri getir'e basıp başka model seç."
    elif isinstance(hata, requests.RequestException) and not kod:
        mesaj = "Yapay zekaya ulaşılamadı. İnternetini kontrol et" + ("; Ollama açık mı bak." if cfg.get("ai_provider") == "ollama" else ".")
    else:
        mesaj = "Yapay zeka boş cevap verdi ya da hata oluştu. Birazdan yeniden dene."
    return {"ok": False, "message": mesaj}


def generate_json(
    prompt: str,
    system_prompt: str = "Yalnız geçerli bir JSON nesnesi döndür. Başka açıklama veya markdown kod bloğu yazma.",
    timeout: int = 35,
    cv_metni: str = "",
    site: str = "",
) -> dict[str, Any] | None:
    """Yapılandırılmış JSON yanıtı alır; AI kapalıysa veya ayrıştırılamazsa None döner."""
    raw = generate_text(prompt, system_prompt=system_prompt, timeout=timeout, cv_metni=cv_metni, site=site)
    if not raw:
        return None
    cleaned = raw.strip()
    # ```json ... ``` sarmalayıcısı varsa temizle
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.S)
    if fence:
        cleaned = fence.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None

