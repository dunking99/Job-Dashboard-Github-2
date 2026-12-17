#!/bin/bash
# Double-click me on a Mac to start Mission Control.
cd "$(dirname "$0")" || exit 1

PY="../../venv-mac/bin/python"
if [ ! -x "$PY" ]; then
  PY="$(command -v python3)"
fi
if [ -z "$PY" ]; then
  echo "Could not find Python 3. Install it from python.org, then try again."
  read -r -p "Press Return to close."
  exit 1
fi

echo "Starting Mission Control with: $PY"
"$PY" server.py
STATUS=$?
if [ $STATUS -ne 0 ]; then
  echo
  echo "Mission Control stopped with a problem (code $STATUS). The message above says why."
  read -r -p "Press Return to close."
fi
