# Build plan (detailed draft, 11 Nov 2026)

Companion to `PROJECT_VISION.md` (what "done" means). This file says **how we get there**, in small steps.

How to read each step: **Goal** (one line), **Uses** (what already exists), **Build** (what gets made), **You check** (how Alex can see it works), **Size** (effort / run time / disk), **Needs from you** (decisions).
Rules for every step: one step at a time, show it working, wait for Alex's go-ahead. Long runs are Alex's to start. Nothing is deleted. Counts are from the 8-10 Nov snapshot in CLAUDE.md; recheck before relying on them.

---

## Design decisions that shape everything (agree these first)

| # | Decision | Why |
| --- | --- | --- |
| D1 | **Per-source databases stay untouched.** | They are the raw record. Everything new is built from them and can be rebuilt. |
| D2 | **One new file `master.sqlite`** = one row per unique job, with all the computed things (duplicate group, UK/London flag, level labels, field tag, score + reasons, status). Rebuilt by a script. | Today the data is spread across `jobs_unique_sectors.csv`, `jobs_browse.sqlite` (no descriptions, no levels) and the per-source DBs. One table is what the finder page, shortlist and alerts all need. |
| D3 | **Alex's own data lives in a separate `user.sqlite`**: shortlist, hidden jobs, pipeline, notes, profile, answers bank, last filters. | Rebuilding `master.sqlite` can never wipe a shortlist or an application record. |
| D4 | **Job key = `site` + `job_id`** (already unique). | Both files join on it. |
| D5 | **Descriptions are not copied into master.** The detail page reads them from the source DB on demand (the finder does this now). | `jobs_all.sqlite` is 2.5 GB mostly because of descriptions and `raw_record`. |
| D6 | **Scores and tags are stored with their reasons**, and recomputed whenever the rules change (rules in editable files like `level_rules.json`). | Alex wants short reasons on every score and the ability to tune. |
| D7 | **Scheduler = a small script run by the OS (macOS `launchd` / Windows Task Scheduler) plus a catch-up check when the app opens.** | The laptop is not always on. |

---

## Phase 0: tidy (about half a day in total, no new features)

| Step | Goal | Build | You check | Size |
| --- | --- | --- | --- | --- |
| 0.1 | Remove the secret from code | Move the Apify token in `totaljobs/totaljobs_apify.py:8` to `.env`; Alex regenerates the token | The file no longer contains `apify_api_` | 5 min |
| 0.2 | Commit | Group the uncommitted work into a few commits on `claude/brave-hypatia-hszee0` (only when Alex says) | `git log` shows them | 15 min |
| 0.3 | Fix the docs | Cut CLAUDE.md to rules + pointers; move dated build notes to DETAILED_SUMMARY section 18; fix the contradictions (lifecycle, 22 vs 21 sources, stale to-do items); point CLAUDE.md at PROJECT_VISION.md and this file | CLAUDE.md is about half its size | 1 hour |
| 0.4 | Mac launchers | `.command` versions of `run_browse.bat` and `run_graduate.bat` (finder done) | Double-click opens each page | 10 min |

---

## Phase 1: filter, shortlist, score (build first)

### 1.1 The master table (`master.sqlite`)
- **Goal:** one row per unique job with a duplicate-group id.
- **Uses:** `jobs_unique_sectors.csv` (204,362), `dedupe.py` and `jobs_dedup.sqlite`, `uk_filter.py`, `level_rules.py`, `common.py` first/last seen.
- **Build:** `build_master.py`. Columns: site, job_id, company, title, location, salary, posted, closing, deadline_text, url, sector (company), `group_id`, `is_primary`, `uk`, `london`, `levels`, `field`, `score`, `reasons`, `status`, `first_seen`, `last_seen`, `has_description`.
- **Check first:** does `dedupe.py` keep the 19,803 removed duplicates as group members? If not, extend it to write `group_id` for every row (needed for "other listings of the same job").
- **You check:** row count = 204,362 + the removed duplicates; spot-check 10 groups.
- **Size:** about 1 day. File under 200 MB. Run time minutes.

### 1.2 London flag
- **Goal:** "London only" done properly. Today `uk_filter.py` gives UK / Not UK / Unclear only, and Indeed's 50-mile radius includes Reading, Cambridge, Milton Keynes and so on.
- **Build:** a `london` column: Yes (London, Greater London boroughs, London postcodes E/EC/N/NW/SE/SW/W/WC), No, Unclear (Remote, blank, "UK"). Rules in an editable file.
- **You check:** random 50 each of Yes and No, plus all distinct Unclear location texts above a count.
- **Needs from you:** is **remote** included? (The vision file said "plus remote"; Alex only picked "London only".) Are commutable places (Slough, Croydon, Watford) in?
- **Size:** half a day.

### 1.3 Level labels in master
- **Goal:** each job has Graduate / Junior / Internship / Placement / Trainee / Apprentice / Early careers / Spring-summer-insight and the Experienced flag.
- **Uses:** `level_rules.py` and `level_rules.json` (already built; computed from the title).
- **Add:** a second tier for graduate-board sites with no senior word ("likely early career"), and description phrases ("no experience required", "2027 intake") once descriptions are available.
- **You check:** label counts match the browse dashboard (24,238 jobs with at least one early label).
- **Size:** 2 hours for tier 1; tier 2 later.

### 1.4 Field tag: finance / consulting / politics-policy
- **Goal:** a job-level field, not the company's sector (a graduate analyst job at a retailer can still count).
- **Build:** `field_rules.json` (terms per field, "never" terms, same style as level rules): title terms strong, company sector a weak hint, description terms when available. Output: field(s), strength (strong / weak) and the terms that matched.
- **Known traps:** `bank` alone (river bank, Bank of England), "policy" (insurance policy, privacy policy), "consulting" (broad), "analyst" (data vs finance), "engineer".
- **You check:** a sample of 300 jobs Alex labels by hand once (an Excel sheet), then we measure agreement. This is also the first "top 20 look relevant" test.
- **Size:** 1-2 days with the check.

### 1.5 Scoring v1 with reasons
- **Draft weights (Alex to tune):** field match 40, level 20, deadline urgency 15, CV fit 25 (0 until the profile exists, then points are re-spread). Salary is shown, not scored. **Unpaid = automatic NO** (title/description words like unpaid, voluntary, expenses only; checked on a sample so charity roles are not wrongly hidden).
- **Build:** `score_rules.json` + `score.py` giving 0-100 and 2-4 short reasons ("Finance, graduate scheme, closes in 5 days").
- **You check:** open the top 20 and bottom 20; adjust weights live.
- **Size:** 1 day.

### 1.6 Finder page reads master
- **Goal:** all sites in the finder (today only Bright Network, 4,036 jobs).
- **Uses:** `finder/server.py` (stdlib only), `static/app.js` and `app.css`.
- **Build:** read `master.sqlite`; keep the on-demand description read from the source DB; add server-side filters: field, level, site, deadline window, London, score minimum. Add pagination that stays fast at ~200k rows (indexes).
- **You check:** same job counts as `browse.py` for the same filters.
- **Size:** 1 day.

### 1.7 Row design (pick one)
- **Goal:** choose the compact row layout (leaf, ring, legend, or what Alex likes), plus the cards view and the toggle between them.
- **Size:** half a day once chosen.

### 1.8 Detail page
- **Build:** score and reasons at the top, readable description, Apply button, "Other listings of the same job" (from `group_id`), Tailor button (stub until Phase 3).
- **Size:** half a day.

### 1.9 Shortlist, hide and keys (writes to `user.sqlite`)
- **Build:** buttons plus keys (suggested: `s` shortlist, `x` hide, arrows to move, `/` search). The Shortlist page lists saved jobs by score; hidden jobs stay hidden; filters are remembered between visits. A shortlist of 100+ needs sort and group-by (deadline, field).
- **You check:** save, reload and restart the server; the shortlist is still there. Rebuild `master.sqlite`; the shortlist survives.
- **Size:** 1 day.

### 1.10 First "done" test (Phase 1 exit)
- **Top 20:** the 20 highest-scored jobs; Alex marks each yes / no. Target set together (suggest 17 of 20). Fix rules until it passes; record the result in PROJECT_VISION.md.
- **Manual check dropped (Alex, 11 Nov):** searching sites by hand and comparing is not needed. The coverage test can come back later if the finder seems to miss jobs.

---

## Phase 2: stay current

| Step | Goal | Build | You check | Size |
| --- | --- | --- | --- | --- |
| 2.1 | Site registry in one place | Register Indeed, LinkedIn, Jooble website, Gradcracker in `sources.py`; one row per site: script, args for "run now", expected minimum job count, last run, last result | The Sites page lists all sites | 0.5 day |
| 2.2 | **Sites control page** | Per site: Auto / Manual / Off, own schedule (days, time), "Run now", progress, last result, last error. Settings in `user.sqlite` | Change one site to Auto and see its next run time | 1-2 days |
| 2.3 | Scheduler + catch-up | `launchd` (Mac) and Task Scheduler (Windows) start a runner twice a week; on opening the app it lists overdue sites and offers to run them. Runner respects each site's delay and quota (Reed 1,000/day, Jooble 500 lifetime) | Simulate a missed run; the app reports it | 1 day |
| 2.4 | Sites that need Alex | Manual-only flags for sites that need a person (Civil Service check, UniHub console, Bright Network / CV-Library Chrome). The page says what to click | Each manual site shows its steps | 0.5 day |
| 2.5 | Health and warnings | After each run: count vs usual (70% rule from `lifecycle.py`), blocked / 429 flag, "needs attention" badge | Fake a blocked run; the badge appears | 0.5 day |
| 2.6 | Open / closed | Use `lifecycle.py` (built, needs 2+ runs). Statuses: open, missing, stale, closed. Closing date passed = closed. Master carries `status`, `first_seen`, `last_seen`; the finder hides closed by default | After two refreshes, closed counts look plausible | 1 day |
| 2.7 | New since last visit | Page + badge from `first_seen` greater than the last-visit time | A new job shows up after a refresh | 0.5 day |
| 2.8 | Alerts | Email (daily digest or per refresh) of new jobs above a score, sent from a Gmail app password or similar kept in `.env`. A desktop notification option. | Test email arrives | 1 day |
| 2.9 | Master rebuild after each refresh | Runner order: scrape, lifecycle update, build master (dedupe, flags, tags, scores), then alerts | One command does the lot | 0.5 day |
| 2.10 | Fill missing descriptions | `fill_descriptions.py` for shortlisted and high-score jobs first, not all 28,000 pages. Known failures: CV-Library, Jooble API (403), Milkround and Totaljobs (connection), W4MP, Ashby | Share of top-scored jobs with a description rises | ongoing |

---

## Phase 3: profile and tailoring

| Step | Goal | Build | You check |
| --- | --- | --- | --- |
| 3.1 | Master profile | Store in `user.sqlite`: education and grades, experience with achievements, skills, interests, reusable answers. Import from Alex's current CV; every line is a separate fact with an id | Profile page shows and edits all facts |
| 3.2 | Requirements extractor | From a job description: degree class, subjects, skills, right-to-work, deadlines, and the questions asked | Run on 10 jobs and read the output |
| 3.3 | Fit score (CV fit part of the score) | Hard checks (degree, subject, right to work) plus skills match from description vs profile; fills the 25 points | Scores shift in sensible ways on 20 jobs |
| 3.4 | Gap-flagger | For each requirement not in the profile: ask "Do you have this?" (one click adds it to the profile) or mark it as a gap with the closest real fact | A job with a missing skill shows the prompt |
| 3.5 | CV builder | Master CV reworded per job from profile facts only; keywords from the job where true; **every stretch highlighted**; outputs Word and PDF | Open both files; highlights are visible |
| 3.6 | Truth check | A check that every sentence traces back to a profile fact id; anything else is flagged | Plant a false line; it is caught |
| 3.7 | Cover letter | Learns from Alex's writing samples, formal by default, tone per field; same highlight and trace rules | Read three letters; edit count tracked |
| 3.8 | Form-answer bank | Drafts for "Why us?" and "Tell me about a time..." from the reusable answers, adapted to the firm; past answers saved and reused | Two drafts for two firms |
| 3.9 | Feedback loop | Record Alex's edits to each draft and feed the common changes back into the style rules (this is the "mix at first, automatic later" path) | Edit rate per document falls over time |
| 3.10 | Versions | Every document kept per job with date; can re-open what was sent | Version list per job |

**Needs from Alex:** his current CV, 2-3 writing samples, a list of facts he is happy to state. Personal data stays local and is never sent to any outside service without his say-so.

---

## Phase 4: applying and tracking

| Step | Goal | Build | You check |
| --- | --- | --- | --- |
| 4.1 | Pipeline | Saved, applied, interview, offer, rejected, withdrawn; dates; notes; the documents sent | Move one job through all stages |
| 4.2 | Calendar | `.ics` export and a calendar page: deadlines, interviews, follow-ups | Import into Apple / Google Calendar |
| 4.3 | Follow-ups | Reminder after N days with a drafted nudge email (not sent automatically) | A reminder appears on schedule |
| 4.4 | Stats | Applications per week, stage conversion, response time, best sources and fields | Numbers match the pipeline |
| 4.5 | Form pre-fill | Real-browser (Chrome) fill of factual fields from the profile; stops before Submit; **never touches passwords or logs in for Alex**; one employer system at a time (Workday, Greenhouse, Lever, SmartRecruiters first, as they cover many firms) | Fill a test form; check every field |
| 4.6 | Auto-submit (later) | Only for simple forms once pre-fill has been right many times; off by default per site | Decide after 4.5 |

At 15+ applications a week, 3.5-3.8 and 4.5 are what save the time.

---

## Phase 5: more sources (can run alongside Phase 2)

1. **Politics / policy first:** Parliament and MP jobs (W4MP exists), think tanks, regulators (FCA, Bank of England, PRA, CMA, Ofcom), local government, charities, Civil Service Fast Stream and departments, NHS Jobs, Find an Apprenticeship.
2. **Finance and consulting:** bank and fund career pages through their applicant systems (Workday, Greenhouse, Lever), graduate-jobs.com, Higherin, more graduate boards.
3. **Method per site (as now):** look for the hidden JSON route first, one test run of 5 jobs, compare with the site, then the full run by Alex. Each site gets a spec section and the four-point "complete" check.
4. The ATS slug guesser (`ats/guess_slugs.py`) is the route to many employers at once: 662 companies cover 50% of jobs, 3,381 cover 75%. Currently paused.

---

## Order and dependencies

```
Phase 0 -> 1.1 -> 1.2 -> 1.3 -> 1.4 -> 1.5 -> 1.6 -> 1.7 -> 1.8 -> 1.9 -> 1.10 (tests)
                                                 |
                       Phase 2 (2.1 onward) can start after 1.6
                       Phase 3 starts after 1.9 (needs shortlist)
                       Phase 4 starts after 3.5
                       Phase 5 any time after 2.2 (needs the registry)
```

## Risks to watch
- **Rules miss good jobs.** Keep every cut reversible and logged; judge by the two tests, not by feel.
- **Field tag quality** decides the score quality. The 300-job hand label is the safeguard.
- **Politics data is thin** until Phase 5, so early tests will look finance-heavy.
- **Blocks and rate limits** on Auto sites: slow defaults, backoff, and a "needs attention" flag instead of retry loops.
- **Laptop asleep:** catch-up on open covers it.
- **Syncthing is not a backup:** add a real backup of `user.sqlite` (it is the one file that can't be rebuilt).
- **Two machines editing the same files:** `user.sqlite` should live on one machine only.
- **Bot checks:** handling is limited to Alex passing a check by hand, slower pacing and backoff. Automatic solving or IP rotation is not part of this plan.

## Decisions made (11 Nov, round 17)
- **Remote jobs:** included but **marked** with a Remote tag.
- **London:** Greater London only (boroughs and London postcodes). Commuter towns are out.
- **300-job sample for field tags:** Claude labels, Alex corrects.

## Still open
- Nothing blocking Phase 1, step 1. (Manual check dropped by Alex.)
