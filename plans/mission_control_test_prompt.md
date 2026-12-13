# Task: test, then install, Mission Control

You have no earlier knowledge of this project. Read all of this before doing anything.

## Background
- This is a personal UK job finder on my Mac (graduate and junior roles; finance, politics, public policy). I am not a professional developer: explain in short, plain English.
- Scrapers save adverts to separate SQLite databases (about 253,000 adverts, 2.7 GB). Separate tools sit on top: a relevance scorer, an open/closed tracker, a shortlist, an Apply Desk (applications) and one small page per job site, gathered in tabs by "All Sites" (`finder_all`, port 8507).
- I wanted one home page over all of it ("Mission Control"): today's matches and deadlines, search across all jobs, a job page, applications, source health, and add-ons. Another AI (on arena.ai, with no access to my Mac) wrote it from my brief. **Nobody has run it yet.** It is not installed.
- It is NOT meant to collect new jobs, send applications or sort jobs into custom categories. Don't add those.

## Paths
| What | Path |
|---|---|
| Project (`PROJECT`) | `/Users/alextaylor/Job-Dashboard-Claude-Main` |
| `SCRIPTS` | `PROJECT/site-scraping-scripts` |
| Python | `PROJECT/venv-mac/bin/python` |
| Downloaded app (`APP`) | `/Users/alextaylor/Downloads/arena-job-scrapers/round 2/Sonnet 5.5 High/mission-control-job-dashboard/site-scraping-scripts/mission_control` |
| The brief it must meet | `SCRIPTS/mission_control/ARENA_BRIEF.md` (that folder holds only the brief so far) |

## Rules (every step)
1. Treat the downloaded code as untrusted until you have read it.
2. Never open `.env` files, `SCRIPTS/apply/me/`, `applicant*.json` or `apply/apply.sqlite`. Never print keys or passwords.
3. Never run a scraper, submit an application, or commit or push to git.
4. Don't rewrite the app. Make only the smallest fixes needed, and list each one.
5. **Disk is nearly full (2.3 GB free on 30 Nov).** Check with `df -h` before each step. Stop and tell me if it falls below 1.5 GB. Never copy the large job databases. Delete your test index files when finished.
6. Other local servers are running (ports 8505-8513, 8520-8523, 20128 and others). Don't stop them. Don't click save, rate or update in any of them: they write to my real data.
7. Say what you tested, what you didn't, and what you only assumed. If something fails 3 times, stop and report.

## Things that will trip you up
- `PROJECT/CLAUDE.md` has my rules, but its status sections are old (10 Nov) and describe a Windows setup. This is a Mac.
- The brief explains how the databases join. `scores.site` uses the source KEY (`adzuna`); the lifecycle and shortlist tables use the LABEL (`Adzuna`); desk keys are `key:job_id`, split at the FIRST colon. Wrong joins look like missing data, so check them on real examples.
- Not bugs: the newest sources (NHS, Find a Job, public bodies, policy, international) have no scores or open/closed status yet; the shortlist and application tracker are empty; scores date from 24 Nov. Don't re-score to "fix" these.
- The app has buttons that start `relevance/score.py` and `lifecycle.py update`. These rewrite databases. Don't press them on real data.
- The app has a `--root PATH` option: it then uses `PATH/site-scraping-scripts` instead of its own parent folder. Also `--selftest`, `--speedtest --jobs N` (default 253,000: use 20,000 at most), `--port`, `--no-browser`, `--reindex`.

## Step 1: read
Read the brief; the app's README and ALL its code; and in `PROJECT/plans/handoffs/HANDOFF_arena-features-briefs_2026-11-30.md` the sections "How the round 1 review was done" and "Review checklist taken from the briefs".
Report anything that writes, deletes, runs commands or uses the network beyond what the brief allows. Confirm from the code that job databases are opened read-only, and find every file the app can write. If anything is unsafe, stop.

## Step 2: test on fake data
Copy `APP` into a new temporary folder outside `PROJECT`. There, run `server.py --selftest`, build a small fake project with `make_fake_data.py` (see its options), start the app with `--root` pointing at it, and check every screen and button. Check that a broken add-on doesn't break the home page.

## Step 3: test on real jobs, safely
Make a temporary folder `T/site-scraping-scripts` and run the app copy with `--root T`.
- Job databases: link to the originals (don't copy), only after step 1 confirms they are opened read-only. Record a checksum of each original before and after.
- Anything the app or its buttons can change (shortlist, `apply/desk.sqlite`, scores, lifecycle, ratings in `PROJECT/user_data`): use COPIES (ratings go in `T/user_data`; check the code for the expected layout). No link may lead to the original.
- Copy `sources.py` and any other code the app reads from `SCRIPTS`.
Check: time and size of the first index build (limit 600 MB), search speed, a few jobs from different sources against the raw database, scores and open/closed status shown correctly, closed jobs handled, links to other tools, which sources are missing, and that saving works on the copies.

## Step 4: report and STOP
Short table: what works, what fails, what you fixed, disk used, free space. Give a verdict: "install" or "don't install". Wait for my yes.

## Step 5: only after my yes
Back up `SCRIPTS/shortlist.sqlite` and `SCRIPTS/apply/desk.sqlite`. Copy the app into `SCRIPTS/mission_control` without overwriting `ARENA_BRIEF.md`. Don't copy the Next.js files that sit above the app in the download. Make sure the `.command` launcher is executable and its index and database files are ignored by git. Start it at `http://127.0.0.1:8600`, repeat the main checks, confirm the link to All Sites works, and tell me which file to double-click and how to undo the install.
