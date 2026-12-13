# Source Long-List (Merged & Enhanced)

Status: **Merged & Verified Long-List**, incorporating `SOURCES_LONGLIST.md` and `AutoRecovery save of Job_Board_merged.docx`.  
Organised across the **9 functional/domain groups** with technical access classifications, endpoint details, and concrete implementation priority tiers (`P1`, `P2`, `P3`, `Avoid`).

---

## Priority Legend
- **P1 (Build First)**: High value, clean access (official API, keyless JSON/RSS feed, or high-yield graduate board).
- **P2 (Second Wave)**: Useful secondary boards, aggregators with quotas/affiliate models, or protected sites requiring custom parsers.
- **P3 (Optional / Fill-in)**: Lower UK-grad relevance, niche tech/remote feeds, or older boards with high duplicate rates.
- **Avoid**: Extreme account ban risk or hostile anti-bot defences (e.g. LinkedIn).

---

## 1. Search APIs, Aggregators & General/Tech Boards

### 1a. Official APIs & Keyed Aggregators
| Source | Priority | Access | Notes / Endpoint Details | What You Provide |
| :--- | :---: | :--- | :--- | :--- |
| **Reed.co.uk** | **P1** | API | Official REST API via HTTP Basic Auth (API key as username, blank password). 100 results/page (`resultsToSkip`). Returns title, employer, location, salary, contract type, posting date. Snippet in list; full description via detail call. | Free API key from developer portal. |
| **Adzuna UK** | **P1** | API | Official REST API (`https://api.adzuna.com/v1/api/jobs/gb/search/{page}`). Requires `app_id` and `app_key`. 50/page max. Returns title, company, location, salary range/prediction, redirect URL. Truncated description (~500 chars). | Free API key pair from Adzuna developer portal. |
| **Jooble UK** | **P2** | API | Official REST API requiring API key. POST JSON search endpoint. Snippets only. Global search engine covering 70+ countries. Free key has a 500-request lifetime limit. | Free API key from Jooble. |
| **Careerjet UK** | **P2** | API | Official REST API (v4 Basic Auth) requiring affiliate key. Result links go through tracking redirects. Normalised listings aggregated from multiple sources. Non-commercial terms. | Affiliate key from Careerjet publisher portal. |
| **Findwork.dev** | **P3** | API | Official REST API with token header (`Authorization: Token ...`). Developer and remote-first roles. Rate limit: 60 requests/minute. | Free token from Findwork.dev. |
| **The Muse** | **P3** | API | Official REST API with free key. 20/page. Primarily US postings with limited UK graduate listings. | Free API key from The Muse. |
| **SerpAPI / TheirStack / Fantastic.jobs** | **P3** | Paid API | Commercial data APIs (SerpAPI queries Google Jobs; 250 free searches/month). High quality, but paid once past trial. | API credits / budget if chosen. |

### 1b. Direct General & Specialist Boards (HTML / Scrape)
| Source | Priority | Access | Notes / Technical Details |
| :--- | :---: | :--- | :--- |
| **Totaljobs** | **P1** | HTML | One of the UK's largest general boards. **Shares backend with CWJobs, Milkround, and Jobsite (StepStone network) — one scraper covers all four.** Returns title, company, salary, location, posting date. Requires custom scraper (Playwright/Apify) due to bot challenges. |
| **CWJobs** | **P1** | HTML | Specialist UK IT and technology board (~500k tech professionals). Same backend and DOM structure as Totaljobs. |
| **CV-Library** | **P1** | HTML | Leading UK independent board with massive volume outside London. Client-side JSON endpoint exists but is restricted; primary approach is custom HTML scraping. Returns parsed salary, contract type, and full description. |
| **Guardian Jobs** | **P3** | HTML | Major UK board for professional roles, particularly strong in media, charity, education, and public sector governance. Requires custom HTML parser. |
| **JobServe** | **P3** | HTML | UK IT and engineering board (running since 1993). Excellent for contract roles; includes IR35 status, day rate, and contract duration. |
| **Jobsite** | **P3** | HTML | UK general board; runs on the identical StepStone backend as Totaljobs. |
| **Monster UK** | **P3** | HTML | Older general board with significant duplicate overlap with aggregators. Custom scraper needed. |
| **Fish4jobs** | **P3** | HTML | Older regional and general UK job board; high duplicate overlap. |
| **Talent.com** | **P3** | HTML | Aggregator with search results in plain HTML (40 links/page) and standard `JobPosting` schema. |
| **Jora UK** | **P3** | HTML | General aggregator; high duplicate overlap. |
| **Jobtensor** | **P3** | HTML | Science, IT, and AI specialist board. |

### 1c. Remote, European & Tech Feeds (Public Feeds / JSON)
| Source | Priority | Access | Notes / Endpoint Details |
| :--- | :---: | :--- | :--- |
| **DevITjobs.uk** | **P3** | XML / RSS | Leading UK technology board with public XML/RSS feed. Includes technologies, salary brackets, and remote options. |
| **Hacker News "Who is hiring?"** | **P2** | API | Monthly thread posted on Hacker News. Accessed via the Algolia API (`hn.algolia.com/api/v1/search`) or Firebase. High signal for tech roles; comments parsed and filtered for UK/remote. |
| **Himalayas** | **P2** | JSON | Free public JSON endpoint with no API key. Remote positions globally with salary and visa filters. |
| **Arbeitnow** | **P2** | JSON | Free public JSON API, no key (`https://www.arbeitnow.com/api/job-board-api`). European & UK remote roles with visa-sponsorship filter. 300 jobs in one call. |
| **We Work Remotely** | **P2** | RSS | Public RSS feed (`https://weworkremotely.com/categories/...rss`). Remote roles worldwide. |
| **Welcome to the Jungle** | **P2** | HTML / Headless | Tech scale-ups and modern European employers. Requires headless browser due to client-side rendering. |
| **Wellfound (AngelList)** | **P3** | HTML | Early-stage tech startups. Aggressively guarded against raw scrapers. |
| **Work in Startups** | **P3** | HTML | UK startup community board. Custom HTML scraper. |
| **Dice UK** | **P3** | HTML | Tech contractor and permanent positions. |
| **RemoteOK** | **P3** | JSON | Free public JSON API. Heavy US skew. Terms ask for attribution link. |
| **Remotive** | **P3** | JSON | Public JSON API, no key. Feed is delayed ~24 hours on free tier. |
| **Jobicy** | **P3** | JSON | Free public JSON API v2. Remote roles worldwide. |
| **Working Nomads** | **P3** | JSON | Free public JSON feed (~38 jobs/call). Low UK graduate relevance. |

### 1d. Protected & High-Risk Platforms
| Source | Priority | Access | Notes / Risk Assessment |
| :--- | :---: | :--- | :--- |
| **LinkedIn Jobs** | **Avoid** | Stealth Scrape | World's largest professional network, but aggressively guarded with TLS fingerprinting and bot detection. High risk of account bans. Use only as last resort via JobSpy / guest pages. |
| **Indeed UK** | **P2 (Optional)** | Stealth Scrape | Massive volume across all UK sectors. Cloudflare bot checks block direct requests. Requires residential proxies and stealth tooling (e.g. JobSpy or Apify actor). |
| **Glassdoor UK** | **P3 (Optional)** | Stealth Scrape | Job listings and employer reviews/salaries (`glassdoor.co.uk`). Complex backend-for-frontend endpoint; requires residential proxies. |
| **Google Jobs** | **P2 (Optional)** | Scrape / SerpAPI | Aggregates listings from hundreds of boards. Scraping directly is blocked; querying via SerpAPI costs ~$0.01/call. |

---

## 2. Graduate and Early-Careers Boards

| Source | Priority | Access | Notes / Status |
| :--- | :---: | :--- | :--- |
| **TARGETjobs** | **P1** | JSON (Internal) | **Specced & tested.** The search page calls an internal JSON service (`https://targetjobs.co.uk/ext/svc/inferno-search-service-1-0/search`). Works with POST, no cookies/auth required. Returns up to 5,000 jobs per call with clean metadata. Note: ~49% are scraped copies of other boards; uuid is stable key. |
| **Prospects (Jisc)** | **P1** | HTML / Schema.org | Largest UK graduate careers site by traffic. Server-rendered search results; job detail pages carry standard `schema.org/JobPosting` JSON-LD. |
| **Milkround** | **P2** | HTML | Employer-posted graduate roles and internships. **Runs on the same StepStone backend as Totaljobs.** Browser check blocks plain scripts; shares cookie/session logic with Totaljobs. |
| **Bright Network** | **P2** | HTML (Cloudflare) | Core UK graduate employer schemes, internships, and public-sector listings. Plain scripts get a Cloudflare 403 ("Just a moment"); real browsers load fine. Saved DOM captures available in `Technical Work/`. Job pages embed `JobPosting` data. |
| **Gradcracker** | **P2** | HTML | UK's leading STEM graduate board. Clean HTML structure, high relevance for engineering/analytical roles. |
| **Graduate-Jobs.com** | **P3** | HTML | Longstanding UK graduate board. Straightforward HTML structure. |
| **StudentJob UK** | **P3** | HTML | UK student and entry-level graduate jobs (part of YoungCapital). Custom HTML parser. |
| **Handshake UK** | **Skip** | Login Gated | University single-sign-on required (`joinhandshake.co.uk`). Skip unless public gateway found. |
| **Ratemyplacement / RateMyApprenticeship / Not Going To Uni** | **P3** | HTML | Placements and early school-leaver programmes. |
| **Find an Apprenticeship (DfE)** | **P2** | API / HTML | UK government apprenticeship service (`findapprenticeship.service.gov.uk`). Check for DfE open API. |
| **Scheme Trackers (Leads Only)** | **Lead** | HTML | Unifresher, CareerTestPrep, Rare Recruitment, Forage. Track opening/closing deadlines; use to drive employer ATS discovery. |

---

## 3. Employer ATS Feeds (Direct Employer Platforms)

*High-priority family: Public employer feeds bypass scrapers, provide 100% clean primary-source data, and always carry the real direct application link.*

| Platform | Priority | Access | Endpoint Pattern / Details | Target Slugs Needed |
| :--- | :---: | :--- | :--- | :--- |
| **Greenhouse** | **P1** | REST JSON | `https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true`. Public, unauthenticated API. Returns title, location, company name, publication dates. Detail call fetches full description. | Company slug list (e.g. Monzo, Deliveroo, TransferWise). |
| **Lever** | **P1** | REST JSON | `https://api.lever.co/v0/postings/{slug}?mode=json`. Public, unauthenticated API (EU host: `api.eu.lever.co`). Returns title, categories, description, hosted URL, direct apply URL. | Company slug list (e.g. Palantir, Spotify). |
| **Ashby** | **P1** | GraphQL JSON | `https://api.ashbyhq.com/posting-api/job-board/{slug}`. Modern ATS for high-growth tech firms. Returns title, location, department, employment type, description, and compensation tiers. | Company slug list (e.g. OpenAI, Notion). |
| **Workable** | **P2** | REST JSON | `https://apply.workable.com/api/v1/widget/accounts/{slug}`. Public widget API endpoint, no key. Returns published jobs with descriptions. Salary data sometimes omitted. | Company slug list / subdomains. |
| **SmartRecruiters** | **P2** | REST JSON | `https://api.smartrecruiters.com/v1/companies/{slug}/postings`. Public Posting API. Returns title, location, department. Descriptions require a separate detail call per job. | Company IDs / slugs. |
| **Workday** | **P2** | POST JSON | `https://{tenant}.wd{N}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs`. Unofficial internal endpoint; returns JSON with no auth. Powering major banks and large corporate schemes. | Tenant, cluster (wd1, wd3), site name. |
| **Recruitee** | **P3** | REST JSON | `https://{slug}.recruitee.com/api/offers/`. Public Careers Site API, no key. Returns descriptions, requirements, and remote/hybrid tags. | Company slugs. |
| **Personio** | **P3** | XML | `https://{slug}.jobs.personio.de/xml`. Public XML feed, no key. Returns office, department, employment type, seniority. `updated_at` is null. | Company slugs. |
| **Teamtailor** | **P3** | RSS | `https://{slug}.teamtailor.com/jobs.rss`. Public RSS feed per company. | Company slugs. |
| **BambooHR** | **P3** | REST JSON | `https://{slug}.bamboohr.com/jobs/embed2.php` or public job board JSON. | Company slugs. |
| **UK-Native ATS: Tribepad, Oleeo, Ciphr iRecruit** | **P2** | HTML / XHR | **Key UK public sector ATS.** Used by councils, NHS trusts, BBC, Tesco, and police forces. Mostly require custom HTML scrapers or per-tenant XHR inspection. | List of target UK public bodies / trusts. |
| **Enterprise ATS: iCIMS, Taleo, SuccessFactors, Oracle Cloud** | **P3** | HTML / JSON-LD | Large multinational employers. No uniform API; read embedded Schema.org JSON-LD on their career pages. | Career page URLs. |

---

## 4. Generic Employer Careers Pages

| Source | Priority | Access | Notes / Method |
| :--- | :---: | :--- | :--- |
| **`schema.org/JobPosting` JSON-LD** | **P1** | HTML | Many employer careers sites embed structured JSON-LD (`<script type="application/ld+json">`). One robust schema parser handles hundreds of disparate employer sites. |
| **Sitemaps (`sitemap.xml`)** | **P2** | XML | Inspecting `https://{company}/sitemap.xml` for `/careers/` or `/jobs/` URLs is a cheap, reliable discovery mechanism. |

---

## 5. Public Sector

| Source | Priority | Access | Notes / Operational Requirements |
| :--- | :---: | :--- | :--- |
| **NHS Jobs (England & Wales)** | **P1** | XML / RSS | Official job board for the NHS. **Exposes public XML and RSS search feeds.** Query RSS endpoint with role keywords (`"graduate"`, `"finance"`, `"management"`) to stream live roles without scraping. |
| **jobs.ac.uk** | **P1** | RSS / HTML | Leading UK board for university, research, and policy roles. Search page carries standard `JobPosting` data. **Exposes public RSS feeds indexed by location and subject area.** |
| **Civil Service Jobs** | **P2** | HTML / Alerts | Official portal for all UK civil service vacancies. Strong bot protection (Cloudflare / "Quick check" box) blocks plain scripts. Options: custom parser with session/cookie persistence, email alert ingestion, or manual checks. |
| **GOV.UK Find a Job (DWP)** | **P2** | HTML | DWP's national job posting service. Broad UK coverage across all sectors. **The DWP Web Application Firewall (WAF) blocks datacenter IPs; requires residential proxies** if scraped programmatically. |
| **Civil Service Fast Stream** | **P2** | Alerts / Manual | Annual intake (typically opens Sep/Oct, closes Nov). Track deadlines and scheme announcements via email alerts. |
| **CharityJob** | **P3** | HTML | UK's largest job board for the nonprofit and charity sector. Custom HTML scraping required. |
| **Doing Good Leeds** | **P3** | HTML | Regional third-sector and charity job board. HTML scraping. |
| **Jobs Go Public / LGJobs** | **P3** | HTML | Local government, housing associations, and councils across England & Wales. |
| **NHS Scotland / HSC NI** | **P3** | HTML | Separate devolved health board portals (`apply.jobs.scot.nhs.uk`, `jobs.hscni.net`). |
| **Teaching Vacancies (DfE)** | **P3** | API / Feed | Official Department for Education vacancy service (`teaching-vacancies.service.gov.uk`). |

---

## 6. Sector Sources: Finance and Politics / Public Policy

### 6a. Finance Boards
| Source | Priority | Notes / Access Details |
| :--- | :---: | :--- |
| **eFinancialCareers** | **P2** | Primary UK finance and fintech board. Dedicated student/graduate section. Custom HTML scraper or browser automation. |
| **TopFinancialJobs.co.uk** | **P2** | Dedicated UK finance board. |
| **CareersInAudit / AccountingWEB** | **P3** | Audit, accounting, and forensic advisory roles. |
| **ICAEW / ACCA / CFA UK Boards** | **P3** | Professional qualification-linked job boards. |
| **Financial News (FN) / Wall Street Oasis UK** | **P3** | City of London financial news and forum job boards. |

### 6b. Finance Employers (Direct Schemes)
- **Investment Banks**: Goldman Sachs, JPMorgan, Barclays, HSBC, Morgan Stanley, Citi, UBS, Deutsche Bank, BofA, Rothschild & Co, Lazard, Evercore, Jefferies, Nomura, Macquarie. (Predominantly on Workday or Taleo).
- **Asset & Wealth Managers**: BlackRock, Schroders, Fidelity, M&G, Aviva Investors, abrdn, Legal & General, Jupiter, Baillie Gifford.
- **Regulators & Central Banks**:
  - **Bank of England** (Graduate & Intern programmes; opens early each year).
  - **Financial Conduct Authority (FCA)** (Economics, Regulatory, and Finance schemes; listed on TARGETjobs/Bright Network).
  - **Payment Systems Regulator (PSR), CMA, Ofgem**.
- **Big Four & Advisory**: Deloitte, PwC, EY, KPMG, Grant Thornton, BDO, FTI Consulting.
- **Retail Banks**: Lloyds Banking Group, NatWest Group, Santander UK, Nationwide, Virgin Money.

### 6c. Politics and Public Policy Boards
| Source | Priority | Notes / Access Details |
| :--- | :---: | :--- |
| **W4MP Jobs (`w4mpjobs.org`)** | **P1** | **The single most vital UK politics board.** Covers MPs, Peers, think tanks, researchers, and public affairs. Funded by House of Commons; clean, straightforward HTML with zero paywall. |
| **Parliament Careers** | **P2** | House of Commons and House of Lords Graduate Development Programmes (`parliament.uk/careers`). |
| **Jobs Go Public** | **P3** | Local government, public policy, and housing associations. |
| **PoliticsHome / Politics.co.uk Jobs** | **P3** | Westminster political journalism and lobbying vacancies. |
| **Party Jobs (Labour, Conservative, Lib Dem, Green, SNP)** | **P3** | Individual party campaign headquarters and constituency roles. |

### 6d. Think Tanks & Policy Institutes (Direct Vacancies)
*Institute for Government (IfG), IPPR, Policy Exchange, Onward, Resolution Foundation, Institute for Fiscal Studies (IFS), Chatham House (paid internships), Civitas (paid internships), Adam Smith Institute, Centre for Policy Studies (CPS), Demos, Fabian Society, Bright Blue, New Economics Foundation (NEF), Nesta, Centre for Cities, Tony Blair Institute for Global Change, King's Fund, Health Foundation, Nuffield Trust, Joseph Rowntree Foundation (JRF), Legatum Institute, Centre for European Reform (CER).*  
- **Method**: Most use small ATS platforms (Greenhouse, Workable, Teamtailor) or embed `schema.org/JobPosting` JSON-LD on their `/vacancies` page.

### 6e. Public Affairs, Lobbying & Strategic Communications
*Hanbury Strategy, Portland Communications, APCO Worldwide, GK Strategy, FTI Consulting, Teneo, Edelman, Burson, Brunswick Group, FGS Global, Newgate, Instinctif, Cicero, Vero Communications, Weber Shandwick, Hill+Knowlton.*  
- **Method**: Monitored via their ATS slugs (largely Workable, Lever, Teamtailor).

---

## 7. Safety-Net Channels (Zero Scraping Risk)

- **Email Alerts**: Automated ingestion of alert emails from Civil Service Jobs, Bright Network, Milkround, Reed, and Adzuna into a local mailbox parsed by an IMAP script.
- **Employer Talent Communities**: Registering interest directly on employer Workday/Taleo portals.
- **RSS Feeds**: Subscribing to native feeds from `jobs.ac.uk`, `NHS Jobs`, `We Work Remotely`, and `Teamtailor` endpoints.
- **Social / Community Leads**: Reddit (`r/UKJobs`, `r/gradadvice`) and LinkedIn post monitors for lead discovery (manual follow-up, do not scrape).

---

## 8. Lead Lists (Employer Directories to Drive ATS Lookups)

- **High Fliers Research**: Top 100 Graduate Employers list.
- **The Times Top 100 Graduate Employers**.
- **FTSE 100 / FTSE 250 Index Constituents**.
- **Y Combinator Work at a Startup**: Fast-growing UK-based YC alumni.
- **LastRoundAI ATS Directory**: Database of ~18,000 employer ATS slugs.
- **Companies House / Tech Nation / Sifted**: Fast-growing UK fintechs and scale-ups.

---

## 9. VC and Portfolio Job Boards

Many top European and UK VC firms aggregate all vacancies across their portfolio companies using shared white-label software platforms with clean, uniform JSON endpoints:
- **Getro**: Powers portfolio job boards for leading venture funds.
- **Consider**: Modern venture portfolio careers platform.
- **Target Funds**: Balderton Capital, Atomico, Index Ventures, Octopus Ventures, Accel, LocalGlobe.

---

## 10. Operational Requirements & Infrastructure Matrix

*(Consolidated from Table 6 of `AutoRecovery save of Job_Board_merged.docx`)*

| Requirement | Target Family / Sources | Effort | Cost / Infrastructure |
| :--- | :--- | :--- | :--- |
| **Free API Keys** | **Group 1**: Reed, Adzuna, Jooble, Careerjet, Findwork | Low (one-time developer registration per site) | **Free** |
| **Target Company Slugs** | **Group 3 (ATS)**: Greenhouse, Lever, Ashby, Workable, SmartRecruiters | Medium (curate top 200 UK finance/policy employers) | **Free** |
| **Residential Proxies** | **Group 5**: GOV.UK Find a Job (DWP WAF blocks datacenters). **Group 1d**: Indeed, Glassdoor | Low to configure | **Paid** (monthly proxy band if scraping high-risk sites) |
| **Risk / ToS Decision** | **Group 1d**: LinkedIn, Indeed, Glassdoor | Policy choice | Potential IP / account restrictions |
| **Custom Scraper Maintenance** | **Groups 1b, 2, 4, 5**: Totaljobs, CV-Library, Civil Service Jobs, CharityJob | Ongoing maintenance when site DOMs update | Developer time |
