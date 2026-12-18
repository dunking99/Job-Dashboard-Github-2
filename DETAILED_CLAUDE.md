# DETAILED_CLAUDE.md — the full reference for the UK Graduate Job Dashboard

**What this is.** The exhaustive companion to `CLAUDE.md`. Where `CLAUDE.md` is the 20-minute
orientation, this is the manual: every folder, every script, every table, every port, every rule,
every known lie in the documentation, and the reasoning behind the design. It is written to be read
selectively — the table of contents and the "where do I look for X" appendix are the entry points —
and it is written to be **correct about this checkout**, which contains code but almost no data.

| | |
| --- | --- |
| **Written** | 18 December 2026 |
| **Repository** | `dunking99/Job-Dashboard-Github-2`, branch `arena/edd527dd-job-dashboard-github-2`, commit `fe4a9c1` "Update" (2026-12-17), a single squashed commit |
| **Canonical folder** | `site-scraping-scripts-v2 copy/` — 1,970 files, 523 Python files, ~133,685 lines of Python |
| **Working tree** | ≈ 982 MB; ~660 MB of it is the two `site-scraping-scripts-v2*` folders |
| **Python available here** | 3.11.2, standard library only |
| **Owner** | Alex — a UK graduate, not a professional developer, running this on his own Mac (primary) and Windows PC (secondary) |

---

## Table of contents

**Part I — Orientation**
1. How to use this document, and how its claims are evidenced
2. Executive summary
3. History: how the system got to 18 December 2026
4. The owner: profile, preferences, and the rules that govern every session

**Part II — Structure**
5. Architecture: layers, invariants, and the two generations of code
6. Repository anatomy: root and every folder of the canonical tree
7. The data model, in full

**Part III — The data pipeline**
8. Collection: conventions shared by every connector
9. The pipeline scripts, one by one (stack → dedupe → sectors → browse → lifecycle)
10. Every source, one by one

**Part IV — Interfaces**
11. The finders (per-site dashboards)
12. All Sites, the combined All Jobs page, and the category system
13. Feature apps: Mission Control, Jobs In, Interview Gym, Graduate Radar, Employer Dossiers

**Part V — The relevance and application layer**
14. Relevance: the fixed scorer, the learning scorer, the viewer, and the AI plan
15. The Apply stack: desk, fillers, CV lab, portals, wordings
16. The AI layer
17. Verification and "is this site finished?"

**Part VI — Operations**
18. Counts, volumes, sizes, and how to trust them
19. Environments: the owner's Mac, the Windows PC, this sandbox
20. Conventions, rules and safety, in full
21. Known issues, contradictions and traps
22. What I ran on 18 December 2026 (test log)
23. Roadmap and open work
24. Glossary

**Part VII — Reference (glossary and appendices)**
- A. File inventory and the biggest files
- B. Port and CDP map
- C. Database and table inventory
- D. Command cookbook
- E. Command-line (CLI) option reference
- F. Document index and provenance of every number
- G. Changelog for this document

---

# Part I — Orientation

## 1. How to use this document, and how its claims are evidenced

### 1.1 Who it is for

Three readers, in order of likelihood:

1. **An AI assistant starting a session** on this repository, which needs to know where the live code
   is, what is safe to touch, what the owner will accept, and which numbers are real.
2. **The owner**, when he wants to know what a given script actually does, or what state the system was
   in when this was written.
3. **Another developer** picking the project up, who needs the map before the detail.

It is long on purpose. Everything in it was written from the code in this checkout, from files the
repository carries (briefs, handovers, reports, status strings, selftests), or from things executed
during the 18 December session. Nothing is invented; where the code and the older docs disagree, the
code is quoted and the disagreement is named.

### 1.2 Evidence labels

Every non-obvious claim carries one of these:

- **`[Measured 18 Dec]`** — I ran a command, queried a database, or counted files in this checkout
  during this session. These are the strongest claims in the document.
- **`[Recorded <date>]`** — taken from a dated note, report, README, status string or handover written by
  an earlier session or by the owner (for example `lifecycle_report.md` dated 2026-11-24, or the
  per-source row counts in `CLAUDE 2.md` dated 12 Dec). These were true *when written*; the live data is
  on the owner's Mac and is not in this checkout.
- **`[Code]`** — read directly out of the source, not executed (for example "the dedupe winner order is
  defined in `RANK`").
- **`[Inferred]`** — reasoned from code or from the shape of the data but not confirmed by running it.
- **`[Estimate]`** — arithmetic from request counts and delays, explicitly not measured. The owner is
  sensitive about these: never present one as a measurement.

### 1.3 The rule about placeholders

**This checkout contains no job data.** Every source `.sqlite` is a 20,480-byte placeholder with empty
`jobs` and `api_calls` tables. `[Measured 18 Dec]`. Three consequences that catch people out:

1. A count of 0 in a database here means "no data was shipped", never "the source is empty".
2. Any script that needs real rows (dedupe, sectors, browse DB, lifecycle update, scoring, the Apply
   Desk queue) cannot produce meaningful output here. It will run and produce an empty result, or fail
   on a missing input file.
3. The only real content in this checkout's databases is the *question bank* for applications:
   `apply/apply.sqlite` (1,629 jobs, 9,500 questions), `apply/portals.sqlite` (3,164 portals),
   `apply/wordings/wordings.sqlite` (6,312 questions, 1,390 collection runs), plus 69 saved drafts.
   `[Measured 18 Dec]`.

The placeholder policy is explained in `site-scraping-scripts-v2 copy/README.md`, which lists what each
database is, what tables it has, who writes it and how big the live file is. That README is more
accurate than most of the other documents in the repository and is worth reading in full (it is ~40
lines).

### 1.4 Naming in this document

- Paths are relative to the repository root unless they start with `site-scraping-scripts-v2 copy/`,
  which is abbreviated **`COPY/`** after its first use.
- **"The copy"** = `site-scraping-scripts-v2 copy/`. **"The v2 folder"** =
  `site-scraping-scripts-v2/` (older snapshot). **"Gen-1"** = `site-scraping-scripts/`.
- A **source** is a job website; its **key** is the lower-case identifier (`targetjobs`), its **label** is
  the display name (`TARGETjobs`). The two are used inconsistently across files; §7.4 explains where.
- A **finder** is the per-site dashboard. **All Sites** is the tabbed launcher. **All Jobs** is the
  combined filtered page.

---

## 2. Executive summary

### 2.1 What the system does

In one sentence: **it hoovers up every UK graduate-level job advert it can reach from ~30 websites into
separate SQLite databases, decides which are duplicates, which are still open, how well they match one
person's goals, then helps that person shortlist, tailor a CV, and fill in — but never submit —
applications.**

The pipeline has five stages, each with its own tooling:

1. **Collect** (`<source>/*.py` + `common.py` / `gov_common.py`). Each site gets its own script, its own
   database, and its own CSV. The rule is *collect broadly, filter later*: sector and seniority are tags
   applied afterwards, not collection gates. The only cheap limits at collection time are UK and
   graduate/junior *where the site itself supports such a filter*.
2. **Merge and clean** (`build_jobs_all.py` → `dedupe.py` → `merge_sectors.py` →
   `build_browse_db.py`). Produces `jobs_all.sqlite`/`.csv` (224,165 rows recorded), a duplicate map
   (`jobs_dedup.sqlite`, 204,362 unique, 19,803 removed, 8.8 %), company sectors (94.4 % coverage), and a
   browse database with a UK/Not UK/Unclear flag.
3. **Track** (`lifecycle.py` + `common.save_job`'s `first_seen`/`last_seen`). Answers "is this job still
   open?" with five statuses and a plain reason, without ever deleting a row.
4. **Judge** (`relevance/score.py` with `profile.json`, and `relevance/learn.py` fed by the owner's
   ratings). Gives every job a 0–100 score, a band and short reasons. The fixed scorer is rule-based and
   explainable; the learning scorer starts every job at 50 and moves only from human ratings.
5. **Act** (`apply/`). A queue of the best open jobs, a tailored one-page CV and cover letter built from
   facts and pre-written wordings, a question bank scraped from public application APIs, and a filler
   engine that types into employer forms in the owner's own Chrome, stopping at Review/Submit.

Around this sit **seven local web apps** (all Python standard library): per-site finders, the All Sites
launcher, the All Jobs page, Mission Control, Jobs In, and the four feature apps (Interview Gym,
Graduate Radar, Employer Dossiers, Apply Desk/CV Lab).

### 2.2 What actually works today

This is the honest state, merging what the code proves, what the tests prove, and what the owner's
records say:

| Capability | State |
| --- | --- |
| Scraping ~30 sites into separate DBs | **Works**, with per-site caveats (§10). Several full runs are outstanding. |
| Matching a site's own count (the "gets everything" bar) | **Proven** for TARGETjobs (3,767), Prospects (674), NHS Jobs (11,884), NHS Scotland (834), Jobs Go Public (10,423), Public bodies (203), Give a Grad a Go (30), Prosple (3,579 live). Others are unverified or partial. |
| Dedupe | **Works** at 224,165 → 204,362, with a sampled check workbook. Judgement calls documented (same-site repeats require identical descriptions). |
| Open/closed tracking | **Works**, but only ~8.7 k jobs were "open" on 24 Nov because most sources had never stamped sightings. Needs 2+ runs per source to say anything. |
| UK filter | **Works**, with a known mislabel list and an override set in the finders. |
| Fixed scoring | **Runs** (228,116 rows, ~2–3 min). **Accuracy never measured** — 100 sample rows await the owner's verdicts. |
| Learning scoring | **Works** as designed; needs ~150 ratings before its accuracy is worth judging (90 on 12 Dec). |
| Per-site dashboards | **Work**; 17 tabs in All Sites; 6 sites have a full verification checklist. |
| All Jobs combined page | **Works**; categories, ratings, match scores, UK default filter. |
| Jobs In control room | **Works**; 52 unit tests pass here. |
| Mission Control | **Partly**: navigation and starting apps work; the plug-in contract (feature discovery, health, summary cards) is **not** implemented. |
| Interview Gym / Radar / Dossiers | **Work as fake-data apps**; Radar's 182 selftests pass here; Gym's selftest has a real bug; Dossiers' selftest cannot run without a file that is missing. |
| Apply Desk | **Queue, CV, letters, question bank work**; 3,164 Strong jobs were queued on 25 Nov. |
| Form filling | **Only Greenhouse is proven.** 10 platforms reached and filled page 1 in test mode; **no page after sign-in has ever been tested**; `--create-account` has never been used. |
| Applications recorded | **Zero.** `track` and `submitted_applications` are empty; 0 answers saved. |
| AI | **Reached the real service** on 30 Nov through the local OmniRoute proxy; used optionally by Gym and Dossiers and by AI form-answer drafting. |

### 2.3 The single biggest gap

Everything up to "decide to apply" is built, and most of it works. **Nothing after "decide to apply" has
been finished once, end to end.** The owner has 3,164 queued Strong jobs, a tailored CV generator, a
cover-letter generator, a 9,500-question bank and 50 platform fillers — and has not completed a single
recorded application through the system. The recommended next step in every honest review of this
project is therefore the same: pick one Greenhouse job and go start to finish, writing down what breaks.

### 2.4 The second biggest gap

**Measurement.** The project has more tooling than evidence. Two numbers matter most and neither exists:

- *Are the top 20 jobs actually ones he would apply to?* Unknown. `check_sample.csv` is unmarked.
- *Does a full scrape match the site?* Known for 8 of ~30 sources.

Any session that improves those two numbers is worth more than a session that adds a 31st source.

---

## 3. History: how the system got to 18 December 2026

The history exists in three layers: an old long summary (`DETAILED_SUMMARY.md`, to 10 Nov), a
12 December snapshot (`CLAUDE 2.md`), and the dated artefacts inside each folder. What follows is a
consolidated timeline. Where the sources disagree, the later artefact wins.

### 3.1 Before this repository (OpenCode / DeepSeek era)

- The project began as a **software-jobs prototype in OpenCode with DeepSeek** in a folder called
  `C:\Job-Dashboard-Main-Deepseek`. That era left the ATS slug list (18.9 k company slugs in a
  `companies.db`), which the Employer ATS connector still uses, and a habit of building one
  self-contained script per idea.
- On **29 October 2026** work moved to Claude Code in `C:\Job-Dashboard-Claude`, and the project became
  a job finder for graduate roles in finance and politics/public policy.

### 3.2 Late October–early November: sources and specs

| Date | What happened |
| --- | --- |
| 29–30 Oct | Read the owner's "Chapter 1 Finding" document; wrote the first connector specs (later `CONNECTOR_SPECS.md`); TARGETjobs was reverse-engineered from DevTools; Bright Network pages saved; a static `DASHBOARD.html` progress page built; the access-type scheme (A official API, B public feed, C hidden JSON, D HTML/JSON-LD, E real browser, F alerts/RSS, G paid, H leads, X unusable) invented and used consistently ever after. Owner's instruction that shaped everything: **don't worry about terms or politeness or bans; collect everything and filter later.** |
| 31 Oct | Graduate boards. A driven-browser Milkround attempt failed and the owner was blunt about it ("YOU RUN THE THING YOU CREATE INSTEAD OF GIVING ME ... THAT DOESN'T WORK"). Reed, Adzuna, Careerjet, Findwork, SerpApi and the first TARGETjobs connector built. |
| 1 Nov | Prospects (facets + `job_tags` + site order), Totaljobs reconnaissance (133 k jobs, 25/page), the Employer ATS bulk scan (Greenhouse/Lever/Ashby/Workday, ~21 k UK jobs), Reed/Adzuna/Jooble rebuilt to a written standard. |
| 2 Nov | The **four-chapter plan** (find / filter / tailor / apply) and the Arena briefs. Civil Service Jobs built behind a real Chrome and its **Quick Check**, with all 1,333 detail pages fetched 19:56–21:24. Nine source *categories* fixed, and the rule that categories must not be derived from the project's own content. |
| 3 Nov | Six Arena-built connectors installed (Workable, SmartRecruiters, myjobscotland, Jobs.ac.uk, CharityJob, Jobs Go Public), each from a "recon pack" brief; employer scans began (SmartRecruiters 229 employers / 17,192 UK jobs; Workable stopped at 429). |
| 4–5 Nov | Source-list research spreadsheets (Top 25 ranking with editable weights); the owner called the first `CLAUDE.md` "abysmal" and had it rewritten from session transcripts — the origin of the "code wins, evidence first" tone in these files. TARGETjobs verified at 3,883 = site. `CONNECTOR_SPECS` conventions hardened. Bright Network built on a **real** Chrome over CDP with an auto-clicker. The owner rejected a proposed "never pass the check for you" rule outright. |
| 6 Nov | eFinancialCareers found its JSON search service and collected 70,160 jobs worldwide in minutes. Milkround rebuilt (`__PRELOADED_STATE__`), 5,659 jobs. Workable `--all-uk` discovered (10,266 UK jobs), stopped at a 429. Company-name lists and dedupe tiers began (10,540 → 9,498). CV-Library built; a full run hit Cloudflare 1015 after 10,201 jobs. |
| 7 Nov | Indeed via JobSpy: `--sweep 120` = 75,963 London-radius jobs in 27 min, 96.9 % coverage against 10 independent searches. LinkedIn with NordVPN rotation judged infeasible (~30 jobs/IP). `jobs_all` snapshot built (224,165 rows). Exact-match duplicate analysis (5,261 groups) shown to be too loose. Company counts (28,982 distinct). |
| 8–10 Nov | Dedupe built properly (204,362 unique). Company sectors via keyword rules → Companies House SIC → human judgement for 3,000 prominent names (94.4 % coverage). `parse_job_page.py` + `fill_descriptions.py` built and tested on 3 pages/site. **9–10 Nov:** `browse.py`, `uk_filter.py`, `level_rules.py`, `graduate.py`, `lifecycle.py` and the great Excel trimming workbook (67,328 rows, target ~25,000). |

### 3.3 Mid-November: the feature-app era and the finders

- **11 Nov:** `PROJECT_VISION.md` (what "100% done" means) and `BUILD_PLAN.md` (phases 0–5, decisions
  D1–D7). The vision answers from the owner are the best statement of intent in the repository: Greater
  London plus remote (marked), refresh about twice a week with per-site control, "closed jobs hidden by
  default", score 0–100 with short reasons, unpaid as the only automatic no, salary shown but not scored,
  shortlist 100+, 15+ applications a week, and a hard rule that the tool never claims a skill he does not
  have.
- **24–25 Nov:** the fixed relevance scorer (`score.py`, 228,116 rows, bands and reasons) and its report;
  the government & public-sector connector wave — NHS Jobs, NHS Scotland, Jobs Go Public full copy, Public
  bodies, Find a Job — verified against the sites; the policy/think-tank wave (`policy_orgs` with a
  platform-reader library, 105 organisations); the application **portal resolver** (3,164 jobs → 881 on a
  known platform); the form-filler wave (24 platform modules, 10 tested to page 1 in test mode); the Apply
  Desk and the Systems page; the Keychain integration; and the harvest of 9,500 real application
  questions. Both handover documents end with "paused" (disk down to 3.0 GB; usage exhausted).
- **Late Nov–early Dec:** the finders were **merged into `finders/`** (one server + a per-site SITE block +
  a per-site HTML), replacing a dozen near-identical `finder_<site>/` copies; All Sites became the launcher;
  the combined All Jobs page gained categories and the *learning* scorer (`learn.py`); the Apply Desk grew
  a live "test" view, a Chrome lock, and `cvlab`.
- **8–10 Dec:** Prosple (GraphQL, 3,579 live), Give a Grad a Go (30 = site), GradFind (built, full run
  outstanding), JobTeaser (built, never proven live), the Civil Service finder and the Policy organisations
  finder, plus the Jobs In control room.
- **12–17 Dec:** the current `apply/` landed (the Arena branch plus 11 Dec fixes; the previous folder kept as
  `apply-v2/`), the Gym and Radar and Dossiers feature apps were finalised against their briefs, and the
  repository was squashed into the single commit this checkout contains.

### 3.4 What the history teaches

Five patterns recur, and they predict how the next task will go:

1. **The owner's frustration is always about verification, not ambition.** Every "this is crap" moment in
   the record is about a thing claimed but not run.
2. **A bulk route always exists.** eFinancialCareers (JSON service), NHS Jobs (XML API), Prosple (GraphQL),
   Give a Grad a Go (widget API), Jobs Go Public (`__NEXT_DATA__`), Workday (CXS API). The page-by-page plan
   is almost always the wrong first plan.
3. **Rate limits, not logins, are the wall.** Cloudflare 1015 (CV-Library), 429 (Workable, Workable
   wordings, LinkedIn), offset caps (Bright Network 1,000, eFinancialCareers 10,000, Prosple 10,000),
   10 s robots delay (Jobs Go Public).
4. **Scope creep is real and has a cost.** There are five `apply*` folders, two `finder` generations, and
   three parallel scoring systems. New work should add to the canonical path, not a new twin.
5. **Documentation rots within two weeks.** Six documents in the root describe a system that has moved on.
   That is why `CLAUDE.md` says "code wins" in its first paragraph.

---

## 4. The owner: profile, preferences, and the rules

### 4.1 Profile

- **Goal:** graduate and junior roles, mainly **finance** (banking, investment, asset management,
  accounting, audit, tax, actuarial, economics, risk, analyst) and **politics / public policy** (policy,
  parliament, government, think tanks, public affairs, civil service). Consulting and professional services
  also count.
- **Location:** wants **Greater London** (boroughs and London postcodes; commuter towns out), with remote
  jobs included but marked. The data is much wider than London on purpose: "collect broadly, filter later".
- **Volume ambition:** shortlist of 100+, and **15+ applications per week**, which is why tailoring and form
  pre-fill have to be fast, and why the queue is 3,164 strong jobs rather than a hand-picked dozen.
- **Refresh cadence:** about **twice a week**, not daily (daily surfaces few new jobs and risks blocks), with
  **per-site control** (Auto / Manual / Off and its own schedule) and catch-up on opening.
- **Only automatic "no":** unpaid jobs. Salary is shown, never scored. Experience required, agencies and a
  salary floor are not dealbreakers.
- **Tools:** a Mac (main) and a Windows PC, Syncthing between them, Chrome, Excel, and a local AI proxy
  (OmniRoute) rather than a cloud API.
- **Skill level:** not a professional developer. He reads code a little, edits JSON and Excel confidently,
  runs long commands from a terminal, and values plain English over correctness of terminology.

### 4.2 Communication preferences (with evidence)

| Preference | Evidence in the record |
| --- | --- |
| Short, plain answers; "explain like I'm 10" when lost | "I've got literally no idea what any of that means" (to jargon). |
| No sycophancy | "Are you being sycophantic?" (2 Nov). |
| No excessive politeness | "stop being polite. that is half of the reason your creations are crap" (31 Oct). |
| One recommendation, not a menu | Repeated instruction across sessions; also why `PROJECT_VISION.md` is written in decisions, not options. |
| Atomic steps | "What? Thats like 8 jobs in one?? ... Slow down." (7 Nov). |
| Don't run ahead | "I haven't done the search yet... surely you can infer that" (6 Nov). |
| Evidence over argument | Repeatedly asks for the DB/log and the number; retractions expected to be plain. |
| Realistic time estimates | "I DON'T KNOW WHY YOU ALWAYS MULTIPLY THE TIMES BY LIKE 20" (3 Nov). He accepts slow runs, not inflated ones. |
| Say the cost first | The 2.5 GB `jobs_all.sqlite` surprised him; disk space has since blocked work twice. |
| Bulk routes over grinding | "could you check harder to see if there are easier, faster ways to scrape it all..." (6 Nov). |
| Do the work yourself | "Why can't you check yourself?"; "YOU RUN THE ... THING YOU CREATE". |
| Don't change what wasn't asked for | Repeated; especially Arena-generated scripts, which are to be patched minimally. |

### 4.3 The complete rule set

The rules have accumulated across the documents; this is the consolidated list, in the order a session is
likely to need them.

**Collection**

1. Collect broadly; filter later. Sector, seniority and relevance are tags, not gates.
2. Only cheap objective limits at collection: UK, and junior/graduate where the site supports it.
3. Look for a bulk route before writing a page loop (DevTools, embedded JSON, JSON-LD, sitemap, public API).
4. Bot protection is an obstacle, not a stop sign. Real Chrome plus a human or an auto-click. Never call
   this faked or impossible. The owner disagrees with any rule that forbids passing a check.
5. Terms, robots and politeness are **recorded, not gating** — but keep an honest UA
   (`PersonalJobFinder/1.0`) and sane delays, and respect a site's crawl-delay where documented.
6. Rate limits are separate from checks: back off, save position, resume; exit code 2 for blocked/quota.
7. Test a source 1–3 times, then report; don't grind.
8. Never log in inside a scraper. The only sanctioned login-shaped route is UniHub, where a script the
   owner pastes into his own logged-in tab posts jobs to a local receiver.
9. Never store other people's personal data (contact emails, phone numbers on adverts).
10. Check quotas first: Reed 1,000/day (stop ~50 short), Jooble 500 lifetime (reserve ~50), SerpApi free
    tier, Adzuna `--max-calls`.

**Storage**

11. `_unknown_` for anything not obtained; never guess, never back-fill.
12. Dates ISO; salary free text; location free text with its own filter.
13. Own database + CSV per source; `utf-8-sig` for Excel; scrape order preserved by rowid.
14. **Never delete rows.** Mark, hide, or flag. (Civil Service's `DELETE` is a documented exception to be
    avoided, not a pattern to copy.)
15. A job that leaves a site is marked closed, never removed, and only on real evidence.

**Session conduct**

16. One atomic step; show it working; wait.
17. Don't guess; label Observed / Tested / inference / estimate, with dates.
18. Show evidence; retract plainly.
19. Don't generalise from a sample.
20. Give one recommendation, not a menu.
21. Never inflate estimates; show the arithmetic.
22. Say the cost up front (time, disk, quota).
23. Check things yourself before asking the owner.
24. Long scrapes are the owner's to start; make scripts safe and resumable.
25. Don't change things he didn't ask for; patch Arena scripts minimally.
26. Commit only when asked; branch first if on a default branch.
27. Update `CONNECTOR_SPECS.md` when a connector is built or tested, and the state sections of these two
    Claude documents when behaviour changes.

**Acting on jobs**

28. Never press Submit / Apply / Send. Alex presses it.
29. Never touch passwords outside the Keychain flow; never print, paste or commit a secret.
30. Fillers may sign in using Keychain passwords (allowed 24 Nov) and may create an account only with
    `--create-account`.
31. Tailoring never claims a skill or qualification that is not in the profile. Gaps are flagged; a skill
    he confirms is added to the profile once, and then it is a true claim everywhere.
32. Stretches (rewording, reordering, reusing the job's own vocabulary where truthful) are allowed but
    **highlighted** in the draft for him to clear.
33. Robot checks and email codes are the human's; the filler waits.
34. Keep personal data out of logs, screenshots and reports (the Systems page scrubs typed values).

### 4.4 What he will not accept

- A dark interface. He explicitly rejected it; the product should be colourful, creative, not default
  dashboard styling (`PRODUCT.md`).
- Being told something works when it has not been run.
- Being handed several decisions at once.
- Being asked to do something the assistant could check itself.
- Having his data (ratings, shortlist, drafts, CV) rebuilt, deleted or "tidied" without asking.

---
# Part II — Structure

## 5. Architecture: layers, invariants, and the two generations

### 5.1 The five layers

Think of the system as five layers stacked on the same filesystem, each only ever reading the layer
below it (with the deliberate exception of the Apply Desk, which writes its own state):

```
LAYER 5  Human interfaces      finders/, jobs_in/, mission_control/, gym/, radar/, dossiers/,
                               apply/desk.py, relevance/view.py, legacy browse.py + graduate.py
LAYER 4  Derived judgement     relevance/scores.sqlite · lifecycle.sqlite · shortlist.sqlite
                               jobs_browse.sqlite · jobs_unique_sectors.csv · dedupe groups
LAYER 3  Merged snapshots      jobs_all.sqlite/.csv · jobs_dedup.sqlite · jobs_unique.csv
LAYER 2  Per-source stores     <source>/<source>.sqlite  (+ CSV, last_full_run.json, runs, job_order)
LAYER 1  Collection            <source>/<source>.py  + common.py / gov_common.py
LAYER 0  The internet          job sites, ATS boards, JSON/GraphQL services, sitemaps
```

**Invariants** (true almost everywhere; where not, it is named):

- I1. Layer 2 is append-mostly: rows are upserted on `(source, job_id)`; nothing is deleted (exception:
  `civilservice.py`).
- I2. Layers 3–4 are fully rebuildable from layer 2, except `shortlist.sqlite` and `user_data/`, which are
  human data and must survive rebuilds.
- I3. Every layer identifies a job by `(site|source, job_id)`; there is no global id.
- I4. Layer 5 reads layer 2 directly for per-site pages (so a new scrape shows up immediately) and reads
  layer 4 for anything cross-site (so the merge lag is visible there).
- I5. Nothing in the system needs a network except layer 1 and the optional AI client.

### 5.2 Why the merged pipeline and the finders both exist

The merged pipeline answers *cross-site* questions: "the same job on five boards", "how many UK jobs do I
have", "what sector is this employer". It is a batch process with a heavy first step (`jobs_all` copies
every description and raw record: 2.5 GB live).

The finders answer *per-site* questions: "what is new on TARGETjobs", "did the update finish", "what did
the site say its total was". They read one small database each and are fast and always fresh.

The owner uses both, and neither replaces the other. `BUILD_PLAN.md` proposed collapsing them into one
`master.sqlite` (decision D2) with descriptions read on demand (D5) — that plan was never executed, and the
All Jobs page is a partial, in-memory version of it.

### 5.3 The two generations, side by side

| Aspect | Gen-1 (`site-scraping-scripts/`, legacy Streamlit) | Current (stdlib apps) |
| --- | --- | --- |
| Runtime | Python + `streamlit` + `pandas` | Python standard library only |
| Process model | One Streamlit process, subprocesses per scrape | One small HTTP server per app, each on its own port |
| State | `st.session_state`, log files | SQLite per app (`jobs_in/data/jobs_in.sqlite`, `gym/data`, `radar/data`, `dossiers.sqlite`) |
| Data source | Shared DBs (`jobs_browse.sqlite`, per-source DBs) | Same, opened read-only with `file:...?mode=ro` |
| Security model | Local Streamlit | Bind 127.0.0.1, POST + JSON + `Host`/`Origin` checks for anything that changes data |
| Look | Streamlit defaults + CSS hacks | Hand-written HTML/CSS/JS with a shared design language (fonts borrowed from the finders) |
| Live? | `browse.py`, `graduate.py` still used occasionally; `dashboard.py` superseded | Yes — this is the product |

The finders themselves went through a third evolution: a dozen near-identical `finder_<site>/` folders were
merged (9 Dec) into `finders/server.py` + `finders/sites/<site>.py` (a SITE block) + `sites/<site>.html`,
with three sites keeping bespoke servers because their data routes differ (`bright`, `unihub`,
`efinancialcareers`).

### 5.4 Design decisions recorded in `BUILD_PLAN.md` (11 Nov), and their status

| # | Decision | Status on 18 Dec |
| --- | --- | --- |
| D1 | Per-source databases stay untouched | **Honoured**, except Civil Service's delete. |
| D2 | One `master.sqlite` with one row per unique job and all computed fields | **Not built.** Approximated by `jobs_browse.sqlite` (no descriptions, no levels) and by the in-memory All Jobs page. |
| D3 | The owner's own data in a separate `user.sqlite` | **Partly**: `shortlist.sqlite`, `user_data/`, `apply/desk.sqlite`, `cvlab.sqlite` are separate — which satisfies the spirit — but there are now five such stores, and per-site rating stores fragment it further. |
| D4 | Job key = site + job_id | **Honoured** everywhere; the `site` label vs `source` key inconsistency is the running sore. |
| D5 | Don't copy descriptions into the merged file | **Honoured** by `jobs_browse.sqlite`, violated by `jobs_all.sqlite` (which is why it is 2.5 GB). |
| D6 | Store scores and tags with their reasons, recomputed when rules change | **Honoured** by `score.py` (points:reason-id encoding) and `level_rules.json`. |
| D7 | Scheduling via launchd / Task Scheduler plus catch-up on open | **Partly**: Radar has a documented `cron` recipe; Jobs In has due-ness and catch-up semantics but no OS scheduler wiring. |

### 5.5 What is deliberately absent

- No web server exposed beyond `127.0.0.1`; no auth; no multi-user anything.
- No cloud storage, no telemetry, no CDN, no web fonts fetched at runtime (fonts are local files).
- No build step, no dependency manager for the apps (there is no `requirements.txt` anywhere; the only
  record of scraper dependencies is prose).
- No test framework requirement beyond `unittest` (used by `jobs_in/tests`, `apply/tests` and the
  `--selftest` conventions).

---

## 6. Repository anatomy

### 6.1 The root, with sizes `[Measured 18 Dec]`

```
982 MB total
├── 358 MB  site-scraping-scripts-v2 copy/     ← canonical
├── 300 MB  site-scraping-scripts-v2/          ← previous snapshot
├──  43 MB  Technical Work/                    ← saved pages, probes, Bright Network/Milkround captures
├──  17 MB  Old Versions/                      ← pre-merge finders, earlier docs
├── 8.8 MB  arena-briefs/                      ← briefs + raw model outputs
├── 6.8 MB  Site Scrapers - Arena/             ← model-built scrapers (5 variants per site)
├── 2.5 MB  Chapters/                          ← curated Chapter 1–4 pieces
├── 2.0 MB  arena/
├── 452 KB  user_data/                         ← ratings (user.sqlite 36 KB + 14 placeholders)
├── 336 KB  samples/                           ← saved API responses
├── 100 KB  plans/
├──  16 KB  shields/
└── 12 KB   chatgpt delete_files/
```

Tracked files: **4,215** `[Measured 18 Dec]`; the canonical folder alone contributes 1,970.

Root documents are catalogued in `CLAUDE.md` §5 and in Appendix F, with what each is and whether it is
current. The short version: **`README`-grade truth lives in `CLAUDE.md`, `DETAILED_CLAUDE.md`, the copy's
own `README.md`, the folder-level `README.md`/`NOTES.md`/`HANDOVER_*.md` files and `verify/CHECKLIST.md`.
Everything else in the root is history or research.**

### 6.2 Inside the canonical folder

The folder has 63 directories and 1,970 files. Grouped by role:

**A. Shared core (8 files, ~2,000 lines)** — `common.py`, `gov_common.py`, `sources.py`, `live_reload.py`,
`level_rules.py` + `.json`, `key_terms.py`, `browse_terms.py`, `uk_filter.py`. These are imported by almost
everything; a change here is a change everywhere. Treat `common.py` and `gov_common.py` as frozen unless the
task is explicitly about them: every connector depends on their exact behaviour (upsert semantics,
`_unknown_`, CSV columns, the `Run` printing contract).

**B. Pipeline scripts (10 files, ~2,300 lines)** — `build_jobs_all.py`, `dedupe.py`, `merge_sectors.py`,
`build_browse_db.py`, `lifecycle.py`, `browse.py`, `graduate.py`, `shortlist.py`, `dashboard.py`,
`fill_descriptions.py` + `parse_job_page.py`.

**C. Analysis and one-off scripts** — `exact_matches.py`, `company_counts.py`, `make_site_sheets.py`,
`scan_employers.py`, `build_companies_house.py`, `match_companies_house.py`, `browse_terms.py`,
`live_reload.py`, `merge_sectors.py`.

**D. 30 source folders** — see §10. Each has the pattern:

```
<source>/
  <source>.py                 the connector (sometimes several versions)
  <source>.sqlite             placeholder here; live data on the Mac
  <source>_jobs.csv           export of the 8 display columns
  last_full_run.json          {date, site_total} after a complete run (newer connectors only)
  last_run.log                written by the dashboard/Jobs In (git-ignored)
  README.md                   what the folder is; placeholder notes for the DB
  NOTES.md                    scraper mechanics and coverage (gradfind, prosple, jobteaser, giveagradago, milkround)
  open_chrome.command/.bat    real-Chrome launchers where needed
  <variants>                  Arena versions, backups (.bak-before-*), old CSVs, probe scripts
```

**E. Interfaces** — `finders/` (642 files — by far the largest folder, mostly CSS/JS/fonts), `Site Dashboard/`
(34 launchers), `mission_control/`, `jobs_in/`, `gym/`, `radar/`, `dossiers/`, `apply/` (268 files),
`apply_test_v2/` (294 files, the test twin), `apply-v2/` + `apply-exp1/` (older), `apply_lab/` +
`apply_lab_copy/` (experiments), `agentfill/` (an early form-filler experiment with a local proxy),
`relevance/`, `verify/`, `ai/`, `tools/`, `requirements/`.

**F. Data files at the top level** — `jobs_all.csv` (74.7 MB, 224,233 rows), `jobs_unique_sectors - Copy.csv`
(55.9 MB, 204,429 rows), `jobs_unique_sectors_graduate_divided(_trimmed).xlsx` (the owner's manual trimming
workbook), `companies*.xlsx` (four generations of the company list), `dedupe_check.xlsx`,
`brightnetwork.xlsx`, `exact_matches_log.csv` (4 MB), `lifecycle_report.md`, `README.md`,
`HANDOVER_gov_sources.md`, `HANDOVER_policy_sources.md`, and the stray 22.8 MB `43462000` Office file.
`[Measured 18 Dec]`

**G. Documentation-only folders** — `eurobrussels/` (a 47 KB brief + two HTML fixtures, no script),
`public_extra/` (a 26 KB brief + fixtures), `arena_samples/` (11 real saved pages used as fixtures),
`arena-job-scrapers/` (model-built scrapers in two rounds), `arena_handoff/` (a 107 KB brief that specified
the finder/launcher/spec work).

### 6.3 Where the time goes (file sizes)

The three biggest files in the canonical folder are all data, not code: `jobs_all.csv` (74.7 MB),
`jobs_unique_sectors - Copy.csv` (55.9 MB), `jobs_unique_sectors_graduate_divided_trimmed.xlsx` (25 MB).
Of the code, the largest are `apply/desk.py` (2,195 lines), `radar/radarcore.py` (1,721 lines),
`gym/server.py` (1,645 lines), `dashboard.py` (1,460 lines), `apply/fillers/engine.py` (1,140 lines),
`apply/systems.py` (1,084 lines), `dossiers/server.py` (918 lines), `relevance/score.py` (888 lines),
`gradfind/gradfind.py` (811 lines), `gym/generators.py` (811 lines), `prosple/prosple.py` (794 lines),
`verify/verify_site.py` (779 lines), `jobs_in/engine.py` (745 lines). `[Measured 18 Dec]`

Total Python: **523 files / 133,685 lines** `[Measured 18 Dec]`, of which ~4,600 lines are in
`arena-job-scrapers/` (model output kept for reference) and ~6,000 in the four `apply*` twins that are not
the live path.

---

## 7. The data model, in full

### 7.1 The `jobs` table

Created by `common.init_db()`. Identical in every source database.

```sql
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
);
```

Notes that matter operationally:

- `raw_record` is `NOT NULL` and is the site's own document (JSON, JSON-LD, XML string or HTML fragment).
  It is the reason `jobs_all.sqlite` is 2.5 GB: it dominates the size, with `description` second.
- `ensure_seen_columns()` adds `first_seen`/`last_seen` to older databases on first use, so importing an old
  DB never fails. `first_seen` stays NULL for anything stored before tracking began — the code never guesses
  it, and neither should you.
- `is_known()` doubles as a sighting stamp: every connector that calls it while walking a site's list
  therefore refreshes `last_seen` (committed every 100 touches, or on `flush_seen()`), which is exactly what
  `lifecycle.py` needs to detect runs.
- `save_job()` upserts everything except `first_seen` (which is never overwritten) and sets
  `last_seen = today`.
- `export_csv()` writes 8 columns (`job_id, company, title, location, salary, posted_date, closing_date,
  job_url`) in `utf-8-sig`, ordered by rowid (scrape order), via a `.tmp` file and `os.replace` so a partial
  file can never appear.

### 7.2 The supporting tables

| Table | Where | Shape | Meaning |
| --- | --- | --- | --- |
| `api_calls` | every DB | `(source, day, calls)` | quota accounting; read by the dashboard's usage bars |
| `job_order` | newer connectors | `(job_id, pos)` | the ids the site listed at the last **complete** run, in site order; the finder treats absence as closed |
| `runs` | `gov_common` connectors + civilservice | `(started, finished, complete, site_total, seen, new, refreshed, failed, note)` | one row per run |
| `job_tags` | prospects, efinancialcareers | `(job_id, facet, tnr, value)` | facet membership (Prospects) / seniority-country-sector tags (eFC) |
| `job_details` | civilservice | side panel fields | grade, contract type, type of role, business area, working pattern, length of employment, vacancies, closing time, fetched |
| `job_seen` | efinancialcareers | per-job first/last seen | its own tracking, from before `common` did it |
| `connector_closed`, `connector_progress`, `connector_run_seen` | Arena-built connectors (charityjob, jobsac, jobsgopublic, smartrecruiters, workable) | bookkeeping | what the connector believes is closed, pagination progress, run sightings |
| `org_runs` | policy_orgs | per organisation | which orgs ran, how many jobs, failures |
| `gradfind_id_probe` | gradfind | `(id, status)` | remembers 404/410 so the numeric sweep shrinks over runs |
| `employer_runs`, `slug_status` | ats, ats/slug_guess | bookkeeping | which employer slugs were tried and what they returned |
| `scan` | workable/smartrecruiters `employer_scan.sqlite` | bookkeeping | employer discovery progress |

### 7.3 Which database, which key

| Store | Path | Key type | Key format |
| --- | --- | --- | --- |
| Source jobs | `<source>/<source>.sqlite` | source **key** | `('targetjobs', '7334e35b-…')` |
| Stacked snapshot | `jobs_all.sqlite` / `.csv` | both | `site` (label) + `source` (key) + `job_id` |
| Dedupe | `jobs_dedup.sqlite.job_groups` | both | `(source, job_id)` + `site` + `group_id` + `keep` |
| Unique list | `jobs_unique.csv`, `jobs_unique_sectors.csv` | label | `(site, job_id)` |
| Browse DB | `jobs_browse.sqlite.jobs` | label | `(site, job_id)` |
| Scores | `relevance/scores.sqlite.scores` | **key** (`site` column holds the key) | `(site, job_id)` |
| Lifecycle | `lifecycle.sqlite.status` | **label** (`site` column holds the label) | `(site, job_id)` |
| Shortlist | `shortlist.sqlite.shortlist` | label | `(site, job_id)` |
| Ratings | `user_data/user.sqlite` + `user_<site>.sqlite` | label via the finder | id = `"<Label>|<job_id>"` |
| Desk track | `apply/desk.sqlite.track` | **key**, `:`-joined | `"<source key>:<job_id>"`, split at the **first** colon |
| Apply questions | `apply/apply.sqlite` | key:job | `(source, job_id)` + question rows |
| Portals | `apply/portals.sqlite` | key:job | `(key, job_id)` → platform + evidence |
| Lifecycle events | `lifecycle.sqlite.events` | label | `(site, job_id, day, event)` |

**The single most dangerous inconsistency in the codebase is this table.** `scores.sqlite` uses the key in a
column called `site`; `lifecycle.sqlite` uses the label in the same column name; `shortlist` uses the label;
the desk uses `key:job_id`. Every join between two of these must be written deliberately, and the feature
briefs all warn about it ("Note the trap: some use the source `key` (`adzuna`) and some use the `label`
(`Adzuna`)").

### 7.4 Value conventions

- **Unknown text**: `_unknown_` is the canonical marker. Older rows may hold `''` or NULL. Readers treat all
  three as empty (`clean()` in the finders, `known()` in `exact_matches.py`).
- **Dates**: `YYYY-MM-DD`. `_unknown_` when absent. Some sources store human text in `posted_date`
  ("2 days ago"), and Indeed's CSV shows `03/11/2026` — i.e. not every column is ISO in every source, which
  is why `verify_site.py` checks date validity per site.
- **Closing dates** are the most policy-laden field: eFinancialCareers uses `2050-01-01` as "no closing
  date"; Bright Network stores `_unknown_` for its 2,451 "Rolling deadline" jobs and keeps the wording in
  `raw_record`; CV-Library's `validThrough` is always posted+30 days, so it is deliberately not used;
  Milkround always has one (publish-to date).
- **Salary** is free text, often "Competitive", sometimes with suffixes the connectors add:
  `(estimated)` (Adzuna), `(unreliable)`, `(period not stated ...)`. `common.money()` builds
  `£30,000 - £35,000` shapes from numbers.
- **Location** is free text. It can be one city, `"London, ENG, UK"`, a semicolon list of five offices, or a
  multi-country dump from eFinancialCareers. `uk_filter.py` and `finders/jobs` are the only places that try
  to interpret it.

### 7.5 Size, shape and the placeholder policy

The live shapes `[Recorded]` (from the copy's own `README.md` and the handovers):

| File | Live size | Contents |
| --- | --- | --- |
| `companies_house.sqlite` | ~1.1 GB | 5,711,779 companies (name, number, status, SIC codes, town) |
| `jobs_all.sqlite` | ~2.5 GB | 224,165 rows with descriptions + raw records |
| `eFinancialCareers/*.sqlite` | ~941 MB | 70,160 rows, each with a full description |
| `jobs_browse.sqlite` | ~79 MB | 204,362 rows, no descriptions |
| `jobs_dedup.sqlite` | ~32 MB | 224,165 group rows |
| `lifecycle.sqlite` | ~28 MB | 228,116 status rows + runs/events/sites |
| `relevance/scores.sqlite` | ~67 MB | 228,116 scores + 34,816 reason texts |
| `apply/apply.sqlite` | ~4.5 MB | 1,629 jobs, 9,500 questions |
| `apply/portals.sqlite` | ~1.2 MB | 3,164 portals |
| `apply/wordings/wordings.sqlite` | ~5 MB | 6,312 questions, 1,390 collection runs |
| `descriptions_filled.sqlite` | ~78 KB | 21 test rows (8 ok, 10 failed, 3 blocked) |
| `shortlist.sqlite` | ~12 KB | 0 rows in the shipped copy |
| `ai/ai.sqlite` | ~28 KB | 4 cached answers, 3 days of usage |
| `gym/data/gym.sqlite`, `radar/data/radar.sqlite`, `dossiers/dossiers.sqlite` | tens of KB | empty app state |

In this checkout all of the job databases are **20,480-byte placeholders** (empty `jobs` + `api_calls`) and
the app databases carry their real schemas with zero rows, except the apply/question stores above.
`[Measured 18 Dec]`

Why placeholders: GitHub is not for gigabytes, the owner's live files stay on his Mac, and the code is
written so a missing/empty database degrades rather than crashes (the finders print `missing: <path>` and
serve an empty list; Jobs In shows a site as "not found"; the feature apps skip what they cannot read).

---
# Part III — The data pipeline

## 8. Collection: the conventions every connector follows

### 8.1 The contract

A connector is "done" only when all four of these hold (`CONNECTOR_SPECS.md` definition, unchanged since
2 Nov):

1. **Gets everything.** A full run matches the site's own count; a filtered run matches the site's filtered
   count. No silent truncation, no "first N pages".
2. **Stores fully and cleanly.** All fields the site has, `_unknown_` where it has none, ISO dates where
   possible, own database + CSV, site order preserved, stored jobs skipped where the site allows it.
3. **Controllable from its dashboard.** Options exposed, live progress, Stop that ends cleanly, and a run
   that completes without a human.
4. **Documented and verified.** A dated section in `CONNECTOR_SPECS.md` and a spot-check of stored rows
   against the live site.

### 8.2 The output contract

Every connector prints, in the terminal and the log the dashboard tails:

```
<n> matching jobs on <Label>
[1/N] new Graduate Analyst | Example Ltd
[2/N] refreshed Policy Adviser | Sample Org
[3/N] stored Forensic Accountant | Another Ltd
  FAILED advert 12345: HTTP 404
Summary: New jobs saved: 12  Refreshed: 3  Already stored: 401  Failed: 0  Stored in total: 1,422  CSV rows: 1,422  Time: 4.2 min
```

and exits `0` (ok), `1` (some failures / interrupted) or `2` (blocked or quota). `gov_common.Run` implements
this exactly; older connectors hand-roll it and some print only "found N jobs", which the owner has
explicitly complained about — hence the "one line per job" rule.

### 8.3 The options contract

- `--limit N` — a test run; a limited run is **partial** and must never mark a list as complete.
- `--pages`, `--start-page`, `--from-page`/`--to-page` — page windows for resumable runs.
- `--delay` — seconds between requests. **Can only be raised**, never lowered below the script's minimum
  (e.g. CV-Library 8 s, Jobs Go Public 10 s).
- `--all`, `--yes`, `--preview` — skip questions, or read without writing.
- `--force` — re-save jobs already stored (otherwise stored jobs are skipped or only refreshed).
- `--details`, `--details-only`, `--no-details` — separate the expensive per-job page fetches.
- `--uk-only` where the site supports a country filter.

The dashboard/Jobs In always passes a no-questions flag, because on Windows `subprocess.DEVNULL` reports
`isatty() == True` and a question flow would otherwise block forever.

### 8.4 The seven access patterns

Every connector in the tree is one of these; recognising the pattern tells you what to expect:

1. **Official API with a key** — Reed, Adzuna, Jooble, Careerjet, Findwork, SerpApi. Quota-bound; cheap;
   documented.
2. **Public/undocumented JSON or GraphQL service used by the site's own front end** — TARGETjobs (POST
   search), eFinancialCareers (search JSON), Prospects (`/api/jobs`), Give a Grad a Go (`/api/jobs`),
   Prosple (two GraphQL services), NHS Jobs (XML), Workable/SmartRecruiters boards, ATS feeds.
   **This is the best pattern**: fast, complete, no browser.
3. **Embedded state in server-rendered HTML/Next.js** — Milkround and Totaljobs (`__PRELOADED_STATE__`),
   Jobs Go Public (`__NEXT_DATA__`), JobTeaser (streamed RSC). Read the JSON, not the DOM.
4. **HTML + JSON-LD** — StudentJob, CharityJob, Jobs.ac.uk, myjobscotland, GradFind, policy sites. Needs
   `beautifulsoup4`; page-by-page; slower; fragile to redesigns.
5. **Real visible Chrome over CDP** — Bright Network (9222), CV-Library, Milkround, Jooble website, Find a
   Job (9230), JobTeaser (9250), Civil Service (persistent Playwright profile), Totaljobs (`--wait-human`),
   policy/international `chrome_only` (9235). Used when a bot check exists; the human or an auto-click
   clears it and the script drives the tab.
6. **JobSpy / third-party library** — Indeed.
7. **Push, not pull** — UniHub: a script the owner pastes into his own logged-in careers portal posts jobs
   to a local receiver on port 61641.

### 8.5 Failure taxonomy

| Symptom | Meaning | Right response |
| --- | --- | --- |
| HTTP 403 on a plain request | Cloudflare / bot wall | Real Chrome (pattern 5), not more retries |
| HTTP 429 / Cloudflare 1015 | Rate limit | Back off (30/60/90 s, then minutes), save position, resume; exit 2 |
| "Just a moment" / "Quick Check" / Turnstile | Human check | Real Chrome, wait for the human (`wait_check`, 10–15 min) or auto-click |
| Empty JSON / non-JSON reply | Endpoint changed or blocked | Stop with exit 2, do not hammer |
| Fewer results than the site's count | A cap (10,000 / 1,000 / 20 per page) or a filter | Slice by facet (type → sector → location), or raise page size |
| Same page returned twice | Pagination broken / opaque token | Detect "no new ids" and stop |
| Rows with no description | List-only source | Optional `--details` pass, resumable |
| Timing stalls (Milkround) | Site flakiness | 30/60/120 s retries; the owner can run ranges in parallel (advised against: locks) |

---

## 9. The pipeline scripts, one by one

### 9.1 `build_jobs_all.py` — the stack

**Input:** 21 hard-coded `(site label, relative path)` pairs. **Output:** `jobs_all.sqlite` (table
`jobs_all` = `site` + the 12 columns, PK `(source, job_id)`) and `jobs_all.csv` (10 columns, no description
or `raw_record`).

Mechanics that make it trustworthy:

- Each source is opened **read-only** (`file:...?mode=ro`) and copied in batches of 5,000.
- Per-source counts are compared immediately (mismatch is printed and remembered).
- The CSV is written **from the new sqlite**, not from the sources, then counted independently.
- Only if `sqlite rows == csv rows == sum of the sources` does it `os.replace` the `.tmp` files. Otherwise
  it prints "COUNTS DO NOT MATCH; old files kept" and exits 1.

Snapshots: 7 Nov produced 224,165 rows / 2.5 GB. The shipped `jobs_all.csv` has **224,233 data rows**
`[Measured 18 Dec]`.

**Frozen list warning.** The `SOURCES` table predates the Nov government wave and the Dec graduate sources.
It includes Indeed, eFinancialCareers, Employer ATS, SmartRecruiters, CV-Library, Adzuna, Workable,
Milkround, Bright Network, TARGETjobs, Reed, CharityJob, Civil Service, Prospects, UniHub, Jooble (API),
StudentJob, W4MP, LinkedIn, Totaljobs, Jooble (website) — and **not** NHS Jobs, NHS Scotland, Jobs Go Public,
Public bodies, Prosple, GradFind, Give a Grad a Go, Policy organisations, Jobs.ac.uk, myjobscotland,
Gradcracker, JobTeaser, Find a Job, International bodies. Anything downstream (dedupe, sectors, browse,
lifecycle, the sector part of scoring) therefore under-counts the system by roughly 25,000 rows today.

### 9.2 `dedupe.py` — the duplicate map

**Philosophy:** never delete. Give every row a `group_id`, mark one row per group as `keep = 1`, record the
winning site and the reasons. The owner can then look at groups.

**Three rules, applied through a union-find structure:**

| Rule | Match key | Thresholds and guards |
| --- | --- | --- |
| `link` | job_url **or** apply_url after normalisation | host lower-cased, `www.` stripped, path trailing slash stripped, query sorted, `utm_*` and ~22 tracking params (`source`, `ref`, `gh_src`, `lever-source`, `adref`, `fbclid`, `gclid`, `trk`, `sid`, `s`, `v`, `vk`, `referrer`, `midtoken`…) dropped. A link shared by **more than 8 rows** is treated as a landing page and ignored (`MAX_LINK_SHARE = 8`). |
| `cross` | normalised company + title + place, **in different sources** | company: accents stripped, casefolded, `&`→`and`, punctuation removed, leading "the" dropped, legal suffixes (`ltd, limited, plc, llp, inc, corp, gmbh, ag, sa, llc, pte, uk, bv, nv, kgaa, mbh`…) stripped; **and** mapped through the AI-reviewed merge in `companies_merged.xlsx` sheet "Merged - After AI review" when that workbook is present. Title: casefolded, codes like `m/w/f/d` and `gn` removed. Place: first comma part only, `greater/central/city of` dropped, generic values (`uk, england, remote, eng, gb, unknown`) treated as no place at all. |
| `repeat` | same company + title + place **and same source**, with descriptions identical | only when both descriptions are ≥100 chars and their first 300 normalised characters hash the same (`desc_key`). Otherwise not grouped — the same pub job at five branches must not collapse. |

**Deliberately not used as a key:** closing date. 136 k of 224 k rows have none, and eFinancialCareers uses
`2050-01-01`, so it would merge unrelated jobs.

**Winner selection:** `RANK` (lower wins) then longest description, then row order:

```
1  Employer ATS, SmartRecruiters, Workable         (employer feeds)
2  Reed
3  TARGETjobs, Bright Network, Milkround, Prospects, UniHub, StudentJob, CharityJob,
   Civil Service Jobs, W4MP, Totaljobs              (graduate boards / specialist)
4  Indeed, eFinancialCareers, CV-Library, LinkedIn  (general boards)
5  Jooble (website)
6  Jooble (API)
7  Adzuna
```

**Outputs:**

- `jobs_dedup.sqlite` → `job_groups(site, source, job_id, group_id, group_size, keep, reasons,
  winner_site, winner_job_id)`; `group_id = "G" + sha1(source|job_id of winner)[:10]`.
- `jobs_unique.csv` (9 columns) — the kept rows.
- `dedupe_check.xlsx` — 60 random groups per rule, with KEEP/drop marked so a human can eyeball it.
- Console: groups with ≥2 jobs, extra copies by rule, dropped per site, group-size histogram.

**Result on 7 Nov data:** 224,165 → 204,362 kept; 19,803 extra copies (8.8 %); by rule 14,882
link/cross and 4,921 same-site repeats `[Recorded 8–9 Nov]`. The earlier `exact_matches.py` analysis (5,261
groups, 18,534 rows, only 96 cross-source, 33 % of cross-source groups sharing a location) is why location
was added to the key and why same-source merging requires identical descriptions.

### 9.3 `merge_sectors.py` — company sectors onto jobs

Reads `../Company_Names_By_Source_Divided_v3.xlsx`, sheet `Companies`, columns `Sector`, `Sub-sector`,
`How Sorted`, `Confidence`, keyed on the lower-cased company name. Writes
`jobs_unique_sectors.csv` = `jobs_unique.csv` + 4 columns, and prints coverage plus a per-sector count.

Coverage on the 9 Nov file: 192,860 of 204,362 unique jobs (**94.4 %**) had a sector label; 6,811 company
names were still unsorted `[Recorded]`. The label means "the company has a sector label", not "the label is
right" — the owner's own spot-check of the top 1,000 names via the Companies House route found 263 wrong
labels (111 in the top 300), and the scorer's own report notes Carlyle labelled "Retail & Wholesale".

Where the sectors came from, in order (all 8–9 Nov):

1. Keyword rules over ~35 sector words.
2. The Companies House bulk file (`companies_house.sqlite`, 5.7 M rows, SIC codes) via
   `build_companies_house.py` + `match_companies_house.py` — 7,684 names sorted.
3. Human/AI judgement for ~3,000 prominent names (`Top_*_Sector_Judgement.xlsx`,
   `Companies_Classified_1000.xlsx`).
4. A verification pass over the top 1,000.

Unapproved sectors that exist in the file: Retail & Wholesale, Manufacturing, Media & Arts. Accountancy was
deliberately left inside Finance.

### 9.4 `build_browse_db.py` — the browsable table

`jobs_unique_sectors.csv` → `jobs_browse.sqlite`:

```sql
CREATE TABLE jobs(site, job_id, company, title, location, salary, posted_date, closing_date,
                  job_url, sector, sub_sector, sector_block);
CREATE INDEX ix_site_block ON jobs(site, sector_block);
CREATE INDEX ix_block ON jobs(sector_block);
```

`sector_block` collapses a multi-sector label (`"Recruitment / Finance"`) into `"Multiple sectors"`, and an
empty label into `"No sector"`, so a sector dropdown has one clean value per row. It then imports
`uk_filter` and adds the `uk` column + `ix_uk`.

### 9.5 `uk_filter.py` — the UK label, algorithm in full

Purpose: one rule set for every site, from the **location text only**, with a learning step so bare place
names can be placed without a gazetteer.

```
segments(loc)      split on ; | and newlines
parts_of(seg)      split on commas, " & ", " / "
explicit(seg)      "uk"      if a UK word (uk, u.k., united kingdom, great britain, gb, england, scotland,
                             wales, northern ireland, eng, sct, wls, nir, britain) or a FULL postcode appears
                   "foreign" if a foreign country word appears in the LAST comma part
                   None      otherwise
learn(locations)   for each explicitly-labelled segment of ≤3 parts, count each cleaned place as uk/foreign
known(place)       uk if ≥75 % of ≥2 rows say uk; foreign if ≥75 % say foreign; else unknown
part_label(part)   try the whole cleaned name, then successively its last words ("right formula london" →
                   "london"), pick the most common known answer
segment_label(seg) explicit uk → uk; explicit foreign with ≤3 parts → foreign; else any part uk → uk;
                   else foreign stays foreign; else all parts foreign → foreign; else a single word that appears
                   in ≥50 rows and is ≥98 % UK in the data → uk ("London" in free text); else None
classify(loc)      UK if any segment is uk; Not UK if every segment is foreign; else Unclear
```

Extras: `CITY_FOREIGN = {singapore, hong kong, dubai, abu dhabi, monaco, macau, doha, tokyo, shanghai,
beijing}`; a bare half-postcode pattern (`HX1`, `M14DZ`, `EC3M 6BL`); the labels are written via a temporary
`uk_map` table so a whole column is updated in one statement, then indexed.

Results on 9 Nov `[Recorded]`: UK 144,715 / Not UK 57,191 / Unclear 2,456. Known errors the owner found
himself: Bedminster (should be UK), "Oxford OH" (US, read as UK). The All Jobs page fixes eight of these with
an explicit `UK_TOWNS` set. Anything with only "Remote", a blank or "UK" lands in **Unclear** — by design,
because that is honest.

### 9.6 `level_rules.py` + `level_rules.json` — title labels

Rules live in JSON so the owner can edit them in the browse page:

```json
{"labels": {
  "Graduate":   {"terms": ["grad", "grads", "graduat*"], "never": []},
  "Junior":     {"terms": ["junior", "juniors", "jr", "jnr"]},
  "Internship": {"terms": ["intern", "interns", "internship*"]},
  "Placement":  {"terms": ["placement*", "year in industry"]},
  "Trainee":    {"terms": ["trainee*"]},
  "Apprentice": {"terms": ["apprentic*"]},
  "Early careers": {"terms": ["entry level", "early career*", "early talent", "school leaver*", "undergrad*"]},
  "Spring / summer / insight": {"terms": ["spring week", "summer analyst", "summer intern*",
                                          "insight week", "insight programme"]},
  "Experienced": {"kind": "exclude", "terms": ["senior", "snr", "sr", "principal", "vice president", "vp",
                                               "chief", "mid-level", "head of", "director", "experienced"]}
}}
```

Term semantics: whole words; a trailing `*` means "any ending"; a space matches a space or a hyphen
("entry level" also matches "entry-level"); `never` terms veto a label; a title can carry several labels;
**nothing is stored per job** — labels are recomputed on every query, so editing a rule changes every job
immediately. `kind` splits labels into `early` (shown in the Level box) and `exclude` (hidden with the Hide
box). `browse.py` registers `has_label` as a SQLite function (`lvmatch`) so filters run in SQL.

Counts on 9–10 Nov `[Recorded]`: 24,238 jobs had at least one early label (19,877 of them UK); hiding
Experienced left 103,578 of 126,259 UK+unclear unlabelled jobs.

### 9.7 `browse.py` + `browse_terms.py` + `key_terms.py` — the term explorer

The legacy browse page is the most sophisticated filtering UI in the project, and it is worth understanding
because the All Jobs page is a simplification of it.

- **Three term sources** shown as clickable tables:
  1. **Learned terms** — the most common words/phrases in the titles *in the current view*, with plural
     folding (`grads→graduate`), prefix folding (`financ*→finance`, `apprentic*→apprentice`), stop words
     removed, and words that appear in ≥100 location strings removed as place noise.
  2. **Fixed level/type terms** (`graduate, internship, placement, trainee, apprentice, scheme, programme,
     entry level, junior, assistant, analyst`).
  3. **Fixed field terms** (`finance, investment, banking, accounting, policy, politics, public sector,
     research, engineer, engineering, software, data, legal, marketing, sales, consulting, healthcare,
     teaching, construction`).
  Plus **term pairs** (e.g. "graduate + analyst") counted as combinations.
- **Clicking** a term adds an OR condition; clicking several pairs adds OR-of-ANDs.
- **Exclude / Keep anyway** boxes: exclude removes titles matching any term, unless they also match a
  keep-anyway term. Options come from the field list + view terms + previously typed values
  (`accept_new_options=True`).
- **Counts are jobs, a job counts once per term, titles only, whole words** ("internal" is not "intern").
- **Level label box**: multi-select of early labels + a "(no label)" option; **Hide** box for exclusion
  labels; a label editor (create/rename/delete, kind, terms, never-terms, preview against the current view
  with a match percentage and 30 random matching titles, and a "random unlabelled titles" button to find
  gaps in the rules).
- **Saving**: a `Save` checkbox per row writes to `shortlist.sqlite`; the editor's widget key includes a hash
  of the saved set so a fresh editor appears after every save (otherwise Streamlit replays old ticks).
- **Shortlist view**: notes edited in place (saved immediately), untick Keep to remove, status column from
  `lifecycle.sqlite`, export to `.xlsx` (or `.csv` without openpyxl).

### 9.8 `graduate.py` — the graduate page

A deliberately blunt rule: a job is "graduate" if its **title** matches `grad|grads|graduat*` (whole words,
lower-case), **or** it comes from `INCLUDE_SITES = {Bright Network, UniHub}` — because the owner decided
every job from those two boards is a graduate job (9 Nov). Postgraduate/undergraduate titles are excluded
and counted separately at the top (`OTHER_RE = \b(post|under)[\s\-]?grad\w*`).

On 10 Nov this gave 10,401 title matches + 2,364 Bright Network + 372 UniHub = 13,137 `[Recorded]`. A later
titles-only review of the 1,843 TARGETjobs + Prospects jobs *not* on the page found ~92 % were early-career
(1,503 already carried another label), and the recommendation — add both sites in full — was never applied.

### 9.9 `shortlist.py` — the saved list

A tiny, dependency-free store used by `browse.py`, `graduate.py` and the finders' save buttons.

- Table `shortlist(site, job_id, title, company, location, salary, closing_date, job_url, sector, saved_at,
  note, PRIMARY KEY(site, job_id))`, **label**-keyed.
- Details are copied in at save time, so rebuilding `jobs_browse.sqlite` cannot empty the shortlist. Re-saving
  refreshes the details but keeps `saved_at` and `note`.
- Status is never stored: it is read live from `lifecycle.sqlite` (`status`, `reason`), falling back to
  "not tracked".
- Export: 13 display columns, `.xlsx` when openpyxl exists else `.csv` in `utf-8-sig`; `to_bytes()` for a
  download button builds it in a temp dir and deletes it.
- `python shortlist.py selftest` passes here with the CSV fallback `[Measured 18 Dec]`.

### 9.10 `lifecycle.py` — open, missing, stale, closed, unknown

The most conceptually interesting script in the pipeline, and the one most likely to mislead if read
casually.

**What it reads:** 25 source databases, read-only, plus side evidence:

| Evidence | Where | Meaning |
| --- | --- | --- |
| `first_seen`/`last_seen` | any `jobs` table | the generic sightings written by `common` |
| `job_order` | Prospects, gov connectors | the site's list at its last complete run |
| `last_full_run.json` | TARGETjobs, Milkround, gov connectors | the date of the last complete run and the site's count then |
| job-page 410s | Milkround `raw_record.detail.gone` | the site said the advert is gone |
| `connector_closed` | CharityJob, Jobs.ac.uk, Jobs Go Public, SmartRecruiters | connector-specific closure table |

**Run detection.** A "run" is the newest `last_seen` date in a source. It is **complete** if it saw ≥70 % of
the median of earlier complete runs. On the first ever run, the bar is 70 % of the jobs whose closing date
has not passed. That is what stops a `--limit 5` test or a blocked run from closing jobs.

**Status rules, in order** (first match wins):

1. In the site's `gone` evidence → **closed** (with the site's reason and date).
2. Closing date < today → **closed** ("closing date X has passed", with a note if the site still listed it).
3. A full-list date exists:
   - not in the list → **closed** ("not in the site's full list on D");
   - in the list and the list is ≤7 days old → **open**;
   - in the list but older than 7 days → **stale**.
4. Job page evidence says open → **open**.
5. `last_seen` = the latest run day: within 7 days → **open**; older → **stale**.
6. No complete run recorded → **unknown**.
7. Complete-feed source, missed ≥2 complete runs → **closed** ("missing from N complete runs").
8. Complete-feed source, missed 1 → **missing**.
9. Otherwise → **stale** ("not seen in the latest run").

**Bookkeeping:** `status` rows are replaced per site each run (with `closed_on` set once and never moved),
`events` get `new` / `closed` / `reopened`, `runs` gets one row per detected run, `sites` gets a per-site
summary, and `lifecycle_report.md` is regenerated with a per-site table, a "how sure we are" paragraph per
source, a cross-check against the finders' own "open" counts, and a list of databases deliberately not read.

**Statuses on 24 Nov** `[Recorded]`: 228,116 rows total → open 8,722, missing 0, stale 69,702, closed
10,954, unknown 138,738. The distribution is honest rather than useful: most sources had never stamped
sightings, so they are "unknown". The report says so per source ("Indeed: not known: no tracked runs and no
closing dates").

**Cross-checks that passed** `[Recorded]`: Prospects 656 = finder, TARGETjobs 3,736 = finder, Milkround 3,152 =
finder; Bright Network (3,489 vs 963) and UniHub (560 vs 215) differ without contradiction, because the
finder shows every job whose closing date has not passed while the tracker calls unseen ones stale/unknown.

### 9.11 `dashboard.py` — the legacy control room

1,460 lines of Streamlit. Worth knowing because some sources still only have this UI:

- `sources.py` drives the sidebar; `render_connector_page(key)` covers Workable, SmartRecruiters,
  myjobscotland, Jobs.ac.uk, CharityJob, Jobs Go Public, TARGETjobs, Bright Network, CV-Library,
  eFinancialCareers, Milkround, UniHub, StudentJob, W4MP.
- Bespoke pages: **Totaljobs** (keyword, location, pages / first N / everything, details, force,
  `--wait-human 180`), **Employer ATS** (sector filter, slug scans), **API sources** (Reed/Adzuna/Jooble and
  the older Careerjet/Findwork/SerpApi), **Prospects** (live vs archived, facet pickers via
  `sector_picker`, tag refresh), **Civil Service** (Quick "new only" vs Full, type-of-role counts).
- Runs start with `start_source_run(key, args)`: `python -u <script>` in the source folder,
  `PYTHONIOENCODING=utf-8`, `stdin=DEVNULL`, output to `last_run.log`. The live panel is a
  `st.fragment(run_every=2)` that tails 80 lines, parses the last `[n/N]` into a progress bar, and offers a
  Stop that sends SIGTERM. `_pid_alive` uses `ctypes`/`OpenProcess` on Windows because `os.kill(pid, 0)`
  kills Streamlit itself.
- `USAGE_RULES` prints quota bars by reading `api_calls`: Reed 1,000/day, Jooble 500 lifetime, SerpApi 250/
  month, Adzuna/Careerjet/Findwork "no published limit", Prospects runs/day without a key.
- Two known cosmetic/structural warts: a temporary "Shortcuts" sidebar block, and a duplicate-key artefact
  when the Reed page draws during import in headless tests.

---
## 10. Every source, one by one

**How to read this section.** For each source: what it is, how the code reads it, the command-line surface,
the recorded numbers (always dated), what makes it awkward, and whether it is registered / has a finder /
appears in the merged snapshots. "Registered" means an entry in `sources.py` (28 entries). "Finder" is the
port. "In `jobs_all`" refers to `build_jobs_all.py`'s frozen list (§9.1).

The order follows usefulness rather than alphabet: the big four aggregators, the graduate boards, the
government/public wave, the specialist and political boards, then the awkward ones.

---

### 10.1 Indeed (`indeed/`)

- **Scale:** 75,995 rows `[Recorded 7 Nov]` — the largest single source, and the least reliable to refresh.
- **Mechanism:** `indeed.py` uses **`python-jobspy` 1.4.1**, which talks to Indeed's own mobile app GraphQL
  endpoint (`apis.indeed.com/graphql`). Plain requests to `uk.indeed.com` get Cloudflare 403; JobSpy does
  not. The script patches a private JobSpy method, so **a JobSpy upgrade can break it silently**.
- **Options:** positional `keywords` (comma-separated, blank = everything in the location), `--location`,
  `--radius`, `--job-type` (repeatable), `--limit` (default 1000), `--days`, `--sweep N`, `--remote`,
  `--preview`, `--yes`. There is also an interactive question screen.
- **The `--sweep N` idea:** read everything posted in the last N days by splitting time into windows; halve
  any window that comes back at the cap, down to one hour; split a full one-hour window by job type with a
  warning. It saves as it goes, so an interrupted sweep is not lost.
- **The 7 Nov run:** `--sweep 120` with location "London, UK" and Indeed's default **50-mile radius** (so
  Cambridge, Reading, Milton Keynes, Colchester are in), no keyword → 75,963 unique jobs with full
  descriptions in 332 requests over 27 minutes, no blocks, no full windows. A coverage check of 10
  independent London keyword searches restricted to the same 120 days found 1,965 jobs, of which 1,904 were
  already in the sweep = **96.9 %** (the 61 misses were not separated into newer/reposted/true misses).
- **Data shape:** 36,256 rows say "London, ENG, UK"; posted dates 2026-02-19 → 2026-11-07; 41,311 have a
  salary; **0 have a closing date**; 62,341 have an apply URL different from the job URL. The CSV in this
  tree shows `posted_date` as `03/11/2026`, i.e. non-ISO.
- **Awkward:** not registered; no finder; no daily "last day only" mode; no spec section; the sweep is not in
  the question flow; radius and regions undecided. Because run times are short, this is the cheapest big
  source to refresh — but it is also the one whose data ages worst (no closing dates).
- **Registered:** no. **Finder:** none. **In `jobs_all`:** yes.

### 10.2 eFinancialCareers (`efinancialcareers/`)

- **Scale:** 70,160 rows `[Recorded 6 Nov]`, ~941 MB live.
- **Mechanism:** the site's own public JSON search service — the same payload the job list loads. No login,
  no cookies, no key, plain `requests`.
- **Scopes:** `--scope graduate` (default) fetches the three seniority levels Intern/Graduate, Junior and
  Analyst as separate series (worldwide, ~8,480 jobs) so each job keeps its seniority tag. `--scope all`
  (~70 k) runs the graduate series first, then everything else, slicing by job type → region → country →
  seniority to stay under the site's **10,000 results per search** cap, deduping by id and comparing the
  final total with the site's own.
- **Options:** `--levels`, `--pages`, `--limit`, `--delay` (minimum 2), `--preview`. Exit 2 on 403/429/503 or
  a non-JSON reply, with no retry (by design — a block means stop).
- **Data shape:** worldwide. US 17,861, **UK 11,762**, Germany 10,067, France 9,167, India 3,036, 61
  countries. Seniority tags: ASSOCIATE_MID_LEVEL 13,796, AVP_SENIOR 6,670, Intern/Graduate 4,586, Analyst
  3,016, Junior 1,185. Descriptions come in the list payload (no detail pass). `closing_date` is often
  `2050-01-01` = "none". Its own `job_tags` and `job_seen` tables hold 326,667 tags and 70,160 sightings.
- **Awkward:** mostly non-UK (17 % UK), last full run 6 Nov, never verified against the site, no spec
  section (spec 17 exists but was written later and needs checking). The finder (7511) is live.
- **Registered:** yes. **Finder:** 7511. **In `jobs_all`:** yes.

### 10.3 Employer ATS (`ats/`)

- **Scale:** 21,179 rows `[Recorded 1 Nov]`, ~4.7 MB CSV.
- **Mechanism:** public feeds — Greenhouse, Lever, Ashby, Workable, SmartRecruiters, and Workday
  (`POST {tenant}.wdN.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs` with UK facet filters). One GET per
  employer slug for the simple platforms; Workday needs the CXS API and a UK facet that sometimes lists a
  country but matches 0 jobs.
- **Slug discovery:** `scan_employers.py` (Common Crawl candidates, resumable, exit 2 on block) and
  `harvest.py` (find Workday sites inside other sources' job links — 84 sites, 80 with UK jobs). The base
  list is the old DeepSeek `companies.db` with ~18.9 k slugs.
- **Bulk scan results:** Ashby 605 UK jobs / 4,339 boards, Greenhouse 989 / 11,782, Lever 272 / 2,042,
  Workday 80 sites / 3,973 → ~1,937 employers, ~20,950 rows with descriptions. About a third of boards are
  dead, ~5 % of jobs are UK, few are junior.
- **Awkward:** this is the one source whose `job_id` shape depends on the platform
  (`greenhouse:acme:4940752101`), which is why every key-splitting routine must split at the first colon.
  The 21,179 number confused the owner once ("I have no idea what that number means") — it is *UK jobs from
  the employers in the slug list*, not a platform total.
- **Registered:** yes (`ats`). **Finder:** none of its own (the dashboard has an Employer ATS page).
  **In `jobs_all`:** yes.

### 10.4 SmartRecruiters (`smartrecruiters/`)

- **Scale:** 10,335 rows `[Recorded 3 Nov]`; the scan found 229 employers with 17,192 UK jobs.
- **Mechanism:** Arena-built connector (GPT 6.1 Terra Max) over the public boards API, plus
  `scan_employers.py`. `--uk-only` adds `&country=gb`; `--company`, `--companies-file`, `--pages`, `--limit`,
  `--delay`, `--demo`, `--selftest`.
- **The salary bug:** the first full run silently dropped ~30 employers (Home Instead Care 2,570, City County
  Healthcare 1,372, WSH Group 841, Accor 359, Primark, Entain, Securitas) because their salary text was
  unparseable. Fixed 3 Nov (backup `.bak-before-salary-fix`): unreadable salary is stored as unknown and the
  job is kept. That fix is why stored rows (10,335) are below the scan count.
- **Awkward:** full re-run never done (~3 hours if details are refetched, ~7,000 requests if stored jobs are
  skipped — skipping was never implemented). Results are sorted by employer job count, so Greene King (4,021)
  comes first.
- **Registered:** yes. **Finder:** none (dashboard page). **In `jobs_all`:** yes.

### 10.5 Workable (`workable/`)

- **Scale:** 6,280 rows `[Recorded 6 Nov]`, site said 10,266.
- **Mechanism:** public boards API. Three modes: per-employer (`--slug`, `--companies-file`), filtered
  (`--uk-only` → `location:[{countryCode:'GB'}]`), and **`--all-uk`** — Workable's cross-employer job board
  (`https://jobs.workable.com/api/v1/jobs?location=United+Kingdom&limit=20`), which refuses `limit > 20` and
  pages with an opaque `nextPageToken`.
- **Extras:** `fix_mojibake()` repairs double-encoded `Â£`; position saving (`all_uk_resume.json`,
  `--restart`) was added after the 429.
- **The 6 Nov run:** 6,260 new, then **HTTP 429 at page 313 of 514**. The token is an opaque bookmark
  (score, two timestamps, last job id), so a run cannot be forged to start at page 313; the resume file
  makes the next run re-read pages 1–313 (~10 min at 2 s) and continue.
- **Awkward:** employer scan stopped at 118 of ~3,504 candidates; `sources.py` status is stale; the Workable
  *wordings* collector later hit the same wall (429 after 20 of 898 employers, 13 Dec).
- **Registered:** yes. **Finder:** none. **In `jobs_all`:** yes.

### 10.6 Milkround (`milkround/`)

- **Scale:** 5,856 rows `[Recorded 4 Dec]`, 5,758 in the lifecycle report `[Recorded 24 Nov]`.
- **Mechanism:** StepStone family (same group as Totaljobs, same job ids). From inside one Chrome tab
  (`open_chrome.command`, CDP 9223) the script fetches `/jobs/permanent?page=N` and reads
  `__PRELOADED_STATE__`: ~25 jobs/page with title, company, location, salary, posted date, publish-to date,
  URL, id, snippet. Full descriptions and exact dates come from the job page's `JobPosting` JSON-LD.
  `milkround_full.py` is the bulk/detail variant; `milkround.py` is the original.
- **Options:** `--term` (default permanent), `--pages`, `--from-page`, `--to-page`, `--limit`, `--delay`
  (default 2), `--detail-delay`, `--details-only`, `--no-details`, `--preview`.
- **Awkward:** the site **stalls intermittently** — page 5 failed in both the script and the owner's own
  browser and appeared ~30 s later; retries wait 30/60/120 s. Needs a UK address. Three parallel ranges are
  possible but advised against (more stalls, SQLite locking). Every row has a closing date (publish-to), and
  salary is known for ~98 %.
- **Registered:** yes. **Finder:** 7510. **In `jobs_all`:** yes.

### 10.7 TARGETjobs (`targetjobs/`)

- **Scale:** 5,650 rows `[Recorded 4 Dec]`; the verified full run was **3,767 = the site's 3,767**
  `[Recorded 23 Nov]` (3,883 in November on a different day).
- **Mechanism:** the site's own search service —
  `POST https://targetjobs.co.uk/ext/svc/inferno-search-service-1-0/search`, JSON, no cookies, up to 1,000
  listings per request (5,000 was tested). `FIELDS` must include `url` (not `path`). Filters are
  `conditionGroup` groups tagged `facet:<field>`, and facets return live counts.
- **Sorts:** default `[free_job asc, random_1000 asc]` (randomised), `relevant`
  (`search_api_relevance desc`), `latest` (`publish_date desc`, not `last_published`), `ending`
  (`application_deadline_date asc`). The three promoted jobs pinned on the site are not returned.
- **Options:** `--sector`, `--role-type`, `--location`, `--employer`, `--sort`, `--limit`, `--pages`,
  `--page-size`, `--delay`, `--preview`, `--list-results`. A question flow runs only with no arguments in a
  real terminal (there is no `--all`; the dashboard passes `--sort`).
- **Data:** `uuid` is the stable key; **`applicationEmail` is never stored** (personal data rule). ~49 % are
  scraped copies from other boards (not flagged). `posted_date` is usually blank.
- **Awkward:** the API is generous, so this is the cheapest full refresh for a big graduate board — but the
  site's numbers drift daily, so "matches the site" only means "matches at the time of the run".
- **Registered:** yes. **Finder:** 7509. **In `jobs_all`:** yes.

### 10.8 Bright Network (`brightnetwork/`)

- **Scale:** 4,854 rows `[Recorded 4 Dec]`; 4,003 at the verified list step (99.5 % of 4,006).
- **Mechanism:** **real visible Chrome** on CDP **9222** (its own profile). The list is server-rendered HTML
  with 10 jobs per page, and **an offset of 1,000 or more returns HTTP 400 "Oops"** (990 works, 1,000 fails),
  so searches above 1,000 are split by job type → sector → sub-sector → location, deduped by id and gap-filled
  with other sorts. Details come from `JobPosting` JSON-LD plus an info panel stored in
  `raw_record.detail.panel`.
- **Files:** `brightnetwork_dom.py` is the **live** scraper (34,932 bytes); `brightnetwork.py` is the original
  (32,877) and must not be edited; `brightnetwork_dom.py.bak-before-17dec-redesign` marks the 17 Dec
  redesign; `brightnetwork_logos.py` fetches employer logos; `build_apply_links.py` +
  `brightnetwork_apply_links.csv` (1.3 MB) map the apply route; `safari_trace_apply_links.py` is a probe;
  `brightnetwork_apply_links.sync-conflict-*.csv` is a Syncthing artefact.
- **Options:** `--all`, `--keyword`, `--job-type`, `--sector`, `--subsector`, `--location`, `--employer`,
  `--language`, `--sort` (relevant/recent/deadline), `--pages`, `--limit`, `--delay` (min 1.5), `--plan`,
  `--no-details`, `--details-only`, `--auto-click`, `--launch`, `--newest`.
- **Data quality:** 2,451 jobs say "Rolling deadline" and are stored as `_unknown_` closing dates; 502 have
  no company; 3,971 have no posted date; descriptions were fetched for only ~30–32 at the time of writing.
  The apply link logged out is a sign-up form; logged in it goes via `/interstitial?type=job_apply&job_id=…`.
- **Awkward:** this is the one source that genuinely needs a human or an auto-click, and the one whose
  scraper the owner has said not to touch. The finder (7505) is bespoke because the data route differs.
- **Registered:** yes. **Finder:** 7505. **In `jobs_all`:** yes.

### 10.9 Prosple (`prosple/`)

- **Scale:** 3,835 stored, **3,579 live** `[Recorded 9 Dec]`; 34 minutes.
- **Mechanism:** no HTML, no browser. The site is a Next.js front end over **two public GraphQL services**:
  the search gateway (`https://prosple-gw.global.ssl.fastly.net/internal`,
  `opportunitiesSearch(parameters:…)`) and the content API
  (`https://prosple-content-api.global.ssl.fastly.net/graphql`, `nodeQuery`, 40 descriptions per request).
  The HTML pages themselves sit behind a Cloudflare check; the APIs do not.
- **Coverage trick:** search stops counting at 10,000, so the read is split into 34 searches (newest-first,
  then each of 27 industry sectors, then the small opportunity types), deduped by the site's own id. On
  9 Dec the read found **53,991 unique jobs against the site's own per-type count of 53,989** — full coverage.
- **The UK keep rule (fixed 9 Dec):** keep a job if (a) its employer or job page is in uk.prosple.com's own
  sitemap (2,193 employers, 30,502 job pages across 18 sitemaps), **or** (b) any location part is UK /
  geoAddress country is England/Scotland/Wales/NI, **or**, for a job with no location at all, its remote
  countries include the UK. Reason: uk.prosple.com renders UK jobs owned by other country sites that are
  absent from the UK sitemap (e.g. id 482121 "Internships in London, UK"); the 9 Dec run kept **236** such
  jobs.
- **Options:** `--details`, `--worldwide`.
- **Awkward:** pays off well per hour; `sources.py` says "3,579 live jobs listed; 3,835 stored". The database
  was renamed from `prosple_jobs.sqlite` to `prosple.sqlite` on 9 Dec (same file, renamed).
- **Registered:** yes. **Finder:** 7527. **In `jobs_all`:** no.

### 10.10 Reed (`reed/`)

- **Scale:** 3,610 rows `[Recorded 4 Nov]`; the DB prunes past-closing-date jobs, so the CSV can be larger.
- **Mechanism:** official API, key as basic-auth username. 100 per call; **1,000 calls/day**; the script stops
  50 short and exits 2. Search returns no full description or salary unit, so **one detail call per job** is
  needed; only stored jobs without a description get one.
- **Options:** `--keywords`, `--graduate`, `--direct`, `--location`, `--distance`, `--pages` (0 = all),
  `--details N`, `--details-only N`.
- **Data:** many near-duplicate recruiter adverts; `externalUrl == jobUrl` always; dates `DD/MM/YYYY` are
  normalised; logins/logo images come from `resources.reed.co.uk/profileimages/logos/thumbs/Logo_<id>.png`
  (the finder caches them per day).
- **Awkward:** the description backlog is the classic way to burn quota: ~900 calls/day buys ~900
  descriptions. The last recorded log ended in `ConnectionError: Remote end closed connection`.
- **Registered:** yes. **Finder:** none (dashboard page). **In `jobs_all`:** yes.

### 10.11 Adzuna (`adzuna/`), Jooble (`jooble/`), Careerjet, Findwork, SerpApi

- **Adzuna:** official API (`app_id` + `app_key`); 50/page; ~5,000 distinct results per search (later pages
  repeat, so the script stops at the first page that adds nothing). Options: `--category` (30 tags),
  `--where`, `--max-days-old`, `--max-calls`, `--salary-min`, `--sort`, `--full-time`, `--permanent`,
  `--list-categories`, `--pages`, `--keywords`. Salaries are flagged `(estimated)`. 7,312 rows `[Recorded
  4 Nov]`; calls used 1 + 213 + 45 in October–November. The `graduate-jobs` category alone stored 5,000.
- **Jooble API:** `POST` with the key in the URL; **500 calls lifetime** (reserve 50); 50/page; options
  `--pages`, `--per-page`, `--radius`, `--salary`, `--where`. 445 rows, descriptions are snippets. An old
  `.env` key got 403 and was presumably regenerated.
- **Jooble website:** `jooble_site.py` — CDP Chrome 9223, 40 jobs/page (`?p=N`), reads card id/title/salary/
  snippet/company/location/posted text and `/away/<id>` links (stored, never opened). Source name
  `joobleweb`, own DB/CSV. 15 rows, test only, not registered. Its docstring still says it "never clicks the
  check", which predates the owner's stance.
- **Careerjet / Findwork / SerpApi:** old 31 Oct scripts with data only in the legacy shared DB (40 / 277 /
  10 rows). Careerjet needs a publisher site (skipped); Findwork is mostly tech/remote; SerpApi's free tier is
  250 searches/month. Low priority, never rebuilt.

### 10.12 Civil Service Jobs (`civilservice/`)

- **Scale:** 2,275 rows `[Recorded 10 Dec]`; the original verified scrape was 1,333 (the site showed ~1,341).
- **Mechanism:** plain requests hit a **"Quick Check Needed"** page, so the script drives a visible Chrome via
  a **Playwright persistent profile** (`civilservice/chrome_profile`) and waits for the human. Listing: an
  empty search `POST esearch.cgi` → 54 pages × 25. Result links carry a session SID; the stable URL is
  `jobs.cgi?jcode={jcode}` (10/10 verified). Details are read for every job: descriptions 4,583–36,627
  characters plus a `job_details` side panel (grade, contract type, type of role, business area, working
  pattern, length of employment, vacancies, closing time).
- **Options:** `--pages`, `--limit`, `--delay`, `--no-details`, `--details-only`, `--new-only`.
  `--new-only` sorts by "most recent" and reads until a page has nothing new.
- **Awkward, in order of danger:**
  1. **It deletes rows** believed closed (`DELETE FROM jobs ...` at line 237) after a complete full run.
     This is the only delete in the codebase and it contradicts the core rule. Run it with `--pages 9999`
     (the finder's Update does this) or `--limit`, never a bare full run.
  2. It **crashed part way** on 10 Dec (pages 21 and 27 of 47) and the finder's Update timed out on the Next
     click.
  3. Expiry is by **closing time, not day**, so jobs vanish at different moments on the same date.
  4. One process per persistent profile: a second script cannot use the same Chrome.
- **Data:** 73 "Type of role" values summing to 2,167 against 1,342 jobs (multi-tagging), saved in
  `type_of_role_counts.csv`; top roles Operational Delivery 348, Other 290, Digital 172, IT 112, Admin 108,
  Project Delivery 81, Science 76, Policy 68. Closing dates 2026-11-02 → 2027-04-30.
- **Registered:** yes. **Finder:** 7529 (added 10 Dec). **In `jobs_all`:** yes.

### 10.13 NHS Jobs (`nhsjobs/`)

- **Scale:** **11,884 = the site's 11,884** `[Recorded 25 Nov]`; list takes 1.1 minutes.
- **Mechanism:** the bulk route found on 25 Nov — `GET https://www.jobs.nhs.uk/api/v1/search_xml?limit=100&page=N`
  returns XML with `<totalResults>`, `<totalPages>` and up to 100 `<vacancyDetails>` per page (id, reference,
  title, 150-char teaser, employer, type, salary, closeDate, postDate, url, locations). `limit` above 100 is
  capped at 100. The whole list is ~120 requests.
- **Descriptions:** optional `--details` opens `https://www.jobs.nhs.uk/candidate/jobadvert/<reference>`,
  extracts the text from "Job summary" to the employer contact block (contact names and emails are **not**
  stored), and records the Apply button's route in `raw_record.apply_kind` (`nhs-form` vs `ats-direct-apply`
  → e.g. Trac). Resumable: only jobs without a full description are opened. 0.75 s/job → ~2.5 h for all;
  only 57 had been done at handover.
- **Options:** `--details`, `--details-only`, `--pages`, `--sort`.
- **Awkward:** NHS Jobs is the largest *UK-only, public-sector* source, and the list is trivial; the
  description pass is the expensive part. Many roles are clinical, which is why the owner's trimming used
  site-specific exclusions (nurse, carer, etc.).
- **Registered:** yes. **Finder:** 7520. **In `jobs_all`:** no (frozen list).

### 10.14 NHS Scotland (`nhsscotland/`)

- **Scale:** **834 = the site's 834**, all with descriptions `[Recorded 25 Nov]`; 15.4 minutes.
- **Mechanism:** the JobTrain card endpoint `_JobCard?Skip=n` (12 per call) plus each job page.
  Options: `--details`, `--details-only`.
- **Awkward:** applications go through JobTrain itself (`/DecideInternalExternal?...&JobId=<id>`), so the
  filler chain needs a JobTrain module (it exists: `fillers/jobtrain.py`).
- **Registered:** yes. **Finder:** 7521. **In `jobs_all`:** no.

### 10.15 Jobs Go Public (`jobsgopublic/`)

- **Scale:** 10,428 rows, with the full run **10,423 = the site's 10,423** `[Recorded 25 Nov]` (plus 5 old
  Arena test rows with a different id format); 18.1 minutes.
- **Mechanism:** two scripts share one database: the Arena-built `jobsgopublic.py` (HTML + JSON-LD, 10 s
  crawl delay, list-mode tested on 20 jobs) and `jobsgopublic_full.py`, the bulk copy that reads the Next.js
  `__NEXT_DATA__` on list pages (10 per page) and is the one used for full runs. Options: `--pages`,
  `--start-page`, `--details`, `--details-only` (~6 h for all descriptions, resumable).
- **Awkward:** description fetching is the bottleneck; the sitemap/list contains councils, housing
  associations and universities, so many roles are not graduate roles (the trimming workbook applied specific
  exclusions).
- **Registered:** yes. **Finder:** 7522. **In `jobs_all`:** no.

### 10.16 Public bodies (`public_bodies/`)

- **Scale:** **203 = the sum of the employers' own counts** `[Recorded 25 Nov]`; 3.5 minutes.
- **Mechanism:** one script, one `employers.json`: Bank of England and Scottish Government (Oracle Recruiting
  Cloud), FCA / Ofcom / ICO / National Archives (Workday `*.wd3`), British Council (Eightfold), BBC (SAP
  SuccessFactors), NI Assembly (MHR iTrent). Options: `--list`, `--only`.
- **Awkward:** each employer is a different system, so a failure is isolated per employer by design
  ("never drop an employer over one bad field"). Met Office (TribePad) is present but disabled; UKHSA, CMA,
  Ofgem, ONS and the AI Security Institute post on Civil Service Jobs instead.
- **Registered:** yes. **Finder:** 7523. **In `jobs_all`:** no.

### 10.17 Find a Job / Work Hub (`findajob/`)

- **Scale:** 894 of **102,958** `[Recorded 25 Nov]` — a capped test stopped at page 19.
- **Mechanism:** server-rendered search pages inside a real Chrome on **CDP 9230** (plain requests get 403).
  Options: `--pages`, `--start-page`, `--cdp-port`, `--desc-chars`. ~1.6 s per page of 50.
- **Awkward:** a full run is ~2,060 pages ≈ **55 minutes ≈ 300 MB**; only a run from page 1 updates the live
  list; loading 100,000 jobs with descriptions into memory is a known finder limitation. The final "next start
  page" line is off by one in some stop conditions (documented in the handover, fix specified, not done).
  Not registered, no finder.
- **Registered:** no. **Finder:** none. **In `jobs_all`:** no.

### 10.18 Policy organisations (`policy_orgs/`)

- **Scale:** 137 jobs from ~105 organisations in 3 min 14 s `[Recorded 25 Nov]`; 153 rows by 10 Dec.
- **Mechanism:** a reader library + a runner.
  - `feeds.py` knows Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Teamtailor, Personio,
    BambooHR, Pinpoint (custom domains too), Workday, SuccessFactors (sfrmk), iCIMS, and a plain careers page
    (optionally headless-rendered, optionally via `--chrome` on CDP 9235).
  - `runner.py`: one organisation at a time, failures isolated, `[n/N] new/refreshed title | company`,
    `Summary:` line, exit 0/1/2, `org_runs` + `job_order`, flags `--limit --delay(min 1) --org --list
    --chrome --all`.
  - `policy_orgs.py`: the organisation list (UK + Brussels think tanks: IFS, King's Fund, Health Foundation,
    SMF, TBI, Policy Exchange, Bright Blue, TI UK, Chatham House, IISS, Clingendael, IEEP, WFD…).
- **Awkward:** 15 sites are `chrome_only` (Cloudflare). Most think tanks list 0–3 vacancies, so a "137 jobs
  from 105 organisations" result is *correct*, not broken — the owner had to be shown pages to believe it.
  Royal Society (Occupopp) returns 0 (unsolved); Chatham House's Workable feed was empty that day. The finder
  (7530) has no match score and leaves chrome-only sites out of bulk updates. Adverts sometimes begin with
  page text ("Skip to content").
- **Registered:** yes. **Finder:** 7530. **In `jobs_all`:** no.

### 10.19 International bodies (`intl_orgs/`)

- **Scale:** 3 rows stored; UN tested at 434 listed `[Recorded 25 Nov]`.
- **Mechanism:** reuses `policy_orgs/runner.py` + `feeds.py`. Bodies: UN Careers (Inspira), UNDP (Oracle),
  UNICEF (HTML), World Bank (headless), IMF (Workday, 19), EBRD (sfrmk, 43), Council of Europe (Avature, 8),
  ECB (Avature, 13), OSCE (headless), NATO (headless Taleo, guessed selectors), EPSO tables and traineeship
  pages, European Parliament (Gestmax, 0 open traineeships). OECD, EIB and Council of the EU are chrome-only.
- **Awkward:** never finished. UNDP failed with connection errors after 30 minutes of retries; the rest are
  untested. Not registered, no finder.
- **Registered:** no. **Finder:** none. **In `jobs_all`:** no.

### 10.20 Prospects (`prospects/`)

- **Scale:** 829 rows `[Recorded 9 Dec]`, site count 612 that day; the verified run on 23 Nov was **674 = the
  site's 674**.
- **Mechanism:** the unauthenticated JSON API `GET /api/jobs?page&size&sortBy` (size up to 1,000) plus
  schema.org JSON-LD detail pages. Facets via `careers, region, advert_top, salary_annual_selection` (tnr
  ids; OR within a facet, AND across facets); `job_tags` stores membership, one request per facet value.
  `isFeatured` jobs reshuffle on each request, which is why `job_order` (the site's order at the last full
  run) is the only trustworthy "is it live" signal.
- **Files/options:** `prospects_full.py` is the bulk reader — `--all`, `--keyword`, `--sector`, `--region`,
  `--type`, `--salary`, `--page`, `--page-size`, `--start`, `--limit`, `--sort`, `--list`, `--show-total`,
  `--tag-only`, `--force`, `--preview`, `--delay`. `prospects.py` is the older one.
- **Awkward:** the API returns everything in one request, so a "what's new" check is cheap; don't rebuild
  facet tags every run unless needed (`--tag-only` exists to avoid ~64 requests).
- **Registered:** yes. **Finder:** 7508. **In `jobs_all`:** yes.

### 10.21 UniHub (`unihub/`)

- **Scale:** 1,078 rows `[Recorded 9 Dec]`; 918 after the 23 Nov run.
- **Mechanism:** not a scraper. `receiver.py` runs a local HTTP receiver (port 61641); the owner pastes
  `unihub_console.js` (or `unihub_console_all.js`) into the console of his **logged-in** University of Bath
  MyFuture tab, and the script posts each job to the receiver, which saves it. `sources.py` registers the
  script as `receiver.py`.
- **Awkward:** Jobs In cannot start it — it must say "waiting for you". The script must be pasted again for a
  resume. The finder (7506) is bespoke. Its 918 rows and label make it an `INCLUDE_SITES` member on the
  graduate page, i.e. every UniHub job counts as a graduate job by decision.
- **Registered:** yes. **Finder:** 7506. **In `jobs_all`:** yes.

### 10.22 StudentJob (`studentjob/`), myjobscotland, Jobs.ac.uk, CharityJob, Gradcracker

- **StudentJob UK:** HTML + JSON-LD (spec 11). Options: `--keywords`, `--location`, `--pages`,
  `--start-page`, `--all`, `--max-jobs`, `--delay`, `--list-results`, `--preview`, `--refresh`. 241 rows
  `[Recorded 1 Nov]`. Registered; no finder; in `jobs_all`.
- **myjobscotland:** HTML + JSON-LD (Arena-built). 118 rows `[Recorded 3 Nov]`. Registered (`sources.py`),
  dashboard page, not in `jobs_all`, no finder.
- **Jobs.ac.uk:** HTML + JSON-LD, **100-page cap per search**, and the script only searches 9 keywords, so it
  is not an all-jobs reader. 608 rows. Site was **down** on 25 Nov ("cyber security issue", every page 500).
  Needs an all-jobs mode when it returns. Registered; not in `jobs_all`.
- **CharityJob:** HTML + JSON-LD, 1 s delay, 22,912-byte script plus five Arena variant scripts from
  different models. 1,689 rows `[Recorded 9 Dec]`. A full run takes ~1 h; not done since 3 Nov. Registered;
  in `jobs_all`.
- **Gradcracker:** the oldest source (`gradcracker.py` … `gradcracker9.py`), server-rendered HTML, 1,441
  rows from 31 Oct, no descriptions. **Not registered, not in `jobs_all`, no finder.** Poor value; keep for
  history.

### 10.23 W4MP (`w4mp/`)

- **Scale:** 385 rows `[Recorded 10 Dec]`; 174 in November.
- **Mechanism:** headless Playwright, no arguments; inserts **only new** `job_id`s with its own INSERT (so
  **no `first_seen`/`last_seen`**), and its CSV is rewritten each run with live jobs only — hence CSV < DB.
  The Arena variants failed on the second job's page, so the old script is used. A date fix is marked
  `.bak-before-date-fix`.
- **Value:** the main UK parliamentary/political source. Applications are usually by email/CV, which the
  fillers cannot do — the Apply Desk handles those manually.
- **Registered:** yes. **Finder:** 7528. **In `jobs_all`:** yes.

### 10.24 LinkedIn (`linkedin/`)

- **Scale:** 106 rows. **Judged not feasible in bulk** and left as an experiment.
- **Mechanism (logged out):** guest feed
  `https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search?keywords=&location=&start=N` returns
  HTML cards, 10 per request; size parameters are ignored. Detail pages are `/jobPosting/{id}`.
- **Mechanism (logged in):** the AI-ranked search shows "99+ results", 25/page, max ~17 pages (~425),
  personalised, with promoted listings.
- **Blocks:** HTTP 429 after ~3–10 list pages or ~10–16 detail requests per IP. Neither a fresh session nor
  cookies change it, so it is IP/range based.
- **The NordVPN experiment:** `linkedin_vpn_4.py` rotates a NordVPN city from a 22-country/95-city pool
  (`nordvpn_locations_22.txt`, 6,090 servers), runs `NordVPN.exe -c -n <server>`, polls `ipinfo.io` for a new
  IP in the right country, starts a cookie-free session, and resumes from the saved `start`. It pauses at
  `--max-jobs`, on a problem, or on Ctrl+C (Enter = continue, a number = that many more, q = quit), and saves
  position per page (`--resume`, `--start N`). Options also include `--by country|city`, `--min-servers`,
  `--max-switches`, `--nord-exe`, `--chunk`, `--no-vpn`, `--show-pool`, `--selftest`.
- **Outcome:** ~30 jobs per IP → 11,000 jobs would need ~330 switches, and the NordVPN 10-device limit was
  hit; the owner's verdict was "not really feasible... too inefficient, connecting sometimes freezes". The
  open recommendation is targeted searches only, or a slow no-VPN test at 20–30 s delay.
- **Registered:** no. **Finder:** none. **In `jobs_all`:** yes (106 rows). Note `sources.py` has no entry, so
  its DB is only found through `EXTRA_SOURCES` in `score.py` and `lifecycle.py`'s frozen list.
- **Security:** `linkedin/` also contains NordVPN notes (`nordvpn_locations.md`). Do not open any account
  settings file.

### 10.25 Totaljobs (`totaljobs/`)

- **Scale:** 102 rows; the old shared DB (`totaljobs_jobs.sqlite`, 3,973 rows) is a museum piece that
  `common.DB_PATH` still defaults to.
- **Mechanism:** visible Chrome via Playwright, no stealth, human clears the bot check (`--wait-human 180`);
  jobs are also in `window.__PRELOADED_STATE__ → searchResults.items`. ~133 k jobs at 25/page. Options:
  `--keyword`, `--location`, `--pages`, `--start-page`, `--max-jobs`, `--all`, `--details`, `--force`,
  `--preview`, `--delay`, `--wait-human`.
- **Apify relics:** `totaljobs_apify.py`, `fetch_apify_data.py`, `local_totaljobs_scraper.py`,
  `local_totaljobs_fast.py`. The hard-coded token was moved to an environment variable
  (`APIFY_TOKEN = os.environ.get("APIFY_TOKEN", "YOUR_APIFY_TOKEN")`) `[Measured 18 Dec]` — a fix since the
  November note.
- **Value:** Milkround shares Totaljobs ids, so a Totaljobs detail pass can supply Milkround's full
  descriptions.
- **Registered:** yes. **Finder:** none. **In `jobs_all`:** yes.

### 10.26 JobTeaser (`jobteaser/`)

- **Scale:** 1,002 rows `[Recorded 9 Dec]`; site counters: 5,362–5,363 filtered, 35,614 unfiltered.
- **Mechanism:** Chrome CDP **9250**, Next.js server-rendered/streamed pages; the script traverses the public
  search view from the *currently open tab* (so locale and filters leak in — Dutch and French jobs ended up
  in the data), extracts cards (`data-testid="jobad-card"` when present) and opens detail pages for new jobs.
  Options: `--cdp`, `--count`, `--details`, `--filters`, `--pages-for`, `--workers`.
- **Awkward:** a live `--limit 5` was never completed (403 challenge in the build workspace). Not registered,
  not in the dashboard, several script versions (`jobteaser (5).py`, `open_chrome copy*.command`). Needs a
  fixed UK search link and a per-site Chrome port before it can be wired in.
- **Registered:** no. **Finder:** none. **In `jobs_all`:** no.

### 10.27 Give a Grad a Go (`giveagradago/`) and GradFind (`gradfind/`)

- **Give a Grad a Go:** the search widget's public JSON (`https://secure.giveagradago.com/api/jobs`), 100 per
  request, read the widget's radius from the search page first; the server-rendered fallback list is used to
  cross-check link counts; job pages only when a record lacks a description (none did). Options: `--details`.
  **30 = the site's 30**, all with descriptions, in ~3 seconds `[Recorded 8 Dec]`. `apply_url` stays the
  posting URL because the API's apply link is Give a Grad a Go's own candidate portal (kept in
  `raw_record.board_apply_url`). Registered; finder 7526; not in `jobs_all`.
- **GradFind:** HTML lists + root query pages + SEO pages + sitemap, plus a **numeric sweep** of
  `/jobs/<n>` from 31,000 to 100 above the highest known id, remembering 404/410 in `gradfind_id_probe`;
  follows "View full description on company site" when present; a run is complete when it has no `--limit`,
  no list page failed, and it confirmed ≥80 % of the home-page counter. 327 rows; homepage counter 1,333
  `[Recorded 8–9 Dec]`. ~9,296 requests ≈ 77 min estimated for a first full run. Options: `--details`.
  Registered; finder 7525; not in `jobs_all`.

### 10.28 Sources considered and rejected

Documented so nobody re-litigates them:

- **Glassdoor, Monster UK:** dead or low value for plain requests.
- **Remote feeds** (RemoteOK, We Work Remotely, Remotive, Jobicy, Arbeitnow, Working Nomads): low UK
  relevance.
- **Paid:** SerpApi beyond the free tier, TheirStack, Fantastic.jobs.
- **Blocked by Cloudflare and needing a real Chrome:** Impactpool, UNjobs, Devex, Third Sector, PRWeek,
  parliament.uk (and the Scottish Parliament's Turnstile), LGJobs.
- **Closed:** Guardian Jobs (redirects to a Sept 2026 closure notice).
- **Unreachable from the November network (US VPN address):** NI Civil Service irecruit, WorkInWales, Ofwat,
  Electoral Commission, Arts Council. Retry from a UK address.
- **Not probed:** Idealist, Escape the City, EURAXESS (plain HTML), EuroBrussels (country pages list all jobs,
  plain HTML — easy but never built), 80,000 Hours (1,005 roles via Algolia, headless), Civil Society jobs,
  Dods, PoliticsHome (/jobs 404).
- **Idea, never approved:** auto-appearing sites (tabs and the Jobs page reading `finders/sites/`).

---
# Part IV — Interfaces

## 11. The finders (per-site dashboards)

### 11.1 What a finder is

A finder is a **local web page for one job site** that shows that site's stored jobs, hides the ones that
look closed, lets the owner search and filter, opens a job's full advert, lets him rate it (Love / Like /
Okay / No), and can run the site's scraper with a live log and a Stop button.

The finder model is the heart of the project's usability: it turns a Python script and a SQLite file into
something a non-developer can drive with a mouse. It is also the most-copied code in the repository's
history — a dozen `finder_<site>/` folders existed before the 9 Dec merge — so understanding the shared
server matters more than any individual site.

### 11.2 Architecture of `finders/server.py`

`server.py` is a single file (about 1,000 lines) that is **run with a site key**:

```bash
cd COPY/finders
python3 server.py targetjobs           # → 127.0.0.1:7509
FINDER_PORT=7599 python3 server.py targetjobs   # test override
```

It resolves the site file `finders/sites/<key>.py`, `exec`s it **inside its own module namespace** (so the
SITE block can use `os`, `json`, `Path`, `datetime`, `ROOT`, `clean`, `full_run`…), and then serves that
site. The SITE block defines the contract:

| Name | Meaning |
| --- | --- |
| `LABEL` | display name, also the `site` value used in shortlist/ratings ids |
| `SOURCE` | the `source` key inside the database |
| `PORT` | default port (`FINDER_PORT` overrides) |
| `SITE_DIR`, `DB_PATH`, `USER_DB` | paths; `<SITE>_DB` / `FINDER_USER_DB` env overrides for tests |
| `SCRAPER` | the script the Update button runs |
| `NEEDS_CHROME` | whether a Chrome (or a human) is required → the UI shows the right instructions |
| `DEFAULT_RATE_TYPES` | the quick rating chips for that site (e.g. TARGETjobs: "Graduate job", "Internship") |
| `TOTAL_RE`, `COUNTS_RE` | regexes that read the **site's own count** and per-job lines from the scraper's log |
| `site_extras(con)` | extra read-only queries, e.g. the date of the last full run |
| `row_to_job(row, extras)` | maps a database row to the page's job dict: adds `sectors`, `types`, `levels`, `logo_key`, `gone`, deadline text, etc. |

Server behaviour:

- **Data load.** `load_jobs()` opens the database read-only, tolerates a missing `first_seen`/`last_seen`
  column (`null as first_seen`), builds the job dicts once, and computes `_search` (lower-cased title +
  company + location + sectors + types) and `_desc` for cheap filtering. `reload_jobs()` re-reads after an
  update without a restart.
- **Live reload.** `live_reload.mark_db(DB_PATH)` before each read and `db_changed()` after: an updated
  database is picked up on the next page load. Static files (`.html`, `.css`, `.js`) are read from disk per
  request, so a page refresh is enough. A **changed Python file restarts the server** (same command, same
  port) unless it is busy with an update; a syntax error delays the restart until fixed. The page polls
  `version()` and reloads itself when the server returns.
- **Ratings.** `user_db()` creates `ratings(id TEXT PRIMARY KEY, label TEXT NOT NULL, rated_at TEXT)` and
  `settings(key, value)` in `../user_data/user_<key>.sqlite` (or `FINDER_USER_DB`). Ids are
  `"<LABEL>|<job_id>"`. `get_rate_types()`/`set_rate_types()` store the per-site chips.
- **Scrape control.** `POST /api/scrape/start` validates the run (or refuses: a second run while one is
  live), spawns the scraper with `sys.executable -u`, streams its output, parses `COUNTS_RE`/`TOTAL_RE`,
  exposes `GET /api/scrape/status` (running, elapsed, last lines, counts, site total) and
  `POST /api/scrape/stop` (graceful stop, then the script's own SIGTERM handling). A completed full run
  writes `last_full_run.json` and the finder records it.
- **Safety.** Bound to `127.0.0.1`. Anything that changes data is a POST that must carry JSON and a matching
  `Host`/`Origin`. Advert text is escaped; only `http`/`https` links become clickable.
- **Detail view.** The full description is read from the source database on demand (never cached into a
  second database), so the page stays small and always current.

### 11.3 The per-site blocks and what makes each different

| Site (key) | Port | Scraper | What is special in the SITE block |
| --- | ---: | --- | --- |
| Prospects | 7508 | `prospects_full.py` | `job_order` = live set; shows "Live on Prospects" vs "Archived"; facet chips from `job_tags`; featured jobs reorder |
| TARGETjobs | 7509 | `targetjobs.py` | "gone" if `last_seen` < the last full-run date; deadline text from `preregister`/`applicationOpen` ("Register your interest", "Rolling"); 22 top sectors; `TOTAL_RE = "read of (\d+) reported by the site"` |
| Milkround | 7510 | `milkround_full.py` | job-page 410 = gone; publish-to date is the closing date; needs Chrome (9223) and a UK address |
| NHS Jobs | 7520 | `nhsjobs.py` | XML API; `apply_kind` shown; NHS-form vs employer-ATS badge |
| NHS Scotland | 7521 | `nhsscotland.py` | JobTrain ids; work-placement type |
| Jobs Go Public | 7522 | `jobsgopublic_full.py` | council/university employers; `applicationWorkflow` = external vs own form |
| Public bodies | 7523 | `public_bodies.py` | employer column meaningful; per-employer platforms noted |
| GradFind | 7525 | `gradfind.py` | numeric-sweep provenance in `raw_record`; external description link |
| Give a Grad a Go | 7526 | `giveagradago.py` | board's own portal link kept separately from the apply URL |
| Prosple | 7527 | `prosple.py` | worldwide pool filtered to UK; opportunity types/sectors |
| W4MP | 7528 | `w4mp.py` | no `first_seen`/`last_seen`; live-only CSV; political roles |
| Civil Service Jobs | 7529 | `civilservice.py` (with `--pages 9999`) | Quick/Full buttons; type-of-role chips; **closure by deletion hazard** |
| Policy organisations | 7530 | `policy_orgs.py` | organisation filter; chrome-only orgs excluded from bulk runs; no match score |

Three sites have **their own server**, because their data route is not a plain database read:

- `finders/bright/` (7505) — Bright Network. Chrome 9222 with its own launcher, `chrome_connectable()`
  checks (and a specific error for "a Chrome is on 9222 but Playwright cannot drive it"), the four-step
  update flow, and its own job rendering with logos and info panels. `app.js` here is the design reference
  the other finders copy (verify check G1 compares byte-for-byte similarity).
- `finders/unihub/` (7506) — UniHub. Shows the console script to copy, the receiver status, and a
  "waiting for you" state, because nothing can be scraped without the owner's logged-in tab.
- `finders/efinancialcareers/` (7511) — reads the JSON-service database, exposes `--scope` (graduate vs all)
  and shows a worldwide map of locations; CDP 9223 for its optional detail runs.

### 11.4 How to add a site (the checklist that actually works)

1. Write `COPY/<key>/<key>.py` using `common`/`gov_common`; print `[n/N]` lines, one per job, and a
   `Summary:` line; write `job_order` + `last_full_run.json` after a complete run; exit 0/1/2.
2. Verify a full run against the site's own count; record the numbers in `CONNECTOR_SPECS.md`.
3. Add `COPY/finders/sites/<key>.py` (copy the closest existing SITE block) and `<key>.html` (copy the
   wording, change the labels).
4. Add one entry to `SITES` in `COPY/finders/all_sites/server.py` (key, label, dir, args, port) and one to
   `COPY/finders/jobs/server.py` (`SITES`, `LABEL`, `UK_SITES` if the site is UK-only, and optional
   `categories.py` terms).
5. Add a `sources.py` entry (key, label, icon, dir, script, db, csv, status that tells the truth).
6. Add two launchers in `COPY/Site Dashboard/` (`.command` with `PORT=<n>` and `server.py <key>`, `.bat`
   equivalent) — copy an existing pair exactly; they use `../../venv-mac/bin/python` when present.
7. Optionally add `verify/verify_site.py` `SITES` entry (spec name, required percentages) and then run it.
8. Update the two Claude documents' source tables.

The All Sites tabs, the All Jobs page, Jobs In's queue, Mission Control and the specs all read from these
registries, so skipping step 4–6 produces a finder that works alone and is invisible everywhere else.

### 11.5 The SITE HTML files

`finders/sites/<key>.html` holds only the wording and the site-specific labels — a header sentence, the
"what to read" hint, the update-dialog text, the employer/tick-list labels. All logic is in
`server.py` + `static/app.js` + `static/app.css`. Keeping wording out of Python is what made the merge
possible and is the reason the launchers and pages can be duplicated without drift.

---

## 12. All Sites, All Jobs, and the category system

### 12.1 All Sites — `finders/all_sites/` (7507)

One page, one tab per site, and the thing the owner actually opens first.

- `SITES` is a list of 17 entries: the combined **All Jobs** page (7524, key `all`), then Bright Network,
  UniHub, Prospects, TARGETjobs, Milkround, eFinancialCareers, NHS Jobs, NHS Scotland, Jobs Go Public, Public
  bodies, Prosple, Give a Grad a Go, GradFind, W4MP, Civil Service, Policy organisations.
- The server **starts a site's finder if nothing is listening on its port**, remembers which children it
  started, and stops only those. `APPLY_DESK` (7513, `desk.py`) is started alongside, because every job's
  Apply button goes there.
- It asks each finder for its live numbers, and the tab shows them; if a finder is down, the tab says so.
- Test hook: `FINDER_ALL_PORTS="bright=8595,unihub=8596"` rewrites ports, which is how the unit tests avoid
  clashing with real apps.
- `atexit`/signal handling stops the children it started, so closing All Sites does not leave 17 servers.

### 12.2 All Jobs — `finders/jobs/` (7524)

The combined page: every open job from the All Sites sites in one list, filtered by the categories in
`categories.py`.

- **It keeps no copy of the data.** It imports each site finder's own `server.py` (via `importlib`) and uses
  that finder's own reading and open/closed rules, so a rule change in one place propagates. A job's
  description is asked from the site's finder when the job is opened. It re-reads a site after that site is
  updated.
- **UK filtering is on by default** ("Hide outside UK"), using `uk_filter` rules plus a `PLACES` map learned
  from `jobs_browse.sqlite` and an explicit `UK_TOWNS` override set (boston, castle cary, irvine, malvern,
  media city, melrose, stamford, washington). `UK_SITES = {nhsjobs, nhsscotland, jobsgopublic, public_bodies,
  w4mp}` are treated as UK-only without checking.
- **Ratings.** Love / Like / Okay / No, stored in `user_data/user.sqlite`; `relevance/learn.py` turns them
  into the **Match score** shown per job. If `learn` cannot import, the page still works ("Learning is off:
  …").
- **Actions added 9 Dec:** "Open apply page" (opens the Desk) and "Start applying" (starts the fill). They
  have never been seen or tested on screen `[Recorded]`.
- **Categories** (`categories.py`, agreed with the owner 30 Nov): Graduate Jobs, Internships, Placements,
  Insight & Spring Weeks, Apprenticeships, Entry Level / Junior, Analyst, Other: Law, Other. Applied in
  three layers:
  1. **Each site's own job-type vocabulary** mapped to a category (`"graduate job"`, `"vacation scheme"`,
     `"industrial placement"`, `"training contract"`, UniHub's long labels, Prospects' types, TARGETjobs'
     types, eFinancialCareers' `junior`/`analyst`, Job Go Public's trainee titles, …).
  2. **Title words** for sites with few or no job-type terms.
  3. **Fallback** "Other", with "Other: Law" split out for training contracts/pupillages.
  eFinancialCareers mixes interns and graduates under two labels, so the *title* decides there
  (`EFC_MIXED`).
- **`description_tags.py`** adds tags derived from the advert text (used for the description-level chips).

### 12.3 Jobs In — `jobs_in/` (7640)

The control room for "jobs coming in": it is the answer to "why do I never know whether a site is up to
date?".

- **See:** one row per site — open jobs and stored jobs, when the database was last written, the last full
  run and the site's own count then, the newest job, the current state, and how the last update ended. Sites
  needing attention float to the top with a reason and the next step.
- **Update:** one site (with its own options), the ticked sites, or everything due (default every ~3.5 days,
  per-site override under Details). Before starting, it shows a plan: what runs by itself, what needs the
  owner, what is left out and why. Up to 6 in parallel (3 default); a failure never stops the others.
- **Pause/resume:** Pause stops the finder's own run; Resume repeats the same options; "Pause everything"
  holds the queue and pauses running work; "On hold" makes bulk updates skip a site.
- **Check:** files and local finders only, no job site contacted.
- **Remember:** every run (start, end, result, new, refreshed, error, log) is kept in
  `data/jobs_in.sqlite`; source databases are only ever opened read-only; no row is deleted.
- **Needs-you detection:** Bright Network and Milkround (Chrome/check), Civil Service (visible Chrome +
  Quick Check), UniHub (paste a script) are never started without the owner; the page looks for phrases such
  as "quick check", "complete the check", "tick the", "waiting for you", "captcha", "verify you" in the log
  and shows "Waiting for you". Only one such site runs at a time.
- **Pause/resume truth per scraper** (verified in code by the author, and it matches this reading): every
  scraper saves each job as it reads it, so a pause loses nothing; whether a resume *skips* work depends on
  the site — yes for Prospects, TARGETjobs, NHS Jobs, NHS Scotland, Jobs Go Public, Public bodies, Prosple,
  Give a Grad a Go, GradFind, W4MP, UniHub (new-jobs-only); partly for Bright Network, Milkround, Civil
  Service, Policy organisations; **no** for eFinancialCareers (it walks from page 1 every time).
- **Known limits (stated by the app):** "open" counts come from the finder when it is running, otherwise
  from closing dates, so the two can differ; due-ness uses the last *completed* update; queued updates are
  held after a restart until "Resume everything"; a run that was going is re-found at its finder; if the
  finder restarted it is shown as "Cut off", never "Updating"; Bright Network and UniHub do not record the
  site's own count, so "how much is missing" cannot be shown; a blocked site is left out of bulk updates.
- **Tests:** `python -m unittest discover -s tests` — 52 tests, ~38 s, fake finders on temporary ports, no
  real scraper and no job site. **All pass here** `[Measured 18 Dec]`.

---

## 13. Feature apps

The briefs for these (`mission_control/ARENA_BRIEF.md`, `radar/ARENA_BRIEF.md`,
`dossiers/ARENA_BRIEF.md`, `gym/ARENA_BRIEF.md`, `jobs_in/README.md`) are unusually precise, and they are
worth reading for anyone building anything new: they fix the technical limits (stdlib only, 127.0.0.1,
no runtime outside requests, a named port, a disk budget), the read-only contracts against the job
databases, and the requirement to *prove* things with fake data and selftests rather than claims.

### 13.1 Mission Control (`mission_control/`, 7600)

**What it is:** the home page. A top bar (Job Dashboard, Home, Jobs, Jobs In, Graduate Radar, Application
Tracker, CV Lab, Interview, Companies, Control Panel, AI account dropdown), a side rail with named stops, a
home page of cards, and `GET /open/<name>` links that start the target app if it is not running and then
302 to it.

- **`APPS`** maps names to `(folder or launcher, port)`: jobs → `finders/all_sites` 7507, jobs-in →
  `jobs_in` 7640, interview → `gym` 7610, graduate-radar → `radar` 7620, companies → `dossiers` 7630,
  cv-lab → `apply` 7513 (`DESK_PORT`). **`ALSO = {"jobs": ("apply", 7513, "desk.py")}`** starts the Apply
  Desk whenever Jobs is opened, because every Apply button needs it.
- **AI account dropdown:** reads `~/.omniroute/storage.sqlite` (`provider_connections` where
  `provider='agy' AND is_active=1`, ordered by priority, name) — **only ids and names**, never keys — and
  writes the choice to `ai/account.json` via `POST /api/ai-account`, which checks `Host`, `Origin` and
  `Content-Type` and rejects unknown ids.
- **Security:** `apply/cvlab/security.install(Handler)` adds Host/Origin enforcement to every request; fonts
  are served from the Bright Network finder's local font files; static paths are resolved and confined.
- **What it is not:** despite its own brief (§6, "the plug-in rule"), it does **not** discover
  `*/feature.json`, does not call `/api/health` or `/api/summary`, and shows no feature cards. The brief
  specified exactly how a feature should declare itself and how Mission Control should tolerate a missing
  or broken one; the shipped code is a blank page with a navigation table and a home page whose cards are
  hard-coded. This is the largest unimplemented specification in the repository (§21, trap 2).
- **`Mission Control.command`** starts it; `Start All.app` opens it and then curls `/open/{jobs,interview,
  graduate-radar,companies}` so the apps come up; `Stop All.app` stops jobs, then the listening ports, then
  Mission Control. `start_app()` polls for up to 10 s (50 × 0.2 s) and treats "child exited" as failure.

### 13.2 Interview & Test Gym (`gym/`, 7610 / manifest 8610)

**What it is:** a private practice app for everything after applying — online tests, interviews, assessment
centres.

- **Online tests:** numerical (tables and charts), verbal (True/False/Cannot say), situational judgement
  (including public-sector style) and logical reasoning. Practice mode explains each answer immediately;
  exam mode is timed and shows everything at the end. **Numerical and logical questions, their right
  answers, wrong options and worked solutions are generated by ordinary code — AI is never used for them.**
  Verbal and SJT items come from a hand-written bank; judgement answers are opinions and the explanation
  says why one response is better.
- **Interviews:** a question bank by type with tips; mock interviews with preparation and answer timers;
  typed answers; optional self-recording that stays in the browser (the app never saves recordings).
- **Practise for one job:** pick a saved/tracked job (or search, or paste an advert); it builds questions and
  a test mix and shows the advert line behind each question. This is the `job_action` link target.
- **My examples:** STAR stories tagged by skill, with suggestions and a list of skills with no example.
- **Interview dates:** a day-by-day plan; applications marked `interview` in the desk appear until dated.
- **Progress:** spaced repetition of mistakes, a daily 5-minute drill, assessment-centre exercises, printable
  crib sheet.
- **Data:** only `gym/data/gym.sqlite` (`attempts, sessions, srs, seen, answers, examples, interviews,
  plan_done, jobsets, ai_questions, kv`); "Export everything" and "Delete everything" exist. Job databases,
  shortlist and desk are read-only.
- **AI:** optional and button-driven, showing the number of requests it will use; uses `ai/ai_client.py`
  unchanged; AI-written extra questions carry a "this question is wrong" flag; `fixtures/ai_client.py` is a
  fake used inside fake projects.
- **Tests:** `python make_fake_data.py DEST` then `python server.py --selftest --root DEST`, or a
  self-contained `--selftest`. **In this sandbox the selftest fails** at
  `gym/generators.py:498` with `ValueError: Invalid literal for Fraction: '1,025'` — the numerical-chart
  generator formats a number with a thousands separator and then parses it. `[Measured 18 Dec]` It is a
  genuine bug, plausible on any machine with that data path, and worth fixing before quoting the app as
  tested.

### 13.3 Graduate Scheme Radar (`radar/`, 7620 / manifest 8620)

**What it is:** a year-at-a-glance watchlist for the employers whose graduate schemes open and close on
annual cycles.

- **Watchlist:** employer, other spellings, sector, scheme, cycle year, opening and closing dates, stage,
  source link, sureness (confirmed by me / from an advert / **estimate**), notes; add by hand, from a job, or
  by CSV; export CSV.
- **Seed list:** well-known UK graduate schemes (finance and politics/public policy) to accept or remove.
  **No dates are pre-filled** — the author refused to invent them, which is exactly the right call and
  worth preserving.
- **Matching:** a job is proposed when the company name **equals** a watched name or spelling after
  normalising Ltd/LLP/plc/UK/Group, `&`/and, punctuation and accents **and** the title contains graduate /
  scheme / programme / trainee / junior / intern (or the scoring file says Graduate/Trainee). "Deloitte
  Digital" does not match "Deloitte"; "Bank of America" does not match "Bank of England". Every proposal is
  confirmed or rejected and remembered.
- **Calendar:** a year timeline, a "next 60 days" list, and `.ics` export with stable event IDs (re-importing
  does not duplicate) and reminders.
- **Alerts:** new match, opens soon, closes in N days (default 7), estimated opening. CLI:
  `python radar.py check [--quiet] [--notify] [--full]`, `python radar.py alerts`,
  `python radar.py ics --out my.ics`. A documented `cron` line and a Windows Task Scheduler recipe.
- **Honesty about dates:** the app's own README says the data cannot show yearly patterns yet
  (~24 k of 243 k adverts pre-date August 2026; `first_seen` tracking began 23 Nov 2026), so estimates are
  labelled, list their evidence and say how many cycles they rest on ("one cycle only – not a pattern yet").
  Estimated dates never make a scheme look open.
- **State:** `radar/data/radar.sqlite` (`entries, matches, scan_state, checks, seed_state, settings,
  notified`). It never writes to the job databases; the selftest proves **byte-for-byte** that the fake
  project is unchanged.
- **Tests:** `python server.py --selftest` → **182 passed, 0 failed** here `[Measured 18 Dec]`, including the
  read-only proof and the CSV download. This is the most trustworthy test suite in the repo.

### 13.4 Employer Dossiers (`dossiers/`, 7630 / manifest 8630)

**What it is:** one page per employer, built read-only from every job database, plus the owner's own history
and notes, plus a Companies House match, plus an AI summary built only from supplied facts.

- **Search any employer:** every advert across all sources (handling name variants), open and closed, roles,
  places, levels, salaries seen, duplicates marked, activity over time (with the caveat that history is
  short).
- **My history:** saved jobs, application statuses, notes, dossier notes.
- **Company record (Companies House):** the main risk is a wrong match, so the page shows which record it
  matched, why, how sure, the alternatives, and lets the owner choose, correct or say "none" — and remembers
  it (`alias`, `choice` tables). It prefers active companies and knows many employers are not companies
  (government, NHS, universities, charities, foreign firms).
- **AI summary button:** built only from facts passed in, saying what each point came from, with a separate
  labelled list of likely interview questions and why the owner might fit. **No news or culture claims from
  the model's memory.**
- **What is missing:** the brief's *other* app, the **AI Job Reader** (`SCRIPTS/job_reader/`, port 7640),
  has **no folder**. Its job — reading an advert properly and extracting level, years, degree, salary,
  arrangement, contract, closing date, sponsorship, clearance, stages, warning signs, a two-sentence summary
  and a fit note, each fact carrying a quote that code verifies actually appears in the advert — is
  described in `dossiers/ARENA_BRIEF.md` and partially existed as a design in `relevance/AI_STEP.md`.
  The absence also breaks the Dossiers selftest, which looks for `job_reader/make_fake_data.py`.
- **Files:** `server.py` (918 lines), `jobcore.py` (573), `matching.py`, `selftest.py`, `ARENA_BRIEF.md`
  (27.5 KB), `dossiers.sqlite` (AI cache + notes/choice/alias), `start_dossiers.command/.bat`.
- **CORS:** `jobcore.py` allows `http://127.0.0.1:7600` and `http://localhost:7600` only, so Mission Control
  can read `/api/health` and `/api/summary` from the browser.

### 13.5 The Apply Desk as a feature (see §15 for depth)

`apply/desk.py` is both an app (7513) and the fifth feature: `feature.json`-equivalent behaviour comes from
Mission Control's `APPS["cv-lab"]` and `ALSO`, plus links from the All Jobs page ("Open apply page", "Start
applying"). Its own nav still references the older 85xx ports, which is one of the reasons port drift keeps
appearing in this project.

### 13.6 The feature manifest contract (what the briefs asked for, and what exists)

```json
{"key": "radar", "label": "Graduate Scheme Radar", "port": 7620, "start": "server.py", "order": 30,
 "job_action":    {"label": "Add to radar",        "path": "/job"},
 "company_action":{"label": "Watch this employer","path": "/company"}}
```

Required of the feature: stdlib only, bound to `127.0.0.1`, port from `FEATURE_PORT` else the manifest,
`GET /api/health → {"ok": true, "key": …}`, `GET /api/summary → {"cards": [{title, value, detail, path}]}`,
job links `<feature>/job?site=<source KEY>&job_id=<id>`, company links `?name=<company>`, and no way for a
broken feature to break or delay Mission Control.

| Feature | manifest | port honoured | `/api/health` | `/api/summary` | cards shown by MC |
| --- | --- | --- | --- | --- | --- |
| gym | yes (8610) | yes (FEATURE_PORT → manifest → 7610 default) | yes | yes | no |
| radar | yes (8620) | yes | yes | yes | no |
| dossiers | yes (8630) | yes | yes | yes | no |
| jobs_in | yes (8640) | yes | yes | yes | no |
| apply/desk | not a feature folder | `DESK_PORT` | `/health` exists | no | no |

The features each keep their side of the bargain; **Mission Control does not consume any of it.** Fixing
that (discovery + health + cards + action links) is a contained, high-value task that would finally make the
"one home" idea real.

---
# Part V — The relevance and application layer

## 14. Relevance: turning 228,000 jobs into 3,164

### 14.1 Why this layer exists

The collection layer produces far more jobs than one person can read: 224,000 rows on 24 Nov. The
relevance layer's job is to answer, for every one of them, "is this worth my time?" — and to answer it in a
way the owner can audit, because he will not accept a black box. Everything that reaches the Apply Desk
passes through here.

Three scripts, one database:

| File | Lines | Role |
| --- | ---: | --- |
| `relevance/score.py` | 888 | deterministic scorer: every job → 0–100, band, confidence, reasons |
| `relevance/learn.py` | 484 | learns from the owner's ratings; adjusts the score learnedly |
| `relevance/view.py` | 232 | local viewer on 7512 for browsing scores and reasons |
| `relevance/scores.sqlite` | — | `scores` (228,116 rows), `reason_text` (34,816), `sites` (25), `meta` |

### 14.2 `score.py` — the rules version

**Inputs.** `profile.json` (all preferences), `level_rules.json` (the level vocabulary), every source
database (read-only), `lifecycle.sqlite` (is it closed?), `dedupe` output (is it a copy?).

**Output per job.** `score` 0–100, `band` (Strong / Possible / Weak / No), `confidence` (`high` = the full
advert was read, `low` = title only), and `reasons` — the actual arithmetic, e.g.
`+30 'intern' in title (Internship)`, `+10 Finance words in advert (… )`, `-40 senior title (Head of …)`.

**Shape of the rule set** (as documented in `REPORT.md`, and readable in code):

- **Hard filters first.** Not-UK → "No" with the reason (55,831 jobs). Clearly senior title → "No"
  (37,776). Nothing is deleted; a "No" is still a row with a reason.
- **Level words.** Graduate, intern, placement, insight, spring week, apprenticeship, entry, junior, analyst,
  trainee, vacation scheme, industrial placement, sandwich year, Fast Stream. Words come from
  `level_rules.json` so that the same vocabulary is used by the pipeline, the finders and the desk.
- **Field words.** Finance and politics/public-policy lexicons, with weights; "business words rather than
  role words" can lift a score (a known weakness, e.g. "Graduate Software Engineer (DV Commodities)").
- **Penalties.** Seniority, years-of-experience above the owner's band, paid training-course adverts
  (492 were ranked Strong before a rule fix), recruiter boilerplate, non-graduate degree requirements.
- **Boilerplate stripping.** Civil Service advert boilerplate was inflating scores; a rule removes it before
  field matching.
- **Programme-length trap.** "Two-year programme" was read as two years of *experience*; fixed by reading
  programme length separately from experience.
- **Title-only sites.** CV-Library, W4MP and Gradcracker give no advert at scoring time, so those jobs can
  only score `low` confidence and land lower; this is stated rather than hidden.

**Results, 24 Nov run, 203,533 jobs after hiding cross-site copies, 228,116 rows scored** `[Recorded]`:

| Band | Jobs | Notes |
| --- | ---: | --- |
| Strong | 3,164 | Finance 3,127, Politics 37 |
| Possible | 2,895 | the middle: no level word in the title |
| Weak | 15,533 | mostly graduate jobs in other fields |
| No | 181,941 | 55,831 not UK, 37,776 senior title |

Most Strong by site: Bright Network 664, TARGETjobs 628, eFinancialCareers 526, Milkround 310, Indeed 306.

**How it was checked.** ~460 rows read by hand over five rounds (~190 with full reasons), nine rule fixes,
a coordinator spot-check of 12 random Strong rows (all plausible) and of the 19 Strong rows naming US places
(all also named London). **Accuracy was never measured**: `check_sample.csv` has 100 rows with an empty
`alex_verdict` column. This is the single most important missing measurement in the project — everything
downstream assumes the Strong band is real, and nobody has counted its precision.

**Known weaknesses, in the author's own words:** title-only sites score lower; titles with no level word land
in Possible; business words lift scores; some company sectors in the sector file are wrong (Carlyle =
"Retail & Wholesale"); the same job with slightly different titles on two sites is not merged.

**The thresholds and the weights, exactly.** Band is a cut on the total: **Strong ≥ 70, Possible 50–69,
Weak 30–49, No below that** (or any hard filter). The weights are a fixed budget: field words up to **45**,
level words up to **40**, place **±5 / −3**, avoidance terms down to **−50**, plus sector likes and dislikes
and an optional CV-word-overlap bonus. Reasons are stored as **`points:reason_id` pairs**, decoded through
the `reason_text` table when displayed — which is why a reason reads `+30 'intern' in title` on screen but is
two integers in the database, and why the reason vocabulary can be reworded without re-scoring.

**CLI.** `score.py` (full run, ~2 min), `score.py --explain SITE JOB_ID` (prints the arithmetic for one job).
Viewer: `view.py` → http://127.0.0.1:7512.

**Five things that all look like filtering, and must not be conflated.** A reader who mixes these up will
conclude the project contradicts itself, because each one can call the same job something different:

| # | Mechanism | Question it answers | Output | Consumed by |
| ---: | --- | --- | --- | --- |
| 1 | `uk_filter.py` | is this in the UK? | UK / Not UK / Unclear | browse DB, scorer, All Jobs page |
| 2 | `level_rules.py` | early-career or Experienced? | a set of level labels, or "Experienced" | browse, scorer, All Jobs |
| 3 | `lifecycle.py` | is it still open? | open / stale / closed / unknown | desk, finders, scoring, All Jobs |
| 4 | `score.py` | is it worth my time (by rules)? | 0–100 + band + reasons | desk queue, radar matching hints |
| 5 | `learn.py` | is it worth my time (by my taste)? | Match, starting at 50 | All Jobs page only |

A job can therefore be UK, Graduate-level, unknown-lifecycle, Weak by rules and 78 by Match, all at once —
without any component being wrong. `uk_filter` is not a preference; `level_rules` is not a score; lifecycle
is not relevance; and the two scorers answer different questions (rules vs taste) and are shown side by side
precisely so that a disagreement is visible rather than averaged away.

### 14.3 `learn.py` — the learning version

The owner rates jobs in the All Jobs page (Love / Like / Okay / No). `learn.py` turns those ratings into a
model and writes an adjusted score that the page displays as **Match**.

- **Cold start.** It starts every job at 50 and only adjusts as ratings arrive. With 90 ratings it works but
  is thin; the README says about 150 are needed before the ranking is worth trusting.
- **Two rating stores.** All Jobs writes `user_data/user.sqlite`; the Apply Desk has its own `desk.sqlite`
  statuses. `learn.py` reads the former. They have never been merged, so a job loved in All Jobs and marked
  "applied" in the desk is two unrelated facts (trap, §21). Worse: **a rating made inside a single-site
  finder goes to `user_<site>.sqlite` and does not train the learner at all** — so rating 200 jobs on the
  TARGETjobs page changes nothing on the All Jobs page. 90 ratings were recorded by 12 Dec 2026, all from
  the combined page `[Recorded]`.
- **Never destructive.** Learned scores live beside the rules score, not on top of it: `score.py --explain`
  always shows the rule arithmetic, so a surprising Match can be traced.
- **UI honesty.** If `learn` cannot be imported or has no model, the All Jobs page prints "Learning is off:
  …" and keeps working.

### 14.4 `view.py` and the AI step that was never built

`view.py` is a small read-only viewer (7512) for looking at scores by band, site and reason — the tool used
for the manual reading rounds.

`AI_STEP.md` is a **design only, no API used, no keys needed**: send the *middle* band (Possible, UK or
unclear, no duplicates — about 2,900 jobs) plus the top of Weak (40–49) to a small model, 25 jobs per
request, with the title, company and 1,200 characters of advert, and ask for a band plus one line of
reasoning. The estimate is ~0.55 M tokens — "cheap on a small model; check prices before running". It was
deliberately not built. The same idea reappears as the AI Job Reader in the Dossiers brief (§13.4), still
unbuilt.

### 14.5 Why this design is right, and where it is fragile

Right: deterministic, explainable, auditable, cheap, re-runnable, and it refuses to hide a decision. Every
"No" carries its reason. The arithmetic is visible per job.

Fragile: (1) unmeasured accuracy; (2) profile drift — the profile is hand-edited JSON, so a typo silently
changes thousands of bands; (3) the lexicons are English-only and UK-shaped; (4) `level_rules.json` is
imported by several subsystems with slightly different interpretations; (5) the learned model has almost no
data and no evaluation.

The cheapest high-value next step in the whole repository is to fill in `alex_verdict` for the 100 sample
rows: that turns "Strong 3,164" into "Strong 3,164, of which N% were worth applying to".

---

## 15. The apply stack

### 15.1 Ground truth

**Nothing in this project has ever submitted an application.** Zero answers, zero applications, zero
submissions `[Recorded]`. That is a deliberate design decision, stated in every README: *fill the form, then
stop; you press Submit.* The stack exists to remove the boring 80 % of form-filling without ever taking the
decision. Any description of this project that implies it applies for you is wrong.

Scale of the surface: `apply/` holds **268 files**, about 11,700 lines of Python in the top level alone,
plus `cvlab/` (26 modules), `fillers/` (55 modules), `wordings/`, five sibling copies (`apply_test_v2`,
`apply-v2`, `apply-exp1`, `apply_lab`, `apply_lab_copy`), and `agentfill/`.

### 15.2 The Apply Desk (`apply/desk.py`, 2,195 lines, port 7513)

The human interface to the stack. `DESK_README.md` is the honest one-pager; the pages are:

| Page | What it shows |
| --- | --- |
| Queue `/` | open, non-duplicate Strong jobs (tick to include Possible), soonest deadline first, unknown deadlines last, then score; filters for status / platform / drafted / search; 50 per page; passed deadlines hidden unless ticked |
| Job `/job?key=site:job_id` | the advert, why it scored, the tailored CV (preview + Download PDF), the cover letter, the form questions with answers, status + notes, "Open form and fill" |
| Tracker `/tracker` | counts per status, applied this week / in total, upcoming deadlines (to do + ready), the applied list |
| Systems `/systems` | the filler-coverage page (§15.4) |
| Archive, About me, Settings | applied/closed history, the applicant profile, desk settings |

Behaviours that matter:

- **Refresh job list** re-reads scores, lifecycle and every source database (~30 s, in the background, also
  on every start).
- **Reload drafts** re-reads `drafts/*.json`; a draft edited in the desk is never overwritten.
- **Open form and fill** runs the filler in the apply Chrome; for jobs without a known filler it opens the
  link and leaves the owner to it.
- **Save answers** stores written answers for this company only, or for all companies if ticked; they go into
  `apply.sqlite` so `apply.py fill` uses them.
- **Download PDF** builds a one-page CV from `me/cv.json` **by rules only, adding no new text**: best-matching
  wording per bullet, the summary drafted for that job (else the best-matching summary), projects reordered
  only where `cv.json` says `"reorder": true`, font shrunk to fit, least-relevant bullets dropped if it still
  overflows. Output in `cv_out/`.
- **POST safety**: `do_POST` checks `Origin` *if present*; a POST with no Origin and no Referer is accepted
  (reported, not changed). Browsers always send Origin, so it is not reachable from a web page, but any local
  program can post.

### 15.3 `ports`/platform resolution — how it knows which form it is looking at

`apply/portals.sqlite` (3,164 rows = the Strong queue) records, per job, the application platform and **how
that answer was found**: own link, stored data (raw record / description), a plain HTTP request with
redirects followed, a real browser, or not measured. `resolve_portals.py` (761 lines) builds and re-builds
it; `reclassify` re-reads stored links offline with the expanded `apply.PLATFORMS` (28 more systems) — on a
copy, 16 of 1,587 jobs gained a system, the rest being boards only a browser can follow.

`PORTALS_REPORT.md` (25 Nov) is the map of where the 3,164 Strong jobs are applied for:

| Platform | Jobs | Filler exists |
| --- | ---: | --- |
| Workday | 303 | yes |
| Greenhouse | 134 | yes |
| Oleeo | 106 | yes |
| Oracle | 65 | yes |
| SmartRecruiters | 63 | yes |
| iCIMS | 46 | yes |
| SuccessFactors | 42 | yes |
| Pinpoint | 26 | yes |
| Workable | 24 | yes |
| Civil Service Jobs | 21 | yes (in-house) |
| Ashby | 16 | yes |
| Teamtailor | 10 | yes |
| Others ≤ 6 each | ~60 | mostly yes |
| **Unknown (needs browser)** | 1,219 | Bright 664, eFinancialCareers 464, Milkround 91 |
| Employer site / blank / board links | ~550 | partial (`fillers/employer.py`) |
| Gone (page removed) | 128 | n/a |
| **Total** | 3,164 | 881 on known portals |

Reading: **881 of 3,164 (28 %) are on a platform with a filler**; the largest single block (1,219, 39 %) is
jobs whose real form sits behind a board's Apply button, which is why `fillers/employer.py` exists and why it
is described as "the least proven filler".

### 15.4 The fillers (`apply/fillers/`, 55 modules) and the Systems page

One module per applicant-tracking system, plus `_generic.py`, `_http.py`, `engine.py` (shared field-filling
engine), `employer.py` (the board→employer handover).

**The rule for every filler:** fill, then stop. Never press Submit / Apply / Send. Oleeo puts "SUBMIT" on
every page, so the filler waits for the human there. Robot checks and email codes: it waits up to 10 minutes
while the owner finishes them in the apply Chrome.

**The ladder** (six rungs per system, `systems.py` 1,084 lines, `/systems` page):

- *Ran* — a row exists in a database (`questions`, `fill_runs`, `fills`, or a real-address test in
  `system_tests`).
- *Noted* — a quote from `FILLERS.md` / `HANDOVER_fillers.md`, **re-verified against the file on every load**;
  if the quote is gone the rung falls back to *Never tried*.
- *Never tried* — neither.

A rung is never shown as working without Ran or Noted. Old `--test` rows (they contain
`test.person@example.com`) and tests on local fake pages **never count**. This is an unusually honest
coverage model and the reason the Systems page is trustworthy where a README would not be.

Coverage as documented (portals → filler): Workday 303, Milkround 219, Greenhouse 134, Oleeo 106, Oracle 65,
SmartRecruiters 63, iCIMS 46, SuccessFactors 42, Pinpoint 26, Workable 24, Civil Service 21, Ashby 16,
Teamtailor 10, Eploy 4, Lever 2, iTrent 2, Eightfold 2. **Written from public pages, never tried on a real
form:** BambooHR 4, Recruitee 3, TalentLink 2, Zoho 1, PageUp 1, HiBob 1, Cornerstone 1, Cezanne 1,
BrassRing 1, plus modules for Avature, Jobvite, Tribepad, JazzHR, Breezy, Personio, Dayforce, UKG, Phenom,
HireHive, Rippling, Webrecruit, HireRoad (none seen in the data).

Systems page extras: "Where to start" ranks unproven systems by how many queued jobs a fix would unlock and
names one "test next"; **Test one** runs `apply.py fill … --test` with the fake person (`applicant.test.json`,
fake PDF kept outside the repo), 180 s limit, live output, Stop button, and a `ChromeLock` so only one Chrome
user runs at a time; **Copy fix report** exports system, module, page (query string removed), step, status,
reason, blank boxes with `why_blank`, end of log, re-run command — scrubbed of typed values, emails, phone
numbers and "signing in as" lines.

`--test` no longer writes to `apply.sqlite`: it works on an in-memory copy and skips CV/letter building.
New `fill --result-json FILE` writes question wording and reasons only, no values. `tests/conftest.py` points
`APPLY_DB`/`DESK_DB` at temp copies — added after a full test run left a `dummy:123` row inside the tracked
`apply.sqlite`.

### 15.5 CV Lab (`apply/cvlab/`, served by the desk)

26 modules behind the desk's CV pages: `facts.py`, `fields.py`, `render.py`, `compose.py`, `letters.py`,
`statements.py`, `answerbank.py`, `adverts.py`, `gaps.py`, `narrow.py`, `pages.py`, `qgroups.py`, `router.py`,
`sent.py`, `service.py`, `settings.py`, `deadlines.py`, `dupes.py`, `employer.py`, `security.py`,
`textutil.py`, `web.py`, `core.py`, `cover_letter_bridge.py`.

- **Facts only.** The CV is assembled from `me/cv.json`; the renderer chooses between existing wordings, it
  does not write prose. Where nothing matches, it says so.
- **Cover letters** (`apply/cover_letter.py`, 680 lines; `wordings/wording_ai.py`) use the owner's collected
  wordings and a draft-then-edit loop; drafts land in `drafts/` as JSON so the desk shows them and the owner
  edits them.
- **Answer bank.** `apply.sqlite` holds 1,629 jobs and 9,500 stored questions with answers/answer types
  (`answer_types.py`, 462 lines) — the reason a repeated question on a new form can be answered instantly.
- **Security.** `cvlab/security.install(Handler)` enforces Host/Origin on every request of Mission Control
  and the desk's CV pages; fonts come from local files.

### 15.6 Keychain, credentials and the account rule

- Passwords live **only** in the macOS Keychain (service name "job-apply"), set with
  `python keychain.py set workday barclays` (hidden input) and listed with `keychain.py list` (names only).
- `--create-account` generates a strong password, **saves it to the Keychain first**, fills email/password,
  ticks the agreement, presses Create Account, and waits for any emailed code.
- Nothing about a password is written to a file or a log. On Windows this whole mechanism does not exist;
  that is one of the reasons the Windows story is weaker (§19).

### 15.7 Wordings (`apply/wordings/`, `wordings.sqlite`)

A separate, self-contained project inside `apply/`: a **read-only** collector of the *questions employers
actually ask* on public forms.

- 6,312 adverts, 1,390 collection runs, Greenhouse / Greenhouse EU / Ashby / Lever / Workable /
  SmartRecruiters / Workday.
- Public reads only. 401/403/429/451 persist as blocked-host records and are never retried; 404/410 is a gone
  advert; no challenge circumvention; `--delay` clamped to ≥ 1 s.
- Stores only choice/multichoice questions, keyed `(advert_url, section, field)`, with `options_json`.
- Verifies itself with `python3 -m unittest discover -s tests` over real saved Greenhouse nested responses
  and a real Lever `/apply` page.
- Its purpose is to make the answer bank and the dropdowns (`apply/dropdowns.py`, `dropdowns.csv`,
  `dropdowns.xlsx`) match reality — what employers *really* ask, rather than what the project assumed.

### 15.8 The five parallel `apply*` folders

`apply_test_v2/`, `apply-v2/`, `apply-exp1/`, `apply_lab/`, `apply_lab_copy/` are snapshots of earlier or
experimental work. They are not wired into any launcher except `apply_lab` (8540/8542). They exist because
the owner asked for parallel experiments; the cost is that a fix in `apply/` does not reach them and a reader
cannot tell which is current. **`apply/` is the live one.**

### 15.9 Honest assessment of the stack

Strong: the "never submit" rule is enforced everywhere; the ladder/Noted-verification model; scrubbed fix
reports; the in-memory test mode; the Chrome lock; Keychain-only credentials; a real portal census rather
than a guess.

Weak: 72 % of the queue has no proven filler; `fillers/employer.py` is unproven; the ladder's "Noted" rung is
only as good as two documents; POST without Origin is accepted; there is no end-to-end proof that a filled
form is correct, because the only proof is a human looking at it.

---

## 16. The AI layer

### 16.1 Shape

One small stdlib client, `ai/ai_client.py`, plus `ai/account.json`, `ai/ai.sqlite` (cache + usage) and
`ai/test_ai_client.py`.

- **Endpoint.** An OpenAI-compatible local proxy: `AI_BASE_URL` default `http://127.0.0.1:20128/v1`, called at
  `/chat/completions`; a second path posts to `/messages` (Anthropic-style SSE) when the connection is set up
  that way.
- **Settings** come from environment variables, documented in the header: `OMNIROUTE_API_KEY`, `AI_BASE_URL`,
  `AI_MODEL`, `AI_DAILY_LIMIT`, `AI_MIN_INTERVAL` (seconds), `AI_DB`, `AI_CONNECTION`. `x-omniroute-connection`
  selects a provider connection; `x-omniroute-no-cache` disables caching for a call.
- **Guard rails.** A daily request limit, a minimum interval between calls, a usage log per day (requests,
  failures, tokens) in `ai.sqlite`, and an answers cache (4 replies, 3 days of usage in the shipped
  placeholder).
- **Failure is normal.** If the service is unreachable it raises `AIOff` with a plain message ("could not
  reach the AI service at …"), and every feature that uses it is expected to carry on without it.
- **Which account.** Mission Control's dropdown reads `~/.omniroute/storage.sqlite` (`provider_connections`,
  `provider='agy' AND is_active=1`, ordered by priority) and shows **ids and names only — never keys** — and
  writes the chosen id to `ai/account.json`.

### 16.2 What actually uses AI, and what deliberately does not

| Area | AI? | Note |
| --- | --- | --- |
| Relevance scoring (`score.py`) | **No** | deterministic by design; `AI_STEP.md` is a plan |
| Numerical/logical gym questions | **No** | generated by code, with worked solutions |
| Verbal/SJT gym items | No | hand-written bank |
| Gym extra questions | Optional, button-driven | flags "this question is wrong" |
| Radar scan | **No** | "no AI dependency: the scan is entirely a string match" |
| Dossiers summary | Yes, button | built only from supplied facts; separate labelled questions list |
| Cover letters / wordings | Yes, via `wording_ai.py` | drafts only, owner edits |
| `ai_fill.py` | Yes | 123 lines; fills free-text answers from the advert |

The pattern is consistent and worth naming: **AI is used where language is the product (letters, summaries,
extra practice questions) and never where a decision must be explainable (scoring, matching, deadlines,
coverage).** That is the project's most defensible design principle.

### 16.3 Why an AI Job Reader is the obvious next build

The Dossiers brief specifies it in detail: read an advert, extract level, years, degree, salary,
arrangement, contract, closing date, sponsorship, clearance, stages, warning signs, a two-sentence summary
and a fit note — **each fact carrying a quote that code verifies actually appears in the advert**. That
single constraint (every claim must be checkable against the text) is what makes AI acceptable here, and it
is why the feature, when built, should live beside `parse_job_page.py` rather than inside the scorer. The
folder `job_reader/` does not exist; the brief does.

---

## 17. Verification: what is proven, and how

### 17.1 The culture

This project's most unusual quality is that it **tests its own claims**, and when a claim cannot be tested it
says so. Three mechanisms:

1. **`verify/`** — a per-site verifier with a fixed check list, results written to `results.json` with a
   timestamp, plus `CHECKLIST.md` for the checks a human must do by eye.
2. **Selftests inside features** — `feature --selftest` builds fake data in a temp directory, runs assertions,
   prints `passed / failed`, and (in radar's case) proves the fake project is byte-identical afterwards.
3. **Unit suites** — `jobs_in/tests` (52), `apply/tests`, `wordings/tests`, `ai/test_ai_client.py`,
   `finders` update tests using `FINDER_ALL_PORTS`/`FINDER_PORT`.

### 17.2 `verify/verify_site.py`

779 lines, one `SITES` entry per site with the facts needed to check it: label, database path, finder path,
`db_env` override, log files, `total_re` (the regex that reads the site's own count out of the scraper's log),
`done_re`, host, `real_port`, `update_test`, the `required` coverage percentages per field (`job_id` 100,
`title` 100, `job_url` 100, `company` 98, `description` 95 for the two biggest), the `CONNECTOR_SPECS.md`
section name, `coverage_band`, the launcher name and an `apply_note` (only where one is needed).

Check groups (from `results.json`): **A — Data** (A1 unique ids, A2 key fields filled, A3 dates valid,
A4 links look right), **E — Combined** (the 7507 tab count equals the site's own finder), **F — Docs** (has a
section in the connector spec), plus per-site checks on the update path. Failures carry a plain instruction
("double-click run_finder_all.command", "add one to SITES in finders/all_sites/server.py").

`results.json` (24 Nov, 00:11) records the last real run; `manual_checks.json` records what must be done by
hand (Chrome steps, check pages). Because the databases in this checkout are placeholders, the verifier's
data checks cannot pass here — a fact worth stating rather than hiding.

### 17.3 What I ran on 18 December (measured)

| Test | Command | Result |
| --- | --- | --- |
| Compile everything | `py_compile` over 482 files | **0 failures** |
| Shortlist | `python3 shortlist.py --selftest` | **PASS** |
| Lifecycle | `python3 lifecycle.py --selftest` | **PASS** |
| Radar | `python3 server.py --selftest` | **182 passed, 0 failed** |
| Jobs In | `python3 -m unittest discover -s tests` | **52 tests OK** (37.5 s) |
| Gym | `python3 server.py --selftest` | **FAIL** `ValueError: Invalid literal for Fraction: '1,025'` at `gym/generators.py:498` |
| Dossiers | `python3 server.py --selftest` | **unrunnable**: missing `job_reader/make_fake_data.py` |
| Finder HTTP | `FINDER_PORT=7599 python3 server.py targetjobs` → GET | **HTTP 200**, 7,630-byte page, no traceback |

Environment: Python 3.11.2, stdlib only, no third-party packages installed (so anything needing `openpyxl`
or Playwright cannot run here), macOS-specific Keychain paths and `.app` launchers not exercised.

### 17.4 The gaps in verification

- **No test counts precision of the Strong band** (§14.2).
- **No end-to-end test of a filler against a live form** — by design, since it would mean submitting.
- **Two feature selftests are broken in this checkout** (gym, dossiers); both are real defects, one a genuine
  bug in a shipped generator, one a missing folder.
- **The finders' own update tests** need a real Chrome and network; only the page rendering was proven here.
- **`verify_site.py` cannot pass on placeholder databases** — the numbers in `results.json` are a historical
  record, not a current state.
- **Nothing verifies the launchers**, which is how stale `run*.command` files survived to 17 Dec.

---
# Part VI — Operations

## 18. Counts, volumes, sizes, and how to trust them

### 18.1 The numbers, with their provenance

Every number below is labelled with how it was obtained:

- `[Measured 18 Dec]` — I ran a command in this checkout today.
- `[Recorded]` — the project itself recorded it (a `REPORT.md`, a run summary, a `results.json`).
- `[Code]` — read directly from source.
- `[Estimate]` — arithmetic on recorded numbers, not measured.

**Repository** `[Measured 18 Dec]`

| Thing | Value |
| --- | --- |
| Repository size, working tree | 982 MB |
| The copy folder (`site-scraping-scripts-v2 copy`) | **358 MB** |
| Tracked files (whole repo) | 4,215 |
| Tracked files in the copy folder | 1,970 |
| Python files in the copy folder | 523 |
| Python lines in the copy folder | 133,685 |
| HEAD | `fe4a9c1` — "Update", 17 Dec 2026, single squashed commit |
| Branch analysed | `arena/edd527dd-job-dashboard-github-2` |

**Data files, top level of the copy folder** `[Measured 18 Dec]`

| File | Size | Rows |
| --- | ---: | ---: |
| `jobs_all.csv` | 74.7 MB | 224,233 (incl. header) |
| `jobs_unique_sectors - Copy.csv` | 55.9 MB | 204,429 |

The row counts match the recorded pipeline (`build_jobs_all` → 224,165 jobs; dedupe → 204,362 unique).
The CSV sizes are the reason the clone is large; they are the only complete copy of the collected corpus in
the repository.

**Databases that hold real rows** `[Measured 18 Dec]`

| Database | Size | Rows |
| --- | ---: | --- |
| `apply/apply.sqlite` | 4.5 MB | 1,629 jobs, **9,500 questions**, 0 answers, 0 fills, 1 fill_run |
| `apply/portals.sqlite` | 1.3 MB | 3,164 portals (= the Strong queue) |
| `apply/desk.sqlite` | 132 KB | 69 drafts, 1 queue row, 1 event, 0 track, 0 submitted, 0 system_tests |
| `apply/cvlab.sqlite` | 128 KB | all zero except 2 events |
| `apply/wordings/wordings.sqlite` | — | 6,312 questions, 1,390 collection runs |
| `prospects/prospects_jobs.sqlite` | 20 KB | 2 demo rows |
| `relevance/scores.sqlite` | 28 KB | **placeholder** (live file was ~67 MB) |
| `ai/ai.sqlite` | 28 KB | placeholder (4 answers, 3 days usage described) |
| every job database (`adzuna`, `ats`, `brightnetwork`, `civilservice`, …) | 20 KB each | placeholder only |

**Sizes of the app folders** `[Measured 18 Dec]`: `apply` 32 MB, `finders` 8.7 MB, `ai` 1.5 MB,
`mission_control` 605 KB, `gym` 532 KB, `jobs_in` 517 KB, `radar` 424 KB, `dossiers` 408 KB, `relevance`
196 KB, `Site Dashboard` 140 KB, `verify` 120 KB.

### 18.2 The pipeline counts (recorded)

| Stage | Jobs | Note |
| --- | ---: | --- |
| `build_jobs_all.py` output | 224,165 | 21 frozen sources |
| `dedupe.py` | 204,362 | −19,803 (14,882 cross-site/link, 4,921 same-site) |
| `merge_sectors.py` | 192,860 | 94.4 % of unique jobs got a sector |
| `uk_filter.py` | 144,715 UK / 57,191 not UK / 2,456 unclear | |
| `lifecycle.py` | 228,116 | open 8,722, stale 69,702, closed 10,954, unknown 138,738 — 25 frozen sources |
| `score.py` | 228,116 scored | Strong 3,164 / Possible 2,895 / Weak 15,533 / No 181,941 |

Two things to notice. First, **the lifecycle total (228,116) exceeds the deduped total (204,362)**: lifecycle
runs over 25 sources including four that `build_jobs_all` does not freeze (Indeed, LinkedIn, Gradcracker,
JobTeaser and others), so it also scores jobs that never enter the curated CSV. Second, **"unknown" is 61 %**
of lifecycle: for most jobs the site gives no closing date and the page was never re-checked, so the project
does not pretend to know whether they are open. The finders' "open" counts are therefore estimates built
from closing dates and last-seen dates, and each app says so.

### 18.3 Volumes that surprise people

- **224,000 adverts, ~200,000 unique, ~3,000 worth applying to.** The funnel is 1.5 %.
- **The largest single source is unregistered.** Indeed contributes 75,995 rows but has no `sources.py`
  entry (it was collected by a script that is not part of the registered set), so it appears in the CSVs and
  in scoring but not in the finders' All Sites list.
- **Only ~881 of 3,164 Strong jobs (28 %) sit on a platform with a filler.**
- **Zero applications have ever been submitted.**
- **The curated databases are empty in Git.** Every job `.sqlite` is a 20 KB placeholder with a README-like
  description; the real databases (hundreds of MB) are not tracked. Any analysis in this checkout is
  therefore a *code and document* analysis plus the two CSVs, not a query of live data. This is stated
  explicitly rather than glossed.

### 18.4 How to trust a number you find in this project

1. **Is it in a `REPORT.md`/`results.json` with a date?** Then it is a recorded measurement of that date.
2. **Is it in a README as prose?** Treat as intent, not measurement — several READMEs describe features that
   are not wired up.
3. **Is it computed by a script you can run?** Best case: run it. In this checkout the job databases are
   placeholders, so most will produce zero or fail.
4. **Is it in `check_sample.csv`?** No — that file's `alex_verdict` column is empty, so the accuracy of the
   scorer is unknown.
5. **Is it in the two CSVs?** Those are real: `wc -l` confirms them.

The project's own culture supports this: `systems.py` refuses to show a rung as working without a database row
or a verbatim quote, and `radar` labels its own date estimates. Extending that discipline to the READMEs is
the main documentation fix this project needs.

---

## 19. Environments: the owner's Mac, the Windows PC, this sandbox

### 19.1 The Mac (the only fully supported environment)

- **Python.** `venv-mac/bin/python` — a virtual environment at the copy folder's root; launchers use
  `../../venv-mac/bin/python` when it exists and fall back to `python3`.
- **Launchers.** `.command` files (double-click in Finder) and `Start All.app` / `Stop All.app`
  (AppleScript apps). `Start All.app` starts Mission Control, then curls `/open/jobs`, `/open/interview`,
  `/open/graduate-radar`, `/open/companies`; `Stop All.app` stops jobs, then whatever is listening on the
  known ports, then Mission Control.
- **Chrome.** Several dedicated profiles driven over CDP: 9222 Bright Network, 9223 shared, 9224 apply,
  9230 findajob, 9235 policy chrome-only, 9240 tests, 9250 jobteaser. `open_chrome_apply.command` opens the
  apply profile. The finders' Chrome instructions assume these ports exist.
- **Keychain.** Application passwords live in the macOS Keychain; `keychain.py` is the only accessor.
- **AI proxy.** `~/.omniroute/` holds the provider database and the local proxy on 20128.

### 19.2 The Windows PC (partially supported)

- `.bat` equivalents exist for every `.command` in `Site Dashboard/` and for the features.
- **Missing on Windows:** the Keychain (so the account-creation flow cannot store passwords), the `.app`
  launchers, and any code path that assumes `/Applications/Google Chrome.app`. Chrome ports still work if
  Chrome is launched with `--remote-debugging-port`.
- **Root-level `.bat` files are stale** (§21): they point at `site-scraping-scripts/` without the `-v2 copy`
  suffix and at ports that no longer match.
- Practically: the scraping and the finders work; the apply stack's credential handling does not.

### 19.3 This sandbox (Linux, headless)

What works here `[Measured 18 Dec]`:

- Python 3.11.2, **stdlib only**, no third-party packages installed. Anything importing `openpyxl`
  (`dropdowns.xlsx` handling) or Playwright cannot run.
- `py_compile` over 482 files: clean.
- Pure-logic selftests: `shortlist`, `lifecycle`, `radar` (182 checks), `jobs_in` (52 tests).
- A finder can be started and served: `FINDER_PORT=7599 python3 server.py targetjobs` returned HTTP 200 and
  a 7,630-byte page.

What cannot work here:

- Anything needing a real Chrome, CDP, the Keychain, macOS `open`, or a logged-in UniHub session.
- Any analysis of the live job databases — they are placeholders.
- `gym --selftest` (bug) and `dossiers --selftest` (missing folder), independent of the sandbox.
- Windows `.bat` and macOS `.command` files (not executable/testable here).

The sandbox finding is therefore: **the archive is internally consistent and compiles cleanly; the parts that
are self-contained and pure-Python are healthy, and the two broken selftests are genuine defects in the
repository, not artefacts of the environment.**

### 19.4 Port bookkeeping as an environment problem

The project has no port registry; ports are literals in eight different kinds of file. The verified map is in
Appendix B. The drift pattern is always the same: a feature's `feature.json` was written first with a `86xx`
port, the code later defaulted to `76xx`, Mission Control was written against whatever existed that week, and
the launcher sometimes uses a third value (`DESK_PORT=7513` vs `desk.py` default `8513`). On a single machine
this only causes confusion; on two machines it causes "it works on my Mac" reports.

---

## 20. Conventions, rules and safety, in full

`CLAUDE.md` §17 lists 34 rules. This section does not repeat them; it explains the *reasoning* behind the
ones that shape every decision, and lists the conventions that are not written anywhere else.

### 20.1 The three absolute rules

1. **Never submit an application.** Every filler fills and stops; Oleeo's per-page SUBMIT button is handled by
   waiting for the human. This is not a technical limit, it is a scope decision, and it is the reason the
   project is safe to run unattended.
2. **Never write to a source database.** Finders read with `mode=ro`, the desk re-reads, relevance scores into
   its own file, jobs_in opens source databases read-only, radar proves byte-identity in its selftest.
3. **Never delete collected rows.** Jobs go *stale* or *closed*, never away. `dedupe` marks copies rather than
   removing them; `lifecycle` adds a status.

### 20.2 The read-only contract, mechanically

| Reader | Opens | Never does |
| --- | --- | --- |
| finders (`server.py`) | the site DB, `mode=ro` | create tables, update rows |
| All Jobs (7524) | each finder's own module | keep a copy of the data |
| desk | scores, lifecycle, portals, source DBs | change scoring or lifecycle |
| relevance | source DBs, lifecycle, dedupe | touch source DBs |
| jobs_in | source DBs + `data/jobs_in.sqlite` | delete or edit source rows |
| radar / gym / dossiers | job DBs | write anything except their own state |

The only databases that are *written* by an app are `user_data/*.sqlite` (ratings), `apply/apply.sqlite`
(questions/answers/fill_runs), `apply/desk.sqlite` (statuses, drafts), `apply/cvlab.sqlite`,
`apply/wordings/wordings.sqlite`, `gym/data/gym.sqlite`, `radar/data/radar.sqlite`,
`dossiers/dossiers.sqlite`, `jobs_in/data/jobs_in.sqlite`, `ai/ai.sqlite`, and `ai/account.json`.

### 20.3 Conventions not written down elsewhere

- **File naming.** A site's folder is its key (`targetjobs/`), its script is `targetjobs.py` (or
  `<key>_full.py` when a "full" variant exists), its database is `<key>.sqlite`, its CSV `<key>.csv`, its log
  `last_run.log` / `last_scrape_from_finder.log`, its finder `finders/sites/<key>.py` + `<key>.html`.
- **Job ids.** `job_id` is the site's own id, as a string; the composite key is `(source, job_id)`; user-facing
  keys are `site:job_id` (desk, gym, dossiers) but ratings use `LABEL|job_id` (finders). The inconsistency is
  real and is a trap (§21).
- **Dates.** `YYYY-MM-DD` in files and databases; `DD Mon YYYY` in the human documents ("24 Nov 2026"); an
  empty string, never `NULL`, when a date is unknown — except where SQLite returns `null as first_seen`.
- **Money.** Salary stays as the site wrote it (a string). The project never parses a salary into a number,
  because ranges, "competitive", "£25k–£30k pro rata" and daily rates do not survive it.
- **Counts.** Thousands separators are printed with `,` in logs and pages because the owner reads them; the
  regexes that parse them (`([\d,]+)`) then strip the comma before `int()` — except in the gym bug where they
  do not.
- **Logs.** One line per job, `[n/N] <id> <title>`, then `Summary: …`. This format is a contract: the finders'
  `COUNTS_RE`/`TOTAL_RE`, verify's `total_re` and jobs_in's progress parsing all depend on the wording.
- **Exit codes.** 0 done, 1 failed, 2 stopped by the user. Jobs In and the finders distinguish them.
- **The `--selftest` convention.** Every feature has one; it must create its own fake data in a temp dir,
  never touch real files, and print `passed / failed`.
- **Placeholders.** Committed databases contain no personal data; each has a "Database placeholder" README
  paragraph saying what the live file holds. `user_data/` is the same.
- **Evidence labels in documents.** `[Measured]`, `[Recorded]`, `[Code]`, `[Inferred]`, `[Estimate]` — the
  vocabulary this pair of documents uses, and the reason the pair can be trusted where prose cannot.

### 20.4 Safety surface, honestly

**Good:** bound to 127.0.0.1 everywhere; POST endpoints check `Origin` when present and the desk's
`cvlab/security` enforces Host/Origin; advert text is escaped and only http(s) links become clickable; static
paths are resolved and confined; passwords only in the Keychain; CI-free, no telemetry, no external calls
except the job sites themselves and the local AI proxy.

**Weak:** a POST with no `Origin` and no `Referer` is accepted (local programs can post); some servers do not
check `Content-Type`; the feature manifest ports make it easy to open a second instance on a different port
with the same database; and the `apply*` folders each contain a copy of `apply.sqlite`, so a stray script can
write 4.5 MB of test data into a tracked file — which has already happened once.

---

## 21. Known issues, contradictions and traps

Ordered by how much damage they can do to a reader or a returning owner. Each has: what it is, the evidence,
the consequence, the fix.

1. **`feature.json` ports contradict the code.** Manifests say 8610/8620/8630/8640; the servers default to
   7610/7620/7630/7640 and Mission Control links to the 76xx ones. *Consequence:* two instances, two
   databases, confusing "my data disappeared". *Fix:* one `ports.py`, or manifests used as the only source.
2. **Mission Control does not implement its own plug-in contract.** Its brief specifies discovery of
   `*/feature.json`, `/api/health` and `/api/summary`, cards and action links, and tolerating broken features.
   The code has hard-coded links and no cards. *Consequence:* the "one home" idea is decorative; four
   features expose APIs nobody calls. *Fix:* ~200 lines in `mission_control/server.py`.
3. **`DESK_PORT` 7513 vs `desk.py` default 8513.** Launchers and Mission Control use 7513; the script alone
   uses 8513. *Consequence:* two desks, two `desk.sqlite`s if both run. *Fix:* one default.
4. **Civil Service closure by deletion.** A job removed from the site is deleted from the database on a full
   run, so the project cannot tell "closed" from "never existed". *Fix:* keep the row, mark it closed.
5. **Frozen source lists, in two places with different membership.** `build_jobs_all.py` freezes 21 sources,
   `lifecycle.py` freezes 25. *Consequence:* the CSV and the lifecycle/scoring totals disagree (224,165 vs
   228,116). *Fix:* one `SOURCES` registry.
6. **Stale root launchers.** `run*.command` / `.bat` at the repo root point at `site-scraping-scripts/`
   (no `-v2 copy`), i.e. the outdated folder, and at old ports. *Consequence:* a returning owner runs the
   wrong code. *Fix:* delete them; `Site Dashboard/` is the real launcher set.
7. **CDP port 9223 is hard-coded in several places** as "the shared Chrome", while Bright uses 9222 and apply
   uses 9224. *Consequence:* two tools drive one browser and fight. *Fix:* a single CDP map.
8. **Two rating stores.** All Jobs writes `user_data/user.sqlite` (Label|job_id); the desk writes
   `desk.sqlite` statuses (`site:job_id`). Nothing joins them. *Consequence:* "loved but never applied",
   "applied but never rated". *Fix:* one ratings table with both keys.
9. **Label vs key inconsistency.** Scores/lifecycle/shortlist use the `source` key; the finders' UI uses the
   human label; ids are `site:job_id` here and `LABEL|job_id` there. *Consequence:* joins that look right
   return nothing. *Fix:* ids always `source:job_id`, labels only for display.
10. **A dead import to `../finder`.** Some finder code still imports the pre-merge path. *Consequence:*
    import error only in the paths that hit it — which is why `py_compile` passes but a page can fail.
11. **`openpyxl` dependencies** on the `.xlsx` wordings/dropdown files. *Consequence:* crashes on a machine
    with no packages (including this sandbox). *Fix:* read the CSV, or vendor a reader.
12. **`jobs_unique_sectors.csv` is missing.** Only `jobs_unique_sectors - Copy.csv` exists; scripts that look
    for the plain name fail. *Consequence:* a broken pipeline step after a fresh clone. *Fix:* rename or symlink.
13. **Committed personal data in `user_data/` and `applicant.json`.** Names, addresses, education; the
    repositories are public. Placeholders exist for databases but not for every JSON. *Fix:* template files
    plus `.gitignore`.
14. **`gym --selftest` fails** (`Fraction('1,025')`, `generators.py:498`) — a thousands separator parsed as a
    number. *Fix:* strip separators before `Fraction`.
15. **`dossiers --selftest` cannot run** — `job_reader/make_fake_data.py` does not exist because `job_reader/`
    was never built. *Fix:* build it, or point the selftest at `dossiers/make_fake_data.py`.
16. **READMEs over-promise.** The Apply Desk, Dossiers and Mission Control READMEs describe screens and flows
    that are not wired up ("Open apply page", "Start applying", feature cards, the AI Job Reader).
    *Consequence:* a reader believes features exist. *Fix:* mark each unbuilt item "planned" in the README.
17. **W4MP has no `first_seen`/`last_seen`.** *Consequence:* it cannot show "gone" or "new", and the combined
    page must special-case it.
18. **`PRODUCT.md` says Flask.** The whole project is stdlib `http.server`. *Consequence:* a reader installs
    Flask and wonders. *Fix:* correct the line.
19. **The stray `43462000` `.docx`** at the copy folder's root, plus `dropdowns copy.xlsx` — untracked-looking
    junk that is actually tracked. *Consequence:* noise in every file listing. *Fix:* remove.
20. **Five parallel `apply*` copies** with their own 4.5 MB databases. *Consequence:* confusion about which is
    live, and test data in tracked files. *Fix:* keep `apply/`, archive the rest outside Git.
21. **The scorer's accuracy is unmeasured** while everything downstream trusts the Strong band. *Fix:* fill in
    `alex_verdict` for 100 rows.
22. **`check_sample.csv` is unmarked**, which is the same issue as 21 and the reason it is stated twice: it is
    the most consequential unknown in the project.
23. **`verify_site.py` cannot pass on placeholder databases**, yet `results.json` sits there looking current.
    *Fix:* date-stamp it in the file name or the header.
24. **Ports appear in eight file types** (`.command`, `.bat`, `.app`, `feature.json`, `server.py`, `desk.py`,
    `README`, `ARENA_BRIEF`). *Fix:* the registry in issue 1.
25. **`Start All.app` depends on `curl` and on Mission Control being up** before the apps are started; if MC
    fails, `Stop All.app` still stops ports, so it degrades predictably — a rare case where a fragile design
    degrades well.

---

## 22. What I ran on 18 December 2026 (test log)

### 22.1 Sequence

```bash
git rev-parse HEAD                      # fe4a9c1… (single squashed commit)
git ls-files | wc -l                    # 4,215
find "site-scraping-scripts-v2 copy" -name '*.py' | wc -l        # 523
python3 -m py_compile $(all 482 non-apply-copy files)            # 0 failures
python3 shortlist.py --selftest                                  # PASS
python3 lifecycle.py --selftest                                  # PASS
python3 radar/server.py --selftest                               # 182 passed, 0 failed
cd jobs_in && python3 -m unittest discover -s tests              # 52 tests OK (37.5 s)
python3 gym/server.py --selftest                                 # FAIL Fraction('1,025')
python3 dossiers/server.py --selftest                            # error: no job_reader/make_fake_data.py
cd finders && FINDER_PORT=7599 python3 server.py targetjobs      # HTTP 200, 7,630 bytes
```

### 22.2 What each result means

- **`py_compile` clean over 482 files** — the archive is syntactically consistent; the 17 Dec squash did not
  leave a half-merged file behind. Strong signal for a 133,000-line tree.
- **`shortlist --selftest` PASS** — the shortlist builder (230 lines) produces a correct shortlist from fake
  data; this is the earliest stage of the human workflow.
- **`lifecycle --selftest` PASS** — the nine-rule open/stale/closed classifier behaves as specified, which
  matters because 61 % of jobs land in "unknown" and the rules carry all the weight.
- **`radar --selftest` 182/0** — the best-tested app: watchlist CRUD, matching rules ("Deloitte Digital" ≠
  "Deloitte"), CSV export, ICS with stable ids, and a byte-identity proof that the fake job project was not
  modified. This is the model the other features should follow.
- **`jobs_in` 52/52** — the control room's logic (due-ness, needs-you detection, pause/resume, plan) is
  verified against fake finders on temporary ports without touching a job site. The suite takes 37.5 s.
- **`gym` FAIL** — `gym/generators.py:498` builds a Fraction from a formatted string ("1,025"). The numerical
  test generator therefore crashes on any dataset that crosses a thousands separator. Reproducible, real,
  fixable in one line. It means "the gym works" cannot be claimed today.
- **`dossiers` unrunnable** — `selftest.py` expects `job_reader/make_fake_data.py`; `job_reader/` was specified
  in the brief and never built. The Dossiers app itself may work; its proof cannot run.
- **Finder HTTP 200** — the shared server starts, resolves a site block, reads a (placeholder) database
  without crashing, and renders a complete page. This is the only end-to-end runtime proof available here,
  and it covers the most-copied code in the repository.

### 22.3 What is still unproven

- Any page that needs a real job database (all of them, in this checkout).
- Any scraper (network + in several cases Chrome and a logged-in session).
- Any filler (needs Chrome and a real form; by design nothing would be submitted).
- The launchers (`start_process` was not used on the `.command`/`.bat`/`.app` files).
- The Windows path.
- The AI proxy (127.0.0.1:20128 not present here).
- The relevance scorer at scale (no live `scores.sqlite`; placeholder only).

### 22.4 If I had another hour

1. Fix the gym Fraction bug (one line) and re-run its selftest — turns a red test green.
2. Add a `dossiers/make_fake_data.py` fallback so the Dossiers selftest runs.
3. Write `mission_control` feature discovery (~200 lines) and prove it with a fake feature.
4. Fill `alex_verdict` for 100 rows and compute band precision.
5. Delete the stale root launchers and the `apply*` duplicates from Git.

---

## 23. Roadmap and open work

### 23.1 What the project itself says is next

From `jobs-to-do.md`, `BUILD_PLAN.md`, `PROJECT_VISION.md`, the four `ARENA_BRIEF.md` files and the feature
READMEs, in the order the owner seems to want them:

1. **The AI Job Reader** (`job_reader/`, 7640) — specified in full in `dossiers/ARENA_BRIEF.md`, quoted
   verification of every extracted fact, no folder yet. This is the largest specified-but-unbuilt piece.
2. **Mission Control plug-in contract** — discovery, health, cards, action links; a documented contract that
   four features already implement on their side.
3. **The County/Government connectors** — `HANDOVER_gov_sources.md` and `HANDOVER_policy_sources.md` describe
   sources (local government, regulators, think tanks) that are listed but not registered; `SOURCES_LIST.md`
   tracks the long tail.
4. **The apply stack's unproven fillers** — 55 modules, 24 of them never tried on a real form; `employer.py`
   (the board→employer handover) is the least proven and covers the largest unknown block (1,219 jobs).
5. **Fill in the 100-row accuracy sample** — the cheapest measurement in the project and the one that makes
   the Strong band mean something.

### 23.2 What I would put first, and why

| Priority | Work | Why | Size |
| ---: | --- | --- | --- |
| 1 | Fix `gym` Fraction bug; restore `dossiers` selftest | A red test in the flagship practice app; both are small | hours |
| 2 | One port registry + `SOURCES` registry | Removes traps 1, 3, 5, 7, 24 at once | a day |
| 3 | Mission Control discovery + cards | Makes the four feature APIs pay off; turns the home page into a home | a day |
| 4 | Accuracy sample (100 rows) | Converts the central claim into a measurement | an hour of reading |
| 5 | Civil Service soft-close | Stops losing history on every full run | hours |
| 6 | Unify ratings (two stores, two id formats) | Removes trap 8 and 9 together | a day |
| 7 | Remove stale launchers, `apply*` duplicates, junk files | Cuts the surface a returning owner must ignore | an hour |
| 8 | `job_reader/` per the brief | The biggest new capability, and the brief is already written | a week |

### 23.3 What should *not* be built

- **Auto-submit.** It would break the one rule the owner stated most clearly, and nothing in the project needs
  it.
- **A web-hosted version.** The whole design rests on 127.0.0.1, local files, a local Chrome and a Keychain.
- **More sources before the existing ones are proven.** 28 registered sources, 10 unregistered with data, and
  the biggest contributor (Indeed, 75,995) has no connector. Adding a 29th is the least valuable next thing.
- **A rewrite.** The tree compiles cleanly, the selftests that can run do run, and the architecture (read
  layer / derived layer / presentation layer) is sound. The problems are bookkeeping, not structure.

### 23.4 The one-paragraph version

The project is a working, honest, unusually well-documented pipeline from "scrape 28 job sites" to "3,164
jobs worth reading", with a rich local UI and an application stack that fills forms but never submits. Its
strengths are read-only discipline, self-verification, and documents that state their own limits. Its
weaknesses are bookkeeping (ports, source lists, ids, two rating stores), two broken tests, a home page that
does not do what its brief says, and one unmeasured number — the accuracy of "Strong" — on which everything
downstream rests.

---
# Part VII — Reference

## 24. Glossary

Terms as this project uses them. Where a word has a looser general meaning, the project's specific meaning is
given.

**Advert / job page** — the employer's or board's individual posting page. The scraper's unit of work; the
scorer's unit of judgement.

**All Jobs (7524)** — the combined page across all sites. Keeps no copy of the data; asks each site's finder
for its jobs so that open/closed rules live in one place.

**All Sites (7507)** — the tabbed page that hosts every site finder, starting each one on demand and stopping
only the children it started.

**Apply Desk (7513)** — the queue-and-work page for the Strong band: advert, tailored CV, cover letter,
questions, status, "Open form and fill".

**ATS (applicant tracking system)** — the software behind an employer's application form: Workday, Greenhouse,
Oleeo, Oracle, SmartRecruiters, iCIMS, SuccessFactors, Pinpoint, Workable, Ashby, Teamtailor, etc. A "filler"
is one module per ATS.

**Band** — the scorer's verdict: Strong / Possible / Weak / No.

**Board** — a job site that aggregates other employers' adverts (Prospects, TARGETjobs, Milkround, GradFind…),
as opposed to an employer's own ATS.

**`build_jobs_all.py`** — freezes 21 sources into `jobs_all.csv`/`jobs_all.sqlite`. "Freezes" because the list
is hard-coded in the script.

**CDP (Chrome DevTools Protocol)** — how the project drives Chrome. Ports 9222–9250, one per purpose
(Appendix B).

**Chrome profile** — a separate Chrome user-data-dir per purpose, so a logged-in session on one job site is
never disturbed by another. `open_chrome_apply.command` opens the apply one (9224).

**`clean()`** (`common.py`) — the normaliser every scraper uses: whitespace, entities, encoding artefacts,
empty-to-"" behaviour.

**Closing date** — the advert's own deadline, when the site gives one. Absent for most sites, which is why
"unknown" dominates lifecycle.

**Combined page / combined app** — the All Jobs page (7524), or the All Sites host (7507), depending on
context. The project uses "combined" for both; Appendix B disambiguates by port.

**`CONNECTOR_SPECS.md`** — the per-source specification: how the site is read, its options, its measured
totals, known awkwardness. 1,452 lines, sections 1–17 plus G1–G5.

**Connector** — a source's scraper plus its `sources.py` entry plus its spec section. "Registered" means it has
a `sources.py` entry.

**`copies` / duplicate** — the same job advertised on two sites, or twice on one site. `dedupe.py` marks rather
than removes: `dup=1` on the copy, the surviving row keeps `dup=0`.

**CSV placeholders** — not a term the project uses; here it means the two big CSVs (`jobs_all.csv`,
`jobs_unique_sectors - Copy.csv`), the only complete corpus in Git.

**DB placeholder** — a committed `.sqlite` containing a "Database placeholder" description and no rows. Every
job database in Git is one.

**`DESK_PORT`** — the environment variable the launchers set to 7513; `desk.py`'s own default is 8513. A trap.

**`dup`** — the dedupe flag. `dup=0` = the row to keep.

**`feature.json`** — a feature app's manifest: key, label, port, start, order, job/company action paths.

**Filler** — a module that fills one ATS's form and stops before Submit. 55 modules in `apply/fillers/`.

**Finder** — a per-site local web page. `finders/server.py` + `finders/sites/<key>.py` + `<key>.html`.

**"Frozen source list"** — a hard-coded list of sources inside a script (`build_jobs_all.py`: 21,
`lifecycle.py`: 25) that must be edited by hand and has drifted.

**`full` variant** — a scraper that reads the whole catalogue (`prospects_full.py`, `milkround_full.py`,
`jobsgopublic_full.py`) as opposed to a search-page scraper.

**Gov common (`gov_common.py`)** — shared helpers for the public-sector sources: XML feeds, JobTrain,
applicationWorkflow, NHS-form detection.

**Graduate Radar (7620)** — the year-at-a-glance watchlist for employers' annual schemes.

**`[high]` / `[low]` confidence** — the scorer read the advert, or only the title.

**Indeed gap** — 75,995 rows in the corpus with no registered connector and no finder.

**`job_id`** — the site's own id for the advert, stored as a string. Composite key `(source, job_id)`.

**Job key** — the user-facing id, `site:job_id` — used by the desk, gym and dossiers. Ratings use
`LABEL|job_id` instead. A trap.

**Job Gym (7610)** — the practice app: numerical, verbal, SJT, logical, interviews, STAR stories, dates,
progress.

**Jobs In (7640)** — the control room: per-site freshness, update plans, pause/resume, run history.

**Keeper / survivor** — the row `dedupe.py` keeps when two adverts are judged the same job.

**Label** — the human-readable site name (`TARGETjobs`), as opposed to the source key (`targetjobs`).

**Ladder (six rungs)** — `systems.py`'s per-ATS proof model: *Ran* / *Noted* / *Never tried*, each with
evidence, never upgraded without a database row or a verbatim quote.

**Lifecycle** — `lifecycle.py`'s nine rules that classify every row open / stale / closed / unknown.

**`live_reload.py`** — the module that makes finders pick up a changed database on refresh and restart on a
changed Python file.

**Match score** — `learn.py`'s learned score (starts at 50, adjusts from ratings), shown in All Jobs beside the
rule score.

**Mission Control (7600)** — the home page and app launcher. Currently a link table, not the plug-in host its
brief describes.

**`Noted` rung** — proven only by a quote in `FILLERS.md`/`HANDOVER_fillers.md`, re-verified on every page load.

**NHS Jobs / NHS Scotland** — the two health-service sources; XML API and JobTrain respectively.

**"Nothing is deleted"** — the corpus rule: rows go stale/closed, never away. The one exception is Civil
Service, which deletes on a full run.

**Owner / Alex** — the single user. Every design decision is calibrated to one person's workflow.

**`parse_job_page.py`** — the generic advert parser: strips boilerplate, finds salary, closing date, level.

**Placeholder rule** — committed databases and personal files carry no personal data; the live file's contents
are described in prose instead.

**Portal** — the ATS behind a specific job's apply link, resolved into `portals.sqlite` (3,164 rows) with the
method used to find it.

**`profile.json`** — the owner's preferences, the scorer's only preference input.

**Prosple / GradFind / Give a Grad a Go / W4MP** — the smaller boards; each has a distinct awkwardness
(worldwide pool, numeric id sweep, own portal, no `first_seen`).

**Provider connection** — an entry in `~/.omniroute/storage.sqlite` selecting an AI account; only ids and names
are ever read by the UI.

**Public bodies** — the source covering regulators, agencies, museums, etc.

**Read-only discipline** — the rule that finders, desk, jobs_in, radar, gym and dossiers never write to a source
database.

**`reason_text`** — the table holding the human sentence behind each score reason (34,816 rows).

**Registered source (28)** — has a `sources.py` entry. Unregistered-with-data (10) does not.

**`run_finder_all.command`** — starts the combined app (7507) directly, bypassing Mission Control.

**Selftest** — `--selftest`: build fake data in a temp dir, assert, print passed/failed, touch nothing real.

**`shortlist.py`** — builds the human shortlist from scores and lifecycle, with its own selftest.

**SITE block** — the `finders/sites/<key>.py` module namespace that configures the shared finder for one site.

**`sources.py`** — the 28-entry registry: key, label, icon, dir, script, db, csv, status.

**Stale** — a job whose `last_seen` is older than the site's last full run; the finder shows it as gone.

**Strong queue** — the 3,164 Strong, non-duplicate, non-closed jobs that the Apply Desk shows.

**`system_tests`** — the table of tests on real addresses; a *test* on a fake page never counts as a rung.

**Tailored CV** — the one-page PDF the desk builds from `me/cv.json` by rules only, adding no new text.

**`TOTAL_RE` / `COUNTS_RE`** — regexes that read the site's own job count and per-job lines out of a scraper's
log. The log format is a contract.

**Tracker** — the desk's status page (counts, deadlines, applied list), distinct from the Jobs In control room.

**`unknown`** — the lifecycle status for 61 % of rows: no closing date and never re-checked. The project never
pretends otherwise.

**UK filter** — `uk_filter.py`: UK / not UK / unclear, using place names, `PLACES` learned from
`jobs_browse.sqlite`, and a `UK_TOWNS` override set.

**User DB** — `user_data/user_<key>.sqlite` (finders) and `user_data/user.sqlite` (All Jobs): ratings and
settings. Two stores, one for the site pages and one for the combined page.

**`venv-mac`** — the Mac virtual environment the launchers prefer.

**`verify_site.py`** — the per-site verifier: A (data), E (combined), F (docs) check groups, written to
`results.json`.

**Wordings** — the read-only collection of questions employers really ask (6,312 questions, 1,390 runs).

**`why_blank`** — the Systems page's explanation for a form field the filler could not fill; part of the
scrubbed fix report.

---

## Appendix A — File inventory (top level of the copy folder, 115 entries)

**Documents (12):** `README.md`, `HANDOVER_gov_sources.md`, `HANDOVER_policy_sources.md`,
`lifecycle_report.md`, plus inside apps: `verify/CHECKLIST.md`, `apply/DESK_README.md`, `apply/FILLERS.md`,
`apply/SYSTEMS.md`, `apply/PORTALS_REPORT.md`, `apply/NEW_SOURCE_PLATFORMS.md`, `relevance/{README,REPORT,
AI_STEP}.md`, `wordings/README.md`. Repo root has a further 15 (`CLAUDE.md`, `DETAILED_CLAUDE.md`,
`CONNECTOR_SPECS.md`, `PROJECT_VISION.md`, `BUILD_PLAN.md`, `PRODUCT.md`, `jobs-to-do.md`,
`BRAINSTORM_LOG.md`, `SOURCES_LIST.md`, `CONNECTOR_TERMINAL_DESIGN.md`, `DETAILED_SUMMARY.md`,
`CLAUDE 2.md`, …).

**Core Python (26):** `common.py`, `gov_common.py`, `sources.py`, `live_reload.py`, `level_rules.py`,
`key_terms.py`, `browse_terms.py`, `uk_filter.py`, `build_jobs_all.py`, `dedupe.py`, `merge_sectors.py`,
`build_browse_db.py`, `browse.py`, `graduate.py`, `shortlist.py`, `lifecycle.py`, `dashboard.py`,
`parse_job_page.py`, `fill_descriptions.py`, `scan_employers.py`, `build_companies_house.py`,
`match_companies_house.py`, `company_counts.py`, `exact_matches.py`, `make_site_sheets.py`.

**Data files at top level:** `jobs_all.csv` (74.7 MB), `jobs_unique_sectors - Copy.csv` (55.9 MB),
`companies.csv/.xlsx`, `companies - before deduplication.xlsx`, `companies_dedup.xlsx`,
`companies_merged.xlsx`, `dedupe_check.xlsx`, `exact_matches_log.csv`,
`jobs_unique_sectors_graduate_divided.xlsx` (+`_trimmed`), `brightnetwork.xlsx`, `level_rules.json`
(and `.py`), and the placeholder databases `jobs_all.sqlite`, `jobs_dedup.sqlite`, `jobs_browse.sqlite`,
`lifecycle.sqlite`, `shortlist.sqlite`, `descriptions_filled.sqlite`, `companies_house.sqlite`.

**Sites (33 folders):** adzuna, ats, brightnetwork, careerjet, charityjob, civilservice, cvlibrary,
efinancialcareers, eurobrussels, findajob, findwork, giveagradago, gradcracker, gradfind, indeed, intl_orgs,
jobteaser, jobsac, jobsgopublic, jooble, linkedin, milkround, myjobscotland, nhsjobs, nhsscotland,
policy_orgs, prospects, prosple, public_bodies, public_extra, reed, serpapi, smartrecruiters, studentjob,
targetjobs, totaljobs, unihub, w4mp, workable.

**Apps (13):** `finders/`, `mission_control/`, `jobs_in/`, `gym/`, `radar/`, `dossiers/`, `relevance/`,
`apply/`, `apply_test_v2/`, `apply-v2/`, `apply-exp1/`, `apply_lab/`, `apply_lab_copy/`, `agentfill/`,
`verify/`, `ai/`, `tools/`, `requirements/`.

**Launchers:** `run_finder_all.command`, `run_finder_all.bat`, `Site Dashboard/` (34 launchers),
`Start All.app`/`Stop All.app` at repo root.

**Junk / stray:** `43462000` (a `.docx`), `dropdowns copy.xlsx` (inside wordings), `__pycache__`,
`arena_samples/`, `arena_job_scrapers/` (a separate small project), `arena_handoff/`, `file/`.

---

## Appendix B — Ports and CDP map (code-verified)

### B.1 HTTP servers

| Port | App | Source |
| ---: | --- | --- |
| 7502 | legacy browse | `browse.py` |
| 7503 | legacy graduate | `graduate.py` |
| 7505 | Bright Network finder | `finders/bright/` |
| 7506 | UniHub finder | `finders/unihub/` |
| 7507 | **All Sites** | `finders/all_sites/server.py` |
| 7508 | Prospects finder | `finders/sites/prospects.py` |
| 7509 | TARGETjobs finder | `finders/sites/targetjobs.py` |
| 7510 | Milkround finder | `finders/sites/milkround.py` |
| 7511 | eFinancialCareers finder | `finders/efinancialcareers/` |
| 7512 | relevance viewer | `relevance/view.py` |
| 7513 | **Apply Desk** | `DESK_PORT`; `desk.py` default 8513 |
| 7520 | NHS Jobs | `finders/sites/nhsjobs.py` |
| 7521 | NHS Scotland | — |
| 7522 | Jobs Go Public | — |
| 7523 | Public bodies | — |
| 7524 | **All Jobs (combined)** | `finders/jobs/server.py` |
| 7525 | GradFind | — |
| 7526 | Give a Grad a Go | — |
| 7527 | Prosple | — |
| 7528 | W4MP | — |
| 7529 | Civil Service Jobs | — |
| 7530 | Policy organisations | — |
| 7600 | **Mission Control** | `mission_control/server.py` |
| 7610 | Gym (manifest 8610) | `gym/feature.json` |
| 7620 | Radar (manifest 8620) | `radar/feature.json` |
| 7630 | Dossiers (manifest 8630) | `dossiers/feature.json` |
| 7640 | Jobs In (manifest 8640) | `jobs_in/feature.json` |
| 7640 | AI Job Reader (planned) | brief only |
| 8513 | `desk.py` own default | code |
| 8540 / 8542 | `apply_lab` | code |
| 20128 | AI proxy (local, not this project) | `ai/ai_client.py` |

### B.2 CDP ports

| Port | Purpose | Opened by |
| ---: | --- | --- |
| 9222 | Bright Network | `finders/bright/open_chrome*` |
| 9223 | shared / Milkround / eFinancialCareers | several scripts (hard-coded) |
| 9224 | apply Chrome | `apply/open_chrome_apply.command` |
| 9230 | findajob | site script |
| 9235 | policy orgs, chrome-only | site script |
| 9240 | tests | test harness |
| 9250 | JobTeaser | site script |

---

## Appendix C — Database and table inventory

### C.1 The canonical job table

```sql
CREATE TABLE jobs (
  job_id       TEXT NOT NULL,
  source       TEXT NOT NULL,
  title        TEXT,
  company      TEXT,
  location     TEXT,
  salary       TEXT,
  description  TEXT,
  posted_date  TEXT,
  closing_date TEXT,
  job_url      TEXT,
  apply_url    TEXT,
  raw_record   TEXT,
  first_seen   TEXT,
  last_seen    TEXT,
  PRIMARY KEY (source, job_id)
);
CREATE TABLE api_calls (source TEXT, day TEXT, calls INTEGER, PRIMARY KEY (source, day));
```

Extras seen in specific databases: `job_order` (Prospects, and any site with a live ordering), `job_tags`
(facets), `job_details`, `job_seen`, `runs`, `connector_closed`, `connector_progress`, `org_runs`,
`gradfind_id_probe`, `employer_runs`, `slug_status`.

### C.2 Tables per application database

| Database | Tables (rows in this checkout) |
| --- | --- |
| `apply/apply.sqlite` | `jobs` 1,629 · `questions` 9,500 · `answers` 0 · `fills` 0 · `fill_runs` 1 · `fact_links` 0 |
| `apply/portals.sqlite` | `portals` 3,164 |
| `apply/desk.sqlite` | `drafts` 69 · `queue` 0 · `track` 0 · `events` 1 · `submitted_applications` 0 · `system_tests` 0 · `auto_fill_queue` 1 · `meta` 1 |
| `apply/cvlab.sqlite` | `adverts, answer_bank, builds, dup_member, dup_split, gap_decisions, job_field, job_pick, letters, qgroup_answer, qgroup_split, sent, sent_events, statements, watch, events` — all 0 except `events` 2 |
| `apply/wordings/wordings.sqlite` | `questions` 6,312 · `collection_runs` 1,390 |
| `relevance/scores.sqlite` | `scores` (228,116 live) · `reason_text` (34,816) · `sites` (25) · `meta` — placeholder here |
| `lifecycle.sqlite` | per-job status (228,116 live) — placeholder |
| `shortlist.sqlite`, `jobs_browse.sqlite`, `jobs_all.sqlite`, `jobs_dedup.sqlite`, `descriptions_filled.sqlite` | derived outputs — placeholders |
| `gym/data/gym.sqlite` | `attempts, sessions, srs, seen, answers, examples, interviews, plan_done, jobsets, ai_questions, kv` |
| `radar/data/radar.sqlite` | `entries, matches, scan_state, checks, seed_state, settings, notified` |
| `dossiers/dossiers.sqlite` | AI cache, notes, `choice`, `alias` |
| `jobs_in/data/jobs_in.sqlite` | run history, per-site state, holds |
| `ai/ai.sqlite` | `answers` (4) · `usage` (3 days) — placeholder |
| `user_data/user.sqlite`, `user_data/user_<key>.sqlite` | `ratings`, `settings` |
| `companies_house.sqlite` | Companies House extract — placeholder |

### C.3 Which database answers which question

| Question | Database |
| --- | --- |
| What jobs exist for site X? | `X/X.sqlite` |
| Which are duplicates? | dedupe output in `jobs_dedup.sqlite` (`dup` column) |
| Is it still open? | `lifecycle.sqlite` |
| Is it worth my time? | `relevance/scores.sqlite` |
| Where do I apply? | `apply/portals.sqlite` |
| What does the form ask? | `apply/apply.sqlite` (`questions`) + `wordings/wordings.sqlite` |
| What have I done about it? | `apply/desk.sqlite` (`track`, `drafts`) |
| Is the site up to date? | `jobs_in/data/jobs_in.sqlite` |
| Have I seen this employer before? | `dossiers/dossiers.sqlite` + all job DBs |
| When does this scheme open? | `radar/data/radar.sqlite` |

---

## Appendix D — Command cookbook

All paths relative to `site-scraping-scripts-v2 copy/`. `PY=../../venv-mac/bin/python` on the owner's Mac;
`python3` here.

```bash
# --- pipeline, in order
$PY build_jobs_all.py                    # 21 sources -> jobs_all.csv/.sqlite
$PY dedupe.py                            # -> jobs_dedup.sqlite (dup flags)
$PY merge_sectors.py                     # sectors onto unique jobs
$PY uk_filter.py                         # UK / not UK / unclear
$PY lifecycle.py                         # open / stale / closed / unknown
$PY lifecycle.py --selftest              # PASS
$PY shortlist.py --selftest              # PASS
$PY build_browse_db.py                   # jobs_browse.sqlite for browsing
$PY relevance/score.py                   # ~2 min, all jobs
$PY relevance/score.py --explain targetjobs 12345

# --- run one site
cd targetjobs && $PY targetjobs.py --limit 20 --preview
$PY civilservice.py --pages 9999
$PY milkround_full.py --from-page 1 --to-page 3 --delay 2

# --- a finder
cd finders && $PY server.py targetjobs
FINDER_PORT=7599 $PY server.py targetjobs          # test override
FINDER_ALL_PORTS="bright=8595,unihub=8596" $PY all_sites/server.py

# --- apps
cd mission_control && $PY server.py
cd jobs_in && $PY server.py
cd gym && $PY server.py --selftest
cd radar && $PY server.py --selftest
cd radar && $PY radar.py check --notify
cd dossiers && $PY server.py --selftest

# --- tests
cd jobs_in && $PY -m unittest discover -s tests -v      # 52
cd apply/wordings && $PY -m unittest discover -s tests -v
cd apply && $PY -m pytest tests 2>/dev/null || $PY -m unittest discover -s tests

# --- apply
cd apply && DESK_PORT=7513 $PY desk.py
$PY apply.py extract; $PY apply.py todo; $PY apply.py import
$PY apply.py fill greenhouse:123456 --test
$PY keychain.py set workday barclays; $PY keychain.py list
$PY resolve_portals.py reclassify
$PY cv_render.py targetjobs:12345

# --- verification
cd verify && $PY verify_site.py targetjobs
$PY verify_site.py --all
```

---

## Appendix E — CLI option reference

### E.1 Scrapers (options actually parsed in code)

| Script | Options |
| --- | --- |
| `targetjobs.py` | `--delay --employer --limit --list-results --location --page-size --pages --preview --role-type --sector --sort` |
| `prospects_full.py` | `--all --delay --force --keyword --limit --list --page --page-size --preview --region --salary --sector --show-total --sort --start --tag-only --type` |
| `civilservice.py` | `--delay --details-only --limit --new-only --no-details --pages` |
| `milkround_full.py` | `--delay --detail-delay --details-only --from-page --limit --no-details --pages --preview --term --to-page` |
| `nhsjobs.py` | `--details --details-only --pages --sort` |
| `fill_descriptions.py` | `--sites --limit --delay` |

The remaining 22 sources parse few or no flags; the option vocabulary is shared through `common.py`
(`--limit`, `--delay`, `--preview`, `--pages`, `--details-only`/`--no-details`, `--new-only`, `--force`,
`--max-days-old`, `--uk-only`, `--region`, `--sector`, `--type`, `--keyword`, `--salary`, `--sort`,
`--page-size`, `--start-page`, `--wait-human`, `--restart`, `--companies-file`, `--tag-only`). The union of
all of them appears in `dashboard.py`, which is why grepping that file gives the full list.

### E.2 Application and feature CLIs

| Command | Meaning |
| --- | --- |
| `server.py` | start a feature, port from `FEATURE_PORT` → manifest → default |
| `server.py --selftest` | fake data, assert, print passed/failed |
| `server.py --selftest --root DEST` | run against a prepared fake project |
| `radar.py check [--quiet] [--notify] [--full]` | scan for matches and alerts |
| `radar.py alerts` | list current alerts |
| `radar.py ics --out FILE` | export the calendar |
| `desk.py` | start the Apply Desk |
| `apply.py extract [--browser]` | read questions (public list, or page 1 in Chrome) |
| `apply.py todo` / `import` | list questions / save answers |
| `apply.py fill KEY [--test] [--continue] [--create-account] [--url URL] [--result-json FILE]` | fill a form; never submits |
| `keychain.py set PLATFORM TENANT` / `list` | passwords, names only |
| `resolve_portals.py [reclassify]` | build/refresh `portals.sqlite` |
| `cv_render.py SITE:JOB_ID` | one-page CV |
| `verify_site.py KEY [--all]` | per-site verification |
| `score.py [--explain SITE JOB_ID]` | score everything / explain one |
| `shortlist.py [--selftest]` | build the shortlist |
| `lifecycle.py [--selftest]` | classify every job |
| `collect.py --limit N --delay S [--portal NAME]` | wordings collector |

---

## Appendix F — Document index, and where every number comes from

### F.1 Which document to read for what

| Need | Document |
| --- | --- |
| The 10-minute orientation | `CLAUDE.md` (repo root) |
| Everything, slowly | this document |
| Per-source scraping detail | `CONNECTOR_SPECS.md` (1,452 lines) |
| Why the project exists | `PROJECT_VISION.md` |
| What was planned, in order | `BUILD_PLAN.md`, `jobs-to-do.md` |
| Ideas and dead ends | `BRAINSTORM_LOG.md` |
| The long-tail source list | `SOURCES_LIST.md` |
| History to 10 Nov | `DETAILED_SUMMARY.md` (1,206 lines) |
| Earlier summary | `CLAUDE 2.md`, `CLAUDE.md` (pre-18 Dec) |
| Gov / policy sources to add | `HANDOVER_gov_sources.md`, `HANDOVER_policy_sources.md` |
| Terminal/connector design | `CONNECTOR_TERMINAL_DESIGN.md` |
| Scoring method and limits | `relevance/REPORT.md`, `relevance/AI_STEP.md` |
| Applying, in practice | `apply/DESK_README.md`, `apply/FILLERS.md`, `apply/SYSTEMS.md`, `apply/PORTALS_REPORT.md` |
| Each feature's contract | `{gym,radar,dossiers,jobs_in}/ARENA_BRIEF.md` |
| Testing | `verify/CHECKLIST.md`, `verify/results.json`, each `--selftest` |
| Wordings collector | `apply/wordings/README.md` |

### F.2 Provenance of the headline numbers

| Number | Source | Date | Label |
| --- | --- | --- | --- |
| 224,165 jobs collected | `build_jobs_all` run summary | Nov 2026 | Recorded |
| 204,362 unique | `dedupe` run summary | Nov 2026 | Recorded |
| 192,860 with sectors (94.4 %) | `merge_sectors` | Nov 2026 | Recorded |
| 144,715 UK / 57,191 not / 2,456 unclear | `uk_filter` | Nov 2026 | Recorded |
| 228,116 lifecycle rows | `lifecycle` | Nov 2026 | Recorded |
| open 8,722 / stale 69,702 / closed 10,954 / unknown 138,738 | `lifecycle` | Nov 2026 | Recorded |
| Strong 3,164 / Possible 2,895 / Weak 15,533 / No 181,941 | `relevance/REPORT.md` | 24 Nov 2026 | Recorded |
| 55,831 not UK, 37,776 senior (in "No") | `REPORT.md` | 24 Nov 2026 | Recorded |
| 881 of 3,164 on a known portal | `PORTALS_REPORT.md` | 25 Nov 2026 | Recorded |
| 1,629 jobs / 9,500 questions in `apply.sqlite` | `sqlite count` | 18 Dec 2026 | Measured |
| 6,312 questions / 1,390 runs in wordings | `sqlite count` | 18 Dec 2026 | Measured |
| 523 Python files / 133,685 lines | `find` | 18 Dec 2026 | Measured |
| 4,215 tracked files / 982 MB | `git ls-files`, `du` | 18 Dec 2026 | Measured |
| 482 files compile, 0 failures | `py_compile` | 18 Dec 2026 | Measured |
| radar 182/0, jobs_in 52/52 | selftests | 18 Dec 2026 | Measured |
| gym Fraction failure, dossiers missing folder | selftests | 18 Dec 2026 | Measured |
| ~2,900 Possible jobs for an AI pass | `AI_STEP.md` | 24 Nov 2026 | Recorded |
| ~0.55 M tokens for that pass | `AI_STEP.md` | — | Estimate |
| ~150 ratings needed for learning | `learn.py`/README | — | Recorded |
| 3.5-day default update interval | `jobs_in` docs | — | Code |

### F.3 Numbers deliberately not asserted

- Precision/recall of the Strong band — never measured; `check_sample.csv` unmarked.
- Any live job count per site — the databases here are placeholders; site totals vary daily.
- How many of the 55 fillers actually work — the ladder deliberately refuses to say without evidence.
- Whether the 24 unproven fillers would pass on a real form — never tried.
- Anything about the Windows experience — untested.

---

## Appendix G — Changelog of this document set

| Date | Change |
| --- | --- |
| 18 Dec 2026 | `CLAUDE.md` rewritten from 213 to 721 lines, 21 sections, evidence labels throughout. |
| 18 Dec 2026 | `DETAILED_CLAUDE.md` written: 24 sections in 7 parts, appendices A–G, glossary of ~90 terms. |
| 18 Dec 2026 | Measured: `py_compile` 482/0, shortlist/lifecycle/radar/jobs_in pass, gym fails, dossiers unrunnable, finder HTTP 200. |
| 18 Dec 2026 | Verified HEAD `fe4a9c1`, branch `arena/edd527dd-job-dashboard-github-2`, single squashed commit of 17 Dec. |

### What would change this document next

1. Fix the gym bug → §13.2, §21.14, §22.2 change from red to green.
2. Build `job_reader/` → §13.4 loses its "missing" paragraph; §23.1 item 1 moves to done.
3. Implement the Mission Control plug-in contract → §13.6's table gains a "cards shown = yes" column.
4. Fill in the accuracy sample → §14.2 gains a precision figure, which is the single most valuable edit.
5. Unify ports and source lists → §21 items 1, 3, 5, 7, 24 collapse into "fixed".

Until then, this document is accurate to HEAD `fe4a9c1` as observed on 18 December 2026.
