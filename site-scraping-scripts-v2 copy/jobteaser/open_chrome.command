#!/bin/bash
# Close other Chrome windows first. This starts a separate visible Chrome profile.
set -e
PROFILE="$HOME/jobteaser-chrome-profile"
URL="https://www.jobteaser.com/en/job-offers?locale=en&locale=fr&study_levels=1&study_levels=3&work_experience_code=young_graduate"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
[ -x "$CHROME" ] || CHROME="$HOME/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
if [ ! -x "$CHROME" ]; then echo 'Google Chrome not found. Install Chrome first.'; read -r -p 'Press Return to close...'; exit 1; fi
"$CHROME" --remote-debugging-port=9250 --user-data-dir="$PROFILE" --no-first-run --no-default-browser-check "$URL"
