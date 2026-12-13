#!/bin/bash
# Mac/Linux launcher. Uses its own venv-mac (the Windows venv won't work here).
cd "$(dirname "$0")" || exit 1
if [ ! -d venv-mac ]; then
  python3 -m venv venv-mac
  venv-mac/bin/pip install streamlit pandas  # add other packages dashboard.py/scrapers need
fi
cd site-scraping-scripts || exit 1
../venv-mac/bin/streamlit run dashboard.py
