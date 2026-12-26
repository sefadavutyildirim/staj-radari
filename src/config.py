"""Yerel yapılandırma ve dosya yolları. Hiçbir kişisel veri kodda tutulmaz."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

# Yalnız isteğe bağlı yerel .env dosyasını yükle
_custom_env = os.environ.get("STAJ_RADARI_ENV")
if _custom_env and Path(_custom_env).exists():
    load_dotenv(_custom_env, override=False)
load_dotenv(BASE_DIR / ".env", override=False)

DATA_DIR = BASE_DIR / "data"
CV_DIR = DATA_DIR / "cv"
UPLOAD_DIR = DATA_DIR / "yuklenen"
DRAFTS_DIR = DATA_DIR / "taslaklar"
DB_PATH = DATA_DIR / "staj_radari.db"
PROFILE_PATH = DATA_DIR / "profil.json"
SETTINGS_PATH = DATA_DIR / "ayarlar.json"


# Uygulama şifresiyle bağlanabilen sağlayıcılar: (SMTP adresi, SMTP portu, IMAP adresi)
MAIL_SUNUCULARI: dict[str, tuple[str, int, str]] = {
    **dict.fromkeys(("gmail.com", "googlemail.com"), ("smtp.gmail.com", 587, "imap.gmail.com")),
    **dict.fromkeys(("yandex.com", "yandex.com.tr"), ("smtp.yandex.com", 465, "imap.yandex.com")),
    **dict.fromkeys(("icloud.com", "me.com", "mac.com"), ("smtp.mail.me.com", 587, "imap.mail.me.com")),
}
# Microsoft kişisel hesaplarda uygulama şifresini kabul etmiyor
MICROSOFT_ALANLARI = ("outlook.com", "outlook.com.tr", "hotmail.com", "hotmail.com.tr", "live.com", "windowslive.com", "msn.com")


def mail_alani(adres: str) -> str:
    return (adres or "").strip().lower().rpartition("@")[2]


def ensure_dirs() -> None:
    """Kullanıcı veri klasörlerini oluşturur."""
    for folder in (DATA_DIR, CV_DIR, UPLOAD_DIR, DRAFTS_DIR):
        folder.mkdir(parents=True, exist_ok=True)


DEFAULT_PROFILE: dict[str, Any] = {
    "completed": False,
    "full_name": "",
    "ad_onayli": False,  # adını ve soyadını formda kendisi kaydettiyse True; değilse yapay zekaya metin gitmez
    "email": "",
    "phone": "",
    "linkedin": "",
    "github": "",
    "portfolio": "",
    "university": "",
    "department": "",
    "grade": "2. Sınıf",
    "gpa": "",
    "target_roles": [],
    "skills": [],
    "languages": ["Türkçe (Anadil)", "İngilizce (B2)"],
    "internship_type": "zorunlu",  # zorunlu | gonullu
    "school_insurance": True,
    "term": "Bahar Dönemi",
    "start_date": "",
    "end_date": "",
    "work_days": 20,
    "city": "İstanbul",
    "target_cities": ["İstanbul (Anadolu Yakası)", "İstanbul (Avrupa Yakası)"],
    "district_pref": "Fark etmez",  # Geriye dönük uyumluluk
    "district_details": "",
    "work_modes": ["Yüz yüze", "Hibrit", "Uzaktan"],
    "company_priorities": ["Teknopark", "Girişim (Startup)", "Kurumsal", "KOBİ / Ajans"],
    "ai_instructions": "",
    "summary": "",
    "projects": [],
    "experience": [],
    "certificates": [],
    "has_existing_cv": False,
    "existing_cv_filename": "",
    "existing_cv_text": "",
    "ai_cv_suggestions": [],
    "ai_cv_powered": False,
    "alan_cvleri": [],  # her alan için: alan, baslik, ozet, yetkinlikler, projeler, pdf, docx, html
    "master_cv_pdf": "",
    "master_cv_docx": "",
    "master_cv_html": "",
}


AI_SAGLAYICILAR = ("none", "gemini", "groq", "openai", "ollama")
EN_COK_GUNLUK_MAIL = 60

DEFAULT_SETTINGS: dict[str, Any] = {
    "ai_provider": os.environ.get("AI_PROVIDER", "none"),
    "ai_api_key": os.environ.get("AI_API_KEY", ""),
    "ai_model": os.environ.get("AI_MODEL", ""),
    "ollama_url": os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434"),
    "send_mode": "draft",  # draft | smtp
    "smtp_host": os.environ.get("SMTP_HOST", "smtp.gmail.com"),
    "smtp_port": int(os.environ.get("SMTP_PORT", "587")),
    "smtp_user": os.environ.get("SMTP_USER", ""),
    "smtp_password": os.environ.get("SMTP_PASSWORD", ""),
    "imap_host": os.environ.get("IMAP_HOST", "imap.gmail.com"),
    "imap_port": int(os.environ.get("IMAP_PORT", "993")),
    "daily_email_limit": int(os.environ.get("DAILY_EMAIL_LIMIT", "25")),
    "min_delay_sec": 15,
    "max_delay_sec": 35,
    "followup_days": 3,
}


def load_profile() -> dict[str, Any]:
    ensure_dirs()
    profile = dict(DEFAULT_PROFILE)
    if PROFILE_PATH.exists():
        try:
            saved = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                profile.update(saved)
                # Eski profil formatından target_cities geçişi
                if "target_cities" not in saved or not isinstance(saved.get("target_cities"), list):
                    old_city = (saved.get("city") or "").strip()
                    old_pref = (saved.get("district_pref") or "").strip().lower()
                    if old_city:
                        if "istanbul" in old_city.lower():
                            if "anadolu" in old_pref:
                                profile["target_cities"] = ["İstanbul (Anadolu Yakası)"]
                            elif "avrupa" in old_pref:
                                profile["target_cities"] = ["İstanbul (Avrupa Yakası)"]
                            else:
                                profile["target_cities"] = ["İstanbul (Anadolu Yakası)", "İstanbul (Avrupa Yakası)"]
                        else:
                            profile["target_cities"] = [old_city]
        except Exception:
            pass
    return profile


def save_profile(data: dict[str, Any]) -> dict[str, Any]:
    ensure_dirs()
    profile = load_profile()
    profile.update(data)
    PROFILE_PATH.write_text(
        json.dumps(profile, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return profile


def load_settings(mask_secrets: bool = False) -> dict[str, Any]:
    ensure_dirs()
    settings = dict(DEFAULT_SETTINGS)
    if SETTINGS_PATH.exists():
        try:
            saved = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(saved, dict):
                settings.update(saved)
        except Exception:
            pass
    if mask_secrets:
        masked = dict(settings)
        masked["has_ai_api_key"] = bool(settings.get("ai_api_key"))
        masked["has_smtp_password"] = bool(settings.get("smtp_password"))
        masked["ai_api_key"] = ""
        masked["smtp_password"] = ""
        return masked
    return settings


def save_settings(data: dict[str, Any]) -> dict[str, Any]:
    ensure_dirs()
    current = load_settings(mask_secrets=False)
    data = {k: v.strip() if isinstance(v, str) else v for k, v in data.items()}
    # Google şifreyi dörderli gruplarla gösterir; kopyalanınca araya giren boşluklar girişi bozar
    sifre = "".join(str(data.get("smtp_password") or "").split())
    if len(sifre) == 16 and sifre.isalpha():
        data["smtp_password"] = sifre
    if data.get("ai_provider", "none") not in ("none", current["ai_provider"]) and not data.get("ai_api_key"):
        current["ai_api_key"] = ""  # eski sağlayıcının anahtarı yenisine gitmesin
    eski_sunucu = (current["smtp_host"], current["imap_host"])
    for key, value in data.items():
        if key in ("ai_api_key", "smtp_password") and value == "":
            # Boş bırakıldıysa kayıtlı şifreyi koru (clear_secrets açık değilse)
            continue
        if key == "ai_provider" and value not in AI_SAGLAYICILAR:
            continue
        if key in ("smtp_port", "imap_port", "daily_email_limit", "min_delay_sec", "max_delay_sec", "followup_days"):
            try:
                current[key] = int(value)
            except (TypeError, ValueError):
                pass
        elif key in DEFAULT_SETTINGS:
            current[key] = value
    current["daily_email_limit"] = min(max(current["daily_email_limit"], 1), EN_COK_GUNLUK_MAIL)
    # Bilinen adreste sunucuyu kullanıcı yazmasın; elle girilmiş özel sunucuya dokunma
    sunucu = MAIL_SUNUCULARI.get(mail_alani(current["smtp_user"])) if data.get("smtp_user") else None
    if sunucu and (not data.get("smtp_host") or data["smtp_host"] in {s[0] for s in MAIL_SUNUCULARI.values()}):
        current["smtp_host"], current["smtp_port"], current["imap_host"] = sunucu
        current["imap_port"] = 993
    if not data.get("smtp_password") and any(e and e != y for e, y in zip(eski_sunucu, (current["smtp_host"], current["imap_host"]))):
        current["smtp_password"] = ""  # eski mail şirketinin şifresi yenisine gitmesin
    if data.get("clear_smtp_password"):
        current["smtp_password"] = ""
    if data.get("clear_ai_api_key"):
        current["ai_api_key"] = ""

    SETTINGS_PATH.write_text(
        json.dumps(current, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return load_settings(mask_secrets=True)
