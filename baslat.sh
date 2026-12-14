#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"

echo "=================================================="
echo "  Staj Radarı Başlatılıyor..."
echo "=================================================="

if ! command -v python3 >/dev/null 2>&1; then
  echo "[HATA] python3 bulunamadı. Lütfen Python 3.10+ kurun."
  exit 1
fi

if [ ! -d ".venv" ]; then
  echo "[1/2] İlk kurulum yapılıyor..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip >/dev/null
  .venv/bin/python -m pip install -r requirements.txt
fi

echo "[2/2] Sunucu açılıyor (http://127.0.0.1:8765)..."
.venv/bin/python app.py
