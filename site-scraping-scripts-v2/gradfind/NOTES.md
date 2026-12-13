# GradFind scraper notes

## Files and setup

This folder contains the requested `gradfind.py`, `gradfind.sqlite`, and `gradfind_jobs.csv`, plus this note. The scraper imports the attached `../common.py` and `../gov_common.py` unchanged.

Requires **Python 3.10+**, `requests`, and `beautifulsoup4` (no other third-party packages). From this folder:

```bash
python gradfind.py --limit 5 --delay 0.5
python gradfind.py --delay 0.5
```

`--details` is accepted for dashboard compatibility. New jobs and stored jobs without descriptions always get detail-page extraction; stored jobs with descriptions are not refetched unless `--force` is used.

## How data is obtained

I checked the homepage, `robots.txt`, `sitemap.xml`, listing pages, and job detail pages before building this. I found **no documented public bulk API or feed**. GradFind renders its search/filter results as HTML; some job pages contain `JobPosting` JSON-LD. The scraper reads the homepage, its sector/type/location filters (including the root query pages), linked SEO listing pages and pagination, plus sitemap URLs.

A key extra route is `/jobs/<number>`. On a full run, after reading the lists, the scraper checks every number from **31,000 through 100 above the highest listed or stored numeric ID**. A real detail page is treated as a live job, even if no search/list page linked to it. HTTP 404/410 IDs are stored in the SQLite table `gradfind_id_probe` and skipped on later runs. A stored ID is rechecked unless it is currently confirmed by a list page or already recorded gone; live stored hidden IDs are passed to `run.listed()`.

The homepage/list query pages are now accepted as list URLs; the latest test found **863 distinct listed IDs** across them and the sitemap. The numeric sweep is skipped for `--limit` runs so a five-job test does not make thousands of ID requests; such runs are explicitly partial and return code 1.

GradFind detail text can be only a 500-character teaser. The script follows the page's explicit “View full description on company site” URL where available and stores that URL/source in `raw_record`. If the external description page fails, the GradFind text is retained and the error recorded in `raw_record`; **that external failure alone does not mark the whole run incomplete**.

## Coverage, count, and tests

- **Homepage total observed:** 1,333 live roles on the latest test, **8 December 2026**. An earlier check the same date showed 1,374, so the displayed total changed during testing.
- **Latest test list count:** 863 distinct IDs; this is before the numeric detail-page sweep.
- I verified numeric pages directly: `/jobs/38500` rendered a real “Graduate Site Manager” detail page; `/jobs/38673` rendered “Early Career Teacher”; and `/jobs/38711`–`/jobs/38716` also returned actual job detail pages. `/jobs/31000`, `/jobs/35000`, and `/jobs/38000` returned HTTP 410; `/jobs/38718` returned 404. A separate smoke test of the scraper's probe logic saved `/jobs/38500` and persisted 31000 as gone.
- I ran the final script myself with `python gradfind.py --limit 5 --details --delay 0.5`. It reported 1,333 on the homepage, found 863 IDs across list sources, saved five jobs, and correctly exited 1 because it was limited and did not run the number sweep. The SQLite database and CSV currently contain those five test jobs, not a complete scrape.
- The final test made **155 requests** and took about **84 seconds** at the 0.5-second minimum delay. For a first full run, a rough upper estimate is **about 145 list/sitemap requests + 863 list-job detail requests + 6,955 numeric probes (range minus list-confirmed IDs) + up to 1,333 external description requests = about 9,296 requests**. At 0.5 seconds each that is about **77.5 minutes**, plus response time and retries. Many numeric probes are expected to be 404/410; those results are then persisted, making later full runs substantially shorter. The exact range and request count depend on the live maximum ID and the number of cached gone IDs.

## Types, location scope, and application links

- **Different `job_types` labels seen in the site's filter UI:** `Graduate`, `Graduate Scheme`, `Internship`, `Trainee`, `Entry Level`, and `Associate`. The test jobs included `Graduate`, `Graduate Scheme`, and `Trainee`; other records may have additional values, which the scraper preserves when found.
- **UK-only?** GradFind presents itself as a UK graduate-jobs site and the visible location filters are UK places. I did not establish that every listing is UK-only, so the scraper does not filter by country and only records country when the source explicitly supplies it.
- **Application systems observed:** the five test jobs' apply/full-description links went to **Adzuna**. A separately inspected Trading 212 job page linked to **Ashby** (`jobs.ashbyhq.com`). This is not a full inventory. The scraper stores the external apply link shown by GradFind, or the GradFind URL if no external link is shown.

## Missing data, blocked access, and assumptions

- No GradFind request was blocked in the tests; no Chrome/CDP helper files were needed.
- Closing date, contract type and country are absent on many records; these remain `_unknown_` unless explicitly present.
- A full run is complete only if it has no `--limit`, list and numeric checks finish without failures, and the number of confirmed live IDs matches the homepage count. The numeric sequence starts at 31,000 as the observed practical range; jobs below it can still be found through current lists or sitemap, but unlisted jobs below that start are outside the sequence sweep.
- The full numeric sweep has **not** been run here: the `--limit 5` test deliberately skips it. The test establishes the route behavior and the code path, not a complete 1,333-job scrape.

## Changes made after delivery (9 December 2026)

These replace anything above that says otherwise.

- A 404/410 is only remembered for numbers below the newest job known when the sweep starts.
- A run is complete when there is no `--limit`, no list page failed, and at least 80% of the home-page counter was confirmed live. An exact match is no longer required.
- A stored job whose page could not be checked stays in the live list.
- "Not specified" salaries are saved as `_unknown_`.
- The delivered test database was not copied; the first run starts empty.
