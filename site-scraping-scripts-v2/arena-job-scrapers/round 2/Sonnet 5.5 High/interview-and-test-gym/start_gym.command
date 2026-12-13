#!/bin/bash
# Double-click to start the Interview and Test Gym on a Mac.
# First time only: in Terminal run   chmod +x start_gym.command   (macOS may also ask you to allow it in System Settings > Privacy & Security).
cd "$(dirname "$0")" || exit 1
if [ -x "../../venv-mac/bin/python" ]; then
  PY="../../venv-mac/bin/python"
else
  PY="python3"
fi
echo "Starting the Interview and Test Gym (using $PY)..."
"$PY" server.py --open
echo
echo "The gym has stopped. Press Enter to close this window."
read -r _
