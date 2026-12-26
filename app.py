"""Staj Radarı - Yerel Web Uygulaması ve API Sunucusu."""
from __future__ import annotations

import csv
import io
import os
import shutil
import threading
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from flask import Flask, jsonify, redirect, render_template, request, send_file, send_from_directory

from scripts.paketle import create_clean_share_zip
from src import config
from src.ai_helper import ad_kesin_mi, ai_gonderebilir, ai_is_configured, dene_ai, ollama_adresi
from src.alan_cv import alan_cv_duzelt, alan_cvleri_uret, alana_gore_profil, listeyi_hazirla, onerilen_alanlar
from src.config import (
    ensure_dirs,
    load_profile,
    load_settings,
    save_profile,
    save_settings,
)
from src.cv_engine import (
    analyze_cv,
    apply_approved_suggestions,
    extract_structured_profile_from_cv,
    extract_text_from_file,
    generate_ai_suggestions_for_profile,
    generate_cv_files,
)
from src.db import (
    BASVURU_YOLLARI,
    basvuruldu_mu,
    count_sent_today,
    delete_opportunity,
    get_dashboard_stats,
    get_opportunity,
    get_source_counts,
    init_db,
    list_applications,
    list_basvuru,
    list_opportunities,
    mark_applied,
    undo_applied,
    update_opportunity,
    upsert_opportunity,
)
from src.email_finder import discover_company_emails
from src.job_finder import (
    ALL_TURKEY_CITIES,
    ai_evaluate_opportunities_with_instructions,
    fetch_manual_url_info,
    score_opportunity,
    search_indeed_and_global_boards,
    search_linkedin_guest,
    search_teknopark_companies,
    search_web_internships,
    search_youth_tech_portals,
)
from src.mailer import (
    build_compose_links,
    build_linkedin_note,
    check_imap_replies,
    create_eml_draft,
    draft_application_email,
    generate_interview_prep,
    save_mailbox_draft,
    sync_sent_from_mailbox,
    send_opportunity_email,
    send_test_email,
)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 15 * 1024 * 1024  # 15 MB CV yükleme sınırı
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0


@app.before_request
def _yalniz_bu_bilgisayar():
    """Tarayıcıda açık başka bir site, arkadan bu uygulamaya mail gönderttiremesin ya da veri okuyamasın."""
    kaynak = request.headers.get("Origin")
    if urlsplit(f"//{request.host}").hostname not in ("127.0.0.1", "localhost") or (kaynak and urlsplit(kaynak).netloc != request.host):
        return jsonify({"ok": False, "message": "Bu uygulama yalnız kendi bilgisayarından ve kendi sayfasından kullanılabilir."}), 403
    # Başka sitedeki resim, çerçeve ya da form Origin göndermeyebilir; tarayıcı nereden geldiğini burada söyler.
    # Bağlantıya tıklayıp sayfayı açmak serbest, veri okuyan ve değiştiren adresler değil.
    if request.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site") and (request.method != "GET" or request.path.startswith(("/api/", "/files/"))):
        return jsonify({"ok": False, "message": "Bu istek başka bir siteden geldi, yapılmadı."}), 403
    return None


@app.after_request
def _guvenlik_basliklari(response):
    # Başka site bu sayfaları görünmez çerçevede açıp kullanıcıya "Gönder"e bastıramasın
    # (yalnız CV'nin PDF'i, programın kendi önizlemesinde açılabilir)
    onizleme = request.path.startswith("/files/cv/") and response.mimetype == "application/pdf"
    response.headers["X-Frame-Options"] = "SAMEORIGIN" if onizleme else "DENY"
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "same-origin"
    response.headers["Content-Security-Policy"] = "frame-ancestors 'self'" if onizleme else "frame-ancestors 'none'" if request.path.startswith("/files/") else (
        "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    )
    return response


@app.after_request
def _disable_browser_cache(response):
    response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    response.headers["Pragma"] = "no-cache"
    return response

ensure_dirs()
init_db()


def _safe_file_inside(base: Path, filename: str) -> Path | None:
    target = (base / Path(filename).name).resolve()
    try:
        target.relative_to(base.resolve())
        return target if target.is_file() else None
    except ValueError:
        return None


# Menü, sayfa adresleri ve özet ekranındaki kartlar bu tek listeden çıkar.
# (kod, adres, ad, şablon, açıklama)
SAYFALAR = [
    ("ozet", "/", "Özet", "index.html", ""),
    ("cv", "/cv", "CV yükle", "index.html", "PDF ya da Word CV'ni ver, bilgilerin forma yazılsın."),
    ("profil", "/profil", "Bilgilerim ve CV'lerim", "index.html", "Bilgilerini düzelt, her alan için ayrı CV çıkar."),
    ("ilanlar", "/ilanlar", "İlanlar", "index.html", "İlanları ve şirketleri tara, mail adreslerini bul."),
    ("basvur", "/basvuru", "Başvur", "basvuru.html", "Hazır maili oku, düzelt, gönder. Mail yalnız buradan gider."),
    ("basvurularim", "/basvurularim", "Başvurularım", "index.html", "Kime yazdın, kim yanıt verdi, kime hatırlatma yazılacak."),
    ("baglantilar", "/baglantilar", "Bağlantılar ve ayarlar", "baglantilar.html", "Yapay zeka anahtarı ve mail şifresi nereden alınır, nasıl bağlanır."),
    ("tanitim", "/tanitim", "Tanıtım", "tanitim.html", "Program ne yapar, bilgilerin nereye gider, takılınca ne yapılır."),
]
MENU = [{"kod": k, "adres": a, "ad": ad, "aciklama": ac} for k, a, ad, _, ac in SAYFALAR]


def _sayfa(kod: str, sablon: str):
    return lambda: render_template(sablon, menu=MENU, sayfa=kod, klasor=config.BASE_DIR)


for _kod, _adres, _, _sablon, _ in SAYFALAR:
    app.add_url_rule(_adres, f"sayfa_{_kod}", _sayfa(_kod, _sablon))


@app.get("/rehber")
def eski_rehber():
    return redirect("/tanitim")  # adresteki #adim-... parçasını tarayıcı kendisi taşır


@app.get("/tanitim/<any(gorsel, yazi):klasor>/<path:dosya>")
def tanitim_dosyasi(klasor: str, dosya: str):
    """Tanıtım resimleri ve yazı tipi docs/ içinde bir kez durur, program da oradan okur."""
    return send_from_directory(config.BASE_DIR / "docs" / klasor, dosya)


# CV'ye ya da maile kullanıcının adını yazan uçlar; ad boşken "Ad Soyad" imzalı belge çıkmasın
AD_GEREKEN = {"api_mailbox_draft", "api_apply_cv_suggestions", "api_generate_master_cv", "api_tailor_cv", "api_prepare_draft", "api_send_opportunity"}


@app.before_request
def _once_ad():
    if request.endpoint in AD_GEREKEN and not (load_profile().get("full_name") or "").strip():
        return jsonify({"ok": False, "message": "Önce \"Bilgilerim ve CV'lerim\" sayfasında adını ve soyadını yazıp kaydet."}), 400
    return None


@app.get("/api/durum")
def api_durum():
    """Menünün altı, özet ve tanıtım sayfası buradan dolar; anahtar ve şifre asla dönmez."""
    profile, settings, liste = load_profile(), load_settings(mask_secrets=True), list_basvuru()
    return jsonify(
        {
            "cv": bool(profile.get("full_name")),
            "ad": profile.get("full_name", ""),
            "bolum": profile.get("department") or "",
            "cv_yuklendi": bool(profile.get("has_existing_cv")),
            "genel_cv": bool(profile.get("master_cv_pdf")),
            "ai_hazir": ai_gonderebilir(),
            "ai": ai_is_configured(),
            "ai_provider": settings.get("ai_provider", "none"),
            "mail": bool(settings.get("smtp_user") and settings.get("has_smtp_password")),
            "mail_adresi": settings.get("smtp_user", ""),
            "alan_cv": len(profile.get("alan_cvleri") or []),
            "liste": len(liste),
            "bekleyen": sum(1 for o in liste if o["status"] in ("yeni", "taslak")),
            "bugun_giden": count_sent_today(),
            "gunluk_sinir": settings.get("daily_email_limit", 25),
        }
    )


@app.post("/api/ai/test")
def api_ai_test():
    return jsonify(dene_ai())


@app.get("/api/cv/alanlar")
def api_alan_cvleri():
    profile = load_profile()
    return jsonify({"items": profile.get("alan_cvleri") or [], "oneri": onerilen_alanlar(profile)})


@app.post("/api/cv/alanlar")
def api_alan_cvleri_uret():
    alanlar = [str(a) for a in (request.get_json(silent=True) or {}).get("alanlar") or []]
    if not load_profile().get("full_name"):
        return jsonify({"ok": False, "message": "Önce CV'ni yükle ya da aşağıdaki formda bilgilerini doldur."}), 400
    kayitlar = alan_cvleri_uret(alanlar)
    if not kayitlar:
        return jsonify({"ok": False, "message": "En az bir alan yaz. Örneğin: Veri Analizi, Yazılım"}), 400
    yazan = "yapay zeka" if all(k["ai"] for k in kayitlar) else "hazır kalıp"
    ek = " Yapay zekanın yazması için aşağıdaki formda adını ve soyadını kaydet." if ai_is_configured() and not ai_gonderebilir() else ""
    return jsonify({"ok": True, "items": kayitlar, "message": f"{len(kayitlar)} ayrı CV hazır. Özetleri {yazan} yazdı, göndermeden önce oku.{ek}"})


@app.patch("/api/cv/alanlar")
def api_alan_cv_duzelt():
    p = request.get_json(silent=True) or {}
    kayitlar = alan_cv_duzelt(str(p.get("alan") or ""), str(p.get("baslik") or ""), str(p.get("ozet") or ""))
    if kayitlar is None:
        return jsonify({"ok": False, "message": "Başlık ve özet boş olamaz."}), 400
    return jsonify({"ok": True, "items": kayitlar, "message": "CV yeni metinle yeniden üretildi."})


@app.post("/api/basvuru/hazirla")
def api_basvuru_hazirla():
    """Gövdede id varsa yalnız o yeri ekler (İlanlar sayfasındaki Başvur düğmesi)."""
    opp_id = (request.get_json(silent=True) or {}).get("id")
    return jsonify(listeyi_hazirla(int(opp_id) if opp_id else None))


@app.get("/api/basvuru")
def api_basvuru():
    settings = load_settings(mask_secrets=True)
    cvs = sorted(p.name for p in config.CV_DIR.glob("*_CV_Staj_*.pdf"))
    genel = load_profile().get("master_cv_pdf") or ""
    if genel and genel not in cvs and (config.CV_DIR / Path(genel).name).exists():
        cvs.append(genel)
    return jsonify(
        {
            "items": list_basvuru(followup_days=settings.get("followup_days", 3)),
            "cvs": cvs,
            "genel_cv": genel,
            "can_send": bool(settings.get("has_smtp_password")),
            "ai": ai_is_configured(),
        }
    )


@app.post("/api/basvuru/esitle")
def api_basvuru_esitle():
    sonuc = sync_sent_from_mailbox()
    return jsonify({**sonuc, "items": [get_opportunity(i) for i in sonuc["found"]]})


def _basvuru_kilidi(opp: dict[str, Any]):
    """Başvurulmuş yer salt okunurdur; yanlışlıkla ikinci mail gitmesin."""
    if basvuruldu_mu(opp):
        return jsonify({"ok": False, "message": f"{opp['company_name']} için zaten başvurmuşsun, kayıt kilitli.", "opportunity": opp}), 409
    return None


@app.post("/api/opportunities/<int:opp_id>/mailbox-draft")
def api_mailbox_draft(opp_id: int):
    opp = get_opportunity(opp_id)
    if not opp:
        return jsonify({"ok": False, "message": "Kayıt bulunamadı."}), 404
    if kilit := _basvuru_kilidi(opp):
        return kilit
    payload = request.get_json(silent=True) or {}
    subject = (payload.get("subject") or opp.get("draft_subject") or "").strip()
    body = (payload.get("body") or opp.get("draft_body") or "").strip()
    to_email = (payload.get("to_email") or "").strip()
    attachment, hata = _gonderilecek_cv(opp, payload)
    if hata:
        return jsonify({"ok": False, "message": hata}), 409
    result = save_mailbox_draft(to_email, subject, body, attachment)
    if result["ok"]:
        fields = {"draft_subject": subject, "draft_body": body}
        if opp["status"] == "yeni":
            fields["status"] = "taslak"
        update_opportunity(opp_id, fields)
    return jsonify({**result, "opportunity": get_opportunity(opp_id)})


@app.get("/api/bootstrap")
def api_bootstrap():
    profile = load_profile()
    settings = load_settings(mask_secrets=True)
    stats = get_dashboard_stats(followup_days=settings.get("followup_days", 3))
    cv_audit = analyze_cv(profile)
    return jsonify(
        {
            "profile": profile,
            "settings": settings,
            "stats": stats,
            "cv_audit": cv_audit,
            "all_cities": ALL_TURKEY_CITIES,
        }
    )


# ----------------- PROFİL -----------------


@app.post("/api/profile")
def api_save_profile():
    payload = request.get_json(silent=True) or {}
    # Virgülle ayrılmış alanları listeye çevir
    for list_field in ("target_roles", "skills", "languages", "certificates", "work_modes", "company_priorities"):
        if list_field in payload and isinstance(payload[list_field], str):
            payload[list_field] = [x.strip() for x in payload[list_field].split(",") if x.strip()]
    # Çoklu il (en fazla 5 il) doğrulama ve geriye dönük uyumluluk
    if "target_cities" in payload:
        raw_tc = payload["target_cities"]
        if isinstance(raw_tc, str):
            raw_tc = [x.strip() for x in raw_tc.split(",") if x.strip()]
        cleaned_tc: list[str] = []
        for c in (raw_tc or []):
            cs = str(c).strip()
            if cs and cs not in cleaned_tc:
                cleaned_tc.append(cs)
            if len(cleaned_tc) >= 5:
                break
        payload["target_cities"] = cleaned_tc
        if cleaned_tc:
            first_c = cleaned_tc[0]
            payload["city"] = "İstanbul" if first_c.startswith("İstanbul") else first_c
            has_an = "İstanbul (Anadolu Yakası)" in cleaned_tc
            has_av = "İstanbul (Avrupa Yakası)" in cleaned_tc
            payload["district_pref"] = "Anadolu Yakası" if (has_an and not has_av) else ("Avrupa Yakası" if (has_av and not has_an) else "Fark etmez")

    if "work_days" in payload:
        try:
            payload["work_days"] = int(payload["work_days"])
        except (TypeError, ValueError):
            payload["work_days"] = 20
    payload.pop("ad_onayli", None)  # yalnız kaydedilen addan hesaplanır
    if "full_name" in payload:
        payload["ad_onayli"] = len(str(payload["full_name"] or "").split()) >= 2
    payload["completed"] = bool(payload.get("full_name") and (payload.get("department") or payload.get("target_roles")))
    profile = save_profile(payload)

    # Mevcut ilanları yeni profile göre yeniden puanla
    for opp in list_opportunities():
        sc, reasons = score_opportunity(opp, profile)
        update_opportunity(opp["id"], {"score": sc, "score_reasons": reasons})

    return jsonify({"ok": True, "profile": profile, "cv_audit": analyze_cv(profile)})


@app.post("/api/ai/apply-instructions")
def api_ai_apply_instructions():
    from src.ai_helper import ai_is_configured, generate_text

    payload = request.get_json(silent=True) or {}
    instructions = (payload.get("ai_instructions") or "").strip()
    profile = save_profile({"ai_instructions": instructions})

    if not instructions:
        return jsonify({"ok": True, "ai_reply": "", "rescored": 0, "message": "Özel AI talimatı temizlendi."})

    if not ai_is_configured():
        return jsonify(
            {
                "ok": True,
                "ai_reply": "",
                "rescored": 0,
                "message": "Özel talimatların kaydedildi. Yapay zekanın bu kurallara göre ilan puanlaması ve öneri üretmesi için \"Bağlantılar ve ayarlar\" sayfasından ücretsiz Gemini/Groq/Ollama bağlayabilirsin.",
            }
        )

    # 1. Kullanıcının fikir/kurallarına kısa strateji cevabı üret
    reply_prompt = (
        "Kullanıcı staj/iş arama sisteminde yapay zekaya aşağıdaki özel kuralları ve fikirleri yazdı.\n"
        f"Profil: {profile.get('university')} {profile.get('department')} ({profile.get('grade')}), "
        f"Hedef iller: {', '.join(profile.get('target_cities') or [])}, Hedef roller: {', '.join(profile.get('target_roles') or [])}.\n"
        f"Kullanıcının mesajı / kuralları: {instructions}\n\n"
        "Türkçe, en fazla 5 kısa maddeyle: bu kuralları nasıl uygulayacağını ve kullanıcıya 2-3 somut staj/CV tavsiyesini netçe yaz."
    )
    ai_reply = generate_text(reply_prompt) or ""

    # 2. Mevcut ilanları bu özel kurallara göre yeniden puanla
    items = list_opportunities()
    ai_scores = ai_evaluate_opportunities_with_instructions(items, profile)
    rescored = 0
    for sc_item in ai_scores:
        opp = get_opportunity(sc_item["id"])
        if not opp:
            continue
        reasons = [sc_item["reason"]] + [r for r in (opp.get("score_reasons") or []) if not r.startswith("AI kuralı:")][:3]
        update_opportunity(sc_item["id"], {"score": sc_item["score"], "score_reasons": reasons})
        rescored += 1

    # 3. CV önerilerini de yeni talimatla tazele
    new_sugs = generate_ai_suggestions_for_profile(profile)
    if new_sugs:
        profile = save_profile({"ai_cv_suggestions": new_sugs, "ai_cv_powered": True})

    return jsonify(
        {
            "ok": True,
            "profile": profile,
            "cv_audit": analyze_cv(profile),
            "ai_reply": ai_reply,
            "rescored": rescored,
            "message": f"Özel AI talimatların kaydedildi! {rescored} ilan kurallarına göre yeniden puanlandı.",
        }
    )


# ----------------- CV MOTORU -----------------


@app.post("/api/cv/upload")
def api_upload_cv():
    if "file" not in request.files:
        return jsonify({"ok": False, "message": "Dosya seçilmedi."}), 400
    f = request.files["file"]
    if not f.filename:
        return jsonify({"ok": False, "message": "Geçerli bir dosya adı yok."}), 400

    ext = Path(f.filename).suffix.lower()
    if ext not in (".pdf", ".docx", ".txt", ".md"):
        return jsonify({"ok": False, "message": "Yalnız PDF, DOCX, TXT veya MD yükleyebilirsin."}), 400

    ensure_dirs()
    save_name = f"yuklenen_cv{ext}"
    dest = config.UPLOAD_DIR / save_name
    f.save(str(dest))

    try:
        text = extract_text_from_file(dest)
    except Exception as exc:
        return jsonify({"ok": False, "message": f"CV okunamadı: {exc}"}), 400

    parsed_bundle = extract_structured_profile_from_cv(text)
    extracted = parsed_bundle["profile_fields"]
    ai_suggestions = parsed_bundle["ai_suggestions"]
    ai_powered = parsed_bundle["ai_powered"]

    profile = load_profile()
    updates: dict[str, Any] = {
        "has_existing_cv": True,
        "existing_cv_filename": f.filename,
        "existing_cv_text": text,
        "ai_cv_suggestions": ai_suggestions,
        "ai_cv_powered": ai_powered,
    }
    # CV'den çıkarılan tüm anlamlı alanları otomatik profile doldur
    for k, v in extracted.items():
        if v not in (None, "", []):
            updates[k] = v

    updates.pop("full_name", None)  # adı yalnız kullanıcı yazar
    if profile.get("full_name") and (updates.get("department") or updates.get("target_roles")):
        updates["completed"] = True

    profile = save_profile(updates)

    # Mevcut ilanları yeni profile göre yeniden puanla
    for opp in list_opportunities():
        sc, reasons = score_opportunity(opp, profile)
        update_opportunity(opp["id"], {"score": sc, "score_reasons": reasons})

    audit = analyze_cv(profile, text)
    return jsonify(
        {
            "ok": True,
            "profile": profile,
            "cv_audit": audit,
            "extracted": extracted,
            "ai_powered": ai_powered,
            "filled_count": len([k for k, v in extracted.items() if v not in (None, "", [])]),
            "message": (
                f"CV okundu! {len([k for k, v in extracted.items() if v not in (None, '', [])])} alan otomatik dolduruldu "
                + ("ve yapay zeka önerileri hazırlandı." if ai_powered else "ve denetim önerileri hazırlandı.")
                + ("" if ad_kesin_mi() else " Şimdi formda adını ve soyadını yazıp kaydet.")
                + (" Adını bilmeden gizleyemediğim için metni yapay zekaya göndermedim; kaydettikten sonra CV'ni yeniden yükle." if ai_is_configured() and not ai_powered and not ad_kesin_mi() else "")
            ),
        }
    )


@app.post("/api/cv/refresh-ai-suggestions")
def api_refresh_ai_suggestions():
    profile = load_profile()
    sugs = generate_ai_suggestions_for_profile(profile)
    if not sugs:
        return jsonify(
            {
                "ok": False,
                "message": "Yapay zeka sağlayıcısı bağlı değil veya yanıt alınamadı. \"Bağlantılar ve ayarlar\" sayfasından ücretsiz Gemini/Groq/Ollama ekleyebilirsin.",
            }
        )
    saved = save_profile({"ai_cv_suggestions": sugs, "ai_cv_powered": True})
    return jsonify(
        {
            "ok": True,
            "profile": saved,
            "cv_audit": analyze_cv(saved),
            "message": f"Yapay zeka {len(sugs)} yeni iyileştirme önerisi üretti.",
        }
    )


@app.post("/api/cv/apply-suggestions")
def api_apply_cv_suggestions():
    payload = request.get_json(silent=True) or {}
    approved_ids = payload.get("approved_ids") or []
    profile = load_profile()
    updated = apply_approved_suggestions(profile, approved_ids)
    files = generate_cv_files(updated, opportunity=None)
    updated["master_cv_pdf"] = files["pdf_filename"]
    updated["master_cv_docx"] = files["docx_filename"]
    updated["master_cv_html"] = files["html_filename"]
    saved = save_profile(updated)
    return jsonify(
        {
            "ok": True,
            "profile": saved,
            "files": files,
            "cv_audit": analyze_cv(saved),
            "message": "Onayladığın iyileştirmeler uygulandı; Harvard/ATS uyumlu PDF + Word (.docx) CV oluşturuldu.",
        }
    )


@app.post("/api/cv/generate-master")
def api_generate_master_cv():
    profile = load_profile()
    files = generate_cv_files(profile, opportunity=None)
    saved = save_profile(
        {
            "master_cv_pdf": files["pdf_filename"],
            "master_cv_docx": files["docx_filename"],
            "master_cv_html": files["html_filename"],
        }
    )
    return jsonify({"ok": True, "profile": saved, "files": files, "message": "Harvard/ATS uyumlu Genel CV (PDF + Word + HTML) üretildi."})


@app.post("/api/opportunities/<int:opp_id>/tailor-cv")
def api_tailor_cv(opp_id: int):
    opp = get_opportunity(opp_id)
    if not opp:
        return jsonify({"ok": False, "message": "Kayıt bulunamadı."}), 404
    if kilit := _basvuru_kilidi(opp):
        return kilit
    profile = load_profile()
    files = generate_cv_files(profile, opportunity=opp)
    updated = update_opportunity(opp_id, {"custom_cv_path": files["pdf_filename"]})
    return jsonify(
        {
            "ok": True,
            "opportunity": updated,
            "files": files,
            "message": f"{opp['company_name']} pozisyonuna özel PDF CV oluşturuldu.",
        }
    )


@app.get("/files/cv/<path:filename>")
def serve_cv_file(filename: str):
    target = _safe_file_inside(config.CV_DIR, filename)
    if not target:
        return "Dosya bulunamadı", 404
    as_download = request.args.get("download") == "1"
    return send_file(target, as_attachment=as_download)


@app.get("/files/drafts/<path:filename>")
def serve_draft_file(filename: str):
    target = _safe_file_inside(config.DRAFTS_DIR, filename)
    if not target:
        return "Taslak bulunamadı", 404
    return send_file(target, as_attachment=True, download_name=target.name)


# ----------------- İLAN VE ŞİRKET RADARI -----------------


@app.get("/api/opportunities")
def api_list_opportunities():
    status = request.args.get("status", "tumu")
    source = request.args.get("source", "tumu")
    search = request.args.get("search", "")
    settings = load_settings(mask_secrets=True)
    items = list_opportunities(
        status=status,
        source=source,
        search=search,
        followup_days=settings.get("followup_days", 3),
    )
    stats = get_dashboard_stats(followup_days=settings.get("followup_days", 3))
    source_counts = get_source_counts(basvurulmamis=status == "basvurulmamis")
    return jsonify({"items": items, "stats": stats, "source_counts": source_counts})


@app.post("/api/opportunities/scan")
def api_scan_opportunities():
    payload = request.get_json(silent=True) or {}
    profile = load_profile()

    sources = payload.get("sources") or ["linkedin", "teknopark", "youth_tech", "web", "global_boards"]
    custom_kw = (payload.get("keyword") or "").strip()
    custom_city = (payload.get("city") or "").strip()
    limit = min(30, max(5, int(payload.get("limit") or 15)))

    target_cities = [custom_city] if custom_city else list(profile.get("target_cities") or [])
    if not target_cities:
        target_cities = [profile.get("city") or "İstanbul"]
    target_cities = target_cities[:5]

    # Arama sorguları için benzersiz il adları (İstanbul Anadolu+Avrupa -> tek "İstanbul" araması)
    search_cities: list[str] = []
    for c in target_cities:
        base_c = "İstanbul" if c.startswith("İstanbul") else c
        if base_c not in search_cities:
            search_cities.append(base_c)

    keywords = [custom_kw] if custom_kw else list(profile.get("target_roles") or [])
    if not keywords and profile.get("department"):
        keywords = [profile["department"]]
    if not keywords:
        keywords = ["stajyer"]

    raw_items: list[dict[str, Any]] = []
    source_counts: dict[str, int] = {}

    if "linkedin" in sources:
        li_found: list[dict[str, Any]] = []
        per_city = max(6, limit // max(1, len(search_cities)))
        for sc_city in search_cities[:3]:
            loc_q = f"{sc_city}, Turkey" if "turkey" not in sc_city.lower() else sc_city
            li_found.extend(search_linkedin_guest(keywords, location=loc_q, limit=per_city))
        source_counts["LinkedIn"] = len(li_found)
        raw_items.extend(li_found)

    if "teknopark" in sources:
        found = search_teknopark_companies(
            keywords,
            city=search_cities[0],
            district_pref=profile.get("district_pref", "Fark etmez"),
            target_cities=target_cities,
            limit=limit,
        )
        source_counts["Teknopark"] = len(found)
        raw_items.extend(found)

    if "youth_tech" in sources:
        found = search_youth_tech_portals(keywords, city=search_cities[0], limit=limit)
        source_counts["Genç Yetenek"] = len(found)
        raw_items.extend(found)

    if "web" in sources:
        web_found: list[dict[str, Any]] = []
        per_city = max(6, limit // max(1, len(search_cities)))
        for sc_city in search_cities[:3]:
            web_found.extend(search_web_internships(keywords, city=sc_city, limit=per_city))
        source_counts["TR Siteleri"] = len(web_found)
        raw_items.extend(web_found)

    if "global_boards" in sources:
        found = search_indeed_and_global_boards(keywords, city=search_cities[0], limit=limit)
        source_counts["Indeed/Global"] = len(found)
        raw_items.extend(found)

    added = 0
    updated_count = 0
    for item in raw_items:
        sc, reasons = score_opportunity(item, profile)
        item["score"] = sc
        item["score_reasons"] = reasons
        _, is_new = upsert_opportunity(item)
        if is_new:
            added += 1
        else:
            updated_count += 1

    # AI ve özel kullanıcı talimatı varsa yeni tarananları özel kuralla da değerlendir
    if (profile.get("ai_instructions") or "").strip():
        ai_scores = ai_evaluate_opportunities_with_instructions(list_opportunities()[:20], profile)
        for sc_item in ai_scores:
            opp = get_opportunity(sc_item["id"])
            if opp:
                reasons = [sc_item["reason"]] + [r for r in (opp.get("score_reasons") or []) if not r.startswith("AI kuralı:")][:3]
                update_opportunity(sc_item["id"], {"score": sc_item["score"], "score_reasons": reasons})

    breakdown = " · ".join(f"{k}: {v}" for k, v in source_counts.items())
    return jsonify(
        {
            "ok": True,
            "added": added,
            "updated": updated_count,
            "source_counts": source_counts,
            "message": f"Tarama bitti: {added} yeni, {updated_count} güncel ({breakdown}).",
        }
    )


@app.post("/api/opportunities/manual")
def api_add_manual_opportunity():
    payload = request.get_json(silent=True) or {}
    profile = load_profile()
    url = (payload.get("url") or "").strip()
    company = (payload.get("company_name") or "").strip()
    title = (payload.get("title") or "").strip()

    if not url and not company:
        return jsonify({"ok": False, "message": "En azından şirket adı veya ilan bağlantısı gir."}), 400

    info = fetch_manual_url_info(url=url, company_name=company, title=title)
    if payload.get("location"):
        info["location"] = payload["location"].strip()
    else:
        info["location"] = profile.get("city", "İstanbul")
    if payload.get("company_type"):
        info["company_type"] = payload["company_type"].strip()
    if payload.get("description"):
        info["description"] = payload["description"].strip()
    if payload.get("website"):
        info["website"] = payload["website"].strip()
    if payload.get("selected_email"):
        info["selected_email"] = payload["selected_email"].strip()

    sc, reasons = score_opportunity(info, profile)
    info["score"] = sc
    info["score_reasons"] = reasons
    opp, is_new = upsert_opportunity(info)

    # İstenirse eklerken e-postasını da bul
    if payload.get("auto_find_email") and not opp.get("selected_email"):
        found = discover_company_emails(
            opp["company_name"],
            known_website=opp.get("website", ""),
            city=profile.get("city", "İstanbul"),
        )
        opp = update_opportunity(
            opp["id"],
            {
                "website": found["website"],
                "found_emails": found["emails"],
                "selected_email": found["selected_email"],
            },
        ) or opp

    return jsonify({"ok": True, "opportunity": opp, "is_new": is_new})


@app.patch("/api/opportunities/<int:opp_id>")
def api_update_opportunity(opp_id: int):
    payload = request.get_json(silent=True) or {}
    opp = get_opportunity(opp_id)
    if opp and basvuruldu_mu(opp):
        # Giden mail, alıcı ve tarih değişmez; yalnız durum ve not
        payload = {k: v for k, v in payload.items() if k in ("status", "notes")}
        if payload.get("status") in ("yeni", "taslak"):
            return jsonify({"ok": False, "message": "Başvuruyu geri almak için Başvurularım sayfasındaki Geri al düğmesini kullan."}), 409
        if payload.get("status") == "takip_gonderildi":
            payload["followup_sent_at"] = datetime.now().isoformat(timespec="seconds")
        if "status" in payload:
            payload["durum_at"] = datetime.now().isoformat(timespec="seconds")
    elif opp and basvuruldu_mu({**opp, **payload}):
        payload.setdefault("sent_at", datetime.now().isoformat(timespec="seconds"))
        payload.setdefault("basvuru_yolu", "mail")
    updated = update_opportunity(opp_id, payload)
    if not updated:
        return jsonify({"ok": False, "message": "Kayıt bulunamadı."}), 404
    return jsonify({"ok": True, "opportunity": updated})


@app.delete("/api/opportunities/<int:opp_id>")
def api_delete_opportunity(opp_id: int):
    ok = delete_opportunity(opp_id)
    return jsonify({"ok": ok})


# ----------------- ŞİRKET E-POSTA BULUCU -----------------


@app.post("/api/opportunities/<int:opp_id>/find-email")
def api_find_email(opp_id: int):
    opp = get_opportunity(opp_id)
    if not opp:
        return jsonify({"ok": False, "message": "Kayıt bulunamadı."}), 404
    if kilit := _basvuru_kilidi(opp):
        return kilit
    payload = request.get_json(silent=True) or {}
    profile = load_profile()
    known_site = (payload.get("website") or opp.get("website") or "").strip()

    res = discover_company_emails(
        opp["company_name"],
        known_website=known_site,
        city=profile.get("city", "İstanbul"),
    )
    updated = update_opportunity(
        opp_id,
        {
            "website": res["website"],
            "found_emails": res["emails"],
            "selected_email": res["selected_email"] or opp.get("selected_email", ""),
        },
    )
    return jsonify({"ok": True, "opportunity": updated, "result": res})


@app.post("/api/opportunities/batch-find-emails")
def api_batch_find_emails():
    payload = request.get_json(silent=True) or {}
    max_count = min(15, max(1, int(payload.get("max_count") or 8)))
    profile = load_profile()
    items = [o for o in list_opportunities(status="basvurulmamis") if not (o.get("selected_email") or "").strip()][:max_count]

    found_count = 0
    for opp in items:
        res = discover_company_emails(
            opp["company_name"],
            known_website=opp.get("website", ""),
            city=profile.get("city", "İstanbul"),
        )
        update_opportunity(
            opp["id"],
            {
                "website": res["website"],
                "found_emails": res["emails"],
                "selected_email": res["selected_email"],
            },
        )
        if res["selected_email"]:
            found_count += 1

    return jsonify(
        {
            "ok": True,
            "checked": len(items),
            "found": found_count,
            "message": f"{len(items)} şirket tarandı, {found_count} şirket için e-posta adresi bulundu.",
        }
    )


# ----------------- TASLAK, GÖNDERİM VE TAKİP -----------------


def _gonderilecek_cv(opp: dict[str, Any], payload: dict[str, Any]) -> tuple[str, str]:
    """(dosya yolu, hata). Ekranda hangi CV göründüyse o eklenir; dosya yoksa sessizce başkası konmaz."""
    secilen = payload.get("cv")
    if not secilen:
        return _resolve_cv_attachment(load_profile(), opp, payload.get("cv_choice", "auto")), ""
    yol = _safe_file_inside(config.CV_DIR, str(secilen))
    if not yol or yol.suffix.lower() != ".pdf":
        return "", "Seçtiğin CV dosyası artık yok. Sayfayı yenileyip CV'yi yeniden seç."
    return str(yol), ""


def _resolve_cv_attachment(profile: dict[str, Any], opp: dict[str, Any], cv_choice: str) -> str:
    if cv_choice == "custom" and opp.get("custom_cv_path"):
        p = config.CV_DIR / Path(opp["custom_cv_path"]).name
        if p.exists():
            return str(p)
    if cv_choice == "master" and profile.get("master_cv_pdf"):
        p = config.CV_DIR / Path(profile["master_cv_pdf"]).name
        if p.exists():
            return str(p)
    # Otomatik seçim: özel CV varsa onu, yoksa ana CV'yi, o da yoksa üret
    if opp.get("custom_cv_path"):
        p = config.CV_DIR / Path(opp["custom_cv_path"]).name
        if p.exists():
            return str(p)
    if profile.get("master_cv_pdf"):
        p = config.CV_DIR / Path(profile["master_cv_pdf"]).name
        if p.exists():
            return str(p)
    if profile.get("full_name"):
        files = generate_cv_files(profile, opportunity=None)
        save_profile({"master_cv_pdf": files["pdf_filename"], "master_cv_html": files["html_filename"]})
        return files["pdf_path"]
    return ""


@app.post("/api/opportunities/<int:opp_id>/prepare-draft")
def api_prepare_draft(opp_id: int):
    opp = get_opportunity(opp_id)
    if not opp:
        return jsonify({"ok": False, "message": "Kayıt bulunamadı."}), 404
    payload = request.get_json(silent=True) or {}
    profile = load_profile()
    is_followup = bool(payload.get("is_followup"))
    if not is_followup and (kilit := _basvuru_kilidi(opp)):
        return kilit
    cv_choice = payload.get("cv_choice", "auto")
    lang = payload.get("lang", "auto")

    if payload.get("subject") and payload.get("body"):
        draft = {"subject": "", "body": "", "lang": lang if lang != "auto" else "tr"}  # metin kullanıcının; boşuna yeniden yazdırma
    else:
        draft = draft_application_email(alana_gore_profil(profile, opp.get("custom_cv_path") or ""), opp, is_followup=is_followup, lang=lang)
    subject = (payload.get("subject") or draft["subject"]).strip()
    body = (payload.get("body") or draft["body"]).strip()
    to_email = (payload.get("to_email") or opp.get("selected_email") or "").strip()

    attachment = _resolve_cv_attachment(profile, opp, cv_choice)
    eml_path = create_eml_draft(
        opp_id=opp_id,
        company_name=opp["company_name"],
        sender_email=profile.get("email", ""),
        to_email=to_email,
        subject=subject,
        body=body,
        attachment_path=attachment,
    )
    eml_name = Path(eml_path).name

    new_status = opp["status"]
    if opp["status"] == "yeni":
        new_status = "taslak"

    # Takip taslağı, giden ilk mailin kaydını ezmesin
    updated = update_opportunity(opp_id, {"eml_path": eml_name}) if basvuruldu_mu(opp) else update_opportunity(
        opp_id,
        {
            "selected_email": to_email,
            "draft_subject": subject,
            "draft_body": body,
            "eml_path": eml_name,
            "status": new_status,
        },
    )
    links = build_compose_links(to_email, subject, body)
    return jsonify(
        {
            "ok": True,
            "opportunity": updated,
            "subject": subject,
            "body": body,
            "lang": draft.get("lang", "tr"),
            "to_email": to_email,
            "attachment_filename": Path(attachment).name if attachment else "",
            "eml_filename": eml_name,
            "linkedin_note": build_linkedin_note(profile, opp),
            "links": links,
        }
    )


@app.post("/api/opportunities/<int:opp_id>/interview-prep")
def api_interview_prep(opp_id: int):
    opp = get_opportunity(opp_id)
    if not opp:
        return jsonify({"ok": False, "message": "Kayıt bulunamadı."}), 404
    profile = load_profile()
    prep = generate_interview_prep(profile, opp)
    return jsonify({"ok": True, "prep": prep})


_gonderim_sirasi = threading.Lock()


@app.post("/api/opportunities/<int:opp_id>/send")
def api_send_opportunity(opp_id: int):
    with _gonderim_sirasi:  # iki sekmeden aynı anda basılırsa ikinci istek kaydın kilitlendiğini görsün
        return _gonder(opp_id)


def _gonder(opp_id: int):
    opp = get_opportunity(opp_id)
    if not opp:
        return jsonify({"ok": False, "message": "Kayıt bulunamadı."}), 404
    payload = request.get_json(silent=True) or {}
    if payload.get("onay") is not True:
        return jsonify({"ok": False, "message": "Mail gönderilmedi. Önce Başvur sayfasında alıcıyı ve CV'yi görüp onaylaman gerekiyor."}), 400
    profile = load_profile()

    to_email = (payload.get("to_email") or opp.get("selected_email") or "").strip()
    subject = (payload.get("subject") or opp.get("draft_subject") or "").strip()
    body = (payload.get("body") or opp.get("draft_body") or "").strip()
    is_followup = bool(payload.get("is_followup"))
    if is_followup and not basvuruldu_mu(opp):
        return jsonify({"ok": False, "message": "Hatırlatma yalnız başvurduğun yere gönderilir."}), 400
    if not is_followup and (kilit := _basvuru_kilidi(opp)):
        return kilit
    attachment, hata = _gonderilecek_cv(opp, payload)
    if hata:
        return jsonify({"ok": False, "message": hata}), 409

    if not subject or not body:
        draft = draft_application_email(profile, opp, is_followup=is_followup)
        subject = subject or draft["subject"]
        body = body or draft["body"]

    result = send_opportunity_email(
        opportunity=opp,
        to_email=to_email,
        subject=subject,
        body=body,
        attachment_path=attachment,
        is_followup=is_followup,
    )
    if result["ok"] and not is_followup:
        update_opportunity(opp_id, {"custom_cv_path": Path(attachment).name})  # Başvurularım'da giden CV görünsün
    updated = get_opportunity(opp_id)
    return jsonify({**result, "opportunity": updated})


# ----------------- BAŞVURULARIM -----------------


@app.get("/api/applications")
def api_applications():
    settings = load_settings(mask_secrets=True)
    return jsonify(
        {
            "items": list_applications(followup_days=settings.get("followup_days", 3)),
            "can_sync": bool(settings.get("smtp_user") and settings.get("has_smtp_password")),
            "has_list": bool(list_basvuru()),
        }
    )


def _basvuru_bilgisi(payload: dict[str, Any]) -> tuple[str, str, str]:
    """(yol, tarih, hata) döner."""
    yol = payload.get("basvuru_yolu") or ""
    if yol not in BASVURU_YOLLARI:
        return "", "", "Nasıl başvurduğunu seç."
    bugun = datetime.now().date()
    try:
        tarih = datetime.strptime(payload.get("tarih") or bugun.isoformat(), "%Y-%m-%d").date()
    except ValueError:
        return "", "", "Tarih geçersiz."
    if tarih > bugun:
        return "", "", "Başvuru tarihi gelecekte olamaz."
    return yol, tarih.isoformat(), ""


@app.post("/api/opportunities/<int:opp_id>/applied")
def api_mark_applied(opp_id: int):
    opp = get_opportunity(opp_id)
    if not opp:
        return jsonify({"ok": False, "message": "Kayıt bulunamadı."}), 404
    if kilit := _basvuru_kilidi(opp):
        return kilit
    yol, tarih, hata = _basvuru_bilgisi(request.get_json(silent=True) or {})
    if hata:
        return jsonify({"ok": False, "message": hata}), 400
    return jsonify({"ok": True, "message": f"{opp['company_name']} başvuruldu olarak işaretlendi.", "opportunity": mark_applied(opp_id, yol, tarih)})


@app.post("/api/opportunities/<int:opp_id>/applied/undo")
def api_undo_applied(opp_id: int):
    opp = undo_applied(opp_id)
    if not opp:
        return jsonify({"ok": False, "message": "Bu kayıt geri alınamaz; mail gerçekten gitmiş ya da başvuru yok."}), 409
    return jsonify({"ok": True, "message": f"{opp['company_name']} yeniden İlanlar sayfasına taşındı.", "opportunity": opp})


@app.post("/api/applications/manual")
def api_manual_application():
    payload = request.get_json(silent=True) or {}
    sirket = (payload.get("company_name") or "").strip()
    url = (payload.get("url") or "").strip()
    if not sirket:
        return jsonify({"ok": False, "message": "Şirket adını yaz."}), 400
    if url and not url.lower().startswith(("http://", "https://")):
        return jsonify({"ok": False, "message": "Bağlantı http:// ya da https:// ile başlamalı."}), 400
    yol, tarih, hata = _basvuru_bilgisi(payload)
    if hata:
        return jsonify({"ok": False, "message": hata}), 400
    opp, _ = upsert_opportunity({"company_name": sirket, "title": (payload.get("title") or "").strip(), "url": url, "source": "manuel"})
    if kilit := _basvuru_kilidi(opp):
        return kilit
    return jsonify({"ok": True, "message": f"{opp['company_name']} başvurularına eklendi.", "opportunity": mark_applied(opp["id"], yol, tarih)})


@app.post("/api/applications/sync")
def api_sync_applications():
    giden, gelen = sync_sent_from_mailbox(), check_imap_replies()
    hatalar = [s["message"] for s in (giden, gelen) if not s["ok"]]
    adlar = ", ".join(get_opportunity(i)["company_name"] for i in giden["found"])
    mesaj = " ".join(hatalar) if hatalar else (f"Gönderilenler: {len(giden['found'])} başvuru eklendi ({adlar}). " if adlar else "Gönderilenler: yeni başvuru yok. ") + gelen["message"]
    return jsonify({"ok": not hatalar, "message": mesaj, "changed": len(giden["found"]) + gelen["matched"] + gelen.get("auto", 0)})


@app.get("/api/export/csv")
def api_export_csv():
    items = list_opportunities()
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(
        [
            "ID",
            "Şirket",
            "Pozisyon",
            "Puan",
            "Durum",
            "Kaynak",
            "Konum",
            "Web Sitesi",
            "Seçili E-Posta",
            "Gönderim Tarihi",
            "Yanıt Özeti",
            "İlan Linki",
            "Notlar",
        ]
    )
    # İlan başlığını başkaları yazar; = + - @ ile başlayan hücreyi Excel formül sanıp çalıştırmasın
    duz = lambda v: f"'{v}" if isinstance(v, str) and v.lstrip()[:1] in ("=", "+", "-", "@") else v
    for o in items:
        writer.writerow(
            duz(v)
            for v in [
                o["id"],
                o["company_name"],
                o["title"],
                o["score"],
                o["status"],
                o["source"],
                o["location"],
                o["website"],
                o["selected_email"],
                o["sent_at"],
                o["reply_snippet"],
                o["url"],
                o["notes"],
            ]
        )
    # Excel'de Türkçe karakterler düzgün açılsın diye UTF-8 BOM
    raw = ("\ufeff" + output.getvalue()).encode("utf-8")
    return send_file(
        io.BytesIO(raw),
        mimetype="text/csv; charset=utf-8",
        as_attachment=True,
        download_name=f"staj_radari_takip_{datetime.now().strftime('%Y%m%d')}.csv",
    )


# ----------------- AYARLAR, PAYLAŞIM VE SIFIRLAMA -----------------


@app.post("/api/settings")
def api_save_settings():
    payload = request.get_json(silent=True) or {}
    if payload.get("ollama_url"):
        try:
            payload["ollama_url"] = ollama_adresi(str(payload["ollama_url"]))
        except ValueError as exc:
            return jsonify({"ok": False, "message": str(exc)}), 400
    saved = save_settings(payload)
    return jsonify({"ok": True, "settings": saved, "message": "Ayarlar kaydedildi."})


@app.post("/api/ai/models")
def api_ai_models():
    from src.ai_helper import fetch_available_models

    payload = request.get_json(silent=True) or {}
    res = fetch_available_models(
        provider=payload.get("ai_provider", "none"),
        api_key=payload.get("ai_api_key", ""),
        ollama_url=payload.get("ollama_url", ""),
    )
    return jsonify({"ok": True, **res})


@app.post("/api/settings/test-email")
def api_test_email():
    return jsonify(send_test_email())


@app.get("/api/share/clean-zip")
def api_download_clean_zip():
    zip_path = create_clean_share_zip()
    return send_file(zip_path, as_attachment=True, download_name="staj-radari-paylasim.zip")


@app.post("/api/reset-data")
def api_reset_data():
    """Tüm kişisel profil, CV, taslak ve başvuru verilerini yerelden temizler."""
    if config.DATA_DIR.exists():
        shutil.rmtree(config.DATA_DIR, ignore_errors=True)
    kalan = [p.name for p in config.DATA_DIR.rglob("*") if p.is_file()]
    ensure_dirs()
    init_db()
    if kalan:
        return jsonify({"ok": False, "message": f"Bazı dosyalar silinemedi: {', '.join(kalan[:5])}. Başka bir programda açıksa kapatıp yeniden dene."})
    return jsonify({"ok": True, "message": "Tüm kişisel veriler temizlendi. Sistem sıfır durumuna döndü."})


def main() -> None:
    import sys

    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass

    port = int(os.environ.get("STAJ_RADARI_PORT", "8765"))
    url = f"http://127.0.0.1:{port}"
    print(f"\n  Staj Radari calisiyor: {url}")
    print("  Kapatmak icin bu pencereyi kapatabilir veya Ctrl+C yapabilirsin.\n")

    if os.environ.get("STAJ_RADARI_NO_BROWSER") != "1":
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()

    app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)


if __name__ == "__main__":
    main()
