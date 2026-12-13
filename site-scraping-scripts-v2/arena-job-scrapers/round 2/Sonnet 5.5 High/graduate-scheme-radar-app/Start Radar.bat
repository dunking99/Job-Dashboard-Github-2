@echo off
rem Double-click to start Graduate Scheme Radar on Windows.
cd /d "%~dp0"
set "PORT=%FEATURE_PORT%"
if "%PORT%"=="" set "PORT=8620"
where py >nul 2>nul
if %errorlevel%==0 (set "PY=py -3") else (set "PY=python")
echo Graduate Scheme Radar is starting at http://127.0.0.1:%PORT%
echo Leave this window open while you use it. Close it to stop.
start "" /b powershell -NoProfile -Command "Start-Sleep 2; Start-Process 'http://127.0.0.1:%PORT%'"
%PY% server.py
pause
