#!/usr/bin/env python3
"""EuroBrussels scraper: collects every job from the country pages into eurobrussels.sqlite
and eurobrussels_jobs.csv. Polite (2 s minimum delay), stops at once if the site refuses.

Usage:  python eurobrussels.py [--limit N] [--pages N] [--delay S] [--no-details] [--all]
                               [--demo] [--selftest]
"""
import argparse
import contextlib
import io
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from datetime import date, timedelta
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup, Comment, NavigableString, Tag

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import common  # noqa: E402

SOURCE = "eurobrussels"
BASE = "https://www.eurobrussels.com"
USER_AGENT = "PersonalJobFinder/1.0 (personal use)"
DB_FILE = os.path.join(HERE, "eurobrussels.sqlite")
CSV_FILE = os.path.join(HERE, "eurobrussels_jobs.csv")
FIXTURES = os.path.join(HERE, "fixtures")
UNK = common.UNK

JOB_KEYS = ["job_id", "source", "title", "company", "location", "salary", "description",
            "posted_date", "closing_date", "job_url", "apply_url", "raw_record"]

BLOCK_TITLES = ("just a moment", "access denied", "attention required")


class Blocked(Exception):
    """Raised by the fetch function when the site refuses the request."""


class FetchError(Exception):
    """A page could not be fetched for a reason other than a block."""


class NoJobList(Exception):
    """The page has no <ul class="searchList">."""


# ----------------------------------------------------------------------------------------------
# Small helpers
# ----------------------------------------------------------------------------------------------

def norm(text):
    """Collapse all whitespace (including non-breaking spaces) to single spaces."""
    return re.sub(r"\s+", " ", text or "").strip()


def is_blank(value):
    return value is None or str(value).strip() == "" or value == UNK


def pick(new, old):
    """Prefer a real new value, else a real old value, else the new one."""
    if not is_blank(new):
        return new
    if not is_blank(old):
        return old
    return new


def inside(el, root):
    """True if el is root or a descendant of root (identity test, not equality)."""
    if el is root:
        return True
    return any(p is root for p in el.parents)


MONTHS = {}
for _i, _n in enumerate(["january", "february", "march", "april", "may", "june", "july",
                         "august", "september", "october", "november", "december"], start=1):
    MONTHS[_n] = _i
    MONTHS[_n[:3]] = _i
MONTHS["sept"] = 9


# ----------------------------------------------------------------------------------------------
# Dates
# ----------------------------------------------------------------------------------------------

def parse_dates(text, today):
    """Return (posted_date, closing_date) as ISO strings or "" from the .postedDate text."""
    text = norm(text)
    low = text.lower()
    posted = ""
    closing = ""

    try:
        m = re.search(r"(?:\bposted\s+)?\b(\d+)\s+days?\s+ago\b", low)
        if m:
            posted = (today - timedelta(days=int(m.group(1)))).isoformat()
        elif re.search(r"\bposted\s+today\b", low) or low == "today":
            posted = today.isoformat()
        elif re.search(r"\bposted\s+yesterday\b", low) or low == "yesterday":
            posted = (today - timedelta(days=1)).isoformat()
    except OverflowError:
        posted = ""

    try:
        m = re.search(r"\bdeadline\s+(\d{1,2})(?:st|nd|rd|th)?\s+([a-z]+)(?:\s+(\d{4}))?", low)
        if m:
            day = int(m.group(1))
            month = MONTHS.get(m.group(2))
            if month:
                if m.group(3):
                    try:
                        closing = date(int(m.group(3)), month, day).isoformat()
                    except ValueError:
                        closing = ""
                else:
                    for year in range(today.year, today.year + 6):
                        try:
                            d = date(year, month, day)
                        except ValueError:
                            continue
                        if d >= today:
                            closing = d.isoformat()
                            break
        if not closing:
            m = re.search(r"\b(\d+)\s+days?\s+left\b", low)
            if m:
                closing = (today + timedelta(days=int(m.group(1)))).isoformat()
            elif re.search(r"\bexpiring\s+today\b", low):
                closing = today.isoformat()
    except OverflowError:
        closing = ""
    return posted, closing


# ----------------------------------------------------------------------------------------------
# Parsing
# ----------------------------------------------------------------------------------------------

def parse_countries(html):
    """Read the 'Jobs by Country' box only. Returns [(slug, country_name, count), ...]."""
    soup = BeautifulSoup(html, "html.parser")
    heading = None
    for h in soup.find_all(["h2", "h3", "h4", "h5"]):
        if norm(h.get_text()).lower() == "jobs by country":
            heading = h
            break
    if heading is None:
        return []
    links = []
    for sib in heading.next_siblings:
        if not isinstance(sib, Tag):
            continue
        if sib.name in ("h1", "h2", "h3", "h4", "h5", "h6"):
            break
        if sib.name == "a":
            links.append(sib)
        else:
            links.extend(sib.find_all("a"))
    result = []
    seen = set()
    for a in links:
        href = (a.get("href") or "").strip()
        href = re.sub(r"^https?://(?:www\.)?eurobrussels\.com", "", href)
        mh = re.match(r"^/jobs/([^/?#]+)/?$", href)
        mt = re.match(r"^(.*?)\s*\((\d[\d,]*)\)$", norm(a.get_text()))
        if not mh or not mt:
            continue
        slug = mh.group(1)
        if slug in seen:
            continue
        seen.add(slug)
        result.append((slug, mt.group(1).strip(), int(mt.group(2).replace(",", ""))))
    return result


def _text_of(li, selector):
    el = li.select_one(selector)
    return norm(el.get_text()) if el is not None else ""


def parse_list(html, country_slug, country_name, today):
    """Return the job dicts (12 keys) on one country page, unique by job_id, in page order.
    Raises NoJobList if the page has no <ul class="searchList">."""
    soup = BeautifulSoup(html, "html.parser")
    if soup.select_one("ul.searchList") is None:
        raise NoJobList("no <ul class=\"searchList\"> on the %s page" % country_slug)
    jobs = []
    seen = set()
    for li in soup.select("ul.searchList li"):
        a = li.select_one("h3 a[href]")
        if a is None:
            continue
        href = a["href"].strip()
        m = re.search(r"/job_display/(\d+)(?:/|$)", href)
        if not m:
            continue
        job_id = "%s:%s" % (SOURCE, m.group(1))
        if job_id in seen:
            continue
        seen.add(job_id)

        title = norm(a.get_text()) or UNK
        company = _text_of(li, ".companyName") or UNK
        loc = _text_of(li, ".location")
        if not loc:
            loc = UNK
        elif country_slug != "multiple_countries" and country_name.lower() not in loc.lower():
            loc = "%s, %s" % (loc, country_name)
        salary = _text_of(li, ".salary") or UNK

        pd_el = li.select_one(".postedDate")
        posted_text = norm(pd_el.get_text(" ")) if pd_el is not None else ""
        posted, closing = parse_dates(posted_text, today)

        path = href if href.startswith("/") else urlparse(href).path
        raw = {
            "href": href,
            "tags": [norm(b.get_text()) for b in li.select(".badge")],
            "posted_text": posted_text,
            "country_page": country_slug,
            "today": today.isoformat(),
        }
        jobs.append({
            "job_id": job_id,
            "source": SOURCE,
            "title": title,
            "company": company,
            "location": loc,
            "salary": salary,
            "description": UNK,
            "posted_date": posted,
            "closing_date": closing,
            "job_url": BASE + path,
            "apply_url": UNK,
            "raw_record": json.dumps(raw, ensure_ascii=False),
        })
    return jobs


_BLOCK_TAGS = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "table", "tr",
               "blockquote", "section", "article", "hr", "pre"}
_BREAK = "\x00"


def _html_to_text(root):
    out = []

    def walk(node):
        for ch in node.children:
            if isinstance(ch, Comment):
                continue
            if isinstance(ch, NavigableString):
                out.append(re.sub(r"\s+", " ", str(ch)))
                continue
            if not isinstance(ch, Tag):
                continue
            n = ch.name
            if n in ("script", "style"):
                continue
            if n == "br":
                out.append(_BREAK)
            elif n == "li":
                out.append(_BREAK + "- ")
                walk(ch)
                out.append(_BREAK)
            elif n in _BLOCK_TAGS:
                out.append(_BREAK)
                walk(ch)
                out.append(_BREAK)
            else:
                walk(ch)

    walk(root)
    lines = []
    for line in "".join(out).split(_BREAK):
        line = re.sub(r"[ \t]+", " ", line).strip()
        if line and line != "-":
            lines.append(line)
    return "\n".join(lines)


def _first_tag_child(div):
    for c in div.children:
        if isinstance(c, Tag):
            return c
    return None


def _find_apply_url(div, job_url):
    """First http link (not on eurobrussels.com) after the 'How to apply' heading inside div."""
    heading = None
    level = 7
    for el in div.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "strong", "b"]):
        t = norm(el.get_text()).lower().rstrip(":")
        if el.name in ("strong", "b"):
            if t == "how to apply":
                heading, level = el, 7
                break
        elif "how to apply" in t and len(t) < 60:
            heading, level = el, int(el.name[1])
            break
    if heading is None:
        return job_url
    for el in heading.find_all_next(True):
        if not inside(el, div):
            break
        if re.fullmatch(r"h[1-6]", el.name) and int(el.name[1]) <= level:
            break
        if el.name == "a":
            href = (el.get("href") or "").strip()
            if re.match(r"(?i)^https?://", href):
                host = (urlparse(href).hostname or "").lower()
                if host != "eurobrussels.com" and not host.endswith(".eurobrussels.com"):
                    return href
    return job_url


def parse_job(html, job_url):
    """Return {"description": ..., "apply_url": ...} from a job page."""
    soup = BeautifulSoup(html, "html.parser")
    div = None
    for d in soup.find_all("div", class_="jobDisplay"):
        if "moreJobSearches" not in (d.get("class") or []):
            div = d
            break
    if div is None:
        print("WARNING: no div.jobDisplay on %s" % job_url, flush=True)
        return {"description": UNK, "apply_url": job_url}

    for c in div.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()

    # logo image (and its now-empty wrapper)
    for img in div.find_all("img"):
        parent = img.parent
        img.decompose()
        if parent is not None and parent is not div and not parent.get_text(strip=True):
            parent.decompose()

    # leading h2 headings (title, company, location)
    while True:
        first = _first_tag_child(div)
        if first is None:
            break
        if first.name == "h2":
            first.decompose()
        elif first.name in ("p", "div") and not first.get_text(strip=True):
            first.decompose()
        else:
            break

    # "Don't forget to mention EuroBrussels" line and the share-buttons block
    for el in div.select("div.apply"):
        el.decompose()
    for sel in (".shareJob", ".socialMedia"):
        for el in div.select(sel):
            if el.parent is None:
                continue
            target = el
            row = el.find_parent("div", class_="row")
            if row is not None and row is not div and inside(row, div):
                target = row
            target.decompose()

    apply_url = _find_apply_url(div, job_url)
    text = _html_to_text(div)
    return {"description": text or UNK, "apply_url": apply_url}


# ----------------------------------------------------------------------------------------------
# Fetching
# ----------------------------------------------------------------------------------------------

def make_fetcher(delay):
    """Real fetch function: waits `delay` seconds between requests, raises Blocked if refused."""
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    state = {"last": None}

    def fetch(url):
        attempts = 0
        while True:
            if state["last"] is not None:
                wait = delay - (time.monotonic() - state["last"])
                if wait > 0:
                    time.sleep(wait)
            attempts += 1
            try:
                resp = session.get(url, timeout=30)
            except requests.RequestException as e:
                state["last"] = time.monotonic()
                if attempts <= 2:
                    continue
                raise FetchError("connection problem for %s: %s" % (url, e))
            state["last"] = time.monotonic()
            code = resp.status_code
            if code in (403, 429, 503):
                raise Blocked("HTTP %d for %s" % (code, url))
            if code >= 500:
                if attempts <= 2:
                    continue
                raise FetchError("HTTP %d for %s" % (code, url))
            if code >= 400:
                raise FetchError("HTTP %d for %s" % (code, url))
            text = resp.content.decode("utf-8", errors="replace")
            m = re.search(r"<title[^>]*>(.*?)</title>", text, re.I | re.S)
            title = norm(m.group(1)).lower() if m else ""
            if any(b in title for b in BLOCK_TITLES):
                raise Blocked("block page (title: %s) for %s" % (norm(m.group(1)), url))
            return text

    return fetch


# ----------------------------------------------------------------------------------------------
# Command line and run
# ----------------------------------------------------------------------------------------------

def _pos_int(s):
    v = int(s)
    if v < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return v


def build_parser():
    p = argparse.ArgumentParser(description="Scrape all EuroBrussels jobs into SQLite and CSV.",
                                allow_abbrev=False)
    p.add_argument("--limit", type=_pos_int, help="stop after saving N jobs")
    p.add_argument("--pages", type=_pos_int, help="read at most N country pages")
    p.add_argument("--delay", type=float, default=2.0, help="seconds between requests (min 2)")
    p.add_argument("--no-details", action="store_true", help="list only, no job pages")
    p.add_argument("--all", action="store_true", help="accepted and ignored")
    p.add_argument("--demo", action="store_true", help="run on the fixtures, no internet")
    p.add_argument("--selftest", action="store_true", help="run the built-in checks")
    return p


def parse_args(argv):
    try:
        return build_parser().parse_args(argv), 0
    except SystemExit as e:
        return None, (0 if e.code in (0, None) else 1)


def _save_one(fetch, args, conn, job, st, total):
    job_id = job["job_id"]
    known = common.is_known(conn, SOURCE, job_id)
    old = None
    if known:
        old = conn.execute("SELECT description, apply_url, posted_date, closing_date FROM jobs "
                           "WHERE source = ? AND job_id = ?", (SOURCE, job_id)).fetchone()
    old_desc = old[0] if old else None
    need_detail = (not args.no_details) and (not known or is_blank(old_desc))

    if need_detail:
        try:
            det = parse_job(fetch(job["job_url"]), job["job_url"])
            job["description"] = det["description"]
            job["apply_url"] = det["apply_url"]
        except Blocked:
            raise
        except Exception as e:  # saved from the card; fetched again on a later run
            print("WARNING: job page failed (%s): %s" % (job["job_url"], e), flush=True)

    if old:
        job["description"] = pick(job["description"], old[0])
        job["apply_url"] = pick(job["apply_url"], old[1])
        if not is_blank(old[2]):
            job["posted_date"] = old[2]
        if not job["closing_date"]:
            job["closing_date"] = old[3] or ""

    common.save_job(conn, {k: job[k] for k in JOB_KEYS})
    st["saved"] += 1
    status = "refreshed" if known else "new"
    st["refreshed" if known else "new"] += 1
    print("[%d/%d] %s %s | %s" % (st["saved"], total, status, job["title"], job["company"]),
          flush=True)


def _crawl(fetch, args, conn, today, st):
    first_html = fetch(BASE + "/jobs/belgium")
    countries = parse_countries(first_html)
    if not countries:
        print("ERROR: no 'Jobs by Country' box found on the Belgium page.", flush=True)
        return 1
    st["expected"] = sum(c[2] for c in countries)
    belgium = next((c for c in countries if c[0] == "belgium"), ("belgium", "Belgium", None))
    pages = [belgium] + [c for c in countries if c[0] != "belgium"]
    total = args.limit if args.limit else st["expected"]

    order = []
    seen = set()
    problems = belgium[2] is None
    pages_read = 0
    for idx, (slug, name, count) in enumerate(pages):
        if args.pages and idx >= args.pages:
            break
        html = first_html if idx == 0 else fetch("%s/jobs/%s" % (BASE, slug))
        pages_read += 1
        try:
            jobs = parse_list(html, slug, name, date_today(today))
        except NoJobList as e:
            if count == 0:
                jobs = []
            else:
                print("ERROR: %s" % e, flush=True)
                return 1
        if count is not None and len(jobs) != count:
            print("WARNING: %s: read %d of %d" % (slug, len(jobs), count), flush=True)
            problems = True
        for job in jobs:
            if job["job_id"] in seen:
                continue
            seen.add(job["job_id"])
            order.append(job["job_id"])
            st["listed"] += 1
            _save_one(fetch, args, conn, job, st, total)
            if args.limit and st["saved"] >= args.limit:
                return 0

    complete = (not args.limit and not args.pages and pages_read == len(pages) and not problems)
    if complete:
        conn.execute("DELETE FROM job_order")
        conn.executemany("INSERT INTO job_order (job_id, pos) VALUES (?, ?)",
                         [(j, i + 1) for i, j in enumerate(order)])
        conn.commit()
    return 0


def date_today(today):
    return today


def run(fetch, argv, db_file, csv_file, today):
    """Run the whole pipeline. Returns 0 (ok), 1 (error) or 2 (blocked)."""
    args, code = parse_args(argv)
    if args is None:
        return code
    conn = common.init_db(db_file)
    conn.execute("CREATE TABLE IF NOT EXISTS job_order (job_id TEXT PRIMARY KEY, pos INTEGER)")
    conn.commit()
    st = {"new": 0, "refreshed": 0, "listed": 0, "saved": 0, "expected": 0}
    try:
        code = _crawl(fetch, args, conn, today, st)
    except Blocked as e:
        print("BLOCKED: %s" % e, flush=True)
        print("The site refused the request. Stopping now (no retry, no workaround). "
              "Try again later.", flush=True)
        code = 2
    except Exception as e:
        print("ERROR: %s" % e, flush=True)
        code = 1
    csv_rows = 0
    stored = 0
    try:
        common.flush_seen(conn)
        csv_rows = common.export_csv(conn, SOURCE, csv_file)
        stored = conn.execute("SELECT COUNT(*) FROM jobs WHERE source = ?", (SOURCE,)).fetchone()[0]
    except Exception as e:
        print("ERROR while finishing: %s" % e, flush=True)
        code = code or 1
    finally:
        conn.close()
    print("Summary: New jobs saved: %d  Refreshed: %d  Listed: %d of %d  Stored: %d  CSV rows: %d"
          % (st["new"], st["refreshed"], st["listed"], st["expected"], stored, csv_rows),
          flush=True)
    return code


# ----------------------------------------------------------------------------------------------
# Fixtures, demo and self-test
# ----------------------------------------------------------------------------------------------

def _read_fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return f.read()


def _fake_fetch(list_html, job_html, calls):
    def fetch(url):
        calls.append(url)
        if url.endswith("/jobs/belgium"):
            return list_html
        if "/job_display/" in url:
            return job_html
        if "/jobs/" in url:
            return '<ul class="searchList"></ul>'
        raise FetchError("unexpected URL in test: %s" % url)
    return fetch


def demo():
    list_html = _read_fixture("list.html")
    job_html = _read_fixture("job.html")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db = os.path.join(tmp, "demo.sqlite")
        csv_file = os.path.join(tmp, "demo.csv")
        code = run(_fake_fetch(list_html, job_html, []), [], db, csv_file, date(2026, 11, 29))
        conn = sqlite3.connect(db)
        try:
            rows = conn.execute("SELECT job_id, title, company, location, salary, posted_date, "
                                "closing_date, job_url, apply_url, description FROM jobs "
                                "ORDER BY rowid").fetchall()
        finally:
            conn.close()
    print("\nRows in the demo database:")
    for r in rows:
        print("-" * 70)
        for label, val in zip(["job_id", "title", "company", "location", "salary", "posted",
                               "closing", "job_url", "apply_url"], r[:9]):
            print("%-10s %s" % (label, val))
        print("%-10s %s" % ("descr.", r[9][:90].replace("\n", " ")))
    return code


class _Fail(Exception):
    pass


def _quiet(fetch, argv, db, csv_file, today):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = run(fetch, argv, db, csv_file, today)
    return code, buf.getvalue()


def _q(db, sql, params=()):
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql, params).fetchall()
    finally:
        conn.close()


def _selftest_body(check):
    today = date(2026, 11, 29)
    list_html = _read_fixture("list.html")
    job_html = _read_fixture("job.html")

    # --- parse_countries (values copied by hand from the brief)
    countries = parse_countries(list_html)
    check("parse_countries returns 9 entries", len(countries) == 9, len(countries))
    check("first country is belgium 58", countries[0] == ("belgium", "Belgium", 58), countries[0])
    check("last country is multiple_countries 4",
          countries[-1] == ("multiple_countries", "Multiple Countries", 4), countries[-1])
    check("united_kingdom name", ("united_kingdom", "United Kingdom", 4) in countries)
    check("counts add up to 86", sum(c[2] for c in countries) == 86, sum(c[2] for c in countries))

    # --- parse_list
    jobs = parse_list(list_html, "belgium", "Belgium", today)
    check("parse_list returns 8 jobs", len(jobs) == 8, len(jobs))
    check("every job has exactly the 12 keys", all(list(j.keys()) == JOB_KEYS for j in jobs))
    expected = [
        ("eurobrussels:298933", "Issue Manager - Ingredients Defence", "Cosmetics Europe",
         "Brussels, Belgium", UNK, "2026-11-10", "2026-12-10"),
        ("eurobrussels:298758", "Project Manager",
         "AIM - International Association of Mutual Benefit Societies",
         "Brussels, Belgium", UNK, "2026-11-05", "2026-12-15"),
        ("eurobrussels:299739", "Head of Visits and Operations (BEL26-023617)",
         "UK Mission to the European Union", "Brussels, Belgium",
         "\u20ac 7,410.94 per month gross", "2026-11-27", "2026-12-10"),
        ("eurobrussels:299629", "Senior Account Executive", "Spaak Technologies",
         "Brussels, Belgium", UNK, "2026-11-26", ""),
        ("eurobrussels:299251", "Legal Policy Intern",
         "CCBE - Council of Bars and Law Societies of Europe", "Brussels, Belgium",
         "\u20ac 1,200 per month", "2026-11-18", "2026-12-02"),
        ("eurobrussels:299683", "Policy Trainee, Cloud and AI Development Act", "Volt Europa",
         "Brussels, Belgium", "\u20ac 1856 per month gross", "2026-11-27", "2026-12-06"),
        ("eurobrussels:299583", "Shipping Analyst Intern", "T&E - Transport & Environment",
         "Brussels, Belgium", "\u20ac 1,800 per month", "2026-11-25", "2026-11-29"),
        ("eurobrussels:298044", "Internship - EU Public Policy Office", "TUI Group",
         "Zaventem, Belgium", UNK, "2026-10-21", ""),
    ]
    for exp, job in zip(expected, jobs):
        got = (job["job_id"], job["title"], job["company"], job["location"], job["salary"],
               job["posted_date"], job["closing_date"])
        check("parse_list %s" % exp[0], got == exp, "got %r" % (got,))
    first = jobs[0]
    check("source and job_url",
          first["source"] == "eurobrussels" and first["job_url"] == BASE +
          "/job_display/298933/Issue_Manager_Ingredients_Defence_Cosmetics_Europe_Brussels_Belgium")
    raw = json.loads(first["raw_record"])
    check("raw_record tags", raw["tags"] == ["Consumers, Public Health and Food Safety",
                                              "Industry Association", "Research and Innovation"],
          raw["tags"])
    check("raw_record posted text, country, today",
          raw["posted_text"] == "Posted 19 days ago Deadline 10 December"
          and raw["country_page"] == "belgium" and raw["today"] == "2026-11-29", raw)
    mc = parse_list(list_html, "multiple_countries", "Multiple Countries", today)
    check("no country added on multiple_countries", mc[0]["location"] == "Brussels",
          mc[0]["location"])

    # --- dates
    check("deadline year rollover",
          parse_dates("Posted 5 days ago Deadline 6 January", date(2026, 12, 20))[1] == "2027-01-06")
    check("deadline today counts", parse_dates("Deadline 29 November", today)[1] == "2026-11-29")
    check("1 day ago", parse_dates("Posted 1 day ago", today)[0] == "2026-11-28")
    check("posted today / yesterday",
          parse_dates("Posted today", today)[0] == "2026-11-29"
          and parse_dates("Posted yesterday", today)[0] == "2026-11-28")
    check("1 day left", parse_dates("1 day left Posted 2 days ago", today) ==
          ("2026-11-27", "2026-11-30"))
    check("Expiring today is not a posted date", parse_dates("Expiring today", today) ==
          ("", "2026-11-29"))
    check("other wording gives empty dates", parse_dates("Sometime soon", today) == ("", ""))

    # --- parse_job
    url = (BASE + "/job_display/298758/Project_Manager_AIM_International_Association_of_"
           "Mutual_Benefit_Societies_Brussels_Belgium")
    det = parse_job(job_html, url)
    desc = det["description"]
    check("description starts correctly",
          desc.startswith("The International Association of Mutual Benefit Societies (AIM) is seeking"),
          desc[:80])
    check("description has list item",
          "- Strategic advocacy towards European and international institutions" in desc)
    check("description has how-to-apply text",
          "Please submit your CV and motivation letter by" in desc)
    check("description has no extras",
          "Share this Job" not in desc and "mention EuroBrussels" not in desc
          and "More Job Searches" not in desc)
    check("apply_url falls back to job url", det["apply_url"] == url, det["apply_url"])
    with contextlib.redirect_stdout(io.StringIO()):
        empty = parse_job("<html><body>nothing</body></html>", url)
    check("page without jobDisplay gives unknown description", empty["description"] == UNK)
    ext = parse_job('<div class="jobDisplay"><h2>T</h2><p>Text</p><h3>How to apply</h3>'
                    '<p><a href="https://www.eurobrussels.com/x">a</a> '
                    '<a href="https://careers.example.org/job/1">b</a></p></div>', url)
    check("apply_url picks first external http link",
          ext["apply_url"] == "https://careers.example.org/job/1", ext["apply_url"])

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        # --- two runs, no-details run, summary
        db = os.path.join(tmp, "a.sqlite")
        csv_file = os.path.join(tmp, "a.csv")
        conn = common.init_db(db)
        conn.execute("CREATE TABLE IF NOT EXISTS job_order (job_id TEXT PRIMARY KEY, pos INTEGER)")
        conn.execute("INSERT INTO job_order VALUES ('sentinel', 1)")
        conn.commit()
        conn.close()

        calls = []
        fetch = _fake_fetch(list_html, job_html, calls)
        code, out = _quiet(fetch, [], db, csv_file, today)
        check("first run exits 0", code == 0, code)
        check("WARNING read 8 of 58 printed", "WARNING: belgium: read 8 of 58" in out, out[-300:])
        check("job_order unchanged after incomplete run",
              _q(db, "SELECT job_id, pos FROM job_order") == [("sentinel", 1)])
        check("8 rows stored", _q(db, "SELECT COUNT(*) FROM jobs")[0][0] == 8)
        check("8 job pages fetched", sum(1 for u in calls if "/job_display/" in u) == 8)
        check("progress line", "[1/86] new Issue Manager - Ingredients Defence | Cosmetics Europe"
              in out)
        check("summary line",
              "Summary: New jobs saved: 8  Refreshed: 0  Listed: 8 of 86  Stored: 8  CSV rows: 8"
              in out, out.strip().splitlines()[-1])
        with open(csv_file, encoding="utf-8-sig") as f:
            check("CSV has header + 8 rows", len(f.read().strip().splitlines()) == 9)

        calls.clear()
        code, out = _quiet(fetch, [], db, csv_file, date(2026, 11, 30))
        check("second run: still one row per job",
              _q(db, "SELECT COUNT(*), COUNT(DISTINCT job_id) FROM jobs")[0] == (8, 8))
        check("second run fetched no job pages",
              not any("/job_display/" in u for u in calls), calls)
        check("second run says refreshed", "New jobs saved: 0  Refreshed: 8" in out)
        check("stored posted_date kept despite new today",
              _q(db, "SELECT posted_date FROM jobs WHERE job_id='eurobrussels:298933'")[0][0]
              == "2026-11-10")

        _q_conn = sqlite3.connect(db)
        _q_conn.execute("UPDATE jobs SET description = ? WHERE job_id = 'eurobrussels:299629'",
                        (UNK,))
        _q_conn.commit()
        _q_conn.close()
        calls.clear()
        _quiet(fetch, [], db, csv_file, today)
        check("job stored without description is fetched again",
              sum(1 for u in calls if "/job_display/" in u) == 1, calls)

        calls.clear()
        code, out = _quiet(fetch, ["--no-details"], db, csv_file, today)
        rows = _q(db, "SELECT description, apply_url FROM jobs WHERE job_id='eurobrussels:298758'")
        check("--no-details run exits 0 and fetches no job pages",
              code == 0 and not any("/job_display/" in u for u in calls))
        check("--no-details keeps stored description and apply_url",
              rows[0][0].startswith("The International Association") and rows[0][1] == url,
              rows[0][1])

        # --- blocked
        calls_b = []

        def blocked(u):
            calls_b.append(u)
            raise Blocked("test block")

        code, out = _quiet(blocked, [], os.path.join(tmp, "b.sqlite"),
                           os.path.join(tmp, "b.csv"), today)
        check("blocked gives exit code 2", code == 2, code)
        check("blocked fetch called once", len(calls_b) == 1, len(calls_b))

        # --- limit
        db_l = os.path.join(tmp, "l.sqlite")
        code, out = _quiet(_fake_fetch(list_html, job_html, []), ["--limit", "3"], db_l,
                           os.path.join(tmp, "l.csv"), today)
        check("--limit 3 saves exactly 3 jobs",
              code == 0 and _q(db_l, "SELECT COUNT(*) FROM jobs")[0][0] == 3
              and out.count("] new ") == 3, out)
        check("--limit leaves job_order empty",
              _q(db_l, "SELECT COUNT(*) FROM job_order")[0][0] == 0)

        # --- complete run replaces job_order (sidebar counts rewritten to match the fixture)
        matching = re.sub(r"\((\d+)\)", lambda m: "(8)" if m.group(1) == "58" else "(0)",
                          list_html)
        db_c = os.path.join(tmp, "c.sqlite")
        code, out = _quiet(_fake_fetch(matching, job_html, []), ["--no-details"], db_c,
                           os.path.join(tmp, "c.csv"), today)
        order = _q(db_c, "SELECT job_id, pos FROM job_order ORDER BY pos")
        check("complete run exits 0 without warning", code == 0 and "WARNING" not in out, out)
        check("complete run fills job_order in page order",
              order == [(e[0], i + 1) for i, e in enumerate(expected)], order)


def selftest():
    count = [0]

    def check(label, ok, detail=""):
        count[0] += 1
        if not ok:
            print("FAIL: %s%s" % (label, " (%s)" % detail if detail != "" else ""), flush=True)
            raise _Fail(label)
        print("ok %2d  %s" % (count[0], label), flush=True)

    try:
        _selftest_body(check)
    except _Fail:
        return 1
    except Exception as e:
        print("FAIL: unexpected error: %r" % (e,), flush=True)
        return 1
    print("SELFTEST PASSED (%d checks)" % count[0], flush=True)
    return 0


def main():
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    args, code = parse_args(sys.argv[1:])
    if args is None:
        return code
    if args.selftest:
        return selftest()
    if args.demo:
        return demo()
    delay = max(2.0, args.delay)
    if args.delay < 2.0:
        print("Note: --delay raised to the minimum of 2 seconds.", flush=True)
    return run(make_fetcher(delay), sys.argv[1:], DB_FILE, CSV_FILE, date.today())


if __name__ == "__main__":
    sys.exit(main())
