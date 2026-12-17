# prosple — how this scraper works

`prosple.py` collects every live job that **https://uk.prosple.com** publishes or shows for the UK,
with the full description, and saves it with your `common.py` / `gov_common.py` helpers.

Files in this folder: `prosple.py` · **`prosple.sqlite`** (the database — renamed from
`prosple_jobs.sqlite` on 9 Dec 2026; it is the same database, renamed, nothing was re-created) ·
`prosple_jobs.csv` · `last_full_run.json`.

---

## 1. How the data is obtained

No HTML scraping and no browser: the site is a Next.js front end over two public GraphQL services
that the site's own pages call from the browser. Both answer plain `requests`.

| # | what | endpoint | why |
|---|------|----------|-----|
| 1 | `uk.prosple.com/sitemap.xml` + 17 sub-sitemaps | XML | the employers and job pages this site *owns* (2,193 employers, 30,502 job pages) |
| 2 | `opportunitiesSearch` | `https://prosple-gw.global.ssl.fastly.net/internal` | the same call `/search-jobs` makes: id, title, employer, locations, salary, dates, types, sectors, apply link |
| 3 | `nodeQuery` | `https://prosple-content-api.global.ssl.fastly.net/graphql` | the full description HTML (`fieldOverview`), 40 jobs per request |

Checked by hand on 8–9 Dec 2026:

* The **HTML pages sit behind Cloudflare** ("Checking your connection"), so page scraping would
  need a real browser. The two APIs are not challenged, so nothing here needs one — that is why
  there are no `open_chrome.command` / `.bat` files in this folder.
* `opportunitiesSearch` returns jobs from **Prosple's whole worldwide pool**: the `gid` parameter
  (the UK website group, 123) does not narrow it, and every country site returns the same pool.
  Non-UK jobs *are* rendered on uk.prosple.com, but their `<link rel="canonical">` points at the
  owning country (e.g. `au.prosple.com`) and they are absent from the UK sitemap.

**The keep rule (fixed 9 Dec 2026).** A job is kept when

  (a) its employer or its job page is in uk.prosple.com's own sitemap, **or**
  (b) any of its locations is in the United Kingdom — matched on any comma-separated part of the
      location label (e.g. "London, England, United Kingdom") or on the `geoAddresses` country
      (England / Scotland / Wales / Northern Ireland are accepted as UK parts). **For a job with
      no location at all** (no `geoAddresses`), **its remote countries must include the UK.**

Why (b) was added: uk.prosple.com also renders UK jobs that live on other Prosple country sites.
They are located in the UK, the site's own UK search shows them, but its sitemap does not list
them. Example: `/graduate-employers/the-intern-group/jobs-internships/internships-in-london-uk-0`
(id **482121**, "Internships in London, UK") — page 1 of the UK search, absent from the sitemap,
so it was never stored. With the fix it **is** stored (London, The Intern Group Australia, posted
2026-01-06, 3,078-character description). The 9 Dec 2026 full run kept **236** such jobs.

* The search **stops counting at 10,000** results, so the list is read in 34 searches
  (newest-first, then each of the 27 industry sectors, then the small opportunity types) and
  de-duplicated by the site's own job id. At start-up the scraper checks that the sector split
  really covers every job of the two types bigger than 10,000, so the cap leaves nothing behind —
  on 9 Dec 2026 the full read found 53,991 unique jobs against the site's own per-type count of
  53,989 (the counts drift while a run is walking; >= 100% means full coverage).

### Requests per run and run time (arithmetic)

| step | requests |
|---|---|
| sitemap (1 index + 17 pages) | 18 |
| facets + coverage counts | 55 |
| list pages (pool / 200 per page, de-duplicated) | ~290 |
| descriptions (only for new/missing jobs; 125 new this run) | 4 |
| **total** | **~370** |

**Measured: the full run on 9 Dec 2026 (02:46 → 03:20) took 34.3 min** for 3,579 listed jobs —
faster than the 8 Dec run (56.5 min) because only new descriptions were fetched, not all of them.
A later run re-reads the list (~340 requests, ~30 min) but only fetches descriptions for **new**
jobs, so it stays around 30–40 min; `--limit N` stops after N jobs and takes seconds.

Jobs are saved one at a time, so a stopped run keeps everything it has already done; a re-run
carries on from there. Nothing is ever deleted — jobs that drop off the list are treated as
closed by the dashboard (via `job_order`).

---

## 2. The site's job count (seen 9 Dec 2026)

| number | meaning |
|---|---|
| **3,579** | live jobs the site lists now — what `run.total()` reports on the last run |
| **3,658** | rows in the database located in the UK (3,633 UK-only + 25 UK/abroad mixes) |
| **3,835** | rows in the database (3,658 UK + 177 non-UK, kept via the sitemap) |
| 3,416 | what the site's own UK search showed on 9 Dec 2026 — see §11 for why it is lower than the UK row here |
| 53,991 / 53,989 | unique pool ids read vs the site's own per-type total this run (gate below) |
| 10,000 | the most the site's own search will ever report |

**The completeness gate (new, 9 Dec 2026).** A run is only marked complete (exit code 0, and
`job_order` updated) when

1. no search threw an error and nothing was cut short, **and**
2. the unique job ids read from the whole pool — kept and left-out together — are **at least
   98% of the site's own per-type live-job count**.

Both numbers are printed every run. On 9 Dec 2026: 53,991 read vs 53,989 claimed → 98% would be
52,909 → **OK**. If a run reads fewer, it exits 1 and the saved live list is left unchanged, so
jobs missed that way are never mistaken for closed by the dashboard.

The database on disk: 3,835 rows, all with a description and a location, 17.3 MB SQLite,
0.97 MB CSV (3,835 rows).

## 3. Every `job_types` value seen (the site's own labels)

On uk.prosple.com's own jobs (9 Dec 2026):

* `Internship, Clerkship or Placement` (2,115)
* `Graduate Job or Program` (1,342)
* `Apprenticeship or Traineeship` (376)
* `Volunteering` (1)
* `Part-Time Student Job` (1)

The site's full taxonomy also contains, seen in the worldwide pool: `Experienced Job`,
`Virtual Experience`, `Early Career Job`. They are not on the UK site today; the scraper stores
whatever the site says, so they will appear here if they do.

## 4. Is the site UK-only?

No, but it is UK-dominated: of the 3,835 jobs, **3,658 (95%) are located in the UK** and 177 are
not — United States 135, Belgium 14, Australia 11, Canada 7, Indonesia 3, Hong Kong S.A.R. 3,
Germany (three 3-country mixes + one Germany/South Africa/UK mix), China 2, Philippines 1,
Jersey 1, plus UK/abroad mixes (United Kingdom; United States, United Kingdom; France, etc.).
(Typically a UK employer listing a role abroad, e.g. Herbert Smith Freehills' Sydney and
Melbourne clerkships.)

## 5. Where the apply links point

`apply_url` is the employer's own application link when the site shows one — **3,830 of the
3,835 jobs (99.9%)** — otherwise `job_url` (5 jobs). No single system dominates (519 distinct
hosts):

| system | jobs |
|---|---|
| Workday (`*.wd1/wd3/wd5/wd12.myworkdayjobs.com`) | 771 |
| SmartRecruiters (`jobs.smartrecruiters.com`) | 433 |
| iCIMS | 315 |
| Oracle / Taleo (`*.fa.*.oraclecloud.com`) | 256 |
| Greenhouse (`job-boards.greenhouse.io`) | 184 |
| Workable (`apply.workable.com`) | 120 |
| Pinpoint (`*.pinpointhq.com`) | 109 |
| Lever (`jobs.lever.co`) | 52 |
| own career sites, e.g. `lifeattiktok.com` 126, `careers.mha.co.uk` 90, `careers.marsh.com` 58 | remainder |

## 6. Fields

`job_id` = the site's own job id (its CMS node id, e.g. `689559`; stable between runs).
`posted_date` = the date the job was created on the site (all 3,835 have one, 2025-03-13 →
2026-12-08). `closing_date` = the site's "apply by" date — only 99 jobs have one today; when the
site only writes text (e.g. "Rolling") the date stays `_unknown_` and the text goes to
`raw_record.deadline_text`. `salary` is written exactly as the job page writes it, e.g.
`GBP 23,932 / Year` or `AUD 75,000 - 80,000 / Year`; extra wording goes to
`raw_record.salary_description`. 788 jobs state a salary; the rest deliberately do not.

Two jobs are stored with `salary` = `0` because the **site publishes** `minSalary: 0,
maxSalary: 0` with the wording in `salary_description` (e.g. `Unpaid internship.`) — job **482121**
(The Intern Group) and **514824** (Stand N Stride Foundation). This was left exactly as the site
sends it rather than guessed at.

`raw_record` has the keys you asked for — `job_types`, `sectors`, `contract`, `country`,
`deadline_text` — plus `role`, `study_fields`, `degree_types`, `work_rights`, `work_mode`,
`start_date`, `remote_countries`, `opportunity_type_ids`, `sector_ids`, `employer_id`,
`employer_name`, `employer_url`, `salary_min`, `salary_max`, `salary_currency`, `salary_rate`,
`salary_description`, `hide_salary`, `applications_open_date`, `applications_close_date`,
`applications_close_text`, `expired`, `sponsored`, `accepts_pre_registers`, `overview_summary`,
`detail_path`, `location_labels`, `node_created`, `source_api`, `scraped_at`.

## 7. Missing, blocked, assumed

* **`contract` is `_unknown_`.** Prosple has no contract-type field (no permanent / fixed-term
  label). The nearest things it gives — `work_mode` (on-site 3,064, hybrid 762, remote 9),
  `start_date` and `degree_types` — are stored separately in `raw_record`. Nothing is guessed.
* **`sectors`** come from the search API's per-job `industrySectors`. The CMS field for the same
  thing is empty on every job I tested, so the API value is used.
* **Descriptions** come from the CMS `fieldOverview` field, i.e. exactly what the job page
  renders (paragraphs and `- ` bullets kept as line breaks).
* **Sitemap lag** is now much less of a soft spot: a brand-new **UK-located** employer missing
  from the sitemap is still kept, via the location rule (§1). What could still slip through is a
  brand-new employer *located outside the UK* whose job and employer page are both absent from
  the sitemap — that would be read as another country site's job. The sitemap regenerates every
  few days (it grew from 1,986 to 2,193 employers while I was working), and new jobs at existing
  employers are picked up immediately.
* Expired / past jobs are excluded — the search only returns live ones.
* Nothing was blocked: no CAPTCHA, login or API key is involved. If Prosple ever refuses plain
  requests the script stops with exit code 2 and says so.
* Politeness: 1 s between requests (`--delay` to change), honest user agent, one request at a
  time.

## 8. Command line

```
python3 prosple.py                 # what the dashboard runs — same as what it ran before
python3 prosple.py --limit 5       # quick test (partial run, exits 1, live list unchanged)
python3 prosple.py --delay 1.5     # slower
python3 prosple.py --details       # same as a normal run (see below)
python3 prosple.py --force         # re-read every description and re-save everything
python3 prosple.py --worldwide     # the whole worldwide pool, not just this site
python3 prosple.py --all           # accepted, asks nothing, as before
```

* **`--details` means what the dashboard needs.** The dashboard passes it on *every* update, so
  it no longer means "re-read every description". With `--details` (or without any flag) full
  descriptions are fetched only for **new jobs and jobs stored with no description**; everything
  else is a normal update (title, closing date and salary are refreshed from the list when they
  change). `--force` still re-reads every description and re-saves every job.
* **Completeness gate:** every run prints how many unique jobs it read from the pool and the
  98% floor derived from the site's own per-type count of live jobs; if the read is below it,
  the run exits 1 and the saved live list is unchanged (§2).
* Exit codes: 0 complete · 1 incomplete / some failures · 2 blocked.

Re-running: every listed job is recorded through `run.listed()`; jobs that drop off the list are
treated as closed (never deleted); title, closing date and salary refresh from the list when
they change; a stored value is never overwritten with `_unknown_`.

## 9. What I ran myself, and what I only expect

Run myself on 9 Dec 2026 (this session, unless noted):

* **UK-filter pull of the site's own search** (`locationFilter={"location":"United Kingdom"}`,
  i.e. exactly what `uk.prosple.com/search-jobs` sends for "United Kingdom"; it returned exactly
  the **3,416** jobs the site showed that morning): paged all of it, 18 requests, ids compared
  with the database.
* **Overlap analysis** (before this session's full run): stored UK 3,533 vs the site's UK search
  3,416 → 3,278 in both, **254 stored-UK jobs not shown by the search**, **138 shown not stored**
  (123 located in the UK + 3 with the UK in their remote countries + 12 location-less Virtual
  Experiences).
* **Open/closed check on the 254**: keyword searches for the sampled jobs (QRT ×3; Crédit
  Agricole employer search — all 27 hits fetched, none of ours present; Blackstone Strategic
  Partners; Aon Graduate Programme 2027; Spring Insight; Portsmouth College; MHA; Bank of
  America) — every sampled job is **gone from the live pool**. The full scrape below confirms it
  for all 254.
* **The full run** (`--all`, started 02:46, finished 03:20, **34.3 min, exit 0**,
  "complete run: live list saved"): **3,579 listed; 125 new saved (every one of them located in
  the UK — The Intern Group 482121 included); refreshed 0; failed 0; stored 3,710 → 3,835;**
  pool gate printed 53,991 vs 53,989 (OK); 236 jobs kept by the new location rule.
* **256 stored jobs dropped off the list** (254 UK + 2 non-UK — Ocorian/Jersey and Marsh
  McLennan/Dallas): treated as closed, nothing deleted.
* Smoke tests on the renamed database: `--limit 3` (added Navantia UK — a UK-located job the old
  rule would have dropped; live list unchanged, exits 1) and `--limit 1` (exit 1 as intended,
  both gate numbers printed). The `--limit` path was verified to leave `job_order` untouched.
* On 8 Dec 2026: a full enumeration proving the 10,000-cap split (**55,380** unique live jobs vs
  the site's 55,382 claim), the original full scrape, and spot-checks of salary/dates against
  live pages.

Only expected, not proven: that tomorrow's totals stay near today's — the site adds and expires
jobs daily; on 9 Dec 2026 its own per-type total dropped from 55,382 to 53,989 in under 24 h
(large batches of "2027 Summer Internship" duplicates, posted 19 Nov–4 Dec by the likes of
Crédit Agricole, expired together; see §11).

## 10. Speed (measured 9 Dec 2026 — deliberately not adopted)

The search **can** filter by location: `locationFilter={"location":"United Kingdom"}` reproduces
the site's UK search exactly (3,416 on 9 Dec) and would cost ~18 requests instead of ~340. It is
**not** the same set, so it was not switched on:

* it **adds 12 jobs with no location information at all** (Virtual Experiences — nothing in the
  record says where they are; the agreed rule excludes them);
* it **drops the 177 non-UK-located jobs this site publishes** (kept via the sitemap — e.g. a UK
  employer's Sydney clerkship) which a location-less UK filter cannot see;
* otherwise it matches our location rule exactly: all 3,404 keepable jobs in the capture are now
  stored in this folder (3,395 UK-geo + 9 remote-UK).

Employer filtering does **not** exist: `OpportunitiesSearchInput` has no employer facet — the
server answered `Field "selectedEmployerFacets" is not defined by type "OpportunitiesSearchInput".
Did you mean "selectedStudyFieldFacets"?` So there is no "just read this site's employers" shortcut.

Conclusion: the run still walks the pool (it is the only correct route today) and took 34.3 min.
If you ever accept a smaller dataset — UK-located jobs only, no sitemap-kept abroad jobs, no
`--worldwide` — say so and the filter can cut the list walk to ~18 requests; that is a different
scraper, not this one.

## 11. The 9 December count question (3,416 vs 3,532/3,658)

Short answer: two different numbers, plus a bulk expiry at Prosple.

* **Our numbers** count jobs *located* in the UK **in this folder's database** — 3,533 stored UK
  jobs on the morning of 9 Dec (3,658 after this session's full run).
* **The site's 3,416** counts what its UK search *shows* on 9 Dec 2026 — it dropped from the
  ~3,672 shown on 8 Dec.
* The overlap on 9 Dec 02:00 was 3,278: **254 of our stored UK jobs are no longer in Prosple's
  live pool at all** — sampled across QRT, Crédit Agricole (their numbered "2027 Summer
  Internship -9 … -14" duplicates), Blackstone, Aon, Bank of America, Portsmouth College, MHA —
  keyword searches for every sample return zero, and the morning's full scrape lists **0 of the
  254**. They expired between the 8 Dec snapshot and the morning of 9 Dec; the arithmetic closes
  exactly: 3,278 + 138 = 3,416.
* The 138 it showed that we did not store: **126 UK-located jobs the old sitemap rule dropped**
  (now kept — all 126 were stored by this session's full run, including The Intern Group 482121)
  **+ 12 location-less Virtual Experiences** the site shows but the agreed rule cannot attribute
  a country to.
* Nothing was removed. The 256 stored jobs that dropped off (254 UK + 2 non-UK) are flagged as
  closed through the normal `job_order` mechanism — your dashboard decides what to do with them,
  exactly as with any other closed job.
