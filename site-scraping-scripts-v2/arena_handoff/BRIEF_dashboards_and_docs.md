# TASK: finish three dashboards, fix one bug, and write seven documentation sections

Do the whole task in this one reply. Do not ask me questions. If something is missing, make the simplest safe choice, list it under "Assumptions", and carry on.

## 1. Background

- I am not a professional developer. I collect job adverts from many websites. Each source has its own folder under `site-scraping-scripts/` with a script, a SQLite database and a CSV.
- Each source can have a "finder": a small local web dashboard (`finder_<name>/server.py` + `static/`) copied from the previous one. Only the block between `# =============================================================== SITE:` and `# =============================================================== end of SITE` differs, plus a few strings.
- **You cannot see my computer and cannot visit any website.** Everything you may rely on is in this file. Never invent a file path, function, flag, number or test result.
- Python 3.10 or newer (macOS and Windows). Standard library only for your installer and dashboards.

## 2. What to build

You deliver **one installer script**, `site-scraping-scripts/install_handoff.py`, that makes all the changes below on my machine, plus the documentation text it appends (inside the script, or as a second file `site-scraping-scripts/arena_handoff/SPEC_SECTIONS.md` that the script reads).

### A. Three new dashboards (copies of `finder_public_bodies`)

| Folder | Label | Source / database | Script run by "Update jobs" | Port |
|---|---|---|---|---|
| `finder_findajob` | Find a Job | `findajob` / `findajob/findajob.sqlite` | `findajob/findajob.py` | 8524 |
| `finder_policy_orgs` | Policy organisations | `policy_orgs` / `policy_orgs/policy_orgs.sqlite` | `policy_orgs/policy_orgs.py` | 8530 |
| `finder_intl_orgs` | International bodies | `intl_orgs` / `intl_orgs/intl_orgs.sqlite` | `intl_orgs/intl_orgs.py` | 8531 |

For each: copy the whole folder `finder_public_bodies` (including `static/`; skip `__pycache__` and logs), then replace the docstring, the SITE block and the strings in `static/index.html` (title, side label, window heading, the "What to read", employers and hint texts). `app.js` and `app.css` must stay **byte-identical**: my checker compares them. Keep every element `id` in `index.html`.

Dashboard rules:
- **Command lines must only use flags the target script really has.** `findajob.py`: `--limit --delay (minimum 0.5) --force --all --pages --start-page`. `policy_orgs.py` and `intl_orgs.py` use `runner.py`: `--limit --delay (minimum 1.0) --org (repeatable, name contains) --list --chrome --all`. They have **no** `--force` and no `--only`.
- Policy and international: the tick list is the organisation names, read from the scraper file's text (do not import it: it needs extra packages). "Full run" = nothing ticked and no limit. `TOTAL_RE` must match `N jobs listed across M organisations`.
- `runner.py` returns exit code 1 when any organisation fails, which happens on every full run today, so the copied `scrape_worker` would never record a full run. For these two dashboards only, also write `last_full_run.json` on exit code 1 when the run was full and a total was printed, and say so in the log.
- Find a Job: it needs Chrome. Set `NEEDS_CHROME = True` and change the line `CDP_PORT = 9223` to `9230` in that copy. No tick list: hide that fieldset in its `index.html` without removing the element ids. The Update window must say that a full run is about 2,060 pages (about 55 minutes, about 300 MB) and that only a full run from page 1 updates the live list. Loading 100,000 jobs with descriptions into memory is a known limitation: mention it, do not redesign the dashboard.

### B. Registrations
- `finder_all/server.py`: add the three dashboards to `SITES` (keys `findajob`, `policy_orgs`, `intl_orgs`).
- `sources.py`: add the three entries in the existing format. Status text must say what is really tested (section 5).
- `verify/verify_site.py`: add three `SITES` entries with the same keys, in the existing format. `spec` values: `Find a Job`, `Policy organisations`, `International bodies`. Choose `required` percentages that the measured coverage in section 5 can honestly meet or fail; do not lower them just to pass.
- `Site Dashboard/`: a `.command` (executable) and a `.bat` launcher per dashboard, named `<Label> Dashboard`, same content as the examples.
- `apply/NEW_SOURCE_PLATFORMS.md`: add rows for policy organisations and international bodies, before the `Not built:` row. Mark them as inferred from the reader type, not checked.

### C. Bug in `findajob/findajob.py`
The final line `next start page for a resumed run:` can be wrong by one. It must always name the **first page that was not completely processed**: after a normal end, a `--pages` cap, a `--limit` stop in the middle of a page, a block, and Ctrl+C. Change only what is needed.

### D. Seven sections for `CONNECTOR_SPECS.md` (in the project root, one level above `site-scraping-scripts`)

Append in this order, numbered 18 to 24: `NHS Jobs`, `NHS Scotland Jobs`, `Jobs Go Public`, `Public bodies`, `Find a Job`, `Policy organisations`, `International bodies`. Each heading must contain exactly that name, like `# 18. NHS Jobs (built 25 Nov 2026)`.
- Follow the layout of the example (section 8): identity and access, requests, field map, flags and behaviour, dashboard, verified, open / not done.
- Take request URLs and field mapping **from the code**. Take counts and results **only** from sections 5 and 6. Mark each claim **Tested** (with date), **From code** (read in the script, not run) or **Not tested**. A dashboard you create is **Not tested**.
- Short plain sentences and tables. About 40 to 70 lines per section.
- Update the index: change `see "Gov 1"` to `see 18` and so on for rows G1 to G5, and add rows G6 (policy organisations, section 23) and G7 (international bodies, section 24) after G5.

## 3. Installer rules

1. Run from anywhere; locate the project from the script's own path.
2. **Default = dry run** (prints every planned change). `--apply` writes.
3. Check **every** anchor first. Each text you search for must be copied exactly from this file and match exactly once; otherwise print which one failed and change nothing at all.
4. Copy each file it will modify to `site-scraping-scripts/arena_handoff/backup/` before writing. Read and write UTF-8; keep each file's line endings; `.bat` files use CRLF.
5. Safe to run twice: skip changes already present. Never overwrite an existing `finder_*` folder unless `--force`.
6. Never open, move or change any `.sqlite` or `.csv`. Never run a scraper. No network access.
7. After writing, run `py_compile` on every Python file it created or changed and report the result.

## 4. How your reply must look

1. Five lines: what the installer does and does not do.
2. `install_handoff.py`, complete, in one code block. No "..." and no "rest unchanged".
3. `SPEC_SECTIONS.md` in one block, if separate.
4. Test: if you can run code, test the installer on small copies made from the excerpts below and paste the real output. **If you cannot, write "NOT RUN". Never show invented output.**
5. "Assumptions".

If you run short of space: finish the installer first, then continue the documentation in the order given, and say exactly where you stopped.

## 5. Measured facts (read from the databases on 29 Nov 2026; counts of rows with a value)

| Source | Stored rows | Live list (job_order) | company | location | salary | description | posted_date | closing_date | apply_url |
|---|---|---|---|---|---|---|---|---|---|
| nhsjobs | 11884 | 11884 | 11884 | 11884 | 11884 | 11884 | 11884 | 11884 | 43 |
| nhsscotland | 834 | 834 | 834 | 834 | 834 | 834 | 834 | 834 | 797 |
| jobsgopublic | 10428 | 10423 | 10428 | 10428 | 9596 | 1 | 10423 | 9046 | 0 |
| public_bodies | 203 | 203 | 203 | 199 | 3 | 203 | 140 | 88 | 203 |
| findajob | 894 | 0 | 894 | 704 | 677 | 894 | 894 | 0 | 0 |
| policy_orgs | 137 | 130 | 137 | 132 | 28 | 119 | 67 | 26 | 30 |
| intl_orgs | 3 | 0 | 3 | 3 | 0 | 3 | 3 | 3 | 0 |

NHS Jobs description length: median 153 characters, 43 rows over 1,500 characters.
Public bodies rows per employer: British Council 88, BBC 60, Scottish Government 18, Financial Conduct Authority 15, Bank of England 10, Ofcom 7, Northern Ireland Assembly 3, The National Archives 1, Information Commissioner's Office 1.

Policy organisations, full run 25 Nov 2026 (Tested): 92 organisations read, 130 jobs listed, 3 min 14 s, 9 failed (Royal Society, Centre for Cities, Centre for European Reform, Learning and Work Institute, Social Mobility Foundation, Royal Statistical Society, Royal Economic Society, ODI Global, ClientEarth), 2 blocked (British Academy, Centre for Net Zero). 100 organisations are written with the `O(...)` helper in the list; marked chrome_only: Centre for Net Zero, Westminster Foundation for Democracy, Chatham House careers page, IISS, Institute for Fiscal Studies, The King's Fund, Health Foundation, Social Market Foundation, Tony Blair Institute for Global Change, Policy Exchange, Bright Blue, Transparency International UK, Clingendael, Institute for European Environmental Policy. Later small test runs added rows, so stored rows exceed the live list. The list today has 100 organisations, 14 of them chrome_only (counted 29 Nov); this does not add up to the 92 read on 25 Nov, and why was not checked (possibly the list was edited after that run), so report both numbers as they are.

International bodies (Tested 25 Nov): only United Nations (434 listed, 3 saved in a test). UNDP failed with a connection error after retries. All other bodies: Not tested. No full run.

Dashboards for NHS Jobs (8520), NHS Scotland Jobs (8521), Jobs Go Public (8522) and Public bodies (8523) exist; only the NHS Jobs one was headless-checked.

## 6. Handover notes written on 25 Nov 2026

### `HANDOVER_gov_sources.md`

````markdown
# Handover: government and public-sector sources (25 Nov 2026, paused early)

Python: `venv-mac/bin/python`. Shared helper for all of these: `site-scraping-scripts/gov_common.py` (prints `[n/N] new|stored title | company`, `Summary:` line, exit 0/1/2, saves `job_order` + `last_full_run.json` only after a complete run).

## Done and tested (counts are from our own runs, 25 Nov)
| Source | Script | Stored vs site's own count | Time measured |
| --- | --- | --- | --- |
| NHS Jobs (England + Wales) | `nhsjobs/nhsjobs.py` (XML API, 100 per request) | **11,884 = 11,884** (full) | list 1.1 min |
| NHS Scotland | `nhsscotland/nhsscotland.py` (JobTrain card endpoint) | **834 = 834**, all with descriptions | 15.4 min |
| Jobs Go Public (councils etc.) | `jobsgopublic/jobsgopublic_full.py` (copy; Arena `jobsgopublic.py` unchanged; same DB) | **10,423 = 10,423** (+5 old Arena test rows with a different id format) | 18.1 min |
| Public bodies (BoE, FCA, Ofcom, ICO, National Archives, British Council, BBC, Scottish Gov, NI Assembly) | `public_bodies/public_bodies.py` + `employers.json` | **203 = 203** (sum of each employer's own count) | 3.5 min |
| Find a Job -> now "Work Hub" (jobs.service.gov.uk) | `findajob/findajob.py` (needs its Chrome, port 9230) | **894 of 102,958** (capped test, stopped at page 19) | ~1.6 s per page of 50 |

NHS Jobs descriptions: only 57 adverts opened so far (`--details`, 0.75 s per job, about 2.5 hours for all).

## Registered
- `sources.py`: nhsjobs, nhsscotland, public_bodies (jobsgopublic entry left as it was).
- Finders (copies of finder_prospects, headless-checked NHS Jobs only): `finder_nhsjobs` 8520, `finder_nhsscotland` 8521, `finder_jobsgopublic` 8522, `finder_public_bodies` 8523; launchers in `Site Dashboard/`; added to `finder_all/server.py` and `verify/verify_site.py`.
- `apply/NEW_SOURCE_PLATFORMS.md` written.

## Not done yet
1. **CONNECTOR_SPECS.md sections** for NHS Jobs, NHS Scotland Jobs, Jobs Go Public, Public bodies, Find a Job (verify F1 will fail until added; headings must contain those names).
2. Find a Job: no finder, not in sources.py/finder_all/verify. Full run (see commands).
3. Parliament (Commons/Lords/PDS): parliament.uk is behind Cloudflare ("Just a moment"); it opens in a real Chrome, but the job list page was not found yet (careers pages link to /about/careers/commons/ etc.). Scottish Parliament redirects to a Turnstile check; Senedd job page URL not found; NI Assembly done.
4. Not reachable from this network (US VPN address): NI Civil Service irecruit, WorkInWales, Ofwat, Electoral Commission, Arts Council (403/timeouts). Retry on a UK address.
5. Met Office (TribePad, list URL not found, disabled in employers.json), UKRI, NAO (Salesforce site `nao.my.site.com`), GLA/London councils, LGJobs (bot challenge page), Welsh Government: not built.
6. UKHSA, CMA, Ofgem, AI Security Institute post on Civil Service Jobs: covered by `civilservice/` (not rebuilt, 1,333 jobs from 2 Nov).
7. Known small bug: findajob.py prints "next start page" one too high; resume from the "last page" number it prints.

## Commands for the owner (from `site-scraping-scripts/<folder>`)
- Find a Job full list (~2,060 pages, ~55 min, ~300 MB): double-click `findajob/open_chrome.command`, then
  `../../venv-mac/bin/python findajob.py --start-page 19` (stored jobs are skipped; a full run from page 1, `python findajob.py`, is what saves the live list).
- NHS Jobs descriptions (~2.5 h, resumable): `../../venv-mac/bin/python nhsjobs.py --details`
- Jobs Go Public descriptions (~6 h, resumable): `../../venv-mac/bin/python jobsgopublic_full.py --details-only`
- Refresh any of the others: run the script with no options (or the finder's Update button).
````

### `HANDOVER_policy_sources.md` (next steps left out)

````markdown
# Handover: policy / think-tank / charity / research / international sources (25 Nov 2026, paused)

Python: `venv-mac/bin/python`. beautifulsoup4 was installed into venv-mac today (CharityJob and Jobs.ac.uk scripts need it).

## Done and tested
| Piece | State |
| --- | --- |
| `policy_orgs/feeds.py` | Shared readers: Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Teamtailor, Personio, BambooHR, Pinpoint (custom domains too), Workday, SuccessFactors (sfrmk), iCIMS, plain careers page (`page`, optional `render` = headless JS, optional `--chrome` fallback via CDP port 9235). |
| `policy_orgs/runner.py` | Shared loop: one org at a time, failures isolated, `[n/N] new/refreshed title \| company` lines, `Summary:` line, exit 0/1/2, `--limit --delay(min 1) --org --list --chrome --all`, tables `org_runs` + `job_order` (live list at last full run). |
| `policy_orgs/policy_orgs.py` | ~105 think tanks / policy bodies (UK + Brussels). **Full run done: 3 min 14 s, 137 jobs stored** (most think tanks list 0-3 vacancies; checked by reading pages: "no vacancies" is real). 15 sites are `chrome_only` (Cloudflare: IISS, IFS, King's Fund, Health Foundation, SMF, TBI, Policy Exchange, Bright Blue, TI UK, Chatham House page, Clingendael, IEEP, WFD, Centre for Net Zero). Chatham House Workable feed = 0 today. Royal Society (Occupop) gives 0: not solved. |
| W4MP (existing) | Runs: 150 live jobs on the site, 132 new, DB now 306. |
| CharityJob (existing) | `--limit 5` OK (site headline 3,000, 103 pages). Full run not done (~1 h with descriptions). |
| Jobs.ac.uk (existing) | **Site down** ("cyber security issue", every page HTTP 500). Script also only searches 9 keywords: needs an all-jobs mode when the site is back. |

## Half-built
- `intl_orgs/intl_orgs.py` (written, uses policy_orgs/runner+feeds): UN Careers **tested: 434 listed** (3 saved in test). Not yet tested: UNDP (Oracle, 120 jobs seen by probe), UNICEF (HTML), World Bank (headless; probe saw 88), IMF (Workday, 19), EBRD (sfrmk, 43), Council of Europe (Avature, 8), ECB (Avature, 13), OSCE (headless), NATO (headless Taleo, selectors guessed), EPSO tables + traineeship pages, EP Gestmax (0 traineeships open). OECD, EIB, Council of the EU = chrome_only.
- Not built: finder dashboards (ports 8530-8539), `sources.py` entries, launchers, CONNECTOR_SPECS sections, `apply/NEW_SOURCE_PLATFORMS.md` rows.
- Not built (probed): EuroBrussels (country pages `/jobs/<country>` list all jobs, plain HTML - easy), 80,000 Hours board (1,005 roles, Algolia; read via headless page), EURAXESS (plain HTML, not probed further). Blocked by Cloudflare (need real Chrome): Impactpool, UNjobs, Devex, Third Sector, PRWeek. Guardian Jobs closed (redirects to a Sept 2026 notice). Civil Society jobs / Dods: no answer. PoliticsHome /jobs 404. Idealist, Escape the City: reachable, not probed.

## Update (resumed, then stopped again)
- Files check: feeds.py, runner.py, policy_orgs.py and intl_orgs.py all compile.
- runner.py change: a `--limit` test now also stops the readers opening detail pages after the limit (class `Known`), so tests are quick.
- UNDP test: failed with a connection error after many retries (the whole run took 30 min with nothing saved). A single direct request had worked minutes before (113 jobs, about 5 s per request). The site is slow or flaky: test it again later.
- **Stopped because the disk is down to 3.0 GB free** (the agreed minimum). policy_orgs + intl_orgs together are under 2 MB, so the space is going elsewhere (the other helper?). Free some space before going on.
- Still untested: UNICEF, World Bank, IMF, EBRD, Council of Europe, ECB, OSCE, NATO, EPSO, European Parliament. The rest of "Next steps" above is unchanged.
````


## 7. Existing files (exact text; use these for anchors and facts)

Some parts are left out to save space (marked `not shown` or `...`). Never use an anchor that spans a left-out part, and never describe code you cannot see: where a source's field handling is not shown, say so.

### `finder_public_bodies/server.py` (excerpt)

````python
"""Job Finder for Public bodies: a copy of ../finder_prospects (same page and code; only the SITE block differs), made 25 Nov 2026.

Run:  python server.py        (then open http://127.0.0.1:8523)
Reads public_bodies/public_bodies.sqlite read-only. The "Update jobs" button runs public_bodies/public_bodies.py.
"""
import json
import os
import random
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                                   # site-scraping-scripts
STATIC = HERE / "static"
UNK = "_unknown_"
RATE_SIZE = 50

# =============================================================== SITE: Public bodies
LABEL = "Public bodies"
SOURCE = "public_bodies"
PORT = int(os.environ.get("FINDER_PORT", "8523"))
SITE_DIR = ROOT / "public_bodies"
DB_PATH = Path(os.environ.get("FINDER_DB") or SITE_DIR / "public_bodies.sqlite")
USER_DB = Path(os.environ.get("FINDER_USER_DB") or ROOT.parent / "user_data" / "user_public_bodies.sqlite")   # your ratings, kept apart from the other finders'
SCRAPER = SITE_DIR / "public_bodies.py"
NEEDS_CHROME = False
DEFAULT_RATE_TYPES = []
TOTAL_RE = r"^(\d+) matching jobs on "                   # the site's own count, printed by the scraper
COUNTS_RE = r"New jobs saved: (\d+)\s+Refreshed: (\d+)"
EMPLOYERS = {'Bank of England': 'boe', 'Financial Conduct Authority': 'fca', 'Ofcom': 'ofcom', "Information Commissioner's Office": 'ico', 'The National Archives': 'nationalarchives', 'British Council': 'britishcouncil', 'BBC': 'bbc', 'Scottish Government': 'scotgov', 'Northern Ireland Assembly': 'niassembly'}


def cap(s):
    return s[:1].upper() + s[1:] if s else s


def site_extras(con):
    """The jobs the site listed at the last complete run (job_order, written by the scraper)."""
    try:
        live = {r[0] for r in con.execute("select job_id from job_order")}
    except sqlite3.Error:
        live = set()
    return {"live": live}


def row_to_job(r, ex):
    try:
        raw = json.loads(r["raw_record"] or "{}")
    except ValueError:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    api = raw.get("api") or {}
    card = raw.get("card") or {}
    lst = raw.get("list") or {}
    j_company = clean(r["company"])
    jid = str(r["job_id"])
    gone = bool(ex["live"]) and jid not in ex["live"]
    types = [cap(str(t)) for t in ([j_company] if j_company else []) if t]
    sectors = [cap(str(t)) for t in ([raw.get("platform")] if raw.get("platform") else []) if t]
    return {
        "location": clean(r["location"]),
        "loc": clean(r["location"]).split(";")[0].split(",")[-1].strip() if clean(r["location"]) else "",
        "types": types, "sectors": sectors, "contract": "", "commences": "", "deadline_text": "",
        "gone": gone,
        "gone_note": "Not in Public bodies' list at the last full update: probably taken down." if gone else "",
    }


def update_form():
    have = {}
    for j in JOBS:
        for t in j["types"]:
            have[t] = have.get(t, 0) + 1
    if EMPLOYERS:
        return {"types": [{"name": n, "have": have.get(n, 0)} for n in sorted(EMPLOYERS)]}
    return {"types": []}


def build_command(o):
    """Page options -> the scraper's command line. A run with no limit (and, for public bodies, no employer ticked) is
    a full run: the scraper then saves the list of live jobs, and stored jobs it no longer lists are hidden as closed."""
    cmd = [sys.executable, "-X", "utf8", "-u", str(SCRAPER), "--delay", str(o["delay"])]
    if EMPLOYERS and o["types"]:
        cmd += ["--only", ",".join(EMPLOYERS[t] for t in o["types"] if t in EMPLOYERS)]
    if o["limit"]:
        cmd += ["--limit", str(o["limit"])]
    if o["mode"] == "all":
        cmd.append("--force") if SOURCE == "public_bodies" else None
    cmd += []
    return cmd


def parse_options(body, num):
    valid = set(EMPLOYERS)
    return {"types": [t for t in (body.get("types") or []) if t in valid],
            "keyword": "",
            "limit": num("limit", 0, 0, 100000),
            "delay": max(1.0, min(10.0, float(body.get("delay") or 1.0))),
            "mode": "all" if body.get("mode") == "all" else "new",
            "backup": bool(body.get("backup", True))}


def is_full(o):
    return not o["types"] and not o["limit"]
# =============================================================== end of SITE
FULL_RUN = DB_PATH.parent / "last_full_run.json"   # written after a completed full run: the date and the site's own count


def full_run():
    try:
        return json.loads(FULL_RUN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def clean(v):
    v = (v or "").strip()
    return "" if v == UNK else v


# ... (not shown) ...

def reload_jobs():
    """Re-read the sqlite file (after an update) without restarting the server."""
    global JOBS, BY_ID, TODAY
    jobs = load_jobs()
    JOBS, BY_ID, TODAY = jobs, {j["id"]: j for j in jobs}, date.today().isoformat()
    _rate_cache.clear()


STARTED = str(time.time())


# ... (not shown) ...

def is_open(j):
    """Open = not taken down (see the SITE block) and the closing date, if any, is today or later."""
    return not j["gone"] and not (j["closing"] and j["closing"] < TODAY)


# ... (not shown) ...

BACKUPS = DB_PATH.parent / "backups"
SCRAPE_LOG = DB_PATH.parent / "last_scrape_from_finder.log"
CDP_PORT = 9223
SC = {"running": False, "stopping": False, "step": "", "log": [], "progress": "", "new": 0, "refreshed": 0, "started": None,
      "finished": None, "result": "", "proc": None, "options": {}, "site_total": None}
SC_LOCK = threading.Lock()


def scrape_log(line):
    line = line.rstrip()
    with SC_LOCK:
        SC["log"].append(line)   # never trimmed during a run, so the page can show every line
        if "[new]" in line:
            SC["new"] += 1
        elif "[refreshed]" in line:
            SC["refreshed"] += 1
        m = re.search(r"\[\s*(\d+)/(\d+)\]", line)
        if m:
            SC["progress"] = f"{m.group(1)} of {m.group(2)}"
        m = re.search(TOTAL_RE, line)
        if m:
            SC["site_total"] = int(m.group(1))
        m = COUNTS_RE and re.search(COUNTS_RE, line)
        if m:
            SC["new"], SC["refreshed"] = int(m.group(1)), int(m.group(2))
    try:
        with open(SCRAPE_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def chrome_up():
    try:
        socket.create_connection(("127.0.0.1", CDP_PORT), timeout=1).close()
        return True
    except OSError:
        return False


# ... (not shown) ...

def ensure_chrome():
    if not chrome_up():
        with SC_LOCK:
            SC["step"] = "Opening Chrome"
        scrape_log("Opening Chrome (leave that window open; if the site shows a check that needs you, pass it there).")
        launch_chrome()
        for _ in range(30):
            if chrome_up():
                break
            time.sleep(1)
        else:
            raise RuntimeError(f"Chrome did not open on port {CDP_PORT}. Run the open_chrome file in the {SITE_DIR.name} folder, then try again.")
        time.sleep(2)
    if not chrome_connectable():
        raise RuntimeError(f"A Chrome window is already open on port {CDP_PORT}, but the scraper cannot control it. "
                           "Quit that Chrome (Cmd+Q) and press Start again: a fresh one opens by itself.")


# ... (not shown) ...

def scrape_options():
    mt = DB_PATH.stat().st_mtime if DB_PATH.exists() else None
    return {"have": len(JOBS), "open": sum(1 for j in JOBS if is_open(j)),
            "updated": datetime.fromtimestamp(mt).strftime("%d %b %Y") if mt else "", "last_full": full_run()} | update_form()


def scrape_worker(o):
    result = "Finished."
    try:
        SCRAPE_LOG.write_text("", encoding="utf-8")
        if o["backup"] and DB_PATH.exists():
            BACKUPS.mkdir(exist_ok=True)
            dest = BACKUPS / time.strftime(f"{SOURCE}-%Y%m%d-%H%M%S.sqlite")
            shutil.copy2(DB_PATH, dest)
            scrape_log(f"Backed up the database to {dest.name}")
        if NEEDS_CHROME:
            ensure_chrome()
        code = run_cmd(f"Updating {LABEL}", build_command(o), SCRAPER.parent)
        if SC["stopping"]:
            result = "Stopped."
        elif code == 2:
            result = "Stopped: the site blocked the run (see the log)."
        elif code not in (0, 1):
            result = f"The scraper stopped with an error (exit code {code}). See the log."
        elif code == 1:
            result = "Finished, but some jobs failed. Run it again to retry them."
        with SC_LOCK:
            total = SC["site_total"]
        if result == "Finished." and is_full(o) and total:
            FULL_RUN.write_text(json.dumps({"date": date.today().isoformat(), "site_total": total}), encoding="utf-8")
            scrape_log(f"Full run recorded: the site listed {total:,} jobs today. Stored jobs it no longer lists are now hidden as closed.")
        reload_jobs()
        scrape_log(f"The job list was reloaded: {len(JOBS):,} jobs, {sum(1 for j in JOBS if is_open(j)):,} open.")
    except Exception as e:
        result = f"Could not run: {e}"
        scrape_log(result)
    scrape_log(f"Update finished: {result}")
    with SC_LOCK:
        SC.update(running=False, stopping=False, step="", finished=time.time(), result=result)
````

### `finder_public_bodies/static/index.html` (excerpt: title, side label and the whole Update window)

````html
<title>Job Finder - Public bodies</title>
        <div class="brand-sub" id="siteLine">Public bodies</div>
<!-- ... -->
<div class="modal" id="scrapeModal" hidden>
  <div class="modal-card" role="dialog" aria-modal="true" aria-labelledby="scrapeTitle">
    <div class="modal-head">
      <h2 id="scrapeTitle">Update Public bodies jobs</h2>
      <button class="icon-btn" id="scrapeClose" aria-label="Close"><svg><use href="#i-x"/></svg></button>
    </div>

    <div id="scrapeForm">
      <p class="hint" id="haveLine"></p>
      <fieldset>
        <legend>What to read</legend>
        <label class="radio"><input type="radio" name="mode" data-opt="mode" value="new" checked><span><b>New jobs only</b>: reads every employer's own job list (Bank of England, FCA, Ofcom, ICO, BBC, British Council, Scottish Government, NI Assembly ...) and opens only the jobs not stored yet. A few minutes.</span></label>
        <label class="radio"><input type="radio" name="mode" data-opt="mode" value="all"><span><b>Everything again</b>: re-reads every job page too.</span></label>
      </fieldset>

      <fieldset>
        <legend>Employers <button class="linkish" id="typesAll" type="button">all</button> <button class="linkish" id="typesNone" type="button">none</button></legend>
        <div class="checks" id="scrapeTypes"></div>
        <p class="hint">Nothing ticked = every employer.</p>
      </fieldset>

      <fieldset>
        <legend>How much</legend>
        <div class="row">
          
          <label>Stop after <input type="number" data-opt="limit" value="0" min="0"> jobs <small>(0 = no limit)</small></label>
          <label>Pause between requests <input type="number" data-opt="delay" value="1" min="1" max="10" step="0.05"> s</label>
        </div>
        <p class="hint">With no employer ticked and no limit this is a <b>full update</b>: it also notes which jobs Public bodies still lists, and stored jobs it no longer lists are hidden as closed.</p>
      </fieldset>

      <fieldset>
        <legend>Also</legend>
        <label class="check"><input type="checkbox" data-opt="backup" checked><span>Back up the database first</span></label>
      </fieldset>

      <p class="hint">Public bodies needs no login and no browser: the update runs in the background on this computer.</p>
      <p class="hint" id="formError" role="alert"></p>
      <div class="modal-actions">
        <button class="btn primary" id="scrapeGo" type="button">Start</button>
````

### `finder_all/server.py` (the SITES list)

````python
SITES = [
    {"key": "bright", "label": "Bright Network", "dir": ROOT / "finder", "port": 8505},
    {"key": "unihub", "label": "UniHub", "dir": ROOT / "finder_unihub", "port": 8506},
    {"key": "prospects", "label": "Prospects", "dir": ROOT / "finder_prospects", "port": 8508},
    {"key": "targetjobs", "label": "TARGETjobs", "dir": ROOT / "finder_targetjobs", "port": 8509},
    {"key": "milkround", "label": "Milkround", "dir": ROOT / "finder_milkround", "port": 8510},
    {"key": "efinancialcareers", "label": "eFinancialCareers", "dir": ROOT / "finder_efinancialcareers", "port": 8511},
    {"key": "nhsjobs", "label": "NHS Jobs", "dir": ROOT / "finder_nhsjobs", "port": 8520},
    {"key": "nhsscotland", "label": "NHS Scotland Jobs", "dir": ROOT / "finder_nhsscotland", "port": 8521},
    {"key": "jobsgopublic", "label": "Jobs Go Public", "dir": ROOT / "finder_jobsgopublic", "port": 8522},
    {"key": "public_bodies", "label": "Public bodies", "dir": ROOT / "finder_public_bodies", "port": 8523},
]
for _o in filter(None, os.environ.get("FINDER_ALL_PORTS", "").split(",")):   # test hook, e.g. "bright=8595,unihub=8596"
    _k, _, _p = _o.partition("=")
    for _s in SITES:
        if _s["key"] == _k.strip():
            _s["port"] = int(_p)
````

### `sources.py` (end of file)

````python
    # Government / public sector, added 2026-11-25 (finders on ports 8520-8523; jobsgopublic/jobsgopublic_full.py is the bulk copy of the Arena script)
    "nhsjobs": {
        "label": "NHS Jobs", "icon": "🏥", "dir": os.path.join(BASE_DIR, "nhsjobs"), "script": "nhsjobs.py",
        "db": "nhsjobs.sqlite", "csv": "nhsjobs_jobs.csv", "status": "built 2026-11-25: full list 11,884 = site's 11,884 (XML API); full descriptions only for jobs opened with --details",
    },
    "nhsscotland": {
        "label": "NHS Scotland Jobs", "icon": "🏴", "dir": os.path.join(BASE_DIR, "nhsscotland"), "script": "nhsscotland.py",
        "db": "nhsscotland.sqlite", "csv": "nhsscotland_jobs.csv", "status": "built 2026-11-25: full run 834 = site's 834, all with descriptions",
    },
    "public_bodies": {
        "label": "Public bodies", "icon": "🏛️", "dir": os.path.join(BASE_DIR, "public_bodies"), "script": "public_bodies.py",
        "db": "public_bodies.sqlite", "csv": "public_bodies_jobs.csv", "status": "built 2026-11-25: one script, employers in public_bodies/employers.json (BoE, FCA, Ofcom, ICO, National Archives, British Council, BBC, Scottish Government, NI Assembly)",
    },
}


def db_path(key):
    source = SOURCES[key]
    return os.path.join(source["dir"], source["db"])


def csv_path(key):
    source = SOURCES[key]
    return os.path.join(source["dir"], source["csv"])
````

### `verify/verify_site.py` (last SITES entry and the closing brace)

````python
    # ... earlier entries not shown ...
    "public_bodies": {
        "label": "Public bodies", "db": SCRIPTS / "public_bodies" / "public_bodies.sqlite", "finder": SCRIPTS / "finder_public_bodies", "db_env": "FINDER_DB",
        "logs": [SCRIPTS / "public_bodies" / "last_scrape_from_finder.log", SCRIPTS / "public_bodies" / "last_run.log"],
        "total_re": r"^(\d+) matching jobs on Public bodies", "done_re": r"Update finished: Finished\.|^Summary:", "host": "several (see employers.json)",
        "real_port": 8523, "update_test": "log",
        "required": {"job_id": 100, "title": 100, "job_url": 100, "company": 100, "description": 90},
        "spec": "Public bodies", "coverage_band": 0.03, "full_run": SCRIPTS / "public_bodies" / "last_full_run.json", "gone": "job_order",
        "launcher": "Public bodies Dashboard",
        "apply_note": "Each employer's own platform (Workday, Oracle, Eightfold, SuccessFactors, iTrent): the job page is the apply page.",
    },
}
````

### `Site Dashboard/Public bodies Dashboard.command`

````bash
#!/bin/bash
# Double-click to open the Public bodies dashboard. Starts what it needs; if it is already running it just opens the page.
SCRIPTS="$(cd "$(dirname "$0")/.." && pwd)"
PORT=8523
if lsof -ti tcp:$PORT >/dev/null 2>&1; then
  echo "Public bodies dashboard is already running: opening it."
  open "http://127.0.0.1:$PORT"
  exit 0
fi
cd "$SCRIPTS/finder_public_bodies" || exit 1
(sleep 2 && open "http://127.0.0.1:$PORT") &
if [ -x "$SCRIPTS/../venv-mac/bin/python" ]; then PY="$SCRIPTS/../venv-mac/bin/python"; else PY=python3; fi
echo "Public bodies dashboard: http://127.0.0.1:$PORT   (close this window, or press Ctrl+C, to stop it)"
"$PY" server.py
read -p "Stopped. Press Enter to close..."
````

### `Site Dashboard/Public bodies Dashboard.bat`

````bat
@echo off
rem Double-click to open the Public bodies dashboard (Windows). Starts it, then opens the page.
cd /d "%~dp0..\finder_public_bodies"
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8523"
if exist "%~dp0..\..\venv\Scripts\python.exe" ( "%~dp0..\..\venv\Scripts\python.exe" server.py ) else ( python server.py )
pause
````

### `apply/NEW_SOURCE_PLATFORMS.md`

````markdown
# Application platforms of new sources

One row per source: where its jobs are actually applied for. Helpers append rows; the form-filler helper reads this.

| Source | Folder | How you apply (checked 25 Nov 2026) |
| --- | --- | --- |
| NHS Jobs | nhsjobs/ | Mostly NHS Jobs' own form (`/candidate/application/<ref>/...`, needs an NHS Jobs account). Some adverts: "ats-direct-apply" = the employer's own system (e.g. Trac). Per job in `raw_record.apply_kind` after `--details`. |
| NHS Scotland Jobs | nhsscotland/ | JobTrain portal itself (`/DecideInternalExternal/DecideInternalExternal?JobId=<id>`), own account and form. |
| Jobs Go Public | jobsgopublic/ | `applicationWorkflow` in raw_record: `external` = employer's own site (link on the job page), otherwise the Jobs Go Public form. |
| Find a Job (Work Hub) | findajob/ | Links out: `/jobs/<id>/apply?applyMethod=WEBSITE` redirects to the employer's or agency's site. |
| Public bodies: Bank of England, Scottish Government | public_bodies/ | Oracle Recruiting Cloud candidate site (CX_1001 / CX_1). |
| Public bodies: FCA, Ofcom, ICO, National Archives | public_bodies/ | Workday (`<tenant>.wd3.myworkdayjobs.com`). |
| Public bodies: British Council | public_bodies/ | Eightfold career site (careers.britishcouncil.org). |
| Public bodies: BBC | public_bodies/ | SAP SuccessFactors career site (careers.bbc.co.uk). |
| Public bodies: NI Assembly | public_bodies/ | MHR iTrent (niassli.webitrent.com). |
| Not built: UKHSA, CMA, Ofgem, AI Security Institute, ONS | civilservice/ | Post on Civil Service Jobs (own form), already covered by civilservice/. |
````

### `gov_common.py`

````python
"""Small shared helpers for the government / public-sector connectors (built 25 Nov 2026):
nhsjobs, nhsscotland, jobsgopublic_full, public_bodies, scotgov, parliament ...

It only wraps common.py (init_db / save_job / is_known / export_csv) so every connector behaves the same way:
  - polite HTTP (honest User-Agent, a minimum delay between requests, retries with back-off, "blocked" detection)
  - one printed line per job:  [n/N] new|refreshed|seen  title | company
  - a final "Summary:" line, exit codes 0 ok / 1 some failures / 2 blocked
  - a job_order table holding the ids the site listed at the last COMPLETE run (the finder uses it to hide closed jobs)
"""
import html
import json
import re
import sqlite3
import sys
import time
from datetime import date, datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: E402

UNK = common.UNK
UA = "PersonalJobFinder/1.0 (personal job search; contact via site owner)"
BROWSER_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0.0.0 Safari/537.36 PersonalJobFinder/1.0")


class Blocked(Exception):
    pass


def txt(v, limit=None):
    ...  # rest of body not shown


def html_to_text(v, limit=None):
    ...  # rest of body not shown


def iso(v):
    ...  # rest of body not shown


class Http:
    ...  # rest of body not shown


class Run:
    """One connector run: DB, counters, printing, job_order, CSV, exit code."""

    def __init__(self, source, label, folder, db_name, csv_name, args):
        self.source, self.label, self.args = source, label, args
        self.folder = Path(folder)
        self.db_file = str(self.folder / db_name)
        self.csv_file = str(self.folder / csv_name)
        self.conn = common.init_db(self.db_file)
        self.conn.execute("CREATE TABLE IF NOT EXISTS job_order (job_id TEXT PRIMARY KEY, pos INTEGER NOT NULL)")
        self.conn.execute("CREATE TABLE IF NOT EXISTS runs (started TEXT, finished TEXT, complete INTEGER, "
                          "site_total INTEGER, seen INTEGER, new INTEGER, refreshed INTEGER, failed INTEGER, note TEXT)")
        self.conn.commit()
        self.started = datetime.now().isoformat(timespec="seconds")
        self.t0 = time.time()
        self.new = self.refreshed = self.seen = self.failed = 0
        self.order = []           # ids in site order, this run
        self.site_total = None
        self.n = 0

    # -- printing ------------------------------------------------------------------
    def total(self, n):
        self.site_total = n
        print(f"{n} matching jobs on {self.label}", flush=True)

    def known(self, job_id):
        return common.is_known(self.conn, self.source, str(job_id))

    def listed(self, job_id):
        """Record that the site lists this job (site order)."""
        self.order.append(str(job_id))

    def save(self, job, refresh=False, of=None):
        """job: dict with the 11 fields (missing ones become _unknown_); raw_record may be a dict."""
        self.n += 1
        jid = str(job["job_id"])
        was = refresh or self.known(jid)
        row = {k: job.get(k) for k in ("title", "company", "location", "salary", "description", "posted_date",
                                        "closing_date", "job_url", "apply_url")}
        row = {k: (UNK if v in (None, "") else v) for k, v in row.items()}
        raw = job.get("raw_record")
        row.update(job_id=jid, source=self.source,
                   raw_record=json.dumps(raw, ensure_ascii=False, default=str) if not isinstance(raw, str) else raw)
        common.save_job(self.conn, row)
        if was:
            self.refreshed += 1
        else:
            self.new += 1
        tag = "refreshed" if was else "new"
        print(f"[{self.n}/{of or self.site_total or '?'}] {tag} {row['title']} | {row['company']}", flush=True)

    def skip(self, title, company, of=None):
        self.n += 1
        self.seen += 1
        print(f"[{self.n}/{of or self.site_total or '?'}] stored {title} | {company}", flush=True)

    def fail(self, what, err):
        self.failed += 1
        print(f"  FAILED {what}: {err}", flush=True)

    # -- finish --------------------------------------------------------------------
    def finish(self, complete, blocked=False, note=""):
        if complete and self.order:
            (self.folder / "last_full_run.json").write_text(
                json.dumps({"date": date.today().isoformat(), "site_total": self.site_total}), encoding="utf-8")
            self.conn.execute("DELETE FROM job_order")
            self.conn.executemany("INSERT OR IGNORE INTO job_order VALUES (?, ?)",
                                  [(j, i) for i, j in enumerate(dict.fromkeys(self.order))])
        common.flush_seen(self.conn)
        self.conn.execute("INSERT INTO runs VALUES (?,?,?,?,?,?,?,?,?)",
                          (self.started, datetime.now().isoformat(timespec="seconds"), int(bool(complete)),
                           self.site_total, len(set(self.order)), self.new, self.refreshed, self.failed, note))
        self.conn.commit()
        rows = common.export_csv(self.conn, self.source, self.csv_file)
        stored = self.conn.execute("SELECT COUNT(*) FROM jobs WHERE source=?", (self.source,)).fetchone()[0]
        self.conn.close()
        mins = (time.time() - self.t0) / 60
        listed = len(set(self.order))
        print(f"Listed by the site this run: {listed}" + (f" of {self.site_total}" if self.site_total else "")
              + (" (complete run: live list saved)" if complete else " (partial run: live list not changed)"), flush=True)
        if note:
            print(note, flush=True)
        print(f"Summary: New jobs saved: {self.new}  Refreshed: {self.refreshed}  Already stored: {self.seen}  "
              f"Failed: {self.failed}  Stored in total: {stored}  CSV rows: {rows}  Time: {mins:.1f} min", flush=True)
        if blocked:
            return 2
        return 1 if self.failed else 0


def base_args(desc, min_delay, default_delay=None):
    import argparse
    p = argparse.ArgumentParser(description=desc)
    p.add_argument("--limit", type=int, default=0, help="stop after this many jobs (a test run; the live list is not changed)")
    p.add_argument("--delay", type=float, default=default_delay or min_delay,
                   help=f"seconds between requests (minimum {min_delay})")
    p.add_argument("--force", action="store_true", help="re-save jobs that are already stored")
    p.add_argument("--all", action="store_true", help="no questions (accepted for the dashboard; this script asks none)")
    return p
````

### `findajob/findajob.py`

````python
"""DWP Find a Job -> now "Work Hub" (www.jobs.service.gov.uk). Built 25 Nov 2026.

findajob.dwp.gov.uk now redirects to https://www.jobs.service.gov.uk/ (DWP's new "Work Hub"). Plain requests get
HTTP 403 (its firewall checks the browser), so this connector works inside a real Chrome:
  1. double-click open_chrome.command (Mac) / open_chrome.bat (Windows) in this folder: an ordinary Chrome with its own
     profile (chrome_profile_cdp) and --remote-debugging-port=9230;
  2. the script attaches with Playwright connect_over_cdp, opens its own tab on the site and asks that tab to fetch the
     search pages (fetch() inside the page, so the browser's own cookies and fingerprint are used). No login.

List route (found 25 Nov 2026):  /jobs/search?keywords=&sortOption=DATE&resultsPerPage=50&pageNumber=N
  50 jobs per page is the most the site serves (resultsPerPage=100 returns 50 cards but skips 100: never use it).
  The page says "Showing results a to b of TOTAL" (102,958 on 25 Nov 2026 = ~2,060 pages). No page limit was found
  (page 2,060 answered). Each card has: id, title, employer, place, salary, tags (on-site/hybrid/remote, contract,
  hours), the advert text and "Added on <date>". Measured: about 0.5 s per page + the delay.
  Descriptions are trimmed to --desc-chars (default 4000) to keep the database small (~300 MB for 100,000 jobs).

Usage:
  python findajob.py --limit 5
  python findajob.py --pages 100                    # a capped part (5,000 jobs)
  python findajob.py --start-page 101               # carry on (resumable: stored jobs are skipped)
  python findajob.py                                # everything (~2,060 pages, about 50 minutes at --delay 1)
"""
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gov_common as g  # noqa: E402

SOURCE, LABEL = "findajob", "Find a Job (Work Hub)"
HERE = Path(__file__).resolve().parent
BASE = "https://www.jobs.service.gov.uk"
SEARCH = "/jobs/search?keywords=&sortOption=DATE&resultsPerPage=50&pageNumber={}"
PER_PAGE = 50
MIN_DELAY = 0.5
CARD_SPLIT = 'data-testid="searchResultCard-'


def parse(h, desc_chars):
    flat = re.sub(r"<[^>]+>", "", h)
    m = re.search(r"Showing results ([\d,]+) to ([\d,]+) of ([\d,]+)", flat)
    total = int(m.group(3).replace(",", "")) if m else None
    jobs = []
    for chunk in h.split(CARD_SPLIT)[1:]:
        jid = re.match(r"([0-9a-f]+)", chunk)
        if not jid:
            continue
        jid = jid.group(1)
        title = re.search(r'data-testid="jobTitle-[0-9a-f]+"[^>]*>(.*?)</a>', chunk, re.S)
        emp = re.search(r'data-testid="searchResultCardEmployer">(.*?)</p>', chunk, re.S)
        company = place = ""
        if emp:
            spans = re.findall(r"<span[^>]*>(.*?)</span>", emp.group(1), re.S)
            company = spans[0] if spans else emp.group(1)
            place = spans[1].lstrip(" -") if len(spans) > 1 else ""
        sal = re.search(r'</p><p class="govuk-body govuk-!-font-weight-bold[^"]*">(.*?)</p>', chunk, re.S)
        tagblk = re.search(r'data-testid="searchResultsCardTags">(.*?)</p>', chunk, re.S)
        tags = [g.txt(t) for t in re.findall(r'<span class="govuk-tag[^"]*">(.*?)</span>', tagblk.group(1))] if tagblk else []
        desc = re.search(r'data-testid="searchResultCardJobDescription">(.*?)</p>', chunk, re.S)
        added = re.search(r"Added on ([0-9]{1,2} [A-Za-z]{3,9} [0-9]{4})", chunk)
        jobs.append({
            "job_id": jid, "title": g.txt(title.group(1) if title else None), "company": g.txt(company),
            "location": g.txt(place), "salary": g.txt(sal.group(1) if sal else None),
            "description": g.html_to_text(desc.group(1), desc_chars) if desc else g.UNK,
            "posted_date": g.iso(added.group(1)) if added else g.UNK, "closing_date": g.UNK,
            "job_url": f"{BASE}/jobs/{jid}", "apply_url": g.UNK,
            "raw_record": {"tags": tags, "added": added.group(1) if added else None},
        })
    return total, jobs


class Browser:
    def __init__(self, port):
        from playwright.sync_api import sync_playwright
        self.pw = sync_playwright().start()
        try:
            self.b = self.pw.chromium.connect_over_cdp(f"http://127.0.0.1:{port}", timeout=15000)
        except Exception:
            self.pw.stop()
            raise SystemExit(f"No Chrome on port {port}. Double-click open_chrome.command (Mac) / open_chrome.bat "
                             f"(Windows) in the findajob folder first, then run this again.")
        ctx = self.b.contexts[0] if self.b.contexts else self.b.new_context()
        self.page = ctx.new_page()
        self.page.goto(BASE + "/jobs", wait_until="domcontentloaded", timeout=60000)
        for _ in range(40):          # let any browser check finish
            if "jobs" in (self.page.title() or "").lower() or "work hub" in (self.page.title() or "").lower():
                break
            time.sleep(1.5)

    def get(self, path):
        st, h = self.page.evaluate(
            "async (u) => { const r = await fetch(u, {credentials: 'include'}); return [r.status, await r.text()]; }", path)
        if st in (401, 403, 429):
            raise g.Blocked(f"HTTP {st} for {path}")
        if st >= 400:
            raise RuntimeError(f"HTTP {st}")
        return h

    def close(self):
        try:
            self.page.close()      # only our own tab; the Chrome window stays open
        finally:
            self.pw.stop()


def main():
    p = g.base_args("Find a Job / Work Hub connector (needs open_chrome first)", MIN_DELAY, default_delay=1.0)
    p.add_argument("--pages", type=int, default=0)
    p.add_argument("--start-page", type=int, default=1)
    p.add_argument("--desc-chars", type=int, default=4000)
    p.add_argument("--cdp-port", type=int, default=9230)
    a = p.parse_args()
    delay = max(a.delay, MIN_DELAY)
    run = g.Run(SOURCE, LABEL, HERE, "findajob.sqlite", "findajob_jobs.csv", a)
    br = Browser(a.cdp_port)
    blocked = False
    page, read, last = a.start_page, 0, None
    total_pages = None
    try:
        while total_pages is None or page <= total_pages:
            t0 = time.time()
            try:
                h = br.get(SEARCH.format(page))
            except g.Blocked:
                raise
            except Exception as e:
                run.fail(f"page {page}", e)
                if run.failed >= 10:
                    break
                time.sleep(10)
                page += 1
                continue
            total, jobs = parse(h, a.desc_chars)
            read += 1
            if run.site_total is None and total:
                run.total(total)
                total_pages = -(-total // PER_PAGE)
            if not jobs:
                break
            for j in jobs:
                if j["job_id"] in run.order:
                    continue
                run.listed(j["job_id"])
                if run.known(j["job_id"]) and not a.force:
                    run.skip(j["title"], j["company"])
                else:
                    run.save(j)
                if a.limit and run.n >= a.limit:
                    break
            run.conn.commit()
            if a.limit and run.n >= a.limit:
                break
            if a.pages and read >= a.pages:
                break
            print(f"  page {page}/{total_pages} read in {time.time() - t0:.1f}s", flush=True)
            page += 1
            time.sleep(delay)
    except g.Blocked as e:
        print(f"BLOCKED: {e}", flush=True)
        blocked = True
    except KeyboardInterrupt:
        print("Stopped by user.", flush=True)
    finally:
        br.close()
    complete = (a.start_page == 1 and not a.limit and not a.pages and run.site_total
                and len(set(run.order)) >= 0.95 * run.site_total)
    print(f"Pages read: {read} (last page {page}); next start page for a resumed run: {page + 1}", flush=True)
    sys.exit(run.finish(bool(complete) and not blocked, blocked))


if __name__ == "__main__":
    main()
````

### `findajob/open_chrome.command`

````bash
#!/bin/bash
# Opens an ordinary Chrome for the Find a Job (Work Hub) connector: its own profile, remote debugging on port 9230.
cd "$(dirname "$0")"
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --remote-debugging-port=9230 --user-data-dir="$(pwd)/chrome_profile_cdp" --no-first-run --no-default-browser-check "https://www.jobs.service.gov.uk/jobs" >/dev/null 2>&1 &
echo "Chrome started on port 9230. Leave it open while findajob.py runs."
````

### `nhsjobs/nhsjobs.py`

````python
"""NHS Jobs (jobs.nhs.uk: NHS England and NHS Wales employers) connector. Built 25 Nov 2026.

Bulk route (found 25 Nov 2026, no login):  GET https://www.jobs.nhs.uk/api/v1/search_xml?limit=100&page=N
  -> XML <nhsJobs> with <totalResults>, <totalPages> and up to 100 <vacancyDetails> per page
     (id, reference, title, 150-character description teaser, employer, type, salary, closeDate, postDate, url, locations).
  limit above 100 is capped at 100. The whole list (~12,000 jobs) is ~120 requests: about 2-3 minutes.

Full descriptions (optional, --details): each advert page https://www.jobs.nhs.uk/candidate/jobadvert/<reference>
  is read for the text from "Job summary" to the employer contact block (contact names / emails are NOT stored), and
  the Apply button's link (NHS Jobs' own form, or the employer's own site / Trac). ~1 request per job, resumable:
  only jobs without a full description are opened.

Usage:
  python nhsjobs.py                  # whole list: new jobs saved, stored jobs get their closing date/salary updated
  python nhsjobs.py --limit 5        # test
  python nhsjobs.py --details        # list, then open advert pages still missing a full description
  python nhsjobs.py --details-only --limit 200
"""
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gov_common as g  # noqa: E402

SOURCE, LABEL = "nhsjobs", "NHS Jobs"
HERE = Path(__file__).resolve().parent
API = "https://www.jobs.nhs.uk/api/v1/search_xml"
ADVERT = "https://www.jobs.nhs.uk/candidate/jobadvert/{}"
MIN_DELAY = 0.5
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def parse_page(xml_text):
    root = ET.fromstring(xml_text)
    total = int(root.findtext("totalResults") or 0)
    pages = int(root.findtext("totalPages") or 0)
    items = []
    for v in root.findall("vacancyDetails"):
        d = {c.tag: (c.text or "").strip() for c in v if c.tag != "locations"}
        d["locations"] = [(x.text or "").strip() for x in v.findall("locations/location") if (x.text or "").strip()]
        items.append(d)
    return total, pages, items


def to_job(d):
    ref = d.get("reference") or d.get("id")
    salary = d.get("salary") or ""
    if d.get("type"):
        pass
    return {
        "job_id": ref, "title": g.txt(d.get("title")), "company": g.txt(d.get("employer")),
        "location": "; ".join(d["locations"]) or g.UNK, "salary": g.txt(salary),
        "description": g.txt(d.get("description")), "posted_date": g.iso(d.get("postDate")),
        "closing_date": g.iso(d.get("closeDate")),
        "job_url": ADVERT.format(ref), "apply_url": g.UNK,
        "raw_record": {"api": d, "details": False},
    }


def advert_details(http, ref):
    """Advert page -> (description, apply_url, apply_kind). Contact names/emails are cut off."""
    r = http.get(ADVERT.format(ref))
    h = r.text
    if "no longer active" in h or "This job is now closed" in h or "advert has closed" in h.lower():
        return None, None, "closed"
    m = re.search(r'id="apply[-a-z]*"[^>]*href="([^"]+)"', h) or re.search(r'href="([^"]+)"[^>]*id="apply[-a-z]*"', h)
    href = m.group(1).replace("&amp;", "&") if m else ""
    if href.startswith("/"):
        href = "https://www.jobs.nhs.uk" + href
    kind = ("NHS Jobs form" if "/candidate/application/" in href else
            "employer's own system (ats-direct-apply)" if "ats-direct-apply" in href else
            "external" if href else "none found")
    main = h[h.find('id="maincontent"'):]
    start = main.find("Job summary")
    main = main[start:] if start >= 0 else main
    for stop in ("Employer contact details", "Employer details", 'id="date_posted_heading"'):
        k = main.find(stop)
        if k > 0:
            main = main[:k]
            break
    text = g.html_to_text(main, limit=20000)
    text = EMAIL_RE.sub("[email removed]", text) if text != g.UNK else text
    return text, href or g.UNK, kind


def main():
    p = g.base_args("NHS Jobs connector (jobs.nhs.uk)", MIN_DELAY)
    p.add_argument("--details", action="store_true", help="after the list, open advert pages missing a full description")
    p.add_argument("--details-only", action="store_true", help="only open advert pages (no list download)")
    p.add_argument("--pages", type=int, default=0, help="read only this many list pages (100 jobs each)")
    p.add_argument("--sort", default="publicationDateDesc", help="list order (the default order is not stable between pages)")
    a = p.parse_args()
    http = g.Http(a.delay, MIN_DELAY)
    run = g.Run(SOURCE, LABEL, HERE, "nhsjobs.sqlite", "nhsjobs_jobs.csv", a)
    blocked, complete = False, False
    try:
        if not a.details_only:
            page, pages = 1, None
            while pages is None or page <= pages:
                r = http.get(API, params={"limit": 100, "page": page, "sort": a.sort})
                total, pages, items = parse_page(r.text)
                if page == 1:
                    run.total(total)
                for d in items:
                    job = to_job(d)
                    run.listed(job["job_id"])
                    if run.known(job["job_id"]) and not a.force:
                        run.conn.execute("UPDATE jobs SET closing_date=?, salary=? WHERE source=? AND job_id=?",
                                         (job["closing_date"], job["salary"], SOURCE, job["job_id"]))
                        run.skip(job["title"], job["company"])
                    else:
                        if run.known(job["job_id"]):   # --force: keep a full description read earlier
                            old = run.conn.execute("SELECT description, apply_url, raw_record FROM jobs WHERE source=? AND job_id=?",
                                                   (SOURCE, job["job_id"])).fetchone()
                            if old and '"details": true' in (old[2] or ""):
                                job["description"], job["apply_url"] = old[0], old[1]
                                job["raw_record"]["details"] = True
                        run.save(job)
                    if a.limit and run.n >= a.limit:
                        break
                run.conn.commit()
                if a.limit and run.n >= a.limit:
                    break
                if a.pages and page >= a.pages:
                    break
                page += 1
            else:
                complete = True
            if pages is not None and page > pages:
                complete = True
        if a.details or a.details_only:
            todo = [r[0] for r in run.conn.execute(
                "SELECT job_id FROM jobs WHERE source=? AND raw_record NOT LIKE '%\"details\": true%' ORDER BY rowid DESC", (SOURCE,))]
            live = set(run.order) or {r[0] for r in run.conn.execute("SELECT job_id FROM job_order")}
            if live:
                todo = [j for j in todo if j in live]
            if a.limit and a.details_only:
                todo = todo[:a.limit]
            print(f"Advert pages to read: {len(todo)}", flush=True)
            for i, ref in enumerate(todo, 1):
                try:
                    desc, apply_url, kind = advert_details(http, ref)
                except g.Blocked:
                    raise
                except Exception as e:  # one bad page never stops the run
                    run.fail(ref, e)
                    continue
                row = run.conn.execute("SELECT title, company, raw_record FROM jobs WHERE source=? AND job_id=?", (SOURCE, ref)).fetchone()
                import json
                raw = json.loads(row[2] or "{}")
                raw["details"] = True
                raw["apply_kind"] = kind
                if desc:
                    run.conn.execute("UPDATE jobs SET description=?, apply_url=?, raw_record=? WHERE source=? AND job_id=?",
                                     (desc, apply_url, json.dumps(raw, ensure_ascii=False), SOURCE, ref))
                else:
                    run.conn.execute("UPDATE jobs SET raw_record=? WHERE source=? AND job_id=?",
                                     (json.dumps(raw, ensure_ascii=False), SOURCE, ref))
                run.conn.commit()
                print(f"[{i}/{len(todo)}] details {row[0]} | {row[1]} ({kind})", flush=True)
    except g.Blocked as e:
        print(f"BLOCKED: {e}", flush=True)
        blocked = True
    except KeyboardInterrupt:
        print("Stopped by user.", flush=True)
    if a.limit or a.pages or not run.site_total or len(set(run.order)) < 0.95 * run.site_total:
        complete = False   # a run that saw under 95% of the site's count never changes the live list
    sys.exit(run.finish(complete and not blocked, blocked))


if __name__ == "__main__":
    main()
````

### `nhsscotland/nhsscotland.py`

````python
"""NHS Scotland Jobs (apply.jobs.scot.nhs.uk, the JobTrain portal for all NHS Scotland health boards). Built 25 Nov 2026.

Bulk route (found 25 Nov 2026, no login): the search page loads its result cards from
    GET https://apply.jobs.scot.nhs.uk/Home/_JobCard?Skip=<n>
12 cards per call, plus a hidden field totalMatchRecords (the site's own count). ~840 jobs = ~70 requests (~2 min).
Each card has: title, job reference, salary, closing date, job family, location, employment type, hours, live date,
employer (NHS board), department and the JobDetail link.

Descriptions (optional, --details): https://apply.jobs.scot.nhs.uk/Job/JobDetail?JobId=<id>, 1 request per job.

Usage:  python nhsscotland.py [--limit 5] [--details] [--details-only] [--delay 1]
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gov_common as g  # noqa: E402

SOURCE, LABEL = "nhsscotland", "NHS Scotland Jobs"
HERE = Path(__file__).resolve().parent
BASE = "https://apply.jobs.scot.nhs.uk"
CARDS = BASE + "/Home/_JobCard"
DETAIL = BASE + "/Job/JobDetail?JobId={}"
MIN_DELAY = 1.0
PAGE = 12
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE_RE = re.compile(r"(?:\+44\s?|\b0)\d[\d\s]{8,12}\d")


def parse_cards(h):
    total = re.search(r'id="totalMatchRecords"\s+value="(\d+)"', h)
    total = int(total.group(1)) if total else None
    links = [m for m in re.finditer(r'href="/Job/JobDetail\?JobId=(\d+)"', h)]
    jobs, seen = [], set()
    # split the fragment at each JobDetail link's card: take text from one link to the next
    bounds = [m.start() for m in links] + [len(h)]
    starts = []
    for i, m in enumerate(links):
        if m.group(1) in seen:
            continue
        seen.add(m.group(1))
        starts.append((m.group(1), i))
    # cards: the link (title) comes first inside each card; fields follow until the next card
    card_re = re.compile(r'<div[^>]+class="[^"]*\bjob-card\b', re.I)
    card_pos = [m.start() for m in card_re.finditer(h)]
    if not card_pos:
        card_pos = bounds[:-1]
    card_pos.append(len(h))
    for i in range(len(card_pos) - 1):
        chunk = h[card_pos[i]:card_pos[i + 1]]
        m = re.search(r'JobDetail\?JobId=(\d+)', chunk)
        if not m:
            continue
        t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " | ", chunk))
        t = t.replace("&nbsp;", " ")
        parts = [x.strip() for x in t.split("|") if x.strip() and x.strip() not in ("&nbsp;",)]
        fields = {}
        for k in range(len(parts) - 1):
            if parts[k].endswith(":"):
                fields.setdefault(parts[k][:-1], parts[k + 1])
        flags = {"New", "Closing Soon", "More..", "Save", "Saved"}
        tm = re.search(r'data-testid="a-job-detail-([^"]+)"', chunk)
        title = g.common.clean(tm.group(1)) if tm else next((p for p in parts if p not in flags and not p.endswith(":") and len(p) > 2), g.UNK)
        jobs.append({"id": m.group(1), "title": title, "fields": fields})
    return total, jobs


def to_job(c):
    f = c["fields"]
    return {
        "job_id": c["id"], "title": g.txt(c["title"]),
        "company": g.txt(f.get("Employer (NHS Board)") or f.get("Employer")),
        "location": g.txt(f.get("Location")), "salary": g.txt(f.get("Salary")),
        "description": g.UNK, "posted_date": g.iso(f.get("Live date")), "closing_date": g.iso(f.get("Closing date")),
        "job_url": DETAIL.format(c["id"]), "apply_url": g.UNK,
        "raw_record": {"card": f, "details": False},
    }


def details(http, jid):
    """Job page -> (description from the 'Job Advert' block, apply link). The apply link is JobTrain's own form."""
    h = http.get(DETAIL.format(jid)).text
    m = re.search(r'href="(/DecideInternalExternal/[^"]+)"', h)
    apply_url = BASE + m.group(1).replace("&amp;", "&") if m else g.UNK
    k = h.find('class="job-advert__media-rich')
    body = h[k:] if k >= 0 else h[h.find('id="jobDetailsPage"'):]
    for stop in ('class="job-advert__links', 'data-testid="div-bottom-job-apply-button"'):
        e = body.find(stop)
        if e > 0:
            body = body[:e]
            break
    body = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", "", "<div " + body)
    text = g.html_to_text(body, limit=20000)
    if text != g.UNK:
        text = PHONE_RE.sub("[phone removed]", EMAIL_RE.sub("[email removed]", text))
    return text, apply_url


def main():
    p = g.base_args("NHS Scotland Jobs connector", MIN_DELAY)
    p.add_argument("--details", action="store_true")
    p.add_argument("--details-only", action="store_true")
    a = p.parse_args()
    http = g.Http(a.delay, MIN_DELAY)
    run = g.Run(SOURCE, LABEL, HERE, "nhsscotland.sqlite", "nhsscotland_jobs.csv", a)
    blocked = complete = False
    try:
        if not a.details_only:
            skip, total, empty = 0, None, 0
            while total is None or skip < total:
                h = http.get(CARDS, params={"Skip": skip}).text
                t, cards = parse_cards(h)
                if total is None:
                    total = t or 0
                    run.total(total)
                if not cards:
                    empty += 1
                    if empty >= 2:
                        break
                for c in cards:
                    job = to_job(c)
                    if job["job_id"] in run.order:
                        continue
                    run.listed(job["job_id"])
                    if run.known(job["job_id"]) and not a.force:
                        run.conn.execute("UPDATE jobs SET closing_date=? WHERE source=? AND job_id=?",
                                         (job["closing_date"], SOURCE, job["job_id"]))
                        run.skip(job["title"], job["company"])
                    else:
                        run.save(job)
                    if a.limit and run.n >= a.limit:
                        break
                run.conn.commit()
                if a.limit and run.n >= a.limit:
                    break
                skip += PAGE
            complete = not a.limit and total is not None and len(set(run.order)) >= 0.9 * total
        if a.details or a.details_only:
            todo = [r[0] for r in run.conn.execute(
                "SELECT job_id FROM jobs WHERE source=? AND raw_record LIKE '%\"details\": false%' ORDER BY rowid", (SOURCE,))]
            if a.limit and a.details_only:
                todo = todo[:a.limit]
            print(f"Job pages to read: {len(todo)}", flush=True)
            for i, jid in enumerate(todo, 1):
                try:
                    desc, apply_url = details(http, jid)
                except g.Blocked:
                    raise
                except Exception as e:
                    run.fail(jid, e)
                    continue
                row = run.conn.execute("SELECT title, company, raw_record FROM jobs WHERE source=? AND job_id=?", (SOURCE, jid)).fetchone()
                raw = json.loads(row[2] or "{}")
                raw["details"] = True
                run.conn.execute("UPDATE jobs SET description=?, apply_url=?, raw_record=? WHERE source=? AND job_id=?",
                                 (desc, apply_url, json.dumps(raw, ensure_ascii=False), SOURCE, jid))
                run.conn.commit()
                print(f"[{i}/{len(todo)}] details {row[0]} | {row[1]}", flush=True)
    except g.Blocked as e:
        print(f"BLOCKED: {e}", flush=True)
        blocked = True
    except KeyboardInterrupt:
        print("Stopped by user.", flush=True)
    sys.exit(run.finish(complete and not blocked, blocked))


if __name__ == "__main__":
    main()
````

### `jobsgopublic/jobsgopublic_full.py`

````python
"""Jobs Go Public (jobsgopublic.com; councils, housing, charities, schools, NHS) - bulk list connector. Built 25 Nov 2026.

A new copy next to the Arena script jobsgopublic.py (left unchanged). Same database (jobsgopublic.sqlite, source
'jobsgopublic', job_id = the number at the end of the job URL), so jobs stored by either script are shared.

Why a copy: jobsgopublic.py parses the HTML cards with a 2 s minimum delay and its list mode was never run in full.
This one reads the page's embedded Next.js data (__NEXT_DATA__ -> props.pageProps.data.jobs): the site's own count
(result_count), and 10 jobs per page with organisation, location, salary range, published and expiry dates, field,
remote option and whether you apply on the site or externally (applicationWorkflow).
Pages: https://www.jobsgopublic.com/jobs?page=N (N = 1, 2, ...; page size is fixed at 10 by the site).
~10,400 jobs = ~1,045 requests at ~1.8 s each + delay: about 45-50 minutes for the whole list.

Descriptions (optional, --details): the job page's JobPosting JSON-LD, 1 request per job (10,000+ jobs = ~6 hours).

Usage:  python jobsgopublic_full.py [--limit 5] [--pages 3] [--start-page 1] [--details] [--details-only] [--delay 1]
Resumable: --start-page N continues a list run (the live list is only saved by a run that read every page).
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gov_common as g  # noqa: E402

SOURCE, LABEL = "jobsgopublic", "Jobs Go Public"
HERE = Path(__file__).resolve().parent
BASE = "https://www.jobsgopublic.com"
MIN_DELAY = 1.0
ND_RE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
LD_RE = re.compile(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.S)


def page_jobs(html):
    m = ND_RE.search(html)
    if not m:
        raise ValueError("no __NEXT_DATA__ on the page (layout changed or blocked)")
    d = json.loads(m.group(1))["props"]["pageProps"]["data"]["jobs"]
    return d.get("result_count"), d.get("pages") or []


def salary(j):
    s = j.get("salaryRangeFree") or {}
    lo, hi = s.get("minSalary"), s.get("maxSalary")
    try:
        lo, hi = float(lo or 0), float(hi or 0)
    except ValueError:
        lo = hi = 0
    text = g.common.money(lo, hi)
    if text and s.get("salaryUnit") and s["salaryUnit"] != "YEAR":
        text += f" per {s['salaryUnit'].lower()}"
    if not text and j.get("salaryRange"):
        text = ", ".join(str(x.get("label", x)) if isinstance(x, dict) else str(x) for x in j["salaryRange"])
    return text or g.UNK


def to_job(j):
    path = (j.get("url") or {}).get("path") or j.get("urlNoPrefix") or ""
    org = j.get("organization") or (j.get("organizationProfile") or {}).get("name")
    return {
        "job_id": str(j["id"]), "title": g.txt(j.get("title")), "company": g.txt(org),
        "location": g.txt(j.get("location_full") or ", ".join(j.get("address") or [])),
        "salary": salary(j), "description": g.UNK,
        "posted_date": g.iso(j.get("published")), "closing_date": g.iso(j.get("expiration")),
        "job_url": BASE + path if path else g.UNK,
        "apply_url": j.get("linkUrl") or g.UNK,
        "raw_record": {"list": {k: j.get(k) for k in ("id", "occupationalField", "remoteOptions", "applicationWorkflow",
                                                       "address", "location_full", "salaryRangeFree", "linkUrl",
                                                       "published", "expiration", "isFeatured", "isTopJob")},
                       "details": False},
    }


def details(http, url):
    h = http.get(url).text
    for block in LD_RE.findall(h):
        try:
            d = json.loads(block)
        except ValueError:
            continue
        for item in (d if isinstance(d, list) else d.get("@graph", [d])):
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return g.html_to_text(g.common.html.unescape(item.get("description") or ""), limit=20000)
    return g.UNK


def main():
    p = g.base_args("Jobs Go Public bulk connector", MIN_DELAY)
    p.add_argument("--pages", type=int, default=0)
    p.add_argument("--start-page", type=int, default=1)
    p.add_argument("--details", action="store_true")
    p.add_argument("--details-only", action="store_true")
    a = p.parse_args()
    http = g.Http(a.delay, MIN_DELAY)
    run = g.Run(SOURCE, LABEL, HERE, "jobsgopublic.sqlite", "jobsgopublic_jobs.csv", a)
    blocked = complete = False
    try:
        if not a.details_only:
            page, empty, read = a.start_page, 0, 0
            while True:
                url = BASE + "/jobs" + ("" if page == 1 else f"?page={page}")
                try:
                    total, items = page_jobs(http.get(url).text)
                except g.Blocked:
                    raise
                except Exception as e:
                    run.fail(f"page {page}", e)
                    if run.failed > 10:
                        break
                    page += 1
                    continue
                read += 1
                if run.site_total is None and total:
                    run.total(total)
                fresh = [j for j in items if str(j["id"]) not in run.order]
                if not items:
                    empty += 1
                    if empty >= 2:
                        break
                for j in fresh:
                    job = to_job(j)
                    run.listed(job["job_id"])
                    if run.known(job["job_id"]) and not a.force:
                        run.conn.execute("UPDATE jobs SET closing_date=? WHERE source=? AND job_id=?",
                                         (job["closing_date"], SOURCE, job["job_id"]))
                        run.skip(job["title"], job["company"])
                    else:
                        run.save(job)
                    if a.limit and run.n >= a.limit:
                        break
                run.conn.commit()
                if a.limit and run.n >= a.limit:
                    break
                if a.pages and read >= a.pages:
                    break
                if run.site_total and page * 10 >= run.site_total + 20:
                    break
                page += 1
            complete = (a.start_page == 1 and not a.limit and not a.pages and run.site_total
                        and len(set(run.order)) >= 0.95 * run.site_total)
        if a.details or a.details_only:
            todo = run.conn.execute("SELECT job_id, job_url, title, company, raw_record FROM jobs WHERE source=? "
                                    "AND (description IS NULL OR description='_unknown_') ORDER BY rowid DESC", (SOURCE,)).fetchall()
            if a.limit and a.details_only:
                todo = todo[:a.limit]
            print(f"Job pages to read: {len(todo)}", flush=True)
            for i, (jid, url, title, company, raw) in enumerate(todo, 1):
                if not url or url == g.UNK:
                    continue
                try:
                    desc = details(http, url)
                except g.Blocked:
                    raise
                except Exception as e:
                    run.fail(jid, e)
                    continue
                run.conn.execute("UPDATE jobs SET description=? WHERE source=? AND job_id=?", (desc, SOURCE, jid))
                run.conn.commit()
                print(f"[{i}/{len(todo)}] details {title} | {company}", flush=True)
    except g.Blocked as e:
        print(f"BLOCKED: {e}", flush=True)
        blocked = True
    except KeyboardInterrupt:
        print("Stopped by user.", flush=True)
    sys.exit(run.finish(bool(complete) and not blocked, blocked))


if __name__ == "__main__":
    main()
````

### `public_bodies/public_bodies.py`

````python
"""Public bodies, regulators and devolved/parliamentary employers NOT on Civil Service Jobs - one connector, many
employers. Built 25 Nov 2026.

Each employer is one line in employers.json: name, platform and the platform's settings. Every employer is read on
its own: one failing (blocked, layout changed) is reported and the rest carry on.

Platforms (each uses the platform's own public job list, no login):
  workday      POST https://<tenant>.<wd>.myworkdayjobs.com/wday/cxs/<tenant>/<site>/jobs  (20 per call) and, for new
               jobs only, GET .../<externalPath> for the description, posted date and locations.
  eightfold    GET https://<host>/api/pcsx/search?domain=<domain>&start=N  (10 per call), and
               /api/pcsx/position_details?position_id=<id>&domain=<domain> for new jobs.
  sf_sitemap   SAP SuccessFactors career site: GET https://<host>/sitemap.xml lists every job page; new job pages are
               read for title, requisition id, closing date, location and description.
  tribepad     GET https://<host>/jobs/vacancies?page=N (cards), job page for new jobs.
  webitrent    MHR iTrent e-recruitment: the "all vacancies" page (one page), job page for new jobs.

job_id = "<employer key>:<the platform's id>", company = the employer's name from employers.json.
The live list (job_order) holds the jobs seen in this run for every employer that was read without errors, plus the
previous live jobs of employers that failed this time (so one failure never hides an employer's jobs).

Usage:
  python public_bodies.py                     # every employer in employers.json
  python public_bodies.py --only fca,ofcom    # some employers
  python public_bodies.py --limit 5           # test: 5 jobs in total
  python public_bodies.py --list              # show the employers and platforms
"""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import gov_common as g  # noqa: E402

SOURCE, LABEL = "public_bodies", "Public bodies"
HERE = Path(__file__).resolve().parent
CONFIG = HERE / "employers.json"
MIN_DELAY = 1.0
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def scrub(text):
    return EMAIL_RE.sub("[email removed]", text) if text and text != g.UNK else text


class Stop(Exception):
    pass


# ----------------------------------------------------------------------------------------------- platforms
def workday(http, emp, run, want):
    t, wd, site = emp["tenant"], emp["wd"], emp["site"]
    host = f"https://{t}.{wd}.myworkdayjobs.com"
    base = f"{host}/wday/cxs/{t}/{site}"
    offset, total, out = 0, None, []
    while total is None or offset < total:
        d = http.get(base + "/jobs", method="POST", json={"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": ""},
                     headers={"Content-Type": "application/json", "Accept": "application/json"}).json()
        if total is None:
            total = d.get("total") or 0
        posts = d.get("jobPostings") or []
        if not posts:
            break
        for p in posts:
            jid = (p.get("bulletFields") or [p["externalPath"].rsplit("_", 1)[-1]])[-1]
            url = f"{host}/en-GB/{site}{p['externalPath']}"
            job = {"job_id": jid, "title": p.get("title"), "location": p.get("locationsText"), "job_url": url,
                   "apply_url": url, "raw_record": {"list": p}}
            if want(jid):
                info = http.get(base + p["externalPath"], headers={"Accept": "application/json"}).json().get("jobPostingInfo") or {}
                locs = [info.get("location")] + [x for x in (info.get("additionalLocations") or []) if isinstance(x, str)]
                job.update(description=g.html_to_text(info.get("jobDescription"), 20000),
                           posted_date=g.iso(info.get("startDate")), closing_date=g.iso(info.get("endDate")),
                           location="; ".join(x for x in locs if x) or p.get("locationsText"),
                           job_url=info.get("externalUrl") or url, apply_url=info.get("externalUrl") or url)
                job["raw_record"]["detail"] = {k: info.get(k) for k in ("timeType", "jobReqId", "startDate", "endDate",
                                                                         "country", "remoteType")}
            out.append(job)
        offset += 20
    return total, out


def eightfold(http, emp, run, want):
        d = http.get(f"https://{host}/api/pcsx/search", params={"domain": dom, "start": start, "sort_by": "timestamp"}).json()["data"]
            url = f"https://{host}{p.get('positionUrl') or ''}"
                det = http.get(f"https://{host}/api/pcsx/position_details",
    ...  # rest of body not shown


def sf_sitemap(http, emp, run, want):
    xml = http.get(f"https://{host}/sitemap.xml").text
        url = f"https://{host}/job/x/{jid}/"          # the site redirects an id-only path to the job page
            r = http.get(url)
    ...  # rest of body not shown


def tribepad(http, emp, run, want):
        h = http.get(f"https://{host}/jobs/vacancies", params={"page": page}).text
            url = urljoin(f"https://{host}/", m.group(1)) if m else f"https://{host}/jobs/vacancy/{jid}/description/"
                d = http.get(url).text
    ...  # rest of body not shown


def webitrent(http, emp, run, want):
    h = http.get(url).text
    ...  # rest of body not shown


def oracle(http, emp, run, want):
    api = f"https://{host}/hcmRestApi/resources/latest"
        item = (http.get(q, headers={"Accept": "application/json"}).json().get("items") or [{}])[0]
            url = f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{jid}"
                d = (http.get(dq, headers={"Accept": "application/json"}).json().get("items") or [{}])[0]
    ...  # rest of body not shown


PLATFORMS = {"workday": workday, "eightfold": eightfold, "sf_sitemap": sf_sitemap, "tribepad": tribepad,
             "webitrent": webitrent, "oracle": oracle}


def main():
    p = g.base_args("Public bodies connector (one script, many employers)", MIN_DELAY)
    p.add_argument("--only", default="", help="comma-separated employer keys from employers.json")
    p.add_argument("--list", action="store_true", help="show the employers and stop")
    a = p.parse_args()
    emps = [e for e in json.loads(CONFIG.read_text(encoding="utf-8"))["employers"] if e.get("enabled", True)]
    if a.list:
        for e in emps:
            print(f"{e['key']:<22} {e['platform']:<11} {e['name']}")
        return
    if a.only:
        keys = {k.strip() for k in a.only.split(",")}
        emps = [e for e in emps if e["key"] in keys]
    http = g.Http(a.delay, MIN_DELAY)
    run = g.Run(SOURCE, LABEL, HERE, "public_bodies.sqlite", "public_bodies_jobs.csv", a)
    run.conn.execute("CREATE TABLE IF NOT EXISTS employer_runs (key TEXT, name TEXT, platform TEXT, day TEXT, "
                     "site_total INTEGER, listed INTEGER, new INTEGER, status TEXT)")
    blocked_any, failed_emps, grand = False, [], 0
    for e in emps:
        if a.limit and run.n >= a.limit:
            break
        key, name = e["key"], e["name"]
        new_before = run.new

        budget = {"left": (a.limit - run.n) if a.limit else None}

        def want(pid, key=key, budget=budget):
            """True = open this job's detail page (new job, or --force). A --limit test opens no more than the limit."""
            jid = f"{key}:{pid}"
            if not (a.force or not run.known(jid)):
                return False
            if budget["left"] is not None:
                if budget["left"] <= 0:
                    return False
                budget["left"] -= 1
            return True

        print(f"--- {name} ({e['platform']})", flush=True)
        try:
            total, jobs = PLATFORMS[e["platform"]](http, e, run, want)
        except g.Blocked as ex:
            print(f"  BLOCKED: {ex}", flush=True)
            blocked_any = True
            failed_emps.append(key)
            run.conn.execute("INSERT INTO employer_runs VALUES (?,?,?,?,?,?,?,?)",
                             (key, name, e["platform"], datetime.now().date().isoformat(), None, 0, 0, f"blocked: {ex}"))
            continue
        except Exception as ex:  # one employer never stops the others
            run.fail(name, f"{type(ex).__name__}: {ex}")
            failed_emps.append(key)
            run.conn.execute("INSERT INTO employer_runs VALUES (?,?,?,?,?,?,?,?)",
                             (key, name, e["platform"], datetime.now().date().isoformat(), None, 0, 0, f"error: {ex}"))
            continue
        grand += total or 0
        print(f"  {name}: {total} jobs listed by the site", flush=True)
        for j in jobs:
            jid = f"{key}:{j['job_id']}"
            run.listed(jid)
            if run.known(jid) and not a.force:
                run.skip(g.txt(j.get("title")), name, of=total)
                continue
            j = dict(j, job_id=jid, company=name, title=g.txt(j.get("title")), location=g.txt(j.get("location")),
                     salary=g.txt(j.get("salary")))
            j["raw_record"] = dict(j.get("raw_record") or {}, employer=key, platform=e["platform"])
            run.save(j, of=total)
            if a.limit and run.n >= a.limit:
                break
        run.conn.execute("INSERT INTO employer_runs VALUES (?,?,?,?,?,?,?,?)",
                         (key, name, e["platform"], datetime.now().date().isoformat(), total, len(jobs),
                          run.new - new_before, "ok"))
        run.conn.commit()
    run.total(grand)
    complete = not a.limit and not a.only
    if complete and failed_emps:
        # keep the previous live jobs of the employers that failed this time
        for (jid,) in run.conn.execute("SELECT job_id FROM job_order").fetchall():
            if jid.split(":", 1)[0] in failed_emps:
                run.listed(jid)
    note = f"Employers that failed this run: {', '.join(failed_emps)}" if failed_emps else ""
    code = run.finish(complete, blocked=False, note=note)
    sys.exit(code if not (blocked_any and code == 0) else 1)


if __name__ == "__main__":
    main()
````

### `public_bodies/employers.json`

````json
{
 "_note": "One line per employer. platform = workday | eightfold | sf_sitemap | tribepad | webitrent | oracle. enabled:false = found but not working yet (see note). Checked 25 Nov 2026.",
 "employers": [
  {
   "key": "boe",
   "name": "Bank of England",
   "platform": "oracle",
   "host": "eoff.fa.em1.ukg.oraclecloud.com",
   "site": "CX_1001",
   "note": "includes the PRA (part of the Bank)"
  },
  {
   "key": "fca",
   "name": "Financial Conduct Authority",
   "platform": "workday",
   "tenant": "fca",
   "wd": "wd3",
   "site": "FCA_Careers"
  },
  {
   "key": "ofcom",
   "name": "Ofcom",
   "platform": "workday",
   "tenant": "ofcom",
   "wd": "wd3",
   "site": "Ofcom_Careers"
  },
  {
   "key": "ico",
   "name": "Information Commissioner's Office",
   "platform": "workday",
   "tenant": "ico",
   "wd": "wd3",
   "site": "ICO"
  },
  {
   "key": "nationalarchives",
   "name": "The National Archives",
   "platform": "workday",
   "tenant": "nationalarchives",
   "wd": "wd3",
   "site": "Careers"
  },
  {
   "key": "britishcouncil",
   "name": "British Council",
   "platform": "eightfold",
   "host": "careers.britishcouncil.org",
   "domain": "britishcouncil.org",
   "note": "worldwide list; about a quarter UK"
  },
  {
   "key": "bbc",
   "name": "BBC",
   "platform": "sf_sitemap",
   "host": "careers.bbc.co.uk"
  },
  {
   "key": "scotgov",
   "name": "Scottish Government",
   "platform": "oracle",
   "host": "fa-evxn-saasfaukgovprod1.fa.ocs.oraclecloud.com",
   "site": "CX_1",
   "note": "jobs.gov.scot; also public appointments to Scottish public bodies"
  },
  {
   "key": "niassembly",
   "name": "Northern Ireland Assembly",
   "platform": "webitrent",
   "list_url": "https://niassli.webitrent.com/niassli_webrecruitment/wrd/run/ETREC106gf.display_srch_all?WVID=74798304mQ"
  },
  {
   "key": "metoffice",
   "name": "Met Office",
   "platform": "tribepad",
   "host": "careershub.metoffice.gov.uk",
   "enabled": false,
   "note": "TribePad careers hub; job list URL not found yet (careershub.metoffice.gov.uk/members/...)"
  }
 ]
}
````

### `policy_orgs/runner.py`

````python
"""Shared run loop for the "many organisations, one database" sources (policy_orgs, intl_orgs).

Each organisation is read on its own: one that fails (blocked, page changed, feed gone) is reported and skipped, and
the others carry on. Jobs are saved with common.save_job under job_id "<org key>:<the feed's own id>".

Extra tables in the source's sqlite:
  org_runs(run_at, org, platform, listed, new, error)   one row per organisation per run
  job_order(job_id, pos)                                 every job listed at the last FULL run (all organisations,
                                                         no --limit/--org); the finder hides stored jobs not in it
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import common  # noqa: E402
import feeds   # noqa: E402

UNK = common.UNK
MIN_DELAY = 1.0


class Known(set):
    ...  # rest of body not shown


def org_key(name):
    return "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-").replace("--", "-")


def keep_old(conn, source, job):
    ...  # rest of body not shown


def to_row(source, org, j):
    raw = {"org": org["name"], "platform": org["platform"], "slug": org["slug"], "item": j["raw"]}
    return {
        "job_id": f"{org_key(org['name'])}:{j['id']}", "source": source,
        "title": j["title"] or UNK, "company": j.get("company") or org.get("company") or org["name"],
        "location": j["location"] or org.get("location") or UNK, "salary": j["salary"] or UNK,
        "description": j["description"] or UNK, "posted_date": j["posted"] or UNK, "closing_date": j["closing"] or UNK,
        "job_url": j["url"] or UNK, "apply_url": j["apply_url"] or UNK,
        "raw_record": json.dumps(raw, ensure_ascii=False, default=str),
    }


def parse_args(label, argv=None):
    p = argparse.ArgumentParser(description=f"Collect every job from the {label} list of organisations.")
    p.add_argument("--limit", type=int, default=0, help="stop after saving this many jobs (a test run; closes nothing)")
    p.add_argument("--delay", type=float, default=MIN_DELAY, help=f"seconds between requests (minimum {MIN_DELAY})")
    p.add_argument("--org", action="append", default=[], help="only organisations whose name contains this (repeatable)")
    p.add_argument("--list", action="store_true", help="list the organisations and their feeds, then stop")
    p.add_argument("--chrome", nargs="?", const="http://127.0.0.1:9235", default=None,
                   help="read pages that block plain requests through a Chrome opened with open_chrome.command (port 9235)")
    p.add_argument("--all", action="store_true", help="no questions (accepted for the dashboard; this script never asks)")
    a = p.parse_args(argv)
    if a.delay < MIN_DELAY:
        p.error(f"--delay must be at least {MIN_DELAY}")
    return a


def run(source, label, orgs, db_file, csv_file, argv=None, custom=None):
    """custom: {platform name: function(org, delay, known) -> list of feeds.J dicts} for site-specific readers."""
    a = parse_args(label, argv)
    custom = custom or {}
    if a.list:
        for o in orgs:
            print(f"{o['name']:45} {o['platform']:15} {o['slug']}")
        print(f"{len(orgs)} organisations")
        return 0
    chosen = [o for o in orgs if not a.org or any(s.lower() in o["name"].lower() for s in a.org)]
    if not chosen:
        print("No organisation matches --org.")
        return 1
    full = not a.org and not a.limit
    if a.chrome:
        feeds.CDP["url"] = a.chrome
    else:
        chosen = [o for o in chosen if not o.get("chrome_only")] if not a.org else chosen
        skipped = [o["name"] for o in orgs if o.get("chrome_only") and o not in chosen]
        if skipped and not a.org:
            print(f"Skipping {len(skipped)} organisations whose pages need a real Chrome (run with --chrome): {', '.join(skipped)}", flush=True)
    conn = common.init_db(db_file)
    conn.execute("CREATE TABLE IF NOT EXISTS org_runs (run_at TEXT, org TEXT, platform TEXT, listed INTEGER, new INTEGER, error TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS job_order (job_id TEXT PRIMARY KEY, pos INTEGER)")
    conn.commit()
    run_at = datetime.now().isoformat(timespec="seconds")
    new = refreshed = saved = listed_total = 0
    failed, blocked, order = [], [], []
    print(f"{label}: {len(chosen)} organisations to read" + (" (full run)" if full else ""), flush=True)
    for oi, org in enumerate(chosen, 1):
        key = org_key(org["name"])
        known = Known(r[0].split(":", 1)[1] for r in conn.execute("SELECT job_id FROM jobs WHERE source=? AND job_id LIKE ?", (source, key + ":%")))
        if a.limit:
            Known.budget = max(0, a.limit - saved)
        print(f"--- org {oi}/{len(chosen)}: {org['name']} ({org['platform']})", flush=True)
        err, jobs = "", []
        try:
            if org["platform"] in custom:
                jobs = custom[org["platform"]](org, a.delay, known)
            else:
                jobs = feeds.read(org["platform"], org["slug"], a.delay, known, org.get("opts"))
        except feeds.Blocked as e:
            err = f"blocked: {e}"
            blocked.append(org["name"])
        except Exception as e:   # one organisation never stops the others
            err = f"{type(e).__name__}: {str(e)[:200]}"
            failed.append(org["name"])
        if err:
            print(f"    FAILED {org['name']}: {err}", flush=True)
        n_org = new_org = 0
        seen = set()
        for j in jobs:
            if not j["title"] or j["id"] in seen:
                continue
            seen.add(j["id"])
            row = to_row(source, org, j)
            order.append(row["job_id"])
            n_org += 1
            if a.limit and saved >= a.limit:
                continue
            existed = keep_old(conn, source, row)
            common.save_job(conn, row)
            saved += 1
            if existed:
                refreshed += 1
            else:
                new += 1
                new_org += 1
            print(f"[{saved}/{a.limit or '?'}] {'refreshed' if existed else 'new'} {row['title'][:90]} | {row['company']} | {row['location'][:40]}", flush=True)
        listed_total += n_org
        print(f"    {org['name']}: {n_org} jobs listed, {new_org} new", flush=True)
        conn.execute("INSERT INTO org_runs VALUES (?,?,?,?,?,?)", (run_at, org["name"], org["platform"], n_org, new_org, err))
        conn.commit()
        if a.limit and saved >= a.limit:
            print(f"Stopping: --limit {a.limit} reached.", flush=True)
            break
    if full and not failed and not blocked:
        conn.execute("DELETE FROM job_order")
        conn.executemany("INSERT OR IGNORE INTO job_order VALUES (?,?)", [(j, i) for i, j in enumerate(order)])
        conn.commit()
        print("Full run: the list of live jobs (job_order) was replaced.", flush=True)
    elif full:
        # some organisations failed: keep their old jobs live, replace only the ones that were read
        good = {org_key(o["name"]) for o in chosen if o["name"] not in failed and o["name"] not in blocked}
        conn.executemany("DELETE FROM job_order WHERE job_id LIKE ?", [(k + ":%",) for k in good])
        conn.executemany("INSERT OR IGNORE INTO job_order VALUES (?,?)", [(j, i) for i, j in enumerate(order)])
        conn.commit()
    feeds.chrome_close()
    common.flush_seen(conn)
    n = common.export_csv(conn, source, csv_file)
    stored = conn.execute("SELECT COUNT(*) FROM jobs WHERE source=?", (source,)).fetchone()[0]
    conn.close()
    print(f"{listed_total} jobs listed across {len(chosen)} organisations", flush=True)
    if failed:
        print(f"Failed ({len(failed)}): {', '.join(failed)}", flush=True)
    if blocked:
        print(f"Blocked ({len(blocked)}): {', '.join(blocked)}", flush=True)
    print(f"Summary: New jobs saved: {new}  Refreshed: {refreshed}  Listed: {listed_total}  Organisations: {len(chosen)} "
          f"(failed {len(failed)}, blocked {len(blocked)})  Stored: {stored}  CSV rows: {n}", flush=True)
    if blocked and len(blocked) == len(chosen):
        return 2
    return 1 if (failed or blocked) else 0
````

### `policy_orgs/policy_orgs.py` (excerpt)

````python
"""Policy organisations: think tanks, policy institutes, research foundations and policy-minded charities (UK + Brussels).

Collects EVERY job each organisation lists (the scorer filters later). One organisation per entry in ORGS below; each is
read on its own, so one that fails is reported and the rest carry on.

How each is read (see feeds.py): the employer's applicant-tracking feed when it has one (Workable, Greenhouse, Lever,
Ashby, Teamtailor, Recruitee, Personio, BambooHR, Pinpoint, Workday, iCIMS), otherwise its careers page: links that look
like single vacancies are opened once for their title, text and closing date. A careers page with no vacancy today
simply gives 0 jobs.

Some sites refuse plain requests (Cloudflare / Vercel checks): they are marked chrome_only and are read only with
--chrome, through a Chrome you opened yourself with open_chrome.command (port 9235). Tick any check in that window.

Run:   python policy_orgs.py                 every organisation (except chrome_only), full run
       python policy_orgs.py --limit 5       test: stop after 5 jobs saved
       python policy_orgs.py --org IPPR      one organisation (name contains)
       python policy_orgs.py --chrome        also the chrome_only ones (needs open_chrome.command first)
       python policy_orgs.py --list          show the list
Writes policy_orgs.sqlite (table jobs + org_runs + job_order) and policy_orgs_jobs.csv. Exit 0 ok, 1 some failed, 2 all blocked.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import runner  # noqa: E402

SOURCE = "policy_orgs"
DB_FILE = os.path.join(HERE, "policy_orgs.sqlite")
CSV_FILE = os.path.join(HERE, "policy_orgs_jobs.csv")


def O(name, platform, slug, **kw):
    return {"name": name, "platform": platform, "slug": slug, **kw}


P = "page"
ORGS = [
    # ---- organisations with an applicant-tracking feed (complete lists)
    O("Chatham House", "workable", "chathamhouse", location="London"),
    O("Nesta", "greenhouse", "nesta"),
    O("E3G", "bamboohr", "e3g"),
    O("Green Alliance", "teamtailor", "greenalliance"),
    # ... about 90 more lines in the same form ...
    O("Centre for Net Zero", P, "https://www.centrefornetzero.org/careers", chrome_only=True),
    O("Westminster Foundation for Democracy", P, "https://www.wfd.org/jobs", chrome_only=True),
]
````

### `intl_orgs/intl_orgs.py` (excerpt: description and list of bodies)

````python
"""International and EU bodies: UN, World Bank, IMF, OECD, NATO, Council of Europe, OSCE, EBRD, EIB, ECB, EPSO, EU traineeships.

Collects EVERY vacancy each body lists, wherever it is (Brussels, Geneva, New York...): the location column says where.
One body per entry in BODIES below; each is read on its own, so one that fails is reported and the rest carry on.

How each is read:
  UN Careers           careers.un.org's own JSON search service (UN Secretariat, ~450 openings)
  UNDP                 Oracle Recruiting Cloud public job service (estm.fa.em2.oraclecloud.com, site CX_1)
  UNICEF               jobs.unicef.org result pages (HTML), one page per new job for the text
  World Bank Group     Cornerstone career site, read in a headless browser (the page's own search answers)
  IMF                  Workday feed (imf.wd5.myworkdayjobs.com/IMF)
  EBRD                 SuccessFactors career site (jobs.ebrd.com, HTML)
  Council of Europe, ECB   Avature career sites (HTML)
  OSCE                 vacancies.osce.org, read in a headless browser (the search page needs JavaScript)
  NATO                 Taleo career section, read in a headless browser
  EPSO (EU Careers)    the open-competition tables on selection.eu-careers.europa.eu + traineeship pages
  European Parliament  Schuman traineeships (ep-stages.gestmax.eu)
  EU Institute ...     (in policy_orgs: EUISS)
  OECD, EIB, Council of the EU   refuse plain requests: chrome_only (read with --chrome through your own Chrome, port 9235)

Run:   python intl_orgs.py              every body (except chrome_only), full run
       python intl_orgs.py --limit 5    test
       python intl_orgs.py --org IMF    one body
       python intl_orgs.py --chrome     also the chrome_only ones (open_chrome.command first)
Writes intl_orgs.sqlite (jobs + org_runs + job_order) and intl_orgs_jobs.csv. Exit 0 ok, 1 some failed, 2 all blocked.
"""

SOURCE = "intl_orgs"

DB_FILE = os.path.join(HERE, "intl_orgs.sqlite")

CSV_FILE = os.path.join(HERE, "intl_orgs_jobs.csv")

def O(name, platform, slug, **kw):
    return {"name": name, "platform": platform, "slug": slug, **kw}

BODIES = [
    O("United Nations (UN Careers)", "un_careers", "careers.un.org"),
    O("UNDP", "oracle_ce", "estm.fa.em2.oraclecloud.com|CX_1"),
    O("UNICEF", "unicef", "jobs.unicef.org"),
    O("World Bank Group", "world_bank", "worldbankgroup.csod.com"),
    O("IMF", "workday", "imf/wd5/IMF"),
    O("EBRD", "sfrmk", "jobs.ebrd.com"),
    O("Council of Europe", "avature", "https://talents.coe.int/en_GB/careersmarketplace", location="Strasbourg"),
    O("European Central Bank", "avature", "https://talent.ecb.europa.eu/careers", location="Frankfurt am Main"),
    O("OSCE", "osce", "vacancies.osce.org"),
    O("NATO", "nato", "nato.taleo.net"),
    O("EPSO (EU Careers)", "epso", "selection.eu-careers.europa.eu"),
    O("European Parliament (Schuman traineeships)", "gestmax", "https://ep-stages.gestmax.eu", location="Brussels / Luxembourg / Strasbourg"),
    O("European Parliament (temporary and contract staff)", "gestmax", "https://apply4ep.gestmax.eu", location="Brussels / Luxembourg / Strasbourg"),
    O("OECD", "page", "https://www.oecd.org/en/careers.html", chrome_only=True, location="Paris"),
    O("European Investment Bank", "page", "https://www.eib.org/en/about/careers/index.htm", chrome_only=True, location="Luxembourg"),
    O("Council of the EU (General Secretariat)", "page", "https://www.consilium.europa.eu/en/general-secretariat/jobs/", chrome_only=True, location="Brussels"),
]
````


## 8. `CONNECTOR_SPECS.md`: index rows to edit, and the example section

Index rows (each is one line in the file):

````markdown
| G1 | NHS Jobs (England + Wales) | Public XML search API (`/api/v1/search_xml`, 100 per request) + advert pages for descriptions | **built, full list verified** (25 Nov: 11,884 = site's 11,884); dashboard 8520; descriptions via `--details` left for the owner, see "Gov 1" | no |
| G2 | NHS Scotland Jobs | JobTrain card endpoint (`/Home/_JobCard?Skip=n`, 12 per call) + job pages | **built, verified** (25 Nov: 834 = site's 834, all with descriptions); dashboard 8521, see "Gov 2" | no |
| G3 | Jobs Go Public (bulk copy) | Next.js embedded data (`__NEXT_DATA__`) on list pages, 10 per page | **built, full list verified** (25 Nov: 10,423 = site's 10,423, `jobsgopublic_full.py`); dashboard 8522, see "Gov 3" | no |
| G4 | Public bodies (BoE, FCA, Ofcom, ICO, BBC, British Council, Scottish Gov, ...) | Each employer's own platform: Workday, Oracle Recruiting Cloud, Eightfold, SuccessFactors sitemap, iTrent | **built, verified per employer** (25 Nov: 203 = sum of the employers' own counts); dashboard 8523, see "Gov 4" | no |
| G5 | Find a Job (DWP, now Work Hub, jobs.service.gov.uk) | Server-rendered search pages, fetched inside a real Chrome (port 9230; plain requests get 403) | **built, capped test** (25 Nov: 894 of 102,958); full run (~55 min) left for the owner; dashboard 8524, see "Gov 5" | no |
````

Example of the layout, shortened (it is the current last section; the new sections go after the end of the file):

````markdown
# 17. eFinancialCareers (built 5-6 Nov 2026 on the Mac; dashboard 24 Nov 2026)

## 17.1 Identity and access
| | |
| --- | --- |
| Site | https://www.efinancialcareers.co.uk (finance and finance-technology jobs; the list is **worldwide**, UK first) |
| Type | The site's own public JSON search service: `GET https://job-search-ui.efinancialcareers.com/v1/efc/jobs/search` (the same data the website's job list loads). Not a documented API |
| Auth | None: no login, cookies or key. Plain `requests`, UA `PersonalJobFinder/1.0` (**Tested** 6 Nov and 24 Nov) |
| Job pages | The HTML job page answers **405** to the `PersonalJobFinder/1.0` UA and 200 to a browser UA (**Tested** 24 Nov). Not needed: see 17.3 |
| Scripts | `efinancialcareers/efinancialcareers.py` (original, unchanged) and `efinancialcareers_full.py` (copy used by the dashboard; only change: `EFC_DB` can point at a test database, and the CSVs are then written next to it) |
| Stored in | `efinancialcareers/efinancialcareers.sqlite` (987 MB on 24 Nov), `efinancialcareers_graduate_jobs.csv`, `efinancialcareers_all_jobs.csv` |

## 17.2 List request
(bullets: URL, parameters, limits, exit codes)
## 17.3 ... one heading per topic: field map, flags, traps
## 17.5 The dashboard
(bullets: copy of which finder, how to start, filters, what counts as closed, Update options, time)
## 17.6 Verified
| What | Result |
| --- | --- |
| Stored (6 Nov run) | 70,160 jobs; 11,762 UK (country tag); 458 with a closing date before 24 Nov |
| Finder (24 Nov) | UK view 11,652 open; every country 69,702 open of 70,160; UK graduate levels (Intern/Graduate + Junior + Analyst) 1,247 |
| Update button on a tiny test DB (24 Nov, `EFC_DB`) | `--limit 5` twice: 5 new, then 5 refreshed, one line per job, real CSVs untouched |
| Checklist | `verify/verify_site.py efinancialcareers` (see `verify/CHECKLIST.md`) |

## 17.7 Open / not done
(bullets)
````
