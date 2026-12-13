@echo off
rem Double-click on Windows. Uses "py" or "python".
cd /d "%~dp0"
set PORT=%FEATURE_PORT%
if "%PORT%"=="" set PORT=8640
start "" cmd /c "timeout /t 2 >nul & start http://127.0.0.1:%PORT%"
where py >nul 2>nul
if %errorlevel%==0 (py server.py) else (python server.py)
echo.
pause
