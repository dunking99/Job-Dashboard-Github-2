# Where the Strong jobs are applied for (portal resolver)

Written 2026-11-25 03:43 by `apply/resolve_portals.py` from `apply/portals.sqlite`. Jobs: 3164 open, non-duplicate Strong jobs (relevance/scores.sqlite band Strong, dup 0, not closed in lifecycle.sqlite).

How each answer was found: **own link** = the job's stored link already shows the platform; **stored data** = read from the source's raw record / description, no request; **request** = a plain web request (redirects followed); **browser** = real Chrome; **not measured** = not looked up yet.

## Real application platforms (which filler to build next)

| Platform | Jobs | own link | stored data | request | browser | not measured |
|---|---:|---:|---:|---:|---:|---:|
| Workday | 303 | 298 |  | 5 |  |  |
| Greenhouse | 134 | 134 |  |  |  |  |
| Oleeo | 106 | 24 |  | 82 |  |  |
| Oracle | 65 | 55 | 1 | 9 |  |  |
| SmartRecruiters | 63 | 63 |  |  |  |  |
| iCIMS | 46 | 34 |  | 12 |  |  |
| SuccessFactors | 42 | 15 |  | 27 |  |  |
| Pinpoint | 26 | 24 |  | 2 |  |  |
| Workable | 24 | 24 |  |  |  |  |
| Civil Service Jobs | 21 | 21 |  |  |  |  |
| Ashby | 16 | 16 |  |  |  |  |
| Teamtailor | 10 | 3 |  | 7 |  |  |
| BambooHR | 4 | 4 |  |  |  |  |
| Eploy | 4 |  |  | 4 |  |  |
| Recruitee | 3 | 1 |  | 2 |  |  |
| iTrent | 2 | 1 |  | 1 |  |  |
| TalentLink | 2 | 1 |  | 1 |  |  |
| Lever | 2 | 2 |  |  |  |  |
| Eightfold | 2 | 2 |  |  |  |  |
| BrassRing | 1 | 1 |  |  |  |  |
| Cezanne | 1 | 1 |  |  |  |  |
| PageUp | 1 | 1 |  |  |  |  |
| Cornerstone | 1 | 1 |  |  |  |  |
| Zoho Recruit | 1 | 1 |  |  |  |  |
| HiBob | 1 | 1 |  |  |  |  |
| **Total with a known platform** | **881** | | | | | |

Notes: a platform found by **request** is either a redirect to the platform or the employer page's own links (an apply link, or the platform's script/stylesheet when the careers site itself runs on it, e.g. SuccessFactors career sites, Teamtailor, Eploy). Oleeo from rsmuk.com = RSM's page links to rsm-careers.tal.net. Taleo is counted on its own (apply.py counts it as Oracle). Civil Service Jobs is its own system.

## Not on a known platform yet

| Result | Jobs | own link | stored data | request | browser | not measured |
|---|---:|---:|---:|---:|---:|---:|
| Not looked up yet: needs real Chrome (was not running) | 755 |  |  |  |  | 755 |
| Unknown (needs browser) | 464 |  |  |  |  | 464 |
| On the board: Milkround (easy apply) | 219 |  | 219 |  |  |  |
| Employer site (platform not seen) | 186 |  |  | 186 |  |  |
| Not looked up yet: employer page (run --site employer) | 182 |  |  |  |  | 182 |
| Gone (page removed) | 128 |  |  | 128 |  |  |
| Unknown (Adzuna apply link refused) | 100 |  |  | 100 |  |  |
| On the board: eFinancialCareers | 61 |  | 61 |  |  |  |
| Board link, not looked up: Gradcracker | 53 |  |  |  |  | 53 |
| Board link, not looked up: Prospects | 49 |  |  |  |  | 49 |
| On the board: Reed | 42 |  | 39 | 3 |  |  |
| On the board: Indeed (no direct link stored) | 24 |  | 24 |  |  |  |
| Board link, not looked up: TARGETjobs | 6 |  |  |  |  | 6 |
| Unknown (Reed page has no externalUrl) | 5 |  |  | 5 |  |  |
| Board link, not looked up: LinkedIn | 3 |  |  |  |  | 3 |
| Board link, not looked up: StudentJob | 3 |  |  |  |  | 3 |
| Board link, not looked up: CV-Library | 2 |  |  |  |  | 2 |
| Board link, not looked up: Jobs.ac.uk | 1 |  |  |  |  | 1 |

## Per source site

| Site | Jobs | Known platform | On the board itself | Employer site, platform not seen | Gone | Not measured / unknown |
|---|---:|---:|---:|---:|---:|---:|
| Bright Network | 664 | 0 | 0 | 0 | 0 | 664 |
| TARGETjobs | 628 | 389 | 0 | 186 | 47 | 6 |
| eFinancialCareers | 526 | 1 | 61 | 0 | 0 | 464 |
| Milkround | 310 | 0 | 219 | 0 | 0 | 91 |
| Indeed | 306 | 156 | 24 | 0 | 0 | 126 |
| Employer ATS | 247 | 247 | 0 | 0 | 0 | 0 |
| Adzuna | 173 | 0 | 0 | 0 | 73 | 100 |
| UniHub | 74 | 18 | 0 | 0 | 0 | 56 |
| Reed | 55 | 0 | 42 | 0 | 8 | 5 |
| Gradcracker | 53 | 0 | 0 | 0 | 0 | 53 |
| Prospects | 49 | 0 | 0 | 0 | 0 | 49 |
| SmartRecruiters | 40 | 40 | 0 | 0 | 0 | 0 |
| Civil Service Jobs | 18 | 18 | 0 | 0 | 0 | 0 |
| Workable | 12 | 12 | 0 | 0 | 0 | 0 |
| linkedin | 3 | 0 | 0 | 0 | 0 | 3 |
| studentjob | 3 | 0 | 0 | 0 | 0 | 3 |
| cvlibrary | 2 | 0 | 0 | 0 | 0 | 2 |
| jobsac | 1 | 0 | 0 | 0 | 0 | 1 |

## Employer sites with no platform seen (top 25 hosts)

These pages did not link to a known platform. Some are their own system (e.g. a careers site that hosts the form).

| Host | Jobs |
|---|---:|
| apply.deloitte.co.uk | 69 |
| ukstudents.ey.com | 33 |
| kpmgcareers.co.uk | 30 |
| recruitment.macquarie.com | 6 |
| grantthornton.co.uk | 5 |
| citadelsecurities.com | 5 |
| rsmuk.com | 4 |
| train.icaew.com | 3 |
| tikehau-capital-career.talentview.io | 3 |
| careers.hazlewoods.co.uk | 2 |
| investment2020.org.uk | 2 |
| nao.org.uk | 2 |
| apply.skyearlycareers.targetconnect.com | 2 |
| brakescareers.uk | 1 |
| theinterngroup.com | 1 |
| operis.peoplehr.net | 1 |
| crccglobal.com | 1 |
| careers.atkinsrealis.com | 1 |
| tescoearlycareers.groupgti.com | 1 |
| evoportaluk.tracker-rms.com | 1 |
| safran-group.com | 1 |
| nationalpharmacyassociation.livevacancies.co.uk | 1 |
| hrsembcorp.darwinbox.com | 1 |
| jobs.ubs.com | 1 |
| cpl.com | 1 |

## Errors met

| Site | Error | Jobs |
|---|---|---:|
| TARGETjobs | HTTP 403 | 68 |
| Adzuna | HTTP 410 | 67 |
| Adzuna | HTTP 403 | 61 |
| TARGETjobs | HTTP 404 | 43 |
| Adzuna | HTTP 405 | 39 |
| Reed | HTTP 404 | 8 |
| Adzuna | HTTP 404 | 6 |
| Reed | externalUrl not found | 5 |
| TARGETjobs | HTTP 410 | 4 |
