# CHAPTER 1: FINDING (paste after the START HERE file)

> **THE ONE RULE, restated for this chapter: you are NOT building an application. You are building INDIVIDUAL, STAND-ALONE, LABELLED PIECES, one per reply, each one file that runs alone with `--demo` and `--selftest`. No main app, no navigation, no framework, no shared base code, no tying pieces together. I connect them later with another tool.**

## 1. What Chapter 1 is, and which part is yours

Chapter 1 is "collect all the jobs, clean them, and keep them fresh". Another tool (not you) has already written the code that talks to job websites and APIs. That code is **not** your job, and you must not write any of it (it needs live testing against real sites, which you cannot do).

What is left in Chapter 1 and **is** yours: the pieces that work on data we already have, with no live website involved:

| ID | Piece | One-line job |
|---|---|---|
| 1.1 | `normalise.py` | Clean company / title / location text so two copies of the same job look the same |
| 1.2 | `find_duplicates.py` | Decide which jobs are the same job |
| 1.3 | `build_merged.py` | Read all source databases (read-only) and build the one merged list |
| 1.4 | `job_lifecycle.py` | Decide first seen / last seen / open / closed |
| 1.5 | `suspicious_flags.py` | Flag (never delete) jobs that look like ghost jobs, scams or reposts |
| 1.6 | `parse_job_page.py` | From a saved job web page (HTML text), pull out the full description and details |
| 1.7 | `fetch_one_page.py` | Politely fetch ONE page's HTML to feed piece 1.6 |
| 1.8 | `refresh_all.py` | Run the existing collectors in order, log what happened, carry on if one fails |
| 1.9 | `health_report_page.py` | One Streamlit page showing whether each source is healthy |
| 1.10 | `windows_daily_run.md` + `.bat` | How to run the refresh every day on Windows |
| 1.11 | `parse_email_alerts.py` | Turn saved job-alert emails (.eml files) into job rows (a safety net) |

**Not yours (context only, do not write them):** the collectors for TARGETjobs, Careerjet, Findwork, SerpAPI, Civil Service Jobs, NHS Jobs, Find a Job, eFinancialCareers, W4MP, think-tank sites, and more Workday/ATS employers. They need live probing by another tool. If I ask for one of these, refuse politely and say it is out of scope.

Build in the order shown, one piece per reply. Pieces 1.3 onward import earlier pieces only where "Depends on" says so; every other piece is fully independent.

---

## 2. THE PIECES IN DETAIL

### PIECE 1.1 - `normalise.py` (requirement: make equal jobs look equal)

**Purpose.** Pure functions that turn messy text into a standard form so that "Barclays Bank PLC" and "Barclays" and "BARCLAYS" compare equal, and "Graduate Analyst (2027 intake) - London" and "Graduate Analyst - London" are recognised as close.

**Functions to provide (exact names):**
- `norm_company(text) -> str`: lowercase; replace `&` with `and`; remove punctuation; strip legal endings (`ltd`, `limited`, `plc`, `llp`, `llc`, `inc`, `incorporated`, `corp`, `corporation`, `co`, `uk`, `group`, `holdings`, `bank` is NOT removed because "bank" can be meaningful); collapse spaces. The text `_unknown_` returns `""`.
- `norm_title(text) -> str`: lowercase; remove bracketed bits like `(m/f/d)`, `(2027 intake)`, `[Remote]`; remove a trailing ` - London`-style location after a dash **only if** the dash part matches a known UK place word list (put a short list of about 40 UK cities/regions at the top of the file); remove words like `graduate`? **NO**: do not remove meaningful words; only remove noise (the bracketed bits, extra spaces, trailing dash location). Keep year words like `2027` if they are outside brackets. Collapse spaces.
- `split_locations(text) -> list[str]`: split a location string into separate places on `;` and `|`; do not split on commas inside a place (`London, United Kingdom` is one place). `_unknown_` returns `[]`.
- `norm_place(text) -> str`: lowercase, remove the words `united kingdom`, `uk`, `england`, `greater`, `city of` and punctuation, collapse spaces, so `London, United Kingdom` -> `london`.
- `primary_place(text) -> str`: the first place in `split_locations`, normalised, or `""`.
- `strip_html_noise(text) -> str`: remove stray HTML tags and `&nbsp;`-style entities, collapse whitespace (some descriptions still carry them).

**Edge cases to handle and test:** None/empty input; `_unknown_`; unicode (`Zürich`, `São Paulo`); all-caps titles; titles that are only a bracket; very long strings (cut work off at 500 characters); company `The Co-operative Group`.

**Selftest must include at least 12 asserts**, for example: `norm_company("Barclays Bank PLC") == "barclays bank"`, `norm_company("Wise Payments Ltd") == "wise payments"`, `norm_title("Graduate Analyst (m/f/d) - London") == "graduate analyst"`, `norm_place("London, United Kingdom") == "london"`, `split_locations("London, United Kingdom; New York, NY, United States") == ["London, United Kingdom", "New York, NY, United States"]`, `norm_company("_unknown_") == ""`.

**Not allowed:** guessing missing values; a database; any dependency beyond the standard library.

---

### PIECE 1.2 - `find_duplicates.py` (requirement: the same job on several sources becomes one)

**Depends on:** 1.1 (`from normalise import ...`). If 1.1 is not present, `--demo` must still run by including a tiny fallback copy of the functions it needs and saying so on screen (but the real file imports 1.1).

**Purpose.** Given a list of job dictionaries (each with `source, job_id, title, company, location, description, apply_url, job_url, posted_date`), return **groups** of jobs that are the same real-world job, and say **why** each was grouped.

**Matching rules, in order (stop at the first that matches):**
1. **Same apply link.** If two jobs share an `apply_url` (compare after removing tracking parameters: `utm_*`, `source`, `ref`, `gh_src`, `lever-source`, `se`, `adref`, trailing slashes, `www.`, and the scheme) and the link is not on a known **search-results/redirect** domain list (put `adzuna.co.uk/jobs/land`, `jooble.org`, `reed.co.uk/jobs` result pages... in a short list at the top: links on these are NOT employer links and must not be used alone to decide). Reason: `"same apply link"`.
2. **Same company + same title + overlapping place.** `norm_company` equal and non-empty, `norm_title` equal and non-empty, and at least one `norm_place` in common (or both have no place). Reason: `"same company, title and place"`.
3. **Same company + very similar title + same primary place.** Use `difflib.SequenceMatcher` ratio >= 0.92 on `norm_title`, with the same company and the same `primary_place`. Reason: `"same company and place, title 0.xx similar"`.

**Never group when:** company is empty after normalising; the two jobs have different non-empty `primary_place`s and share no place; the titles contain different **numbers** that look like a role level or year (`Analyst 1` vs `Analyst 2`, `2026` vs `2027` programme years). Flag these as `"near but different"` in an optional second list instead of grouping.

**Performance:** the real input is tens of thousands of jobs. Do **not** compare every pair. First bucket by `norm_company` (and by apply link key), then compare only within a bucket. State the big-O reasoning in a comment. Selftest includes a speed check: 20,000 fake jobs (generated in the test) must group in under 10 seconds.

**Output:** `find_groups(jobs) -> list[Group]` where a Group has `members` (list of the job dicts), `reasons` (list of strings), and `confidence` (`"high"` for rules 1-2, `"medium"` for rule 3). Also `group_id(group) -> str`: a stable hash (use `hashlib.sha1`) of the sorted `norm_company + norm_title + primary_place` of the group's **best member**. The best member is the one with the longest description, then the most recent `posted_date`.

**Edge cases:** one job alone is a group of one; three-way matches (A=B, B=C) must end up as one group (union-find / connected components); two jobs at the same company with the same title but in different cities are different jobs; a job whose company is `_unknown_` is never grouped by rules 2-3.

**Demo:** 12 fake jobs showing every rule firing once, and 3 "near but different" cases; print the groups with reasons. **Selftest:** at least 10 asserts covering each rule, each "never group" case, and the three-way case.

---

### PIECE 1.3 - `build_merged.py` (requirement: build the one merged list)

**Depends on:** 1.1, 1.2.

**Purpose.** Read every source database (read-only), run the duplicate finder, and write `merged.sqlite` with the two tables defined in the START HERE file (Part D3). Safe to run again and again: the second run updates, never duplicates.

**Inputs.** A list at the top of the file:
```python
SOURCES = [  # (source name, path to its sqlite file)
    ("ats", r"ats/ats.sqlite"), ("reed", r"reed/reed.sqlite"), ("adzuna", r"adzuna/adzuna.sqlite"),
    ("jooble", r"jooble/jooble.sqlite"), ("prospects", r"prospects/prospects_jobs.sqlite"),
    ("totaljobs", r"totaljobs/totaljobs.sqlite"),
]
```
A source file that is missing is skipped with a printed warning; it is not an error.

**Steps and rules:**
1. Open each source file **read-only**. Read all rows of `jobs`.
2. Build `merged_id` for every job via piece 1.2's `group_id`.
3. For each group choose the "best member" (longest description, then newest posted_date). The merged row takes: `title, company, location, salary, description, apply_url` from the best member, **but** if the best member's field is `_unknown_` and another member has a real value, take the real value for that field only (never mix a description with a different job's; only fill `_unknown_` gaps, and only for `salary`, `location`, `apply_url`).
4. `apply_url`: prefer a link that is **not** on the redirect list from 1.2; if only redirect links exist, keep the redirect link.
5. `posted_date`: the **earliest** non-empty date across members. `closing_date`: the latest non-empty date. Empty if none.
6. `source_count`: number of distinct sources in the group. `merged_sources`: one row per member.
7. `full_description`: 1 if the chosen description is more than 600 characters **and** the best member's source is not `adzuna` or `jooble`; else 0. (These two give snippets.)
8. `first_seen`, `last_seen`, `status`, `closed_on`, `flags`: leave to pieces 1.4 and 1.5. If those pieces are not present, set `first_seen` and `last_seen` to today, `status` to `unknown`, `closed_on` to `''` and `flags` to `'[]'`, and print that this was done.
9. Re-run behaviour: use `merged_id` as the key. Existing merged rows keep `first_seen`; update everything else. Rows whose group vanished are **not deleted**; they are left alone (piece 1.4 decides open/closed).
10. Print a summary: rows read per source, groups, how many groups had more than one source, rows written, time taken.

**Demo:** creates three tiny fake source databases (an ATS one, a Reed one, an Adzuna one) with overlapping jobs, runs the build, prints the summary and the first 5 merged rows with their sources.

**Selftest:** at least 8 asserts: the same job in all three sources becomes one row with `source_count == 3`; `_unknown_` gap filling works; the earliest `posted_date` wins; re-running does not change the row count; a missing source file does not crash.

**Performance:** must handle 50,000 source rows in well under a minute; use `executemany` and one transaction.

---

### PIECE 1.4 - `job_lifecycle.py` (requirement: new, still open, closed)

**Purpose.** Work out for every merged job: `first_seen`, `last_seen`, `status` (`open` / `closed` / `unknown`) and `closed_on`.

**Source types matter (this is the key rule).** Sources fall into two kinds, set in a dictionary at the top of the file:
- **Complete-feed sources** (`ats`, `prospects`): each run fetches the employer's whole current list. A job that was present before and is **absent from the latest complete run** has closed.
- **Search sources** (`reed`, `adzuna`, `jooble`, `totaljobs`): a run only sees one search, so absence proves nothing. A job here is closed only when its `closing_date` is in the past.

**Inputs.** A table `seen_log(day TEXT, source TEXT, job_id TEXT)` that the build writes (this piece also provides `record_seen(conn, day, rows)` to write it), plus `merged.sqlite`.

**Rules:**
1. `first_seen` = earliest day any member was in `seen_log`; never changes after.
2. `last_seen` = latest day any member was in `seen_log`.
3. A merged job is `open` if **any** member is currently open, `closed` if **all** members are closed, otherwise `unknown`.
4. A complete-feed member is open if it is in the latest complete run for its source, closed if it was seen before but is not in that latest run.
5. A search-source member is `closed` only if its `closing_date` is a past date; otherwise `unknown` (not open: we cannot prove it).
6. `closed_on` = the day the merged job first became `closed` (never overwritten once set).
7. A closed job that reappears (a later run contains it) is set back to `open` and `closed_on` is cleared; record this in a small `lifecycle_events(merged_id, day, event)` table (`appeared`, `closed`, `reopened`).

**Demo:** simulate 4 days of runs with a few jobs appearing, vanishing and reappearing; print a table of statuses per day. **Selftest:** at least 8 asserts including "a search-source job absent from a run stays unknown", "complete-feed absence closes a job", "reappearing job reopens", and "closed_on is never overwritten".

---

### PIECE 1.5 - `suspicious_flags.py` (requirement: flag ghost, scam and repost jobs; never delete)

**Purpose.** A pure function `flag_job(job, history=None) -> list[str]` returning flag names, and a command that writes them into `jobs_merged.flags` as JSON. **It never deletes or hides anything.** Flags are warnings for a human.

**Flags and exact rules (each is its own small function with a docstring):**
- `no_company`: company is `_unknown_`/empty.
- `no_apply_link`: apply_url empty.
- `vague_description`: description is `_unknown_`, or under 200 characters **and** `full_description == 1`.
- `pay_to_apply`: description or title contains phrases like `registration fee`, `pay a fee`, `training fee`, `deposit required`, `send money`, `buy equipment`.
- `too_good_pay`: a salary figure above £150,000 in a job whose title contains `graduate`, `intern`, `trainee` or `assistant`; or the words `earn up to £` followed by a figure with `per week` or `per day` over £1,000.
- `personal_contact_only`: the only contact is a free email (gmail/hotmail/yahoo/outlook) or a WhatsApp/Telegram number.
- `urgent_hiring_spam`: three or more of `urgent`, `immediate start`, `no experience`, `apply now`, `guaranteed`, `limited places`.
- `possible_repost`: needs `history`: the same company and normalised title (from 1.1) was first seen more than 60 days ago and has appeared as at least 3 separate `merged_id`s.
- `very_old`: `posted_date` is more than 120 days before today and the job is not marked closed.
- `closing_date_passed`: closing date in the past but status not `closed`.
- `agency_listing`: company name contains `recruitment`, `resourcing`, `staffing`, `talent`, `search & selection` (informational, not a warning; the page shows it in a different colour).

Each flag returns **why** (a short text) via a second function `explain_flags(job, history) -> dict[flag, reason]` so a person can see why. All word lists sit at the top of the file and are easy to edit.

**Demo:** 15 fake jobs, one for each flag plus clean ones; prints a table. **Selftest:** at least 14 asserts, one per flag firing and at least four "clean job gets no flags" cases (including a legitimate high-paying role at a hedge fund, which must **not** be flagged `too_good_pay`, because the rule requires graduate/intern/trainee/assistant in the title).

---

### PIECE 1.6 - `parse_job_page.py` (requirement: get the full description from a saved job page)

**Purpose.** A pure function `parse_job_page(html: str, url: str = "") -> dict` that extracts what it can from a job web page's HTML text. **It does no web requests.** (Fetching is the separate piece 1.7.)

**Extraction order (stop at the first that gives a description of 150+ characters):**
1. **JSON-LD:** find every `<script type="application/ld+json">`, parse JSON (handle a list, `@graph` wrappers, and invalid JSON by skipping it), find an object whose `@type` is `JobPosting` (or a list containing it). Read: `title`, `description` (HTML: strip to text, keep paragraph and list breaks as newlines), `hiringOrganization.name`, `jobLocation` (address locality/region/country, possibly a list), `datePosted`, `validThrough`, `employmentType`, `baseSalary` (`value.minValue`, `maxValue`, `unitText`, `currency`), `applicantLocationRequirements`, `directApply`, `identifier`.
2. **Microdata / meta tags:** `og:description` and `meta name="description"` as a last-resort **short** description (flag the result `description_is_short: True`).
3. **Visible text fallback:** the text of the largest block under an element whose id/class contains `job-description`, `jobDescription`, `description`, `posting`, or the `<main>` or `<article>` tag. Strip scripts, styles, navigation, footer, cookie banners.

**Output keys (always all present):** `title, company, location, description, posted_date, closing_date, salary, employment_type, apply_url, method` (`"json-ld"` / `"meta"` / `"visible-text"` / `"none"`), `description_is_short` (bool), `notes` (list of short strings about anything odd). Unknown text = `_unknown_`; dates are converted to ISO `YYYY-MM-DD` when parseable, else `""`.

**Detect blocked pages (very important):** if the HTML looks like a **block or verification page** (contains phrases such as `verify you are human`, `captcha`, `access denied`, `unusual traffic`, `enable javascript and cookies`, `just a moment`, or the page text is under 400 characters with such words), return `method = "blocked"`, all fields `_unknown_`, and a note. The code must **not** try to get around it.

**Demo:** it writes four small fake HTML pages to a temp folder (one with JSON-LD, one with only meta tags, one with only visible text, one that is a verification page), parses all four and prints the results side by side. **Selftest:** at least 10 asserts: each method, the blocked detection, a salary range with `unitText: YEAR`, a location list, invalid JSON-LD being skipped, HTML entities decoded.

**Allowed library:** `beautifulsoup4` (and the standard `json`, `re`, `html`). Give the install line.

---

### PIECE 1.7 - `fetch_one_page.py` (requirement: politely fetch ONE job page)

**Depends on:** nothing (it only returns HTML text; 1.6 parses it).

**Purpose.** `fetch_page(url) -> dict` returns `{"ok": bool, "status": int, "html": str, "note": str}` for a single URL, and a small command line `python fetch_one_page.py <url>` that fetches one URL and saves the HTML into a `pages/` folder next to the script, named by a hash of the URL.

**Rules (all mandatory):**
- **One request per call.** No crawling, no following links, no loops over many URLs inside this file. (If I want many, another tool loops and calls this politely.)
- Identify honestly: a plain `User-Agent` such as `PersonalJobFinder/1.0 (personal use)`. **Do not pretend to be a browser.**
- Timeout 20 seconds. Follow at most 3 redirects. Reject non-HTTP(S) URLs. Reject URLs pointing at local or private addresses (`localhost`, `127.*`, `10.*`, `192.168.*`, `169.254.*`).
- Respect `robots.txt` for that site: fetch it once (also one request), and if the URL's path is disallowed for `*`, **do not fetch**; return `ok=False, note="disallowed by robots.txt"`.
- If the response is 403, 429, 503, or the page looks like a verification/CAPTCHA page (reuse a small copy of the blocked-phrase list), **stop**: return `ok=False` with a note and **do nothing else**. No retry, no changed headers, no proxies, no waiting loops. A person decides what to do.
- Keep at most 2 MB of the response; ignore non-HTML content types.

**Demo (no internet needed):** start a tiny local HTTP server in a thread that serves a good page, a 403, a redirect loop and a slow page; run `fetch_page` against it and print the outcomes. **Selftest:** at least 8 asserts against that local server: good page, 403 stops without retry, private address rejected, non-HTTP scheme rejected, redirect limit, timeout, robots disallow, oversized body truncated.

---

### PIECE 1.8 - `refresh_all.py` (requirement: run every collector in order, log, carry on if one fails)

**Purpose.** A small runner that runs a list of commands one after another, records what happened, and **continues if one fails**. **It does not contain any collector code.** The collectors already exist as scripts that I will list in a constant.

**The list (put at the top; I will edit it):**
```python
STEPS = [  # (name, folder, command list, max seconds)
    ("ats bulk", "ats", ["python", "-u", "bulk.py"], 3600),
    ("ats harvest workday", "ats", ["python", "-u", "harvest.py"], 3600),
    ("reed graduate", "reed", ["python", "-u", "reed.py", "--graduate"], 1800),
    ("adzuna graduate", "adzuna", ["python", "-u", "adzuna.py", "--category", "graduate-jobs"], 1800),
    ("merge", ".", ["python", "-u", "build_merged.py"], 1800),
]
```
**Behaviour:**
- Run each step with `subprocess.run`, working directory = its folder, with `PYTHONIOENCODING=utf-8`, a timeout, output captured **and written to a per-run log file** `logs/refresh_YYYY-MM-DD_HHMM.log` (also streamed to the console).
- A step that exits non-zero, times out, or cannot start is recorded as failed and the run **moves on to the next step** (except: if the "merge" step's inputs all failed, say so clearly).
- Exit code `2` from a step means "stopped because a quota was reached"; record it as `quota` (a warning, not an error).
- Write a table `run_history(run_id TEXT, step TEXT, started TEXT, ended TEXT, outcome TEXT, seconds REAL, last_lines TEXT)` into `run_history.sqlite`; `outcome` is one of `ok`, `failed`, `timeout`, `quota`, `skipped`.
- Options: `--only "name1,name2"`, `--skip "name"`, `--dry-run` (print what would run, run nothing).
- Print a final summary table: step, outcome, seconds.

**Demo:** run with five fake steps that are tiny Python one-liners (one succeeds, one fails, one times out after 2 seconds, one exits with code 2, one succeeds) so I can see all outcomes. **Selftest:** at least 8 asserts on the outcomes, that failures do not stop the run, `--dry-run` runs nothing, `--only` and `--skip` work.

---

### PIECE 1.9 - `health_report_page.py` (requirement: warn me when a source silently breaks)

**Streamlit page. Stand-alone: not a part of any app.**

**Purpose.** One page reading `run_history.sqlite` (from 1.8) and `source_daily_counts(day TEXT, source TEXT, jobs INTEGER)` (this page also provides a `record_counts(...)` helper and a small demo that fills it) and showing whether each source is healthy.

**Checks and rules (each shown as a green / amber / red row with a plain-English reason):**
- **Stale:** the source's last `ok` step was more than 2 days ago (amber), more than 5 days ago (red).
- **Failed last run:** the most recent outcome is `failed` or `timeout` (red); `quota` is amber.
- **Sudden drop:** today's job count is more than 30% below the average of the previous 7 days (amber), more than 60% below (red).
- **Zero results:** today's count is 0 and the average of the previous 7 days is more than 0 (red).
- **Sudden surge:** more than 3x the 7-day average (amber; may mean a duplicate or a change in how the source works).
- **Never run:** the source is in the settings list but has no history (grey).

**Page layout (nothing more):** the banner; a summary line (`3 healthy, 1 amber, 1 red`); one table of sources with status, last ok run, today's count, 7-day average, reason; a line chart of job counts per source over the last 30 days; an expander with the last 20 rows of `run_history` and the last lines of the log of any failed step.

**Demo:** builds fake history where one source has failed twice, one has dropped by 70%, one is stale, and the rest are healthy. **Selftest:** the status rules as pure functions (`source_status(history, counts) -> (colour, reason)`) with at least 12 asserts, including boundary values (exactly 30% drop, exactly 2 days).

---

### PIECE 1.10 - `windows_daily_run.md` plus `daily_refresh.bat` (requirement: run it every day)

**Not Python. Two small files plus plain instructions.**
- `daily_refresh.bat`: changes to the project folder (path in one variable at the top), activates the virtual environment if a `venv\Scripts\activate.bat` exists, runs `python refresh_all.py`, and appends the date/time and the exit code to `logs\daily_task.log`.
- `windows_daily_run.md`: step-by-step **for a beginner**, with exact menu names: how to open Task Scheduler, create a Basic Task, a daily trigger at a time I choose, the action "Start a program" pointing at the `.bat` file, "Start in" folder, the setting "Run whether user is logged on or not" and what it implies, "Run task as soon as possible after a scheduled start is missed", how to test it by right-clicking Run, where to find the log, how to turn it off, and what to do if the laptop is asleep. Include a short troubleshooting list (task ran but nothing happened; exit code 0x1; path with spaces; Python not found).
- Mention that the computer must be on, and that a daily run uses API quota (Reed 1,000 calls a day, Jooble 500 for life), so the default list should stay light.

---

### PIECE 1.11 - `parse_email_alerts.py` (requirement: safety net from job-alert emails)

**Purpose.** Read `.eml` files saved from job-alert emails (a folder I point it to) and turn each alert into job-shaped rows, so that I get jobs even from a site I cannot scrape. **No email login, no email access: files only.**

**Rules:**
- Input folder `alerts/` of `.eml` files. Use the standard `email` library (`email.policy.default`). Handle `multipart/alternative`, quoted-printable and base64, HTML-only emails, and non-UTF-8 encodings.
- For each email find job links: in the HTML part, every `<a>` whose text looks like a job title (3 to 15 words, not `unsubscribe`, `view all`, `manage`, `privacy`) and whose URL is not an unsubscribe/tracking-only link. Also read the nearby text for company and location where the pattern `Title - Company - Location` or `Title at Company, Location` is found. Unknown parts are `_unknown_`; never guess.
- Unwrap common **tracking redirect links** only by reading a parameter that already contains the real URL (for example a `url=` or `u=` query parameter). **Do not visit the link to find out where it goes.**
- Output: a SQLite file `email_alerts.sqlite` with the same `jobs` table as the sources (`source = "email"`, `job_id` = hash of the link), `description = _unknown_`, `posted_date` = the email's Date header as ISO date, plus a table `email_files(filename, sender, subject, date, jobs_found)`.
- Re-running on the same folder must not duplicate (key is the job id).
- Print a summary: emails read, emails with no jobs found (with the subject so I can see why), jobs found.

**Demo:** writes five fake `.eml` files in different styles (HTML list, plain-text list, quoted-printable, tracking-wrapped links, an email with no jobs), parses them and prints the result. **Selftest:** at least 10 asserts including the tracking unwrap, no network access happening, and idempotent re-run.

---

## 3. FINISHING CHECKLIST FOR EVERY CHAPTER 1 REPLY (read before sending each reply)

Before you send any reply, check each line. If any answer is "no", fix the reply:
- [ ] Is this reply **one piece only**, in one file (two at most), with the header block naming the piece ID and requirement?
- [ ] Does the file **run alone** with `--demo` and `--selftest`, using only fake data?
- [ ] Did I avoid creating an app, a menu, a home page, a framework, shared base code or any "tying together"?
- [ ] Is there **no** live website/API code (except the single polite fetch in 1.7)?
- [ ] Are unknowns stored as `_unknown_`, dates ISO, real data opened read-only, no secrets in code?
- [ ] Did I include "What I should see", "Assumptions", "Suggestions (not built)", "Integration notes"?
- [ ] Did I stop at the end and wait for "next"?

**One more time: INDIVIDUAL PIECES, ONE FILE THAT RUNS ALONE, LABELLED WITH ITS REQUIREMENT. NOT AN APP. NO TYING TOGETHER.**

Start with **Piece 1.1** when I say "start".
