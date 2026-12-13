# TASK: BUILD 7 JOB-SITE CONNECTORS IN ONE GO (one Python file per site)

I am going out and will not be here to answer. **Do the whole job in this one reply, from start to finish. Do not ask me anything, do not wait for confirmation, do not stop after one site, do not say "tell me next". If you have a question or the information is missing, make the simplest safe choice, write it under that site's "Assumptions", and carry on to the next site.**

You are helping me (Alex, not a professional developer) build **connectors**: Python scripts that collect every job from ONE job website into a local database. Below this prompt are **7 RECON PACKS**, one per site, containing real data captured from the live sites by another tool: the access method, how paging works, real sample records, a field map, and **hand-written EXPECTED ANSWERS**. You cannot open the websites. **Build only from the packs. Never guess selectors, endpoints, field names or dates. If something is not in a pack, make the simplest safe choice, note it under Assumptions, and make the code fail loudly (clear message) at that point, not silently.**

The 7 sites, in the order to build them: **1. Workable (R01), 2. SmartRecruiters (R02), 3. myjobscotland (R03), 4. jobs.ac.uk (R04), 5. CharityJob (R05), 6. Jobs Go Public (R06), 7. W4MP (R07).** Produce all 7 files in this one reply, in that order.

## THE RULES (all mandatory)

1. **ONE site = ONE file.** Never one file for several sites. No shared framework, base class, package or config system. Each file is stand-alone, named `<site>.py` (`workable.py`, `smartrecruiters.py`, `myjobscotland.py`, `jobsac.py`, `charityjob.py`, `jobsgopublic.py`, `w4mp.py`). Small duplicated helpers inside each file are fine and wanted. **Do not import one connector from another.**
2. **Complete code only.** No "...", no "implement this yourself", no "rest is similar to the previous file". Every file must be written out in full.
3. **Python 3.10, Windows 11.** Allowed: standard library, `requests`, `beautifulsoup4`. Nothing else. Use `os.path` or `pathlib`; print plain text (no emojis).
4. **Never evade protection.** No CAPTCHA solving, no fake browser headers, no proxies, no fingerprint tricks. Every request uses this honest header: `User-Agent: PersonalJobFinder/1.0 (personal use)`. If a page returns 403/429/503, or looks like a verification or "Just a moment" page, **stop that run, print a clear message, exit with code 2, and do not retry or work around it.** Obey the delays and robots rules written in each pack (a crawl-delay in a pack is the minimum wait, and the `--delay` option may never go below it).
5. **Do not invent data.** Unknown text = `_unknown_`. Unknown dates = `""`. Never fill a gap with a plausible guess.
6. **No secrets in code.**
7. **Say what you assumed** (per site, at the end of that site's section).

## WHAT EACH CONNECTOR MUST PRODUCE (the contract)

My project has a shared helper file `common.py` in the folder above each connector. **Import it, do not rewrite it.** Put this at the top of every connector:

```python
import sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common   # provides init_db, save_job, is_known, clean, money, export_csv, UNK, CSV_COLUMNS
```

What `common.py` gives you (already written and tested):
- `common.UNK` = `"_unknown_"`
- `common.init_db(path) -> sqlite3 connection` creates the `jobs` table (and `api_calls`) if missing.
- `common.save_job(conn, job_dict)` inserts or updates one job (upsert on `(source, job_id)`) and commits.
- `common.is_known(conn, source, job_id) -> bool`
- `common.clean(html_text) -> str` strips tags and decodes entities (you may add paragraph-aware stripping for descriptions; keep paragraph and list breaks as line breaks).
- `common.money(lo, hi, symbol="£") -> str` returns `"£30,000 - £35,000"`, `"£30,000"` or `""` (store `_unknown_` when it returns `""`).
- `common.export_csv(conn, source, csv_path) -> int` writes the CSV.

**Your `job` dict must contain exactly these 12 keys:**

| key | meaning |
|---|---|
| `job_id` | unique within the source, formatted exactly as the pack says (example `myjobscotland:494353`) |
| `source` | lowercase constant from the pack |
| `title`, `company`, `location`, `salary` | text, `_unknown_` if unknown. `location` with several places = places joined by `"; "` |
| `description` | plain text (HTML stripped), `_unknown_` if not fetched |
| `posted_date`, `closing_date` | ISO `YYYY-MM-DD`, or `""` if unknown |
| `job_url`, `apply_url` | text |
| `raw_record` | the source record as a JSON string (never empty) |

**Files:** `DB_FILE = <site>.sqlite`, `CSV_FILE = <site>_jobs.csv`, both in the connector's own folder (`os.path.dirname(os.path.abspath(__file__))`). Running twice must not duplicate rows. **Never overwrite a stored description with `_unknown_`**: if a re-run only reads the list, keep the old description.

**Command line (every connector, exact flags):** `python <site>.py` runs the full job. `--limit N` stops after N jobs. `--pages N` stops after N list pages (where it applies). `--delay S` seconds between requests (never below the pack's minimum). `--demo` and `--selftest` as described below. Extra flags only where a pack asks for them (Jobs Go Public: `--list` / `--details` / `--ids-file`; jobs.ac.uk: `--keyword`; Workable and SmartRecruiters: `--slug` / `--company` and a `--companies-file`).

**What the dashboard expects:**
- Progress lines, flushed immediately: `[n/N] short text` (for example `[3/84] page 3: 25 jobs, 25 new`). Use `print(..., flush=True)`.
- A final summary line: jobs collected, how many new, how many have descriptions, and (where a pack gives a stated total) `collected X of Y`. **If X and Y differ, print a clear WARNING.**
- Exit code `0` on success, `1` on a real error, `2` if it stopped for a quota or a block.
- Write the CSV at the end and also after any early stop.

## HOW TO USE EACH RECON PACK

Build each connector in this order:
1. **Pure parser functions** that take text in (HTML or JSON as a string) and return job dicts. No network inside. Example: `parse_list_page(html) -> list[dict]`, `parse_job_page(html, base_job) -> dict`.
2. **A thin network wrapper** `fetch(url)` that applies the honest User-Agent, the delay, a 30-second timeout and the stop rules from Rule 4. The only code that touches the internet.
3. **A paging loop** that follows the pack's paging rule exactly, stops where the pack says, and checks the count against the stated total where one is given.
4. **`main()`** that ties them together with the flags above.

## THE EVALUATION FRAMEWORK (build it into every file, and RUN it)

Every connector contains a `--selftest` that you **actually run in your sandbox, for every one of the 7 files, and show the real output of in your reply**. You cannot reach the websites, so the selftest uses only the samples pasted in that site's pack, stored as string constants inside the file. Layers:

1. **Fixture tests.** Run the parser on every sample in the pack (list card, job page, messy sample) and `assert` the pack's EXPECTED ANSWERS field by field, copied exactly. **Never** compute expected values by running your own parser and pasting its output: that proves nothing.
2. **Contract tests.** For every row: all 12 keys present, none `None`; `source` correct; `job_id` has the pack's prefix; dates are ISO or `""`; `raw_record` is valid JSON; empty text became `_unknown_`; locations joined by `"; "`.
3. **Edge-case tests.** At least one for each "messy" point the pack lists (empty salary, duplicate locations, escaped HTML, a date with no year, a missing field).
4. **Paging tests.** Use a **fake fetch function** returning canned pages. Check it visits every page, stops at the right place, prints the count warning when collected and stated totals differ, and that a 403 or verification page stops the run with exit code 2 and no retry.
5. **Database tests.** Use a temporary SQLite file: saving the same job twice leaves one row; a re-run does not wipe an existing description with `_unknown_`; the CSV has the right columns and row count.
6. **Honesty test.** The code sends the honest User-Agent and does not retry after a block.

The selftest prints one line per check and ends with `SELFTEST PASSED (N checks)` or the first failure. **If a check fails, fix the code and run it again until it passes, for every file, before moving to the next site.** Never print `SELFTEST PASSED` if a check was skipped. If your sandbox cannot run something, say exactly what and why. `--demo` runs the pipeline against the fake fetch function and sample data (no internet) and prints the rows it would save.

## HOW YOUR REPLY MUST LOOK

One single reply containing, in this order:

1. A short intro (3 lines): you are building 7 connectors, one file each, from the packs, no framework.
2. **For each of the 7 sites, in the order given:**
```
## CONNECTOR <n>: <site name>   (pack <id>)
Summary (2-3 lines): what it collects, how many requests a full run needs, rough time with the delay.
### File: <site>.py
<complete code in one block>
### Selftest output (real, from running it)
<pasted output>
### Assumptions
<list; include anything the pack did not tell you>
```
3. At the very end, one **final table**: site | file | selftest result (passed N checks / failed) | anything I must check on the real site.
4. Then one short **"How I test on the real site"** list: for each file `python <file> --selftest`, `python <file> --limit 5` (expect 5 jobs), and the full run with the count line the pack says to expect.

**If your reply is running out of space:** write the files compactly (short comments, selftests that are thorough but terse) rather than dropping a site or abbreviating code. Every one of the 7 files must be complete. If you truly run out of room, finish the file you are on in full, then list the unfinished sites in a final line `NOT FINISHED: <sites>` so I can see it. Never silently skip a site.

## REMINDERS (repeated on purpose)

- **All 7 sites, one file each, in this one reply. Do not stop, do not wait, do not ask.**
- **Build only from the packs.** No guessing. Simple safe choice plus a note under Assumptions when something is missing.
- **Run every selftest and show the real output.** Expected answers come from the packs, not from your own parser.
- **No evasion.** Honest User-Agent, polite delays, stop on a block.
- **Reuse `common.py`.** Same 12 keys, `_unknown_`, ISO dates.

Begin now with Connector 1. The packs follow.

---

# RECON PACKS (7 sites)


# RECON PACK R01: WORKABLE  (employer feeds; public JSON API, no key, no bot check)
Captured live 2026-11-03 against employer `starling-bank`. All facts below were observed, not assumed.

## 1. Access
- Public JSON API. No key, no login, no bot check seen. Plain `urllib`/`requests` works.
- Honest User-Agent used: `PersonalJobFinder/1.0 (personal use)`. Delay of 0.5 s between calls caused no problems. No rate limit was hit (limit not documented: stay polite).
- Unknown employer slugs (or slugs not on Workable) return `{"results":[],"total":0}` with HTTP 200, or HTTP 404. Both mean "no jobs", not an error.
- This is a **complete-feed** source: each run returns an employer's whole current list. A job missing from the latest run has closed.

## 2. How to get EVERY job for one employer (slug)
LIST (POST, JSON body):
```
POST https://apply.workable.com/api/v3/accounts/{slug}/jobs
Content-Type: application/json
{"query":"","location":[],"department":[],"worktype":[],"remote":[]}
```
Response keys: `results` (10 jobs per page), `total`, and `nextPage` (an opaque token; absent on the last page).
PAGING: send the same body plus `"token": "<nextPage from the previous response>"` until `nextPage` is missing.
COMPLETENESS CHECK: observed 6 pages, 57 jobs collected, and `total` = 57. The scraper must compare the number collected with `total` and print a warning if they differ.

DETAIL (GET, gives the full description; the list does not):
```
GET https://apply.workable.com/api/v2/accounts/{slug}/jobs/{shortcode}
```
Extra keys: `description`, `requirements`, `benefits` (all HTML). Join them into one text and strip the HTML.

Human job page (works, HTTP 200): `https://apply.workable.com/{slug}/j/{shortcode}/`

## 3. Real LIST record (trimmed only by nothing; this is the full record)
```json
{"id": 6037118, "shortcode": "A57043FDA8", "title": "Junior Technical Project Manager - Engine by Starling", "remote": false, "location": {"city": "London", "country": "United Kingdom", "countryCode": "GB", "region": "England"}, "locations": [{"city": "London", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}], "state": "published", "isInternal": false, "code": "IC3", "published": "2026-11-03T00:00:00.000Z", "type": "full", "language": "en", "department": ["Engine by Starling", "Technology"], "accountUid": "e38f5710-8c23-45fa-b817-25db4de2b59a", "approvalStatus": "approved", "workplace": "hybrid"}
```
## 4. MESSY LIST record (several locations in different countries)
```json
{"id": 6240364, "shortcode": "EB69241DF2", "title": "Red Team Operator (Cyber Resilience)", "remote": false, "location": {"city": "London", "country": "United Kingdom", "countryCode": "GB", "region": "England"}, "locations": [{"city": "London", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}, {"city": "Manchester", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}, {"city": "Cardiff", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "Wales"}, {"city": "Southampton", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}, {"city": "Dublin", "country": "Ireland", "countryCode": "IE", "hidden": false, "region": "County Dublin"}], "state": "published", "isInternal": false, "code": "IC4", "published": "2026-11-02T00:00:00.000Z", "type": "full", "language": "en", "department": ["Technology", "Technology Risk & Controls"], "accountUid": "e38f5710-8c23-45fa-b817-25db4de2b59a", "approvalStatus": "approved", "workplace": "hybrid"}
```
## 5. Real DETAIL record (description fields cut to the start; the real ones are long HTML)
```json
{"shortcode": "A57043FDA8", "title": "Junior Technical Project Manager - Engine by Starling",
 "description": "<p>At Engine by Starling, we are on a mission to find and work with leading banks all around the world who have the ambition to build rapid growth businesses, on our technology.&nbsp;</p><p>Engine is ...",
 "requirements": "<p><strong>Ideally you will have:</strong></p><ul><li>End-to-end Project or Programme Management experience, ideally within a technology or financial services environment.</li><li>Proven experience wo...",
 "benefits": "<ul><li>33 days holiday (including public holidays, which you can take when it works best for you)</li><li>An extra day’s holiday for your birthday</li><li>Annual leave is increased with length of ser..."}
```

## 6. FIELD MAP (Workable -> our `jobs` table)
| our column | comes from | rule |
|---|---|---|
| source | constant | `workable` |
| job_id | slug + shortcode | `workable:{slug}:{shortcode}` (same style as the existing ATS ids) |
| title | `title` | strip whitespace |
| company | NOT in the API | comes from the employer list the script reads (a file mapping slug -> display name). If a slug has no name, use the slug and do not guess |
| location | `locations[]` | each place as `"{city}, {country}"`, joined with `"; "`. Skip a part that is empty. If `locations` is empty use `location`. If nothing: `_unknown_`. Add `"Remote"` as a place if `remote` is true |
| salary | not in the API | `_unknown_` |
| description | detail call | `description` + `requirements` + `benefits`, HTML stripped to text, paragraphs and list items kept as line breaks |
| posted_date | `published` | first 10 characters, ISO `YYYY-MM-DD` |
| closing_date | not in the API | `""` |
| job_url | built | `https://apply.workable.com/{slug}/j/{shortcode}/` |
| apply_url | same as job_url | |
| raw_record | the list record as JSON text | |

## 7. EXPECTED ANSWERS (hand-written ground truth; the selftest must assert these)
For the real LIST record in section 3, with slug `starling-bank` and company name `Starling Bank`:
- job_id `workable:starling-bank:A57043FDA8`
- title `Junior Technical Project Manager - Engine by Starling`
- company `Starling Bank`
- location `London, United Kingdom`
- salary `_unknown_`
- posted_date `2026-11-03`
- closing_date `` (empty)
- job_url `https://apply.workable.com/starling-bank/j/A57043FDA8/`

For the MESSY record in section 4:
- location `London, United Kingdom; Manchester, United Kingdom; Cardiff, United Kingdom; Southampton, United Kingdom; Dublin, Ireland`
- posted_date `2026-11-02`

Paging test (use a fake HTTP function inside the selftest): three fake pages of 10, 10 and 5 results where the first two carry `nextPage` tokens, `total` = 25. Expect 25 jobs collected and no warning. Then a fake case with `total` = 30 and 25 collected: expect a warning printed.

## 8. How "closed" works for this source
Complete feed: after a full successful run for a slug, any job previously stored for that slug and not returned now has closed. If the run for a slug fails or is partial, close nothing.

## 9. Live smoke test (done by the human, not by Arena)
`python workable.py --slug starling-bank --limit 5` stores 5 jobs with descriptions. `python workable.py --slug starling-bank` stores 57 and prints `collected 57 of 57`.


# RECON PACK R02: SMARTRECRUITERS  (employer feeds; public JSON API, no key, no bot check)
Captured live 2026-11-03 against employer `Wise`. All facts below were observed, not assumed.

## 1. Access
- Public JSON API, GET only. No key, no login, no bot check seen. Plain `urllib`/`requests` works.
- Honest User-Agent: `PersonalJobFinder/1.0 (personal use)`. 0.5 s between calls caused no problems. No rate limit hit (not documented: stay polite).
- The company identifier is case-sensitive as shown on the board (`Wise`). It is the same string that appears in the existing ATS job URLs: `https://jobs.smartrecruiters.com/Wise/...`.
- **Complete-feed** source: each run returns the employer's whole current list. A job missing from the latest complete run has closed.

## 2. How to get EVERY job for one employer
LIST:
```
GET https://api.smartrecruiters.com/v1/companies/{company}/postings?limit=100&offset=0
```
Response keys: `offset`, `limit`, `totalFound`, `content` (list). Page size 100 worked. Increase `offset` by 100 until `offset >= totalFound` or `content` is empty.
COMPLETENESS CHECK: observed `totalFound` 417, collected 417 ids, all unique. The scraper must compare collected with `totalFound` and warn if different.

DETAIL (full description; the list has none):
```
GET https://api.smartrecruiters.com/v1/companies/{company}/postings/{id}
```
Detail keys: `id, name, uuid, jobId, jobAdId, defaultJobAd, refNumber, company, location, customField, releasedDate, creator, postingUrl, applyUrl, referralUrl, jobAd, compensation, active, visibility, industry, function, experienceLevel, typeOfEmployment, language`.
`jobAd.sections` has four parts, each `{"title": ..., "text": "<html>"}`: `companyDescription`, `jobDescription`, `qualifications`, `additionalInformation`.

## 3. Real LIST record (customField list removed to save space; the real record has it)
```json
{"id": "744000159404203", "name": "Senior Staff Software Engineer", "uuid": "f18e99d1-6768-4074-9e23-d09741ccd1b6", "jobAdId": "e6860489-9e0c-4628-ab7d-7ad69840c2fe", "defaultJobAd": true, "refNumber": "R9946", "company": {"identifier": "Wise", "name": "Wise"}, "releasedDate": "2026-11-03T14:52:33.620Z", "location": {"city": "Budapest", "country": "hu", "address": "Váci út, 80", "postalCode": "1133", "remote": false, "hybrid": true, "hybridDescription": "We are visiting the office twice per a week.", "fullLocation": "Budapest, , Hungary"}, "industry": {"id": "financial_services", "label": "Financial Services"}, "department": {}, "function": {"id": "engineering", "label": "Engineering"}, "typeOfEmployment": {"id": "permanent", "label": "Full-time"}, "experienceLevel": {"id": "mid_senior_level", "label": "Mid-Senior Level"}}
```
MESSY POINTS visible in that record (the parser must cope with all of them):
- `fullLocation` contains an empty part: `"Budapest, , Hungary"`.
- `country` is a 2-letter code (`hu`), not a name.
- `department` is an empty object `{}`.
## 4. Real DETAIL facts for the same job
- `applyUrl`: `https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer?oga=true`
- `postingUrl`: `https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer`
- `compensation`: `{"min": 2700000, "max": 3750000, "currency": "HUF", "period": "MONTHLY"}` (this key may be missing on other jobs)
- `jobAd.sections.jobDescription.text` starts: `<p><strong>The team you’ll be working with: Mitigation Platform Squad</strong></p><p>At Wise, we’re on a mission to make financial services faster, si...`

## 5. FIELD MAP (SmartRecruiters -> our `jobs` table)
| our column | comes from | rule |
|---|---|---|
| source | constant | `smartrecruiters` |
| job_id | company + id | `smartrecruiters:{company}:{id}` (matches the existing ATS ids, e.g. `smartrecruiters:Wise:744000158812629`) |
| title | `name` | |
| company | `company.name` | |
| location | `location.fullLocation` | split on `,`, drop empty parts, trim, rejoin with `", "`. Do NOT use the 2-letter country code. If `fullLocation` is missing: `_unknown_`. If `remote` is true append `"; Remote"` |
| salary | `compensation` (detail) | if present: `"{CUR} {min:,} - {max:,} per {period}"` with the period lower-cased from `MONTHLY`/`YEARLY`/`HOURLY` to `month`/`year`/`hour`. Missing: `_unknown_` |
| description | detail `jobAd.sections` | join the four sections that exist, in the order given above, HTML stripped, paragraphs/list items as line breaks |
| posted_date | `releasedDate` | first 10 characters |
| closing_date | not in the API | `""` |
| job_url | `postingUrl` | |
| apply_url | `applyUrl` | |
| raw_record | the list record as JSON text | |

## 6. EXPECTED ANSWERS (hand-written ground truth; the selftest must assert these)
For the real record above (list + the detail facts in section 4):
- job_id `smartrecruiters:Wise:744000159404203`
- title `Senior Staff Software Engineer`
- company `Wise`
- location `Budapest, Hungary`
- salary `HUF 2,700,000 - 3,750,000 per month`
- posted_date `2026-11-03`
- closing_date `` (empty)
- job_url `https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer`
- apply_url `https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer?oga=true`

Messy-case tests the selftest must also include (invented inputs, so write the expected output as given here):
- `fullLocation` `"London, , United Kingdom"` -> `London, United Kingdom`
- `fullLocation` missing -> `_unknown_`
- no `compensation` key -> salary `_unknown_`
- `compensation` `{"min": 30000, "max": 35000, "currency": "GBP", "period": "YEARLY"}` -> `GBP 30,000 - 35,000 per year`

Paging test with a fake HTTP function: `totalFound` 250, pages of 100, 100, 50 -> 250 jobs, no warning. Then `totalFound` 260 with 250 returned -> warning.

## 7. How "closed" works
Complete feed per company: after a full successful run, a stored job for that company that is not returned has closed. Partial or failed run: close nothing.

## 8. Live smoke test (human, not Arena)
`python smartrecruiters.py --company Wise --limit 5` stores 5 jobs with descriptions. Without `--limit` it prints `collected 417 of 417` (count will drift as Wise posts).


# RECON PACKS R03–R07: myjobscotland, jobs.ac.uk, CharityJob, Jobs Go Public, W4MP
Captured live 2026-11-03. Everything below was observed with plain, honestly-labelled requests (`User-Agent: PersonalJobFinder/1.0 (personal use)`). No bot check appeared on any of these five. One file per site; paste one section at a time.

**Shared conventions (same as R01/R02):** `salary` text like `£30,000 - £35,000` (annual; add `per day`/`per hour` etc. only when the source gives another period), `_unknown_` for unknown text, ISO dates, `location` = places joined by `"; "`, `closing_date` = `""` when not given. Strip HTML to plain text for `description`. `raw_record` = the source record as JSON text.
**Shared selftest rule:** the parser functions are pure (take text, return rows) and the selftest runs them on the pasted samples and asserts the EXPECTED ANSWERS. Network code stays in a thin wrapper.

---
## R03. myjobscotland  (Scottish councils and public bodies; plain HTML + JobPosting JSON-LD)
**Access:** plain GET, no bot check. robots.txt disallows only `/core/`, `/profiles/` and similar internals. Use 1 s between requests.
**Complete list:** `https://myjobscotland.gov.uk/search-jobs?page=N`, **N starts at 0**, 25 jobs per page. Page text says `Showing 1 - 25 of 2092` (84 pages). Verified: page 0 and page 1 share no jobs. Stop when a page has no job cards. Compare collected count with the stated total and warn if different.
**Job link:** `https://myjobscotland.gov.uk/councils/{council-slug}/jobs/{title-slug}-{id}`; the number at the end (`494353`) is the job id and matches `data-job-id` on the Apply button.
**LIST CARD (real, trimmed):**
```html
<div class="mjs-card__body">
 <div title="27/10/2026 - 10/11/2026" data-source="cornerstone" class="mjs-card__tag mjs-card__tags">...Promoted...</div>
 <h3 class="mjs-card__title mjs-card__title--medium no-margin"><a href="https://myjobscotland.gov.uk/councils/renfrewshire-council/jobs/registered-manager-permanentfull-time-494353">Registered Manager (Permanent)(Full Time)</a></h3>
 <span class="label">Published by Renfrewshire Council</span>
 <div class="mjs-card__description"><p>Mile End Centre, Paisley</p></div>
 <div class="mjs-card__tags"><span class="mjs-tag mjs-tag__secondary">Full Time</span><span class="mjs-tag mjs-tag__secondary">Permanent</span><span class="mjs-tag mjs-tag__secondary">£51,647.00 - £54,786.00</span><span class="mjs-tag mjs-tag__secondary">Closing on 10/11/2026</span></div>
</div>
<a href="/apply?jobId=PXOFK026203F3VBQB798M8MZY-657628" class="js-apply ..." data-job-id="494353">Apply</a>
<span data-date="2026-10-27T00:00:00" class="job-date-added label" title="27/10/2026">Added 1 week ago</span>
```
Note: the `title` attribute on the first tag div holds `posted - closing` as `dd/mm/yyyy`. Dates on this site are **UK day/month/year**.
**JOB PAGE:** has one `<script type="application/ld+json">` JobPosting. Real keys: `@type, title, datePosted, employmentType, validThrough, baseSalary, hiringOrganization, jobLocation, description`. Real values: `title` "Registered Manager (Permanent)(Full Time)", `datePosted` "2026-10-27T00:00:00", `validThrough` "2026-11-10T23:59:59", `employmentType` ["FULL_TIME"], `baseSalary.value` {minValue "51647.00", maxValue "54786.00", unitText "YEAR"}, `hiringOrganization.name` "Renfrewshire Council", `jobLocation.address` = {addressCountry "GB"} only (**no town**: take the location from the list card). `description` is 3,954 characters and starts `Advert  Registered Manager - Telecare & Community Alarms   Previous applicants need not apply.   Lead the Future of Tech...`
**FIELD MAP:** job_id `myjobscotland:{id}`; title card link text; company `hiringOrganization.name` (or the card's "Published by X"); location card `.mjs-card__description p` text, `_unknown_` if empty; salary from `baseSalary` min/max formatted `£51,647 - £54,786` (if min==max one figure; if absent `_unknown_`); posted_date `datePosted[:10]`; closing_date `validThrough[:10]`; description JSON-LD `description` stripped; job_url the job link; apply_url `https://myjobscotland.gov.uk` + the Apply href (from the card).
**EXPECTED ANSWERS (job 494353):** job_id `myjobscotland:494353` | title `Registered Manager (Permanent)(Full Time)` | company `Renfrewshire Council` | location `Mile End Centre, Paisley` | salary `£51,647 - £54,786` | posted_date `2026-10-27` | closing_date `2026-11-10` | job_url `https://myjobscotland.gov.uk/councils/renfrewshire-council/jobs/registered-manager-permanentfull-time-494353`.
Also assert: the card date title `27/10/2026 - 10/11/2026` parses to `2026-10-27` and `2026-11-10`; a card with no salary tag gives `_unknown_`.
**Closed rule:** complete feed (whole current list each run). After a full run (collected ≈ stated total), stored jobs not returned have closed; partial run closes nothing.
**Live smoke test (human):** `--pages 2` stores 50 jobs; full run prints `collected ~2092 of 2092`.

---
## R04. jobs.ac.uk  (university and research jobs; HTML list + JobPosting JSON-LD)
**Access:** plain GET, no bot check. robots.txt disallows `/job/feedback/` and `/enhanced/fp/`; has `Sitemap: https://www.jobs.ac.uk/sitemapindex.xml`. 1 s between requests.
**List:** `https://www.jobs.ac.uk/search/?keywords={kw}&sortOrder=0&pageSize=25&startIndex={n}` where `startIndex` is **1, 26, 51, ...** (1-based, step 25). Page text `Page 2 of 28` was seen for `keywords=policy`. Verified paging gives new jobs each page.
**IMPORTANT UNKNOWN (must be reported, never hidden):** with an empty `keywords=` the page says `Page 1 of 100`, so results are probably **capped at about 100 pages (2,500 jobs)**. The scraper must therefore run **several searches** (the keyword list goes in a constant at the top: `policy, economics, public affairs, politics, government, research assistant, analyst, finance, regulation`) and de-duplicate by job code, and it must print for each search `pages = N of the shown total`, warning when a search hits 100 pages. The SITEMAP (`sitemapindex.xml`) is a possible full enumeration route: the scraper should offer `--sitemap` as an optional later improvement (not required for the first version).
**LIST CARD (real, full):**
```html
<div class="j-search-result__result ie-border-left" data-advert-id="1090317">
 <div class="j-search-result__text">
  <a href="/job/DTF127/quality-and-policy-manager"> Quality and Policy Manager </a>
  <div class="j-search-result__department"> Education &amp; Student Outcomes </div>
  <div class="j-search-result__employer"> <b>University of Cambridge</b> </div>
  <div>Location: Cambridge </div>
  <div class="j-search-result__info"> <strong>Salary: </strong> £35,608 to £46,049 </div>
  <div> <strong>Date Placed: </strong>08 Oct </div>
 </div>
 <div class="j-search-result__date-logos"><div class="j-search-result__date"><span class="j-search-result__date-span j-search-result__date">Closes</span> <span class="j-search-result__date-span j-search-result__date--blue ">13 Nov</span></div></div>
</div>
```
**Warning:** the card dates have **no year** (`08 Oct`, `13 Nov`). Use the job page JSON-LD for ISO dates; do not guess years from the card.
**JOB PAGE:** one JobPosting JSON-LD. Real: `title` "Quality and Policy Manager", `datePosted` "2026-10-08T00:00:00+00:00", `validThrough` "2026-11-13T00:00:00+00:00", `employmentType` "Full Time,Permanent", `hiringOrganization` {name "University of Cambridge", department {name "Education & Student Outcomes"}}, `jobLocation` [{address {addressLocality "Cambridge", addressRegion "England", addressCountry "United Kingdom"}}] (a list; can hold several places), `baseSalary.value` {unitText "YEAR", minValue "35608.00", maxValue "46049.00"}. `description` is HTML (3,560 characters), starts with empty `<p></p>` tags then `<p><strong>The Education Quality and Policy Office (EQPO) seeks a dedicated individual to join o...`
**FIELD MAP:** job_id `jobsac:{code}` where code is the URL part after `/job/` (`DTF127`); title JSON-LD `title`; company `hiringOrganization.name`; location each `jobLocation` as `"{addressLocality}, {addressCountry}"` (skip the region), joined with `"; "`; salary `£35,608 - £46,049` from min/max (same rules as R03; also accept the card text `£35,608 to £46,049`); posted_date `datePosted[:10]`; closing_date `validThrough[:10]`; description stripped; job_url `https://www.jobs.ac.uk/job/{code}/{slug}`; apply_url same as job_url.
**EXPECTED ANSWERS (job DTF127):** job_id `jobsac:DTF127` | title `Quality and Policy Manager` | company `University of Cambridge` | location `Cambridge, United Kingdom` | salary `£35,608 - £46,049` | posted_date `2026-10-08` | closing_date `2026-11-13` | job_url `https://www.jobs.ac.uk/job/DTF127/quality-and-policy-manager`. Card `data-advert-id` is `1090317` (keep it inside `raw_record`).
**Closed rule:** search source (a run only sees its keyword searches): a job is closed only when `closing_date` has passed.
**Live smoke test (human):** `--keyword policy --pages 2` stores 50 jobs; prints `Page 1 of 28` style totals; a keyword search that reaches page 100 prints the cap warning.

---
## R05. CharityJob  (charity and NGO jobs; HTML list + JobPosting JSON-LD)
**Access:** plain GET, no bot check. robots.txt disallows `/feeds/`, `/Invoice/`, `/attachments/`, `/meet/`, `/interview`: **do not use any of those**. 1 s between requests.
**List:** `https://www.charityjob.co.uk/jobs` then `?page=2`, `?page=3`, ... The page says `Page 1 of 111` and a headline figure of `3,000` (it may be a rounded or capped number: **do not trust it as the total**). 15 job links per page were seen; page 1 and page 2 share no jobs. Stop when a page has no job links. Print `pages read` and `jobs collected`, and warn that the headline figure was `3,000`.
**LIST CARD (real, trimmed):**
```html
<article job-id="1089669" is-future-job="false" is-expired-job="false" partner-id="..." data-result-position="1" class="job-card-wrapper ...">
 <div class="job-title"><span class="hidden-xs hidden-sm">Membership Communications Officer </span>
   <a href="https://www.charityjob.co.uk/jobs/hospice-uk/membership-communications-officer/1089669" class="hidden-md hidden-lg">Membership Communications Officer</a></div>
 <div class="organisation">Hospice UK, Multiple Locations (Hybrid)</div>
 <div class="job-summary-item"><i class="cj-icon icon-pound"></i><span>£34,480 per year</span></div>
 <div class="posted-item"> Posted today </div>
</article>
```
Job link form: `https://www.charityjob.co.uk/jobs/{organisation-slug}/{title-slug}/{id}` (id is the last number; also the `job-id` attribute). The card says `Top job` for promoted ones.
**JOB PAGE:** one JobPosting JSON-LD. Real: `identifier` {name "Hospice UK", value "1089669"}, `title` "Membership Communications Officer", `datePosted` "2026-11-03", `validThrough` "2026-11-23", `employmentType` "FULL_TIME", `baseSalary.value` {minValue 34480, maxValue 34480, unitText "YEAR"} (**min equals max**), `hiringOrganization.name` "Hospice UK", `industry` ["Communications", "Content Writing / Copywriting", "Engagement / Outreach", "Charities", "Health", "Membership Organisations"], `jobLocation` = **a list of 4 places**, all London (`addressLocality "London"`, `addressRegion "England"`, `addressCountry "GB"`, some with a `postalCode` like `WC2N`, `WC1X`; two are identical apart from the postcode). `description` HTML, 4,418 characters.
**FIELD MAP:** job_id `charityjob:{id}`; title `title`; company `hiringOrganization.name`; location each `jobLocation` as `"{addressLocality}, {addressRegion}"` (the country is the code `GB`, so skip it), **remove duplicates keeping order**, join with `"; "`; salary `£34,480` (one figure when min==max, otherwise `£a - £b`; period `per year` is implied, say nothing); posted_date `datePosted`; closing_date `validThrough`; description stripped; job_url the job link.
**EXPECTED ANSWERS (job 1089669):** job_id `charityjob:1089669` | title `Membership Communications Officer` | company `Hospice UK` | location `London, England` | salary `£34,480` | posted_date `2026-11-03` | closing_date `2026-11-23` | job_url `https://www.charityjob.co.uk/jobs/hospice-uk/membership-communications-officer/1089669`.
Also assert: min != max gives `£a - £b`; an empty `jobLocation` gives `_unknown_`.
**Closed rule:** treat as a search source (unsure whether the list is complete): closed only when `closing_date` has passed.
**Live smoke test (human):** `--pages 3` stores about 45 jobs; a full run prints how many pages and jobs and the `3,000` warning.

---
## R06. Jobs Go Public  (public-sector board; HTML list + JobPosting JSON-LD; **slow by rule**)
**Access:** plain GET, no bot check on the pages we loaded. **robots.txt says `Crawl-delay: 10` and `Disallow: /api/gmapi`.** The scraper MUST wait at least 10 seconds between requests and must not touch `/api/gmapi`. Sitemaps listed: `https://www.jobsgopublic.com/sitemap.xml` and `.../search/sitemap.xml`.
**Size and time (state this to the user at the start of every run):** the list says **9,252 jobs**, 10 per page (about 926 pages). At 10 s per request the LIST alone takes about 2.6 hours, and fetching every job page would take about 25 hours. So the scraper has two modes: `--list` (default: list pages only, fills title, company, location, salary from the cards) and `--details` (fetch job pages, only for job ids given by `--ids-file` or `--limit N`). Resumable: it must remember the last page it finished.
**List:** `https://www.jobsgopublic.com/jobs`, then `?page=2`, `?page=3`, ... Verified: page 1 and page 2 share no jobs. Stop when a page has no job links.
**LIST CARD (real, trimmed):**
```html
<div class="jcl-job-teaser-content">
 <div class="jcl-job-teaser-title"><a data-avoid-redirect="true" href="/job/senior-economic-development-tourism-officer-103898">Senior Economic Development &amp; Tourism Officer</a></div>
 <div class="jcl-job-teaser-company"><div class="jobTeaser_companyName___rhEr"><a id="job-teaser-company-link" href="/organization/ashford-borough-council">Ashford Borough Council</a></div></div>
 <div class="jcl-job-teaser-location" data-testid="jcl-job-teaser-location"><span class="popoverlist-no-list-item">Ashford</span></div>
 <div class="jcl-job-teaser-remote">Hybrid</div>
 <div class="jcl-job-teaser-salary">£42,552 - £45,858 per year</div>
</div>
```
Job id = the number at the end of the link (`103898`). The CSS class names carry random suffixes (`jobTeaser_jobTeaserTitle__XIgud`): **match on the stable `jcl-job-teaser-*` classes, never the suffixed ones.**
**JOB PAGE:** one JobPosting JSON-LD. Real (job 113533): `title` "Senior Workforce Project Lead", `datePosted` "2026-10-30T11:14:21+00:00", `validThrough` "2026-11-09T23:59:21+00:00", `employmentType` "FULL_TIME", `hiringOrganization.name` "Royal College of Pathologists", `jobLocation.address` {addressLocality "City of London", addressCountry "GB", addressRegion "", postalCode ""}, `baseSalary.value` {unitText "YEAR", `value` "" (empty string), minValue 44694, maxValue 44694}. **Messy: `description` is HTML-escaped HTML**, it literally starts `&lt;p&gt;&lt;strong&gt;Senior Workforce Project Lead&lt;/strong&gt;&lt;br&gt;&lt;strong&gt;£44,694&lt;/strong&gt;...` (3,775 characters). Unescape it once, then strip the HTML.
**FIELD MAP:** job_id `jobsgopublic:{id}`; title; company; location (card text, or JSON-LD `addressLocality`); salary from the card text (`£42,552 - £45,858 per year` -> `£42,552 - £45,858`) or from JSON-LD min/max (min==max gives one figure); posted_date and closing_date only from the JOB PAGE JSON-LD (`""` in list-only mode); description from the job page only (`_unknown_` in list-only mode); job_url `https://www.jobsgopublic.com/job/{slug}-{id}`.
**EXPECTED ANSWERS:** from the CARD above: job_id `jobsgopublic:103898` | title `Senior Economic Development & Tourism Officer` | company `Ashford Borough Council` | location `Ashford` | salary `£42,552 - £45,858` | posted_date `` | closing_date `` | description `_unknown_`. From the JOB PAGE for 113533: job_id `jobsgopublic:113533` | title `Senior Workforce Project Lead` | company `Royal College of Pathologists` | location `City of London` | salary `£44,694` | posted_date `2026-10-30` | closing_date `2026-11-09`; the description must start with `Senior Workforce Project Lead` and must contain no `&lt;` or `<p>` text.
**Closed rule:** complete list is slow, so treat as a search source: closed only when `closing_date` has passed (known only for jobs with details).
**Live smoke test (human):** `--list --pages 3` (takes about 30 s because of the delay) stores 30 jobs.

---
## R07. W4MP / w4mpjobs  (jobs for MPs' offices, parties and parliament; ASP.NET HTML; 114 jobs)
**Access:** plain GET/POST, no bot check on the pages. There is no robots.txt (404). Small site: 1–2 s between requests. A reCAPTCHA word appears only in the site's "submit an advert" form; ignore it, it is not on the job list.
**List and paging (ASP.NET postback; this is the one tricky part):** `GET https://www.w4mpjobs.org/SearchJobs.aspx?search=alljobs` shows `114 jobs`, 20 per page (6 pages). The "Next Page" link is `javascript:__doPostBack('ctl00$MainContent$DataPager1$ctl02$ctl00','')`. To go to page 2: `POST` the same URL as `application/x-www-form-urlencoded` with the hidden fields copied from the page just fetched (`__VIEWSTATE`, `__EVENTVALIDATION`, `__VIEWSTATEGENERATOR`; HTML-unescape their values first) plus `__EVENTTARGET=ctl00$MainContent$DataPager1$ctl02$ctl00` and `__EVENTARGUMENT=` (empty). **Verified: page 1 has job ids 100635, 100634, 100632 ...; the POST returns page 2 with 100613, 100612, 100611 ...; 20 distinct ids each, no overlap.** For later pages re-read the hidden fields and the Next Page target from each new page; stop when there is no Next Page link. Other searches exist (`search=unpaid`, `nmwandabove`, `rlwandabove`, `adsbeforexpirydate`, `alljobsplusexpired`): use only `alljobs`.
**LIST CARD (real, trimmed). This one already carries schema.org microdata:**
```html
<div itemscope itemtype="http://schema.org/JobPosting">
 <div class="jobadvertdetailbox" id="jobid"><strong><a href="JobDetails.aspx?jobid=100635" title="Look at full details of this job">100635</a></strong>/<span itemprop="title">Digital Campaign Manager</span>, for <span itemprop="hiringOrganization">Somerset Conservatives</span></div>
 <div class="jobadvertdetailbox" id="location" itemprop="jobLocation">Location: Somerset</div>
 <div class="jobadvertdetailbox" id="salary" itemprop="baseSalary">Salary: competitive</div>
 <div class="jobadvertdetailbox" id="dates">Posted on <span itemprop="datePosted">2 November 2026</span>, closes on 12 November 2026</div>
</div>
```
The cards repeat inside one page, each with the same ids (`id="jobid"`), so **find cards by the `itemtype` JobPosting wrapper, not by id.**
**JOB PAGE** (`https://www.w4mpjobs.org/JobDetails.aspx?jobid=100635`, no JSON-LD). Visible text, in this order: `Job Details`, `Reference : 100635`, `Date Added : 2 November 2026`, `Closing Date : 12 November 2026`, `Job Title : Digital Campaign Manager`, `Working For : Somerset Conservatives`, `Location : Somerset`, `Salary : competitive`, `Length of Contract : Until May 2027`, then `Job Details` and the advert text (it starts `Somerset Conservatives are looking for an ambitious, creative and motivated Digital Campaign Manager to help deliver a high-impact digital campaign ahead of the May 2027 local elections.`). Dates are written `2 November 2026` (day, month name, year).
**FIELD MAP:** job_id `w4mp:{id}`; title; company the "for ..." / `hiringOrganization` text; location text after `Location:`; salary text after `Salary:` kept as written (`competitive` stays `competitive`; if empty `_unknown_`); posted_date and closing_date converted from `2 November 2026` to ISO; description the advert text after the second `Job Details` heading, plain text; job_url `https://www.w4mpjobs.org/JobDetails.aspx?jobid={id}`; put `Length of Contract` into `raw_record`.
**EXPECTED ANSWERS (job 100635):** job_id `w4mp:100635` | title `Digital Campaign Manager` | company `Somerset Conservatives` | location `Somerset` | salary `competitive` | posted_date `2026-11-02` | closing_date `2026-11-12` | job_url `https://www.w4mpjobs.org/JobDetails.aspx?jobid=100635`.
Paging test with a fake fetch function: three fake pages (20, 20, 5 cards) where the first two have a Next Page link, stated total 45 -> 45 jobs and no warning; stated total 50 -> warning.
**Closed rule:** `alljobs` is the complete current list, so it is a complete-feed source: after a full run, stored jobs not returned have closed (partial run: close nothing).
**Live smoke test (human):** `--limit 5` stores 5 jobs with descriptions; a full run prints `collected 114 of 114` (the figure will drift).


---
# END OF PACKS. START BUILDING NOW: Connector 1 (Workable) through Connector 7 (W4MP), all in this reply, no questions.
