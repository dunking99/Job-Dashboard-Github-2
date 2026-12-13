# Build me "Graduate Scheme Radar" for my job dashboard

## The mission

I have a personal UK job finder that runs on my own computer. About 30 sources each save adverts to their own SQLite database, about **253,000 adverts, about 2.7 GB in total**. I am looking for graduate and junior roles, mainly in finance and in politics and public policy. I am not a professional developer.

UK graduate schemes open and close on yearly cycles, and the good ones are easy to miss. Build a local web app in `SCRIPTS/radar/` that watches the employers I care about, tells me early, and shows my year at a glance.

**This is your project.** I fix only what must connect to my existing system. Everything else, including design, layout, features, structure and wording, is yours, and I ask you below to go further than this brief.

You cannot see my computer, my files or any web page of mine. What you need to connect is written below. If something is missing, make the app cope safely and tell me what you assumed. Do not invent database columns.

## Technical limits

- Python **standard library only** (no pip, no build step). Python 3.10 to 3.15, macOS (main) and Windows.
- A local web server bound to `127.0.0.1`. HTML, CSS and JavaScript served by you. No CDN, web fonts or any outside request at runtime.
- Port **7620** (`FEATURE_PORT` overrides). No AI.
- **My disk has only about 10 GB free.** Everything you create must stay **under 200 MB**.
- Text from adverts and files comes from outside. Escape it, and only make `http`/`https` links clickable.
- Actions that change data use POST and reject requests from other websites (check `Host` and `Origin`).

## The truth about dates (read first)

- My data has **little history**. Of about 243,000 adverts with a posted date, only about 24,000 are dated before August 2026, and the `first_seen` tracking began on 23 November 2026. So **my data cannot show yearly patterns yet.**
- Any prediction must be labelled an **estimate** and show its evidence (which dates, how many cycles). One cycle is not a pattern.
- **Never invent a date.** If you have web search, you may supply dates, each with its source address, cycle year and the mark "unverified". If you do not, leave seed dates blank.

## What it must do

1. **Watchlist** of employers and their schemes: name, other spellings, sector, scheme name, cycle year, opening and closing dates, stage (not open, open, closing soon, closed, applied), source link, how sure we are (confirmed by me, from an advert, estimate), notes. Add by hand, from a job, or by CSV import; export to CSV.
2. **Seed list** of well-known UK graduate schemes in finance and in politics and public policy (Civil Service, Parliament, regulators, think tanks, banks, accountancy and consulting firms and so on), which I can accept or remove.
3. **Matching:** search all job databases for adverts from watched employers that look like graduate schemes (title words such as graduate, scheme, programme, trainee; or score level `Graduate`). Company names vary between sources ("Deloitte", "Deloitte LLP"), so handle other spellings **without** catching unrelated firms that share a word. Show proposed matches to confirm or reject, and remember the answer. Each check should report only what is new, remembering seen `(site, job_id)` pairs because `first_seen` is often empty.
4. **Calendar:** a year timeline and a "next 60 days" view; export an `.ics` calendar file with reminders (stable event IDs, so importing again does not duplicate).
5. **Alerts:** new match, opens soon, closes in N days, expected to open (estimate). A command `python radar.py check` that I can schedule daily; an optional macOS notification through `osascript` (off by default; pass text safely).
6. Stay fast: a check over all databases should take seconds after the first run.

## The job databases (read-only)

Assume your folder's parent is `site-scraping-scripts/` (call it `SCRIPTS`). Accept `--root PATH` to point at another project folder (`SCRIPTS = PATH/site-scraping-scripts`), for testing.

**Which databases exist.** `SCRIPTS/sources.py` has `SOURCES = {key: {"label", "icon", "dir", "script", "db", "csv", "status"}}` and `db_path(key)` returns the database path. `dir` is absolute. Load it from that folder (it only imports `os`). Add these unless their path is already listed; keep the list easy for me to edit:

| key | label | path under SCRIPTS |
|---|---|---|
| indeed | Indeed | indeed/indeed.sqlite |
| linkedin | LinkedIn | linkedin/linkedin.sqlite |
| gradcracker | Gradcracker | gradcracker/gradcracker.sqlite |
| jooble_site | Jooble (website) | jooble/jooble_site.sqlite |
| findajob | Find a Job | findajob/findajob.sqlite |
| policy_orgs | Policy organisations | policy_orgs/policy_orgs.sqlite |
| intl_orgs | International bodies | intl_orgs/intl_orgs.sqlite |
| eurobrussels | EuroBrussels | eurobrussels/eurobrussels.sqlite |
| public_extra | Public bodies (extra) | public_extra/public_extra.sqlite |

A missing database is normal: skip it and show it as "not found".

**Every database has this table.** Older ones lack the last two columns.

```sql
CREATE TABLE jobs (
  job_id TEXT NOT NULL, source TEXT NOT NULL, title TEXT, company TEXT, location TEXT,
  salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT,
  job_url TEXT, apply_url TEXT, raw_record TEXT NOT NULL,
  first_seen TEXT, last_seen TEXT,          -- may be absent; NULL means "stored before tracking"
  PRIMARY KEY (source, job_id));
```

- Unknown is `'_unknown_'`, `''` or NULL. Dates are `YYYY-MM-DD` when known.
- `job_id` may contain colons, e.g. `greenhouse:acme:4940752101`.
- Fields are often missing: some sources have no descriptions at all, some no closing date, some no posted date. Salary is free text, often "Competitive".
- Largest sources: Indeed 76,000 jobs (810 MB) and eFinancialCareers 70,000 (990 MB). Most are far smaller. `raw_record` and `description` make up most of the size.
- eFinancialCareers is mostly non-UK. Location is free text and can list many places.
- Some databases also have `job_order (job_id TEXT PRIMARY KEY, pos INTEGER NOT NULL)`: the site's list at its last full run. **If it exists and is not empty, a job not in it is closed.**
- A job is also closed if its closing date is before today.

**Never write to these databases.** Open them with a read-only URI (`file:...?mode=ro`). A scraper may be writing at the same time, so cope with locks.


## My tool databases (all read-only)

Note the trap: **some use the source `key` (`adzuna`) and some use the `label` (`Adzuna`).**

### Scores: `SCRIPTS/relevance/scores.sqlite` (read-only, 64 MB, about 228,000 rows)

```sql
CREATE TABLE scores(site TEXT, job_id TEXT, title TEXT, company TEXT, location TEXT, job_url TEXT,
  score INTEGER, band TEXT, confidence TEXT, reasons TEXT, uk TEXT, sector TEXT, level TEXT, field TEXT,
  years INTEGER, dup INTEGER, dup_count INTEGER, PRIMARY KEY(site, job_id)) WITHOUT ROWID;  -- site = KEY
CREATE TABLE reason_text(id INTEGER PRIMARY KEY, text TEXT);
CREATE TABLE sites(site TEXT PRIMARY KEY, label TEXT);
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);   -- 'scored_at' = 'YYYY-MM-DD HH:MM'
```

- `score` 0 to 100. `band`: `Strong` (70+), `Possible` (50 to 69), `Weak` (30 to 49), `No`. About 3,800 are Strong.
- `reasons` looks like `35:1,30:234,5:3`: comma-separated `points:reason_text.id` pairs (points can be negative). Show them in plain English, e.g. "+35 'graduat*' in title (Graduate)".
- `uk`: `UK`, `Not UK`, `Unclear`. `level` examples: `Graduate`, `Internship`, `Trainee`, `early (site tag)`, `mid`, `senior-ish`, `senior`, empty. `sector`, `field`, `confidence` are text.
- `dup = 1` means a repeat of another advert (hide by default). On the kept advert, `dup_count` is the number of other copies. Nothing records which adverts are copies of each other.
- **Scores are only as fresh as the last scoring run.** Newer jobs and some sources have none: show them as "not scored", never as 0.

### Shortlist: `SCRIPTS/shortlist.sqlite` (read-only)

```sql
CREATE TABLE IF NOT EXISTS shortlist(site TEXT NOT NULL, job_id TEXT NOT NULL, title TEXT, company TEXT,
  location TEXT, salary TEXT, closing_date TEXT, job_url TEXT, sector TEXT, saved_at TEXT, note TEXT DEFAULT '',
  PRIMARY KEY(site, job_id));   -- site = LABEL
```

### Applications: `SCRIPTS/apply/desk.sqlite` (read-only)

```sql
CREATE TABLE track(key TEXT PRIMARY KEY, status TEXT, applied_at TEXT, updated_at TEXT, notes TEXT);
CREATE TABLE events(at TEXT, key TEXT, what TEXT);
```

- `key` = `"<source KEY>:<job_id>"`; split at the **first** colon.
- `status`: empty (new), `to do`, `ready`, `applied`, `interview`, `offer`, `rejected`, `skip`. Times are `YYYY-MM-DDTHH:MM:SS`. No interview date is stored.

## Plugging into "Mission Control"

Mission Control is the home screen of my dashboard, built separately, at `http://127.0.0.1:7600`. Follow this exactly. Your app must also work on its own when Mission Control is absent.

Your folder is `SCRIPTS/<name>/` and contains `feature.json`:

```json
{"key": "radar", "label": "Graduate Scheme Radar", "port": 7620, "start": "server.py", "order": 30,
 "job_action": {"label": "Add to radar", "path": "/job"},
 "company_action": {"label": "Watch this employer", "path": "/company"}}
```

`job_action` and `company_action` are optional.

- Standard-library server bound to `127.0.0.1`, on the port in environment variable `FEATURE_PORT`, else `port`. It is started with `start` from your folder.
- `GET /api/health` returns `{"ok": true, "key": "<key>"}`.
- `GET /api/summary` returns `{"cards": [{"title": "...", "value": "...", "detail": "...", "path": "/..."}]}`. Make it fast (well under a second): it is shown on my home screen.
- Job action link: `<your address><path>?site=<source KEY>&job_id=<id>`. Company link: `<your address><path>?name=<company>`. Both arrive as ordinary page visits, so they must not change data or spend anything by themselves.

Useful summary cards: new matches, closing soon, opening soon.

## Now go further

The list above is the floor, not the ceiling. While building, you will notice things neither of us thought of. **Add them.** Ask what would make this something I actually use and what would most improve my chances. To start you off: an application-readiness checklist per scheme, clashes between deadlines, a "what did I miss and when does it return" view, learning each employer's pattern as history builds up. **Better ideas are welcome.** Make it look and feel like a product someone designed with care.

Extras must obey the safety rules, must not slow or break the must-haves, and belong in your own folder. **Finish the must-haves first.** At the end, list every extra and every significant choice you made, one line each with the reason, so I can keep or drop it.

## Safety rules (not negotiable)

- Write **only** inside `radar/`.
- Never change, move or delete any other file. Open other databases with a read-only URI (`file:...?mode=ro`) and cope with locks.
- Never read `apply/me/`, `apply/applicant*.json`, `apply/apply.sqlite` or any `.env` file.
- Never submit an application, log in anywhere, or send data off my computer.

## How to prove it works

You do not have my data, so deliver:

- `make_fake_data.py DEST`: builds a fake project (`DEST/site-scraping-scripts/...` with a `sources.py` and every database you read, using the exact tables above), including awkward cases: unknown values, missing columns `first_seen`/`last_seen`, colon job IDs, a missing database, markup in text.
- `python server.py --selftest` (and with `--root` for the fake project): temporary data, no network. It must check employer name matching (including look-alike names that must not match), that confirmed and rejected matches stay so, that a second check reports nothing old, date handling (unknown, passed, estimates never shown as fact) and the `.ics` file, and that **every database you only read is byte-for-byte unchanged**. **Type expected values by hand; do not produce them with the code being tested.**
- If you can run code, run it and show the real output. If you cannot, say so plainly. **Never claim a test passed if you did not run it.**

## What to send back

1. All files, complete, with their paths. No "rest unchanged", no placeholders. If it will not fit in one reply, send whole files, say which are still to come, and wait for me to say "continue".
2. Double-click launchers for macOS (`.command`) and Windows (`.bat`). On my Mac the Python is `../../venv-mac/bin/python` relative to your folder; fall back to `python3`.
3. A short `README.md` in plain English.
4. The list of choices and extras, and what you could not test.
