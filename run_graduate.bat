@echo off
cd /d "%~dp0site-scraping-scripts"
if not exist jobs_browse.sqlite python build_browse_db.py
python -m streamlit run graduate.py --server.port 8503
pause
