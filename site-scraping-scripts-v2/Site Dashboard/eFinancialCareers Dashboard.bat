@echo off
rem Double-click to open the eFinancialCareers dashboard (Windows). Starts it, then opens the page.
cd /d "%~dp0..\finders\efinancialcareers"
start "" cmd /c "timeout /t 15 >nul & start http://127.0.0.1:8511"
if exist "%~dp0..\..\venv\Scripts\python.exe" ( "%~dp0..\..\venv\Scripts\python.exe" server.py ) else ( python server.py )
pause
