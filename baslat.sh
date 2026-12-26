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

if [ ! -x ".venv/bin/python" ]; then
  echo "[1/2] İlk kurulum yapılıyor..."
  python3 -m venv .venv
  .venv/bin/python -m pip install --upgrade pip >/dev/null
fi

# Paket listesi değiştiyse (yeni sürüm indirildiyse) paketler de yenilenir
if ! cmp -s requirements.txt .venv/kurulu-paketler.txt; then
  echo "[1/2] Paketler kuruluyor..."
  if .venv/bin/python -m pip install -r requirements.txt; then
    cp requirements.txt .venv/kurulu-paketler.txt
  else
    echo "[UYARI] Paketler kurulamadı ya da yenilenemedi. İnternet bağlantını kontrol et."
    .venv/bin/python -c "import flask, requests, bs4, pypdf, docx, fpdf, dns, dotenv" 2>/dev/null || exit 1
  fi
fi

echo "[2/2] Sunucu açılıyor (http://127.0.0.1:8765)..."
.venv/bin/python app.py
