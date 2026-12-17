@echo off
rem Opens an ordinary Chrome for cvlibrary.py to connect to. Leave this window open while the script runs.
rem Its own profile folder keeps your normal Chrome untouched. Pass the site's browser check here yourself if it shows.
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9222 --user-data-dir="%~dp0chrome_profile_cdp" "https://www.cv-library.co.uk/jobs"
