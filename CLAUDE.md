# CLAUDE.md — UK Graduate Job Dashboard (owner: Alex)

**Purpose of this file:** the session-start context file. Any AI assistant (or person) joining this
repository should read this first, then `DETAILED_CLAUDE.md` when a task needs depth. It says what the
project is, where the real code lives, how the pieces fit, what is proven and what is not, and the rules
the owner expects you to follow.

- **Written:** 18 December 2026, from a full read of the repository at commit `fe4a9c1` ("Update",
  2026-12-17), plus measured runs of the code that can run without a browser, network or the owner's data.
- **Scope:** the canonical folder `site-scraping-scripts-v2 copy/` (1,970 files, 523 Python files,
  ~133,700 lines of Python) and the repository root that surrounds it.
- **Authority order:** **the code wins, then measured output, then this file, then the older documents.**
  If this file and the code disagree, the code is right — check, then fix the file.
- **Evidence labels used throughout:** `[Measured 18 Dec]` = I ran it or counted it in this checkout;
  `[Recorded]` = taken from a dated note/doc/status string written by an earlier session or the owner;
  `[Inferred]` = reasoned from code but not executed. Never present a `[Recorded]` number as if you had
  just measured it.

Companion documents: `DETAILED_CLAUDE.md` (the long, reference-grade version of this file),
`CONNECTOR_SPECS.md` (per-source request detail; ~1,450 lines, grep it, don't read it whole),
`DETAILED_SUMMARY.md` (history to 10 Nov 2026), `PROJECT_VISION.md` + `BUILD_PLAN.md` (what "done" means
and the staged plan), `CLAUDE 2.md` (the 12 Dec version of this file — superseded by this one but still
useful for its 9 Dec counts), `jobs-to-do.md`, `BRAINSTORM_LOG.md`, `HANDOVER_gov_sources.md`,
`HANDOVER_policy_sources.md`.

---

## 1. In one paragraph

This is **one person's private job-hunting machine**, not a product and not a website. It collects a very
large number of UK job adverts from roughly 30 different job sites, stores each site's adverts in its own
SQLite database with a shared 12-column schema, and then layers on top of that: deduplication, sector and
UK labelling, open/closed lifecycle tracking, a relevance score with plain-English reasons, a shortlist,
per-site local web dashboards, a combined "All Jobs" page with a learning match score, and an application
desk that drafts a tailored CV and cover letter, queues applications, and fills employer forms in the
owner's own browser — **always stopping before Submit**. It runs entirely on the owner's own computer
(macOS is the main machine, Windows the secondary one), uses Python's standard library for every web app,
and reaches the outside world only through scrapers and a local AI proxy. The owner is **not a
professional developer**; the system has to be explainable, resumable and safe to run unattended-ish.

Scale as last recorded (12 Dec, `CLAUDE 2.md`), because the databases in this checkout are empty
placeholders: about **253,000 adverts**, about **2.7 GB** across about **30 source databases**; the
merged snapshot `jobs_all.csv` in this checkout has **224,233 rows** `[Measured 18 Dec]`, and the unique
job list `jobs_unique_sectors - Copy.csv` has **204,429 rows** `[Measured 18 Dec]`.

---

## 2. The rules that actually matter

These come from hundreds of sessions with the owner. They are not style preferences; ignoring them is how
previous attempts failed.

### 2.1 Who you are working for

- **Alex** — a UK graduate hunting graduate/junior roles, mainly **finance** and **politics / public
  policy**, in **Greater London** (remote included, marked). He runs the long scrapes himself.
- He is **not a professional developer**. Use short, plain sentences. "Explain like I'm 10" when he is
  lost. No jargon, no over-building, no sycophancy, no wall of options.
- **Give one recommendation, not a menu.** Answer the question that was asked. If he asks what you would
  do, say it — then stop and wait.
- **One atomic step at a time.** Show it working; wait for his go-ahead. Do not bury five jobs in one
  message ("What? That's like 8 jobs in one?? Slow down.").
- **Never inflate time or size estimates.** Do the arithmetic from real request counts and delays and
  show it. Say the cost up front: file sizes, run time, API quota, disk.
- **Don't guess.** Anything not obtained is `_unknown_`. Distinguish **Observed** (he saw it, dated),
  **Tested** (we made the request) and **inference**. Label estimates as estimates.
- **Don't generalise from a sample.** Say what you read and what you did not; separate "read by eye" from
  "rule applied".
- **Show evidence, don't defend.** When something looks wrong, open the database or the log and show
  numbers. Retract plainly when wrong. He has caught mislabelled claims before and remembers.
- **Check it yourself before asking him.** He runs long scrapes; he should not be your hands for things
  you can do.
- **Don't change what wasn't asked for.** In particular, **do not rewrite Arena model-generated scripts**
  beyond the minimum needed to make them run here.
- **Look for a bulk route first.** DevTools/network tab, `__NEXT_DATA__`, `__PRELOADED_STATE__`,
  JSON-LD, `sitemap.xml`, public GraphQL/JSON services — before writing a page-by-page scraper. The
  eFinancialCareers example (70,000 jobs in minutes through a JSON search service, after the plan had
  been to visit pages one by one) is the standard to aim for.

### 2.2 Safety and honesty rules (hard)

1. **Never delete job rows.** Dedupe *marks* groups; lifecycle marks status; the dashboards hide. One
   exception exists in the code and is a known hazard: `civilservice/civilservice.py` deletes rows it
   believes are closed (`DELETE FROM jobs ...`) — do not run a bare full Civil Service scrape.
2. **Never press Submit / Apply / Send** on an application form, and never log in on the owner's behalf
   in a *scraper*. Fillers may sign in using passwords from the macOS Keychain (allowed 24 Nov 2026) and
   may create an account **only** with `--create-account`. The owner presses Submit.
3. **Tailoring never invents facts.** No skill or qualification that is not in his profile; flag a gap
   instead. Stretches are highlighted for him to clear.
4. **Never store other people's personal data** (e.g. advert contact emails are deliberately not saved).
5. **Secrets live only in per-connector `.env` files or the macOS Keychain.** Never print, paste, commit
   or open account/settings files (`linkedin/` NordVPN settings, `ai/.env`). The `.env` files are absent
   from this checkout by design.
6. **Check API quota before bulk use:** Reed 1,000 calls/day, Jooble 500 calls *lifetime*, SerpApi free
   tier, Adzuna `--max-calls`. Never spend paid calls re-reading stored adverts.
7. **Bot protection is an obstacle, not a stop sign.** Use a real visible Chrome (his, or one opened by
   `open_chrome.command`/`.bat`) with either a human check-pass or an auto-click
   (`brightnetwork_dom.py --auto-click`). Do **not** call a real-browser approach "faked" or impossible;
   he explicitly rejected a "Claude won't pass the check" rule. Terms/robots are recorded, not gating —
   but keep an honest User-Agent (`PersonalJobFinder/1.0`) and sane delays anyway.
8. **Test a new source 1–3 times, then stop and report.** Don't grind on a block.
9. **Rate limits are separate from checks:** on 429 / Cloudflare 1015, slow down, back off, save the
   position, resume. Never fail silently.
10. **Personal data already in this repo:** `site-scraping-scripts-v2 copy/apply/me/` (CV, master
    profile, topic answers) and `apply/cv_out/` (76 generated CV files) are **committed to git**.
    Treat them as private: do not read them out loud, quote them, or send them anywhere.
11. **Commit only when the owner asks.** If on a default branch, branch first.
12. **Update `CONNECTOR_SPECS.md`** whenever a connector is built, changed or verified, and update §6 and
    §19 of this file when the state of the system changes.

### 2.3 What "complete" means for a connector

All four, or it is not done:

1. **Gets everything** — a full run matches the site's own count (or the filtered count matches the
   site's filtered count).
2. **Stores fully** — all fields, own `.sqlite` + CSV, site order, `_unknown_` where absent, skips stored
   jobs, keeps `first_seen`/`last_seen`.
3. **Controllable from its dashboard** — options, live progress, Stop, runs end to end.
4. **Documented and verified** — a dated spec section plus a spot-check of stored rows against the site.

---

## 3. Which folder is canonical — read this before anything else

```
/  (repo root)
├── site-scraping-scripts-v2 copy/   ← CANONICAL. Newest code. All new work happens here.
├── site-scraping-scripts-v2/        ← older snapshot of the same system (≈300 MB). Do not edit.
├── site-scraping-scripts/           ← generation-1 folder; git-ignored, largely superseded.
├── Old Versions/  Technical Work/  Chapters/  arena-briefs/  arena-job-scrapers/
│                                    ← reference material and AI bake-off output. Not wired in.
├── user_data/                       ← the owner's ratings (user.sqlite + user_<site>.sqlite). Never rebuild.
├── Start All.app / Stop All.app     ← macOS AppleScript applets that drive Mission Control.
└── *.md, *.xlsx, *.csv, *.html      ← docs, spreadsheets, exports (see §5)
```

Why the odd name: the folder was duplicated to give an AI a clean copy without disturbing the live tree.
The space in `site-scraping-scripts-v2 copy` is real — **quote it in every shell command**:

```bash
cd "/home/user/Job-Dashboard-Github-2/site-scraping-scripts-v2 copy"
```

Two generations of code coexist inside it and they look similar but behave differently:

| Generation | Examples | Notes |
| --- | --- | --- |
| **Legacy Streamlit** | `dashboard.py` (1,460 lines), `browse.py`, `graduate.py` | Needs `streamlit` + `pandas`. Old control room for the scrapers; browse/graduate read the merged snapshot. Still the only UI for some API sources. |
| **Current stdlib stack** | `finders/`, `mission_control/`, `gym/`, `radar/`, `dossiers/`, `jobs_in/`, `apply/` (server side), `relevance/view.py` | Python standard library only, binds `127.0.0.1`, one page per app. **This is the live UI.** |
| **Scrapers** | `<source>/<source>.py` | Need `requests` (+ `beautifulsoup4`, sometimes Playwright/JobSpy). Run from their own folder. |

Consequence: you cannot run the live dashboards in a bare sandbox without `requests`/`streamlit`; but the
**stdlib apps start and serve HTML with no third-party packages at all** `[Measured 18 Dec]`.

---

## 4. The mental model in one diagram

```
                        ┌──────────────────────────────────────────────────────────────┐
   INTERNET             │  about 30 scrapers, one folder each                          │
   (job sites, ATS,     │  <source>/<source>.py  →  <source>/<source>.sqlite (+ CSV)   │
    APIs, GraphQL) ────▶│  common.py schema: 12 cols, PK (source, job_id),             │
                        │  first_seen/last_seen, api_calls quota table                 │
                        └───────────────┬──────────────────────────────────────────────┘
                                        │ read-only
        ┌───────────────────────────────┼─────────────────────────────────────────────┐
        │                               │                                             │
        ▼                               ▼                                             ▼
  PER-SITE FINDERS              MERGE PIPELINE (older)                       SCORING / TRACKING
  finders/server.py <site>      build_jobs_all.py → jobs_all.sqlite/.csv     relevance/score.py → scores.sqlite
  ports 7505–7530               dedupe.py → jobs_dedup.sqlite + jobs_unique   relevance/learn.py → user ratings
  All Sites 7507                merge_sectors.py → jobs_unique_sectors.csv   lifecycle.py → lifecycle.sqlite
  All Jobs  7524                build_browse_db.py → jobs_browse.sqlite       shortlist.sqlite
        │                       (+ uk_filter.py labels)                              │
        └───────────────┬─────────────────────────────────────────────────────────────┘
                        ▼
             HUMAN LAYER (stdlib web apps)
   Mission Control 7600 · Jobs In 7640 · Apply Desk 7513 · Interview Gym 7610
   Graduate Radar 7620 · Employer Dossiers 7630 · Relevance viewer 7512
   Legacy: browse 7502 · graduate 7503 · Streamlit dashboard (no fixed port)
```

The **current UI bypasses the merge pipeline**: each finder reads its own source database directly and
read-only, and the All Jobs page imports the finders' own rules. The merge pipeline still exists, still
works, and still produces the CSV/snapshot files the older pages and the sector scoring use.

---

## 5. Repository root, item by item

| Path | What it is | State |
| --- | --- | --- |
| `site-scraping-scripts-v2 copy/` | **Canonical code + data placeholders** | Live |
| `site-scraping-scripts-v2/` | Previous snapshot (no `apply-v2`, `apply-exp1`, `apply_lab`, `apply_lab_copy`, `apply_test_v2`, `agentfill`) | Reference |
| `site-scraping-scripts/` | Generation-1 tree, git-ignored | Legacy |
| `CLAUDE.md` (this file) | Session-start orientation | Rewritten 18 Dec |
| `DETAILED_CLAUDE.md` | The long reference version | New 18 Dec |
| `CLAUDE 2.md` | 12 Dec version of this file; best source of 9 Dec per-source row counts | Reference |
| `DETAILED_SUMMARY.md` | Long history 29 Oct – 10 Nov (1,206 lines) | History |
| `PROJECT_VISION.md` | What "100% done" means (11 Nov) | Live intent |
| `BUILD_PLAN.md` | Phased plan with decisions D1–D7 (11 Nov) | Partly stale |
| `CONNECTOR_SPECS.md` | Per-source request specs, 1,452 lines; sections up to 17 + G1–G5 | Partly stale |
| `CONNECTOR_TERMINAL_DESIGN.md` | Generic question-flow design for connectors | Reference |
| `PRODUCT.md` | Product description; says "Flask" (wrong — stdlib) | Stale |
| `jobs-to-do.md` | Agreed-but-unbuilt items (Wordings/Workable, Bright Network descriptions) | Live TODO |
| `BRAINSTORM_LOG.md` | Ideas accepted/maybe, 10 Dec onward | Live ideas |
| `HANDOVER_gov_sources.md`, `HANDOVER_policy_sources.md` | 25 Nov state of government & policy sources | Reference |
| `SOURCES_LIST.md`, `SOURCES_LONGLONG…`, `SITE_LIST_PROMPT.md` | Candidate-source research | Reference |
| `DASHBOARD.html`, `x.html`, `chatgpt delete*.html` | Old static pages | Ignore |
| `Job Row Designs.html`, `Job-Rows-2.html`, `Mission Control Grid.html` | Row/UI design explorations | Reference |
| `All_Sources_Jobs.xlsx`, `Company_Names_By_Source*.xlsx`, `companies*.xlsx`, `jobs_unique_by_site.xlsx`, `SOURCE_CATEGORIES_*.xlsx`, `Site_Categories.xlsx`, `SITE_CATEGORIES_COMPARE_top25.xlsx`, `Companies_Classified_1000.xlsx`, `Companies_House_Match_Results.xlsx` | Analysis workbooks | Reference; some inputs to scripts |
| `chapters/`, `Chapters/` | Curated outputs of the Arena "bake-off" (Chapters 1–4 pieces) | Never wired in |
| `arena-briefs/`, `arena/`, `Site Scrapers - Arena/`, `arena-job-scrapers/` | Briefs and model outputs used to build connectors | Reference |
| `Deepseek Work/`, `Old Versions/`, `Technical Work/` | Old prototypes, saved pages, probes | Reference |
| `plans/` | `apply_plan.md`, `apply_agreed.md`, `mission_control_test_prompt.md`, `handoffs/` | Reference |
| `samples/` | Saved API responses (Reed, TARGETjobs) | Reference |
| `shields/`, `contracts.py` | Resilience helpers (worker health, pacing/backoff), only ever wired into a Bright Network variant | Dormant |
| `user_data/` | `user.sqlite` (ratings) + 14 `user_<site>.sqlite` (all 20,480-byte placeholders here) | Owner data |
| `Start All.app`, `Stop All.app` | AppleScript applets: start Mission Control then request `jobs, interview, graduate-radar, companies`; stop jobs, then listening ports, then Mission Control | Owner tooling |
| `run.sh` / `run.bat` | Legacy launchers for the Streamlit dashboard — they `cd` into `site-scraping-scripts` (**not** the copy) | Stale path |
| `run_finder.command/.bat`, `run_browse.*`, `run_graduate.*` | Legacy launchers; `run_finder` opens port **7504** while the finder listens on 7505 | Stale/buggy |
| `full_session_history.md` (1.1 MB), `session-ses_e689.md` | Old OpenCode transcripts | Do not read whole |
| `43462000` (22.8 MB, inside the copy) | An Office document with a numeric filename | Junk; ignore |

Git: a **single squashed commit**, `fe4a9c1` "Update" (2026-12-17). 4,215 tracked files. There is no
per-file history to rely on; the working tree is the only source of truth. Total working tree ≈ 982 MB,
of which ~660 MB is the two script folders.

---

## 6. Canonical folder map (`site-scraping-scripts-v2 copy/`)

### 6.1 The shared core (top level)

| File | Lines | Role |
| --- | ---: | --- |
| `common.py` | 168 | The scraper core: `init_db` (12-column `jobs` + `first_seen`/`last_seen` + `api_calls`), `save_job` (upsert on `(source, job_id)`), `is_known` (also stamps `last_seen`), `flush_seen`, `export_csv` (8 columns, `utf-8-sig`, scrape order), `money`, `clean`, `UNK="_unknown_"`, `load_env`, `count_call`/`calls_today`. |
| `gov_common.py` | 232 | Wraps `common` for the newer connectors: polite `Http` (honest UA, min delay, retries with back-off, `Blocked` exception), `Run` (per-job printing `[n/N] new|refreshed|seen title \| company`, `runs` table, `job_order`, `last_full_run.json` only after a complete run, `Summary:` line, exit 0/1/2), `txt`, `html_to_text`, `iso`, `base_args`. |
| `sources.py` | 28 entries | **The registry of what is wired.** `SOURCES[key] = {label, icon, dir, script, db, csv, status}` + `db_path()` / `csv_path()`. Registered: prospects, civilservice, totaljobs, ats, reed, adzuna, jooble, workable, smartrecruiters, myjobscotland, jobsac, charityjob, jobsgopublic, targetjobs, brightnetwork, efinancialcareers, milkround, unihub, studentjob, w4mp, cvlibrary, nhsjobs, nhsscotland, public_bodies, prosple, giveagradago, gradfind, policy_orgs. Status strings lag reality — check the DBs. |
| `live_reload.py` | 90 | Shared by every finder: re-read a database when its file (or `-wal`) changes; restart the server when a loaded project `.py` changes (unless busy); static files are read per request, so the page reloads itself. |
| `level_rules.py` + `level_rules.json` | 150 + JSON | Level labels computed live from titles. Labels: Graduate (`grad`,`grads`,`graduat*`), Junior, Internship, Placement, Trainee, Apprentice, Early careers (entry level, early career*, early talent, school leaver*, undergrad*), Spring/summer/insight; exclusion label **Experienced** (senior, snr, sr, principal, vice president, vp, chief, mid-level, head of, director, experienced). Term syntax: whole words, trailing `*` = any ending, space matches space or hyphen, optional `never` terms. Editable from the browse page. |
| `key_terms.py` | 100 | Fixed level/field term lists for `browse.py` (graduate, internship, placement, trainee, apprentice, scheme, programme, entry level, junior, assistant, analyst / finance, investment, banking, accounting, policy, politics, public sector, research, engineer, software, data, legal, marketing, sales, consulting, healthcare, teaching, construction), fold/prefix-fold rules, stop words. |
| `browse_terms.py` | 120 | Learned term counting for `browse.py` (plural folding, place-name noise removal at ≥100 rows, term pairs). |
| `uk_filter.py` | 250 | UK / Not UK / **Unclear** label from the location text only. Rules in order: UK word or full postcode anywhere → UK; a foreign country word in the *last* comma part → Not UK; otherwise a bare place name looked up in places **learned** from explicitly-labelled rows (≥75 % agreement, ≥2 rows), plus a `STRONG_ROWS=50` rule for single words in free text. Writes/refreshes a `uk` column + `ix_uk` index. Known mislabels: Bedminster, "Oxford OH", "Boston"/"Washington"/"Irvine"/"Melrose"/"Stamford" (the finders keep a `UK_TOWNS` override list). |
| `build_jobs_all.py` | 130 | Stacks 21 source DBs into `jobs_all.sqlite` (table `jobs_all` = `site` + 12 columns) and `jobs_all.csv` in the same run; writes `.tmp` files, checks sqlite rows = CSV rows = sum of sources, then `os.replace`. **Its SOURCES list predates NHS Jobs, Prosple, GradFind, Give a Grad a Go, Policy orgs, Public bodies.** |
| `dedupe.py` | 330 | Never touches `jobs_all.sqlite`. Union-find over three rules — same link (tracking params stripped; links shared by >8 rows treated as landing pages), cross-source company+title+place, same-source company+title+place **and** identical first-300-char description (≥100 chars). Winner order by `RANK` (employer feed → Reed → graduate board → general board → aggregator), then longest description. Writes `jobs_dedup.sqlite.job_groups` (one row per job, `keep`, `reasons`, winner), `jobs_unique.csv`, and a `dedupe_check.xlsx` sample per rule. Needs openpyxl for the workbook (and `companies_merged.xlsx` for the AI-reviewed company merge — optional, degrades gracefully). |
| `merge_sectors.py` | 45 | Adds `sector, sub_sector, sector_how_sorted, sector_confidence` to `jobs_unique.csv` → `jobs_unique_sectors.csv`, matching on lower-cased company name against `../Company_Names_By_Source_Divided_v3.xlsx` sheet `Companies`. |
| `build_browse_db.py` | 45 | `jobs_unique_sectors.csv` → `jobs_browse.sqlite` (`jobs` table + `sector_block` = the sector, "Multiple sectors" when it contains " / ", or "No sector"), two indexes, then calls `uk_filter.apply()`. |
| `browse.py` | 400 | Legacy Streamlit browser (port 7502 via launcher): site radio, sector, text search, UK/location, sort, level labels (multi-select + editor), hide-labels, learned/key term lists with click-to-include, term pairs, Exclude / Keep-anyway, page size 500, `Save` checkbox → shortlist, Shortlist view with notes + export, lifecycle status column. |
| `graduate.py` | 170 | Legacy Streamlit graduate page (7503): title matches `grad|grads|graduat*` **or** the site is in `INCLUDE_SITES = {Bright Network, UniHub}` (every job from those counts). Postgraduate/undergraduate deliberately excluded (shown as a count). |
| `shortlist.py` | 230 | Standalone shortlist store (no Streamlit): `add/remove/set_note/is_saved/saved_keys/list_jobs/export_xlsx/to_bytes`, key `(site, job_id)`, details copied in so it survives a rebuild, status read live from `lifecycle.sqlite`, export to `.xlsx` or `.csv` fallback, `python shortlist.py selftest`. |
| `lifecycle.py` | 800 | Open/closed tracker over 25 source DBs (read-only) → `lifecycle.sqlite` (`runs`, `status`, `events`, `sites`) + `lifecycle_report.md`. Statuses **open / missing / stale / closed / unknown** with a plain reason and `closed_on`. Complete-feed sites close after 2 missed complete runs; search sites never close on absence. A "run" is a `last_seen` day; it is *complete* if it saw ≥70 % of the median of earlier complete runs (or, on the first run, ≥70 % of unclosed jobs). Per-site evidence: Prospects `job_order`, TARGETjobs/any site with `last_full_run.json`, Milkround job-page 410s, `connector_closed` tables. `FRESH_DAYS = 7`. `python lifecycle.py selftest` passes. |
| `dashboard.py` | 1,460 | Legacy Streamlit control room: sidebar of 24 active sources, `render_connector_page(key)` for 14 of them, bespoke pages for Totaljobs / Employer ATS / the API sources / Prospects / Civil Service, per-source API quota bars, background runs (`start_source_run` → `python -u` in the source folder, log to `last_run.log`, live tail + `[n/N]` progress via `st.fragment(run_every=2)`), Stop via SIGTERM, Windows-safe `_pid_alive` (ctypes). |
| `parse_job_page.py`, `fill_descriptions.py`, `descriptions_filled.sqlite` placeholder | 250 / 110 | Generic job-page → description fetcher; tested on 3 pages per site; **failed** on CV-Library, Jooble API, Milkround, Totaljobs, W4MP, Ashby. No full run. |
| `scan_employers.py` | 160 | Employer discovery for Workable / SmartRecruiters from Common Crawl candidates; resumable; exit 2 on block. |
| `build_companies_house.py` / `match_companies_house.py` / `companies_house.sqlite` (placeholder) | 60 / 200 | UK Companies House bulk file (5.7 M rows live) → SIC codes → company sector hints. |
| `company_counts.py`, `exact_matches.py`, `exact_matches_log.csv`, `make_site_sheets.py` | — | Company-name analysis (28,982 names on 7 Nov), exact-match triple analysis (5,261 groups, 18,534 rows), per-site Excel sheets. |
| `ack` root data files | — | `jobs_all.csv` (74.7 MB, **224,233 rows**), `jobs_unique_sectors - Copy.csv` (55.9 MB, **204,429 rows**), `jobs_unique_sectors_graduate_divided(_trimmed).xlsx` (the owner's manual trimming workbook, `Total` 67,328 of a ~25,000 target), `companies*.xlsx`, `dedupe_check.xlsx`, `brightnetwork.xlsx`, `companies_house.sqlite` (placeholder). |

### 6.2 Source folders (30)

Each folder = one site: its script(s), its own `.sqlite` + `<name>_jobs.csv`, often `README.md`
(what it is + a placeholder note), `last_full_run.json`, `last_run.log` (git-ignored), and sometimes
`open_chrome.*` (real-Chrome launchers), `.env` (absent here), legacy copies and variants.

Registered in `sources.py` (28): adzuna, ats, charityjob, civilservice, cvlibrary, efinancialcareers,
giveagradago, gradfind, jobsac, jobsgopublic, jooble, milkround, myjobscotland, nhsjobs, nhsscotland,
policy_orgs, prospects, prosple, public_bodies, reed, smartrecruiters, studentjob, targetjobs, totaljobs,
unihub, w4mp, workable, prospects…

Not registered (built, data exists, no `sources.py` entry): `indeed/`, `linkedin/`, `gradcracker/`,
`jooble/jooble_site.py` (source name `joobleweb`), `jobteaser/`, `findajob/`, `intl_orgs/`, `ats/slug_guess`,
`serpapi/`, `careerjet/`, `findwork/`, `unihub` receiver is registered but runs as a script.

Briefs only, no connector: `eurobrussels/`, `public_extra/`, `arena_samples/` (11 real saved pages used as
fixtures), `arena-job-scrapers/` (rounds 1–2 of model-built scrapers).

### 6.3 The live UI

| Folder | What it is |
| --- | --- |
| `finders/` | **All per-site dashboards.** `server.py <site>` + `static/` (app.css, app.js) serve 13 settings-driven sites from `sites/<site>.py` (SITE block: LABEL, SOURCE, PORT, DB_PATH, USER_DB, SCRAPER, NEEDS_CHROME, DEFAULT_RATE_TYPES, `TOTAL_RE`, `COUNTS_RE`, `site_extras()`, `row_to_job()`) and `sites/<site>.html`. `bright/`, `unihub/`, `efinancialcareers/` have their own `server.py` (different data routes: CDP 9222 / pasted console script / JSON service). `all_sites/` = tabs for 17 entries and starts/stops the finders it started. `jobs/` = the combined **All Jobs** page (port 7524) with `categories.py` (Graduate Jobs, Internships, Placements, Insight & Spring Weeks, Apprenticeships, Entry Level / Junior, Analyst, Other: Law, Other), `description_tags.py`, uk_filter-based "Hide outside UK" default, Love/Like/Okay/No ratings, and `relevance/learn.py` match scores. |
| `Site Dashboard/` | 34 double-click launchers (`.command` macOS + `.bat` Windows) for: All Sites 7507, Bright Network 7505, UniHub 7506, Prospects 7508, TARGETjobs 7509, Milkround 7510, eFinancialCareers 7511, NHS Jobs 7520, NHS Scotland 7521, Jobs Go Public 7522, Public bodies 7523, GradFind 7525, Give a Grad a Go 7526, Prosple 7527, W4MP 7528, Civil Service 7529, Policy organisations 7530. They use `../../venv-mac/bin/python` if present, else `python3`. |
| `mission_control/` | 7600. Blank-page shell in the product's visual language: top bar, sidebar, home cards, `GET /open/<name>` (starts the app if needed, then 302), `GET/POST /api/ai-account` (reads account *names* from `~/.omniroute/storage.sqlite` and saves the choice to `ai/account.json`), fonts borrowed from `finders/bright/static/fonts`, Host/Origin checks via `apply/cvlab/security.install`. `APPS`: jobs→7507, jobs-in→7640, interview→7610, graduate-radar→7620, companies→7630, cv-lab→7513 (`DESK_PORT`). `ALSO = {"jobs": ("apply", 7513, "desk.py")}`. **It does not discover `feature.json` manifests** (the brief asked for it); see §18. |
| `jobs_in/` | 7640. "Jobs In" — the site control room: a row per site (open/stored, last update, last full run and the site's count then, newest job, state, how the last update ended), update one/ticked/due (3.5-day default), 1–6 concurrent, pause/resume (finder's own stop), check-only mode, needs-you detection ("quick check", "captcha", "verify you…"), every run recorded in `data/jobs_in.sqlite`. Imports `SITES` from `finders/all_sites/server.py` (never copies scrape logic), calls the finders' `/api/scrape/{start,status,stop}`. 52 unit tests pass `[Measured 18 Dec]`. |
| `gym/` | 7610 (README) / 8610 (`feature.json`). Interview & test practice: numerical/verbal/SJT/logical question banks generated by code, mock interviews, STAR examples, interview dates, spaced repetition, assessment-centre drills, optional AI via `ai/ai_client.py`, own data in `gym/data/gym.sqlite`. **Its selftest fails in this sandbox** (`ValueError: Invalid literal for Fraction: '1,025'` in `generators.py:498`) `[Measured 18 Dec]`. |
| `radar/` | 7620 / 8620. Graduate Scheme Radar: watchlist of employers and schemes with cycle years, opening/closing dates and a *sureness* label (confirmed / from an advert / **estimate**), seed list, matching against all job DBs (`GRAD_WORDS`, `SCORE_LEVELS`, company-name normalisation that deliberately does *not* match "Deloitte Digital" to "Deloitte"), match confirm/reject memory, year timeline + next-60-days, `.ics` export with stable IDs, alerts, CLI `radar.py check [--notify] [--full]`. 182 selftests pass `[Measured 18 Dec]`. |
| `dossiers/` | 7630 / 8630. Employer Dossiers (+ the planned AI Job Reader): per-employer page built read-only from the job DBs, his own notes/choices/aliases, Companies House match with confidence and alternatives, AI summary built only from supplied facts. `server.py` 918 lines, `jobcore.py` 573, `matching.py`, `selftest.py` (needs `job_reader/make_fake_data.py`, which does not exist in this tree). |
| `apply/` | **Apply Desk** (7513 via launcher/`DESK_PORT`; `desk.py` default is 8513 — see §18), form fillers, CV lab. Details in §13. |
| `relevance/` | `score.py` (fixed-rule scorer, 888 lines), `profile.json` (the owner's profile and every weight), `profile.example.jsonc`, `learn.py` (rating-driven learner), `view.py` (7512), `scores.sqlite`, `check_sample.csv` (100 rows for accuracy marking), `REPORT.md` (24 Nov results), `AI_STEP.md` (design-only AI pass). |
| `verify/` | `verify_site.py` (779 lines) → `CHECKLIST.md` (32 KB) + `results.json` + `manual_checks.json`: checks A data, B coverage vs site count, C finder page, D update flow, E combined app, F spec section, G template/launcher/description, H manual. Covers 6 sites today. |
| `ai/` | `ai_client.py` (shared AI helper), `account.json`, `test_ai_client.py`, `ai.sqlite` placeholder. |
| `tools/`, `requirements/` | Measurement helpers for the CV lab (`tools/measure.py`, `demo_person.py`, `seed_demo.py`) and the rules-only job requirements card (`requirements/extract_requirements.py` — **imports the old `../finder` path, so it is broken here**). |
| `apply_test_v2/`, `apply-v2/`, `apply-exp1/`, `apply_lab/`, `apply_lab_copy/`, `agentfill/` | Historical/parallel Apply work. `apply/` is the current one; `apply_test_v2/` is the test harness twin. Don't "fix" them. |

### 6.4 Ports (authoritative, from `finders/all_sites/server.py` and the launchers) `[Measured 18 Dec]`

| Port | App |
| --- | --- |
| 7502 / 7503 | Legacy Streamlit `browse.py` / `graduate.py` |
| 7505 | Bright Network finder (`finders/bright`) |
| 7506 | UniHub finder (`finders/unihub`) |
| 7507 | **All Sites** (`finders/all_sites`) — starts the finders itself |
| 7508 / 7509 / 7510 | Prospects / TARGETjobs / Milkround (`finders/server.py <site>`) |
| 7511 | eFinancialCareers (`finders/efinancialcareers`) |
| 7512 | Relevance viewer (`relevance/view.py --port`) |
| 7513 | **Apply Desk** (`apply/desk.py` when `DESK_PORT=7513`; its own default is 8513) |
| 7520–7523 | NHS Jobs / NHS Scotland / Jobs Go Public / Public bodies |
| 7524 | **All Jobs** combined page (`finders/jobs`) |
| 7525–7527 | GradFind / Give a Grad a Go / Prosple |
| 7528–7530 | W4MP / Civil Service Jobs / Policy organisations |
| 7640 | Jobs In |
| 7600 | Mission Control |
| 7610 / 7620 / 7630 | Interview Gym / Graduate Radar / Employer Dossiers (the `feature.json` files say 8610/8620/8630 — see §18) |
| 8540 / 8542 | Apply Lab (`apply_lab`, `apply_lab_copy`) |
| 127.0.0.1:20128 | Local AI proxy (OmniRoute), OpenAI-style `/v1` |

Chrome DevTools (CDP) ports: **9222** Bright Network, **9223** the shared site-finder Chrome (Milkround,
Jooble website, eFinancialCareers scrape, JobTeaser variants), **9224** the Apply Chrome
(`apply/open_chrome_apply.command`), **9230** Find a Job / Work Hub, **9235** policy & international
`chrome_only` fallback, **9240** tests.

---

## 7. The data model

**Every source database has the same table.** Older copies may lack the last two columns; every reader
must cope with that.

```sql
CREATE TABLE jobs (
  job_id       TEXT NOT NULL,   -- unique only within a source; may contain colons (greenhouse:acme:4940752101)
  source       TEXT NOT NULL,   -- lower-case key: 'reed', 'targetjobs', 'nhsjobs', 'joobleweb'
  title, company, location, salary, description, posted_date, closing_date, job_url, apply_url TEXT,
  raw_record   TEXT NOT NULL,   -- the site's own JSON/document, verbatim (this is most of the 2.7 GB)
  first_seen   TEXT,            -- ISO date stamped by save_job / is_known; NULL = stored before tracking began
  last_seen    TEXT,
  PRIMARY KEY (source, job_id)
);
CREATE TABLE api_calls (source TEXT, day TEXT, calls INTEGER, PRIMARY KEY (source, day));
```

Conventions and traps:

- `_unknown_` (also `''` or NULL in older rows) means "not obtained". Never guess, never fill in.
- Dates are `YYYY-MM-DD` when known. Some sources still store text ("2 days ago", `03/11/2026`) — Indeed's
  CSV in this tree shows `03/11/2026`.
- `location` is free text and may list several places separated by `; `, `|` or newlines, or be a long
  multi-country list. `uk_filter.py` is the only shared interpretation.
- `salary` is free text with flags like `(estimated)`, `(unreliable)`, and is missing for ~2/3 of jobs.
- **The `site` label vs the `source` key trap:** `jobs_all`/`jobs_browse`/`scores.sqlite`/`lifecycle.sqlite`
  `status`/`shortlist.sqlite` use the human **label** ("Prospects", "TARGETjobs"); source databases and
  `apply/desk.sqlite` keys use the **key** ("prospects", "targetjobs"), and desk keys are
  `"<key>:<job_id>"` split at the **first** colon. Every tool that joins must try both.
- Extra tables by site: `job_order(job_id, pos)` (the site's list at the last complete run — absence means
  closed), `job_tags` (Prospects facets, eFinancialCareers tags), `job_details` (Civil Service side panel),
  `job_seen` (eFinancialCareers), `runs`/`org_runs`, `connector_closed`/`connector_progress` (Arena
  connectors), `gradfind_id_probe` (GradFind's 404/410 memory), `api_calls` everywhere.
- **Every `.sqlite` in this checkout is an empty placeholder** except the apply/question stores: the job
  DBs are 20,480-byte files with empty `jobs` + `api_calls` tables `[Measured 18 Dec]`. Two exceptions:
  `prospects/prospects_jobs.sqlite` holds **2 made-up demo jobs** (ids `demo1`, `demo2`, dates
  2026-12-13/2027-02-11, `example.com` links) that exist solely to test the Apply buttons, and
  `relevance/scores.sqlite` has its full schema but 0 rows. Treat 0 rows as "this clone has no data", never
  as "the project has no jobs". See `site-scraping-scripts-v2 copy/README.md` for the live row counts.

---

## 8. Sources: what is built and how each is read

Rows are the last recorded live counts (9 Dec, `CLAUDE 2.md`, and 25 Nov handovers) — **not** present in
this checkout. Mechanisms are from the code.

| Source | Rows | Mechanism | State / notes |
| --- | ---: | --- | --- |
| Indeed | 75,995 | `python-jobspy` → Indeed's app GraphQL; `--sweep N` splits time windows | 7 Nov. Not registered. Planes behind Cloudflare for plain requests. |
| eFinancialCareers | 70,160 | Site's public JSON search; `--scope graduate|all`, sliced under the site's 10,000 cap | 6 Nov. Mostly non-UK (≈11.8k UK). Finder 7511. No full re-run. |
| Employer ATS | 21,179 | Greenhouse/Lever/Ashby/Workable/SmartRecruiters/Workday public feeds; `harvest.py` finds Workday tenants in other sources' links | 1 Nov. Slug list from the old DeepSeek prototype; ~1/3 dead boards. |
| NHS Jobs | 11,884 | `GET /api/v1/search_xml?limit=100&page=N` (XML, 100 max) + advert pages with `--details` | 25 Nov: **= site's 11,884**. Descriptions only for opened jobs. |
| Jobs Go Public | 10,428 | `jobsgopublic_full.py` (copy) reads Next.js `__NEXT_DATA__`, 10/page, 10 s crawl delay | 25 Nov: **10,423 = site** (+5 old test rows). Arena `jobsgopublic.py` untouched. |
| SmartRecruiters | 10,335 | Public boards API, per-employer | 3 Nov; ~30 employers were dropped over salary parsing, later fixed; full re-run pending. |
| CV-Library | 10,201 | Real Chrome (CDP), 4 sort orders to beat a 10,000-result cap, 250/page | 6 Nov; killed by Cloudflare 1015; 3 sort orders + details left. |
| Adzuna | 7,312 | Official API (`app_id`/`app_key`), 50/page, ~5,000 distinct per search | 4 Nov. Salaries flagged `(estimated)`. |
| Workable | 6,280 | `--all-uk` public board API (20/page, `nextPageToken`) | 6 Nov; stopped at 429 page 313/514; site had 10,266. Resume exists. |
| Milkround | 5,856 | Own Chrome (9223), in-page fetch of `__PRELOADED_STATE__`; job pages for JobPosting | 4 Dec update. Shares job ids with Totaljobs. Needs a UK address. |
| TARGETjobs | 5,650 | `POST /ext/svc/inferno-search-service-1-0/search`, up to 1,000/request | Full 23 Nov **3,767 = site**; updated 4 Dec. Finder 7509. |
| Bright Network | 4,854 | Real Chrome (9222), DOM + JSON-LD; 10/page and an offset cap at 1,000, so searches are split (job type → sector → sub-sector → location) | 4 Dec. **Never edit `brightnetwork.py`; the live one is `brightnetwork_dom.py`.** |
| Prosple | 3,835 | Two public GraphQL services (search gateway + content API), 34 bucketed searches under the 10,000 cap, 40 descriptions per request, UK sitemap + UK-location keep rule | Full 9 Dec: 3,579 live, 34 min. `--details`, `--worldwide`. |
| Reed | 3,610 | Official API (key as basic-auth user), 100/call, 1,000/day, one detail call per job | 4 Nov; description backlog; ~1,916 of 3,610 have long descriptions. |
| CharityJob | 1,689 | HTML + JSON-LD, 1 s delay | Full run not done since 3 Nov (~1 h). |
| Gradcracker | 1,441 | Server-rendered HTML, `gradcracker.py`…`gradcracker9.py` | 31 Oct. Not registered. |
| Civil Service Jobs | 2,275 | Visible Chrome (Playwright persistent profile) past a "Quick Check", 54 pages × 25, stable `jobs.cgi?jcode=` | Details complete for the original 1,333. Finder 7529 added 10 Dec. **Deletes closed rows** and crashed mid-run on 10 Dec (pages 21 & 27 of 47). |
| UniHub | 1,078 | `receiver.py` HTTP receiver + a JS console script pasted into the owner's **logged-in** Bath MyFuture tab | 9 Dec. Not a scraper by design. |
| JobTeaser | 1,002 | Chrome CDP 9250, reads the open tab's search (so filters/locale leak in) | Not registered; live `--limit 5` never completed (403). |
| Find a Job / Work Hub | 894 | Real Chrome 9230, server-rendered pages, ~50/page | Capped test of 102,958 (~2,060 pages ≈ 55 min ≈ 300 MB). No finder. |
| NHS Scotland | 834 | JobTrain `_JobCard?Skip=n` endpoint (12/call) + job pages | 25 Nov: **834 = site**, all with descriptions (15.4 min). |
| Prospects | 829 | Unauthenticated JSON API (`/api/jobs`, size ≤1,000) + JSON-LD details; facets via tnr ids | Full 9 Dec (site 612 at that moment). Finder 7508. `job_order` = live set. |
| Jobs.ac.uk | 608 | HTML + JSON-LD, 100-page cap per search, only 9 keywords | Site was down 25 Nov ("cyber security issue"); needs an all-jobs mode. |
| Jooble API | 445 | Official API, key in URL, **500 calls lifetime** | 6 Nov. Descriptions are snippets. |
| GradFind | 327 | HTML lists + sitemap + a numeric `/jobs/<n>` sweep from 31,000 with 404/410 memory | Full run not done. ~9,300 requests ≈ 77 min estimated. |
| W4MP | 385 | Headless Playwright, no arguments, its own INSERT (so no `first_seen`/`last_seen`) | Updated 10 Dec (79 new). No advert text. CSV = live only. |
| StudentJob | 241 | HTML + JSON-LD | 1 Nov. |
| Public bodies | 203 | Per-employer platforms (Workday, Oracle Recruiting Cloud, Eightfold, SuccessFactors, iTrent) via `employers.json` (BoE, FCA, Ofcom, ICO, National Archives, British Council, BBC, Scottish Gov, NI Assembly) | 25 Nov: **203 = sum of employer counts**. |
| Policy organisations | 153 | `policy_orgs/feeds.py` readers (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Teamtailor, Personio, BambooHR, Pinpoint, Workday, SuccessFactors, iCIMS, plain page, optional headless/render) + `runner.py` (~105 think tanks) | 25 Nov: 137 jobs in 3 min 14 s, 9 orgs failed, 2 blocked, 15 `chrome_only`. Finder 7530 (10 Dec). |
| myjobscotland | 118 | HTML + JSON-LD | 3 Nov. |
| LinkedIn | 106 | Guest feed + NordVPN rotation (`linkedin_vpn_4.py`) | ~30 jobs/IP before 429; judged not feasible in bulk. Not registered. Never open the VPN settings. |
| Totaljobs | 102 | Visible Chrome, `window.__PRELOADED_STATE__`, `--wait-human` | Not verified. Old Apify scripts now read `APIFY_TOKEN` from the environment (fixed). |
| Give a Grad a Go | 30 | Public JSON search widget API, 100/page | 8 Dec: **30 = site**. |
| Jooble website / International bodies | 15 / 3 | Chrome 9223 / `intl_orgs` (UN tested: 434 listed) | Tests only. |
| Careerjet, Findwork, SerpApi | 40 / 277 / 10 | Old API scripts from 31 Oct | Not rebuilt, low priority. |
| EuroBrussels, public_extra, 80,000 Hours, EURAXESS, EURES | — | Briefs / probes only | Not built. |

Common scraper conventions: run as `python -u <script>` **from the source folder** (they import
`../common.py`), print `[n/N]` progress plus **one line per job**, end with a `Summary:` line, exit
`0` ok / `1` error / `2` blocked-or-quota, own DB + CSV, skip stored jobs where the site allows, `--limit`,
`--pages`, `--delay` (can only be *raised*), `--all`/`--yes` to skip questions (the dashboard passes these
because Windows `NUL` reports `isatty() == True` and would otherwise block on `input()`).

---

## 9. The merge → filter → browse pipeline (older, still valid)

Run order matters; each step reads the previous file:

```bash
cd "/home/user/Job-Dashboard-Github-2/site-scraping-scripts-v2 copy"
python build_jobs_all.py       # needs data in the source DBs; writes jobs_all.sqlite + jobs_all.csv
python dedupe.py               # needs openpyxl; writes jobs_dedup.sqlite, jobs_unique.csv, dedupe_check.xlsx
python merge_sectors.py        # needs openpyxl + ../Company_Names_By_Source_Divided_v3.xlsx
python build_browse_db.py      # writes jobs_browse.sqlite and calls uk_filter
python lifecycle.py update     # writes lifecycle.sqlite + lifecycle_report.md
python shortlist.py selftest   # sanity
python -m streamlit run browse.py --server.port 7502
```

What each step's numbers were when last run `[Recorded]`: 224,165 stacked → 204,362 unique (19,803
removed, 8.8 %: 14,882 cross-site/same-link, 4,921 same-site repeats) → sectors for 192,860 of 204,362 jobs
(94.4 %) → `jobs_browse.sqlite` with UK 144,715 / Not UK 57,191 / Unclear 2,456 → lifecycle 228,116 rows
(open 8,722, missing 0, stale 69,702, closed 10,954, unknown 138,738 on 24 Nov).

Dependencies that break silently if absent: `openpyxl` (dedupe workbook, sector merge, shortlist export),
`companies_merged.xlsx` (AI-reviewed company spellings — dedupe continues without it and says so),
`jobs_unique_sectors.csv` (browse DB; the exact name matters — the copy in the tree is
`jobs_unique_sectors - Copy.csv`).

---

## 10. Filtering and scoring (three different things — don't conflate them)

1. **`uk_filter.py`** — UK / Not UK / Unclear from location text. Used by the browse DB, `score.py` and the
   All Jobs page (which also holds a `UK_TOWNS` override list learned from adverts: boston, castle cary,
   irvine, malvern, media city, melrose, stamford, washington).
2. **`level_rules.py`** — early-career labels vs the **Experienced** exclusion label, computed live from
   titles. Used by `browse.py`, `score.py` and (indirectly) the All Jobs page.
3. **Fixed scorer `relevance/score.py`** — every preference in `profile.json`; 0–100 + band
   (Strong ≥70, Possible 50–69, Weak 30–49, No) + confidence (high = full advert read, low = title only) +
   reasons stored as `points:reason_id` pairs decoded through `reason_text`. Hard filters (not UK, clearly
   senior) go to "No" with the reason and are **never dropped**. Weights: field up to 45, level up to 40,
   place ±5/−3, avoid down to −50, sector likes/dislikes, optional CV word overlap. Writes
   `scores.sqlite` (feeds the Apply Desk bands), ~2–3 min for 228k rows, `--explain SITE JOB_ID` for one job.
   24 Nov results: Strong 3,164 (Finance 3,127 / Politics 37), Possible 2,895, Weak 15,533, No 181,941.
   **Accuracy has never been measured** — `check_sample.csv` awaits the owner's verdicts.
4. **Learning scorer `relevance/learn.py`** — every job starts at **50** and moves only from the owner's
   Love / Like / Okay / No ratings with tapped reasons (stored in `user_data/user.sqlite`). No AI, no
   built-in bias, a low score never hides a job. Powers the All Jobs page. (90 ratings recorded on 12 Dec;
   ratings made in a single-site finder go to `user_<site>.sqlite` and do **not** train it.)
5. **All Jobs categories** (`finders/jobs/categories.py`) — Graduate Jobs, Internships, Placements, Insight
   & Spring Weeks, Apprenticeships, Entry Level / Junior, Analyst, Other: Law, Other — driven first by each
   site's own job-type vocabulary, then by title words.

---

## 11. Feature apps and the plug-in contract

`feature.json` in each feature folder declares `{key, label, port, start, order, job_action?, company_action?}`
and the app must answer `GET /api/health` and `GET /api/summary` (`{cards:[{title,value,detail,path}]}`),
bound to `127.0.0.1`, honouring `FEATURE_PORT`. Job links are `?site=<source key>&job_id=<id>`, company
links `?name=<company>`.

Current manifests: gym (8610, job_action "Practise for this job"), radar (8620, job "Add to radar",
company "Watch this employer"), dossiers (8630, company "Employer dossier"), jobs_in (8640). **Mission
Control's own `APPS` table uses 7610/7620/7630/7640 and does not read `feature.json` at all**, so the
manifest ports and the shell disagree — see §18.

---

## 12. The Apply stack (`apply/`)

The heart of "acting" on the jobs. **It never presses Submit.**

| Piece | What it does |
| --- | --- |
| `desk.py` (2,195 lines) | The Apply Desk server. Routes: `/` queue, `/to-apply`, `/needs-you`, `/applications`, `/archive`, `/tracker`, `/job?key=site:job_id`, `/fill`, `/cv`, `/cv.pdf`, `/cover.pdf`, `/about-me`, `/canvas`, `/test` + `/test-frame` + `/test-status` (live browser picture and clicks), `/health`, `/systems`, POST `/submitted`, `/queue-fill`, `/save-answers`, `/save-cv`, `/save-cover`, `/approve-answer`, `/link-fact`, `/rebuild`, `/reload-drafts`, `/test-input`, `/test-mark`, `/remember`, `/write-why-us`. Builds the queue from `scores.sqlite` (Strong, dup 0, not closed) + lifecycle; 50/page; soonest deadline first. |
| `apply.py` (1,881 lines in the twin `apply-claude-main.py`/`apply-github-2.py`; `apply_test_v2/apply.py`) | The form-filling CLI: `extract` (public question readers), `extract --browser` (page 1 in the apply Chrome), `todo`, `import`, `fill SITE:JOB_ID [--test] [--continue] [--create-account] [--wait S] [--no-watch] [--cdp URL] [--url LINK --platform P] [--me FILE]`, `--result-json`. Greenhouse code is original and proven; everything else is delegated to `fillers/<platform>.py`. |
| `fillers/` (55 files) | `engine.py` (the shared engine: reads every question in all frames and shadow DOM, answers from `applicant.json` → saved answers → extra profile keys, presses only Next/Continue/Save-and-continue, stops on Review, waits for the human at robot checks and email codes, signs in only with Keychain passwords, never Submits), `_generic.py`, `_http.py`, plus ~50 platform modules: greenhouse, workday, oracle/taleo, icims, successfactors, oleeo, smartrecruiters, ashby, lever, workable, pinpoint, teamtailor, milkround, civilservice, nhsjobs, trac, eploy, itrent, epso, inspira, avature, bamboohr, recruitee, personio, jobvite, tribepad, jazzhr, breezy, dayforce, ukg, phenom, hirehive, rippling, webrecruit, hireroad, pageup, peoplehr, cornerstone, cezanne, brassring, hibob, zoho, talentlink, targetconnect, contacthr, kallidus, join, jobtrain, jobsgopublic, employer (board-link follow). |
| `keychain.py` | macOS Keychain only. Service `job-apply-<platform>-<tenant>`; passwords enter via stdin; `list` shows names, never values. |
| `systems.py` (1,084 lines) | The `/systems` page: one row per application platform with a six-rung proof ladder (Ran / Noted / Never tried), queued jobs a fix would unlock, one named "test next", `--test` runs on the fake applicant with a 180 s limit, a Chrome lock shared with Auto-Fill, and a scrubbed "copy fix report" (typed values, emails, phones, applicant values removed). |
| `resolve_portals.py` | Builds `portals.sqlite` (3,164 portals here) by classifying each job's application route from its own link, its raw record, a plain request, or the browser. 25 Nov: 881 of 3,164 Strong jobs on a known platform (Workday 303, Greenhouse 134, Oleeo 106, Oracle 65, SmartRecruiters 63, iCIMS 46, SuccessFactors 42…). Writes `PORTALS_REPORT.md`. |
| `cvlab/` (25 modules) | The CV lab: facts, fields, statements (many wordings per experience), gaps, answer bank, adverts, letters, deadlines, dupes, narrow, qgroups, render, router, sent, settings, security (Host/Origin checks reused by Mission Control), web, compose, service, employer, cover_letter_bridge. Data in `cvlab.sqlite` (placeholder here) + `me/` (personal, committed). |
| `wordings/` | Dropdown-wording collector: `collect.py` (portal filters), `wordings.sqlite` here holds **6,312 questions and 1,390 collection runs**; `dropdowns.py` maps wordings to real options. Workable refused further requests after 20 of 898 employers (HTTP 429) — paused 13 Dec. |
| `cover_letter.py`, `answer_types.py`, `ai_fill.py`, `scan_form.py`, `dropdowns.py`, `places.py`, `wording_ai.py`, `cv_render.py`, `link_test.py` | Supporting modules: letter drafting (32 KB), question typing/normalisation (30 KB), AI answer drafting with a strict "never invent" system prompt, form scanner, dropdown matching, place lists, AI wording helper, rule-only one-page CV renderer (Chrome → PDF; drops least-relevant bullets to fit), link checker. |
| Docs | `DESK_README.md`, `FILLERS.md` (per-platform truth table), `HANDOVER_fillers.md` (what was tested, on what page, and what stopped where), `SYSTEMS.md`, `AI_FILL_MESSAGES.md` (every message sent to the AI, with made-up values), `PORTALS_REPORT.md`, `NEW_SOURCE_PLATFORMS.md`. Read `FILLERS.md` before promising anything. |
| State | **0 answers saved, 0 applications recorded, 0 submitted** (the `track`/`submitted_applications` tables are empty; `drafts` holds 69 drafts). `apply.sqlite` holds 1,629 jobs and 9,500 questions from the public question readers `[Measured 18 Dec]`. |

---

## 13. The AI layer (`ai/ai_client.py`)

OpenAI-style client for a **local** OmniRoute proxy: `AI_BASE_URL` default `http://127.0.0.1:20128/v1`,
`AI_MODEL` default `agy/gemini-3.5-flash-lite`, `AI_DAILY_LIMIT` 300, `AI_MIN_INTERVAL` 1 s,
`AI_CONNECTION` = account id (blank = proxy decides; the dashboard dropdown writes `ai/account.json`
which wins). Standard library only. `ask`, `ask_json` (with a `check` callback), `search` (for dossiers).
Replies cached in `ai.sqlite` by prompt hash (prompts not stored), usage logged per day, `set_fake()` for
tests, exceptions `AIError` / `AIOff` / `AILimit` / `AIBadReply` so callers can carry on with AI off.
CLI: `python ai_client.py status` / `ping`. Used by gym, dossiers and `apply/ai_fill.py`; never required.

---

## 14. Verification

`verify/verify_site.py [all|site…]` writes `CHECKLIST.md` + `results.json`. Checks per site: **A** data
integrity (unique ids, fill rates vs bars, valid dates, links on the right host, no double-listed jobs,
`first_seen` coverage), **B** coverage (stored open vs the site's own count within 3 %, a real update
completed from the dashboard), **C** finder page (all files served, JS parses, every stored job listed,
facet counts recount, 25 random job pages match the DB, closed hidden by default), **D** update flow on a
copy in a simulated browser, **E** registered in All Sites, **F** has a `CONNECTOR_SPECS.md` section,
**G** template parity + launcher + description median + apply link, **H** manual checks (owner only).
The 24 Nov checklist covers UniHub, Bright Network, Prospects, TARGETjobs, Milkround, eFinancialCareers;
everything else fails F/G/H by absence. Use it to answer "is this site done?" instead of guessing.

---

## 15. Environment and how to run things

**The owner's machines.** Mac is primary: `/Users/alextaylor/Job-Dashboard-Claude-Main`, Python
**3.15** in `venv-mac/`; Windows PC is secondary: `venv/` Python 3.10.2. Scrapers need `requests`
(plus `beautifulsoup4`; Playwright for the Chrome routes; `python-jobspy` for Indeed). The stdlib apps
need nothing. Disk is tight (6.3 GB free of an 11 GB project on 12 Dec; a 25 Nov session stopped at 3.0 GB).

**This checkout (sandbox).** Python **3.11.2** `[Measured 18 Dec]`. Installed: nothing beyond the standard
library — **no streamlit, pandas, requests, bs4, playwright, openpyxl, flask, jobspy**. Therefore:
- the legacy Streamlit pages cannot run here;
- no scraper can run here (they all import `requests`);
- **the stdlib finders, Mission Control, Jobs In, Apply Desk, Radar, Gym and Dossiers do start** — the
  finder served HTTP 200 on port 7599 with an empty database `[Measured 18 Dec]`.

Minimal smoke test that works here:

```bash
cd "/home/user/Job-Dashboard-Github-2/site-scraping-scripts-v2 copy"
python3 finders/server.py targetjobs          # then open http://127.0.0.1:7509  (empty list)
python3 -m unittest discover -s jobs_in/tests # 52 tests, ~38 s
python3 radar/server.py --selftest            # 182 checks
python3 lifecycle.py selftest; python3 shortlist.py selftest
```

**How the owner starts everything:** `Start All.app` → Mission Control (7600) → it starts Jobs (7507),
Jobs In (7640), Apply Desk (7513), Gym (7610), Radar (7620), Dossiers (7630) on demand. `Stop All.app`
stops Jobs, then the listening ports, then Mission Control. Per-site launchers live in `Site Dashboard/`.

**Adding a site today:** write the scraper in its folder using `common`/`gov_common`; add settings to
`finders/sites/<key>.py` + wording `<key>.html`; add a line to `finders/all_sites/server.py` `SITES`,
`finders/jobs/server.py` (`SITES`, `LABEL`, `UK_SITES` if UK-only), `sources.py`; two launchers in
`Site Dashboard/`; optional category rules in `finders/jobs/categories.py`; a `CONNECTOR_SPECS.md`
section; a `verify_site.py` entry.

---

## 16. Test status as measured on 18 December 2026

| Check | Result |
| --- | --- |
| `py_compile` over 482 files (excluding `arena-job-scrapers/`) | **0 failures** |
| `python shortlist.py selftest` | **PASSED** (export fell back to `.csv` — no openpyxl here) |
| `python lifecycle.py selftest` | **PASSED** |
| `python radar/server.py --selftest` | **182 passed, 0 failed** (incl. "every file under site-scraping-scripts is byte-for-byte unchanged") |
| `python -m unittest discover -s jobs_in/tests` | **52 tests OK** in 37.5 s |
| `python gym/server.py --selftest` | **FAILS**: `ValueError: Invalid literal for Fraction: '1,025'` at `gym/generators.py:498` |
| `python dossiers/server.py --selftest` | **Cannot run**: needs `job_reader/make_fake_data.py`, which does not exist in this tree |
| Finder HTTP smoke test (TARGETjobs on 7599) | **HTTP 200**, 7,630-byte page, no traceback |
| `requirements/extract_requirements.py` | **Broken import**: `sys.path` points at `../finder`, which no longer exists (now `finders/`) |
| Legacy Streamlit pages, scrapers, apply fillers | **Not runnable here** (missing third-party packages, no browser, no owner data) |

Nothing above proves the system works on the owner's data; it proves the code is syntactically sound and
that the fake-data selftests that can run here do pass, with the two exceptions named.

---

## 17. Where the real data lives (and why this clone looks empty)

Every source `.sqlite` here is a placeholder because GitHub is not for gigabytes. The live files are on
the owner's Mac. The placeholder README (`site-scraping-scripts-v2 copy/README.md`) records the live sizes
and row counts: `jobs_all.sqlite` ~2.5 GB / 224,165 rows; `companies_house.sqlite` ~1.1 GB / 5.7 M rows;
`eFinancialCareers` ~941 MB; `jobs_dedup.sqlite` ~32 MB / 224,165 group rows; `lifecycle.sqlite` ~28 MB /
228,116 status rows; `jobs_browse.sqlite` ~79 MB / 204,362 rows; `descriptions_filled.sqlite` ~78 KB /
21 rows; `shortlist.sqlite` ~12 KB / 0 rows. If a task needs numbers, ask for the live file or a query
result — do not infer from the placeholders.

---

## 18. Known contradictions, bugs and traps (18 Dec 2026)

Each has evidence; fix only what you were asked to fix.

1. **Two `feature.json` port schemes.** Manifests say 8610/8620/8630/8640; Mission Control's `APPS` says
   7610/7620/7630/7640. The apps default to the 76xx values and honour `FEATURE_PORT`, so the manifest
   numbers are misleading.
2. **Mission Control does not implement the plug-in contract** from its own brief: no `feature.json`
   discovery, no `/api/health` or `/api/summary` consumption, no feature cards. It is still a shell with a
   hard-coded `APPS` dict, a home page and the AI-account dropdown.
3. **Apply Desk port mismatch:** `desk.py` defaults to **8513** (`DESK_PORT` overrides); the launcher,
   Mission Control and `finders/all_sites` all assume **7513**. Always export `DESK_PORT=7513`.
   Its nav also still links to 8507/8514 and describes itself as 8513.
4. **Civil Service deletes rows** (`civilservice.py:237`, `DELETE FROM jobs`) after a complete full run,
   which contradicts "never delete". Run it with `--pages 9999` or `--limit`, never a bare full run.
5. **`build_jobs_all.py` and `lifecycle.py` have frozen source lists** (21 and 25 entries). Newer sources
   (NHS Jobs, NHS Scotland, Public bodies, Prosple, GradFind, Give a Grad a Go, Policy orgs, JobTeaser,
   Find a Job, International bodies) are absent, so `jobs_all`, dedupe, browse and the lifecycle report all
   under-count the system.
6. **Root launchers point at `site-scraping-scripts/`** (generation 1) and `run_finder.*` opens port
   **7504** while the Bright Network finder listens on 7505. Use `Site Dashboard/` instead.
7. **`finders/server.py` hard-codes `CDP_PORT = 9223`** for every site, so JobTeaser (9250) and Find a Job
   (9230) cannot be driven through the shared finder; and it reads whatever tab is open (Dutch/French jobs
   got into JobTeaser).
8. **Two rating stores**: the All Jobs page and Bright Network use `user_data/user.sqlite`; other finders
   use `user_<site>.sqlite` (all placeholders here). Ratings made per-site do not train the combined
   match score.
9. **`requirements/extract_requirements.py` imports `../finder`** — dead path since the finders merge.
10. **`dedupe.py`/`merge_sectors.py` need openpyxl** and specific workbook filenames; on a machine without
    them the sector part is silently skipped ("company merge list not used").
11. **`jobs_unique_sectors.csv` is not present** (only `jobs_unique_sectors - Copy.csv`), so
    `build_browse_db.py` fails until it is regenerated or renamed.
12. **Personal data is committed**: `apply/me/*`, `apply/cv_out/*` (76 files), `relevance/profile.json`.
    The repo `.gitignore` also lists `/site-scraping-scripts-v2/apply-v2/` and `apply-exp1/`, which does
    **not** exclude them inside `site-scraping-scripts-v2 copy/`.
13. **`apply/gym` selftest failure** (Fraction `'1,025'`) — a real bug in `generators.py` numeric parsing,
    independent of this machine.
14. **`dossiers` selftest is unrunnable** without `job_reader/make_fake_data.py`; the "AI Job Reader" app
    the dossiers brief describes has no folder.
15. **`Gym` and `radar` READMEs promise behaviour** (interview dates from the desk, accuracy per field)
    that depends on tables the desk does not write. Read the code before quoting the README.
16. **W4MP has its own INSERT**, so `first_seen`/`last_seen` are NULL and lifecycle can only use closing
    dates for it.
17. **`PRODUCT.md` says Flask**; nothing here uses Flask. **`DETAILED_SUMMARY.md` stops on 10 Nov**;
    **`CONNECTOR_SPECS.md` has no sections after 17/G5**, so `verify_site.py` fails check F for the newer
    sites by construction.
18. **A stray 22.8 MB Office file named `43462000`** sits in the copy folder; ignore it.
19. **Sandbox/CI note:** the Streamlit pages need `streamlit` + `pandas`; scrapers need `requests`; the
    Chrome routes need a real Chrome with a debugging port. Do not claim you tested them if you did not.
20. **`apply/` has three sibling copies** (`apply-v2`, `apply-exp1`, `apply_test_v2`) plus `apply_lab*`.
    Edit only `apply/` unless told otherwise; `apply_test_v2` is intentionally the test twin.

---

## 19. Open work, in the order I would do it

1. **One real application, start to finish** (Greenhouse first — it is the proven filler). Note every
   break. This is the project's bottleneck: 3,164 queued Strong jobs, 0 applications recorded.
2. **Fix the cheap structural traps** that mislead every session: Mission Control's `feature.json`
   discovery + port reconciliation; `DESK_PORT` default 7513; the two frozen source lists; the root
   launchers; `extract_requirements.py`'s import; regenerate/rename `jobs_unique_sectors.csv`.
3. **Finish the scraping gaps the owner cares about:** GradFind full run, eFinancialCareers re-run,
   Jobs.ac.uk when it is back, CharityJob full run, Civil Service without the delete-and-crash, W4MP advert
   text, JobTeaser registered with a fixed UK search, Find a Job full run, International bodies, EuroBrussels.
4. **Answer the accuracy question:** 100 rows in `relevance/check_sample.csv` need `alex_verdict`, then the
   band hit-rates; only then is it honest to say the scorer works. Do the same for the learning scorer at
   ~150 ratings (90 on 12 Dec).
5. **Unify the rating stores** so per-site Love/Like trains the combined match score.
6. **`CONNECTOR_SPECS.md` sections** for NHS Jobs, NHS Scotland, Jobs Go Public (bulk), Public bodies,
   Find a Job, Prosple, GradFind, Give a Grad a Go, Policy organisations, JobTeaser, plus `verify_site.py`
   entries for the 10 Dec finders — that is what turns "built" into "done".
7. **Wordings/Workable** when it is worth 5+ hours of slow requests; then `dropdowns.py` against the new
   wordings.
8. **Bright Network descriptions** (all 4,003+ jobs) whenever the owner wants them — resumable,
   `--details-only`.
9. **Housekeeping:** decide what to do with the 12 × 25 MB trimming-workbook backups, the `43462000` file,
   the duplicate apply folders, and the committed CV output — with the owner's say-so, never unilaterally.
10. **Keep this file, `DETAILED_CLAUDE.md` §6/§19, and `sources.py` status strings current** at the end of
    every session that changes behaviour.

---

## 20. Glossary (the words this project uses)

- **Source / site** — one job website; "site" is the label used in merged tables, "source" the lower-case
  key used in the per-source DBs.
- **Connector / scraper** — the Python script that reads one site into its own SQLite.
- **Finder** — the local web dashboard for one site (`finders/server.py <key>`).
- **Complete feed** — a site whose run lists every open job, so absence means closed (Employer ATS,
  SmartRecruiters, Prospects, Civil Service, TARGETjobs, CharityJob). Everything else is a **search source**.
- **`last_full_run.json`** — `{date, site_total}` written only after a complete run; the finder hides jobs
  not seen since.
- **`job_order`** — the ids the site listed at the last complete run, in site order.
- **Tier / band** — relevance band (Strong/Possible/Weak/No) or dedupe tier (link / cross / repeat).
- **Fill** — filling in an employer application form in the owner's browser; never submitting.
- **Fixture / fake project** — synthetic data used by the selftests (`make_fake_data.py`, `--selftest`).
- **Arena / bake-off** — model-vs-model generation used to build connectors and feature apps; the outputs
  are reference material, not live code.

---

## 21. Document index and maintenance

| Question | File |
| --- | --- |
| What is this and how do I work here? | **this file** |
| How does everything work, in detail? | `DETAILED_CLAUDE.md` |
| What does each site's request look like? | `CONNECTOR_SPECS.md` |
| How did we get here (to 10 Nov)? | `DETAILED_SUMMARY.md` |
| What does "done" mean? | `PROJECT_VISION.md`, `BUILD_PLAN.md` |
| What is agreed but not built? | `jobs-to-do.md`, `BRAINSTORM_LOG.md` |
| Where did the government/policy work stop? | `HANDOVER_gov_sources.md`, `HANDOVER_policy_sources.md` |
| What did last month's session know? | `CLAUDE 2.md` (12 Dec) |
| Is site X finished? | `verify/CHECKLIST.md` (regenerate with `verify_site.py`) |
| How do I apply to this job? | `apply/FILLERS.md`, `apply/PORTALS_REPORT.md` |

**Keeping this file honest:** update §6 (sources/state), §16 (test status), §18 (traps) and §19 (open
work) whenever behaviour changes, and change the date at the top. History belongs in
`DETAILED_CLAUDE.md`, not here. If a sentence here cannot be traced to code or a measurement, delete it or
mark it `[Recorded]`.
