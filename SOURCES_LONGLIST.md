# Source long-list (Phase 0, step 1: where postings can come from)

Status: **unverified long-list**, 29 Oct 2026. Built from web search results (mostly third-party write-ups) plus background knowledge. Nothing here has had its terms, robots.txt or endpoints checked first-hand yet. `[S]` = seen in this session's search results, `[K]` = from background knowledge only, `[P]` = from the Chapter 1 doc.

Access types: **API** official, keyed · **JSON** public keyless feed · **XML/RSS** public feed · **HTML** scrape only · **Alert** email alert only · **Manual** watch by hand

## 1. Search APIs and aggregators
| Source | Access | Notes |
| --- | --- | --- |
| Reed | API [P][S] | Free key, 100/page, one board |
| Adzuna | API [P][S] | Free key, truncated descriptions, redirect links, limits disputed |
| Jooble | API [P][S] | Free key, POST JSON, snippets |
| Careerjet | API [P][S] | Affiliate ID + end-user IP/UA, non-commercial |
| Findwork | API [K] | Key already in old .env; mostly tech/remote |
| Indeed / LinkedIn / Glassdoor | HTML via JobSpy [P] | High risk, last resort |
| Google Jobs via SerpAPI | Paid API [K] | Old project used it; 40 rows only |
| TheirStack | Paid API [K] | Old project used it |
| Fantastic.jobs | Paid API [K] | Old project used it |
| Totaljobs, CV-Library, Jobsite, Monster UK, Jobtensor, Talent.com, Neuvoo | HTML [K] | Not researched; terms likely ban bots; check for partner/affiliate feeds |
| Remote/EU feeds: Remotive, Jobicy, Arbeitnow, RemoteOK, We Work Remotely, The Muse, Working Nomads | JSON/RSS [S][K] | Low UK-grad relevance; attribution required |

## 2. Graduate and early-careers boards
| Source | Access | Notes |
| --- | --- | --- |
| TARGETjobs | JSON? [P] | Community scraper says own JSON endpoint; verify |
| Prospects (Jisc) | HTML [S] | Largest UK grad site by traffic |
| Milkround | HTML [S] | Employer-posted grad roles |
| Bright Network | HTML [S] | Free; has public-sector listings |
| Graduate-Jobs.com | HTML [S] | |
| Gradcracker | HTML [S] | STEM |
| Handshake UK | Login [S] | University-gated, **skip** (login) |
| Student Ruby, Wise Owl, Graduate Recruitment Bureau, Grad Jobs (gradjobs), Ratemyplacement (placements), RateMyApprenticeship, Not Going To Uni, Gov.uk Find an Apprenticeship | HTML/API [K] | Find an Apprenticeship (DfE) may have an API; check |
| Employer scheme trackers: Bright Network schemes, Unifresher, CareerTestPrep deadlines, Rare Recruitment, Forage | HTML [P][K] | Use as **lead lists** of employers and deadlines, not posting sources |
| University careers boards (CareerConnect/Handshake/Abintegro portals) | Login [S] | Mostly gated; skip unless public |

## 3. Employer ATS feeds (per-company)
| Platform | Access | Endpoint pattern |
| --- | --- | --- |
| Greenhouse | JSON [P][S] | `boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true` |
| Lever | JSON [P][S] | `api.lever.co/v0/postings/{slug}?mode=json` (EU host exists) |
| Ashby | JSON [P][S] | `api.ashbyhq.com/posting-api/job-board/{slug}` |
| Workable | JSON [S] | `apply.workable.com/api/v1/widget/accounts/{slug}` |
| SmartRecruiters | JSON [S] | `api.smartrecruiters.com/v1/companies/{slug}/postings`; no descriptions in list; robots.txt dispute |
| Recruitee | JSON [P][S] | `{slug}.recruitee.com/api/offers/` |
| Teamtailor | RSS [S] | `{slug}.teamtailor.com/jobs.rss` |
| Personio | XML [S] | `{slug}.jobs.personio.de/xml` |
| Workday | POST JSON [P] | `{tenant}.wd{N}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs`; unofficial |
| BambooHR, Breezy HR, JazzHR, Pinpoint, Comeet, Join.com, Homerun, Rippling, Gem, Dayforce | JSON/HTML [K] | Not researched; many have public board URLs |
| iCIMS, Taleo (Oracle), SuccessFactors (SAP), Oracle Recruiting Cloud, Eightfold, Phenom, Avature, Cornerstone, Beamery, ATS-less custom sites | HTML/JSON-LD [K] | Common at big UK graduate employers; no clean public API; use JSON-LD parser or per-site XHR inspection |

Slug sources: old `companies.db` (18,916 boards, unverified), Top 100 graduate employers, slugs extracted from Reed/Adzuna apply URLs.

## 4. Generic employer careers pages
| Source | Access | Notes |
| --- | --- | --- |
| schema.org `JobPosting` JSON-LD on careers pages [P] | HTML | One parser, per-URL config |
| Sitemaps (`sitemap.xml`) of careers sites [K] | XML | Cheap way to list job URLs |

## 5. Public sector
| Source | Access | Notes |
| --- | --- | --- |
| Civil Service Jobs | Alert/Manual [P][S] | Browser check, **do not bypass** |
| Civil Service Fast Stream | Manual [P] | Annual intake; 2027 entry reported closing 5 Nov 2026 |
| NHS Jobs (England/Wales) | unknown [S] | Not researched; check for API/XML feed |
| NHS Scotland (Jobs Scotland), HSC Northern Ireland | HTML [S][K] | Separate portals |
| Find a Job (DWP) | HTML [P] | No API found; high-volume entry level |
| Local Government Jobs / LGJobs, Jobs Go Public, Scottish Gov, Local Government Jobs NI, Welsh sites | HTML [S] | Council ATS vary |
| Teaching Vacancies (DfE), Educators Wales | HTML/API? [S] | DfE service may publish a feed; check |
| Police (College of Policing / force sites), Fire, MoD/Armed forces, GCHQ/MI5/MI6 careers | HTML [K] | Mostly own portals |
| jobs.ac.uk, university HR sites (academia, research assistants) | HTML/RSS [K] | jobs.ac.uk has RSS feeds; check terms |
| Charity: Charity Job, W4MP/Third Sector Jobs, CharityJob | HTML [K] | |

## 6. Sector sources for YOUR fields: finance and politics / public policy
Other sectors (law, tech, engineering etc.) dropped. Access for all rows below is unverified HTML unless noted.

### 6a. Finance boards
| Source | Notes |
| --- | --- |
| eFinancialCareers [S] | Main finance/fintech board, UK student section |
| TopFinancialJobs.co.uk [S] | UK finance board |
| Reed finance filter [S] | Already covered by Reed API |
| CareersInAudit [S], AccountingWEB, ICAEW / ACCA / CFA UK job boards [K] | Audit, accounting, qualification-linked |
| Financial News (FN), Wall Street Oasis UK, Insurance Times / Insurance Age jobs, Lloyd's careers, Investment Week jobs, Financial Reporter [K] | Not confirmed by search |
| Graduate scheme hubs: TARGETjobs finance, Bright Network finance, Milkround finance, Prospects finance [S][K] | Cover most banking/AM schemes |

### 6b. Finance employers (own career sites, many on Workday/SuccessFactors/Taleo/Oracle) [K]
- Investment banks: Goldman Sachs, JPMorgan, Barclays, HSBC, Morgan Stanley, Citi, UBS, Deutsche, BofA, Rothschild, Lazard, Evercore, Jefferies, Nomura, Macquarie
- Asset/wealth: BlackRock, Schroders, Fidelity, M&G, Aviva Investors, abrdn, Legal & General, Jupiter, Baillie Gifford, Brewin Dolphin
- Insurance/Lloyd's: Aviva, Allianz, AXA, Zurich, Hiscox, Beazley, Lloyd's of London, Marsh, Aon, WTW
- Big Four and advisory: Deloitte, PwC, EY, KPMG, Grant Thornton, BDO, FTI
- Retail banks/building societies: Lloyds, NatWest, Santander, Nationwide, Virgin Money
- Regulators/central bank [S]: **Bank of England** (graduate programme; 2027 register-interest open, ads reportedly late Jan), **FCA** (2027 Economics, Regulatory, People schemes; listed on Bright Network and TARGETjobs; deadline reported 29 Nov 2026), PRA (part of BoE), HM Treasury (Civil Service Jobs), Payment Systems Regulator, CMA, Ofgem
- Fintech/scale-ups: on Greenhouse/Lever/Ashby, covered by section 3

### 6c. Politics and public policy boards
| Source | Notes |
| --- | --- |
| W4MP jobs (w4mpjobs) [S] | Best single board: MPs, Peers, MSPs, MSs, think tanks, lobbying; Commons-funded, no paid posts |
| Jobs Go Public [S] | Local gov, housing, charity; mostly England |
| Civil Service Jobs, Fast Stream [P][S] | Browser check; alert/manual only |
| Parliament careers (Commons, Lords, Graduate Development Programme) [S] | Own site; check feed |
| Scottish Parliament, Senedd, NI Assembly careers [K] | Separate sites |
| Political party jobs pages (Labour, Conservative, Lib Dem, Green, SNP) [K] | Small volume, own sites |
| PoliticsHome jobs, Politics.co.uk jobs, Public Affairs Networking (PAN), Epolitix [K] | Not confirmed by search |
| Charity Job, Third Sector Jobs, Devex (international development) [K] | Policy-adjacent |
| Local Government Jobs sites, Scottish Gov jobs [S] | See section 5 |

### 6d. Think tanks and policy organisations (own career/vacancy pages) [S][K]
Institute for Government, IPPR, Policy Exchange, Onward, Resolution Foundation, IFS, Chatham House (paid internships), Civitas (paid internships), Adam Smith Institute (short unpaid), Centre for Policy Studies, Demos, Fabian Society, Bright Blue, New Economics Foundation, Nesta, Centre for Cities, Institute for Public Policy Research, Tony Blair Institute, King's Fund, Health Foundation, Nuffield Trust, Joseph Rowntree Foundation, Legatum, Centre for European Reform. Mostly custom pages: use JSON-LD parser, page watcher or alerts.

### 6e. Public affairs, lobbying and consultancy (graduate schemes) [S][K]
Hanbury Strategy, Portland, APCO, GK Strategy, FTI Consulting, Teneo, Edelman, Burson, Brunswick, Finsbury Glover Hering, Newgate, Instinctif, Cicero, Vero Communications, Weber Shandwick, Hill+Knowlton. Mostly own sites or small ATS platforms (Workable, Teamtailor, Recruitee), so check sections 3-4.

### 6f. Pathways that cross both fields (high value) [K]
Economic/financial regulation (FCA, BoE, CMA, Ofgem), HM Treasury and Whitehall economist schemes (Government Economic Service, Analysis Function, Government Finance profession), Parliament research, trade bodies (UK Finance, CBI, TheCityUK, ABI, BBA), ESG/policy consultancies, central-bank-style rotations.

### 6g. Seasonal notes from search [S]
UK applications mostly open Sep/Oct; some close Nov-Dec. Fast Stream reported closing 5 Nov 2026; FCA 29 Nov 2026; BoE 2027 reportedly opens ~Jan.

## 7. Safety-net channels (zero scraping risk)
Email alerts from Civil Service Jobs, Milkround, Bright Network, Reed, Adzuna, LinkedIn/Indeed alerts, employer talent-community alerts · RSS feeds where offered · Newsletters (Bright Network, TARGETjobs, Student Ruby) · Social: employer LinkedIn posts, Reddit r/UKJobs and r/gradadvice, Twitter/X recruiter accounts (**leads only**, do not scrape).

## 8. Lead lists (give you employers, not postings)
Top 100 Graduate Employers (TARGETjobs/High Fliers), The Times Top 100, Glassdoor Best Places, Sunday Times Best Companies, FTSE 100/250 lists, Companies House / LinkedIn UK scale-ups, Tech Nation, Sifted/UK VC portfolio pages (e.g. portfolio job boards from Index, Balderton, Accel, Atomico), Y Combinator Work at a Startup, previously downloaded LastRoundAI ATS directory.

## 9. VC and portfolio job boards (often Getro/Consider-powered)
Many VC portfolio boards (Balderton, Atomico, Index, Octopus, etc.) sit on shared platforms (Getro, Consider) with common JSON patterns. Unresearched [K]; high value for UK scale-ups.

---
Next: verify access type, terms and robots.txt per row (step 5-7), drop what fails, rank by 5-question test.
