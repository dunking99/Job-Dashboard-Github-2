#!/bin/bash
# Double-click to open the Bright Network dashboard. Starts what it needs; if it is already running it just opens the page.
SCRIPTS="$(cd "$(dirname "$0")/.." && pwd)"
PORT=7505
if lsof -ti tcp:$PORT >/dev/null 2>&1; then
  echo "Bright Network dashboard is already running: opening it."
  open "http://127.0.0.1:$PORT"
  exit 0
fi
cd "$SCRIPTS/finders/bright" || exit 1
(sleep 2 && open "http://127.0.0.1:$PORT") &
if [ -x "$SCRIPTS/../venv-mac/bin/python" ]; then PY="$SCRIPTS/../venv-mac/bin/python"; else PY=python3; fi
echo "Bright Network dashboard: http://127.0.0.1:$PORT   (close this window, or press Ctrl+C, to stop it)"
"$PY" server.py
read -p "Stopped. Press Enter to close..."
