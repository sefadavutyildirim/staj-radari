"""Şirketten gelen mailin ne dediğini bilgisayarın içinde, sabit kurallarla anlar. Mail metni yapay zekaya gitmez."""
from __future__ import annotations

import html
import re
from email.message import EmailMessage

# kod: (ekranda görünen ad, kaydın alacağı durum)
SONUCLAR = {
    "red": ("Olumsuz", "red"),
    "mulakat": ("Görüşme daveti", "mulakat"),
    "teklif": ("Kabul", "teklif"),
    "olumlu": ("Olumlu dönüş", "yanit_geldi"),
    "istek": ("Senden bilgi istiyorlar", "yanit_geldi"),
    "yanit": ("Yanıt geldi", "yanit_geldi"),
    "otomatik": ("Otomatik yanıt", ""),
    "ulasmadi": ("Mail ulaşmadı", ""),
}

# Desenler sade() çıktısında aranır: küçük harf, Türkçe harfler i, g, u, s, o, c
_KOSUL = re.compile(
    r"\b(durumunda|halinde|takdirde|olursa|edilirse|gorulurse|bulunursa|\w+(ilirse|ulursa|nirse|nursa))\b"
    r"|\bif (your (application|profile|qualif\w+)|selected|shortlisted|we|there)\b|\bshould your\b|\bonly (shortlisted|selected)\b|\bin case\b"
)
# Olumlu görünen ama sana söylenmemiş ya da belirsiz bir geleceğe bırakılmış sözler
_GENEL = re.compile(
    r"uygun (bulunan|gorulen)|\badaylar(la|imiz|a|i|in)?\b|\bileride\b|ilerleyen (donem|zaman|surec|gun)|\bgelecek(te|teki)\b|acildiginda|olustugunda|\bfuture\b"
)
_ATLA = re.compile(r"\bgizli(dir|lik)\b|confidential|yasal uyari|\bkvkk\b|kisisel verilerin")

_KURALLAR = {
    "red": re.compile(
        r"olumsuz\w* (olarak )?(sonuclan|degerlendir|yanit|donus|karar)|(sonuc|yanit|donus|karar|degerlendirme)\w* (maalesef )?olumsuz"
        r"|olumlu (\w+ ){0,3}(verem|veril?em|donem|donus yapam|sonuclandiram|sonuclanma[dm]|degerlendirem|degerlendirilem|bulunma[dm]|karsilayam)"
        r"|devam ed[ei]?em[ei]|devam etmeme|ilerley?em|ilerletem|ilerlememe"
        r"|(kontenjan|pozisyon|stajyer|staj|alim)\w*( \w+){0,5} (bulunmamak|bulunmuyor|yoktur|yok\b|kalmadi|kalmamis|dolmus|dolu(dur)?\b|doldu\b|kapanmis|kapandi|kapatil|sona er(di|mis)|planlanmam|planlam[ai]|olmadig|olmayac)"
        r"|stajyer (ve \w+ )?(alam|almiyoruz|almamak|almayac|kabul etmiyor|kabul edem)"
        r"|(baska|diger|farkli) (bir )?aday\w*( \w+){0,4} (ilerle|devam|tercih|karar|anlas)"
        r"|(profil|nitelik|kriter|ozgecmis|basvuru|tecrube|deneyim)\w*( \S+){0,8} (eslesme(di|mek|mis|yen)|ortusme(di|mek|mis|yen)|uygun (degil|bulunma|gorulme)|karsilama(di|mak|mis))"
        r"|(staj|imkan|firsat)\w*( \S+){0,3} (sunam|saglayam)|yardimci olam|degerlendirmeye alam|degerlendirem[ei]|degerlendirilem|kabul edem|kabul edilme|kabul edilem|tercih edem|yer verem"
        r"|regret to inform|(not|unable to) (be )?(mov(e|ing) forward|proceed\w*|offer you|select\w*|consider\w* your)|decided (not to|to (move forward|proceed|go) with (other|another))"
        r"|not (currently )?(hiring|accepting|recruiting|taking)|no (open|available|current|suitable) (\w+ )?(position|internship|opening|vacanc)|(position|role|internship) (has been|is already|is) (filled|closed)|not (been )?(selected|successful)|unsuccessful"
    ),
    "teklif": re.compile(
        r"(staj|basvuru|talep|talebi|kabul)\w*( \S+){0,6} (kabul edil(di|mis)|kabul ettik|kabul ediyoruz|onaylandi|onaylanmis|onayladik)"
        r"|sizi( \S+){0,6} (stajyer|staja|staj icin)( \S+){0,3} (kabul|bekli|gormek)|stajyer(imiz)? olarak( \S+){0,4} (kabul|basla|gormek|aramiz|ekibimiz|gorev)"
        r"|(stajyer|kadro)\w*( \S+){0,2} secildiniz|stajinizi( \S+){0,4} yapabilirsin|(aramiza|ekibimize) hos ?geldin|staj(iniz)?a( \S+){0,4} (baslayabilir|baslamaniz|baslayacak)|staj kabul (yazi|belge|form)"
        r"|(pleased|happy|glad|delighted) to offer|offer you (a|an|the)|you have been accepted|welcome to the team|internship offer"
    ),
    "mulakat": re.compile(
        r"(mulakat|gorusme|tanisma|toplanti)\w*( \S+){0,8} (davet|planla|ayarla|gerceklestir(mek|elim|ebil)|yapmak|yapalim|yapabil|bekli|isteriz|istiyoruz|organize|olusturduk)"
        r"|(sizinle|sizi)( \S+){0,8} (gorusmek|tanismak|dinlemek|gorusmeye|mulakata)|(gorusmek|tanismak)( \S+){0,2} (ister|istiyor)"
        r"|(gorusme|mulakat) (tarih|saat|link|davet|gun)|(musait|uygun) (oldugunuz|olabilecegin|olur musunuz|misiniz|musunuz|zaman)|musaitlik|musaitseniz|ne zaman uygun|(telefonla|yuz yuze|online|teams|zoom)\w*( \S+){0,3} (konus|gorus)|konusabilir mi|konusalim|goruselim|gorusebilir mi|tanisalim|agirlamak"
        r"|(schedule|invite|set up|arrange|book)( \S+){0,8} (interview|call|meeting|chat)|interview invitation|your availability|available for an? (interview|call|chat|meeting)"
        r"|teams\.microsoft\.com/l/meetup|zoom\.us/j/|meet\.google\.com/"
    ),
    "olumlu": re.compile(r"\bolumlu\w*( \w+){0,2} (sonuclandi|sonuclanmis|degerlendirildi|degerlendirilmis|degerlendirdik|bulundu|bulunmus|bulduk)|bir sonraki asama"),
    "istek": re.compile(
        r"\?$|(iletir|gonderir|paylasir|doldurur|bildirir|yanitlar|cevaplar|iletebilir|gonderebilir|paylasabilir|belirtir|doldurabilir) ?mi"
        r"|(iletmeniz|gondermeniz|paylasmaniz|doldurmaniz|bildirmeniz|tamamlamaniz|belirtmeniz)|\b(iletin|gonderin|paylasin|doldurun)(iz)?\b"
        r"|(gonderirsen|iletirsen|paylasirsan|doldurursan|bildirirsen)|(belge|form|transkript|evrak|bilgi)\w*( \S+){0,3} rica ed|\bplease (send|fill|share|provide|complete|let us know|confirm)"
    ),
}

_ALINTI_BASI = re.compile(
    r"^\s*(-{2,}\s*(original message|orijinal (mesaj|ileti)|özgün ileti|iletilen (mesaj|ileti)|forwarded message).*|_{12,}\s*|(from|kimden|gönderen)\s*:.*|.*\b(yazdı|wrote)\s*:\s*)$",
    re.I,
)
_SELAM = re.compile(r"^\s*(merhaba|merhabalar|sayın|sevgili|selam|iyi günler|iyi çalışmalar|dear|hi|hello)\b[^,.!?\n]{0,60}[,.!]?\s*", re.I)


def sade(metin: str) -> str:
    return " ".join(metin.replace("İ", "i").replace("I", "i").lower().translate(str.maketrans("ığüşöçâîû", "igusocaiu")).split())


def _html_yazi(kaynak: str) -> str:
    """HTML mailin okunan yazısı, eski yazışma olmadan. Tek geçişte çalışır: iç içe ya da kapanmamış binlerce etiket programı kilitlemez."""
    parcalar, bas = [], 0
    while (i := kaynak.find("<!--", bas)) >= 0:
        parcalar.append(kaynak[bas:i])
        son = kaynak.find("-->", i + 4)
        bas = son + 3 if son >= 0 else len(kaynak)
    out, atla, derinlik = [], "", 0
    for i, parca in enumerate(re.split(r"(<[^<>]*>)", "".join(parcalar) + kaynak[bas:])):
        if i % 2 == 0:
            if not atla:
                out.append(parca)
            continue
        m = re.match(r"<(/?)(\w+)", parca)
        if not m:
            continue
        kapanis, ad = bool(m[1]), m[2].lower()
        if atla:
            derinlik += (-1 if kapanis else 1) if ad == atla else 0
            if not derinlik or ad == "body":
                atla = ""
        elif not kapanis and (ad in ("style", "script", "head", "blockquote") or (ad == "div" and "gmail_quote" in parca)):
            atla, derinlik = ad, 1
        elif ad == "br":
            out.append("\n")
        elif ad in ("p", "div", "li", "tr", "h1", "h2", "h3"):
            out.append("\n\n")
        elif ad in ("td", "th"):
            out.append(" ")
    return html.unescape("".join(out))


def mail_metni(msg: EmailMessage) -> str:
    """Mailin okunan metni; yalnız HTML ise yazıya çevrilir."""
    for tur in ("plain", "html"):
        parca = msg.get_body((tur,))
        if parca is None:
            continue
        try:
            metin = parca.get_content()
        except (LookupError, UnicodeError):  # bilinmeyen harf kodlaması
            metin = (parca.get_payload(decode=True) or b"").decode("utf-8", "ignore")
        if tur == "html":
            metin = _html_yazi(metin)
        if metin.strip():
            return metin[:100_000].replace("\r\n", "\n")
    return ""


def yeni_kisim(metin: str) -> str:
    """Altta duran eski yazışmayı atar; yoksa kendi başvuru mailin şirketin sözü sanılır."""
    satirlar = re.sub(r"[^\S\n]+", " ", metin).split("\n")
    for i, s in enumerate(satirlar):
        if _ALINTI_BASI.match(s):
            # "Ad <adres>, 21 Ara 2026 tarihinde şunu yazdı:" iki satıra bölünmüş olabilir
            bas = i - 1 if i and re.search(r"(yazdı|wrote)\s*:", s, re.I) and re.search(r"<\S+@|^\s*(on|\d{1,2})\s", satirlar[i - 1], re.I) else i
            ust = [x for x in satirlar[:bas] if not x.lstrip().startswith(">")]
            if any(x.strip() for x in ust):
                return "\n".join(ust).strip()
            satirlar = satirlar[i + 1 :]  # yanıt alıntının altına yazılmış
            break
    return "\n".join(x for x in satirlar if not x.lstrip().startswith(">")).strip()


def _cumleler(metin: str) -> list[str]:
    out = []
    for paragraf in re.split(r"\n\s*\n", metin):
        for c in re.split(r"(?<=[.!?])\s+", " ".join(paragraf.split())):
            # Noktasız çok uzun metin parça parça bakılır; bütün halinde desen araması dakikalar sürebilir
            out += [c[i : i + 600] for i in range(0, max(len(c) - 100, 1), 500)]
    return [c for c in out if len(c) > 2]


def yorumla(metin: str, kendi_mailim: str = "", otomatik: bool = False) -> tuple[str, str]:
    """(sonuç kodu, sonucu gösteren cümle). Çelişen ya da tanınmayan mailde karar vermez, "yanit" der."""
    kendi = sade(kendi_mailim)
    bulunan: dict[str, str] = {}
    cumleler = []
    for ham in _cumleler(metin[:20_000]):
        cumle = _SELAM.sub("", ham).strip()
        s = sade(cumle)
        if len(s) < 3 or _ATLA.search(s) or (len(s) > 20 and s in kendi):
            continue
        cumleler.append(cumle)
        if _KOSUL.search(s):
            continue
        for kod, desen in _KURALLAR.items():
            if kod not in bulunan and desen.search(s) and (kod == "red" or not _GENEL.search(s)):
                bulunan[kod] = cumle
    if otomatik:  # başvuru sistemleri "kabul edildi"yi "başvurun bize ulaştı" anlamında kullanır
        bulunan = {k: v for k, v in bulunan.items() if k in ("red", "mulakat")}
    if "red" in bulunan and ("teklif" in bulunan or "mulakat" in bulunan):
        return "yanit", bulunan["red"][:300]
    for kod in ("red", "teklif", "mulakat", "olumlu", "istek"):
        if kod in bulunan:
            return kod, bulunan[kod][:300]
    return ("otomatik" if otomatik else "yanit"), (cumleler[0][:300] if cumleler else "")
