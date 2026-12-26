"""İnternetten gelen adresleri (ilan, arama sonucu, yapıştırılan bağlantı) açan tek yer.

Bu adresleri başkaları yazar. Ev ya da okul ağındaki bir cihaza, bu bilgisayardaki bir programa
yönlenmesinler diye her adımda adresin gerçekten internette olduğu kontrol edilir.
"""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import requests

EN_COK_YONLENME = 5
EN_COK_BAYT = 2 * 1024 * 1024
COZUCU = "lxml"  # Python'un kendi çözücüsü bozuk yazılmış sayfada dakikalarca takılabiliyor


class GuvensizAdres(requests.RequestException):
    pass


def _ip(yazi: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    ip = ipaddress.ip_address(yazi.split("%")[0])
    return getattr(ip, "ipv4_mapped", None) or ip


def internette_mi(host: str, port: int) -> bool:
    try:
        bulunan = {b[4][0] for b in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
        return bool(bulunan) and all(_ip(a).is_global for a in bulunan)
    except (OSError, UnicodeError, ValueError):
        return False


def sayfa_al(url: str, headers: dict[str, str], timeout: float) -> requests.Response:
    """requests.get gibi; yerel adresi açmaz, yönlendirmeyi de aynı kontrolden geçirir, çok büyük sayfanın devamını almaz."""
    for _ in range(EN_COK_YONLENME + 1):
        try:
            p = urlsplit(url)
            host, port = p.hostname, p.port or (443 if p.scheme == "https" else 80)
        except ValueError as exc:
            raise GuvensizAdres(f"Adres bozuk: {exc}") from exc
        if p.scheme not in ("http", "https") or not host or not internette_mi(host, port):
            raise GuvensizAdres("Bu adres internette değil, açılmadı.")
        r = requests.get(url, headers=headers, timeout=timeout, allow_redirects=False, stream=True)
        if r.is_redirect:
            url = urljoin(url, r.headers["location"])
            r.close()
            continue
        govde = bytearray()
        for parca in r.iter_content(65536):
            govde += parca
            if len(govde) >= EN_COK_BAYT:
                break
        r.close()
        r._content, r._content_consumed = bytes(govde), True
        return r
    raise GuvensizAdres("Çok fazla yönlendirme.")
