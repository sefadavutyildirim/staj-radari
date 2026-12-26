"""CV okuma, denetleme, onaylı güncelleme ve pozisyona özel PDF/HTML üretimi."""
from __future__ import annotations

import html
import os
import re
import zipfile
from itertools import islice
from pathlib import Path
from typing import Any

from fpdf import FPDF

from . import config
from .ai_helper import ai_gonderebilir, ai_is_configured, generate_json, generate_text


def _slugify(text: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ ", "cgiosuCGIOSU-")
    cleaned = text.translate(tr_map)
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "", cleaned).strip("-").lower()
    return cleaned[:48] or "ozgecmis"


def alan_slug(alan: str) -> str:
    return "_".join(w.capitalize() for w in _slugify(alan).split("-") if w)[:40] or "Alan"


EN_COK_CV_SAYFA = 30
EN_COK_CV_HARF = 200_000
EN_COK_WORD_BAYT = 60 * 1024 * 1024  # Word dosyası sıkıştırılmış pakettir; açılınca belleği dolduracak dosya okunmaz
EN_COK_WORD_YAZI = 4 * 1024 * 1024


def extract_text_from_file(file_path: Path) -> str:
    """PDF, DOCX, TXT veya MD dosyasından metin çıkarır; olağan dışı büyük dosyanın yalnız başını okur ya da reddeder."""
    return _dosya_metni(file_path)[:EN_COK_CV_HARF]


def _dosya_metni(file_path: Path) -> str:
    suffix = file_path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(file_path))
        parts = [(page.extract_text() or "") for page in islice(reader.pages, EN_COK_CV_SAYFA)]
        return "\n".join(parts).strip()

    if suffix == ".docx":
        import docx

        with zipfile.ZipFile(file_path) as paket:
            if sum(d.file_size for d in paket.infolist()) > EN_COK_WORD_BAYT or any(d.file_size > EN_COK_WORD_YAZI for d in paket.infolist() if d.filename.endswith((".xml", ".rels"))):
                raise ValueError("Word dosyası olağan dışı büyük. PDF olarak kaydedip onu yükle.")
        doc = docx.Document(str(file_path))
        lines = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    lines.append(" | ".join(cells))
        return "\n".join(lines).strip()

    return file_path.read_text(encoding="utf-8", errors="ignore").strip()


SECTION_HEADERS = {
    "summary": ("profil", "özet", "ozet", "hakkımda", "hakkimda", "about", "summary", "profile"),
    "education": ("eğitim", "egitim", "education"),
    "skills": ("yetkinlikler", "beceriler", "teknik beceriler", "skills", "teknolojiler"),
    "projects": ("projeler", "projects"),
    "experience": ("deneyim", "iş deneyimi", "is deneyimi", "tecrübe", "tecrube", "experience"),
    "extras": ("kurslar ve dil", "kurslar", "sertifikalar", "diller", "yabancı dil", "certificates", "languages"),
}

TURKEY_CITIES = (
    "İstanbul", "Ankara", "İzmir", "Bursa", "Kocaeli", "Antalya", "Adana",
    "Konya", "Gaziantep", "Eskişehir", "Kayseri", "Mersin", "Samsun", "Sakarya",
)


def _split_cv_sections(cv_text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {"header": []}
    current = "header"
    for raw_line in cv_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        norm = re.sub(r"[^a-zçğıöşü\s]", "", line.lower()).strip()
        matched_sec = None
        if len(line) <= 36:
            for sec_key, aliases in SECTION_HEADERS.items():
                if norm in aliases:
                    matched_sec = sec_key
                    break
        if matched_sec:
            current = matched_sec
            sections.setdefault(current, [])
        else:
            sections.setdefault(current, []).append(line)
    return sections


def parse_basic_info_from_cv(cv_text: str) -> dict[str, Any]:
    """Yüklenen CV metninden temel iletişim ve link bilgilerini çıkarır."""
    found: dict[str, Any] = {}
    email_m = re.search(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}", cv_text)
    if email_m:
        found["email"] = email_m.group(0)

    phone_m = re.search(r"(\+?90[\s\-]?)?(0?\s*5\d{2}[\s\-]?\d{3}[\s\-]?\d{2}[\s\-]?\d{2})", cv_text)
    if phone_m:
        found["phone"] = re.sub(r"\s+", " ", phone_m.group(0)).strip()

    li_m = re.search(r"(https?://)?(www\.)?linkedin\.com/in/[a-zA-Z0-9\-_%]+", cv_text, re.I)
    if li_m:
        val = li_m.group(0)
        found["linkedin"] = val if val.startswith("http") else f"https://{val}"

    gh_m = re.search(r"(https?://)?(www\.)?github\.com/[a-zA-Z0-9\-_]+", cv_text, re.I)
    if gh_m:
        val = gh_m.group(0)
        found["github"] = val if val.startswith("http") else f"https://{val}"

    # Kişisel site / portföy (linkedin, github ve e-posta alan adı hariç)
    for m in re.finditer(r"\b(?:https?://)?(?:www\.)?([a-zA-Z0-9\-]+\.(?:com|com\.tr|dev|io|net|org|me))\b", cv_text, re.I):
        dom = m.group(1).lower()
        if any(skip in dom for skip in ("gmail.", "hotmail.", "outlook.", "yahoo.", "linkedin.", "github.", "example.", "asp.net", "vb.net", "ado.net", "socket.io")):
            continue
        # E-posta adresinin @ sonrası olmasın
        start_idx = m.start()
        if start_idx > 0 and cv_text[start_idx - 1] == "@":
            continue
        found["portfolio"] = f"https://{dom}"
        break

    return found


def _heuristic_parse_cv(cv_text: str) -> dict[str, Any]:
    """Yapay zeka anahtarı yokken bile Türkçe/İngilizce CV'den tüm profil alanlarını çıkarır."""
    data = parse_basic_info_from_cv(cv_text)
    sections = _split_cv_sections(cv_text)
    lower_all = cv_text.lower()

    # 1. Ad Soyad bilerek okunmaz: yanlış satırı ad sanmak gizliliği bozar, kullanıcı kendisi yazar
    header_lines = sections.get("header") or []

    # 2. Şehir
    for city in TURKEY_CITIES:
        if city.lower() in lower_all or city.lower().replace("i̇", "i") in lower_all:
            data["city"] = city
            break

    # 3. Staj türü ve dönemi
    if "zorunlu staj" in lower_all or "zorunlu" in lower_all:
        data["internship_type"] = "zorunlu"
        data["school_insurance"] = True
    elif "gönüllü staj" in lower_all or "gonullu staj" in lower_all:
        data["internship_type"] = "gonullu"

    if "bahar" in lower_all:
        data["term"] = "Bahar Dönemi"
    elif "yaz dönemi" in lower_all or "yaz staj" in lower_all:
        data["term"] = "Yaz Dönemi"
    elif "güz" in lower_all or "guz dönemi" in lower_all:
        data["term"] = "Güz Dönemi"

    days_m = re.search(r"(\d{2,3})\s*iş\s*günü", lower_all)
    if days_m:
        data["work_days"] = int(days_m.group(1))

    # 4. Sınıf & GNO
    grade_m = re.search(r"([1-4])\.\s*sınıf", lower_all)
    if grade_m:
        data["grade"] = f"{grade_m.group(1)}. Sınıf"
    gpa_m = re.search(r"(?:gno|gpa|ortalama)\s*[:\-]?\s*(\d[.,]\d{1,2})", lower_all)
    if gpa_m:
        data["gpa"] = gpa_m.group(1).replace(",", ".")

    # 5. Eğitim (Üniversite ve Bölüm)
    edu_lines = sections.get("education") or []
    for line in edu_lines + header_lines:
        if "üniversite" in line.lower() or "universite" in line.lower() or "university" in line.lower():
            clean_line = re.sub(r"\b20\d{2}\s*[-–]\s*(?:20\d{2}|devam|beklenen|\w+).*$", "", line, flags=re.I).strip(" ·-|")
            parts = [p.strip() for p in re.split(r"[·|\-–,]", clean_line) if p.strip()]
            for p in parts:
                if "üniversite" in p.lower() or "universite" in p.lower() or "university" in p.lower():
                    data.setdefault("university", p)
                elif not any(k in p.lower() for k in ("ön lisans", "on lisans", "lisans", "yüksek lisans", "beklenen")):
                    if len(p) >= 4:
                        data.setdefault("department", p)
            if data.get("university"):
                break

    # 6. Özet ve hedef alanlar
    sum_lines = sections.get("summary") or []
    if sum_lines:
        data["summary"] = " ".join(sum_lines)[:700]
        joined_sum = " ".join(sum_lines)
        role_m = re.search(r"(?:staj yapmak istediğim alanlar|hedef alanlar|ilgi alanları|hedef roller)\s*:\s*([^\n.]+)", joined_sum, re.I)
        if role_m:
            roles = [r.strip(" .;•-") for r in re.split(r"[,;/]", role_m.group(1)) if r.strip()]
            if roles:
                data["target_roles"] = roles[:8]

    if not data.get("target_roles") and data.get("department"):
        data["target_roles"] = [f"{data['department']} Stajyeri"]

    # 7. Yetkinlikler (parantez içindeki virgülleri bölmeden ve satır kırılımlarını birleştirerek)
    skill_lines = sections.get("skills") or []
    if skill_lines:
        joined_skills = " ".join(re.sub(r"^[•\-*]\s*", "", ln) for ln in skill_lines)
        joined_skills = re.sub(r"(?:bildiğim|yaptığım işler|teknik beceriler|araçlar)\s*:", ",", joined_skills, flags=re.I)
        # Parantez dışındaki virgül / noktalı virgül / orta noktaya göre böl
        raw_tokens = re.split(r"[,·|;](?![^(]*\))", joined_skills)
        skills: list[str] = []
        for item in raw_tokens:
            tok = re.sub(r"\s+", " ", item).strip(" .•-")
            if 2 <= len(tok) <= 55 and tok not in skills:
                skills.append(tok)
        if skills:
            data["skills"] = skills[:20]

    # 8. Projeler
    proj_lines = sections.get("projects") or []
    projects: list[dict[str, str]] = []
    for line in proj_lines:
        clean = re.sub(r"^[•\-*]\s*", "", line).strip()
        if ":" in clean:
            head, desc = clean.split(":", 1)
            head = head.strip()
            if 2 <= len(head) <= 70:
                tech = ""
                par = re.search(r"\(([^)]+)\)", head)
                if par:
                    tech = par.group(1).strip()
                    head = re.sub(r"\([^)]+\)", "", head).strip()
                projects.append({"name": head, "tech": tech, "desc": desc.strip()[:260]})
    if projects:
        data["projects"] = projects[:8]

    # 9. Deneyimler
    exp_lines = sections.get("experience") or []
    experiences: list[dict[str, str]] = []
    idx = 0
    while idx < len(exp_lines):
        line = re.sub(r"^[•\-*]\s*", "", exp_lines[idx]).strip()
        if any(sep in line for sep in ("·", " - ", " | ")) or re.search(r"\b20\d{2}\b", line):
            parts = [p.strip() for p in re.split(r"[·|]", line) if p.strip()]
            org = parts[0] if parts else line
            role = parts[1] if len(parts) > 1 else ""
            desc_parts = []
            nxt = idx + 1
            while nxt < len(exp_lines) and not re.search(r"\b20\d{2}\b", exp_lines[nxt]) and "·" not in exp_lines[nxt]:
                desc_parts.append(re.sub(r"^[•\-*]\s*", "", exp_lines[nxt]).strip())
                nxt += 1
            experiences.append({"role": role or org, "org": org if role else "", "desc": " ".join(desc_parts)[:260]})
            idx = nxt
        else:
            idx += 1
    if experiences:
        data["experience"] = experiences[:6]

    # 10. Diller ve sertifikalar
    extra_text = " ".join(sections.get("extras") or [])
    if extra_text:
        lang_m = re.search(r"(?:dil|diller|yabancı dil)\s*:\s*([^|\n]+)", extra_text, re.I)
        if lang_m:
            langs = [x.strip() for x in lang_m.group(1).split(",") if x.strip()]
            if langs:
                data["languages"] = langs[:5]
        cert_m = re.search(r"(?:kurslar|sertifikalar)\s*:\s*([^|\n]+)", extra_text, re.I)
        if cert_m:
            certs = [x.strip() for x in cert_m.group(1).split(",") if x.strip()]
            if certs:
                data["certificates"] = certs[:8]

    return data


_AI_METIN = {"email", "phone", "linkedin", "github", "portfolio", "university", "department", "grade", "gpa", "internship_type", "term", "city", "summary"}
_AI_LISTE = {"target_roles", "skills", "languages", "certificates"}
_AI_KAYIT = {"projects": ("name", "tech", "desc"), "experience": ("role", "org", "desc")}


def _ai_profili(gelen: dict[str, Any]) -> dict[str, Any]:
    """Yapay zekadan yalnız istenen alanlar, istenen türde alınır; beklenmedik cevap profili bozamaz, ayar değiştiremez."""
    yazi = lambda v: str(v).strip() if isinstance(v, (str, int, float)) and not isinstance(v, bool) else ""
    out: dict[str, Any] = {k: yazi(gelen.get(k)) for k in _AI_METIN}
    for k in _AI_LISTE:
        out[k] = [y for v in gelen[k] if (y := yazi(v))] if isinstance(gelen.get(k), list) else []
    for k, alanlar in _AI_KAYIT.items():
        kayitlar = [{a: yazi(v.get(a)) for a in alanlar} for v in gelen[k] if isinstance(v, dict)] if isinstance(gelen.get(k), list) else []
        out[k] = [v for v in kayitlar if v[alanlar[0]]]
    if isinstance(gelen.get("school_insurance"), bool):
        out["school_insurance"] = gelen["school_insurance"]
    gun = yazi(gelen.get("work_days"))
    if gun.isdigit() and 1 <= int(gun) <= 300:
        out["work_days"] = int(gun)
    return {k: v for k, v in out.items() if v not in ("", [])}


def extract_structured_profile_from_cv(cv_text: str) -> dict[str, Any]:
    """CV metninden hem tüm profil alanlarını hem de (AI aktifse) yapay zeka önerilerini çıkarır."""
    heuristic = _heuristic_parse_cv(cv_text)
    ai_suggestions: list[dict[str, Any]] = []
    ai_powered = False

    if ai_gonderebilir() and cv_text.strip():
        prompt = (
            "Aşağıdaki özgeçmişi (CV) incele ve iki şey çıkar:\n"
            "1) 'profile': Tüm bilgileri eksiksiz yapılandırılmış JSON alanlarına doldur.\n"
            "2) 'suggestions': Türkiye staj piyasasına göre en yüksek etkiyi yaratacak 4-6 adet somut CV iyileştirme önerisi.\n\n"
            "JSON şeması tam olarak şöyle olsun:\n"
            "{\n"
            '  "profile": {\n'
            '    "full_name": "", "email": "", "phone": "", "linkedin": "", "github": "", "portfolio": "",\n'
            '    "university": "", "department": "", "grade": "2. Sınıf", "gpa": "",\n'
            '    "target_roles": ["..."], "skills": ["..."], "languages": ["..."], "certificates": ["..."],\n'
            '    "internship_type": "zorunlu", "school_insurance": true, "term": "Bahar Dönemi",\n'
            '    "work_days": 20, "city": "İstanbul", "summary": "",\n'
            '    "projects": [{"name": "", "tech": "", "desc": ""}],\n'
            '    "experience": [{"role": "", "org": "", "desc": ""}]\n'
            "  },\n"
            '  "suggestions": [\n'
            "    {\n"
            '      "id": "ai_1", "severity": "yuksek|orta|dusuk", "category": "Özet|Yetkinlik|Proje|Staj Avantajı|ATS",\n'
            '      "title": "Kısa başlık", "detail": "Neden önemli ve tam olarak ne değişecek",\n'
            '      "auto_applicable": true,\n'
            '      "patch_field": "summary|skills|target_roles|languages|",\n'
            '      "patch_value": "Eğer otomatik uygulanacaksa yeni metin veya liste"\n'
            "    }\n"
            "  ]\n"
            "}\n\n"
            f"CV METNİ:\n{cv_text[:5500]}"
        )
        ai_result = generate_json(prompt, cv_metni=cv_text, site=heuristic.get("portfolio") or "")
        if ai_result and isinstance(ai_result.get("profile"), dict):
            ai_powered = True
            # AI'dan dolu gelen alanları temel ayrıştırmanın üstüne yaz
            heuristic.update(_ai_profili(ai_result["profile"]))
            raw_sugs = ai_result.get("suggestions")
            if isinstance(raw_sugs, list):
                for idx, s in enumerate(raw_sugs[:6], start=1):
                    if not isinstance(s, dict) or not s.get("title"):
                        continue
                    ai_suggestions.append(
                        {
                            "id": str(s.get("id") or f"ai_{idx}"),
                            "severity": s.get("severity") if s.get("severity") in ("yuksek", "orta", "dusuk") else "orta",
                            "category": f"AI · {s.get('category', 'Öneri')}",
                            "title": str(s.get("title", "")).strip(),
                            "detail": str(s.get("detail", "")).strip(),
                            "auto_applicable": bool(s.get("auto_applicable", False)),
                            "patch_field": str(s.get("patch_field") or ""),
                            "patch_value": s.get("patch_value"),
                            "source": "ai",
                        }
                    )

    return {
        "profile_fields": heuristic,
        "ai_suggestions": ai_suggestions,
        "ai_powered": ai_powered,
    }


def analyze_cv(profile: dict[str, Any], cv_text: str = "") -> dict[str, Any]:
    """Mevcut CV'yi ve profil bilgilerini denetler, onaylanabilir güncelleme önerileri döndürür."""
    text = (cv_text or profile.get("existing_cv_text") or "").strip()
    lower_text = text.lower()
    words = re.findall(r"\w+", text)
    word_count = len(words)

    suggestions: list[dict[str, Any]] = []
    strengths: list[str] = []
    score = 100

    if not text:
        return {
            "has_cv": False,
            "score": 0,
            "word_count": 0,
            "strengths": [],
            "suggestions": [
                {
                    "id": "create_from_profile",
                    "severity": "yuksek",
                    "category": "Temel CV",
                    "title": "Profil bilgilerinden sıfırdan temiz CV oluştur",
                    "detail": "Henüz yüklü bir CV yok. Profilindeki eğitim, staj şartları, yetkinlik ve projelerle tek sayfalık otomatik eleme sistemine uyumlu CV üretebiliriz.",
                    "auto_applicable": True,
                }
            ],
            "ai_powered": False,
            "ai_configured": ai_is_configured(),
            "ai_note": "",
        }

    # 1. İletişim bilgileri
    has_email = bool(re.search(r"@", text))
    has_phone = bool(re.search(r"5\d{2}", text))
    if has_email and has_phone:
        strengths.append("Temel iletişim bilgileri (e-posta ve telefon) mevcut.")
    else:
        score -= 12
        suggestions.append(
            {
                "id": "add_contact",
                "severity": "yuksek",
                "category": "İletişim",
                "title": "Eksik iletişim bilgilerini ekle",
                "detail": "CV metninde e-posta veya telefon numarası eksik görünüyor. Profildeki iletişim bilgilerin üst başlığa eklenecek.",
                "auto_applicable": True,
            }
        )

    # 2. LinkedIn / GitHub / Portföy
    has_links = any(k in lower_text for k in ("linkedin.com", "github.com", "behance", "portfolio"))
    if has_links:
        strengths.append("Dijital profil veya portföy bağlantısı yer alıyor.")
    else:
        score -= 10
        suggestions.append(
            {
                "id": "add_links",
                "severity": "orta",
                "category": "Dijital Profil",
                "title": "LinkedIn ve proje/portföy bağlantısı ekle",
                "detail": "İK uzmanları stajyer adaylarında ilk olarak LinkedIn ve (varsa) GitHub/portföy bağlantısına bakar.",
                "auto_applicable": True,
            }
        )

    # 3. Okul sigortası ve zorunlu staj vurgusu
    if profile.get("internship_type") == "zorunlu" and profile.get("school_insurance"):
        has_sgk = any(k in lower_text for k in ("sgk", "sigorta", "zorunlu staj"))
        if has_sgk:
            strengths.append("Zorunlu staj / okul sigortası bilgisi vurgulanmış.")
        else:
            score -= 12
            suggestions.append(
                {
                    "id": "add_sgk_badge",
                    "severity": "yuksek",
                    "category": "Staj Avantajı",
                    "title": "Zorunlu staj ve okul SGK sigortası bilgisini öne çıkar",
                    "detail": "Türkiye'deki şirketler sigortası okul tarafından karşılanan zorunlu stajyerleri çok daha hızlı kabul eder. Üst özete eklenmeli.",
                    "auto_applicable": True,
                }
            )

    # 4. Staj dönem ve tarih netliği
    has_dates = any(k in lower_text for k in ("bahar", "yaz", "iş günü", "is gunu", "dönem", "donem"))
    if not has_dates and (profile.get("term") or profile.get("work_days")):
        score -= 8
        suggestions.append(
            {
                "id": "add_internship_window",
                "severity": "orta",
                "category": "Zamanlama",
                "title": "Staj dönemi, tarih aralığı ve iş günü bilgisini ekle",
                "detail": f"İK'nın hızlı karar vermesi için '{profile.get('term', 'Bahar Dönemi')} - {profile.get('work_days', 20)} iş günü' bilgisi özette görünmeli.",
                "auto_applicable": True,
            }
        )

    # 5. Hedef pozisyon anahtar kelimeleri
    target_roles = [r.strip() for r in (profile.get("target_roles") or []) if r.strip()]
    missing_roles = [r for r in target_roles if r.lower() not in lower_text]
    if target_roles and len(missing_roles) == len(target_roles):
        score -= 12
        suggestions.append(
            {
                "id": "align_target_roles",
                "severity": "yuksek",
                "category": "Anahtar Kelime",
                "title": "Hedef pozisyon anahtar kelimelerini özete yerleştir",
                "detail": f"Hedef rollerin ({', '.join(target_roles[:4])}) CV metninde geçmiyor. Otomatik eleme sistemlerinden geçmek için bu ifadeleri eklemeliyiz.",
                "auto_applicable": True,
            }
        )
    elif target_roles:
        strengths.append("Hedef pozisyon anahtar kelimeleri CV içinde geçiyor.")

    # 6. Profil yetkinlikleri CV'de eksik mi?
    skills = [s.strip() for s in (profile.get("skills") or []) if s.strip()]
    missing_skills = [s for s in skills if s.lower() not in lower_text]
    if missing_skills:
        score -= 8
        suggestions.append(
            {
                "id": "sync_skills",
                "severity": "orta",
                "category": "Yetkinlikler",
                "title": f"Eksik {len(missing_skills)} yetkinliği CV'ye ekle",
                "detail": f"Profilinde olup CV'de görünmeyen yetkinlikler: {', '.join(missing_skills[:8])}.",
                "auto_applicable": True,
            }
        )

    # 7. Google XYZ Formülü (Eylem Fiili + Ölçülebilir Sonuç + Araç) kontrolü
    has_metrics = bool(re.search(r"(\d+\s*%|\d+\s*\+|\d+\s*(proje|kullanıcı|kullanici|kişi|kisi|saat|gün|gun|uygulama|satır|satir|örnek|ornek|soru|kayıt|kayit))", lower_text))
    has_action_verbs = bool(re.search(r"(geliştirdim|gelistirdim|oluşturdum|olusturdum|tasarladım|tasarladim|otomatik|optimize|analiz ettim|kurdum|yayına aldım|yayina aldim|built|developed|automated|analyzed|optimized)", lower_text))
    if has_metrics and has_action_verbs:
        strengths.append("Google XYZ (eylem fiili + ölçülebilir sonuç) mantığına uygun ifadeler var.")
    else:
        score -= 10
        suggestions.append(
            {
                "id": "add_metrics",
                "severity": "yuksek",
                "category": "Google XYZ Formülü",
                "title": "Proje ve deneyim maddelerini Google XYZ kalıbına çevir",
                "detail": "İK uzmanları 6-7 saniyede somut sonuç arar. 'Yaptım/çalıştım' yerine '[X sonucunu], [Y ölçütüyle], [Z aracını kullanarak] başardım' yaz. (Uydurma sayı ekleme; ders projesi, kayıt/kullanıcı adedi veya süre kullan.)",
                "auto_applicable": False,
            }
        )

    # 8. Kelime sayısı ve tek sayfa uyumu
    if word_count < 140:
        score -= 10
        suggestions.append(
            {
                "id": "expand_content",
                "severity": "yuksek",
                "category": "İçerik Derinliği",
                "title": "CV fazla kısa, ders projeleri veya kulüp çalışmalarını ekle",
                "detail": f"CV yaklaşık {word_count} kelime. 2. sınıf öğrencisi için ders projeleri, gönüllü işler ve teknik araçlarla 220-450 kelime arası idealdir.",
                "auto_applicable": True,
            }
        )
    elif word_count > 750:
        score -= 8
        suggestions.append(
            {
                "id": "trim_length",
                "severity": "dusuk",
                "category": "Özlülük",
                "title": "CV'yi tek sayfaya sığacak şekilde sadeleştir",
                "detail": f"CV yaklaşık {word_count} kelime. Staj başvurularında tek sayfa, taranması kolay yapı çok daha etkilidir.",
                "auto_applicable": True,
            }
        )
    else:
        strengths.append(f"CV uzunluğu dengeli ({word_count} kelime).")

    # 9. Dil bilgisi
    if not any(k in lower_text for k in ("ingilizce", "english", "almanca", "b1", "b2", "c1", "a2")):
        score -= 6
        suggestions.append(
            {
                "id": "add_languages",
                "severity": "dusuk",
                "category": "Yabancı Dil",
                "title": "Yabancı dil ve seviyesini ekle",
                "detail": "Şirketler özellikle teknik dokümantasyon okuma düzeyi için İngilizce seviyesini görmek ister.",
                "auto_applicable": True,
            }
        )

    # 10. Yapay zeka önerilerini birleştir (CV yüklemede kaydedilen veya istenirse canlı yenilenen)
    ai_suggestions = list(profile.get("ai_cv_suggestions") or [])
    ai_powered = bool(profile.get("ai_cv_powered") or ai_suggestions)
    ai_note = ""

    combined = ai_suggestions + suggestions

    return {
        "has_cv": True,
        "score": max(20, min(100, score)),
        "word_count": word_count,
        "strengths": strengths,
        "suggestions": combined,
        "ai_powered": ai_powered,
        "ai_configured": ai_is_configured(),
        "ai_note": ai_note,
    }


def generate_ai_suggestions_for_profile(profile: dict[str, Any]) -> list[dict[str, Any]]:
    """Yapay zeka aktifse mevcut CV ve profile göre yapılandırılmış onaylanabilir öneriler üretir."""
    if not ai_is_configured():
        return []
    cv_text = (profile.get("existing_cv_text") or "").strip()
    ai_inst = (profile.get("ai_instructions") or "").strip()
    prompt = (
        "Sen Senior İK Uzmanı ve Harvard/ATS CV denetçisisin. Aşağıdaki öğrenci profilini ve CV metnini "
        "Harvard/Jake's Resume tek sütun 1 sayfa standardı ve Google XYZ formülü (X sonucu, Y ölçütü, Z yöntemi - uydurma rakam eklemeden) "
        "açısından Türkiye staj piyasasına göre incele.\n"
        + (f"ÖNEMLİ - Kullanıcının kendi özel talimatları ve tercihleri (mutlaka dikkate al): {ai_inst[:700]}\n" if ai_inst else "")
        + "En yüksek etkiyi yaratacak 4-6 adet somut, onaylanabilir iyileştirme önerisi üret.\n"
        "JSON şeması:\n"
        '{"suggestions": [{"id": "ai_1", "severity": "yuksek|orta|dusuk", '
        '"category": "Harvard ATS|Google XYZ|Özet|Yetkinlik|Staj Avantajı", "title": "Kısa başlık", '
        '"detail": "Neden önemli ve tam olarak ne değişecek", "auto_applicable": true, '
        '"patch_field": "summary|skills|target_roles|languages|", "patch_value": "Yeni metin veya liste"}]}\n\n'
        f"Profil özeti: {profile.get('university')} {profile.get('department')} {profile.get('grade')}, "
        f"Hedef şehirler: {', '.join(profile.get('target_cities') or [profile.get('city') or ''])}, "
        f"Hedef roller: {', '.join(profile.get('target_roles') or [])}, "
        f"Yetkinlikler: {', '.join(profile.get('skills') or [])}.\n"
        f"CV:\n{cv_text[:4500]}"
    )
    res = generate_json(prompt)
    out: list[dict[str, Any]] = []
    if res and isinstance(res.get("suggestions"), list):
        for idx, s in enumerate(res["suggestions"][:6], start=1):
            if not isinstance(s, dict) or not s.get("title"):
                continue
            out.append(
                {
                    "id": str(s.get("id") or f"ai_{idx}"),
                    "severity": s.get("severity") if s.get("severity") in ("yuksek", "orta", "dusuk") else "orta",
                    "category": f"AI · {s.get('category', 'Öneri')}",
                    "title": str(s.get("title", "")).strip(),
                    "detail": str(s.get("detail", "")).strip(),
                    "auto_applicable": bool(s.get("auto_applicable", False)),
                    "patch_field": str(s.get("patch_field") or ""),
                    "patch_value": s.get("patch_value"),
                    "source": "ai",
                }
            )
    return out


def _build_summary(profile: dict[str, Any], opportunity: dict[str, Any] | None = None) -> str:
    """Genel veya pozisyona özel profesyonel Türkçe özet oluşturur."""
    dept = profile.get("department") or "Üniversite"
    grade = profile.get("grade") or ""
    uni = profile.get("university") or ""
    roles = [r.strip() for r in (profile.get("target_roles") or []) if r.strip()]
    skills = [s.strip() for s in (profile.get("skills") or []) if s.strip()]
    term = profile.get("term") or "Bahar Dönemi"
    work_days = profile.get("work_days") or ""

    staj_bilgisi = ""
    if profile.get("internship_type") == "zorunlu":
        staj_bilgisi = f"{term} kapsamında zorunlu staj"
        if profile.get("school_insurance"):
            staj_bilgisi += " (SGK sigortası üniversite tarafından karşılanmaktadır)"
    else:
        staj_bilgisi = f"{term} kapsamında gönüllü staj"
    if work_days:
        staj_bilgisi += f", {work_days} iş günü"
    if profile.get("start_date"):
        staj_bilgisi += f" (başlangıç: {profile.get('start_date')})"

    if opportunity:
        company = opportunity.get("company_name") or "ekibiniz"
        title = opportunity.get("title") or (roles[0] if roles else "Stajyer")
        desc = (opportunity.get("description") or "").lower()
        matched_skills = [s for s in skills if s.lower() in desc]
        highlight = matched_skills[:5] if matched_skills else skills[:5]

        if ai_is_configured():
            ai_inst = (profile.get("ai_instructions") or "").strip()
            ai_prompt = (
                f"Türkçe, en fazla 3 cümlelik, abartısız ve somut bir CV özet paragrafı yaz.\n"
                f"Aday: {uni} {dept} {grade}. Yetkinlikler: {', '.join(highlight)}.\n"
                f"Staj şartı: {staj_bilgisi}.\n"
                f"Hedef şirket: {company}, Pozisyon: {title}.\n"
                + (f"Adayın özel kuralları/tercihleri: {ai_inst[:500]}\n" if ai_inst else "")
                + f"İlan özeti: {(opportunity.get('description') or '')[:800]}"
            )
            ai_sum = generate_text(ai_prompt)
            if ai_sum:
                return ai_sum.strip()

        skill_part = f" {', '.join(highlight)} alanlarında pratik proje deneyimine sahibim." if highlight else ""
        return (
            f"{uni} {dept} {grade} öğrencisiyim. {company} bünyesindeki {title} pozisyonu için "
            f"{staj_bilgisi} kapsamında ekibe aktif katkı sunmak istiyorum.{skill_part}"
        ).strip()

    if profile.get("summary") and not opportunity:
        base = profile["summary"].strip()
        if profile.get("school_insurance") and "sigorta" not in base.lower() and "sgk" not in base.lower():
            base += f" {staj_bilgisi.capitalize()} ile katılım sağlayabilirim."
        return base

    role_text = ", ".join(roles[:3]) if roles else f"{dept} alanı"
    skill_text = f" Öne çıkan araç ve yetkinliklerim: {', '.join(skills[:6])}." if skills else ""
    return (
        f"{uni} {dept} {grade} öğrencisiyim. {role_text} odağında {staj_bilgisi} arıyorum."
        f"{skill_text} Öğrenmeye hızlı, ekip çalışmasına uyumlu ve teslim odaklı bir adayım."
    ).strip()


def apply_approved_suggestions(profile: dict[str, Any], approved_ids: list[str]) -> dict[str, Any]:
    """Kullanıcının onayladığı kural ve yapay zeka CV önerilerini profile işleyerek güncel ana CV'yi üretir."""
    updated = dict(profile)
    approved_set = set(approved_ids)

    # 1. Onaylanan AI önerilerindeki doğrudan alan yamalarını uygula
    for sug in (profile.get("ai_cv_suggestions") or []):
        if sug.get("id") not in approved_set:
            continue
        pfield = sug.get("patch_field")
        pval = sug.get("patch_value")
        if not pfield or pval in (None, "", []):
            continue
        if pfield == "summary" and isinstance(pval, str):
            updated["summary"] = pval.strip()
        elif pfield in ("skills", "target_roles", "languages") and isinstance(pval, (str, list)):
            items = [x.strip() for x in pval.split(",") if x.strip()] if isinstance(pval, str) else [x.strip() for x in pval if isinstance(x, str) and x.strip()]
            existing = list(updated.get(pfield) or [])
            for item in items:
                if item.lower() not in [e.lower() for e in existing]:
                    existing.append(item)
            updated[pfield] = existing

    # 2. Onaylanan kural tabanlı önerileri uygula
    if any(i in approved_set for i in ("create_from_profile", "add_sgk_badge", "add_internship_window", "align_target_roles")):
        updated["summary"] = _build_summary(updated, opportunity=None)
    if "add_languages" in approved_set and not updated.get("languages"):
        updated["languages"] = ["Türkçe (Anadil)", "İngilizce (B1-B2)"]
    return updated


def _find_unicode_fonts() -> tuple[str | None, str | None]:
    """Türkçe karakterleri sorunsuz basacak sistem TTF fontlarını (normal, kalın) bulur."""
    candidates = [
        # Windows
        (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
        (r"C:\Windows\Fonts\calibri.ttf", r"C:\Windows\Fonts\calibrib.ttf"),
        (r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\segoeuib.ttf"),
        # macOS
        ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
        # Linux
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
    ]
    for regular, bold in candidates:
        if os.path.exists(regular):
            return regular, (bold if os.path.exists(bold) else regular)
    return None, None


def _prioritize_list(items: list[str], reference_text: str) -> list[str]:
    if not reference_text:
        return items
    ref = reference_text.lower()
    matched = [x for x in items if x.lower() in ref]
    rest = [x for x in items if x.lower() not in ref]
    return matched + rest


def _render_cv_html(cv_data: dict[str, Any]) -> str:
    esc = html.escape
    contacts = [
        c
        for c in [
            cv_data.get("city"),
            cv_data.get("email"),
            cv_data.get("phone"),
            cv_data.get("linkedin"),
            cv_data.get("github"),
            cv_data.get("portfolio"),
        ]
        if c
    ]
    projects_html = "".join(
        f"<li><strong>{esc(p.get('name', ''))}</strong>"
        + (f" <span>({esc(p.get('tech', ''))})</span>" if p.get("tech") else "")
        + (f": {esc(p.get('desc', ''))}" if p.get("desc") else "")
        + "</li>"
        for p in cv_data.get("projects", [])
        if p.get("name") or p.get("desc")
    )
    exp_html = "".join(
        f"<li><strong>{esc(e.get('role', ''))}</strong> - {esc(e.get('org', ''))}"
        + (f" <span>({esc(e.get('period', ''))})</span>" if e.get("period") else "")
        + (f"<br>{esc(e.get('desc', ''))}" if e.get("desc") else "")
        + "</li>"
        for e in cv_data.get("experience", [])
        if e.get("role") or e.get("org")
    )
    skills_html = "".join(f"<span class='chip'>{esc(s)}</span>" for s in cv_data.get("skills", []))
    langs_html = ", ".join(esc(l) for l in cv_data.get("languages", []))
    certs_html = "".join(f"<li>{esc(c)}</li>" for c in cv_data.get("certificates", []) if c)

    return f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="utf-8">
<title>{esc(cv_data['full_name'])} - Özgeçmiş</title>
<style>
  body {{ font-family: 'Segoe UI', Arial, sans-serif; color: #1f2937; max-width: 780px; margin: 24px auto; padding: 0 24px; line-height: 1.48; font-size: 13.5px; }}
  h1 {{ margin: 0 0 4px 0; font-size: 24px; color: #0f172a; }}
  .subtitle {{ color: #2563eb; font-weight: 600; margin-bottom: 6px; }}
  .contacts {{ color: #475569; font-size: 12px; margin-bottom: 14px; border-bottom: 2px solid #0f172a; padding-bottom: 10px; }}
  h2 {{ font-size: 13px; text-transform: uppercase; letter-spacing: 0.06em; color: #0f172a; border-bottom: 1px solid #cbd5e1; padding-bottom: 3px; margin: 16px 0 8px 0; }}
  .badge {{ background: #eff6ff; border: 1px solid #bfdbfe; color: #1e40af; padding: 6px 10px; border-radius: 6px; font-size: 12.5px; margin-bottom: 10px; }}
  ul {{ margin: 6px 0; padding-left: 18px; }}
  li {{ margin-bottom: 6px; }}
  .chip {{ display: inline-block; background: #f1f5f9; border: 1px solid #e2e8f0; border-radius: 4px; padding: 2px 8px; margin: 0 5px 5px 0; font-size: 12px; }}
  @media print {{ body {{ margin: 0; padding: 12px; }} }}
</style>
</head>
<body>
  <h1>{esc(cv_data['full_name'])}</h1>
  <div class="subtitle">{esc(cv_data['headline'])}</div>
  <div class="contacts">{' | '.join(esc(c) for c in contacts)}</div>
  <div class="badge"><strong>Staj Bilgisi:</strong> {esc(cv_data['internship_line'])}</div>

  <h2>Özet</h2>
  <p>{esc(cv_data['summary'])}</p>

  <h2>Eğitim</h2>
  <p><strong>{esc(cv_data['university'])}</strong> - {esc(cv_data['department'])} ({esc(cv_data['grade'])})
  {f" | GNO: {esc(cv_data['gpa'])}" if cv_data.get('gpa') else ""}</p>

  {f"<h2>Projeler</h2><ul>{projects_html}</ul>" if projects_html else ""}
  {f"<h2>Deneyim ve Kulüp Çalışmaları</h2><ul>{exp_html}</ul>" if exp_html else ""}
  {f"<h2>Yetkinlikler ve Araçlar</h2><div>{skills_html}</div>" if skills_html else ""}
  {f"<h2>Yabancı Dil</h2><p>{langs_html}</p>" if langs_html else ""}
  {f"<h2>Sertifikalar ve Başarılar</h2><ul>{certs_html}</ul>" if certs_html else ""}
</body>
</html>
"""


def generate_cv_files(
    profile: dict[str, Any],
    opportunity: dict[str, Any] | None = None,
    alan: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Genel, ilana özel ya da alana özel (alan_cv.py) ATS uyumlu PDF + Word + HTML özgeçmiş üretir."""
    config.ensure_dirs()
    ref_text = ""
    if opportunity:
        ref_text = f"{opportunity.get('title', '')} {opportunity.get('description', '')}"

    full_name = (profile.get("full_name") or "Ad Soyad").strip()
    roles = [r.strip() for r in (profile.get("target_roles") or []) if r.strip()]
    headline = (
        f"{opportunity.get('title')} Adayı"
        if opportunity and opportunity.get("title")
        else (" | ".join(roles[:3]) if roles else f"{profile.get('department', 'Üniversite')} Stajyer Adayı")
    )

    staj_parts = [profile.get("term") or "Bahar Dönemi"]
    if profile.get("internship_type") == "zorunlu":
        staj_parts.append("Zorunlu Staj (SGK Okul Tarafından Karşılanır)" if profile.get("school_insurance") else "Zorunlu Staj")
    else:
        staj_parts.append("Gönüllü Staj")
    if profile.get("work_days"):
        staj_parts.append(f"{profile['work_days']} İş Günü")
    if profile.get("start_date"):
        date_str = profile["start_date"]
        if profile.get("end_date"):
            date_str += f" / {profile['end_date']}"
        staj_parts.append(date_str)
    target_cities = [c.strip() for c in (profile.get("target_cities") or []) if c.strip()]
    if target_cities:
        staj_parts.append(", ".join(target_cities[:3]))
    elif profile.get("city"):
        loc = profile["city"]
        if profile.get("district_pref") and profile.get("district_pref") != "Fark etmez":
            loc += f" ({profile['district_pref']})"
        staj_parts.append(loc)

    skills = _prioritize_list(
        [s.strip() for s in (profile.get("skills") or []) if s.strip()],
        ref_text,
    )

    projects = profile.get("projects") or []
    if alan:
        headline = alan["baslik"]
        skills = alan["yetkinlikler"]
        sira = {ad: i for i, ad in enumerate(alan["projeler"])}
        projects = sorted(projects, key=lambda p: sira.get(p.get("name"), len(sira)))

    cv_data = {
        "full_name": full_name,
        "headline": headline,
        "city": profile.get("city", ""),
        "email": profile.get("email", ""),
        "phone": profile.get("phone", ""),
        "linkedin": profile.get("linkedin", ""),
        "github": profile.get("github", ""),
        "portfolio": profile.get("portfolio", ""),
        "internship_line": " | ".join(staj_parts),
        "summary": alan["ozet"] if alan else _build_summary(profile, opportunity=opportunity),
        "university": profile.get("university", ""),
        "department": profile.get("department", ""),
        "grade": profile.get("grade", ""),
        "gpa": profile.get("gpa", ""),
        "skills": skills,
        "projects": projects,
        "experience": profile.get("experience") or [],
        "languages": profile.get("languages") or [],
        "certificates": profile.get("certificates") or [],
    }

    name_slug = "_".join(w.capitalize() for w in _slugify(full_name).split("-") if w) or "Aday"
    if opportunity:
        comp_slug = "_".join(w.capitalize() for w in _slugify(opportunity.get("company_name", "Sirket")).split("-") if w)[:24] or "Sirket"
        no = f"_{opportunity['id']}" if opportunity.get("id") else ""  # aynı şirketin iki ilanı birbirinin CV'sini ezmesin
        base_name = f"{name_slug}_{comp_slug}{no}_CV"
    elif alan:
        base_name = f"{name_slug}_CV_Staj_{alan_slug(alan['alan'])}"
    else:
        base_name = f"{name_slug}_Staj_CV"

    html_path = config.CV_DIR / f"{base_name}.html"
    pdf_path = config.CV_DIR / f"{base_name}.pdf"
    docx_path = config.CV_DIR / f"{base_name}.docx"

    html_path.write_text(_render_cv_html(cv_data), encoding="utf-8")
    _write_cv_docx(cv_data, docx_path)

    # PDF oluştur (fpdf2 + Unicode sistem fontu)
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(auto=True, margin=14)
    pdf.add_page()

    reg_font, bold_font = _find_unicode_fonts()
    if reg_font:
        pdf.add_font("TRFont", "", reg_font)
        pdf.add_font("TRFont", "B", bold_font or reg_font)
        font_family = "TRFont"
        safe = lambda s: str(s or "")
    else:
        font_family = "Helvetica"
        tr_ascii = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
        safe = lambda s: str(s or "").translate(tr_ascii)

    # Üst Başlık
    pdf.set_font(font_family, "B", 18)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(0, 9, safe(cv_data["full_name"]), new_x="LMARGIN", new_y="NEXT")

    pdf.set_font(font_family, "B", 10.5)
    pdf.set_text_color(37, 99, 235)
    pdf.cell(0, 6, safe(cv_data["headline"]), new_x="LMARGIN", new_y="NEXT")

    contacts = [c for c in [cv_data["city"], cv_data["email"], cv_data["phone"], cv_data["linkedin"], cv_data["github"], cv_data["portfolio"]] if c]
    if contacts:
        pdf.set_font(font_family, "", 8.8)
        pdf.set_text_color(71, 85, 105)
        pdf.multi_cell(0, 4.8, safe(" | ".join(contacts)), new_x="LMARGIN", new_y="NEXT")

    pdf.ln(2)
    pdf.set_draw_color(15, 23, 42)
    pdf.set_line_width(0.5)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(3)

    # Staj Kutusu
    pdf.set_fill_color(239, 246, 255)
    pdf.set_text_color(30, 64, 175)
    pdf.set_font(font_family, "B", 9)
    pdf.multi_cell(0, 5.5, safe(f"Staj Bilgisi: {cv_data['internship_line']}"), fill=True, new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    def section(title_txt: str) -> None:
        pdf.set_font(font_family, "B", 10.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(0, 6, safe(title_txt.replace("i", "İ").upper()), new_x="LMARGIN", new_y="NEXT")
        pdf.set_draw_color(203, 213, 225)
        pdf.set_line_width(0.25)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.ln(2)
        pdf.set_font(font_family, "", 9.5)
        pdf.set_text_color(31, 41, 55)

    # Özet
    section("Özet")
    pdf.multi_cell(0, 5, safe(cv_data["summary"]), new_x="LMARGIN", new_y="NEXT")
    pdf.ln(2.5)

    # Eğitim (Harvard/Jake's Resume standardı: öğrenci CV'sinde Eğitim üstte)
    if cv_data["university"] or cv_data["department"]:
        section("Eğitim")
        edu_line = f"{cv_data['university']} - {cv_data['department']} ({cv_data['grade']})"
        if cv_data.get("gpa"):
            edu_line += f" | GNO: {cv_data['gpa']}"
        pdf.set_font(font_family, "B", 9.5)
        pdf.multi_cell(0, 5, safe(edu_line), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    # Projeler (Google XYZ odaklı, stajyerin en güçlü kanıtı)
    projects = [p for p in cv_data["projects"] if p.get("name") or p.get("desc")]
    if projects:
        section("Projeler")
        for p in projects:
            header = p.get("name", "Proje")
            if p.get("tech"):
                header += f" ({p['tech']})"
            pdf.set_font(font_family, "B", 9.5)
            pdf.multi_cell(0, 4.8, safe(f"- {header}"), new_x="LMARGIN", new_y="NEXT")
            if p.get("desc"):
                pdf.set_font(font_family, "", 9)
                pdf.multi_cell(0, 4.5, safe(f"  {p['desc']}"), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(0.8)
        pdf.ln(1.2)

    # Deneyim
    exps = [e for e in cv_data["experience"] if e.get("role") or e.get("org")]
    if exps:
        section("Deneyim ve Kulüp Çalışmaları")
        for e in exps:
            header = f"{e.get('role', '')} - {e.get('org', '')}".strip(" -")
            if e.get("period"):
                header += f" ({e['period']})"
            pdf.set_font(font_family, "B", 9.5)
            pdf.multi_cell(0, 4.8, safe(f"- {header}"), new_x="LMARGIN", new_y="NEXT")
            if e.get("desc"):
                pdf.set_font(font_family, "", 9)
                pdf.multi_cell(0, 4.5, safe(f"  {e['desc']}"), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(0.8)
        pdf.ln(1.2)

    # Yetkinlikler
    if cv_data["skills"]:
        section("Yetkinlikler ve Araçlar")
        pdf.multi_cell(0, 4.8, safe(" · ".join(cv_data["skills"])), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)

    # Diller
    if cv_data["languages"]:
        section("Yabancı Dil")
        pdf.multi_cell(0, 4.8, safe(", ".join(cv_data["languages"])), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(1.8)

    # Sertifikalar
    certs = [c for c in cv_data["certificates"] if c]
    if certs:
        section("Sertifikalar ve Başarılar")
        for c in certs:
            pdf.multi_cell(0, 4.6, safe(f"- {c}"), new_x="LMARGIN", new_y="NEXT")

    pdf.output(str(pdf_path))

    return {
        "pdf_path": str(pdf_path),
        "docx_path": str(docx_path),
        "html_path": str(html_path),
        "pdf_filename": pdf_path.name,
        "docx_filename": docx_path.name,
        "html_filename": html_path.name,
    }


def _write_cv_docx(cv_data: dict[str, Any], docx_path: Path) -> None:
    """Harvard/Jake's Resume tek sütun, tablosuz, %100 ATS uyumlu Word (.docx) CV üretir."""
    import docx
    from docx.shared import Inches, Pt, RGBColor

    doc = docx.Document()
    for sec in doc.sections:
        sec.top_margin = Inches(0.55)
        sec.bottom_margin = Inches(0.55)
        sec.left_margin = Inches(0.65)
        sec.right_margin = Inches(0.65)

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)

    p_name = doc.add_paragraph()
    p_name.paragraph_format.space_after = Pt(2)
    r_name = p_name.add_run(cv_data["full_name"])
    r_name.bold = True
    r_name.font.size = Pt(17)
    r_name.font.color.rgb = RGBColor(15, 23, 42)

    p_head = doc.add_paragraph()
    p_head.paragraph_format.space_after = Pt(2)
    r_head = p_head.add_run(cv_data["headline"])
    r_head.bold = True
    r_head.font.size = Pt(10.5)
    r_head.font.color.rgb = RGBColor(37, 99, 235)

    contacts = [c for c in [cv_data["city"], cv_data["email"], cv_data["phone"], cv_data["linkedin"], cv_data["github"], cv_data["portfolio"]] if c]
    if contacts:
        p_c = doc.add_paragraph(" | ".join(contacts))
        p_c.paragraph_format.space_after = Pt(4)
        for run in p_c.runs:
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(71, 85, 105)

    p_staj = doc.add_paragraph()
    p_staj.paragraph_format.space_after = Pt(6)
    r_staj = p_staj.add_run(f"Staj Bilgisi: {cv_data['internship_line']}")
    r_staj.bold = True
    r_staj.font.size = Pt(9.5)
    r_staj.font.color.rgb = RGBColor(30, 64, 175)

    def add_heading(title: str) -> None:
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(7)
        h.paragraph_format.space_after = Pt(2)
        run = h.add_run(title.replace("i", "İ").upper())
        run.bold = True
        run.font.size = Pt(10.5)
        run.font.color.rgb = RGBColor(15, 23, 42)

    add_heading("Özet")
    doc.add_paragraph(cv_data["summary"]).paragraph_format.space_after = Pt(4)

    if cv_data["university"] or cv_data["department"]:
        add_heading("Eğitim")
        edu = f"{cv_data['university']} - {cv_data['department']} ({cv_data['grade']})"
        if cv_data.get("gpa"):
            edu += f" | GNO: {cv_data['gpa']}"
        p_e = doc.add_paragraph()
        p_e.paragraph_format.space_after = Pt(4)
        r_e = p_e.add_run(edu)
        r_e.bold = True

    projects = [p for p in cv_data["projects"] if p.get("name") or p.get("desc")]
    if projects:
        add_heading("Projeler")
        for pr in projects:
            p_p = doc.add_paragraph(style="List Bullet")
            p_p.paragraph_format.space_after = Pt(2)
            head = pr.get("name", "Proje") + (f" ({pr['tech']})" if pr.get("tech") else "")
            r_h = p_p.add_run(head)
            r_h.bold = True
            if pr.get("desc"):
                p_p.add_run(f": {pr['desc']}")

    exps = [e for e in cv_data["experience"] if e.get("role") or e.get("org")]
    if exps:
        add_heading("Deneyim ve Kulüp Çalışmaları")
        for ex in exps:
            p_x = doc.add_paragraph(style="List Bullet")
            p_x.paragraph_format.space_after = Pt(2)
            head = f"{ex.get('role', '')} - {ex.get('org', '')}".strip(" -")
            if ex.get("period"):
                head += f" ({ex['period']})"
            r_x = p_x.add_run(head)
            r_x.bold = True
            if ex.get("desc"):
                p_x.add_run(f": {ex['desc']}")

    if cv_data["skills"]:
        add_heading("Yetkinlikler ve Araçlar")
        doc.add_paragraph(" · ".join(cv_data["skills"])).paragraph_format.space_after = Pt(4)

    if cv_data["languages"]:
        add_heading("Yabancı Dil")
        doc.add_paragraph(", ".join(cv_data["languages"])).paragraph_format.space_after = Pt(4)

    certs = [c for c in cv_data["certificates"] if c]
    if certs:
        add_heading("Sertifikalar ve Başarılar")
        for c in certs:
            doc.add_paragraph(c, style="List Bullet").paragraph_format.space_after = Pt(2)

    doc.save(str(docx_path))
