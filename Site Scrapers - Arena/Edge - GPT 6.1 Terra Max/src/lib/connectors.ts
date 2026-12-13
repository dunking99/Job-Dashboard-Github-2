export type Connector = {
  id: string;
  pack: string;
  name: string;
  initials: string;
  category: "API" | "HTML" | "Form";
  categoryLabel: string;
  description: string;
  scope: string;
  delay: string;
  observed: string;
  duration: string;
  countLine: string;
  checks: number;
  color: string;
  smoke: string;
  full: string;
  assumptions: string[];
};

export const connectors: Connector[] = [
  {
    id: "workable", pack: "R01", name: "Workable", initials: "W", category: "API", categoryLabel: "Employer feed · JSON API",
    description: "Complete employer feeds, with full descriptions from the public API.",
    scope: "Employer feed", delay: "0.5 sec", observed: "57 jobs · 6 pages", duration: "~31 sec at minimum delay", countLine: "collected 57 of 57",
    checks: 19, color: "blue", smoke: "python workable.py --slug starling-bank --limit 5", full: "python workable.py --slug starling-bank",
    assumptions: ["Defaults to the captured Starling Bank employer. A companies file is a JSON object mapping slugs to display names.", "A full, count-matching feed records missing jobs as closed in connector_closed; partial feeds do not."],
  },
  {
    id: "smartrecruiters", pack: "R02", name: "SmartRecruiters", initials: "S", category: "API", categoryLabel: "Employer feed · JSON API",
    description: "Case-sensitive company feeds, including compensation and four description sections.",
    scope: "Employer feed", delay: "0.5 sec", observed: "417 jobs · 5 pages", duration: "~3.5 min at minimum delay", countLine: "collected 417 of 417",
    checks: 21, color: "violet", smoke: "python smartrecruiters.py --company Wise --limit 5", full: "python smartrecruiters.py --company Wise",
    assumptions: ["Defaults to the captured Wise board. Company-file identifiers are a JSON array or object keys.", "Unknown compensation periods fail clearly instead of being guessed. Missing list-only URLs remain unknown."],
  },
  {
    id: "myjobscotland", pack: "R03", name: "myjobscotland", initials: "m", category: "HTML", categoryLabel: "Public sector · HTML + JSON-LD",
    description: "Scottish public-sector job cards enriched from structured job pages.",
    scope: "Complete list", delay: "1 sec", observed: "2,092 jobs · 84 pages", duration: "~36 min at minimum delay", countLine: "collected 2092 of 2092",
    checks: 20, color: "cyan", smoke: "python myjobscotland.py --limit 5", full: "python myjobscotland.py",
    assumptions: ["The documented councils job-link shape is enforced; an unexpected route fails rather than guessing.", "The location comes from the card when the detail only gives a country code. A terminal empty page confirms the complete feed."],
  },
  {
    id: "jobsac", pack: "R04", name: "jobs.ac.uk", initials: "j", category: "HTML", categoryLabel: "Higher education · HTML + JSON-LD",
    description: "Research and university jobs found across nine keyword searches.",
    scope: "Keyword searches", delay: "1 sec", observed: "Policy: 28 pages", duration: "Varies by search and jobs", countLine: "pages = N of shown total",
    checks: 20, color: "orange", smoke: "python jobsac.py --keyword policy --limit 5", full: "python jobsac.py",
    assumptions: ["Searches may miss jobs: the observed 100-page cap is reported. A sitemap mode is not implemented.", "Card dates without a year stay blank; dates come from JobPosting JSON-LD."],
  },
  {
    id: "charityjob", pack: "R05", name: "CharityJob", initials: "C", category: "HTML", categoryLabel: "Charity & NGO · HTML + JSON-LD",
    description: "Charity listings with de-duplicated locations and structured details.",
    scope: "Search source", delay: "1 sec", observed: "111 pages shown", duration: "Varies by actual job count", countLine: "pages read; jobs collected",
    checks: 18, color: "rose", smoke: "python charityjob.py --limit 5", full: "python charityjob.py",
    assumptions: ["The 3,000 headline may be rounded or capped; it is not used as an exact completeness total.", "The application URL is not in the pack and stays _unknown_. The fixture description is synthetic."],
  },
  {
    id: "jobsgopublic", pack: "R06", name: "Jobs Go Public", initials: "J", category: "HTML", categoryLabel: "Public sector · resumable HTML",
    description: "A resumable, list-first crawl with a strictly enforced 10-second delay.",
    scope: "Resumable list", delay: "10 sec", observed: "9,252 jobs · ~926 pages", duration: "~2.6 hr list; ~25 hr details", countLine: "collected X of 9252",
    checks: 22, color: "teal", smoke: "python jobsgopublic.py --list --limit 5", full: "python jobsgopublic.py --list",
    assumptions: ["List mode is the default. Detail mode requires --limit or --ids-file and uses URLs already saved by list mode.", "IDs files contain one numeric ID per line. Resume checkpoints only advance after a whole list page."],
  },
  {
    id: "w4mp", pack: "R07", name: "W4MP", initials: "w4", category: "Form", categoryLabel: "Politics · ASP.NET postback",
    description: "Political jobs with careful, page-by-page ASP.NET postback handling.",
    scope: "Complete list", delay: "1 sec", observed: "114 jobs · 6 pages", duration: "~2 min at minimum delay", countLine: "collected 114 of 114",
    checks: 21, color: "lime", smoke: "python w4mp.py --limit 5", full: "python w4mp.py",
    assumptions: ["The advert is the visible text following the second Job Details heading; no undocumented selector is assumed.", "The application URL is not supplied in the pack and stays _unknown_."],
  },
];

export const connectorById = (id: string) => connectors.find((connector) => connector.id === id);
