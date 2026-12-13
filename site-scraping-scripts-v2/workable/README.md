# Database placeholders: workable

**workable.sqlite**
- What it is: UK job listings from Workable's public job feed.
- What's in it: a `jobs` table with 6,280 rows (descriptions included) and an `api_calls` table.
- Used by `workable.py`, and by `build_jobs_all.py`, `lifecycle.py` and `sources.py`.
- Live file: about 85 MB, under GitHub's 100 MB limit, but kept local.

**employer_scan.sqlite**
- What it is: the scan of which employers use Workable.
- What's in it: a `scan` table with 118 rows (slug, status, UK job count, date checked).
- Used by `scan_employers.py`, `dashboard.py` and `lifecycle.py`.
- Live file: about 20 KB. This placeholder is empty.
