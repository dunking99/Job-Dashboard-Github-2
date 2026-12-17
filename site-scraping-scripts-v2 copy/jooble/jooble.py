"""Jooble connector: stores UK Jooble search results in jooble/jooble.sqlite (+ jooble_jobs.csv).

    python jooble.py graduate --pages 3
    python jooble.py "graduate analyst" --where London --pages 2

The free Jooble key allows 500 requests IN TOTAL, EVER (help.jooble.org), so every request is counted in the
`api_calls` table and a run stops 50 calls short of that.  Each request returns one page of jobs with a short
snippet; Jooble gives `updated` (last update, not first posted) and no closing date.  Jooble has no "closed"
signal, so stored jobs are never deleted by a search.
"""
import argparse
import json
import math
import os
import sys
from datetime import datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402

HERE = Path(__file__).parent
env_file = common.load_env(HERE)
API_KEY = os.environ.get("JOOBLE_API_KEY", "")
# Each Jooble regional site needs its own key; a UK key belongs to uk.jooble.org.
BASE_URL = os.environ.get("JOOBLE_BASE_URL", "https://uk.jooble.org/api")

SOURCE = "jooble"
UNK = common.UNK
DB_FILE = str(HERE / "jooble.sqlite")
CSV_FILE = str(HERE / "jooble_jobs.csv")
LIFETIME_LIMIT = 500
LIFETIME_RESERVE = 50


def to_job(item):
    try:
        posted = datetime.fromisoformat((item.get("updated") or "").replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        posted = ""
    link = item.get("link") or ""
    return {
        "job_id": str(item["id"]),
        "source": SOURCE,
        "title": common.clean(item.get("title")) or UNK,
        "company": common.clean(item.get("company")) or UNK,
        "location": common.clean(item.get("location")) or UNK,
        "salary": common.clean(item.get("salary")) or UNK,
        "description": common.clean(item.get("snippet")) or UNK,  # snippet only
        "posted_date": posted,
        "closing_date": "",
        "job_url": link,
        "apply_url": link,
        "raw_record": json.dumps(item),
    }


def main():
    ap = argparse.ArgumentParser(description="Fetch Jooble jobs into jooble/jooble.sqlite.")
    ap.add_argument("keywords")
    ap.add_argument("--where", default="United Kingdom", help="location (Jooble requires one)")
    ap.add_argument("--radius", help="km: 0, 4, 8, 16, 26, 40, 80")
    ap.add_argument("--salary", type=int, help="minimum salary")
    ap.add_argument("--per-page", type=int, default=100, help="jobs per request (100 tested 1 Nov 2026; higher untested)")
    ap.add_argument("--pages", type=int, default=1, help="requests to make; each one is spent for good")
    args = ap.parse_args()

    if not API_KEY or API_KEY == "your-key-here":
        sys.exit(f"ERROR: JOOBLE_API_KEY not set. Put it in: {env_file}")

    body = {"keywords": args.keywords, "location": args.where, "ResultOnPage": args.per_page}
    if args.radius:
        body["radius"] = args.radius
    if args.salary:
        body["salary"] = args.salary

    conn = common.init_db(DB_FILE)
    start = common.calls_total(conn, SOURCE)
    print(f"Jooble {body}. Lifetime calls used before run: {start}/{LIFETIME_LIMIT}", flush=True)

    new = known = 0
    seen, stopped, planned, page = set(), None, args.pages, 0
    try:
        while page < planned:
            if common.calls_total(conn, SOURCE) >= LIFETIME_LIMIT - LIFETIME_RESERVE:
                stopped = f"Lifetime budget nearly used ({common.calls_total(conn, SOURCE)} of {LIFETIME_LIMIT} calls)."
                break
            page += 1
            resp = requests.post(f"{BASE_URL}/{API_KEY}", json={**body, "page": page}, timeout=30)
            common.count_call(conn, SOURCE)
            if resp.status_code in (401, 403):
                sys.exit(f"Jooble refused the key ({resp.status_code}): is it a UK key for {BASE_URL}? {resp.text[:200]}")
            resp.raise_for_status()
            data = resp.json()
            jobs = data.get("jobs", [])
            if page == 1:
                total = data.get("totalCount", 0)
                planned = min(args.pages, max(1, math.ceil(total / args.per_page)))
                print(f"{total} jobs match; reading {planned} page(s).", flush=True)
            for item in jobs:
                job = to_job(item)
                if job["job_id"] in seen:
                    continue
                seen.add(job["job_id"])
                if common.is_known(conn, SOURCE, job["job_id"]):
                    known += 1
                else:
                    new += 1
                common.save_job(conn, job)
            print(f"[{page}/{planned}] page {page}: {len(jobs)} jobs, {new} new so far", flush=True)
            if not jobs:
                break
    except KeyboardInterrupt:
        stopped = "Interrupted."

    rows = common.export_csv(conn, SOURCE, CSV_FILE)
    print("\n--- Run summary ---")
    print(f"New jobs: {new}   Already stored (refreshed): {known}   Rows now: {rows}")
    print(f"API calls this run: {common.calls_total(conn, SOURCE) - start}   Lifetime: {common.calls_total(conn, SOURCE)}/{LIFETIME_LIMIT}")
    conn.close()
    if stopped:
        print(f"STOPPED EARLY: {stopped}")
        sys.exit(2)


if __name__ == "__main__":
    main()
