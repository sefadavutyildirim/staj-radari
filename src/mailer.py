"""Başvuru & takip e-postası üretimi, .eml taslak, Gmail/Outlook web bağlantısı, SMTP gönderim ve IMAP yanıt takibi."""
from __future__ import annotations

import email
import email.policy
import imaplib
import re
import smtplib
import ssl
from datetime import datetime, timedelta
from email.header import decode_header
from email.message import EmailMessage
from email.utils import getaddresses, parsedate_to_datetime
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import config
from .ai_helper import ai_is_configured, generate_text
from .config import MICROSOFT_ALANLARI, load_settings, mail_alani
from .db import count_sent_today, has_sent_to_email, list_applications, list_opportunities, log_send, update_opportunity


def _slugify(text: str) -> str:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ ", "cgiosuCGIOSU-")
    cleaned = text.translate(tr_map)
    return re.sub(r"[^a-zA-Z0-9_-]+", "", cleaned).strip("-").lower()[:40] or "taslak"


def _detect_email_language(opportunity: dict[str, Any]) -> str:
    txt = f"{opportunity.get('title', '')} {opportunity.get('description', '')}".lower()
    en_hits = sum(1 for w in ("intern", "internship", "engineer", "analyst", "developer", "remote", "summer", "talent") if w in txt)
    tr_hits = sum(1 for w in ("stajyer", "staj", "türkiye", "istanbul", "çalışma", "ilan", "ekip", "uzman") if w in txt)
    return "en" if (en_hits >= 2 and tr_hits == 0) else "tr"


def draft_application_email(
    profile: dict[str, Any],
    opportunity: dict[str, Any],
    is_followup: bool = False,
    lang: str = "auto",
    ai: bool = True,
) -> dict[str, str]:
    """CEO & İK onaylı ~110 kelimelik keskin, yüksek dönüşlü Türkçe veya İngilizce başvuru/takip e-postası üretir."""
    chosen_lang = _detect_email_language(opportunity) if lang == "auto" else (lang if lang in ("tr", "en") else "tr")
    full_name = (profile.get("full_name") or "Ad Soyad").strip()
    uni = (profile.get("university") or "").strip()
    dept = (profile.get("department") or "").strip()
    grade = (profile.get("grade") or "2. Sınıf").strip()
    term = (profile.get("term") or "Bahar Dönemi").strip()
    work_days = profile.get("work_days") or 20
    start_date = (profile.get("start_date") or "").strip()
    end_date = (profile.get("end_date") or "").strip()
    company = (opportunity.get("company_name") or "Şirket").strip()
    title = (opportunity.get("title") or "Stajyer").strip()
    skills = [s.strip() for s in (profile.get("skills") or []) if s.strip()]
    projects = [p for p in (profile.get("projects") or []) if p.get("name")]
    phone = (profile.get("phone") or "").strip()
    linkedin = (profile.get("linkedin") or "").strip()
    github = (profile.get("github") or "").strip()
    portfolio = (profile.get("portfolio") or "").strip()

    top_project = projects[0] if projects else None
    proof_link = portfolio or github or linkedin

    if chosen_lang == "en":
        if is_followup:
            subject = f"Follow-up: {dept or 'Internship'} Application - {full_name}"
            body = (
                f"Hi {company} Team,\n\n"
                f"Just bumping my recent internship application for {title} to the top of your inbox in case it got buried. "
                f"I am available for {work_days} work days ({term}) and my university covers mandatory internship insurance.\n\n"
                f"Would you be open to a quick 10-minute intro chat this week?\n\n"
                f"Best regards,\n{full_name}\n"
                + (f"{linkedin}\n" if linkedin else "")
                + (f"{github}\n" if github else "")
            ).strip()
            return {"subject": subject[:75], "body": body, "lang": "en"}

        subject = f"{dept or 'Tech'} Intern Intro | {full_name}"
        proj_line = (
            f"Recently, I built {top_project['name']} ({top_project.get('tech', '')}) to solve a real workflow problem."
            if top_project
            else f"I work hands-on with {', '.join(skills[:4]) or 'modern tools'} on real projects."
        )
        sgk_en = "My university covers full mandatory internship insurance (SGK)." if (profile.get("internship_type") == "zorunlu" and profile.get("school_insurance")) else ""
        body = (
            f"Hi {company} Team,\n\n"
            f"I'm a {dept} student at {uni} applying for {title} ({term}, {work_days} work days). {sgk_en}\n\n"
            f"{proj_line} "
            + (f"You can check my work here: {proof_link}\n\n" if proof_link else "\n\n")
            + "I attached my 1-page CV. Would you be open to a brief 10-minute intro call to see how I can support your team?\n\n"
            f"Best regards,\n{full_name}\n"
            + (f"Phone: {phone}\n" if phone else "")
            + (f"LinkedIn: {linkedin}\n" if linkedin else "")
        ).strip()
        return {"subject": subject[:75], "body": body, "lang": "en"}

    # Türkçe (varsayılan)
    staj_tipi = "Zorunlu Staj" if profile.get("internship_type") == "zorunlu" else "Gönüllü Staj"
    sgk_etiket = " (SGK Okuldan)" if (profile.get("internship_type") == "zorunlu" and profile.get("school_insurance")) else ""
    sgk_notu = (
        "Stajım zorunlu olup SGK sigortam üniversitem tarafından karşılanmaktadır."
        if (profile.get("internship_type") == "zorunlu" and profile.get("school_insurance"))
        else ""
    )
    tarih_metni = f"{term} - {work_days} iş günü"
    if start_date:
        tarih_metni += f" ({start_date}" + (f" / {end_date})" if end_date else " başlangıçlı)")

    if is_followup:
        subject = f"Hatırlatma: {dept or staj_tipi} Staj Başvurusu - {full_name}"
        body = (
            f"Merhaba {company} Ekibi,\n\n"
            f"Geçtiğimiz günlerde {title} ({tarih_metni}) için özgeçmişimi paylaşmıştım. "
            f"Yoğunluğunuz arasında gözden kaçmış olabileceği için kısa bir hatırlatma yapmak istedim. {sgk_notu}\n\n"
            f"Uygun görürseniz 10 dakikalık kısa bir tanışma görüşmesi yapmaktan mutluluk duyarım.\n\n"
            f"Saygılarımla,\n{full_name}\n"
            + (f"Tel: {phone}\n" if phone else "")
            + (f"LinkedIn: {linkedin}\n" if linkedin else "")
        ).strip()
        return {"subject": subject[:78], "body": body, "lang": "tr"}

    subject = f"{dept or 'Staj'} | {full_name} - {staj_tipi}{sgk_etiket}"

    if ai and ai_is_configured():
        ai_inst = (profile.get("ai_instructions") or "").strip()
        prompt = (
            f"Sen Senior CEO ve İK onaylı kısa soğuk e-posta uzmanısın. {company} ekibine gidecek EN FAZLA 110 kelimelik, "
            f"3 kısa paragraflık, abartısız ve yüksek dönüşlü Türkçe staj başvuru e-postası yaz. Sadece gövdeyi yaz, konu yazma.\n"
            f"Aday: {full_name}, {uni} {dept} {grade}. Staj: {tarih_metni}. {sgk_notu}\n"
            f"Yetkinlikler: {', '.join(skills[:5])}.\n"
            f"En güçlü proje: {top_project['name'] + ' - ' + top_project.get('desc', '') if top_project else 'Yok'}.\n"
            f"Pozisyon: {title}. İlan özeti: {(opportunity.get('description') or '')[:450]}\n"
            + (f"Adayın özel kuralları ve vurguları: {ai_inst[:500]}\n" if ai_inst else "")
            + "Son paragrafta tek sayfalık CV'nin ekte olduğunu belirtip 10 dakikalık kısa tanışma görüşmesi teklif et."
        )
        ai_body = generate_text(prompt)
        if ai_body:
            imza = [full_name]
            if phone:
                imza.append(f"Tel: {phone}")
            if linkedin:
                imza.append(f"LinkedIn: {linkedin}")
            if github:
                imza.append(f"GitHub: {github}")
            if full_name.lower() not in ai_body.lower():
                ai_body = ai_body.rstrip() + "\n\nSaygılarımla,\n" + "\n".join(imza)
            return {"subject": subject[:78], "body": ai_body.strip(), "lang": "tr"}

    desc_low = (opportunity.get("description") or "").lower()
    matched = [s for s in skills if s.lower() in desc_low]
    highlight = matched[:4] if matched else skills[:4]
    if top_project:
        proof_sentence = (
            f"Yakın zamanda {top_project['name']} projesinde ({top_project.get('tech') or ', '.join(highlight[:3])}) "
            f"uçtan uca çalıştım; ekibinizin günlük işlerine hızlıca katkı sunabilirim."
        )
    else:
        proof_sentence = (
            f"Özellikle {', '.join(highlight)} araçlarıyla pratik projeler geliştiriyorum ve "
            f"ekibinizin günlük iş yüküne hızlıca destek olabilirim."
            if highlight
            else "Bölümümle ilgili aktif projeler geliştiriyorum ve ekibinize hızlıca katkı sunabilirim."
        )

    body = (
        f"Merhaba {company} Ekibi,\n\n"
        f"{uni} {dept} {grade} öğrencisiyim. {company} bünyesinde {tarih_metni} kapsamında "
        f"'{title}' için staj yapmak istiyorum. {sgk_notu}\n\n"
        f"{proof_sentence}\n\n"
        f"Tek sayfalık güncel özgeçmişimi ekte paylaşıyorum. Uygun görürseniz 10 dakikalık kısa bir "
        f"tanışma görüşmesi yapmaktan mutluluk duyarım.\n\n"
        f"Saygılarımla,\n{full_name}\n"
        + (f"Tel: {phone}\n" if phone else "")
        + (f"LinkedIn: {linkedin}\n" if linkedin else "")
        + (f"GitHub / Portföy: {portfolio or github}\n" if (portfolio or github) else "")
    ).strip()

    return {"subject": subject[:78], "body": body, "lang": "tr"}


def build_linkedin_note(profile: dict[str, Any], opportunity: dict[str, Any]) -> str:
    """E-posta sonrası veya bağlantı isteği için 250 karakter altı insani LinkedIn kısa mesajı üretir."""
    dept = (profile.get("department") or "üniversite").strip()
    company = (opportunity.get("company_name") or "ekibiniz").strip()
    term = (profile.get("term") or "Bahar Dönemi").strip()
    sgk = " (SGK okuldan)" if (profile.get("internship_type") == "zorunlu" and profile.get("school_insurance")) else ""
    note = (
        f"Merhaba, {dept} öğrencisiyim. {company} için {term} zorunlu staj{sgk} başvurumu "
        f"e-posta ile paylaştım. Uygun vaktinizde kısaca tanışmak isterim, teşekkürler."
    )
    return note[:250]


def generate_interview_prep(profile: dict[str, Any], opportunity: dict[str, Any]) -> dict[str, Any]:
    """Şirkete, ilana ve adayın CV'sine göre 6 mülakat sorusu + STAR/XYZ cevap stratejisi + sorulacak 3 soru üretir."""
    company = (opportunity.get("company_name") or "Şirket").strip()
    title = (opportunity.get("title") or "Stajyer").strip()
    skills = [s.strip() for s in (profile.get("skills") or []) if s.strip()]
    projects = [p for p in (profile.get("projects") or []) if p.get("name")]

    if ai_is_configured():
        from .ai_helper import generate_json

        ai_inst = (profile.get("ai_instructions") or "").strip()
        prompt = (
            f"{company} şirketindeki '{title}' staj mülakatına hazırlanan öğrenci için JSON formatında mülakat rehberi üret:\n"
            '{"questions": [{"q": "Soru", "tip": "STAR/XYZ ile nasıl cevaplamalı"}], "ask_them": ["Şirkete sorulacak akıllı soru 1", "...", "..."]}\n'
            f"Öğrenci: {profile.get('university')} {profile.get('department')} {profile.get('grade')}.\n"
            f"Yetkinlikler: {', '.join(skills[:8])}.\n"
            f"Projeler: {', '.join(p['name'] for p in projects[:3])}.\n"
            f"İlan özeti: {(opportunity.get('description') or '')[:600]}\n"
            + (f"Adayın özel notları ve tercihleri: {ai_inst[:450]}\n" if ai_inst else "")
            + "Tam 6 soru ve 3 şirket sorusu üret. Kısa, pratik Türkçe yaz."
        )
        ai_res = generate_json(prompt)
        if ai_res and isinstance(ai_res.get("questions"), list) and ai_res["questions"]:
            return {
                "company": company,
                "title": title,
                "ai_powered": True,
                "questions": ai_res["questions"][:6],
                "ask_them": (ai_res.get("ask_them") or [])[:3],
            }

    proj_name = projects[0]["name"] if projects else "yaptığın en güçlü proje"
    top_skills = ", ".join(skills[:4]) if skills else "bölüm araçların"
    questions = [
        {
            "q": "Kısaca kendinden ve neden bu alanda staj yapmak istediğinden bahseder misin?",
            "tip": f"60 saniyede cevapla: {profile.get('university', 'okulun')} {profile.get('department', 'bölümün')} + en somut projen ({proj_name}) + {company} ekibine neden katkı sunabileceğin.",
        },
        {
            "q": f"CV'ndeki '{proj_name}' projesinde tam olarak hangi problemi çözdün?",
            "tip": "Google XYZ kalıbıyla anlat: Hangi sorunu gördün (X), nasıl ölçtün/doğruladın (Y), hangi araç ve adımlarla çözdün (Z).",
        },
        {
            "q": f"'{title}' kapsamında {top_skills} konularında deneyimin ne seviyede?",
            "tip": "Bilmediğin yere 'bilmiyorum ama şu şekilde hızla öğrenirim' de; bildiğin kısımlarda gerçek ekran/kod/veri örneği ver.",
        },
        {
            "q": "Bir projede veya ekip çalışmasında işler planladığın gibi gitmediğinde ne yaptın?",
            "tip": "STAR kalıbı: Durum -> Senin görevin -> Aldığın somut aksiyon -> Çıkardığın ders.",
        },
        {
            "q": f"Neden özellikle {company} ile çalışmak istiyorsun?",
            "tip": "Görüşme öncesi şirketin web sitesinden 1 ürününü veya son projesini incele ve buna somut atıf yap.",
        },
        {
            "q": "Staj süren, haftalık gün sayın ve okul sigorta durumun nasıl?",
            "tip": f"Net konuş: {profile.get('term', 'Bahar Dönemi')}, {profile.get('work_days', 20)} iş günü" + (" ve SGK sigortam okul tarafından karşılanıyor." if profile.get("school_insurance") else "."),
        },
    ]
    ask_them = [
        f"Bu staj döneminin sonunda 'çok verimli bir staj geçirdi' demeniz için ilk 1 ayda hangi çıktıyı görmeyi beklersiniz?",
        f"{title} ekibinde günlük olarak en çok hangi araçlar ve veri/iş akışları kullanılıyor?",
        "Staj sürecinde başarılı olan öğrenciler için dönem sonrası yarı zamanlı devam etme imkanı oluyor mu?",
    ]
    return {
        "company": company,
        "title": title,
        "ai_powered": False,
        "questions": questions,
        "ask_them": ask_them,
    }


def build_compose_links(to_email: str, subject: str, body: str) -> dict[str, str]:
    """Şifre vermeden tek tıkla e-posta taslağı açmak için Gmail, Outlook Web ve mailto bağlantıları."""
    to_q = quote(to_email or "")
    su_q = quote(subject or "")
    body_q = quote(body or "")
    return {
        "gmail_web": f"https://mail.google.com/mail/?view=cm&fs=1&to={to_q}&su={su_q}&body={body_q}",
        "outlook_web": f"https://outlook.live.com/mail/0/deeplink/compose?to={to_q}&subject={su_q}&body={body_q}",
        "mailto": f"mailto:{to_q}?subject={su_q}&body={body_q}",
    }


def create_eml_draft(
    opp_id: int,
    company_name: str,
    sender_email: str,
    to_email: str,
    subject: str,
    body: str,
    attachment_path: str = "",
) -> str:
    """Outlook / Thunderbird / Apple Mail'de çift tıklayınca ekli CV ile açılan .eml taslak dosyası üretir."""
    config.ensure_dirs()
    msg = EmailMessage()
    if sender_email:
        msg["From"] = sender_email
    msg["To"] = to_email
    msg["Subject"] = subject
    msg["X-Unsent"] = "1"
    msg.set_content(body)

    if attachment_path and Path(attachment_path).exists():
        p = Path(attachment_path)
        data = p.read_bytes()
        maintype, subtype = ("application", "pdf") if p.suffix.lower() == ".pdf" else ("application", "octet-stream")
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=p.name)

    filename = f"taslak_{opp_id}_{_slugify(company_name)}.eml"
    out_path = config.DRAFTS_DIR / filename
    out_path.write_bytes(msg.as_bytes())
    return str(out_path)


def _build_message(sender: str, to_email: str, subject: str, body: str, attachment_path: str = "") -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to_email.strip()
    msg["Subject"] = subject.strip()
    msg.set_content(body.strip())
    if attachment_path and Path(attachment_path).exists():
        p = Path(attachment_path)
        msg.add_attachment(
            p.read_bytes(),
            maintype="application",
            subtype="pdf" if p.suffix.lower() == ".pdf" else "octet-stream",
            filename=p.name,
        )
    return msg


def is_guessed_email(opportunity: dict[str, Any], to_email: str) -> bool:
    """Adres şirketin sitesinde görülmemiş, yalnız tahmin edilmişse True."""
    target = (to_email or "").strip().lower()
    return any(
        e.get("is_guess") and (e.get("email") or "").lower() == target
        for e in opportunity.get("found_emails") or []
        if isinstance(e, dict)
    )


def _find_folder(mail: imaplib.IMAP4, isaret: str, varsayilan: str) -> str:
    """Klasör adı dile göre değişir; \\Drafts, \\Sent gibi işaretinden bulunur."""
    status, folders = mail.list()
    for raw in folders or [] if status == "OK" else []:
        line = raw.decode("ascii", "ignore") if isinstance(raw, bytes) else str(raw)
        if f"\\{isaret}" in line:
            m = re.search(r'"([^"]+)"\s*$', line)
            return f'"{m.group(1)}"' if m else line.split()[-1]
    return f'"{varsayilan}"'


# Bu alan adlarında alan adı şirketi göstermez, tam adres gerekir
ORTAK_ALANLAR = {"gmail.com", "googlemail.com", "hotmail.com", "outlook.com", "outlook.com.tr", "live.com", "yahoo.com", "icloud.com", "yandex.com", "yandex.com.tr", "mynet.com", "windowslive.com", "msn.com", "proton.me", "protonmail.com"}


def _eslesme_anahtari(adres: str) -> str:
    adres = adres.strip().lower()
    alan = adres.rsplit("@", 1)[-1]
    return adres if alan in ORTAK_ALANLAR else alan


def _yerel_zaman(tarih: str) -> str:
    return parsedate_to_datetime(tarih).astimezone().isoformat(timespec="seconds")[:19]


def sync_sent_from_mailbox(gun: int = 30) -> dict[str, Any]:
    """Gmail taslağından elle gönderilen başvuruları Gönderilenler'den bulup listeye işler. Posta kutusunu değiştirmez."""
    cfg = load_settings(mask_secrets=False)
    user, password = (cfg.get("smtp_user") or "").strip(), (cfg.get("smtp_password") or "").strip()
    bekleyen = [
        o
        for o in list_opportunities(status="basvurulmamis")
        if "@" in (o.get("selected_email") or "") and (o.get("draft_subject") or "").strip()
    ]
    if not user or not password or not bekleyen:
        return {"ok": True, "found": []}
    # Alıcı aynı şirketin başka bir adresine çevrilmiş olabilir: alan adı ve konu birlikte tutmalı
    aranan: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for o in sorted(bekleyen, key=lambda o: o["status"] != "taslak"):
        aranan.setdefault((_eslesme_anahtari(o["selected_email"]), " ".join(o["draft_subject"].split())), []).append(o)
    bulunan = []
    try:
        host = (cfg.get("imap_host") or "imap.gmail.com").strip()
        with imaplib.IMAP4_SSL(host, int(cfg.get("imap_port") or 993), timeout=25) as mail:
            mail.login(user, password)
            mail.select(_find_folder(mail, "Sent", "[Gmail]/Sent Mail"), readonly=True)
            tarih = imaplib.Time2Internaldate(datetime.now().timestamp() - gun * 86400)[1:12].strip()
            nolar = mail.search(None, "SINCE", tarih)[1][0].split()
            if not nolar:
                return {"ok": True, "found": []}
            basliklar = mail.fetch(b",".join(nolar), "(BODY.PEEK[HEADER.FIELDS (TO SUBJECT)])")[1]
            for parca in basliklar:
                if not isinstance(parca, tuple):
                    continue
                bas = email.message_from_bytes(parca[1], policy=email.policy.default)
                konu = " ".join(str(bas["Subject"] or "").split())
                for _, adres in getaddresses([str(bas["To"] or "")]):
                    adaylar = aranan.get((_eslesme_anahtari(adres), konu))
                    if not adaylar:
                        continue
                    opp = next((o for o in adaylar if o["selected_email"].strip().lower() == adres.lower()), adaylar[0])
                    adaylar.remove(opp)
                    msg = email.message_from_bytes(mail.fetch(parca[0].split()[0], "(BODY.PEEK[])")[1][0][1], policy=email.policy.default)
                    govde = msg.get_body(("plain",))
                    zaman = _yerel_zaman(str(msg["Date"]))
                    alanlar = {
                        "status": "gonderildi",
                        "sent_at": zaman,
                        "selected_email": adres,
                        "basvuru_yolu": "mail",
                    }
                    if govde:
                        alanlar["draft_body"] = govde.get_content().replace("\r\n", "\n").strip()
                    log_send(opp["id"], adres, konu, "ilk", "ok", sent_at=zaman)
                    update_opportunity(opp["id"], alanlar)
                    bulunan.append(opp["id"])
        return {"ok": True, "found": bulunan}
    except Exception as exc:
        return {"ok": False, "found": bulunan, "message": f"Gmail'in Gönderilenler'i okunamadı: {exc}"}


def save_mailbox_draft(to_email: str, subject: str, body: str, attachment_path: str = "") -> dict[str, Any]:
    """Ekli CV ile birlikte e-posta hesabının Taslaklar klasörüne taslak bırakır; hiçbir şey göndermez."""
    cfg = load_settings(mask_secrets=False)
    user = (cfg.get("smtp_user") or "").strip()
    password = (cfg.get("smtp_password") or "").strip()
    if not user or not password:
        return {"ok": False, "message": "Taslak için e-posta ayarların eksik."}
    if not attachment_path or not Path(attachment_path).exists():
        return {"ok": False, "message": "Eklenecek CV dosyası bulunamadı, taslak oluşturulmadı."}
    msg = _build_message(user, to_email, subject, body, attachment_path)
    if not to_email.strip():
        del msg["To"]
    try:
        host = (cfg.get("imap_host") or "imap.gmail.com").strip()
        with imaplib.IMAP4_SSL(host, int(cfg.get("imap_port") or 993), timeout=25) as mail:
            mail.login(user, password)
            status, _ = mail.append(_find_folder(mail, "Drafts", "[Gmail]/Drafts"), "(\\Draft)", None, msg.as_bytes(policy=msg.policy.clone(linesep="\r\n")))
        if status != "OK":
            return {"ok": False, "message": "Taslak kaydedilemedi."}
        return {"ok": True, "message": "Taslak, CV ekli olarak Gmail Taslaklar'a kondu."}
    except Exception as exc:
        return {"ok": False, "message": f"Taslak kaydedilemedi: {exc}"}


def _smtp_deliver(
    host: str,
    port: int,
    user: str,
    password: str,
    msg: EmailMessage,
) -> None:
    if port == 465:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(host, port, timeout=20, context=context) as server:
            server.login(user, password)
            server.send_message(msg)
    else:
        context = ssl.create_default_context()
        with smtplib.SMTP(host, port, timeout=20) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(user, password)
            server.send_message(msg)


def mail_hatasi(exc: Exception, user: str = "") -> str:
    """Sunucudan gelen İngilizce hatayı ne yapılacağını söyleyen Türkçe cümleye çevirir."""
    if mail_alani(user) in MICROSOFT_ALANLARI:
        return "Hotmail ve Outlook, uygulamaların şifreyle mail göndermesine izin vermiyor. Gmail adresi kullan ya da başvuruyu taslak olarak indirip kendin gönder."
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return "Mail adresi ya da uygulama şifresi kabul edilmedi. Normal mail şifreni değil, 16 harfli uygulama şifresini girdiğinden emin ol. Google şifreni değiştirdiysen eski uygulama şifresi silinir, yenisini oluştur."
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        return "Alıcı adresi kabul edilmedi. Adreste yazım hatası olabilir."
    if isinstance(exc, (OSError, smtplib.SMTPServerDisconnected)) and not isinstance(exc, smtplib.SMTPResponseException):
        return "Mail sunucusuna ulaşılamadı. İnternetini kontrol et; okul ya da iş yeri ağı mail göndermeyi engelliyor olabilir."
    return f"Mail gönderilemedi: {exc}"


def send_test_email(to_email: str = "") -> dict[str, Any]:
    """Kullanıcının SMTP ayarlarını doğrulamak için kendi hesabına test e-postası gönderir."""
    cfg = load_settings(mask_secrets=False)
    user = (cfg.get("smtp_user") or "").strip()
    password = (cfg.get("smtp_password") or "").strip()
    host = (cfg.get("smtp_host") or "smtp.gmail.com").strip()
    port = int(cfg.get("smtp_port") or 587)
    target = (to_email or user).strip()

    if not user or not password:
        return {"ok": False, "message": "Önce Ayarlar ekranından e-posta adresini ve Uygulama Şifreni kaydetmelisin."}

    msg = EmailMessage()
    msg["From"] = user
    msg["To"] = target
    msg["Subject"] = "Staj Radarı - E-Posta Bağlantı Testi Başarılı"
    msg.set_content(
        "Merhaba,\n\nStaj Radarı doğrudan e-posta gönderim bağlantın sorunsuz çalışıyor.\n"
        "Artık onayladığın staj başvurularını ekinde PDF özgeçmişinle güvenle gönderebilirsin."
    )
    try:
        _smtp_deliver(host, port, user, password, msg)
        log_send(None, target, msg["Subject"], "test", "ok")
        return {"ok": True, "message": f"Test e-postası {target} adresine gönderildi."}
    except Exception as exc:
        log_send(None, target, msg["Subject"], "test", "hata", str(exc))
        return {"ok": False, "message": mail_hatasi(exc, user)}


def send_opportunity_email(
    opportunity: dict[str, Any],
    to_email: str,
    subject: str,
    body: str,
    attachment_path: str = "",
    is_followup: bool = False,
    force_resend: bool = False,
) -> dict[str, Any]:
    """Belirli bir başvuruyu kullanıcının SMTP hesabıyla ekli PDF CV ile gönderir."""
    cfg = load_settings(mask_secrets=False)
    user = (cfg.get("smtp_user") or "").strip()
    password = (cfg.get("smtp_password") or "").strip()
    host = (cfg.get("smtp_host") or "smtp.gmail.com").strip()
    port = int(cfg.get("smtp_port") or 587)
    daily_limit = int(cfg.get("daily_email_limit") or 25)

    if not user or not password:
        return {
            "ok": False,
            "message": "Doğrudan gönderim için e-posta ayarların eksik. İstersen Ayarlar'dan ekle, istemezsen .eml veya Gmail Web taslağını kullan.",
        }
    if not to_email or "@" not in to_email:
        return {"ok": False, "message": "Geçerli bir alıcı e-posta adresi bulunamadı."}

    if is_guessed_email(opportunity, to_email):
        return {
            "ok": False,
            "message": f"{to_email} tahmini bir adres, şirketin sitesinde görünmüyor. Doğru adresi yazmadan gönderilmez.",
        }

    sent_today = count_sent_today()
    if sent_today >= daily_limit:
        return {
            "ok": False,
            "message": f"Günlük spam koruması sınırına ({daily_limit} e-posta) ulaşıldı. Yarın devam edebilir veya taslak kullanabilirsin.",
        }

    if not is_followup and not force_resend and has_sent_to_email(to_email):
        return {
            "ok": False,
            "message": f"{to_email} adresine daha önce başvuru gönderilmiş. Çift gönderimi önlemek için durduruldu.",
        }

    msg = _build_message(user, to_email, subject, body, attachment_path)

    kind = "takip" if is_followup else "ilk"
    try:
        _smtp_deliver(host, port, user, password, msg)
        now = datetime.now().isoformat(timespec="seconds")
        log_send(opportunity["id"], to_email, subject, kind, "ok")
        if is_followup:
            update_opportunity(
                opportunity["id"],
                {
                    "status": "takip_gonderildi",
                    "followup_sent_at": now,
                    "selected_email": to_email,
                },
            )
        else:
            update_opportunity(
                opportunity["id"],
                {
                    "status": "gonderildi",
                    "sent_at": now,
                    "basvuru_yolu": "mail",
                    "selected_email": to_email,
                    "draft_subject": subject,
                    "draft_body": body,
                },
            )
        return {"ok": True, "message": f"E-posta {to_email} adresine başarıyla gönderildi."}
    except Exception as exc:
        log_send(opportunity["id"], to_email, subject, kind, "hata", str(exc))
        return {"ok": False, "message": mail_hatasi(exc, user)}


def _decode_mime_header(value: str) -> str:
    parts = decode_header(value or "")
    out = []
    for text, enc in parts:
        if isinstance(text, bytes):
            out.append(text.decode(enc or "utf-8", errors="ignore"))
        else:
            out.append(str(text))
    return "".join(out)


_ROBOT_GONDEREN = re.compile(r"no-?_?reply|do-?not-?reply|mailer-daemon|postmaster|bounce|ticket|bulten|newsletter|kampanya|marketing", re.I)
_BASVURU_KONUSU = re.compile(r"başvuru|basvuru|staj|application|talep|ticket|received|aldık|aldi", re.I)


def _gonderen_sirket_mi(opp: dict[str, Any], ad: str, adres: str) -> bool:
    """Gönderen adresi şirketin alan adında mı, ya da başvuru sistemi üzerinden şirket adıyla mı yazmış?"""
    alan = adres.rsplit("@", 1)[-1]
    ad = " ".join(ad.lower().split())
    sirket = " ".join(re.sub(r"\(.*?\)", "", opp["company_name"]).lower().split())
    hedef = _eslesme_anahtari(opp["selected_email"]) if "@" in (opp.get("selected_email") or "") else ""
    if hedef and (adres == hedef or alan == hedef or alan.endswith("." + hedef) or ad == hedef):
        return True
    return len(sirket) >= 4 and ad == sirket


def check_imap_replies(opportunities: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Gelen kutusunda, başvuru tarihinden sonra şirketten gelen yanıtları bulur. Otomatik onay yanıt sayılmaz, not düşülür."""
    cfg = load_settings(mask_secrets=False)
    user = (cfg.get("smtp_user") or "").strip()
    password = (cfg.get("smtp_password") or "").strip()
    if not user or not password:
        return {"ok": False, "matched": 0, "message": "Yanıt takibi için Ayarlar'dan e-posta ve uygulama şifreni girmelisin."}

    kayitlar = list_applications() if opportunities is None else opportunities
    takip = [o for o in kayitlar if o.get("status") in ("gonderildi", "takip_gerekli", "takip_gonderildi") and o.get("sent_at")]
    if not takip:
        return {"ok": True, "matched": 0, "message": "Takip edilecek gönderilmiş başvuru yok."}

    yanit = onay = 0
    try:
        ilk = max(datetime.fromisoformat(min(o["sent_at"] for o in takip)), datetime.now() - timedelta(days=90))
        host = (cfg.get("imap_host") or "imap.gmail.com").strip()
        with imaplib.IMAP4_SSL(host, int(cfg.get("imap_port") or 993), timeout=25) as mail:
            mail.login(user, password)
            mail.select("INBOX", readonly=True)
            tarih = imaplib.Time2Internaldate(ilk.timestamp())[1:12].strip()
            nolar = mail.search(None, "SINCE", tarih)[1][0].split()
            parcalar = []
            for i in range(0, len(nolar), 200):
                parcalar += mail.fetch(
                    b",".join(nolar[i : i + 200]),
                    "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE AUTO-SUBMITTED PRECEDENCE LIST-UNSUBSCRIBE)])",
                )[1]
        for parca in parcalar:
            if not isinstance(parca, tuple):
                continue
            bas = email.message_from_bytes(parca[1], policy=email.policy.default)
            ad, adres = (getaddresses([str(bas["From"] or "")]) or [("", "")])[0]
            adres = adres.lower()
            if "@" not in adres or adres == user.lower():
                continue
            try:
                zaman = _yerel_zaman(str(bas["Date"]))
            except (TypeError, ValueError):
                continue
            konu = " ".join(str(bas["Subject"] or "").split())
            otomatik = (
                bool(_ROBOT_GONDEREN.search(adres))
                or str(bas["Auto-Submitted"] or "no").lower() != "no"
                or str(bas["Precedence"] or "").lower() in ("bulk", "list", "junk")
                or bool(bas["List-Unsubscribe"])
            )
            if otomatik and not _BASVURU_KONUSU.search(konu):
                continue  # bülten, kampanya
            for opp in takip:
                if opp["status"] == "yanit_geldi" or zaman < opp["sent_at"] or not _gonderen_sirket_mi(opp, ad, adres):
                    continue
                ozet = f"{konu} ({zaman[:10]})"[:220]
                if otomatik:
                    ozet = f"Otomatik onay: {ozet}"
                if ozet == opp.get("reply_snippet"):
                    continue  # daha önce işlendi; kullanıcının elle düzelttiği durumu ezme
                alanlar = {"reply_snippet": ozet}
                if not otomatik:
                    alanlar["status"] = "yanit_geldi"
                update_opportunity(opp["id"], alanlar)
                opp.update(alanlar)
                yanit += not otomatik
                onay += otomatik
        mesaj = f"{yanit} yeni yanıt" if yanit else "Yeni yanıt yok"
        if onay:
            mesaj += f", {onay} otomatik onay"
        return {"ok": True, "matched": yanit, "auto": onay, "message": f"Gelen kutusu tarandı: {mesaj}."}
    except Exception as exc:
        return {"ok": False, "matched": yanit, "message": f"Gelen kutusu okunamadı: {exc}"}
