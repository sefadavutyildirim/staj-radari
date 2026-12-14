@echo off
title Staj Radari
cd /d "%~dp0"

echo ==================================================
echo   Staj Radari Baslatiliyor...
echo ==================================================

set "PYCMD=python"
python --version >nul 2>&1
if errorlevel 1 (
    py -3 --version >nul 2>&1
    if errorlevel 1 (
        echo [HATA] Python bulunamadi!
        echo Lutfen https://www.python.org/downloads/ adresinden Python 3.10+ kurun
        echo ve kurulumda "Add Python to PATH" kutusunu isaretleyin.
        pause
        exit /b 1
    )
    set "PYCMD=py -3"
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/2] Ilk kurulum yapiliyor, lutfen bekleyin...
    %PYCMD% -m venv .venv
    if errorlevel 1 (
        echo [HATA] Sanal ortam olusturulamadi.
        pause
        exit /b 1
    )
    ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>&1
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 (
        echo [HATA] Paketler kurulamadi. Internet baglantinizi kontrol edip tekrar deneyin.
        pause
        exit /b 1
    )
)

echo [2/2] Sunucu baslatiliyor (http://127.0.0.1:8765)...
".venv\Scripts\python.exe" app.py
if errorlevel 1 (
    echo.
    echo [HATA] Uygulama beklenmedik sekilde kapandi.
)
pause
