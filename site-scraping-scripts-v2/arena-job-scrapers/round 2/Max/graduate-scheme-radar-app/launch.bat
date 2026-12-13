@echo off
rem Double-click launcher for Windows. Starts Graduate Scheme Radar.
cd /d "%~dp0"

set PY=
where python >nul 2>nul && set PY=python
if not defined PY where py >nul 2>nul && set PY=py
if not defined PY (
  echo No Python found on PATH. Install Python 3.10+ and try again.
  pause
  exit /b 1
)

echo Using: %PY%
%PY% server.py %*
echo.
echo Press any key to close.
pause >nul
