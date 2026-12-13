# Sources list: the 9 groups

Short version of `SOURCES_LONGLIST.md`: name, link, and a note where useful. **Links are from memory and have not been opened or checked.** Where I was not sure of a link, it is left blank. "Specced" means we have a section in `CONNECTOR_SPECS.md`.

## 1. Search APIs and aggregators
| Name | Link | Note |
| --- | --- | --- |
| Reed | https://www.reed.co.uk (API docs: https://www.reed.co.uk/developers) | Official API, free key. **Specced** |
| Adzuna | https://www.adzuna.co.uk (API: https://developer.adzuna.com) | Official API, free keys |
| Jooble | https://uk.jooble.org | API, free key |
| Careerjet | https://www.careerjet.co.uk | API, affiliate ID |
| Findwork | https://findwork.dev | API, mostly tech and remote |
| Indeed | https://uk.indeed.com | Scrape only, high risk |
| LinkedIn Jobs | https://www.linkedin.com/jobs | Scrape only, high risk |
| Glassdoor | https://www.glassdoor.co.uk | Scrape only, high risk |
| SerpAPI (Google Jobs) | https://serpapi.com | Paid API |
| TheirStack | https://theirstack.com | Paid API |
| Fantastic.jobs | https://fantastic.jobs | Paid API |
| Totaljobs | https://www.totaljobs.com | HTML, not researched |
| CV-Library | https://www.cv-library.co.uk | HTML, not researched |
| Monster UK | https://www.monster.co.uk | HTML, not researched |
| Talent.com | https://uk.talent.com | HTML, not researched |
| Jobtensor | https://jobtensor.com | HTML, not researched |
| Remotive, Jobicy, Arbeitnow, RemoteOK, We Work Remotely, The Muse, Working Nomads | | Remote/EU feeds, low UK graduate relevance |

## 2. Graduate and early-careers boards
| Name | Link | Note |
| --- | --- | --- |
| TARGETjobs | https://targetjobs.co.uk | **Specced**, tested |
| Bright Network | https://www.brightnetwork.co.uk | **Specced**, apply link missing |
| Milkround | https://www.milkround.com | **Specced**, results not seen yet |
| Prospects (Jisc) | https://www.prospects.ac.uk | Largest UK graduate site by traffic |
| Graduate-Jobs.com | https://www.graduate-jobs.com | |
| Gradcracker | https://www.gradcracker.com | STEM |
| Handshake UK | https://joinhandshake.co.uk | Login needed, skip |
| Ratemyplacement | https://www.ratemyplacement.co.uk | Placements |
| RateMyApprenticeship | https://www.ratemyapprenticeship.co.uk | |
| Not Going To Uni | https://www.notgoingtouni.co.uk | |
| Find an Apprenticeship (DfE) | https://www.findapprenticeship.service.gov.uk | May have an API |
| Student Ruby, Wise Owl, Graduate Recruitment Bureau, gradjobs | | Link not confirmed |
| Unifresher, Rare Recruitment, Forage, CareerTestPrep | | Employer scheme trackers, use as lead lists |

## 3. Employer ATS feeds (the system a company hires through)
| Platform | Link | Feed pattern |
| --- | --- | --- |
| Greenhouse | https://www.greenhouse.com | `boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true` |
| Lever | https://www.lever.co | `api.lever.co/v0/postings/{slug}?mode=json` |
| Ashby | https://www.ashbyhq.com | `api.ashbyhq.com/posting-api/job-board/{slug}` |
| Workable | https://www.workable.com | `apply.workable.com/api/v1/widget/accounts/{slug}` |
| SmartRecruiters | https://www.smartrecruiters.com | `api.smartrecruiters.com/v1/companies/{slug}/postings` |
| Recruitee | https://recruitee.com | `{slug}.recruitee.com/api/offers/` |
| Teamtailor | https://www.teamtailor.com | `{slug}.teamtailor.com/jobs.rss` |
| Personio | https://www.personio.com | `{slug}.jobs.personio.de/xml` |
| Workday | https://www.workday.com | `{tenant}.wd{N}.myworkdayjobs.com/wday/cxs/{tenant}/{site}/jobs` (unofficial) |
| Others, not researched | BambooHR, Breezy HR, JazzHR, Pinpoint, Comeet, Join.com, Homerun, Rippling, Gem, Dayforce | |
| Big-employer systems, no clean feed | iCIMS, Taleo (Oracle), SuccessFactors (SAP), Oracle Recruiting Cloud, Eightfold, Phenom, Avature, Cornerstone, Beamery | Use page data or per-site inspection |

## 4. Generic employer careers pages
| Name | Link | Note |
| --- | --- | --- |
| JobPosting page data (schema.org) | https://schema.org/JobPosting | Many careers pages embed this |
| Sitemaps (`sitemap.xml`) | | A cheap way to list a site's job pages |

## 5. Public sector
| Name | Link | Note |
| --- | --- | --- |
| Civil Service Jobs | https://www.civilservicejobs.service.gov.uk | Behind a browser check, alerts or manual |
| Civil Service Fast Stream | https://www.faststream.gov.uk | Annual intake |
| NHS Jobs (England and Wales) | https://www.jobs.nhs.uk | Not researched |
| NHS Scotland (Jobs Scotland) | https://apply.jobs.scot.nhs.uk | |
| HSC Northern Ireland | https://jobs.hscni.net | |
| Find a Job (DWP) | https://findajob.dwp.gov.uk | No API found |
| Local Government Jobs (LGJobs) | https://www.lgjobs.com | |
| Jobs Go Public | https://www.jobsgopublic.com | |
| Teaching Vacancies (DfE) | https://teaching-vacancies.service.gov.uk | May have a feed |
| jobs.ac.uk | https://www.jobs.ac.uk | Academic jobs, has RSS feeds |
| CharityJob | https://www.charityjob.co.uk | |
| Scottish Government, Welsh sites, Local Government Jobs NI, Educators Wales | | Links not confirmed |
| Police, Fire, MoD, GCHQ, MI5, MI6 careers | | Each has its own portal |

## 6. Finance and politics / public policy
### 6a. Finance boards
| Name | Link | Note |
| --- | --- | --- |
| eFinancialCareers | https://www.efinancialcareers.co.uk | Main finance and fintech board |
| TopFinancialJobs | https://www.topfinancialjobs.co.uk | |
| CareersInAudit | https://www.careersinaudit.co.uk | |
| AccountingWEB | https://www.accountingweb.co.uk | |
| Financial News (FN) | https://www.fnlondon.com | |
| Wall Street Oasis UK | https://www.wallstreetoasis.com | |
| ICAEW, ACCA, CFA UK | https://www.icaew.com, https://www.accaglobal.com, https://www.cfauk.org | Qualification-linked job boards |
| Insurance Times, Insurance Age, Lloyd's careers, Investment Week, Financial Reporter | | Link not confirmed |

### 6b. Finance employers (own careers sites)
Careers page links not collected yet.
- **Investment banks:** Goldman Sachs, JPMorgan, Barclays, HSBC, Morgan Stanley, Citi, UBS, Deutsche, BofA, Rothschild, Lazard, Evercore, Jefferies, Nomura, Macquarie
- **Asset and wealth:** BlackRock, Schroders, Fidelity, M&G, Aviva Investors, abrdn, Legal & General, Jupiter, Baillie Gifford, Brewin Dolphin
- **Insurance:** Aviva, Allianz, AXA, Zurich, Hiscox, Beazley, Lloyd's of London, Marsh, Aon, WTW
- **Big Four and advisory:** Deloitte, PwC, EY, KPMG, Grant Thornton, BDO, FTI
- **Retail banks:** Lloyds, NatWest, Santander, Nationwide, Virgin Money
- **Regulators:** Bank of England (https://www.bankofengland.co.uk/careers), FCA (https://www.fca.org.uk/careers), PRA, HM Treasury, Payment Systems Regulator, CMA, Ofgem
- **Fintech and scale-ups:** mostly on Greenhouse, Lever or Ashby, so covered by group 3

### 6c. Politics and policy boards
| Name | Link | Note |
| --- | --- | --- |
| W4MP Jobs | https://www.w4mpjobs.org | MPs, Peers, think tanks, lobbying |
| Jobs Go Public | https://www.jobsgopublic.com | Local government, housing, charity |
| Civil Service Jobs, Fast Stream | see group 5 | |
| Parliament careers | https://www.parliament.uk/careers | Commons, Lords, graduate programme |
| PoliticsHome jobs | https://www.politicshome.com | |
| Scottish Parliament, Senedd, NI Assembly | | Separate sites, links not confirmed |
| Party jobs pages (Labour, Conservative, Lib Dem, Green, SNP) | | Small volume, own sites |
| Politics.co.uk jobs, Public Affairs Networking, Epolitix | | Not confirmed |
| CharityJob, Third Sector Jobs, Devex | | Policy-adjacent |

### 6d. Think tanks and policy organisations
| Name | Link |
| --- | --- |
| Institute for Government | https://www.instituteforgovernment.org.uk |
| IPPR | https://www.ippr.org |
| Policy Exchange | https://policyexchange.org.uk |
| Onward | https://www.ukonward.com |
| Resolution Foundation | https://www.resolutionfoundation.org |
| IFS | https://ifs.org.uk |
| Chatham House | https://www.chathamhouse.org |
| Civitas | https://www.civitas.org.uk |
| Adam Smith Institute | https://www.adamsmith.org |
| Centre for Policy Studies | https://cps.org.uk |
| Demos | https://demos.co.uk |
| Fabian Society | https://fabians.org.uk |
| Bright Blue | https://brightblue.org.uk |
| New Economics Foundation | https://neweconomics.org |
| Nesta | https://www.nesta.org.uk |
| Centre for Cities | https://www.centreforcities.org |
| Tony Blair Institute | https://institute.global |
| King's Fund | https://www.kingsfund.org.uk |
| Health Foundation | https://www.health.org.uk |
| Nuffield Trust | https://www.nuffieldtrust.org.uk |
| Joseph Rowntree Foundation | https://www.jrf.org.uk |
| Legatum Institute | https://li.com |
| Centre for European Reform | https://www.cer.eu |

### 6e. Public affairs, lobbying and consultancy
Hanbury Strategy, Portland, APCO, GK Strategy, FTI Consulting, Teneo, Edelman, Burson, Brunswick, Finsbury Glover Hering, Newgate, Instinctif, Cicero, Vero Communications, Weber Shandwick, Hill+Knowlton. Links not collected; mostly their own sites or small ATS platforms.

### 6f. Routes that cross both fields
Financial regulators (FCA, Bank of England, CMA, Ofgem), HM Treasury and Whitehall economist schemes (Government Economic Service, Analysis Function, Government Finance profession), Parliament research, trade bodies (UK Finance, CBI, TheCityUK, ABI, BBA), ESG and policy consultancies.

## 7. Safety-net channels (alerts, no scraping)
| Name | Link | Note |
| --- | --- | --- |
| Email alerts from Civil Service Jobs, Milkround, Bright Network, Reed, Adzuna, LinkedIn, Indeed | see the sites above | Set up per site |
| Employer talent-community alerts | | Per employer |
| RSS feeds where offered | | Per site |
| Newsletters (Bright Network, TARGETjobs, Student Ruby) | | |
| Reddit r/UKJobs and r/gradadvice | https://www.reddit.com/r/UKJobs | Leads only, not scraped |

## 8. Lead lists (employer names, not jobs)
| Name | Link | Note |
| --- | --- | --- |
| Top 100 Graduate Employers (TARGETjobs / High Fliers) | https://targetjobs.co.uk | |
| The Times Top 100 Graduate Employers | | |
| Glassdoor Best Places to Work, Sunday Times Best Companies | | |
| FTSE 100 / 250 lists | | |
| Companies House | https://find-and-update.company-information.service.gov.uk | |
| Tech Nation, Sifted | | UK scale-ups |
| Y Combinator Work at a Startup | https://www.workatastartup.com | |
| LastRoundAI ATS directory | | Downloaded earlier, in the old project |

## 9. VC and portfolio job boards
| Name | Link | Note |
| --- | --- | --- |
| Getro | https://www.getro.com | Platform behind many portfolio boards |
| Consider | https://consider.com | Same, a second platform |
| Balderton, Atomico, Index Ventures, Octopus | | Portfolio boards, links not confirmed |
