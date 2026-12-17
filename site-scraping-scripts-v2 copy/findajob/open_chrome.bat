@echo off
rem Opens an ordinary Chrome for the Find a Job (Work Hub) connector: own profile, remote debugging on port 9230.
cd /d "%~dp0"
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" --remote-debugging-port=9230 --user-data-dir="%~dp0chrome_profile_cdp" --no-first-run --no-default-browser-check https://www.jobs.service.gov.uk/jobs
