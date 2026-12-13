# Connector specs

One section per source. The **core template** below is the shared skeleton; each source may drop headings that don't apply and add its own.

**Refreshed 9 Dec 2026.** Sections 1–17 keep their original dated observations (the request payloads, selectors and field maps are still valid). The index now covers every built source, and sections 18–31 plus G1–G5 document what was built or wired after 25 Nov 2026. Statuses name their date; anything not dated is from the section itself.

Conventions
- `_unknown_` = not yet obtained. Fill from DevTools captures or docs, never guess.
- **Observed** = seen first-hand in a DevTools capture by Alex (date given). **Tested** = a request we made ourselves. Anything else is marked as an inference.
- Dates are 2026 unless stated.

## Definition of a complete connector
A source counts as complete when it meets all four:
1. **Gets everything.** Paging runs until the source runs out, with a real filter (graduate/UK) rather than a keyword guess.
2. **Stores fully.** All fields kept, `_unknown_` where the source has none, ISO dates, and a job that has left the source is marked closed or removed.
3. **Controllable from the dashboard.** Run, progress bar, Stop, Clear all, and live API quota where there is one.
4. **Documented and verified.** A spec section with dated test results, and a spot-check of stored rows against the live site.

## Source index
| # | Source | Route | Status (dated) | Spec |
| --- | --- | --- | --- | --- |
| 1 | TARGETjobs | Internal JSON search (POST) | built, verified 23 Nov (3,767 = site); finder 8509 | §1, 1.12 |
| 2 | Bright Network | Real Chrome CDP 9222; DOM + JSON-LD | built, details done; finder 8505 (launcher opens 8504 — bug) | §2, 2.13 |
| 3 | Milkround | Results JSON + job-page JobPosting, Chrome 9223 | rebuilt 23 Nov; finder 8510; UK address needed | §3, 3.11 |
| 4 | Reed | Official JSON API (basic-auth key) | rebuilt to standard 1 Nov; description backlog | §4, 13.2 |
| 5 | Adzuna | Official JSON API | rebuilt 1 Nov | §5, 13.3 |
| 6 | Jooble (API) | Official JSON API, 500 lifetime calls | rebuilt 1 Nov | §6, 13.4 |
| 7 | Careerjet | Official JSON API | built, live-tested 31 Oct | §7 |
| 8 | Findwork | JSON API | built, live-tested 31 Oct | §8 |
| 9 | SerpApi (Google Jobs) | JSON API, free tier | built, live-tested 31 Oct | §9 |
| 10 | Prospects (Jisc) | Unauthenticated JSON API + JSON-LD | verified 23 Nov (674 = site); finder 8508 | §10, 10.8 |
| 11 | StudentJob UK | HTML + JSON-LD | built, live-tested 1 Nov | §11 |
| 12 | Employer ATS feeds | Greenhouse/Lever/Ashby/Workable/SmartRecruiters/Workday | 6 platforms tested 1 Nov; slug list pending | §12 |
| 13 | Workable employer boards | Public JSON API | built, live-tested 3 Nov; employer list pending | §14 |
| 14 | SmartRecruiters boards | Public JSON API | built, live-tested 3 Nov; employer list pending | §14 |
| 15 | myjobscotland | HTML + JSON-LD | built, 20 jobs 3 Nov | §14 |
| 16 | Jobs.ac.uk | HTML + JSON-LD, 100-page cap | built, 20 jobs 3 Nov | §14 |
| 17 | CharityJob | HTML + JSON-LD | built, 20 jobs 3 Nov | §14 |
| 18 | Jobs Go Public (Arena) | HTML + JSON-LD, 10 s crawl | built, 20 jobs 3 Nov; bulk copy in G3 | §14, G3 |
| 19 | CV-Library | Chrome + 4 sort orders | built 6 Nov; no full run | §15 |
| 20 | UniHub (Bath MyFuture) | Own logged-in browser tab | run 23 Nov: 697→918; finder 8506 | §16 |
| 21 | eFinancialCareers | Public JSON search, worldwide | built 5–6 Nov; no full run since; finder 8511 | §17 |
| 22 | Indeed | JobSpy → Indeed app GraphQL | 75,995 rows 8 Nov; not registered | §18 |
| 23 | LinkedIn | Guest feed + NordVPN rotation | ~30 jobs/IP before 429; not registered | §19 |
| 24 | Gradcracker | Server-rendered HTML | ~1,441 rows; not in `jobs_all`; not registered | §20 |
| 25 | Jooble website | Chrome CDP 9223 | test only; not registered | §21 |
| 26 | JobTeaser | Chrome CDP 9250 | v4 built; not wired | §22 |
| 27 | Civil Service Jobs | Persistent-Chrome Playwright | 1,333 rows 2 Nov; registered, no finder | §23 |
| 28 | Totaljobs | Playwright + Apify | ~102 rows 3 Nov; hard-coded token; not verified | §24 |
| 29 | W4MP | Playwright headless | 174 DB / 128 CSV; own INSERT (no tracking) | §25 |
| 30 | Prosple | Two public GraphQL services | full run 9 Dec: 3,579 live / 3,835 stored; finder 8527 | §26 |
| 31 | Give a Grad a Go | Public search API | built 8 Dec: 30 = site; finder 8526 | §27 |
| 32 | GradFind | HTML list + id sweep | built 9 Dec; full run not done; finder 8525 | §28 |
| 33 | Policy organisations | ATS feeds / careers pages (`feeds.py`) | built; not registered; chrome_only 9235 | §29 |
| 34 | International/EU bodies | Own feeds / HTML / headless | built; not registered; chrome_only 9235 | §30 |
| — | Not built | EuroBrussels, Public Extra, job_reader | Arena briefs + fixtures only | §31 |
| G1 | NHS Jobs (England + Wales) | XML API + advert pages | verified 25 Nov: 11,884 = site; finder 8520 | G1 |
| G2 | NHS Scotland Jobs | JobTrain `_JobCard` | verified 25 Nov: 834 = site; finder 8521 | G2 |
| G3 | Jobs Go Public (bulk) | `__NEXT_DATA__`, 10/page | verified 25 Nov: 10,423 = site; finder 8522 | G3 |
| G4 | Public bodies | Workday/Oracle/Eightfold/SuccessFactors/iTrent | verified 25 Nov: 203; finder 8523 | G4 |
| G5 | Find a Job / Work Hub | Real Chrome CDP 9230 | capped 894 of 102,958; finder 8524 plan | G5 |

## Core template
1. Identity: name, URL, type, priority, status, date checked
2. Access: auth, cookies needed?, headers, rate limits
3. List request: URL, method, headers, full payload, parameter meanings, paging, max page size
4. Detail request: only if the list lacks full descriptions
5. Response shape: where the jobs array and totals sit, with a trimmed sample
6. Field map: source field to unified record field
7. Quirks and traps
8. Freshness and closure
9. Health checks
10. Open items

---

# 1. TARGETjobs

## 1.1 Identity
| | |
| --- | --- |
| Site | https://targetjobs.co.uk |
| Browse page used | `https://targetjobs.co.uk/search/jobs?search=graduate` |
| Type | Site's own internal JSON search service (not a documented public API) |
| Site tech (observed) | Gatsby front end (`page-data.json`, `gatsby-browser.js` in network list); search calls come from `search.ts:96` |
| Backend (observed) | Response header `X-Powered-By: Express` |
| Search service base URL (observed 29 Oct) | `https://targetjobs.co.uk/ext/svc/inferno-search-service-1-0`, published by the site itself as `siteMetadata.searchServiceUrl` in a Gatsby `page-data.json` (careers-advice sector hub page). This is front-end site config, so the base is likely stable. The `/search` suffix is the endpoint in 1.3 |
| Coverage | Graduate-focused: graduate jobs, internships, placements, work experience (opportunity types seen below) |
| Priority | _unknown_ |
| Status | Spec largely complete and replay-tested 29 Oct 2026. Connector built 31 Oct; live verification pending |
| Robots.txt (fetched 29 Oct) | `User-agent: *`, `Allow: /`, no disallow rules, no crawl-delay. Sitemap: `https://targetjobs.co.uk/sitemap/sitemap-index.xml` |
| Terms of use | _not read_ (deliberately out of scope for now) |

## 1.2 Access
| | |
| --- | --- |
| Auth | None. A plain script with no cookies got `200 OK` and results (**Tested** 29 Oct) |
| Cookies | Browser sent `session`, `client_session_id`, `Pageview-Context-Id` and AWS load-balancer cookies. Not needed for the minimal call. Do not store these |
| Headers in the working test | `Content-Type: application/json`, `Accept: application/json`, `User-Agent: Mozilla/5.0`, `Origin: https://targetjobs.co.uk` |
| Extra header the browser sent | `X-Host: users.targetjobs.co.uk` (not sent in our test, still worked) |
| CORS (response) | `Access-Control-Allow-Origin: https://targetjobs.co.uk`, `Allow-Credentials: true` |
| Rate limits | None encountered in ~60 test requests (see 1.9). True limit _unknown_ |
| Our chosen delay | ~1.2 s between requests during testing. A full snapshot needs only 1 to 5 requests |

## 1.3 List request
| | |
| --- | --- |
| URL | `https://targetjobs.co.uk/ext/svc/inferno-search-service-1-0/search` |
| Method | `POST` |
| Body type | JSON (`Content-Type: application/json`); browser body length 1588 bytes |

**Full browser payload for the search `graduate` (Observed 29 Oct 2026, copied from DevTools Payload → View source), reformatted:**
```json
{
  "fields": [
    "nid","uuid","abstract","promoted","title","featured","location",
    "parent_organisation_title","parent_organisation_uuid","parent_organisation_logo",
    "parent_organisation_status","parent_organisation_url","featured_image_url",
    "thumbnail_image_url","type","body","url","application_email","application_url",
    "application_deadline_date","opportunity_start_date","benefits","salary_range",
    "salary_upper","salary_lower","currency","regions","location","degree_requirements",
    "degree_subjects","opportunity_type","organisation_name","source_organisation_name",
    "pre_register","application_open","free_job","scraped_job","gradsimThumbnailPath",
    "gradsimFeaturedImagePath","gradsimPrimaryCTAUrl","gradsimPrimaryCTAText",
    "gradsimTitle","external_id"
  ],
  "keys": ["graduate", "graduate"],
  "groupBy": null,
  "conditionGroup": {
    "conjunction": "AND",
    "groups": [
      { "conjunction": "OR",
        "conditions": [ { "name": "application_deadline_date", "value": ["0","NOW"], "operator": "NOT BETWEEN" } ],
        "tags": ["facet:application_deadline_date"] },
      { "conjunction": "OR",
        "conditions": [ { "name": "type", "value": "opportunity", "operator": "=" } ],
        "tags": ["facet:type"] }
    ]
  },
  "facets": [
    { "field": "sectors", "min_count": 1, "operator": "OR", "limit": -1 },
    { "field": "opportunity_type", "min_count": 1, "operator": "OR", "limit": -1 },
    { "field": "city", "min_count": 1, "operator": "OR", "limit": -1 },
    { "field": "parent_organisation_title", "min_count": 1, "operator": "OR", "limit": -1 }
  ],
  "sort": [ { "field": "search_api_relevance", "value": "desc" } ],
  "conditions": [ { "name": "last_published", "value": "2026-10-29T15:50:02.000Z", "operator": "<=" } ],
  "limit": 21,
  "offset": 0,
  "includePromoted": true
}
```

**The request field names are snake_case index names; the response uses camelCase.** Mapping (inferred by matching the two lists, not confirmed one by one):
| Request `fields` name | Response field |
| --- | --- |
| `application_deadline_date` | `applicationDeadline` |
| `application_url` | `applicationUrl` |
| `application_open` | `applicationOpen` |
| `opportunity_start_date` | `opportunityStartDate` |
| `opportunity_type` | `opportunityType` |
| `scraped_job` / `free_job` / `pre_register` | `scrapedJob` / `freeJob` / `preregister` |
| `source_organisation_name` | `sourceOrganisationName` |
| `external_id` | `externalId` |
| `parent_organisation_title`, `organisation_name` | `organisation.title` (which one feeds it: _unknown_) |
| `salary_lower`, `salary_upper`, `currency`, `salary_range` | `salary.lower`, `salary.upper`, `salary.currency`, `salary.ranges` |

**Fields in this list that are never returned (Tested on 4,361 jobs):** `abstract`, `benefits`, `degree_requirements`, `degree_subjects`, `url`, `salary_range`, `featured_image_url`, `thumbnail_image_url`, flat `parent_organisation_*`. Rarely returned: `regions` (3 docs), `application_email` (16), `gradsim*` (2). See 1.6. `location` appears twice in the list (harmless).
**Privacy note:** `application_email` can hold a contact email address. Don't request or store it (UK GDPR data minimisation).

**Parameter meanings**
| Param | Meaning | Confidence |
| --- | --- | --- |
| `keys` | Search words. Browser sent the term twice (`["graduate","graduate"]`) | observed; why twice _unknown_ |
| `limit` / `offset` | Page size / start index. Browser used 21 / 0 | observed |
| `sort` | Browser used `search_api_relevance` desc (and `free_job asc` + `random_1000 asc` for the empty default). Working sorts are listed in 1.8; newest-first is `last_published desc` | observed + tested |
| `includePromoted` | Returns the sponsored block (`promoted`) alongside normal results | observed (inferred from response) |
| `conditionGroup.groups[type = "opportunity"]` | **This is the job filter.** Restricts results to jobs, not employers/articles. Explains 3,198 (browser) vs 10,163 (our loose test) | observed + tested result |
| `conditionGroup.groups[application_deadline_date NOT BETWEEN 0 and NOW]` | Excludes jobs whose deadline is already past, so expired jobs vanish from results while this is sent. Jobs with **no** deadline: whether they are kept is _unknown_ | observed; effect inferred |
| `conditionGroup` `tags` (`facet:type`, `facet:application_deadline_date`) | Each UI filter appears to be one group tagged `facet:<field>`. The dropdown filters (location, role type, employer, sector) probably add more such groups (inferred, not captured) | inferred |
| `conditions[].last_published <= value` | Cut-off timestamp equal to the request time. Purpose _unknown_ (could be reused as a "published since" filter, untested) | observed |
| `facets` | Asks for counts by `sectors`, `opportunity_type`, `city`, `parent_organisation_title` (employer). `limit: -1` = all values | observed |
| `fields` | Which fields to return. The full list is above. Our earlier guess failed because it used camelCase response names | observed; failure explained |

**Paging:** `offset` + `limit`. `limit` up to at least 5,000 accepted (Tested). Offset past the last page returns 200 with no documents. See 1.9.
**Extra fields can be requested** by adding names to `fields`: `sectors`, `city`, `changed` (returns `updatedAt`). Tested.
**Recommended base request for a full snapshot:** the payload above with `keys: [""]`, `sort: [{"field":"search_api_relevance","value":"desc"}]`, `limit: 1000`, paging `offset` 0, 1000, 2000... until fewer than `limit` documents come back; add `sectors`, `city`, `changed` to `fields`; drop `application_email` from `fields`.
**Filters (the dropdowns on the site). Observed 29 Oct from six payloads, all with `keys: [""]`; each differs from the empty search only by what is described here:**

Each active filter adds one group to the front of `conditionGroup.groups`:
```json
{ "conjunction": "OR",
  "conditions": [ { "name": "<field>", "value": "<exact value>", "operator": "=" } ],
  "tags": ["facet:<field>"] }
```
| UI filter | `name` | Example value sent |
| --- | --- | --- |
| Role type | `opportunity_type` | `"Graduate job"` (singular) |
| Location | `city` | `"London"` |
| Employer | `parent_organisation_title` | `"KPMG"` |
| Sector | `sectors` | `"Investment banking & fund management"` |

- **Several values in one filter = OR.** They are extra entries in the same group's `conditions`. Seen for sectors: `"Banking, insurance & financial services"` + `"Investment banking & fund management"`.
- **Different filters = AND.** Top-level `conjunction` is `AND`; Graduate job + London gave two groups.
- **Values are exact strings** (case, `&`, commas). Take them from the facet lists in the response (`facets`), don't type them.
- **Always present, no matter what:** the `application_deadline_date NOT BETWEEN 0 AND NOW` group and the `type = opportunity` group, placed after any filter groups.
- **`facets`, `sort`, `fields`, `conditions`, `limit`, `offset` do not change** when filters are applied. So every response carries the full facet lists (sectors, opportunity types, cities, employers).
- **Group order** (opportunity_type before city in the combined case) may follow click order or a fixed UI order: _unknown_, likely irrelevant.
- Sector values seen so far: `Banking, insurance & financial services`, `Investment banking & fund management`. Full list: in the `facets` of any response (not yet captured).
**Request with no search term** (site showed 4,361 results with no term on 29 Oct). Observed from two DevTools screenshots (parsed and raw views), exact full text not copied:
- `keys` is `[""]` (an empty string, not omitted).
- `sort` is `[{"field":"free_job","value":"asc"},{"field":"random_1000","value":"asc"}]`. This is the site's default order: non-free jobs first, then a shuffled order from `random_1000`. **Unstable ordering, don't page through a full pull with it.**
- Other keys (`fields`, `conditionGroup`, `facets`, `conditions`, `limit` 21, `offset` 0, `includePromoted` true) appear identical to the `graduate` request. The `conditions` timestamp was `2026-10-29T15:50:02.000Z`, the same value as in the `graduate` request (it did not update between requests).

## 1.4 Detail request
Not needed. The full job text (`body`, HTML) is in the list response for every one of 4,361 jobs (**Tested** 29 Oct). A separate per-job request was not investigated.

## 1.5 Response shape (Tested 29 Oct, replaying the full browser payload from a script)
```
{
  "search":   { "result_count": 3198, "documents": [ ... ], "facets": [ {name, values:[{count:"1053", filter:"\"Engineering\""}, ...]}, ... ] },
  "promoted": { "result_count": 44-57 (changed between calls), "documents": [ 3 docs only ], "facets": ... }
}
```
- `search.documents` = the real result list. `promoted.documents` always held only **3** docs even when `result_count` said 44 to 57. All 3 were also present in `search.documents`, and 57 docs carry `promoted: true` inside `search`. **The `promoted` block can be ignored.** Effect of `includePromoted: false`: _untested_.
- Facet value shape: `{"count": "1053", "filter": "\"Engineering\""}`. Count is a string; `filter` is the JSON-quoted value to send back in a filter group. Sizes (29 Oct, empty search): sectors 151, opportunity_type 11, city 334, parent_organisation_title (employer) 185. Full dump: `samples/targetjobs_facets.json`.
- Some facet values have a **trailing space** (`"Internal audit "`, `"Corporate finance "`). Send them exactly as given.
- Past the last page: `offset` beyond total returns `200` with 0 documents (no error). Deep offset 20,000 also fine.
- Saved samples: `samples/targetjobs_search_graduate_p1.json` (first 21 results for `graduate`), `samples/targetjobs_facets.json`. The full 4,361-job pull (22 MB) is kept outside the project, in the session scratchpad, not in `samples/`.

## 1.6 Field map (job documents)
Presence is out of the full empty-search pull of **4,361 jobs** (Tested 29 Oct).

| Unified record field | TARGETjobs field | Present | Format / notes |
| --- | --- | --- | --- |
| `source` | constant `targetjobs` | | |
| `source_job_id` | `uuid` | 4361 | Unique across all 4,361 (also `nid`, unique). **Recommended key: `uuid`.** `externalId` is only present on 2,169 and unique among those; mostly on native (non-copied) jobs |
| `title` | `title` | 4361 | string; intake year in 1,469 titles |
| `company` | `organisation.title` | 2208 | Native jobs. **Missing on 2,153 of the 2,154 copied jobs** |
| `company` (copies) | `sourceOrganisationName` | 2154 | Present on exactly the copied jobs |
| `company_url` (extra) | `organisation.path` | 2208 | e.g. `/organisations/bdo` |
| `locations[]` | `location` | 4104 | One free-text string, comma-separated. **Missing on 257 (5.9%)**. International lists occur (e.g. "London, Dublin, Hong Kong, Tokyo, New York..."), so UK filtering must be done in code |
| `locations[]` (alt) | `city` (must be requested in `fields`) | | Array of city names, e.g. `["Manchester","Newcastle","Newcastle upon Tyne"]` |
| `regions` | `regions` | 3 | Array (e.g. `["Europe","UK"]`); almost never present |
| `description_html` | `body` | 4361 | HTML in all 4,361. Min / median / max length 105 / 4,648 / 28,278 characters |
| `closing_date` | `applicationDeadline` | 2846 (65%) | Unix seconds; **always 00:00:00 UTC**; range 2026-10-29 to 2028-01-08. **Missing on 1,515 (35%)**: candidates for `is_rolling` / unknown (not confirmed) |
| `start_date` (extra) | `opportunityStartDate` | 1321 | Unix seconds |
| `is_open` (extra) | `applicationOpen` | 4361 | `true` 4,335, `false` 26 |
| `is_preregister` (extra) | `preregister` | 4361 | The 26 `applicationOpen: false` examples are "register your interest" / "Insight Programme" / "Training Contract" style; no deadline. Candidates for `status = upcoming` |
| `apply_url` | `applicationUrl` | 4312 | **Missing on 49**. See quirks for redirect and tracking |
| `source_url` | `https://targetjobs.co.uk` + `path` | 4361 | `/jobs/{slug}-{nid}` |
| `contract_type` / type | `opportunityType[]` | 4348 | Array. 13 empty. Counts (4,361 pull): Graduate job 2,260; Placement 1,046; Internship 748; Training 95; Vacation scheme 88; Insight programme 48; Law training contract 40; Work experience 11; Postgraduate study 5; Casual work 4; Law pupillage 3 |
| `sectors` (extra) | `sectors` (must be requested) | | Array of strings, a job can have several (e.g. `["Engineering","Mechanical","Automotive"]`) |
| `updated_at` (extra) | `updatedAt` (request field **`changed`**) | | ISO, e.g. `2026-10-29T12:59:16Z` |
| `salary_*` | `salary` object | 1,420 have one | Shapes (4,361): none 2,941; `{currency, lower, upper}` 830; `{ranges: ["£25,000 to £30,000"]}` 538; `{lower, upper}` (no currency) 51; `{currency}` only 1. Values are **strings** |
| `is_scraped` (extra) | `scrapedJob` | 4300 | `true` 2,154; `false` 2,146; null/absent 61 |
| `free_job` (extra) | `freeJob` | 4300 | Same counts as `scrapedJob` (looks identical) |
| `posted_at` | not returned | | See 1.8: filterable and sortable via `last_published`, but not a returned field |
| `raw_json` | whole document | | |
| `remote_type` | _not available_ | | |
| `is_rolling` | _no field_ | | |

**Requested in `fields` but never returned** (absent from all 4,361 documents): `abstract`, `benefits`, `degree_requirements`, `degree_subjects`, `url`, `salary_range`, flat `parent_organisation_*` (the info arrives inside the `organisation` object instead).
**Rare:** `applicationEmail` on 16 docs (**contact email, personal data: do not store**); `gradsimTitle`, `gradsimPrimaryCTAUrl`, `gradsimPrimaryCTAText`, thumbnail/featured paths on 2 docs (employer promo text, ignore).
**Always present but not needed:** `asyncContent`, `featured`, `promoted`, `type` (`"opportunity"`), `thumbnailImage`, `featuredImage`.
**Field names to request for extras:** add `sectors`, `city`, `changed` to the `fields` array.

## 1.7 Quirks and traps (Tested 29 Oct on 4,361 jobs unless noted)
1. **About half the listings are copies.** 2,154 of 4,361 (49%) have `scrapedJob: true`: no `organisation.title`, `sourceOrganisationName` instead, `freeJob: true`, no `externalId`, and tracking in the apply URL. These are secondary copies of jobs that live on the employer's own site or another board. Rank below employer-feed originals when deduping. The other 2,146 are native TARGETjobs listings (employer `organisation` present, `externalId` present).
2. **61 documents have null `scrapedJob`/`freeJob`.** 59 of them have an `externalId` and an `organisation.title`, so they look native. Unconfirmed.
3. **Internal duplicates.** 200 groups (410 jobs, 9.4%) share company + title + location but have different `nid`/`uuid` (e.g. "Graduate - Operations" at Rapid Repair Network ×3, Costain "Graduate System Engineer (PRAMS) - HS2" ×2). Reposts. Dedupe in Phase D.
4. **Apply links.** 435 go through `ad.doubleclick.net` (ad redirect), 2,367 carry `utm_*`, 49 are missing. The remaining links point to employer ATS hosts: many Workday (`*.wd3.myworkdayjobs.com`, `wd107`), Oracle Cloud (`*.oraclecloud.com`), SmartRecruiters, Greenhouse (incl. `job-boards.eu.greenhouse.io`), and employers' own sites. **These URLs are a free source for discovering each employer's ATS and slug** (feeds step 10 of the roadmap).
5. **Everything but a handful of fields is optional.** See the presence column in 1.6.
6. **Salary has four shapes plus none**, values are strings, `ranges` is display text with `£` inside.
7. **Loose requests return non-jobs.** Fixed by sending the `type = opportunity` group (see 1.3).
8. **Request field names are snake_case, response names camelCase.** Replaying the full browser payload returned 3,198 for `graduate` and 4,361 for the empty search, matching the browser exactly.
9. **Counts depend on query and on the deadline filter:** empty search 4,361 with the deadline group, **10,145 without** (5,784 extra, mostly past-deadline jobs); `graduate` 3,198 with, 7,672 without. Counts drift as jobs are added.
10. **International and multi-city locations are common**; `regions` is almost never set. Needs UK detection in code, or a city-facet filter.
11. **Promoted block is redundant** (see 1.5).
12. **Some facet values have trailing spaces.**
13. **Intake year in titles** (2026 to 2028): 1,469 titles. Keep as its own field.

## 1.8 Freshness, sorting and closure
- **Default view hides past-deadline jobs.** The deadline group removes any job whose deadline is before today (earliest deadline in the pull: 2026-10-29). **Jobs with no deadline are kept** (1,515 of the 4,361). Removing the group returns 10,145.
- **Closure:** an expired job drops out of the default results. What happens to no-deadline jobs when they close is _unknown_; needs observation over several days.
- **Posting date:** no date field is returned, but `last_published` works as a **filter** (`operator ">="`, ISO value) and as a **sort**. Counts on 29 Oct (empty search, deadline group on): published since 27 Oct 319; since 22 Oct 383; since 29 Sep 2,494; since 1 Jan 2027 0. So an incremental "new since X" pull is possible.
- **Sorts that work** (Tested): `search_api_relevance desc` (stable: same results on repeat, pages don't overlap); `last_published desc` (newest first; top results matched `nid desc`); `nid desc`; `application_deadline_date` asc and desc; `changed desc`; `free_job asc` + `random_1000 asc` (the site default; repeat calls returned the same order). `created`, `published_at`, `search_api_created`, `search_api_changed` were accepted but gave the same order as the default (likely ignored).
- **`updatedAt`:** request field `changed`.

## 1.9 Performance and limits (Tested 29 Oct, ~60 requests at ~1.2 s spacing; no errors, no throttling seen)
- Maximum page size: `limit` of **1,000** (1.3 s, ~5.8 MB), **2,000** (2.2 s, ~11 MB) and **5,000** (4.8 s, ~25 MB, returned all 4,361) all worked. Higher untested.
- **A full snapshot of every open job is one request** with `limit` 5000 and empty `keys`, or five requests of 1,000.
- No rate limit or blocking encountered at this volume. The real limit is unknown.
- Normal size for health checks (29 Oct): 4,361 open jobs (empty search).

## 1.10 Open items
- [ ] How do jobs without a deadline close? Compare snapshots over several days
- [ ] Does `includePromoted: false` change anything? (promoted block looks redundant)
- [ ] What distinguishes the 61 null-`scrapedJob` jobs?
- [ ] Why does the browser send `keys` twice?
- [ ] Per-job detail request: not investigated (not needed for fields)
- [ ] True rate limit (none hit)
- [ ] Exact meaning of `last_published` (first publish vs republish)
- [ ] Does keyword search match title only, body too? (relevance quality)
- [ ] Decision: how to treat copied jobs (`scrapedJob`) and the 200 internal duplicate groups
- [ ] Decision: UK-only filtering method (city facet vs location text vs both)

## 1.11 Implementation (built 31 Oct 2026; reworked, verified 5 Nov 2026)
**5 Nov changes.** Own `targetjobs/targetjobs.sqlite` and `targetjobs_jobs.csv` (was the old shared DB). Default is now all pages (`--pages 0`); added `--limit`; prints `[n/N]` and a final `Summary:` line; HTTP 403/429/503 stops with exit 2; dropped connections retried 3 times; `--delay` can only be raised; blanks stored as `_unknown_`. The request field list must ask for `url` (not `path`) or `job_url` comes back empty. Registered in `sources.py` and the dashboard (shared connector page). **Live test 5 Nov:** `"graduate finance" --limit 5` returned 2 jobs (the site's own total for that search), second run refreshed both, no duplicates, CSV written, links well-formed. The site reported 3,883 open jobs for an empty search (4,361 on 29 Oct). **Sort menu (5 Nov):** the site's "Sort by" has Default, Most relevant, Latest, Ending soonest. Observed requests/URLs: Latest = `publish_date desc` (`?sort=publish_desc`; NOT `last_published`); Ending soonest = `?sort=application_deadline_asc`; Most relevant = `?sort=score_descending`; Default = shuffle (`free_job asc`, `random_1000 asc`), cannot be compared. `--sort default|relevant|latest|ending` selects one; in a terminal without `--sort` the script asks (1-4); the dashboard gets Latest. Checked 5 Nov with empty search: for Latest, Ending soonest and Most relevant the script's first 5 jobs equal the site's list after the 3 promoted jobs the site pins at the top (not returned by the script). `--site-order` was removed. **Question flow (5 Nov):** plain `python targetjobs.py` in a terminal asks: search term, Role type, Location (type part of a name to search), Sector, list order, how many jobs (blank = all). Each list shows live counts for the choices so far: one request per question with `facets` in the payload (`sectors, opportunity_type, city, parent_organisation_title`, `limit -1`). Tested 5 Nov: counts equal the site's (Graduate job 1948; Accounting & finance 598, or 342 with Graduate job selected); a facet's own field ignores its own filter, like the site. The data holds ~150 sector values; the site dropdown shows 22 (`TOP_SECTORS` in the script), the rest are sub-sectors. Blank order = Default (a shuffle; unsafe for multi-page pulls). Any option on the command line skips the questions; the dashboard uses Latest. **Verification, 5 Nov 2026 (four-point definition).** (1) Gets everything: after clearing the files, Alex's full scrape stored 3,883 jobs (3,883 distinct ids) = the site's own count that day; a full run from the dashboard afterwards read 3,883 of 3,883 and refreshed them all (0 new). (2) Stores cleanly: own `targetjobs.sqlite` (integrity check ok) and `targetjobs_jobs.csv` (3,883 rows, equal to the DB), re-runs refresh in place, clear-all button on the page. Unknown values in that scrape: location 243, salary 3,091 (most jobs list no salary), closing date 1,414 (rolling), apply link 44; title, company, description, job link never unknown. (3) Dashboard, tested in a real browser: sidebar shortcut, page, List order dropdown, Run, live `[n/N]` progress and per-job log. Bugs found and fixed: the script asked its terminal question when run by the dashboard (Windows reports the NUL device as a terminal, so `isatty` was fooled): the dashboard now passes `--sort` and no stdin, and the script falls back to Latest on EOF; a CSV open in Excel crashed the run after saving (now a warning, data stays in sqlite). **Stop button not tested** (a full run ends in about 10 s). (4) This section and the `sources.py` status. **Not yet done:** full pull compared with 3,883, UK-only decision, scraped-copy flag, `posted_date` (the API gives only `updatedAt`, not stored).

Script: `site-scraping-scripts/targetjobs/targetjobs.py`.

**Run**
```
python3 targetjobs.py ["keywords"] [--pages N] [--page-size N] [--delay SECONDS] [--list-results] [--preview] [--site-order] [--role-type VALUE] [--location CITY] [--employer NAME] [--sector NAME]
```
An omitted keyword asks for all open opportunities. The default is one page of 1,000 results; use `--pages 5` for an approximately complete 5,000-result snapshot. The script sends the tested expiry and `type = opportunity` filters, sorts by `last_published desc`, waits 1.2 seconds between pages, and does not request `application_email`.

For a non-writing visual comparison with the TARGETjobs results page, pass `--list-results --preview --site-order --page-size 21`. This mirrors its keyword-search relevance order and prints title, company, location, and closing date for every returned listing.

**Page filters.** `--role-type`, `--location`, `--employer`, and `--sector` correspond directly to the visible Role type, Location, Employer, and Sector controls. Values must be the exact strings displayed by the page; repeat the same option to OR several values, while different option types are ANDed. Example: `--role-type "Graduate job" --location London --sector "Investment banking & fund management"`.

**Stored fields.** Uses `uuid` with `source='targetjobs'` as the shared-table key. It stores the full description from `body`, normalises `applicationDeadline` Unix seconds to ISO `closing_date`, uses `organisation.title` with `sourceOrganisationName` as the copied-listing fallback, and retains the original document in `raw_record`. `posted_date` remains blank because no publish date is returned in a job document. Salary handles both the numeric and display-range shapes.

**Verification still required.** Run a five-job request first, for example:
```
python3 targetjobs.py "graduate finance" --page-size 5
```
Then inspect the saved rows, repeat it to confirm refresh/idempotency, and only then make a larger snapshot pull.

---

## 1.12 Dashboard and Update button (23 Nov 2026)
| | |
| --- | --- |
| Dashboard | `site-scraping-scripts/finder_targetjobs/server.py`, port **8509**; double-click `Site Dashboard/TARGETjobs Dashboard.command` (`.bat` on Windows). Also a tab in the all-sites app (8507) |
| Update button | Runs `targetjobs/targetjobs.py` (unchanged) with `--sort latest`; options: role types, search term, limit, pause (min 1.2 s), backup. Under a minute: 4 requests of 1,000 |
| Full run, 23 Nov 22:13 | Site reported **3,767**; read 3,767; **932 new**, 2,835 refreshed. Stored rows 3,883 -> 4,815 |
| Taken-down jobs | TARGETjobs lists every open job in one search, so a stored job missing from a completed full run is gone. The dashboard records each full run in `targetjobs/last_full_run.json` (date + site count) and hides jobs whose `last_seen` is older. Result: 3,767 open shown = site's 3,767 |
| Filters | Type of job = `opportunityType` (a job can have several); Sector = the 22 values of the site's own Sector menu (the ~130 sub-sectors are not used); Location = `location` |
| Posted date | **The site gives none** (search documents and the job page checked 23 Nov; asking for `publish_date` / `created` fields returns nothing). The dashboard sorts "Newest" by our own `first_seen` and says "Not shown by the site (first seen ...)" |
| Gaps that are the site's | No location on 243 stored jobs and no deadline on ~1,400 (the search document has `location: null` / no `applicationDeadline`). Short descriptions (7 open jobs under 300 characters) are "register your interest" posts |
| Checklist | `verify/verify_site.py targetjobs`: all script checks pass; D3 (Stop) and H1/H2 are by hand |

# 2. Bright Network

Evidence base: (a) Alex's DevTools observations and URL tests, 29 Oct 2026; (b) two pages saved from Chrome ("Save as", so they are the rendered page, not the raw server response): `Technical Work/Bright-Network-ResultsPage.html` (search results page 2, i.e. `offset=10`, "Showing results 11 to 20 of 68") and `Technical Work/Bright-Network-Financial-Markets-Graduate-Programme-New-York.html` (one job page, job 498538); (c) my own plain-script requests (blocked, see 2.2). Selectors below come from the saved files. Live pages use relative links (`/graduate-jobs/...`); the saved files show absolute ones because the browser rewrote them.

## 2.1 Identity
| | |
| --- | --- |
| Site | https://www.brightnetwork.co.uk |
| Type | **Server-rendered HTML.** Job cards sit in the page; no job-list JSON seen in Fetch/XHR |
| Coverage | Graduate jobs, internships and similar across sectors, including finance and public-sector schemes. **Includes overseas roles** (e.g. New York, Wuhan, Shanghai, Seoul, Monaco appeared on one page of results) |
| Status | Structure well understood. **Plain scripts are blocked** (2.2). Real apply link not yet found (2.4) |
| Priority | _unknown_ |
| Terms of use | _not read_ (out of scope for now) |

## 2.2 Access
| | |
| --- | --- |
| Browser check | **Present.** A plain script request (`curl` with a browser User-Agent, 29 Oct) got `403` and a "Just a moment…" challenge page on three URLs: `/robots.txt`, `/graduate-jobs/`, and the `/search/` URL in 2.3 |
| **Real browser works (Tested 29 Oct)** | Driving Alex's own Chrome with the Claude-in-Chrome tools, the search URL loaded with **no challenge**: 10 cards, "Showing results 1 to 10 of 68", page JavaScript could read the cards. So collection is possible **through a real browser session**; plain `curl`/script requests stay blocked. See 2.11 |
| Login | Not needed to view results or job pages. Account needed for the tracker (bookmark) |
| Robots.txt | _could not be read_ (blocked by the same check) |
| Fallback | Email job alerts (see 2.9) |

## 2.3 List request (search pages)
A normal `GET`; the response is an HTML page.

| | |
| --- | --- |
| Base URL | `https://www.brightnetwork.co.uk/search/` |
| Method | `GET` |
| Example | `https://www.brightnetwork.co.uk/search/?content_types=jobs&job_types=Graduate+job&career_path_sectors=Investment+Banking+%26+Asset+Management` |

| Query param | Meaning | Notes |
| --- | --- | --- |
| `content_types` | What to list: `jobs`, `success-stories`, `employers` seen in sidebar links | |
| `job_types` | Role type, e.g. `Graduate job` | Other values _unknown_ |
| `career_path_sectors` | Sector, e.g. `Investment Banking & Asset Management`, `Consulting`, `Consumer, FMCG & Retail`, `Engineering, Energy & Infrastructure`, `Financial Services` | **Repeatable**: several sectors = param repeated (`...&career_path_sectors=A&career_path_sectors=B`). `&` is `%26`, spaces `+`, commas `%2C` |
| `career_path_subsector` | Sub-sector (e.g. Financial Consulting, Management Consulting) | Seen in sidebar links; value format as above |
| `s` | **Keyword search.** The search box is a GET form to `/search/` with a single field named `s` | Inferred from the form markup; not yet tried |
| `offset` | Zero-based start index, **steps of 10** | `offset=0` equals first page |

Paging (Observed):
- 10 results per page. A page reports its position and total as text: **"Showing results 11 to 20 of 68"** (appears twice, desktop and mobile). Page 1 omits `offset`; Next adds `&offset=10`; later pages put `offset` first. **Param order doesn't matter.** Editing `offset` by hand to 10/20/30 works; `offset=0` equals page 1.
- Pagination links: "Previous" and "Next". The Next link is an `<a>` whose `href` contains `offset=`.
- Sidebar counts (e.g. "Jobs (68)", "Success stories (24)") match the total. The count was 69 earlier the same day and 68 on the saved page.
- Whether a larger page size can be requested: _unknown_.
- Sort control: **none found** on the page (no `<select>`). Observed order on the saved page: job IDs roughly descending (499917, 499835, 498538 ... 497967), i.e. roughly newest-first, but not strictly.
- Filters for location, employer or deadline type: _no params seen_. Locations appear in the sidebar only as sector/sub-sector filters.

## 2.4 Detail request (job page)
`GET https://www.brightnetwork.co.uk/graduate-jobs/{employer-slug}/{job-slug}` (strip the `?search_id=...&search_position=...` tracking). Needed for the description: **the list page has no description.** One detail fetch per job (10 per results page).

**Live-page test (29 Oct, job 501045, Marsh):** on the live page the Apply button's `href` attribute is **empty** (`""`), with `class="bk-btn js-redirect-link"`, `target="_blank"`, `rel="nofollow"`. A scripted `.click()` and a real click through the browser tool produced **no visible navigation and no new tab in the tool's tab group**, and no network request was recorded. None of the 18 loaded script files contained the string `js-redirect-link`. So the redirect mechanism is still unknown. A human click in the browser (watching for a new tab) is the next test.

**Real apply link: _unknown_.** The "Apply now" buttons (`a#apply-button-upper`, `a#apply-button-lower`, class `bk-btn js-redirect-link`, `target="_blank"`, `rel="nofollow"`) have as their `href` the **job's own Bright Network URL** (plus the `search_id` params), not the employer's site. Clicking presumably triggers a redirect (server or JavaScript) to the employer. No external URL was found anywhere in the saved page (no `data-*` attribute, no inline script with it). To find out: click Apply now with DevTools Network open (All, not just Fetch/XHR) and note the request. The page also mentions `/api/v1/quick_signin/` and `/api/v1/quick_signup/` (with `object_id=498538`), which suggests a `/api/v1/` namespace exists; nothing else known about it.

## 2.5 Response shape (HTML)

### Results page (one card per job)
```html
<div class="search-result-card ..." data-href="/graduate-jobs/{employer-slug}/{job-slug}?search_id=...&search_position=3">
  <a data-object-id="job.Job:498538" data-result-index="13" data-testid="search-result-link" href="...">
    <h6>Financial Markets Graduate Programme - New York</h6>          <!-- title -->
  </a>
  <a class="tracker-bookmark-btn" data-content-type="job" data-id="498538" data-name="..." data-url="...">  <!-- bookmark, has id and name -->
  <a data-object-id="job.Job:498538" ...><img alt="" src=".../logos/..."></a>                          <!-- logo -->
  <!-- Employer link -->
  <a href="/graduate-employer-company/standard-chartered-bank/">Standard Chartered</a>
  <!-- Locations -->
  <div><img alt="Available locations"> New York </div>
  <!-- Salary -->                                   <!-- ONLY on some cards -->
  <div><img alt="Salary"><span>£36,000</span></div>
  <!-- Deadline -->
  <div><img alt="Calendar"><span><b>Deadline:</b> 13th Nov 2026</span></div>     <!-- or: <span>Rolling deadline</span> -->
</div>
<!-- Desktop job pills -->   <!-- Mobile pills -->     (empty on this page; the "Recently opened" pill is probably here, see open items)
```
- Section markers are HTML comments (`<!-- Employer link -->`, `<!-- Locations -->`, `<!-- Salary -->`, `<!-- Deadline -->`), which give stable anchors.

### Job page
- **`<script type="application/ld+json">` with a `JobPosting`** (Observed). Example values (job 498538):
```json
{ "@type": "JobPosting",
  "title": "Financial Markets Graduate Programme - New York",
  "description": "<p><span>Our Markets team helps clients ... (HTML, 6,039 characters)",
  "datePosted": "2026-10-08T10:48:57.059074+00:00",
  "hiringOrganization": { "@type": "Organization", "name": "Standard Chartered", "sameAs": null, "url": null },
  "employmentType": "FULL_TIME",
  "validThrough": "2026-11-13",
  "jobLocation": [ { "@type": "Place", "address": { "@type": "PostalAddress",
      "addressCountry": "United Kingdom", "addressLocality": "New York", "addressRegion": "East Midlands" } } ] }
```
- **The JSON-LD location is wrong:** a New York job carries `addressCountry: "United Kingdom"` and `addressRegion: "East Midlands"`. Don't trust country or region from it; use the visible "Locations" text or `addressLocality` only.
- The visible info panel (page HTML, with comment markers `<!-- Deadline -->`, `<!-- Published Date -->`, `<!-- Subsector -->`, `<!-- Job Type -->`, `<!-- Locations -->`) holds: `Deadline: 13th Nov 2026`; `Published 3 weeks ago` (relative text; the exact date is `datePosted`); subsector link (`/graduate-jobs/investment-banking/`, text "Investment Banking"); job type link ("Graduate job"); `Locations` ("New York"); and a line `Start Date: July 2027`.
- Employer block: name and sector text ("Standard Chartered", "Financial Services"), link `/graduate-employer-company/standard-chartered-bank/`.
- `<title>`: "{title} - {employer} | Bright Network". Canonical/og:url carries the `search_id` params.
- Saved page size: ~2.8 MB (mostly inlined resources). Normal raw response size: _unknown_.

## 2.6 Field map
| Unified record field | Source | Notes |
| --- | --- | --- |
| `source` | constant `brightnetwork` | |
| `source_job_id` | card `a[data-object-id]` → `job.Job:498538` (also `data-id="498538"`) | Numeric part is the key |
| `title` | card `h6` / job JSON-LD `title` | Includes intake year often ("2027") |
| `company` | card employer link text / JSON-LD `hiringOrganization.name` | |
| `company_slug` | employer link href `/graduate-employer-company/{slug}/` | |
| `locations[]` | card "Locations" div text; job page "Locations" | Single string seen ("London", "New York", "Milton Keynes"). Multiple-location format _unknown_. Overseas jobs present, so UK filtering needed |
| `source_url` | card link, tracking removed | |
| `apply_url` | **_unknown_** (see 2.4) | |
| `closing_date` | card: `Deadline: 13th Nov 2026` (format `13th Nov 2026`: ordinal day, abbreviated month); job: JSON-LD `validThrough` (`2026-11-13`, ISO date) | Prefer `validThrough` |
| `is_rolling` | card shows `Rolling deadline` instead of a date | Job-page and JSON-LD form for rolling jobs: _unknown_ (validThrough probably absent) |
| `posted_at` | JSON-LD `datePosted` (ISO UTC); card has none | Job page also says "Published 3 weeks ago" |
| `contract_type` | JSON-LD `employmentType` (`FULL_TIME`); page "Job Type" says "Graduate job" | Two different meanings |
| `salary_min`/`max` | card Salary span, e.g. `£36,000`, `£30,000` | Only on some cards; range format _unknown_; JSON-LD salary field not seen |
| `start_date` (extra) | job page `Start Date: July 2027` | Format free text |
| `sector` (extra) | employer block text ("Financial Services"); subsector link ("Investment Banking") | |
| `description_html` | JSON-LD `description` | HTML, `<p><span>...` |
| `raw_json` | JSON-LD object + card HTML | |

## 2.7 Quirks and traps
- **Overseas roles appear** in a "graduate-jobs" search (Wuhan, Shanghai, Seoul, New York, Monaco on one page). Filter in code.
- **JSON-LD country/region are wrong** (New York → "United Kingdom", "East Midlands").
- **Same programme, many cities:** Standard Chartered lists "Coverage Banking Graduate Programme" separately for Wuhan and Shanghai, "Mergers & Acquisitions" for London and Korea, etc., each as its own job ID. Not duplicates; do not merge across locations (matches the Chapter 1 dedupe rule).
- **Tracking params** (`search_id`, `search_position`) on every link; strip.
- **Sidebar counts** include cross-sector numbers (e.g. "Engineering (499)" inside the filtered view); don't use them for totals. Use "Showing results X to Y of N".
- **Deadline text format** is human ("13th Nov 2026"); the job page gives the ISO date in JSON-LD.
- **Many cards share one deadline** (13th Nov 2026) for one employer's programmes.
- The saved HTML is the rendered DOM; the raw server response might differ slightly.

## 2.8 Freshness and closure
- `datePosted` and the "Published N weeks ago" text give freshness; `validThrough` / card deadline give the close date; `Rolling deadline` flags rolling jobs.
- How closed jobs disappear from search, and how "Recently opened" is decided (seen as a green tag on a Cooper Parry card on page 1): _unknown_.

## 2.9 Alerts (fallback)
Bright Network offers email job alerts (not set up). They are the fallback if scripts cannot reach the pages.

## 2.11 Browser-driven collection (what works)
Tested 29 Oct 2026 with the Claude-in-Chrome tools on Alex's own Chrome:
- Loading the `/search/` URL works with no challenge; the page's own JavaScript can read all cards in one call: `document.querySelectorAll('div.search-result-card')` gives 10 cards; `a[data-object-id]` gives `job.Job:<id>`; `h6` gives the title; `a[href*="/graduate-employer-company/"]` gives the employer.
- Card text on page 1 (live): `"{title} {employer} {location} [£salary] {Rolling deadline | Deadline: 13th Nov 2026} [Recently opened]"`. The **"Recently opened"** tag is plain text in the card (pill markup not captured).
- The tool blocks returning values that contain query strings (it hid `href`s with `?search_id=`), so extraction should return ids, slugs and text, not full URLs.
- A job page's JSON-LD can be read the same way. For a **rolling** job (Marsh 501045) the `JobPosting` has `datePosted` ("2026-10-28T10:44:11+00:00"), `description` (7,448 chars), `hiringOrganization` with `sameAs`/`url` set (`https://www.mmc.com/`), and **no `validThrough`**; so a missing `validThrough` plus "Rolling deadline" on the page means rolling.
- Cost: 7 results pages (68 jobs for one sector filter) plus 68 job pages per sector per run. Needs Chrome open on this machine; not a headless scheduled job.
- Not done: no attempt to solve or bypass the browser check by script; a challenge that needs a human click would have to be clicked by Alex.

## 2.12 Live check of the Jobs list, 5 Nov 2026 (Observed in Alex's Chrome)
- Scope chosen by Alex: **Content types = Jobs only**: `https://www.brightnetwork.co.uk/search/?content_types=jobs` -> "Showing results 1 to 10 of **4006**" (other content types: Advice 2,927, Career profiles 92, Employers 2,569, Events 102, Postgraduate degrees 98, Success stories 637: not wanted). 10 cards per page, so 401 list pages; paging by `offset` (10, 20, ...).
- **Sort menu** (select `#sort-select`): Most relevant = `sort_by=relevant`, Recently opened = `sort_by=recent`, Closing soon = `sort_by=deadline`.
- **Filters** in the left panel: Sectors, Employers, Locations, Job types, Required Languages. URL params seen on links: `career_path_sectors`, `career_path_subsector`, `employers`, `location`, `no_radius`, `is_remote`, `job_types`, `required_languages`. Counts are shown next to filter values (Job types seen: Degree Apprenticeship 120, Graduate Job 2,051, Immediate Start 7, Industrial placement 699, Internship 781, Knowledge Transfer Partnership 11, Other 143, Training contract 59, Vacation scheme 62, Volunteering 9, Work Experience 46). Whether counts change with other filters selected: not yet checked.
- Card text: title, employer, location, optional salary (may be in euros), `Rolling deadline` or `Deadline: <date>`, optional `Recently opened`. Overseas roles are included.
- **Apply link (Observed by Alex 5 Nov, logged out):** clicking "Apply now" opens a "Sign up to Bright Network to apply" form (education status, nationality, ethnicity, gender...) with "Create account and apply". No external employer link is shown to a logged-out visitor, so the real apply link is behind an account. **Logged in (Observed by Alex 5 Nov):** Apply now opens a Bright Network page `brightnetwork.co.uk/interstitial?type=job_apply&job_id=<id>&client=<employer>` ("Good luck! We're now taking you to the application page... Continue"), which forwards to the employer's own page (Expedia example: `expedia.wd108.myworkdayjobs.com/...`). So a real employer apply link exists, but only through a logged-in session and one extra click per job. Decision for now: `apply_url` = the job's own Bright Network page (`job_url`). Resolving the employer link for 4,000 jobs would mean ~4,000 logged-in redirects, which is heavy and not needed for the shortlist: if wanted, do it later only for shortlisted jobs, in Alex's own logged-in browser. The connector never creates accounts, logs in or handles passwords.
- Job page (screenshot): breadcrumb Home > Graduate Jobs > <sector> > title; boxes for Deadline, Job type (e.g. Graduate job), Sector, Location, Salary; employer name with its sectors; "Quick overview" (AI-generated summary, ignore); description text; "Related Jobs" list (ignore).
- Still open: robots.txt, whether the page size can be raised.

## 2.13 Implementation (built 5 Nov 2026; ready 6 Nov 2026; full details run left for Alex)
Script: `site-scraping-scripts/brightnetwork/brightnetwork.py`, own `brightnetwork.sqlite` and `brightnetwork_jobs.csv`, dashboard page "Bright Network", `sources.py` entry.
**Run:** double-click `open_chrome.bat` (an ordinary Chrome on its own profile `chrome_profile_cdp`, remote-debugging port 9222; click "Stay signed out" on the Chrome welcome screen and "Reject non-essential cookies" on the site), leave it open, then `python brightnetwork.py [--no-details | --details-only] [--sort recent|relevant|deadline] [--limit N] [--pages N] [--delay S]`. The script connects to that Chrome and works in its own tab. `--launch` starts a script-owned Chrome instead.
**Why not a script-launched Chrome:** a Playwright-launched Chrome got through the browser check once, then looped on it (clicked correctly, box came back) on later runs. An ordinary Chrome opened by hand loaded the list with no check. No stealth or flag-hiding is used.
**List step:** `/search/?content_types=jobs&sort_by=<sort>&offset=<n>`, 10 cards per page; saves id (`job.Job:<id>`), title, employer, location, salary, deadline (Rolling deadline = `_unknown_`), job page URL; prints one line per job and `[n/N]`. Checked 5 Nov: the first 5 jobs for "Recently opened" equal the site's first 5 (FCA Edinburgh, FCA Cyber, Conference Producer, Rothesay, FCA Leeds). **Details step:** one job page each; description from the JobPosting JSON-LD (6,000-7,900 characters on the 3 first tested), `datePosted` -> `posted_date`, `validThrough` -> exact `closing_date`; the info panel's Job Type (Graduate job / Internship...), Subsector and Locations are kept in `raw_record` under `detail.panel`. Only jobs with no description are fetched, so a re-run reads just the new ones. `apply_url` = job page (see 2.12).
**Dashboard (tested in a browser 5 Nov):** list order dropdown, Run (list only), "Fetch descriptions" button, live log; 5-job list run and 2-job details run both worked. The dashboard runs scripts with the project `venv` Python, which lacked Playwright: installed it there (`venv\Scripts\python.exe -m pip install playwright`).
**Question flow (5 Nov):** plain `python brightnetwork.py` in a terminal asks: search term (`s`), Job type, Sector, Sub-sector (only those of the chosen sectors, with counts), Location (type part of a name; only the 12 listed cities), Employer (type part of a name; the 100 listed), Required language, list order (blank = Most relevant, the site's default), how many jobs (blank = all), then whether to fetch descriptions now (blank = list only). Each list shows live counts for the choices so far, read from the results page after loading it with those choices (one page load per question). Tested live: Graduate job 2,061 -> + Financial Services 366 (= 285 + 42 + 39 sub-sector counts) -> + London 62; the run then printed the jobs. Sectors are expand buttons without counts (`[id$=-section-toggle-button]` + `#<slug>-facet-container`), sub-sectors are links. Options `--keyword --job-type --sector --subsector --location --employer --language` (repeatable) skip the questions; the dashboard page still passes only the sort. **The browser check appeared again in the ordinary Chrome on later runs** (new tab), so unattended runs may need a click: not yet known how often. **1000-result ceiling (Observed 5 Nov, found by Alex's first full run stopping at exactly 1,000 jobs):** `offset=990` works (results 991-1000) but `offset=1000` returns the site's "Oops! Error code 400" page, for any search. So one search can read at most 1,000 results. The script splits any search over 1,000 by Job type, then Sector, then Sub-sector, then Location, reads each part (<= 1,000) separately, stores each job once, and if a part is still short tries the other two sorts, then warns with the numbers. `--plan` prints the split without reading anything. Plan for the whole Jobs list, 5 Nov: 11 job types add up to exactly 4,005; Graduate job (2,061) splits into 12 sectors of 37, 64, 718, 366, 50, 43, 247, 43, 49, 59, 83 and 298 jobs (2,057 in total, so about 4 Graduate jobs have no sector and may be missed; the script reports any shortfall); all other parts are under 800. The CSV is now always written at the end of a run, even after an error.
**Status 6 Nov 2026 (the four-point check):** (1) Gets everything: list holds 4,003 jobs against 4,006 on the site on 5 Nov (99.9%; counts move by a few through the day); Alex accepted this as the full list, overseas roles included on purpose (no UK-only filter wanted). (2) Stores fully: own `brightnetwork.sqlite` + CSV, skips jobs already described; descriptions exist for 32 of 4,003 so far because the details step (one page per job) has not been run in full. (3) Dashboard: page renders, "Fetch descriptions" button starts `--details-only` through the dashboard (2-job run worked, log shown, Stop button appears); a stop signal ends a run cleanly and leaves the database intact (tested from the terminal). (4) Documented here. **To finish: Alex runs the full details step** (dashboard button with no job limit, or `../../venv-mac/bin/python brightnetwork.py --details-only`; Mac: open Chrome with `open_chrome.command`; resumable; at least 1.5 s per page, roughly 2 hours or more, not timed).
**Fixes 6 Nov:** a job page's JSON-LD title can have a line break where the list has a space ("...Placement\n2027"); the title check now ignores whitespace differences (before, such jobs were rejected as "a different job"). Details lines now print the company. **Rolling deadline jobs (2,451 of 4,003):** the details step does not give them a closing date (7 of the first 24 detailed jobs stayed `_unknown_`); the word "Rolling deadline" is only in `raw_record`. **Posted dates:** the first 24 were all 2026-11-05 (the newest jobs); a spread is expected after the full run.
**Still open:** UK-only (not wanted), closing/removing jobs no longer listed, and the terminal filter question flow was last tested 5 Nov.

## 2.14 All filters of the Jobs list (Observed live 5 Nov 2026, Jobs = 4,004-4,006 depending on the minute)
| Filter | URL param | What the panel shows | Values / notes |
| --- | --- | --- | --- |
| Content types | `content_types` | All, Advice (2,927), Career profiles (92), Employers (2,569), Events (102), Jobs (~4,005), Postgraduate degrees (98), Success stories (637) | We use `jobs` only (`pages` = Advice, `career-profiles`, `employers`) |
| Sectors | `career_path_sectors` | 12 top-level sectors, **no counts**, each expands to sub-sectors | Consulting; Consumer, FMCG & Retail; Engineering, Energy & Infrastructure; Financial Services; Investment Banking & Asset Management; Law; Management & Operations; Marketing, Media & PR; Pharmaceuticals & Science; Public Sector & Charity; Sales, Recruitment & Commercial; Technology & IT Infrastructure |
| Sub-sectors | `career_path_subsector` | 41, **with counts** | Consulting: Financial Consulting 46, Management Consulting 32, Strategy Consulting 15. Consumer, FMCG & Retail: Consumer Goods & FMCG 32, Retail & Fashion 40, Supply Chain & Logistics 73. Engineering, Energy & Infrastructure: Architecture 12, Energy 92, Engineering 873, Property & Construction 244. Financial Services: Accounting, Audit & Tax 514, Insurance & Pensions 65, Retail & Corporate Banking 70. Investment Banking & Asset Management: Asset & Investment Management 60, Investment Banking 32, Private Equity 17, Trading 35. Law: Commercial Law 240, Criminal Law 1. Management & Operations: Business Management 312, Entrepreneurship 5, Human Resources (HR) 47, Operations & Communications 141. Marketing, Media & PR: Journalism & Publishing 9, Marketing 102, Media, Film & TV 8, Public Relations (PR) 10. Pharmaceuticals & Science: Pharmaceuticals 13, Science & Research 80. Public Sector & Charity: Charity & Social Enterprise 7, Education & Teaching 17, MBAs 1, Postgraduate Degrees 1, Public Sector & Government 61. Sales, Recruitment & Commercial: Recruitment 6, Sales & Commercial 125. Technology & IT Infrastructure: Consulting & Project Management 100, Cyber Security 38, Data Science & Analytics 160, IT Infrastructure 67, Software Development 193 |
| Employers | `employers` | **100** employers with counts, no "show more" seen | e.g. Arup 148, Accenture 15. Whether more than 100 employers exist or the panel has a search box: not checked |
| Locations | `location` (+ `no_radius`, `is_remote`) | 12 cities with counts, plus a city search box (`cities_suggest`) and a remote option | Belfast 93, Birmingham 265, Bradford 9, Bristol 317, Cardiff 79, Edinburgh 188, Glasgow 189, Leeds 211, Liverpool 58, London 1,078, Manchester 334, Sheffield 58. Value is lower-case (`london`). Other cities only via the search box (not tested) |
| Job types | `job_types` | 11 with counts | Degree Apprenticeship 128, Graduate job 2,061, Immediate Start 7, Industrial placement 699, Internship 781, Knowledge Transfer Partnership 11, Other 143, Training contract 59, Vacation scheme 62, Volunteering 9, Work Experience 45. Value is the label (`Graduate+job`) |
| Required Languages | `required_languages` | 13 with counts | Arabic 1, Czech 1, Danish 2, Dutch 2, French 14, German 10, Greek 1, Italian 4, Mandarin 2, Norwegian 1, Polish 1, Spanish 6, Welsh 1 |
**Counts react to other filters (Tested 5 Nov):** with `job_types=Graduate job` the total became 2,060 and Engineering 873 -> 481, Accounting, Audit & Tax 514 -> 285, Software Development 193 -> 101, Arup 148 -> 60, London 1,078 -> 509, French 14 -> 7. A filter's own list is not narrowed by itself (Job types still showed Internship 781). Same behaviour as TARGETjobs. A live question flow would read these counts from the page of each combination (one page load per question).
Sort: `sort_by` = `relevant` | `recent` | `deadline`. Paging: `offset`. Filter values for sectors/sub-sectors use the visible text (`career_path_sectors` seen in spec 2.3). Not checked: whether several values of one filter can be combined (repeat the param, as the older spec notes for sectors) and the exact sector param text for each of the 12.

## 2.10 Open items
- [ ] **Real apply link:** a human click on "Apply now" watching for a new tab/redirect (automated clicks showed nothing)
- [x] Can the pages be read at all? Plain scripts: no. Real Chrome: yes (2.11)
- [x] Page 1 content: "Recently opened" is plain text in the card; markup not captured
- [ ] A job with multiple locations (none seen: each city is its own job, e.g. Schroders "Wealth Trainee 2027" in 6 cities as 6 IDs) and one with a salary range (only single figures seen: £50,000, £36,000, £30,000)
- [ ] Keyword param `s`: confirm by typing a word in the search box and copying the URL
- [ ] Other `job_types` values (internship, placement, etc.) and other `career_path_sectors` values; value format for sub-sectors
- [ ] Any location/employer filter in the URL
- [ ] Larger page size possible?
- [ ] How closed jobs disappear; how "Recently opened" is decided
- [ ] Robots.txt content (needs a browser to read it)
- [ ] Decision: set up email alerts as the practical route, and/or save pages by hand as a long-term source?

---

# 3. Milkround

Evidence base, 29 Oct 2026: (a) plain script requests (`curl`); (b) Alex's Chrome driven with the Claude-in-Chrome tools. Nothing from Alex's own DevTools yet. **Results markup, paging and job URLs are not captured.**

## 3.1 Identity
| | |
| --- | --- |
| Site | https://www.milkround.com |
| Operator | Part of the StepStone/Totaljobs group (the consent manager loads `stepstone-uk` assets; footer links to the "StepStoneGroup/totaljobs-group" careers page). Observed, not otherwise confirmed |
| Type | _unknown_ (HTML or hidden JSON; see 3.5) |
| Coverage | Graduate jobs, schemes, internships (homepage title: "Graduate Jobs, Schemes & Internships") |
| Status | Early. Results did not render in the driven browser (3.2) |
| Priority | _unknown_ |
| Terms of use | _not read_ (out of scope for now) |

## 3.2 Access
| | |
| --- | --- |
| Plain script | `/robots.txt` returned `200` immediately. A request to the homepage returned no response (curl code `000`), and a request to a search URL hung for over 120 s until stopped. So plain scripts are stalled or filtered, not given a visible challenge page |
| Real Chrome, homepage | Loads normally. A cookie-consent dialog appears; I chose "Just Necessary" |
| Real Chrome, `/jobs?q=graduate` | The address gained a `bm-verify=...` token parameter and the tab showed a browser error page ("Frame ... is showing error page"). Consistent with a bot-verification step; vendor not identified |
| Real Chrome, `/jobs/graduate` | Page loads with filters and the text **"There is no job matching your search: Graduate"**, while the sidebar still shows facet counts (Job types: Part Time 466, Temporary 97). **Unknown whether this is true (no matching jobs) or an effect of the automated session suppressing results.** Needs a human check |
| Search URL pattern | Submitting the homepage search box goes to `/jobs/{keyword}?searchOrigin=Homepage_top-search`. Also seen: `/jobs?q={keyword}` (triggered the `bm-verify` step) |
| Other URLs seen | `/browse-graduate-jobs` (browse by keyword, sector and location), `/browse-jobs`, `/jobs-at/...`, `/job/...` (from robots.txt) |
| Login | Not needed to view the search page. "Sign in" and "CV Registration" exist |

## 3.3 robots.txt (fetched 29 Oct 2026, recorded for reference, not acted on)
- Named agents (Twitterbot, Bingbot, etc.) get allow-lists for `/job/`, `/jobs/`, `/jobs-at/`, `/advice/` and similar; Amazonbot is disallowed entirely.
- `User-agent: *` block: disallows `/*&page=*`, `/*?sort=*` and `/*?Sort=*`, `/*?salary=*`, `/*postedwithin=*`, `/*/apply?` and `/*/apply$`, `/Login/`, `/savedjobs`, `/personalisation/`, `/JobSearch/RSS.aspx`, `/WebServices/`, `/cannedsearch/`, among others. Allows `/*?q*&page=`.
- Crawl-delay: 5 (only in the Bing/Yahoo/Applebot block).
- Implies: job detail pages live under `/job/...` and keyword searches under `/jobs/{keyword}`; paging is a `page` query parameter; sorting and date-posted filters use `sort` and `postedwithin` parameters (names inferred from the disallow lines).

## 3.4 List request
_unknown._ Observed so far: GET `/jobs/{keyword}`. Paging parameter likely `page` (inferred from robots.txt). Filters in the sidebar: Locations (popular locations), Job types (Part Time, Temporary), Date posted, Commute time, Type of Company, Salaries. Their parameter names: _unknown_.

## 3.5 Response shape
- Page is not a Next.js page (`__NEXT_DATA__` absent). Only JSON-LD present: a `BreadcrumbList`.
- Components carry `data-genesis-element` attributes (e.g. `CARD`, `CARD_HEADER_CONTAINER`, `CARD_HEADING`, `CARD_CONTENT`); on the empty-results page the `article` elements were filter panels, not jobs.
- Background requests seen on the results page (none was a job list): `/candidate-auth/whoami`, `/header-footer-bff/latest-search-track`, `/header-footer-bff/candidate/auth`, `/header-footer-bff/saved-jobs-count`, `/sp/api/recommender-widget/site-id/9/lang-name/en/user/{uuid}` (a recommendations widget, not examined), consent-manager JSON files, an Optimizely datafile, Amplitude config.
- Job-list markup, field names, count text, pagination: _unknown_ (no job cards rendered).

## 3.6 Field map
_not started._

## 3.7 Quirks and traps
- Results were empty in the driven browser despite facet counts.
- `?q=` URL form triggered a verification token and error page; the `/jobs/{keyword}` form loaded.

## 3.8 Freshness and closure
_unknown._

## 3.9 Alerts (fallback)
The homepage offers "Get job matches by email" (set up a targeted alert). Not set up.

## 3.10 Open items
- [ ] **Human check:** open `https://www.milkround.com/jobs/graduate` in your normal Chrome. Do job results appear? How many?
- [ ] If results appear: DevTools Network (All, then Fetch/XHR) capture as for TARGETjobs: is the list in the HTML or from a data request? Copy request URL, method, payload, and a preview
- [ ] Results markup (one card), paging (click page 2: what changes in the URL?), total count text
- [ ] One job page (`/job/...`): structure, JSON-LD, apply link
- [ ] Parameter names for sort, date posted, location, job type, salary
- [ ] Whether the driven (automated) browser gets suppressed results while a human gets real ones
- [ ] Decision: alerts as fallback

---

## 3.11 Rebuilt with full descriptions; dashboard (23 Nov 2026). Supersedes 3.1-3.10 where they differ
| | |
| --- | --- |
| Scripts | `milkround/milkround.py` (6 Nov, unchanged: results pages only, 300-character snippet) and **`milkround/milkround_full.py`** (copy + a job-page step). The dashboard uses `milkround_full.py` |
| Chrome | Its own Chrome on port **9223** with `milkround/chrome_profile_cdp` (`open_chrome.bat`; Mac `open_chrome.command` added 23 Nov). The dashboard opens it by itself |
| UK address needed (Tested 23 Nov) | With a VPN set to the USA every page answered **"Access Denied"** (Akamai, `errors.edgesuite.net`) and totaljobs.com dropped the connection. With a UK address both work |
| Automatic check (Tested 23 Nov) | The site (Akamai) now and then serves a "Challenge Validation" page: a proof-of-work puzzle the browser solves by itself in ~5 s, then reloads. A `fetch()` from inside the tab gets the puzzle page and cannot solve it; a real page load passes. So the results pages are now real page loads (tab goes to `?page=N`, list read from `window.__PRELOADED_STATE__`), and a job-page fetch that gets the puzzle reloads the tab first, then retries |
| Results list | `https://www.milkround.com/jobs/permanent?page=N`, 25 cards per page; the site reported **5,230** on 23 Nov (5,756 on 6 Nov) |
| **Results pages refused (Tested 23 Nov, 22:20-22:30)** | After ~100 jobs (4 results pages) every **listing** page (`/jobs/...`, `/jobs-at/...`, any `?page=`) answered with the check, and when Chrome solved it the site dropped the connection (`ERR_HTTP2_PROTOCOL_ERROR`); 8-10 s spacing did not help, and it had not lifted 15 minutes later. The homepage, `/browse-graduate-jobs` and **job pages kept working** (fetch 200). No job sitemap exists (`/sitemap.xml` 404, `/sitemaps/sitemap.xml` 410; robots.txt lists none). So `milkround_full.py` now (a) reads job pages starting from the homepage, (b) waits 1, 5 and 10 minutes when results pages are refused, then (c) skips the list and still reads the job pages (exit code 2, "LIST STOPPED" in the log). Finding new jobs therefore depends on the results pages being allowed again; untested: whether a person clicking through the results in that Chrome first, or a longer pause between pages, keeps them allowed |
| Job page (the fix) | `https://www.milkround.com/job/<slug>-job<ID>` (the cards link to the same path on totaljobs.com). Its schema.org **JobPosting** has the full description (median several thousand characters, e.g. 7,222 and 10,427 for two AECOM jobs), `datePosted`, `validThrough`, `employmentType`, `industry`, `directApply`. Fetched from inside the Milkround tab; ~480 KB per page, only the few KB we keep come back to Python |
| Taken-down jobs | A job page answers **410 Gone** once the job is removed (5 of 10 random stored jobs on 23 Nov, all past their closing date). Marked `raw_record.detail = {"gone": true}` and never asked for again; their full text cannot be recovered |
| Apply link | Milkround jobs are applied for **on Milkround** ("Easy apply" / "I'm interested"; `directApply: true`; no employer URL anywhere in the page). So `apply_url` = the Milkround job page, by design |
| Links | Stored links moved from totaljobs.com to the same path on milkround.com (one-off on the first run of `milkround_full.py`; 5,659 rows) |
| List refresh | Keeps what a job page gave (full description, exact dates); a job that was gone and is back in the list is read again |
| Dashboard | `site-scraping-scripts/finder_milkround/server.py`, port **8510**; `Site Dashboard/Milkround Dashboard.command` (`.bat`). Update options: list only / job pages only / both; first N pages; limit; pauses (list 2 s, job page 1 s); backup. Stop keeps what was read; the next run carries on. Filters: Contract (from `employmentType`) and Industry (first part of `industry`), both only for jobs whose page was read; Location = the place before the first comma or bracket |
| Taken-down rule in the dashboard | Hidden as closed: closing date passed, or job page said 410, or not in the last completed full list run (`milkround/last_full_run.json`) |
| Job-page run, 23 Nov 22:30 - 24 Nov 00:09 | 4,427 open jobs: **3,153 read** (full descriptions, average ~4,400 characters), **1,274 gone** (410), **0 failed**. 3,152 open jobs shown; 3,150 of them have 300+ characters |
| Checklist | `verify/verify_site.py milkround`. Check G3 (full descriptions) caught the old data (94% of the different open descriptions were ~300 characters); passes after the run. B1 (coverage vs the site's count) waits for a completed list run, which the site's check is blocking |

# 4. Reed

Evidence base, 30 Oct 2026: live calls to the official API with the key from the old project's `.env` (variable `REED_API_KEY`). Sample: `samples/reed_sample.json` (one 100-job search page plus one detail response).

## 4.1 Identity
| | |
|---|---|
| Site | https://www.reed.co.uk |
| API base | `https://www.reed.co.uk/api/1.0/` |
| Type | Official JSON API |
| Coverage | General UK jobs board (all levels and sectors). 85,904 results with no filters on 30 Oct 2026 |
| Priority | Plan priority: employer ATS > Reed > graduate boards > Adzuna |
| Credentials | Have a key (`REED_API_KEY`). Not stored in this repo |

## 4.2 Access
- Auth: HTTP Basic, the API key as the username and an empty password. Header `Authorization: Basic base64("<key>:")`.
- Plain `GET` with `Accept: application/json` works from a script. No browser check seen.
- Rate-limit headers: none returned. Quota: **1,000 calls per day per key** (figure from third-party integration guides, not Reed's docs; not tested to failure). Third-party reports also describe an **hourly** limit that answers HTTP 403 with a message containing "per-hour request limit". Treat both as unconfirmed until we hit one.

## 4.3 List request
`GET /search` with query parameters. Tested:
| Parameter | Effect (tested) |
|---|---|
| `keywords` | free text. `graduate` -> 3,777; `graduate finance` -> 429; `policy graduate` -> 930 |
| `graduate=true` | the Reed graduate flag. With no keyword 3,502; with keyword `graduate` 1,157 |
| `locationName`, `distanceFromLocation` | `graduate` + London + 10 miles -> 968 |
| `resultsToTake` | **capped at 100.** Asking for 500 returns 100 |
| `resultsToSkip` | paging offset. Works at 100, 1,000 and 5,000 |
| `postedByDirectEmployer=true` | `graduate` -> 315 (so ~92% of "graduate" results are not from direct employers) |
| `permanent`, `fullTime` | filter flags, both work |
| `postedByRecruitmentAgency=false` | **no effect** (count unchanged at 3,777). Use `postedByDirectEmployer=true` instead |

Not tested: `minimumSalary`, `maximumSalary`, `partTime`, `contract`, `temp`, `postedWithin`, `employerId`, `employerProfileId`, `distanceFromLocation` limits.

## 4.4 Response shape
Search returns `{results[], ambiguousLocations, totalResults}`.

Search result fields: `jobId`, `employerId`, `employerName`, `employerProfileId`, `employerProfileName`, `jobTitle`, `locationName`, `minimumSalary`, `maximumSalary`, `currency`, `expirationDate`, `date`, `jobDescription`, `applications`, `jobUrl`.

- `jobDescription` in search is a **truncated snippet** (~450 chars, ends "..."). Not the full text.
- `GET /jobs/{jobId}` returns the full record: adds `datePosted`, `yearlyMinimumSalary`, `yearlyMaximumSalary`, `salaryType`, `salary`, `externalUrl`, `partTime`, `fullTime`, `contractType`, `applicationCount`, and a full `jobDescription` (2,780 chars in the sample; HTML-free text not checked).
- Dates are `dd/mm/yyyy` strings (`"25/11/2026"`), not ISO.

## 4.5 Paging and limits
- 100 per call, offset by `resultsToSkip`.
- **Hard ceiling between skip 5,000 and 10,000.** Skip 5,000 returned 100 rows; skip 10,000, 20,000 and 50,000 returned HTTP 500 `{"message":"An error has occurred."}`. So a single query cannot read past roughly the first 5,000 to 10,000 rows. Split big pulls by keyword, location or other filters.
- Exact ceiling: _unknown_ (between 5,100 and 10,000).

## 4.6 Field map (to the unified record)
| Reed | Unified | Note |
|---|---|---|
| `jobId` | source_job_id | integer. Stable key |
| `jobUrl` | source_url | Reed page |
| `jobTitle` | title | |
| `employerName` | employer | can have trailing spaces (`"Academics "`). Trim. Often a recruiter, not the real employer |
| `employerId` | employer_source_id | |
| `locationName` | location | free text, one town |
| `minimumSalary` / `maximumSalary` / `currency` | salary_min / max / currency | annual figures are in `yearly*` on the detail call |
| `date` / `datePosted` | posted_at | convert from dd/mm/yyyy |
| `expirationDate` | closes_at | convert from dd/mm/yyyy |
| `jobDescription` (detail) | description | use the detail call for full text |
| `applications` / `applicationCount` | n/a | not needed |
| `externalUrl` | apply_url | **in 20 of 20 sampled detail calls it was a Reed URL, not the employer's.** Treat as unreliable for the real apply link |

## 4.7 Quirks and traps
- Mostly agencies: only ~8% of "graduate" results are direct employers (315 of 3,777).
- Same advert repeated: the first search page was 31 of 100 from one employer (`Academics`) for near-identical roles.
- Keyword `graduate` matches non-graduate wording ("Psychology Graduate ... SEN Teaching Assistant"). Expect noise.
- `postedByRecruitmentAgency=false` is ignored.
- Search description is truncated, so a detail call per job is needed for full text (one extra call per job).
- Results beyond the ceiling fail with a 500, not an empty page. Treat a 500 at high skip as "end of reachable results".

## 4.8 Freshness and closure
- `expirationDate` is returned on every result, which gives a built-in closing date.
- Whether expired or withdrawn jobs vanish from search the same day: _unknown_.
- Closure rule (from Chapter 1): only after 2-3 missed successful runs, never on a failed run.

## 4.9 Open items
- [ ] Rate limit and daily quota (none seen; test or check the account page)
- [ ] Exact paging ceiling
- [ ] Does `postedWithin` work as an incremental filter? (would cut daily pulls)
- [ ] How to get the real employer apply link (the `externalUrl` samples were all Reed URLs)
- [ ] Detail description: plain text or HTML?
- [ ] Decision: filter out agencies (`postedByDirectEmployer=true`) or keep and flag them
- [ ] Decide the query set for finance and politics/policy (a keyword list)

## 4.10 Implementation (built 31 Oct 2026)
Script: `site-scraping-scripts/reed/reed.py`. Key in `site-scraping-scripts/reed/.env` as `REED_API_KEY` (gitignore it).

**Run**
```
python3 reed.py "<keywords>" [max_new] [--pages N] [--graduate] [--direct] [--location X [--distance MILES]]
```
`max_new` defaults to 100 new jobs, `--pages` to 5 (500 results scanned). `--graduate` sends `graduate=true`; `--direct` sends `postedByDirectEmployer=true`. The dashboard calls it with the keyword only.

**Behaviour**
- Pages `/search` 100 at a time from skip 0. Any `jobId` already saved is skipped with no detail call, so a re-run costs about one call per 100 known results and only new jobs cost a detail call. (Reed gives no "posted since" filter we have tested, so skipping known ids is how we avoid re-fetching.)
- New jobs get one `GET /jobs/{id}` call, then an upsert.
- Cost of a run = search pages + one call per new job. Logo lookups are website requests, not API calls.
- **Daily budget:** every HTTP call is counted in table `reed_api_usage (day, calls)` inside the jobs database. The script stops at 950 of 1,000 and exits with code 2. The count only covers calls made since 31 Oct; earlier calls were not counted.
- **403 with "limit" in the body:** stops cleanly, keeps everything already saved, exits with code 2 and says to retry in an hour. Any other 403 (bad key) raises as a normal error. 429 and 5xx retry 3 times with 1s, 2s backoff.
- Exit codes: 0 ok, 1 fatal or missing key, 2 stopped early on quota.

**Database key.** Table `jobs` now has `PRIMARY KEY (source, job_id)` (was `job_id` alone, so ids from two sources could overwrite each other). All Totaljobs scripts upsert with `ON CONFLICT(source, job_id)`. Migrated 31 Oct, 199 rows kept, backup at `totaljobs/totaljobs_jobs.sqlite.bak`.

**Stored fields.** As 4.6, plus `raw_record` = `{search, detail, logo_id}`. Dates stored as ISO `YYYY-MM-DD`. `salary` is Reed's own text (`"£30,000 per annum"`) or empty. Company is trimmed.

**Logo.** The logo number is **not** `employerId` and not in any API field (checked 100 of 100 records). It is only in the public job page, in `profileimages/logos/thumbs/Logo_<n>.png`. `reed.py` reads it from one job page per employer per run and stores it as `raw_record.logo_id`. The image URL is `https://resources.reed.co.uk/profileimages/logos/thumbs/Logo_<n>.png?w=384&q=75` and loads from a plain script with no special headers. `reed/backfill_logos.py` fills it for rows saved before this.

**Observed in the first 100-row run (search `graduate finance`)**
- 97 of 100 were one employer (Enterprise Mobility, one advert per location). 97 had no salary: Reed returned null min/max and an empty `salary` for them.
- `externalUrl` equalled `jobUrl` in 100 of 100 (confirms the 4.6 warning).

## 4.11 Test plan (budget about 220 calls)
| # | Command | What it checks |
|---|---|---|
| 1 | `python3 reed.py "graduate finance" 40 --graduate --direct` | direct employers only, more than one employer |
| 2 | `python3 reed.py "policy graduate" 40 --direct` | politics/policy set |
| 3 | `python3 reed.py "investment banking analyst" 40 --location London --distance 10` | location filter, salary ranges |
| 4 | `python3 reed.py "interim finance contract" 30` | day rates (`salaryType` not "per annum") |
| 5 | `python3 reed.py "graduate" 40 --location Dublin` | non-GBP salaries |
| 6 | repeat #1 | idempotency: should say New 0, cost about 1 call |

Pass: no crash, rows for more than 4 employers, at least one day-rate and one non-£ salary stored sensibly, row count unchanged after #6, `reed_api_usage` shows the expected total.

---

# 5. Adzuna

Evidence base, 31 Oct 2026: Adzuna's public docs pages only (`developer.adzuna.com/docs/search` and `/overview`). **No live call has been made yet** (no keys). Everything below is "documented" unless marked _untested_. Plan priority: last (see Reed 4.1).

## 5.1 Identity
| | |
|---|---|
| Site | https://www.adzuna.co.uk |
| API base | `https://api.adzuna.com/v1/api/jobs/{country}/search/{page}` (`gb` for the UK) |
| Type | Official JSON API, an aggregator (indexes other boards, so expect overlap with Reed) |
| Credentials | Free `app_id` + `app_key` from https://developer.adzuna.com. Stored in `site-scraping-scripts/adzuna/.env` as `ADZUNA_APP_ID`, `ADZUNA_APP_KEY` |

## 5.2 Access
- Both credentials go in the query string on every call. No other headers needed.
- Rate limit and quota: **not stated** in the docs. Own cap: 3 pages per run until measured.
- Terms of service (storage, display, attribution): **not read.** Read before showing Adzuna data to anyone else.

## 5.3 List request
`GET /v1/api/jobs/gb/search/{page}`, page starts at 1.
| Parameter | Note |
|---|---|
| `what` | keywords. `what_exclude` removes words |
| `where` | location text (e.g. `london`) |
| `results_per_page` | docs show 20. Connector asks for 50. Maximum _untested_ |
| `sort_by` | docs show `salary`; connector default `date` (_untested_) |
| `salary_min`, `full_time=1`, `permanent=1` | documented filters |
| `max_days_old`, `category`, `distance` | **not on the docs page** (it points to the interactive reference). _Untested, not used_ |

## 5.4 Response shape
`{__CLASS__, results[]}`; a `count` total is expected but is not shown in the docs example (_untested_). There is **no detail endpoint** documented, so one call returns up to a page of finished records.

## 5.5 Field map
| Adzuna | Unified | Note |
|---|---|---|
| `id` (string) | job_id | with `source='adzuna'` |
| `title` | title | can contain tags such as `<strong>`; connector strips tags and decodes entities |
| `company.display_name` | company | |
| `location.display_name` | location | `location.area` has country > region > county > town |
| `salary_min` / `salary_max` | salary | formatted as £ text. **If `salary_is_predicted` is "1" the connector appends "(estimated)"**, because Adzuna guesses salaries for adverts that have none |
| `created` | posted_date | ISO 8601, stored as `YYYY-MM-DD` |
| (none) | closing_date | **not provided** |
| `description` | description | **snippet only** per the docs |
| `redirect_url` | job_url, apply_url | a redirect through Adzuna, not the employer's page |
| `category.label`, `contract_type`, `contract_time` | in `raw_record` | |

## 5.6 Quirks and traps
- Description is a snippet, links are redirects, no closing date: weaker data than Reed.
- Predicted salaries look like real ones unless flagged.
- The docs page has internal inconsistencies (example text says salaries over 50k, URL uses 30000; a `:80` in one URL). Trust a live test over the page.

## 5.7 Implementation
`site-scraping-scripts/adzuna/adzuna.py "<keywords>" [--where X] [--pages N] [--sort date|salary|relevance] [--full-time] [--permanent] [--salary-min N] [--country gb]`. Upserts on `(source, job_id)` into the shared table. Re-runs refresh existing rows (there is no detail call to save). Exit 1 on missing or placeholder keys or a 401/403.

## 5.8 Open items
- [x] Keys registered, one live call made (31 Oct)
- [x] `results_per_page=50` works, `count` field exists, `sort_by=date` works (maximum above 50 still untested)
- [ ] Find the rate limit and daily quota
- [ ] Read the terms of service
- [ ] Check overlap with Reed properly (exact title+company match found 0 of 50; wording may differ)
- [ ] Test `--where`, `--salary-min`, `--full-time`, `--permanent` (only keywords + sort used so far)

## 5.9 Live findings (31 Oct 2026, search `graduate finance`, 1 page)
- 50 results saved of `count` 90. 1 API call.
- 19 of 50 had `salary_is_predicted` = "1" (Adzuna's guess, not the advert's).
- `salary_min` is **0 when only the maximum is known** (shown wrongly as "£0 - £30,937" until fixed). The connector now treats 0 as missing.
- Some real adverts carry nonsense figures (Asda `1950`, MBDA `60`). The connector appends "(unreliable)" to any figure under £10,000.
- Salary text can therefore be a plain figure, "(estimated)" or "(unreliable)". The dashboard does not yet separate these.

---

# 6. Jooble

Evidence base, 31 Oct 2026: Jooble's help-centre REST API article (`help.jooble.org`). The marketing page `jooble.org/api/about` has no technical detail. **No live call made yet.**

## 6.1 Identity and access
| | |
|---|---|
| API | `POST https://jooble.org/api/{api_key}`, `Content-Type: application/json`. Key sits in the URL path |
| Region | **Each regional domain needs its own key; a `jooble.org` key returns US listings only.** Connector defaults to `https://uk.jooble.org/api` (a guess, _untested_); override with `JOOBLE_BASE_URL` |
| Type | Aggregator (expect overlap with Reed and Adzuna) |
| Credentials | `site-scraping-scripts/jooble/.env`, `JOOBLE_API_KEY` |
| **Quota** | **Free plan: 500 requests per key for its whole life** ("absolute lifetime quota, not monthly"). The connector counts every call in table `api_calls` and stops at 450 |

## 6.2 Request body
`keywords` (required), `location` (required; connector defaults to "United Kingdom"), `radius` (km: 0, 4, 8, 16, 26, 40, 80), `salary` (minimum), `page` (default 1), `ResultOnPage` (maximum not documented; connector asks 50, _untested_), `SearchMode`, `companysearch` (not used).

## 6.3 Response
`{totalCount, jobs[]}`. Job: `id` (integer), `title`, `location`, `snippet`, `salary` (string `"{min} - {max} {currency}"`), `source`, `type`, `link`, `company`, `updated` (ISO).

## 6.4 Field map
| Jooble | Unified | Note |
|---|---|---|
| `id` | job_id | with `source='jooble'` |
| `title`, `company`, `location` | same | tags and entities stripped |
| `salary` | salary | Jooble's own text, passed through |
| `snippet` | description | snippet only |
| `updated` | posted_date | **last-updated time, not first-posted** |
| `link` | job_url, apply_url | a Jooble link |
| `type`, `source` | in `raw_record` | |
| (none) | closing_date | not provided |

## 6.7 Live findings (31 Oct 2026, 4 of 500 lifetime calls used)
- Key (emailed by jooble.org, no region stated) works on `https://jooble.org/api/{key}` only. `uk.jooble.org/api/{key}` returns an HTML **403 error page**.
- On `jooble.org` the results are Jooble's global feed, not UK graduate jobs: 41 of 50 came from `decentrajobs.com`, 7 from `aitrainer.jobs`; salaries in dollars; only 9 of 50 mention UK or London. The `location` field just echoes the location we sent (`United Kingdom`), so it says nothing about where the job is.
- 50 test rows deleted. Nothing from Jooble is in the database.
- Jooble's help article says each regional domain needs its own key. A key issued for `uk.jooble.org` has **not** been tried.
- A request to `uk.jooble.org` with a browser User-Agent was deliberately **not** tried: if Jooble blocks scripts there, that is not ours to bypass.

- **Update, same day: a new key issued for the UK site works on `https://uk.jooble.org/api/{key}`** (the default in the connector). 50 real UK results, GBP, real UK locations. So the first key was a global one.
- Quality of the UK results for `graduate finance` (1 call, 5 of 500 used): `totalCount` 31,725, i.e. very loose matching. Results are recent adverts, many not graduate or finance (Sales Insurance Adviser, Credit Controller). 47 of 50 sourced from `ziprecruiter.co.uk`, 3 from Totaljobs. Salary present on only 4 of 50. `location` is a real place here (Southampton, Leeds, Goole...).

## 6.5 Run
`python3 jooble.py "<keywords>" [--where X] [--radius KM] [--salary N] [--pages N]`. Default 1 page. Exit 2 when the lifetime budget is nearly used.

## 6.6 Open items
- [x] `jooble.org/api/{key}` works with the current key; `uk.jooble.org` gives 403
- [x] UK key obtained and works on `uk.jooble.org`
- [ ] Does `SearchMode` or quoting the keywords tighten the loose matching? (costs calls: 495 left)
- [ ] Maximum `ResultOnPage`
- [ ] Salary text format in practice (docs say `{min} - {max} {currency}`)
- [ ] Is `id` stable across calls?
- [ ] Terms of service not read

---

# 7. Careerjet

Evidence base, 31 Oct 2026: `careerjet.com/partners/api` (v4). **No live call made yet.**

## 7.1 Identity and access
| | |
|---|---|
| API | `GET https://search.api.careerjet.net/v4/query` |
| Auth | HTTP Basic, API key as username, empty password. One key per publisher website |
| Required on every call | `user_ip` (the end user's IP) and `user_agent`. A missing one gives HTTP 403. The connector uses your public IP, looked up through `api.ipify.org`, or `CAREERJET_USER_IP` from `.env` |
| Credentials | `site-scraping-scripts/careerjet/.env`, `CAREERJET_API_KEY` |
| **IP restriction (observed 31 Oct)** | First live call: HTTP 403 `Unauthorized access from IP <my public IP>`, even though the key is valid (a wrong key gives 401 `Invalid API key`) and whatever `user_ip` we send. So the **calling machine's IP must be allowed on the key** in the Careerjet publisher account. Not in the public docs. Home IPs change, so this may need repeating |
| Rate limit | not stated. Calls are counted in `api_calls` for reference |
| Terms | not read (publisher terms: attribution and storage rules unknown) |

## 7.2 Parameters
`locale_code` (default `en_GB`), `keywords`, `location` (country-wide if omitted), `contract_type` (p/c/t/i/v), `work_hours` (f/p), `fragment_size` (excerpt length; connector uses 500), `sort` (`relevance`, `date`, `salary`), `page` (1 to 10), `page_size` (1 to 100), `radius`, `offset` (1 to 999). So one query reaches at most 1,000 results.
An unclear `location` returns `type: "LOCATIONS"` with a list to choose from instead of jobs; the connector prints it and stops.

## 7.3 Response
`{type: "JOBS", hits, message, pages, response_time, jobs[]}`. Job: `title`, `company`, `date`, `description`, `locations`, `salary`, `salary_currency_code`, `salary_min`, `salary_max`, `salary_type` (Y/M/W/D/H), `url`.

## 7.4 Field map
| Careerjet | Unified | Note |
|---|---|---|
| (none) | job_id | **no id in the API.** Connector uses a hash of `url`. Stability across calls _untested_ |
| `title`, `company` | same | |
| `locations` | location | |
| `salary`, else min/max + type | salary | pay period is explicit, e.g. "GBP 50 - 60 per day" |
| `description` | description | excerpt only |
| `date` | posted_date | format _unknown_; parsed as an email-style date, else ISO-looking, else blank |
| `url` | job_url, apply_url | probably a Careerjet tracking link (_unknown_) |

## 7.7 Live findings (31 Oct 2026, search `graduate finance`)
- Two account settings are required, neither in the public docs: the calling machine's IP under **Server IP addresses**, and a `Referer` header matching the registered website (`CAREERJET_REFERER`, default `https://testdashboard.com`). Missing either gives HTTP 403 (`Unauthorized access from IP ...`, `Undeclared referrer`).
- `page_size=100` was ignored: **20 results per page** (hits 1,446 over 73 pages). The 1,000-result ceiling from the docs would then be 50 pages of 20 (_untested_).
- **`url` is a per-call tracking link** (`jobviewtrack.com/v2/...`) that changes on every request. Hashing it duplicated every row on a re-run. `job_id` is now a hash of title + company + locations + `date`. Re-run test: 40 saved, then 0 new / 40 refreshed.
- `date` is an email-style string (`Fri, 30 Oct 2026 08:18:15 GMT`), parsed to `YYYY-MM-DD`.
- Salary is often empty; when present it reads like `£35000 per year`.
- Only 18 distinct title+company+location among the first 20 results: expect repeated adverts.

## 7.5 Run
`python3 careerjet.py "<keywords>" [--where X] [--pages N] [--sort date|relevance|salary] [--contract p|c|t|i|v] [--hours f|p]`. Default 2 pages of 100.

## 7.6 Open items
- [x] `url` stable? No, tracking link; id now hashed from advert details
- [x] `date` format known
- [x] `url` is a tracking redirect
- [ ] Is the title+company+location+date hash stable if an advert is edited or reposted?
- [ ] Why `page_size` is capped at 20
- [ ] Rate limits and terms

---

# 8. Findwork

Evidence base, 31 Oct 2026: **thin.** `findwork.dev/developers/` is behind a login (we only saw the sign-in page). Public facts we did see: `GET https://findwork.dev/api/` returns JSON and links to `https://findwork.dev/api/jobs/`; an unauthenticated `GET` or `OPTIONS` on `/api/jobs/` returns HTTP 401 `{"detail":"Authentication credentials were not provided."}`. Everything else below is **from third-party listings and memory, untested.** No key yet, no live call.

## 8.1 Identity and access
| | |
|---|---|
| API | `GET https://findwork.dev/api/jobs/` |
| Auth | Header `Authorization: Token <key>`. Third-party pages disagree (one says `Bearer`). Connector uses `Token`; set `FINDWORK_AUTH_SCHEME=Bearer` in `.env` to switch |
| Credentials | Free account at findwork.dev, key from the `/developers/` page. `site-scraping-scripts/findwork/.env`, `FINDWORK_API_KEY` |
| Coverage | Mostly tech and remote roles (our own longlist note). **Low UK graduate relevance expected** |
| Rate limit | **60 requests per minute** (from the `/developers/` page, supplied by Alex 31 Oct). Connector waits 1.1 s between calls and stops on a 429. Daily quota: not stated |
| Terms | unknown |

## 8.2 Request (untested)
`search`, `location`, `remote=true`, `sort_by` (`date` or `relevance`), `page`. Other filters (`employment_type`, `source`) may exist; not used.

## 8.3 Response (untested guess)
`{count, next, previous, results[]}`. Job fields we expect: `id`, `role`, `company_name`, `employment_type`, `location`, `remote`, `url`, `text` (HTML), `date_posted`, `keywords`, `logo`, `source`. The connector prints the real field names on the first live run so this can be corrected.

## 8.4 Field map
| Findwork | Unified | Note |
|---|---|---|
| `id` | job_id | with `source='findwork'` |
| `role` | title | |
| `company_name` | company | |
| `location`, `remote` | location | ` (Remote)` appended when remote |
| (none known) | salary | left empty |
| `text` | description | HTML stripped |
| `date_posted` | posted_date | ISO |
| `url` | job_url, apply_url | |

## 8.7 Live findings (31 Oct 2026, search `graduate finance`, 1 call)
- `Authorization: Token <key>` works. Response is `{count, results[]}`; fields seen: `company_name`, `company_num_employees`, `date_posted`, `employment_type`, `id`, `keywords`, `location`, `logo`, `remote`, `role`, `source`, `text`, `url`. All match 8.3.
- **Only 6 results in total (`count: 6`).** Confirms the low relevance expected for UK graduate roles.
- Not yet known: page size, behaviour of `location`, `remote`, `sort_by`.

## 8.5 Run
`python3 findwork.py "<keywords>" [--where X] [--remote] [--sort date|relevance] [--pages N]`. Default 2 pages, following the `next` link.

## 8.6 Open items
- [ ] Sign up, get a key, run one live call
- [x] Auth scheme is `Token`
- [x] Field names confirmed
- [ ] Parameters (`location`, `remote`, `sort_by`) and page size
- [x] Rate limit: 60 requests per minute
- [ ] Terms, and whether there is a daily quota (read the `/developers/` page while logged in)
- [ ] Does it return any UK graduate roles at all? If not, park it

---

# 9. SerpApi (Google Jobs)

Evidence base, 31 Oct 2026: SerpApi's Google Jobs docs page (`serpapi.com/google-jobs-api`) and third-party pricing pages. **No live call yet.**

## 9.1 Identity and access
| | |
|---|---|
| API | `GET https://serpapi.com/search` with `engine=google_jobs`, `q`, `api_key` |
| What it is | A wrapper around Google's job search, which aggregates adverts from many boards (it reports the board in `via`). Not a job board itself |
| Credentials | `site-scraping-scripts/serpapi/.env`, `SERPAPI_API_KEY`. The key travels in the URL query, so the connector never prints the request URL or exception text |
| **Cost** | Free plan: **250 searches a month**, 50 an hour (third-party sources; a few older pages say 100, _check serpapi.com_). Paid from $25 a month for 1,000. Whether Google Jobs searches count against the same quota: _unconfirmed_ |
| Caching | Identical searches within 1 hour are cached and **free**. `no_cache=true` forces a billed fresh search. The connector counts every call as billed (conservative) and stops at 240 a month, tracked in table `api_calls` |

## 9.2 Request
`q`, `location` (city level recommended; connector default `United Kingdom`), `gl=uk`, `hl=en`, `google_domain=google.co.uk`, `lrad` (radius km, not strict), `uds` (filter string from a previous response). `chips` and `ltype` are deprecated by Google. **Paging:** `next_page_token` from `serpapi_pagination`; the old `start` offset no longer works. **10 results per page, one search each.**

## 9.3 Response
`jobs_results[]`: `title`, `company_name`, `location`, `via`, `share_link`, `thumbnail`, `extensions[]`, `detected_extensions` (`posted_at`, `salary`, `schedule_type`, benefit flags), `description` (full text), `job_highlights`, `apply_options[]` (`title`, `link`), `job_id`. Also `filters[]` and `serpapi_pagination`.

## 9.4 Field map
| SerpApi | Unified | Note |
|---|---|---|
| `job_id` | job_id | long opaque string. **Stable across searches: _untested_** |
| `title`, `company_name`, `location` | same | |
| `detected_extensions.salary` | salary | only when Google found one |
| `description` | description | full text, unlike most aggregators |
| `detected_extensions.posted_at` | posted_date | relative ("3 days ago"); converted to an **approximate** date, month = 30 days |
| `share_link` | job_url | a Google link |
| `apply_options[0].link` | apply_url | first option, usually an aggregator or the employer; all options are in `raw_record` |
| `via` | in `raw_record` | which board it really came from |

## 9.8 Live findings (31 Oct 2026, search `graduate finance`, 1 search, 10 jobs)
- Worked first time, 10 results. **Quality is the best of the aggregators so far:** real graduate schemes at Sky, Siemens, Asda, SSE, Virgin Media O2, Balfour Beatty, Siemens Energy, with **full descriptions** (2,800 to 8,400 characters).
- **The response differs from the docs:** no `detected_extensions`. Salary and posted date sit in a plain list `extensions`, e.g. `['4 days ago', '£28k–£36k a year', 'Full–time']`. The connector now reads both forms. Real field names seen: `apply_options`, `company_name`, `description`, `extensions`, `job_id`, `job_title`, `location`, `share_link`, `source_link`, `thumbnail`, `title`, `via`.
- `source_link` is a clean employer or board URL; `apply_options[].link` carries `utm_*` tracking parameters. `job_url` now uses `source_link`.
- `via` shows the real origin: ACCA Careers, Bright Network (2), JobLeads, Asda Jobs, SSE Careers, Workday, SimplyHired, LinkedIn. So it reaches employer career sites and graduate boards.
- Salary present on 3 of 10; posted age on 8 of 10. `location` can be `Renfrew (+1 other)` or `Anywhere` (with a `Work from home` extension).
- Billing: 1 of 250 searches used.

## 9.5 Run
`python3 serpapi.py "<keywords>" [--where X] [--pages N] [--no-cache]`. Default 1 page (10 jobs, 1 search). Exit 2 when the monthly budget is nearly used.

## 9.6 Quirks to expect
- Overlap with Reed, Adzuna and Jooble: Google Jobs lists the same advert from several boards. Cross-source dedupe is a later, project-level job.
- Results within 1 hour of an identical search come from cache, so the "run twice" idempotency test only means something with `--no-cache` (costs a search).

## 9.7 Open items
- [x] First live call: fields confirmed (differ from docs), 10 per page, `location` "United Kingdom" works
- [ ] `job_id` stability (run twice with `--no-cache`, costs a search)
- [ ] Do Google Jobs searches count against the 250 free quota, and is it really 250?
- [ ] How good is UK graduate coverage?
- [ ] Terms of use for storing results

---

# 10. Prospects (Jisc)

Evidence base, 31 Oct 2026: Live probe of `https://www.prospects.ac.uk` and job detail pages. **Connector built and tested.**

## 10.1 Identity and access
| | |
|---|---|
| Site | `https://www.prospects.ac.uk` |
| Master Index | `https://www.prospects.ac.uk/browse-graduate-jobs/all-sectors/all-locations` |
| What it is | Largest UK graduate careers site by student traffic, run by Jisc. Dedicated early-careers focus (graduate schemes, internships, trainee roles) |
| Access | Plain HTTP GET with browser User-Agent returns `200 OK`. **No Cloudflare check, no bot challenge, no cookies needed, no API key required** |
| Rate Limits | None encountered. Polite crawling with 0.25s delay between detail requests recommended |

## 10.2 Browse Index & Discovery
- A single server-rendered page (`/browse-graduate-jobs/all-sectors/all-locations`, ~480 KB) contains **all active graduate jobs on the site** (726 roles as of 31 Oct 2026).
- Each job card in the browse HTML already contains:
  - `job_id`: extracted from the URL suffix (`/graduate-jobs/{slug}-{job_id}`)
  - `title`: `card-secondary-title`
  - `company`: first `li` in `card-secondary-meta`
  - `location`: second `li` in `card-secondary-meta`
  - `salary`: third `li` in `card-secondary-meta` (e.g. `from £35,000`, `£30,825`)
  - `job_url`: relative path `/graduate-jobs/{slug}-{job_id}`
  - `apply_url`: direct redirect link `https://www.prospects.ac.uk/redirect/job/apply/{job_id}`

## 10.3 Job Detail & Structured Data
Each detail page carries `<script type="application/ld+json">` with standard `schema.org/JobPosting` markup:
- `title`
- `hiringOrganization` (employer)
- `jobLocation.address` (city / location)
- `baseSalary`: dictionary with `minValue`, `maxValue`, `currency`
- `datePosted`: ISO date (`YYYY-MM-DD`)
- `validThrough`: closing ISO date (`YYYY-MM-DD`)
- `description`: full HTML / text description

## 10.4 Field Map
| Prospects Source | Unified Schema | Note |
|---|---|---|
| `job_id` | job_id | Numeric string from URL and redirect path |
| `title` | title | From card title or JSON-LD `title` |
| `company` | company | From card meta or `hiringOrganization` |
| `location` | location | From card meta or `jobLocation.address` |
| `salary` | salary | Formatted from card meta (e.g. `from £35,000`) or JSON-LD `baseSalary` |
| `description` | description | Cleaned text extracted from JSON-LD `description` |
| `datePosted` | posted_date | ISO date (`YYYY-MM-DD`) |
| `validThrough` | closing_date | ISO date (`YYYY-MM-DD`) |
| `job_url` | job_url | Full URL to the Prospects job page |
| `apply_url` | apply_url | `https://www.prospects.ac.uk/redirect/job/apply/{job_id}` |
| Raw JSON-LD | raw_record | Full JSON-LD `JobPosting` payload stored untouched |

## 10.5 Run
`python prospects.py [keywords] [--max-new N] [--all] [--delay S] [--force]`
- If run without arguments, fetches all new graduate jobs.
- If keywords are passed (e.g. `python prospects.py finance`), filters browse cards matching title, company, or location.
- Because `common.is_known(conn, "prospects", job_id)` is checked against the database, subsequent runs check the master index and only download detail pages for newly posted jobs.

## 10.6 Live findings (31 Oct 2026)
- Master browse page loaded with 726 active roles.
- Tested live detail fetches for 5 jobs: Pepsico Sales Account Executive (£35k), North Devon College (£30,825), Dentons Solicitor Apprenticeships (£31k London, £28.5k Milton Keynes), Fladgate Trainee Solicitor (£50k).
- Full descriptions, closing dates, and apply links extracted and saved cleanly to `totaljobs_jobs.sqlite`.

## 10.7 Current state and verification (1 Nov 2026) — supersedes 10.2, 10.5 and 10.6 where they differ
- **Inventory source:** `GET https://www.prospects.ac.uk/api/jobs?page=&size=&sortBy=dp` (size up to 1000; `sortBy` `dp` = date posted, `rl` = relevance). Facet params: `careers` (sector), `region`, `advert_top` (type of work), `salary_annual_selection`, `keyword`, all using the site's `tnr` ids, comma-separated to OR. Facet lists from `/api/job_sectors_with_facet_count` and `/api/taxonomy/categories`.
- **Storage:** own `prospects/prospects_jobs.sqlite` and `.csv`, rows kept in scrape (site) order. Not in the shared DB.
- **CLI:** `python prospects.py [--all | --limit N | --start N | --page P --page-size S] [--sector/--region/--type/--salary X] [--keyword K] [--sort dp|rl] [--force] [--preview] [--list] [--show-total]`. Dashboard page offers the same options, live progress, stop and clear-all.
- **Featured jobs:** the first few results are `isFeatured` jobs and the API returns a different selection of them on every request (observed 3 calls, 1 Nov). The site's top 2–3 cards are therefore not reproducible. The rest of the order is stable.
- **Full-scrape check:** `--all` stored 671 rows (671 distinct ids); the site reported 671. No empty description, posted date, closing date or salary. Rolls-Royce (API position ~235) present.
- **Filtered check:** Sector "Accountancy, banking and finance" + Region "London" returned 65 jobs via the API, matching the 65 the site shows.
- **Tags (1 Nov):** `job_tags` table in `prospects_jobs.sqlite` (job_id, facet, tnr, value) holds sector, region, type-of-work and salary membership, filled by one list request per value (64 requests, no detail pages) at the end of every scrape or with `--tag-only`. The stored list reports no region for most jobs (533 of 671 have only a town, e.g. Barnstaple), so membership must come from the API. Dashboard filters on the stored jobs: OR within a facet, AND across. Check: London + Accountancy = 65 (matches site). North West/North East gave 129/76 against the site's 128/75: the API's shuffled featured jobs make list requests differ by about one job between calls, and paged requests (`--page`) can skip or repeat a few jobs, so use `--all` for complete inventories.
- **Not yet tested:** Stop button ending a run on Windows; other filter combinations.



---

## 10.8 Dashboard, Update button and a deadline fix (23 Nov 2026)
| | |
| --- | --- |
| Dashboard | `site-scraping-scripts/finder_prospects/server.py`, port **8508**; `Site Dashboard/Prospects Dashboard.command` (`.bat`) |
| Update button | Runs **`prospects/prospects_full.py`**, a copy of `prospects.py` (unchanged). Options: new jobs only / everything again (`--force`), types of job, search term, limit, pause, backup |
| Fix in the copy | "New jobs only" skipped stored jobs completely, so their deadlines went stale: Prospects extends deadlines, and 9 jobs still on the site showed as closed. The copy updates closing date, salary and location of every stored job from the list it downloads anyway (no extra requests), prints one line per job (`[new]`, `[refreshed]`, `[dates]`), and saves the "seen again" stamps before closing (`common.flush_seen`) |
| Real runs, 23 Nov | 22:10: site 674, **27 new**. 22:12 (copy): 0 new, **35 closing dates corrected**; open shown **674 = site's 674** |
| Taken-down jobs | Not in `job_order` (the site's list at the last full run) = gone, hidden as closed |
| Filters | Type of job = the site's own `type` tags; Sector = its `sector` tags (a job can have several; 3.2 on average); Location: a job listed in 10+ regions shows as "Across the UK (n regions)" (51 jobs list all 12), several places as "Several places" |
| Checklist | `verify/verify_site.py prospects`: all script checks pass, including a Stop test on a copy of the database. Repeated descriptions (EY and Enterprise Mobility post one advert for many places: 128 jobs, 2 texts) are not a cut-off |

# 11. StudentJob UK

Evidence base, 1 Nov 2026: live probes of `https://www.studentjob.co.uk/jobs/london/1` and several detail pages. **Connector built and tested** (`site-scraping-scripts/studentjob/studentjob.py`).

## 11.1 Identity and access
| | |
|---|---|
| Site | `https://www.studentjob.co.uk` (part of YoungCapital) |
| Browse URL | `https://www.studentjob.co.uk/jobs/london/1` (SEO alias) or `https://www.studentjob.co.uk/vacancies?search[zipcode_eq]=London&page=1` |
| Type | D — readable server-rendered HTML, with a schema.org `JobPosting` block on each detail page |
| Access | Plain GET with a browser User-Agent returns `200 OK`. **No bot check, no cookies, no key, no login** (**Tested** 1 Nov) |
| Coverage | UK student, part-time, entry-level and graduate jobs. Also carries imported employer adverts (logistics, care, retail), not only graduate roles |
| Rate limits | None encountered. Connector uses a 0.4 s delay by default |

## 11.2 List request
| | |
|---|---|
| URL | `https://www.studentjob.co.uk/vacancies` |
| Query | `search[keywords_scope]` (keyword), `search[zipcode_eq]` (city/postcode), `page` (1-based) |
| Paging | Fixed **30 cards per page**; `per_page` is ignored. `numberOfResults` and `numberOfPages` are embedded in an inline JS config |
| Quirk | `numberOfPages` is one too high (240 results → says 9 pages, the 9th is empty). Stop when a page returns 0 cards |

## 11.3 Card structure
Each card is `<a class="card__body job-opening__item" ...>` with data attributes:

| Attribute / element | Meaning |
|---|---|
| `data-job-opening-id` | Numeric job id (stable) |
| `data-job-opening-title` | Displayed title (the `<h3>` duplicates it) |
| `data-job-opening-item-brand` | Employer name; often empty, so fall back to the logo `<img alt>` and then the detail page |
| `data-job-opening-item-category`, `...category2` | Categories |
| `data-job-opening-employment` | Employment types |
| `data-job-opening-topjob`, `...mb`, `...variant` | Badge / hours weight / `customer_created` or `imported` |
| Icon rows (`nyc-icon-location`, `nyc-icon-euro-circle`, `nyc-icon-time`) | Location, salary, hours as visible text |
| `href` | `/vacancies/{id}-{slug}` or `/vacatures/{id}-{slug}/redirect_to_external` |

`/vacancies/{id}` always resolves to the internal detail page (301 to the slugged URL), including for imported jobs — no need to follow the external redirect.

## 11.4 Detail page
- `<script type="application/ld+json">` holds a `JobPosting` object: `datePosted`, `validThrough`, `description`, `hiringOrganization.name`, `jobLocation[].address`, `baseSalary`, `employmentType`, `directApply`.
- **Trap:** the JSON-LD `title` is unreliable — for imported jobs it is the category (e.g. "Logistics jobs"), not the job title. Always use the card title.
- Apply button: `href="/vacancies/{id}-{slug}/applications/new"`. For imported jobs this serves a small page whose JS sets `window.location.href` to the employer's tracker (`job-openings-importer.youngcapital.nl/...`). Store the stable StudentJob `/applications/new` URL rather than the expiring tracking URL.

## 11.5 Field map
| Source | Unified field | Note |
|---|---|---|
| `data-job-opening-id` | `job_id` | |
| `data-job-opening-title` / `<h3>` | `title` | JSON-LD title is **not** used |
| `data-job-opening-item-brand`, logo `alt`, JSON-LD `hiringOrganization.name` | `company` | In that order |
| icon row / `jobLocation` | `location` | |
| icon row / `baseSalary` | `salary` | "To be determined" normalised to empty |
| JSON-LD `description` | `description` | Tags stripped, whitespace collapsed |
| JSON-LD `datePosted` | `posted_date` | ISO date |
| JSON-LD `validThrough` | `closing_date` | Usually `null` in 2026 |
| `https://www.studentjob.co.uk/vacancies/{id}` | `job_url` | |
| `/vacancies/{id}/applications/new` | `apply_url` | |
| card attributes + JSON-LD | `raw_record` | JSON object with both |

Live test 1 Nov 2026: London page 1 returned 30 cards (site total 241); first "Earn up to £1500 a month answering surveys" (ProdegeMedia), last "7.5 Tonne Drivers Medway" (Pertemps Royal Mail). 30/30 rows saved with description, company and posted date; `company` was filled from the detail page for cards whose brand and logo were blank.

## 11.6 Storage
Per-site, not the shared database (per Alex's rule: one DB + CSV per site first, merge later):
- `site-scraping-scripts/studentjob/studentjob_jobs.sqlite` — table `jobs` via `common.init_db(DB_FILE)`, `source='studentjob'`
- `site-scraping-scripts/studentjob/studentjob_jobs.csv` — human-readable, UTF-8 BOM so Excel shows `£`; rewritten from the DB at the end of every run (atomic temp-file replace)

CSV columns: `Job ID, Title, Company, Location, Salary, Posted Date, Closing Date, Link`.

Run: `python studentjob.py [keywords] [--location CITY] [--pages N] [--all] [--delay S] [--list-results] [--preview] [--refresh]`


# 12. Employer ATS feeds (Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Workday)

## 12.1 Identity and access
| Item | Value |
|---|---|
| Code | `site-scraping-scripts/ats/ats.py`; employers in `ats/companies.csv` (`company,platform,slug,notes`) |
| Auth | None. All public JSON feeds, no key |
| Storage | `ats/ats.sqlite` (`jobs` source `ats`, plus `employer_runs`) and `ats/ats_jobs.csv` |
| Job id | `{platform}:{slug}:{id}` |
| Scope | **All UK jobs** at each listed employer. Graduate narrowing is done in the dashboard ("Graduate / entry only" title filter) |
| Status | built; 6 platforms tested 1 Nov 2026 |

## 12.2 Endpoints (all tested 1 Nov 2026)
| Platform | Call | UK filter | Description |
|---|---|---|---|
| Greenhouse | `GET boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true` | in code (`is_uk`) | in list |
| Lever | `GET api.lever.co/v0/postings/{slug}?mode=json` (EU: `api.eu.lever.co`) | in code | in list |
| Ashby | `GET api.ashbyhq.com/posting-api/job-board/{slug}?includeCompensation=true` | in code | in list |
| Workable | `GET apply.workable.com/api/v1/widget/accounts/{slug}?details=true` | in code | in list |
| SmartRecruiters | `GET api.smartrecruiters.com/v1/companies/{slug}/postings?country=gb&limit=100&offset=N` | server | one `GET` per new job |
| Workday | `POST {tenant}.{wdN}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs` (limit 20), `appliedFacets.locationCountry=[id of "United Kingdom"]`; the id is read from the `locationMainGroup` facet | server | one `GET` per new job (`startDate` = posted date) |

## 12.3 Behaviour
- `is_uk()` judges each location part (split on `;` and `|`): an explicit UK word (UK, England, Scotland, Wales...) passes; a UK city name passes only if the same part names no other country or US state. The first version let in about 9% non-UK jobs (Cambridge MA, Reading PA, Sydney NSW); 1,800 were removed after the fix. Ceiling: multi-location and worldwide-remote jobs that list the UK among other places are kept (347 rows).
- Jobs already stored skip their detail call (SmartRecruiters, Workday) and keep their stored description, location and date.
- A job that has left an employer's feed is deleted (closed). Counts printed per employer: `feed, UK, new, closed`.
- One failing employer is recorded in `employer_runs.status` and the run continues.
- Fields the feed lacks are stored as `_unknown_` (Workday has no salary; Greenhouse has no salary in the list).
- Run: `python ats.py [--company NAME]... [--platform P] [--check] [--force] [--delay S]`. `--check` prints totals and writes nothing.

## 12.4 Verification (1 Nov 2026)
| Employer | Platform | Feed total | UK jobs stored |
|---|---|---|---|
| Qube Research & Technologies | greenhouse | 198 | 72 |
| FTI Consulting | workday | 246 | 50 (matches the Workday UK facet) |
| Palantir | lever | 301 | 42 |
| OpenAI | ashby | 810 | 34 |
| Wise | smartrecruiters | 203 | 203 (server-filtered) |
| Huzzle | workable | 2,499 | 105 (`--check` only; not stored, it is a platform not an employer) |

- Second run: 0 new, 0 closed, dates and descriptions kept (found and fixed a bug where a skipped detail call overwrote FTI posted dates with `_unknown_`).
- Dashboard page ("Employer ATS") loads with no exceptions headless; the graduate filter reduced 198 to 22.
- **Not yet done:** stored counts were compared with a fresh API fetch, not with each employer's own careers page in a browser; the "closed job removed" path has not been triggered by a real removal; Stop button on Windows and the page in a real browser are unchecked.
- The test rows in `companies.csv` (Palantir, OpenAI, Wise, Qube, FTI) are placeholders; the real finance and policy employer list is still to be supplied.

## 12.4b Bulk mode (`ats/bulk.py`, 1 Nov 2026)
- Purpose: build one large pool of UK jobs instead of searching employer by employer. There is no global feed, so it tests employer slugs from an existing list.
- Source: `C:\Job-Dashboard-Main-Deepseek\companies.db`, table `ats_companies` (18,916 slugs: greenhouse 9,986, lever 4,888, ashby 4,042), opened read-only. Not edited.
- Run: `python bulk.py [--limit N] [--platform P] [--workers 6] [--retry-errors]`, or "Start bulk scan" on the dashboard page. Re-runs skip slugs already tested.
- Each slug's outcome is stored in `slug_status` (`uk`, `no_uk`, `empty`, `dead` = HTTP 404, `error`). UK employers are stored with the same code as `ats.py`.
- Result (1 Nov 2026, ~18,500 slugs, minutes at 6 requests at once): `uk` 1,865 employers, `no_uk` 8,134, `empty` 1,901, `dead` 7,016, `error` 0 after one retry. Stored: about 17,550 UK jobs.
- Spot-check: 12 random employers re-fetched; stored UK count equalled the fresh feed's UK count for all 12 (e.g. Monzo 50 of 63, Sophos 13 of 84).
- Mix: mostly tech and start-ups; banks, Big Four and public sector use Workday/Taleo/Oracle and need their slugs supplied (or harvested from apply links).
- Dashboard filters: company, title text, sector (title keyword groups: Finance, Policy / politics, Consulting / strategy), graduate/entry (title). Finance + graduate/entry shows 158 jobs. These are title matches only, so they over- and under-match.

## 12.4c Workday harvest (`ats/harvest.py`, 1 Nov 2026)
- Workday has no public employer list, but other connectors store apply links such as `https://barclays.wd3.myworkdayjobs.com/External_Career_Site_Barclays/job/...`. The host and first path part give the slug `tenant/wdN/site`.
- Run: `python harvest.py [--list] [--retest]`, or "Harvest Workday employers" on the ATS page. It reads every other connector's database read-only (job links, apply links, raw records), so running TARGETjobs, Totaljobs or Reed first finds more employers. Outcomes go in `slug_status` (platform `workday`); re-runs skip tested slugs.
- Found: 84 sites from stored TARGETjobs (3,000 rows fetched 1 Nov), Totaljobs, Unihub and Reed links. 80 have UK jobs (3,973 jobs, e.g. Barclays 129, Marsh McLennan 160, Forvis Mazars 168, S&P Global 77, JLL 225, Grant Thornton trainee site 34, FCA, LSEG, Baillie Gifford, MUFG, Lloyds). Without UK jobs: Rolls-Royce `Intern_Graduate` (90 jobs, none in UK; US/Germany in sample), Sulzer, Prudential talent site (0 jobs), one 4-job site.
- Workday sites filter location in different ways. `workday_uk_facets()` builds candidate filters: a "United Kingdom" country value first, then every location/site value whose name reads as UK; the fetcher keeps the first candidate that actually returns jobs. (Found by testing: Barclays has no country filter, only sites; MBDA-UK lists a UK country value that matches nothing, so the site filter is used.) FTI still returns 50 after the change.
- Company names: the stored company field is sometimes a job board or code ("Talentbrew" for Barclays), so `harvest.py` uses a small tenant to name map and otherwise the tenant name.
- Not covered: a Workday site with a UK location whose name is not in `is_uk`'s word list would be missed; employers that never appeared in a stored link are not found.

## 12.5 Not covered
Oracle Cloud, Taleo, iCIMS, SuccessFactors, Tribepad, Oleeo (no uniform feed). Generic JSON-LD parsing of company pages.

# 13. Reed, Adzuna, Jooble: rebuilt to the standard (1 Nov 2026)

These three were rewritten to the same standard as Prospects, Totaljobs and ATS. Sections 4, 5 and 6 above describe the APIs; this section records what the connectors now do and what was tested. Sections 4.10, 5.7 and the old single-run notes are superseded where they differ.

## 13.1 What changed (all three)
| Item | Before | Now |
|---|---|---|
| Storage | shared `totaljobs/totaljobs_jobs.sqlite` | own `{source}/{source}.sqlite` and `{source}_jobs.csv`; the existing rows and API call counts were copied across (the old rows are left in the shared file, unused) |
| Coverage | one keyword, a few pages | pages until the source runs out (`--pages 0`), with the source's own filters (graduate flag, category, age) |
| Unknown fields | empty string | `_unknown_` (dates stay empty) |
| Dashboard | generic "testing mode" page | one shared page: options, Run, progress bar, Stop, Clear all (keeps the API call counter), live quota meter, filters (text, sector, graduate/entry), CSV download |
| Registry | not listed | listed in `sources.py` |

Keys stay in each connector's own `.env` (`REED_API_KEY`, `ADZUNA_APP_ID` + `ADZUNA_APP_KEY`, `JOOBLE_API_KEY`).

## 13.2 Reed (`reed/reed.py`)
- Run: `python reed.py --graduate [--keywords K] [--location L] [--direct] [--pages N] [--details N | --details-only N]`.
- Search returns up to 100 jobs per call with a short description, salary numbers, posted and expiry dates. Paging works deep (tested to a skip of 9,900).
- Full description, the salary text with its unit ("per day") and the employer's own apply link need one detail call per job, so that step is optional and budgeted (`--details N`). Stored jobs without detail show a salary under £10,000 as "(period not stated; not an annual figure)" because a search result gives no unit.
- Quota: 1,000 calls a day per key, every HTTP call counted, run stops 50 short. Exit code 2 on quota.
- Closure: Reed has no closed flag; jobs are deleted once their expiry date has passed (checked at the start of every run).
- Dropped: the old per-employer logo lookup (it fetched Reed's public job pages, outside the API).
- Tested 1 Nov 2026: `--graduate` reports 3,551 matches; 36 search calls stored 3,508 new + 43 already held = 3,551. `--details-only 3` filled the full description, apply link and "per day" salary. A repeat search stored 0 new in 1 call.

## 13.3 Adzuna (`adzuna/adzuna.py`)
- Run: `python adzuna.py --category graduate-jobs [--keywords K] [--where W] [--max-days-old N] [--pages N] [--max-calls N]`; `--list-categories` prints the 30 category tags.
- 50 jobs a page (100 is silently capped). **Only the first ~5,000 results of any one search are distinct**: `graduate-jobs` reports 5,473 but pages 101 onward repeat earlier jobs. The connector stops at the first page that adds nothing new and says so; reach the rest by narrowing (category, keyword, `--max-days-old`).
- Descriptions are Adzuna's snippets; `redirect_url` is Adzuna's redirect to the advert. Salaries are flagged "(estimated)" when Adzuna guessed them and "(unreliable)" under £10,000.
- Adzuna publishes no daily limit; calls are counted and a run stops at `--max-calls` (default 200).
- Closure: no signal exists; a search never deletes stored jobs.
- Tested 1 Nov 2026: `graduate-jobs` run stored 4,962 new + 38 held = 5,000 in 110 calls; repeat run refreshed 5,000, 0 new, stopped at page 101; `accounting-finance-jobs --max-days-old 3 --pages 2` stored 100 more.

## 13.4 Jooble (`jooble/jooble.py`)
- Run: `python jooble.py "graduate" [--where W] [--pages N] [--per-page 100]`.
- **The free key allows 500 requests in total, ever.** Every request is counted; a run stops with 50 left, so at most about 450 more requests (about 45,000 jobs at 100 a request). The dashboard shows the remaining requests and caps the input.
- 100 jobs per request works (tested 1 Nov 2026; higher untested). "graduate" matches 101,236 jobs, far more than the budget, so searches need to be narrow.
- Jooble gives `updated` (last update, not first posted), a snippet, and no closing date. Closure: no signal; a search never deletes stored jobs.
- Tested 1 Nov 2026: one request (`graduate`, 100 per page) stored 100 new jobs; lifetime count 8 of 500 afterwards.

## 13.5 Not done yet
- Overlap: these sources repeat jobs that are on employers' own systems (ATS) and on each other. No de-duplication across sources yet.
- Reed full descriptions for the 3,844 stored jobs are not fetched (about 3,800 calls, four days at the daily cap); run `--details N` in batches.
- Stop button on Windows and the new page in a real browser are unchecked (headless page loads passed).
- Careerjet, Findwork and SerpAPI are still the older scripts.


---

# 14. Six connectors built from the Arena recon packs (3 Nov 2026)

Workable, SmartRecruiters, myjobscotland, Jobs.ac.uk, CharityJob, Jobs Go Public. One script per site, in `site-scraping-scripts/<site>/<site>.py`, each storing `<site>.sqlite` and `<site>_jobs.csv` beside itself, and reusing `common.py` (`init_db`, `save_job`, `export_csv`). The recon packs are in `arena-briefs/recon/` (R01 to R07; W4MP, R07, was dropped).

## 14.1 How they were chosen
- The packs were pasted into Arena and five model variants each wrote the scripts (originals kept, unchanged, in `Site Scrapers - Arena/`).
- **Selftests (offline, against the pack samples):** only the Edge GPT 6.1 Terra Max variant passed all its own selftests on every site. Google Kimi k3.1 passed too once `common.py` was made to accept text amounts in `money`; the other variants failed on parser bugs.
- **Live, 20 jobs per site, GPT and Kimi side by side:** on Workable, SmartRecruiters, myjobscotland and Jobs Go Public the two agreed on every job id, title, salary, date and URL. The only differences were cosmetic (Workable `company` name, blank lines in descriptions, Jobs Go Public `apply_url`, which only Kimi fills).
- **Chosen: Edge GPT 6.1 Terra Max.** It runs against the real, unchanged `common.py`.

## 14.2 Changes made to the installed copies (the originals are untouched)
1. The selftest reads its CSV back as `utf-8-sig`, because `common.export_csv` writes a BOM. Without this every selftest failed at the CSV check.
2. **Jobs.ac.uk, CharityJob, myjobscotland:** a job whose detail page is a redirect (HTTP 3xx) or has no JSON-LD data block is skipped and logged (`SKIPPED detail ...`), keeping its list-page fields and no description. Three skips in a row stop the run.
3. **CharityJob:** removed the check that the page's JSON-LD identifier equals the card id. The identifier is the employer's own reference (example: `MIG933` on card `1089722`), so the check rejected valid jobs.
4. **Jobs Go Public:** list cards on the live site carry icons whose hidden `<title>` text leaked into the fields (location stored as `location Ashford`). The parser now removes `<svg>` icons from a card before reading its text. Found 3 Nov from a real run; the trimmed recon sample did not include the icons, so the selftest could not catch it.
5. **Workable and SmartRecruiters: `--uk-only`.** Asks the platform's own API for UK jobs (Workable: `location:[{countryCode:GB}]` in the list request; SmartRecruiters: `country=gb` on the postings list), so non-UK jobs cost no detail request. Checked 3 Nov: Starling Bank 57 jobs, 53 with the filter, the 4 dropped being New York and Sydney; Wise 419, 194 UK. The dashboard passes it by default (tick box).
6. **A moving total no longer aborts a run (3 Nov, after a real SmartRecruiters run died at Greene King page 7 of 41 when its UK total moved from 4,021 during paging).** Workable, SmartRecruiters, myjobscotland, Jobs.ac.uk and CharityJob now print `WARNING: ... total changed ...` and carry on; Workable, SmartRecruiters and myjobscotland also refuse to close any job for a shifted feed. Workable and SmartRecruiters skip an employer that raises an error (`ERROR (<employer>): ...; continuing with the next employer`, exit code 1 at the end) instead of ending the run; a block (403/429/503) still stops everything. Backups of the pre-change scripts are `<script>.py.bak-before-robust` / `.bak-before-uk-only`.

## 14.3 Common behaviour
- Run: `python <site>.py [--limit N] [--pages N] [--delay S] [--demo] [--selftest]` plus the site flags below. `--delay` can only raise the site's minimum.
- Honest `User-Agent: PersonalJobFinder/1.0 (personal use)`. A 403, 429, 503 or "Just a moment" page stops the run with exit code 2 and no retry. Redirects and environment proxies are off.
- Progress lines `[n/N] ...` and a final `Summary: ...` line. Exit codes: 0 done, 1 error, 2 blocked or quota.
- Re-runs upsert on `(source, job_id)` and never replace a stored description with `_unknown_`.
- Closure: no job row is deleted. `connector_closed` (in each sqlite file) lists jobs that vanished from a complete, count-matching Workable, SmartRecruiters or myjobscotland run, or whose closing date has passed (Jobs.ac.uk, CharityJob, Jobs Go Public). Partial runs close nothing.
- CSV columns are the ones `common.CSV_COLUMNS` defines (8); the sqlite `jobs` table holds all 12 fields.
- Selftests (3 Nov, real `common.py`): Workable 19, SmartRecruiters 21, myjobscotland 20, Jobs.ac.uk 20, CharityJob 18, Jobs Go Public 22 checks, all passed.

## 14.4 Per site
| Site | Run | Size and pace | Quirks |
| --- | --- | --- | --- |
| Workable (`workable`) | `--slug S` or `--companies-file F` (JSON object `{slug: display name}`). Default `starling-bank` | One employer at a time. Starling Bank: 57 jobs, 6 list + 57 detail requests | Public JSON API, no key. Coverage is whatever employers are in the file: **the employer list is not built yet** |
| SmartRecruiters (`smartrecruiters`) | `--company ID` or `--companies-file F` (JSON array). Default `Wise` | Wise: 419 jobs on 3 Nov (417 at recon) | The identifier is case-sensitive. Same limit: only the employers you list |
| myjobscotland (`myjobscotland`) | `python myjobscotland.py` | 2,139 jobs on 3 Nov (2,092 at recon), 25 a page, pages count from 0, about 36 minutes | Scottish councils and public bodies; no location filter. Each job needs a detail request (JSON-LD) |
| Jobs.ac.uk (`jobsac`) | `--keyword K` (one) or none (nine default searches) | Each search is capped at 100 pages (about 2,500 jobs) | Total unknown, so no completeness check. Job `DTH829` returns a 2.8 KB JavaScript challenge page with HTTP 200 every time: it is skipped, not bypassed |
| CharityJob (`charityjob`) | `python charityjob.py` | About 113 pages of 15 | The "3,000 jobs" headline is rounded and not used as a total. Duplicate locations are removed. `apply_url` is `_unknown_` |
| Jobs Go Public (`jobsgopublic`) | `--list` (default) or `--details --limit N` / `--ids-file F` | 9,259 jobs, 926 list pages | `robots.txt` asks for 10 seconds between requests, so the list takes about 2.6 hours and detail pages about 25 hours. The crawl resumes after the last finished page (`connector_progress`). List rows have no description or dates. `apply_url` is `_unknown_` |

## 14.5 Tested (3 Nov 2026)
- Live, `--limit 20` (GPT and Kimi side by side): Workable 20 of 57, SmartRecruiters 20 of 419, myjobscotland 20 of 2,139, Jobs Go Public 20 of 9,251 (list mode). Jobs.ac.uk and CharityJob stopped early before the 14.2 changes, then collected 20 each afterwards.
- Installed copies against the real `common.py`: all six `--selftest` pass; `--limit 5` live gave 5 stored rows and 5 CSV rows for each site.
- Dashboard: all six pages render in a headless Streamlit run with no errors; a script started the way the dashboard starts it writes `[1/86]`-style progress lines the bar reads. The Stop button and the pages in a real browser are not checked.

## 14.6 Not done
- No full run of any site. Every count above comes from a limited run.
- No spot-check of stored rows against the live sites.
- **Employer lists.** SmartRecruiters has one (14.7). Workable's is partly built: its API returned HTTP 429 after 118 of 3,504 candidates, so the scan stopped; resume with `python scan_employers.py workable --delay 3` after a wait.
- No de-duplication against the other sources (the same job can be on an employer's ATS and on Reed).
- Jobs Go Public detail mode has not been run; `apply_url` is blank for it, CharityJob and the others the pack did not cover.
- W4MP was dropped: both variants failed on the second job's page ("missing the second Job Details heading"). The older `w4mp/w4mp.py` and its database were left as they were.

## 14.7 Employer lists for Workable and SmartRecruiters (3 Nov 2026)
- **No platform publishes a list of its employers.** Candidates came from the Common Crawl URL index (public web archive): URLs under `apply.workable.com/` and `jobs.smartrecruiters.com/`. Workable gave 3,504 candidates from one crawl (CC-MAIN-2026-43); SmartRecruiters 1,098 from four crawls. These lists are never complete: an employer missing from the archive is missed.
- **Scanner:** `site-scraping-scripts/scan_employers.py <platform> [--limit N] [--delay S] [--retry-errors]`. One request per employer asking for UK jobs only; keeps employers with at least one UK job. Candidates in `<platform>/<platform>_candidates.json`, outcomes in `<platform>/employer_scan.sqlite` (resumable), result in `<platform>/<platform>_employers.json`, which the dashboard offers as "All UK employers from the scan". SmartRecruiters ids differing only by letter case are treated as one employer. 0.5 s minimum delay; a 403, 429 or 503 stops the scan with exit code 2 and no retry.
- **SmartRecruiters scan, 3 Nov, 0.5 s delay: complete.** 1,012 tested: 229 employers with UK jobs (17,192 UK jobs), 782 with none, 1 timeout. Largest: Greene King 4,021, Home Instead Care 2,570, AECOM 1,425. A full run is about 19,000 requests, roughly 2.6 hours at 0.5 s; many of the biggest employers are hospitality or care, so a typed or trimmed list may suit better.
- **Workable scan, 3 Nov: stopped at HTTP 429** after 118 of 3,504 (48 with UK jobs, 689 UK jobs). A retry after 2.5 minutes at 2 s was refused again, so no further requests were made. Resume later with a larger delay. Workable's connector also defaults to 0.5 s between requests and may hit the same limit on a large run; raise it before a full run.

# 15. CV-Library (built 6 Nov 2026)
Script `site-scraping-scripts/cvlibrary/cvlibrary.py`, own `cvlibrary.sqlite` and `cvlibrary_jobs.csv`, `open_chrome.bat`, dashboard page "CV-Library", `sources.py` entry `cvlibrary`.

## 15.1 Access (Tested 6 Nov)
- Plain request (curl, browser User-Agent): **HTTP 403**, a 122 KB branded block page. A real Chrome window loads the same URL normally. The script connects to an ordinary Chrome that Alex opens first (`open_chrome.bat`, port 9222) and works in its own tab; it never solves a check. **Cloudflare "Error 1015 Rate limiting" (Observed by Alex 6 Nov):** at a 2.5 s delay the first full run read 41 list pages (10,201 jobs, the whole first search), then page 1 of the second search, then got HTTP 429 and the 1015 block page ("You have hit a high number of pages in this session") even after waits of 30, 60 and 90 s. The site is therefore behind Cloudflare. The script now waits 8 s between list pages and, on 403/429/503, waits 5, 10 and 15 minutes before stopping with exit 2 (the earlier answer in this section, that no Cloudflare check was seen, was true only for about 25 page loads). Whether 8 s avoids the limit is untested.
- robots.txt (Observed): `Disallow: /*?` apart from `?jobId=` and `?page_number=`; `/job/apply/`, `/login/apply/`, `/candidate/`, `/api/` disallowed. The list URLs use other query parameters, so they fall under the disallow. Recorded, not acted on (Alex's rule).

## 15.2 List
- `GET /jobs?limit=250&order=<order>&keyword=<text>&posted=<1|2|3|7|15|30>&page_number=<n>`. `limit` accepts 20/50/75/100/250. `order`: `-posted`, `-relevance`, `-salary`, `salary`. Town pages: `/jobs-in-<town>?...` (with `distance=` miles); a plain `location=` parameter returns "No matches" (Tested). The filters for salary and job type could not be found as URL parameters (`tempperm=`, `salary_from=` were ignored or refused).
- **10,000 cap per search:** "Displaying 9,751 - 10,000 of 10,000+ jobs"; page 41 is empty. The home page says "40,000+ jobs"; `posted=1` (last 24 h) alone showed 9,669. The true live total is therefore unknown (above 10,000, probably far more).
- **The count is of listings, not distinct jobs.** `/jobs-in-leeds?keyword=finance`: site 484, pages 250 + 234 listings = 484 (match), but only 371 distinct job ids; 113 adverts are listed twice (the same id appears on both pages). Re-reading page 1 gives the identical list (stable).
- Card (selector `[class*="JobCard_cardWrapper"]`, text lines): title / "Posted <today|yesterday|N days ago|30th Oct|just now> by <company>" / location (a postcode or town, with "(N miles)" on town searches) / optional "Also in other locations" / optional salary ("£30,000 - £50,000 per annum", "£750 per week", "£1+ per annum" as the advert says) / job type ("Permanent +3") / flags (Featured, Easy Apply). Title link `/job/<id>/<slug>`; the id is numeric, or `job.3LUe...` for some employer-system adverts (Busy Bees). Posted dates on the card have no year; the script adds the current year (previous year if that would be in the future). "N weeks ago" is stored unknown until the details step.
- Strategy: an unfiltered run reads `/jobs` four ways (newest, relevance, salary high-low, salary low-high) and keeps the union (at most 40,000 listings; fewer distinct jobs). Searches the site reports exactly and under 10,000 are read once and checked: `read 484 listings; the site says 484 - they match.` `--towns Leeds,York` (or `default`, 30 big cities) adds town searches for jobs the UK-wide lists cut off. Jobs present in several searches are stored once.

## 15.3 Details (one page per job, `/job/<id>/<slug>`)
JobPosting JSON-LD: `title`, `description` (HTML), `datePosted` (exact, to the second), `validThrough`, `industry`, `hiringOrganization.name`, `employmentType`, optional `baseSalary`; BreadcrumbList gives the category path (Healthcare > Social Care > ...). Stored: description, exact posted date, category and industry in `raw_record.detail`. **`validThrough` is always posted + 30 days** (the advert's life), not an application deadline, so `closing_date` stays `_unknown_` and the value is kept in `raw_record`. Applying needs a CV-Library login, so `apply_url` = the job page. Pages with no description (expired) are marked `detail_missing` and not retried.

## 15.4 Verified 6 Nov
Parsers unit-checked offline; a 12-job live run listed 12 jobs and fetched 12 detail pages with no failures; `--towns Leeds --keyword finance` read 484 listings = site count (371 distinct); non-numeric ids (`job.3LUe...`) fetch their detail pages; the dashboard page renders and its Run button starts a 5-job run. **Not done:** a full UK-wide run (about 160 list pages, ~22 min at 8 s) and the details run (one page per job, 4 s each by default, untested against the rate limit: 10,000 jobs is about 11 hours). Open: how many distinct jobs the four UK-wide searches reach, whether town searches add many more, UK-only is implicit, Stop button untested.

---

# 16. UniHub (built 6 Nov 2026; dashboard and Update button 23 Nov 2026)

## 16.1 Identity
| | |
| --- | --- |
| Site | https://unihub.bath.ac.uk/s/myfuture/jobs/ (University of Bath careers service; the jobs come from many employers, UK and overseas) |
| Access | **Needs the student's login.** Nothing is fetched outside the browser: a console script runs in Alex's own logged-in tab and POSTs each job to a local server. No cookies or passwords reach the server. |
| Services used | `POST /services/students/jobs/search` (pageSize 20, studentSiteId 2, saveAsRecent false) for the list; `GET /services/students/jobs/{id}` for each job's detail. |
| Stored in | `unihub/unihub_jobs.sqlite` (own DB, standard 12-column `jobs` table; the full list + detail JSON is kept in `raw_record`) and `unihub_jobs.csv`. Ratings are kept apart in `finder_unihub/user_data/user_unihub.sqlite`. |

## 16.2 What each job holds
Standard columns: title, company (`employerName`), location, salary (`remuneration`), description (`detailsHtml` as text), posted date, closing date (`expire`), `job_url`, `apply_url` (`applicationUrl`, present on 99.1% on 23 Nov). In `raw_record` only (shown in the finder): `typesOfWork` (the opportunity types, e.g. Graduate roles, PhD/Postdoc required, Internships; a job can carry several), `contractHours`, `contractType`, `workModelDisplay` (on site / hybrid / remote), `commences`. The types are labels the employer chose when posting: the finder trusts them and does not classify jobs itself.

## 16.3 The dashboard (finder_unihub, port 8506)
Same design and filters as the Bright Network finder, with "Work model" instead of sector, multi-type tags, two apply buttons (the employer's site, and UniHub) and its own **Update jobs** button. Start it with `Site Dashboard/UniHub Dashboard.command`, or from the combined app (8507).

**Update jobs**: choose *new jobs only* or *read everything*, a pause between jobs (never below 0.4 s) and whether to back up the DB. The page then shows a console script with a Copy button; paste it into the console of the logged-in UniHub tab (Chrome recommended). The script reads the whole list, asks the server which ids it already holds, reads only the missing ones (or all, in everything mode), and POSTs each one. Each run has a token, so a script left over from an earlier run is told to stop. At the end the server exports the CSV, reloads the finder, and reports how many stored jobs the site's list no longer contained (kept, never deleted). Stop in the dashboard makes the script stop at its next job.

## 16.4 Verified (our own tests, dates given)
| What | Result |
| --- | --- |
| **Real run, 23 Nov (Tested, Alex's logged-in Chrome tab)** | List scan: 30 pages, the site's list had **581 jobs**; 221 were not stored, all 221 read and saved (new jobs only, 0.5 s pause); DB 697 -> **918**; 337 older stored jobs no longer in the site's list (kept). Open jobs after the run: 586 vs the site's 581. |
| Update flow without a browser | 15 steps pass on a copy of the DB (`verify/verify_site.py`, check D2): start/stop, token, known ids, new + refreshed save, counts, late save refused. |
| Finder page | `verify_site.py` C1-C5: every file served, JS parses, all 918 jobs listed, facet counts equal a recount, 25 random jobs match the DB, closed jobs hidden by default. |

## 16.5 Open / not done
- Console lines per job (`job 43/221: title - employer`) were added after that run, so the real run showed only the list-page lines in the console; progress was visible in the dashboard.
- 10 job links opened by hand and a browser-console check of the page: not recorded (checklist items H1, H2).
- `first_seen`/`last_seen` are filled only for jobs seen since 23 Nov (24% of rows); older rows stay empty, never guessed.
- Safari may block a page posting to localhost; Chrome is the tested browser.
- Closing is by the `expire` date only; a job missing from the site's list is kept and counted, not marked closed.

# 17. eFinancialCareers (built 5-6 Nov 2026 on the Mac; dashboard 24 Nov 2026)

## 17.1 Identity and access
| | |
| --- | --- |
| Site | https://www.efinancialcareers.co.uk (finance and finance-technology jobs; the list is **worldwide**, UK first) |
| Type | The site's own public JSON search service: `GET https://job-search-ui.efinancialcareers.com/v1/efc/jobs/search` (the same data the website's job list loads). Not a documented API |
| Auth | None: no login, cookies or key. Plain `requests`, UA `PersonalJobFinder/1.0` (**Tested** 6 Nov and 24 Nov) |
| Job pages | The HTML job page answers **405** to the `PersonalJobFinder/1.0` UA and 200 to a browser UA (**Tested** 24 Nov). Not needed: see 17.3 |
| Scripts | `efinancialcareers/efinancialcareers.py` (original, unchanged) and `efinancialcareers_full.py` (copy used by the dashboard; only change: `EFC_DB` can point at a test database, and the CSVs are then written next to it) |
| Stored in | `efinancialcareers/efinancialcareers.sqlite` (987 MB on 24 Nov), `efinancialcareers_graduate_jobs.csv`, `efinancialcareers_all_jobs.csv` |

## 17.2 List request
- Parameters: `pageSize` (up to 1000), `page`, `countryCode2=GB` (ordering only), `filters.seniority`, `filters.positionType`, `filters.locationPath` (`Region` or `Region/Country`), `sortBy=date`, `facets=<name>` for counts.
- The site gives at most **10,000 results per search** (page size 1000: page 11 = HTTP 400; **Tested** 6 Nov). `--scope all` therefore cuts the list into slices (job type, then region, then country, then seniority) until each is under 10,000, and de-duplicates by job id.
- `--scope graduate` (default) reads the three Seniority levels Intern/Graduate, Junior, Analyst in every country (about 8,500 jobs on 6 Nov; the site said 4,094 Intern/Graduate on 24 Nov).
- Exit codes 0 ok / 1 error / 2 blocked (403/429/503 or a non-JSON answer: stops, no retry). Minimum delay 2 s.

## 17.3 Descriptions: the list data already has the whole advert
Checked 24 Nov: for 3 jobs (24976250 Airwallex, 24923821 FCA graduate programme, 23517441 Stibbe) the stored `description` starts and ends exactly like the JobPosting text on the live job page. Stored lengths over all 70,160 jobs: median about 4,500 characters; 23 under 200, 80 under 500; 80 end in "..." because the employer wrote that (e.g. French adverts). **No job-page fetch is needed**, so `efinancialcareers_full.py` has no details mode. One of the three test links (24961924) now answers 404: taken down since 6 Nov.

## 17.4 Field map and tags
`jobId` -> job_id; `title`; `companyName`; `jobLocation.displayName` -> location; `salary` (or min/max + currency) -> salary (64,205 say "Competitive"); `description`; `postedDate`; `expirationDate` -> closing_date; `detailsPageUrl` -> job_url = apply_url (the data has no employer link). Extra table `job_tags(job_id, kind, value)`: country (every job), job_type (Permanent, Contract, Internships & Graduate Trainee, Temporary, Self Employed), employment_type (Full/Part time), sector (site codes, e.g. `INFORMATION_TECHNOLOGY/DEVELOPMENT`), work_arrangement (only 3,202 jobs), seniority (34,117 jobs: always for the three graduate levels; other levels only where a full run had to cut a slice by level, so "no level" does not mean "senior"). `job_seen(job_id, first_seen, last_seen)` in UTC.

**Trap:** `expirationDate` = **2050-01-01** on 57,408 jobs (type `INVENTORY`): the site's stand-in for "no closing date". The dashboard shows "No closing date given" for these.

## 17.5 The dashboard (finder_efinancialcareers, port 8511)
Copy of `finder_prospects`. Start with `Site Dashboard/eFinancialCareers Dashboard.command` (Mac) or `.bat` (Windows), or from the combined app (8507, after it is restarted). Loading takes about 10 s.
- Starts on **United Kingdom only**; the Country box in the left column switches to every country in one click. Other filters: Seniority (graduate levels first), Sector (the site's top-level sector), Location (city), Country, Job type, Work arrangement.
- Descriptions are read from the database when a job is opened (not kept in memory). "Search descriptions too" loads all texts the first time it is used (about 30 s on 24 Nov, then under a second).
- **Closed** = closing date passed, or last seen (`job_seen`) before the start time of the last completed full run (`efinancialcareers/last_full_run.json`, written by the page only after a full run that finished cleanly).
- **Update jobs**: Graduate levels only / Every job, which levels, pages per slice, job limit, pause (min 2 s), Preview only, Backup (skipped by itself unless 2 GB stays free after the copy; the DB is 987 MB). Full run = Every job, all three levels, no limits, not preview.
- Time: graduate levels about 3 minutes, every job about **14 minutes** (measured from the 6 Nov run's saved times, 14:17:39 to 14:31:24). Worked out: about 70 pages of 1,000 jobs plus a few hundred small count requests x 2 s pause, plus download time (each page is several MB).

## 17.6 Verified
| What | Result |
| --- | --- |
| Stored (6 Nov run) | 70,160 jobs; 11,762 UK (country tag); 458 with a closing date before 24 Nov |
| Finder (24 Nov) | UK view 11,652 open; every country 69,702 open of 70,160; UK graduate levels (Intern/Graduate + Junior + Analyst) 1,247 |
| Update button on a tiny test DB (24 Nov, `EFC_DB`) | `--limit 5` twice: 5 new, then 5 refreshed, one line per job, real CSVs untouched |
| Checklist | `verify/verify_site.py efinancialcareers` (see `verify/CHECKLIST.md`) |

## 17.7 Open / not done
- **No full run since 6 Nov**: the stored list is 18 days old, so many "open" jobs are probably gone. Coverage vs the site's own count (checklist B1) stays open until Alex runs a full update from the page (about 14 minutes).
- The Stop button was not tested on this site (the usual test copies the database, and the disk has no room).
- Apply link = the eFinancialCareers job page (the data has no employer link).

---

# 18. Indeed (built, not registered)

## 18.1 Identity and access
| | |
| --- | --- |
| Script | `indeed/indeed.py` |
| Route | JobSpy library, which calls Indeed's own app/mobile GraphQL API. No key, no login |
| Country | UK search (`country_indeed="UK"` inside JobSpy) |
| Status | Built; **75,995 rows stored at the 8 Nov snapshot**; not in `sources.py`, not in any finder/combined app |

## 18.2 List request
- CLI: `python indeed.py "graduate analyst" --location "London, UK" --limit 100`.
- `--sweep 120` walks a job board's pages; no daily mode was written.
- Writes `indeed.sqlite` + `indeed_jobs.csv`, source `indeed`.

## 18.3 Field map / quirks
- `id` loses the `in-` prefix to form `job_id`.
- Salary built from `min_amount`/`max_amount` and `interval` (year/month/week/day/hour) when the currency is GBP or blank.
- `posted_date` = first 10 chars of `date_posted`; `closing_date` is `_unknown_`.
- pandas `NaN`/`NaT` are normalised to blank before saving.

## 18.4 Open
- No spec was written for the app-GraphQL route (JobSpy hides it), no daily update mode, no finder, and it is absent from `jobs_all.sqlite`. Register only if Alex wants a large volume source.

---

# 19. LinkedIn (built, not registered)

## 19.1 Identity and access
| | |
| --- | --- |
| Script | `linkedin/linkedin_vpn_4.py` |
| Route | Logged-out guest feed (`/jobs-guest/jobs/api/seeMoreJobPostings/search`), 10 cards/request |
| Evasion | Rotates a random NordVPN location on HTTP 429; never logs in |
| Status | Built; **~30 jobs per IP before a block**; targeted searches only; not registered |

## 19.2 Behaviour
- `--selftest` (offline parsing), `--show-pool`, `--max-jobs N`, `--no-vpn`, `--resume`, `--start 400`.
- On block / VPN failure / Ctrl+C it finishes the current page then pauses (Enter = continue, a number = that many more, `q` = quit). Position saved after every page in `linkedin_resume.json`.
- UA `PersonalJobFinder/1.0`; `.env`/`nordvpn_settings.json` are secret — do not open or print.

## 19.3 Open
- Full coverage is impractical (blocks per IP). Card-level fields only; no full descriptions without opening each job. Not wired into any app.

---

# 20. Gradcracker (built, not registered)

## 20.1 Identity and access
| | |
| --- | --- |
| Script | `gradcracker/gradcracker.py` |
| Route | Server-rendered listing HTML; no browser, no login |
| Status | Built; **~1,441 rows**; **not in `jobs_all`**, not registered |

## 20.2 List request
- Search URL pattern `/search/{discipline}/{role-slug}`; broad defaults `all-disciplines` / `graduate-jobs`; narrower slugs (`computing`, `engineering-graduate-jobs`, `finance-graduate-jobs`) exist.
- Usage: `python gradcracker.py "finance" --discipline all-disciplines --list-results`.
- The listing card already carries title, employer, salary, location, deadline, degree requirement and start date. The canonical apply link is an `/out/` redirect on the card.

## 20.3 Details / quirks
- `--with-details` optionally fetches each job page for the full description (1 request/job); otherwise the list fields are enough.
- Honest browser UA and `Accept-Language: en-GB`.

## 20.4 Open
- Bring into `jobs_all` and `sources.py` if wanted; add a finder tab.

---

# 21. Jooble website (built, not registered)

## 21.1 Identity and access
| | |
| --- | --- |
| Script | `jooble/jooble_site.py` (separate from the official-API `jooble.py`) |
| Route | Connects to an ordinary Chrome on **CDP 9223** (`open_chrome.command`), opens its own tab, reads `[data-test-name="_jobCard"]` cards |
| Status | Test only; source name `joobleweb`; not registered |

## 21.2 Behaviour and quirks
- 40 jobs per page (`?p=N`). If Jooble shows a browser check, **Alex passes it**; the script waits and never clicks it.
- Fields: id, title, salary, snippet, company, location, posted text, link.
- The card link is a `uk.jooble.org/away/<id>` redirect (robots.txt disallows `/away/`) — stored, never opened. No detail pages, so `description` is only the list snippet.
- Writes `jooble_site.sqlite` + `jooble_site_jobs.csv` (source `joobleweb`), separate from API rows.

---

# 22. JobTeaser (built, not wired)

## 22.1 Identity and access
| | |
| --- | --- |
| Script | `jobteaser/jobteaser-v4.py` (v1–v3 are older copies) |
| Route | Public job-offer pages read through a visible Chrome on **CDP 9250** |
| Status | Built; CSV present; `deleted_46_job_ids.txt` records removals; not registered |

## 22.2 Open
- Wire into `sources.py` / a finder only if Alex wants it; write a full section then.

---

# 23. Civil Service Jobs (registered, no finder)

## 23.1 Identity and access
| | |
| --- | --- |
| Script | `civilservice/civilservice.py` |
| Route | Real visible Chrome with its own saved profile (`civilservice/chrome_profile`); if the site shows its "Quick Check", **Alex completes it**, the script never does |
| Status | Registered; **1,333 jobs read 2 Nov**; not in any finder/combined app |

## 23.2 Requests
- Listing: pages through every search-results page (`START` = `civilservicejobs.service.gov.uk/csr/index.cgi`, 25 per page), building `JOB_URL` from the job code.
- Details: opens each job page for the full description + side-panel facts (grade, contract type, role type). Only jobs without a description are fetched, so a weekly re-run reads only new jobs.
- Options: `--no-details`, `--new-only`, `--details-only`, `--pages N` (0 = all), `--limit N`, `--delay S`.

## 23.3 Open
- No `finder_*`, not in `finder_all`/`finder_combined`. Close other windows using the profile before running.

---

# 24. Totaljobs (registered, not verified)

## 24.1 Identity and access
| | |
| --- | --- |
| Scripts | `totaljobs/local_totaljobs_fast.py` (Playwright, `BASE_URL=https://www.totaljobs.com`), `totaljobs/totaljobs.py` (Apify) |
| Status | Registered "built, not yet verified"; **~102 rows / 3 descriptions at the 3 Nov snapshot** |

## 24.2 Quirks
- `local_totaljobs_fast.py` searches by CLI term, caps `MAX_PAGES=2`, `MAX_JOBS=50`, pauses 2–4 s.
- **Secret risk:** `totaljobs/totaljobs_apify.py` still hard-codes an Apify token (`apify_api_...`). Move it to `.env` and regenerate (see CLAUDE.md §8).

## 24.3 Open
- Verify against the site, decide Apify vs local, add a finder.

---

# 25. W4MP (registered, tracking gap)

## 25.1 Identity and access
| | |
| --- | --- |
| Script | `w4mp/w4mp.py` |
| Route | Headless Playwright against `http://www.w4mpjobs.org/SearchJobs.aspx?search=alljobs` |
| Status | Registered; **174 rows in DB, 128 in CSV at the 6 Nov snapshot** |

## 25.2 Quirks
- **Own INSERT**, not `common.save_job`, so `first_seen` / `last_seen` are not stamped. It writes both SQLite and a readable CSV.
- Dates parsed from `%d %B %Y` to ISO.

## 25.3 Open
- Move onto `common.save_job` to get tracking; verify against the site.

---

# 26. Prosple (registered 9 Dec, finder 8527)

## 26.1 Identity and access
| | |
| --- | --- |
| Script | `prosple/prosple.py` |
| Route | Two public GraphQL services called by the site's own pages. No HTML scraping, no browser, no login, no Cloudflare challenge |
| Status | **Full run 9 Dec 2026: 3,579 live / 3,835 stored, 34 min**; finder 8527 |

## 26.2 Requests
1. Search gateway `https://prosple-gw.global.ssl.fastly.net/internal` → `opportunitiesSearch(parameters: {...})` (same call `/search-jobs` makes): id, title, employer, locations, salary, dates, types, sectors, apply-by URL.
2. Content API `https://prosple-content-api.global.ssl.fastly.net/graphql` → `nodeQuery(filter: {nid IN [...]})` returns `fieldOverview` (full description HTML), batched 40 jobs/request.

## 26.3 Quirks
- The search endpoint stops at 10,000 results, so reads are split into buckets (unfiltered newest, then every industry sector, then every opportunity type) and de-duplicated by the site's id.
- Uses `common.py` / `gov_common.py` helpers (`Run`, `Http`, `base_args`, `txt`, `html_to_text`, `iso`).

---

# 27. Give a Grad a Go (registered 8 Dec, finder 8526)

## 27.1 Identity and access
| | |
| --- | --- |
| Script | `giveagradago/giveagradago.py` |
| Route | Site's public search API `https://secure.giveagradago.com/api/jobs`, page size 100 |
| Status | **Built 8 Dec 2026: 30 listed = site's 30, all with descriptions**; finder 8526 |

## 27.2 Behaviour
- `SEARCH_URL=https://giveagradago.com/graduate-jobs-search/?q=` is the human page; the API is the data route.
- Descriptions are normally already in the bulk API response, so `--details` is accepted for dashboard compatibility but does little.
- Min delay 0.8 s; uses `common` + `gov_common`.

---

# 28. GradFind (registered 9 Dec, finder 8525)

## 28.1 Identity and access
| | |
| --- | --- |
| Script | `gradfind/gradfind.py` |
| Route | HTML list pages + a job-id sweep (`PROBE_START_ID = 31000`, `PROBE_MARGIN = 100`); detail pages `/jobs/<id>/` |
| Status | **Built 9 Dec 2026; full run not yet done** (site counter 1,333); finder 8525 |

## 28.2 Quirks
- No public bulk jobs API; see `gradfind/NOTES.md` for the observed coverage limitation.
- `LIST_FILTER_KEYS` mirrors the site's filter parameters (sector, job_type, location, salary_min, sort, remote_hybrid, direct_only, closing_soon, visa_sponsor, open_to_international); `SITE_TYPE_LABELS` maps graduate/internship level tags.

## 28.3 Open
- Run the full scrape and verify coverage against the site's own 1,333.

---

# 29. Policy organisations (built, not registered)

## 29.1 Identity and access
| | |
| --- | --- |
| Script | `policy_orgs/policy_orgs.py` (+ `feeds.py`, `runner.py`) |
| Route | Each organisation's ATS feed when it has one, else its careers page. One org per entry in `ORGS`; one failure is reported and the rest carry on |
| Status | Built; writes `policy_orgs.sqlite` (jobs + `org_runs` + `job_order`) and CSV; **not registered / not in any finder** |

## 29.2 Platforms (`feeds.py`)
- Workable, Greenhouse, Lever, Ashby, Teamtailor, Recruitee, Personio, BambooHR, Pinpoint, Workday, iCIMS.
- Careers-page fallback: links that look like single vacancies are opened once for title, text, closing date.
- Some sites (Cloudflare / Vercel checks) are marked `chrome_only` and read only with `--chrome` through a Chrome opened on **CDP 9235** (Alex ticks any check).

## 29.3 Usage
- `python policy_orgs.py` (all except chrome_only), `--limit 5`, `--org IPPR`, `--chrome`, `--list`.
- Exit `0` ok / `1` some failed / `2` all blocked.

---

# 30. International / EU bodies (built, not registered)

## 30.1 Identity and access
| | |
| --- | --- |
| Script | `intl_orgs/intl_orgs.py` (reuses `policy_orgs/feeds.py` + `runner.py`) |
| Route | Each body read on its own; one failure reported, the rest carry on. Collects every vacancy wherever it is; the location column says where |
| Status | Built; writes `intl_orgs.sqlite` (jobs + `org_runs` + `job_order`) and CSV; **not registered** |

## 30.2 Bodies and routes
- UN Careers: own JSON search. UNDP: Oracle Recruiting Cloud (`estm.fa.em2.oraclecloud.com`, site `CX_1`). UNICEF: HTML results + job page. World Bank: Cornerstone, headless. IMF: Workday (`imf.wd5.myworkdayjobs.com/IMF`). EBRD: SuccessFactors HTML. Council of Europe / ECB: Avature HTML. OSCE: headless. NATO: Taleo, headless. EPSO: open-competition tables on `selection.eu-careers.europa.eu` + traineeship pages. European Parliament: Schuman traineeships (`ep-stages.gestmax.eu`).
- OECD, EIB, Council of the EU refuse plain requests: `chrome_only` via **CDP 9235**.

## 30.3 Open
- Wire into a finder/tab only if Alex wants non-UK-heavy bodies; otherwise the location filter will mostly drop them.

---

# 31. Not built (Arena briefs / fixtures only)

| Folder | Contents | State |
| --- | --- | --- |
| `eurobrussels/` | `ARENA_BRIEF.md` + `fixtures/list.html`, `fixtures/job.html` | **No connector written** |
| `public_extra/` | `ARENA_BRIEF.md` + fixtures (GLA, NAO, NI) | **No connector written** |
| `job_reader` | — | **No folder**; only the AI feature name in `ai_client.py` and the Dossiers brief |
| `careerjet/`, `findwork/`, `serpapi/` | — | Built and live-tested 31 Oct; see §7–9 (not unused) |

Do not describe these as working sources. Fixtures are captured pages for a future build, not data.

---

# G1. NHS Jobs (England + Wales) — built 25 Nov 2026, finder 8520

## G1.1 Identity and access
| | |
| --- | --- |
| Script | `nhsjobs/nhsjobs.py` |
| Route | Public XML search API + advert pages; no login |
| Status | **Full list 11,884 = site's 11,884 (25 Nov)**; descriptions only for jobs opened with `--details` (left for Alex) |

## G1.2 List request
- `GET https://www.jobs.nhs.uk/api/v1/search_xml?limit=100&page=N`.
- Returns `<nhsJobs>` with `<totalResults>`, `<totalPages>` and up to 100 `<vacancyDetails>` per page: id, reference, title, 150-char teaser, employer, type, salary, closeDate, postDate, url, locations.
- `limit` above 100 is capped at 100. Whole list ≈ 120 requests ≈ 2–3 min.

## G1.3 Details
- `GET https://www.jobs.nhs.uk/candidate/jobadvert/<reference>` reads text from "Job summary" to the employer contact block. **Contact names/emails are not stored.** Apply link taken from the Apply button (NHS form or employer/Trac).
- Resumable: only jobs without a full description are opened. `--details`, `--details-only`, `--limit`.

## G1.4 Open
- Full description pass (≈11,884 pages) left for Alex; `--details` prints the privacy note while running.

---

# G2. NHS Scotland Jobs — built 25 Nov 2026, finder 8521

## G2.1 Identity and access
| | |
| --- | --- |
| Script | `nhsscotland/nhsscotland.py` |
| Route | JobTrain portal for all NHS Scotland boards (`apply.jobs.scot.nhs.uk`); no login |
| Status | **834 = site's 834, all with descriptions (25 Nov)** |

## G2.2 List request
- `GET https://apply.jobs.scot.nhs.uk/Home/_JobCard?Skip=<n>` returns 12 cards/call plus hidden `totalMatchRecords` (the site's own count). ~840 jobs ≈ 70 requests ≈ 2 min.
- Each card: title, reference, salary, closing date, job family, location, employment type, hours, live date, employer board, department, JobDetail link.

## G2.3 Details
- `GET https://apply.jobs.scot.nhs.uk/Job/JobDetail?JobId=<id>` for the description. Emails and phone numbers are stripped before saving.

---

# G3. Jobs Go Public (bulk copy) — built 25 Nov 2026, finder 8522

## G3.1 Identity and access
| | |
| --- | --- |
| Script | `jobsgopublic/jobsgopublic_full.py` (the Arena `jobsgopublic.py` is left unchanged) |
| Shared DB | same `jobsgopublic.sqlite`, source `jobsgopublic`, `job_id` = the number at the end of the job URL, so either script's rows are shared |
| Status | **10,423 = site's 10,423 (25 Nov)**; finder 8522 |

## G3.2 List request
- Reads embedded Next.js data `__NEXT_DATA__` → `props.pageProps.data.jobs`: site `result_count` and 10 jobs/page (size fixed by the site).
- `GET https://www.jobsgopublic.com/jobs?page=N`. ~10,400 jobs ≈ 1,045 requests at ~1.8 s + delay ≈ 45–50 min.
- Fields: organisation, location, salary range, published/expiry dates, field, remote option, and whether application is on-site or external (`applicationWorkflow`).

## G3.3 Details / resume
- `--details` reads the job page's JobPosting JSON-LD (1 request/job; 10k+ jobs ≈ 6 h).
- `--start-page N` resumes a list run; the live list is only saved by a run that read every page.

---

# G4. Public bodies — built 25 Nov 2026, finder 8523

## G4.1 Identity and access
| | |
| --- | --- |
| Script | `public_bodies/public_bodies.py`; employers in `public_bodies/employers.json` |
| Route | Each employer read on its own platform; one failure reported, the rest carry on |
| Status | **203 = sum of the employers' own counts (25 Nov)**; finder 8523 |

## G4.2 Platform routes
- **workday:** `POST https://<tenant>.<wd>.myworkdayjobs.com/wday/cxs/<tenant>/<site>/jobs` (20/call); new jobs get `GET .../<externalPath>` for description/date/locations.
- **eightfold:** `GET /api/pcsx/search?domain=<domain>&start=N` (10/call); new jobs get `/api/pcsx/position_details`.
- **sf_sitemap:** SuccessFactors career site `sitemap.xml` lists every job page; new pages give title, requisition id, closing date, location, description.
- **tribepad:** `GET https://<host>/jobs/vacancies?page=N`.
- **webitrent:** MHR iTrent "all vacancies" page, one page, job page for new jobs.

## G4.3 Quirks
- `job_id = "<employer key>:<platform id>"`; `company` = the employer name from `employers.json`.
- `job_order` holds this run's jobs for every employer read without errors, **plus the previous live jobs of an employer that failed this run** (one failure never hides an employer's jobs).

---

# G5. Find a Job / Work Hub (DWP) — built 25 Nov 2026, finder 8524 plan

## G5.1 Identity and access
| | |
| --- | --- |
| Script | `findajob/findajob.py` |
| Route | `findajob.dwp.gov.uk` now redirects to `https://www.jobs.service.gov.uk/`. Plain requests get **HTTP 403**, so it fetches inside a real Chrome on **CDP 9230** (`open_chrome.command`), using the page's own `fetch()` and cookies. No login |
| Status | **Capped test 894 of 102,958 (25 Nov)**; full run (~55 min) left for Alex; finder on 8524 is a plan |

## G5.2 List request
- `/jobs/search?keywords=&sortOption=DATE&resultsPerPage=50&pageNumber=N`.
- 50/page is the maximum the site serves; **`resultsPerPage=100` returns 50 cards but skips 100 — never use it**. Page says "Showing results a to b of TOTAL" (102,958 on 25 Nov ≈ 2,060 pages; no page limit found).
- Each card: id, title, employer, place, salary, tags (on-site/hybrid/remote, contract, hours), advert text, "Added on <date>". ~0.5 s/page + delay.
- Descriptions trimmed to `--desc-chars` (default 4000) to keep the DB small (~300 MB for 100,000 jobs). Resumable: stored jobs are skipped; `--start-page` carries on.
