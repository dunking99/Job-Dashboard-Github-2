import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402

env_file = common.load_env(Path(__file__).parent)
API_KEY = os.environ.get("FINDWORK_API_KEY", "")
AUTH_SCHEME = os.environ.get("FINDWORK_AUTH_SCHEME", "Token")

URL = "https://findwork.dev/api/jobs/"
SOURCE = "findwork"
DEFAULT_MAX_PAGES = 2
MIN_GAP = 1.1            # API limit is 60 requests per minute (findwork.dev/developers)


def to_job(item):
    posted = ""
    try:
        posted = datetime.fromisoformat((item.get("date_posted") or "").replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        pass
    location = common.clean(item.get("location"))
    if item.get("remote"):
        location = f"{location} (Remote)".strip() if location else "Remote"
    return {
        "job_id": str(item["id"]),
        "source": SOURCE,
        "title": common.clean(item.get("role")),
        "company": common.clean(item.get("company_name")),
        "location": location,
        "salary": "",                                   # no salary field known
        "description": common.clean(item.get("text")),
        "posted_date": posted,
        "closing_date": "",
        "job_url": item.get("url") or "",
        "apply_url": item.get("url") or "",
        "raw_record": json.dumps(item),
    }


def main():
    parser = argparse.ArgumentParser(description="Fetch Findwork jobs into the shared jobs table.")
    parser.add_argument("keywords")
    parser.add_argument("--where", help="location")
    parser.add_argument("--remote", action="store_true")
    parser.add_argument("--sort", default="date", help="date or relevance")
    parser.add_argument("--pages", type=int, default=DEFAULT_MAX_PAGES)
    args = parser.parse_args()

    if not API_KEY or API_KEY == "your-key-here":
        print("ERROR: FINDWORK_API_KEY not set.")
        print(f"Put it in: {env_file}")
        print("Sign up free at https://findwork.dev and copy the key from /developers/")
        sys.exit(1)

    params = {"search": args.keywords, "sort_by": args.sort}
    if args.where:
        params["location"] = args.where
    if args.remote:
        params["remote"] = "true"

    session = requests.Session()
    session.headers["Authorization"] = f"{AUTH_SCHEME} {API_KEY}"
    conn = common.init_db()
    print(f"Findwork — {params}, up to {args.pages} pages")

    new = known = calls = 0
    seen = set()
    url, query = URL, params
    try:
        for page in range(1, args.pages + 1):
            resp = session.get(url, params=query, timeout=30)
            common.count_call(conn, SOURCE)
            calls += 1
            if resp.status_code in (401, 403):
                raise SystemExit(f"Findwork refused the request ({resp.status_code}) using '{AUTH_SCHEME}': {resp.text[:200]}")
            if resp.status_code == 429:
                raise SystemExit(f"Findwork rate limit (429, 60 requests per minute): {resp.text[:200]}. Wait a minute and retry.")
            resp.raise_for_status()
            data = resp.json()
            results = data.get("results", [])
            print(f"  Page {page}: {len(results)} results (count: {data.get('count', '?')})")
            if page == 1 and results:
                print(f"  Fields seen: {sorted(results[0])}")
            for item in results:
                job = to_job(item)
                if job["job_id"] in seen:
                    continue
                seen.add(job["job_id"])
                if common.is_known(conn, SOURCE, job["job_id"]):
                    known += 1
                else:
                    new += 1
                common.save_job(conn, job)
            url, query = data.get("next"), None   # `next` is a full URL
            time.sleep(MIN_GAP)
            if not url or not results:
                break
    except KeyboardInterrupt:
        print("\nInterrupted.")
    except Exception as exc:
        print(f"\nFATAL: {exc}", file=sys.stderr)
        conn.close()
        sys.exit(1)

    conn.close()
    print("\n--- Run summary ---")
    print(f"New jobs saved: {new}   Already had (refreshed): {known}   API calls: {calls}")


if __name__ == "__main__":
    main()
