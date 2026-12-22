@echo off
chcp 65001 >nul
cd /d "%~dp0"

echo ============================================
echo   Setup Asisten Suara Windows (Bahasa Indonesia)
echo ============================================
echo.

if not exist ".venv" (
    echo [1/4] Membuat virtual environment (.venv)...
    python -m venv .venv
    if errorlevel 1 (
        echo Gagal membuat virtual environment. Pastikan Python 3.10+ sudah terpasang.
        pause
        exit /b 1
    )
) else (
    echo [1/4] Virtual environment (.venv) sudah ada.
)

echo [2/4] Memperbarui pip...
".venv\Scripts\python.exe" -m pip install --upgrade pip

echo [3/4] Memasang dependensi...
".venv\Scripts\pip.exe" install -r requirements.txt
if errorlevel 1 (
    echo Terjadi kesalahan saat memasang dependensi.
    pause
    exit /b 1
)

if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo [4/4] File .env dibuat dari .env.example (isi GEMINI_API_KEY untuk fitur AI bebas).
) else (
    echo [4/4] File .env sudah ada.
)

echo.
echo Setup selesai! Jalankan "start.bat" untuk memulai asisten suara.
pause
