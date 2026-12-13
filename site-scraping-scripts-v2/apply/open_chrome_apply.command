#!/bin/bash
# Opens the separate "apply" Chrome (its own profile, port 9224) that apply.py fills forms in.
DIR="$(cd "$(dirname "$0")" && pwd)"
open -na "Google Chrome" --args --remote-debugging-port=9224 --user-data-dir="$DIR/chrome_profile_apply" "about:blank"
