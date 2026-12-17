#!/usr/bin/env python3
"""
prosple.py - collect every live job on uk.prosple.com (Prosple UK).

How the data is obtained (no HTML scraping, no browser, no login):

  uk.prosple.com is a Next.js front end over two public GraphQL services that the
  site's own pages call in the browser:

    1. search gateway  https://prosple-gw.global.ssl.fastly.net/internal
         opportunity search: opportunitiesSearch(parameters: {...})
         -> the same call /search-jobs makes: id, title, employer, locations,
            salary, dates, opportunity types, sectors, apply-by URL, ...

    2. content API     https://prosple-content-api.global.ssl.fastly.net/graphql
         nodeQuery(filter: {nid IN [...]})
         -> the full job description HTML (fieldOverview), batched 40 jobs/request

  The search endpoint stops counting at 10,000 results, so the reads are split
  into buckets (unfiltered newest list, then every industry sector, then every
  opportunity type) and de-duplicated by the site's own job id.

  The generated site's HTML pages are behind a Cloudflare "checking your
  connection" challenge; the two APIs used here are not. Nothing in this script
  needs a browser.

Built on the shared common.py / gov_common.py helpers (Run, Http, base_args,
txt, html_to_text, iso).
"""

from __future__ import annotations

import json
import re
import sqlite3
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))          # common.py / gov_common.py live one folder up

import common          # noqa: E402,F401  (creates the jobs table, saves rows, exports the CSV)
from gov_common import (Blocked, Http, Run, base_args, html_to_text,  # noqa: E402
                        iso, txt, UNK, BROWSER_UA)

# --------------------------------------------------------------------------- #
# site constants (all verified against the live site on 8-9 Dec 2026)
# --------------------------------------------------------------------------- #
KEY = "prosple"
SOURCE = "prosple"                     # value of the jobs.source column
LABEL = "Prosple UK"
SITE = "https://uk.prosple.com"
GROUP_GID = "123"                      # Prosple UK website group in Prosple's CMS

GATEWAY = "https://prosple-gw.global.ssl.fastly.net/internal"
CONTENT_API = "https://prosple-content-api.global.ssl.fastly.net/graphql"

SEARCH_CAP = 10000                     # the search endpoint will not page past this
LIST_PAGE = 200                        # rows per search request (500 also works)
DETAIL_BATCH = 40                      # jobs per content-API request (100 times out)
MIN_DELAY = 1.0                        # seconds between requests, floor
DEFAULT_DELAY = 1.0

# --------------------------------------------------------------------------- #
# GraphQL documents
# --------------------------------------------------------------------------- #
SEARCH_PARAMS = {"gid": GROUP_GID}     # the site's group; the search itself is global
SORT = {"criteria": "NEWEST_OPPORTUNITIES", "direction": "DESC"}

LIST_QUERY = """
query ($p: OpportunitiesSearchInput!) {
  opportunitiesSearch(parameters: $p) {
    resultCount
    opportunities {
      id
      title
      expired
      detailPageURL
      applyByUrl
      applicationsOpenDate
      applicationsCloseDate
      applicationsCloseDateDescription
      minSalary
      maxSalary
      salaryDescription
      hideSalary
      salaryCurrency { label }
      salary { type value rate currency { label } range { minimum maximum } }
      opportunityTypes { id label }
      industrySectors { id label }
      role { id label }
      studyFields { id label }
      degreeTypes { id label }
      workingRights { id label }
      workMode
      created
      sponsored
      acceptsPreRegisters
      overview { summary }
      startDate {
        ... on OpportunityStartDateExact { exactDate }
        ... on OpportunityStartDateRange { dateRange { start end } }
        ... on OpportunityStartDateCategory { category { id label } }
      }
      geoAddresses { gid label country locality macrocounty region }
      remoteCountries { gid label country }
      parentEmployer { id title advertiserName detailPageURL }
    }
  }
}
"""

FACET_QUERY = """
query ($p: OpportunitiesSearchInput!) {
  opportunitiesSearch(parameters: $p) {
    resultCount
    facets {
      opportunityTypeFacets { id label count }
      industrySectorFacets { id label count }
    }
  }
}
"""

# description + creation date + employer apply link for a batch of job nodes
DETAIL_QUERY = """
query ($f: EntityQueryFilterInput) {
  nodeQuery(filter: $f, limit: 100) {
    entities {
      ... on NodeCareerOpportunity {
        nid
        created
        fieldOverview { value summary summaryProcessed }
        fieldApplyByUrl { uri }
      }
    }
  }
}
"""

RATE_WORDS = {"annually": "Year", "monthly": "Month", "weekly": "Week", "hourly": "Hour", "daily": "Day"}


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def gql(http: Http, url: str, query: str, variables: dict, tries: int = 3) -> dict:
    """POST a GraphQL document and return its data, retrying transient errors."""
    last = ""
    for attempt in range(1, tries + 1):
        try:
            r = http.get(url, method="POST", json={"query": query, "variables": variables})
        except Blocked:
            raise
        try:
            payload = r.json()
        except ValueError:
            last = f"non-JSON response (HTTP {r.status_code})"
            time.sleep(5 * attempt)
            continue
        if "errors" not in payload and payload.get("data"):
            return payload["data"]
        last = json.dumps(payload.get("errors"))[:300]
        if attempt < tries:
            time.sleep(5 * attempt)
    raise RuntimeError(f"GraphQL failed after {tries} tries: {last}")


def search(http: Http, filters: dict, offset: int, limit: int) -> tuple[int, list]:
    """One page of the site's opportunity search."""
    params = dict(SEARCH_PARAMS, sortBy=SORT, range={"offset": offset, "limit": limit}, **filters)
    data = gql(http, GATEWAY, LIST_QUERY, {"p": params})
    res = data.get("opportunitiesSearch") or {}
    return int(res.get("resultCount") or 0), (res.get("opportunities") or [])


def count_only(http: Http, filters: dict) -> int:
    params = dict(SEARCH_PARAMS, sortBy=SORT, range={"offset": 0, "limit": 1}, **filters)
    data = gql(http, GATEWAY, FACET_QUERY, {"p": params})
    return int((data.get("opportunitiesSearch") or {}).get("resultCount") or 0)


def plain_date(value) -> str:
    """ISO datetime / unix seconds -> YYYY-MM-DD, else _unknown_."""
    if value in (None, ""):
        return UNK
    s = str(value).strip()
    if s.isdigit() and len(s) >= 10:                     # unix timestamp
        try:
            return datetime.fromtimestamp(int(s[:10]), tz=timezone.utc).date().isoformat()
        except (ValueError, OSError, OverflowError):
            return UNK
    return iso(s)


def labels(items) -> list:
    """[{id,label}] or [{entity:{entityLabel}}] -> ['label', ...]"""
    out = []
    for it in items or []:
        if not isinstance(it, dict):
            continue
        lab = it.get("label") or (it.get("entity") or {}).get("entityLabel")
        if lab:
            out.append(str(lab).strip())
    return list(dict.fromkeys(out))


def salary_text(rec: dict) -> str:
    """Salary exactly as the job page writes it, e.g. 'GBP 27,200 - 200,000 / Year'."""
    if rec.get("hideSalary"):
        return UNK
    sal = rec.get("salary") or {}
    cur = ((sal.get("currency") or {}).get("label")
           or (rec.get("salaryCurrency") or {}).get("label") or "")
    lo = hi = None
    rng = sal.get("range") or {}
    if rng:
        lo, hi = rng.get("minimum"), rng.get("maximum")
    if lo is None and hi is None:
        lo, hi = rec.get("minSalary"), rec.get("maxSalary")
    if lo is None and hi is None and sal.get("value") is not None:
        v = sal.get("value")
        try:
            lo = hi = float(v)
        except (TypeError, ValueError):
            return txt(v)
    rate = RATE_WORDS.get(str(sal.get("rate") or "").lower(), "")
    if lo in (None, "") and hi in (None, ""):
        return txt(rec.get("salaryDescription")) if rec.get("salaryDescription") else UNK
    try:
        lo = float(lo) if lo not in (None, "") else None
        hi = float(hi) if hi not in (None, "") else None
    except (TypeError, ValueError):
        return txt(rec.get("salaryDescription")) if rec.get("salaryDescription") else UNK
    cur = f"{cur} " if cur else ""
    if lo is not None and hi is not None and lo != hi:
        s = f"{cur}{lo:,.0f} - {hi:,.0f}"
    else:
        s = f"{cur}{(hi if hi is not None else lo):,.0f}"
    if rate:
        s += f" / {rate}"
    return txt(s)


def location_text(rec: dict) -> tuple[str, str]:
    """(location, country) from the list record."""
    places, countries = [], []
    for a in rec.get("geoAddresses") or []:
        if a.get("label"):
            places.append(a["label"])
        if a.get("country"):
            countries.append(a["country"])
    if not places and str(rec.get("workMode") or "").upper() == "REMOTE":
        places.append("Remote")
    if not countries:
        for c in rec.get("remoteCountries") or []:
            if c.get("country"):
                countries.append(c["country"])
    loc = "; ".join(list(dict.fromkeys(places)))
    ctry = "; ".join(list(dict.fromkeys(countries)))
    return (loc or UNK), (ctry or UNK)


def start_date_text(rec: dict) -> str:
    sd = rec.get("startDate") or {}
    if sd.get("exactDate"):
        return plain_date(sd["exactDate"])
    rng = sd.get("dateRange") or {}
    if rng:
        return f"{plain_date(rng.get('start'))} - {plain_date(rng.get('end'))}"
    cat = (sd.get("category") or {}).get("label")
    return txt(cat) if cat else UNK


def description_from_node(node: dict) -> str:
    """Full plain-text description: intro/summary line first, then the body."""
    if not node:
        return UNK
    ov = node.get("fieldOverview") or {}
    parts = []
    for key in ("summaryProcessed", "summary", "value"):
        piece = ov.get(key)
        if piece and str(piece).strip():
            text = html_to_text(piece)
            if text != UNK and text not in parts:
                parts.append(text)
    if not parts:
        return UNK
    return "\n\n".join(parts)


def merge_value(new, old):
    """Never overwrite a stored value with a missing one."""
    if new in (None, "", UNK) and old not in (None, "", UNK):
        return old
    return new


def merge_raw(new: dict, old_raw) -> dict:
    """Keep anything useful that the old raw_record had and this run did not see."""
    out = {}
    if isinstance(old_raw, str) and old_raw.strip().startswith("{"):
        try:
            old = json.loads(old_raw)
            if isinstance(old, dict):
                out.update(old)
        except ValueError:
            pass
    for k, v in new.items():
        if v in (None, "", UNK, [], {}):
            if out.get(k) not in (None, "", [], {}):
                continue
        out[k] = v
    return out


# --------------------------------------------------------------------------- #
# reading the site's job list
# --------------------------------------------------------------------------- #
def load_site_urls(http: Http) -> tuple[set, set, int]:
    """The employer slugs and job pages uk.prosple.com publishes about itself.

    Prosple renders any of its jobs on any of its country domains (the ones that
    belong elsewhere carry a canonical pointing at the owning domain), so the
    search API alone cannot say which jobs are this site's own. The site's
    sitemap can: it lists exactly the employers and job pages uk.prosple.com
    owns (2,193 employers / 30,502 job pages when this was written).
    """
    root = http.get(f"{SITE}/sitemap.xml").text
    pages = [u for u in re.findall(r"<loc>([^<]+)</loc>", root) if "sitemap.xml?page=" in u]
    urls = set()
    for page in pages or [f"{SITE}/sitemap.xml"]:
        try:
            urls.update(re.findall(r"<loc>([^<]+)</loc>", http.get(page).text))
        except Blocked:
            raise
        except Exception as exc:
            print(f"  sitemap page failed ({page}): {exc}", flush=True)
    employers, job_paths = set(), set()
    for u in urls:
        path = u.split("://", 1)[-1]
        path = path[path.find("/"):] if "/" in path else ""
        parts = [p for p in path.split("/") if p]
        if len(parts) >= 2 and parts[0] == "graduate-employers":
            employers.add(parts[1])
            if len(parts) >= 4 and parts[2] == "jobs-internships":
                job_paths.add("/" + "/".join(parts))
    return employers, job_paths, len(urls)


UK_WORDS = {"united kingdom", "uk", "gb", "great britain",
            "england", "scotland", "wales", "northern ireland"}


def _is_uk_text(value) -> bool:
    t = str(value or "").strip().lower()
    if not t:
        return False
    if t in UK_WORDS:
        return True
    # labels are written like "London, England, United Kingdom" - any comma-separated part may carry it
    return any(part.strip() in UK_WORDS for part in t.split(","))


def has_uk_location(rec: dict) -> bool:
    """True when any of the job's locations is in the United Kingdom.

    Prosple writes the UK into both the geoAddresses country and the tail of the label, so either
    one is enough. A job with no location at all (no geoAddresses) falls back to its remote
    countries, as the site's own UK search does.
    """
    places = rec.get("geoAddresses") or []
    for a in places:
        if _is_uk_text(a.get("country")) or _is_uk_text(a.get("label")):
            return True
    if places:
        return False
    for c in rec.get("remoteCountries") or []:
        if _is_uk_text(c.get("country")) or _is_uk_text(c.get("label")):
            return True
    return False


def in_sitemap(rec: dict, employers, job_paths) -> bool:
    path = str(rec.get("detailPageURL") or "")
    if path and path in job_paths:
        return True
    emp = str((rec.get("parentEmployer") or {}).get("detailPageURL") or "")
    parts = [p for p in emp.split("/") if p]
    return len(parts) >= 2 and parts[0] == "graduate-employers" and parts[1] in employers


def on_this_site(rec: dict, employers, job_paths) -> bool:
    if employers is None:                     # --worldwide: take the whole Prosple pool
        return True
    if in_sitemap(rec, employers, job_paths):
        return True
    # uk.prosple.com also renders other Prosple sites' UK jobs that its sitemap does not list
    return has_uk_location(rec)


def plan_buckets(http: Http, quick: bool = False) -> tuple[list, list, list, int]:
    """Split the search into buckets so no bucket can hit the 10,000 cap.

    Returns (buckets, types, sectors, claimed_total). Each bucket is
    (filters, expected_count, label) and is paged from offset 0.
    quick=True (a --limit test run) skips the coverage checks that cost
    one request per sector and type.
    """
    params = dict(SEARCH_PARAMS, sortBy=SORT, range={"offset": 0, "limit": 1})
    data = gql(http, GATEWAY, FACET_QUERY, {"p": params})
    res = data.get("opportunitiesSearch") or {}
    facets = res.get("facets") or {}
    types = facets.get("opportunityTypeFacets") or []
    sectors = facets.get("industrySectorFacets") or []
    claimed_total = sum(int(t.get("count") or 0) for t in types)

    buckets = [({}, int(res.get("resultCount") or 0), "all jobs (newest first)")]
    for s in sectors:
        buckets.append(({"selectedIndustrySectorFacets": [{"id": str(s["id"])}]},
                        int(s.get("count") or 0), f"sector: {s.get('label')}"))
    for t in types:
        n = int(t.get("count") or 0)
        filters = {"selectedOpportunityTypeFacets": [{"id": str(t["id"])}]}
        if n <= SEARCH_CAP:
            buckets.append((filters, n, f"type: {t.get('label')}"))
            continue
        if quick:
            continue
        # too big for one search -> does the sector split already cover every job of this type?
        covered = 0
        subs = []
        for s in sectors:
            sub = dict(filters, selectedIndustrySectorFacets=[{"id": str(s["id"])}])
            c = count_only(http, sub)
            covered += c
            subs.append((sub, c, f"type: {t.get('label')} / sector: {s.get('label')}"))
        if covered >= n:
            print(f"  {t.get('label')}: {n} jobs, already covered by the sector buckets "
                  f"({covered} sector hits) - no extra search needed", flush=True)
        else:
            buckets.extend(subs)
    return buckets, types, sectors, claimed_total


def iter_bucket(http: Http, filters: dict):
    """Yield one bucket a page (LIST_PAGE list records) at a time, until the end or the search cap."""
    offset = 0
    while offset < SEARCH_CAP:
        limit = min(LIST_PAGE, SEARCH_CAP - offset)
        reported, rows = search(http, filters, offset, limit)
        if not rows:
            return
        yield rows
        offset += len(rows)
        if len(rows) < limit:
            return


def collect_jobs(http: Http, args, save_page) -> dict:
    """Enumerate this site's live jobs, handing each page's new ones to save_page([(job_id, record)]) as it is read,
    so a run that is stopped keeps everything read up to then.

    Returns a dict: items [(job_id, record)], complete (nothing was cut short or failed),
    claimed_total (the site's own per-type live-job counts added up), offsite (live jobs in
    Prosple's worldwide pool kept out as other countries'), pool_unique (unique job ids read
    from the whole pool, kept or not) and uk_only (kept only because their location is the UK).
    """
    if args.worldwide:
        employers, job_paths = None, None
        print("--worldwide: keeping every live job Prosple has, on any country site", flush=True)
    else:
        print("Reading Prosple's sitemap (about 30 seconds)...", flush=True)
        employers, job_paths, n_urls = load_site_urls(http)
        print(f"uk.prosple.com publishes {len(employers):,} employers and {len(job_paths):,} job pages "
              f"({n_urls:,} sitemap URLs); a job is kept when its employer or job page is in that list, "
              f"or any of its locations (or its remote countries) is in the United Kingdom",
              flush=True)

    print("Working out how to split up the job list...", flush=True)
    buckets, types, sectors, claimed_total = plan_buckets(http, quick=bool(args.limit))
    jobs, order, offsite = {}, [], set()
    seen_ids, uk_only = set(), 0
    cut_short = False

    print(f"Reading the job list in {len(buckets)} searches "
          f"(the site's search stops counting at {SEARCH_CAP:,})", flush=True)
    for number, (filters, expected, label) in enumerate(buckets, 1):
        if expected == 0:
            continue
        got = kept = 0
        pages = iter_bucket(http, filters)
        while True:
            try:
                rows = next(pages, None)
            except Blocked:
                raise
            except Exception as exc:                              # a bucket failed: keep what we have
                print(f"  bucket failed ({label}): {exc}", flush=True)
                cut_short = True
                break
            if rows is None:
                break
            fresh = []
            for rec in rows:
                got += 1
                jid = str(rec.get("id") or "").strip()
                if not jid:
                    continue
                seen_ids.add(jid)
                if args.worldwide:
                    site = True
                else:
                    site = on_this_site(rec, employers, job_paths)
                    if site and not in_sitemap(rec, employers, job_paths):
                        uk_only += 1
                if not site:
                    offsite.add(jid)
                    continue
                kept += 1
                if jid not in jobs:
                    jobs[jid] = rec
                    order.append(jid)
                    fresh.append((jid, rec))
                if args.limit and len(order) >= args.limit:
                    cut_short = True
                    break
            save_page(fresh)
            size = max(got, min(expected, SEARCH_CAP))
            print(f"Search {number} of {len(buckets)} ({label}): {got:,} of {size:,} read | "
                  f"{len(jobs):,} UK jobs found and saved so far", flush=True)
            if args.limit and len(order) >= args.limit:
                break
        print(f"  {label}: {got} rows, {kept} on this site, {len(jobs)} unique jobs so far", flush=True)
        if expected > got and not (args.limit and len(order) >= args.limit):
            print(f"  note: '{label}' reported {expected:,} jobs but the search returned {got:,}; "
                  f"the difference is jobs that closed while the counts were being read, or the search cap",
                  flush=True)
        if args.limit and len(order) >= args.limit:
            cut_short = True
            break

    return {"items": [(jid, jobs[jid]) for jid in order], "complete": not cut_short,
            "claimed_total": claimed_total, "offsite": len(offsite),
            "pool_unique": len(seen_ids), "uk_only": uk_only}


# --------------------------------------------------------------------------- #
# reading full descriptions
# --------------------------------------------------------------------------- #
def fetch_details(http: Http, ids: list) -> dict:
    """Full description + creation date for up to DETAIL_BATCH job ids."""
    if not ids:
        return {}
    conds = [{"field": "nid", "value": [str(i) for i in ids], "operator": "IN"}]
    variables = {"f": {"conditions": conds}}
    try:
        data = gql(http, CONTENT_API, DETAIL_QUERY, variables)
    except Blocked:
        raise
    except Exception as exc:
        print(f"  detail batch failed ({len(ids)} jobs): {exc}", flush=True)
        return {}
    out = {}
    for ent in ((data.get("nodeQuery") or {}).get("entities") or []):
        if isinstance(ent, dict) and ent.get("nid"):
            out[str(ent["nid"])] = ent
    return out


# --------------------------------------------------------------------------- #
# building one stored row
# --------------------------------------------------------------------------- #
def build_job(jid: str, rec: dict, node: dict | None, old: dict | None) -> dict:
    location, country = location_text(rec)
    title = txt(rec.get("title"))
    employer = rec.get("parentEmployer") or {}
    company = txt(employer.get("title") or employer.get("advertiserName"))
    detail_path = rec.get("detailPageURL") or ""
    job_url = (SITE + detail_path) if detail_path.startswith("/") else (detail_path or UNK)
    apply_url = (rec.get("applyByUrl")
                 or ((node or {}).get("fieldApplyByUrl") or {}).get("uri")
                 or "")
    closing = plain_date(rec.get("applicationsCloseDate"))
    posted = plain_date((node or {}).get("created") or rec.get("created"))

    job_types = labels(rec.get("opportunityTypes"))
    sectors = labels(rec.get("industrySectors"))

    raw = {
        "job_types": job_types,
        "sectors": sectors,
        "contract": UNK,
        "country": country,
        "deadline_text": txt(rec.get("applicationsCloseDateDescription")),
        # --- extras the site also gives us ---
        "role": txt((rec.get("role") or {}).get("label")),
        "study_fields": labels(rec.get("studyFields")),
        "degree_types": labels(rec.get("degreeTypes")),
        "work_rights": labels(rec.get("workingRights")),
        "work_mode": txt(rec.get("workMode")),
        "start_date": start_date_text(rec),
        "remote_countries": labels(rec.get("remoteCountries")),
        "opportunity_type_ids": [str(t.get("id")) for t in rec.get("opportunityTypes") or [] if t.get("id")],
        "sector_ids": [str(s.get("id")) for s in rec.get("industrySectors") or [] if s.get("id")],
        "employer_id": str(employer.get("id") or "") or UNK,
        "employer_name": company,
        "employer_url": (SITE + employer["detailPageURL"]) if str(employer.get("detailPageURL") or "").startswith("/") else txt(employer.get("detailPageURL")),
        "salary_min": rec.get("minSalary"),
        "salary_max": rec.get("maxSalary"),
        "salary_currency": ((rec.get("salary") or {}).get("currency") or {}).get("label") or (rec.get("salaryCurrency") or {}).get("label"),
        "salary_rate": (rec.get("salary") or {}).get("rate"),
        "salary_description": txt(rec.get("salaryDescription")),
        "hide_salary": bool(rec.get("hideSalary")),
        "applications_open_date": plain_date(rec.get("applicationsOpenDate")),
        "applications_close_date": closing,
        "applications_close_text": txt(rec.get("applicationsCloseDateDescription")),
        "expired": bool(rec.get("expired")),
        "sponsored": bool(rec.get("sponsored")),
        "accepts_pre_registers": bool(rec.get("acceptsPreRegisters")),
        "overview_summary": txt((rec.get("overview") or {}).get("summary")),
        "detail_path": detail_path or UNK,
        "location_labels": [a.get("label") for a in rec.get("geoAddresses") or [] if a.get("label")],
        "source_api": "prosple search gateway + content API",
        "scraped_at": date.today().isoformat(),
    }
    if node:
        raw["node_created"] = plain_date(node.get("created"))

    job = {
        "job_id": jid,
        "title": title,
        "company": company,
        "location": location,
        "salary": salary_text(rec),
        "description": description_from_node(node),
        "posted_date": posted,
        "closing_date": closing,
        "job_url": job_url,
        "apply_url": apply_url or job_url,
        "raw_record": raw,
    }

    # never lose a stored value
    if old:
        for key in ("title", "company", "location", "salary", "description",
                    "posted_date", "closing_date", "job_url", "apply_url"):
            job[key] = merge_value(job[key], old.get(key))
        job["raw_record"] = merge_raw(raw, old.get("raw_record"))
    return job


def stored_row(conn, jid: str):
    row = conn.execute(
        "SELECT title, company, location, salary, description, posted_date, closing_date,"
        " job_url, apply_url, raw_record FROM jobs WHERE source = ? AND job_id = ?",
        (SOURCE, jid)).fetchone()
    if not row:
        return None
    keys = ("title", "company", "location", "salary", "description", "posted_date",
            "closing_date", "job_url", "apply_url", "raw_record")
    return dict(zip(keys, row))


def needs_details(old: dict | None, args) -> bool:
    # --details is accepted (the dashboard passes it on every update) but means "a normal
    # run": full descriptions are fetched only for new jobs and jobs with no description.
    # --force re-reads every description.
    if old is None or args.force:
        return True
    return old.get("description") in (None, "", UNK)


def list_changed(old: dict, job: dict) -> bool:
    """The site's list is allowed to update these three; anything else is kept."""
    for key in ("title", "closing_date", "salary"):
        new = job.get(key)
        if new in (None, "", UNK):
            continue
        if old.get(key) != new:
            return True
    return job.get("job_url") not in (None, "", UNK) and old.get("job_url") != job.get("job_url")


# --------------------------------------------------------------------------- #
# main
# --------------------------------------------------------------------------- #
def main() -> int:
    parser = base_args("Collect every live job on uk.prosple.com (Prosple UK).", MIN_DELAY, DEFAULT_DELAY)
    parser.add_argument("--details", action="store_true",
                        help="accepted (the dashboard passes it on every update): same as a normal run - "
                             "descriptions are fetched only for new jobs and jobs with no description. "
                             "Use --force to re-read every description")
    parser.add_argument("--worldwide", action="store_true",
                        help="collect Prosple's whole worldwide pool instead of only the jobs "
                             "uk.prosple.com itself publishes (see NOTES.md)")
    args = parser.parse_args()

    run = Run(SOURCE, LABEL, HERE, f"{KEY}.sqlite", f"{KEY}_jobs.csv", args)
    # jobs are saved one by one (so a stopped run keeps its work); WAL + NORMAL keeps
    # ~55k individual commits cheap without changing what is stored
    try:
        run.conn.execute("PRAGMA journal_mode=WAL")
        run.conn.execute("PRAGMA synchronous=NORMAL")
    except sqlite3.Error:
        pass
    http = Http(args.delay, MIN_DELAY, ua=BROWSER_UA,
                headers={"Content-Type": "application/json", "Accept": "application/json",
                         "Origin": SITE, "Referer": f"{SITE}/search-jobs"})

    done = 0
    # the finder hides jobs that are not in job_order (the last complete run's list), so a job listed today is added
    # straight away; a complete run replaces the whole table at the end
    has_live_list = run.conn.execute("SELECT 1 FROM job_order LIMIT 1").fetchone() is not None

    def save_page(found: list) -> None:
        nonlocal done
        for start in range(0, len(found), DETAIL_BATCH):
            chunk = found[start:start + DETAIL_BATCH]
            todo = [jid for jid, _ in chunk if needs_details(stored_row(run.conn, jid), args)]
            details = fetch_details(http, todo) if todo else {}
            for jid, rec in chunk:
                old = stored_row(run.conn, jid)
                node = details.get(jid)
                job = build_job(jid, rec, node, old)
                run.listed(jid)
                if has_live_list:
                    run.conn.execute("INSERT OR IGNORE INTO job_order SELECT ?, MAX(pos) + 1 FROM job_order", (jid,))
                if old is None or args.force or node is not None or list_changed(old, job):
                    run.save(job)
                else:
                    run.skip(job["title"], job["company"])
                done += 1
            run.conn.commit()
            for jid in todo:
                if jid not in details:
                    run.fail(f"job {jid}", "no description returned")

    try:
        stats = collect_jobs(http, args, save_page)
    except Blocked as exc:
        print(f"BLOCKED: {exc}", flush=True)
        return run.finish(complete=False, blocked=True, note=f"blocked by the site: {exc}")
    except KeyboardInterrupt:
        print("\nStopped by the user - everything saved so far is kept.", flush=True)
        return run.finish(complete=False, note="interrupted by the user")
    except Exception as exc:
        print(f"FAILED after {done} jobs: {exc}", flush=True)
        return run.finish(complete=False, note=f"stopped after {done} jobs: {exc}")

    listed_complete = stats["complete"]
    claimed_total = stats["claimed_total"]
    offsite = stats["offsite"]
    pool_unique = stats["pool_unique"]
    uk_only = stats["uk_only"]

    total = len(stats["items"])
    run.total(total)
    floor98 = int(claimed_total * 0.98)
    pool_ok = claimed_total > 0 and pool_unique >= 0.98 * claimed_total
    print(f"read {pool_unique:,} unique jobs in the whole Prosple pool; the site's own per-type counts "
          f"claim {claimed_total:,} live jobs (98% of that is {floor98:,}) - "
          f"{'OK' if pool_ok else 'NOT ENOUGH READ'}", flush=True)
    if offsite:
        print(f"  ({offsite:,} live jobs in Prosple's worldwide pool belong to other country sites "
              f"and were left out)", flush=True)
    if uk_only:
        print(f"  ({uk_only:,} jobs kept because their location is the United Kingdom although the site's "
              f"sitemap does not list them)", flush=True)

    complete = (bool(listed_complete) and pool_ok and not args.limit and done == total)
    if not complete:
        why = []
        if args.limit:
            why.append("--limit")
        if not listed_complete:
            why.append("a search failed or was cut short")
        if not pool_ok:
            why.append(f"only {pool_unique:,} of at least {floor98:,} unique pool jobs were read "
                       f"(98% of the site's own total of {claimed_total:,})")
        if done != total:
            why.append(f"only {done} of {total} jobs were read")
        print(f"  not a complete run ({'; '.join(why) or 'unknown'}) - the saved live list is unchanged",
              flush=True)
    code = run.finish(complete=complete, note="" if complete else "partial run")
    if code == 0 and not complete:
        return 1                      # a run that did not read everything exits 1
    return code


if __name__ == "__main__":
    sys.exit(main())
