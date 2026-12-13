# Database placeholders: totaljobs

**totaljobs.sqlite**
- What it is: job listings from the Totaljobs site, collected through a visible browser.
- What's in it: a `jobs` table with 102 rows and an `api_calls` table (empty).
- Used by `build_jobs_all.py`, `lifecycle.py` and `sources.py`, and by the Totaljobs scripts in this folder.
- Live file: about 127 KB. This placeholder is empty.

**totaljobs_jobs.sqlite**
- What it is: an older shared database that holds job listings from nine sources.
- What's in it: a `jobs` table with 3,973 rows (TARGETjobs 3,000, Reed 337, Findwork 277, Milkround 110, Totaljobs 99, Adzuna 50, Jooble 50, Careerjet 40, SerpAPI 10) and an `api_calls` table with 7 rows.
- Used by `common.py` and the `dashboard copy` scripts. It is not read by `build_jobs_all.py`.
- Live file: about 45 MB. This placeholder is empty.
