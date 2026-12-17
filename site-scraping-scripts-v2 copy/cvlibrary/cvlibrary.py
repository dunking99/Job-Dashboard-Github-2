"""CV-Library connector (https://www.cv-library.co.uk/jobs).

Step 1 (list):    reads the results pages (250 jobs each) and saves title, employer, location, salary, job type, posted date.
Step 2 (details): opens each job's own page and saves the full description, the exact posted date and the category.
                  closing_date stays unknown: the page's validThrough is always posted date + 30 days (the advert's life,
                  Observed 6 Nov), not an application deadline; it is kept in raw_record. Slow (one page per job), so it is separate: --details or --details-only.
                  Only jobs without a description yet are fetched, so a re-run reads just the new ones.

The site shows at most 10,000 results for any one search ("Displaying 9,751 - 10,000 of 10,000+ jobs", page 41 is empty;
Observed 6 Nov) although it advertises 40,000+ jobs. So an unfiltered run reads the same search four ways (newest first,
most relevant, salary high-low, salary low-high) and keeps the union: up to 40,000 job slots, fewer distinct jobs where
the lists overlap. The summary line says how many distinct jobs that gave. A search with a keyword or location that has
under 10,000 results is read once, completely. --towns reads the site's own /jobs-in-<town> pages the same way (a plain
location= parameter finds nothing, Tested 6 Nov), which reaches jobs the UK-wide searches cut off.

Bot protection: a plain request gets HTTP 403 (Tested 6 Nov), so this drives a real Chrome window that YOU open first
(double-click open_chrome.bat). The script connects to it and works in its own tab. If a browser check shows, pass it in
that window; the script waits and never tries to pass it. 403/429 answers (Cloudflare "Error 1015 Rate limiting", hit after about 42 pages at 2.5 s, 6 Nov) are retried after
5, 10 and 15 minutes, then the run stops (exit 2); finished searches are kept, so re-run with --orders for the rest.
(--launch starts the script's own Chrome instead.)

Apply link: applying needs a CV-Library login (/job/apply/ and /login/apply/ are behind it), so apply_url is the job's own page.
The script never logs in.

Usage:  python cvlibrary.py                      asks questions (search term, town, how many, details)
        python cvlibrary.py --all                no questions: every job reachable, list only
        python cvlibrary.py --details-only       details for jobs already listed
        options: --keyword --towns Leeds,York|default --distance --posted 1|2|3|7|15|30 --orders -posted,-relevance,-salary,salary
                 --limit N (jobs)  --pages N (list pages per search)  --delay S  --details
"""
import argparse
import html as htmllib
import json
import math
import os
import re
import sys
import time
from datetime import date, datetime, timedelta
from urllib.parse import urlencode

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import UNK, export_csv, init_db, money, save_job  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = "cvlibrary"
DB_FILE = os.path.join(HERE, "cvlibrary.sqlite")
CSV_FILE = os.path.join(HERE, "cvlibrary_jobs.csv")
PROFILE = os.path.join(HERE, "chrome_profile")   # only used by --launch
CDP_URL = "http://127.0.0.1:9222"                 # the Chrome opened by open_chrome.bat
SITE = "https://www.cv-library.co.uk"
PER_PAGE = 250          # the site's largest "results per page"
RESULT_CAP = 10000      # the site shows no more than this for one search
DEFAULT_TOWNS = ["London", "Birmingham", "Manchester", "Liverpool", "Leeds", "Sheffield", "Bristol", "Newcastle", "Nottingham", "Leicester",
                 "Glasgow", "Edinburgh", "Cardiff", "Belfast", "Southampton", "Portsmouth", "Reading", "Oxford", "Cambridge", "Norwich",
                 "Brighton", "Coventry", "Bradford", "Hull", "Stoke-on-Trent", "Derby", "Plymouth", "Exeter", "Aberdeen", "York"]
ORDERS = {"-posted": "Most recent", "-relevance": "Relevance", "-salary": "Salary (high - low)", "salary": "Salary (low - high)"}
CARD = '[class*="JobCard_cardWrapper"]'

LIST_JS = """cards => cards.map(c => {
  const a = c.querySelector('a[class*="JobCard_titleText"]') || c.querySelector('a[href^="/job/"]');
  return {href: a ? a.getAttribute('href') : '', title: a ? a.innerText.trim() : '',
          lines: c.innerText.split('\\n').map(s => s.trim()).filter(Boolean)};
})"""

# One job page: the JobPosting JSON-LD and the breadcrumb (Healthcare > Social Care > ...).
DETAIL_JS = """() => {
  const ld = [...document.querySelectorAll('script[type="application/ld+json"]')].map(s => s.textContent);
  return {ld, title: document.title, h1: (document.querySelector('h1') || {}).innerText || '', body: document.body.innerText.slice(0, 600)};
}"""

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
FLAGS = {"featured", "easy apply", "new", "view more", "sponsored"}
TYPE_RE = re.compile(r"^(permanent|contract|temporary|full[- ]time|part[- ]time|apprenticeship|internship)\b", re.I)


def posted_iso(text, today=None):
    """'today' / 'yesterday' / '2 days ago' / '30th Oct' -> ISO date; anything else (weeks ago, odd text) -> UNK."""
    today = today or date.today()
    t = (text or "").strip().lower()
    if t in ("today", "just now") or re.search(r"\b(hour|minute)s?\b", t):
        return today.isoformat()
    if t == "yesterday":
        return (today - timedelta(days=1)).isoformat()
    m = re.match(r"(\d+)\s+days?\s+ago", t)
    if m:
        return (today - timedelta(days=int(m.group(1)))).isoformat()
    m = re.match(r"(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]{3})[a-z]*(?:\s+(\d{4}))?$", t)
    if m and m.group(2) in MONTHS:
        year = int(m.group(3)) if m.group(3) else today.year
        try:
            d = date(year, MONTHS[m.group(2)], int(m.group(1)))
        except ValueError:
            return UNK
        if not m.group(3) and d > today:   # "30th Dec" seen in January is last year's
            d = d.replace(year=year - 1)
        return d.isoformat()
    return UNK


def parse_card(row, today=None):
    """Card text lines -> fields. Card order: title / 'Posted <when> by <company>' / location / [salary] / [job type] / flags."""
    lines = row["lines"]
    company, when, rest = UNK, "", []
    posted_at = next((i for i, ln in enumerate(lines) if re.match(r"^Posted\b", ln)), None)
    if posted_at is not None:
        m = re.match(r"^Posted\s+(.*?)\s+by\s+(.*)$", lines[posted_at])
        if m:
            when, company = m.group(1), m.group(2).strip()
        else:
            when = re.sub(r"^Posted\s+", "", lines[posted_at])
        rest = lines[posted_at + 1:]
    location = salary = jobtype = UNK
    for ln in rest:
        low = ln.lower()
        if low in FLAGS:
            continue
        if "£" in ln or re.search(r"\bper (annum|day|hour|week|month)\b", low):
            if salary == UNK:
                salary = ln
        elif TYPE_RE.match(ln):
            if jobtype == UNK:
                jobtype = ln
        elif location == UNK:
            location = ln
    return {"title": row["title"] or (lines[0] if lines else UNK), "company": company, "location": location,
            "salary": salary, "jobtype": jobtype, "posted_text": when, "posted": posted_iso(when, today)}


def job_id_of(href):
    m = re.search(r"/job/([^/?]+)", href or "")   # '225712493', or 'job.3LUe...' for some employer-system adverts
    return m.group(1) if m else None


def to_job(row, old=None, today=None):
    """Card -> jobs row. Never wipes a description / exact dates we already hold from the details step."""
    f = parse_card(row, today)
    path = (row["href"] or "").split("?")[0]
    url = SITE + path if path.startswith("/") else UNK
    old = old or {}
    detailed = old.get("description") not in (None, "", UNK)
    keep = lambda k, new: old[k] if detailed and old.get(k) not in (None, "", UNK) else new   # noqa: E731
    return {
        "job_id": job_id_of(row["href"]), "source": SOURCE, "title": f["title"], "company": f["company"],
        "location": f["location"], "salary": f["salary"],
        "description": old.get("description") or UNK,
        "posted_date": keep("posted_date", f["posted"]),
        "closing_date": old.get("closing_date") if old.get("closing_date") not in (None, "", UNK) else UNK,
        "job_url": url, "apply_url": url,   # applying needs a CV-Library login (see header)
        "raw_record": json.dumps({**row, "parsed": f}, ensure_ascii=False),
    }


def html_to_text(raw):
    text = re.sub(r"(?i)</(p|div|li|h\d|ul|ol)>|<br\s*/?>", "\n", raw or "")
    text = htmllib.unescape(re.sub(r"<[^>]+>", "", text)).replace("\xa0", " ")
    return re.sub(r"\n{3,}", "\n\n", "\n".join(line.strip() for line in text.splitlines())).strip()


def town_slug(town):
    return re.sub(r"[^a-z0-9]+", "-", (town or "").lower()).strip("-")


def build_url(args, order, n, town=""):
    """/jobs for all UK, /jobs-in-<town> for one town (the site's own town pages; a plain location= parameter finds nothing)."""
    params = [("limit", PER_PAGE), ("order", order)]
    if args.keyword:
        params.append(("keyword", args.keyword))
    if town and args.distance:
        params.append(("distance", args.distance))
    if args.posted:
        params.append(("posted", args.posted))
    if n > 1:
        params.append(("page_number", n))
    return SITE + (f"/jobs-in-{town_slug(town)}" if town else "/jobs") + "?" + urlencode(params)


def challenge_present(page):
    """'blocked', 'challenge', or None."""
    try:
        title = page.title().lower()
    except Exception:
        return None
    if "attention required" in title or "access denied" in title:
        return "blocked"
    if "just a moment" in title or "verify you are human" in title or "pardon our interruption" in title:
        return "challenge"
    try:
        if page.locator("iframe[src*='challenges.cloudflare.com']").count() > 0:
            return "challenge"
    except Exception:
        pass
    return None


def wait_check(page):
    """Block while a browser check is showing; the human passes it, the script only waits."""
    waited = 0
    while True:
        kind = challenge_present(page)
        if kind is None:
            return
        if kind == "blocked":
            print("The site says access is denied: you are blocked. Stopping.", file=sys.stderr)
            raise SystemExit(2)
        if waited % 20 == 0:
            print("The site is showing a browser check: please pass it in the Chrome window.", flush=True)
        time.sleep(2)
        waited += 2
        if waited > 900:
            print("Gave up waiting for the browser check (15 minutes).", file=sys.stderr)
            raise SystemExit(2)


def load(page, url):
    """Open a page; on HTTP 403/429/503 (Cloudflare "Error 1015 Rate limiting") wait and retry (5, 10, 15 minutes),
    then stop the run (exit 2). Returns the status."""
    for attempt in (1, 2, 3):
        resp = page.goto(url, wait_until="domcontentloaded", timeout=90000)
        wait_check(page)
        status = resp.status if resp else 200
        if status not in (403, 429, 503):
            return status
        pause = 300 * attempt
        print(f"  HTTP {status} from the site (rate limit): waiting {pause // 60} minutes before trying again ({attempt}/3).", flush=True)
        time.sleep(pause)
    print("The site keeps refusing requests (HTTP 403/429/503). Stopping; run again later.", file=sys.stderr)
    raise SystemExit(2)


def read_total(page):
    """'Displaying 1 - 250 of 10,000+ jobs' -> (10000, True) ; exact totals -> (n, False); not found -> (0, False)."""
    m = re.search(r"Displaying\s+[\d,]+\s*-\s*[\d,]+\s+of\s+([\d,]+)(\+?)\s+jobs", page.inner_text("body"))
    return (int(m.group(1).replace(",", "")), bool(m.group(2))) if m else (0, False)


def read_search(page, conn, args, order, state, label, town=""):
    """Read one search (all pages the site allows). Returns True when the site's count was exact and below the cap,
    i.e. nothing more is reachable by re-sorting."""
    n_pages = total = None
    complete = False
    listings = 0
    n = 1
    while True:
        load(page, build_url(args, order, n, town))
        try:
            page.wait_for_selector(CARD, timeout=30000)
        except Exception:
            if n == 1 and page.locator('a[href^="/job/"]').count() > 0:
                print("The page lists jobs but the card layout has changed: the selector needs updating.", file=sys.stderr)
                raise SystemExit(1)
            break   # no cards: end of the results
        if n == 1:
            total, plus = read_total(page)
            reachable = min(total, RESULT_CAP) if total else RESULT_CAP
            complete = bool(total) and not plus and total < RESULT_CAP
            n_pages = math.ceil(reachable / PER_PAGE)
            if args.pages:
                n_pages = min(n_pages, args.pages)
            print(f"{label}: site shows {total:,}{'+' if plus else ''} jobs for this search; reading {n_pages} page(s).", flush=True)
        rows = page.eval_on_selector_all(CARD, LIST_JS)
        listings += len(rows)
        today = date.today()
        new_here = 0
        for row in rows:
            jid = job_id_of(row["href"])
            if not jid or jid in state["seen"]:
                continue
            if args.limit and state["number"] >= args.limit:
                return complete
            old = conn.execute("SELECT description, posted_date, closing_date FROM jobs WHERE source = ? AND job_id = ?",
                               (SOURCE, jid)).fetchone()
            old = dict(zip(("description", "posted_date", "closing_date"), old)) if old else None
            job = to_job(row, old, today)
            save_job(conn, job)
            state["seen"].add(jid)
            state["number"] += 1
            state["new"] += old is None
            new_here += 1
            print(f"  {state['number']:>6}. [{'refreshed' if old else 'new'}] {job['title']} - {job['company']}", flush=True)
        print(f"[{n}/{n_pages}] {label} page {n}: {len(rows)} on the page, {new_here} not seen before in this run.", flush=True)
        if (args.limit and state["number"] >= args.limit) or n >= n_pages or len(rows) < PER_PAGE:
            break
        n += 1
        time.sleep(args.delay)
    if complete and not args.pages and not (args.limit and state["number"] >= args.limit):
        # the site's count is of listings: an advert listed under several locations counts once for each
        print(f"{label}: read {listings:,} listings; the site says {total:,}" + (" - they match." if listings == total else
              " - DO NOT MATCH, some listings were missed."), flush=True)
    return complete


def scrape_list(page, conn, args):
    state = {"seen": set(), "new": 0, "number": 0, "searches": 0}
    orders = [o.strip() for o in args.orders.split(",") if o.strip()]
    towns = DEFAULT_TOWNS if args.towns.strip().lower() == "default" else [t.strip() for t in args.towns.split(",") if t.strip()]
    for town in towns or [""]:
        for i, order in enumerate(orders, 1):
            where = town or "all UK"
            complete = read_search(page, conn, args, order, state, f"{where}, search {i}/{len(orders)} ({ORDERS.get(order, order)})", town)
            state["searches"] += 1
            print(f"After {where} search {i}/{len(orders)}: {len(state['seen']):,} distinct jobs.", flush=True)
            if complete:
                print("The site's count for this search was exact and under 10,000, so this one search got everything here.", flush=True)
                break
            if args.limit and state["number"] >= args.limit:
                return len(state["seen"]), state["new"], state["searches"]
            time.sleep(args.delay)
    return len(state["seen"]), state["new"], state["searches"]


def posting_of(ld_texts):
    """(JobPosting dict or None, breadcrumb names list)."""
    posting, crumbs = None, []
    for raw in ld_texts:
        try:
            obj = json.loads(raw)
        except ValueError:
            continue
        for o in (obj if isinstance(obj, list) else [obj]):
            if not isinstance(o, dict):
                continue
            if o.get("@type") == "JobPosting":
                posting = o
            elif o.get("@type") == "BreadcrumbList":
                crumbs = [str(i.get("item", {}).get("name", "")) if isinstance(i.get("item"), dict) else str(i.get("name", ""))
                          for i in o.get("itemListElement", []) if isinstance(i, dict)]
    return posting, [c for c in crumbs if c]


def salary_from_posting(p):
    s = p.get("baseSalary")
    if not isinstance(s, dict):
        return ""
    v = s.get("value") if isinstance(s.get("value"), dict) else s
    try:
        text = money(float(v.get("minValue") or 0) or None, float(v.get("maxValue") or v.get("value") or 0) or None)
    except (TypeError, ValueError):
        return ""
    unit = (v.get("unitText") or "").lower()
    return f"{text} per {unit}" if text and unit else text


def scrape_details(page, conn, args):
    todo = conn.execute("SELECT job_id, title, job_url, company, salary, location FROM jobs WHERE source = ? AND "
                        "(description IS NULL OR description = ?) AND job_url LIKE 'http%' ORDER BY rowid", (SOURCE, UNK)).fetchall()
    todo = [t for t in todo if '"detail_missing"' not in (conn.execute(
        "SELECT raw_record FROM jobs WHERE source = ? AND job_id = ?", (SOURCE, t[0])).fetchone()[0] or "")]
    if args.limit:
        todo = todo[:args.limit]
    print(f"{len(todo)} job pages to read.", flush=True)
    ok = failed = 0
    for n, (job_id, title, url, company, list_salary, list_loc) in enumerate(todo, 1):
        raw = json.loads(conn.execute("SELECT raw_record FROM jobs WHERE source = ? AND job_id = ?", (SOURCE, job_id)).fetchone()[0])
        try:
            status = load(page, url)
            d = page.evaluate(DETAIL_JS)
            posting, crumbs = posting_of(d["ld"])
            if status in (404, 410) or not posting or len(html_to_text(posting.get("description"))) < 30:
                raw["detail_missing"] = date.today().isoformat()   # expired or changed: not retried until the next re-list
                conn.execute("UPDATE jobs SET raw_record = ? WHERE source = ? AND job_id = ?",
                             (json.dumps(raw, ensure_ascii=False), SOURCE, job_id))
                conn.commit()
                raise ValueError(f"no job description on the page (HTTP {status}; expired?)")
            posted = (posting.get("datePosted") or "")[:10]
            org = posting.get("hiringOrganization")
            org = org.get("name") if isinstance(org, dict) else None
            sal = salary_from_posting(posting)
            raw.pop("detail_missing", None)
            raw["detail"] = {"employmentType": posting.get("employmentType"), "industry": posting.get("industry"),
                             "category": crumbs, "datePosted": posting.get("datePosted"), "validThrough": posting.get("validThrough"),
                             "baseSalary": posting.get("baseSalary")}
            conn.execute("UPDATE jobs SET description = ?, posted_date = ?, company = ?, "
                         "salary = CASE WHEN salary = ? AND ? != '' THEN ? ELSE salary END, raw_record = ? "
                         "WHERE source = ? AND job_id = ?",
                         (html_to_text(posting["description"]), posted or UNK,
                          org if org and company == UNK else company, UNK, sal, sal,
                          json.dumps(raw, ensure_ascii=False), SOURCE, job_id))
            conn.commit()
            ok += 1
            print(f"[{n}/{len(todo)}] {job_id} {title[:60]} - {company}", flush=True)
        except SystemExit:
            raise
        except Exception as e:   # leave the job without a description; the next run tries it again (unless expired)
            failed += 1
            print(f"[{n}/{len(todo)}] {job_id} {title[:60]} - {company} FAILED: {e}", flush=True)
        time.sleep(args.detail_delay)
    return ok, failed


def wizard(args):
    """Terminal question flow (plain `python cvlibrary.py`)."""
    args.keyword = input("Search term (blank = none): ").strip()
    args.towns = input("Town or city, e.g. Leeds (blank = all UK; 'default' = 30 big cities; commas for several): ").strip()
    if args.towns:
        d = input("Within how many miles? (1,2,5,7,10,15,20,25,35,50,75,100; Enter = site default): ").strip()
        args.distance = d if d.isdigit() else ""
    p = input("Only jobs posted in the last N days? (1,2,3,7,15,30; Enter = any time): ").strip()
    args.posted = p if p in ("1", "2", "3", "7", "15", "30") else ""
    while True:
        a = input("How many jobs do you want to scrape? (number, blank = all): ").strip()
        if not a:
            break
        if a.isdigit() and int(a) > 0:
            args.limit = int(a)
            break
        print("  Type a number, or press Enter for all.")
    args.details = input("Also fetch full descriptions and exact dates for them now? (y = yes, Enter = list only): ").strip().lower() == "y"


def main():
    ap = argparse.ArgumentParser(description="Fetch CV-Library jobs into cvlibrary.sqlite.")
    ap.add_argument("--all", action="store_true", help="skip the questions: no filters, every reachable job, list only")
    ap.add_argument("--keyword", default="", help="search term (the site's search box)")
    ap.add_argument("--towns", default="", help="town names, comma separated, or 'default' for the built-in big cities (blank = all UK)")
    ap.add_argument("--distance", default="", help="miles around the town (1,2,5,7,10,15,20,25,35,50,75,100)")
    ap.add_argument("--posted", default="", choices=["", "1", "2", "3", "7", "15", "30"], help="only jobs posted in the last N days")
    ap.add_argument("--orders", default=",".join(ORDERS), help="comma list of sort orders to read: " + ", ".join(ORDERS))
    ap.add_argument("--pages", type=int, default=0, help="list pages per search (250 jobs each), 0 = all")
    ap.add_argument("--limit", type=int, default=0, help="stop after this many jobs, 0 = all")
    ap.add_argument("--delay", type=float, default=8.0, help="seconds between page loads (can only be raised)")
    ap.add_argument("--detail-delay", type=float, default=4.0, help="seconds between job pages in the details step (untested against the rate limit)")
    ap.add_argument("--details", action="store_true", help="after the list, also fetch each job's page")
    ap.add_argument("--details-only", action="store_true", help="skip the list; fetch pages for jobs already listed")
    ap.add_argument("--launch", action="store_true", help="start the script's own Chrome instead of using open_chrome.bat's")
    args = ap.parse_args()
    args.delay = max(args.delay, 8.0)   # 2.5 s got "Error 1015 Rate limiting" after about 42 pages (6 Nov)
    from playwright.sync_api import sync_playwright

    conn = init_db(DB_FILE)
    code = 0
    with sync_playwright() as p:
        if args.launch:
            ctx = p.chromium.launch_persistent_context(PROFILE, channel="chrome", headless=False)
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
        else:
            try:
                ctx = p.chromium.connect_over_cdp(CDP_URL).contexts[0]
            except Exception:
                print("Could not find the Chrome window. Double-click open_chrome.bat in this folder first, "
                      "leave that window open, then run this again.", file=sys.stderr)
                conn.close()
                sys.exit(2)
            page = ctx.new_page()   # a new tab in your Chrome
        try:
            if len(sys.argv) == 1 and sys.stdin.isatty():
                wizard(args)
            if not args.details_only:
                seen, new, searches = scrape_list(page, conn, args)
                export_csv(conn, SOURCE, CSV_FILE)
                print(f"Summary: list done, {seen:,} distinct jobs read, {new:,} new, from {searches} search(es). "
                      f"The site shows at most {RESULT_CAP:,} per search, so this is what those searches could reach.", flush=True)
            if args.details or args.details_only:
                ok, failed = scrape_details(page, conn, args)
                export_csv(conn, SOURCE, CSV_FILE)
                print(f"Summary: details done, {ok} read, {failed} failed.", flush=True)
                code = 1 if failed and not ok else 0
        except (KeyboardInterrupt, EOFError):
            print("\nCancelled.")
            code = 1
        except SystemExit as e:
            code = e.code or 1
        except Exception as e:
            print(f"FATAL: {type(e).__name__}: {e}", file=sys.stderr)
            code = 1
        finally:
            try:
                export_csv(conn, SOURCE, CSV_FILE)
            except Exception as e:
                print(f"WARNING: could not update the CSV ({type(e).__name__}); the jobs are safe in the sqlite file. "
                      "If the CSV is open in Excel, close it and run again.", file=sys.stderr)
            if args.launch:
                ctx.close()
            else:
                page.close()   # close only our tab; your Chrome stays open
            conn.close()
    sys.exit(code)


if __name__ == "__main__":
    main()
