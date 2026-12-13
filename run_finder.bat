@echo off
cd /d "%~dp0site-scraping-scripts\finder"
start "" http://127.0.0.1:8504
python server.py
pause
