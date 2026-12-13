#!/bin/bash
# Double-click on macOS. Uses your project Python if it exists, otherwise python3.
cd "$(dirname "$0")"
PY="../../venv-mac/bin/python"
if [ ! -x "$PY" ]; then PY="python3"; fi
(sleep 2; open "http://127.0.0.1:${FEATURE_PORT:-8640}") &
"$PY" server.py
echo
read -p "The AI Job Reader stopped. Press Enter to close."
