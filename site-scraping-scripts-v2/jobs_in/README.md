# Jobs In

One screen to see every job site, update any or all of them, pause and resume, and find out what is wrong.
It is about jobs coming **in** (not applying to them). Open it: http://127.0.0.1:7640 (`FEATURE_PORT` changes the port).

**Why "Jobs In":** it is short, plain, and says what the page is for: the jobs coming in. The other pages are about what you do with them.

## Run it
- Mac: double-click `start_jobs_in.command`. Windows: `start_jobs_in.bat`. Or `python server.py`. From Mission Control: **Jobs In** (tab, side bar or the card on Home).
- Python 3.9 or later, standard library only. No install, no build step, nothing from the internet.
- Tests: `python -m unittest discover -s tests -v` (fake finders on temporary ports; no real scraper, no job site).
- To look at the page without real finders: `python tests/demo_world.py` (fake finders and made-up data).

## What it does
- **See:** a row per site (open / stored jobs, last updated, last full run and the site's own count then, newest job added, state now, how the last update ended). Sites that need attention are on top with the reason and the next step.
- **Update:** one site with its own options (Update… on the row, or Details), the ticked sites, or everything that is due (default about every 3.5 days; set per site under Details > How often). Before anything starts you get a plan: what runs by itself, what needs you (you tick those yourself), what is left out and why. Several run at once (3 by default, 1 to 6 at the top); a failure never stops the others.
- **Pause:** Pause stops a running update at the finder (its own Stop). Resume starts the same options again. **Pause everything** holds the queue and pauses what is running; **Resume everything** carries on. **On hold** (under Details) makes bulk updates skip a site.
- **Check:** Check all sites / Check this site now. Only files on this computer and the local finders are read; no job site is contacted.
- **Remember:** every run (start, end, result, new, refreshed, error, and its log) is kept in `data/jobs_in.sqlite` (this program's own file; the job databases are only ever opened read-only; no row is ever deleted).

## How it is wired
- The finders' list and ports are imported from `../finders/all_sites/server.py` (`SITES`), never copied. The combined "All Jobs" entry is not a site. Sources in `../sources.py` with no finder (12) are shown as check-only.
- An update is `POST /api/scrape/start` on the finder; progress is `GET /api/scrape/status`; Pause is `POST /api/scrape/stop`. No scrape logic is copied.
- Database paths come from `sources.py`. If a finder is started with an environment override (`FINDER_DB`, `PROSPECTS_DB`...), this page does not know about it and would read the default file.
- Anything that starts or stops work must come from this page itself: right `Host`, matching `Origin`, `application/json`. Bound to 127.0.0.1.
- If a finder is down, a queued update asks all_sites' own `start_site` to start it and waits up to 30 s. Finders started that way stay up when this page is closed.

## Needs you (never started without your say)
Bright Network and Milkround (their own Chrome window, maybe a browser check), Civil Service Jobs (visible Chrome and a "Quick Check" page), UniHub (a script you paste into your own logged-in tab; the page can fetch and copy it). "Waiting for you" is shown when UniHub has not been contacted, or the last log lines say a check is showing (words searched for: quick check, complete the check, tick the, waiting for you, captcha, verify you...). Only one such site runs at a time.

## Pause and resume: what is true per scraper (checked in the code)
Every scraper saves each job as it reads it, so pausing loses nothing. Resume = starting again; whether it *skips* work:
- **Yes:** Prospects, TARGETjobs, NHS Jobs, NHS Scotland, Jobs Go Public, Public bodies, Prosple, Give a Grad a Go, GradFind, W4MP, UniHub (stored jobs are skipped in "new jobs only" mode; UniHub needs the script pasted again).
- **Partly:** Bright Network, Milkround, Civil Service (the list is read again; job pages only for jobs still without a description/details), Policy organisations (every organisation is listed again; stored jobs' pages are skipped).
- **No:** eFinancialCareers does not skip stored jobs: it walks the list again from page 1.
- **Not in "everything again" mode:** resume switches it to "new jobs only" and says so.

## Not decided by this page / known limits
- "Open" counts come from the finder when it is running, otherwise from the file (closing date empty or today or later), so the two can differ a little.
- "Updated" is when the database file was last written. Due-ness uses the last *completed* update (one run from here, or the date in `last_full_run.json`).
- After a restart of this page, queued updates are kept but held, and nothing starts until you press Resume everything. A run that was going is found again at its finder (same run, not started twice); if the finder restarted meanwhile it is shown as "Cut off", never as "Updating".
- Bright Network and UniHub finders do not record the site's own count, so "how much is missing" cannot be shown for them.
- A site blocked on its last update is left out of bulk updates; run it by itself when you choose.

## Changes outside this folder
Mission Control: `APPS["jobs-in"]`, a tab, a side-bar entry and a card. All-sites page: one "Jobs In" link in the top bar. No finder was changed.
