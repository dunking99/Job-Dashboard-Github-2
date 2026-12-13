#!/bin/bash
# Mac launcher for the finder page (Windows equivalent: run_finder.bat).
cd "$(dirname "$0")/site-scraping-scripts/finder" || exit 1
# Open the browser a moment after the server starts
(sleep 2 && open http://127.0.0.1:8504) &
if [ -x ../../venv-mac/bin/python ]; then
  ../../venv-mac/bin/python server.py
else
  python3 server.py
fi
read -p "Press Enter to close..."
