@echo off
REM Close existing Chrome windows, then double-click this file.
set "PROFILE=%USERPROFILE%\jobteaser-chrome-profile"
set "URL=https://www.jobteaser.com/en/job-offers"
set "CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" set "CHROME=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
if not exist "%CHROME%" (echo Google Chrome not found. Install Chrome first.& pause & exit /b 1)
start "JobTeaser Chrome" "%CHROME%" --remote-debugging-port=9250 --user-data-dir="%PROFILE%" --no-first-run --no-default-browser-check "%URL%"
