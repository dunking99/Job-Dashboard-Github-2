@echo off
cd /d "%~dp0..\finder"
start "" http://127.0.0.1:8505
python server.py
pause
