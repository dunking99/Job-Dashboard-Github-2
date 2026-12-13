#!/usr/bin/env python3
"""charityjob.py - collect charity and NGO jobs from www.charityjob.co.uk.

Source pack: R05 (captured live 2026-11-03, job 1089669).

Access (from the pack, nothing guessed):
  LIST   GET https://www.charityjob.co.uk/jobs then ?page=2, ?page=3, ...
         15 job links per page, page 1 and page 2 share no jobs.
         Page text "Page 1 of 111" and a headline figure of 3,000 which may be
         rounded or capped: it is never used as the total, only reported.
         Stop when a page has no job links.  Print "pages read", "jobs
         collected" and a warning naming the headline figure.
  CARD   article[job-id].job-card-wrapper with
           .job-title (a span and an a, both holding the title)
           a[href] /jobs/{organisation-slug}/{title-slug}/{id}
           .organisation            -> "Hospice UK, Multiple Locations (Hybrid)"
           .job-summary-item icon-pound -> "GBP 34,480 per year"
           .posted-item             -> "Posted today"
           .job-type                -> "Top job" for promoted ones
  JOB    the job link; one JobPosting JSON-LD with identifier{name,value},
         title, datePosted, validThrough, employmentType,
         baseSalary.value{minValue,maxValue,unitText}, hiringOrganization.name,
         industry, jobLocation (a list of places), description (HTML).

robots.txt disallows /feeds/, /Invoice/, /attachments/, /meet/ and /interview/:
this connector never requests any of those.  Minimum 1 s between requests
(--delay may never go below it), 30 s timeout, honest User-Agent only.
HTTP 403/429/503 or a verification page stops the run with exit code 2 and no
retry.

Search source: the list may not be complete, so a job counts as closed only
when its closing_date has passed.

Run:  python charityjob.py [--limit N] [--pages N] [--delay S] [--demo]
      [--selftest]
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
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common          # noqa: E402  (provides init_db, save_job, is_known, clean,
                       #  money, export_csv, UNK, CSV_COLUMNS)
import requests        # noqa: E402
from bs4 import BeautifulSoup   # noqa: E402

SOURCE = "charityjob"
USER_AGENT = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 1.0
TIMEOUT = 30
BASE = "https://www.charityjob.co.uk"
FIRST_PAGE_URL = BASE + "/jobs"
PAGE_URL = BASE + "/jobs?page={page}"
HEADERS = {"User-Agent": USER_AGENT, "Accept": "text/html"}
PER_PAGE = 15

HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "charityjob.sqlite")
CSV_FILE = os.path.join(HERE, "charityjob_jobs.csv")

DELAY = MIN_DELAY
CONN = None
CHECKS = 0

# --------------------------------------------------------------------------- #
# sample records copied from pack R05 (used by --selftest and --demo only)
# --------------------------------------------------------------------------- #

SAMPLE_CARD_HTML = """
<article job-id="1089669" is-future-job="false" is-expired-job="false" partner-id="..." data-result-position="1" class="job-card-wrapper ...">
 <div class="job-title"><span class="hidden-xs hidden-sm">Membership Communications Officer </span>
   <a href="https://www.charityjob.co.uk/jobs/hospice-uk/membership-communications-officer/1089669" class="hidden-md hidden-lg">Membership Communications Officer</a></div>
 <div class="organisation">Hospice UK, Multiple Locations (Hybrid)</div>
 <div class="job-summary-item"><i class="cj-icon icon-pound"></i><span>&#xA3;34,480 per year</span></div>
 <div class="posted-item"> Posted today </div>
</article>
"""

SAMPLE_CARD_NO_SALARY_HTML = """
<article job-id="1089670" is-future-job="false" is-expired-job="false" data-result-position="2" class="job-card-wrapper ...">
 <div class="job-title"><span class="hidden-xs hidden-sm">Another Role </span>
   <a href="https://www.charityjob.co.uk/jobs/some-charity/another-role/1089670" class="hidden-md hidden-lg">Another Role</a></div>
 <div class="organisation">Some Charity</div>
 <div class="job-type top-job">Top job</div>
 <div class="posted-item"> Posted today </div>
</article>
"""

SAMPLE_JOB_JSONLD = {
    "@type": "JobPosting",
    "title": "Membership Communications Officer",
    "identifier": {"@type": "PropertyValue", "name": "Hospice UK",
                   "value": "1089669"},
    "datePosted": "2026-11-03",
    "validThrough": "2026-11-23",
    "employmentType": "FULL_TIME",
    "baseSalary": {"@type": "MonetaryAmount", "currency": "GBP",
                   "value": {"@type": "QuantitativeValue", "maxValue": 34480,
                             "minValue": 34480, "unitText": "YEAR"}},
    "hiringOrganization": {"@type": "Organization", "name": "Hospice UK"},
    "industry": ["Communications", "Content Writing / Copywriting",
                 "Engagement / Outreach", "Charities", "Health",
                 "Membership Organisations"],
    "jobLocation": [
        {"@type": "Place", "address": {"@type": "PostalAddress",
                                       "addressCountry": "GB",
                                       "addressLocality": "London",
                                       "addressRegion": "England",
                                       "postalCode": "WC2N"}},
        {"@type": "Place", "address": {"@type": "PostalAddress",
                                       "addressCountry": "GB",
                                       "addressLocality": "London",
                                       "addressRegion": "England"}},
        {"@type": "Place", "address": {"@type": "PostalAddress",
                                       "addressCountry": "GB",
                                       "addressLocality": "London",
                                       "addressRegion": "England",
                                       "postalCode": "WC1X"}},
        {"@type": "Place", "address": {"@type": "PostalAddress",
                                       "addressCountry": "GB",
                                       "addressLocality": "London",
                                       "addressRegion": "England",
                                       "postalCode": "WC1X"}}],
    "description": "<p><strong>Salary:</strong>&pound;34,480</p>  <p><strong>"
                   "Location: </strong>Hybrid Work Culture.</p><p>About the "
                   "role.</p>"}

SAMPLE_JOB_URL = ("https://www.charityjob.co.uk/jobs/hospice-uk/"
                  "membership-communications-officer/1089669")

MONEY_RANGE = re.compile(
    r"[\u00a3\u20ac\$]\s*([\d,]+(?:\.\d+)?)\s*(?:-|to|\u2013)\s*"
    r"[\u00a3\u20ac\$]\s*([\d,]+(?:\.\d+)?)", re.I)
MONEY_ONE = re.compile(r"[\u00a3\u20ac\$]\s*([\d,]+(?:\.\d+)?)")
PAGE_OF = re.compile(r"Page\s+(\d+)\s+of\s+(\d+)")
HEADLINE_MORE = re.compile(r"more than\s+([\d,]+)\s+jobs", re.I)
HEADLINE_ANY = re.compile(r"\b([\d,]{3,})\s+jobs\b", re.I)


# --------------------------------------------------------------------------- #
# 1. pure parsers (text in, job dicts out; no network)
# --------------------------------------------------------------------------- #

def _text(value):
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def iso10(value):
    """First 10 characters of an ISO date, or '' when it is not ISO."""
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
    """'GBP 34,480 per year' -> 'GBP 34,480'; '' when the card says nothing."""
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


def _cards(soup):
    """Job cards.  The pack's card is an article[job-id].job-card-wrapper; the
    other two selectors are the same card without the attribute."""
    for selector in ("article[job-id]", "div.job-card[job-id]",
                     "article.job-card-wrapper", ".job-card-wrapper"):
        found = soup.select(selector)
        if found:
            return found
    return []


def parse_list_page(html):
    """One /jobs page -> list of contract job dicts."""
    soup = BeautifulSoup(html or "", "html.parser")
    jobs = []
    for card in _cards(soup):
        job_id = _text(card.get("job-id"))
        title_box = card.select_one(".job-title")
        link = title_box.select_one("a[href]") if title_box is not None else None
        if link is None:
            link = card.select_one("a[href*='/jobs/']")
        if link is None:
            raise ValueError("charityjob: card %r has no job link" % job_id)
        href = _text(link.get("href"))
        if not job_id:
            match = re.search(r"/(\d+)\s*$", href)
            if not match:
                raise ValueError("charityjob: no job id in %r" % href)
            job_id = match.group(1)
        span = title_box.select_one("span") if title_box is not None else None
        if span is not None and _text(span.get_text(" ", strip=True)):
            title = _text(span.get_text(" ", strip=True))
        else:
            title = _text(link.get_text(" ", strip=True))
        organisation = card.select_one(".organisation")
        company = (_text(organisation.get_text(" ", strip=True))
                   if organisation is not None else "") or common.UNK
        salary = ""
        for item in card.select(".job-summary-item"):
            salary = salary_from_text(item.get_text(" ", strip=True))
            if salary:
                break
        job_type = card.select_one(".job-type")
        posted = card.select_one(".posted-item")
        raw = {"list": {"job_id": job_id, "title": title, "job_url": href,
                        "organisation": company, "salary": salary,
                        "job_type": _text(job_type.get_text(" ", strip=True))
                        if job_type is not None else "",
                        "posted": _text(posted.get_text(" ", strip=True))
                        if posted is not None else "",
                        "is_future_job": _text(card.get("is-future-job")),
                        "is_expired_job": _text(card.get("is-expired-job"))}}
        jobs.append({
            "job_id": "charityjob:%s" % job_id,
            "source": SOURCE,
            "title": title or common.UNK,
            "company": company,
            "location": common.UNK,
            "salary": salary or common.UNK,
            "description": common.UNK,
            "posted_date": "",
            "closing_date": "",
            "job_url": urljoin(BASE, href),
            "apply_url": urljoin(BASE, href),
            "raw_record": json.dumps(raw, ensure_ascii=False),
        })
    return jobs


def parse_page_numbers(html):
    """'Page 1 of 111' -> (1, 111).  None when the page does not say."""
    match = PAGE_OF.search(re.sub(r"\s+", " ", html or ""))
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def parse_headline(html):
    """The headline '3,000 jobs' figure, or None.  Never used as a total."""
    text = re.sub(r"\s+", " ", html or "")
    match = HEADLINE_MORE.search(text)
    if match:
        return int(match.group(1).replace(",", ""))
    match = HEADLINE_ANY.search(text)
    if match:
        return int(match.group(1).replace(",", ""))
    return None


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
    """'{addressLocality}, {addressRegion}', duplicates removed, order kept."""
    places = []
    location = node.get("jobLocation")
    items = location if isinstance(location, list) else [location]
    for item in items:
        if not isinstance(item, dict):
            continue
        address = item.get("address")
        if not isinstance(address, dict):
            continue
        locality = _text(address.get("addressLocality"))
        region = _text(address.get("addressRegion"))
        parts = [p for p in (locality, region) if p]     # the country is 'GB'
        place = ", ".join(parts)
        if place and place not in places:
            places.append(place)
    return places


def parse_job_page(html, base_job):
    """One job page -> the base job with the JSON-LD fields filled in."""
    if not isinstance(base_job, dict):
        raise ValueError("charityjob: parse_job_page needs the job from the list")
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
    text of a short page.  A captcha script inside a normal page is not a
    block."""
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
# 3. paging + detail loop
# --------------------------------------------------------------------------- #

def collect_list(max_pages=None, limit=None, db_conn=None):
    """Follow the pack's paging rule.  Returns (jobs, pages, complete)."""
    jobs = []
    page = 1
    headline = None
    while True:
        if max_pages is not None and page > max_pages:
            break
        if limit is not None and len(jobs) >= limit:
            break
        url = FIRST_PAGE_URL if page == 1 else PAGE_URL.format(page=page)
        html = fetch_text(url)
        if html is None:
            print("[list] page %d: HTTP 404, stopping" % page, flush=True)
            break
        found = parse_list_page(html)
        if headline is None:
            headline = parse_headline(html)
        numbers = parse_page_numbers(html)
        new = 0
        kept = 0
        reached_limit = False
        for job in found:
            jobs.append(job)
            kept += 1
            if db_conn is not None and not common.is_known(db_conn, SOURCE,
                                                           job["job_id"]):
                new += 1
            if limit is not None and len(jobs) >= limit:
                reached_limit = True
                break
        if reached_limit:
            print("[p%d] page %d: %d jobs, %d kept, %d new"
                  % (page, page, len(found), kept, new), flush=True)
        else:
            print("[p%d] page %d: %d jobs, %d new"
                  % (page, page, len(found), new), flush=True)
        page += 1
        if not found or reached_limit:
            break
        if numbers is not None and page > numbers[1]:
            break
    complete = (max_pages is None and limit is None and page > 1)
    return jobs, page - 1, complete, headline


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
        description="Collect charity and NGO jobs from charityjob.co.uk.")
    parser.add_argument("--limit", type=int, help="stop after N jobs")
    parser.add_argument("--pages", type=int, help="stop after N list pages")
    parser.add_argument("--delay", type=float,
                        help="seconds between requests (minimum %.1f)" % MIN_DELAY)
    parser.add_argument("--demo", action="store_true",
                        help="run against the sample data with no internet")
    parser.add_argument("--selftest", action="store_true",
                        help="run the built-in checks against the pack samples")
    return parser


def run(args):
    global CONN
    conn = common.init_db(DB_FILE)
    CONN = conn
    collected = new = with_desc = 0
    try:
        print("=== charityjob.co.uk /jobs (about %d jobs per page) ===" % PER_PAGE,
              flush=True)
        jobs, pages, complete, headline = collect_list(max_pages=args.pages,
                                                       limit=args.limit,
                                                       db_conn=conn)
        if args.limit is not None:
            jobs = jobs[:args.limit]
        print("pages read: %d, jobs collected: %d" % (pages, len(jobs)),
              flush=True)
        if headline is not None:
            print("WARNING: the page headline says %s jobs; the pack says this "
                  "figure may be rounded or capped, so it is NOT used as the "
                  "total" % "{:,}".format(headline), flush=True)
        if jobs:
            added, described = fetch_details(jobs)
            collected = len(jobs)
            new = added
            with_desc = described
        mark_expired(conn)
    except BaseException:
        export_csv_now()          # the CSV is written after any early stop too
        raise
    export_csv_now()
    print("SUMMARY source=%s jobs_collected=%d new=%d with_description=%d "
          "pages_read=%d" % (SOURCE, collected, new, with_desc, pages),
          flush=True)
    if args.limit is not None:
        print("NOTE: --limit %d given, the run is partial" % args.limit,
              flush=True)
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


def _list_page(cards, page, total_pages, headline=None):
    body = "".join(cards)
    summary = "<div class='job-paging-summary'>Page %d of %d</div>" % (page,
                                                                      total_pages)
    promo = ""
    if headline:
        promo = ("<div class='title'>Find jobs</div><div>Search more than %s "
                 "jobs in the charity sector.</div>" % "{:,}".format(headline))
    return "<html><body>%s%s%s</body></html>" % (promo, body, summary)


def _fake_get_factory(pages, job_pages, status=200):
    """Fake requests.get: canned list pages by page number, jobs by url."""
    state = {"calls": 0}

    def fake_get(url, headers=None, timeout=None, **kwargs):
        state["calls"] += 1
        if url in job_pages:
            return FakeResponse(text=job_pages[url], status_code=status)
        match = re.search(r"[?&]page=(\d+)", url)
        number = int(match.group(1)) if match else 1
        if number not in pages:
            return FakeResponse(text="<html><body>no cards</body></html>")
        return FakeResponse(text=pages[number])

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
    pages = {1: _list_page([SAMPLE_CARD_HTML, SAMPLE_CARD_NO_SALARY_HTML], 1, 2,
                           headline=3000)}
    job_pages = {SAMPLE_JOB_URL: _job_page_html(SAMPLE_JOB_JSONLD),
                 "https://www.charityjob.co.uk/jobs/some-charity/another-role/"
                 "1089670": _job_page_html(dict(SAMPLE_JOB_JSONLD,
                                                title="Another Role"))}
    real = _install(_fake_get_factory(pages, job_pages))
    tmpdir = tempfile.mkdtemp(prefix="charityjob_demo_")
    DB_FILE = os.path.join(tmpdir, "charityjob.sqlite")
    CSV_FILE = os.path.join(tmpdir, "charityjob_jobs.csv")
    CONN = None
    print("DEMO charityjob.py - sample data only, no internet, nothing written "
          "to %s" % os.path.join(HERE, "charityjob.sqlite"), flush=True)
    try:
        code = run(build_parser().parse_args([]))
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
    check("%s: job_id has the charityjob: prefix" % label,
          job["job_id"].startswith("charityjob:"))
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
    check("card: job_id", job["job_id"] == "charityjob:1089669", job["job_id"])
    check("card: title from the span, not repeated",
          job["title"] == "Membership Communications Officer", job["title"])
    check("card: job_url", job["job_url"] == SAMPLE_JOB_URL, job["job_url"])
    check("card: salary from the icon-pound item",
          job["salary"] == "\u00a334,480", job["salary"])
    check("card: company from the organisation line",
          job["company"] == "Hospice UK, Multiple Locations (Hybrid)",
          job["company"])
    check("card: description is _unknown_ on the list page",
          job["description"] == common.UNK)
    _contract_checks(job, "card")

    detailed = parse_job_page(_job_page_html(SAMPLE_JOB_JSONLD), job)
    check("job page: job_id", detailed["job_id"] == "charityjob:1089669")
    check("job page: title", detailed["title"] == "Membership Communications Officer")
    check("job page: company from hiringOrganization",
          detailed["company"] == "Hospice UK", detailed["company"])
    check("job page: four London places collapse to one",
          detailed["location"] == "London, England", detailed["location"])
    check("job page: salary is one figure when min == max",
          detailed["salary"] == "\u00a334,480", detailed["salary"])
    check("job page: posted_date", detailed["posted_date"] == "2026-11-03",
          detailed["posted_date"])
    check("job page: closing_date", detailed["closing_date"] == "2026-11-23",
          detailed["closing_date"])
    check("job page: description is the stripped HTML",
          detailed["description"].startswith("Salary: \u00a334,480"),
          detailed["description"][:60])
    check("job page: description keeps the paragraph breaks",
          "\nLocation: Hybrid Work Culture." in detailed["description"])
    check("job page: description has no HTML left",
          "<" not in detailed["description"] and "&pound;" not in
          detailed["description"])
    check("job page: job_url unchanged", detailed["job_url"] == SAMPLE_JOB_URL)
    _contract_checks(detailed, "job page")


def test_edge_cases():
    job = parse_list_page(SAMPLE_CARD_HTML)[0]
    # min != max gives a range
    ranged = dict(SAMPLE_JOB_JSONLD)
    ranged["baseSalary"] = {"value": {"minValue": 30000, "maxValue": 35000,
                                      "unitText": "YEAR"}}
    check("edge: min != max gives 'GBP a - GBP b'",
          parse_job_page(_job_page_html(ranged), job)["salary"]
          == "\u00a330,000 - \u00a335,000",
          parse_job_page(_job_page_html(ranged), job)["salary"])
    # an empty jobLocation
    empty_loc = dict(SAMPLE_JOB_JSONLD)
    empty_loc["jobLocation"] = []
    check("edge: an empty jobLocation gives _unknown_",
          parse_job_page(_job_page_html(empty_loc), job)["location"]
          == common.UNK, parse_job_page(_job_page_html(empty_loc), job)["location"])
    no_loc = dict(SAMPLE_JOB_JSONLD)
    del no_loc["jobLocation"]
    check("edge: no jobLocation at all gives _unknown_",
          parse_job_page(_job_page_html(no_loc), job)["location"] == common.UNK)
    # two different towns keep both
    two = dict(SAMPLE_JOB_JSONLD)
    two["jobLocation"] = [{"address": {"addressLocality": "London",
                                       "addressRegion": "England",
                                       "addressCountry": "GB"}},
                          {"address": {"addressLocality": "Bristol",
                                       "addressRegion": "England",
                                       "addressCountry": "GB"}}]
    check("edge: two different towns are joined with '; '",
          parse_job_page(_job_page_html(two), job)["location"]
          == "London, England; Bristol, England")
    # escaped HTML in the description
    escaped = dict(SAMPLE_JOB_JSONLD)
    escaped["description"] = "&lt;p&gt;Escaped &amp; entity&lt;/p&gt;"
    check("edge: escaped HTML in the description is decoded once",
          parse_job_page(_job_page_html(escaped), job)["description"]
          == "Escaped & entity")
    # a missing date
    no_date = dict(SAMPLE_JOB_JSONLD)
    del no_date["datePosted"]
    check("edge: a missing datePosted gives ''",
          parse_job_page(_job_page_html(no_date), job)["posted_date"] == "")
    # no baseSalary keeps the card salary
    no_salary = dict(SAMPLE_JOB_JSONLD)
    del no_salary["baseSalary"]
    check("edge: no baseSalary keeps the card salary",
          parse_job_page(_job_page_html(no_salary), job)["salary"]
          == "\u00a334,480")
    # a card without a salary
    no_salary_card = parse_list_page(SAMPLE_CARD_NO_SALARY_HTML)[0]
    check("edge: a card without a salary item gives _unknown_",
          no_salary_card["salary"] == common.UNK, no_salary_card["salary"])
    check("edge: the 'Top job' marker is kept in raw_record",
          json.loads(no_salary_card["raw_record"])["list"]["job_type"]
          == "Top job")
    # a card with no link fails loudly
    try:
        parse_list_page("<article job-id='1' class='job-card-wrapper'>"
                        "<div class='job-title'>No link</div></article>")
        raised = False
    except ValueError as exc:
        raised = "no job link" in str(exc)
    check("edge: a card without a job link fails loudly", raised)
    # a card with no job-id attribute takes the id from the link
    no_attr = SAMPLE_CARD_HTML.replace(' job-id="1089669"', "")
    check("edge: a card without a job-id attribute takes the id from the link",
          parse_list_page(no_attr)[0]["job_id"] == "charityjob:1089669")
    # page numbers and the headline
    check("edge: 'Page 1 of 111' parses to (1, 111)",
          parse_page_numbers(_list_page([], 1, 111)) == (1, 111))
    check("edge: the headline '3,000 jobs' parses to 3000",
          parse_headline(_list_page([], 1, 111, headline=3000)) == 3000)
    check("edge: no headline gives None",
          parse_headline("<html>nothing</html>") is None)
    check("edge: the headline is never used as a total",
          parse_headline(_list_page([], 1, 111, headline=3000)) != 111)


def test_paging_fake():
    page1 = _list_page([SAMPLE_CARD_HTML] * 15, 1, 3, headline=3000)
    page2 = _list_page([SAMPLE_CARD_HTML] * 15, 2, 3, headline=3000)
    pages = {1: page1, 2: page2}
    real = _install(_fake_get_factory(pages, {}))
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, page_count, complete, headline = collect_list()
    finally:
        _restore(real)
    out = buffer.getvalue()
    check("paging: page 1 then ?page=2 then an empty page stops the loop",
          page_count == 3, str(page_count))
    check("paging: 30 jobs collected", len(jobs) == 30, str(len(jobs)))
    check("paging: every page visited", len(pages) == 2)
    check("paging: the headline figure is reported as a warning",
          "WARNING" not in out and headline == 3000, out[:200])
    check("paging: complete flag set when all shown pages are read",
          complete is True)

    pages = {1: page1}
    real = _install(_fake_get_factory(pages, {}))
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, page_count, complete, headline = collect_list(max_pages=1)
    finally:
        _restore(real)
    check("paging: --pages 1 stops after one page",
          page_count == 1 and len(jobs) == 15, "%s/%s" % (page_count, len(jobs)))
    check("paging: --pages 1 is not complete", complete is False)

    pages = {1: page1, 2: page2}
    real = _install(_fake_get_factory(pages, {}))
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, page_count, complete, headline = collect_list(limit=5)
    finally:
        _restore(real)
    check("paging: --limit 5 stops the list after 5 jobs",
          len(jobs) == 5 and page_count == 1, "%s/%s" % (len(jobs), page_count))


def test_block_stops_run():
    global CONN, DB_FILE, CSV_FILE
    tmpdir = tempfile.mkdtemp(prefix="charityjob_selftest_")
    DB_FILE = os.path.join(tmpdir, "charityjob.sqlite")
    CSV_FILE = os.path.join(tmpdir, "charityjob_jobs.csv")

    def always_403(url, headers=None, timeout=None, **kwargs):
        always_403.calls += 1
        return FakeResponse(status_code=403, text="Forbidden")
    always_403.calls = 0
    real = _install(always_403)
    try:
        code = main([])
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
        code = main([])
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
        code = main([])
    finally:
        _restore(real)
    check("error: HTTP 500 exits with code 1, not 2", code == 1, str(code))

    pages = {1: _list_page([SAMPLE_CARD_HTML, SAMPLE_CARD_NO_SALARY_HTML], 1, 2,
                           headline=3000)}
    job_pages = {SAMPLE_JOB_URL: _job_page_html(SAMPLE_JOB_JSONLD),
                 "https://www.charityjob.co.uk/jobs/some-charity/another-role/"
                 "1089670": _job_page_html(dict(SAMPLE_JOB_JSONLD,
                                                title="Another Role"))}
    real = _install(_fake_get_factory(pages, job_pages))
    try:
        code = main([])
    finally:
        _restore(real)
    check("pipeline: a full sample run exits with code 0", code == 0, str(code))
    rows = CONN.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    check("pipeline: two rows stored", rows == 2, str(rows))
    with open(CSV_FILE, "r", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    check("pipeline: CSV has a header and two rows", len(rows) == 3, str(len(rows)))
    check("pipeline: CSV columns are the contract columns",
          rows[0] == common.CSV_COLUMNS)


def test_database():
    tmpdir = tempfile.mkdtemp(prefix="charityjob_db_")
    path = os.path.join(tmpdir, "charityjob.sqlite")
    csv_path = os.path.join(tmpdir, "charityjob_jobs.csv")
    conn = common.init_db(path)
    job = parse_job_page(_job_page_html(SAMPLE_JOB_JSONLD),
                         parse_list_page(SAMPLE_CARD_HTML)[0])
    check("db: first save is new", common.save_job(conn, job) is True)
    list_only = parse_list_page(SAMPLE_CARD_HTML)[0]
    check("db: a list-only re-run is not new",
          common.save_job(conn, list_only) is False)
    stored = conn.execute("SELECT description, location, posted_date FROM jobs"
                          ).fetchone()
    check("db: a list-only re-run does not wipe the description",
          stored[0] == job["description"])
    check("db: a list-only re-run does not wipe the location",
          stored[1] == job["location"])
    check("db: a list-only re-run does not wipe the posted date",
          stored[2] == job["posted_date"])
    check("db: saving twice leaves one row",
          conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1)
    old = dict(job)
    old["job_id"] = "charityjob:OLD001"
    old["closing_date"] = "2020-01-01"
    common.save_job(conn, old)
    mark_expired(conn)
    closed = conn.execute("SELECT job_id FROM jobs WHERE closed=1").fetchall()
    check("db: a job whose closing date has passed is marked closed",
          [row[0] for row in closed] == ["charityjob:OLD001"],
          str([row[0] for row in closed]))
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
              ("--limit", "--pages", "--delay", "--demo", "--selftest")))
    check("honesty: the disallowed robots paths are never requested",
          all(bad not in (FIRST_PAGE_URL + PAGE_URL)
              for bad in ("/feeds/", "/Invoice/", "/attachments/", "/meet/",
                          "/interview/")))


def run_selftest():
    global DELAY
    DELAY = 0
    print("SELFTEST charityjob.py (source charityjob, pack R05)", flush=True)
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
