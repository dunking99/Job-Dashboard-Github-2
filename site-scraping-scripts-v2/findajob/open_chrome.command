#!/bin/bash
# Opens an ordinary Chrome for the Find a Job (Work Hub) connector: its own profile, remote debugging on port 9230.
cd "$(dirname "$0")"
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --remote-debugging-port=9230 --user-data-dir="$(pwd)/chrome_profile_cdp" --no-first-run --no-default-browser-check "https://www.jobs.service.gov.uk/jobs" >/dev/null 2>&1 &
echo "Chrome started on port 9230. Leave it open while findajob.py runs."
