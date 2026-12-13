# RECON PACK R02: SMARTRECRUITERS  (employer feeds; public JSON API, no key, no bot check)
Captured live 2026-11-03 against employer `Wise`. All facts below were observed, not assumed.

## 1. Access
- Public JSON API, GET only. No key, no login, no bot check seen. Plain `urllib`/`requests` works.
- Honest User-Agent: `PersonalJobFinder/1.0 (personal use)`. 0.5 s between calls caused no problems. No rate limit hit (not documented: stay polite).
- The company identifier is case-sensitive as shown on the board (`Wise`). It is the same string that appears in the existing ATS job URLs: `https://jobs.smartrecruiters.com/Wise/...`.
- **Complete-feed** source: each run returns the employer's whole current list. A job missing from the latest complete run has closed.

## 2. How to get EVERY job for one employer
LIST:
```
GET https://api.smartrecruiters.com/v1/companies/{company}/postings?limit=100&offset=0
```
Response keys: `offset`, `limit`, `totalFound`, `content` (list). Page size 100 worked. Increase `offset` by 100 until `offset >= totalFound` or `content` is empty.
COMPLETENESS CHECK: observed `totalFound` 417, collected 417 ids, all unique. The scraper must compare collected with `totalFound` and warn if different.

DETAIL (full description; the list has none):
```
GET https://api.smartrecruiters.com/v1/companies/{company}/postings/{id}
```
Detail keys: `id, name, uuid, jobId, jobAdId, defaultJobAd, refNumber, company, location, customField, releasedDate, creator, postingUrl, applyUrl, referralUrl, jobAd, compensation, active, visibility, industry, function, experienceLevel, typeOfEmployment, language`.
`jobAd.sections` has four parts, each `{"title": ..., "text": "<html>"}`: `companyDescription`, `jobDescription`, `qualifications`, `additionalInformation`.

## 3. Real LIST record (customField list removed to save space; the real record has it)
```json
{"id": "744000159404203", "name": "Senior Staff Software Engineer", "uuid": "f18e99d1-6768-4074-9e23-d09741ccd1b6", "jobAdId": "e6860489-9e0c-4628-ab7d-7ad69840c2fe", "defaultJobAd": true, "refNumber": "R9946", "company": {"identifier": "Wise", "name": "Wise"}, "releasedDate": "2026-11-03T14:52:33.620Z", "location": {"city": "Budapest", "country": "hu", "address": "Váci út, 80", "postalCode": "1133", "remote": false, "hybrid": true, "hybridDescription": "We are visiting the office twice per a week.", "fullLocation": "Budapest, , Hungary"}, "industry": {"id": "financial_services", "label": "Financial Services"}, "department": {}, "function": {"id": "engineering", "label": "Engineering"}, "typeOfEmployment": {"id": "permanent", "label": "Full-time"}, "experienceLevel": {"id": "mid_senior_level", "label": "Mid-Senior Level"}}
```
MESSY POINTS visible in that record (the parser must cope with all of them):
- `fullLocation` contains an empty part: `"Budapest, , Hungary"`.
- `country` is a 2-letter code (`hu`), not a name.
- `department` is an empty object `{}`.
## 4. Real DETAIL facts for the same job
- `applyUrl`: `https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer?oga=true`
- `postingUrl`: `https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer`
- `compensation`: `{"min": 2700000, "max": 3750000, "currency": "HUF", "period": "MONTHLY"}` (this key may be missing on other jobs)
- `jobAd.sections.jobDescription.text` starts: `<p><strong>The team you’ll be working with: Mitigation Platform Squad</strong></p><p>At Wise, we’re on a mission to make financial services faster, si...`

## 5. FIELD MAP (SmartRecruiters -> our `jobs` table)
| our column | comes from | rule |
|---|---|---|
| source | constant | `smartrecruiters` |
| job_id | company + id | `smartrecruiters:{company}:{id}` (matches the existing ATS ids, e.g. `smartrecruiters:Wise:744000158812629`) |
| title | `name` | |
| company | `company.name` | |
| location | `location.fullLocation` | split on `,`, drop empty parts, trim, rejoin with `", "`. Do NOT use the 2-letter country code. If `fullLocation` is missing: `_unknown_`. If `remote` is true append `"; Remote"` |
| salary | `compensation` (detail) | if present: `"{CUR} {min:,} - {max:,} per {period}"` with the period lower-cased from `MONTHLY`/`YEARLY`/`HOURLY` to `month`/`year`/`hour`. Missing: `_unknown_` |
| description | detail `jobAd.sections` | join the four sections that exist, in the order given above, HTML stripped, paragraphs/list items as line breaks |
| posted_date | `releasedDate` | first 10 characters |
| closing_date | not in the API | `""` |
| job_url | `postingUrl` | |
| apply_url | `applyUrl` | |
| raw_record | the list record as JSON text | |

## 6. EXPECTED ANSWERS (hand-written ground truth; the selftest must assert these)
For the real record above (list + the detail facts in section 4):
- job_id `smartrecruiters:Wise:744000159404203`
- title `Senior Staff Software Engineer`
- company `Wise`
- location `Budapest, Hungary`
- salary `HUF 2,700,000 - 3,750,000 per month`
- posted_date `2026-11-03`
- closing_date `` (empty)
- job_url `https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer`
- apply_url `https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer?oga=true`

Messy-case tests the selftest must also include (invented inputs, so write the expected output as given here):
- `fullLocation` `"London, , United Kingdom"` -> `London, United Kingdom`
- `fullLocation` missing -> `_unknown_`
- no `compensation` key -> salary `_unknown_`
- `compensation` `{"min": 30000, "max": 35000, "currency": "GBP", "period": "YEARLY"}` -> `GBP 30,000 - 35,000 per year`

Paging test with a fake HTTP function: `totalFound` 250, pages of 100, 100, 50 -> 250 jobs, no warning. Then `totalFound` 260 with 250 returned -> warning.

## 7. How "closed" works
Complete feed per company: after a full successful run, a stored job for that company that is not returned has closed. Partial or failed run: close nothing.

## 8. Live smoke test (human, not Arena)
`python smartrecruiters.py --company Wise --limit 5` stores 5 jobs with descriptions. Without `--limit` it prints `collected 417 of 417` (count will drift as Wise posts).
