# Database placeholders: jooble

**jooble.sqlite**
- What it is: job listings from the Jooble API.
- What's in it: a `jobs` table with 445 rows and an `api_calls` table (4 days of request counts; Jooble allows 500 calls in total).
- Used by `jooble.py`, and by `build_jobs_all.py`, `lifecycle.py` and `sources.py`.
- Live file: about 0.6 MB. This placeholder is empty.

**jooble_site.sqlite**
- What it is: job listings collected from the Jooble website using the browser-connected scraper.
- What's in it: a `jobs` table with 15 rows.
- Used by `jooble_site.py`, and by `build_jobs_all.py` and `lifecycle.py`.
- Live file: about 48 KB. This placeholder is empty.
