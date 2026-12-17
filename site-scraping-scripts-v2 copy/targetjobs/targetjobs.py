"""Fetch TARGETjobs listings into targetjobs.sqlite (+ targetjobs_jobs.csv).

Uses the site's own public search service.  No login, cookies, or API key are
needed.  Keep runs light: a page can contain up to 1,000 listings.
"""
import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402


SOURCE = "targetjobs"
SEARCH_URL = "https://targetjobs.co.uk/ext/svc/inferno-search-service-1-0/search"
DEFAULT_PAGE_SIZE = 1000
MAX_PAGE_SIZE = 5000  # tested by the project on 29 Oct 2026
HERE = Path(__file__).parent
DB_FILE = str(HERE / "targetjobs.sqlite")
CSV_FILE = str(HERE / "targetjobs_jobs.csv")

# Do not request application_email: it may contain a person's contact details
# and is not needed for the job finder.
FIELDS = [
    "nid", "uuid", "url", "promoted", "title", "featured", "location",
    "type", "body", "application_url", "application_deadline_date",
    "opportunity_start_date", "salary_upper", "salary_lower", "currency",
    "regions", "opportunity_type", "organisation_name",
    "parent_organisation_title",
    "source_organisation_name", "pre_register", "application_open", "free_job",
    "scraped_job", "external_id", "sectors", "city", "changed",
]


# The site's "Sort by" menu -> request sort. Observed 5 Nov: Latest sends publish_date desc (URL ?sort=publish_desc).
# "ending" (?sort=application_deadline_asc) and "relevant" (?sort=score_descending) are checked against the site's order, see spec 1.11.
SORTS = {
    "default": ("Default (the site's shuffled order; changes every request)",
                [{"field": "free_job", "value": "asc"}, {"field": "random_1000", "value": "asc"}]),
    "relevant": ("Most relevant", [{"field": "search_api_relevance", "value": "desc"}]),
    "latest": ("Latest", [{"field": "publish_date", "value": "desc"}]),
    "ending": ("Ending soonest", [{"field": "application_deadline_date", "value": "asc"}]),
}


def ask_sort():
    """Ask which list to scrape (terminal only); anything else, e.g. the dashboard, gets Latest."""
    if not sys.stdin.isatty():
        return "latest"
    names = list(SORTS)
    print("Which list do you want to scrape?")
    for number, name in enumerate(names, start=1):
        print(f"  {number}. {SORTS[name][0]}")
    while True:
        try:
            answer = input("Type 1-4 (Enter = Default): ").strip()
        except EOFError:  # no keyboard attached (Windows reports NUL as a terminal)
            return "latest"
        if not answer:
            return "default"
        if answer.isdigit() and 1 <= int(answer) <= len(names):
            return names[int(answer) - 1]


# The site's Sector dropdown shows only these 22 (read from the page 5 Nov). The data also holds ~130 sub-sectors
# (Tax, Fintech...) which the dropdown hides, so the question flow limits the list to these.
TOP_SECTORS = {
    "Accounting & finance", "Agriculture, animals & plants", "Banking, insurance & financial services",
    "Charity, public & civil service", "Consulting", "Creative arts & design", "Engineering",
    "Hospitality, sport, leisure & tourism", "HR & recruitment", "Investment banking & fund management",
    "Languages, libraries & culture", "Law", "Management & business", "Marketing, advertising & PR",
    "Media, journalism & publishing", "Medical, healthcare & dental", "Procurement & supply chain",
    "Property, construction & QS", "Retail, business & commercial services", "Science, R&D, food industry",
    "Teaching & education", "Technology",
}


def facet_counts(session, keywords, filters):
    """One live request: (total results, {facet field: {value: count}}) for the current search + filters.
    A facet's own field ignores its own filter, exactly like the site's dropdowns (checked 5 Nov)."""
    data = fetch(session, payload(keywords, 1, 0, "latest", filters, with_facets=True))["search"]
    counts = {f["name"]: {json.loads(v["filter"]): int(v["count"]) for v in f["values"]} for f in data.get("facets", [])}
    return int(data.get("result_count", 0)), counts


def pick(title, counts, search=False, alphabetical=False):
    """Show 'n. value (count)' and return the chosen values ([] = blank = all). Several: 1,3,5 or 1 3 5."""
    items = sorted(counts.items(), key=(lambda kv: kv[0].lower()) if alphabetical else (lambda kv: (-kv[1], kv[0])))
    if search:  # long lists (cities): narrow by typing part of a name
        while True:
            text = input(f"{title} - blank = all, or type part of a name to search (e.g. lon): ").strip().lower()
            if not text:
                return []
            found = [kv for kv in items if text in kv[0].lower()][:25]
            if found:
                items = found
                break
            print("  No match, try again.")
    print(f"{title}:")
    for number, (value, count) in enumerate(items, start=1):
        print(f"  {number:>3}. {value.strip()} ({count})")
    while True:
        answer = input("Pick one or several (e.g. 1,3), 'all' = every one listed, blank = no filter: ").strip().lower()
        if not answer:
            return []
        if answer == "all":
            return [value for value, _ in items]
        try:
            numbers = [int(x) for x in answer.replace(",", " ").split()]
            if numbers and all(1 <= n <= len(items) for n in numbers):
                return [items[n - 1][0] for n in dict.fromkeys(numbers)]
        except ValueError:
            pass
        print(f"  Type numbers between 1 and {len(items)}.")


def wizard(session, args):
    """Terminal question flow (run with no options). Every list shows live counts for what is chosen so far."""
    args.keywords = input("Search term (blank = none): ").strip()
    filters = {}
    for field, title, search in (("opportunity_type", "Role type", False), ("city", "Location", True), ("sectors", "Sector", False)):
        total, counts = facet_counts(session, args.keywords, filters)
        print(f"\n{total} results so far.")
        options = counts[field]
        if field == "sectors":
            options = {k: v for k, v in options.items() if k in TOP_SECTORS}
        chosen = pick(title, options, search, alphabetical=(field == "sectors"))  # site: sectors A-Z, role types by count
        if chosen:
            filters[field] = chosen
    total, _ = facet_counts(session, args.keywords, filters)
    args.role_type, args.location, args.sector = filters.get("opportunity_type"), filters.get("city"), filters.get("sectors")
    print(f"\n{total} results match your choices.")
    args.sort = ask_sort()
    if args.sort == "default":
        print("  Note: the Default order reshuffles on every request, so a big multi-page scrape can miss or repeat jobs. Use Latest for a full pull.")
    while True:
        answer = input("\nHow many jobs do you want to scrape? (number, blank = all): ").strip()
        if not answer:
            break
        if answer.isdigit() and int(answer) > 0:
            args.limit = int(answer)
            break
        print("  Type a number, or press Enter for all.")


def iso_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", ".000Z")


def facet_group(field, values):
    return {
        "conjunction": "OR",
        "conditions": [{"name": field, "value": value, "operator": "="} for value in values],
        "tags": [f"facet:{field}"],
    }


FACET_FIELDS = ("sectors", "opportunity_type", "city", "parent_organisation_title")


def payload(keywords, limit, offset, sort_name="latest", filters=None, with_facets=False):
    """Return the replay-tested base search payload.

    ``sort_name`` is a key of SORTS: the four options of the site's "Sort by" menu.
    """
    keys = [keywords or "", keywords or ""] if sort_name == "relevant" else [keywords or ""]
    sort = SORTS[sort_name][1]
    filters = filters or {}
    filter_groups = [facet_group(field, values) for field, values in filters.items() if values]
    return {
        "fields": FIELDS,
        "keys": keys,
        "groupBy": None,
        "conditionGroup": {
            "conjunction": "AND",
            "groups": filter_groups + [
                {
                    "conjunction": "OR",
                    "conditions": [{
                        "name": "application_deadline_date", "value": ["0", "NOW"],
                        "operator": "NOT BETWEEN",
                    }],
                    "tags": ["facet:application_deadline_date"],
                },
                {
                    "conjunction": "OR",
                    "conditions": [{"name": "type", "value": "opportunity", "operator": "="}],
                    "tags": ["facet:type"],
                },
            ],
        },
        "facets": [{"field": f, "min_count": 1, "operator": "OR", "limit": -1} for f in FACET_FIELDS] if with_facets else [],
        "sort": sort,
        "conditions": [{"name": "last_published", "value": iso_now(), "operator": "<="}],
        "limit": limit,
        "offset": offset,
        "includePromoted": True,
    }


def date_from_unix(value):
    if value in (None, ""):
        return ""
    try:
        return datetime.fromtimestamp(int(value), tz=timezone.utc).date().isoformat()
    except (TypeError, ValueError, OSError):
        return ""


def salary_text(item):
    salary = item.get("salary") or {}
    ranges = salary.get("ranges") or []
    if ranges:
        return common.clean("; ".join(str(value) for value in ranges))
    low, high, currency = salary.get("lower"), salary.get("upper"), salary.get("currency")
    if low in (None, "") and high in (None, ""):
        return ""
    prefix = "£" if currency == "GBP" else (f"{currency} " if currency else "")
    if low not in (None, "") and high not in (None, "") and low != high:
        return f"{prefix}{low} - {prefix}{high}"
    return f"{prefix}{high if high not in (None, '') else low}"


def to_job(item):
    organisation = item.get("organisation") or {}
    path = item.get("path") or ""
    source_url = f"https://targetjobs.co.uk{path}" if path.startswith("/") else path
    job = {
        "job_id": str(item["uuid"]),
        "source": SOURCE,
        "title": common.clean(item.get("title")),
        "company": common.clean(
            organisation.get("title")
            or item.get("sourceOrganisationName")
            or item.get("parentOrganisationTitle")
            or item.get("parent_organisation_title")
            or item.get("organisationName")
        ),
        "location": common.clean(item.get("location")),
        "salary": salary_text(item),
        "description": common.clean(item.get("body")),
        "posted_date": "",  # TARGETjobs does not return a publish date in a job document.
        "closing_date": date_from_unix(item.get("applicationDeadline")),
        "job_url": source_url,
        "apply_url": item.get("applicationUrl") or "",
        "raw_record": json.dumps(item, ensure_ascii=False),
    }
    for key in ("title", "company", "location", "salary", "description", "closing_date", "job_url", "apply_url"):
        job[key] = job[key] or common.UNK
    return job


def print_result_list(documents):
    """Print the returned listings in a form that is easy to compare with the site."""
    for number, item in enumerate(documents, start=1):
        organisation = item.get("organisation") or {}
        company = common.clean(
            organisation.get("title")
            or item.get("sourceOrganisationName")
            or item.get("parentOrganisationTitle")
            or item.get("parent_organisation_title")
            or item.get("organisationName")
        ) or "_unknown_"
        location = common.clean(item.get("location")) or "_unknown_"
        closing = date_from_unix(item.get("applicationDeadline")) or "rolling / not stated"
        title = common.clean(item.get("title")) or "_untitled_"
        role_types = ", ".join(item.get("opportunityType") or []) or "_unknown_"
        print(f"    {number:>3}. {title} — {company} | {location} | {role_types} | closes: {closing}")


def fetch(session, request_payload, tries=3):
    """POST one search page. Retries dropped connections; HTTP 403/429/503 raise Blocked (no retry)."""
    for attempt in range(1, tries + 1):
        try:
            response = session.post(
                SEARCH_URL,
                json=request_payload,
                headers={
                    "Accept": "application/json",
                    "Content-Type": "application/json",
                    "Origin": "https://targetjobs.co.uk",
                    "User-Agent": "Mozilla/5.0 (compatible; personal-job-finder/1.0)",
                },
                timeout=120,
            )
        except (requests.ConnectionError, requests.Timeout):
            if attempt == tries:
                raise
            time.sleep(5 * attempt)
            continue
        if response.status_code in (403, 429, 503):
            raise Blocked(f"HTTP {response.status_code}")
        response.raise_for_status()
        data = response.json()
        if not isinstance(data.get("search"), dict):
            raise RuntimeError("TARGETjobs returned no search result object")
        return data


class Blocked(Exception):
    pass


def main():
    parser = argparse.ArgumentParser(description="Fetch TARGETjobs roles into targetjobs.sqlite.")
    parser.add_argument("keywords", nargs="?", default="", help="search terms; omit for all open opportunities")
    parser.add_argument("--pages", type=int, default=0, help="pages to fetch (0 = all, default)")
    parser.add_argument("--limit", type=int, default=0, help="stop after this many jobs (0 = no limit)")
    parser.add_argument("--page-size", type=int, default=DEFAULT_PAGE_SIZE, help="1-5000; default: 1000")
    parser.add_argument("--delay", type=float, default=1.2, help="seconds between requests (can only be raised)")
    parser.add_argument("--list-results", action="store_true", help="print each returned listing for comparison with the site")
    parser.add_argument("--preview", action="store_true", help="fetch and display only; do not write to the database")
    parser.add_argument("--sort", choices=list(SORTS), help="which of the site's lists: default, relevant, latest, ending (asked if omitted in a terminal)")
    parser.add_argument("--role-type", action="append", help="exact visible Role type; repeat to include several")
    parser.add_argument("--location", action="append", help="exact visible Location (city); repeat to include several")
    parser.add_argument("--employer", action="append", help="exact visible Employer; repeat to include several")
    parser.add_argument("--sector", action="append", help="exact visible Sector; repeat to include several")
    args = parser.parse_args()
    sys.stdout.reconfigure(errors="replace")  # odd characters in titles must not crash the terminal

    if args.pages < 0 or args.limit < 0 or not 1 <= args.page_size <= MAX_PAGE_SIZE:
        parser.error("--pages/--limit cannot be negative and --page-size must be between 1 and 5000")
    args.delay = max(args.delay, 1.2)
    session = requests.Session()
    try:
        if len(sys.argv) == 1 and sys.stdin.isatty():  # plain `python targetjobs.py` in a terminal: ask the questions
            wizard(session, args)
        else:
            args.sort = args.sort or ask_sort()
    except (requests.RequestException, RuntimeError, ValueError) as exc:
        print(f"FATAL: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled.")
        sys.exit(1)
    if args.limit:
        args.page_size = min(args.page_size, args.limit)

    conn = common.init_db(DB_FILE)
    filters = {
        "opportunity_type": args.role_type,
        "city": args.location,
        "parent_organisation_title": args.employer,
        "sectors": args.sector,
    }
    print(f"TARGETjobs - {args.keywords or 'all open opportunities'!r}; list: {SORTS[args.sort][0]}; page size {args.page_size}", flush=True)
    if any(filters.values()):
        print(f"  Filters: {filters}", flush=True)
    new = refreshed = 0
    seen = set()
    total = "?"
    code = 0
    try:
        page = 0
        while not (args.pages and page >= args.pages):
            data = fetch(session, payload(args.keywords, args.page_size, page * args.page_size, args.sort, filters))
            search = data["search"]
            documents = search.get("documents") or []
            total = search.get("result_count", "?")
            if args.list_results:
                print_result_list(documents)
            for item in documents:
                if not item.get("uuid"):
                    continue
                job = to_job(item)
                if job["job_id"] in seen:
                    continue
                seen.add(job["job_id"])
                if args.preview:
                    continue
                if common.is_known(conn, SOURCE, job["job_id"]):
                    refreshed += 1
                    tag = "refreshed"
                else:
                    new += 1
                    tag = "new"
                print(f"  {len(seen):>5}. [{tag}] {job['title']} - {job['company']}", flush=True)
                common.save_job(conn, job)
                if args.limit and len(seen) >= args.limit:
                    break
            print(f"[{len(seen)}/{total}] page {page + 1}: {len(documents)} results", flush=True)
            page += 1
            if len(documents) < args.page_size or (args.limit and len(seen) >= args.limit):
                break
            time.sleep(args.delay)
    except KeyboardInterrupt:
        print("\nInterrupted.")
        code = 1
    except Blocked as exc:
        print(f"\nBLOCKED: {exc}. Stopping without retry.", file=sys.stderr)
        code = 2
    except (requests.RequestException, ValueError, RuntimeError) as exc:
        print(f"\nFATAL: {type(exc).__name__}: {exc}", file=sys.stderr)
        code = 1

    if not args.preview:
        try:
            common.export_csv(conn, SOURCE, CSV_FILE)
        except PermissionError:  # the CSV is open in Excel; the jobs are already safe in the sqlite file
            print(f"WARNING: could not update {Path(CSV_FILE).name} (is it open in Excel?). Close it and run again to refresh the CSV.", file=sys.stderr)
    conn.close()
    if args.preview:
        print(f"Summary: preview only, {len(seen)} unique jobs returned of {total}; nothing written.")
    else:
        print(f"Summary: {new} new, {refreshed} refreshed, {len(seen)} read of {total} reported by the site.")
    sys.exit(code)


if __name__ == "__main__":
    main()
