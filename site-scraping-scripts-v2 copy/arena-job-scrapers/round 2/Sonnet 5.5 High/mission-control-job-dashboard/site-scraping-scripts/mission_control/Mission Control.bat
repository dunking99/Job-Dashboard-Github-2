@echo off
rem Double-click me on Windows to start Mission Control.
cd /d "%~dp0"

where py >nul 2>nul
if %errorlevel%==0 (
  py -3 server.py
  goto done
)
where python >nul 2>nul
if %errorlevel%==0 (
  python server.py
  goto done
)
echo Could not find Python 3. Install it from python.org (tick "Add python.exe to PATH"), then try again.
pause
exit /b 1

:done
if errorlevel 1 (
  echo.
  echo Mission Control stopped with a problem. The message above says why.
  pause
)
