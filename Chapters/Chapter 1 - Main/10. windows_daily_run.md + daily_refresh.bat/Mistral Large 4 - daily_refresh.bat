@echo off
rem =====================================================================
rem PIECE 1.10  -  CHAPTER 1: FINDING
rem REQUIREMENT: Run the daily refresh (refresh_all.py) from Windows Task Scheduler, logging date/time and exit code.
rem THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
rem Edit PROJECT_DIR below to your real project folder.
rem =====================================================================
set "PROJECT_DIR=C:\Users\Alex\jobfinder"

cd /d "%PROJECT_DIR%"
if not exist "logs" mkdir "logs"

rem activate the virtual environment if it exists
if exist "venv\Scripts\activate.bat" call "venv\Scripts\activate.bat"

rem run the refresh; append all output to the log
python refresh_all.py >> "logs\daily_task.log" 2>&1

rem append the date/time and the exit code so you can see it ran
echo %date% %time% exit code %errorlevel% >> "logs\daily_task.log"
