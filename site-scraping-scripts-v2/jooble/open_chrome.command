#!/bin/bash
# Opens an ordinary Chrome for jooble_site.py to connect to (port 9223). Leave it open while the script runs.
# If Jooble shows a browser check, pass it here yourself.
DIR="$(cd "$(dirname "$0")" && pwd)"
open -na "Google Chrome" --args --remote-debugging-port=9223 --user-data-dir="$DIR/chrome_profile_cdp" "https://uk.jooble.org/SearchResult?rgns=London"
