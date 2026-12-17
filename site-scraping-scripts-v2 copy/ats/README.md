# Database placeholders: ats

These hold the results of the employer job-board scans (Greenhouse, Lever, Ashby, Workable, SmartRecruiters).

**ats.sqlite**
- What it is: jobs collected directly from employers' job boards.
- What's in it: a `jobs` table with 21,179 rows, an `employer_runs` table (1,947 rows, one per employer per run), a `slug_status` table (19,000 rows) and an `api_calls` table.
- Used by `ats.py`, `bulk.py` and `harvest.py`, and by `build_jobs_all.py`.
- Live file: about 379 MB, which is over GitHub's 100 MB limit, so it stays local.

**slug_guess.sqlite**
- What it is: the results of testing guessed board names (slugs) for each company.
- What's in it: a `probes` table with 340 rows (platform, slug, company, status, job counts and a sample).
- Used by `guess_slugs.py` and `lifecycle.py`.
- Live file: about 49 KB.
