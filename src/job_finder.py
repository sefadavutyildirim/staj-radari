"""Ücretsiz çok kanallı staj ve iş ilanı / şirket tarayıcı + akıllı TR/EN profil puanlayıcı."""
from __future__ import annotations

import json
import re
import time
from typing import Any
from urllib.parse import quote_plus, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from .ag import COZUCU, sayfa_al

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
}

ISTANBUL_AVRUPA = (
    "avrupa", "beşiktaş", "besiktas", "şişli", "sisli", "levent", "maslak",
    "sarıyer", "sariyer", "beyoğlu", "beyoglu", "kağıthane", "kagithane",
    "bakırköy", "bakirkoy", "başakşehir", "basaksehir", "esenler", "yıldız teknopark",
    "yildiz teknopark", "itü arı", "itu ari", "davutpaşa", "davutpasa", "ikitelli",
    "beylikdüzü", "beylikduzu", "mecidiyeköy", "mecidiyekoy", "fatih", "zeytinburnu",
    "boğaziçi teknopark", "bogazici teknopark",
)
ISTANBUL_ANADOLU = (
    "anadolu", "kadıköy", "kadikoy", "ataşehir", "atasehir", "ümraniye", "umraniye",
    "üsküdar", "uskudar", "pendik", "kurtköy", "kurtkoy", "maltepe", "kartal",
    "tuzla", "gebze", "teknopark istanbul", "bilişim vadisi", "bilisim vadisi",
    "kozyatağı", "kozyatagi", "beykoz", "kavacık", "kavacik", "çekmeköy", "cekmekoy",
    "sancaktepe", "bostancı", "bostanci", "marmara teknokent",
)
ALL_TURKEY_CITIES: list[str] = [
    "İstanbul (Anadolu Yakası)",
    "İstanbul (Avrupa Yakası)",
    "Adana", "Adıyaman", "Afyonkarahisar", "Ağrı", "Aksaray", "Amasya", "Ankara",
    "Antalya", "Ardahan", "Artvin", "Aydın", "Balıkesir", "Bartın", "Batman",
    "Bayburt", "Bilecik", "Bingöl", "Bitlis", "Bolu", "Burdur", "Bursa",
    "Çanakkale", "Çankırı", "Çorum", "Denizli", "Diyarbakır", "Düzce", "Edirne",
    "Elazığ", "Erzincan", "Erzurum", "Eskişehir", "Gaziantep", "Giresun", "Gümüşhane",
    "Hakkari", "Hatay", "Iğdır", "Isparta", "İzmir", "Kahramanmaraş", "Karabük",
    "Karaman", "Kars", "Kastamonu", "Kayseri", "Kırıkkale", "Kırklareli", "Kırşehir",
    "Kilis", "Kocaeli", "Konya", "Kütahya", "Malatya", "Manisa", "Mardin", "Mersin",
    "Muğla", "Muş", "Nevşehir", "Niğde", "Ordu", "Osmaniye", "Rize", "Sakarya",
    "Samsun", "Siirt", "Sinop", "Sivas", "Şanlıurfa", "Şırnak", "Tekirdağ", "Tokat",
    "Trabzon", "Tunceli", "Uşak", "Van", "Yalova", "Yozgat", "Zonguldak",
]

OTHER_CITIES = tuple(
    c.lower().replace("İ", "i").replace("ı", "i")
    for c in ALL_TURKEY_CITIES
    if not c.startswith("İstanbul")
) + ("luleburgaz", "gebze", "cayirova", "corlu")

# Türkçe <-> İngilizce rol ve alan eş anlamlıları
ROLE_SYNONYMS: dict[str, tuple[str, ...]] = {
    "veri": ("veri", "data", "analytics", "analitik", "quantitative", "big data", "büyük veri", "bi"),
    "analist": ("analist", "analyst", "analytics", "analiz", "analysis", "insights"),
    "iş zekası": ("iş zekası", "is zekasi", "business intelligence", "bi", "power bi", "tableau", "qlik"),
    "raporlama": ("raporlama", "reporting", "rapor", "dashboard", "kpi"),
    "sql": ("sql", "mysql", "postgresql", "veritabanı", "veritabani", "database", "mssql"),
    "iş analisti": ("iş analisti", "is analisti", "business analyst", "ba", "süreç", "proses", "process"),
    "ürün": ("ürün", "urun", "product", "product manager", "product owner", "pm"),
    "yapay zeka": ("yapay zeka", "ai", "artificial intelligence", "machine learning", "ml", "llm", "nlp"),
    "otomasyon": ("otomasyon", "automation", "rpa", "bot", "workflow", "dijital dönüşüm", "digital transformation"),
    "test": ("test", "qa", "quality assurance", "kalite", "testing", "otomasyon test"),
    "uygulama destek": ("uygulama destek", "application support", "destek", "helpdesk", "it support", "teknik destek"),
    "bt": ("bt", "bilgi teknolojileri", "it", "information technology", "sistem", "system"),
    "yazılım": ("yazılım", "yazilim", "software", "developer", "geliştirici", "backend", "full stack", "web", "php", "java", "python"),
    "mobil": ("mobil", "mobile", "flutter", "android", "ios"),
}

STOP_ROLE_WORDS = {"stajyer", "stajyeri", "staj", "intern", "internship", "uzmani", "uzmanı", "uzman", "ve", "ile", "icin", "için", "iş", "is"}

# İstanbul ve yakın çevresinde stajyer / genç yetenek kabul eden aktif teknoloji ve teknopark şirketleri
ISTANBUL_TECH_DIRECTORY: list[dict[str, str]] = [
    {"company_name": "Teknopark İstanbul - Kuantum & Yazılım Ekosistemi (Architecht)", "website": "https://www.architecht.com", "location": "İstanbul, Pendik (Teknopark İstanbul)", "company_type": "Teknopark", "tags": "yazılım veri yapay zeka test bt iş analisti"},
    {"company_name": "HAVELSAN İstanbul Ar-Ge (Teknopark İstanbul)", "website": "https://www.havelsan.com.tr", "location": "İstanbul, Pendik (Teknopark İstanbul)", "company_type": "Teknopark", "tags": "yazılım veri yapay zeka test sistem bt"},
    {"company_name": "Innova Bilişim", "website": "https://www.innova.com.tr", "location": "İstanbul, İTÜ ARI Teknokent / Ümraniye", "company_type": "Teknopark", "tags": "yazılım veri iş zekası raporlama bt iş analisti uygulama destek"},
    {"company_name": "Etiya", "website": "https://www.etiya.com", "location": "İstanbul, İTÜ ARI Teknokent / Anadolu", "company_type": "Teknopark", "tags": "yazılım yapay zeka iş analisti test qa veri"},
    {"company_name": "Logo Yazılım", "website": "https://www.logo.com.tr", "location": "İstanbul Anadolu / Gebze (GOSB Teknopark)", "company_type": "Teknopark", "tags": "yazılım iş analisti veri analizi raporlama test uygulama destek"},
    {"company_name": "NETAŞ", "website": "https://www.netas.com.tr", "location": "İstanbul, Pendik / Ümraniye", "company_type": "Teknopark", "tags": "yazılım bt uygulama destek test veri"},
    {"company_name": "KoçSistem", "website": "https://www.kocsistem.com.tr", "location": "İstanbul, Üsküdar (Anadolu Yakası)", "company_type": "Kurumsal", "tags": "veri analizi iş zekası bt uygulama destek dijital dönüşüm yapay zeka"},
    {"company_name": "SabancıDx", "website": "https://www.sabancidx.com", "location": "İstanbul, Ataşehir (Anadolu Yakası)", "company_type": "Kurumsal", "tags": "veri analizi iş zekası yapay zeka otomasyon dijital dönüşüm"},
    {"company_name": "Doğuş Teknoloji", "website": "https://www.d-teknoloji.com.tr", "location": "İstanbul, Ümraniye (Anadolu Yakası)", "company_type": "Kurumsal", "tags": "veri analizi iş zekası iş analisti ürün yönetimi yapay zeka yazılım test"},
    {"company_name": "Eczacıbaşı Bilişim", "website": "https://www.eczacibasibilisim.com.tr", "location": "İstanbul, Kartal / Levent", "company_type": "Kurumsal", "tags": "bt uygulama destek iş analisti veri raporlama dijital dönüşüm"},
    {"company_name": "Borusan Teknoloji", "website": "https://www.borusan.com", "location": "İstanbul, Ümraniye / Beyoğlu", "company_type": "Kurumsal", "tags": "veri analizi iş zekası dijital dönüşüm otomasyon bt"},
    {"company_name": "Trendyol Tech", "website": "https://www.trendyol.com", "location": "İstanbul, Maslak (Avrupa Yakası)", "company_type": "Girişim (Startup)", "tags": "veri analizi ürün yönetimi iş analisti yazılım test qa otomasyon"},
    {"company_name": "Hepsiburada Teknoloji", "website": "https://www.hepsiburada.com", "location": "İstanbul, Şişli / Gebze", "company_type": "Kurumsal", "tags": "veri analizi raporlama iş zekası ürün yönetimi yazılım test"},
    {"company_name": "Getir Teknoloji", "website": "https://www.getir.com", "location": "İstanbul, Etiler / Beşiktaş", "company_type": "Girişim (Startup)", "tags": "veri analizi iş zekası raporlama ürün yönetimi yazılım"},
    {"company_name": "Insider", "website": "https://useinsider.com", "location": "İstanbul, İTÜ ARI Teknokent (Maslak)", "company_type": "Teknopark", "tags": "yapay zeka veri analizi ürün yönetimi yazılım test qa"},
    {"company_name": "Commencis", "website": "https://www.commencis.com", "location": "İstanbul, Maslak / Teknopark", "company_type": "Teknopark", "tags": "yazılım veri analizi iş analisti ürün yönetimi test qa"},
    {"company_name": "OBSS Teknoloji", "website": "https://obss.tech", "location": "İstanbul, İTÜ ARI Teknokent / Ataşehir", "company_type": "Teknopark", "tags": "yazılım java veri analizi iş analisti test qa yapay zeka"},
    {"company_name": "Softtech", "website": "https://softtech.com.tr", "location": "İstanbul, İTÜ ARI Teknokent / Tuzla", "company_type": "Teknopark", "tags": "yazılım veri analizi yapay zeka iş analisti test"},
    {"company_name": "VBT Yazılım", "website": "https://www.vbt.com.tr", "location": "İstanbul, Ataşehir (Anadolu Yakası)", "company_type": "Teknopark", "tags": "yazılım bt uygulama destek veri iş analisti"},
    {"company_name": "Hitit Bilgisayar", "website": "https://www.hitit.com", "location": "İstanbul, İTÜ ARI Teknokent (Maslak)", "company_type": "Teknopark", "tags": "yazılım java test qa iş analisti uygulama destek"},
    {"company_name": "Pia (People in Action)", "website": "https://www.pia-team.com", "location": "İstanbul, Yıldız Teknopark / Teknopark İstanbul", "company_type": "Teknopark", "tags": "yazılım veri iş analisti test otomasyon"},
    {"company_name": "T-Soft E-Ticaret", "website": "https://www.tsoft.com.tr", "location": "İstanbul, Yıldız Teknopark (Esenler)", "company_type": "Teknopark", "tags": "php e-ticaret web yazılım uygulama destek veri raporlama"},
    {"company_name": "Ticimax", "website": "https://www.ticimax.com", "location": "İstanbul, Ataşehir (Anadolu Yakası)", "company_type": "KOBİ / Ajans", "tags": "e-ticaret web yazılım uygulama destek bt veri raporlama"},
    {"company_name": "Ideasoft", "website": "https://www.ideasoft.com.tr", "location": "İstanbul, Kartal (Anadolu Yakası)", "company_type": "KOBİ / Ajans", "tags": "php e-ticaret web yazılım uygulama destek bt"},
    {"company_name": "ikas", "website": "https://ikas.com", "location": "İstanbul, Şişli / Maslak", "company_type": "Girişim (Startup)", "tags": "e-ticaret yazılım ürün yönetimi veri analizi uygulama destek"},
    {"company_name": "Solvoyo", "website": "https://www.solvoyo.com", "location": "İstanbul, İTÜ ARI Teknokent", "company_type": "Teknopark", "tags": "veri analizi yapay zeka büyük veri raporlama sql"},
    {"company_name": "OBASE", "website": "https://www.obase.com", "location": "İstanbul, Ümraniye (Anadolu Yakası)", "company_type": "Teknopark", "tags": "büyük veri veri analizi iş zekası sql raporlama iş analisti"},
    {"company_name": "Borda Technology", "website": "https://www.bordatech.com", "location": "İstanbul, Yıldız Teknopark", "company_type": "Teknopark", "tags": "yazılım veri analizi yapay zeka test ürün yönetimi"},
    {"company_name": "Sestek", "website": "https://www.sestek.com", "location": "İstanbul, İTÜ ARI Teknokent", "company_type": "Teknopark", "tags": "yapay zeka konuşma metin işleme veri analizi yazılım"},
    {"company_name": "Arçelik Dijital / Ar-Ge", "website": "https://www.arcelikglobal.com", "location": "İstanbul, Tuzla / Çayırova", "company_type": "Kurumsal", "tags": "veri analizi yapay zeka dijital dönüşüm otomasyon bt"},
    # Ankara, İzmir, Kocaeli, Bursa ve diğer iller
    {"company_name": "ASELSAN", "website": "https://www.aselsan.com", "location": "Ankara, Yenimahalle / ODTÜ Teknokent", "company_type": "Teknopark", "tags": "yazılım veri yapay zeka test mühendislik bt"},
    {"company_name": "TUSAŞ (TAI)", "website": "https://www.tusas.com", "location": "Ankara, Kahramankazan / Teknopark", "company_type": "Teknopark", "tags": "yazılım veri analizi yapay zeka makine elektrik bt"},
    {"company_name": "HAVELSAN Ankara", "website": "https://www.havelsan.com.tr", "location": "Ankara, Çankaya", "company_type": "Teknopark", "tags": "yazılım veri yapay zeka test iş analisti bt"},
    {"company_name": "MilSOFT Yazılım", "website": "https://www.milsoft.com.tr", "location": "Ankara, ODTÜ Teknokent", "company_type": "Teknopark", "tags": "yazılım test qa iş analisti veri"},
    {"company_name": "Jotform Türkiye", "website": "https://www.jotform.com", "location": "Ankara (ODTÜ Teknokent) / İzmir", "company_type": "Teknopark", "tags": "yazılım veri analizi ürün yönetimi yapay zeka tasarım"},
    {"company_name": "Cybersoft", "website": "https://www.cybersoft.com.tr", "location": "Ankara, Bilkent Cyberpark / İstanbul", "company_type": "Teknopark", "tags": "yazılım java veri analizi iş analisti test"},
    {"company_name": "Vestel Ar-Ge", "website": "https://www.vestel.com.tr", "location": "İzmir / Manisa (Teknopark)", "company_type": "Kurumsal", "tags": "yazılım veri analizi yapay zeka gömülü test otomasyon"},
    {"company_name": "Ege Barkod & Teknoloji (İzmir Teknopark)", "website": "https://teknoparkizmir.com.tr", "location": "İzmir, Urla (Teknopark İzmir)", "company_type": "Teknopark", "tags": "yazılım veri analizi yapay zeka bt"},
    {"company_name": "Togg Teknoloji", "website": "https://www.togg.com.tr", "location": "Kocaeli (Bilişim Vadisi) / Bursa (Gemlik)", "company_type": "Teknopark", "tags": "yazılım veri analizi yapay zeka ürün yönetimi test"},
    {"company_name": "TÜBİTAK BİLGEM", "website": "https://bilgem.tubitak.gov.tr", "location": "Kocaeli, Gebze", "company_type": "Teknopark", "tags": "yazılım büyük veri yapay zeka siber güvenlik test"},
    {"company_name": "TOFAŞ Ar-Ge", "website": "https://www.tofas.com.tr", "location": "Bursa, Osmangazi", "company_type": "Kurumsal", "tags": "veri analizi otomasyon dijital dönüşüm makine yazılım bt"},
    {"company_name": "Bosch Türkiye Ar-Ge", "website": "https://www.bosch.com.tr", "location": "Bursa / İstanbul", "company_type": "Kurumsal", "tags": "veri analizi otomasyon yazılım test makine elektrik"},
    {"company_name": "Ford Otosan Ar-Ge", "website": "https://www.fordotosan.com.tr", "location": "Kocaeli (Gölcük) / İstanbul (Sancaktepe)", "company_type": "Kurumsal", "tags": "veri analizi yapay zeka otomasyon yazılım dijital dönüşüm"},
]


def _normalize_tr(text: str) -> str:
    return (
        str(text or "")
        .replace("İ", "i")
        .replace("I", "i")
        .replace("ı", "i")
        .lower()
        .replace("i̇", "i")
    )


def _expand_role_terms(target_roles: list[str], department: str = "") -> set[str]:
    """Kullanıcının hedef rollerini ve bölümünü TR/EN eş anlamlı anahtar kelimelere genişletir."""
    expanded: set[str] = set()
    sources = list(target_roles or [])
    if department:
        sources.append(department)

    for raw in sources:
        norm = _normalize_tr(raw)
        # Anlamlı kelimeleri al
        tokens = [t for t in re.findall(r"[a-zçğıöşü0-9+#]+", norm) if len(t) >= 2 and t not in STOP_ROLE_WORDS]
        for tok in tokens:
            expanded.add(tok)
        for key, syns in ROLE_SYNONYMS.items():
            nkey = _normalize_tr(key)
            if nkey in norm or any(t == nkey for t in tokens):
                expanded.update(_normalize_tr(s) for s in syns)
    return expanded


def score_opportunity(opp: dict[str, Any], profile: dict[str, Any]) -> tuple[float, list[str]]:
    """İlanı veya şirketi kullanıcının profiline göre 1.0 - 5.0 arası akıllıca puanlar."""
    score = 1.8
    reasons: list[str] = []

    title_norm = _normalize_tr(opp.get("title") or "")
    company_norm = _normalize_tr(opp.get("company_name") or "")
    desc_norm = _normalize_tr(opp.get("description") or "")
    loc_norm = _normalize_tr(opp.get("location") or "")
    ctype_norm = _normalize_tr(opp.get("company_type") or "")
    haystack = f"{title_norm} {company_norm} {desc_norm} {loc_norm} {ctype_norm}"

    # 1. Staj / öğrenci / giriş seviyesi uyumu (en fazla +1.0)
    if any(w in haystack for w in ("staj", "stajyer", "intern", "internship", "öğrenci", "ogrenci", "working student", "part-time", "yari zamanli")):
        score += 1.0
        reasons.append("Staj / öğrenci odaklı")
    elif any(w in haystack for w in ("junior", "entry", "yeni mezun", "asistan", "trainee", "uzman yardimcisi", "teknopark")):
        score += 0.55
        reasons.append("Giriş seviyesi / teknopark fırsatı")

    # 2. Hedef rol & bölüm (TR + EN eş anlamlılarla, en fazla +1.25)
    role_terms = _expand_role_terms(profile.get("target_roles") or [], profile.get("department") or "")
    title_hits = [t for t in role_terms if re.search(rf"(?<!\w){re.escape(t)}(?!\w)", title_norm)]
    desc_hits = [t for t in role_terms if t not in title_hits and re.search(rf"(?<!\w){re.escape(t)}(?!\w)", desc_norm)]

    if title_hits:
        score += min(1.25, 0.75 + 0.25 * len(title_hits))
        reasons.append(f"Pozisyon eşleşti ({', '.join(sorted(set(title_hits))[:3])})")
    elif desc_hits:
        score += min(0.85, 0.45 + 0.15 * len(desc_hits))
        reasons.append(f"Alan uyumu ({', '.join(sorted(set(desc_hits))[:3])})")

    # 3. Yetkinlik eşleşmesi (en fazla +0.65)
    raw_skills = profile.get("skills") or []
    clean_skills: list[str] = []
    for s in raw_skills:
        base = re.sub(r"\([^)]*\)", "", str(s)).strip()
        for tok in re.split(r"[/,]", base):
            t = _normalize_tr(tok).strip()
            if 2 <= len(t) <= 25:
                clean_skills.append(t)
    skill_hits = [s for s in set(clean_skills) if re.search(rf"(?<!\w){re.escape(s)}(?!\w)", haystack)]
    if skill_hits:
        score += min(0.65, 0.25 + 0.15 * len(skill_hits))
        reasons.append(f"Yetkinlik uyumu ({', '.join(skill_hits[:3])})")

    # 4. Çoklu Şehir (en fazla 5 il) ve İstanbul Yaka uyumu (en fazla +0.8)
    raw_targets = [c.strip() for c in (profile.get("target_cities") or []) if c.strip()]
    if not raw_targets and profile.get("city"):
        raw_targets = [profile["city"]]
    norm_targets = [_normalize_tr(c) for c in raw_targets[:5]]

    want_ist_anadolu = any("istanbul" in t and "anadolu" in t for t in norm_targets)
    want_ist_avrupa = any("istanbul" in t and "avrupa" in t for t in norm_targets)
    want_ist_any = want_ist_anadolu or want_ist_avrupa or any(t == "istanbul" for t in norm_targets)
    other_target_cities = [t for t in norm_targets if "istanbul" not in t]

    in_avrupa = any(_normalize_tr(d) in loc_norm or _normalize_tr(d) in haystack for d in ISTANBUL_AVRUPA)
    in_anadolu = any(_normalize_tr(d) in loc_norm or _normalize_tr(d) in haystack for d in ISTANBUL_ANADOLU)
    in_istanbul = ("istanbul" in loc_norm) or in_avrupa or in_anadolu
    is_remote = any(w in haystack for w in ("uzaktan", "remote", "hibrit", "hybrid"))

    matched_other = next((tc for tc in other_target_cities if tc in loc_norm), None)

    if matched_other:
        score += 0.65
        reasons.append(f"Hedef şehir uyumlu ({matched_other.title()})")
    elif want_ist_any and in_istanbul:
        score += 0.5
        if want_ist_anadolu and in_anadolu:
            score += 0.3
            reasons.append("İstanbul Anadolu Yakası uyumlu")
        elif want_ist_avrupa and in_avrupa:
            score += 0.3
            reasons.append("İstanbul Avrupa Yakası uyumlu")
        elif want_ist_anadolu and not want_ist_avrupa and in_avrupa:
            score -= 0.15
            reasons.append("İstanbul (Avrupa Yakası - Anadolu seçiliydi)")
        elif want_ist_avrupa and not want_ist_anadolu and in_anadolu:
            score -= 0.15
            reasons.append("İstanbul (Anadolu Yakası - Avrupa seçiliydi)")
        else:
            reasons.append("İstanbul konumu uyumlu")
    elif is_remote:
        score += 0.45
        reasons.append("Uzaktan / hibrit uygun")
    elif any(_normalize_tr(oc) in loc_norm for oc in OTHER_CITIES) or (not want_ist_any and in_istanbul):
        score -= 0.55
        reasons.append("Seçili illerin dışında")

    # 5. Şirket tipi önceliği (+0.25)
    priorities = [_normalize_tr(p) for p in (profile.get("company_priorities") or [])]
    if ctype_norm and any(ctype_norm in p or p in ctype_norm for p in priorities):
        score += 0.25
        reasons.append(f"Öncelikli şirket ({opp.get('company_type')})")

    final_score = round(max(1.0, min(5.0, score)), 1)
    if not reasons:
        reasons.append("Genel eşleşme - İK'ya doğrudan staj başvurusu yapılabilir")
    return final_score, reasons


def _fetch_linkedin_job_description(job_id: str) -> str:
    """LinkedIn ilanının gerçek açıklama metnini çeker (yetkinlik eşleşmesi için)."""
    if not job_id or not job_id.isdigit():
        return ""
    try:
        resp = requests.get(
            f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}",
            headers=HEADERS,
            timeout=8,
        )
        if resp.status_code != 200:
            return ""
        soup = BeautifulSoup(resp.text, "html.parser")
        box = soup.select_one(".show-more-less-html__markup") or soup.select_one(".description__text")
        if box:
            return re.sub(r"\s+", " ", box.get_text(" ", strip=True))[:900]
    except Exception:
        pass
    return ""


def _build_diverse_linkedin_queries(keywords: list[str]) -> list[str]:
    """Kullanıcının hedef rollerinden hem Türkçe hem İngilizce çeşitlendirilmiş arama sorguları üretir."""
    queries: list[str] = []
    seen: set[str] = set()

    def add_q(q: str) -> None:
        key = q.lower().strip()
        if key and key not in seen:
            seen.add(key)
            queries.append(q.strip())

    # Kullanıcının seçtiği farklı alanlardan en fazla 4 kısa sorgu çıkar
    for kw in keywords:
        clean = re.sub(r"\b(stajyeri|stajyer|staj|intern)\b", "", kw, flags=re.I).strip()
        if not clean:
            continue
        add_q(f"{clean} stajyer")
        if len(queries) >= 3:
            break

    # İngilizce karşılık ekle (İstanbul'da birçok ilan İngilizce başlıkla açılıyor)
    joined = _normalize_tr(" ".join(keywords))
    if any(w in joined for w in ("veri", "iş zekası", "raporlama", "sql")):
        add_q("data analyst intern")
    if any(w in joined for w in ("iş analisti", "ürün", "otomasyon", "yapay zeka")):
        add_q("business analyst intern")
    if any(w in joined for w in ("yazılım", "test", "qa", "bt", "uygulama")):
        add_q("software intern")

    return queries[:5] or ["stajyer", "intern"]


def search_linkedin_guest(
    keywords: list[str],
    location: str = "Istanbul, Turkey",
    limit: int = 24,
) -> list[dict[str, Any]]:
    """LinkedIn açık misafir ilan arama uç noktasından ücretsiz gerçek zamanlı ilan + açıklama çeker."""
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    queries = _build_diverse_linkedin_queries(keywords)
    per_query = max(6, limit // max(1, len(queries)))

    for idx, q in enumerate(queries):
        if idx > 0:
            time.sleep(0.9)  # Rate-limit (429) yememek için nazik aralık
        url = (
            "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
            f"?keywords={quote_plus(q)}&location={quote_plus(location)}&f_TPR=r2592000&start=0"
        )
        resp = None
        for attempt in range(2):
            try:
                resp = requests.get(url, headers=HEADERS, timeout=14)
                if resp.status_code == 429 and attempt == 0:
                    time.sleep(2.2)
                    continue
                break
            except Exception:
                resp = None
                break
        if not resp or resp.status_code != 200:
            continue

        soup = BeautifulSoup(resp.text, "html.parser")
        count = 0
        for card in soup.select("li"):
            title_el = card.select_one("h3.base-search-card__title")
            comp_el = card.select_one("h4.base-search-card__subtitle")
            loc_el = card.select_one("span.job-search-card__location")
            link_el = card.select_one("a.base-card__full-link")
            if not title_el or not comp_el:
                continue
            title = title_el.get_text(" ", strip=True)
            company = comp_el.get_text(" ", strip=True)
            loc = loc_el.get_text(" ", strip=True) if loc_el else location
            job_url = (link_el.get("href") or "").split("?")[0] if link_el else ""
            dedup_key = f"{company.lower()}::{title.lower()}"
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            # İlk 8 ilanın gerçek açıklama metnini de çek (yetkinlik puanlaması için)
            desc = f"LinkedIn açık ilanı - {title} ({company}, {loc})"
            if len(results) < 8:
                urn_el = card.select_one("[data-entity-urn]")
                job_id = (urn_el.get("data-entity-urn") or "").split(":")[-1] if urn_el else ""
                if job_id:
                    detail = _fetch_linkedin_job_description(job_id)
                    if detail:
                        desc = detail

            work_mode = ""
            low = f"{title} {loc} {desc}".lower()
            if "uzaktan" in low or "remote" in low:
                work_mode = "Uzaktan"
            elif "hibrit" in low or "hybrid" in low:
                work_mode = "Hibrit"

            results.append(
                {
                    "company_name": company,
                    "title": title,
                    "source": "linkedin",
                    "url": job_url,
                    "location": loc,
                    "work_mode": work_mode,
                    "description": desc,
                    "company_type": "",
                }
            )
            count += 1
            if count >= per_query or len(results) >= limit:
                break
        if len(results) >= limit:
            break
    return results


def search_youth_tech_portals(
    keywords: list[str],
    city: str = "İstanbul",
    limit: int = 20,
) -> list[dict[str, Any]]:
    """Youthall ve Techcareer'den doğrudan canlı (200 OK) genç yetenek ve teknoloji ilanları çeker."""
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    role_terms = _expand_role_terms(keywords)

    # 1. YOUTHALL (doğrudan canlı ilan kartları)
    for yh_url in ("https://www.youthall.com/tr/is-ilanlari/", "https://www.youthall.com/tr/is-ilanlari/staj/"):
        try:
            resp = requests.get(yh_url, headers=HEADERS, timeout=12)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.select("a[href]"):
                href = a.get("href") or ""
                if not re.search(r"_\d+/?$", href):
                    continue
                full_url = urljoin("https://www.youthall.com", href)
                if full_url in seen:
                    continue
                parts = [p for p in urlparse(full_url).path.split("/") if p]
                company = parts[1].replace("-", " ").title() if len(parts) >= 3 else "Youthall Şirketi"
                text_parts = [t.strip() for t in a.get_text(" | ", strip=True).split(" | ") if t.strip()]
                if not text_parts:
                    continue
                title = text_parts[0][:120]
                desc = " ".join(text_parts[1:])[:500] if len(text_parts) > 1 else title
                # Engelli/yarışma dışı alakalı staj/programları önceliklendir
                low_all = _normalize_tr(f"{title} {desc} {company}")
                if "yarışma" in low_all or "yarisma" in low_all:
                    continue
                seen.add(full_url)
                results.append(
                    {
                        "company_name": company,
                        "title": title,
                        "source": "youthall",
                        "url": full_url,
                        "location": city,
                        "work_mode": "Hibrit / Uzaktan" if ("remote" in low_all or "uzaktan" in low_all or "online" in low_all) else "",
                        "description": desc,
                        "company_type": "Kurumsal",
                    }
                )
                if len(results) >= limit // 2 + 4:
                    break
        except Exception:
            continue

    # 2. TECHCAREER (doğrudan __NEXT_DATA__ JSON'dan canlı teknoloji ilanları)
    try:
        resp = requests.get("https://www.techcareer.net/jobs", headers=HEADERS, timeout=12)
        if resp.status_code == 200:
            soup = BeautifulSoup(resp.text, "html.parser")
            nxt = soup.select_one("script#__NEXT_DATA__")
            if nxt and nxt.string:
                data = json.loads(nxt.string)
                items = (
                    data.get("props", {})
                    .get("pageProps", {})
                    .get("initialJobList", {})
                    .get("jobListItems")
                    or []
                )
                for item in items:
                    if not isinstance(item, dict):
                        continue
                    title = str(item.get("title") or "").strip()
                    company = str(item.get("companyName") or "Teknoloji Şirketi").strip()
                    slug = str(item.get("slug") or "").strip()
                    job_url = f"https://www.techcareer.net/jobs/{slug}" if slug else "https://www.techcareer.net/jobs"
                    if not title or job_url in seen:
                        continue
                    # Alaka kontrolü: ya staj/junior ya da hedef rol terimi geçsin
                    low_t = _normalize_tr(f"{title} {company}")
                    is_match = any(w in low_t for w in ("staj", "intern", "junior", "assistant", "asistan", "trainee")) or any(
                        t in low_t for t in role_terms
                    )
                    if not is_match and len(results) >= 8:
                        continue
                    seen.add(job_url)
                    locs = item.get("workPlaces") or item.get("cities") or []
                    loc_str = ", ".join(str(x) for x in locs[:2]) if isinstance(locs, list) and locs else city
                    results.append(
                        {
                            "company_name": company,
                            "title": title[:120],
                            "source": "techcareer",
                            "url": job_url,
                            "location": loc_str or city,
                            "work_mode": "Uzaktan" if "remote" in low_t or "uzaktan" in low_t else "",
                            "description": f"Techcareer teknoloji ilanı - {title} ({company})",
                            "company_type": "Teknopark",
                        }
                    )
                    if len(results) >= limit:
                        break
    except Exception:
        pass

    return results


def search_web_internships(
    keywords: list[str],
    city: str = "İstanbul",
    limit: int = 18,
) -> list[dict[str, Any]]:
    """Yenibiriş ve Eleman.net üzerinden doğrudan canlı Türkiye ilanlarını çeker ve alakalı olanları filtreler."""
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    role_terms = _expand_role_terms(keywords)
    city_slug = _normalize_tr(city).replace("ı", "i").replace("ş", "s").replace("ğ", "g").replace("ü", "u").replace("ö", "o").replace("ç", "c") or "istanbul"

    # 1. ELEMAN.NET (doğrudan canlı ilan kartları)
    eleman_urls = [
        f"https://www.eleman.net/is-ilanlari/{city_slug}-stajyer",
        f"https://www.eleman.net/is-ilanlari/{city_slug}-bilisim-teknolojileri",
    ]
    for e_url in eleman_urls:
        try:
            resp = requests.get(e_url, headers=HEADERS, timeout=12)
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.select("a[href*='/is-ilani/']"):
                href = urljoin("https://www.eleman.net", a.get("href") or "")
                if href in seen:
                    continue
                parts = [p.strip() for p in a.get_text(" | ", strip=True).split(" | ") if p.strip()]
                if len(parts) < 2:
                    continue
                title = parts[0][:120]
                company = parts[1][:70]
                loc = parts[2][:80] if len(parts) > 2 else city
                desc = " ".join(parts[3:])[:400] if len(parts) > 3 else title
                low = _normalize_tr(f"{title} {company} {desc}")

                # Alakasız mavi yaka / güvenlik / mutfak vb. ilanları temizle
                if any(bad in low for bad in ("güvenlik görevlisi", "guvenlik gorevlisi", "mutfak", "paketleme", "temizlik", "şoför", "sofor", "garson", "kasiyer", "banko")):
                    continue
                # Stajyer veya hedef alan eşleşmesi olanları al
                if not (any(w in low for w in ("staj", "stajyer", "yarı zamanlı", "yari zamanli", "asistan", "bilgi işlem", "bilişim", "yazılım", "veri")) or any(t in low for t in role_terms)):
                    continue

                seen.add(href)
                results.append(
                    {
                        "company_name": company,
                        "title": title,
                        "source": "eleman.net",
                        "url": href,
                        "location": loc,
                        "work_mode": "",
                        "description": desc,
                        "company_type": "KOBİ / Ajans",
                    }
                )
                if len(results) >= limit // 2 + 4:
                    break
        except Exception:
            continue

    # 2. YENİBİRİŞ (doğrudan canlı arama)
    yb_queries = ["stajyer", "veri", "yazılım", "bilişim"]
    if keywords:
        first_clean = re.sub(r"\b(stajyeri|stajyer|staj)\b", "", keywords[0], flags=re.I).strip()
        if first_clean:
            yb_queries = [f"{first_clean} stajyer", "stajyer"]

    for q in yb_queries[:2]:
        try:
            resp = requests.get(
                f"https://www.yenibiris.com/is-ilanlari/{city_slug}",
                params={"q": q},
                headers=HEADERS,
                timeout=12,
            )
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.select("a[href*='/is-ilani/']"):
                title = a.get_text(" ", strip=True)
                if not title or title.upper() == "DETAY" or len(title) < 4:
                    continue
                href = urljoin("https://www.yenibiris.com", a.get("href") or "")
                if href in seen:
                    continue
                low = _normalize_tr(title)
                if any(bad in low for bad in ("öğretmen", "ogretmen", "banko", "güvenlik", "mutfak", "şoför", "temizlik")):
                    continue
                if not (any(w in low for w in ("staj", "veri", "yazılım", "bilişim", "analist", "destek", "test", "it", "bt")) or any(t in low for t in role_terms)):
                    continue
                parent = a.find_parent(["div", "article", "li"])
                parent_txt = parent.get_text(" | ", strip=True) if parent else ""
                company = "Yenibiriş İlanı"
                if parent:
                    comp_el = parent.select_one("[class*='company'], [class*='firm'], h4, .text-muted")
                    if comp_el and comp_el.get_text(strip=True):
                        company = comp_el.get_text(" ", strip=True)[:65]
                seen.add(href)
                results.append(
                    {
                        "company_name": company,
                        "title": title[:120],
                        "source": "yenibiris",
                        "url": href,
                        "location": city,
                        "work_mode": "",
                        "description": parent_txt[:450] or title,
                        "company_type": "",
                    }
                )
                if len(results) >= limit:
                    break
        except Exception:
            continue

    return results


def search_indeed_and_global_boards(
    keywords: list[str],
    city: str = "İstanbul",
    limit: int = 15,
) -> list[dict[str, Any]]:
    """Indeed, Glassdoor ve Google Jobs (python-jobspy kuruluysa canlı; değilse LinkedIn İngilizce intern + global uzaktan taraması)."""
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    kw = keywords[0] if keywords else "stajyer"
    q_term = kw if any(w in kw.lower() for w in ("staj", "intern")) else f"{kw} intern"

    # 1. python-jobspy kuruluysa canlı Indeed + Google Jobs + Glassdoor
    try:
        from jobspy import scrape_jobs  # type: ignore

        df = scrape_jobs(
            site_name=["indeed", "google", "glassdoor"],
            search_term=q_term,
            google_search_term=f"{q_term} {city}",
            location=f"{city}, Turkey",
            results_wanted=min(15, limit),
            hours_old=720,
            country_indeed="Turkey",
        )
        for _, row in df.iterrows():
            company = str(row.get("company") or "").strip()
            title = str(row.get("title") or "").strip()
            if not company or not title:
                continue
            key = f"{company.lower()}::{title.lower()}"
            if key in seen:
                continue
            seen.add(key)
            results.append(
                {
                    "company_name": company,
                    "title": title[:120],
                    "source": str(row.get("site") or "indeed").lower(),
                    "url": str(row.get("job_url") or ""),
                    "location": str(row.get("location") or city),
                    "work_mode": "Uzaktan" if row.get("is_remote") else "",
                    "description": str(row.get("description") or "")[:600],
                    "company_type": "",
                }
            )
            if len(results) >= limit:
                return results
    except Exception:
        pass

    # 2. Ücretsiz Remotive API (uzaktan global teknoloji/veri staj & giriş seviyesi ilanları)
    try:
        resp = requests.get("https://remotive.com/api/remote-jobs", params={"limit": 30}, headers=HEADERS, timeout=10)
        if resp.status_code == 200:
            role_terms = _expand_role_terms(keywords)
            for job in (resp.json().get("jobs") or []):
                title = str(job.get("title") or "").strip()
                company = str(job.get("company_name") or "").strip()
                low = _normalize_tr(f"{title} {job.get('category', '')} {' '.join(job.get('tags') or [])}")
                if not any(w in low for w in ("intern", "junior", "entry", "analyst", "data", "qa", "support")):
                    continue
                if role_terms and not any(t in low for t in role_terms):
                    continue
                url = str(job.get("url") or "")
                if url in seen:
                    continue
                seen.add(url)
                results.append(
                    {
                        "company_name": company,
                        "title": title[:120],
                        "source": "remotive/global",
                        "url": url,
                        "location": str(job.get("candidate_required_location") or "Uzaktan (Global)"),
                        "work_mode": "Uzaktan",
                        "description": BeautifulSoup(str(job.get("description") or ""), "html.parser").get_text(" ", strip=True)[:500],
                        "company_type": "Girişim (Startup)",
                    }
                )
                if len(results) >= limit:
                    break
    except Exception:
        pass

    return results


def search_teknopark_companies(
    keywords: list[str],
    city: str = "İstanbul",
    district_pref: str = "Fark etmez",
    target_cities: list[str] | None = None,
    limit: int = 18,
) -> list[dict[str, Any]]:
    """Doğrudan İK e-postası atmak için hedef şehirlere (en fazla 5 il) ve alana uyan teknopark / teknoloji firmalarını getirir."""
    results: list[dict[str, Any]] = []
    role_terms = _expand_role_terms(keywords)
    kw_label = re.sub(r"\b(stajyeri|stajyer|staj)\b", "", keywords[0], flags=re.I).strip() if keywords else "Bilişim / Veri"

    cities_in = [c.strip() for c in (target_cities or []) if c.strip()]
    if not cities_in and city:
        cities_in = [city]
    norm_targets = [_normalize_tr(c) for c in cities_in[:5]]
    want_ist_anadolu = any("istanbul" in t and "anadolu" in t for t in norm_targets) or "anadolu" in _normalize_tr(district_pref)
    want_ist_avrupa = any("istanbul" in t and "avrupa" in t for t in norm_targets) or "avrupa" in _normalize_tr(district_pref)
    want_ist = want_ist_anadolu or want_ist_avrupa or any("istanbul" in t for t in norm_targets)
    other_cities = [t for t in norm_targets if "istanbul" not in t]

    ranked: list[tuple[int, dict[str, str]]] = []
    for entry in ISTANBUL_TECH_DIRECTORY:
        tags_norm = _normalize_tr(entry["tags"])
        loc_norm = _normalize_tr(entry["location"])
        city_match = False
        bonus = 0
        if want_ist and "istanbul" in loc_norm:
            city_match = True
            if want_ist_anadolu and any(_normalize_tr(d) in loc_norm for d in ISTANBUL_ANADOLU):
                bonus += 3
            if want_ist_avrupa and any(_normalize_tr(d) in loc_norm for d in ISTANBUL_AVRUPA):
                bonus += 3
        for oc in other_cities:
            if oc in loc_norm:
                city_match = True
                bonus += 3
        if not city_match:
            continue
        match_score = sum(1 for t in role_terms if t in tags_norm) + bonus
        ranked.append((match_score, entry))

    ranked.sort(key=lambda x: -x[0])
    for _, entry in ranked[:limit]:
        results.append(
            {
                "company_name": entry["company_name"],
                "title": f"{kw_label.title()} / Doğrudan Staj Başvurusu",
                "source": "teknopark",
                "url": "",
                "website": entry["website"],
                "location": entry["location"],
                "work_mode": "Yüz yüze / Hibrit",
                "description": f"Açık ilan değil; teknopark/teknoloji ekosisteminde doğrudan İK e-postasına staj başvurusu için önerilen şirket. Çalışma alanları: {entry['tags']}.",
                "company_type": entry["company_type"],
            }
        )
    return results


def ai_evaluate_opportunities_with_instructions(
    opportunities: list[dict[str, Any]],
    profile: dict[str, Any],
) -> list[dict[str, Any]]:
    """Kullanıcının serbest metin AI talimatlarına göre ilanları yapay zekayla 1.0-5.0 arası yeniden puanlar."""
    from .ai_helper import ai_is_configured, generate_json

    instructions = (profile.get("ai_instructions") or "").strip()
    if not ai_is_configured() or not instructions or not opportunities:
        return []

    subset = opportunities[:25]
    compact = [
        {
            "id": o["id"],
            "company": o["company_name"],
            "title": o["title"],
            "location": o["location"],
            "source": o["source"],
            "desc": (o.get("description") or "")[:180],
        }
        for o in subset
    ]
    prompt = (
        "Kullanıcının staj/iş arama kurallarına göre aşağıdaki ilanları değerlendir ve her biri için 1.0 ile 5.0 arası yeni puan ile 1 kısa Türkçe gerekçe ver.\n"
        f"Kullanıcı profili: {profile.get('department')} ({profile.get('grade')}), Hedef iller: {', '.join(profile.get('target_cities') or [])}\n"
        f"KULLANICININ ÖZEL KURALLARI (EN YÜKSEK ÖNCELİK): {instructions[:1000]}\n"
        'Yanıt JSON şeması: {"scores": [{"id": 1, "score": 4.7, "reason": "AI kuralı: ..."}]}\n'
        f"İLANLAR:\n{json.dumps(compact, ensure_ascii=False)}"
    )
    res = generate_json(prompt, timeout=35)
    if not res or not isinstance(res.get("scores"), list):
        return []
    out: list[dict[str, Any]] = []
    for item in res["scores"]:
        if not isinstance(item, dict) or "id" not in item or "score" not in item:
            continue
        try:
            sc = round(max(1.0, min(5.0, float(item["score"]))), 1)
            out.append({"id": int(item["id"]), "score": sc, "reason": str(item.get("reason") or "AI özel kural değerlendirmesi")[:120]})
        except (TypeError, ValueError):
            continue
    return out


def _guess_company_from_hit(title: str, url: str) -> str:
    for sep in (" - ", " | ", " – ", " — "):
        parts = [p.strip() for p in title.split(sep) if p.strip()]
        if len(parts) >= 2:
            for part in reversed(parts):
                low = part.lower()
                if not any(s in low for s in ("kariyer", "linkedin", "indeed", "youthall", "toptalent", "coderspace", "techcareer", "secretcv", "yenibiriş", "yenibiris", "glassdoor", "eleman", "ilan", "iş")):
                    if 2 <= len(part) <= 50:
                        return part
    domain = urlparse(url).netloc.lower().replace("www.", "")
    root = domain.split(".")[0] if domain else "Şirket"
    return root.replace("-", " ").title()


def fetch_manual_url_info(url: str, company_name: str = "", title: str = "") -> dict[str, Any]:
    """Kullanıcının yapıştırdığı ilan veya şirket sayfasını okuyup bilgileri çıkarır."""
    page_title = title
    description = ""
    website = ""

    if url:
        parsed = urlparse(url)
        if parsed.scheme in ("http", "https"):
            domain = parsed.netloc.lower().replace("www.", "")
            if not any(s in domain for s in ("linkedin.com", "kariyer.net", "indeed.com", "youthall.com", "toptalent.co", "glassdoor", "eleman.net", "yenibiris.com", "techcareer.net")):
                website = f"{parsed.scheme}://{parsed.netloc}"
            try:
                resp = sayfa_al(url, HEADERS, 12)
                if resp.status_code == 200:
                    soup = BeautifulSoup(resp.text, COZUCU)
                    if not page_title and soup.title:
                        page_title = soup.title.get_text(" ", strip=True)[:120]
                    meta_desc = soup.find("meta", attrs={"name": "description"})
                    if meta_desc and meta_desc.get("content"):
                        description = str(meta_desc.get("content")).strip()
                    else:
                        body_text = soup.get_text(" ", strip=True)
                        description = re.sub(r"\s+", " ", body_text)[:900]
            except Exception:
                pass

    if not company_name:
        company_name = _guess_company_from_hit(page_title or "Şirket", url or "")
    if not page_title:
        page_title = "Staj Başvurusu"

    return {
        "company_name": company_name.strip(),
        "title": page_title.strip(),
        "url": url.strip(),
        "website": website,
        "description": description.strip(),
        "source": "manuel",
    }
