# 18. NHS Jobs (built 25 Nov 2026)

Marks: **Tested** = run or measured (date given). **From code** = read in the script, not run. **Not tested** = neither.

## 18.1 Identity and access
| | |
| --- | --- |
| Site | https://www.jobs.nhs.uk (NHS England and NHS Wales employers) |
| Type | The site's public XML search API. Not a documented product (**From code**) |
| Auth | None: no login, no key (**From code**). The full list was read this way on 25 Nov 2026 (**Tested**) |
| Script | `nhsjobs/nhsjobs.py`, built on the shared helper `gov_common.py` (**From code**) |
| Stored in | `nhsjobs/nhsjobs.sqlite` (tables `jobs`, `job_order`, `runs`), `nhsjobs/nhsjobs_jobs.csv` (**From code**) |

## 18.2 Requests
| Step | Request | Mark |
| --- | --- | --- |
| List | `GET https://www.jobs.nhs.uk/api/v1/search_xml?limit=100&page=N&sort=publicationDateDesc` | From code |
| Page size | `limit` above 100 is capped at 100 (comment in the script) | From code |
| Advert | `GET https://www.jobs.nhs.uk/candidate/jobadvert/<reference>`, only with `--details` or `--details-only` | From code |
| Delay | At least 0.5 s between requests (`MIN_DELAY`) | From code |
- 11,884 jobs at 100 per page is 119 list pages (arithmetic, not a measurement).
- Time for the list: 1.1 min (**Tested** 25 Nov 2026).

## 18.3 Field map (from `to_job` and `advert_details`)
| Column | Source | Mark |
| --- | --- | --- |
| job_id | `reference`, else `id` | From code |
| title, company | `title`, `employer` | From code |
| location | all `locations/location` joined with `; ` | From code |
| salary, posted_date, closing_date | `salary`, `postDate`, `closeDate` (dates through `g.iso`) | From code |
| description | The 150-character teaser from the list. With `--details`: the advert text from "Job summary" up to the employer contact block; e-mail addresses become `[email removed]` | From code |
| job_url | the advert URL above | From code |
| apply_url | `_unknown_` after the list. Filled only by `--details` | From code |
| raw_record | `{"api": ..., "details": false}`; `--details` adds `apply_kind` | From code |
- The field `type` is read but not stored (the code has `if d.get("type"): pass`).
- Rows with a value, read on 29 Nov 2026 (**Tested**): 11,884 of 11,884 for company, location, salary, description, posted_date, closing_date. apply_url: 43.
- Description length (29 Nov 2026): median 153 characters; 43 rows over 1,500 characters.
- The handover says 57 adverts were opened. 43 rows have an apply_url. The difference was not checked.

## 18.4 Flags and behaviour
- Flags: `--limit`, `--delay` (minimum 0.5), `--force`, `--all`, `--details`, `--details-only`, `--pages`, `--sort` (**From code**).
- Stored jobs are not saved again. Their closing date and salary are updated (**From code**).
- `--force` saves again but keeps a full description read earlier (**From code**).
- The live list (`job_order`) and `last_full_run.json` are written only by a run with no `--limit` and no `--pages` that saw at least 95% of the site's count (**From code**).
- Exit codes come from `gov_common`: 0 ok, 1 some failures, 2 blocked (**From code**).

## 18.5 The dashboard
- `finder_nhsjobs`, port 8520, a copy of `finder_prospects` (handover). Launcher in `Site Dashboard/`.
- The SITE block of this dashboard was not part of the material for this section. It is not described here.
- Headless check on 25 Nov 2026: done for this dashboard only (**Tested**). What the check covered is not recorded.

## 18.6 Verified
| What | Result | Mark |
| --- | --- | --- |
| Stored vs the site's count | 11,884 = 11,884 (full run) | Tested 25 Nov 2026 |
| Live list | 11,884 rows in `job_order` | Tested 29 Nov 2026 |
| Descriptions opened with `--details` | 57 adverts (handover) | Tested 25 Nov 2026 |
| `verify/verify_site.py` for this source | no result recorded | Not tested |

## 18.7 Open / not done
- Full descriptions for all adverts: `python nhsjobs.py --details`. The handover estimates about 2.5 hours at 0.75 s per advert (**Not tested** as a full run).
- Until then almost every description is the short teaser.
- `apply_url` is empty for all but 43 jobs.
- Check F1 of `verify/verify_site.py` needs this section; it is added by `install_handoff.py`.

# 19. NHS Scotland Jobs (built 25 Nov 2026)

Marks: **Tested** = run or measured (date given). **From code** = read in the script, not run. **Not tested** = neither.

## 19.1 Identity and access
| | |
| --- | --- |
| Site | https://apply.jobs.scot.nhs.uk (JobTrain portal of all NHS Scotland health boards) |
| Type | The portal's own HTML card endpoint, read with plain requests (**From code**) |
| Auth | None (**From code**). Full run on 25 Nov 2026 without login (**Tested**) |
| Script | `nhsscotland/nhsscotland.py`, built on `gov_common.py` |
| Stored in | `nhsscotland/nhsscotland.sqlite`, `nhsscotland/nhsscotland_jobs.csv` |

## 19.2 Requests
| Step | Request | Mark |
| --- | --- | --- |
| List | `GET https://apply.jobs.scot.nhs.uk/Home/_JobCard?Skip=<n>`, 12 cards per call; the hidden field `totalMatchRecords` is the site's own count | From code |
| Job page | `GET https://apply.jobs.scot.nhs.uk/Job/JobDetail?JobId=<id>`, only with `--details` | From code |
| Delay | At least 1.0 s (`MIN_DELAY`) | From code |
- The loop stops after two calls with no cards (**From code**).
- Time: 15.4 min for the full run with descriptions (**Tested** 25 Nov 2026, handover).

## 19.3 Field map (from `parse_cards`, `to_job`, `details`)
| Column | Source | Mark |
| --- | --- | --- |
| job_id | `JobId` in the card's JobDetail link | From code |
| title | attribute `data-testid="a-job-detail-..."`, else the first plain text of the card | From code |
| company | card field `Employer (NHS Board)`, else `Employer` | From code |
| location, salary | card fields `Location`, `Salary` | From code |
| posted_date, closing_date | card fields `Live date`, `Closing date` | From code |
| description | `_unknown_` after the list. `--details` reads the "Job Advert" block; e-mail addresses and phone numbers are replaced | From code |
| apply_url | `--details` reads the link `/DecideInternalExternal/...` (JobTrain's own form) | From code |
- Rows with a value on 29 Nov 2026 (**Tested**): 834 of 834 for company, location, salary, description, posted_date, closing_date. apply_url: 797.
- Why 37 rows have no apply_url was not checked.

## 19.4 Flags and behaviour
- Flags: `--limit`, `--delay` (minimum 1.0), `--force`, `--all`, `--details`, `--details-only`. There is no `--pages` (**From code**).
- Stored jobs get a new closing date; other fields are kept unless `--force` (**From code**).
- A run is complete with no `--limit` and at least 90% of the site's count seen (**From code**). Only then are `job_order` and `last_full_run.json` written.
- Exit codes: 0 ok, 1 some failures, 2 blocked.

## 19.5 The dashboard
- `finder_nhsscotland`, port 8521, a copy of `finder_prospects` (handover). Launcher in `Site Dashboard/`.
- Not headless-checked (handover: only NHS Jobs was) = **Not tested**.

## 19.6 Verified
| What | Result | Mark |
| --- | --- | --- |
| Stored vs the site's count | 834 = 834, all with descriptions | Tested 25 Nov 2026 |
| Live list | 834 rows in `job_order` | Tested 29 Nov 2026 |
| Dashboard | not run | Not tested |
| `verify/verify_site.py` | no result recorded | Not tested |

## 19.7 Open / not done
- The dashboard needs a first check (start, filters, Update button).
- 37 jobs without apply_url: cause not known.
- Parsing of the card text depends on the portal's layout. A layout change would give empty fields, not an error (**From code**: the parser has no failure signal).

# 20. Jobs Go Public (built 25 Nov 2026)

Marks: **Tested** = run or measured (date given). **From code** = read in the script, not run. **Not tested** = neither.

## 20.1 Identity and access
| | |
| --- | --- |
| Site | https://www.jobsgopublic.com (councils, housing, charities, schools, NHS) |
| Type | The Next.js data embedded in each list page (`__NEXT_DATA__`). Not an API (**From code**) |
| Auth | None (**From code**). Full run on 25 Nov 2026 (**Tested**) |
| Scripts | `jobsgopublic/jobsgopublic_full.py` (new copy). The Arena script `jobsgopublic.py` is unchanged and writes to the same database |
| Stored in | `jobsgopublic/jobsgopublic.sqlite`, `jobsgopublic/jobsgopublic_jobs.csv` |

## 20.2 Requests
| Step | Request | Mark |
| --- | --- | --- |
| List | `GET https://www.jobsgopublic.com/jobs` (page 1) and `.../jobs?page=N`, 10 jobs per page. Data: `props.pageProps.data.jobs` with `result_count` and `pages` | From code |
| Description | The job page's `JobPosting` JSON-LD, only with `--details` | From code |
| Delay | At least 1.0 s | From code |
- The script's own comment estimates 45-50 minutes for the list. The measured run took 18.1 min (**Tested** 25 Nov 2026). The two figures differ and were not reconciled.

## 20.3 Field map (from `to_job`, `salary`)
| Column | Source | Mark |
| --- | --- | --- |
| job_id | `id` as text | From code |
| title, company | `title`; `organization`, else `organizationProfile.name` | From code |
| location | `location_full`, else `address` joined with commas | From code |
| salary | `salaryRangeFree` min and max via `common.money`, plus "per <unit>" if not yearly; else the `salaryRange` labels | From code |
| posted_date, closing_date | `published`, `expiration` | From code |
| job_url, apply_url | the site URL plus `url.path`; `linkUrl` | From code |
| description | `_unknown_` after the list; `--details` fills it | From code |
- Rows with a value on 29 Nov 2026 (**Tested**), of 10,428 stored: company 10,428; location 10,428; salary 9,596; description 1; posted_date 10,423; closing_date 9,046; apply_url 0.
- The code stores `linkUrl` as apply_url, yet no row has one. Why was not checked.
- 5 old rows from the Arena script use another id format. They have no posted_date and are not in the live list (10,428 stored, 10,423 listed).

## 20.4 Flags and behaviour
- Flags: `--limit`, `--delay` (minimum 1.0), `--force`, `--all`, `--pages`, `--start-page`, `--details`, `--details-only` (**From code**).
- Two empty pages in a row end the list. More than 10 failed pages stop it.
- Complete = start page 1, no `--limit`, no `--pages`, at least 95% of the site's count. Only then `job_order` and `last_full_run.json` are written.

## 20.5 The dashboard
- `finder_jobsgopublic`, port 8522, a copy of `finder_prospects` (handover). Not headless-checked = **Not tested**.

## 20.6 Verified
| What | Result | Mark |
| --- | --- | --- |
| Stored vs the site's count | 10,423 = 10,423 | Tested 25 Nov 2026 |
| Live list | 10,423 of 10,428 stored | Tested 29 Nov 2026 |
| Descriptions | 1 row only | Tested 29 Nov 2026 |
| Dashboard, `verify/verify_site.py` | not run | Not tested |

## 20.7 Open / not done
- Descriptions: `python jobsgopublic_full.py --details-only`, about 6 hours (handover estimate, **Not tested**).
- `apply_url` empty everywhere.
- Closing date missing for 1,382 jobs (10,428 minus 9,046; cause not checked).

# 21. Public bodies (built 25 Nov 2026)

Marks: **Tested** = run or measured (date given). **From code** = read in the script, not run. **Not tested** = neither.

## 21.1 Identity and access
| | |
| --- | --- |
| Employers | Bank of England, FCA, Ofcom, ICO, The National Archives, British Council, BBC, Scottish Government, NI Assembly (`employers.json`, **From code**) |
| Type | One script, one entry per employer in `public_bodies/employers.json`. Each uses the employer's own platform |
| Auth | None (**From code**) |
| Scripts | `public_bodies/public_bodies.py` plus `employers.json` |
| Stored in | `public_bodies/public_bodies.sqlite` (also tables `employer_runs`, `job_order`), `public_bodies_jobs.csv` |

## 21.2 Requests (platforms)
| Platform | Used by | Request | Mark |
| --- | --- | --- | --- |
| workday | FCA, Ofcom, ICO, National Archives | `POST https://<tenant>.<wd>.myworkdayjobs.com/wday/cxs/<tenant>/<site>/jobs` (20 per call); new jobs: `GET .../<externalPath>` | From code |
| oracle | Bank of England, Scottish Government | `https://<host>/hcmRestApi/resources/latest` and `/hcmUI/CandidateExperience/en/sites/<site>/job/<id>` | From code |
| eightfold | British Council | `GET https://<host>/api/pcsx/search?domain=<domain>&start=N`; `/api/pcsx/position_details` | From code |
| sf_sitemap | BBC | `GET https://<host>/sitemap.xml`, then each new job page | From code |
| webitrent | NI Assembly | the "all vacancies" page named in `list_url` | From code |
| tribepad | Met Office (disabled) | `GET https://<host>/jobs/vacancies?page=N` | From code |
- Delay: at least 1.0 s. Detail pages are opened only for new jobs (or with `--force`).
- The bodies of the oracle, eightfold, sf_sitemap, tribepad and webitrent readers were not shown to the author of this section. Their field handling is not described.

## 21.3 Field map
- job_id is `<employer key>:<platform id>`. company is the employer's name from `employers.json` (**From code**).
- Workday (**From code**): id from `bulletFields`, else the end of `externalPath`; title; location from `locationsText`, replaced by the job page's locations for new jobs; description from `jobDescription`; posted and closing date from `startDate` and `endDate`; job and apply URL from `externalUrl`.
- raw_record holds the platform data plus `employer` and `platform`.
- Rows with a value on 29 Nov 2026 (**Tested**), of 203: company 203; description 203; apply_url 203; location 199; posted_date 140; closing_date 88; salary 3.
- Which employer lacks which field was not checked.

## 21.4 Flags and behaviour
- Flags: `--limit`, `--delay` (minimum 1.0), `--force`, `--all`, `--only` (comma-separated employer keys), `--list` (**From code**).
- Each employer is read alone. A failure or block is reported and the others go on.
- Complete = no `--limit` and no `--only`. If an employer failed, its earlier live jobs stay in `job_order`.
- The line `N matching jobs on Public bodies` is printed once, at the end, with the sum over all employers.
- Exit: 0 ok, 1 some failed, 2 blocked in the helper; the script turns a blocked-only 0 into 1.

## 21.5 The dashboard
- `finder_public_bodies`, port 8523, a copy of `finder_prospects`. It is the model for the three newest dashboards. Not headless-checked = **Not tested**.
- The tick list is a fixed dictionary in its `server.py` (9 names), not read from `employers.json` (**From code**). A new employer must be added there by hand.
- Ticked employers become `--only <keys>`. "Everything again" becomes `--force` (**From code**).
- A job is closed when it is not in `job_order` or its closing date has passed.

## 21.6 Verified
| What | Result | Mark |
| --- | --- | --- |
| Stored vs employers' own counts | 203 = sum of the counts (BC 88, BBC 60, Scottish Gov 18, FCA 15, BoE 10, Ofcom 7, NI Assembly 3, National Archives 1, ICO 1) | Tested 25 Nov 2026 |
| Time | 3.5 min | Tested 25 Nov 2026 |
| Live list | 203 | Tested 29 Nov 2026 |
| Dashboard, `verify/verify_site.py` | not run | Not tested |

## 21.7 Open / not done
- Met Office: `enabled: false`; its job list URL was not found.
- Not built (handover): Parliament (Cloudflare), Scottish Parliament (Turnstile), Senedd, UKRI, NAO, GLA, LGJobs, Welsh Government.
- Not reachable from the US VPN address (handover): NI Civil Service, WorkInWales, Ofwat, Electoral Commission, Arts Council. Retry from a UK address.
- Only 3 jobs have a salary. Whether the platforms give one was not checked.

# 22. Find a Job (built 25 Nov 2026; dashboard added by install_handoff.py)

Marks: **Tested** = run or measured (date given). **From code** = read in the script, not run. **Not tested** = neither.

## 22.1 Identity and access
| | |
| --- | --- |
| Site | https://www.jobs.service.gov.uk ("Work Hub"). `findajob.dwp.gov.uk` redirects there (script comment, **From code**) |
| Type | Server-rendered search pages, fetched with `fetch()` inside a real Chrome tab (Playwright `connect_over_cdp`) |
| Auth | No login. Plain requests get HTTP 403 (script comment, **From code**), so Chrome is needed |
| Chrome | `findajob/open_chrome.command` (Mac) or `open_chrome.bat` (Windows): own profile, port 9230 (**From code**) |
| Script | `findajob/findajob.py`, built on `gov_common.py` |
| Stored in | `findajob/findajob.sqlite`, `findajob/findajob_jobs.csv` |

## 22.2 Requests
| Step | Request | Mark |
| --- | --- | --- |
| List | `GET /jobs/search?keywords=&sortOption=DATE&resultsPerPage=50&pageNumber=N` on the site, from inside the tab | From code |
| Page size | 50 is the most the site serves. `resultsPerPage=100` returns 50 cards but skips 100: never use it (script comment) | From code |
| Total | read from the text "Showing results a to b of TOTAL" | From code |
| Delay | at least 0.5 s, default 1.0 | From code |
- Site count 102,958 (**Tested** 25 Nov 2026). That is about 2,060 pages. About 1.6 s per page of 50 was measured in the capped test.
- A full run: about 2,060 pages, about 55 minutes, about 300 MB (handover estimate; **Not tested**, no full run exists).

## 22.3 Field map (from `parse`)
| Column | Source | Mark |
| --- | --- | --- |
| job_id | the id in `data-testid="searchResultCard-<id>"` | From code |
| title, company, location | job title link; first and second span of the employer line | From code |
| salary | the bold line after the employer | From code |
| description | the card's advert text, cut to `--desc-chars` (default 4000) | From code |
| posted_date | "Added on <date>" | From code |
| closing_date, apply_url | always `_unknown_` | From code |
| job_url | `https://www.jobs.service.gov.uk/jobs/<id>` | From code |
| raw_record | `{"tags": [...], "added": ...}` | From code |
- Rows with a value on 29 Nov 2026 (**Tested**), of 894: company 894; description 894; posted_date 894; location 704; salary 677; closing_date 0; apply_url 0. Live list: 0 rows.
- 894 stored after a test that stopped at page 19. Pages of 50 would give 900 to 950. The difference was not checked.

## 22.4 Flags and behaviour
- Flags: `--limit`, `--delay` (minimum 0.5), `--force`, `--all`, `--pages`, `--start-page`, plus `--desc-chars` and `--cdp-port` (default 9230) (**From code**).
- Stored jobs are skipped unless `--force`. A job id seen twice in one run is ignored.
- 10 failed pages stop the run. A 401, 403 or 429 is a block (exit 2).
- Complete = `--start-page 1`, no `--limit`, no `--pages`, not blocked, and at least 95% of the site's count seen. Only then `job_order` and `last_full_run.json` are written.
- Resuming: `python findajob.py --start-page 19` skips stored jobs but never saves the live list.
- Bug fixed by the installer: the last line `next start page for a resumed run:` now names the first page not completely processed. That covers a normal end, `--pages`, `--limit` in the middle of a page, a block, Ctrl+C and a failed page. The fix is **Not tested** (no run was possible).
- The text `(last page N)` on the same line was not changed.

## 22.5 The dashboard
- `finder_findajob`, port 8524, a copy of `finder_public_bodies`. **Not tested.**
- `NEEDS_CHROME = True`, `CDP_PORT = 9230`. The tick list is hidden (ids kept). "Everything again" becomes `--force`. Command line: `--delay`, `--all`, and `--limit` if set.
- `--pages` and `--start-page` exist only on the command line: the page script (`app.js`) was not changed.
- The Update window says: a full run is about 2,060 pages (about 55 minutes, about 300 MB), and only a full run from page 1 updates the live list.
- The dashboard records a full run after any run with no limit that ends with exit code 0 and a printed total. A run that ends early on an empty page also exits 0. It would then be recorded although the live list was not saved.
- Known limitation: the dashboard loads every stored job, with its description, into memory at start. With about 100,000 jobs this is slow and heavy. It was not redesigned.
- `launch_chrome` and `chrome_connectable` were not shown; how they open Chrome is not described.

## 22.6 Verified
| What | Result | Mark |
| --- | --- | --- |
| Capped test | 894 stored of 102,958; stopped at page 19 | Tested 25 Nov 2026 |
| Full run | none | Not tested |
| Dashboard, resume fix, `verify/verify_site.py` | not run | Not tested |

## 22.7 Open / not done
- Full run from page 1, then check the live list and `last_full_run.json`.
- No closing date and no apply link are stored. The platform note says the apply link is `/jobs/<id>/apply?applyMethod=WEBSITE` (not checked).
- Location is missing for 190 stored rows and salary for 217 (arithmetic from the table; cause not checked).
- `verify_site.py` asks for description at 90%. The measured 100% meets it.

# 23. Policy organisations (built 25 Nov 2026; dashboard added by install_handoff.py)

Marks: **Tested** = run or measured (date given). **From code** = read in the script, not run. **Not tested** = neither.

## 23.1 Identity and access
| | |
| --- | --- |
| What | Think tanks, policy institutes, research foundations and policy-minded charities (UK and Brussels) |
| Type | Each organisation's applicant-tracking feed, else its careers page. The readers are in `policy_orgs/feeds.py` |
| Auth | None. Sites that block plain requests are marked `chrome_only` and need your own Chrome on port 9235 (`--chrome`) |
| Scripts | `policy_orgs/policy_orgs.py` (the list `ORGS`), `policy_orgs/runner.py` (shared loop), `policy_orgs/feeds.py` |
| Stored in | `policy_orgs/policy_orgs.sqlite` (tables `jobs`, `org_runs`, `job_order`), `policy_orgs_jobs.csv` |
- `feeds.py` was not shown to the author of this section. Its request URLs are not described. The handover lists its readers: Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Teamtailor, Personio, BambooHR, Pinpoint, Workday, SuccessFactors, iCIMS, plain careers page (with optional headless rendering).

## 23.2 Field map (from `runner.to_row`)
| Column | Source | Mark |
| --- | --- | --- |
| job_id | `<org key>:<feed id>`; the key is the name in lower case with other characters turned into `-` | From code |
| company | the job's company, else the organisation's, else its name | From code |
| location | the job's, else the organisation's, else `_unknown_` | From code |
| title, salary, description, dates, URLs | the reader's fields `title`, `salary`, `description`, `posted`, `closing`, `url`, `apply_url` | From code |
| raw_record | `{org, platform, slug, item}` | From code |
- Rows with a value on 29 Nov 2026 (**Tested**), of 137: company 137; location 132; description 119; posted_date 67; apply_url 30; salary 28; closing_date 26. Live list: 130.
- Stored rows exceed the live list because later small test runs added rows.
- job_url coverage was not measured.

## 23.3 Flags and behaviour
- Flags: `--limit`, `--delay` (minimum 1.0; less is an error), `--org` (repeatable; name contains), `--list`, `--chrome [url]` (default `http://127.0.0.1:9235`), `--all`. There is no `--force` and no `--only` (**From code**).
- Without `--chrome`, `chrome_only` organisations are skipped. With `--org` they are tried anyway (**From code**).
- Full run = no `--org` and no `--limit`. The live list is replaced only if nothing failed and nothing was blocked. Otherwise only the organisations that were read are replaced.
- Last lines: `N jobs listed across M organisations`, then `Summary:`.
- Exit codes: 0 ok; 1 if any organisation failed or was blocked; 2 if all were blocked. Exit 1 happens on every full run today.

## 23.4 The dashboard
- `finder_policy_orgs`, port 8530, a copy of `finder_public_bodies`. **Not tested.**
- The tick list is read from the text of `policy_orgs.py` (calls of `O("name", ...)` and dicts with `name` and `platform`), never imported. The count can differ from `--list`.
- Ticked names become `--org <name>` (repeatable). "Everything again" runs the same command. `TOTAL_RE` matches `N jobs listed across M organisations`.
- Because of exit code 1, this copy also writes `last_full_run.json` on exit 1 when the run was full and a total was printed. The log says so.
- A ticked `chrome_only` organisation will probably be reported blocked: the dashboard does not open Chrome 9235.

## 23.5 Verified
| What | Result | Mark |
| --- | --- | --- |
| Full run | 92 organisations read, 130 jobs listed, 3 min 14 s | Tested 25 Nov 2026 |
| Failed (9) | Royal Society, Centre for Cities, Centre for European Reform, Learning and Work Institute, Social Mobility Foundation, Royal Statistical Society, Royal Economic Society, ODI Global, ClientEarth | Tested 25 Nov 2026 |
| Blocked (2) | British Academy, Centre for Net Zero | Tested 25 Nov 2026 |
| Stored | 137 | Tested 29 Nov 2026 |
| List today | 100 organisations written with `O(...)`, 14 of them `chrome_only` (counted 29 Nov 2026) | Tested |
| `--chrome`, dashboard, `verify_site.py` | not run | Not tested |

## 23.6 Open / not done
- The numbers do not add up: 100 organisations today, 92 read on 25 Nov. The handover says about 105 organisations and 15 `chrome_only`. The cause was not checked; the list may have been edited after the run.
- Royal Society (Occupop) gives 0 jobs: not solved. The Chatham House Workable feed gave 0.
- `verify_site.py` asks for description at 90%. Measured 119 of 137 is 86.9%, so this check fails on today's data.
- The `chrome_only` organisations were never read in a run recorded here.

# 24. International bodies (built 25 Nov 2026; dashboard added by install_handoff.py)

Marks: **Tested** = run or measured (date given). **From code** = read in the script, not run. **Not tested** = neither.

## 24.1 Identity and access
| | |
| --- | --- |
| What | International and EU bodies. Jobs can be anywhere; the location column says where |
| Type | One reader per body (`BODIES` in `intl_orgs/intl_orgs.py`), on the shared loop `policy_orgs/runner.py` and `feeds.py` |
| Auth | None. Three bodies are `chrome_only`: OECD, European Investment Bank, Council of the EU (**From code**) |
| Stored in | `intl_orgs/intl_orgs.sqlite` (tables `jobs`, `org_runs`, `job_order`), `intl_orgs_jobs.csv` |

## 24.2 The 16 entries and how each is read (from the script's description)
| Body | Reader | Mark |
| --- | --- | --- |
| United Nations (UN Careers) | careers.un.org JSON search service | Tested 25 Nov 2026 |
| UNDP | Oracle Recruiting Cloud, `estm.fa.em2.oraclecloud.com`, site CX_1 | Tested: failed |
| UNICEF | `jobs.unicef.org` result pages (HTML) | Not tested |
| World Bank Group | Cornerstone site, headless browser | Not tested |
| IMF | Workday `imf/wd5/IMF` | Not tested |
| EBRD | SuccessFactors, `jobs.ebrd.com` | Not tested |
| Council of Europe, ECB | Avature sites | Not tested |
| OSCE | `vacancies.osce.org`, headless browser | Not tested |
| NATO | Taleo, headless browser, selectors guessed (handover) | Not tested |
| EPSO | tables on `selection.eu-careers.europa.eu` plus traineeship pages | Not tested |
| European Parliament (2 entries) | Gestmax sites `ep-stages.gestmax.eu`, `apply4ep.gestmax.eu` | Not tested |
| OECD, EIB, Council of the EU | careers pages, `chrome_only` | Not tested |
- The reader code (`feeds.py` and the custom readers) was not shown to the author. Exact request URLs are not described.
- Probe counts from the handover (single looks, not runs): UNDP 120, World Bank 88, IMF 19, EBRD 43, Council of Europe 8, ECB 13, European Parliament traineeships 0.

## 24.3 Field map
- The same as section 23.2 (`runner.to_row`, **From code**): job_id `<org key>:<id>`, company, location, salary, description, dates, URLs, raw_record.
- Rows with a value on 29 Nov 2026 (**Tested**), of 3 stored: company, location, description, posted_date, closing_date 3 each; salary 0; apply_url 0. Live list: 0.

## 24.4 Flags and behaviour
- Flags are those of section 23.3: `--limit`, `--delay` (minimum 1.0), `--org` (repeatable), `--list`, `--chrome`, `--all`. No `--force`, no `--only`.
- A `--limit` test also stops the readers from opening detail pages after the limit (handover note, class `Known`).
- No full run was ever done, so the live list is empty.
- The UNDP test took 30 minutes and saved nothing: connection error after many retries (**Tested** 25 Nov 2026). A single direct request had worked before (113 jobs, about 5 s per request). Test again later.

## 24.5 The dashboard
- `finder_intl_orgs`, port 8531, a copy of `finder_public_bodies`. **Not tested.**
- Tick list read from the text of `intl_orgs.py` (calls of `O("name", ...)`), never imported. It should show 16 names (**Not tested**).
- Ticked names become `--org <name>`. A full run is nothing ticked and no limit. As in section 23.4, exit code 1 on a full run is also recorded.
- Chrome-only bodies are skipped by the dashboard run.

## 24.6 Verified
| What | Result | Mark |
| --- | --- | --- |
| United Nations | 434 listed; 3 saved in a test | Tested 25 Nov 2026 |
| UNDP | failed, connection error after retries | Tested 25 Nov 2026 |
| All other bodies | not run | Not tested |
| Full run, dashboard, `verify_site.py` | none | Not tested |
| Stored rows | 3 | Tested 29 Nov 2026 |

## 24.7 Open / not done
- Test every other body one by one: UNICEF, World Bank, IMF, EBRD, Council of Europe, ECB, OSCE, NATO, EPSO, European Parliament.
- The handover stopped because the disk was down to 3.0 GB free. The cause was not found (the two folders hold under 2 MB).
- `verify_site.py` coverage figures mean little with 3 rows.
- Not built (handover): EuroBrussels, 80,000 Hours, EURAXESS. Blocked by Cloudflare: Impactpool, UNjobs, Devex, Third Sector, PRWeek.
