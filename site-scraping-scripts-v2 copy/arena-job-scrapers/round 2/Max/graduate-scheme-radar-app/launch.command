#!/bin/bash
# Double-click launcher for macOS. Starts Graduate Scheme Radar and opens it.
cd "$(dirname "$0")" || exit 1

if [ -x "../../venv-mac/bin/python" ]; then
  PY="../../venv-mac/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PY="python3"
else
  PY="python"
fi

echo "Using: $PY"
"$PY" server.py "$@"
CODE=$?

echo
if [ $CODE -ne 0 ]; then
  echo "Exited with code $CODE."
fi
echo "Press Enter to close."
read -r
