import argparse
import json
import os
import re
import sys
from datetime import date, timedelta
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402

env_file = common.load_env(Path(__file__).parent)
API_KEY = os.environ.get("SERPAPI_API_KEY", "")

URL = "https://serpapi.com/search"
SOURCE = "serpapi"
MONTHLY_LIMIT = 250      # free plan
MONTHLY_RESERVE = 10
DEFAULT_MAX_PAGES = 1    # 10 jobs per page, one search each


def searches_this_month(conn):
    prefix = date.today().strftime("%Y-%m") + "%"
    return conn.execute("SELECT COALESCE(SUM(calls), 0) FROM api_calls WHERE source = ? AND day LIKE ?", (SOURCE, prefix)).fetchone()[0]


def posted_from_text(text):
    """Google gives '3 days ago', '14 hours ago', '1 month ago'. Convert to an approximate date."""
    match = re.match(r"(\d+)\+?\s+(hour|day|week|month)", (text or "").lower())
    if not match:
        return ""
    n, unit = int(match.group(1)), match.group(2)
    days = {"hour": 0, "day": n, "week": n * 7, "month": n * 30}[unit]
    return (date.today() - timedelta(days=days)).isoformat()


def parse_extensions(item):
    """Live responses carry a plain list like ['4 days ago', '£28k–£36k a year', 'Full–time'],
    not the documented detected_extensions. Accept both."""
    ext = dict(item.get("detected_extensions") or {})
    for text in item.get("extensions") or []:
        if "posted_at" not in ext and re.match(r"\d+\+?\s+(hour|day|week|month)", text.lower()):
            ext["posted_at"] = text
        elif "salary" not in ext and re.search(r"[£$€]", text):
            ext["salary"] = text
    return ext


def to_job(item):
    ext = parse_extensions(item)
    options = item.get("apply_options") or []
    return {
        "job_id": item["job_id"],
        "source": SOURCE,
        "title": common.clean(item.get("title")),
        "company": common.clean(item.get("company_name")),
        "location": common.clean(item.get("location")),
        "salary": common.clean(ext.get("salary")),
        "description": common.clean(item.get("description")),
        "posted_date": posted_from_text(ext.get("posted_at")),   # approximate
        "closing_date": "",
        "job_url": item.get("source_link") or item.get("share_link") or "",   # source_link is the clean employer/board URL
        "apply_url": (options[0].get("link") if options else "") or item.get("share_link") or "",
        "raw_record": json.dumps(item),
    }


def main():
    parser = argparse.ArgumentParser(description="Fetch Google Jobs (via SerpApi) into the shared jobs table.")
    parser.add_argument("keywords")
    parser.add_argument("--where", default="United Kingdom")
    parser.add_argument("--pages", type=int, default=DEFAULT_MAX_PAGES, help="10 jobs and one search per page")
    parser.add_argument("--no-cache", action="store_true", help="force a fresh (billed) search")
    args = parser.parse_args()

    if not API_KEY or API_KEY == "your-key-here":
        print("ERROR: SERPAPI_API_KEY not set.")
        print(f"Put it in: {env_file}")
        sys.exit(1)

    params = {"engine": "google_jobs", "q": args.keywords, "location": args.where,
              "gl": "uk", "hl": "en", "google_domain": "google.co.uk"}
    if args.no_cache:
        params["no_cache"] = "true"

    conn = common.init_db()
    print(f"SerpApi Google Jobs — {params}, up to {args.pages} pages")
    print(f"Searches this month before run: {searches_this_month(conn)}/{MONTHLY_LIMIT}")

    new = known = calls = 0
    seen = set()
    stopped = None
    try:
        token = None
        for page in range(1, args.pages + 1):
            if searches_this_month(conn) >= MONTHLY_LIMIT - MONTHLY_RESERVE:
                stopped = f"Monthly budget nearly used ({searches_this_month(conn)} of {MONTHLY_LIMIT} searches)."
                break
            query = {**params, "api_key": API_KEY}
            if token:
                query["next_page_token"] = token
            resp = requests.get(URL, params=query, timeout=60)
            common.count_call(conn, SOURCE)    # counted even if cached: conservative
            calls += 1
            if resp.status_code != 200:
                raise SystemExit(f"SerpApi error {resp.status_code}: {resp.text[:200]}")   # never print resp.url: it holds the key
            data = resp.json()
            if data.get("error"):
                print(f"  SerpApi says: {data['error']}")
                break
            jobs = data.get("jobs_results", [])
            print(f"  Page {page}: {len(jobs)} results")
            if page == 1 and jobs:
                print(f"  Fields seen: {sorted(jobs[0])}")
            for item in jobs:
                if not item.get("job_id"):
                    continue
                job = to_job(item)
                if job["job_id"] in seen:
                    continue
                seen.add(job["job_id"])
                if common.is_known(conn, SOURCE, job["job_id"]):
                    known += 1
                else:
                    new += 1
                common.save_job(conn, job)
            token = (data.get("serpapi_pagination") or {}).get("next_page_token")
            if not token or not jobs:
                break
    except KeyboardInterrupt:
        stopped = "Interrupted."
    except SystemExit:
        conn.close()
        raise
    except Exception as exc:
        print(f"\nFATAL: {type(exc).__name__}", file=sys.stderr)   # message may contain the key-bearing URL
        conn.close()
        sys.exit(1)

    print("\n--- Run summary ---")
    print(f"New jobs saved: {new}   Already had (refreshed): {known}   Searches: {calls}")
    print(f"Searches this month: {searches_this_month(conn)}/{MONTHLY_LIMIT}")
    conn.close()
    if stopped:
        print(f"STOPPED EARLY: {stopped}")
        sys.exit(2)


if __name__ == "__main__":
    main()
