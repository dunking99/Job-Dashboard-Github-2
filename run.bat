@echo off
cd /d "%~dp0site-scraping-scripts"
"%~dp0venv\Scripts\streamlit.exe" run dashboard.py
pause
