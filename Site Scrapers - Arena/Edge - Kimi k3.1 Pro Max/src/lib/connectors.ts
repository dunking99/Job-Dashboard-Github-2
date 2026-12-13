export type ConnectorKind = "ATS JSON" | "HTML + JSON-LD" | "ASP.NET";

export type Connector = {
  slug: string;
  pack: string;
  name: string;
  file: string;
  kind: ConnectorKind;
  tagline: string;
  access: string;
  paging: string;
  sourceRule: string;
  statedTotal: string;
  fullRequests: string;
  fullTime: string;
  minimumDelay: number;
  checks: number;
  smoke: string;
  fullCommand: string;
  expected: string;
  assumptions: string[];
  capabilities: string[];
};

export const connectors: Connector[] = [
  {
    slug: "workable", pack: "R01", name: "Workable", file: "workable.py", kind: "ATS JSON",
    tagline: "Complete employer feeds with opaque-token paging and one detail call per job.",
    access: "POST the public v3 employer list; GET the public v2 detail. No key or login.",
    paging: "Repeat the same JSON body with nextPage as token until nextPage is absent. Ten records per page.",
    sourceRule: "Complete feed per slug. Missing jobs close only after a complete, count-matching run.",
    statedTotal: "57 jobs / 6 list pages for starling-bank at capture",
    fullRequests: "63 requests at capture", fullTime: "about 32 seconds minimum plus network time",
    minimumDelay: 0.5, checks: 14,
    smoke: "python workable.py --slug starling-bank --limit 5",
    fullCommand: "python workable.py --slug starling-bank", expected: "collected 57 of 57",
    capabilities: ["Multi-country locations", "Employer display-name file", "Detail HTML sections", "Count-mismatch warning"],
    assumptions: [
      "A companies file accepts slug,Display Name, slug=Display Name, or tab-separated lines; an unnamed slug is also its display name.",
      "Description, requirements, and benefits are joined with blank lines and no invented section headings.",
      "A list HTTP 404 and an empty 200 response both mean no jobs for that slug, as specified by R01.",
      "Closure bookkeeping uses a local connector_closed table so the supplied common.py jobs schema is not changed."
    ]
  },
  {
    slug: "smartrecruiters", pack: "R02", name: "SmartRecruiters", file: "smartrecruiters.py", kind: "ATS JSON",
    tagline: "Case-sensitive employer boards, offset paging, compensation, and ordered JobAd sections.",
    access: "GET the public v1 postings list and each posting detail. No key or login.",
    paging: "limit=100; offset starts at 0 and advances by 100 until offset >= totalFound or content is empty.",
    sourceRule: "Complete feed per company. Partial or count-mismatched runs close nothing.",
    statedTotal: "417 jobs for Wise at capture", fullRequests: "422 requests at capture",
    fullTime: "about 3.5 minutes minimum plus network time", minimumDelay: 0.5, checks: 13,
    smoke: "python smartrecruiters.py --company Wise --limit 5",
    fullCommand: "python smartrecruiters.py --company Wise", expected: "collected 417 of 417 (the live count will drift)",
    capabilities: ["100-record offsets", "HUF/GBP compensation periods", "Empty fullLocation parts", "Remote suffix"],
    assumptions: [
      "--slug is accepted as an alias for --company; companies files use the first comma, tab, or equals-delimited value and preserve case.",
      "Missing or incomplete compensation becomes _unknown_; an undocumented compensation period fails loudly.",
      "If detail omits postingUrl or applyUrl the connector does not invent a slug URL.",
      "Closure bookkeeping uses a local connector_closed table and never treats a partial run as complete."
    ]
  },
  {
    slug: "myjobscotland", pack: "R03", name: "myjobscotland", file: "myjobscotland.py", kind: "HTML + JSON-LD",
    tagline: "Scottish public-body cards enriched with JobPosting detail and UK calendar dates.",
    access: "Plain GET for search pages and job pages; one second minimum between requests.",
    paging: "page starts at 0, 25 cards per page, and stops only when a page has no known cards.",
    sourceRule: "Complete feed. Missing jobs close only after an empty-page finish and an exact stated-total match.",
    statedTotal: "2,092 jobs / 84 pages at capture", fullRequests: "about 2,176 requests",
    fullTime: "about 37 minutes minimum plus network time", minimumDelay: 1, checks: 14,
    smoke: "python myjobscotland.py --pages 2", fullCommand: "python myjobscotland.py",
    expected: "collected ~2092 of 2092",
    capabilities: ["Zero-based paging", "dd/mm/yyyy dates", "Apply URL from card", "Card location retained"],
    assumptions: [
      "Multiple non-empty card description paragraphs are de-duplicated and joined with '; '.",
      "JSON-LD is authoritative for detail salary and dates; the card remains authoritative for location and Apply href.",
      "The terminal empty page is included in the reported pages-read count.",
      "Closure bookkeeping uses a local connector_closed table; approximate completeness is implemented conservatively as an exact count match."
    ]
  },
  {
    slug: "jobsac", pack: "R04", name: "jobs.ac.uk", file: "jobsac.py", kind: "HTML + JSON-LD",
    tagline: "Nine de-duplicated research-job searches with explicit protection against the 100-page cap.",
    access: "Plain GET for keyword result pages and JobPosting detail pages.",
    paging: "startIndex is 1, 26, 51 and so on; pageSize=25. Each search reports pages read against the shown total.",
    sourceRule: "Search source. A job closes only when its JSON-LD closing_date has passed.",
    statedTotal: "policy showed 28 pages; empty keywords showed a probable 100-page cap",
    fullRequests: "varies by keyword and overlap", fullTime: "one second per request plus network time",
    minimumDelay: 1, checks: 14, smoke: "python jobsac.py --keyword policy --pages 2",
    fullCommand: "python jobsac.py --keyword policy", expected: "50 jobs for --pages 2; cap warning at page 100",
    capabilities: ["Nine-keyword default", "Cross-search de-dupe", "No guessed card years", "100-page cap warning"],
    assumptions: [
      "--keyword may be repeated; without it, the exact nine-keyword R04 list runs in the supplied order.",
      "When searches overlap, the first collected card supplies raw_record and the detail is fetched once.",
      "apply_url is the job URL because R04 supplies no separate application URL.",
      "--sitemap exits 1 with a clear message: R04 names the sitemap but supplies no XML sample, so no parser is guessed."
    ]
  },
  {
    slug: "charityjob", pack: "R05", name: "CharityJob", file: "charityjob.py", kind: "HTML + JSON-LD",
    tagline: "Charity cards and four-place JSON-LD locations without trusting the rounded headline.",
    access: "Plain GET only; robots-disallowed feed, invoice, attachment, meet, and interview paths are refused.",
    paging: "The bare /jobs URL is page 1, then ?page=2 and onward until a page has no article job links.",
    sourceRule: "Search source. Only a passed closing_date marks a stored job closed.",
    statedTotal: "111 pages shown; 3,000 headline explicitly untrusted",
    fullRequests: "roughly 1,777 if 15 cards hold across 111 pages",
    fullTime: "roughly 30 minutes minimum; live volume may differ", minimumDelay: 1, checks: 12,
    smoke: "python charityjob.py --pages 3", fullCommand: "python charityjob.py",
    expected: "about 45 jobs for --pages 3; full run reports pages, jobs, and the 3,000 warning",
    capabilities: ["Ordered location de-dupe", "Equal salary min/max", "Untrusted headline warning", "Robots path guard"],
    assumptions: [
      "The 3,000 warning uses the observed R05 pack constant because no headline selector was supplied; it is never parsed as a total.",
      "apply_url is the job URL because no separate application link was supplied.",
      "Location de-duplication uses the complete formatted locality/region string while retaining first-seen order.",
      "The empty terminal page is included in pages read, matching the stop rule."
    ]
  },
  {
    slug: "jobsgopublic", pack: "R06", name: "Jobs Go Public", file: "jobsgopublic.py", kind: "HTML + JSON-LD",
    tagline: "A deliberately slow, checkpointed list crawler with tightly bounded detail enrichment.",
    access: "Plain GET with robots Crawl-delay 10; /api/gmapi is refused before any request.",
    paging: "Ten cards per page. Checkpoints update only after a fully processed page and reset after an empty terminal page.",
    sourceRule: "Search source. Closure requires a known closing_date in the past.",
    statedTotal: "9,252 jobs / about 926 pages at capture", fullRequests: "about 926 list-only requests",
    fullTime: "about 2.6 hours list-only; every detail page adds about 25 hours",
    minimumDelay: 10, checks: 14, smoke: "python jobsgopublic.py --list --pages 3",
    fullCommand: "python jobsgopublic.py --list", expected: "30 jobs for --pages 3 in about 30 seconds",
    capabilities: ["10-second hard minimum", "Resumable checkpoints", "Bounded detail mode", "Escaped-HTML recovery"],
    assumptions: [
      "A numeric --ids-file entry must already exist from a list run; otherwise use a full job URL because its slug cannot be guessed.",
      "--details without --ids-file or --limit is rejected to prevent an accidental 25-hour crawl.",
      "A mid-page --limit does not advance the checkpoint; an empty terminal page resets it for the next full pass.",
      "apply_url is the job URL; Hybrid is retained in raw_record rather than invented as a location."
    ]
  },
  {
    slug: "w4mp", pack: "R07", name: "W4MP", file: "w4mp.py", kind: "ASP.NET",
    tagline: "Microdata cards and real ASP.NET postbacks for MPs’ offices, parties, and parliament.",
    access: "One initial GET, then form POSTs with fresh hidden fields; one second chosen from the allowed 1–2 seconds.",
    paging: "Read Next Page’s __doPostBack target on every page and stop when no Next Page link remains.",
    sourceRule: "alljobs is a complete feed. Partial or count-mismatched runs close nothing.",
    statedTotal: "114 jobs / 6 pages at capture", fullRequests: "120 requests at capture",
    fullTime: "about 2 minutes minimum plus network time", minimumDelay: 1, checks: 14,
    smoke: "python w4mp.py --limit 5", fullCommand: "python w4mp.py", expected: "collected 114 of 114 (the live count will drift)",
    capabilities: ["Fresh VIEWSTATE postbacks", "English month-name dates", "Repeated HTML id safety", "Contract length in raw JSON"],
    assumptions: [
      "Only the observed search=alljobs route is used; all other searches are ignored.",
      "The job parser uses supplied visible labels and takes text after the second Job Details heading; no unobserved footer selectors are guessed.",
      "apply_url is the job URL because R07 provides no separate application link.",
      "All three named hidden fields are required before a POST; missing fields stop loudly."
    ]
  }
];

export const contractColumns = [
  ["job_id", "Pack-exact source prefix and stable identifier"],
  ["source", "Lowercase source constant"],
  ["title", "Source title or _unknown_"],
  ["company", "Employer name or _unknown_"],
  ["location", "Multiple places joined by ; "],
  ["salary", "Source-formatted money or _unknown_"],
  ["description", "Plain text; never overwritten by _unknown_"],
  ["posted_date", "ISO YYYY-MM-DD or empty"],
  ["closing_date", "ISO YYYY-MM-DD or empty"],
  ["job_url", "Canonical source job page"],
  ["apply_url", "Observed Apply URL or safe job-page fallback"],
  ["raw_record", "Non-empty source JSON string"]
] as const;

export type RunConfig = {
  identifier: string;
  displayName: string;
  companiesFile: string;
  keyword: string;
  idsFile: string;
  mode: "full" | "list" | "details";
  limit: string;
  pages: string;
  delay: string;
};

export const defaultConfig: RunConfig = {
  identifier: "", displayName: "", companiesFile: "", keyword: "", idsFile: "",
  mode: "full", limit: "", pages: "", delay: "1"
};

export function configFor(connector: Connector): RunConfig {
  return {
    ...defaultConfig,
    identifier: connector.slug === "workable" ? "starling-bank" : connector.slug === "smartrecruiters" ? "Wise" : "",
    displayName: connector.slug === "workable" ? "Starling Bank" : "",
    keyword: connector.slug === "jobsac" ? "policy" : "",
    mode: connector.slug === "jobsgopublic" ? "list" : "full",
    limit: "", pages: "", delay: String(connector.minimumDelay)
  };
}

function positiveInteger(value: string, label: string): string | null {
  if (!value) return null;
  if (!/^[1-9]\d*$/.test(value)) throw new Error(`${label} must be a positive integer.`);
  return value;
}

function argument(value: string): string {
  return /\s/.test(value) ? `"${value.replaceAll('"', '\\"')}"` : value;
}

export function validateConfig(connector: Connector, config: RunConfig): string | null {
  try {
    positiveInteger(config.limit, "--limit");
    positiveInteger(config.pages, "--pages");
  } catch (error) {
    return error instanceof Error ? error.message : "Invalid numeric option.";
  }
  const delay = Number(config.delay);
  if (!Number.isFinite(delay) || delay < connector.minimumDelay) {
    return `--delay must be at least ${connector.minimumDelay} seconds for ${connector.name}.`;
  }
  if ((connector.slug === "workable" || connector.slug === "smartrecruiters") && !config.identifier && !config.companiesFile) {
    return connector.slug === "workable" ? "Enter an employer slug or companies file." : "Enter a company identifier or companies file.";
  }
  if (connector.slug === "jobsgopublic" && config.mode === "details" && !config.idsFile && !config.limit) {
    return "Detail mode requires an IDs file or a positive limit.";
  }
  if (connector.slug === "jobsgopublic" && config.idsFile && config.mode !== "details") {
    return "An IDs file can only be used in detail mode.";
  }
  if (connector.slug === "jobsgopublic" && config.idsFile && (config.limit || config.pages)) {
    return "ID-file detail mode does not accept --limit or --pages.";
  }
  return null;
}

export function buildCommand(connector: Connector, config: RunConfig): string {
  const error = validateConfig(connector, config);
  if (error) throw new Error(error);
  const parts = ["python", connector.file];
  if (connector.slug === "workable") {
    if (config.identifier) parts.push("--slug", argument(config.identifier));
    if (config.identifier && config.displayName) parts.push("--company", argument(config.displayName));
    if (config.companiesFile) parts.push("--companies-file", argument(config.companiesFile));
  } else if (connector.slug === "smartrecruiters") {
    if (config.identifier) parts.push("--company", argument(config.identifier));
    if (config.companiesFile) parts.push("--companies-file", argument(config.companiesFile));
  } else if (connector.slug === "jobsac") {
    if (config.keyword) parts.push("--keyword", argument(config.keyword));
  } else if (connector.slug === "jobsgopublic") {
    parts.push(config.mode === "details" ? "--details" : "--list");
    if (config.mode === "details" && config.idsFile) parts.push("--ids-file", argument(config.idsFile));
  }
  if (config.limit) parts.push("--limit", config.limit);
  if (config.pages) parts.push("--pages", config.pages);
  parts.push("--delay", config.delay);
  return parts.join(" ");
}

export function requestEstimate(connector: Connector, config: RunConfig): string {
  const limit = config.limit ? Number(config.limit) : null;
  const pages = config.pages ? Number(config.pages) : null;
  if (connector.slug === "jobsgopublic" && config.mode === "details" && config.idsFile) {
    return `One detail request per non-comment ID-file line; ${config.delay} seconds between requests`;
  }
  if (limit) {
    const listPages = connector.slug === "workable" ? Math.ceil(limit / 10)
      : connector.slug === "smartrecruiters" ? Math.ceil(limit / 100)
      : Math.min(pages ?? Math.ceil(limit / (connector.slug === "myjobscotland" || connector.slug === "jobsac" ? 25 : connector.slug === "jobsgopublic" ? 10 : 20)), Math.ceil(limit / (connector.slug === "myjobscotland" || connector.slug === "jobsac" ? 25 : connector.slug === "jobsgopublic" ? 10 : 20)));
    const listOnly = connector.slug === "jobsgopublic" && config.mode === "list";
    const total = Math.min(pages ?? listPages, listPages) + (listOnly ? 0 : limit);
    return `${total} requests for this bounded run; at least ${(total * Number(config.delay)).toFixed(1)} seconds of delay`;
  }
  if (pages && connector.slug === "jobsgopublic") {
    return `${pages} list requests; at least ${pages * Number(config.delay)} seconds of delay`;
  }
  return `${connector.fullRequests}; ${connector.fullTime}`;
}
