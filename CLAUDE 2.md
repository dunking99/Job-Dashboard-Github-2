# UK graduate job finder (owner: Alex)

Updated **12 Dec 2026**. Orientation file for an AI assistant: what the project is, how the code is organised, what works today, and the rules Alex expects you to follow. Counts are a snapshot of the evening of 9 Dec. `CONNECTOR_SPECS.md` holds per-source request detail (grep it, don't read it whole). **If this file and the code disagree, the code wins: check before relying on anything here.**

## 1. What this is

A personal system that **collects a very large list of UK jobs from many sites**, then **filters** it to the graduate/junior roles Alex wants (finance, consulting, politics/public policy, graduate schemes), and helps **tailor and apply**. The rule: **collect broadly, filter later**. Sector is a score/tag, not a collection gate. The only cheap objective limits at collection are UK and junior/graduate where a site allows it.

Four chapters: finding, filtering, tailoring, applying. Finding is far along; filtering works (ratings and match score); applying has a Greenhouse filler and untried fillers for other platforms; **no application is recorded yet** (section 10).

## 2. How to work with Alex

- **Not a professional developer.** Short, plain answers. "Explain like I'm 10" when Alex is lost. No jargon, over-building or sycophancy. Tables are welcome.
- **Give a recommendation, not a menu.** Answer the question asked. If asked what you would do, say it; don't start doing it.
- **One step at a time.** Atomic steps; don't bury several jobs in one. Don't explain results of something Alex hasn't done yet.
- **Don't guess.** Use `_unknown_` for anything not obtained. Mark **Observed** (Alex saw it, dated) vs **Tested** (we made the request) vs inference.
- **Show evidence, don't defend.** When something looks wrong, check the DB/log and show numbers. Retract plainly when wrong.
- **Don't generalise from a sample.** Say what you read and what you didn't, and what was a rule vs read by eye. Label estimates.
- **Never inflate time estimates.** Compute from real numbers and show the arithmetic.
- **Say the cost up front:** big files, long runs, API quota. Disk is tight (6.3 GB free; project is 11 GB).
- **Check things yourself** before asking Alex to.
- Alex runs long scrapes. Don't start full runs without a go-ahead; make scripts safe and resumable.
- **Don't change things that weren't asked for.** Don't rewrite Arena model-generated scripts beyond the minimum to run them.
- **Look for a bulk route first** (DevTools/network, `__NEXT_DATA__`, `__PRELOADED_STATE__`, JSON-LD, public APIs) before a page-by-page scraper.
- **Never delete rows.** Dedupe marks groups. Before deleting from Alex's workbook: say how the match works and what else it catches, back up, log to `Removed`, give counts.
- Only commit when asked.

### Collection, secrets, applying

- **Bot protection is an obstacle, not a stop sign.** Use a real visible Chrome plus either Alex passing the check by hand or an auto-click (`brightnetwork.py --auto-click`). Don't call this faked or impossible.
- Terms/robots are recorded, not gating. Keep an honest UA (`PersonalJobFinder/1.0` where used) and sane delays. Test a source 1-3 times, then report.
- Secrets live in `.env` files or the macOS Keychain. Never print, paste or commit them. `linkedin/` holds Alex's NordVPN experiments: don't open any account settings file.
- Check quota before bulk use: Reed 1000/day, Jooble 500 lifetime, SerpApi free tier.
- Don't store other people's personal data (e.g. application emails). **Scraper connectors never log in** (UniHub reads through Alex's own logged-in tab).
- **Applying:** never press Submit / Apply / Send; Alex does. Fillers **may** sign in with passwords from the Keychain (allowed 24 Nov), and create accounts only with `--create-account`.
- Tailoring never claims a skill or qualification that isn't in Alex's profile. Flag it as a gap instead.

## 3. Where things are

Main folder: `/Users/alextaylor/Job-Dashboard-Claude-Main` (**live data and current code**, Mac). Syncthing-shared with the Windows PC. Python: `venv-mac/bin/python` (3.15). `venv/` is the PC's.

Git: branch `claude/brave-hypatia-hszee0` (main is `master`), remote on GitHub. Last commit 25 Nov (`1166af5`). **Everything since is uncommitted**, including all of `finders/`.

`/Users/alextaylor/Job-Dashboard-Github` is a separate copy with empty databases. `AI_Context_20_Files/`, `AI_Context_v2/`, `Dashboard_Copy/` and `Simplify_Copy/` are copies made on 9 Dec to hand to other AIs: **don't read or edit them as the project**.

All paths below are under `site-scraping-scripts/` unless noted.

| Path | What it is |
| --- | --- |
| `sources.py` | Registry of built sources (28 entries): `SOURCES`, `db_path()`, `csv_path()`. Its status texts lag behind. |
| `common.py` | Shared scraper core: `init_db` (12-column `jobs` table), `save_job` (upsert on `(source, job_id)` + `first_seen`/`last_seen`), `is_known`, `flush_seen`, `export_csv` (`utf-8-sig`, 8 columns), `money`, `UNK`. |
| `gov_common.py` | Adds `job_order`, `runs`, `last_full_run.json`, polite HTTP. Used by government/graduate connectors. |
| `<source>/` | One folder per source: script, own `.sqlite`, CSV, `last_run.log`, optional `.env` / `open_chrome.*`, old copies. |
| `finders/` | **All site dashboards** (merged 9 Dec). `server.py <site>` + `static/` serve 13 sites, with settings in `sites/<site>.py` and wording in `sites/<site>.html`. `bright/`, `unihub/`, `efinancialcareers/` have their own code. `jobs/` = combined Jobs page, `all_sites/` = one tab per site. |
| `Site Dashboard/` | Double-click launchers (`.command` Mac, `.bat` Windows). |
| `mission_control/`, `gym/`, `radar/`, `dossiers/` | Feature apps (section 9). |
| `relevance/` | `learn.py` (learning scorer), `score.py` (older fixed rules), `view.py`. |
| `apply/` | Apply Desk (`desk.py`), `apply.py`, `fillers/`, `keychain.py`, `FILLERS.md`, `HANDOVER_fillers.md`. |
| `ai/ai_client.py` | Shared AI helper through local OmniRoute (`127.0.0.1:20128`), daily limit, cache. Reached the real service on 30 Nov. |
| `verify/verify_site.py` | Per-site completion checklist (`all` or site names) -> `CHECKLIST.md`. Use it to say whether a site is done. |
| `../user_data/` | Alex's own ratings. Never rebuild or delete. |
| `../Start All.app`, `../Stop All.app` | Start/stop Mission Control and its apps. |
| `../Old Versions/` | Old files, including the pre-merge finders and earlier versions of this file. |

Other docs (root): `PROJECT_VISION.md` and `BUILD_PLAN.md` (11 Nov plans), `PRODUCT.md` (out of date), `DETAILED_SUMMARY.md` (history to 10 Nov), `plans/handoffs/`. Handovers: `HANDOVER_gov_sources.md`, `HANDOVER_policy_sources.md`.

## 4. Dashboards and ports

| App | Port | Run from |
| --- | --- | --- |
| All Sites (tabs; starts the finders itself) | 8507 | `finders/all_sites/` |
| Combined Jobs page | 8524 | `finders/jobs/` |
| Bright Network / UniHub / eFinancialCareers | 8505 / 8506 / 8511 | `finders/bright/`, `finders/unihub/`, `finders/efinancialcareers/` |
| Prospects / TARGETjobs / Milkround | 8508 / 8509 / 8510 | `finders/server.py <site>` |
| NHS Jobs / NHS Scotland / Jobs Go Public / Public bodies | 8520 / 8521 / 8522 / 8523 | `finders/server.py <site>` |
| GradFind / Give a Grad a Go / Prosple | 8525 / 8526 / 8527 | `finders/server.py <site>` |
| W4MP / Civil Service Jobs / Policy organisations | 8528 / 8529 / 8530 | `finders/server.py <site>` |
| Apply Desk | 8513 | `apply/desk.py` |
| Mission Control | 8600 | `mission_control/` |
| Interview Gym / Graduate Radar / Employer Dossiers | 8610 / 8620 / 8630 | their folders |
| Old pages: browse / graduate / relevance viewer | 8502 / 8503 / 8512 | `browse.py`, `graduate.py`, `relevance/view.py` |

Chrome debugging ports: **9222** Bright Network, **9223** site-finder Chrome (Milkround, Jooble website), **9224** Apply Desk, **9230** Find a Job, **9235** policy/international `chrome_only`, **9240** tests, **9250** JobTeaser.

The pages are Python standard library only, bound to `127.0.0.1`. Restart a server after code changes (All Sites reloaded itself on 10 Dec; don't assume every app does). To **add a site** today: a settings file and wording in `finders/sites/`, then one line each in `finders/all_sites/server.py`, `finders/jobs/server.py` (`SITES`, `LABEL`, `UK_SITES` if UK-only) and `sources.py`, plus two launchers and, optionally, rules in `finders/jobs/categories.py`.

## 5. Data

- Each source has its own sqlite with the same `jobs` table: `job_id, source, title, company, location, salary, description, posted_date, closing_date, job_url, apply_url, raw_record`; key `(source, job_id)`; unknown = `_unknown_`; dates `YYYY-MM-DD`. Some add `job_tags`, `job_order`, `job_seen`, `job_details`, `runs`. `api_calls` counts quota.
- The finders and the combined Jobs page read those source DBs directly, read-only. A finder's Update button runs the scraper; a completed full run writes `last_full_run.json`, and jobs missing from it are hidden as closed.
- Older merge pipeline (9-10 Nov, not used by the finders): `build_jobs_all.py` -> `dedupe.py` (204,362 unique) -> `merge_sectors.py` (`jobs_unique_sectors.csv`) -> `build_browse_db.py` -> `jobs_browse.sqlite` (UK flag from `uk_filter.py`). It predates the newer sources. `Company_Names_By_Source_Divided_v3.xlsx` (root) is the sector list so far.
- Lifecycle: `lifecycle.py update` -> `lifecycle.sqlite` + `lifecycle_report.md`. Closes by absence only for complete-feed sources, otherwise by closing date. `first_seen` NULL = stored before tracking; never guess it.
- Separate from rebuildable data: `user_data/*.sqlite` (ratings), `apply/desk.sqlite` (status, drafts), `apply/apply.sqlite` (questions, answers), `ai/ai.sqlite`.

## 6. Sources

Rows = in that source's database on 9 Dec (includes closed jobs). "Full" = date of the last full run known.

| Source | Rows | How | State |
| --- | --- | --- | --- |
| Indeed | 75,995 | JobSpy app API, `--sweep 120` | 7 Nov. Not registered, no daily mode, no spec |
| eFinancialCareers | 70,160 | Public JSON search | 6 Nov. Worldwide (about 11.8k UK); not verified |
| Employer ATS | 21,179 | Greenhouse/Lever/Ashby/Workday feeds | 1 Nov |
| NHS Jobs | 11,884 | XML API | Full 25 Nov = site; few full descriptions (`--details`) |
| Jobs Go Public | 10,428 | `jobsgopublic_full.py` (copy of the Arena script) | Full 25 Nov, 10,423 = site |
| SmartRecruiters | 10,335 | Public API | 3 Nov; full re-run pending |
| CV-Library | 10,201 | Real Chrome | 6 Nov; stopped by rate limit; 3 more sort orders and descriptions left |
| Adzuna | 7,312 | API | 4 Nov |
| Workable | 6,280 | `--all-uk` | 6 Nov; stopped at a 429 (10,266 on site) |
| Milkround | 5,856 | `milkround_full.py`, own Chrome 9223, **UK address needed** | 4 Dec update |
| TARGETjobs | 5,650 | JSON search | Full 23 Nov, 3,767 = site; updated 4 Dec |
| Bright Network | 4,854 | Real Chrome 9222; **`brightnetwork_dom.py`**. Never change `brightnetwork.py` | 4 Dec update |
| Prosple | 3,835 | GraphQL | Full 9 Dec, 3,579 live; 34 min |
| Reed | 3,610 | API | 4 Nov; description backlog |
| CharityJob | 1,689 | HTML | Full run not done since 3 Nov |
| Gradcracker | 1,441 | HTML | 31 Oct; not registered |
| Civil Service Jobs | 2,275 | Real Chrome | Finder added 10 Dec; Update reads every list page (`--pages 9999`). **Crashes part way** (10 Dec: pages 21 and 27 of 47) |
| UniHub | 1,078 | Script pasted in Alex's logged-in tab | 9 Dec update |
| JobTeaser | 1,002 | Chrome 9250 | **Not registered, not on the dashboard** (section 10) |
| Find a Job (Work Hub) | 894 | Chrome 9230 | Capped test of 102,958; no finder |
| NHS Scotland | 834 | JobTrain | Full 25 Nov = site |
| Prospects | 829 | `prospects_full.py` | Full 9 Dec, site count 612 |
| Jobs.ac.uk | 608 | HTML | Site was down on 25 Nov |
| Jooble API | 445 | API (500 lifetime calls) | 6 Nov |
| GradFind | 327 | HTML + number sweep | **Full run not done** |
| W4MP | 385 | Headless Playwright | Updated 10 Dec (79 new). Uses installed Chrome. No full advert text. Own INSERT: no `first_seen`/`last_seen` |
| StudentJob | 241 | HTML | 1 Nov |
| Public bodies | 203 | Per-employer feeds (`employers.json`) | Full 25 Nov |
| Policy organisations | 153 | `policy_orgs/` | Full 25 Nov. Finder added 10 Dec; no match score; 14 Chrome-only sites left out of updates |
| myjobscotland | 118 | HTML | 3 Nov |
| LinkedIn | 106 | Guest feed | About 30 jobs per IP; targeted searches only. Not registered |
| Totaljobs | 102 | Visible Chrome | Not verified |
| Give a Grad a Go | 30 | Search API | Full 8 Dec = site |
| Jooble website / International bodies | 15 / 3 | Chrome 9223 / `intl_orgs/` | Tests only; not registered |

Careerjet, Findwork and SerpApi are old API scripts: not registered, never rebuilt, low priority. `eurobrussels/` and `public_extra/` hold only Arena briefs and fixtures.

## 7. Scraper conventions

- `[n/N]` progress, **one line per job** (new/refreshed, title, company) so a `--limit 5` run can be compared with the site, final `Summary:`, exit `0` ok / `1` error / `2` blocked or quota.
- Own `.sqlite` + CSV; skip stored jobs; `--limit`, `--pages`, `--delay` (can only be raised), `--all` skips questions.
- Run as `python -u <script>` from the source folder.
- Never drop a whole employer or feed over one bad field.
- Update `CONNECTOR_SPECS.md` whenever a connector is built or tested.
- A connector is complete only if it gets everything (matches the site's count), stores it cleanly, is controllable from its dashboard, and is documented and verified.

## 8. Filtering and scoring

- **Learning scorer** (`relevance/learn.py`, on the combined Jobs page): every job starts at 50 and moves only from Alex's **Love / Like / Okay / No** ratings with tapped reasons. **No AI, no built-in biases or hard rules, a low score never hides a job.** 90 ratings stored. Recheck its accuracy after about 150. Keep `score.py` beside it until Alex says swap.
- **Ratings stores:** the combined page and Bright Network use `user_data/user.sqlite`; other finders use `user_<site>.sqlite` (all empty so far), which don't train the scorer.
- **Fixed scorer** (`relevance/score.py`, preferences in `profile.json`): reads source DBs, writes `scores.sqlite`; feeds the Apply Desk bands.
- **Job type categories** on the combined page (agreed 30 Nov, `finders/jobs/categories.py`): Graduate Jobs, Internships, Placements, Insight & Spring Weeks, Apprenticeships, Entry Level / Junior, Analyst, Other (incl. Law). "Hide outside UK" is on by default. Sector filter not built.
- **Level labels** (`level_rules.py`/`.json`) and the term lists live in the old browse page.
- Alex's wishes from 11 Nov (`PROJECT_VISION.md`): Greater London plus remote (marked), refresh about twice a week with per-site control, only automatic "no" is unpaid, salary shown but not scored. Most of this isn't built.
- Alex rejects a dark interface and plain default dashboard styling.

## 9. Applying and the feature apps

- **Apply Desk** (8513): queue of open Strong/Possible jobs (5,904), CV and cover letter drafts, form filling in its own Chrome (9224, `apply/open_chrome_apply.command`).
- Combined Jobs page has **Open apply page** (opens the Desk) and **Start applying** (starts the fill). Added 9 Dec, **not seen on screen or tested**. Single-site finders don't have them.
- **Fillers:** Greenhouse is the proven one. 22 other platform modules exist; on 25 Nov some filled first pages in test mode, and **no page after sign-in has been tested** (`apply/HANDOVER_fillers.md`).
- **State of the data:** 9,500 questions collected, **0 answers saved, 0 applications recorded**. Alex writes the answers.
- **Mission Control** (8600) links Jobs, Interview Gym, Graduate Radar and Employer Dossiers. These were redesigned 4 Dec and not re-tested since in any session this file draws on. An "AI Job Reader" was planned and has no folder.

## 10. Open work

**Recommended next:** do one real Greenhouse application from start to finish and note what breaks.

| Item | Detail |
| --- | --- |
| New `apply/` (12 Dec) | Replaced with the Arena branch plus 11 Dec fixes (from the Downloads copy); previous folder kept as `apply-v2/`. Pages load; form filling and Auto-Fill not tried in a real browser. Section 9 and the Apply Desk notes predate this |
| Test the two apply buttons | In a real browser; Desk and apply Chrome open first |
| Alex's goals | Open questions asked 9 Dec (situation, target jobs, ideal day, where it stops today) are unanswered |
| JobTeaser | Add to dashboard; make the shared Chrome port per-site (9223 is fixed in `finders/server.py`); give it a fixed UK search link (it reads whatever tab is open, so Dutch and French jobs got in); name one real script among the versions |
| Auto-appearing sites | Idea: tabs and Jobs pages read `finders/sites/`. Not approved |
| Specs | `CONNECTOR_SPECS.md` has no sections after 17 (NHS, NHS Scotland, Jobs Go Public bulk, Public bodies, Prosple, GradFind, Give a Grad a Go, JobTeaser and others). A fuller draft is in `/Users/alextaylor/Job-Dashboard-Github/Deepseek Work/`, not checked or copied |
| GradFind, eFinancialCareers | Full runs (Alex) |
| Apify token | Still hard-coded in `totaljobs/totaljobs_apify.py`: move to `.env`, regenerate |
| Old launcher | `../run_finder.command` opens 8504; the server is on 8505. `Site Dashboard/` launchers are right |
| Stop All | Its port list omits 8525-8530 (they still stop if All Sites started them) |
| New finders (10 Dec) | Civil Service update times out on the Next click; scraper needs a retry (not approved). Policy full update not finished from the page. W4MP needs scraper work to save advert text. Some Policy adverts start with page text ("Skip to content"). No `verify_site.py` entries |
| Commit | Large uncommitted tree; only when Alex asks |
| Excel trimming (10 Nov) | `jobs_unique_sectors_graduate_divided.xlsx`, parked with `Total` at 67,328 of a 25,000 target. About 12 backup copies beside it use space; delete only if Alex says |

## 11. Gotchas

- Windows PC: `DEVNULL` stdin still reports `isatty()` True, so pass the no-questions flag; the console is cp1252.
- Writing regex through shell heredocs can turn `\b` into a backspace: write code with the file tools.
- `civilservice.py` **deletes closed rows** after a complete full run. Keep its finder on `--pages` (never a bare full run).
- Excel locks open files, and opening a CSV can corrupt long IDs.
- Ignore `venv*/`, `chrome_profile*/`, `__pycache__/`, `.DS_Store`, repomix output, old Arena folders (`arena-job-scrapers/`, `Chapters/`, `arena-briefs/`: reference only), `dashboard*.py` copies.

## 12. Keeping this file useful

At the end of a session that changes things, update sections 6 and 10 and the date at the top. Keep it short: history goes in `DETAILED_SUMMARY.md`.
