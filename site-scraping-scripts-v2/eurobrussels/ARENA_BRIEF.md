# TASK: write one Python scraper, `eurobrussels.py`

Do the whole task in this one reply. Do not ask me questions. If something is missing from this brief, make the simplest safe choice, list it under "Assumptions", and carry on.

## 1. Background

- I am not a professional developer. I collect job adverts from many websites into local SQLite databases, one script per website. A separate tool later filters them.
- This script collects **every** job on **EuroBrussels** (https://www.eurobrussels.com), a European affairs job board.
- **Assume you cannot visit the website.** Everything you need is below: real HTML copied from the site on **29 November 2026**, my shared helper file, and the expected answers. Never invent a URL, CSS class or field that is not shown here.
- Build only this one script. No app, no web page, no framework, no extra modules.

## 2. Environment

- Must run on Python 3.10 and newer (macOS and Windows). Standard library, `requests`, `beautifulsoup4` (parser `html.parser`). Nothing else.
- Folder layout (already exists on my machine):

```
site-scraping-scripts/
    common.py                  <- shared helper, shown in section 8. DO NOT change it.
    eurobrussels/
        eurobrussels.py        <- YOU WRITE THIS
        fixtures/list.html     <- already saved; contents in section 9
        fixtures/job.html      <- already saved; contents in section 10
```

- Import the helper like this:

```python
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import common
```

- Database `eurobrussels.sqlite` and CSV `eurobrussels_jobs.csv`, both in `HERE`.

## 3. How the site works (observed 29 Nov 2026)

1. **Country pages** hold the full list: `https://www.eurobrussels.com/jobs/<country>`. A box headed `Jobs by Country` on these pages links to each one with its job count. Seen: belgium (58), france (9), germany (2), greece (1), ireland (2), luxembourg (2), netherlands (4), united_kingdom (4), multiple_countries (4).
2. Fetch `/jobs/belgium` first. Read the country links and counts **from the `Jobs by Country` box only** (other boxes link to topic pages in the same style; do not hard-code the countries), then fetch the other country pages. Do not fetch topic pages or `/jobs/brussels` (they repeat the same jobs).
3. On the Belgium page all 58 jobs were on **one** page, with no pagination links. Whether a bigger page ever paginates is unknown: compare the number of unique jobs you read on each country page with its sidebar count and print `WARNING: <country>: read X of Y` if they differ.
4. Jobs are `<li>` elements inside `<ul class="searchList">`. A job is **any `<li>` that has an `h3 a` link to `/job_display/<number>/...`**. Their class varies: `highlightedJobContainer`, `standardJobContainer`, or **no class at all** (40 of the 58 on the Belgium page). Some `<li>` items are adverts (`jobListingAlertWrapper`) with no job link: ignore them.
5. Each job has a **job page** (the link) with the full description.

## 4. Field rules

| Field | Rule |
|---|---|
| `job_id` | `eurobrussels:<number from /job_display/<number>/>` |
| `source` | `eurobrussels` |
| `title` | text of `h3 a` |
| `company` | `.companyName` |
| `location` | `.location`, then `", "` and the country name of the page (for example `Brussels, Belgium`). Do not add the country on the `multiple_countries` page, or if the text already contains it. |
| `salary` | `.salary` exactly as written; absent in most cards |
| `posted_date` | from `.postedDate`: `Posted N days ago` = today minus N days. Also accept `1 day ago`, `today`, `yesterday`. Any other wording: empty string |
| `closing_date` | from `.postedDate`: `Deadline 10 December` (no year) = the first such date that is today or later. `N days left` / `1 day left` = today plus N. `Expiring today` = today. Otherwise empty string |
| `job_url` | `https://www.eurobrussels.com` + the href |
| `apply_url` | on the job page, the first `http` link under the "How to apply" heading that is not on eurobrussels.com. If none (for example only an email address), use `job_url` |
| `description` | job page: the **first** `div.jobDisplay` (never `moreJobSearches`). Remove the logo image, the leading `h2` headings, the `div.apply` line and the share-buttons block after it. Plain text, keeping line breaks, list items starting with `- ` |
| `raw_record` | JSON string: href, card tags (`.badge` texts), the original `.postedDate` text, country page, and today's date used |

- Unknown text = `common.UNK` (`_unknown_`). Unknown dates = `""`. **Never guess.**
- Collapse repeated spaces and newlines in all card fields.
- Do not copy email addresses or people's names into any separate field.
- Every function that works out dates takes `today` (a `datetime.date`) as a parameter so tests are repeatable.

## 5. Behaviour

**Required function names** (my checks call them):

- `parse_countries(html) -> list of (slug, country_name, count)`
- `parse_list(html, country_slug, country_name, today) -> list of job dicts` (all 12 keys)
- `parse_job(html, job_url) -> dict` with `description` and `apply_url`
- `run(fetch, argv, db_file, csv_file, today) -> exit code`, where `fetch(url) -> html text`
- `main()`
- `class Blocked(Exception)`: raised by the fetch function when the site refuses; `run` catches it and returns 2

**Command line:** `--limit N` (stop after saving N jobs), `--pages N` (read at most N country pages), `--delay S` (seconds between requests; default 2, minimum 2), `--no-details` (list only), `--all` (accept it and do nothing: my dashboard passes it), `--demo`, `--selftest`.

**Requests:** header `User-Agent: PersonalJobFinder/1.0 (personal use)`, 30 s timeout. On HTTP 403, 429 or 503, or a page title containing "Just a moment", "Access denied" or "Attention Required": **stop, print a clear message, exit code 2. No retry, no workaround.** No fake browser headers, proxies or CAPTCHA handling. A connection error or other 5xx may be retried twice. Put the delay inside the real fetch function, so tests do not wait.

**Job pages:** fetch only for jobs not stored yet, or stored without a description. When a job is already stored, never overwrite its description or apply_url with `_unknown_`, and keep its stored `posted_date` (relative dates can drift by a day). Use `common.is_known` for the check. If one job page fails for a reason other than a block, save the job from its card and carry on. If a job page has no `div.jobDisplay`, print a warning naming the URL and leave the description unknown.

**Output:** one line per saved job, flushed immediately: `[n/N] new|refreshed <title> | <company>` (N = total listed from the sidebar counts, or the limit). End with:
`Summary: New jobs saved: A  Refreshed: B  Listed: C of D  Stored: E  CSV rows: F`

**Saving:** `common.init_db`, `common.save_job` (job dict with exactly these 12 keys: job_id, source, title, company, location, salary, description, posted_date, closing_date, job_url, apply_url, raw_record). At the end, also after an early stop: `common.flush_seen(conn)` and `common.export_csv(conn, "eurobrussels", csv_file)`.

**Live list:** create table `job_order (job_id TEXT PRIMARY KEY, pos INTEGER)`. Replace its contents **only** after a complete run: no `--limit`, no `--pages`, every country page read, and every country count matched. Never delete rows from `jobs`.

**Exit codes:** 0 success, 1 error (including a page with no job list), 2 blocked.

**Scale, for your information:** about 86 jobs on 9 pages, so at most 95 requests, about 3 to 4 minutes at 2 s.

## 6. Self-test and expected answers

`--selftest` uses only the two fixture files, a fake `fetch` (returns `list.html` for `/jobs/belgium`, `job.html` for any `/job_display/` URL, and `<ul class="searchList"></ul>` for the other country pages), a temporary database, and `today = date(2026, 11, 29)`. No internet. **Copy the expected values below into the test by hand. Never produce them by running your own parser.**

`parse_countries(list.html)` returns 9 entries; the first is `("belgium", "Belgium", 58)`; the counts add up to 86.

`parse_list(list.html, "belgium", "Belgium", today)` returns exactly **8** jobs, in this order (the advert `<li>` is skipped):

| job_id | title | company | location | salary | posted_date | closing_date |
|---|---|---|---|---|---|---|
| eurobrussels:298933 | Issue Manager - Ingredients Defence | Cosmetics Europe | Brussels, Belgium | _unknown_ | 2026-11-10 | 2026-12-10 |
| eurobrussels:298758 | Project Manager | AIM - International Association of Mutual Benefit Societies | Brussels, Belgium | _unknown_ | 2026-11-05 | 2026-12-15 |
| eurobrussels:299739 | Head of Visits and Operations (BEL26-023617) | UK Mission to the European Union | Brussels, Belgium | € 7,410.94 per month gross | 2026-11-27 | 2026-12-10 |
| eurobrussels:299629 | Senior Account Executive | Spaak Technologies | Brussels, Belgium | _unknown_ | 2026-11-26 | "" (empty) |
| eurobrussels:299251 | Legal Policy Intern | CCBE - Council of Bars and Law Societies of Europe | Brussels, Belgium | € 1,200 per month | 2026-11-18 | 2026-12-02 |
| eurobrussels:299683 | Policy Trainee, Cloud and AI Development Act | Volt Europa | Brussels, Belgium | € 1856 per month gross | 2026-11-27 | 2026-12-06 |
| eurobrussels:299583 | Shipping Analyst Intern | T&E - Transport & Environment | Brussels, Belgium | € 1,800 per month | 2026-11-25 | 2026-11-29 |
| eurobrussels:298044 | Internship - EU Public Policy Office | TUI Group | Zaventem, Belgium | _unknown_ | 2026-10-21 | "" (empty) |

`parse_job(job.html, <url of job 298758>)`:
- description starts with `The International Association of Mutual Benefit Societies (AIM) is seeking`
- contains `- Strategic advocacy towards European and international institutions`
- contains `Please submit your CV and motivation letter by`
- does **not** contain `Share this Job`, `mention EuroBrussels` or `More Job Searches`
- `apply_url` equals the job URL (this advert only gives an email address)

Also test:
- Deadline year rollover: with `today = date(2026, 12, 20)`, `Deadline 6 January` gives `2027-01-06`.
- Running twice leaves one row per job; a second run with `--no-details` keeps the stored description.
- A fake fetch that raises your "blocked" error gives exit code 2 and is called only once.
- A run on the fixtures reads 8 of 58 for Belgium, so it prints the WARNING and leaves `job_order` unchanged.
- `--limit 3` saves exactly 3 jobs.

The self-test prints one line per check and ends with `SELFTEST PASSED (N checks)`, or names the first failure and exits with code 1.

`--demo` runs the pipeline on the fixtures (temporary database, no internet) and prints the rows.

## 7. How your reply must look

1. Three lines: what the script does and does not do.
2. `eurobrussels.py`, **complete, in one code block**. No "...", no "rest unchanged". Do not re-print the fixtures or `common.py`.
3. Self-test result: if you can run code, create the files from sections 8 to 10, run `--selftest`, fix failures, and paste the real output. **If you cannot run code, write "NOT RUN" and do not show made-up output.**
4. "Assumptions": everything this brief did not tell you.

If you run short of space, shorten comments and explanations, never the code.

## 8. `common.py` (already exists; do not change or re-print it)

```python
"""Shared helpers for connectors: .env loading, the jobs table, API call counting."""
import html
import os
import re
import sqlite3
from datetime import date
from pathlib import Path

DB_PATH = os.path.join(os.path.dirname(__file__), "totaljobs", "totaljobs_jobs.sqlite")


def load_env(folder):
    env_file = Path(folder) / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())
    return env_file


def init_db(path=DB_PATH):
    conn = sqlite3.connect(path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS jobs (
            job_id        TEXT NOT NULL,
            source        TEXT NOT NULL,
            title         TEXT,
            company       TEXT,
            location      TEXT,
            salary        TEXT,
            description   TEXT,
            posted_date   TEXT,
            closing_date  TEXT,
            job_url       TEXT,
            apply_url     TEXT,
            raw_record    TEXT NOT NULL,
            first_seen    TEXT,
            last_seen     TEXT,
            PRIMARY KEY (source, job_id)
        )
        """
    )
    ensure_seen_columns(conn)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS api_calls (source TEXT NOT NULL, day TEXT NOT NULL, "
        "calls INTEGER NOT NULL, PRIMARY KEY (source, day))"
    )
    conn.commit()
    return conn


_TOUCHES = {}         # id(conn) -> sightings written by is_known but not committed yet
TOUCH_COMMIT_EVERY = 100


def ensure_seen_columns(conn):
    """Lifecycle tracking: add first_seen / last_seen (ISO dates) to an older jobs table. Safe to call again.
    first_seen stays NULL for jobs stored before tracking began (we do not know when they appeared)."""
    cols = {r[1] for r in conn.execute("PRAGMA table_info(jobs)")}   # cheap; not cached (a closed connection's id can be reused)
    for c in ("first_seen", "last_seen"):
        if c not in cols:
            conn.execute(f"ALTER TABLE jobs ADD COLUMN {c} TEXT")


def is_known(conn, source, job_id):
    """True if the job is already stored.  A True answer also counts as a sighting today (last_seen), because every
    connector that skips stored jobs calls this when the job turns up in the site's list.  Never raises for the stamp."""
    known = conn.execute("SELECT 1 FROM jobs WHERE source = ? AND job_id = ?", (source, job_id)).fetchone() is not None
    if known:
        try:
            ensure_seen_columns(conn)
            today = date.today().isoformat()
            if conn.execute("UPDATE jobs SET last_seen = ? WHERE source = ? AND job_id = ? "
                            "AND (last_seen IS NULL OR last_seen < ?)", (today, source, job_id, today)).rowcount:
                _TOUCHES[id(conn)] = _TOUCHES.get(id(conn), 0) + 1
                if _TOUCHES[id(conn)] >= TOUCH_COMMIT_EVERY:
                    conn.commit()
                    _TOUCHES[id(conn)] = 0
        except sqlite3.Error:
            pass
    return known


def flush_seen(conn):
    """Commit sightings written by is_known that have not been committed yet (call before conn.close())."""
    if _TOUCHES.get(id(conn)):
        conn.commit()
        _TOUCHES[id(conn)] = 0


def save_job(conn, job):
    ensure_seen_columns(conn)
    conn.execute(
        """
        INSERT INTO jobs (job_id, source, title, company, location, salary,
                          description, posted_date, closing_date, job_url,
                          apply_url, raw_record, first_seen, last_seen)
        VALUES (:job_id, :source, :title, :company, :location, :salary,
                :description, :posted_date, :closing_date, :job_url,
                :apply_url, :raw_record, :_seen, :_seen)
        ON CONFLICT(source, job_id) DO UPDATE SET
            title=excluded.title, company=excluded.company, location=excluded.location,
            salary=excluded.salary, description=excluded.description,
            posted_date=excluded.posted_date, closing_date=excluded.closing_date,
            job_url=excluded.job_url, apply_url=excluded.apply_url,
            raw_record=excluded.raw_record, last_seen=excluded.last_seen
        """,
        {**job, "_seen": date.today().isoformat()},
    )
    conn.commit()
    _TOUCHES[id(conn)] = 0


def count_call(conn, source):
    conn.execute(
        "INSERT INTO api_calls (source, day, calls) VALUES (?, ?, 1) "
        "ON CONFLICT(source, day) DO UPDATE SET calls = calls + 1",
        (source, date.today().isoformat()),
    )
    conn.commit()


def calls_total(conn, source):
    return conn.execute("SELECT COALESCE(SUM(calls), 0) FROM api_calls WHERE source = ?", (source,)).fetchone()[0]


def clean(text):
    """Strip tags and decode entities (&amp; &nbsp; etc.)."""
    return html.unescape(re.sub(r"<[^>]+>", "", text or "")).replace("\xa0", " ").strip()


def conn_raw(conn, source, job_id):
    row = conn.execute("SELECT raw_record FROM jobs WHERE source = ? AND job_id = ?", (source, job_id)).fetchone()
    return row[0] if row else None


UNK = "_unknown_"
CSV_COLUMNS = ["job_id", "company", "title", "location", "salary", "posted_date", "closing_date", "job_url"]


def calls_today(conn, source):
    return conn.execute("SELECT COALESCE(SUM(calls), 0) FROM api_calls WHERE source = ? AND day = ?",
                        (source, date.today().isoformat())).fetchone()[0]


def money(lo, hi, symbol="£"):
    """'£30,000 - £35,000' / '£30,000' / '' (caller stores UNK) from numbers that may be None or 0."""
    lo, hi = lo or None, hi or None
    if not lo and not hi:
        return ""
    if lo and hi and lo != hi:
        return f"{symbol}{lo:,.0f} - {symbol}{hi:,.0f}"
    return f"{symbol}{(hi or lo):,.0f}"


def export_csv(conn, source, csv_file):
    """Write the source's jobs to csv_file in stored (scrape) order; return the row count."""
    import csv
    rows = conn.execute("SELECT " + ", ".join(CSV_COLUMNS) + " FROM jobs WHERE source = ? ORDER BY rowid ASC",
                        (source,)).fetchall()
    tmp = csv_file + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(CSV_COLUMNS)
        w.writerows([["" if v is None else v for v in r] for r in rows])
    os.replace(tmp, csv_file)
    return len(rows)
```

## 9. `fixtures/list.html`

Real HTML from `/jobs/belgium`. Trimmed to the country sidebar, one advert item and 8 of the 58 jobs. Icon drawings (`<svg>` contents), inline `style` attributes and blank lines were removed and one hidden form token was blanked; nothing else was changed.

```html
<div class="col-lg-3 col-sm-6">
                <h3>Jobs by Country</h3>
                <a href="/jobs/belgium">Belgium (58)</a>
    <br>
    <a href="/jobs/france">France (9)</a>
    <br>
    <a href="/jobs/germany">Germany (2)</a>
    <br>
    <a href="/jobs/greece">Greece (1)</a>
    <br>
    <a href="/jobs/ireland">Ireland (2)</a>
    <br>
    <a href="/jobs/luxembourg">Luxembourg (2)</a>
    <br>
    <a href="/jobs/netherlands">Netherlands (4)</a>
    <br>
    <a href="/jobs/united_kingdom">United Kingdom (4)</a>
    <br>
    <a href="/jobs/multiple_countries">Multiple Countries (4)</a>
    <br>
            </div>
<ul class="searchList">
<li class="highlightedJobContainer">
    <div class="jobTag">Top Job</div>
    <div class="d-flex flex-column flex-sm-row align-items-top">
        <div class="mb-2 mb-sm-0">
            <a href="/job_display/298933/Issue_Manager_Ingredients_Defence_Cosmetics_Europe_Brussels_Belgium">
                <img
                    loading="lazy"
                    alt="Issue Manager - Ingredients Defence"
                    title="Issue Manager - Ingredients Defence"
                    src="https://www2.eurobrussels.com/ourjobs/cosmetics_europe_logo_80x40.png"
                />
            </a>
        </div>
        <div class="ps-3">
            <h3><a href="/job_display/298933/Issue_Manager_Ingredients_Defence_Cosmetics_Europe_Brussels_Belgium">Issue Manager - Ingredients Defence</a></h3>
            <div class="companyName">Cosmetics Europe</div>
            <div class="location">Brussels</div>
                    </div>
    </div>
    <div class="row">
        <div class="col-sm-12">
            <p>The role involves managing ingredient-related issues, coordinating industry working groups and consortia, contributing to scientific and regulatory activities, and supporting ingredient defence strategies. Prepare for and represent Cosmetics Europe at</p>
        </div>
    </div>
    <div class="row mt-1 d-none d-sm-block">
        <div class="col">
                    <span class="badge bg-job-tag mb-1 mt-md-0">Consumers, Public Health and Food Safety</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Industry Association</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Research and Innovation</span>
            </div>
    </div>
    <div class="row">
        <div class="col-md-8">
            <div class="postedDate">
                                Posted 19 days ago
                                    &nbsp;&nbsp;
                    Deadline 10 December
                            </div>
        </div>
        <div class="col-md-4 text-md-end">
            <a
        title="Save this job"
        class="jobSave"
        data-job-id="298933"
        data-saved="false"
        href="javascript:void(0)"
    >
        <span title="Remove from saved jobs" >
            Saved! <svg></svg>
        </span>
        <span >
            Save this Job <svg></svg>
        </span>
    </a>
        </div>
    </div>
</li>
<li class="highlightedJobContainer">
    <div class="jobTag">Top Job</div>
    <div class="d-flex flex-column flex-sm-row align-items-top">
        <div class="mb-2 mb-sm-0">
            <a href="/job_display/298758/Project_Manager_AIM_International_Association_of_Mutual_Benefit_Societies_Brussels_Belgium">
                <img
                    loading="lazy"
                    alt="Project Manager"
                    title="Project Manager"
                    src="https://www2.eurobrussels.com/ourjobs/aimmutual_logo_80x40.png"
                />
            </a>
        </div>
        <div class="ps-3">
            <h3><a href="/job_display/298758/Project_Manager_AIM_International_Association_of_Mutual_Benefit_Societies_Brussels_Belgium">Project Manager</a></h3>
            <div class="companyName">AIM - International Association of Mutual Benefit Societies</div>
            <div class="location">Brussels</div>
                    </div>
    </div>
    <div class="row">
        <div class="col-sm-12">
            <p>Coordination and oversight of multiple policy and advocacy projects in healthcare, with a focus on AI and digital health; Expertly prepare and facilitate AIM working groups, meetings, and events; Monitor and analyse relevant European and international</p>
        </div>
    </div>
    <div class="row mt-1 d-none d-sm-block">
        <div class="col">
                    <span class="badge bg-job-tag mb-1 mt-md-0">Communication/Public Relations</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Consumers, Public Health and Food Safety</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Digital and AI Policy</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Employment and Social Affairs</span>
            </div>
    </div>
    <div class="row">
        <div class="col-md-8">
            <div class="postedDate">
                                Posted 24 days ago
                                    &nbsp;&nbsp;
                    Deadline 15 December
                            </div>
        </div>
        <div class="col-md-4 text-md-end">
            <a
        title="Save this job"
        class="jobSave"
        data-job-id="298758"
        data-saved="false"
        href="javascript:void(0)"
    >
        <span title="Remove from saved jobs" >
            Saved! <svg></svg>
        </span>
        <span >
            Save this Job <svg></svg>
        </span>
    </a>
        </div>
    </div>
</li>
<li class="jobListingAlertWrapper">
    <div class="jobAlertSubscribe py-2">
        <form class="jobAlertSignupForm" action="/job_alert/new" method="post">
            <input type="hidden" name="_token" value="removed" autocomplete="off">            <div class="d-flex flex-column flex-lg-row gap-1">
    <div class="d-flex flex-row align-items-center">
        <p class="m-2">Email me jobs like this </p>
        <div class="dropdown">
            <select class="form-select-sm me-1" name="is_daily_alert" aria-label="select job alert period">
                <option value="1" selected>Daily</option>
                <option value="0">Weekly</option>
            </select>
        </div>
    </div>
    <div class="d-flex flex-row align-items-center mt-1 mt-lg-0 p-2 p-md-0">
        <input class="form-control me-2" type="email" required name="email_address" placeholder="me@email">
        <button class="btn" type="submit">Subscribe</button>
    </div>
</div>
        </form>
    </div>
</li>
<li class="standardJobContainer">
    <div class="d-flex flex-column flex-sm-row align-items-top mt-2 mt-md-0">
        <div class="mb-2 mb-sm-0">
            <a href="/job_display/299739/Head_of_Visits_and_Operations_BEL26_023617_UK_Mission_to_the_European_Union_Brussels_Belgium">
                <img
                    loading="lazy"
                    alt="Head of Visits and Operations (BEL26-023617)"
                    title="Head of Visits and Operations (BEL26-023617)"
                    src="https://www2.eurobrussels.com/ourjobs/fcdo_logo_80x40.png"
                />
            </a>
        </div>
        <div class="ps-3">
            <h3><a href="/job_display/299739/Head_of_Visits_and_Operations_BEL26_023617_UK_Mission_to_the_European_Union_Brussels_Belgium">Head of Visits and Operations (BEL26-023617)</a></h3>
            <div class="companyName">UK Mission to the European Union</div>
            <div class="location">Brussels</div>
                            <div class="salary">€ 7,410.94 per month gross</div>
                    </div>
    </div>
    <div class="row">
        <div class="col-sm-12">
            <p>The successful candidate will lead the overall coordination of the Mission’s visits programme, ensuring that each visit is carefully planned, supports wider UK objectives and is delivered to a consistently high standard. They will act as the principal</p>
        </div>
    </div>
    <div class="row mt-1 d-none d-sm-block">
        <div class="col">
                    <span class="badge bg-job-tag mb-1 mt-md-0">International Organisations</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Operations (Accounts, HR, IT)</span>
            </div>
    </div>
    <div class="row">
        <div class="col-md-8">
            <div class="postedDate">
                                Posted 2 days ago
                                    &nbsp;&nbsp;
                    Deadline 10 December
                            </div>
        </div>
        <div class="col-md-4 text-md-end">
            <a
        title="Save this job"
        class="jobSave"
        data-job-id="299739"
        data-saved="false"
        href="javascript:void(0)"
    >
        <span title="Remove from saved jobs" >
            Saved! <svg></svg>
        </span>
        <span >
            Save this Job <svg></svg>
        </span>
    </a>
        </div>
    </div>
</li>
<li class="standardJobContainer">
    <div class="d-flex flex-column flex-sm-row align-items-top mt-2 mt-md-0">
        <div class="mb-2 mb-sm-0">
            <a href="/job_display/299629/Senior_Account_Executive_Spaak_Technologies_Brussels_Belgium">
                <img
                    loading="lazy"
                    alt="Senior Account Executive"
                    title="Senior Account Executive"
                    src="https://www2.eurobrussels.com/ourjobs/spaak_technologies_logo_80x40.png"
                />
            </a>
        </div>
        <div class="ps-3">
            <h3><a href="/job_display/299629/Senior_Account_Executive_Spaak_Technologies_Brussels_Belgium">Senior Account Executive</a></h3>
            <div class="companyName">Spaak Technologies</div>
            <div class="location">Brussels</div>
                    </div>
    </div>
    <div class="row">
        <div class="col-sm-12">
            <p>Own a book of named enterprise accounts within one sector, with buyers spanning Heads and VPs of Public Affairs at large corporates, trade associations and consultancies; Drive a full sales cycle from prospecting and qualification to discovery,</p>
        </div>
    </div>
    <div class="row mt-1 d-none d-sm-block">
        <div class="col">
                    <span class="badge bg-job-tag mb-1 mt-md-0">Communication/Public Relations</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Digital and AI Policy</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Industry Association</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Operations (Accounts, HR, IT)</span>
            </div>
    </div>
    <div class="row">
        <div class="col-md-8">
            <div class="postedDate">
                                Posted 3 days ago
                                    &nbsp;&nbsp;
                            </div>
        </div>
        <div class="col-md-4 text-md-end">
            <a
        title="Save this job"
        class="jobSave"
        data-job-id="299629"
        data-saved="false"
        href="javascript:void(0)"
    >
        <span title="Remove from saved jobs" >
            Saved! <svg></svg>
        </span>
        <span >
            Save this Job <svg></svg>
        </span>
    </a>
        </div>
    </div>
</li>
<li class="standardJobContainer">
    <div class="d-flex flex-column flex-sm-row align-items-top mt-2 mt-md-0">
        <div class="mb-2 mb-sm-0">
            <a href="/job_display/299251/Legal_Policy_Intern_CCBE_Council_of_Bars_and_Law_Societies_of_Europe_Brussels_Belgium">
                <img
                    loading="lazy"
                    alt="Legal Policy Intern"
                    title="Legal Policy Intern"
                    src="https://www2.eurobrussels.com/ourjobs/ccbe_logo_80x40.png"
                />
            </a>
        </div>
        <div class="ps-3">
            <h3><a href="/job_display/299251/Legal_Policy_Intern_CCBE_Council_of_Bars_and_Law_Societies_of_Europe_Brussels_Belgium">Legal Policy Intern</a></h3>
            <div class="companyName">CCBE - Council of Bars and Law Societies of Europe</div>
            <div class="location">Brussels</div>
                            <div class="salary">€ 1,200 per month</div>
                    </div>
    </div>
    <div class="row">
        <div class="col-sm-12">
            <p>The CCBE is currently offering a full-time Legal Policy Internship for a period of six months, starting January 2027. The selected candidate will work closely with the CCBE’s Legal Affairs team, supporting the work of the different CCBE committees and</p>
        </div>
    </div>
    <div class="row mt-1 d-none d-sm-block">
        <div class="col">
                    <span class="badge bg-job-tag mb-1 mt-md-0">Industry Association</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Justice, Freedom and Security</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Legal</span>
            </div>
    </div>
    <div class="row">
        <div class="col-md-8">
            <div class="postedDate">
                                    <span>
                        3 days left
                    </span>
                    &nbsp;&nbsp;
                                Posted 11 days ago
                            </div>
        </div>
        <div class="col-md-4 text-md-end">
            <a
        title="Save this job"
        class="jobSave"
        data-job-id="299251"
        data-saved="false"
        href="javascript:void(0)"
    >
        <span title="Remove from saved jobs" >
            Saved! <svg></svg>
        </span>
        <span >
            Save this Job <svg></svg>
        </span>
    </a>
        </div>
    </div>
</li>
<li>
    <div class="row mt-2 mt-md-0">
        <div class="col">
            <h3><a href="/job_display/299683/Policy_Trainee_Cloud_and_AI_Development_Act_Volt_Europa_Brussels_Belgium">Policy Trainee, Cloud and AI Development Act</a></h3>
        </div>
    </div>
    <div class="row">
        <div class="col">
            <div class="companyName">Volt Europa</div>
        </div>
    </div>
    <div class="row">
        <div class="col">
            <div class="location">Brussels</div>
        </div>
    </div>
            <div class="row">
            <div class="col">
                <div class="salary">€ 1856 per month gross</div>
            </div>
        </div>
        <div class="row mt-1 d-none d-sm-block">
        <div class="col">
                    <span class="badge bg-job-tag mb-1 mt-md-0">Communication/Public Relations</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Digital and AI Policy</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">NGO and Political</span>
            </div>
    </div>
    <div class="row">
        <div class="col-md-8">
            <div class="postedDate">
                                Posted 2 days ago
                                    &nbsp;&nbsp;
                    Deadline 6 December
                            </div>
        </div>
        <div class="col-md-4 text-md-end">
            <a
        title="Save this job"
        class="jobSave"
        data-job-id="299683"
        data-saved="false"
        href="javascript:void(0)"
    >
        <span title="Remove from saved jobs" >
            Saved! <svg></svg>
        </span>
        <span >
            Save this Job <svg></svg>
        </span>
    </a>
        </div>
    </div>
</li>
<li>
    <div class="row mt-2 mt-md-0">
        <div class="col">
            <h3><a href="/job_display/299583/Shipping_Analyst_Intern_TE_Transport_Environment_Brussels_Belgium">Shipping Analyst Intern</a></h3>
        </div>
    </div>
    <div class="row">
        <div class="col">
            <div class="companyName">T&amp;E - Transport &amp; Environment</div>
        </div>
    </div>
    <div class="row">
        <div class="col">
            <div class="location">Brussels</div>
        </div>
    </div>
            <div class="row">
            <div class="col">
                <div class="salary">€ 1,800 per month</div>
            </div>
        </div>
        <div class="row mt-1 d-none d-sm-block">
        <div class="col">
                    <span class="badge bg-job-tag mb-1 mt-md-0">Energy</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Environment</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Hybrid</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">NGO and Political</span>
            </div>
    </div>
    <div class="row">
        <div class="col-md-8">
            <div class="postedDate">
                                    <span>
                        Expiring today
                    </span>
                    &nbsp;&nbsp;
                                Posted 4 days ago
                            </div>
        </div>
        <div class="col-md-4 text-md-end">
            <a
        title="Save this job"
        class="jobSave"
        data-job-id="299583"
        data-saved="false"
        href="javascript:void(0)"
    >
        <span title="Remove from saved jobs" >
            Saved! <svg></svg>
        </span>
        <span >
            Save this Job <svg></svg>
        </span>
    </a>
        </div>
    </div>
</li>
<li>
    <div class="row mt-2 mt-md-0">
        <div class="col">
            <h3><a href="/job_display/298044/Internship_EU_Public_Policy_Office_TUI_Group_Zaventem_Belgium">Internship - EU Public Policy Office</a></h3>
        </div>
    </div>
    <div class="row">
        <div class="col">
            <div class="companyName">TUI Group</div>
        </div>
    </div>
    <div class="row">
        <div class="col">
            <div class="location">Zaventem</div>
        </div>
    </div>
        <div class="row mt-1 d-none d-sm-block">
        <div class="col">
                    <span class="badge bg-job-tag mb-1 mt-md-0">Communication/Public Relations</span>
                    <span class="badge bg-job-tag mb-1 mt-md-0">Industry Association</span>
            </div>
    </div>
    <div class="row">
        <div class="col-md-8">
            <div class="postedDate">
                                Posted 39 days ago
                                    &nbsp;&nbsp;
                            </div>
        </div>
        <div class="col-md-4 text-md-end">
            <a
        title="Save this job"
        class="jobSave"
        data-job-id="298044"
        data-saved="false"
        href="javascript:void(0)"
    >
        <span title="Remove from saved jobs" >
            Saved! <svg></svg>
        </span>
        <span >
            Save this Job <svg></svg>
        </span>
    </a>
        </div>
    </div>
</li>
</ul>
```

## 10. `fixtures/job.html`

Real HTML from the page of job 298758 (title block and the two `jobDisplay` blocks), cleaned the same way, with the advert's contact name and email replaced by made-up ones. Only **one** job page has been seen, so other adverts may differ: follow the failure rules in section 5.

```html
<div class="pageTitle  stickyJobDisplay ">
                <div class="container-lg">
                    <div class="row ms-sm-0 gx-0 gx-sm-3">
                        <div class="col-12">
                                <h1>Project Manager</h1>
    <div class="jobNav">
        <span class="d-md-block d-none">
        <a
            title="Save this job"
        class="jobDisplaySaveJob"
    data-job-id="298758"
    data-saved="false"
    href="javascript:void(0)"
>
    <span class="savedJob" >
        <span class="saveJobStarIcon">
            <svg></svg>
        </span>
        <span class="d-none d-sm-inline">Saved</span>
    </span>
    <span class="unsavedJob" >
        <span class="saveJobStarIcon">
            <svg></svg>
        </span>
        <span class="d-none d-sm-inline">Save this Job</span>
    </span>
</a>
    </span>
        <span class="d-md-none d-block text-center">
            <a
            title="Save this job"
        class="jobDisplaySaveJob"
    data-job-id="298758"
    data-saved="false"
    href="javascript:void(0)"
>
    <span class="savedJob" >
        <span class="saveJobStarIcon">
            <svg></svg>
        </span>
        <span class="d-none d-sm-inline">Saved</span>
    </span>
    <span class="unsavedJob" >
        <span class="saveJobStarIcon">
            <svg></svg>
        </span>
        <span class="d-none d-sm-inline">Save</span>
    </span>
</a>
    </span>
    </div>
                        </div>
                    </div>
                </div>
            </div>
<div class="jobDisplay">
                                <!-- Job Description start -->
                                <p><img title="AIM - International Association of Mutual Benefit Societies" src="https://www2.eurobrussels.com/ourjobs/aimmutual_logo_large.png" alt="AIM - International Association of Mutual Benefit Societies" width="190" height="67" /></p>
<h2>Project Manager</h2>
<h2>AIM - International Association of Mutual Benefit Societies</h2>
<h2>Brussels, Belgium</h2>
<p>The International Association of Mutual Benefit Societies (AIM) is seeking a dynamic Project Manager to join its Brussels-based Secretariat. This is a key role within our international team, dedicated to shaping progressive healthcare and social protection policies globally.</p>
<h3>Who are we?</h3>
<p>AIM represents mutual benefit societies as well as statutory and complementary health insurance funds based on solidarity, not for profit and democracy across Europe, Latin America, Africa and the Middle East. We advocate for universal access to healthcare without inequalities and promote solidarity-based, not-for-profit health systems at European and international level.</p>
<ul>
<li>Strategic advocacy towards European and international institutions (EU, WHO, ILO, OECD);</li>
<li>Promoting fair medicine prices as well as access, affordability and availability of medicines;</li>
<li>Fostering international cooperation to achieve Universal Health Coverage;</li>
<li>Serving as a platform for our members to exchange knowledge and pioneering practices.</li>
</ul>
<h3>Your role</h3>
<h4>As a member of our team, the Project Manager will:</h4>
<ul>
<li>Coordination and oversight of multiple policy and advocacy projects in healthcare, with a focus on AI and digital health;</li>
<li>Expertly prepare and facilitate AIM working groups, meetings, and events;</li>
<li>Monitor and analyse relevant European and international policy developments;</li>
<li>Contribute substantively to the drafting of position papers and strategic advocacy campaigns;</li>
<li>Collaborate closely with AIM members across Europe as well as Africa and Middle East to foster impactful knowledge exchange.</li>
</ul>
<h3>Profile</h3>
<h4>Our ideal candidate has:</h4>
<ul>
<li>3&ndash;5 years of proven experience in European health policy, advocacy, or project coordination;</li>
<li>Ability to work effectively in an international, multicultural environment;</li>
<li>Strong organisational prowess and outstanding communication skills;</li>
<li>A collaborative and a diplomatic approach;</li>
<li>Mandatory fluency in English, French and German (excellent written and spoken);</li>
<li>Experience with communication tools (website management, Canva, Adobe InDesign) and social media are an asset.</li>
</ul>
<h3>What we offer</h3>
<ul>
<li>A dynamic, work environment within a compact, international team;</li>
<li>A varied and high-responsibility role, offering autonomy while working in close coordination with the Executive Director and colleagues;</li>
<li>A balanced benefits package including teleworking flexibility (2 days per week) and an attractive salary.</li>
</ul>
<h3>How to apply</h3>
<p>Please submit your CV and motivation letter by <strong>15 December</strong> to <a rel='nofollow' href="mailto: jobs@example.invalid?subject=Job Ad on EuroBrussels - Project Manager" target="_top">jobs@example.invalid</a> Attn: Alex Example, Executive Director. For any questions regarding this position, please do not hesitate to contact us at the email address above.</p>
                                <!-- Job Description end -->
                                <div class="apply fw-bold mt-4 mb-3">
                                    Don't forget to mention EuroBrussels when applying.
                                </div>
                                <div class="row">
                                    <div class="col-12 text-md-end">
                                        <p class="shareJob fw-bold">Share this Job</p>
                                        <div class="socialMedia">
                                            <a href="https://www.facebook.com/sharer.php?u=https://www.eurobrussels.com/job_display/298758/Project_Manager_AIM_International_Association_of_Mutual_Benefit_Societies_Brussels_Belgium"
                                               target="_blank"
                                            >
                                                <svg></svg>
                                            </a>
                                            <a href="https://www.linkedin.com/shareArticle?mini=true&url=https://www.eurobrussels.com/job_display/298758/Project_Manager_AIM_International_Association_of_Mutual_Benefit_Societies_Brussels_Belgium"
                                               target="_blank"
                                            >
                                                <svg></svg>
                                            </a>
                                            <a href="https://twitter.com/intent/tweet?text=Have you seen this job on EuroBrussels? https://www.eurobrussels.com/job_display/298758/ #EuroBrussels"
                                               target="_blank"
                                            >
                                                <svg></svg>
                                            </a>
                                            <a href="mailto:YourFriend?Subject=I%20found%20an%20interesting%20Job%20on%20EuroBrussels.com%20for%20you&amp;Body=I%20thought%20this%20job%20would%20interest%20you.%20You%20can%20find%20the%20job%20listed%20here:%20https://www.eurobrussels.com/job_display/298758/Project_Manager_AIM_International_Association_of_Mutual_Benefit_Societies_Brussels_Belgium"
                                               target="_blank"
                                            >
                                                <svg></svg>
                                            </a>
                                        </div>
                                    </div>
                                </div>
                            </div>
<div class="jobDisplay moreJobSearches">
                                <h4>More Job Searches</h4>
                                <p>
                                                                            <a href="/jobs/belgium">Belgium</a>
                                        &nbsp;&nbsp;&nbsp;&nbsp;
                                                                            <a href="/jobs/communication_public_relations">Communication/Public Relations</a>
                                        &nbsp;&nbsp;&nbsp;&nbsp;
                                                                            <a href="/jobs/consumers_public_health_and_food_safety">Consumers, Public Health and Food Safety</a>
                                        &nbsp;&nbsp;&nbsp;&nbsp;
                                                                            <a href="/jobs/digital_and_ai_policy">Digital and AI Policy</a>
                                        &nbsp;&nbsp;&nbsp;&nbsp;
                                                                            <a href="/jobs/employment_and_social_affairs">Employment and Social Affairs</a>
                                        &nbsp;&nbsp;&nbsp;&nbsp;
                                                                            <a href="/jobs/human_rights_and_democracy">Human Rights and Democracy</a>
                                        &nbsp;&nbsp;&nbsp;&nbsp;
                                                                            <a href="/jobs/hybrid">Hybrid</a>
                                        &nbsp;&nbsp;&nbsp;&nbsp;
                                                                            <a href="/jobs/industry_association">Industry Association</a>
                                        &nbsp;&nbsp;&nbsp;&nbsp;
                                                                            <a href="/jobs_at/aim_international_association_of_mutual_benefit_societies/4917">AIM - International Association of Mutual Benefit Societies</a>
                                        &nbsp;&nbsp;&nbsp;&nbsp;
                                                                    </p>
                            </div>
```
