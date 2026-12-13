# Sample Pages Index

Collected 29 Nov 2026. Plain GET with `User-Agent: PersonalJobFinder/1.0 (personal use)` unless noted. File paths are relative to this folder. All counts are what the sample showed on that day.

**Totals:** 35 rows. 10 with a sample saved (Bright Blue is list only, Royal Society shows 0 jobs), 21 blocked, 2 not found, 2 skipped by rule.

**Edits to saved files:** email addresses became `jobs@example.invalid`, contact names that were found became "Alex Example", and keys and form/session tokens became "removed". The search for names was by pattern, so do not assume every name is gone. The pages are therefore not byte-for-byte originals.

| Site | Status | List URL | Files | Platform | Job count | Paging | Notes |
|---|---|---|---|---|---|---|---|
| UK Parliament (Commons, Lords) | blocked | https://www.parliament.uk/about/careers/ | none | Cloudflare in front | not seen | not seen | HTTP 403, "Just a moment...". 1 request, then stopped. |
| Scottish Parliament | blocked | https://www.parliament.scot/about/jobs-at-the-scottish-parliament | none | not seen | not seen | not seen | Redirected to webarchive.nrscotland.gov.uk, page "Verifying your browser" (Turnstile check, sent with HTTP 200). Stopped. |
| Senedd (Welsh Parliament) | sample saved | https://jobs.senedd.wales/ | `senedd/list.html`, `senedd/landing.html` | Own careers site with `/ApplyNow/<id>` links; looks like ASP.NET (inferred) | 4 job refs on the page | None seen; all on one page | Full job text is inside the list page; no separate job page link seen. robots.txt 404 on both hosts. Welsh version: swyddi.senedd.cymru (not fetched). |
| Met Office | not found | https://careershub.metoffice.gov.uk/members/index.php | none | TribePad | not seen | not seen | Home loads (login page). `/v2/jobs` and `/jobs/search` gave 404. 3 attempts used. robots.txt 404. |
| UKRI | sample saved | https://fa-evzn-saasfaukgovprod1.fa.ocs.oraclecloud.com/hcmUI/CandidateExperience/en/sites/UKRI-Careers | `ukri/feed.json` (list), `ukri/job-feed.json` (one job), `ukri/list.html` (JavaScript shell, no jobs), `ukri/landing.html` | Oracle Recruiting Cloud, REST API `/hcmRestApi/resources/latest/recruitingCEJobRequisitions` and `...RequisitionDetails` | 20 (`TotalJobsCount`, siteNumber=CX_1001) | `limit=25` inside `finder`; offset not tested | CX_1001 is the value in the page. `siteNumber=UKRI-Careers` returned 23, reason unknown. List has `PostingEndDate` null; closing date is in the detail call. The landing page also links separate boards for MRC (mrc.tal.net) and Innovate UK (Workday), not sampled. Oracle robots.txt 404; ukri.org disallows only /wp-admin/. |
| National Audit Office | sample saved | https://www.nao.org.uk/about-us/jobs/current-vacancies/ | `nao/list-nao-org.html`, `nao/job.html` | List on nao.org.uk; job on Salesforce (`nao.my.site.com`, `xcdrecruit__` pages) | 1 | None seen | Location and salary fields on the job page are empty; they are in the description. robots: nao.org.uk `Disallow:` (empty); my.site.com `Allow: /`, disallows only forgot-password pages. |
| Greater London Authority | sample saved | https://www.london.gov.uk/take-part/working-city-hall/current-vacancies | `gla-london/list.html`, `gla-london/job.html` | City Hall website (own pages) | "Showing 1 - 9 of 9 results" (GLA 6, MOPAC 2, OSDC 1) | None needed at 9; robots allows `?page=` | No disallow seen for these paths; filter and sort query strings are disallowed. No location field seen on the pages. |
| London Councils | blocked | https://www.londoncouncils.gov.uk/ | none | CloudFront in front | not seen | not seen | HTTP 403, "The request could not be satisfied". London council jobs may appear on LGJobs (not checked). |
| LGJobs | sample saved | https://www.lgjobs.com/jobs | `lgjobs/list.html`, `lgjobs/job.html`, `lgjobs/feed-next-data-jobs.json` (extracted from the list page, not a separate request) | Next.js (`__NEXT_DATA__`), Jobs Go Public; job page has JSON-LD `JobPosting` | 9,517 (`result_count`) | `?page=2` link; 10 per page (page 2 not fetched) | robots: `Crawl-delay: 10`, `Allow: /`. My list and robots requests were about 2 s apart. Probably overlaps the existing Jobs Go Public data (not checked). |
| Welsh Government | sample saved | https://cais.tal.net/vx/lang-en-GB/mobile-0/appcentre-ext/brand-7/candidate/jobboard/vacancy/3/adv/ | `welsh-government/list.html`, `feed.xml` (Atom), `job.html`, `landing.html` | tal.net (Oleeo) | 12 ("12 results match", 12 feed entries) | None seen at 12 | Feed: https://cais.tal.net/vx/mobile-0/appcentre-1/brand-7/candidate/jobboard/vacancy/3/feed . The entry checked had title and ID but no closing date; the list table has it. robots: `Crawl-delay: 10`; disallows `/*/agent/`, `/*/ats/`, `/*/channel/` (not used). First two requests were about 2 s apart. Senior roles are linked to Civil Service Jobs. |
| NI Civil Service | sample saved | https://irecruit-ext.hrconnect.nigov.net/jobs/vacancies.aspx | `ni-civil-service/list.html`, `job.html` | ASP.NET WebForms (irecruit) | 9 (each linked twice: main list and footer) | No pager seen | Job URL `vacancies-details.aspx?ID=<guid>`. robots.txt redirects to the home page. nijobs.gov.uk does not resolve. Reachable this time (was not on 25 Nov). |
| WorkInWales | not found | https://workinwales.gov.wales/ | none | not seen | not seen | not seen | `workinwales.gov.wales` and `www.` do not resolve. `workingwales.gov.wales` home loads but no vacancy links matched. |
| Ofwat | blocked | https://www.ofwat.gov.uk/about-us/careers/ | none | Cloudflare | not seen | not seen | HTTP 403, title "Error". |
| Electoral Commission | blocked | https://www.electoralcommission.org.uk/jobs | none | Cloudflare | not seen | not seen | HTTP 403, "Just a moment...". |
| Arts Council England | blocked | https://www.artscouncil.org.uk/jobs | none | Cloudflare | not seen | not seen | HTTP 403, "Just a moment...". |
| OECD | blocked | https://www.oecd.org/en/careers.html | none | Cloudflare | not seen | not seen | HTTP 403, "Just a moment...". |
| European Investment Bank | blocked | https://www.eib.org/en/about/careers/index.htm | none | Cloudflare | not seen | not seen | HTTP 403, "Attention Required!". |
| Council of the EU | blocked | https://www.consilium.europa.eu/en/general-secretariat/jobs/ | none | Cloudflare | not seen | not seen | HTTP 403, "Browser check - Consilium". |
| Centre for Net Zero | blocked | https://www.centrefornetzero.org/careers | none | Vercel | not seen | not seen | HTTP 429, "Vercel Security Checkpoint". |
| Westminster Foundation for Democracy | blocked | https://www.wfd.org/jobs | none | CloudFront | not seen | not seen | HTTP 403. |
| Chatham House (careers page) | blocked | https://www.chathamhouse.org/about-us/careers | none | Cloudflare | not seen | not seen | HTTP 403, "Just a moment...". |
| IISS | blocked | https://www.iiss.org/about-us/careers/ | none | Cloudflare | not seen | not seen | HTTP 403, "Just a moment...". |
| Institute for Fiscal Studies | blocked | https://ifs.org.uk/vacancies | none | Cloudflare | not seen | not seen | HTTP 403, "Just a moment...". |
| The King's Fund | blocked | https://www.kingsfund.org.uk/about-us/jobs | none | Cloudflare | not seen | not seen | HTTP 403, "Just a moment...". |
| Health Foundation | blocked | https://www.health.org.uk/about-the-foundation/jobs | none | not identified | not seen | not seen | HTTP 403, "Access Denied". |
| Social Market Foundation | blocked | https://www.smf.co.uk/about-us/vacancies/ | none | Cloudflare | not seen | not seen | HTTP 403, "Just a moment...". |
| Tony Blair Institute | blocked | https://institute.global/careers | none | Vercel | not seen | not seen | HTTP 429, "Vercel Security Checkpoint". |
| Policy Exchange | sample saved | https://policyexchange.org.uk/careers/ | `policy-exchange/list.html`, `job.html` | WordPress (Elementor) | 1 | None seen | `/about-us/careers/` redirects to the list URL. Job is a normal page linked "Apply". robots: `Disallow:` (empty). |
| Bright Blue | sample saved (list only) | https://www.brightblue.org.uk/who-are-bright-blue/jobs-3/ | `bright-blue/list.html` | WordPress | No job advert seen; page describes work experience | None | The URL in `policy_orgs.py` (`/vacancies/`) is 404. robots: `Disallow:` (empty). |
| Transparency International UK | blocked | https://www.transparency.org.uk/careers | none | Cloudflare | not seen | not seen | HTTP 403, "Just a moment...". |
| Clingendael | blocked | https://www.clingendael.org/vacancies | none | Cloudflare | not seen | not seen | HTTP 403, "Just a moment...". |
| IEEP | blocked | https://ieep.eu/about-us/vacancies/ | none | Cloudflare | not seen | not seen | HTTP 403, "Just a moment...". |
| Royal Society | sample saved (0 jobs) | https://royalsociety.occupop-careers.com/ | `royal-society/feed-LiveJobs.json`, `feed-CurrentState.json`, `list-raw.html`, `list-rendered.html` | Occupop (page title "Cezanne Recruitment"); GraphQL POST to https://gateway.server.occupop.com/graphql | `liveJobs: []` | None seen | The feed itself returns no jobs, so the 0 matches the feed. No job page, so job field names are unknown. Rendered with headless Chromium; the page also sent its own analytics call. Feed files hold the request body and response. robots.txt 404. |
| 80,000 Hours job board | skipped by rule | https://jobs.80000hours.org/ (not requested or verified) | none | Algolia search (from the 25 Nov handover) | about 1,005 on 25 Nov (handover) | not recorded | No requests made. No saved pages or script found in the repo; only notes in `HANDOVER_policy_sources.md` and `arena_handoff/BRIEF_dashboards_and_docs.md`. |
| EURAXESS | skipped by rule | https://euraxess.ec.europa.eu/jobs/search (not requested or verified) | none | Plain HTML (from the 25 Nov handover) | not recorded | not recorded | No requests made. No saved pages found in the repo. The handover says "not probed further". |

EuroBrussels is not listed: already done (`../eurobrussels/fixtures/`).

## Hand-Checked Expected Values

Read from the saved samples.

| Sample | Title | Location | Closing date |
|---|---|---|---|
| Senedd SC-045-26 | Communications Brand and Design Officer | Cardiff Bay | 9 Dec 2026 |
| Senedd SC-043-26 | ICT Network Engineer | Cardiff Bay | 2 Dec 2026 |
| Senedd SC-046-26 | Security Liaison Officer | Cardiff Bay | 10 Jan 2027 |
| UKRI 3147 | Head of BBSRC Estates | United Kingdom | 3 Jan 2027 23:59 (detail feed) |
| UKRI 3115 | Procurement Officer | Harwell, Oxfordshire, United Kingdom | not in list (posted 26 Nov 2026) |
| UKRI 3114 | Procurement Manager | Didcot, Oxfordshire, United Kingdom | not in list (posted 26 Nov 2026) |
| NAO | Graduate Audit Associate (ACA Training Scheme) September 2027 | London / Newcastle (description text) | 10 Dec 2026 |
| GLA 6195 | Principal Policy and Comms. Officer x2 | not shown | 13 Dec 2026 23:59 |
| GLA 6017 | Senior Campaign Lead | not shown | 8 Dec 2026 23:59 |
| LGJobs 121930 | L9 PRINCIPAL SOLICITOR | Nottinghamshire | 4 Dec 2026 |
| LGJobs 119159 | Senior Transport Planner | London Borough of Camden | 13 Dec 2026 |
| LGJobs 129759 | Street Lighting Technician | Barking | 29 Dec 2026 |
| Welsh Gov 4301 | Senior Auditor | Pan Wales | 3 Dec 2026 16:00 |
| Welsh Gov 4338 | Student Planner | not checked | 30 Nov 2026 |
| Welsh Gov 4365 | Cadw Custodian - Kidwelly Castle (Part time) | not checked | 1 Dec 2026 |
| NI IRC330592 | Higher Professional Technical Officer (HPTO) Deputy Conservation Manager | 7A Station Road, Moira | 18 Dec 2026 |
| NI IRC332690 | Higher Scientific Officer - Research Scientist | AFBI Crossnacreevy (may also work at other sites) | 4 Dec 2026 |
| NI IRC328107 | Higher Technical Grade Assistant Warden | Irvinestown Depot | 11 Dec 2026 |
| Policy Exchange | Digital Communications Manager | London | 4 Dec 2026 |

## Pages the Owner Would Need to Save From Their Own Browser

For each: save the job list page, page 2 if there is one, and one job page (File > Save Page As). URLs for blocked sites are the ones that refused; the real list may be a link on from there. Remove personal details before passing saved pages on.

| Site | URL |
|---|---|
| UK Parliament | https://www.parliament.uk/about/careers/ |
| Scottish Parliament | https://www.parliament.scot/about/jobs-at-the-scottish-parliament |
| Met Office | https://careershub.metoffice.gov.uk/members/index.php (find the vacancy search from here) |
| London Councils | https://www.londoncouncils.gov.uk/ |
| WorkInWales | address unknown; start from https://workingwales.gov.wales/ |
| Ofwat | https://www.ofwat.gov.uk/about-us/careers/ |
| Electoral Commission | https://www.electoralcommission.org.uk/jobs |
| Arts Council England | https://www.artscouncil.org.uk/jobs |
| OECD | https://www.oecd.org/en/careers.html |
| European Investment Bank | https://www.eib.org/en/about/careers/index.htm |
| Council of the EU | https://www.consilium.europa.eu/en/general-secretariat/jobs/ |
| Centre for Net Zero | https://www.centrefornetzero.org/careers |
| Westminster Foundation for Democracy | https://www.wfd.org/jobs |
| Chatham House | https://www.chathamhouse.org/about-us/careers |
| IISS | https://www.iiss.org/about-us/careers/ |
| Institute for Fiscal Studies | https://ifs.org.uk/vacancies |
| The King's Fund | https://www.kingsfund.org.uk/about-us/jobs |
| Health Foundation | https://www.health.org.uk/about-the-foundation/jobs |
| Social Market Foundation | https://www.smf.co.uk/about-us/vacancies/ |
| Tony Blair Institute | https://institute.global/careers |
| Transparency International UK | https://www.transparency.org.uk/careers |
| Clingendael | https://www.clingendael.org/vacancies |
| IEEP | https://ieep.eu/about-us/vacancies/ |
| 80,000 Hours | https://jobs.80000hours.org/ (saved pages may contain the search key: delete it before sharing) |
| EURAXESS | https://euraxess.ec.europa.eu/jobs/search |
