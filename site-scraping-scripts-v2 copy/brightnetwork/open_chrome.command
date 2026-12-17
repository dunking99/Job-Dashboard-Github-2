#!/bin/bash
# Mac version of open_chrome.bat: opens an ordinary Chrome for brightnetwork.py to connect to.
# Leave this Chrome open while the script runs. Its own profile folder keeps your normal Chrome untouched.
# Pass the site's browser check here yourself if it shows.
DIR="$(cd "$(dirname "$0")" && pwd)"
open -na "Google Chrome" --args --remote-debugging-port=9222 --user-data-dir="$DIR/chrome_profile_cdp" "https://www.brightnetwork.co.uk/search/?content_types=jobs"
