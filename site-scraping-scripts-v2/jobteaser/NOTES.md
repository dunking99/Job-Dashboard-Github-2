# JobTeaser scraper notes

## Current status

The scraper is an initial, tested implementation based on the supplied JobTeaser HAR captures. JobTeaser blocks this workspace with an HTTP 403 security check, including when opened with a fresh Playwright Chromium session. Therefore a live `--limit 5` test could not be completed here. The browser/CDP route is implemented for the operator to use after opening a visible Chrome session; the five-job live proof remains outstanding.

The supplied filtered HAR showed **5,362** in its server-rendered result count, while the user reported **5,363** on 9 December 2026. The unfiltered count reported by the user was **35,614** on that date. Counts can shift as postings change; the one-job discrepancy is unresolved.

## Data acquisition

The supplied HAR captures show JobTeaser serving listing pages as Next.js server-rendered HTML / streamed React Server Component responses. Page 2 was captured at a URL with `page=2`; the response contains the rendered listings. I did not find a standalone public bulk API in the supplied HARs. The scraper traverses the paginated public search view through a normal Chrome session connected on CDP port 9250, extracts the cards, and opens detail pages for new jobs or stored jobs without a description. It does not depend on guessed API endpoints or CSS class names; card and detail parsing uses actual visible content and the observed `data-testid="jobad-card"` marker when present.

Job IDs are the UUID prefix in each offer URL. The scraper preserves the search query from the open browser (including filters) and starts at page 1. To collect the complete unfiltered set, open the unfiltered public job search. To test the reduced set, set the filters in Chrome first, then run the scraper. The capture URL for the user's filtered example was `?locale=fr&locale=en&study_levels=1&study_levels=3&work_experience_code=young_graduate`.

## Requirements and running

Python 3.10+; dependencies: `requests`, `beautifulsoup4`, and **Playwright for Python** (additional dependency, required for the visible Chrome/CDP fallback). The shared `common.py` and `gov_common.py` must be one directory above this `jobteaser/` folder, as in the user's connector setup.

Install dependencies with:

```sh
python -m pip install requests beautifulsoup4 playwright
```

Install Playwright's browser tooling once if needed:

```sh
python -m playwright install chromium
```

Close existing Chrome windows and start `open_chrome.command` (Mac) or `open_chrome.bat` (Windows). If a security check appears, complete it in that visible browser. Then run from this folder:

```sh
python jobteaser.py --limit 5 --delay 1 --details
```

For a full run, omit `--limit`. `--details` is accepted for dashboard compatibility; full descriptions are fetched for new jobs and previously stored jobs missing a description even if the flag is omitted. Chrome must remain open while the scraper runs. The scraper writes incrementally to the SQLite database and CSV.

## Runtime estimate

With the configured one-second minimum delay, a full unfiltered run requires at least one list navigation per 20-ish results and one detail-page navigation per new job:

- Listings: approximately 35,614 / 20 = 1,781 pages, about 1,781 seconds (30 minutes) of configured delay.
- Details: approximately 35,614 pages, about 35,614 seconds (9.9 hours) of configured delay.
- Approximate minimum: 37,395 seconds, or **10.4 hours**, plus page load/parse time, retries, duplicates, and browser overhead. This is a lower bound; allow roughly 11–15 hours or more.
- For 5,363 filtered jobs: approximately 269 listing pages + 5,363 details = 5,632 seconds, about **1.6 hours** minimum, plus browser overhead.

This assumes pagination exposes the full result set. The scraper detects a stall and records an incomplete run rather than claiming success, but pagination limits may require dividing the search into additional queries. The supplied HARs only cover pages 1 and 2, so complete pagination through all results has not yet been demonstrated.

## Fields and extra data

Collected fields include the requested job identity, title/company, displayed location, salary and dates when present, description, offer URL, and application link. `raw_record` includes `job_types`, `sectors`, `contract`, `country`, `deadline_text`, listing text, and captured detail-page text. Some optional values are not exposed on every page and remain `_unknown_`; no unavailable salary, closing date, sector, or application URL is invented. If no employer application link is shown, `apply_url` falls back to the JobTeaser offer URL.

## Findings and limitations

- **Not UK-only:** the supplied listing examples include France and Finland, and the site presents international offers.
- Job types observed in the supplied rendered listing sample include **Internship**, **Full time position**, and **Part time Intern**. This is not an exhaustive list of all labels on the site.
- The HARs contain tracking requests, but no clear public bulk jobs endpoint. Search results appear server-rendered and paginated.
- No employer application system was verifiably identified across the capture set. The Deloitte example's captured page showed an Apply action, but a usable employer destination may not be available in the server-rendered HTML.
- Counts differ by one between the supplied filtered HAR and the user's contemporaneous count. The data may have changed or the page's server count may be approximate.
- A live test is **not yet proven**: requests and a fresh browser were blocked with HTTP 403 / “Security checkup.” The supplied captures are used for offline parser checks; they are not evidence that this workspace successfully scraped live results.
- The site's maximum result-page depth has not been verified. If page navigation stops before the visible total is enumerated, the run is incomplete (exit 1) and does not replace the last complete live job list.
