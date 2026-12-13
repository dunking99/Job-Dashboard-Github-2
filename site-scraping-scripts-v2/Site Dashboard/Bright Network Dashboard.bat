@echo off
rem Double-click to open the Bright Network dashboard (Windows). Starts it, then opens the page.
cd /d "%~dp0..\finders\bright"
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8505"
if exist "%~dp0..\..\venv\Scripts\python.exe" ( "%~dp0..\..\venv\Scripts\python.exe" server.py ) else ( python server.py )
pause
