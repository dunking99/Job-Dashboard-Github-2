#!/bin/bash
# Double-click to start Graduate Scheme Radar on a Mac.
# First time only: if macOS says it cannot open it, right-click the file, choose Open,
# or run   chmod +x "Start Radar.command"   once in Terminal.
cd "$(dirname "$0")" || exit 1
if [ -x "../../venv-mac/bin/python" ]; then
  PY="../../venv-mac/bin/python"
else
  PY="python3"
fi
PORT="${FEATURE_PORT:-7620}"
echo "Graduate Scheme Radar is starting at http://127.0.0.1:$PORT"
echo "Leave this window open while you use it. Close it to stop."
( sleep 2; open "http://127.0.0.1:$PORT" ) &
exec "$PY" server.py
