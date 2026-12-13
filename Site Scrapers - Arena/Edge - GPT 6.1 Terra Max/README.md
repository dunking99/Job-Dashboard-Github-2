# Jobkit: seven job-site connectors

These are seven independent Python scripts in `connectors/`. They were built from the supplied recon packs without contacting the sites. Each uses the existing `common.py` helper you described; no replacement helper is included.

## Setup on Windows

1. Put **your existing, tested** `common.py` in the parent folder of `connectors`:
   ```text
   your-project/
       common.py
       connectors/
           workable.py
           smartrecruiters.py
           myjobscotland.py
           jobsac.py
           charityjob.py
           jobsgopublic.py
           w4mp.py
   ```
2. Install Python 3.10 or newer and run `python -m pip install beautifulsoup4`. No `requests` package is needed.
3. In a terminal, change into the `connectors` folder. Run `python workable.py --selftest` and then a small live test, such as `python workable.py --slug starling-bank --limit 5`. Repeat for the other files using the commands below.

**Important:** `common.py` was not present in this sandbox. The selftests were actually run here with a temporary test double implementing its documented interface, not your real helper. They all passed against that double, but integration with your own helper remains to be checked by running each `--selftest` after placing it above `connectors`. Some detail-page fixtures are synthetic reconstructions because the packs give field facts or only the beginning of a description, not full pages. Demo rows are sample data, not live job data. The complete actual output is in [SELFTEST_RESULTS.txt](SELFTEST_RESULTS.txt).

## All connectors

| Site | First live test | Full run | Captured reference, not a current promise |
|---|---|---|---|
| Workable | `python workable.py --slug starling-bank --limit 5` | `python workable.py --slug starling-bank` | 57 of 57; 6 list + 57 detail requests, about 31 seconds |
| SmartRecruiters | `python smartrecruiters.py --company Wise --limit 5` | `python smartrecruiters.py --company Wise` | 417 of 417; 5 list + 417 detail requests, about 3.5 minutes |
| myjobscotland | `python myjobscotland.py --limit 5` | `python myjobscotland.py` | About 2,092 jobs; 84 list pages plus an empty terminal page and detail requests, about 36 minutes |
| jobs.ac.uk | `python jobsac.py --keyword policy --limit 5` | `python jobsac.py` | Prints pages read against each search's shown page total; no trustworthy site-wide job total |
| CharityJob | `python charityjob.py --limit 5` | `python charityjob.py` | Prints pages read and jobs collected; warns the observed headline of 3,000 is not an exact total |
| Jobs Go Public | `python jobsgopublic.py --list --limit 5` | `python jobsgopublic.py --list` | About 9,252 jobs, 926 list pages, 2.6 hours for the list alone |
| W4MP | `python w4mp.py --limit 5` | `python w4mp.py` | 114 of 114; 6 list + 114 detail requests, about 2 minutes |

All these estimates assume the observed counts and minimum delay, and exclude server response time. Counts can change. A limited run will normally warn that it did not reach the full stated total. `--demo` uses fixture data and makes no internet requests or persistent database writes. `--pages N` limits list pages (per employer/search where applicable), `--limit N` limits jobs, and `--delay S` can only increase the minimum. Exit codes: 0 success, 1 error, 2 blocked or quota response. A 403, 429, 503, or verification page stops the run without a retry. Environment proxies and automatic redirects are disabled; an undocumented redirect fails clearly rather than being followed. CSV export is attempted at the end, including on a blocked or incomplete run.

Every script stores `<site>.sqlite` and `<site>_jobs.csv` beside itself. IDs are upserted via your helper. Previously known descriptions and other known fields are retained when a list-only or interrupted update does not provide them.

## Closure status

The 12-field job contract has no closed-status field, so each SQLite database can contain a separate `connector_closed` table, keyed by source and job ID. Missing jobs are marked there only after a successful, complete, count-matching Workable, SmartRecruiters, myjobscotland or W4MP feed; partial or failed feeds do not close jobs. For jobs.ac.uk, CharityJob and Jobs Go Public, only a known closing date that has passed is used. Existing job rows are not deleted. The helper's CSV columns are unchanged, so closure status is not added to the CSV.

## Site-specific notes and assumptions

- **Workable:** Without options the captured `starling-bank` feed is used. `--companies-file` accepts a UTF-8 JSON object mapping employer slugs to display names; an unnamed slug uses the slug. Description parts are joined in the supplied order. A 404 list feed means no jobs as specified in the pack.
- **SmartRecruiters:** Without options the case-sensitive `Wise` identifier is used. `--companies-file` accepts a UTF-8 JSON array of identifiers or an object keyed by identifier. Only documented monthly, yearly and hourly compensation periods are formatted; an unknown nonempty period is an error. List-only job and application URLs are unknown until details are received.
- **myjobscotland:** The documented `/councils/.../jobs/...` link shape is enforced. The card supplies the location and apply link, while the detail supplies the JSON-LD. An empty list page and a matching stated total are required before closure processing.
- **jobs.ac.uk:** The default runs all nine supplied keywords and deduplicates job codes. Search results can be capped at 100 pages and keyword searches cannot guarantee every site job; the script warns. Card dates without a year are never guessed. Sitemap enumeration is not implemented. `--pages` applies to each keyword.
- **CharityJob:** The observed 3,000 headline may be rounded or capped and is not used as a completeness total. Company and location come from details, and duplicate locations are removed. The pack does not identify an application URL, so `apply_url` remains `_unknown_`.
- **Jobs Go Public:** List-only is the default and requires a minimum 10-second delay. The crawl resumes after the last fully completed page. The `/api/gmapi` path is never used. Detail mode is deliberately bounded: `python jobsgopublic.py --details --limit 5` reads saved list jobs, or `python jobsgopublic.py --details --ids-file ids.txt` uses one previously collected numeric ID per line. Because the pack gives no URL derivation from an ID alone, an ID must already have a job URL saved by list mode. List-only rows have unknown descriptions and blank dates unless already saved from details. The pack does not identify an application URL.
- **W4MP:** Each postback uses the preceding page's hidden fields and Next Page target. The detail description is the visible text after the second `Job Details` heading; if that heading is missing, the run fails clearly. The pack does not identify an application URL. Length of Contract is retained in the detail `raw_record`.

## Companion dashboard

The included Next.js dashboard lets you inspect and download the scripts and run only `--demo` or `--selftest` from the UI. It never starts a live crawl. Its run history is stored in PostgreSQL; the collected jobs themselves remain in each connector's local SQLite database. The dashboard reports when the actual `common.py` and Beautiful Soup are missing.
