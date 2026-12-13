@echo off
cd /d "%~dp0finders\all_sites"
start "" http://127.0.0.1:8507
python server.py
pause
