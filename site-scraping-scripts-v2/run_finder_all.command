#!/bin/bash
# Mac launcher for the all-sites finder (Windows equivalent: run_finder_all.bat).
# Starts the Bright Network and UniHub finders itself if they are not already running.
cd "$(dirname "$0")/finders/all_sites" || exit 1
# Open the browser a moment after the server starts
(sleep 2 && open http://127.0.0.1:8507) &
if [ -x ../../../venv-mac/bin/python ]; then
  ../../../venv-mac/bin/python server.py
else
  python3 server.py
fi
read -p "Press Enter to close..."
