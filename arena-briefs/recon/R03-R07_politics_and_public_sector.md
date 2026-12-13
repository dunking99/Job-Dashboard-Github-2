# RECON PACKS R03–R07: myjobscotland, jobs.ac.uk, CharityJob, Jobs Go Public, W4MP
Captured live 2026-11-03. Everything below was observed with plain, honestly-labelled requests (`User-Agent: PersonalJobFinder/1.0 (personal use)`). No bot check appeared on any of these five. One file per site; paste one section at a time.

**Shared conventions (same as R01/R02):** `salary` text like `£30,000 - £35,000` (annual; add `per day`/`per hour` etc. only when the source gives another period), `_unknown_` for unknown text, ISO dates, `location` = places joined by `"; "`, `closing_date` = `""` when not given. Strip HTML to plain text for `description`. `raw_record` = the source record as JSON text.
**Shared selftest rule:** the parser functions are pure (take text, return rows) and the selftest runs them on the pasted samples and asserts the EXPECTED ANSWERS. Network code stays in a thin wrapper.

---
## R03. myjobscotland  (Scottish councils and public bodies; plain HTML + JobPosting JSON-LD)
**Access:** plain GET, no bot check. robots.txt disallows only `/core/`, `/profiles/` and similar internals. Use 1 s between requests.
**Complete list:** `https://myjobscotland.gov.uk/search-jobs?page=N`, **N starts at 0**, 25 jobs per page. Page text says `Showing 1 - 25 of 2092` (84 pages). Verified: page 0 and page 1 share no jobs. Stop when a page has no job cards. Compare collected count with the stated total and warn if different.
**Job link:** `https://myjobscotland.gov.uk/councils/{council-slug}/jobs/{title-slug}-{id}`; the number at the end (`494353`) is the job id and matches `data-job-id` on the Apply button.
**LIST CARD (real, trimmed):**
```html
<div class="mjs-card__body">
 <div title="27/10/2026 - 10/11/2026" data-source="cornerstone" class="mjs-card__tag mjs-card__tags">...Promoted...</div>
 <h3 class="mjs-card__title mjs-card__title--medium no-margin"><a href="https://myjobscotland.gov.uk/councils/renfrewshire-council/jobs/registered-manager-permanentfull-time-494353">Registered Manager (Permanent)(Full Time)</a></h3>
 <span class="label">Published by Renfrewshire Council</span>
 <div class="mjs-card__description"><p>Mile End Centre, Paisley</p></div>
 <div class="mjs-card__tags"><span class="mjs-tag mjs-tag__secondary">Full Time</span><span class="mjs-tag mjs-tag__secondary">Permanent</span><span class="mjs-tag mjs-tag__secondary">£51,647.00 - £54,786.00</span><span class="mjs-tag mjs-tag__secondary">Closing on 10/11/2026</span></div>
</div>
<a href="/apply?jobId=PXOFK026203F3VBQB798M8MZY-657628" class="js-apply ..." data-job-id="494353">Apply</a>
<span data-date="2026-10-27T00:00:00" class="job-date-added label" title="27/10/2026">Added 1 week ago</span>
```
Note: the `title` attribute on the first tag div holds `posted - closing` as `dd/mm/yyyy`. Dates on this site are **UK day/month/year**.
**JOB PAGE:** has one `<script type="application/ld+json">` JobPosting. Real keys: `@type, title, datePosted, employmentType, validThrough, baseSalary, hiringOrganization, jobLocation, description`. Real values: `title` "Registered Manager (Permanent)(Full Time)", `datePosted` "2026-10-27T00:00:00", `validThrough` "2026-11-10T23:59:59", `employmentType` ["FULL_TIME"], `baseSalary.value` {minValue "51647.00", maxValue "54786.00", unitText "YEAR"}, `hiringOrganization.name` "Renfrewshire Council", `jobLocation.address` = {addressCountry "GB"} only (**no town**: take the location from the list card). `description` is 3,954 characters and starts `Advert  Registered Manager - Telecare & Community Alarms   Previous applicants need not apply.   Lead the Future of Tech...`
**FIELD MAP:** job_id `myjobscotland:{id}`; title card link text; company `hiringOrganization.name` (or the card's "Published by X"); location card `.mjs-card__description p` text, `_unknown_` if empty; salary from `baseSalary` min/max formatted `£51,647 - £54,786` (if min==max one figure; if absent `_unknown_`); posted_date `datePosted[:10]`; closing_date `validThrough[:10]`; description JSON-LD `description` stripped; job_url the job link; apply_url `https://myjobscotland.gov.uk` + the Apply href (from the card).
**EXPECTED ANSWERS (job 494353):** job_id `myjobscotland:494353` | title `Registered Manager (Permanent)(Full Time)` | company `Renfrewshire Council` | location `Mile End Centre, Paisley` | salary `£51,647 - £54,786` | posted_date `2026-10-27` | closing_date `2026-11-10` | job_url `https://myjobscotland.gov.uk/councils/renfrewshire-council/jobs/registered-manager-permanentfull-time-494353`.
Also assert: the card date title `27/10/2026 - 10/11/2026` parses to `2026-10-27` and `2026-11-10`; a card with no salary tag gives `_unknown_`.
**Closed rule:** complete feed (whole current list each run). After a full run (collected ≈ stated total), stored jobs not returned have closed; partial run closes nothing.
**Live smoke test (human):** `--pages 2` stores 50 jobs; full run prints `collected ~2092 of 2092`.

---
## R04. jobs.ac.uk  (university and research jobs; HTML list + JobPosting JSON-LD)
**Access:** plain GET, no bot check. robots.txt disallows `/job/feedback/` and `/enhanced/fp/`; has `Sitemap: https://www.jobs.ac.uk/sitemapindex.xml`. 1 s between requests.
**List:** `https://www.jobs.ac.uk/search/?keywords={kw}&sortOrder=0&pageSize=25&startIndex={n}` where `startIndex` is **1, 26, 51, ...** (1-based, step 25). Page text `Page 2 of 28` was seen for `keywords=policy`. Verified paging gives new jobs each page.
**IMPORTANT UNKNOWN (must be reported, never hidden):** with an empty `keywords=` the page says `Page 1 of 100`, so results are probably **capped at about 100 pages (2,500 jobs)**. The scraper must therefore run **several searches** (the keyword list goes in a constant at the top: `policy, economics, public affairs, politics, government, research assistant, analyst, finance, regulation`) and de-duplicate by job code, and it must print for each search `pages = N of the shown total`, warning when a search hits 100 pages. The SITEMAP (`sitemapindex.xml`) is a possible full enumeration route: the scraper should offer `--sitemap` as an optional later improvement (not required for the first version).
**LIST CARD (real, full):**
```html
<div class="j-search-result__result ie-border-left" data-advert-id="1090317">
 <div class="j-search-result__text">
  <a href="/job/DTF127/quality-and-policy-manager"> Quality and Policy Manager </a>
  <div class="j-search-result__department"> Education &amp; Student Outcomes </div>
  <div class="j-search-result__employer"> <b>University of Cambridge</b> </div>
  <div>Location: Cambridge </div>
  <div class="j-search-result__info"> <strong>Salary: </strong> £35,608 to £46,049 </div>
  <div> <strong>Date Placed: </strong>08 Oct </div>
 </div>
 <div class="j-search-result__date-logos"><div class="j-search-result__date"><span class="j-search-result__date-span j-search-result__date">Closes</span> <span class="j-search-result__date-span j-search-result__date--blue ">13 Nov</span></div></div>
</div>
```
**Warning:** the card dates have **no year** (`08 Oct`, `13 Nov`). Use the job page JSON-LD for ISO dates; do not guess years from the card.
**JOB PAGE:** one JobPosting JSON-LD. Real: `title` "Quality and Policy Manager", `datePosted` "2026-10-08T00:00:00+00:00", `validThrough` "2026-11-13T00:00:00+00:00", `employmentType` "Full Time,Permanent", `hiringOrganization` {name "University of Cambridge", department {name "Education & Student Outcomes"}}, `jobLocation` [{address {addressLocality "Cambridge", addressRegion "England", addressCountry "United Kingdom"}}] (a list; can hold several places), `baseSalary.value` {unitText "YEAR", minValue "35608.00", maxValue "46049.00"}. `description` is HTML (3,560 characters), starts with empty `<p></p>` tags then `<p><strong>The Education Quality and Policy Office (EQPO) seeks a dedicated individual to join o...`
**FIELD MAP:** job_id `jobsac:{code}` where code is the URL part after `/job/` (`DTF127`); title JSON-LD `title`; company `hiringOrganization.name`; location each `jobLocation` as `"{addressLocality}, {addressCountry}"` (skip the region), joined with `"; "`; salary `£35,608 - £46,049` from min/max (same rules as R03; also accept the card text `£35,608 to £46,049`); posted_date `datePosted[:10]`; closing_date `validThrough[:10]`; description stripped; job_url `https://www.jobs.ac.uk/job/{code}/{slug}`; apply_url same as job_url.
**EXPECTED ANSWERS (job DTF127):** job_id `jobsac:DTF127` | title `Quality and Policy Manager` | company `University of Cambridge` | location `Cambridge, United Kingdom` | salary `£35,608 - £46,049` | posted_date `2026-10-08` | closing_date `2026-11-13` | job_url `https://www.jobs.ac.uk/job/DTF127/quality-and-policy-manager`. Card `data-advert-id` is `1090317` (keep it inside `raw_record`).
**Closed rule:** search source (a run only sees its keyword searches): a job is closed only when `closing_date` has passed.
**Live smoke test (human):** `--keyword policy --pages 2` stores 50 jobs; prints `Page 1 of 28` style totals; a keyword search that reaches page 100 prints the cap warning.

---
## R05. CharityJob  (charity and NGO jobs; HTML list + JobPosting JSON-LD)
**Access:** plain GET, no bot check. robots.txt disallows `/feeds/`, `/Invoice/`, `/attachments/`, `/meet/`, `/interview`: **do not use any of those**. 1 s between requests.
**List:** `https://www.charityjob.co.uk/jobs` then `?page=2`, `?page=3`, ... The page says `Page 1 of 111` and a headline figure of `3,000` (it may be a rounded or capped number: **do not trust it as the total**). 15 job links per page were seen; page 1 and page 2 share no jobs. Stop when a page has no job links. Print `pages read` and `jobs collected`, and warn that the headline figure was `3,000`.
**LIST CARD (real, trimmed):**
```html
<article job-id="1089669" is-future-job="false" is-expired-job="false" partner-id="..." data-result-position="1" class="job-card-wrapper ...">
 <div class="job-title"><span class="hidden-xs hidden-sm">Membership Communications Officer </span>
   <a href="https://www.charityjob.co.uk/jobs/hospice-uk/membership-communications-officer/1089669" class="hidden-md hidden-lg">Membership Communications Officer</a></div>
 <div class="organisation">Hospice UK, Multiple Locations (Hybrid)</div>
 <div class="job-summary-item"><i class="cj-icon icon-pound"></i><span>£34,480 per year</span></div>
 <div class="posted-item"> Posted today </div>
</article>
```
Job link form: `https://www.charityjob.co.uk/jobs/{organisation-slug}/{title-slug}/{id}` (id is the last number; also the `job-id` attribute). The card says `Top job` for promoted ones.
**JOB PAGE:** one JobPosting JSON-LD. Real: `identifier` {name "Hospice UK", value "1089669"}, `title` "Membership Communications Officer", `datePosted` "2026-11-03", `validThrough` "2026-11-23", `employmentType` "FULL_TIME", `baseSalary.value` {minValue 34480, maxValue 34480, unitText "YEAR"} (**min equals max**), `hiringOrganization.name` "Hospice UK", `industry` ["Communications", "Content Writing / Copywriting", "Engagement / Outreach", "Charities", "Health", "Membership Organisations"], `jobLocation` = **a list of 4 places**, all London (`addressLocality "London"`, `addressRegion "England"`, `addressCountry "GB"`, some with a `postalCode` like `WC2N`, `WC1X`; two are identical apart from the postcode). `description` HTML, 4,418 characters.
**FIELD MAP:** job_id `charityjob:{id}`; title `title`; company `hiringOrganization.name`; location each `jobLocation` as `"{addressLocality}, {addressRegion}"` (the country is the code `GB`, so skip it), **remove duplicates keeping order**, join with `"; "`; salary `£34,480` (one figure when min==max, otherwise `£a - £b`; period `per year` is implied, say nothing); posted_date `datePosted`; closing_date `validThrough`; description stripped; job_url the job link.
**EXPECTED ANSWERS (job 1089669):** job_id `charityjob:1089669` | title `Membership Communications Officer` | company `Hospice UK` | location `London, England` | salary `£34,480` | posted_date `2026-11-03` | closing_date `2026-11-23` | job_url `https://www.charityjob.co.uk/jobs/hospice-uk/membership-communications-officer/1089669`.
Also assert: min != max gives `£a - £b`; an empty `jobLocation` gives `_unknown_`.
**Closed rule:** treat as a search source (unsure whether the list is complete): closed only when `closing_date` has passed.
**Live smoke test (human):** `--pages 3` stores about 45 jobs; a full run prints how many pages and jobs and the `3,000` warning.

---
## R06. Jobs Go Public  (public-sector board; HTML list + JobPosting JSON-LD; **slow by rule**)
**Access:** plain GET, no bot check on the pages we loaded. **robots.txt says `Crawl-delay: 10` and `Disallow: /api/gmapi`.** The scraper MUST wait at least 10 seconds between requests and must not touch `/api/gmapi`. Sitemaps listed: `https://www.jobsgopublic.com/sitemap.xml` and `.../search/sitemap.xml`.
**Size and time (state this to the user at the start of every run):** the list says **9,252 jobs**, 10 per page (about 926 pages). At 10 s per request the LIST alone takes about 2.6 hours, and fetching every job page would take about 25 hours. So the scraper has two modes: `--list` (default: list pages only, fills title, company, location, salary from the cards) and `--details` (fetch job pages, only for job ids given by `--ids-file` or `--limit N`). Resumable: it must remember the last page it finished.
**List:** `https://www.jobsgopublic.com/jobs`, then `?page=2`, `?page=3`, ... Verified: page 1 and page 2 share no jobs. Stop when a page has no job links.
**LIST CARD (real, trimmed):**
```html
<div class="jcl-job-teaser-content">
 <div class="jcl-job-teaser-title"><a data-avoid-redirect="true" href="/job/senior-economic-development-tourism-officer-103898">Senior Economic Development &amp; Tourism Officer</a></div>
 <div class="jcl-job-teaser-company"><div class="jobTeaser_companyName___rhEr"><a id="job-teaser-company-link" href="/organization/ashford-borough-council">Ashford Borough Council</a></div></div>
 <div class="jcl-job-teaser-location" data-testid="jcl-job-teaser-location"><span class="popoverlist-no-list-item">Ashford</span></div>
 <div class="jcl-job-teaser-remote">Hybrid</div>
 <div class="jcl-job-teaser-salary">£42,552 - £45,858 per year</div>
</div>
```
Job id = the number at the end of the link (`103898`). The CSS class names carry random suffixes (`jobTeaser_jobTeaserTitle__XIgud`): **match on the stable `jcl-job-teaser-*` classes, never the suffixed ones.**
**JOB PAGE:** one JobPosting JSON-LD. Real (job 113533): `title` "Senior Workforce Project Lead", `datePosted` "2026-10-30T11:14:21+00:00", `validThrough` "2026-11-09T23:59:21+00:00", `employmentType` "FULL_TIME", `hiringOrganization.name` "Royal College of Pathologists", `jobLocation.address` {addressLocality "City of London", addressCountry "GB", addressRegion "", postalCode ""}, `baseSalary.value` {unitText "YEAR", `value` "" (empty string), minValue 44694, maxValue 44694}. **Messy: `description` is HTML-escaped HTML**, it literally starts `&lt;p&gt;&lt;strong&gt;Senior Workforce Project Lead&lt;/strong&gt;&lt;br&gt;&lt;strong&gt;£44,694&lt;/strong&gt;...` (3,775 characters). Unescape it once, then strip the HTML.
**FIELD MAP:** job_id `jobsgopublic:{id}`; title; company; location (card text, or JSON-LD `addressLocality`); salary from the card text (`£42,552 - £45,858 per year` -> `£42,552 - £45,858`) or from JSON-LD min/max (min==max gives one figure); posted_date and closing_date only from the JOB PAGE JSON-LD (`""` in list-only mode); description from the job page only (`_unknown_` in list-only mode); job_url `https://www.jobsgopublic.com/job/{slug}-{id}`.
**EXPECTED ANSWERS:** from the CARD above: job_id `jobsgopublic:103898` | title `Senior Economic Development & Tourism Officer` | company `Ashford Borough Council` | location `Ashford` | salary `£42,552 - £45,858` | posted_date `` | closing_date `` | description `_unknown_`. From the JOB PAGE for 113533: job_id `jobsgopublic:113533` | title `Senior Workforce Project Lead` | company `Royal College of Pathologists` | location `City of London` | salary `£44,694` | posted_date `2026-10-30` | closing_date `2026-11-09`; the description must start with `Senior Workforce Project Lead` and must contain no `&lt;` or `<p>` text.
**Closed rule:** complete list is slow, so treat as a search source: closed only when `closing_date` has passed (known only for jobs with details).
**Live smoke test (human):** `--list --pages 3` (takes about 30 s because of the delay) stores 30 jobs.

---
## R07. W4MP / w4mpjobs  (jobs for MPs' offices, parties and parliament; ASP.NET HTML; 114 jobs)
**Access:** plain GET/POST, no bot check on the pages. There is no robots.txt (404). Small site: 1–2 s between requests. A reCAPTCHA word appears only in the site's "submit an advert" form; ignore it, it is not on the job list.
**List and paging (ASP.NET postback; this is the one tricky part):** `GET https://www.w4mpjobs.org/SearchJobs.aspx?search=alljobs` shows `114 jobs`, 20 per page (6 pages). The "Next Page" link is `javascript:__doPostBack('ctl00$MainContent$DataPager1$ctl02$ctl00','')`. To go to page 2: `POST` the same URL as `application/x-www-form-urlencoded` with the hidden fields copied from the page just fetched (`__VIEWSTATE`, `__EVENTVALIDATION`, `__VIEWSTATEGENERATOR`; HTML-unescape their values first) plus `__EVENTTARGET=ctl00$MainContent$DataPager1$ctl02$ctl00` and `__EVENTARGUMENT=` (empty). **Verified: page 1 has job ids 100635, 100634, 100632 ...; the POST returns page 2 with 100613, 100612, 100611 ...; 20 distinct ids each, no overlap.** For later pages re-read the hidden fields and the Next Page target from each new page; stop when there is no Next Page link. Other searches exist (`search=unpaid`, `nmwandabove`, `rlwandabove`, `adsbeforexpirydate`, `alljobsplusexpired`): use only `alljobs`.
**LIST CARD (real, trimmed). This one already carries schema.org microdata:**
```html
<div itemscope itemtype="http://schema.org/JobPosting">
 <div class="jobadvertdetailbox" id="jobid"><strong><a href="JobDetails.aspx?jobid=100635" title="Look at full details of this job">100635</a></strong>/<span itemprop="title">Digital Campaign Manager</span>, for <span itemprop="hiringOrganization">Somerset Conservatives</span></div>
 <div class="jobadvertdetailbox" id="location" itemprop="jobLocation">Location: Somerset</div>
 <div class="jobadvertdetailbox" id="salary" itemprop="baseSalary">Salary: competitive</div>
 <div class="jobadvertdetailbox" id="dates">Posted on <span itemprop="datePosted">2 November 2026</span>, closes on 12 November 2026</div>
</div>
```
The cards repeat inside one page, each with the same ids (`id="jobid"`), so **find cards by the `itemtype` JobPosting wrapper, not by id.**
**JOB PAGE** (`https://www.w4mpjobs.org/JobDetails.aspx?jobid=100635`, no JSON-LD). Visible text, in this order: `Job Details`, `Reference : 100635`, `Date Added : 2 November 2026`, `Closing Date : 12 November 2026`, `Job Title : Digital Campaign Manager`, `Working For : Somerset Conservatives`, `Location : Somerset`, `Salary : competitive`, `Length of Contract : Until May 2027`, then `Job Details` and the advert text (it starts `Somerset Conservatives are looking for an ambitious, creative and motivated Digital Campaign Manager to help deliver a high-impact digital campaign ahead of the May 2027 local elections.`). Dates are written `2 November 2026` (day, month name, year).
**FIELD MAP:** job_id `w4mp:{id}`; title; company the "for ..." / `hiringOrganization` text; location text after `Location:`; salary text after `Salary:` kept as written (`competitive` stays `competitive`; if empty `_unknown_`); posted_date and closing_date converted from `2 November 2026` to ISO; description the advert text after the second `Job Details` heading, plain text; job_url `https://www.w4mpjobs.org/JobDetails.aspx?jobid={id}`; put `Length of Contract` into `raw_record`.
**EXPECTED ANSWERS (job 100635):** job_id `w4mp:100635` | title `Digital Campaign Manager` | company `Somerset Conservatives` | location `Somerset` | salary `competitive` | posted_date `2026-11-02` | closing_date `2026-11-12` | job_url `https://www.w4mpjobs.org/JobDetails.aspx?jobid=100635`.
Paging test with a fake fetch function: three fake pages (20, 20, 5 cards) where the first two have a Next Page link, stated total 45 -> 45 jobs and no warning; stated total 50 -> warning.
**Closed rule:** `alljobs` is the complete current list, so it is a complete-feed source: after a full run, stored jobs not returned have closed (partial run: close nothing).
**Live smoke test (human):** `--limit 5` stores 5 jobs with descriptions; a full run prints `collected 114 of 114` (the figure will drift).
