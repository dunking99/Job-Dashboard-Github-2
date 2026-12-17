# Database placeholders: top-level files

The databases in this folder are built by the scripts here. They are too large for GitHub, so the repository holds empty placeholders with the same names. The live files stay on the owner's computer.

**descriptions_filled.sqlite**
- What it is: results of the job-description filler, which reads full descriptions from job pages.
- What's in it: a `filled` table with 21 rows (8 ok, 10 failed, 3 blocked) from test runs.
- Written by `fill_descriptions.py`.
- Live file: about 78 KB.

**companies_house.sqlite**
- What it is: a copy of the UK Companies House register, used to tag companies by industry code.
- What's in it: a `companies` table with 5,711,779 rows (name, number, status, SIC codes, town).
- Built by `build_companies_house.py`; read by `match_companies_house.py`.
- Live file: about 1.1 GB.

**jobs_all.sqlite**
- What it is: all job listings from the 21 site databases stacked into one table.
- What's in it: a `jobs_all` table with 224,165 rows, with a `site` column for the source.
- Built by `build_jobs_all.py`; read by `dedupe.py`, `company_counts.py` and `exact_matches.py`.
- Live file: about 2.5 GB, because it keeps full descriptions and raw records.

**jobs_browse.sqlite**
- What it is: the copy of all jobs used by the browse dashboard, with sector and UK flags added.
- What's in it: a `jobs` table with 204,362 rows (after de-duplication) and a `uk` column (UK, Not UK or Unclear).
- Built by `build_browse_db.py` and `uk_filter.py`; read by `browse.py`, `graduate.py` and `shortlist.py`.
- Live file: about 79 MB.

**jobs_dedup.sqlite**
- What it is: the de-duplication record. It marks which listings are duplicates of another and keeps one copy of each.
- What's in it: a `job_groups` table with one row per listing (224,165 rows); 204,362 have `keep = 1`, and 19,803 are marked as duplicates.
- Built by `dedupe.py`.
- Live file: about 32 MB. Rows are never deleted, only marked.

**lifecycle.sqlite**
- What it is: tracking of when each job was first and last seen, and whether it is still open.
- What's in it: `status` (228,116 rows), `events` (15), `runs` (6) and `sites` (25).
- Built by `lifecycle.py`; read by `browse.py` and `shortlist.py`.
- Live file: about 28 MB.

**shortlist.sqlite**
- What it is: the saved shortlist of jobs picked in the browse dashboard.
- What's in it: a `shortlist` table, empty in this copy (0 rows).
- Used by `shortlist.py`.
- Live file: about 12 KB.
