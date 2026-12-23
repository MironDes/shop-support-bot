@echo off
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Create .venv and install requirements.txt first.
    exit /b 1
)
".venv\Scripts\python.exe" manager_bot.py
