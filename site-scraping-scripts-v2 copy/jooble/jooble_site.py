#!/usr/bin/env python3
"""
Jooble WEBSITE scraper (uk.jooble.org search pages). Separate from jooble.py, which uses the official API.

How it works: it connects to an ordinary Chrome that you opened with open_chrome.command (port 9223), opens a new
tab, loads the search page address, and reads the job cards from the page. The site's search results show 40 jobs
per page (?p=N). If Jooble shows a browser check, YOU pass it in that Chrome window and the script waits. It never
clicks the check for you.

Read from each card: id, title, salary, snippet, company, location, posted (text), link. The card link is a
uk.jooble.org/away/<id> redirect (robots.txt disallows /away/), so it is stored but never opened. No job
detail pages are opened: the description is only the short snippet from the list.

Own files: jooble_site.sqlite and jooble_site_jobs.csv (source name 'joobleweb'), separate from the API rows.

Usage (from this folder):
  ../../venv-mac/bin/python jooble_site.py --limit 5
  ../../venv-mac/bin/python jooble_site.py --url "https://uk.jooble.org/SearchResult?rgns=London" --pages 3
Exit codes: 0 ok, 1 error, 2 blocked or Chrome not found.
"""
import argparse
import json
import os
import re
import sys
import time
from datetime import date, timedelta
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import common  # noqa: E402

SOURCE = "joobleweb"
DB_FILE = os.path.join(HERE, "jooble_site.sqlite")
CSV_FILE = os.path.join(HERE, "jooble_site_jobs.csv")
CDP_URL = "http://127.0.0.1:9223"
DEFAULT_URL = "https://uk.jooble.org/SearchResult?p=2&rgns=London"
UNK = common.UNK

EXTRACT_JS = r"""
() => [...document.querySelectorAll('[data-test-name="_jobCard"]')].map(c => {
  const a = c.querySelector('a.job_card_link');
  const co = c.querySelector('[data-test-name="_companyName"]');
  return {id: c.id, title: a ? a.textContent.trim() : '', href: a ? a.href : '',
          company: co ? co.textContent.trim() : '',
          tags: [...c.querySelectorAll('[data-test-name="_jobTag"]')].map(e => e.textContent.trim()),
          lines: c.innerText.split('\n').map(s => s.trim()).filter(Boolean)};
})
"""


def with_page(url, n):
    parts = urlparse(url)
    q = dict(parse_qsl(parts.query))
    q["p"] = str(n)
    return urlunparse(parts._replace(query=urlencode(q)))


def start_page(url):
    return int(dict(parse_qsl(urlparse(url).query)).get("p", "1") or 1)


def posted_iso(text):
    """'3 hours ago' / '7 days ago' -> ISO date. Weeks/months or anything unclear -> unknown."""
    m = re.match(r"(\d+)\s+(minute|hour|day)s?\s+ago", text or "")
    if not m:
        return UNK
    n, unit = int(m.group(1)), m.group(2)
    return (date.today() - timedelta(days=n if unit == "day" else 0)).isoformat()


def parse_card(c):
    lines = c["lines"]
    company = c["company"] or UNK
    # After the "Report" line comes [company,] location, posted. Some cards have no company line at all.
    r = lines.index("Report") if "Report" in lines else -1
    tail = lines[r + 1:] if r >= 0 else []
    if company != UNK and tail and tail[0] == company:
        tail = tail[1:]
    location = tail[0] if len(tail) > 0 else UNK
    posted_text = tail[1] if len(tail) > 1 else UNK
    posted_text = re.sub(r"New$", "", posted_text).strip() or UNK
    i = r
    body = lines[1:i] if i > 0 else lines[1:]
    salary = next((l for l in body[:3] if re.search(r"£|per (hour|day|week|month|annum|year)", l)), UNK)
    if salary != UNK and "Estimated" in body[:4]:
        salary += " (estimated)"
    snippet = max((l for l in body if l not in c["tags"] and l != "Report" and l != "Estimated"), key=len, default="")
    if snippet.startswith(salary.replace(" (estimated)", "")):
        snippet = ""
    return {
        "job_id": c["id"], "source": SOURCE, "title": c["title"] or UNK, "company": company, "location": location,
        "salary": salary, "description": snippet or UNK, "posted_date": posted_iso(posted_text),
        "closing_date": UNK, "job_url": c["href"].split("?")[0] or UNK, "apply_url": UNK,
        "raw_record": json.dumps({**c, "posted_text": posted_text}, ensure_ascii=False),
    }


def challenge_present(page):
    try:
        t = page.title().lower()
    except Exception:
        return None
    if "attention required" in t:
        return "blocked"
    return "challenge" if "just a moment" in t else None


def wait_check(page):
    waited = 0
    while True:
        kind = challenge_present(page)
        if kind is None:
            return
        if kind == "blocked":
            print("Site says 'Attention Required': you are blocked. Stopping.", file=sys.stderr)
            raise SystemExit(2)
        if waited % 20 == 0:
            print("Jooble is showing a browser check: please pass it in the Chrome window. Waiting...", flush=True)
        time.sleep(2)
        waited += 2
        if waited > 900:
            print("Gave up waiting for the browser check (15 minutes).", file=sys.stderr)
            raise SystemExit(2)


PER = {"hour": "PH", "day": "PD", "week": "PW", "month": "PM", "annum": "PA", "year": "PA"}


def show(value, short=None):
    """Terminal display only: _unknown_ becomes N/A. The database and CSV keep _unknown_."""
    return "N/A" if value in (None, "", UNK) else (short(value) if short else value)


def short_salary(text):
    text = re.sub(r"per (hour|day|week|month|annum|year)", lambda m: PER[m.group(1)], text)
    return text.replace("(estimated)", "(est.)")


def short_posted(text):
    return text.title()


def main():
    ap = argparse.ArgumentParser(description="Scrape Jooble website search pages through your own Chrome.")
    ap.add_argument("--url", default=DEFAULT_URL, help="a uk.jooble.org/SearchResult address; its p= is the first page")
    ap.add_argument("--pages", type=int, default=1, help="how many pages to read (40 jobs each; default 1)")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many jobs (0 = no limit)")
    ap.add_argument("--delay", type=float, default=3.0, help="seconds between pages (minimum 3)")
    args = ap.parse_args()
    args.delay = max(3.0, args.delay)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is not installed in this Python.", file=sys.stderr)
        return 1

    conn = common.init_db(DB_FILE)
    first = start_page(args.url)
    new = refreshed = seen = 0
    with sync_playwright() as p:
        try:
            ctx = p.chromium.connect_over_cdp(CDP_URL).contexts[0]
        except Exception:
            print("Could not find the Chrome window. Double-click open_chrome.command in this folder first, "
                  "leave that window open, then run this again.", file=sys.stderr)
            conn.close()
            return 2
        page = ctx.new_page()
        try:
            for n in range(first, first + args.pages):
                url = with_page(args.url, n)
                print(f"Page {n}: {url}", flush=True)
                page.goto(url, wait_until="domcontentloaded", timeout=60000)
                wait_check(page)
                try:
                    page.wait_for_selector('[data-test-name="_jobCard"]', timeout=20000)
                except Exception:
                    print("  No job cards on this page: stopping.", flush=True)
                    break
                cards = page.evaluate(EXTRACT_JS)
                for c in cards:
                    job = parse_card(c)
                    known = common.is_known(conn, SOURCE, job["job_id"])
                    common.save_job(conn, job)
                    seen += 1
                    new, refreshed = (new, refreshed + 1) if known else (new + 1, refreshed)
                    posted = json.loads(job["raw_record"])["posted_text"]
                    print(f"  {seen}. [{'refreshed' if known else 'new'}] {job['title']} | "
                          f"Company: {show(job['company'])} | Location: {show(job['location'])} | "
                          f"Salary: {show(job['salary'], short_salary)} | Posted: {show(posted, short_posted)}", flush=True)
                    if args.limit and seen >= args.limit:
                        raise StopIteration
                time.sleep(args.delay)
        except StopIteration:
            pass
        finally:
            page.close()
    total = common.export_csv(conn, SOURCE, CSV_FILE)
    conn.close()
    print(f"\nSummary: new {new}, refreshed {refreshed}. Rows in {os.path.basename(DB_FILE)}: {total} (CSV rewritten).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
