@echo off
cd /d "%~dp0"
start "Clinic program" cmd /k "venv\Scripts\python.exe app.py"
start "Telegram bot" cmd /k "venv\Scripts\python.exe bot.py"
timeout /t 3 >nul
start http://127.0.0.1:5000
