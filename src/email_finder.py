"""Ücretsiz şirket web sitesi ve İK / Kariyer / Info e-posta bulucu + MX doğrulayıcı."""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import parse_qs, unquote, urljoin, urlparse

import dns.resolver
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

BLOCKED_DOMAINS = (
    "linkedin.com",
    "kariyer.net",
    "indeed.com",
    "glassdoor.com",
    "youthall.com",
    "toptalent.co",
    "secretcv.com",
    "yenibiris.com",
    "eleman.net",
    "isinolsun.com",
    "facebook.com",
    "instagram.com",
    "twitter.com",
    "x.com",
    "youtube.com",
    "tiktok.com",
    "wikipedia.org",
    "eksisozluk.com",
    "sikayetvar.com",
    "crunchbase.com",
    "bloomberg.com",
    "dunya.com",
    "hurriyet.com.tr",
)

IGNORED_EMAIL_PARTS = (
    "example.com",
    "domain.com",
    "wixpress.com",
    "sentry.io",
    "gravatar.com",
    "schema.org",
    "w3.org",
    "googleapis.com",
    "cloudflare.com",
    "noreply@",
    "no-reply@",
    "donotreply@",
    "mailer-daemon@",
    "webmaster@",
    "privacy@",
    "kvkk@",
    "abuse@",
)

# Uzunluk sınırları ve baştaki koşul: kötü niyetli sayfadaki uzun bir harf dizisi aramayı dakikalarca oyalamasın
EMAIL_REGEX = re.compile(r"(?<![a-zA-Z0-9._%+\-])[a-zA-Z0-9._%+\-]{1,64}@[a-zA-Z0-9.\-]{1,255}\.[a-zA-Z]{2,10}\b")


def check_mx_record(domain: str) -> bool:
    """Alan adının e-posta kabul ettiğini (MX kaydı) ücretsiz DNS sorgusuyla doğrular."""
    if not domain:
        return False
    clean_domain = domain.lower().replace("www.", "").strip()
    try:
        answers = dns.resolver.resolve(clean_domain, "MX", lifetime=4.0)
        return len(answers) > 0
    except Exception:
        return False


def _alan_adi(adres_ya_da_site: str) -> str:
    yer = urlparse(adres_ya_da_site).netloc if "//" in adres_ya_da_site else adres_ya_da_site.rpartition("@")[2]
    return yer.lower().split(":")[0].strip(".").removeprefix("www.")


def _kardes_alan(alan: str) -> str:
    """firma.com ile firma.com.tr çoğu zaman aynı şirkettir; öteki uzantılar (firma.xyz) sayılmaz."""
    m = re.fullmatch(r"(?:.+\.)?([^.]+)\.(?:com|net|org)(?:\.tr)?", alan)
    return m.group(1) if m else alan


def sirketin_adresi_mi(email_addr: str, site: str) -> bool:
    """Adres şirketin kendi alan adında mı? Sayfaya başkasının bıraktığı adres (yorum, reklam) böyle ayırt edilir."""
    dom, alan = _alan_adi(email_addr), _alan_adi(site)
    return bool(dom and alan) and (dom == alan or dom.endswith("." + alan) or alan.endswith("." + dom) or _kardes_alan(dom) == _kardes_alan(alan))


def _email_priority(email_addr: str, site_domain: str) -> tuple[int, str]:
    local = email_addr.lower().partition("@")[0]
    # Şirketin kendi adresi, sayfadaki yabancı adresten her zaman önce gelir
    same_domain_bonus = 100 if sirketin_adresi_mi(email_addr, site_domain) else 0

    if any(k in local for k in ("staj", "intern", "campus", "talent", "genc", "genç")):
        return 100 + same_domain_bonus, "Staj / Yetenek"
    if any(k in local for k in ("ik", "hr", "insankaynaklari", "kariyer", "career", "jobs", "basvuru", "cv", "recruit", "people")):
        return 90 + same_domain_bonus, "İK / Kariyer"
    if any(k in local for k in ("info", "bilgi", "iletisim", "contact", "merhaba", "hello", "office", "ofis")):
        return 70 + same_domain_bonus, "Genel İletişim (Info)"
    return 50 + same_domain_bonus, "Diğer Şirket Adresi"


def _is_valid_email(email_addr: str) -> bool:
    low = email_addr.lower().strip()
    if len(low) > 80 or ".." in low:
        return False
    if any(bad in low for bad in IGNORED_EMAIL_PARTS):
        return False
    if low.endswith((".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".js", ".css", ".pdf")):
        return False
    return True


def _slugify_company(company_name: str) -> list[str]:
    tr_map = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
    cleaned = company_name.translate(tr_map).lower()
    cleaned = re.sub(r"\b(a\.?ş\.?|ltd\.?|şti\.?|san\.?|tic\.?|teknoloji|bilişim|yazılım|danışmanlık|türkiye|turkey|group|holding|careers|tech)\b", " ", cleaned)
    words = [w for w in re.findall(r"[a-z0-9]+", cleaned) if len(w) >= 2]
    candidates: list[str] = []
    if words:
        joined = "".join(words)
        candidates.append(joined)
        if len(words) >= 2:
            candidates.append("-".join(words))
            candidates.append(words[0])
    return list(dict.fromkeys(candidates))[:3]


def find_company_website(company_name: str, city: str = "İstanbul") -> str:
    """Şirket adından resmi web sitesini ücretsiz arama + doğrudan alan adı doğrulamasıyla bulur."""
    if not company_name.strip():
        return ""
    queries = [
        f'"{company_name}" resmi web sitesi OR iletişim',
        f"{company_name} {city} iletişim",
    ]
    for q in queries:
        try:
            resp = requests.post(
                "https://html.duckduckgo.com/html/",
                data={"q": q, "kl": "tr-tr"},
                headers=HEADERS,
                timeout=8,
            )
            if resp.status_code != 200:
                continue
            soup = BeautifulSoup(resp.text, "html.parser")
            for a in soup.select("a.result__a"):
                href = a.get("href") or ""
                if "uddg=" in href:
                    qs = parse_qs(urlparse(href).query)
                    if "uddg" in qs:
                        href = unquote(qs["uddg"][0])
                parsed = urlparse(href)
                domain = parsed.netloc.lower().replace("www.", "")
                if not domain or "." not in domain:
                    continue
                if any(b in domain for b in BLOCKED_DOMAINS):
                    continue
                if parsed.scheme in ("http", "https"):
                    return f"{parsed.scheme}://{parsed.netloc}"
        except Exception:
            continue

    # Yedek: Arama motoru engellediyse doğrudan .com.tr / .com / .tech / .io DNS+HTTP doğrulaması
    for slug in _slugify_company(company_name):
        for tld in (".com.tr", ".com", ".io", ".tech"):
            dom = f"{slug}{tld}"
            if not check_mx_record(dom):
                continue
            for prefix in ("https://www.", "https://"):
                try:
                    test_url = f"{prefix}{dom}"
                    r = sayfa_al(test_url, HEADERS, 5)
                    if r.status_code < 400:
                        p = urlparse(r.url)
                        return f"{p.scheme}://{p.netloc}"
                except Exception:
                    continue
    return ""


def _extract_emails_from_html(html_text: str) -> set[str]:
    found: set[str] = set()
    # Metindeki olası [at] / (at) gizlemelerini de hafifçe temizle
    normalized = re.sub(r"\s{0,5}[\[\(]\s{0,5}at\s{0,5}[\]\)]\s{0,5}", "@", html_text, flags=re.I)
    for m in EMAIL_REGEX.findall(normalized):
        clean = m.strip(".,;:()<>[]\"'").lower()
        if _is_valid_email(clean):
            found.add(clean)
    return found


def discover_company_emails(
    company_name: str,
    known_website: str = "",
    city: str = "İstanbul",
) -> dict[str, Any]:
    """Şirketin sitesini bulur, iletişim/kariyer sayfalarından İK ve info e-postalarını çıkarır."""
    website = (known_website or "").strip()
    if website:
        p = urlparse(website)
        dom = p.netloc.lower().replace("www.", "")
        if any(b in dom for b in BLOCKED_DOMAINS):
            website = ""
        elif p.scheme in ("http", "https"):
            website = f"{p.scheme}://{p.netloc}"

    if not website:
        website = find_company_website(company_name, city=city)

    if not website:
        return {
            "website": "",
            "mx_valid": False,
            "emails": [],
            "selected_email": "",
            "note": "Şirketin resmi web sitesi otomatik bulunamadı. Web adresini manuel ekleyip tekrar deneyebilirsin.",
        }

    parsed_site = urlparse(website)
    site_domain = parsed_site.netloc.lower().replace("www.", "")
    mx_valid = check_mx_record(site_domain)

    candidate_urls: list[str] = [website]
    visited: set[str] = set()
    discovered: dict[str, dict[str, Any]] = {}

    # 1. Ana sayfayı çek ve iletişim / kariyer linklerini topla
    try:
        resp = sayfa_al(website, HEADERS, 8)
        if resp.status_code == 200:
            visited.add(website)
            soup = BeautifulSoup(resp.text, COZUCU)
            for a in soup.select("a[href]"):
                href = (a.get("href") or "").strip()
                if href.lower().startswith("mailto:"):
                    addr = href[7:].split("?")[0].strip().lower()
                    if EMAIL_REGEX.fullmatch(addr) and _is_valid_email(addr) and addr not in discovered:
                        prio, label = _email_priority(addr, site_domain)
                        discovered[addr] = {
                            "email": addr,
                            "priority": prio,
                            "label": label,
                            "source_url": website,
                            "mx_valid": check_mx_record(addr.split("@")[1]) if addr.split("@")[1] != site_domain else mx_valid,
                            "is_guess": False,
                        }
                    continue
                link_text = a.get_text(" ", strip=True).lower()
                low_href = href.lower()
                if any(k in low_href or k in link_text for k in ("iletisim", "iletişim", "contact", "kariyer", "career", "insan-kaynak", "ik", "hr", "staj", "hakkimizda", "about")):
                    full = urljoin(website, href).split("#")[0]
                    if urlparse(full).netloc.lower().replace("www.", "") == site_domain and full not in candidate_urls:
                        candidate_urls.append(full)

            for addr in _extract_emails_from_html(resp.text):
                if addr not in discovered:
                    prio, label = _email_priority(addr, site_domain)
                    discovered[addr] = {
                        "email": addr,
                        "priority": prio,
                        "label": label,
                        "source_url": website,
                        "mx_valid": check_mx_record(addr.split("@")[1]) if addr.split("@")[1] != site_domain else mx_valid,
                        "is_guess": False,
                    }
    except Exception:
        pass

    # 2. Standart İK / iletişim yollarını da ekle (toplam en fazla 7 sayfa tara)
    for path in ("/kariyer", "/careers", "/iletisim", "/contact", "/ik", "/insan-kaynaklari"):
        full = urljoin(website, path)
        if full not in candidate_urls:
            candidate_urls.append(full)

    for url in candidate_urls[:7]:
        if url in visited:
            continue
        visited.add(url)
        try:
            resp = sayfa_al(url, HEADERS, 6)
            if resp.status_code != 200:
                continue
            for addr in _extract_emails_from_html(resp.text):
                if addr not in discovered:
                    prio, label = _email_priority(addr, site_domain)
                    discovered[addr] = {
                        "email": addr,
                        "priority": prio,
                        "label": label,
                        "source_url": url,
                        "mx_valid": check_mx_record(addr.split("@")[1]) if addr.split("@")[1] != site_domain else mx_valid,
                        "is_guess": False,
                    }
        except Exception:
            continue

    emails_list = sorted(discovered.values(), key=lambda x: (-x["priority"], x["email"]))

    note = ""
    if emails_list:
        note = f"Web sitesinden {len(emails_list)} e-posta adresi bulundu."
    elif mx_valid:
        # Sitede açık e-posta yoksa ama MX geçerliyse açıkça tahmini öneriler sun
        for prefix, prio, label in (
            ("ik", 85, "Tahmini İK (sitede görünmedi)"),
            ("kariyer", 80, "Tahmini Kariyer (sitede görünmedi)"),
            ("info", 65, "Tahmini Bilgi/Info (sitede görünmedi)"),
        ):
            emails_list.append(
                {
                    "email": f"{prefix}@{site_domain}",
                    "priority": prio,
                    "label": label,
                    "source_url": website,
                    "mx_valid": True,
                    "is_guess": True,
                }
            )
        note = "Sitede açık e-posta yazmıyor ama alan adı e-posta kabul ediyor (MX doğrulandı). Yaygın İK/info adresleri tahmini olarak önerildi."
    else:
        note = "Web sitesi bulundu ancak açık e-posta ve MX kaydı tespit edilemedi."

    selected = emails_list[0]["email"] if emails_list else ""
    return {
        "website": website,
        "mx_valid": mx_valid,
        "emails": emails_list[:10],
        "selected_email": selected,
        "note": note,
    }
