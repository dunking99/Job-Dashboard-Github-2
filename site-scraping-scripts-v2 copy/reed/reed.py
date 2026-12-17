"""Reed connector: pages through Reed's search API and stores jobs in reed/reed.sqlite (+ reed_jobs.csv).

    python reed.py --graduate                    # every graduate-flagged job (about 36 search calls)
    python reed.py --keywords "analyst" --pages 5
    python reed.py --graduate --details 200      # also fetch the full description for 200 jobs (1 call each)
    python reed.py --details-only 300            # no search; fill in full descriptions for 300 stored jobs

Reed allows 1,000 API calls a day per key; every HTTP request is counted in the `api_calls` table and the run
stops 50 calls short of the cap.  A search call returns up to 100 jobs with a short description; the full
description and the employer's own apply link need one extra call per job, so that step is optional and budgeted.
Reed has no "closed" flag; a job is removed when its own expiry date has passed.
"""
import argparse
import json
import math
import os
import sys
import time
from datetime import date, datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402

HERE = Path(__file__).parent
env_file = common.load_env(HERE)
API_KEY = os.environ.get("REED_API_KEY", "")

SOURCE = "reed"
UNK = common.UNK
BASE_URL = "https://www.reed.co.uk/api/1.0"
DB_FILE = str(HERE / "reed.sqlite")
CSV_FILE = str(HERE / "reed_jobs.csv")
PAGE_SIZE = 100       # Reed's maximum per search call
DAILY_LIMIT = 1000    # Reed's cap per key per day (CONNECTOR_SPECS.md 4.2)
DAILY_RESERVE = 50    # stop this far short of the cap
DETAIL_DELAY = 0.2
EXIT_QUOTA = 2


class QuotaStop(Exception):
    """Out of calls for today, or Reed refused with a rate-limit 403."""


def iso(value):
    """Reed sends DD/MM/YYYY. Return YYYY-MM-DD, or '' if missing."""
    try:
        return datetime.strptime(value, "%d/%m/%Y").date().isoformat()
    except (ValueError, TypeError):
        return ""


def api_get(session, conn, path, params=None, retries=3):
    for attempt in range(retries):
        if common.calls_today(conn, SOURCE) >= DAILY_LIMIT - DAILY_RESERVE:
            raise QuotaStop(f"Daily budget used up ({common.calls_today(conn, SOURCE)} of {DAILY_LIMIT} calls today).")
        resp = session.get(BASE_URL + path, params=params, timeout=30)
        common.count_call(conn, SOURCE)
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code == 403 and "limit" in resp.text.lower():
            raise QuotaStop(f"Reed rate limit hit (403): {resp.text.strip()[:200]}. Try again in an hour.")
        if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries - 1:
            time.sleep(2 ** attempt)
            continue
        resp.raise_for_status()
    raise RuntimeError(f"Gave up on {path}")


def salary_text(item, d):
    """The detail record states the unit ("per day"); a search result has only numbers."""
    if d.get("salary"):
        return common.clean(d["salary"])
    lo, hi = item.get("minimumSalary"), item.get("maximumSalary")
    text = common.money(lo, hi)
    if text and (hi or lo) < 10000:
        text += " (period not stated; not an annual figure)"
    return text


def to_job(item, detail=None):
    """Build the stored row from a search result, upgraded with the detail record when we have one."""
    d = detail or {}
    pick = lambda k: d.get(k) if d.get(k) not in (None, "") else item.get(k)
    job_url = pick("jobUrl") or ""
    return {
        "job_id": str(item["jobId"]),
        "source": SOURCE,
        "title": common.clean(pick("jobTitle")) or UNK,
        "company": common.clean(pick("employerName")) or UNK,
        "location": common.clean(pick("locationName")) or UNK,
        "salary": salary_text(item, d) or UNK,
        "description": common.clean(pick("jobDescription")) or UNK,
        "posted_date": iso(d.get("datePosted") or item.get("date")),
        "closing_date": iso(pick("expirationDate")),
        "job_url": job_url,
        "apply_url": d.get("externalUrl") or job_url,
        "raw_record": json.dumps({"search": item, "detail": detail}),
    }


def prune_expired(conn):
    n = conn.execute("DELETE FROM jobs WHERE source = ? AND closing_date != '' AND closing_date < ?",
                     (SOURCE, date.today().isoformat())).rowcount
    conn.commit()
    return n


def jobs_without_detail(conn, limit):
    out = []
    for job_id, raw in conn.execute("SELECT job_id, raw_record FROM jobs WHERE source = ? ORDER BY rowid DESC", (SOURCE,)):
        rec = json.loads(raw)
        if not rec.get("detail"):
            out.append((job_id, rec["search"]))
            if len(out) >= limit:
                break
    return out


def fetch_details(session, conn, todo):
    done = 0
    for i, (job_id, item) in enumerate(todo, 1):
        detail = api_get(session, conn, f"/jobs/{job_id}")
        common.save_job(conn, to_job(item, detail))
        done += 1
        print(f"  [{i}/{len(todo)}] {common.clean(item.get('jobTitle'))[:60]} ({common.clean(item.get('employerName'))[:30]})", flush=True)
        time.sleep(DETAIL_DELAY)
    return done


def main():
    ap = argparse.ArgumentParser(description="Fetch Reed jobs into reed/reed.sqlite.")
    ap.add_argument("--keywords", default="", help="omit for all jobs")
    ap.add_argument("--graduate", action="store_true", help="Reed's graduate flag")
    ap.add_argument("--direct", action="store_true", help="direct employers only (no agencies)")
    ap.add_argument("--location", help="locationName, e.g. London")
    ap.add_argument("--distance", type=int, help="miles from --location")
    ap.add_argument("--pages", type=int, default=0, help="max search pages (100 jobs each); 0 = all of them")
    ap.add_argument("--details", type=int, default=0, help="after searching, fetch full details for up to N jobs")
    ap.add_argument("--details-only", type=int, default=0, metavar="N", help="skip the search; fetch details for N stored jobs")
    args = ap.parse_args()

    if not API_KEY or API_KEY == "your-key-here":
        sys.exit(f"ERROR: REED_API_KEY not set. Put your key in: {env_file}")

    session = requests.Session()
    session.auth = (API_KEY, "")
    conn = common.init_db(DB_FILE)
    start = common.calls_today(conn, SOURCE)
    print(f"Reed. Calls used today before run: {start}/{DAILY_LIMIT}", flush=True)
    removed = prune_expired(conn)
    if removed:
        print(f"Removed {removed} expired jobs.", flush=True)

    new = known = details = 0
    stopped = None
    try:
        if not args.details_only:
            params = {"resultsToTake": PAGE_SIZE}
            if args.keywords.strip():
                params["keywords"] = args.keywords.strip()
            if args.graduate:
                params["graduate"] = "true"
            if args.direct:
                params["postedByDirectEmployer"] = "true"
            if args.location:
                params["locationName"] = args.location
                if args.distance:
                    params["distanceFromLocation"] = args.distance
            seen, planned, page = set(), None, 0
            while True:
                data = api_get(session, conn, "/search", {**params, "resultsToSkip": page * PAGE_SIZE})
                results = data.get("results", [])
                if planned is None:
                    total = data.get("totalResults", 0)
                    planned = math.ceil(total / PAGE_SIZE) if not args.pages else min(args.pages, math.ceil(total / PAGE_SIZE))
                    print(f"{total} jobs match; reading {planned} pages.", flush=True)
                page += 1
                for item in results:
                    job_id = str(item.get("jobId") or "")
                    if not job_id or job_id in seen:
                        continue
                    seen.add(job_id)
                    if common.is_known(conn, SOURCE, job_id):
                        known += 1   # keep what we stored (it may already hold the full detail)
                    else:
                        common.save_job(conn, to_job(item))
                        new += 1
                print(f"[{page}/{planned}] page {page}: {len(results)} jobs, {new} new so far", flush=True)
                if not results or len(results) < PAGE_SIZE or page >= planned:
                    break
            if args.details:
                details += fetch_details(session, conn, jobs_without_detail(conn, args.details))
        else:
            details += fetch_details(session, conn, jobs_without_detail(conn, args.details_only))
    except QuotaStop as exc:
        stopped = str(exc)
    except KeyboardInterrupt:
        stopped = "Interrupted."

    rows = common.export_csv(conn, SOURCE, CSV_FILE)
    print("\n--- Run summary ---")
    print(f"New jobs: {new}   Already stored: {known}   Details fetched: {details}   Rows now: {rows}")
    print(f"API calls this run: {common.calls_today(conn, SOURCE) - start}   Today: {common.calls_today(conn, SOURCE)}/{DAILY_LIMIT}")
    conn.close()
    if stopped:
        print(f"STOPPED EARLY: {stopped}")
        sys.exit(EXIT_QUOTA)


if __name__ == "__main__":
    main()
