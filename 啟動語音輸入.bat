@echo off
chcp 65001 >nul
title Cantonese Voice Input
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] .venv not found. Please follow README.md to set up first.
    pause
    exit /b 1
)

echo Starting Cantonese voice input...
echo You can minimize this window. Right-click the tray icon to exit.
echo.
".venv\Scripts\python.exe" -u main.py
if errorlevel 1 (
    echo.
    echo Program exited with error. See message above.
    pause
)
