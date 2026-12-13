"""Totaljobs connector (visible Chrome via Playwright).

Totaljobs is a server-rendered HTML site behind a bot check, so this drives a normal,
visible Chrome window with no stealth tricks.  If a verification page appears the script
waits (``--wait-human`` seconds) for you to complete it by hand in the window, then
carries on; if you do not, it stops.  It never tries to get past a check by itself.

    python totaljobs.py --keyword graduate --location london --pages 3
    python totaljobs.py --keyword "graduate finance" --all --details

Results go to this site's own ``totaljobs.sqlite`` and ``totaljobs_jobs.csv`` (the older
shared ``totaljobs_jobs.sqlite`` is left alone).
"""
import argparse
import csv
import json
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).parent.parent))
import common  # noqa: E402

SOURCE = "totaljobs"
BASE = "https://www.totaljobs.com"
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "totaljobs.sqlite")
CSV_FILE = os.path.join(HERE, "totaljobs_jobs.csv")
CSV_COLUMNS = ["Job ID", "Title", "Company", "Location", "Salary", "Posted", "Closing", "Link"]
CARD = 'article[data-genesis-element="CARD"]'
CHALLENGE_WORDS = ("just a moment", "verify you are human", "captcha", "access denied", "are you a robot")
SALARY_RE = re.compile(r"£|€|\$|per (?:annum|year|hour|day|week|month)|\bp\.?a\.?\b|annual|hourly|daily|competitive|negotiable|salary|\bOTE\b|day rate", re.I)
LD_JSON_RE = re.compile(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', re.S)


def search_url(keyword, location, page):
    slug = keyword.strip().replace(" ", "-").lower() or "graduate"
    path = f"/jobs/{slug}" + (f"/in-{location.strip().replace(' ', '-').lower()}" if location.strip() else "")
    return f"{BASE}{path}?page={page}"


def is_challenge(page):
    try:
        text = (page.title() + " " + page.inner_text("body")[:600]).lower()
    except Exception:
        return False
    return any(word in text for word in CHALLENGE_WORDS)


def safe_goto(page, url, tries=4):
    """Open a URL, retrying with growing pauses when the site drops the connection
    (e.g. net::ERR_HTTP2_PROTOCOL_ERROR after several quick page loads). False if it never loads."""
    for attempt in range(1, tries + 1):
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=60000)
            return True
        except Exception as exc:  # playwright raises its own Error type
            if attempt == tries:
                print(f"  Could not load the page after {tries} tries: {str(exc).splitlines()[0]}", flush=True)
                return False
            pause = 15 * attempt
            print(f"  Connection dropped ({str(exc).splitlines()[0][:70]}). Retry {attempt}/{tries - 1} in {pause}s…", flush=True)
            time.sleep(pause)
    return False


def wait_if_challenged(page, wait_human):
    """True if the page is usable. Gives a human time to complete a check, never solves it."""
    if not is_challenge(page):
        return True
    if wait_human <= 0:
        print("Verification page shown. Stopping (use --wait-human N to complete it by hand).", flush=True)
        return False
    print(f"Verification page shown. Complete it in the Chrome window; waiting up to {wait_human}s…", flush=True)
    deadline = time.time() + wait_human
    while time.time() < deadline:
        time.sleep(3)
        if not is_challenge(page):
            return True
    print("Still showing a verification page. Stopping.", flush=True)
    return False


def find_salary(card, link, snippet):
    """Salary text from a result card. Tries the known data-at hook, then any data-at
    containing 'salary', then falls back to the first short line of text that looks like pay
    (so a renamed attribute on Totaljobs does not blank the column)."""
    for el in [card.find(attrs={"data-at": "job-item-salary"})] + card.find_all(attrs={"data-at": re.compile("salary", re.I)}):
        if el and el.get_text(strip=True):
            return common.clean(el.get_text(" ", strip=True))
    skip = {id(link), id(snippet)}
    for el in card.find_all(True):
        if id(el) in skip or el.find(True) and el.find(True).get_text(strip=True):
            continue  # only leaf elements
        if link in el.parents or (snippet and snippet in el.parents):
            continue
        text = common.clean(el.get_text(" ", strip=True))
        if text and len(text) <= 120 and SALARY_RE.search(text) and not re.search(r"\bago\b|posted", text, re.I):
            return text
    return ""


def posting_salary(posting):
    """Salary text from the JobPosting JSON-LD baseSalary, if present."""
    base = posting.get("baseSalary") if isinstance(posting, dict) else None
    if not isinstance(base, dict):
        return ""
    val = base.get("value") if isinstance(base.get("value"), dict) else {}
    lo, hi, unit = val.get("minValue"), val.get("maxValue"), val.get("unitText") or ""
    amount = val.get("value")
    cur = {"GBP": "£"}.get(base.get("currency", ""), "")
    if lo and hi:
        return f"{cur}{lo} - {cur}{hi} {unit}".strip().lower() if unit else f"{cur}{lo} - {cur}{hi}"
    if lo or hi or amount:
        return f"{cur}{lo or hi or amount} {unit}".strip()
    return ""


def parse_cards(html):
    soup = BeautifulSoup(html, "html.parser")
    jobs = []
    for card in soup.find_all("article", attrs={"data-genesis-element": "CARD"}):
        link = card.find("a", attrs={"data-genesis-element": "ANCHOR"})
        if not link or "/job/" not in link.get("href", "") or "action=facet_selected" in link["href"]:
            continue
        url = urljoin(BASE, link["href"].split("?")[0])
        match = re.search(r"job(\d+)", url)
        if not match:
            continue

        def text_of(at):
            el = card.find(attrs={"data-at": at})
            return common.clean(el.get_text(" ", strip=True)) if el else ""

        posted = ""
        for node in card.find_all(string=re.compile(r"Posted|days? ago|hours? ago|Just posted", re.I)):
            posted = node.strip()
            break
        snippet = card.find(attrs={"data-at": "job-item-description"}) or card.find("p")
        salary = find_salary(card, link, snippet)
        jobs.append({
            "job_id": match.group(1),
            "title": common.clean(link.get_text(" ", strip=True)),
            "company": text_of("job-item-company-name"),
            "location": text_of("job-item-location"),
            "salary": salary,
            "description": common.clean(snippet.get_text(" ", strip=True)) if snippet else "",
            "posted_text": posted,
            "job_url": url,
        })
    return jobs


def total_results(html):
    match = re.search(r"([\d,]+)\s+(?:jobs?|results?)\b", BeautifulSoup(html, "html.parser").get_text(" ")[:3000], re.I)
    return int(match.group(1).replace(",", "")) if match else None


def job_posting(html):
    for block in LD_JSON_RE.findall(html):
        try:
            data = json.loads(block.strip(), strict=False)
        except ValueError:
            continue
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    return {}


def to_job(card, posting, search_term):
    return {
        "job_id": card["job_id"],
        "source": SOURCE,
        "title": card["title"],
        "company": card["company"],
        "location": card["location"],
        "salary": card["salary"] or posting_salary(posting),
        "description": common.clean(posting.get("description", "")) or card["description"],
        "posted_date": str(posting.get("datePosted", ""))[:10] or card["posted_text"],
        "closing_date": str(posting.get("validThrough", ""))[:10],
        "job_url": card["job_url"],
        "apply_url": card["job_url"],
        "raw_record": json.dumps({"card": card, "job_posting": posting, "search": search_term}, ensure_ascii=False),
    }


def export_csv(conn):
    rows = conn.execute(
        "SELECT job_id, title, company, location, salary, posted_date, closing_date, job_url "
        "FROM jobs WHERE source = ? ORDER BY rowid ASC", (SOURCE,)).fetchall()
    tmp = CSV_FILE + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(CSV_COLUMNS)
        writer.writerows([[("" if v is None else v) for v in row] for row in rows])
    os.replace(tmp, CSV_FILE)
    return len(rows)


def main():
    ap = argparse.ArgumentParser(description="Fetch Totaljobs results into totaljobs.sqlite and .csv.")
    ap.add_argument("--keyword", default="graduate", help="search keyword (default: graduate)")
    ap.add_argument("--location", default="", help="e.g. london (default: whole UK)")
    ap.add_argument("--pages", type=int, default=1, help="how many result pages to read (default 1)")
    ap.add_argument("--start-page", type=int, default=1, help="first result page (default 1)")
    ap.add_argument("--all", action="store_true", help="keep reading pages until results run out (max 200)")
    ap.add_argument("--max-jobs", type=int, help="stop after N jobs")
    ap.add_argument("--details", action="store_true", help="open each job page for the full description and dates")
    ap.add_argument("--delay", type=float, default=2.5, help="seconds between page loads (default 2.5)")
    ap.add_argument("--wait-human", type=int, default=0, help="seconds to wait for you to complete a verification page")
    ap.add_argument("--force", action="store_true", help="re-fetch jobs already stored")
    ap.add_argument("--preview", action="store_true", help="do not write to the database or CSV")
    args = ap.parse_args()
    if args.pages < 1 or args.start_page < 1:
        ap.error("--pages and --start-page must be 1 or greater")

    last_page = args.start_page + (200 if args.all else args.pages) - 1
    conn = None if args.preview else common.init_db(DB_FILE)
    seen, new, skipped = set(), 0, 0
    search_term = {"keyword": args.keyword, "location": args.location}

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, channel="chrome")
        page = browser.new_context(viewport={"width": 1400, "height": 900}).new_page()
        try:
            for page_no in range(args.start_page, last_page + 1):
                url = search_url(args.keyword, args.location, page_no)
                print(f"Page {page_no}: {url}", flush=True)
                if not safe_goto(page, url):
                    print("  Stopping here; everything fetched so far is kept. Re-run with "
                          f"--start-page {page_no} to continue.", flush=True)
                    break
                if not wait_if_challenged(page, args.wait_human):
                    break
                try:
                    page.wait_for_selector(CARD, timeout=15000)
                except Exception:
                    print("  No more results on this page.", flush=True)
                    break
                html = page.content()
                if page_no == args.start_page:
                    total = total_results(html)
                    print(f"  Site reports about {total} results." if total else "  Result total not shown.", flush=True)
                cards = [c for c in parse_cards(html) if c["job_id"] not in seen]
                if not cards:
                    break
                print(f"  {len(cards)} jobs on this page.", flush=True)
                for number, card in enumerate(cards, start=1):
                    if args.max_jobs and len(seen) >= args.max_jobs:
                        break
                    seen.add(card["job_id"])
                    known = conn is not None and common.is_known(conn, SOURCE, card["job_id"])
                    if known and not args.force:
                        skipped += 1
                        continue
                    posting = {}
                    if args.details:
                        time.sleep(args.delay)
                        if not safe_goto(page, card["job_url"]):
                            raise KeyboardInterrupt
                        if not wait_if_challenged(page, args.wait_human):
                            raise KeyboardInterrupt
                        posting = job_posting(page.content())
                    print(f"  [{number}/{len(cards)}] {card['title']} — {card['company'] or '_unknown_'} | "
                          f"{card['location'] or '_unknown_'}", flush=True)
                    if conn is not None:
                        common.save_job(conn, to_job(card, posting, search_term))
                        new += 1
                if args.max_jobs and len(seen) >= args.max_jobs:
                    break
                time.sleep(args.delay)
        except KeyboardInterrupt:
            print("\nStopped.", flush=True)
        finally:
            browser.close()

    print("\n--- Totaljobs run summary ---")
    if conn is None:
        print(f"Preview only: {len(seen)} jobs seen; nothing written.")
        return
    print(f"New or refreshed: {new}   Already had (skipped): {skipped}")
    print(f"Rows in {os.path.basename(DB_FILE)}: {export_csv(conn)} (CSV rewritten)")
    conn.close()


if __name__ == "__main__":
    main()
