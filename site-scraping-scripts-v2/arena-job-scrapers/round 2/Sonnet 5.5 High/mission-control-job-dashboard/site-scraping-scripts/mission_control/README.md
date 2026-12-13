# Mission Control

One home for your UK job hunt. Open it and you immediately see **what to apply to today, what is about
to close, where your applications stand, and whether your data is healthy.**

It reads your existing job databases (never changes them), builds its own search index, and links to
your existing tools. Plain Python, nothing to install, nothing leaves your computer.

## Start it

* **Mac:** double-click `Mission Control.command`. (First time only, if macOS refuses: right-click it → Open.)
  It uses `../../venv-mac/bin/python` if that exists, otherwise `python3`.
* **Windows:** double-click `Mission Control.bat`.
* **Terminal:** `python server.py`

Your browser opens at <http://127.0.0.1:8600>. Closing the terminal window stops it.
Port busy? Set `MC_PORT=8601` first. Starting it twice is harmless: the second one just opens the page.

**The very first start** reads all your databases once (a minute or two for 250,000 jobs; a progress bar
shows it). You can already use the page while it works. After that it only re-reads a source when that
source's database file changes.

## What each page does

| Page | What it is for |
|---|---|
| **Today** | A morning briefing; today's picks (Strong, open, UK or unclear, not a duplicate, not already applied/dismissed/rated "no"); what is new since your last visit; deadlines in the next 14 days on a strip; application counts; a data-health strip; plug-in cards; your saved searches. |
| **Triage** | One job at a time, best first, with keyboard shortcuts (S save, A save + mark "to do", X not interested, J skip, O open advert, U undo). Fastest way to get through the pile. |
| **Search** | One search over every source: keywords (title, company, place; optionally the start of the description), filters for source, score, UK, level, sector, open/closed, closing date, saved, application status, rating; sorting; pages; saved searches. Search tips: `graduate "policy lab" -senior analyst OR researcher`. |
| **Job page** | Everything about one job, the full description (read live from the source), the score reasons in plain English, why it is open or closed, duplicates, your rating, Save, application status, notes, links to the advert, apply page, the application desk and plug-ins, and **"Why am I (not) seeing this job?"** |
| **Applications** | A board of everything saved or tracked, with the **next action** for each and what needs attention first. |
| **Employers** | Jobs grouped by employer. |
| **Insights** | Charts: new jobs per day, deadlines by week, employers/levels/sectors, your funnel. |
| **Data health** | Per source: job count, how fresh, how complete each field is, how much is scored, and warnings (e.g. "scores are older than this source"). |
| **Tools** | Open (and auto-start) your other tools; run **Re-score** and **Recompute open/closed** with a live log, one at a time; plug-ins; keyboard shortcuts. |

Press **Ctrl/⌘ K** anywhere for the command palette (jump to a page, run an action, or find a job by name).

## What it will and will not touch

* Your job databases, `scores.sqlite`, `lifecycle.sqlite` and the ratings files are opened **read-only**.
* It writes only inside `mission_control/` (the index, `mc.sqlite`, `backups/`, `logs/`), plus:
  * `shortlist.sqlite` – when you Save / Unsave / edit a note;
  * `apply/desk.sqlite` – the `track` and `events` tables, when you change an application status or notes.
* It never reads `apply/me/`, `apply/applicant*.json`, `apply/apply.sqlite` or any `.env`. It never submits an application.
* Everything it creates stays under 600 MB (the index for 253,000 jobs measured about 190 MB).

## How to undo things

* **Daily backups.** Before the first change of each day, Mission Control copies `shortlist.sqlite` and
  `apply/desk.sqlite` into `mission_control/backups/` (`shortlist-2026-06-15.sqlite`, …; the last 7 of each are kept).
  To roll back: quit Mission Control, then copy the backup file over the real one.
* **Saved a job by mistake?** Press ★ again to remove it. **Dismissed one?** Open it and press Restore (or press U in triage).
* **Wrong application status?** Just change it back on the job page or the Applications board. The first time
  you set *applied*, the date is recorded and never overwritten.
* **Index acting odd?** Delete `index.sqlite*` in this folder (or press *Re-read all sources* on the Data health page). It is rebuilt. Nothing of yours is in it.
* `mc.sqlite` holds only your saved searches, dismissed jobs and "last visit" time.

## Adding more job databases

Edit `EXTRA_SOURCES` at the top of `config.py`. A database that does not exist is shown as "not found" and skipped.

## Plug-ins (for the features being built separately)

A plug-in is a folder `site-scraping-scripts/<name>/` with a `feature.json`:

```json
{"key": "radar", "label": "Graduate Scheme Radar", "port": 8620, "start": "server.py", "order": 30,
 "job_action": {"label": "Check scheme dates", "path": "/job"},
 "company_action": {"label": "Employer dossier", "path": "/company"}}
```

Its server must listen on `127.0.0.1`, port from the `FEATURE_PORT` environment variable (else `port`), and answer
`GET /api/health` → `{"ok": true, "key": "radar"}` and `GET /api/summary` → `{"cards": [{"title","value","detail","path"}]}`.
Mission Control lists it in the sidebar, starts it when you click it, shows its cards on Today, and adds
`/job?site=<source key>&job_id=<id>` and `/company?name=<employer>` links on job pages.
A plug-in that is missing, broken, crashing or slow is only ever shown as "failed" or "not answering";
it cannot slow or break anything else (health is checked in the background with short time-outs).

## Checking that it works

```
python make_fake_data.py /tmp/fake            # a fake project with awkward data
python server.py --root /tmp/fake             # try Mission Control on it
python server.py --selftest                   # automatic checks (no network, takes ~10 seconds)
python server.py --speedtest --jobs 253000    # builds 253,000 fake jobs and times everything
```

## Assumptions I made (tell me if any are wrong)

* "Closed" = closing date before today, **or** the tracker says `closed`, **or** the source has a non-empty `job_order` and the job is not in it.
  Tracker `stale`, `missing` and `unknown` do **not** hide a job.
* `unknown` values (`_unknown_`, empty, NULL) are shown as "not stated"; jobs without a score show "not scored", never 0.
* Descriptions are searchable only for their first ~300 characters (to stay far inside the disk limit); the job page always shows the full text.
* "New since your last visit" uses each job's `first_seen`; for older databases without it, the moment Mission Control first saw the job.
  On the very first run, "last visit" is set to 3 days ago so there is something to look at.
* Ratings/shortlist/tracker are matched exactly as described: scores and applications by source **key**; tracker, shortlist and ratings by source **label**.
* When Mission Control exits, it stops the plug-ins and tools it started itself. A running Re-score / Recompute carries on by itself.
