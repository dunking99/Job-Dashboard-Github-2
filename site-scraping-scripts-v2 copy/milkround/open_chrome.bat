@echo off
rem Opens an ordinary Chrome for milkround.py to connect to. Leave this window open while the script runs.
rem (Chrome started by a script gets its later page requests reset by the site; an ordinary one does not.)
rem Its own profile folder keeps your normal Chrome untouched. Pass the site's browser check here yourself if it shows.
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9223 --user-data-dir="%~dp0chrome_profile_cdp" "https://www.milkround.com/jobs/permanent"
