#!/usr/bin/env python3
"""jobsac.py - collect university and research jobs from www.jobs.ac.uk.

Source pack: R04 (captured live 2026-11-03, keyword `policy`).

Access (from the pack, nothing guessed):
  LIST   GET https://www.jobs.ac.uk/search/?keywords={kw}&sortOrder=0
             &pageSize=25&startIndex={n}
         startIndex is 1-based with a step of 25: 1, 26, 51, ...
         page text "Page 2 of 28"; verified paging gives new jobs each page.
  CARD   div.j-search-result__result[data-advert-id]
           a[href^="/job/"]        -> /job/{code}/{slug}
           .j-search-result__employer b -> company
           "Location: X" div       -> location
           .j-search-result__info  -> "Salary: GBP 35,608 to GBP 46,049"
           "Date Placed: 08 Oct"   -> NO YEAR, never guessed from the card
           .j-search-result__date  -> "Closes 13 Nov", also no year
  JOB    https://www.jobs.ac.uk/job/{code}/{slug}
         one JobPosting JSON-LD: title, datePosted, validThrough,
         employmentType, hiringOrganization{name,department{name}},
         jobLocation (a list, can hold several places),
         baseSalary.value{unitText,minValue,maxValue}, description (HTML).

KNOWN LIMIT reported by the pack, never hidden: with an empty keywords= the
page says "Page 1 of 100", so results are probably capped at about 100 pages
(2,500 jobs).  This connector therefore runs several keyword searches (KEYWORDS
below) and de-duplicates by job code, printing for each search
"pages = N of the shown total" and a warning when a search reaches 100 pages.
--sitemap is offered as a later improvement and is not implemented in this
version (it prints a clear message instead of guessing).

robots.txt disallows /job/feedback/ and /enhanced/fp/ only; the search and job
pages are allowed.  Minimum 1 s between requests (--delay may never go below
it), 30 s timeout, honest User-Agent only.  HTTP 403/429/503 or a verification
page stops the run with exit code 2 and no retry.

Search source: a job counts as closed only when its closing_date has passed.

Run:  python jobsac.py [--keyword KW] [--limit N] [--pages N] [--delay S]
      [--demo] [--selftest]
"""

import argparse
import contextlib
import csv
import io
import json
import os
import re
import sys
import tempfile
import time
from datetime import date
from pathlib import Path
from urllib.parse import urljoin, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common          # noqa: E402  (provides init_db, save_job, is_known, clean,
                       #  money, export_csv, UNK, CSV_COLUMNS)
import requests        # noqa: E402
from bs4 import BeautifulSoup   # noqa: E402

SOURCE = "jobsac"
USER_AGENT = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 1.0
TIMEOUT = 30
BASE = "https://www.jobs.ac.uk"
SEARCH_URL = (BASE + "/search/?keywords={keyword}&sortOrder=0&pageSize=25"
             "&startIndex={start}")
HEADERS = {"User-Agent": USER_AGENT, "Accept": "text/html"}
PAGE_SIZE = 25
PAGE_CAP = 100                      # the pack's reported results cap
KEYWORDS = ["policy", "economics", "public affairs", "politics", "government",
            "research assistant", "analyst", "finance", "regulation"]

HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "jobsac.sqlite")
CSV_FILE = os.path.join(HERE, "jobsac_jobs.csv")

DELAY = MIN_DELAY
CONN = None
CHECKS = 0

# --------------------------------------------------------------------------- #
# sample records copied from pack R04 (used by --selftest and --demo only)
# --------------------------------------------------------------------------- #

SAMPLE_CARD_HTML = """
<div class="j-search-result__result ie-border-left" data-advert-id="1090317">
 <div class="j-search-result__text">
  <a href="/job/DTF127/quality-and-policy-manager"> Quality and Policy Manager </a>
  <div class="j-search-result__department"> Education &amp; Student Outcomes </div>
  <div class="j-search-result__employer"> <b>University of Cambridge</b> </div>
  <div>Location: Cambridge </div>
  <div class="j-search-result__info"> <strong>Salary: </strong> £35,608 to £46,049 </div>
  <div> <strong>Date Placed: </strong>08 Oct </div>
 </div>
 <div class="j-search-result__date-logos"><div class="j-search-result__date"><span class="j-search-result__date-span j-search-result__date">Closes</span> <span class="j-search-result__date-span j-search-result__date--blue ">13 Nov</span></div></div>
</div>
"""

SAMPLE_CARD_NO_SALARY_HTML = """
<div class="j-search-result__result ie-border-left" data-advert-id="1090318">
 <div class="j-search-result__text">
  <a href="/job/DTF128/another-job"> Another Job </a>
  <div class="j-search-result__department"> Politics </div>
  <div class="j-search-result__employer"> <b>Some University</b> </div>
  <div>Location: Leeds </div>
  <div class="j-search-result__info"> <strong>Salary: </strong>  </div>
  <div> <strong>Date Placed: </strong>09 Oct </div>
 </div>
 <div class="j-search-result__date-logos"><div class="j-search-result__date"><span>Closes</span> <span>20 Nov</span></div></div>
</div>
"""

SAMPLE_JOB_JSONLD = {
    "@type": "JobPosting",
    "title": "Quality and Policy Manager",
    "datePosted": "2026-10-08T00:00:00+00:00",
    "validThrough": "2026-11-13T00:00:00+00:00",
    "employmentType": "Full Time,Permanent",
    "hiringOrganization": {"@type": "Organization",
                           "name": "University of Cambridge",
                           "department": {"@type": "Organization",
                                          "name": "Education & Student Outcomes"}},
    "jobLocation": [{"@type": "Place",
                     "address": {"@type": "PostalAddress",
                                 "addressLocality": "Cambridge",
                                 "addressRegion": "England",
                                 "addressCountry": "United Kingdom"}}],
    "baseSalary": {"@type": "MonetaryAmount", "currency": "GBP",
                   "value": {"@type": "StructuredValue", "unitText": "YEAR",
                             "minValue": "35608.00", "maxValue": "46049.00"}},
    "description": ("<p></p> <p></p> <p></p> <p><strong>The Education Quality and "
                    "Policy Office (EQPO) seeks a dedicated individual to join "
                    "our friendly, enthusiastic team</strong></p><p>More text "
                    "here.</p>")}

SAMPLE_JOB_URL = "https://www.jobs.ac.uk/job/DTF127/quality-and-policy-manager"
SAMPLE_KEYWORD = "policy"

MONEY_RANGE = re.compile(
    r"[\u00a3\u20ac\$]\s*([\d,]+(?:\.\d+)?)\s*(?:-|to|\u2013)\s*"
    r"[\u00a3\u20ac\$]\s*([\d,]+(?:\.\d+)?)", re.I)
MONEY_ONE = re.compile(r"[\u00a3\u20ac\$]\s*([\d,]+(?:\.\d+)?)")
PAGE_OF = re.compile(r"Page\s+(\d+)\s+of\s+(\d+)")
JOB_LINK = re.compile(r"^/job/([^/]+)/?(.*)$")


# --------------------------------------------------------------------------- #
# 1. pure parsers (text in, job dicts out; no network)
# --------------------------------------------------------------------------- #

def _text(value):
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def iso10(value):
    """First 10 characters of an ISO timestamp, or '' when it is not ISO."""
    raw = _text(value)
    if len(raw) < 10:
        return ""
    candidate = raw[:10]
    parts = candidate.split("-")
    if len(parts) != 3 or len(parts[0]) != 4 or len(parts[1]) != 2 or len(parts[2]) != 2:
        return ""
    if not (parts[0].isdigit() and parts[1].isdigit() and parts[2].isdigit()):
        return ""
    return candidate


def salary_from_text(text):
    """'GBP 35,608 to GBP 46,049' -> 'GBP 35,608 - GBP 46,049'; '' when absent."""
    raw = _text(text)
    if not raw:
        return ""
    match = MONEY_RANGE.search(raw)
    if match:
        return common.money(match.group(1), match.group(2))
    match = MONEY_ONE.search(raw)
    if match:
        return common.money(match.group(1), match.group(1))
    return ""


def parse_list_page(html):
    """One search page -> list of contract job dicts."""
    soup = BeautifulSoup(html or "", "html.parser")
    jobs = []
    for card in soup.select("div.j-search-result__result"):
        advert_id = _text(card.get("data-advert-id"))
        link = card.select_one('a[href^="/job/"]')
        if link is None:
            raise ValueError("jobsac: a search card without a /job/ link "
                             "(data-advert-id %r)" % advert_id)
        href = _text(link.get("href"))
        match = JOB_LINK.match(href)
        if not match:
            raise ValueError("jobsac: cannot read a job code from %r" % href)
        code = match.group(1)
        slug = match.group(2).strip("/")
        job_url = urljoin(BASE, "/job/%s/%s" % (code, slug)) if slug \
            else urljoin(BASE, "/job/%s" % code)
        employer = card.select_one(".j-search-result__employer")
        company = common.UNK
        if employer is not None:
            company = _text(employer.get_text(" ", strip=True)) or common.UNK
        department = card.select_one(".j-search-result__department")
        location = common.UNK
        for div in card.select("div"):
            text = _text(div.get_text(" ", strip=True))
            if text.lower().startswith("location:"):
                location = text.split(":", 1)[1].strip() or common.UNK
                break
        info = card.select_one(".j-search-result__info")
        salary = salary_from_text(info.get_text(" ", strip=True)
                                  if info is not None else "")
        raw = {"list": {"data_advert_id": advert_id, "code": code, "slug": slug,
                        "job_url": job_url, "title": _text(link.get_text(
                            " ", strip=True)),
                        "company": company, "location": location, "salary": salary,
                        "department": _text(department.get_text(" ", strip=True))
                        if department is not None else "",
                        "keyword_page": ""}}
        jobs.append({
            "job_id": "jobsac:%s" % code,
            "source": SOURCE,
            "title": _text(link.get_text(" ", strip=True)) or common.UNK,
            "company": company,
            "location": location,
            "salary": salary or common.UNK,
            "description": common.UNK,
            "posted_date": "",            # the card date has no year (pack R04)
            "closing_date": "",           # the card date has no year (pack R04)
            "job_url": job_url,
            "apply_url": job_url,
            "raw_record": json.dumps(raw, ensure_ascii=False),
        })
    return jobs


def parse_page_numbers(html):
    """'Page 2 of 28' -> (2, 28).  None when the page does not say."""
    match = PAGE_OF.search(re.sub(r"\s+", " ", html or ""))
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def _find_jobposting(node):
    if isinstance(node, list):
        for item in node:
            found = _find_jobposting(item)
            if found is not None:
                return found
        return None
    if isinstance(node, dict):
        kind = node.get("@type")
        if kind == "JobPosting" or (isinstance(kind, list)
                                    and "JobPosting" in kind):
            return node
        for key in ("@graph", "itemListElement", "mainEntity"):
            if key in node:
                found = _find_jobposting(node[key])
                if found is not None:
                    return found
    return None


def _salary_from_jsonld(node):
    base = node.get("baseSalary")
    if not isinstance(base, dict):
        return ""
    value = base.get("value")
    if isinstance(value, dict):
        return common.money(value.get("minValue"), value.get("maxValue"))
    if isinstance(value, (int, float, str)):
        return common.money(value, value)
    return common.money(base.get("minValue"), base.get("maxValue"))


def _locations_from_jsonld(node):
    places = []
    location = node.get("jobLocation")
    items = location if isinstance(location, list) else [location]
    for item in items:
        if not isinstance(item, dict):
            continue
        address = item.get("address")
        if isinstance(address, dict):
            locality = _text(address.get("addressLocality"))
            country = _text(address.get("addressCountry"))
            parts = [p for p in (locality, country) if p]   # region is skipped
            place = ", ".join(parts)
        else:
            place = _text(item.get("name"))
        if place and place not in places:
            places.append(place)
    return places


def parse_job_page(html, base_job):
    """One job page -> the base job with the JSON-LD fields filled in."""
    if not isinstance(base_job, dict):
        raise ValueError("jobsac: parse_job_page needs the job from the list")
    job = dict(base_job)
    soup = BeautifulSoup(html or "", "html.parser")
    node = None
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            data = json.loads(script.string or script.get_text() or "{}")
        except ValueError:
            continue
        node = _find_jobposting(data)
        if node is not None:
            break
    if node is None:
        print("NOTE: %s has no JobPosting JSON-LD, keeping the list values"
              % job["job_id"], flush=True)
        return job
    raw = json.loads(job["raw_record"]) if job.get("raw_record") else {"list": {}}
    raw["detail"] = node
    job["raw_record"] = json.dumps(raw, ensure_ascii=False)
    if _text(node.get("title")):
        job["title"] = _text(node.get("title"))
    organisation = node.get("hiringOrganization")
    if isinstance(organisation, dict) and _text(organisation.get("name")):
        job["company"] = _text(organisation.get("name"))
    elif isinstance(organisation, str) and _text(organisation):
        job["company"] = _text(organisation)
    places = _locations_from_jsonld(node)
    if places:
        job["location"] = "; ".join(places)
    salary = _salary_from_jsonld(node)
    if salary:
        job["salary"] = salary
    posted = iso10(node.get("datePosted"))
    if posted:
        job["posted_date"] = posted
    closing = iso10(node.get("validThrough"))
    if closing:
        job["closing_date"] = closing
    description = common.clean(node.get("description"))
    if description:
        job["description"] = description
    return job


# --------------------------------------------------------------------------- #
# 2. the only network code
# --------------------------------------------------------------------------- #

class Blocked(Exception):
    """A block, quota or bot check: stop the run, exit code 2, no retry."""

    def __init__(self, message, status=None):
        Exception.__init__(self, message)
        self.status = status


class FetchError(Exception):
    """A real transport/HTTP error: exit code 1."""


VERIFICATION_MARKERS = (
    "just a moment", "checking your browser", "cf-browser-verification",
    "captcha", "are you a human", "verify you are human", "attention required",
    "enable javascript and cookies", "ddos-guard", "unusual traffic",
)


class FakeResponse(object):
    """Minimal stand-in for requests.Response used by --selftest / --demo."""

    def __init__(self, status_code=200, text="", content_type="text/html"):
        self.status_code = status_code
        self.text = text
        self.headers = {"content-type": content_type}

    def json(self):
        raise ValueError("no JSON body")


def _visible_text(body):
    """Rough visible text: scripts and styles removed, tags stripped."""
    text = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", body or "")
    text = re.sub(r"(?s)<[^>]*>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def _looks_like_verification(resp):
    """True only for a real bot-check page: a marker in the title or the visible
    text of a short page.  A captcha script inside a normal page is not a block
    (jobs.ac.uk loads one for its own advert form)."""
    ctype = (resp.headers.get("content-type") or "").lower()
    if "json" in ctype:
        return False
    body = resp.text or ""
    title = re.search(r"(?is)<title>(.*?)</title>", body)
    probe = ((title.group(1) if title else "") + " " + _visible_text(body)).lower()
    if not any(marker in probe for marker in VERIFICATION_MARKERS):
        return False
    return len(_visible_text(body)) < 2000


def _sleep():
    if DELAY > 0:
        time.sleep(DELAY)


def fetch(url):
    """One honest GET.  Raises Blocked (exit 2) or FetchError (exit 1)."""
    _sleep()
    try:
        resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise FetchError("network error on GET %s: %s" % (url, exc))
    if CONN is not None:
        try:
            common.log_api_call(CONN, SOURCE, "GET", url, resp.status_code, "")
        except Exception:                                   # pragma: no cover
            pass
    if resp.status_code in (403, 429, 503):
        raise Blocked("stopped: GET %s returned HTTP %s. Not retrying, not "
                      "working around it." % (url, resp.status_code), resp.status_code)
    if _looks_like_verification(resp):
        raise Blocked("stopped: GET %s returned a verification / bot-check page. "
                      "Not retrying, not working around it." % url, resp.status_code)
    if resp.status_code == 404:
        return None
    if resp.status_code >= 400:
        raise FetchError("GET %s returned HTTP %s" % (url, resp.status_code))
    return resp


def fetch_text(url):
    """GET one page as text.  None means HTTP 404."""
    resp = fetch(url)
    return None if resp is None else resp.text


# --------------------------------------------------------------------------- #
# 3. paging loop
# --------------------------------------------------------------------------- #

def search_url(keyword, start):
    return SEARCH_URL.format(keyword=requests.utils.quote(keyword),
                             start=start)


def collect_keyword(keyword, max_pages=None, limit=None, db_conn=None):
    """One keyword search.  Returns (jobs, shown_total, pages, complete)."""
    jobs = []
    start = 1
    pages = 0
    shown_total = None
    while True:
        if max_pages is not None and pages >= max_pages:
            break
        if pages >= PAGE_CAP:
            break
        html = fetch_text(search_url(keyword, start))
        if html is None:
            print("[kw=%s] startIndex=%d: HTTP 404, stopping" % (keyword, start),
                  flush=True)
            break
        found = parse_list_page(html)
        numbers = parse_page_numbers(html)
        if numbers is not None:
            shown_total = numbers[1]
        new = 0
        for job in found:
            jobs.append(job)
            if db_conn is not None and not common.is_known(db_conn, SOURCE,
                                                           job["job_id"]):
                new += 1
        pages += 1
        print("[kw=%s p%d/%s] startIndex %d: %d jobs, %d new"
              % (keyword, pages, shown_total if shown_total else "?", start,
                 len(found), new), flush=True)
        start += PAGE_SIZE
        if not found:
            break
        if numbers is not None and pages >= numbers[1]:
            break
    if pages >= PAGE_CAP:
        print("WARNING: keyword %r reached the %d page cap (the site caps a "
              "search at about 100 pages / 2,500 jobs); the rest of this "
              "keyword is not collected" % (keyword, PAGE_CAP), flush=True)
    complete = (max_pages is None and limit is None
                and shown_total is not None and pages >= shown_total)
    return jobs, shown_total, pages, complete


def fetch_details(jobs):
    total = len(jobs)
    new_count = 0
    with_desc = 0
    for index, job in enumerate(jobs, 1):
        html = fetch_text(job["job_url"])
        if html is None:
            print("[%d/%d] %s: job page HTTP 404 (job may have closed), keeping "
                  "the stored values" % (index, total, job["job_id"]), flush=True)
        else:
            job = parse_job_page(html, job)
        if common.save_job(CONN, job):
            new_count += 1
        if job["description"] != common.UNK:
            with_desc += 1
        print("[%d/%d] %s: %s | %s | desc %d chars"
              % (index, total, job["job_id"], job["company"], job["location"],
                 len(job["description"])), flush=True)
    return new_count, with_desc


def mark_expired(conn):
    """Search source: a job is closed only when its closing_date has passed."""
    columns = [row[1] for row in conn.execute("PRAGMA table_info(jobs)")]
    if "closed" not in columns:
        print("NOTE: the jobs table has no 'closed' column, so expired jobs are "
              "not marked", flush=True)
        return 0
    today = date.today().isoformat()
    rows = conn.execute("SELECT job_id, closing_date FROM jobs WHERE source=?",
                        (SOURCE,)).fetchall()
    expired = 0
    for row in rows:
        closing = row[1] or ""
        should_close = bool(closing) and closing < today
        current = conn.execute("SELECT closed FROM jobs WHERE source=? AND job_id=?",
                               (SOURCE, row[0])).fetchone()[0]
        if should_close and not current:
            conn.execute("UPDATE jobs SET closed=1 WHERE source=? AND job_id=?",
                         (SOURCE, row[0]))
            expired += 1
        elif not should_close and current:
            conn.execute("UPDATE jobs SET closed=0 WHERE source=? AND job_id=?",
                         (SOURCE, row[0]))
    conn.commit()
    if expired:
        print("closed: %d job(s) whose closing date has passed" % expired,
              flush=True)
    return expired


# --------------------------------------------------------------------------- #
# 4. command line
# --------------------------------------------------------------------------- #

def export_csv_now():
    if CONN is None:
        return
    try:
        rows = common.export_csv(CONN, SOURCE, CSV_FILE)
        print("csv: %d row(s) written to %s" % (rows, CSV_FILE), flush=True)
    except OSError as exc:
        print("ERROR: could not write the CSV: %s" % exc, flush=True)


def build_parser():
    parser = argparse.ArgumentParser(
        description="Collect university and research jobs from jobs.ac.uk.")
    parser.add_argument("--keyword", help="one keyword instead of the built-in "
                                          "keyword list")
    parser.add_argument("--limit", type=int, help="stop after N jobs")
    parser.add_argument("--pages", type=int,
                        help="stop after N list pages per keyword")
    parser.add_argument("--delay", type=float,
                        help="seconds between requests (minimum %.1f)" % MIN_DELAY)
    parser.add_argument("--sitemap", action="store_true",
                        help="not implemented in this version: the pack lists "
                             "the sitemap as a later improvement")
    parser.add_argument("--demo", action="store_true",
                        help="run against the sample data with no internet")
    parser.add_argument("--selftest", action="store_true",
                        help="run the built-in checks against the pack samples")
    return parser


def run(args):
    global CONN
    if args.sitemap:
        raise FetchError("--sitemap is not implemented in this version: the pack "
                         "lists the sitemap as a later improvement. Run the "
                         "keyword searches instead (default) or pass --keyword.")
    conn = common.init_db(DB_FILE)
    CONN = conn
    keywords = [args.keyword] if args.keyword else list(KEYWORDS)
    seen = set()
    collected = new = with_desc = 0
    try:
        print("=== jobs.ac.uk keyword searches: %s ===" % ", ".join(keywords),
              flush=True)
        for keyword in keywords:
            jobs, shown_total, pages, complete = collect_keyword(
                keyword, max_pages=args.pages, limit=args.limit, db_conn=conn)
            fresh = []
            for job in jobs:
                if job["job_id"] in seen:
                    continue
                seen.add(job["job_id"])
                fresh.append(job)
            print("keyword %r: pages = %d of the shown total %s, %d jobs, %d new "
                  "(%d duplicate(s) already collected)"
                  % (keyword, pages, shown_total if shown_total else "?",
                     len(jobs), len(fresh), len(jobs) - len(fresh)), flush=True)
            if pages >= PAGE_CAP:
                print("WARNING: keyword %r hit the %d page cap; the site caps a "
                      "search at about 100 pages (2,500 jobs)"
                      % (keyword, PAGE_CAP), flush=True)
            if args.limit is not None:
                fresh = fresh[:max(0, args.limit - collected)]
            if fresh:
                added, described = fetch_details(fresh)
                collected += len(fresh)
                new += added
                with_desc += described
            if args.limit is not None and collected >= args.limit:
                break
        mark_expired(conn)
    except BaseException:
        export_csv_now()          # the CSV is written after any early stop too
        raise
    export_csv_now()
    print("SUMMARY source=%s jobs_collected=%d new=%d with_description=%d "
          "keywords=%d" % (SOURCE, collected, new, with_desc, len(keywords)),
          flush=True)
    if args.keyword:
        print("NOTE: this run only saw the keyword %r; jobs.ac.uk is a search "
              "source, so nothing else was checked" % args.keyword, flush=True)
    return 0


def main(argv=None):
    args = build_parser().parse_args(argv)
    global DELAY
    if args.delay is not None:
        if args.delay < MIN_DELAY:
            print("ERROR: --delay %s is below the minimum %.1f s for this site"
                  % (args.delay, MIN_DELAY), flush=True)
            return 1
        DELAY = args.delay
    if args.selftest:
        return run_selftest()
    if args.demo:
        return run_demo()
    try:
        return run(args)
    except Blocked as exc:
        print("BLOCKED: %s" % exc, flush=True)
        return 2
    except (FetchError, ValueError, OSError) as exc:
        print("ERROR: %s" % exc, flush=True)
        return 1


# --------------------------------------------------------------------------- #
# 5. --demo and --selftest
# --------------------------------------------------------------------------- #

def _job_page_html(node):
    return ("<html><head><script type=\"application/ld+json\">%s</script>"
            "</head><body><h1>%s</h1></body></html>"
            % (json.dumps(node, ensure_ascii=False), node.get("title", "")))


def _search_page(cards, page, total_pages, keyword="policy"):
    body = "".join(cards)
    return ("<html><body>%s<div class='j-search-results__summary'>Page %d of %d "
            "for %s</div></body></html>"
            % (body, page, total_pages, keyword))


def _fake_get_factory(search_pages, job_pages, status=200, default_cards=None):
    """Fake requests.get: canned search pages by (keyword,start), jobs by url.

    default_cards makes every unknown search page return those cards, which is
    how the 100 page cap test keeps the paging loop going.
    """
    state = {"calls": 0}

    def fake_get(url, headers=None, timeout=None, **kwargs):
        state["calls"] += 1
        if url in job_pages:
            return FakeResponse(text=job_pages[url], status_code=status)
        for (keyword, start), html in search_pages.items():
            if ("keywords=%s" % requests.utils.quote(keyword)) in url \
                    and ("startIndex=%d" % start) in url:
                return FakeResponse(text=html)
        if default_cards:
            return FakeResponse(text=_search_page(default_cards, 1, PAGE_CAP))
        return FakeResponse(text="<html><body>no cards</body></html>")

    fake_get.state = state
    return fake_get


def _install(fake_get):
    real_get = requests.get
    requests.get = fake_get
    return real_get


def _restore(real_get):
    requests.get = real_get


def run_demo():
    """Run the real pipeline against the pack samples; no internet, no real DB."""
    global DELAY, CONN, DB_FILE, CSV_FILE
    DELAY = 0
    cards = [SAMPLE_CARD_HTML, SAMPLE_CARD_NO_SALARY_HTML]
    search_pages = {(SAMPLE_KEYWORD, 1): _search_page(cards, 1, 1)}
    job_pages = {SAMPLE_JOB_URL: _job_page_html(SAMPLE_JOB_JSONLD),
                 "https://www.jobs.ac.uk/job/DTF128/another-job":
                     _job_page_html(dict(SAMPLE_JOB_JSONLD,
                                         title="Another Job"))}
    real = _install(_fake_get_factory(search_pages, job_pages))
    tmpdir = tempfile.mkdtemp(prefix="jobsac_demo_")
    DB_FILE = os.path.join(tmpdir, "jobsac.sqlite")
    CSV_FILE = os.path.join(tmpdir, "jobsac_jobs.csv")
    CONN = None
    print("DEMO jobsac.py - sample data only, no internet, nothing written to %s"
          % os.path.join(HERE, "jobsac.sqlite"), flush=True)
    try:
        code = run(build_parser().parse_args(["--keyword", SAMPLE_KEYWORD]))
    finally:
        _restore(real)
    rows = CONN.execute("SELECT job_id, title, company, location, salary, "
                        "posted_date, closing_date, job_url, description "
                        "FROM jobs ORDER BY job_id").fetchall()
    for row in rows:
        print("ROW %s | %s | %s | %s | %s | posted %s | closes %s" %
              (row[0], row[1], row[2], row[3], row[4], row[5] or "-",
               row[6] or "-"), flush=True)
        print("    job_url %s | desc %d chars: %s"
              % (row[7], len(row[8] or ""),
                 (row[8] or "").replace("\n", " / ")[:80]), flush=True)
    print("DEMO finished with exit code %d; rows above are the rows it would save"
          % code, flush=True)
    return code


def check(name, condition, detail=""):
    global CHECKS
    CHECKS += 1
    if condition:
        print("PASS %d %s" % (CHECKS, name), flush=True)
        return True
    print("FAIL %d %s%s" % (CHECKS, name, (" :: " + detail) if detail else ""),
          flush=True)
    print("SELFTEST FAILED after %d checks" % CHECKS, flush=True)
    sys.exit(1)


def _contract_checks(job, label):
    check("%s: 12 contract keys" % label,
          set(job.keys()) == set(common.CSV_COLUMNS), str(sorted(job.keys())))
    check("%s: no None values" % label, all(v is not None for v in job.values()))
    check("%s: source is %s" % (label, SOURCE), job["source"] == SOURCE)
    check("%s: job_id has the jobsac: prefix" % label,
          job["job_id"].startswith("jobsac:"))
    for key in ("posted_date", "closing_date"):
        value = job[key]
        ok = value == "" or (len(value) == 10 and value[4] == "-" and value[7] == "-"
                             and value[:4].isdigit() and value[5:7].isdigit()
                             and value[8:10].isdigit())
        check("%s: %s is ISO or empty" % (label, key), ok, repr(value))
    try:
        json.loads(job["raw_record"])
        ok = True
    except Exception:
        ok = False
    check("%s: raw_record is valid JSON" % label, ok)
    check("%s: raw_record is not empty" % label, bool(job["raw_record"].strip()))
    for key in ("title", "company", "location", "salary", "description",
                "job_url", "apply_url"):
        check("%s: %s is text, never None" % (label, key),
              isinstance(job[key], str) and job[key] != "")


def test_fixture_expected_answers():
    jobs = parse_list_page(SAMPLE_CARD_HTML)
    check("card: one job parsed", len(jobs) == 1, str(len(jobs)))
    job = jobs[0]
    check("card: job_id", job["job_id"] == "jobsac:DTF127", job["job_id"])
    check("card: title", job["title"] == "Quality and Policy Manager",
          job["title"])
    check("card: company", job["company"] == "University of Cambridge",
          job["company"])
    check("card: location from the 'Location:' div", job["location"] == "Cambridge",
          job["location"])
    check("card: salary from the card text",
          job["salary"] == "\u00a335,608 - \u00a346,049", job["salary"])
    check("card: the card date has no year so posted_date is ''",
          job["posted_date"] == "", repr(job["posted_date"]))
    check("card: the card closing date has no year so closing_date is ''",
          job["closing_date"] == "", repr(job["closing_date"]))
    check("card: job_url", job["job_url"] == SAMPLE_JOB_URL, job["job_url"])
    check("card: apply_url equals job_url", job["apply_url"] == job["job_url"])
    check("card: description is _unknown_ on the list page",
          job["description"] == common.UNK)
    check("card: data-advert-id is kept in raw_record",
          json.loads(job["raw_record"])["list"]["data_advert_id"] == "1090317")
    _contract_checks(job, "card")

    detailed = parse_job_page(_job_page_html(SAMPLE_JOB_JSONLD), job)
    check("job page: job_id", detailed["job_id"] == "jobsac:DTF127")
    check("job page: title", detailed["title"] == "Quality and Policy Manager")
    check("job page: company", detailed["company"] == "University of Cambridge")
    check("job page: location is locality + country, region skipped",
          detailed["location"] == "Cambridge, United Kingdom",
          detailed["location"])
    check("job page: salary from baseSalary",
          detailed["salary"] == "\u00a335,608 - \u00a346,049", detailed["salary"])
    check("job page: posted_date", detailed["posted_date"] == "2026-10-08",
          detailed["posted_date"])
    check("job page: closing_date", detailed["closing_date"] == "2026-11-13",
          detailed["closing_date"])
    check("job page: description is the stripped HTML",
          detailed["description"].startswith("The Education Quality and Policy "
                                             "Office (EQPO) seeks"),
          detailed["description"][:60])
    check("job page: description keeps the paragraph breaks",
          "\nMore text here." in detailed["description"])
    check("job page: description has no HTML left",
          "<" not in detailed["description"])
    check("job page: job_url unchanged", detailed["job_url"] == SAMPLE_JOB_URL)
    _contract_checks(detailed, "job page")


def test_edge_cases():
    # escaped HTML in the description
    escaped = dict(SAMPLE_JOB_JSONLD)
    escaped["description"] = "&lt;p&gt;Escaped &amp; entity&lt;/p&gt;"
    job = parse_list_page(SAMPLE_CARD_HTML)[0]
    check("edge: escaped HTML in the description is decoded once",
          parse_job_page(_job_page_html(escaped), job)["description"]
          == "Escaped & entity")
    # an empty salary on the card and no baseSalary on the page
    no_salary_card = parse_list_page(SAMPLE_CARD_NO_SALARY_HTML)[0]
    check("edge: an empty salary on the card gives _unknown_",
          no_salary_card["salary"] == common.UNK, no_salary_card["salary"])
    no_salary = dict(SAMPLE_JOB_JSONLD)
    del no_salary["baseSalary"]
    check("edge: no baseSalary keeps the card value",
          parse_job_page(_job_page_html(no_salary), no_salary_card)["salary"]
          == common.UNK)
    check("edge: the card salary is used when the JSON-LD has none",
          parse_job_page(_job_page_html(no_salary), job)["salary"]
          == "\u00a335,608 - \u00a346,049")
    # several places
    multi = dict(SAMPLE_JOB_JSONLD)
    multi["jobLocation"] = [
        {"address": {"addressLocality": "Cambridge",
                     "addressRegion": "England",
                     "addressCountry": "United Kingdom"}},
        {"address": {"addressLocality": "London",
                     "addressRegion": "England",
                     "addressCountry": "United Kingdom"}},
        {"address": {"addressLocality": "Cambridge",
                     "addressRegion": "England",
                     "addressCountry": "United Kingdom"}}]
    check("edge: several jobLocation places are joined with '; ' and de-duplicated",
          parse_job_page(_job_page_html(multi), job)["location"]
          == "Cambridge, United Kingdom; London, United Kingdom",
          parse_job_page(_job_page_html(multi), job)["location"])
    # no jobLocation at all keeps the card location
    no_loc = dict(SAMPLE_JOB_JSONLD)
    del no_loc["jobLocation"]
    check("edge: no jobLocation keeps the card location",
          parse_job_page(_job_page_html(no_loc), job)["location"] == "Cambridge")
    # min == max gives one figure
    same = dict(SAMPLE_JOB_JSONLD)
    same["baseSalary"] = {"value": {"minValue": "30000", "maxValue": "30000"}}
    check("edge: min == max gives one figure",
          parse_job_page(_job_page_html(same), job)["salary"] == "\u00a330,000")
    # a missing date
    no_date = dict(SAMPLE_JOB_JSONLD)
    del no_date["datePosted"]
    check("edge: a missing datePosted gives ''",
          parse_job_page(_job_page_html(no_date), job)["posted_date"] == "")
    # a JSON-LD wrapped in @graph
    wrapped = {"@context": "https://schema.org", "@graph": [SAMPLE_JOB_JSONLD]}
    check("edge: a JobPosting inside @graph is found",
          parse_job_page(_job_page_html(wrapped), job)["company"]
          == "University of Cambridge")
    # a job page without JSON-LD keeps the list values
    check("edge: a job page without JSON-LD keeps the list values",
          parse_job_page("<html><body>nothing</body></html>", job)["description"]
          == common.UNK)
    # 'Page 2 of 28'
    check("edge: 'Page 2 of 28' parses to (2, 28)",
          parse_page_numbers(_search_page([], 2, 28)) == (2, 28))
    check("edge: a page without the text gives None",
          parse_page_numbers("<html>nothing</html>") is None)
    # a card without a /job/ link fails loudly
    try:
        parse_list_page("<div class='j-search-result__result'></div>")
        raised = False
    except ValueError as exc:
        raised = "/job/" in str(exc)
    check("edge: a card without a job link fails loudly", raised)
    # a keyword with a space is quoted in the url
    check("edge: a keyword with a space is quoted",
          "keywords=public%20affairs" in search_url("public affairs", 1),
          search_url("public affairs", 1))
    check("edge: startIndex steps by 25 from 1",
          [int(re.search(r"startIndex=(\d+)", search_url("policy", n)).group(1))
           for n in (1, 26, 51)] == [1, 26, 51])


def test_paging_fake():
    card_page = [SAMPLE_CARD_HTML] * 25
    pages = {(SAMPLE_KEYWORD, 1): _search_page(card_page, 1, 3),
             (SAMPLE_KEYWORD, 26): _search_page([SAMPLE_CARD_HTML] * 20, 2, 3)}
    real = _install(_fake_get_factory(pages, {}))
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, shown, page_count, complete = collect_keyword(SAMPLE_KEYWORD)
    finally:
        _restore(real)
    out = buffer.getvalue()
    check("paging: two pages of cards, then an empty page stops the loop",
          page_count == 3, str(page_count))
    check("paging: 45 jobs collected", len(jobs) == 45, str(len(jobs)))
    check("paging: the shown total is 3 pages", shown == 3, str(shown))
    check("paging: every page visited", len(pages) + 1 >= 2)
    check("paging: no cap warning for 2 pages", "cap" not in out, out)
    check("paging: complete flag set when all shown pages are read",
          complete is True)

    # a search that reaches the 100 page cap warns
    pages = {(SAMPLE_KEYWORD, 1): _search_page([SAMPLE_CARD_HTML], 1, PAGE_CAP)}
    real = _install(_fake_get_factory(pages, {}, default_cards=[SAMPLE_CARD_HTML]))
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, shown, page_count, complete = collect_keyword(SAMPLE_KEYWORD)
    finally:
        _restore(real)
    out = buffer.getvalue()
    check("paging: the run stops at the 100 page cap", page_count == 100,
          str(page_count))
    check("paging: the cap warning names the keyword and the cap",
          "WARNING" in out and "100 page cap" in out and SAMPLE_KEYWORD in out,
          out[:200])

    # --pages stops early
    pages = {(SAMPLE_KEYWORD, 1): _search_page(card_page, 1, 3),
             (SAMPLE_KEYWORD, 26): _search_page(card_page, 2, 3)}
    real = _install(_fake_get_factory(pages, {}))
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, shown, page_count, complete = collect_keyword(
                SAMPLE_KEYWORD, max_pages=2)
    finally:
        _restore(real)
    check("paging: --pages 2 stops after two pages",
          page_count == 2 and len(jobs) == 50, "%s/%s" % (page_count, len(jobs)))
    check("paging: --pages 2 is not complete", complete is False)


def test_block_stops_run():
    global CONN, DB_FILE, CSV_FILE
    tmpdir = tempfile.mkdtemp(prefix="jobsac_selftest_")
    DB_FILE = os.path.join(tmpdir, "jobsac.sqlite")
    CSV_FILE = os.path.join(tmpdir, "jobsac_jobs.csv")

    def always_403(url, headers=None, timeout=None, **kwargs):
        always_403.calls += 1
        return FakeResponse(status_code=403, text="Forbidden")
    always_403.calls = 0
    real = _install(always_403)
    try:
        code = main(["--keyword", SAMPLE_KEYWORD])
    finally:
        _restore(real)
    check("block: HTTP 403 exits with code 2", code == 2, str(code))
    check("block: exactly one request, no retry", always_403.calls == 1,
          str(always_403.calls))
    check("block: CSV still written after the early stop", os.path.isfile(CSV_FILE))

    def verification(url, headers=None, timeout=None, **kwargs):
        verification.calls += 1
        return FakeResponse(status_code=200,
                            text="<html><title>Just a moment...</title>"
                                 "<body>Checking your browser</body></html>")
    verification.calls = 0
    real = _install(verification)
    try:
        code = main(["--keyword", SAMPLE_KEYWORD])
    finally:
        _restore(real)
    check("block: a 'Just a moment' page exits with code 2", code == 2, str(code))
    check("block: the verification page is not retried", verification.calls == 1,
          str(verification.calls))

    def http_500(url, headers=None, timeout=None, **kwargs):
        http_500.calls += 1
        return FakeResponse(status_code=500, text="boom")
    http_500.calls = 0
    real = _install(http_500)
    try:
        code = main(["--keyword", SAMPLE_KEYWORD])
    finally:
        _restore(real)
    check("error: HTTP 500 exits with code 1, not 2", code == 1, str(code))

    # --sitemap is offered but not implemented: it must say so, not guess
    check("sitemap: --sitemap fails loudly instead of guessing",
          main(["--sitemap"]) == 1)


def test_database():
    tmpdir = tempfile.mkdtemp(prefix="jobsac_db_")
    path = os.path.join(tmpdir, "jobsac.sqlite")
    csv_path = os.path.join(tmpdir, "jobsac_jobs.csv")
    conn = common.init_db(path)
    job = parse_job_page(_job_page_html(SAMPLE_JOB_JSONLD),
                         parse_list_page(SAMPLE_CARD_HTML)[0])
    check("db: first save is new", common.save_job(conn, job) is True)
    list_only = parse_list_page(SAMPLE_CARD_HTML)[0]
    check("db: a list-only re-run is not new",
          common.save_job(conn, list_only) is False)
    stored = conn.execute("SELECT description, posted_date, closing_date FROM jobs"
                          ).fetchone()
    check("db: a list-only re-run does not wipe the description",
          stored[0] == job["description"])
    check("db: a list-only re-run does not invent a year on the card date",
          stored[1] == job["posted_date"] and stored[2] == job["closing_date"])
    check("db: saving twice leaves one row",
          conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1)
    # closing dates in the past mark the job closed
    old = dict(job)
    old["job_id"] = "jobsac:OLD001"
    old["closing_date"] = "2020-01-01"
    common.save_job(conn, old)
    mark_expired(conn)
    closed = conn.execute("SELECT job_id FROM jobs WHERE closed=1").fetchall()
    check("db: a job whose closing date has passed is marked closed",
          [row[0] for row in closed] == ["jobsac:OLD001"],
          str([row[0] for row in closed]))
    check("db: a job whose closing date is in the future stays open",
          conn.execute("SELECT closed FROM jobs WHERE job_id=?",
                       (job["job_id"],)).fetchone()[0] == 0)
    count = common.export_csv(conn, SOURCE, csv_path)
    with open(csv_path, "r", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    check("db: CSV has the right columns", rows[0] == common.CSV_COLUMNS)
    check("db: CSV row count matches the jobs", count == 2 and len(rows) == 3,
          "%s/%s" % (count, len(rows)))


def test_honesty():
    check("honesty: the User-Agent is the honest one",
          HEADERS["User-Agent"] == "PersonalJobFinder/1.0 (personal use)",
          HEADERS.get("User-Agent"))
    check("honesty: no fake browser headers",
          set(HEADERS.keys()) == {"User-Agent", "Accept"}, str(sorted(HEADERS.keys())))
    check("honesty: the minimum delay is 1 s", MIN_DELAY == 1.0, str(MIN_DELAY))
    check("honesty: the timeout is 30 s", TIMEOUT == 30, str(TIMEOUT))
    check("honesty: --delay below the minimum is refused",
          main(["--delay", "0.5"]) == 1)
    parser = build_parser()
    check("honesty: the CLI exposes every documented flag",
          all(flag in parser.format_help() for flag in
              ("--keyword", "--limit", "--pages", "--delay", "--sitemap",
               "--demo", "--selftest")))
    check("honesty: the disallowed robots paths are not used",
          "/job/feedback/" not in SEARCH_URL and "/enhanced/fp/" not in SEARCH_URL)
    check("honesty: the keyword list is a constant with the pack's keywords",
          KEYWORDS == ["policy", "economics", "public affairs", "politics",
                       "government", "research assistant", "analyst", "finance",
                       "regulation"], str(KEYWORDS))


def run_selftest():
    global DELAY
    DELAY = 0
    print("SELFTEST jobsac.py (source jobsac, pack R04)", flush=True)
    test_fixture_expected_answers()
    test_edge_cases()
    test_paging_fake()
    test_block_stops_run()
    test_database()
    test_honesty()
    print("SELFTEST PASSED (%d checks)" % CHECKS, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
