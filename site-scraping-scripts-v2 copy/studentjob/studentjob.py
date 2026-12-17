"""Fetch StudentJob UK listings into the shared jobs database.

StudentJob UK (studentjob.co.uk) server-renders its search results: every card
is an <a class="card__body job-opening__item"> carrying data-* attributes, and
each vacancy detail page embeds a schema.org JobPosting block.  No key, login
or cookies are needed.

The site shows a fixed 30 cards per page.  Detail pages are fetched only for
jobs not already stored (unless --refresh is given).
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


SOURCE = "studentjob"
BASE = "https://www.studentjob.co.uk"
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "studentjob_jobs.sqlite")
CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "studentjob_jobs.csv")
CSV_COLUMNS = ["Job ID", "Title", "Company", "Location", "Salary", "Posted Date", "Closing Date", "Link"]
SEARCH_URL = f"{BASE}/vacancies"
PAGE_SIZE = 30  # fixed by the site; per_page is ignored
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

CARD_RE = re.compile(r'(<a\b[^>]*class="card__body job-opening__item.*?</a>)', re.S)
ICON_ROW_RE = re.compile(
    r'nyc-icon-([\w-]+) mr-2x"></span>\s*<span>(.*?)</span>', re.S
)
LD_JSON_RE = re.compile(
    r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.S
)
RESULTS_COUNT_RE = re.compile(r'"numberOfResults":(\d+)')


def attr(chunk, name):
    match = re.search(rf'{name}="([^"]*)"', chunk)
    return common.clean(match.group(1)) if match else ""


def text_of(pattern, chunk):
    match = re.search(pattern, chunk, re.S)
    return common.clean(match.group(1)) if match else ""


def clean_salary(text):
    return "" if text.strip().lower() in ("to be determined", "onbekend") else text


def parse_cards(page_html):
    """Return one dict per job card on a search results page."""
    cards = []
    for chunk in CARD_RE.findall(page_html):
        job_id = attr(chunk, "data-job-opening-id")
        if not job_id:
            continue
        rows = {icon: common.clean(value) for icon, value in ICON_ROW_RE.findall(chunk)}
        logo = re.search(r'<img[^>]*class="job-opening__customer-logo[^>]*>', chunk)
        logo_alt = ""
        if logo:
            alt = re.search(r'alt="([^"]*)"', logo.group(0))
            logo_alt = common.clean(alt.group(1)) if alt else ""
        cards.append(
            {
                "job_id": job_id,
                "title": attr(chunk, "data-job-opening-title") or text_of(r"<h3>(.*?)</h3>", chunk),
                "company": attr(chunk, "data-job-opening-item-brand") or logo_alt,
                "location": rows.get("location", ""),
                "salary": clean_salary(rows.get("euro-circle", "")),
                "hours": rows.get("time", ""),
                "categories": [
                    value
                    for value in (
                        attr(chunk, "data-job-opening-item-category"),
                        attr(chunk, "data-job-opening-item-category2"),
                    )
                    if value
                ],
                "employment": attr(chunk, "data-job-opening-employment"),
                "top_job": attr(chunk, "data-job-opening-topjob") == "true",
                "variant": attr(chunk, "data-job-opening-item-variant"),
                "job_url": f"{BASE}/vacancies/{job_id}",
            }
        )
    return cards


def job_posting(page_html):
    """Return the schema.org JobPosting object from a detail page, if present."""
    for block in LD_JSON_RE.findall(page_html):
        try:
            data = json.loads(block.strip())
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
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date().isoformat()
    except ValueError:
        return value[:10]


def salary_text(posting):
    salary = posting.get("baseSalary") or {}
    value = salary.get("value") or {}
    if isinstance(value, (int, float, str)):
        value = {"minValue": value, "maxValue": value}
    low, high = value.get("minValue"), value.get("maxValue")
    if low in (None, "") and high in (None, ""):
        return ""
    unit = {"HOUR": "/hour", "DAY": "/day", "WEEK": "/week", "MONTH": "/month", "YEAR": "/year"}.get(
        value.get("unitText", ""), ""
    )
    prefix = "£" if salary.get("currency") == "GBP" else (f"{salary.get('currency')} " if salary.get("currency") else "")
    if low not in (None, "") and high not in (None, "") and str(low) != str(high):
        return f"{prefix}{low} - {prefix}{high}{unit}"
    return f"{prefix}{high if high not in (None, '') else low}{unit}"


def detail_location(posting):
    places = posting.get("jobLocation") or []
    if isinstance(places, dict):
        places = [places]
    for place in places:
        address = (place or {}).get("address") or {}
        name = address.get("addressLocality") or address.get("addressRegion")
        if isinstance(name, list):
            name = ", ".join(str(value) for value in name if value)
        if name:
            return common.clean(name)
    return ""


def fetch_detail(session, job_id):
    """Fetch a vacancy page and return (html, final_url)."""
    response = session.get(
        f"{BASE}/vacancies/{job_id}",
        headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
        timeout=30,
    )
    response.raise_for_status()
    return response.text, response.url


def detail_apply_url(page_html, job_id):
    match = re.search(r'href="([^"]*?/applications/new)"', page_html)
    if match:
        url = common.clean(match.group(1))
        return url if url.startswith("http") else f"{BASE}{url}"
    return f"{BASE}/vacancies/{job_id}/applications/new"


def to_job(card, posting, apply_url):
    description = common.clean(posting.get("description", ""))
    description = re.sub(r"\s+", " ", description).strip()
    organisation = posting.get("hiringOrganization") or {}
    return {
        "job_id": card["job_id"],
        "source": SOURCE,
        "title": card["title"] or common.clean(posting.get("title")),
        "company": card["company"] or common.clean(organisation.get("name")),
        "location": card["location"] or detail_location(posting),
        "salary": card["salary"] or salary_text(posting),
        "description": description,
        "posted_date": date_only(posting.get("datePosted")),
        "closing_date": date_only(posting.get("validThrough")),
        "job_url": card["job_url"],
        "apply_url": apply_url,
        "raw_record": json.dumps(
            {"card": card, "job_posting": posting}, ensure_ascii=False
        ),
    }


def export_csv(conn):
    """Rewrite the human-readable CSV from this site's database."""
    rows = conn.execute(
        "SELECT job_id, title, company, location, salary, posted_date, closing_date, job_url "
        "FROM jobs WHERE source = ? ORDER BY posted_date DESC, CAST(job_id AS INTEGER) DESC",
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
    os.replace(tmp, CSV_FILE)  # atomic: never leaves a half-written file
    return len(rows)


def search_page(session, keywords, location, page):
    params = {"page": page}
    if keywords:
        params["search[keywords_scope]"] = keywords
    if location:
        params["search[zipcode_eq]"] = location
    response = session.get(
        SEARCH_URL,
        params=params,
        headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
        timeout=30,
    )
    response.raise_for_status()
    return response.text


def print_cards(cards, start=1):
    for number, card in enumerate(cards, start=start):
        print(
            f"    {number:>3}. {card['title'] or '_untitled_'} — "
            f"{card['company'] or '_unknown_'} | {card['location'] or '_unknown_'} | "
            f"{card['salary'] or '_unknown_'} | {card['hours'] or '_unknown_'} | "
            f"id {card['job_id']}"
        )


def main():
    parser = argparse.ArgumentParser(description="Fetch StudentJob UK roles into studentjob_jobs.sqlite and .csv.")
    parser.add_argument("keywords", nargs="?", default="", help="search terms; omit for everything")
    parser.add_argument("--location", default="", help="city or postcode, e.g. London")
    parser.add_argument("--pages", type=int, default=1, help="number of pages to fetch from --start-page (default: 1)")
    parser.add_argument("--start-page", type=int, default=1, help="first search page, 1-based (default: 1)")
    parser.add_argument("--all", action="store_true", help="keep fetching pages until the site runs out")
    parser.add_argument("--max-jobs", type=int, default=0, help="stop after this many jobs are collected (default: no limit)")
    parser.add_argument("--delay", type=float, default=0.4, help="seconds between requests (default: 0.4)")
    parser.add_argument("--list-results", action="store_true", help="print each card for comparison with the site")
    parser.add_argument("--preview", action="store_true", help="fetch and display only; do not write to the database")
    parser.add_argument("--refresh", action="store_true", help="also re-fetch detail pages for jobs already stored")
    args = parser.parse_args()

    if args.pages < 1:
        parser.error("--pages must be positive")
    if args.start_page < 1:
        parser.error("--start-page must be 1 or greater")
    if args.max_jobs < 0:
        parser.error("--max-jobs cannot be negative")

    conn = common.init_db(DB_FILE)  # this site has its own database
    session = requests.Session()
    last_page = None if args.all else args.start_page + args.pages - 1
    where = f" in {args.location}" if args.location else ""
    if args.all:
        span = f"pages {args.start_page}-end"
    elif args.pages == 1:
        span = f"page {args.start_page}"
    else:
        span = f"pages {args.start_page}-{last_page}"
    limit = f"; stop after {args.max_jobs} jobs" if args.max_jobs else ""
    print(f"StudentJob UK — {args.keywords or 'all vacancies'!r}{where}; {span}{limit}")
    print(f"  Database: {DB_FILE}")
    print(f"  CSV:      {CSV_FILE}")

    new = refreshed = skipped = failed = collected = 0
    seen = set()
    page = args.start_page
    stop = False
    try:
        while not stop:
            page_html = search_page(session, args.keywords, args.location, page)
            count = RESULTS_COUNT_RE.search(page_html)
            cards = parse_cards(page_html)
            print(f"  Page {page}: {len(cards)} results"
                  + (f" (site says {count.group(1)} total)" if count else ""))
            if args.list_results:
                shown = cards
                if args.preview and args.max_jobs:
                    shown = cards[: max(0, args.max_jobs - collected)]
                print_cards(shown, start=len(seen) + 1)
            if not cards:
                break

            for card in cards:
                if card["job_id"] in seen:
                    continue
                seen.add(card["job_id"])
                if args.preview:
                    collected += 1
                elif common.is_known(conn, SOURCE, card["job_id"]) and not args.refresh:
                    skipped += 1
                    continue
                else:
                    try:
                        page_html_detail, _ = fetch_detail(session, card["job_id"])
                        posting = job_posting(page_html_detail)
                        apply_url = detail_apply_url(page_html_detail, card["job_id"])
                    except (requests.RequestException, ValueError) as exc:
                        print(f"    ! detail failed for {card['job_id']}: {exc}", file=sys.stderr)
                        posting, apply_url = {}, ""
                        failed += 1
                    job = to_job(card, posting, apply_url)
                    if common.is_known(conn, SOURCE, job["job_id"]):
                        refreshed += 1
                    else:
                        new += 1
                    common.save_job(conn, job)
                    collected += 1
                    if args.delay:
                        time.sleep(args.delay)

                if args.max_jobs and collected >= args.max_jobs:
                    stop = True
                    break

            if stop or (last_page is not None and page >= last_page):
                break
            page += 1
            if args.delay:
                time.sleep(args.delay)
    except KeyboardInterrupt:
        print("\nInterrupted.")
    except (requests.RequestException, ValueError) as exc:
        print(f"\nFATAL: {type(exc).__name__}: {exc}", file=sys.stderr)
        conn.close()
        sys.exit(1)

    total = export_csv(conn) if not args.preview else 0
    conn.close()
    print("\n--- Run summary ---")
    if args.preview:
        print(f"Preview only: {collected} unique jobs seen; no database rows changed.")
    else:
        print(f"New jobs saved: {new}   Refreshed: {refreshed}   Already had (skipped): {skipped}"
              + (f"   Detail failures: {failed}" if failed else ""))
        print(f"Rows in {os.path.basename(DB_FILE)}: {total} (CSV rewritten)")


if __name__ == "__main__":
    main()
