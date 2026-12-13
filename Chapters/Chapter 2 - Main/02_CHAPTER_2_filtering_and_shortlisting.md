# CHAPTER 2: FILTERING AND SHORTLISTING (paste after the START HERE file)

> **THE ONE RULE, restated for this chapter: you are NOT building an application. You are building INDIVIDUAL, STAND-ALONE, LABELLED PIECES, one per reply, each one file that runs alone with `--demo` and `--selftest`. No main app, no navigation, no sidebar linking pages, no framework, no shared base code, no tying pieces together. I connect them later with another tool.**

## 1. What Chapter 2 is

Chapter 1 gives me one merged list of tens of thousands of jobs (`merged.sqlite`, defined in the START HERE file, Part D3). Chapter 2 is how I **narrow that to the few jobs that suit me, and save the good ones**.

I want jobs in **finance** (investment banking, asset management, trading/quant, risk, audit/tax/accounting, consulting, regulators/central banks, fintech) and **politics / public policy** (policy research, think tanks, civil service, parliament and MP offices, regulation, public affairs, charities/NGOs, economics research), **entry level** (graduate schemes, internships, placements, trainee, junior, analyst), in the UK.

### Ground rules for every Chapter 2 piece
- Each piece **works alone on its own fake demo data**. Where a piece reads `merged.sqlite`, `--demo` builds a tiny fake one (about 60 rows) with realistic mess: multi-place locations, `_unknown_` fields, snippet-only descriptions, salaries in many text formats.
- **A piece must not import another piece.** If two pieces need the same small helper (for example parsing a salary), **each file includes its own copy** and says so in a comment. Duplication is fine. I will remove the duplication when I connect the pieces; you must not "share code" between them. (This is part of THE ONE RULE: no shared base code.)
- My personal choices (criteria, shortlist, notes) are stored in **their own files**, never inside `merged.sqlite`, so the merged list can be rebuilt without losing them.
- Pages must handle **30,000+ rows**: filter and page in SQL (`WHERE`, `ORDER BY`, `LIMIT`/`OFFSET`). Never load the whole table into a DataFrame.

### Pieces in this chapter

| ID | File | One-line job |
|---|---|---|
| 2.1 | `salary_parser.py` | Turn free-text salary into numbers, honestly |
| 2.2 | `criteria_profile.py` | Page to set my criteria; saves `profile.json` |
| 2.3 | `classify_job.py` | Tag a job with sectors and entry level, with evidence |
| 2.4 | `score_job.py` | Score a job 0-100 against my criteria, with a breakdown |
| 2.5 | `compute_scores.py` | Score every merged job in a batch; write `job_scores` |
| 2.6 | `shortlist_store.py` | Save / maybe / ignore states and notes, in my own file |
| 2.7 | `page_browse_jobs.py` | Page to filter, sort and act on jobs |
| 2.8 | `page_shortlist.py` | Page to review and manage my shortlist |
| 2.9 | `page_new_since_visit.py` | Page showing what is new since I last looked |
| 2.10 | `full_description_queue.py` | Remember which shortlisted jobs need their full text fetched |
| 2.11 | `export_jobs.py` | Export a filtered view or my shortlist to CSV |

Build them in this order, one per reply.

---

## 2. THE PIECES IN DETAIL

### PIECE 2.1 - `salary_parser.py` (requirement: understand salary text without guessing)

**Purpose.** A pure function `parse_salary(text) -> dict` that turns free-text salary into structured numbers and says how much to trust them.

**Return keys (always all present):**
`min` (float or None), `max` (float or None), `currency` (`"GBP"` or `""`), `period` (`"year"`, `"month"`, `"week"`, `"day"`, `"hour"`, or `"unknown"`), `annual_min`, `annual_max` (floats or None; set **only** when `period == "year"`), `estimate_annual_min`, `estimate_annual_max` (floats or None; set when the period is month/week/day/hour, **using the constants below and clearly labelled as an estimate**), `trust` (`"stated"`, `"estimated_by_source"`, `"unreliable"`, `"unknown"`), `notes` (list of short strings).

**Constants (top of file, editable):** `DAYS_PER_YEAR = 260`, `WEEKS_PER_YEAR = 52`, `MONTHS_PER_YEAR = 12`, `HOURS_PER_YEAR = 1950` (37.5 hours x 52). Hourly/daily conversions are **estimates** and are only ever put in the `estimate_*` fields, never in `annual_*`.

**Formats to handle (all must be in the selftest):**
- `£30,000 - £35,000`, `£30k-£35k`, `£30,000 to £35,000`, `30000-35000`, `£45,500`, `£45k`
- `£180.00 - £220.00 per day`, `£12.50 per hour`, `£2,500 per month`, `£500 per week`, `£23,000 per annum`, `£23,000 p.a.`, `£23,000 a year`
- `up to £40,000` (max only), `from £30,000` / `£30,000+` (min only), `£30,000 plus bonus` (min = 30000, note `bonus mentioned`)
- `Competitive`, `Negotiable`, `DOE`, `Attractive package`, `_unknown_`, empty string (all give `min = max = None`, `trust = "unknown"`)
- Flags added by my sources: text ending `(estimated)` -> `trust = "estimated_by_source"`; `(unreliable)` -> `trust = "unreliable"`; `(period not stated; not an annual figure)` -> `period = "unknown"`, `trust = "unreliable"`, and **no** annual or estimate numbers.
- A bare number with no period: treat as annual **only if** the number is 10,000 or more; below that, `period = "unknown"` and a note `number too small to be an annual salary`.
- Euro/dollar symbols: `currency = ""`, all numbers None, note `not GBP`.
- Ranges where min > max: swap them and add a note.

**Never do:** guess a period; convert a number with `period == "unknown"`; treat `Competitive` as a number.

**Demo:** prints a table of 30 sample strings and what each parsed to. **Selftest:** at least 25 asserts (one per format above plus the boundary 9,999 / 10,000).

---

### PIECE 2.2 - `criteria_profile.py` (requirement: one place to say what suits me)

**Streamlit page. Stand-alone.** It reads and writes `profile.json` next to the script (in `--demo` it uses a sample profile with fake values and writes `profile_demo.json`).

**Profile fields (design the JSON exactly like this; show it on the page in an expander):**
```json
{
  "version": 1,
  "graduation_year": 2027,
  "target_sectors": ["Investment banking", "Asset management", "Public policy"],
  "must_have_keywords": [],
  "avoid_keywords": ["unpaid", "commission only"],
  "levels_wanted": ["graduate scheme", "internship", "placement", "junior"],
  "max_years_experience_required": 1,
  "locations": [{"place": "London", "weight": 1.0}, {"place": "Edinburgh", "weight": 0.6}],
  "remote_ok": true,
  "min_annual_salary": 25000,
  "unknown_salary_policy": "include",
  "use_estimated_salaries": false,
  "company_types_preferred": ["bank", "asset manager", "regulator", "think tank"],
  "company_types_avoid": ["recruitment agency"],
  "favourite_employers": [],
  "blocked_employers": [],
  "deal_breakers": [],
  "weights": {"sector": 35, "level": 25, "location": 15, "salary": 10, "company": 10, "freshness": 5}
}
```
**The set of sectors offered as choices** (fixed list at the top of the file, one place to edit): Investment banking; Asset management; Trading and quant; Risk and compliance; Audit, tax and accounting; Consulting and strategy; Central banks and regulators; Fintech; Insurance; Public policy; Think tanks and research; Civil service and government; Parliament and political offices; Public affairs and lobbying; Charity and NGO; Economics research.
**Levels offered:** graduate scheme; internship; placement; apprenticeship; trainee; junior; analyst; entry level.
**Company types offered:** bank; asset manager; hedge fund / trading firm; consultancy; accounting firm; insurer; fintech / start-up; regulator; central bank; government department; think tank; charity / NGO; university / research; recruitment agency; other.

**Page rules:** form widgets for every field; **weights must sum to 100** (show the running total and block saving otherwise); `min_annual_salary` of 0 means "no minimum"; validation messages in plain English next to the field; a **Save** button that writes the file **atomically** (write to a temporary file, then replace); a **Download profile** button; an **Upload profile** that validates before accepting; an expander "What each setting does" in plain words; a "Load sample profile" button.

**Also provide pure functions** `load_profile(path)`, `validate_profile(dict) -> list[str]` (list of problems, empty if fine), `save_profile(dict, path)`, and `profile_hash(dict) -> str` (hash of the scoring-relevant fields, so other pieces can tell when scores are out of date).

**Selftest:** at least 10 asserts: valid sample passes; weights not summing to 100 fail; unknown sector fails; empty targets allowed; hash changes when a scoring field changes and does not change when only `version` changes; atomic save leaves no temp file.

---

### PIECE 2.3 - `classify_job.py` (requirement: say what sector and level a job is, and why)

**Purpose.** Pure function `classify_job(title, description, company, full_description) -> dict` giving sector tags and a level, **each with the exact words that triggered it** (the evidence), so I can see why.

**Keywords live in a dictionary at the top of the file** (one place to edit): for each sector in the fixed list from piece 2.2, a list of strong terms (worth more) and weak terms (worth less). Write sensible UK-specific lists yourself (for example for "Investment banking": strong `investment banking`, `m&a`, `mergers and acquisitions`, `capital markets`, `equity research`, `debt capital markets`, `corporate finance`; weak `analyst`, `financial modelling`, `valuation`). For "Public policy": strong `policy`, `public affairs`, `public policy`, `regulation`, `consultation`; weak `research`, `stakeholder`, `government`. Include `Civil Service`, `Fast Stream`, `MP`, `Parliament`, `think tank`, `lobbying`, `select committee`, `Treasury`, `Bank of England`, `FCA`, `PRA` in the right sectors.

**Rules:**
- Search the **title** (weight 3x) and, **only if `full_description` is true**, the description (1x). If the description is only a snippet, search it but cap its total contribution at 1 point and note `snippet only`.
- Word-boundary matching (so `risk` does not match `brisk`, `MP` does not match `simple`); case-insensitive but allow all-caps abbreviations only as whole words.
- A sector is returned if its points reach a threshold; return the top 3 with `{name, points, evidence: [matched terms], where: "title"/"description"}`.
- **Level:** return the best of `graduate scheme`, `internship`, `placement`, `apprenticeship`, `trainee`, `junior`, `analyst`, `entry level`, `experienced` or `unclear`, with evidence. Signals for experienced: `senior`, `head of`, `director`, `vice president`, `VP`, `principal`, `lead`, `manager` (unless `graduate manager scheme`), and phrases like `3+ years`, `5 years' experience`, `minimum of 2 years`. Extract `years_required` (int) from patterns like `at least 3 years`, `3-5 years`, `minimum 2 years`, `5+ years`; the **lower number**; otherwise `None`.
- **Conflicts:** `Graduate Programme Manager` (a manager of the programme) vs `Manager`; `Intern Programme Lead`. Handle by a short list of exceptions and test them.
- Also return `company_type_guess`: from the company name only (`bank`, `capital`, `partners`, `asset management`, `consulting`, `llp`, `recruitment`, `resourcing`, `trust`, `foundation`, `council`, `department`, `ministry`), with evidence, or `"unknown"`. Mark it a guess in a key `company_type_is_guess: True`.
- Missing input (`_unknown_`) must not crash and must return empty tags with `notes: ["no title"]` etc.

**Demo:** 25 fake jobs, printing tags and evidence in a table. **Selftest:** at least 20 asserts, including the word-boundary cases, the `graduate manager` exception, `years_required` extraction for 5 phrasings, snippet-only cap, and a job that matches nothing.

---

### PIECE 2.4 - `score_job.py` (requirement: a relevance score with reasons)

**Purpose.** Pure function `score_job(job, classification, profile, today) -> dict` returning:
`{"score": 0-100 (int), "excluded": bool, "exclusion_reasons": [..], "breakdown": [{"part": "sector", "points": 28.0, "max": 35, "reason": "matches Public policy via title words 'policy','consultation'"}, ...]}`.

`job` is a dict with the `jobs_merged` fields; `classification` is the output shape of piece 2.3; `profile` is the JSON of piece 2.2. (Because pieces must not import each other, this file **describes these shapes in comments and uses them as plain dicts**; the demo hard-codes sample ones. It also includes its own small copy of a salary reader, noted as a copy of 2.1.)

**Hard exclusions first (score 0, `excluded = True`, with reason):** the employer is in `blocked_employers`; a `deal_breakers` or `avoid_keywords` word is in the title or description; `status == "closed"`; `years_required` greater than `max_years_experience_required`; level is `experienced` and the profile only wants entry levels; the job's only places are outside the UK (judged from the location text; if unsure, do **not** exclude, mark in notes); `company_type` in `company_types_avoid` when the type is known **and** not a guess.

**Scored parts, each limited by the profile's weights:**
- **sector** (default max 35): full points if a classified sector is in `target_sectors` (scaled by the sector's points, capped at the max); 0 if none; `must_have_keywords` present adds up to 20% extra within the cap.
- **level** (25): full for a level in `levels_wanted`; half for `analyst`/`entry level` when not listed; 0 for `unclear` or `experienced`.
- **location** (15): the best weight among the job's places that match `locations` (match on normalised place words); `remote_ok` and the job says remote/hybrid: full weight; places unknown: 40% and note `place unknown`.
- **salary** (10): use the annual figure from the parser (true annual only, unless `use_estimated_salaries`); meets `min_annual_salary`: full; below: scaled down to 0 at 70% of the minimum; unknown: follows `unknown_salary_policy` (`include` = 50% of the points, `exclude` = excluded, `neutral` = 50%).
- **company** (10): `favourite_employers` full; preferred `company_types_preferred` 70%; else 0.
- **freshness** (5): posted within 7 days full, within 30 days half, otherwise 0; unknown posted date 40%.
- **Penalties** (subtract up to 15 total): flags such as `no_apply_link`, `pay_to_apply`, `vague_description` (each a fixed number of points, list at the top).
- `score` = the rounded sum, limited to 0-100.

**Rules:** every part **must** give a `reason` in plain English. A weight of 0 turns a part off. If the weights do not sum to 100, **normalise** them and say so in a note. Never crash on missing fields.

**Demo:** 12 fake jobs and a sample profile; prints each job with its score and breakdown, and shows two excluded ones with reasons. **Selftest:** at least 20 asserts: every exclusion reason, each scored part at its boundaries, unknown salary under each policy, normalised weights, and that the same input always gives the same score.

---

### PIECE 2.5 - `compute_scores.py` (requirement: score every job in a batch)

**Purpose.** Reads `merged.sqlite`, `profile.json`, classifies and scores every `open` or `unknown`-status job, and writes a table `job_scores` **in its own file `scores.sqlite`** (not in `merged.sqlite`).

`job_scores(merged_id TEXT PRIMARY KEY, score INTEGER, excluded INTEGER, sectors TEXT, level TEXT, years_required INTEGER, breakdown TEXT, computed_on TEXT, profile_hash TEXT)` (JSON in the text columns).

**Rules:** includes its own copies of the classifier, the salary reader and the scorer (comment: "copies of pieces 2.1, 2.3, 2.4; to be de-duplicated when connected"). Only recompute rows whose job text changed or whose `profile_hash` is out of date (`--force` recomputes all). Handles 30,000 rows in under 60 seconds (batch reads, `executemany`, one transaction). Prints: rows scored, rows skipped, rows excluded and the top 5 exclusion reasons, score histogram in text (0-9, 10-19, ...), time taken.

**Demo:** builds a fake `merged.sqlite` with 300 rows and a sample profile, runs, prints the histogram. **Selftest:** at least 8 asserts: only stale rows recompute; changing a profile weight recomputes everything; closed jobs are excluded; idempotent.

---

### PIECE 2.6 - `shortlist_store.py` (requirement: remember my decisions)

**Purpose.** A small library file with a `--demo`/`--selftest` command line (no page). It stores my choices in `shortlist.sqlite`, **separate from the merged list**.

**Table:** `shortlist(merged_id TEXT PRIMARY KEY, state TEXT, note TEXT, updated TEXT, snapshot_title TEXT, snapshot_company TEXT, snapshot_location TEXT, snapshot_apply_url TEXT, snapshot_description TEXT)` and `shortlist_history(merged_id, state, note, changed_on)` (every change appended).

**States:** `saved`, `interested`, `maybe`, `ignored`. (Applying and its statuses belong to Chapter 4, not here.) A job has at most one state; changing it appends to the history.

**Functions (exact names):** `set_state(conn, merged_id, state, note="", snapshot=None)`; `get_state(conn, merged_id)`; `list_by_state(conn, state, limit, offset)`; `counts(conn)`; `states_for(conn, ids) -> dict` (fast bulk lookup for page rendering); `add_note(conn, merged_id, note)`; `relink(conn, merged_conn)`: for shortlisted `merged_id`s that no longer exist in a rebuilt merged list, try to find the same job by normalised company + title + place and update the id, **reporting each relink and each failure; never delete a shortlist entry**.

**Rules:** the snapshot is saved the first time a job is shortlisted so the entry still makes sense if the merged list changes; validate states; notes are free text, limited to 5,000 characters.

**Selftest:** at least 12 asserts: state change history, bulk lookup, relink success and failure, invalid state rejected, snapshot persisted, ignoring then saving, counts.

---

### PIECE 2.7 - `page_browse_jobs.py` (requirement: browse, filter and act)

**Streamlit page. Stand-alone. NOT an app: one page, one requirement. No sidebar menu, no multi-page navigation.**

**Reads:** `merged.sqlite` (read-only), `scores.sqlite`, `shortlist.sqlite`. **Writes:** only `shortlist.sqlite`. In `--demo` it builds fake versions of all three.

**Layout and behaviour:**
- Banner and "what this piece does" expander (see Part C of the START HERE file).
- **Filter row (all applied in SQL):** text search in title/company; minimum score (slider); sector (multi-select from the scored sectors); level (multi-select); location text contains; open only (default on); hide excluded (default on); hide flagged (multi-select of flag names to hide); only jobs on 2+ sources; posted within N days; show/hide jobs already ignored.
- **Sort:** by score (default), newest, company A-Z.
- **Table:** 25 rows per page with Previous/Next and "page X of Y"; columns: score, title, company, location (shortened), salary, posted, sources, flags, my state. Show the **count of matches** above the table.
- **Detail panel:** selecting a row (use `st.dataframe(..., on_select="rerun", selection_mode="single-row")`) shows below the table: full description (an expander; for a snippet show a clear "snippet only" warning), all sources with links, flags and why, the score breakdown, and four buttons: **Save**, **Interested**, **Maybe**, **Ignore**, plus a note box. Buttons write to `shortlist.sqlite` and the table's "my state" column updates.
- Remember filter values in `st.session_state` so changing one does not reset the others.

**Performance:** no full-table loads; a `COUNT(*)` for the match count; indexes created on the columns used for filtering if missing (in a copy of the data for demo; for the real read-only file, do not create indexes, and say so in the notes).

**Selftest (not the page):** the function that builds the SQL from the filter values, `build_query(filters) -> (sql, params)`, with at least 12 asserts including SQL-injection safety (all values go through parameters), every filter, sorting, paging offsets.

---

### PIECE 2.8 - `page_shortlist.py` (requirement: review and manage my shortlist)

**Streamlit page. Stand-alone. One page, one requirement. Not an app.**

**Reads and writes** `shortlist.sqlite` (and reads `merged.sqlite` read-only to show current data where the job still exists).

**Behaviour:** tabs for `saved`, `interested`, `maybe`, `ignored` with counts; each entry as a card: title, company, location, salary, deadline if known (with a **days left** badge, red under 7 days, grey if unknown), apply link, my note (editable), state buttons to move it between states, and a history expander. A job whose merged row has **closed** since being shortlisted shows a clear red "This job appears to have closed" label (never hidden). Entries whose id is no longer in the merged list show the saved snapshot with a "no longer in the current list" label and a **Relink** button. Sort within a tab by deadline (soonest first, unknown last), or by when it was added. A text filter. A button "Copy list as text" (show a text box with one line per job: `Company | Title | Location | Deadline | Link`).

**Selftest:** the pure functions that group and sort entries (`sort_entries`, `days_left`) with at least 10 asserts (deadline today, past, unknown, tie-breaking).

---

### PIECE 2.9 - `page_new_since_visit.py` (requirement: what is new since I last looked)

**Streamlit page. Stand-alone.** Reads `merged.sqlite` (read-only), `scores.sqlite`, `shortlist.sqlite`; stores the "last visit" time in `visits.json`.

**Behaviour:** a header `New since <date of last visit> (N jobs)`; shows **new jobs with first_seen after the last visit**, sorted by score, excluding excluded and ignored jobs, minimum score slider (default 40). Groups: "Strong matches (score 70+)", "Good (50-69)", "Other". Each row has the same Save/Maybe/Ignore buttons. A button **Mark everything as seen** (sets last visit to now; asks for confirmation). Also a second section: **jobs on my shortlist that have changed**: closed since last visit, or deadline within 7 days. First ever visit: treat "last visit" as 7 days ago and say so on screen. The last-visit time is only updated when I press the button, **not** when the page loads (so reloading does not lose the list).

**Selftest:** the date logic as pure functions (`new_since(rows, last_visit)`, `bucket(score)`) with at least 8 asserts.

---

### PIECE 2.10 - `full_description_queue.py` (requirement: remember which jobs need their full text)

**Purpose.** Aggregator jobs have only a short snippet. When I shortlist one, the full text must be fetched by another tool later. This small file keeps the **queue**, nothing else.

**Table (in `shortlist.sqlite` or its own `queue.sqlite`; choose its own and say so):** `fetch_queue(merged_id TEXT PRIMARY KEY, url TEXT, requested_on TEXT, status TEXT, attempts INTEGER, last_note TEXT, text TEXT, fetched_on TEXT)`; statuses `waiting`, `done`, `blocked`, `failed`, `not_needed`.

**Functions:** `enqueue_if_needed(conn, merged_row)` (only if `full_description == 0` and an apply/job URL exists; otherwise `not_needed`), `next_batch(conn, n)`, `mark_done(conn, merged_id, text)`, `mark_blocked(conn, merged_id, note)` (a blocked job is **never retried automatically**; a human must reset it), `reset(conn, merged_id)`, `stats(conn)`. **It performs no web requests.** Another tool fetches the pages and calls `mark_done`.

**Selftest:** at least 10 asserts: not-needed rule, no duplicate queue entries, blocked is never returned by `next_batch`, attempts counted, reset works.

---

### PIECE 2.11 - `export_jobs.py` (requirement: get my list out)

**Purpose.** Command line `python export_jobs.py --state saved --out saved.csv` and a function `export_rows(rows, path)`.

**Rules:** CSV in UTF-8 **with BOM** so Excel opens it correctly; columns: `company, title, location, salary, deadline, score, state, note, apply_url, sources`; unknown stays `_unknown_`; a header row; dates ISO; commas and quotes and newlines in fields are handled by the `csv` module; never overwrite an existing file unless `--overwrite`; options: `--state` (repeatable), `--min-score`, `--since YYYY-MM-DD`. Prints how many rows were written and where.

**Demo and selftest:** at least 8 asserts: BOM present, quoting, overwrite protection, empty result writes only the header.

---

## 3. FINISHING CHECKLIST FOR EVERY CHAPTER 2 REPLY (read before sending each reply)

- [ ] **One piece only**, in one file (two at most), with the header block naming the piece ID and requirement?
- [ ] Runs alone with `--demo` and `--selftest`, on fake data?
- [ ] No app: no menu, no navigation, no home page, no framework, **no imports of other pieces**, no shared base code, no "tying together"?
- [ ] Pages: banner at the top saying which piece/requirement and "Stand-alone piece. It is not the app."?
- [ ] Unknown values `_unknown_`, dates ISO, real data read-only, no secrets, no personal data?
- [ ] Pages query in SQL and do not load tens of thousands of rows?
- [ ] "What I should see", "Assumptions", "Suggestions (not built)", "Integration notes" present?
- [ ] Stopped at the end and waited for "next"?

**One more time: INDIVIDUAL PIECES, ONE FILE THAT RUNS ALONE, LABELLED WITH ITS REQUIREMENT. NOT AN APP. NO TYING TOGETHER.**

Start with **Piece 2.1** when I say "start".
