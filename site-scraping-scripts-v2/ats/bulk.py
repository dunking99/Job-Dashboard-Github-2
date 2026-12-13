"""Bulk mode: test a big list of ATS slugs (Greenhouse / Lever / Ashby) and keep the UK jobs.

Reads employer slugs from another database (default: the DeepSeek-era companies.db, opened read-only),
fetches each employer's feed with a few requests at once, and stores UK jobs in ats.sqlite exactly like
ats.py does.  Every slug's outcome goes in the `slug_status` table, so re-runs skip slugs already tested.

    python bulk.py --limit 200            # try 200 untested slugs
    python bulk.py                        # all untested slugs
    python bulk.py --platform ashby --workers 8
    python bulk.py --retry-errors         # re-test slugs that timed out or were rate limited
"""
import argparse
import os
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date

import requests

import ats

DEFAULT_SOURCE = r"C:\Job-Dashboard-Main-Deepseek\companies.db"
PLATFORMS = ("greenhouse", "lever", "ashby")


def candidates(src_path, conn, platform, retry_errors, limit):
    if not os.path.exists(src_path):
        sys.exit(f"Slug database not found: {src_path}")
    src = sqlite3.connect(f"file:{src_path}?mode=ro", uri=True)  # read-only: never touch the source
    rows = src.execute("SELECT ats_vendor, board_slug, COALESCE(company_name, '') FROM ats_companies "
                       "WHERE ats_vendor IN (?,?,?) ORDER BY id", PLATFORMS).fetchall()
    src.close()
    done = {(p, s): st for p, s, st in conn.execute("SELECT platform, slug, status FROM slug_status")}
    out = [(p, s, n) for p, s, n in rows
           if (not platform or p == platform)
           and ((p, s) not in done or (retry_errors and done[(p, s)] == "error"))]
    return out[:limit] if limit else out


def test_slug(plat, slug):
    """Runs in a worker thread: fetch only, no database access. Returns (status, jobs, feed_total)."""
    try:
        jobs, total = ats.FETCHERS[plat](slug, set(), 0)
    except requests.HTTPError as e:
        return ("dead" if e.response is not None and e.response.status_code == 404 else "error"), [], 0
    except Exception:
        return "error", [], 0
    return ("uk" if jobs else "empty" if total == 0 else "no_uk"), jobs, total


def main():
    ap = argparse.ArgumentParser(description="Bulk-test ATS slugs and keep UK jobs.")
    ap.add_argument("--source", default=DEFAULT_SOURCE, help="database with an ats_companies table")
    ap.add_argument("--platform", choices=PLATFORMS)
    ap.add_argument("--limit", type=int, help="test at most N untested slugs")
    ap.add_argument("--workers", type=int, default=6, help="requests at once (default 6)")
    ap.add_argument("--retry-errors", action="store_true")
    args = ap.parse_args()

    conn = ats.init()
    conn.execute("CREATE TABLE IF NOT EXISTS slug_status (platform TEXT, slug TEXT, name TEXT, status TEXT, "
                 "feed_total INTEGER, uk_total INTEGER, checked TEXT, PRIMARY KEY (platform, slug))")
    todo = candidates(args.source, conn, args.platform, args.retry_errors, args.limit)
    print(f"{len(todo)} slugs to test.", flush=True)
    if not todo:
        return
    counts = {"uk": 0, "no_uk": 0, "empty": 0, "dead": 0, "error": 0}
    uk_jobs, interrupted = 0, False
    pool = ThreadPoolExecutor(max_workers=args.workers)
    futures = {pool.submit(test_slug, p, s): (p, s, n) for p, s, n in todo}
    try:
        for n, fut in enumerate(as_completed(futures), 1):
            plat, slug, name = futures[fut]
            status, jobs, total = fut.result()
            counts[status] += 1
            if status == "uk":
                company = name or (jobs[0]["raw"].get("company_name") if jobs else "") or slug
                ats.store_jobs(conn, company, plat, slug, jobs, total, set())
                uk_jobs += len(jobs)
                print(f"  UK: {company} ({plat}) {len(jobs)} of {total}", flush=True)
            conn.execute("INSERT OR REPLACE INTO slug_status VALUES (?,?,?,?,?,?,?)",
                         (plat, slug, name, status, total, len(jobs), date.today().isoformat()))
            conn.commit()
            if n % 50 == 0 or n == len(todo):
                print(f"[{n}/{len(todo)}] employers with UK jobs {counts['uk']}, UK jobs {uk_jobs}, "
                      f"no UK {counts['no_uk']}, empty {counts['empty']}, dead {counts['dead']}, "
                      f"errors {counts['error']}", flush=True)
    except KeyboardInterrupt:
        interrupted = True
        print("\nStopped.", flush=True)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    print(f"\nRows in ats.sqlite: {ats.export_csv(conn)} (CSV rewritten)"
          + ("  [stopped early; re-run to continue]" if interrupted else ""))
    conn.close()


if __name__ == "__main__":
    main()
