@echo off
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
    echo Create .venv and install requirements.txt first.
    exit /b 1
)
start "Client bot" cmd /k call run_bot.bat
start "Manager bot" cmd /k call run_manager_bot.bat
