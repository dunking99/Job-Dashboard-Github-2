# Project handover: UK graduate job finder

Read this first, then `CONNECTOR_SPECS.md` (the detailed source of truth, ~73 KB). Written 31 Oct 2026.

## 1. What this is
A personal tool (owner: Alex) that collects **UK graduate / junior job postings, focused on finance and politics / public policy**, from many websites into **one SQLite database**, viewed in a **Streamlit dashboard**. Each site needs a different collection method, so the work is one "connector" per source, plus a classification of every candidate site.

The user is not a professional developer. Keep changes small, explain plainly, and don't over-engineer.

## 2. Folder map (`C:\job-dashboard-claude`)
| Path | What it is |
| --- | --- |
| `CONNECTOR_SPECS.md` | Per-source specs (identity, access, request, response, field map, quirks, live findings). **Authoritative.** `CONNECTOR_SPECS.docx` is an older copy; ignore it |
| `SOURCES_LIST.md` / `SOURCES_LONGLIST.md` | The 9 groups of candidate sources (short / long). Links are from memory, mostly unchecked |
| `DEEPSEEK_BRIEF.md` | Prompt for another AI to classify sites into types A–H, X (see section 6). Its sample site list (Adzuna, Lever, Workday, jobs.ac.uk, Civil Service Jobs) is only a test batch |
| `DASHBOARD.html` | Static "Chapter 1 progress" tracker page, not the app |
| `samples/` | Saved API responses: `reed_sample.json`, `targetjobs_search_graduate_p1.json`, `targetjobs_facets.json` |
| `Technical Work/` | Saved Bright Network pages (HTML) used for structure analysis |
| `site-scraping-scripts/` | **All the code** (below) |
| `venv/` (Python 3.14), `repomix-output.xml` (11 MB repo dump), `.DS_Store`, `.stfolder` (Syncthing), `.impeccable` | Noise. Don't read |

Folder is Syncthing-synced with a Mac (hence `.DS_Store`, Word lock file `~$NNECTOR_SPECS.docx`). Not a git repo. `.gitignore` covers `.env`, `*.sqlite`, `venv/`, `repomix-output.xml`.

## 3. Code layout (`site-scraping-scripts/`)
- `common.py`: shared helpers: `load_env`, `init_db`, `save_job` (upsert), `is_known`, `count_call`/`calls_total` (daily API-call counter in table `api_calls`), `clean` (strip HTML). Newer connectors import this.
- One folder per source, each with its own `.env` (API keys; **never print or commit them**) and one script:
  - `reed/reed.py` (most mature), `adzuna/adzuna.py`, `jooble/jooble.py`, `careerjet/careerjet.py`, `findwork/findwork.py`, `serpapi/serpapi.py`
  - `totaljobs/`: older HTML/Apify scrapers (`local_totaljobs_fast.py`, `local_totaljobs_scraper.py`, `totaljobs_apify.py`, `fetch_apify_data.py`) and **the database** `totaljobs/totaljobs_jobs.sqlite` (+ `.bak`).
  - `reed/reed2.py` and `reed/Untitled 2.rtf` are old drafts; `reed/backfill_logos.py` is a one-off.
- Dashboards: `dashboard.py` (simple: Totaljobs + Reed only), `dashboard2.py`, and `dashboard copy.py` / `copy 2/3/4.py` (iterations). **`dashboard copy 4.py` (newest/largest) wires up all 7 connectors**; `dashboard.py` was edited at the same time. Confirm with Alex which is canonical before editing, and ideally consolidate into one `dashboard.py`. Run with `streamlit run <file>`.
- Connectors are run as `python <script>.py "<search term>" [options]`; the dashboard calls them via subprocess with the keyword.

## 4. Database
Single SQLite file `totaljobs/totaljobs_jobs.sqlite` (path hard-coded in each script).
- `jobs`: `job_id, source, title, company, location, salary, description, posted_date (ISO), closing_date, job_url, apply_url, raw_record (full JSON)`, **PRIMARY KEY (source, job_id)** (migrated 31 Oct from `job_id` alone; all writers must upsert on that pair).
- `api_calls (source, day, calls)`: per-source daily call count (used by `common.py`).
- Reed also writes its own `reed_api_usage (day, calls)` per spec 4.10. Note the `api_calls` table already holds a Reed row, so two counters may overlap; verify before relying on either.
- Row counts on 31 Oct: reed 337, totaljobs 99, adzuna 50, jooble 50, careerjet 40, serpapi 10, findwork 6.
- `source` values are lowercase (`reed`, `totaljobs`, ...); the dashboard filters on `source.lower()`.

## 5. Status of sources
| Source | Type | State |
| --- | --- | --- |
| Reed | Official API, key as basic-auth user, 100/page, ~1000 calls/day | **Built, tested.** Skips known IDs, one detail call per new job, stops at 950/day (exit code 2). Flags: `--pages --graduate --direct --location --distance`. Captures logo id from public page |
| Adzuna | Official API (app_id+key) | Built, 1 live run |
| Jooble | POST, key in URL | Built, live-tested; **500 lifetime calls cap** (7 used) |
| Careerjet | v4 API, key as basic-auth user | Built, live-tested |
| Findwork | API, key in header | Built, live-tested; mostly tech/remote, low relevance |
| SerpApi (Google Jobs) | Free-tier API | Built, live-tested; free quota is small |
| Totaljobs | HTML / Apify | Older scrapers, working in dashboard |
| TARGETjobs | Hidden internal JSON (POST, no auth) | **Spec complete and replay-tested, not built.** Best next candidate: ~4,361 jobs, graduate focus |
| Bright Network | Server-rendered HTML behind a Cloudflare-style "Just a moment" check | Blocked for plain scripts; needs a real browser; apply link unknown |
| Milkround | Unknown | Early; results didn't render in driven browser |
| Everything else | See `SOURCES_LIST.md` | Dashboard lists them as "Planned / Not Built" |

## 6. Source classification scheme (types A–H, X)
A official API, B public ATS feed (Greenhouse, Lever, Ashby, Workable, Recruitee, Teamtailor, Personio), C hidden JSON feed, D readable HTML / schema.org JobPosting, E needs real browser, F alerts/RSS/manual, G paid service, H lead lists only, X unusable (login). Every claim should carry confidence `confirmed / likely / guess`. Examples already settled: Reed = A, TARGETjobs = C, Bright Network = E. Full rules in `DEEPSEEK_BRIEF.md`.

## 7. Conventions and rules (follow these)
- **Don't guess.** Spec convention: `_unknown_` for anything not obtained; mark things **Observed** (seen by Alex in DevTools, with date) vs **Tested** (a request we made) vs inference.
- **Respect sites:** light requests, small delays, no bypassing bot checks, captchas or logins. A block is a finding, not an obstacle to defeat.
- **Secrets:** keys live only in per-connector `.env`. Don't echo them, don't paste into docs.
- Dates in the project are 2026; dates stored ISO `YYYY-MM-DD`.
- Update `CONNECTOR_SPECS.md` (source index table + section) whenever a connector is built or tested.
- Before bulk or paid API use, check remaining quota (Jooble lifetime cap, SerpApi free tier, Reed daily).

## 8. Suggested next steps
1. Decide the canonical dashboard file and consolidate the `copy` variants.
2. Build the TARGETjobs connector from spec section 1 (highest value, already tested).
3. Run Reed test plan (spec 4.11) for finance and policy keywords with `--direct`.
4. Add an ATS-feed connector (Greenhouse/Lever/Ashby: one method covers many employers) plus employer lists for finance/policy.
5. Work through the classification of remaining sources (`SOURCES_LIST.md`) and add results to the specs.
6. Longer term: dedupe across sources (same job from Reed, Adzuna, Jooble), relevance filter for finance/politics, closing-date handling.

## 9. Gotchas
- Reed returns `externalUrl == jobUrl` always, so there is no true employer apply link from Reed.
- Reed often has many near-duplicate adverts from one employer (97 of the first 100 were Enterprise Mobility); use `--direct` and vary keywords.
- Reed dates arrive as `DD/MM/YYYY` and are normalised on save.
- The database lives inside `totaljobs/`, a historical accident; don't move it without updating every script and the dashboard.
- Windows paths with a venv under Python 3.14; the owner also works on a Mac via Syncthing.
