# UK graduate job finder (owner: Alex)

Rewritten **9 Dec 2026** from a full read of the repo. This is the orientation file for an AI assistant: what the project is, how the code is organised, what actually works today, and the rules Alex expects you to follow. `DETAILED_SUMMARY.md` holds the long history; `CONNECTOR_SPECS.md` holds per-source request detail. **If this file and the code disagree, the code wins — check before relying on anything here.**

## 1. What this is

A personal system that **collects a very large list of UK jobs from many sites**, then **filters** it to the graduate/junior roles Alex wants (finance, politics/public policy, graduate schemes), and helps him **tailor and apply**. His rule: **collect broadly, filter later**. Sector is a score/tag, not a collection gate. The only cheap objective limits at collection are UK and junior/graduate where a site allows it.

- Alex is **not a professional developer**. Short, plain answers. "Explain like I'm 10" when he is lost. He dislikes jargon, over-building and sycophancy.
- He runs long scrapes himself. Do not start full runs without his go-ahead; make scripts safe and resumable.
- One step at a time. Give atomic steps; do not bury several jobs in one step.
- Say the cost up front: big file sizes, long run times, API quota.
- Give a recommendation, not a menu. Answer the question asked.

## 2. How to work with Alex (the rules that matter)

- **Don't guess.** Use `_unknown_` for anything not obtained. Mark **Observed** (Alex saw it, dated) vs **Tested** (we made the request) vs inference.
- **Show evidence, don't defend.** When he says something looks wrong, check the DB/log and show numbers. Separate verified from estimated. Retract plainly when wrong.
- **Don't generalise from a sample.** Say what you read and what was a rule. Number that were estimated are labelled estimates.
- **Look for a bulk route first.** Check DevTools/network, embedded JSON (`__NEXT_DATA__`, `__PRELOADED_STATE__`, JSON-LD), and public APIs before building a slow page-by-page scraper.
- **Bot protection is an obstacle, not a stop sign.** Use a real visible Chrome (Alex's, or one opened by `open_chrome.command` / `.bat`) plus either Alex passing the check by hand, or an auto-click that ticks it. Don't call a real-browser approach "faked" or impossible.
- **Terms/politeness/robots are recorded, not gating.** Keep an honest UA (`PersonalJobFinder/1.0` where used) and sane delays.
- **Secrets** live only in per-connector `.env`. Never print, paste or commit them. Don't open `linkedin/nordvpn_settings.json`.
- **Check quota before bulk use.** Reed 1000/day, Jooble 500 lifetime, SerpApi free tier. Don't waste calls re-reading stored jobs.
- **Don't store personal data** (e.g. application emails) and **never log in on Alex's behalf** in a connector.
- **Never submit applications and never touch passwords.** Apply Desk stops before Submit; Alex presses it.
- **Never delete rows.** Dedupe marks groups; Alex decides. Before deleting from his workbook, say how the match works, what else it catches, back up, log to `Removed`, give counts.
- **Every connector prints one line per job as it runs** (number, new/refreshed, title, company), in the terminal and the dashboard log, so a `--limit 5` run can be compared with the website.
- **Don't change things he didn't ask for.** Do not rewrite Arena model-generated scripts; change only the minimum to run them here.
- **Update `CONNECTOR_SPECS.md`** whenever a connector is built or tested. Only commit when Alex asks.

## 3. Repo shape

Root: `/Users/alextaylor/Job-Dashboard-Github` (Git branch `main`; currently a **single squashed commit**, so there is no per-file history to rely on).

Two generations of code coexist:

1. **Legacy Streamlit** — `dashboard.py`, `browse.py`, `graduate.py` (the old browse/filter trio).
2. **Current stdlib app stack** — every `finder*`, plus `mission_control`, `gym`, `radar`, `dossiers`, `apply`, `relevance`. These use only the Python standard library (plus Playwright inside `apply/` and some scrapers) and bind to `127.0.0.1`.

Key directories (all under `site-scraping-scripts/` unless noted):

| Path | What it is |
| --- | --- |
| `sources.py` | **Registry of built sources** (`SOURCES`, `db_path()`, `csv_path()`). The truth for what is wired. |
| `common.py` | Shared scraper core: `init_db` (12-col `jobs` table), `save_job` (upsert on `(source, job_id)` + `first_seen`/`last_seen`), `is_known`, `flush_seen`, `export_csv` (`utf-8-sig`, 8 cols), `money`, `UNK`. |
| `gov_common.py` | Wraps `common`; adds `job_order` (live list), `runs`, `last_full_run.json`, polite HTTP helpers. Used by the government/grad connectors. |
| `<source>/` | One folder per source: its script, own `.sqlite`, `<name>_jobs.csv`, `last_run.log`, optional `.env` / `open_chrome.*` / chrome profile, and legacy copies. |
| `finder/`, `finder_<site>/` | Per-site web finders (same page template, different `SITE`/port). |
| `finder_all/` | One tab per site (`SITES`), port **8507**. |
| `finder_combined/` | "All Jobs" merged finder + learning scorer, port **8524**. |
| `mission_control/` | Launcher/shell, port **8600**; `APPS` maps app → folder/port. |
| `relevance/` | `score.py` (static 0–100 rules → `scores.sqlite`), `learn.py` (ratings → `user_data/user.sqlite`), `view.py` (8512). |
| `apply/` | Apply Desk (8513), Greenhouse filler (`apply.py`), `fillers/`, `cv_render.py`, `desk.sqlite`, `apply.sqlite`. |
| `gym/`, `radar/`, `dossiers/` | Feature apps (interview/test prep, graduate-scheme radar, employer dossiers). |
| `verify/` | `verify_site.py` → `CHECKLIST.md` (A data, B coverage, C finder, D update, E combined, F spec, G finished, H manual). |
| `contracts.py`, `shields/` | Resilience layer (worker health, pacing/backoff). Currently only imported by `brightnetwork/brightnetwork-v2.py`. |
| `ai/ai_client.py` | Shared AI helper (OpenAI-style, here OmniRoute). Used by gym/dossiers and the `job_reader` feature name. |
| `Site Dashboard/` | Double-click launchers per site (`.command` Mac, `.bat` Windows). |
| `../Start All.app`, `../Stop All.app` | AppleScript applets (`Contents/Resources/Scripts/main.scpt`) start/stop Mission Control and the apps. |
| Root docs | `PROJECT_VISION.md` (what "done" means), `BUILD_PLAN.md` (staged plan), `PRODUCT.md`, `DETAILED_SUMMARY.md`, `CONNECTOR_SPECS.md`, `plans/handoffs/`. |

## 4. The data spine (collection → merge → browse)

```
per-source <source>.sqlite
        │  collection (requests / Chrome / APIs)
        ▼
build_jobs_all.py  ─────►  jobs_all.sqlite          (stacked read-only copy, table jobs_all = site + 12 cols)
        │
dedupe.py          ─────►  jobs_dedup.sqlite + jobs_unique.csv   (never deletes; marks groups)
        │
merge_sectors.py   ─────►  jobs_unique_sectors.csv  (unique jobs + sector/sub_sector/how/confidence)
        │
build_browse_db.py ─────►  jobs_browse.sqlite        (adds `uk` column via uk_filter.py)
        │
browse.py (8502) · graduate.py (8503) · shortlist.py · lifecycle.py
```

- The **current finders bypass this spine**: each per-site finder reads its own source DB directly (read-only), and `finder_combined` reuses the site finder modules. `jobs_unique_sectors.csv` is **not present in the checkout** (generated on Alex's machine), so the sector part of `relevance/score.py` is silently off until it is rebuilt.
- Each `jobs` row is 12 columns: `job_id, source, title, company, location, salary, description, posted_date, closing_date, job_url, apply_url, raw_record`; PK `(source, job_id)`; unknown text = `_unknown_`; dates ISO `YYYY-MM-DD`. Some sources add `job_tags`, `job_order`, `job_seen`, `job_details`, `runs`.
- **All `.sqlite` in the repo are 0-byte git placeholders.** Live data stays on Alex's machine (see `site-scraping-scripts/README.md`). Never assume a DB here contains rows.
- `jobs_all.sqlite` is large (descriptions + `raw_record` dominate). Older builds exclude Jobs.ac.uk, myjobscotland, Jobs Go Public and Gradcracker, and predate the Nov-25 government sources.
- **User data is separate** from rebuildable data: `user_data/user.sqlite` (learn ratings), `relevance/scores.sqlite`, `apply/desk.sqlite` (status/notes/drafts), `apply/apply.sqlite` (answers), `ai/ai.sqlite` (AI cache), `lifecycle.sqlite`.

## 5. The jobs stack and ports

Per-site finders are copies of one template (`finder/server.py`), each with a `SITE` block (source DB, labels, update command, detail renderer).

| App | Port | Folder | Notes |
| --- | --- | --- | --- |
| Browse (legacy) | 8502 | `browse.py` | Sector/term/UK filter over `jobs_browse.sqlite`; headless-tested only |
| Graduate (legacy) | 8503 | `graduate.py` | Title-based graduate list |
| Bright Network finder | 8505 | `finder/` | Launcher opens **8504** (bug — see §8) |
| UniHub finder | 8506 | `finder_unihub/` | |
| All Sites (`finder_all`) | 8507 | `finder_all/` | One tab per site below |
| Prospects finder | 8508 | `finder_prospects/` | |
| TARGETjobs finder | 8509 | `finder_targetjobs/` | |
| Milkround finder | 8510 | `finder_milkround/` | Needs a UK address |
| eFinancialCareers finder | 8511 | `finder_efinancialcareers/` | |
| Relevance viewer | 8512 | `relevance/view.py` | |
| Apply Desk | 8513 | `apply/desk.py` | Never clicks Submit |
| NHS Jobs finder | 8520 | `finder_nhsjobs/` | |
| NHS Scotland finder | 8521 | `finder_nhsscotland/` | |
| Jobs Go Public finder | 8522 | `finder_jobsgopublic/` | |
| Public bodies finder | 8523 | `finder_public_bodies/` | |
| Combined "All Jobs" | 8524 | `finder_combined/` | + learning scorer (`learn.py`) |
| GradFind finder | 8525 | `finder_gradfind/` | |
| Give a Grad a Go finder | 8526 | `finder_giveagradago/` | |
| Prosple finder | 8527 | `finder_prosple/` | |
| Mission Control | 8600 | `mission_control/` | `APPS`: jobs→8507, interview→gym 8610, graduate-radar→radar 8620, companies→dossiers 8630 |
| Interview/Test Gym | 8610 | `gym/` | |
| Graduate Scheme Radar | 8620 | `radar/` | |
| Employer Dossiers | 8630 | `dossiers/` | |

Chrome CDP ports: **9222** Bright Network, **9223** site-finder Chrome (Milkround, Jooble website), **9224** Apply Desk, **9230** Find a Job, **9235** policy/intl `chrome_only`, **9250** JobTeaser, **9240** tests. Local AI (OmniRoute) is at `127.0.0.1:20128`.

`finder_all.SITES` currently: Bright Network, UniHub, Prospects, TARGETjobs, Milkround, eFinancialCareers, NHS Jobs, NHS Scotland, Jobs Go Public, Public bodies, Prosple, Give a Grad a Go, GradFind, plus the combined "All Jobs" tab.

## 6. Sources: current status

`sources.py` has **27 registered** entries. Their statuses are as Alex last set them; the counts are dated in the file. Additionally **seven built-but-not-registered** connectors exist (Indeed, LinkedIn, Gradcracker, Jooble website, JobTeaser, policy_orgs, intl_orgs) and **Find a Job** is built as part of the government set.

| Source | How it is read | Status / where |
| --- | --- | --- |
| TARGETjobs | Site's internal JSON POST | Built & verified (23 Nov: 3,767 = site); finder 8509 |
| Bright Network | Real Chrome via CDP 9222; DOM + JSON-LD | Built; finder 8505; details run done |
| Milkround | Results JSON + job-page JobPosting in own Chrome 9223 | Rebuilt 23 Nov; finder 8510; UK address needed |
| Prospects (Jisc) | Unowned JSON API + JSON-LD | Verified (23 Nov: 674 = site); finder 8508 |
| Reed | Official API (basic-auth key) | Built 1 Nov; description backlog |
| Adzuna | Official API | Built 1 Nov |
| Jooble (API) | Official API, 500 lifetime calls | Built 1 Nov |
| Careerjet / Findwork / SerpApi | APIs | Built, live-tested 31 Oct; low priority |
| StudentJob UK | HTML + JSON-LD | Built 1 Nov |
| Employer ATS | Greenhouse/Lever/Ashby/Workable/SmartRecruiters/Workday feeds | Built 1 Nov; slug list from old DeepSeek prototype |
| Workable / SmartRecruiters | Public boards API | Built 3 Nov; employer list pending |
| myjobscotland / Jobs.ac.uk / CharityJob | HTML + JSON-LD | Built 3 Nov |
| Jobs Go Public | HTML + JSON-LD (Arena), bulk copy `jobsgopublic_full.py` | Verified 25 Nov: 10,423 = site; finder 8522 |
| CV-Library | Real Chrome, 4 sort orders | Built 6 Nov; no full run |
| UniHub (Bath MyFuture) | Own logged-in browser tab | Run 23 Nov: 697→918; finder 8506 |
| eFinancialCareers | Site's public JSON search | Built 5–6 Nov; worldwide; **no full run since 6 Nov**; finder 8511 |
| NHS Jobs | XML API `/api/v1/search_xml` + advert pages | Verified 25 Nov: 11,884 = site; finder 8520 |
| NHS Scotland | JobTrain `_JobCard` + job pages | Verified 25 Nov: 834 = site; finder 8521 |
| Public bodies | Per-employer Workday/Oracle/Eightfold/SuccessFactors/iTrent (`employers.json`) | Verified 25 Nov: 203; finder 8523 |
| Prosple | Two public GraphQL services (bucketed, deduped) | Full run 9 Dec: 3,579 live / 3,835 stored, 34 min; finder 8527 |
| Give a Grad a Go | Public search API | Built 8 Dec: 30 = site; finder 8526 |
| GradFind | HTML list + sweep | Built 9 Dec; **full run not done**; finder 8525 |
| Indeed (not registered) | JobSpy → Indeed app GraphQL | 75,995 rows (8 Nov); `--sweep 120`; no daily mode/spec |
| LinkedIn (not registered) | Guest feed + NordVPN rotation | ~30 jobs/IP before 429; targeted searches only |
| Gradcracker (not registered) | Server-rendered HTML | ~1,441 rows; not in `jobs_all` |
| Jooble website (not registered) | Chrome CDP 9223 | Test only |
| JobTeaser (not registered) | Chrome CDP 9250 | Built `jobteaser-v4.py`; not wired |
| Find a Job / Work Hub | Chrome CDP 9230 | Capped test (894 of 102,958); finder lives at 8524 plan |
| policy_orgs (not registered) | ATS feeds / careers pages (`feeds.py`) | Built; `org_runs` + `job_order`; chrome_only via 9235 |
| intl_orgs (not registered) | UN/UNDP/UNICEF/World Bank/IMF/EBRD/CoE/ECB/OSCE/NATO/EPSO/EP | Built; not wired |

`eurobrussels/` and `public_extra/` contain **only Arena briefs + fixtures — no built connector**.

## 7. Scraper conventions

`[n/N]` progress; one line per job; final `Summary:`; exit codes `0` ok / `1` error / `2` blocked or quota; own `.sqlite` + CSV; skip already-stored jobs where possible; `--limit`, `--pages`, `--delay` (delay can only be raised); `--all` skips interactive questions. Connectors run as `python -u <script>` from their own folder, writing `last_run.log`. On this Mac the venv is `venv-mac/bin/python`; scrapers that need `requests`/`bs4`/Playwright use it, the stdlib app stack does not. (The legacy Streamlit dashboard used `venv\Scripts\python.exe` on Windows.) Headless Streamlit tests use `streamlit.testing.v1.AppTest`.

## 8. Known gaps, contradictions and traps (9 Dec 2026)

1. **Bright Network launcher port bug:** `run_finder.command` / `.bat` open `http://127.0.0.1:8504`, but `finder/server.py` listens on `8505` (unless `FINDER_PORT` is set). Use 8505 or fix the launchers.
2. **`jobs_unique_sectors.csv` is missing** from the checkout, so `relevance/score.py`'s sector component cannot fire. Rebuild with `merge_sectors.py` (needs `jobs_unique.csv` → the full pipeline).
3. **Two rating stores:** per-site finders use `user_<site>.sqlite`; `relevance/learn.py` and `finder_combined` use `user_data/user.sqlite`. Love/Like ratings made in a site finder do not automatically train the combined scorer.
4. **`job_reader` app does not exist** as a folder; only the AI feature name `job_reader` appears in `ai_client`. The Dossiers brief describes it as a planned app.
5. **`contracts.py` / `shields/` are only wired into `brightnetwork-v2.py`**, not the other connectors.
6. **Secrets:** `totaljobs/totaljobs_apify.py` still has a hard-coded Apify token (move to `.env`, regenerate).
7. **eFinancialCareers is stale** (last full run 6 Nov) and mostly non-UK (≈11.8k UK of 70.2k).
8. **Not registered / not in combined:** Indeed, LinkedIn, Gradcracker, Jooble website, JobTeaser, policy_orgs, intl_orgs, Find a Job.
9. **W4MP has its own INSERT**, so it does not stamp `first_seen`/`last_seen`.
10. **Single git commit** — no history, so treat the working tree as the only source of truth.
11. **Some sources predate tracking:** `first_seen` NULL means stored before tracking, never guessed.
12. **Mac vs Windows paths:** live data and venvs are machine-specific; documentation must not assume `C:\...` or `/Users/...`.

## 9. Filtering, scoring and applying today

- **Level labels:** `level_rules.py` + `level_rules.json` (early labels Graduate, Junior, Internship, Placement, Trainee, Apprentice, Early careers, Spring/summer/insight; exclude label Experienced). Computed live from titles.
- **UK filter:** `uk_filter.py` writes a `uk` column (UK / Not UK / Unclear) into `jobs_browse.sqlite`; also used by `relevance/score.py` and `finder_combined`.
- **Static scorer:** `relevance/score.py` reads every source DB read-only, writes `scores.sqlite`, and explains each 0–100 score. Preferences live in `relevance/profile.json`.
- **Learning scorer:** `relevance/learn.py` starts every job at 50 and adds points from Alex's Love/Like/Okay/No ratings (stored in `user_data/user.sqlite`); `finder_combined` uses it.
- **Apply Desk:** `apply/desk.py` queues open Strong/Possible jobs, previews tailored CV/cover letter, and fills Greenhouse forms via `apply.py` in its own Chrome (9224). **It never clicks Submit.** Other platforms open the apply link in the apply Chrome.
- **AI:** `ai/ai_client.py` talks to OmniRoute (OpenAI-style) with a daily limit and caching; used by Gym and Dossiers.

## 10. Feature apps (one line each)

- **Mission Control (8600):** local shell linking Jobs (8507), Interview (8610), Graduate Radar (8620), Companies (8630); `Start All.app` starts it then requests the apps; `Stop All.app` stops Jobs, then listening ports, then Mission Control.
- **Interview & Test Gym (8610):** local practice app (AI-assisted).
- **Graduate Scheme Radar (8620):** tracks graduate-scheme opening dates/deadlines.
- **Employer Dossiers (8630):** everything known about an employer, built read-only from the job DBs.
- **Apply Desk (8513):** work the good jobs and apply, stopping before Submit.

## 11. Open work (recommended order)

1. Fix the Bright Network launcher port (`8504` → `8505`).
2. Run the **GradFind** full scrape; wire/verify its finder.
3. Rebuild `jobs_unique_sectors.csv` (or point the scorer at a regenerated table) so sector scoring works.
4. Unify the rating store (site finders vs `user_data/user.sqlite`) so ratings train `finder_combined`.
5. Wire **policy_orgs** and **intl_orgs** into a finder/tab if Alex wants them in the combined app.
6. Re-run **eFinancialCareers** fully; register/verify **Indeed** and **LinkedIn** if wanted.
7. Keep `CONNECTOR_SPECS.md` current when a connector or dashboard changes — it now indexes every built source (§18–31 and G1–G5).
8. Move the Apify token to `.env`; test Stop on each real-browser page.
9. Commit the current work (only when Alex asks).

## 12. Stale or superseded material

- The old Windows snapshot (`C:\Job-Dashboard-Claude`, branch `claude/brave-hypatia-hszee0`, 8–10 Nov counts) is superseded by this file.
- `DASHBOARD.html`, `SOURCE_CATEGORIES_filled.xlsx` colours, and the old source-index rows are stale.
- Arena model outputs (`arena-job-scrapers/`, `Chapters/`, `arena-briefs/`) are reference only; they are not wired into the live system.
- Ignore `venv*/`, `chrome_profile*/`, `__pycache__/`, `.DS_Store`, repomix output, and locked/temporary Excel files.
