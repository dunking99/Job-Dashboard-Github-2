# Database placeholder: reed

**reed.sqlite**
- What it is: job listings from the Reed API, with full descriptions fetched one job at a time.
- What's in it: a `jobs` table with 3,610 rows and an `api_calls` table (4 days of request counts; Reed allows about 1,000 calls a day).
- Used by `reed.py`, and by `build_jobs_all.py`, `lifecycle.py` and `sources.py`.
- Live file: about 24 MB. This placeholder is empty.
