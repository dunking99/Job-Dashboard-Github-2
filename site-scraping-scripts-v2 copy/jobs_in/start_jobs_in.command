#!/bin/bash
# Double-click on macOS. Uses your project Python if it exists, otherwise python3.
cd "$(dirname "$0")"
PY="../../venv-mac/bin/python"
if [ ! -x "$PY" ]; then PY="python3"; fi
PORT="${FEATURE_PORT:-7640}"
if lsof -ti tcp:$PORT >/dev/null 2>&1; then
  echo "Jobs In is already running: opening it."
  open "http://127.0.0.1:$PORT"
  exit 0
fi
(sleep 2; open "http://127.0.0.1:$PORT") &
"$PY" server.py
echo
read -p "Jobs In stopped. Press Enter to close."
