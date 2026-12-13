#!/bin/bash
# Mac launcher for the browse page (jobs + shortlist). Windows: run_browse.bat
cd "$(dirname "$0")/site-scraping-scripts" || exit 1
PY=../venv-mac/bin/python
[ -f jobs_browse.sqlite ] || "$PY" build_browse_db.py
"$PY" -m streamlit run browse.py --server.port 7502
