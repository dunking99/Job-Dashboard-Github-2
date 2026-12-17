@echo off
cd /d "%~dp0..\finder"
start "" http://127.0.0.1:7505
python server.py
pause
