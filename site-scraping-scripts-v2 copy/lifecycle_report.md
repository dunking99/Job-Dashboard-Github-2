# Open / closed tracking report (2026-11-24)

Made by `python lifecycle.py update`. Reads every source database (read-only) and writes `lifecycle.sqlite`.

**What the words mean:** open = confirmed recently; closed = real evidence it has gone (closing date passed, the site said so, or not in the site's last full list); missing = a full-list site missed it once; stale = not confirmed recently (search sites can't prove a job has gone); unknown = no evidence either way.

| Source | Jobs | Open | Missing | Stale | Closed | Unknown | Last complete run | Rule used |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| Indeed | 75,995 | 0 | 0 | 0 | 0 | 75,995 | none | closing dates + sightings |
| eFinancialCareers | 70,160 | 0 | 0 | 69,702 | 458 | 0 | 2026-11-06 | sightings from its own job_seen table |
| Employer ATS | 21,179 | 0 | 0 | 0 | 13 | 21,166 | none | closing dates + sightings |
| SmartRecruiters | 10,335 | 0 | 0 | 0 | 13 | 10,322 | none | connector_closed table |
| CV-Library | 10,201 | 0 | 0 | 0 | 0 | 10,201 | none | closing dates + sightings |
| Adzuna | 7,312 | 0 | 0 | 0 | 0 | 7,312 | none | closing dates + sightings |
| Workable | 6,280 | 0 | 0 | 0 | 0 | 6,280 | none | closing dates + sightings |
| Milkround | 5,758 | 3,152 | 0 | 0 | 2,606 | 0 | job pages checked (410s found 2026-11-23 to 2026-11-24) | job page 410 = gone; job page read = open |
| Bright Network | 4,503 | 963 | 0 | 0 | 1,014 | 2,526 | none (latest run 2026-11-23 saw only 1,000: partial) | closing dates + sightings |
| TARGETjobs | 4,815 | 3,736 | 0 | 0 | 1,079 | 0 | 2026-11-23 (full list) | last_full_run.json (2026-11-23): not seen since = gone |
| Reed | 3,610 | 0 | 0 | 0 | 1,504 | 2,106 | none | closing dates + sightings |
| CharityJob | 1,684 | 0 | 0 | 0 | 1,450 | 234 | none | closing dates + sightings |
| Civil Service Jobs | 1,333 | 0 | 0 | 0 | 1,219 | 114 | none | closing dates + sightings |
| Prospects | 778 | 656 | 0 | 0 | 122 | 0 | 2026-11-23 (full list) | open = in job_order (the last full list) |
| UniHub | 918 | 215 | 0 | 0 | 358 | 345 | none (latest run 2026-11-23 saw only 221: partial) | closing dates + sightings |
| Jooble (API) | 445 | 0 | 0 | 0 | 0 | 445 | none | closing dates + sightings |
| StudentJob | 241 | 0 | 0 | 0 | 0 | 241 | none | closing dates + sightings |
| W4MP | 174 | 0 | 0 | 0 | 155 | 19 | none | closing dates + sightings |
| LinkedIn | 106 | 0 | 0 | 0 | 0 | 106 | none | closing dates + sightings |
| Totaljobs | 102 | 0 | 0 | 0 | 1 | 101 | none | closing dates + sightings |
| Jooble (website) | 15 | 0 | 0 | 0 | 0 | 15 | none | closing dates + sightings |
| Jobs.ac.uk | 608 | 0 | 0 | 0 | 451 | 157 | none | connector_closed table |
| myjobscotland | 118 | 0 | 0 | 0 | 111 | 7 | none | closing dates + sightings |
| Jobs Go Public | 5 | 0 | 0 | 0 | 0 | 5 | none | closing dates + sightings |
| Gradcracker | 1,441 | 0 | 0 | 0 | 400 | 1,041 | none | closing dates + sightings |
| **Total** | **228,116** | **8,722** | **0** | **69,702** | **10,954** | **138,738** | | |

## How sure we are, per source

- **Indeed**: Not known: no tracked runs and no closing dates, so every job is 'unknown'. (no last_seen column yet (its connector has not run since tracking began))
- **eFinancialCareers**: Weak: last checked 2026-11-06 (18 days ago); only closing dates say anything newer.
- **Employer ATS**: Weak: no tracked runs yet; only closing dates (16 of 21,179 jobs have one) tell us anything. (no last_seen column yet (its connector has not run since tracking began))
- **SmartRecruiters**: Not known: no tracked runs and no closing dates, so every job is 'unknown'.
- **CV-Library**: Not known: no tracked runs and no closing dates, so every job is 'unknown'. (no last_seen column yet (its connector has not run since tracking began))
- **Adzuna**: Not known: no tracked runs and no closing dates, so every job is 'unknown'. (no last_seen column yet (its connector has not run since tracking began))
- **Workable**: Not known: no tracked runs and no closing dates, so every job is 'unknown'. (no last_seen column yet (its connector has not run since tracking began))
- **Milkround**: Fairly sure: every job page was checked (410 = taken down); jobs never checked are closed only by closing date.
- **Bright Network**: Partly sure: 1,000 jobs were seen on 2026-11-23; the rest are judged only by closing date.
- **TARGETjobs**: Sure: the site's whole list was read on 2026-11-23; anything missing from it, or past its closing date, is closed.
- **Reed**: Weak: no tracked runs yet; only closing dates (3,610 of 3,610 jobs have one) tell us anything. (no last_seen column yet (its connector has not run since tracking began))
- **CharityJob**: Weak: no tracked runs yet; only closing dates (1,684 of 1,684 jobs have one) tell us anything. (no last_seen column yet (its connector has not run since tracking began))
- **Civil Service Jobs**: Weak: no tracked runs yet; only closing dates (1,333 of 1,333 jobs have one) tell us anything. (no last_seen column yet (its connector has not run since tracking began))
- **Prospects**: Sure: the site's whole list was read on 2026-11-23; anything missing from it, or past its closing date, is closed.
- **UniHub**: Partly sure: 221 jobs were seen on 2026-11-23; the rest are judged only by closing date.
- **Jooble (API)**: Not known: no tracked runs and no closing dates, so every job is 'unknown'. (no last_seen column yet (its connector has not run since tracking began))
- **StudentJob**: Not known: no tracked runs and no closing dates, so every job is 'unknown'. (no last_seen column yet (its connector has not run since tracking began))
- **W4MP**: Weak: no tracked runs yet; only closing dates (174 of 174 jobs have one) tell us anything. (no last_seen column yet (its connector has not run since tracking began))
- **LinkedIn**: Not known: no tracked runs and no closing dates, so every job is 'unknown'. (no last_seen column yet (its connector has not run since tracking began))
- **Totaljobs**: Weak: no tracked runs yet; only closing dates (3 of 102 jobs have one) tell us anything. (no last_seen column yet (its connector has not run since tracking began))
- **Jooble (website)**: Not known: no tracked runs and no closing dates, so every job is 'unknown'. (no last_seen column yet (its connector has not run since tracking began))
- **Jobs.ac.uk**: Weak: no tracked runs yet; only closing dates (589 of 608 jobs have one) tell us anything.
- **myjobscotland**: Weak: no tracked runs yet; only closing dates (117 of 118 jobs have one) tell us anything. (no last_seen column yet (its connector has not run since tracking began))
- **Jobs Go Public**: Not known: no tracked runs and no closing dates, so every job is 'unknown'. (no last_seen column yet (its connector has not run since tracking began))
- **Gradcracker**: Weak: no tracked runs yet; only closing dates (862 of 1,441 jobs have one) tell us anything. (no last_seen column yet (its connector has not run since tracking began))

## Checked against the site dashboards

The site dashboards (finders) hide a job when it is gone or its closing date is before today. This re-counts their 'open' number separately and compares it with the tracker.

| Source | Dashboard rule recount | Tracker open | Same? |
| --- | ---: | ---: | --- |
| Prospects | 656 | 656 | yes, the same jobs |
| TARGETjobs | 3,736 | 3,736 | yes, the same jobs |
| Milkround | 3,152 | 3,152 | yes, the same jobs |
| Bright Network | 3,489 | 963 | no contradiction: the other 2,526 are stale/unknown in the tracker, not closed |
| UniHub | 560 | 215 | no contradiction: the other 345 are stale/unknown in the tracker, not closed |

Notes:
- TARGETjobs: 3,767 jobs were in its full list on 2026-11-23 (the site itself said 3,767); 31 of them have passed their closing date since, so the dashboard and the tracker both count them closed.
- Prospects: 674 jobs were in its full list on 2026-11-23; 18 of them have passed their closing date since, so the dashboard and the tracker both count them closed.
- Bright Network and UniHub keep no record of the site's full list (UniHub's finder only logs the count), so jobs there are open only if seen in the latest run; the others are 'unknown' unless the closing date has passed. The dashboards show every job whose closing date has not passed, so their number is higher.
- Closed by closing date uses the same rule as the dashboards (closing date before today), even when the site still listed the job after its deadline.

## Databases not read

| Source | File | Why |
| --- | --- | --- |
| - | ats/slug_guess.sqlite | slug guesses, not jobs |
| - | smartrecruiters/employer_scan.sqlite | employer scan |
| - | totaljobs/totaljobs_jobs.sqlite | old shared database from before 4 Nov (rows migrated), not used |
| - | workable/employer_scan.sqlite | employer scan |
