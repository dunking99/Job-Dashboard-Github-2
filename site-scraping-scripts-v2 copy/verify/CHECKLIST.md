# Completion checklist

Made by `verify_site.py` on 24 Nov 2026 00:11. Every status below was measured by the script when it ran; nothing is ticked by hand. Re-run it to refresh. `ALEX` = only you can check it (the instruction is on the line).

Key: ✅ pass · ❌ fail · 🟡 works, look at it · 👤 needs Alex · ⏭️ could not run

## UniHub

✅ 22 · 🟡 1 · 👤 1

| | ID | Check | Result |
|---|---|---|---|
| ✅ | A1 | Every row has a unique job id | 918 rows, 0 blank ids, 0 repeated ids |
| ✅ | A2 | Key fields are filled | all key fields meet their bar |
| ✅ | A3 | Dates are valid | 0 unreadable dates, 0 closing before posting; open 560, closed 358, no closing date 0 |
| ✅ | A4 | Job links look right | 0 job links not on unihub.bath.ac.uk; apply link present on 99.1% |
| ✅ | A5 | No double-listed jobs | 0 company+title+place+closing combinations appear more than once (0 extra rows) |
| 🟡 | A6 | Open/closed tracking (first_seen, last_seen) | columns exist; first_seen filled on 24.1%, last_seen on 24.1% |
| ✅ | B1 | Stored jobs match the site's own count | stored open on 2026-11-23 586 vs site 581 = 100.9% (bar: within 3%); from last_scrape_from_finder.log, 23 Nov 21:09 |
| ✅ | B2 | A real update has completed from the dashboard | 'The job list was reloaded' found in last_scrape_from_finder.log, 23 Nov 21:09 |
| ✅ | C1 | Page loads: every file it uses is served and the JS parses | 3 files, 0 missing, 0 JS errors |
| ✅ | C2 | Shows every stored job | database 918 rows; finder says 918; list returned 918 distinct jobs |
| ✅ | C3 | Facet counts match a recount from the jobs | 3 sector/work-model values and 13 job types recounted: identical |
| ✅ | C4 | Job pages show what is stored (25 random jobs) | 25 of 25 match the database on title, company and description |
| ✅ | C5 | Closed jobs are hidden by default | page shows 560 open; recount from the database 560 |
| ✅ | D1 | Update button has no Windows-only commands | none found |
| ✅ | D2 | Update flow works end to end (simulated browser, on a copy) | 15 of 15 steps pass |
| ✅ | E1 | Registered in the combined app | has an entry in finder_all/server.py SITES |
| ✅ | E2 | Tab count equals the site's own finder | tab 586; finder on port 7506 586 |
| ✅ | F1 | Has a section in CONNECTOR_SPECS.md | section found |
| ✅ | G1 | Built from the template finder (same page, same code) | 15 of 15 core page parts present; app.js 100% the same lines as finder_unihub's (bar 90%) |
| ✅ | G2 | Has a double-click launcher in Site Dashboard | UniHub Dashboard.command and UniHub Dashboard.bat start finder_unihub on port 7506 |
| ✅ | G3 | Open jobs have their full description | median 2,783 characters over 560 open jobs; 2 under 300 |
| ✅ | G4 | Apply link is the real one (or the reason is recorded) | separate apply link on 99% of jobs |
| ✅ | H2 | The finder page shows no errors in a real browser | checked by Claude (headless Chrome) on 2026-11-23 (manual): Page loaded in headless Chrome, a job opened, the Update panel opened: no script errors; no file failed to load; the only console error is the browser's own favicon request (404), which the rule allows. |
| 👤 | H1 | A sample of 10 job links opens the right job | not recorded. Do: open 10 random jobs from the finder's 'Open' buttons; each must be the job you clicked |

<details><summary>A2: Key fields are filled</summary>

```
Fill rate per column (blank and _unknown_ count as empty):
  job_id        100.0%  (918 of 918)
  title         100.0%  (918 of 918)
  company       100.0%  (918 of 918)
  location      100.0%  (918 of 918)
  salary        100.0%  (918 of 918)
  description   100.0%  (918 of 918)
  posted_date   100.0%  (918 of 918)
  closing_date  100.0%  (918 of 918)
  job_url       100.0%  (918 of 918)
  apply_url      99.1%  (910 of 918)
Bars: job_id 100%, title 100%, job_url 100%, company 98%, description 95%
```
</details>

<details><summary>A6: Open/closed tracking (first_seen, last_seen)</summary>

```
Empty = stored before tracking began (never guessed). Only jobs seen by a run since then get dates.
```
</details>

<details><summary>B1: Stored jobs match the site's own count</summary>

```
'Open' = no closing date, or closing date today or later. The site's number is what its own list reported in that run (only meaningful for an unfiltered full run).
```
</details>

<details><summary>D2: Update flow works end to end (simulated browser, on a copy)</summary>

```
  ok   script refused before Start
  ok   Start accepted
  ok   waits for the browser; delay never below 0.4 s
  ok   script served with this finder's address
  ok   script is valid JavaScript
  ok   second Start refused while running
  ok   wrong run token told to stop
  ok   browser gets the stored ids
  ok   a new job is saved
  ok   a stored job is refreshed
  ok   finishes with the right counts
  ok   new job appears in the finder
  ok   database +1 row
  ok   late save from an old script is refused
  ok   Stop works
This simulates the browser script. It does NOT prove the script works inside a logged-in UniHub tab: see B2.
```
</details>

<details><summary>G3: Open jobs have their full description</summary>

```
A description stored at one fixed length is a preview, not the advert. Short ones can be real (e.g. 'register your interest' posts): look at a few before calling them a fault.
```
</details>

## Bright Network

✅ 18 · 🟡 4 · 👤 2

| | ID | Check | Result |
|---|---|---|---|
| ✅ | A1 | Every row has a unique job id | 4,503 rows, 0 blank ids, 0 repeated ids |
| ✅ | A2 | Key fields are filled | all key fields meet their bar |
| 🟡 | A3 | Dates are valid | 0 unreadable dates, 294 closing before posting; open 3,489, closed 1,014, no closing date 2,537 |
| ✅ | A4 | Job links look right | 0 job links not on brightnetwork.co.uk; apply link present on 100.0% |
| 🟡 | A5 | No double-listed jobs | 16 company+title+place+closing combinations appear more than once (20 extra rows) |
| 🟡 | A6 | Open/closed tracking (first_seen, last_seen) | columns exist; first_seen filled on 10.4%, last_seen on 22.2% |
| 👤 | B1 | Stored jobs match the site's own count | no site total in the logs. Do: run a full update, or read the site's own total and record it in manual_checks.json (stored open now: 3,489) |
| ✅ | B2 | A real update has completed from the dashboard | 'Summary: (?:list/details) done' found in last_scrape_from_finder.log, 23 Nov 22:47 |
| ✅ | C1 | Page loads: every file it uses is served and the JS parses | 3 files, 0 missing, 0 JS errors |
| ✅ | C2 | Shows every stored job | database 4,503 rows; finder says 4,503; list returned 4,503 distinct jobs |
| ✅ | C3 | Facet counts match a recount from the jobs | 41 sector/work-model values and 11 job types recounted: identical |
| ✅ | C4 | Job pages show what is stored (25 random jobs) | 25 of 25 match the database on title, company and description |
| ✅ | C5 | Closed jobs are hidden by default | page shows 3,489 open; recount from the database 3,489 |
| ✅ | D1 | Update button has no Windows-only commands | none found |
| 👤 | D2 | Update flow works end to end | this update drives a real Chrome and the site's browser check, which no script can simulate. Do: press Update jobs, pass any check in the Chrome window, confirm it finishes |
| ✅ | E1 | Registered in the combined app | has an entry in finder_all/server.py SITES |
| ✅ | E2 | Tab count equals the site's own finder | tab 3,525; finder on port 7505 3,525 |
| ✅ | F1 | Has a section in CONNECTOR_SPECS.md | section found |
| ✅ | G1 | Built from the template finder (same page, same code) | 15 of 15 core page parts present; app.js 99% the same lines as finder_unihub's (bar 90%) |
| ✅ | G2 | Has a double-click launcher in Site Dashboard | Bright Network Dashboard.command and Bright Network Dashboard.bat start finder on port 7505 |
| ✅ | G3 | Open jobs have their full description | median 4,205 characters over 3,487 open jobs; 13 under 300 |
| 🟡 | G4 | Apply link is the real one (or the reason is recorded) | apply link = listing on 100% and no reason is recorded (decide: chase the employer link, or record why not) |
| ✅ | H1 | A sample of 10 job links opens the right job | checked by Claude (script, in Bright Network's Chrome) on 2026-11-23 (manual): 10 of 10 random open jobs: the job link opened the same job and employer (tab title matched). |
| ✅ | H2 | The finder page shows no errors in a real browser | checked by Claude (headless Chrome) on 2026-11-23 (manual): Page loaded in headless Chrome, a job opened, the Update panel opened: no script errors; no file failed to load; the only console error is the browser's own favicon request (404), which the rule allows. |

<details><summary>A2: Key fields are filled</summary>

```
Fill rate per column (blank and _unknown_ count as empty):
  job_id        100.0%  (4,503 of 4,503)
  title         100.0%  (4,503 of 4,503)
  company       100.0%  (4,503 of 4,503)
  location       99.9%  (4,500 of 4,503)
  salary         29.6%  (1,331 of 4,503)
  description   100.0%  (4,501 of 4,503)
  posted_date    98.7%  (4,443 of 4,503)
  closing_date   43.7%  (1,966 of 4,503)
  job_url       100.0%  (4,503 of 4,503)
  apply_url     100.0%  (4,503 of 4,503)
Bars: job_id 100%, title 100%, job_url 100%, company 98%, description 95%
```
</details>

<details><summary>A5: No double-listed jobs</summary>

```
  x2 medical affairs industrial placement 2027 | vertex | london
  x2 graduate quantity surveyor 2027 | skanska | norwich
  x2 graduate quantity surveyor 2027 | skanska | london
  x2 graduate town planner 2027 | arup | birmingham | +1 more
  x2 graduate visualisation artist 2027 | arup | bristol
  x2 structural engineering summer internship 2027 | arup | manchester
  x2 graduate quantity surveyor 2027 | kier group | basingstoke
  x2 graduate civils cad technician 2027 | mitie | newcastle upon tyne
```
</details>

<details><summary>A6: Open/closed tracking (first_seen, last_seen)</summary>

```
Empty = stored before tracking began (never guessed). Only jobs seen by a run since then get dates.
```
</details>

<details><summary>G3: Open jobs have their full description</summary>

```
A description stored at one fixed length is a preview, not the advert. Short ones can be real (e.g. 'register your interest' posts): look at a few before calling them a fault.
```
</details>

## Prospects

✅ 23 · 🟡 2

| | ID | Check | Result |
|---|---|---|---|
| ✅ | A1 | Every row has a unique job id | 778 rows, 0 blank ids, 0 repeated ids |
| ✅ | A2 | Key fields are filled | all key fields meet their bar |
| ✅ | A3 | Dates are valid | 0 unreadable dates, 0 closing before posting; open 656, closed 122, no closing date 0 |
| ✅ | A4 | Job links look right | 0 job links not on prospects.ac.uk; apply link present on 100.0% |
| 🟡 | A5 | No double-listed jobs | 3 company+title+place+closing combinations appear more than once (3 extra rows) |
| 🟡 | A6 | Open/closed tracking (first_seen, last_seen) | columns exist; first_seen filled on 3.5%, last_seen on 86.6% |
| ✅ | B1 | Stored jobs match the site's own count | stored open on 2026-11-23 674 vs site 674 = 100.0% (bar: within 3%); from last_full_run.json, 23 Nov 23:59 |
| ✅ | B2 | A real update has completed from the dashboard | 'Update finished: Finished\.' found in last_scrape_from_finder.log, 23 Nov 22:12 |
| ✅ | C1 | Page loads: every file it uses is served and the JS parses | 3 files, 0 missing, 0 JS errors |
| ✅ | C2 | Shows every stored job | database 778 rows; finder says 778; list returned 778 distinct jobs |
| ✅ | C3 | Facet counts match a recount from the jobs | 26 sector/work-model values and 6 job types recounted: identical |
| ✅ | C4 | Job pages show what is stored (25 random jobs) | 25 of 25 match the database on title, company and description |
| ✅ | C5 | Closed jobs are hidden by default | page shows 656 open; recount from the database 656 |
| ✅ | D1 | Update button has no Windows-only commands | none found |
| ✅ | D2 | A real update ran end to end from the dashboard | last_scrape_from_finder.log (23 Nov 22:12): finished; 35 per-job lines; site count 674 |
| ✅ | D3 | Stop button stops a running update (on a copy) | started: True; running after 6 s: True; after Stop: running=False, result 'Stopped.' |
| ✅ | E1 | Registered in the combined app | has an entry in finder_all/server.py SITES |
| ✅ | E2 | Tab count equals the site's own finder | tab 674; finder on port 7508 674 |
| ✅ | F1 | Has a section in CONNECTOR_SPECS.md | section found |
| ✅ | G1 | Built from the template finder (same page, same code) | 15 of 15 core page parts present; app.js 99% the same lines as finder_unihub's (bar 90%) |
| ✅ | G2 | Has a double-click launcher in Site Dashboard | Prospects Dashboard.command and Prospects Dashboard.bat start finder_prospects on port 7508 |
| ✅ | G3 | Open jobs have their full description | median 2,872 characters over 656 open jobs; 0 under 300 |
| ✅ | G4 | Apply link is the real one (or the reason is recorded) | separate apply link on 100% of jobs |
| ✅ | H1 | A sample of 10 job links opens the right job | checked by Claude (script, h1.py) on 2026-11-23 (manual): 10 of 10 random open jobs: the View link opened the same job (title on the page matched). |
| ✅ | H2 | The finder page shows no errors in a real browser | checked by Claude (headless Chrome) on 2026-11-23 (manual): Each page loaded in headless Chrome, a job opened, the Update panel opened: no script errors; the only console error is the browser's own favicon request (404), which the rule allows. |

<details><summary>A2: Key fields are filled</summary>

```
Fill rate per column (blank and _unknown_ count as empty):
  job_id        100.0%  (778 of 778)
  title         100.0%  (778 of 778)
  company       100.0%  (778 of 778)
  location      100.0%  (778 of 778)
  salary        100.0%  (778 of 778)
  description   100.0%  (778 of 778)
  posted_date   100.0%  (778 of 778)
  closing_date  100.0%  (778 of 778)
  job_url       100.0%  (778 of 778)
  apply_url     100.0%  (778 of 778)
Bars: job_id 100%, title 100%, job_url 100%, company 98%, description 95%
```
</details>

<details><summary>A5: No double-listed jobs</summary>

```
  x2 vietnam graduate experience | travelgrad | hanoi; vietnam
  x2 aos - accounting & outsourcing school leaver apprenticeship  | forvis mazars | birmingham
  x2 aos - accounting & outsourcing school leaver apprenticeship  | forvis mazars | leeds
```
</details>

<details><summary>A6: Open/closed tracking (first_seen, last_seen)</summary>

```
Empty = stored before tracking began (never guessed). Only jobs seen by a run since then get dates.
```
</details>

<details><summary>B1: Stored jobs match the site's own count</summary>

```
'Open' = no closing date, or closing date today or later. The site's number is what its own list reported in that run (only meaningful for an unfiltered full run).
```
</details>

<details><summary>D2: A real update ran end to end from the dashboard</summary>

```
The log is what the Update panel showed. One line per job ([new]/[refreshed]/[dates]) is the CLAUDE.md rule.
```
</details>

<details><summary>D3: Stop button stops a running update (on a copy)</summary>

```
Runs the real scraper against a copy of the database, so the real one is never touched.
```
</details>

<details><summary>G3: Open jobs have their full description</summary>

```
A description stored at one fixed length is a preview, not the advert. Short ones can be real (e.g. 'register your interest' posts): look at a few before calling them a fault.
```
</details>

## TARGETjobs

✅ 23 · 🟡 2

| | ID | Check | Result |
|---|---|---|---|
| ✅ | A1 | Every row has a unique job id | 4,815 rows, 0 blank ids, 0 repeated ids |
| ✅ | A2 | Key fields are filled | all key fields meet their bar |
| ✅ | A3 | Dates are valid | 0 unreadable dates, 0 closing before posting; open 3,736, closed 1,079, no closing date 1,892 |
| ✅ | A4 | Job links look right | 0 job links not on targetjobs.co.uk; apply link present on 98.7% |
| 🟡 | A5 | No double-listed jobs | 287 company+title+place+closing combinations appear more than once (304 extra rows) |
| 🟡 | A6 | Open/closed tracking (first_seen, last_seen) | columns exist; first_seen filled on 19.4%, last_seen on 78.2% |
| ✅ | B1 | Stored jobs match the site's own count | stored open on 2026-11-23 3,767 vs site 3,767 = 100.0% (bar: within 3%); from last_full_run.json, 23 Nov 23:59 |
| ✅ | B2 | A real update has completed from the dashboard | 'Update finished: Finished\.' found in last_scrape_from_finder.log, 23 Nov 22:49 |
| ✅ | C1 | Page loads: every file it uses is served and the JS parses | 3 files, 0 missing, 0 JS errors |
| ✅ | C2 | Shows every stored job | database 4,815 rows; finder says 4,815; list returned 4,815 distinct jobs |
| ✅ | C3 | Facet counts match a recount from the jobs | 22 sector/work-model values and 11 job types recounted: identical |
| ✅ | C4 | Job pages show what is stored (25 random jobs) | 25 of 25 match the database on title, company and description |
| ✅ | C5 | Closed jobs are hidden by default | page shows 3,736 open; recount from the database 3,736 |
| ✅ | D1 | Update button has no Windows-only commands | none found |
| ✅ | D2 | A real update ran end to end from the dashboard | last_scrape_from_finder.log (23 Nov 22:49): finished; 3,767 per-job lines; site count 3767 |
| ✅ | D3 | Stop button stops a running update | checked by Claude (through the page's API) on 2026-11-23 (manual): Started a full update, pressed Stop after 2.5 s: the run ended, the panel result was 'Stopped.', open count and last_full_run.json unchanged. |
| ✅ | E1 | Registered in the combined app | has an entry in finder_all/server.py SITES |
| ✅ | E2 | Tab count equals the site's own finder | tab 3,767; finder on port 7509 3,767 |
| ✅ | F1 | Has a section in CONNECTOR_SPECS.md | section found |
| ✅ | G1 | Built from the template finder (same page, same code) | 15 of 15 core page parts present; app.js 99% the same lines as finder_unihub's (bar 90%) |
| ✅ | G2 | Has a double-click launcher in Site Dashboard | TARGETjobs Dashboard.command and TARGETjobs Dashboard.bat start finder_targetjobs on port 7509 |
| ✅ | G3 | Open jobs have their full description | median 4,216 characters over 3,736 open jobs; 7 under 300 |
| ✅ | G4 | Apply link is the real one (or the reason is recorded) | separate apply link on 99% of jobs |
| ✅ | H1 | A sample of 10 job links opens the right job | checked by Claude (script, h1.py) on 2026-11-23 (manual): 10 of 10 random open jobs: the View link opened the same job (title on the page matched). |
| ✅ | H2 | The finder page shows no errors in a real browser | checked by Claude (headless Chrome) on 2026-11-23 (manual): Each page loaded in headless Chrome, a job opened, the Update panel opened: no script errors; the only console error is the browser's own favicon request (404), which the rule allows. |

<details><summary>A2: Key fields are filled</summary>

```
Fill rate per column (blank and _unknown_ count as empty):
  job_id        100.0%  (4,815 of 4,815)
  title         100.0%  (4,815 of 4,815)
  company       100.0%  (4,815 of 4,815)
  location       94.1%  (4,532 of 4,815)
  salary         19.2%  (924 of 4,815)
  description   100.0%  (4,815 of 4,815)
  posted_date     0.0%  (0 of 4,815)
  closing_date   60.7%  (2,923 of 4,815)
  job_url       100.0%  (4,815 of 4,815)
  apply_url      98.7%  (4,753 of 4,815)
Bars: job_id 100%, title 100%, job_url 100%, company 98%, description 95%
Not given by the site: posted_date: TARGETjobs shows no posted date anywhere (search data and job page checked 23 Nov); the finder sorts by first seen instead
```
</details>

<details><summary>A5: No double-listed jobs</summary>

```
  x2 placement student - current product engineering | cummins inc | darlington, uk
  x2 associé(e), service à la clientèle - francophone (début 2027 | third bridge | london
  x2 audit & assurance - full-time graduate - manchester | deloitte | manchester
  x2 placement student – product engineering | cummins inc | daventry
  x2 associate, client services (m/f/d) - 2027 start dates | third bridge | münchen
  x2 one year management placement / internship - carlisle | enterprise mobility | carlisle
  x2 tax placement - birmingham - september 2027 | rsm | birmingham
  x2 graduate teacher training – west midlands | ambition institute | _unknown_
```
</details>

<details><summary>A6: Open/closed tracking (first_seen, last_seen)</summary>

```
Empty = stored before tracking began (never guessed). Only jobs seen by a run since then get dates.
```
</details>

<details><summary>B1: Stored jobs match the site's own count</summary>

```
'Open' = no closing date, or closing date today or later. The site's number is what its own list reported in that run (only meaningful for an unfiltered full run).
```
</details>

<details><summary>D2: A real update ran end to end from the dashboard</summary>

```
The log is what the Update panel showed. One line per job ([new]/[refreshed]/[dates]) is the CLAUDE.md rule.
```
</details>

<details><summary>G3: Open jobs have their full description</summary>

```
A description stored at one fixed length is a preview, not the advert. Short ones can be real (e.g. 'register your interest' posts): look at a few before calling them a fault.
```
</details>

## Milkround

✅ 22 · 🟡 2 · 👤 1

| | ID | Check | Result |
|---|---|---|---|
| ✅ | A1 | Every row has a unique job id | 5,758 rows, 0 blank ids, 0 repeated ids |
| ✅ | A2 | Key fields are filled | all key fields meet their bar |
| ✅ | A3 | Dates are valid | 0 unreadable dates, 0 closing before posting; open 3,152, closed 2,606, no closing date 0 |
| ✅ | A4 | Job links look right | 0 job links not on milkround.com; apply link present on 100.0% |
| 🟡 | A5 | No double-listed jobs | 36 company+title+place+closing combinations appear more than once (41 extra rows) |
| 🟡 | A6 | Open/closed tracking (first_seen, last_seen) | columns exist; first_seen filled on 1.7%, last_seen on 1.7% |
| 👤 | B1 | Stored jobs match the site's own count | no site total in the logs. Do: run a full update, or read the site's own total and record it in manual_checks.json (stored open now: 3,152) |
| ✅ | B2 | A real update has completed from the dashboard | 'Update finished: Finished\.' found in last_scrape_from_finder.log, 24 Nov 00:09 |
| ✅ | C1 | Page loads: every file it uses is served and the JS parses | 3 files, 0 missing, 0 JS errors |
| ✅ | C2 | Shows every stored job | database 5,758 rows; finder says 5,758; list returned 5,758 distinct jobs |
| ✅ | C3 | Facet counts match a recount from the jobs | 38 sector/work-model values and 6 job types recounted: identical |
| ✅ | C4 | Job pages show what is stored (25 random jobs) | 25 of 25 match the database on title, company and description |
| ✅ | C5 | Closed jobs are hidden by default | page shows 3,152 open; recount from the database 3,152 |
| ✅ | D1 | Update button has no Windows-only commands | none found |
| ✅ | D2 | A real update ran end to end from the dashboard | last_scrape_from_finder.log (24 Nov 00:09): finished; 4,427 per-job lines; site count missing |
| ✅ | D3 | Stop button stops a running update | checked by Claude (through the page's API) on 2026-11-23 (manual): Pressed Stop on the full run at 22:2x while it was retrying page 5: process ended, result 'Stopped.', the 99 jobs read were kept. |
| ✅ | E1 | Registered in the combined app | has an entry in finder_all/server.py SITES |
| ✅ | E2 | Tab count equals the site's own finder | tab 3,152; finder on port 7510 3,152 |
| ✅ | F1 | Has a section in CONNECTOR_SPECS.md | section found |
| ✅ | G1 | Built from the template finder (same page, same code) | 15 of 15 core page parts present; app.js 99% the same lines as finder_unihub's (bar 90%) |
| ✅ | G2 | Has a double-click launcher in Site Dashboard | Milkround Dashboard.command and Milkround Dashboard.bat start finder_milkround on port 7510 |
| ✅ | G3 | Open jobs have their full description | median 3,953 characters over 3,152 open jobs; 2 under 300 |
| ✅ | G4 | Apply link is the real one (or the reason is recorded) | apply link = listing on 100%, by design: Milkround jobs are applied for on Milkround itself (Easy apply / I'm interested; directApply in the page data, checked 23 Nov). The page has no employer link, so the job page is the apply page. |
| ✅ | H1 | A sample of 10 job links opens the right job | checked by Claude (script, h1.py) on 2026-11-23 (manual): 10 of 10 random open jobs: the link is the same job (page title matched); 2 of the 10 pages now answer 410 Gone (taken down since; the job-page run marks those as gone). |
| ✅ | H2 | The finder page shows no errors in a real browser | checked by Claude (headless Chrome) on 2026-11-23 (manual): Each page loaded in headless Chrome, a job opened, the Update panel opened: no script errors; the only console error is the browser's own favicon request (404), which the rule allows. |

<details><summary>A2: Key fields are filled</summary>

```
Fill rate per column (blank and _unknown_ count as empty):
  job_id        100.0%  (5,758 of 5,758)
  title         100.0%  (5,758 of 5,758)
  company       100.0%  (5,758 of 5,758)
  location      100.0%  (5,758 of 5,758)
  salary         98.4%  (5,664 of 5,758)
  description   100.0%  (5,757 of 5,758)
  posted_date   100.0%  (5,758 of 5,758)
  closing_date  100.0%  (5,758 of 5,758)
  job_url       100.0%  (5,758 of 5,758)
  apply_url     100.0%  (5,758 of 5,758)
Bars: job_id 100%, title 100%, job_url 100%, company 98%, description 95%
```
</details>

<details><summary>A5: No double-listed jobs</summary>

```
  x2 graduate sales development representative | this is prime limited | city of london (ec1), ec1
  x2 trainee recruitment consultant - uncapped commission | ernest gordon recruitment | bristol (bs1), bs1
  x2 placement student - new product purchasing | cummins | darlington, county durham
  x2 placement student - procurement, huddersfield | cummins | huddersfield, west yorkshire
  x2 trainee solicitor | irwin mitchell | brighton, east sussex
  x2 trainee solicitor | irwin mitchell | manchester, greater manchester
  x2 trainee solicitor | irwin mitchell | leeds, west yorkshire
  x2 trainee solicitor | irwin mitchell | east midlands
```
</details>

<details><summary>A6: Open/closed tracking (first_seen, last_seen)</summary>

```
Empty = stored before tracking began (never guessed). Only jobs seen by a run since then get dates.
```
</details>

<details><summary>D2: A real update ran end to end from the dashboard</summary>

```
The log is what the Update panel showed. One line per job ([new]/[refreshed]/[dates]) is the CLAUDE.md rule.
```
</details>

<details><summary>G3: Open jobs have their full description</summary>

```
A description stored at one fixed length is a preview, not the advert. Short ones can be real (e.g. 'register your interest' posts): look at a few before calling them a fault.
```
</details>

## eFinancialCareers

(Checked 24 Nov 2026 16:53; the sites above are from the earlier run named at the top.)

✅ 17 · 🟡 1 · 👤 6 · ⏭️ 1

| | ID | Check | Result |
|---|---|---|---|
| ✅ | A1 | Every row has a unique job id | 70,160 rows, 0 blank ids, 0 repeated ids |
| ✅ | A2 | Key fields are filled | all key fields meet their bar |
| ✅ | A3 | Dates are valid | 0 unreadable dates, 0 closing before posting; open 69,702, closed 458, no closing date 0 |
| ✅ | A4 | Job links look right | 0 job links not on efinancialcareers.co.uk; apply link present on 100.0% |
| 🟡 | A5 | No double-listed jobs | 2130 company+title+place+closing combinations appear more than once (3380 extra rows) |
| ✅ | A6 | Open/closed tracking (first_seen, last_seen) | columns exist; first_seen filled on 100.0%, last_seen on 100.0% |
| 👤 | B1 | Stored jobs match the site's own count | no site total in the logs. Do: run a full update, or read the site's own total and record it in manual_checks.json (stored open now: 69,702) |
| 👤 | B2 | A real update has completed from the dashboard | no completed run in the logs. Do: press Update jobs in the dashboard and let it finish |
| ✅ | C1 | Page loads: every file it uses is served and the JS parses | 4 files, 0 missing, 0 JS errors |
| ✅ | C2 | Shows every stored job | database 70,160 rows; finder says 70,160; list returned 70,160 distinct jobs |
| ✅ | C3 | Facet counts match a recount from the jobs | 36 sector/work-model values and 11 job types recounted: identical |
| ✅ | C4 | Job pages show what is stored (25 random jobs) | 25 of 25 match the database on title, company and description |
| ✅ | C5 | Closed jobs are hidden by default | page shows 69,702 open; recount from the database 69,702 |
| ✅ | D1 | Update button has no Windows-only commands | none found |
| 👤 | D2 | A real update ran end to end from the dashboard | no log yet. Do: press Update jobs and let it finish |
| 👤 | D3 | Stop button stops a running update | this site's scraper always writes to the real database, so the script does not test Stop on it. Do: start an update, press Stop, the panel must say 'Stopped.' |
| ✅ | E1 | Registered in the combined app | has an entry in finder_all/server.py SITES |
| ⏭️ | E2 | Tab count equals the site's own finder | the combined app (7507) or this site's finder is not running. Do: double-click run_finder_all.command |
| ✅ | F1 | Has a section in CONNECTOR_SPECS.md | section found |
| ✅ | G1 | Built from the template finder (same page, same code) | 15 of 15 core page parts present; app.js 95% the same lines as finder_unihub's (bar 90%) |
| ✅ | G2 | Has a double-click launcher in Site Dashboard | eFinancialCareers Dashboard.command and eFinancialCareers Dashboard.bat start finder_efinancialcareers on port 7511 |
| ✅ | G3 | Open jobs have their full description | median 4,551 characters over 69,702 open jobs; 45 under 300 |
| ✅ | G4 | Apply link is the real one (or the reason is recorded) | apply link = listing on 100%, by design: The search service gives no employer link (isExternalApplication is only a yes/no), so the eFinancialCareers job page, which has the Apply button, is the apply page (checked 24 Nov). |
| 👤 | H1 | A sample of 10 job links opens the right job | not recorded. Do: open 10 random jobs from the finder's 'Open' buttons; each must be the job you clicked |
| 👤 | H2 | The finder page shows no errors in a real browser | not recorded. Do: open the page with DevTools Console open; only a favicon 404 is acceptable |

<details><summary>A2: Key fields are filled</summary>

```
Fill rate per column (blank and _unknown_ count as empty):
  job_id        100.0%  (70,160 of 70,160)
  title         100.0%  (70,160 of 70,160)
  company        99.9%  (70,064 of 70,160)
  location      100.0%  (70,160 of 70,160)
  salary        100.0%  (70,160 of 70,160)
  description   100.0%  (70,160 of 70,160)
  posted_date   100.0%  (70,160 of 70,160)
  closing_date  100.0%  (70,160 of 70,160)
  job_url       100.0%  (70,160 of 70,160)
  apply_url     100.0%  (70,160 of 70,160)
Bars: job_id 100%, title 100%, job_url 100%, company 98%, description 95%
```
</details>

<details><summary>A5: No double-listed jobs</summary>

```
  x3 summer internship program 2027 - risk analyst intern | intercontinental exchange | london, united kingdom
  x2 energy graduate - sales | radius limited | north shields, united kingdom
  x2 gcm intern - uk | m&t bank | london, united kingdom
  x4 insurance sales graduate scheme | nfu mutual | london, united kingdom
  x2 graduate bid manager | marsh mclennan | manchester, united kingdom
  x2 tax graduate programme - london | alvarez & marsal | london, united kingdom
  x2 project controls intern, summer 2027 - t&d construction (mul | burns & mcdonnell | birmingham, united kingdom
  x2 graduate cloud consultant | reply | london, united kingdom
```
</details>

<details><summary>A6: Open/closed tracking (first_seen, last_seen)</summary>

```
Empty = stored before tracking began (never guessed). Only jobs seen by a run since then get dates.
```
</details>

<details><summary>G3: Open jobs have their full description</summary>

```
A description stored at one fixed length is a preview, not the advert. Short ones can be real (e.g. 'register your interest' posts): look at a few before calling them a fault.
```
</details>
