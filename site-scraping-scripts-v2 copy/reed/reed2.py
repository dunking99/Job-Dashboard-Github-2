import os
import sys
import json
import time
import sqlite3
from datetime import datetime

import requests

# --- Configuration -----------------------------------------------------------

# Reed API key: get a free one at https://www.reed.co.uk/developers/jobseeker
# Put it in an environment variable, never in this file.
API_KEY = os.environ.get("REED_API_KEY", "")

BASE_URL = "https://www.reed.co.uk/api/1.0"

# Point this at the SAME database your dashboard reads.
# Default: the existing Totaljobs DB, so rows show up in the dashboard immediately.
DB_PATH = os.path.join(
    os.path.dirname(__file__), "..", "totaljobs", "totaljobs_jobs.sqlite"
)

PAGE_SIZE = 100          # Reed's maximum per page
MAX_RESULTS = 200        # hard cap for one run; override with argv[2]
DETAIL_DELAY = 0.2       # seconds between detail calls, be polite


# --- Database ----------------------------------------------------------------

def init_db(path=DB_PATH):
    conn = sqlite3.connect(path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS jobs (
            job_id        TEXT PRIMARY KEY,
            source        TEXT NOT NULL DEFAULT 'reed',
            title         TEXT,
            company       TEXT,
            location      TEXT,
            salary        TEXT,
            description   TEXT,
            posted_date   TEXT,
            closing_date  TEXT,
            job_url       TEXT,
            apply_url     TEXT,
            raw_record    TEXT NOT NULL
        )
        """
    )
    conn.commit()
    return conn


def save_job(conn, job):
    conn.execute(
        """
        INSERT INTO jobs (job_id, source, title, company, location, salary,
                          description, posted_date, closing_date, job_url,
                          apply_url, raw_record)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(job_id) DO UPDATE SET
            title=excluded.title,
            company=excluded.company,
            location=excluded.location,
            salary=excluded.salary,
            description=excluded.description,
            posted_date=excluded.posted_date,
            closing_date=excluded.closing_date,
            job_url=excluded.job_url,
            apply_url=excluded.apply_url,
            raw_record=excluded.raw_record
        """,
        (
            str(job["job_id"]),
            "reed",
            job.get("title") or "",
            (job.get("company") or "").strip(),
            job.get("location") or "",
            job.get("salary") or "",
            job.get("description") or "",
            job.get("posted_date") or "",
            job.get("closing_date") or "",
            job.get("job_url") or "",
            job.get("apply_url") or "",
            json.dumps(job.get("raw_record", {})),
        ),
    )
    conn.commit()


# --- Helpers -----------------------------------------------------------------

def normalise_date(value):
    """Reed sends DD/MM/YYYY. Return ISO YYYY-MM-DD, or '' if missing/bad."""
    if not value:
        return ""
    try:
        return datetime.strptime(value, "%d/%m/%Y").date().isoformat()
    except (ValueError, TypeError):
        return ""


def salary_from_detail(detail):
    """Prefer Reed's own formatted salary string; fall back to composing one."""
    if detail.get("salary"):
        return detail["salary"]
    lo, hi = detail.get("minimumSalary"), detail.get("maximumSalary")
    cur = detail.get("currency") or "GBP"
    if lo is None and hi is None:
        return ""
    if lo is not None and hi is not None:
        return f"{cur} {lo:,.0f} - {hi:,.0f}"
    return f"{cur} {lo or hi:,.0f}"


def get(session, path, params=None, retries=3):
    """GET with basic auth and a small retry loop for 429/5xx."""
    url = f"{BASE_URL}{path}"
    for attempt in range(retries):
        resp = session.get(url, params=params, timeout=30)
        if resp.status_code == 200:
            return resp.json()
        if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries - 1:
            wait = 2 ** attempt
            print(f"    {resp.status_code} from Reed, retrying in {wait}s...")
            time.sleep(wait)
            continue
        resp.raise_for_status()
    raise RuntimeError(f"Gave up on {url}")


# --- Main --------------------------------------------------------------------

def main():
    if not API_KEY:
        print("ERROR: REED_API_KEY environment variable is not set.")
        print("Get a free key at https://www.reed.co.uk/developers/jobseeker")
        print('Then:  export REED_API_KEY="your-key-here"')
        sys.exit(1)

    if len(sys.argv) < 2:
        print('Usage: python reed.py "<search term>" [max_results]')
        sys.exit(1)

    search_term = sys.argv[1]
    max_results = int(sys.argv[2]) if len(sys.argv) > 2 else MAX_RESULTS

    session = requests.Session()
    session.auth = (API_KEY, "")   # Reed: key as username, blank password

    conn = init_db()
    print(f"Reed scraper — search: {search_term!r}, max: {max_results}")

    saved = 0
    skipped = 0
    seen = set()

    try:
        offset = 0
        while saved < max_results:
            take = min(PAGE_SIZE, max_results - saved)
            print(f"  Fetching search page (skip={offset}, take={take})...")

            data = get(
                session,
                "/search",
                params={"keywords": search_term, "resultsToSkip": offset, "resultsToTake": take},
            )
            results = data.get("results", [])
            if not results:
                print("  No more results.")
                break

            for item in results:
                if saved >= max_results:
                    break

                job_id = item.get("jobId")
                if not job_id or str(job_id) in seen:
                    continue
                seen.add(str(job_id))

                print(f"    Detail: {item.get('jobTitle', '')[:50]}...")

                try:
                    detail = get(session, f"/jobs/{job_id}")
                except Exception as exc:
                    print(f"      Failed to fetch detail for {job_id}: {exc}")
                    skipped += 1
                    continue

                job = {
                    "job_id": job_id,
                    "title": detail.get("jobTitle") or item.get("jobTitle"),
                    "company": detail.get("employerName") or item.get("employerName"),
                    "location": detail.get("locationName") or item.get("locationName"),
                    "salary": salary_from_detail(detail),
                    "description": detail.get("jobDescription") or item.get("jobDescription"),
                    "posted_date": normalise_date(detail.get("datePosted") or item.get("date")),
                    "closing_date": normalise_date(detail.get("expirationDate") or item.get("expirationDate")),
                    "job_url": detail.get("jobUrl") or item.get("jobUrl"),
                    "apply_url": detail.get("externalUrl") or detail.get("jobUrl") or item.get("jobUrl"),
                    "raw_record": {"search": item, "detail": detail},
                }

                save_job(conn, job)
                saved += 1
                time.sleep(DETAIL_DELAY)

            offset += len(results)
            if len(results) < take:
                break

    except KeyboardInterrupt:
        print("\nInterrupted.")
    except Exception as exc:
        print(f"\nFATAL: {exc}")
        conn.close()
        sys.exit(1)

    conn.close()
    print("\n--- Run summary ---")
    print(f"Saved/updated: {saved} Reed jobs for {search_term!r}")
    if skipped:
        print(f"Skipped (detail fetch failed): {skipped}")
    print(f"Database: {DB_PATH}")


if __name__ == "__main__":
    main()