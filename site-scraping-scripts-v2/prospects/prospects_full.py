"""Prospects (Jisc) connector: a copy of prospects.py (left as it was) used by the Prospects dashboard (finder_prospects).

Changes from prospects.py (23 Nov 2026):
  - jobs already stored are not opened again (same as before), but their closing date, salary and location are updated
    from the list the run downloads anyway (no extra requests). Prospects extends deadlines: without this, 9 live jobs
    showed as closed because their stored deadline had passed.
  - one line per job with [new] / [refreshed] / [dates], as the other connectors print.
  - the "seen again today" stamps (last_seen) are saved before the database is closed (common.flush_seen).
  - PROSPECTS_DB can point at a test copy of the database.

Prospects (Jisc) connector.

Prospects exposes an unauthenticated JSON search API behind its Angular search
page (found 1 Nov 2026):

    GET https://www.prospects.ac.uk/api/jobs?careers=173&region=53&page=0&size=20&sortBy=dp

Facet parameter names are the same ones the site's own search results URL uses:
``careers`` (sector), ``region`` (location), ``advert_top`` (type of work) and
``salary_annual_selection`` (salary band).  Values are the site's ``tnr`` ids and
can be comma-separated to OR them.

Inventory comes from the API.  Descriptions come from each job's detail page
(schema.org JobPosting JSON-LD).  Results are stored in this site's own database
and CSV, not the shared one.
"""
import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402


SOURCE = "prospects"
BASE = "https://www.prospects.ac.uk"
API_JOBS = f"{BASE}/api/jobs"
API_SECTORS = f"{BASE}/api/job_sectors_with_facet_count"
API_TAXONOMY = (
    f"{BASE}/api/taxonomy/categories"
    "?subject_categories=ADVERT_TOP,REGION,SALARY_ANNUAL_SELECTION&subject_categories_groups=CAREERS"
)
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json, text/html"}

DB_FILE = os.environ.get("PROSPECTS_DB") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "prospects_jobs.sqlite")
CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(DB_FILE)), "prospects_jobs.csv")
CSV_COLUMNS = ["Job ID", "Title", "Company", "Location", "Salary", "Posted Date", "Closing Date", "Link"]

MAX_PAGE_SIZE = 1000
DEFAULT_DELAY = 0.25

LD_JSON_RE = re.compile(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.S)


def fetch_json(session, url, params=None):
    response = session.get(url, params=params, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return response.json()


def fetch_text(session, url):
    response = session.get(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"}, timeout=30)
    response.raise_for_status()
    return response.text, response.url


def load_taxonomy(session):
    sectors = fetch_json(session, API_SECTORS).get("sectors", [])
    taxonomy = fetch_json(session, API_TAXONOMY)
    return {
        "sector": sectors,
        "region": taxonomy.get("REGION", []),
        "type": taxonomy.get("ADVERT_TOP", []),
        "salary": taxonomy.get("SALARY_ANNUAL_SELECTION", []),
    }


def resolve(values, catalogue, label):
    """Map text or numeric values onto the site's tnr ids."""
    by_text = {str(item.get("text", "")).strip().lower(): item.get("tnr") for item in catalogue}
    resolved = []
    for value in values:
        text = str(value).strip()
        if text.isdigit():
            resolved.append(text)
        elif text.lower() in by_text:
            resolved.append(str(by_text[text.lower()]))
        else:
            valid = ", ".join(sorted(by_text))
            raise SystemExit(f"Unknown {label} {value!r}. Valid values: {valid}")
    return resolved


def api_params(filters, page, size, sort):
    params = {"page": page, "size": size, "sortBy": sort}
    for key, values in filters.items():
        if values:
            params[key] = ",".join(values)
    return params


def fetch_matching(session, filters, sort, delay):
    """Return (total, jobs) for every result matching the filters."""
    jobs, page, total = [], 0, None
    while True:
        data = fetch_json(session, API_JOBS, api_params(filters, page, MAX_PAGE_SIZE, sort))
        total = data.get("totalNumberOfJobs", 0)
        batch = data.get("jobs") or []
        jobs.extend(batch)
        print(f"  Fetched list page {page + 1}: {len(jobs)} of {total} jobs", flush=True)
        if data.get("lastPage") or not batch:
            break
        page += 1
        if delay:
            time.sleep(delay)
    return total, jobs


def fetch_page(session, filters, page, size, sort):
    data = fetch_json(session, API_JOBS, api_params(filters, page, size, sort))
    return data.get("totalNumberOfJobs", 0), data.get("jobs") or []


def job_posting(page_html):
    for block in LD_JSON_RE.findall(page_html):
        try:
            data = json.loads(block.strip(), strict=False)
        except ValueError:
            continue
        items = data if isinstance(data, list) else [data]
        for item in items:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return {}


def date_only(value):
    if not value:
        return ""
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(value / 1000).date().isoformat()
        except (ValueError, OSError):
            return ""
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return str(value)[:10]


def salary_text(item, posting):
    text = (item.get("salary") or {}).get("text") or (item.get("salaryRange") or {}).get("text") or ""
    if text:
        return common.clean(text)
    base = posting.get("baseSalary") or {}
    value = base.get("value") or {}
    if isinstance(value, dict):
        low, high = value.get("minValue"), value.get("maxValue")
        if low or high:
            if low and high and str(low) != str(high):
                return f"£{low} - £{high}"
            return f"£{high or low}"
    return ""


def location_text(item):
    regions = [entry.get("text") for entry in item.get("location") or [] if entry.get("text")]
    return "; ".join(dict.fromkeys(regions))


def job_url(item):
    return f"{BASE}/graduate-jobs/{item.get('jobSlug', 'job')}-{item['id']}"


def to_job(item, posting):
    employer = (item.get("employer") or {}).get("name") or (item.get("employerKeyword") or {}).get("text")
    return {
        "job_id": str(item["id"]),
        "source": SOURCE,
        "title": common.clean(item.get("title")),
        "company": common.clean(employer),
        "location": location_text(item),
        "salary": salary_text(item, posting),
        "description": common.clean(posting.get("description", "")),
        "posted_date": date_only(posting.get("datePosted")),
        "closing_date": date_only(item.get("closingDate")) or date_only(posting.get("validThrough")),
        "job_url": job_url(item),
        "apply_url": f"{BASE}/redirect/job/apply/{item['id']}",
        "raw_record": json.dumps({"api": item, "job_posting": posting}, ensure_ascii=False),
    }


FACET_PARAMS = {"sector": "careers", "region": "region", "type": "advert_top", "salary": "salary_annual_selection"}


def tag_jobs(session, conn, taxonomy, delay):
    """Ask the site which jobs belong to each sector/region/type/salary value and store the answer.

    One list request per value, no detail pages.  The site, not us, decides membership
    (e.g. which region Barnstaple is in), so these tags match what its own filters show.
    """
    todo = [(facet, item) for facet in FACET_PARAMS for item in taxonomy[facet]]
    rows = []
    for number, (facet, item) in enumerate(todo, start=1):
        _, jobs = fetch_matching(session, {FACET_PARAMS[facet]: [str(item["tnr"])]}, "dp", 0)
        rows += [(str(job["id"]), facet, str(item["tnr"]), item["text"]) for job in jobs]
        print(f"  [{number}/{len(todo)}] tagged {facet}: {item['text']} ({len(jobs)} jobs)", flush=True)
        if delay:
            time.sleep(delay)
    conn.execute("CREATE TABLE IF NOT EXISTS job_tags (job_id TEXT NOT NULL, facet TEXT NOT NULL, "
                 "tnr TEXT NOT NULL, value TEXT, PRIMARY KEY (job_id, facet, tnr))")
    conn.execute("DELETE FROM job_tags")
    conn.executemany("INSERT OR IGNORE INTO job_tags VALUES (?, ?, ?, ?)", rows)
    conn.commit()
    return len(rows)


def list_update(conn, item):
    """A stored job seen again in the list: copy the list's closing date, salary and location if they changed.
    Returns True if anything changed. The description and posted date stay as read from the job page."""
    jid = str(item["id"])
    row = conn.execute("SELECT closing_date, salary, location, raw_record FROM jobs WHERE source=? AND job_id=?", (SOURCE, jid)).fetchone()
    if not row:
        return False
    try:
        raw = json.loads(row[3] or "{}")
    except ValueError:
        raw = {}
    posting = raw.get("job_posting") or {}
    closing = date_only(item.get("closingDate")) or date_only(posting.get("validThrough")) or row[0]
    salary = salary_text(item, posting) or row[1]
    location = location_text(item) or row[2]
    if (closing, salary, location) == tuple(row[:3]):
        return False
    raw["api"] = item
    conn.execute("UPDATE jobs SET closing_date=?, salary=?, location=?, raw_record=? WHERE source=? AND job_id=?",
                 (closing, salary, location, json.dumps(raw, ensure_ascii=False), SOURCE, jid))
    return True


def export_csv(conn):
    rows = conn.execute(
        "SELECT job_id, title, company, location, salary, posted_date, closing_date, job_url "
        "FROM jobs WHERE source = ? ORDER BY rowid ASC",
        (SOURCE,),
    ).fetchall()
    tmp = CSV_FILE + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:  # BOM so Excel reads £ correctly
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)
        for job_id, title, company, location, salary, posted, closing, url in rows:
            writer.writerow([
                job_id,
                title or "",
                company or "",
                location or "",
                salary or "",
                (posted or "")[:10],
                (closing or "")[:10],
                url or "",
            ])
    os.replace(tmp, CSV_FILE)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description="Fetch Prospects jobs into prospects_jobs.sqlite and .csv.")
    parser.add_argument("--all", action="store_true", help="scrape every matching job (default when no limit/page)")
    parser.add_argument("--limit", type=int, help="first N jobs from the (filtered) list")
    parser.add_argument("--start", type=int, default=1, help="1-based job to start at (default: 1)")
    parser.add_argument("--page", type=int, help="fetch one API page (0-based)")
    parser.add_argument("--page-size", type=int, default=20, help="jobs per page with --page (default: 20)")
    parser.add_argument("--sector", action="append", default=[], help="sector name or tnr; repeatable")
    parser.add_argument("--region", action="append", default=[], help="region name or tnr; repeatable")
    parser.add_argument("--type", dest="work_type", action="append", default=[], help="type of work name or tnr; repeatable")
    parser.add_argument("--salary", action="append", default=[], help="salary band name or tnr; repeatable")
    parser.add_argument("--keyword", default="", help="keyword search")
    parser.add_argument("--sort", default="dp", choices=["dp", "rl"], help="dp = date posted, rl = relevance")
    parser.add_argument("--delay", type=float, default=DEFAULT_DELAY, help="seconds between requests (default: 0.25)")
    parser.add_argument("--force", action="store_true", help="re-fetch jobs already stored")
    parser.add_argument("--tag-only", action="store_true", help="only refresh sector/region/type/salary tags for stored jobs")
    parser.add_argument("--preview", action="store_true", help="do not write to the database or CSV")
    parser.add_argument("--list", dest="list_only", action="store_true", help="print the selected jobs and stop")
    parser.add_argument("--show-total", action="store_true", help="print how many jobs match and stop")
    args = parser.parse_args()

    if args.start < 1:
        parser.error("--start must be 1 or greater")
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be positive")
    if args.page is not None and args.page < 0:
        parser.error("--page must be 0 or greater")
    if not 3 <= args.page_size <= MAX_PAGE_SIZE:
        parser.error(f"--page-size must be between 3 and {MAX_PAGE_SIZE} (the API rejects 1 or 2)")
    if args.page is not None and (args.limit is not None or args.start != 1):
        parser.error("--page cannot be combined with --limit or --start")

    session = requests.Session()
    print("Loading Prospects facets…")
    taxonomy = load_taxonomy(session)
    if args.tag_only:
        conn = common.init_db(DB_FILE)
        print(f"Tagged {tag_jobs(session, conn, taxonomy, args.delay)} job/category pairs.")
        conn.close()
        return
    filters = {
        "careers": resolve(args.sector, taxonomy["sector"], "sector"),
        "region": resolve(args.region, taxonomy["region"], "region"),
        "advert_top": resolve(args.work_type, taxonomy["type"], "type of work"),
        "salary_annual_selection": resolve(args.salary, taxonomy["salary"], "salary band"),
    }
    if args.keyword.strip():
        filters["keyword"] = [args.keyword.strip()]
    active = {key: values for key, values in filters.items() if values}
    if active:
        print(f"  Filters: {active}")

    if args.page is not None:
        total, jobs = fetch_page(session, filters, args.page, args.page_size, args.sort)
        print(f"Page {args.page} ({args.page_size} per page): {len(jobs)} of {total} matching jobs")
    else:
        total, jobs = fetch_matching(session, filters, args.sort, args.delay)
        print(f"{total} matching jobs on Prospects")
        start = args.start - 1
        if args.limit is not None:
            jobs = jobs[start:start + args.limit]
        else:
            jobs = jobs[start:]
        print(f"Selected jobs {args.start}–{args.start + len(jobs) - 1 if jobs else 0} ({len(jobs)})")

    if args.show_total:
        return

    if args.list_only:
        for number, item in enumerate(jobs, start=1):
            print(f"  {number:>3}. {item.get('title')} — {(item.get('employer') or {}).get('name') or '_unknown_'} | "
                  f"{location_text(item) or '_unknown_'} | {(item.get('salary') or {}).get('text') or '_unknown_'} | id {item['id']}")
        return

    conn = common.init_db(DB_FILE)  # this site has its own database
    print(f"  Database: {DB_FILE}")
    print(f"  CSV:      {CSV_FILE}")

    # Whole unfiltered list = what the site shows right now, in the site's order (drives Live/Archived + dashboard order).
    full = not active and args.page is None and args.limit is None and args.start == 1
    if full and not args.preview:
        conn.execute("CREATE TABLE IF NOT EXISTS job_order (job_id TEXT PRIMARY KEY, pos INTEGER NOT NULL)")
        conn.execute("DELETE FROM job_order")
        conn.executemany("INSERT OR IGNORE INTO job_order VALUES (?, ?)",
                         [(str(item["id"]), n) for n, item in enumerate(jobs)])
        conn.commit()

    new = refreshed = skipped = failed = dated = 0
    try:
        for number, item in enumerate(jobs, start=1):
            job_id = str(item["id"])
            known = common.is_known(conn, SOURCE, job_id)
            if known and not args.force:
                skipped += 1
                if not args.preview and list_update(conn, item):
                    dated += 1
                    print(f"  [{number}/{len(jobs)}] [dates] {common.clean(item.get('title'))} - closing date now "
                          f"{date_only(item.get('closingDate')) or 'not stated'}", flush=True)
                continue

            posting = {}
            try:
                detail_html, _ = fetch_text(session, job_url(item))
                posting = job_posting(detail_html)
            except requests.RequestException as exc:
                print(f"    ! detail failed for {job_id}: {exc}", file=sys.stderr)
                failed += 1

            job = to_job(item, posting)
            print(f"  [{number}/{len(jobs)}] [{'refreshed' if known else 'new'}] {job['title']} — {job['company'] or '_unknown_'} | {job['location'] or '_unknown_'}", flush=True)
            if args.preview:
                continue
            common.save_job(conn, job)
            if known:
                refreshed += 1
            else:
                new += 1
            if args.delay:
                time.sleep(args.delay)
    except KeyboardInterrupt:
        print("\nInterrupted.")

    # ponytail: tags of already-stored jobs are not refreshed on no-change runs (saves ~64 requests); --force or --tag-only does.
    if not args.preview and (new or args.force or not full):
        print("\nTagging jobs by sector, region, type of work and salary…")
        tag_jobs(session, conn, taxonomy, args.delay)
    common.flush_seen(conn)
    conn.commit()
    total_rows = export_csv(conn) if not args.preview else 0
    conn.close()
    print("\n--- Prospects run summary ---")
    if args.preview:
        print(f"Preview only: {len(jobs)} jobs shown; no database rows changed.")
    else:
        print(f"New jobs saved: {new}   Refreshed: {refreshed}   Already had (skipped): {skipped}"
              + (f" ({dated} with a changed closing date, salary or place)" if dated else "")
              + (f"   Detail failures: {failed}" if failed else ""))
        print(f"Rows in {os.path.basename(DB_FILE)}: {total_rows} (CSV rewritten)")


if __name__ == "__main__":
    main()
