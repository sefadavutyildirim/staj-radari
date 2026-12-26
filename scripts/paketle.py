"""Arkadaşlara gönderim için kişisel verisiz, tertemiz zip paketi üretir."""
from __future__ import annotations

import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Yalnız programın kendi dosyaları girer. Klasöre bırakılmış CV, not ya da yedek şifre dosyası bu listede olmadığı için pakete giremez.
KOK_DOSYALAR = {
    ".env.example",
    ".gitattributes",
    ".gitignore",
    "AGENTS.md",
    "ARKADASA_GONDER_ZIP.bat",
    "BASLAT.bat",
    "LICENSE",
    "README.md",
    "app.py",
    "baslat.sh",
    "requirements.txt",
}
KLASORLER = {
    "docs": {".html", ".md", ".txt", ".webp", ".woff2"},
    "scripts": {".py"},
    "src": {".py"},
    "static": {".js", ".css"},
    "templates": {".html"},
    "tests": {".py"},
}


def _programin_dosyasi_mi(rel: Path) -> bool:
    if len(rel.parts) == 1:
        return rel.name in KOK_DOSYALAR
    return "__pycache__" not in rel.parts and rel.suffix in KLASORLER.get(rel.parts[0], set())


def create_clean_share_zip(output_path: Path | None = None) -> Path:
    """Hiçbir kişisel veri, .env, CV veya veritabanı eklemeden paylaşım zipi oluşturur."""
    dest = output_path or (BASE_DIR / "output" / "staj-radari-paylasim.zip")
    dest.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(p for ad in (*KOK_DOSYALAR, *KLASORLER) for p in ((BASE_DIR / ad).rglob("*") if ad in KLASORLER else [BASE_DIR / ad])):
            rel = path.relative_to(BASE_DIR)
            if not path.is_file() or not _programin_dosyasi_mi(rel):
                continue
            zf.write(path, arcname=str(Path("staj-radari") / rel))

    return dest


if __name__ == "__main__":
    out = create_clean_share_zip()
    print(f"Temiz paylaşım paketi hazır: {out}")
