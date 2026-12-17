# Give a Grad a Go scraper notes

**Key:** `giveagradago`  
**Files:** `giveagradago.py`, `giveagradago.sqlite`, `giveagradago_jobs.csv`  
**Checked:** 8 December 2026

## How it gets the data

The search page loads a public JSON endpoint used by the site's own search widget: `https://secure.giveagradago.com/api/jobs`. The scraper reads the search page to obtain the widget's radius, then requests the JSON results in batches of 100. The records contain stable numeric job IDs, full HTML descriptions, salary, locations, dates, tags, employer information, and the site's application route. This is a better bulk source than opening every job page.

The scraper also parses the server-rendered fallback list to compare its link count with the API count. It only opens a job page if a new job or a stored job missing its description has no description in the bulk record; it then reads `JobPosting` JSON-LD. On the check date, all 30 API records already had descriptions, so no job pages were needed.

- **Requests per full run at the observed size:** 1 search-page GET + 1 API GET (30 records fit in the 100-record API page size); no detail-page requests.
- **If the listing grows:** 1 search-page GET + `ceil(total jobs / 100)` API GETs, plus any rare description fallback pages. Pagination is followed.
- **Observed runtime:** about 3 seconds for the complete 30-job run. With the default one-second delay, the pacing arithmetic is `1 + ceil(N/100)` list requests, and approximately `(request count - 1) × 1 second` between requests, plus network/processing time. For 30 jobs that is one paced interval plus the request and local save time.

## Count and coverage

The site's API reported **30 jobs** on **8 December 2026** (`meta.total` and `facets.total_job_count` both 30). The search page's server-rendered fallback also contained **30 distinct job links**. The full run listed all 30 and stored all 30; all 30 descriptions were non-empty.

The page is titled “Graduate jobs in the UK”; all 30 returned locations were UK places/postcodes. It appears **UK-focused / UK-only in this observed search feed**. The API does not supply a structured country value for these records, so the scraper deliberately stores `country: "_unknown_"` instead of inferring it from postcodes or coordinates.

## Job-type labels observed

The API's `job_type` and `additional_job_types` labels were combined into `raw_record.job_types` and `raw_record.contract`. Distinct labels observed:

- `Full time` (30 records)
- `Permanent` (29 records)
- `Graduate scheme` (1 record)
- `Contract / temporary` (1 record)

## Application links

The public API's `links.apply` values all lead to Give a Grad a Go's own candidate application portal (`secure.giveagradago.com/candidate/jobs/{id}/apply`), not to an employer ATS or an employer-hosted application URL. As requested, `apply_url` therefore uses the job posting URL unless a real employer application link is exposed; the portal URL is retained as `raw_record.board_apply_url`. The site's API also provides an employer website for some direct-employer records; when present, that is saved as `raw_record.employer_website`, not treated as an application link.

## Other useful data saved in `raw_record`

Besides the required keys (`job_types`, `sectors`, `contract`, `country`, and `deadline_text`), the scraper keeps the API job ID and publish timestamp, benefits, remote/workplace status, experience level, advertised company label, employer website when available, and the Give a Grad a Go portal URL. `posted_date` comes from the API's publish date; `closing_date` uses its explicit application-close date. Missing values remain `_unknown_`.

## Run it

Python 3.10 or newer. Install the external packages:

```sh
python -m pip install requests beautifulsoup4
```

From the `giveagradago` folder:

```sh
python giveagradago.py
```

The dashboard options are supported: `--limit`, `--delay`, `--force`, `--all`, and `--details`. `--details` is accepted; the bulk response normally already has the full description, so detail pages are only a fallback when that field is absent. A `--limit` run is intentionally partial and exits with code 1. A complete unbounded run exits 0 when successful; blocked access exits 2.

## Verification performed

- Ran `python giveagradago.py --limit 5`: it printed the five-job test lines, reported `30 matching jobs` and `Listed by the site this run: 30 of 30`, saved the first five, and exited **1** as a partial run should.
- Ran an unbounded `python giveagradago.py` and then `python giveagradago.py --force` to validate refresh behavior and fill/update the full 30-job database/CSV. The complete run reported 30 listed, 30 stored, 0 failed, and saved the complete live list.
- Checked the SQLite data: 30 rows, no missing descriptions, and no unknown company/title/location/salary/posted-date/job-URL/apply-URL values. Closing dates are unknown for 27 records because the API has no explicit close date for them.
- Plain HTTP requests to the page and public API worked; no browser attachment or other access workaround was needed.
