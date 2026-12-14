@echo off
setlocal enabledelayedexpansion
title Control Division — Hybrid CI Mail Bridge v1.0.0
cd /d "%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo [ERROR] Python 3.10+ is required and was not found on PATH.
    echo Download from https://www.python.org/downloads/
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [SETUP] Creating isolated virtual environment...
    python -m venv .venv
)

echo [SETUP] Installing dependencies (Pillow, pystray)...
".venv\Scripts\python.exe" -m pip install --quiet --upgrade pip
".venv\Scripts\python.exe" -m pip install --quiet -r requirements.txt

if not exist "assets\bridge_icon.ico" (
    echo [SETUP] Generating dual-surface application icons...
    ".venv\Scripts\python.exe" generate_icons.py
)

echo [LAUNCH] Starting Control Division Hybrid CI Mail Bridge...
".venv\Scripts\python.exe" imap_idle_bridge.py %*
endlocal
