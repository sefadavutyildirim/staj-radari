"""Arkadaşlara gönderim için kişisel verisiz, tertemiz zip paketi üretir."""
from __future__ import annotations

import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

EXCLUDED_DIRS = {
    "data",
    "output",
    ".venv",
    "venv",
    ".git",
    "__pycache__",
    ".pytest_cache",
}
EXCLUDED_FILES = {
    ".env",
    "credentials.json",
    "token.json",
    "staj-radari-paylasim.zip",
    "Thumbs.db",
    ".DS_Store",
}


def create_clean_share_zip(output_path: Path | None = None) -> Path:
    """Hiçbir kişisel veri, .env, CV veya veritabanı eklemeden paylaşım zipi oluşturur."""
    dest = output_path or (BASE_DIR / "output" / "staj-radari-paylasim.zip")
    dest.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(BASE_DIR.rglob("*")):
            if path.is_dir():
                continue
            rel = path.relative_to(BASE_DIR)
            if any(part in EXCLUDED_DIRS for part in rel.parts):
                continue
            if path.name in EXCLUDED_FILES:
                continue
            if path.name.startswith(".env.") and path.name != ".env.example":
                continue
            if path.suffix.lower() in (".pyc", ".pyo", ".zip", ".db"):
                continue
            zf.write(path, arcname=str(Path("staj-radari") / rel))

    return dest


if __name__ == "__main__":
    out = create_clean_share_zip()
    print(f"Temiz paylaşım paketi hazır: {out}")
