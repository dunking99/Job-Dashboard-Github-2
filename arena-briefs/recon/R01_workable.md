# RECON PACK R01: WORKABLE  (employer feeds; public JSON API, no key, no bot check)
Captured live 2026-11-03 against employer `starling-bank`. All facts below were observed, not assumed.

## 1. Access
- Public JSON API. No key, no login, no bot check seen. Plain `urllib`/`requests` works.
- Honest User-Agent used: `PersonalJobFinder/1.0 (personal use)`. Delay of 0.5 s between calls caused no problems. No rate limit was hit (limit not documented: stay polite).
- Unknown employer slugs (or slugs not on Workable) return `{"results":[],"total":0}` with HTTP 200, or HTTP 404. Both mean "no jobs", not an error.
- This is a **complete-feed** source: each run returns an employer's whole current list. A job missing from the latest run has closed.

## 2. How to get EVERY job for one employer (slug)
LIST (POST, JSON body):
```
POST https://apply.workable.com/api/v3/accounts/{slug}/jobs
Content-Type: application/json
{"query":"","location":[],"department":[],"worktype":[],"remote":[]}
```
Response keys: `results` (10 jobs per page), `total`, and `nextPage` (an opaque token; absent on the last page).
PAGING: send the same body plus `"token": "<nextPage from the previous response>"` until `nextPage` is missing.
COMPLETENESS CHECK: observed 6 pages, 57 jobs collected, and `total` = 57. The scraper must compare the number collected with `total` and print a warning if they differ.

DETAIL (GET, gives the full description; the list does not):
```
GET https://apply.workable.com/api/v2/accounts/{slug}/jobs/{shortcode}
```
Extra keys: `description`, `requirements`, `benefits` (all HTML). Join them into one text and strip the HTML.

Human job page (works, HTTP 200): `https://apply.workable.com/{slug}/j/{shortcode}/`

## 3. Real LIST record (trimmed only by nothing; this is the full record)
```json
{"id": 6037118, "shortcode": "A57043FDA8", "title": "Junior Technical Project Manager - Engine by Starling", "remote": false, "location": {"city": "London", "country": "United Kingdom", "countryCode": "GB", "region": "England"}, "locations": [{"city": "London", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}], "state": "published", "isInternal": false, "code": "IC3", "published": "2026-11-03T00:00:00.000Z", "type": "full", "language": "en", "department": ["Engine by Starling", "Technology"], "accountUid": "e38f5710-8c23-45fa-b817-25db4de2b59a", "approvalStatus": "approved", "workplace": "hybrid"}
```
## 4. MESSY LIST record (several locations in different countries)
```json
{"id": 6240364, "shortcode": "EB69241DF2", "title": "Red Team Operator (Cyber Resilience)", "remote": false, "location": {"city": "London", "country": "United Kingdom", "countryCode": "GB", "region": "England"}, "locations": [{"city": "London", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}, {"city": "Manchester", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}, {"city": "Cardiff", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "Wales"}, {"city": "Southampton", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}, {"city": "Dublin", "country": "Ireland", "countryCode": "IE", "hidden": false, "region": "County Dublin"}], "state": "published", "isInternal": false, "code": "IC4", "published": "2026-11-02T00:00:00.000Z", "type": "full", "language": "en", "department": ["Technology", "Technology Risk & Controls"], "accountUid": "e38f5710-8c23-45fa-b817-25db4de2b59a", "approvalStatus": "approved", "workplace": "hybrid"}
```
## 5. Real DETAIL record (description fields cut to the start; the real ones are long HTML)
```json
{"shortcode": "A57043FDA8", "title": "Junior Technical Project Manager - Engine by Starling",
 "description": "<p>At Engine by Starling, we are on a mission to find and work with leading banks all around the world who have the ambition to build rapid growth businesses, on our technology.&nbsp;</p><p>Engine is ...",
 "requirements": "<p><strong>Ideally you will have:</strong></p><ul><li>End-to-end Project or Programme Management experience, ideally within a technology or financial services environment.</li><li>Proven experience wo...",
 "benefits": "<ul><li>33 days holiday (including public holidays, which you can take when it works best for you)</li><li>An extra day’s holiday for your birthday</li><li>Annual leave is increased with length of ser..."}
```

## 6. FIELD MAP (Workable -> our `jobs` table)
| our column | comes from | rule |
|---|---|---|
| source | constant | `workable` |
| job_id | slug + shortcode | `workable:{slug}:{shortcode}` (same style as the existing ATS ids) |
| title | `title` | strip whitespace |
| company | NOT in the API | comes from the employer list the script reads (a file mapping slug -> display name). If a slug has no name, use the slug and do not guess |
| location | `locations[]` | each place as `"{city}, {country}"`, joined with `"; "`. Skip a part that is empty. If `locations` is empty use `location`. If nothing: `_unknown_`. Add `"Remote"` as a place if `remote` is true |
| salary | not in the API | `_unknown_` |
| description | detail call | `description` + `requirements` + `benefits`, HTML stripped to text, paragraphs and list items kept as line breaks |
| posted_date | `published` | first 10 characters, ISO `YYYY-MM-DD` |
| closing_date | not in the API | `""` |
| job_url | built | `https://apply.workable.com/{slug}/j/{shortcode}/` |
| apply_url | same as job_url | |
| raw_record | the list record as JSON text | |

## 7. EXPECTED ANSWERS (hand-written ground truth; the selftest must assert these)
For the real LIST record in section 3, with slug `starling-bank` and company name `Starling Bank`:
- job_id `workable:starling-bank:A57043FDA8`
- title `Junior Technical Project Manager - Engine by Starling`
- company `Starling Bank`
- location `London, United Kingdom`
- salary `_unknown_`
- posted_date `2026-11-03`
- closing_date `` (empty)
- job_url `https://apply.workable.com/starling-bank/j/A57043FDA8/`

For the MESSY record in section 4:
- location `London, United Kingdom; Manchester, United Kingdom; Cardiff, United Kingdom; Southampton, United Kingdom; Dublin, Ireland`
- posted_date `2026-11-02`

Paging test (use a fake HTTP function inside the selftest): three fake pages of 10, 10 and 5 results where the first two carry `nextPage` tokens, `total` = 25. Expect 25 jobs collected and no warning. Then a fake case with `total` = 30 and 25 collected: expect a warning printed.

## 8. How "closed" works for this source
Complete feed: after a full successful run for a slug, any job previously stored for that slug and not returned now has closed. If the run for a slug fails or is partial, close nothing.

## 9. Live smoke test (done by the human, not by Arena)
`python workable.py --slug starling-bank --limit 5` stores 5 jobs with descriptions. `python workable.py --slug starling-bank` stores 57 and prints `collected 57 of 57`.
