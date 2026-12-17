@echo off
rem Double-click to open the Policy organisations dashboard (Windows). Starts it, then opens the page.
cd /d "%~dp0..\finders"
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:7530"
if exist "%~dp0..\..\venv\Scripts\python.exe" ( "%~dp0..\..\venv\Scripts\python.exe" server.py policy_orgs ) else ( python server.py policy_orgs )
pause
