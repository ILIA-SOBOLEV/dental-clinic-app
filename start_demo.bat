@echo off
cd /d "%~dp0"
set DENTAL_DB=demo.db
if not exist demo.db venv\Scripts\python.exe seed_demo.py
start "Clinic DEMO" cmd /k "set DENTAL_DB=demo.db && venv\Scripts\python.exe app.py"
timeout /t 3 >nul
start http://127.0.0.1:5000
