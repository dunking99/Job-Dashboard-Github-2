@echo off
cd /d "%~dp0site-scraping-scripts"
if not exist jobs_browse.sqlite python build_browse_db.py
python -m streamlit run browse.py --server.port 7502
pause
