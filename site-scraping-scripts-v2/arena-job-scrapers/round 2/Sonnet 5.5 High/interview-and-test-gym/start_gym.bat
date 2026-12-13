@echo off
rem Double-click to start the Interview and Test Gym on Windows.
cd /d "%~dp0"
set "PY=python"
if exist "..\..\venv-win\Scripts\python.exe" set "PY=..\..\venv-win\Scripts\python.exe"
if "%PY%"=="python" (
  where python >nul 2>nul
  if errorlevel 1 set "PY=py -3"
)
echo Starting the Interview and Test Gym (using %PY%)...
%PY% server.py --open
echo.
echo The gym has stopped. Press any key to close this window.
pause >nul
