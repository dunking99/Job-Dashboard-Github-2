"""Adzuna connector: pages through Adzuna's UK search API and stores jobs in adzuna/adzuna.sqlite (+ adzuna_jobs.csv).

    python adzuna.py --category graduate-jobs                 # every job in Adzuna's graduate category
    python adzuna.py --keywords "graduate analyst" --pages 5
    python adzuna.py --category accounting-finance-jobs --max-days-old 14
    python adzuna.py --list-categories

Adzuna returns 50 jobs a page, but only the first ~5,000 results of any one search are distinct (tested 1 Nov 2026:
graduate-jobs reports 5,473, pages 100+ repeat). Narrow by category, keyword or --max-days-old to reach the rest.  Descriptions are Adzuna's short snippets and `redirect_url` is Adzuna's own redirect to the
advert, so full text needs the advert page.  Adzuna publishes no daily limit, so every call is counted and a run
stops at --max-calls (default 200).  Adzuna has no "closed" signal, so stored jobs are never deleted by a search.
"""
import argparse
import json
import math
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402

HERE = Path(__file__).parent
env_file = common.load_env(HERE)
APP_ID = os.environ.get("ADZUNA_APP_ID", "")
APP_KEY = os.environ.get("ADZUNA_APP_KEY", "")

SOURCE = "adzuna"
UNK = common.UNK
BASE_URL = "https://api.adzuna.com/v1/api/jobs"
DB_FILE = str(HERE / "adzuna.sqlite")
CSV_FILE = str(HERE / "adzuna_jobs.csv")
PAGE_SIZE = 50  # Adzuna's maximum (100 is silently capped to 50)


def format_salary(item):
    lo, hi = item.get("salary_min") or None, item.get("salary_max") or None  # Adzuna sends 0 for "unknown"
    text = common.money(lo, hi)
    if not text:
        return UNK
    if (hi or lo) < 10000:  # an annual figure this low is a unit error in the source
        text += " (unreliable)"
    if str(item.get("salary_is_predicted")) == "1":  # Adzuna guesses when the advert has no salary
        text += " (estimated)"
    return text


def to_job(item):
    try:
        posted = datetime.fromisoformat((item.get("created") or "").replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        posted = ""
    link = item.get("redirect_url") or ""
    return {
        "job_id": str(item["id"]),
        "source": SOURCE,
        "title": common.clean(item.get("title")) or UNK,
        "company": common.clean((item.get("company") or {}).get("display_name")) or UNK,
        "location": common.clean((item.get("location") or {}).get("display_name")) or UNK,
        "salary": format_salary(item),
        "description": common.clean(item.get("description")) or UNK,  # snippet only, per Adzuna docs
        "posted_date": posted,
        "closing_date": "",  # not provided
        "job_url": link,
        "apply_url": link,
        "raw_record": json.dumps(item),
    }


def get(session, conn, path, params, retries=3):
    for attempt in range(retries):
        resp = session.get(f"{BASE_URL}/{path}", params={"app_id": APP_ID, "app_key": APP_KEY, **params}, timeout=30)
        common.count_call(conn, SOURCE)
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code in (401, 403):
            sys.exit(f"Adzuna refused the request ({resp.status_code}): check ADZUNA_APP_ID / ADZUNA_APP_KEY. {resp.text[:200]}")
        if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries - 1:
            time.sleep(2 ** attempt)
            continue
        resp.raise_for_status()
    raise RuntimeError(f"Gave up on {path}")


def main():
    ap = argparse.ArgumentParser(description="Fetch Adzuna jobs into adzuna/adzuna.sqlite.")
    ap.add_argument("--keywords", default="", help="omit for all jobs")
    ap.add_argument("--category", action="append", help="category tag (repeatable); see --list-categories")
    ap.add_argument("--where", help="location, e.g. london")
    ap.add_argument("--max-days-old", type=int)
    ap.add_argument("--sort", default="date", help="date, salary or relevance")
    ap.add_argument("--full-time", action="store_true")
    ap.add_argument("--permanent", action="store_true")
    ap.add_argument("--salary-min", type=int)
    ap.add_argument("--pages", type=int, default=0, help="max pages per category (50 jobs each); 0 = all")
    ap.add_argument("--max-calls", type=int, default=200, help="safety cap on API calls in one run")
    ap.add_argument("--list-categories", action="store_true")
    args = ap.parse_args()

    if not APP_ID or not APP_KEY or APP_ID == "your-app-id":
        sys.exit(f"ERROR: ADZUNA_APP_ID / ADZUNA_APP_KEY not set. Put them in: {env_file}")
    session = requests.Session()
    conn = common.init_db(DB_FILE)
    if args.list_categories:
        for c in get(session, conn, "gb/categories", {})["results"]:
            print(f"{c['tag']:32} {c['label']}")
        return

    base = {"results_per_page": PAGE_SIZE, "sort_by": args.sort}
    for key, val in (("what", args.keywords.strip()), ("where", args.where), ("max_days_old", args.max_days_old),
                     ("salary_min", args.salary_min), ("full_time", 1 if args.full_time else None),
                     ("permanent", 1 if args.permanent else None)):
        if val:
            base[key] = val

    start_calls = common.calls_today(conn, SOURCE)
    new = known = pages_done = planned = 0
    seen, stopped = set(), None
    try:
        for category in args.category or [None]:
            params = {**base, **({"category": category} if category else {})}
            page, total_pages = 1, None
            while True:
                if common.calls_today(conn, SOURCE) - start_calls >= args.max_calls:
                    stopped = f"Reached --max-calls ({args.max_calls})."
                    raise StopIteration
                data = get(session, conn, f"gb/search/{page}", params)
                results = data.get("results", [])
                if total_pages is None:
                    total_pages = math.ceil(data.get("count", 0) / PAGE_SIZE)
                    if args.pages:
                        total_pages = min(total_pages, args.pages)
                    planned += total_pages
                    print(f"{category or 'all categories'}: {data.get('count', 0)} jobs match; reading {total_pages} pages.", flush=True)
                fresh = 0
                for item in results:
                    job = to_job(item)
                    if job["job_id"] in seen:
                        continue
                    seen.add(job["job_id"])
                    fresh += 1
                    if common.is_known(conn, SOURCE, job["job_id"]):
                        known += 1
                    else:
                        new += 1
                    common.save_job(conn, job)
                pages_done += 1
                print(f"[{pages_done}/{planned}] {category or 'all'} page {page}: {len(results)} jobs, {new} new so far", flush=True)
                if results and not fresh:
                    print(f"Page {page} repeated earlier jobs: Adzuna stops paging after about 5,000 results per search. "
                          "Narrow the search (category, keyword, --max-days-old) to reach the rest.", flush=True)
                    break
                if not results or len(results) < PAGE_SIZE or page >= total_pages:
                    break
                page += 1
                time.sleep(0.5)
    except StopIteration:
        pass
    except KeyboardInterrupt:
        stopped = "Interrupted."

    rows = common.export_csv(conn, SOURCE, CSV_FILE)
    print("\n--- Run summary ---")
    print(f"New jobs: {new}   Already stored (refreshed): {known}   Rows now: {rows}")
    print(f"API calls this run: {common.calls_today(conn, SOURCE) - start_calls}   Today: {common.calls_today(conn, SOURCE)}")
    conn.close()
    if stopped:
        print(f"STOPPED EARLY: {stopped}")
        sys.exit(2)


if __name__ == "__main__":
    main()
