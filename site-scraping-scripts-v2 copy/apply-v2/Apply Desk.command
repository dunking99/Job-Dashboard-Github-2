#!/bin/bash
# Starts the Apply Desk (http://127.0.0.1:7513) and opens it in your browser. Close this window to stop it.
DIR="$(cd "$(dirname "$0")" && pwd)"
PY="$DIR/../../venv-mac/bin/python"
[ -x "$PY" ] || PY=python3
cd "$DIR"
if lsof -ti tcp:7513 -sTCP:LISTEN >/dev/null 2>&1; then
  echo "Apply Desk is already running."
  open "http://127.0.0.1:7513"
  exit 0
fi
(sleep 2; open "http://127.0.0.1:7513") &
"$PY" -u desk.py
