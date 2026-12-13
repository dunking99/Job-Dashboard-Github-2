"""Fetch eFinancialCareers jobs into efinancialcareers.sqlite (+ two CSVs).

efinancialcareers_full.py is a COPY of efinancialcareers.py (which stays unchanged), run by the Job Finder
(finder_efinancialcareers, port 8511). The only change: EFC_DB can point at a test copy of the database; the two
CSVs are then written next to that copy, so a test never overwrites the real CSVs.
No job-page fetch is needed: the search service already returns the whole advert (checked 24 Nov on 3 jobs: the
stored text starts and ends exactly like the JobPosting text on the job page).

Uses the site's own public search service (the same JSON the website's job list loads).
No login, cookies or API key. Plain requests, no browser.

--scope graduate (default): the three Seniority levels Intern/Graduate, Junior and
Analyst, ALL countries (about 8,480 jobs; the site's list is worldwide, UK first). Each level is
fetched as its own series so every job can be tagged with its seniority. Country is stored too,
so the list can be filtered later.

--scope all (about 70,000 jobs, 6 Nov): runs the graduate series first (so those jobs keep their
Intern/Graduate / Junior / Analyst tag), then everything else. The site shows at most 10,000 results
per search, so the full list is cut into slices (job type, then region, then country, then seniority)
until each slice is under 10,000. Jobs are de-duplicated by job id; the total is compared with the
site's own total at the end.

Two CSVs: efinancialcareers_graduate_jobs.csv (jobs tagged with the three graduate levels) and,
for --scope all, efinancialcareers_all_jobs.csv (every stored job).

Run it again every few days: new jobs are added ("new"), known ones are updated
("refreshed"), and first_seen / last_seen are kept. Jobs that were NOT seen in a complete run
are only reported, never deleted (closing rules are decided later).

Exit codes: 0 ok, 1 error / interrupted, 2 blocked (403/429/503 or not JSON; stops, no retry).
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402


SOURCE = "efinancialcareers"
SITE = "https://www.efinancialcareers.co.uk"
SEARCH_URL = "https://job-search-ui.efinancialcareers.com/v1/efc/jobs/search"
HERE = Path(__file__).parent
DB_FILE = os.environ.get("EFC_DB") or str(HERE / "efinancialcareers.sqlite")
OUT = Path(DB_FILE).parent        # CSVs go next to the database (the real folder, or a test copy's folder)
CSV_GRADUATE = str(OUT / "efinancialcareers_graduate_jobs.csv")
CSV_ALL = str(OUT / "efinancialcareers_all_jobs.csv")

# value sent to the site -> name shown on the site's Seniority filter
LEVELS = {"INTERN_GRADUATE": "Intern/Graduate", "JUNIOR": "Junior", "ANALYST": "Analyst"}
PAGE_SIZE = 1000        # tested 6 Nov: sizes up to 1000 work (page 10 OK, page 11 = HTTP 400, so 10,000 per search)
RESULT_CAP = 10000       # tested 6 Nov: page 100 (size 100) works, page 101 gives HTTP 400
SENIORITY = {**LEVELS, "ASSOCIATE_MID_LEVEL": "ASSOCIATE_MID_LEVEL", "AVP_SENIOR": "AVP_SENIOR", "VP_PRINCIPAL": "VP_PRINCIPAL",
             "SVP_HEAD_OF": "SVP_HEAD_OF", "DIRECTOR": "DIRECTOR", "MANAGING_DIRECTOR": "MANAGING_DIRECTOR", "C_SUITE": "C_SUITE"}
# Countries the site's location filter is known to use ("Region/Country"); the filter list does not show them.
KNOWN_COUNTRIES = {
    "Europe": ["United Kingdom", "Germany", "France", "Netherlands", "Poland", "Switzerland", "Luxembourg", "Ireland", "Belgium",
               "Austria", "Italy", "Romania", "Bulgaria", "Slovakia", "Spain", "Portugal", "Sweden", "Denmark", "Norway", "Finland",
               "Czech Republic", "Czechia", "Hungary", "Greece", "Cyprus", "Malta", "Lithuania", "Latvia", "Estonia", "Croatia", "Slovenia",
               "Serbia", "Ukraine", "Turkey", "Monaco", "Liechtenstein", "Jersey", "Guernsey", "Isle of Man", "Gibraltar"],
    "North America": ["United States", "Canada", "Puerto Rico", "Mexico", "Costa Rica", "Bermuda", "Cayman Islands"],
    "Asia": ["Singapore", "India", "Hong Kong", "Philippines", "Malaysia", "Japan", "China", "Sri Lanka", "Israel", "Taiwan",
             "Indonesia", "South Korea", "Vietnam", "Thailand", "Pakistan", "Bangladesh", "Kazakhstan"],
    "Australasia": ["Australia", "New Zealand"],
    "Gulf": ["United Arab Emirates", "Saudi Arabia", "Qatar", "Kuwait", "Bahrain", "Oman"],
    "Africa": ["South Africa", "Nigeria", "Kenya", "Egypt", "Morocco", "Mauritius"],
    "South America": ["Brazil", "Argentina", "Chile", "Colombia"],
}
HEADERS = {"User-Agent": "PersonalJobFinder/1.0", "Accept": "application/json"}


class Blocked(Exception):
    pass


def init_extra(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS job_tags (job_id TEXT NOT NULL, kind TEXT NOT NULL, value TEXT NOT NULL, "
                 "PRIMARY KEY (job_id, kind, value))")
    conn.execute("CREATE TABLE IF NOT EXISTS job_seen (job_id TEXT PRIMARY KEY, first_seen TEXT NOT NULL, last_seen TEXT NOT NULL)")
    conn.commit()


def date_only(value):
    return (value or "")[:10] or common.UNK


def to_job(item):
    job_id = str(item.get("jobId") or "")
    loc = item.get("jobLocation") or {}
    min_s, max_s = item.get("minSalary"), item.get("maxSalary")
    try:
        lo, hi = float(min_s or 0), float(max_s or 0)
    except ValueError:
        lo = hi = 0
    symbol = {"GBP": "£", "USD": "$", "EUR": "€"}.get(item.get("salaryCurrency"), "")
    salary = (item.get("salary") or "").strip() or (common.money(lo, hi, symbol) if symbol else "") or common.UNK
    url = SITE + (item.get("detailsPageUrl") or "").split("?")[0]
    return {
        "job_id": job_id,
        "source": SOURCE,
        "title": common.clean(item.get("title")) or common.UNK,
        "company": common.clean(item.get("companyName")) or common.UNK,
        "location": loc.get("displayName") or common.UNK,
        "salary": salary,
        "description": common.clean(item.get("description")) or common.clean(item.get("summary")) or common.UNK,
        "posted_date": date_only(item.get("postedDate")),
        "closing_date": date_only(item.get("expirationDate")),
        "job_url": url,
        "apply_url": url,  # the API gives no separate apply link
        "raw_record": json.dumps(item, ensure_ascii=False),
    }


def tags_for(item, level_name):
    loc = item.get("jobLocation") or {}
    tags = [("seniority", level_name)] if level_name else []
    if loc.get("country"):
        tags.append(("country", loc["country"]))
    if item.get("positionType"):
        tags.append(("job_type", item["positionType"]))
    if item.get("employmentType"):
        tags.append(("employment_type", item["employmentType"]))
    if item.get("workArrangementType"):
        tags.append(("work_arrangement", item["workArrangementType"]))
    for sector in item.get("sectors") or []:
        tags.append(("sector", sector))
    return tags


class Stop(Exception):
    """--limit reached."""


def fetch(session, filters, page, page_size=PAGE_SIZE, sort=None, facets=None, tries=3):
    """One search page. 403/429/503 or a non-JSON answer = blocked (stop, no retry). Dropped connections: retry."""
    params = {"pageSize": page_size, "page": page, "countryCode2": "GB", **filters}
    if sort:
        params["sortBy"] = sort
    if facets:
        params["facets"] = facets
    last = None
    for attempt in range(1, tries + 1):
        try:
            resp = session.get(SEARCH_URL, params=params, headers=HEADERS, timeout=45, allow_redirects=False)
        except requests.RequestException as exc:
            last = exc
            time.sleep(3 * attempt)
            continue
        if resp.status_code in (403, 429, 503):
            raise Blocked(f"HTTP {resp.status_code}")
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code} for {filters} page {page}")
        try:
            data = resp.json()
        except ValueError:
            raise Blocked("answer was not JSON (a check page?)")
        if "data" not in data or "meta" not in data:
            raise RuntimeError(f"unexpected answer shape: keys {list(data)[:6]}")
        return data
    raise RuntimeError(f"connection failed {tries} times: {last}")


class Run:
    def __init__(self, args, conn, session):
        self.args, self.conn, self.session = args, conn, session
        self.seen = set()
        self.new = self.refreshed = 0
        self.complete = True

    def pause(self):
        time.sleep(self.args.delay)

    def total(self, filters):
        data = fetch(self.session, filters, 1, page_size=1)
        self.pause()
        return data["meta"].get("totalResults", 0)

    def facet(self, filters, name):
        data = fetch(self.session, filters, 1, page_size=1, facets=name)
        self.pause()
        for f in data["meta"].get("facetQueryResults", []):
            if f.get("facetName") == name:
                return [(x["value"], x["count"]) for x in f["facetResults"]]
        return []

    def handle(self, item, tag_name):
        job_id = str(item.get("jobId") or "")
        if not job_id:
            return None
        first_time = job_id not in self.seen
        self.seen.add(job_id)
        status = "preview"
        if self.conn is not None:
            known = common.is_known(self.conn, SOURCE, job_id)
            if first_time:
                if known:
                    self.refreshed += 1
                else:
                    self.new += 1
            common.save_job(self.conn, to_job(item))
            for kind, value in tags_for(item, tag_name):
                self.conn.execute("INSERT OR IGNORE INTO job_tags (job_id, kind, value) VALUES (?, ?, ?)", (job_id, kind, value))
            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            self.conn.execute("INSERT INTO job_seen (job_id, first_seen, last_seen) VALUES (?, ?, ?) "
                              "ON CONFLICT(job_id) DO UPDATE SET last_seen = excluded.last_seen", (job_id, now, now))
            status = "refreshed" if known else "new"
        if first_time:
            loc = (item.get("jobLocation") or {}).get("displayName", "?")
            print(f"  {len(self.seen):>5}. [{status}] {common.clean(item.get('title'))} - {common.clean(item.get('companyName'))} ({loc})", flush=True)
        return first_time

    def read(self, filters, label, tag_name=None, sort=None):
        """Read one slice page by page (at most RESULT_CAP results). Returns the set of job ids read."""
        ids = set()
        page = 1
        while True:
            data = fetch(self.session, filters, page, sort=sort)
            meta = data["meta"]
            items = data["data"] or []
            reported = meta.get("totalResults", "?")
            if page == 1:
                print(f"-- {label}: the site reports {reported} jobs", flush=True)
            for item in items:
                self.handle(item, tag_name)
                if item.get("jobId"):
                    ids.add(str(item["jobId"]))
                if self.args.limit and len(self.seen) >= self.args.limit:
                    if self.conn is not None:
                        self.conn.commit()
                    self.complete = False
                    raise Stop()
            if self.conn is not None:
                self.conn.commit()
            print(f"[{len(ids)}/{reported}] {label} page {page}: {len(items)} results", flush=True)
            last_page = min(meta.get("pageCount") or 0, RESULT_CAP // PAGE_SIZE)
            if not items or page >= last_page or (self.args.pages and page >= self.args.pages):
                if self.args.pages and page < last_page:
                    self.complete = False
                break
            page += 1
            self.pause()
        self.pause()
        if isinstance(reported, int) and self.complete and len(ids) < min(reported, RESULT_CAP):
            print(f"WARNING: {label}: read {len(ids)} different jobs but the site reported {reported} "
                  f"(the list can shift while it is being read). Continuing.", file=sys.stderr)
        return ids

    def collect(self, filters, label, tag_name=None):
        """Read the whole slice, cutting it into smaller slices when the site would stop at 10,000."""
        total = self.total(filters)
        if total == 0:
            return
        if total <= RESULT_CAP:
            self.read(filters, label, tag_name)
            return
        print(f"-- {label}: {total} jobs is above the {RESULT_CAP} limit, cutting it into smaller slices", flush=True)
        if "filters.positionType" not in filters:
            parts = [({**filters, "filters.positionType": v}, f"{label} / {v}", tag_name, n) for v, n in self.facet(filters, "positionType")]
        elif "filters.locationPath" not in filters:
            parts = [({**filters, "filters.locationPath": v}, f"{label} / {v}", tag_name, n) for v, n in self.facet(filters, "locationPath")]
        elif "/" not in filters["filters.locationPath"]:
            region = filters["filters.locationPath"]
            parts = []
            for country in KNOWN_COUNTRIES.get(region, []):
                f = {**filters, "filters.locationPath": f"{region}/{country}"}
                n = self.total(f)
                if n:
                    parts.append((f, f"{label} / {country}", tag_name, n))
        elif "filters.seniority" not in filters:
            parts = [({**filters, "filters.seniority": v}, f"{label} / {SENIORITY.get(v, v)}", SENIORITY.get(v, v), n)
                     for v, n in self.facet(filters, "seniority")]
        else:
            parts = []
        covered = sum(p[3] for p in parts)
        for f, lab, tag, n in parts:
            self.collect(f, lab, tag)
        if covered < total:
            left = total - covered
            if "filters.locationPath" in filters and "/" in filters["filters.locationPath"] and total <= 2 * RESULT_CAP:
                print(f"-- {label}: {left} jobs fall outside the slices; reading the slice newest-first and in the site's order to catch them", flush=True)
                self.read(filters, label + " (site order)", tag_name)
                self.read(filters, label + " (newest first)", tag_name, sort="date")
            else:
                print(f"NOTE: {label}: {left} jobs are not in any slice (probably no country given); not reachable this way.", flush=True)


def export_graduate_csv(conn):
    import csv
    names = tuple(LEVELS.values())
    q = ("SELECT " + ", ".join("j." + c for c in common.CSV_COLUMNS) + " FROM jobs j WHERE j.source = ? AND j.job_id IN "
         "(SELECT job_id FROM job_tags WHERE kind = 'seniority' AND value IN (?, ?, ?)) ORDER BY j.rowid ASC")
    rows = conn.execute(q, (SOURCE, *names)).fetchall()
    tmp = CSV_GRADUATE + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(common.CSV_COLUMNS)
        w.writerows([["" if v is None else v for v in r] for r in rows])
    import os
    os.replace(tmp, CSV_GRADUATE)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description="Fetch eFinancialCareers jobs (graduate levels, or everything).")
    parser.add_argument("--scope", choices=["graduate", "all"], default="graduate",
                        help="graduate = Intern/Graduate, Junior, Analyst (~8,500, default); all = every job (~70,000)")
    parser.add_argument("--levels", nargs="+", choices=list(LEVELS), default=list(LEVELS),
                        help="which graduate Seniority levels (default: all three)")
    parser.add_argument("--pages", type=int, default=0, help="max pages per slice (0 = all, default)")
    parser.add_argument("--limit", type=int, default=0, help="stop after this many jobs in total (0 = no limit)")
    parser.add_argument("--delay", type=float, default=2.0, help="seconds between requests (can only be raised; minimum 2)")
    parser.add_argument("--preview", action="store_true", help="fetch and print only; do not write the database or CSV")
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="replace")
    if args.pages < 0 or args.limit < 0:
        parser.error("--pages and --limit cannot be negative")
    args.delay = max(args.delay, 2.0)

    run_start = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    conn = None
    if not args.preview:
        conn = common.init_db(DB_FILE)
        init_extra(conn)
    session = requests.Session()
    session.trust_env = False  # ignore proxy settings
    run = Run(args, conn, session)

    print(f"eFinancialCareers - scope: {args.scope}; page size {PAGE_SIZE}; delay {args.delay}s", flush=True)
    code = 0
    site_total = None
    try:
        for level in args.levels:
            run.read({"filters.seniority": level}, LEVELS[level], LEVELS[level])
        if args.scope == "all":
            site_total = run.total({})
            print(f"== All jobs: the site reports {site_total}", flush=True)
            run.collect({}, "All")
    except Stop:
        print("\n--limit reached.")
    except KeyboardInterrupt:
        print("\nInterrupted.")
        code = 1
        run.complete = False
    except Blocked as exc:
        print(f"\nBLOCKED: {exc}. Stopping without retry.", file=sys.stderr)
        code = 2
        run.complete = False
    except (requests.RequestException, ValueError, RuntimeError) as exc:
        print(f"\nFATAL: {type(exc).__name__}: {exc}", file=sys.stderr)
        code = 1
        run.complete = False

    unseen = None
    if conn is not None:
        conn.commit()
        if run.complete and code == 0 and args.scope == "all" and len(args.levels) == len(LEVELS):
            unseen = conn.execute("SELECT COUNT(*) FROM job_seen WHERE last_seen < ?", (run_start,)).fetchone()[0]
        try:
            n = export_graduate_csv(conn)
            print(f"Wrote {Path(CSV_GRADUATE).name}: {n} graduate-level jobs.")
            if args.scope == "all":
                n = common.export_csv(conn, SOURCE, CSV_ALL)
                print(f"Wrote {Path(CSV_ALL).name}: {n} jobs.")
        except PermissionError:
            print("WARNING: could not update a CSV (is it open in Excel?). Close it and run again to refresh the CSVs.", file=sys.stderr)
        conn.close()
    if args.scope == "all" and run.complete and isinstance(site_total, int) and len(run.seen) < site_total:
        print(f"WARNING: read {len(run.seen)} different jobs but the site reports {site_total} in total "
              f"({site_total - len(run.seen)} short; the list changes while it is read, or some jobs are out of reach).", file=sys.stderr)
    if args.preview:
        print(f"Summary: preview only, {len(run.seen)} unique jobs read; nothing written.")
    else:
        extra = f" {unseen} stored jobs were not in this complete run (kept, not deleted)." if unseen is not None else ""
        tot = f" of {site_total} reported by the site" if site_total else ""
        print(f"Summary: {run.new} new, {run.refreshed} refreshed, {len(run.seen)} unique read{tot}.{extra}")
    sys.exit(code)


if __name__ == "__main__":
    main()
