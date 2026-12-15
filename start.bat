@echo off
chcp 65001 >nul
title Topshiriq Tizimi — Sinf va Lokal Server

echo ============================================================
echo   TALABALAR TOPSHIRIQLARINI AVTOMATIK TEKSHIRISH TIZIMI
echo ============================================================
echo.

cd /d "%~dp0"

if not exist "frontend\dist\index.html" (
    echo [1/2] Frontend yig'ilmoqda (birinchi marta)...
    cd frontend
    if not exist "node_modules" call npm install
    call npm run build
    cd ..
)

if not exist "backend\.venv\Scripts\python.exe" (
    echo [1/2] Python muhiti yaratilmoqda...
    cd backend
    python -m venv .venv
    .\.venv\Scripts\pip install -r requirements.txt
    cd ..
)

echo.
echo [2/2] Server ishga tushirilmoqda...
echo.
echo  O'zingizning kompyuteringizda:  http://localhost:8000
for /f "tokens=2 delims=:" %%a in ('ipconfig ^| findstr /i "IPv4"') do (
    for /f "tokens=1" %%b in ("%%a") do (
        echo  Sinfdagi telefon/noutbuklar:    http://%%b:8000
    )
)
echo.
echo  To'xtatish uchun Ctrl+C bosing.
echo ============================================================
echo.

cd backend
.\.venv\Scripts\uvicorn app.main:app --host 0.0.0.0 --port 8000
pause
