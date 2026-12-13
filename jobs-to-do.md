# Jobs To Do

Things agreed but not built yet. Add new ones at the top.

## Dropdown wordings: finish Workable

**Status:** skipped 13 Dec 2026 (Alex). Workable refused further requests (HTTP 429) after 20 of 898 companies.

**Left to do:** run `apply/wordings/collect.py --portal Workable` again, but first make it go much slower (about one request every 20 seconds) and pause 10 minutes when refused. At least 5 hours, and it may still be blocked. It skips companies already read. Then check `apply/dropdowns.py` against any new wordings.

## Bright Network: finish steps 2, 3, 4 of the four-point definition

**Status:** decided 6 Nov 2026: fetch descriptions for ALL 4,003 jobs (not only relevant ones), overseas roles included. 4,003 stored = 99.5% of the site's count, accepted by Alex as step 1. The title-filter idea is parked; build it later if wanted (loose filter on title OR employer, separate step, show kept count and a sample of drops first).

**Done 6 Nov:** details lines now print company; `open_chrome.command` added (Mac version of `open_chrome.bat`); 20-job test run OK (30 jobs have descriptions now); title-comparison bug fixed (a page title with a line break instead of a space was rejected as "different job"); a SIGTERM stop (what the dashboard Stop button sends) ends the run cleanly and the database stays intact (tested from the terminal, not clicked in the dashboard).

**Left to do (only when Alex wants the descriptions):**
1. Open Chrome with `open_chrome.command`, pass the browser check, then press the dashboard's "Fetch descriptions" button with no job limit, or run `../../venv-mac/bin/python brightnetwork.py --details-only` in `site-scraping-scripts/brightnetwork`. Resumable.
2. After it: check how many descriptions/dates were filled and how many failed.

Everything else is in place (script, dashboard page and buttons, Stop, `sources.py` status, spec 2.13 updated 6 Nov).

**Notes:**
- 2,451 jobs say "Rolling deadline"; `closing_date` shows `_unknown_` for them (the wording stays in the raw record). Open question: show the words instead?
- Still open (not part of the four steps): UK-only filter (not wanted now), the terminal filter question flow.
