# Build me "Mission Control": the new home of my job dashboard

## 1. The mission

I have a personal UK job finder that runs on my own computer. About 30 sources each save adverts to their own SQLite database, about **253,000 adverts, about 2.7 GB in total**. On top sit separate tools: a relevance scorer, an open/closed tracker, a shortlist, an application desk and one small dashboard per job site.

It works, but it feels like a drawer of gadgets: **5 out of 10**. I want **9 out of 10**: one home where I open the page and immediately know what to apply to today, what is about to close, where my applications stand, and whether my data is healthy. I am looking for graduate and junior roles, mainly in finance and in politics and public policy. I am not a professional developer.

Build **Mission Control**, a local web app in `site-scraping-scripts/mission_control/`.

**This is your project.** I fix only what must connect to my existing system (sections 3 to 6). Everything else, including design, layout, features, structure and wording, is yours. Section 8 asks you to go further than this brief.

You cannot see my computer, my files or the web pages. Everything you need to connect is written below. If something is missing, make the app cope with it safely and tell me what you assumed. Do not invent database columns.

## 2. Technical limits

- Python **standard library only** (no pip, no build step). Must run on Python 3.10 to 3.15, on macOS (main) and Windows.
- A local web server bound to `127.0.0.1`, **port 7600** (environment variable `MC_PORT` overrides). HTML, CSS and JavaScript served by you. No CDN, web fonts or any outside request at runtime.
- **My disk has only about 10 GB free.** Anything you create (indexes, caches, backups) must stay **under 600 MB** altogether.
- Job text comes from the internet. Escape everything, and only make `http`/`https` links clickable.
- Pages that change data use POST and must reject requests from other websites (check `Host` and `Origin`).

## 3. The job databases (read-only)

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

## 4. The tool databases

Note the trap: **some use the source `key` (`adzuna`) and some use the `label` (`Adzuna`).**

### 4.1 Scores: `SCRIPTS/relevance/scores.sqlite` (read-only, 64 MB, about 228,000 rows)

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

### 4.2 Open or closed: `SCRIPTS/lifecycle.sqlite` (read-only)

```sql
CREATE TABLE status(site TEXT, job_id TEXT, first_seen TEXT, last_seen TEXT, closing_date TEXT,
  status TEXT, reason TEXT, runs_missed INTEGER, closed_on TEXT, PRIMARY KEY(site, job_id)) WITHOUT ROWID; -- site = LABEL
```

`status`: `open`, `closed`, `stale` (not confirmed recently), `missing`, `unknown`. Most rows are `unknown` or `stale`, so **do not hide jobs merely for that**. Apply section 3's two "closed" rules too, as newer jobs have no row here.

### 4.3 Shortlist: `SCRIPTS/shortlist.sqlite` (you may write)

```sql
CREATE TABLE IF NOT EXISTS shortlist(site TEXT NOT NULL, job_id TEXT NOT NULL, title TEXT, company TEXT,
  location TEXT, salary TEXT, closing_date TEXT, job_url TEXT, sector TEXT, saved_at TEXT, note TEXT DEFAULT '',
  PRIMARY KEY(site, job_id));   -- site = LABEL
```

`saved_at` is `YYYY-MM-DD HH:MM`. Saving an already-saved job refreshes the copied details but **keeps `saved_at` and `note`**.

### 4.4 Applications: `SCRIPTS/apply/desk.sqlite` (you may write to `track` and `events` only)

```sql
CREATE TABLE track(key TEXT PRIMARY KEY, status TEXT, applied_at TEXT, updated_at TEXT, notes TEXT);
CREATE TABLE events(at TEXT, key TEXT, what TEXT);
```

- `key` = `"<source KEY>:<job_id>"`; split at the **first** colon.
- `status`: empty (new), `to do`, `ready`, `applied`, `interview`, `offer`, `rejected`, `skip`.
- Times are `YYYY-MM-DDTHH:MM:SS`. Set `applied_at` the first time status becomes `applied` and never overwrite it. Add an event such as `status applied` for each change.

### 4.5 My ratings: `SCRIPTS/../user_data/*.sqlite` (read-only)

`CREATE TABLE ratings (id TEXT PRIMARY KEY, label TEXT NOT NULL, rated_at TEXT NOT NULL);` with `id` = `"<LABEL>|<job_id>"` and `label` = `love`, `okay` or `no`. Several files may exist.

## 5. Existing tools

Link to these and, if useful, start them when not running (use `sys.executable`; run each from its own folder). Do not rewrite or edit them.

| Tool | Command (from SCRIPTS) | Address |
|---|---|---|
| Per-site dashboards, in one tabbed page | `finder_all/server.py` | `http://127.0.0.1:7507` |
| Score viewer | `relevance/view.py --port 7512` | `http://127.0.0.1:7512` |
| Application desk (CVs, forms) | `apply/desk.py` (env `DESK_PORT`) | `http://127.0.0.1:7513`, one job at `/job?key=<KEY>:<job_id>` (URL-encoded) |
| Re-score all jobs (a few minutes) | `relevance/score.py` | command only |
| Recompute open/closed | `lifecycle.py update` | command only |

Offer buttons for the last two, with a live log, one at a time. They rewrite their own databases, so keep working from the old data meanwhile. **Do not run any scraper.**

## 6. The plug-in rule

Other features (an interview and test trainer, a graduate scheme radar, employer dossiers, an AI job reader) are being built separately. They will plug into Mission Control like this. Implement your side exactly.

- Each is a folder `SCRIPTS/<name>/` containing `feature.json`:

```json
{"key": "radar", "label": "Graduate Scheme Radar", "port": 7620, "start": "server.py", "order": 30,
 "job_action": {"label": "Check scheme dates", "path": "/job"},
 "company_action": {"label": "Employer dossier", "path": "/company"}}
```

`job_action` and `company_action` are optional.

- Its server is standard-library Python bound to `127.0.0.1`, on the port in environment variable `FEATURE_PORT`, else `port`.
- `GET /api/health` returns `{"ok": true, "key": "radar"}`.
- `GET /api/summary` returns `{"cards": [{"title": "...", "value": "...", "detail": "...", "path": "/..."}]}`.
- Job action link: `<feature>/job?site=<source KEY>&job_id=<id>`. Company link: `<feature>/company?name=<company>`.

Mission Control finds every `*/feature.json`, shows each feature in its navigation, starts it on demand, shows its cards on the home page and adds its action links to job pages. **A missing, slow or broken feature must never break or delay Mission Control.** Include a tiny example feature in your test data to prove it.

## 7. What it must do

1. **Home / today:** the best open jobs right now (Strong, not duplicates, UK or unclear), what is **new since my last visit**, deadlines in the next 14 days for saved and tracked jobs, application counts by status, a data health strip, and feature cards.
2. **One search over every job** from every source: keywords (title, company, location; descriptions if you can stay within the disk limit), filters for source, score band, level, sector, UK, status, closing date, saved, application status; sorting; pages. Searches should feel instant (**aim under 1 second with 253,000 jobs**).
3. **Job view:** all fields, the full description (read live from the source database), plain-English score reasons, open/closed with the reason, the duplicate flag and count, my rating, save, application status, notes, open advert and apply links, links into the desk and plug-ins.
4. **Applications:** a clear view of everything saved or tracked and what needs doing next.
5. **Sources health:** per source, the job count, how fresh it is (database file time, newest `first_seen`/`last_seen`/`posted_date`), how complete the fields are, and warnings, including when scores or open/closed data are out of date.
6. **Fast and robust:** build your own index (e.g. `mission_control/index.sqlite`). SQLite FTS5 is available on my Mac; fall back if it is not. Refresh only sources whose files changed (remember `-wal` files). Read in a streaming way, show progress on the first build, keep the page usable during a refresh, and never copy `raw_record`.

## 8. Now go further

The list above is the floor, not the ceiling. While building, you will notice things neither of us thought of. **Add them.** Ask yourself what would make me open this every morning, save me the most reading, stop me missing a good job, or make job hunting feel less overwhelming.

Some directions, only to start you off: a one-job-at-a-time triage mode with keyboard shortcuts, saved searches, a morning briefing, a deadline timeline, grouping jobs by employer, "why am I not seeing this job?", charts, a command palette. **Better ideas than these are welcome.** Make it look and feel like a product someone designed with care.

Rules for extras: they must obey section 9, must not slow or break the must-haves, and belong in your own folder and database. **Finish the must-haves first.** At the end, list every extra and every significant choice you made, one line each with the reason, so I can keep or drop it.

## 9. Safety rules (not negotiable)

- Your own code writes **only** inside `mission_control/`, plus the shortlist table (4.3) and the `track` and `events` tables (4.4). The tools in section 5, when started or run, may write their own files. Before the first write of each day to either of those two files, copy it into `mission_control/backups/` and keep a small number of copies.
- Never change, move or delete any other file. Never delete job rows. Duplicates are hidden, never removed.
- Never read `apply/me/`, `apply/applicant*.json`, `apply/apply.sqlite` or any `.env` file. Mission Control needs no personal details and no keys.
- Never submit an application, log in anywhere or send data off my computer.

## 10. How to prove it works

You do not have my data, so deliver:

- `make_fake_data.py DEST [--jobs N]`: builds a fake project (`DEST/site-scraping-scripts/...` with a `sources.py`, source databases, all tool databases with the exact tables above, and the example feature). Include the awkward cases: unknown values, 12-column and 14-column tables, colon job IDs, jobs without scores or status rows, duplicates, a missing database, an empty `job_order`, markup in job text, a broken plug-in.
- `python server.py --selftest`: uses fake data in a temporary folder, no network. It must check the joins (keys against labels), closed-job rules, search and filters, that saving keeps `saved_at` and `note`, that `applied_at` is not overwritten, that **source databases are byte-for-byte unchanged**, and that a broken plug-in is harmless. **Type expected values by hand; do not produce them with the code being tested.**
- A speed check with `--jobs 253000` that prints index build time, index size and search times.
- If you can run code, run these and show me the real output. If you cannot, say so plainly. **Never claim a test passed if you did not run it.**

## 11. What to send back

1. All files, complete, with their paths. No "rest unchanged", no placeholders. If it will not fit in one reply, send whole files, end with which files are still to come, and wait for me to say "continue".
2. A double-click launcher `Mission Control.command` (macOS) and `Mission Control.bat`. On my Mac the Python is `../../venv-mac/bin/python` relative to your folder; fall back to `python3`.
3. A short `README.md` in plain English: how to start it, what each page does, how to undo a change.
4. The list of choices and extras (section 8), and what you could not test.
