"""Alana göre ayrı CV'ler ve ilanlardan Başvur sayfasını (/basvuru) hazırlama.

Kural: CV'de olmayan hiçbir bilgi eklenmez. Yalnız başlık ve özet yazılır, var olanların sırası değişir.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from . import config
from .ai_helper import ai_is_configured, generate_json
from .config import load_profile, save_profile
from .cv_engine import _build_summary, alan_slug, generate_cv_files
from .db import basvuruldu_mu, get_opportunity, list_opportunities, update_opportunity
from .email_finder import sirketin_adresi_mi
from .job_finder import ISTANBUL_ANADOLU, ISTANBUL_AVRUPA, _expand_role_terms, _normalize_tr
from .mailer import draft_application_email, is_guessed_email

MAX_ALAN = 5
MAX_LISTE = 40
_STAJ_EKI = re.compile(r"\s*\b(stajyeri?|staj[ıi]?|intern(ship)?|adayı)\b\s*", re.I)

# Alan adında geçen kelimeye göre öne alınacak araç ve konular
ALAN_ARACLARI: dict[str, tuple[str, ...]] = {
    "veri": ("sql", "python", "excel", "power bi", "tableau", "pandas", "istatistik", "spss", "looker", "analiz"),
    "analist": ("excel", "sql", "power bi", "analiz", "raporlama", "süreç", "jira", "bpmn"),
    "yazılım": ("python", "java", "javascript", "typescript", "react", "node", "php", "c#", ".net", "git", "docker", "sql", "api"),
    "mobil": ("flutter", "dart", "kotlin", "swift", "android", "ios", "react native"),
    "yapay zeka": ("python", "tensorflow", "pytorch", "makine öğrenmesi", "machine learning", "llm", "pandas"),
    "test": ("selenium", "postman", "jira", "test", "sql"),
    "destek": ("windows", "linux", "ağ", "network", "active directory", "sql", "office"),
    "siber": ("linux", "network", "ağ", "wireshark", "güvenlik", "python"),
    "tasarım": ("figma", "photoshop", "illustrator", "canva", "after effects", "indesign", "ui", "ux"),
    "pazarlama": ("google ads", "analytics", "seo", "sosyal medya", "canva", "meta", "içerik"),
    "muhasebe": ("excel", "luca", "logo", "mikro", "sap", "muhasebe", "vergi"),
    "finans": ("excel", "finans", "muhasebe", "bütçe", "sap", "istatistik"),
    "insan kaynakları": ("excel", "office", "iletişim", "mülakat", "bordro"),
    "makine": ("solidworks", "autocad", "catia", "ansys", "matlab", "cnc"),
    "elektrik": ("autocad", "plc", "matlab", "proteus", "arduino", "altium"),
    "inşaat": ("autocad", "revit", "sap2000", "etabs", "idecad", "primavera"),
    "endüstri": ("excel", "sap", "minitab", "arena", "yalın", "sql"),
}


def alan_adi(rol: str) -> str:
    """'Veri Analisti Stajyeri' -> 'Veri Analisti'."""
    return _STAJ_EKI.sub(" ", rol or "").strip(" -/")[:60]


def onerilen_alanlar(profile: dict[str, Any]) -> list[str]:
    adlar = [alan_adi(r) for r in profile.get("target_roles") or []]
    return list({a.casefold(): a for a in adlar if a}.values())[:MAX_ALAN]


def _terimler(alan: str) -> set[str]:
    norm = _normalize_tr(alan)
    araclar = {_normalize_tr(a) for anahtar, liste in ALAN_ARACLARI.items() if _normalize_tr(anahtar) in norm for a in liste}
    return {t for t in _expand_role_terms([alan]) | araclar | {norm} if t}


def _gecis(terimler: set[str], metin: str) -> int:
    """Kaç terimin geçtiğini sayar. Kısa terimler (it, bi, ai) yalnız tam kelimeyken sayılır."""
    norm = _normalize_tr(metin)
    return sum(bool(re.search(rf"(?<!\w){re.escape(t)}" + (r"(?!\w)" if len(t) <= 3 else ""), norm)) for t in terimler)


def _sirala(asil: list[str], istenen: list[Any]) -> list[str]:
    """Yalnız asıl listede olanları istenen sırayla öne alır; hiçbir şey eklemez, hiçbir şey düşürmez."""
    kalan = {a.casefold(): a for a in asil}
    one = [kalan.pop(str(i).strip().casefold()) for i in istenen or [] if str(i).strip().casefold() in kalan]
    return one + [a for a in asil if a.casefold() in kalan]


def _kural_ile(profile: dict[str, Any], alan: str) -> dict[str, Any]:
    terimler = _terimler(alan)
    beceriler = [s.strip() for s in profile.get("skills") or [] if s.strip()]
    projeler = [p for p in profile.get("projects") or [] if p.get("name")]
    yetkinlikler = sorted(beceriler, key=lambda s: -min(1, _gecis(terimler, s)))
    ozet_profili = {**profile, "summary": "", "target_roles": [alan], "skills": yetkinlikler}
    return {
        "alan": alan,
        "baslik": f"{alan} Stajyer Adayı",
        "ozet": _build_summary(ozet_profili),
        "yetkinlikler": yetkinlikler,
        "projeler": [p["name"] for p in sorted(projeler, key=lambda p: -_gecis(terimler, " ".join(str(v) for v in p.values())))],
        "ai": False,
    }


def _ai_ile(profile: dict[str, Any], alanlar: list[str]) -> dict[str, dict[str, Any]]:
    """Bütün alanları tek istekte sorar (ücretsiz kota çabuk bitmesin)."""
    if not ai_is_configured():
        return {}
    bilgi = "\n".join(
        [
            f"Okul: {profile.get('university')} {profile.get('department')} {profile.get('grade')}",
            f"Yetkinlikler: {', '.join(profile.get('skills') or [])}",
            "Projeler: " + " | ".join(f"{p.get('name')} ({p.get('tech', '')}): {p.get('desc', '')}" for p in profile.get("projects") or [] if p.get("name")),
            "Deneyim: " + " | ".join(f"{e.get('role')} - {e.get('org')}: {e.get('desc', '')}" for e in profile.get("experience") or []),
            f"Kendi özeti: {profile.get('summary') or ''}",
        ]
    )[:6000]
    cevap = generate_json(
        "Bir öğrencinin staj CV'sini aşağıdaki alanların her biri için uyarla. Her alan için:\n"
        "- baslik: CV'nin üstünde duracak kısa unvan (en fazla 6 kelime)\n"
        "- ozet: 2-3 cümle, birinci tekil kişi, sade Türkçe, o alanla ilgili gerçek proje ve araçları öne çıkaran\n"
        "- yetkinlikler ve projeler: verilen adlar, o alana en uygun olan önce\n"
        "KESİN KURAL: Verilen bilgide olmayan araç, proje, deneyim, sayı ya da başarı yazma. Uymayan alanda bunu abartma.\n"
        'Şema: {"alanlar": [{"alan": "", "baslik": "", "ozet": "", "yetkinlikler": [""], "projeler": [""]}]}\n'
        f"ALANLAR: {', '.join(alanlar)}\n{bilgi}",
        timeout=60,
    )
    sonuc: dict[str, dict[str, Any]] = {}
    for a in (cevap or {}).get("alanlar") or []:
        if not isinstance(a, dict):
            continue
        ozet = str(a.get("ozet") or "").strip()
        uydurma_sayi = set(re.findall(r"\d+", ozet)) - set(re.findall(r"\d+", bilgi))
        if ozet and len(ozet) <= 700 and not uydurma_sayi:
            sonuc[str(a.get("alan") or "").strip().casefold()] = {**a, "ozet": ozet}
    return sonuc


def alan_cvleri_uret(alanlar: list[str]) -> list[dict[str, Any]]:
    """Seçilen alanlar için ayrı CV dosyaları üretir ve profile kaydeder."""
    profile = load_profile()
    temiz = {alan_slug(alan_adi(a)): alan_adi(a) for a in alanlar if alan_adi(a)}
    adlar = list(temiz.values())[:MAX_ALAN]
    ai = _ai_ile(profile, adlar)
    kayitlar = []
    for ad in adlar:
        kayit = _kural_ile(profile, ad)
        if gelen := ai.get(ad.casefold()):
            kayit.update(
                baslik=str(gelen.get("baslik") or kayit["baslik"]).strip()[:80],
                ozet=gelen["ozet"],
                yetkinlikler=_sirala(kayit["yetkinlikler"], gelen.get("yetkinlikler")),
                projeler=_sirala(kayit["projeler"], gelen.get("projeler")),
                ai=True,
            )
        kayitlar.append(_dosyala(profile, kayit))
    save_profile({"alan_cvleri": kayitlar})
    return kayitlar


def _dosyala(profile: dict[str, Any], kayit: dict[str, Any]) -> dict[str, Any]:
    d = generate_cv_files(profile, alan=kayit)
    return {**kayit, "pdf": d["pdf_filename"], "docx": d["docx_filename"], "html": d["html_filename"]}


def alan_cv_duzelt(alan: str, baslik: str, ozet: str) -> list[dict[str, Any]] | None:
    """Kullanıcının düzelttiği başlık ve özetle aynı dosyayı yeniden üretir."""
    profile = load_profile()
    kayitlar = profile.get("alan_cvleri") or []
    i = next((i for i, k in enumerate(kayitlar) if k["alan"] == alan), None)
    if i is None or not baslik.strip() or not ozet.strip():
        return None
    kayitlar[i] = _dosyala(profile, {**kayitlar[i], "baslik": baslik.strip()[:80], "ozet": ozet.strip()[:900]})
    save_profile({"alan_cvleri": kayitlar})
    return kayitlar


def alana_gore_profil(profile: dict[str, Any], cv_dosyasi: str) -> dict[str, Any]:
    """Mail metni ekteki CV ile aynı proje ve araçlarla başlasın."""
    kayit = next((k for k in profile.get("alan_cvleri") or [] if k["pdf"] == cv_dosyasi), None)
    if not kayit:
        return profile
    sira = {ad: i for i, ad in enumerate(kayit["projeler"])}
    projeler = sorted(profile.get("projects") or [], key=lambda p: sira.get(p.get("name"), len(sira)))
    return {**profile, "skills": kayit["yetkinlikler"], "projects": projeler}


# ----------------- BAŞVURU SAYFASI -----------------


def en_uygun_cv(opp: dict[str, Any], cvler: list[dict[str, Any]]) -> dict[str, Any]:
    """İlana en yakın alan CV'si; hiçbiri uymuyorsa ilki."""
    def puan(k: dict[str, Any]) -> int:
        t = _terimler(k["alan"])
        return 3 * _gecis(t, opp.get("title") or "") + _gecis(t, opp.get("description") or "")

    return max(cvler, key=puan)


def _yaka(konum: str) -> str:
    norm = _normalize_tr(konum)
    for ad, ilceler in (("anadolu", ISTANBUL_ANADOLU), ("avrupa", ISTANBUL_AVRUPA)):
        if any(_normalize_tr(i) in norm for i in ilceler):
            return ad
    return "belirsiz"


def _genel_cv(profile: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """Alan CV'si olmayan için genel CV; yoksa profildeki bilgilerden üretilir. (kayıt, şimdi mi üretildi)"""
    pdf, yeni = Path(profile.get("master_cv_pdf") or "").name, False
    if not pdf or not (config.CV_DIR / pdf).exists():
        d, yeni = generate_cv_files(profile, opportunity=None), True
        pdf = d["pdf_filename"]
        save_profile({"master_cv_pdf": pdf, "master_cv_docx": d["docx_filename"], "master_cv_html": d["html_filename"]})
    return {"alan": "Genel", "pdf": pdf}, yeni


def listeyi_hazirla(opp_id: int | None = None) -> dict[str, Any]:
    """Başvurulmamış yerlere CV, mail metni ve gerekçe ekleyip Başvur sayfasına koyar.

    opp_id verilirse yalnız o yer eklenir. Elle hazırlanmış kayıtlara ve kullanıcının yazdığı taslaklara karışmaz.
    """
    tek = get_opportunity(opp_id) if opp_id else None
    if opp_id and not tek:
        return {"ok": False, "message": "Kayıt bulunamadı."}
    if tek and (tek["basvuru"] or basvuruldu_mu(tek)):
        return {"ok": True, "count": 0, "message": f"{tek['company_name']} zaten Başvur sayfanda."}
    profile = load_profile()
    cvler = [k for k in profile.get("alan_cvleri") or [] if (config.CV_DIR / k["pdf"]).exists()]
    if not profile.get("full_name"):
        return {"ok": False, "message": "Önce CV'ni yükle ya da \"Bilgilerim ve CV'lerim\" sayfasında bilgilerini doldur."}
    genel_yeni = False
    if tek and not cvler:
        genel, genel_yeni = _genel_cv(profile)
        cvler = [genel]
    if not cvler:
        return {"ok": False, "message": "Önce \"Bilgilerim ve CV'lerim\" sayfasında alanlarını yazıp CV'lerini hazırla."}
    adaylar = [tek] if tek else [o for o in list_opportunities() if o["status"] == "yeni" and not basvuruldu_mu(o)]
    adaylar = [o for o in adaylar if not o["basvuru"] or o["basvuru"].get("otomatik")]
    if not adaylar:
        return {"ok": False, "message": "Eklenecek yeni yer yok. İlanlar sayfasından tarama yap ya da bir ilan ekle."}
    adaylar.sort(key=lambda o: -(o["score"] or 0))
    for o in adaylar[:MAX_LISTE]:
        cv = en_uygun_cv(o, cvler)
        konum = o["location"] or ""
        ilan = bool(o["url"]) and o["source"] != "teknopark"
        tahmini = is_guessed_email(o, o["selected_email"])
        dikkat = ["İlanı açıp son başvuru gününü ve şartları kendin kontrol et." if ilan else "Açık ilan görünmüyor, şirkete doğrudan yazıyorsun."]
        if tahmini:
            dikkat.append("Mail adresi tahmini, şirketin sitesinde görülmedi. Doğru adresi bulup yazmadan gönderilmez.")
        elif not o["selected_email"]:
            dikkat.append("Mail adresi bulunamadı.")
        elif o["website"] and not sirketin_adresi_mi(o["selected_email"], o["website"]):
            dikkat.append(f"Mail adresi ({o['selected_email']}) şirketin kendi sitesindeki adla bitmiyor. Doğru yer olduğundan emin ol.")
        if genel_yeni:
            dikkat.append("Genel CV'n bilgilerinden şimdi hazırlandı, göndermeden önce açıp oku.")
        onceki = o["basvuru"].get("cv")
        elle_secilmis = o["custom_cv_path"] and o["custom_cv_path"] != onceki and (config.CV_DIR / Path(o["custom_cv_path"]).name).exists()
        ek = o["custom_cv_path"] if elle_secilmis else cv["pdf"]
        yazili = bool(tek and o["draft_subject"] and o["draft_body"])  # kullanıcının taslağı silinmesin
        mail = {"subject": o["draft_subject"], "body": o["draft_body"]} if yazili else draft_application_email(alana_gore_profil(profile, ek), o, ai=False)
        update_opportunity(
            o["id"],
            {
                "basvuru": {
                    "otomatik": True,
                    "cv": cv["pdf"],
                    "puan": [round((o["score"] or 0) * 20)],
                    "neden": ". ".join(o["score_reasons"]) or "Genel eşleşme",
                    "risk": " ".join(dikkat),
                    "adres": konum or "Konum yazılmamış",
                    "ilce": konum or "Konum belirsiz",
                    "harita": f"{o['company_name']} {konum}".strip() if konum else "",
                    "km": None,
                    "yaka": _yaka(konum),
                    "alan": cv["alan"],
                    "tur": "ilan" if ilan else "dogrudan",
                    "basvuru_url": o["url"] or o["website"],
                },
                "custom_cv_path": ek,
                "draft_subject": mail["subject"],
                "draft_body": mail["body"],
                "status": "yeni" if o["status"] == "red" else o["status"],  # "olumsuz" demişti, fikrini değiştirdi
            },
        )
    n = len(adaylar[:MAX_LISTE])
    return {"ok": True, "count": n, "message": f"{n} yer CV'si ve mail metniyle Başvur sayfana eklendi. Göndermeden önce hepsini oku."}
