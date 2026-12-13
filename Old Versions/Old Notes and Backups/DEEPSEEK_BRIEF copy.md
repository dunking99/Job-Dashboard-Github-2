# Brief: classify job sources by how data can be collected

## Context
I am building a personal tool that collects UK graduate and junior job postings (focus: finance and politics / public policy) from many websites into one database. Each website needs a different way of getting its data. I want to sort every site into one of a few **types**, so I know how hard each one is and which approach to use.

You will be given a list of sites. For each, work out which type it is and show the evidence.

## The types

| Code | Type | What it means |
| --- | --- | --- |
| **A** | Official API | The site publishes a documented API for programs (usually needs a free key). |
| **B** | Public employer-platform feed | A hiring platform (e.g. Greenhouse, Lever, Ashby, Workable, Recruitee, Teamtailor, Personio) publishes a plain feed (JSON, XML or RSS) of a company's jobs, no key. One method works for every company on that platform. |
| **C** | Hidden data feed | No public API, but the site's own search page loads job data from an internal request (usually JSON) that a script can call directly. Found by watching network traffic. |
| **D** | Readable web pages | The jobs are in the page HTML, or in standard embedded data (`schema.org/JobPosting` JSON-LD), and a script can fetch and read the page. |
| **E** | Needs a real browser | A plain script request is refused, challenged ("Just a moment...", captcha, bot check) or stalls, but a normal browser loads the page. |
| **F** | Alerts / RSS / manual only | No practical way to collect it automatically. Email alerts, an RSS feed, or checking by hand. |
| **G** | Paid data service | A third party collects the jobs and sells access. |
| **H** | Lead only | Gives employer names or lists, not job postings. |
| **X** | Not usable | Login required (e.g. university-gated) or unreachable. |

A site can have more than one route. Report the **best primary type** and any **fallback type**.

## What to check, in this order
1. **Reachability.** Request the homepage and the jobs/search page. Record the HTTP status, and any challenge text ("Just a moment", "verify you are human", captcha), redirects, or timeouts.
2. **Developer / API pages.** Look for links to "API", "developers", "partners", "feeds", "RSS", and for `/robots.txt` and `/sitemap.xml`.
3. **Page source.** Search for `application/ld+json` containing `"JobPosting"`, embedded data (`__NEXT_DATA__`, `window.__INITIAL_STATE__`, large inline JSON), and whether job cards are in the HTML itself.
4. **Network traffic (if you can see it).** On the search page, look at Fetch/XHR requests. A JSON response listing jobs means type C. Record the URL, method (GET/POST) and what the response contains.
5. **Apply links.** Look at where "Apply" goes. Domains such as `boards.greenhouse.io`, `jobs.lever.co`, `jobs.ashbyhq.com`, `apply.workable.com`, `*.recruitee.com`, `*.teamtailor.com`, `*.jobs.personio.de`, `*.myworkdayjobs.com`, `jobs.smartrecruiters.com`, `*.successfactors.*`, `*.taleo.net`, `*.icims.com`, `*.oraclecloud.com` tell us which hiring platform the employer uses.
6. **Login.** Do you need an account to see results?

## Rules
- **Do not guess.** If you could not check something, write "not checked". An honest "unknown" is better than a confident wrong answer.
- **State your confidence:** `confirmed` (you saw direct evidence), `likely` (strong signals, not tested), or `guess` (based on how similar sites usually work).
- **Keep requests light:** one or two requests per page, nothing repeated or bulk.
- **Do not try to get past bot checks, captchas or logins.** If a site blocks you, record that as the finding.
- **Never put API keys, passwords or personal data in your answer.**
- If you cannot browse or make requests at all, say so at the start and answer only from knowledge, marking every row `guess`.

## Examples of correct answers (already tested by me)
- **Reed** (reed.co.uk): **A**. Official API, free key, 100 results per call.
- **TARGETjobs** (targetjobs.co.uk): **C**. The search page calls an internal JSON service; a plain script can call it with no cookies.
- **Bright Network** (brightnetwork.co.uk): **E**. A plain script gets a "Just a moment..." 403 page; a normal browser loads the pages.

## Output
Return one table row per site, in this format, and nothing else per site:

| Site | URL | Type | Fallback | Confidence | Evidence (what you saw, with URLs) | Not checked |
| --- | --- | --- | --- | --- | --- | --- |

Then a short list at the end of the sites you could not classify and why.

## Sites
1. Adzuna: https://www.adzuna.co.uk
  2. Lever: https://www.lever.co
  3. Workday: https://www.workday.com
  4. jobs.ac.uk: https://www.jobs.ac.uk
  5. Civil Service Jobs: https://www.civilservicejobs.service.gov.uk
