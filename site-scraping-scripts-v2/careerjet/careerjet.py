import argparse
import hashlib
import json
import os
import sys
from email.utils import parsedate_to_datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402

env_file = common.load_env(Path(__file__).parent)
API_KEY = os.environ.get("CAREERJET_API_KEY", "")
# Careerjet requires a Referer matching the website registered on the publisher account.
REFERER = os.environ.get("CAREERJET_REFERER", "https://testdashboard.com")

BASE_URL = "https://search.api.careerjet.net/v4/query"
SOURCE = "careerjet"
PAGE_SIZE = 100          # documented maximum
DEFAULT_MAX_PAGES = 2
USER_AGENT = "Mozilla/5.0 (Macintosh; personal job dashboard)"
SALARY_TYPES = {"Y": "year", "M": "month", "W": "week", "D": "day", "H": "hour"}


def public_ip():
    """Careerjet requires the end user's IP. This is a personal tool, so it is mine."""
    if os.environ.get("CAREERJET_USER_IP"):
        return os.environ["CAREERJET_USER_IP"]
    return requests.get("https://api.ipify.org", timeout=10).text.strip()


def parse_date(value):
    if not value:
        return ""
    try:
        return parsedate_to_datetime(value).date().isoformat()
    except (TypeError, ValueError):
        pass
    return value[:10] if len(value) >= 10 and value[4] == "-" else ""   # ISO-looking fallback


def format_salary(item):
    if item.get("salary"):
        return common.clean(item["salary"])
    lo, hi = item.get("salary_min") or None, item.get("salary_max") or None
    if lo is None and hi is None:
        return ""
    cur = item.get("salary_currency_code") or ""
    span = f"{lo:,.0f} - {hi:,.0f}" if lo and hi and lo != hi else f"{(hi or lo):,.0f}"
    per = SALARY_TYPES.get(item.get("salary_type") or "")
    return f"{cur} {span}" + (f" per {per}" if per else "")


def to_job(item):
    url = item.get("url") or ""
    locations = item.get("locations")
    if isinstance(locations, list):
        locations = ", ".join(locations)
    return {
        # No id in the API and `url` is a per-call tracking link, so hash the advert's own details.
        "job_id": hashlib.sha1("|".join([item.get("title") or "", item.get("company") or "", str(locations), item.get("date") or ""]).encode()).hexdigest()[:16],
        "source": SOURCE,
        "title": common.clean(item.get("title")),
        "company": common.clean(item.get("company")),
        "location": common.clean(locations),
        "salary": format_salary(item),
        "description": common.clean(item.get("description")),   # excerpt only
        "posted_date": parse_date(item.get("date")),
        "closing_date": "",
        "job_url": url,
        "apply_url": url,
        "raw_record": json.dumps(item),
    }


def main():
    parser = argparse.ArgumentParser(description="Fetch Careerjet jobs into the shared jobs table.")
    parser.add_argument("keywords")
    parser.add_argument("--where", help="location; country-wide if omitted")
    parser.add_argument("--pages", type=int, default=DEFAULT_MAX_PAGES, help="max 10")
    parser.add_argument("--sort", default="date", help="relevance, date or salary")
    parser.add_argument("--contract", help="p permanent, c contract, t temporary, i internship, v volunteering")
    parser.add_argument("--hours", help="f full-time, p part-time")
    parser.add_argument("--locale", default="en_GB")
    args = parser.parse_args()

    if not API_KEY or API_KEY == "your-key-here":
        print("ERROR: CAREERJET_API_KEY not set.")
        print(f"Put it in: {env_file}")
        sys.exit(1)

    params = {
        "locale_code": args.locale, "keywords": args.keywords, "sort": args.sort,
        "page_size": PAGE_SIZE, "fragment_size": 500,
        "user_ip": public_ip(), "user_agent": USER_AGENT,
    }
    if args.where:
        params["location"] = args.where
    if args.contract:
        params["contract_type"] = args.contract
    if args.hours:
        params["work_hours"] = args.hours

    session = requests.Session()
    session.auth = (API_KEY, "")
    session.headers["Referer"] = REFERER
    conn = common.init_db()
    shown = {k: v for k, v in params.items() if k not in ("user_ip", "user_agent")}
    print(f"Careerjet — {shown}, up to {args.pages} pages")

    new = known = calls = 0
    seen = set()
    try:
        for page in range(1, min(args.pages, 10) + 1):
            resp = session.get(BASE_URL, params={**params, "page": page}, timeout=30)
            common.count_call(conn, SOURCE)
            calls += 1
            if resp.status_code in (401, 403):
                raise SystemExit(f"Careerjet refused the request ({resp.status_code}): {resp.text[:200]}")
            resp.raise_for_status()
            data = resp.json()
            if data.get("type") != "JOBS":
                print(f"  Location not usable: {data.get('message')} {data.get('locations', '')}")
                break
            jobs = data.get("jobs", [])
            print(f"  Page {page}: {len(jobs)} results (hits: {data.get('hits', '?')}, pages: {data.get('pages', '?')})")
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
            if not jobs or page >= int(data.get("pages") or page):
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
