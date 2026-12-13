# Database placeholders: smartrecruiters

**smartrecruiters.sqlite**
- What it is: UK job listings from employers that use SmartRecruiters' public API.
- What's in it: a `jobs` table with 10,335 rows and a `connector_closed` table with 13 records (jobs no longer listed).
- Used by `smartrecruiters.py`, and by `build_jobs_all.py`, `lifecycle.py` and `sources.py`.
- Live file: about 96 MB, just under GitHub's 100 MB limit, but kept local.

**employer_scan.sqlite**
- What it is: the scan of which employers use SmartRecruiters.
- What's in it: a `scan` table with 1,012 rows (slug, status, UK job count, date checked).
- Used by `scan_employers.py`, `dashboard.py` and `lifecycle.py`.
- Live file: about 76 KB. This placeholder is empty.
