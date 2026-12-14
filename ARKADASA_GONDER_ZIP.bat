@echo off
title Staj Radari - Temiz Zip Paketle
cd /d "%~dp0"

echo Kisisel veriler (CV, profil, sifreler) haric tutularak temiz zip hazirlaniyor...
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" scripts\paketle.py
) else (
    python scripts\paketle.py
)
echo.
echo Hazir! output\staj-radari-paylasim.zip dosyasini arkadaslarina guvenle gonderebilirsin.
pause
