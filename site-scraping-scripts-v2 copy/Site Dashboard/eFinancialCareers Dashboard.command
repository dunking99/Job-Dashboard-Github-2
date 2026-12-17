#!/bin/bash
# Double-click to open the eFinancialCareers dashboard. Starts what it needs; if it is already running it just opens the page.
# Loading 70,000 jobs takes about 10 seconds, so the page opens after 15.
SCRIPTS="$(cd "$(dirname "$0")/.." && pwd)"
PORT=7511
if lsof -ti tcp:$PORT >/dev/null 2>&1; then
  echo "eFinancialCareers dashboard is already running: opening it."
  open "http://127.0.0.1:$PORT"
  exit 0
fi
cd "$SCRIPTS/finders/efinancialcareers" || exit 1
(sleep 15 && open "http://127.0.0.1:$PORT") &
if [ -x "$SCRIPTS/../venv-mac/bin/python" ]; then PY="$SCRIPTS/../venv-mac/bin/python"; else PY=python3; fi
echo "eFinancialCareers dashboard: http://127.0.0.1:$PORT   (close this window, or press Ctrl+C, to stop it)"
"$PY" server.py
read -p "Stopped. Press Enter to close..."
