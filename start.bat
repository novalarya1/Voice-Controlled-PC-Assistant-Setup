@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\pythonw.exe" (
    echo Virtual environment belum ditemukan. Menjalankan setup.bat...
    call setup.bat
)

if "%1"=="--console" (
    ".venv\Scripts\python.exe" main.py
) else (
    start "" ".venv\Scripts\pythonw.exe" main.py
)
