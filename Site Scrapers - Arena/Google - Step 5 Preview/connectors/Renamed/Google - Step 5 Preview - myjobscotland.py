#!/usr/bin/env python3
"""myjobscotland.py - collect every job from myjobscotland.gov.uk.

Source pack: R03 (captured live 2026-11-03).

Access (from the pack, nothing guessed):
  LIST   GET https://myjobscotland.gov.uk/search-jobs?page=N   (N starts at 0,
         25 jobs per page).  Page text: "Showing 1 - 25 of 2092" (84 pages).
         Stop when a page has no job cards.  Compare the collected count with
         the stated total and warn when they differ.
  CARD   div.mjs-card__body with
           h3.mjs-card__title a[href]  -> title + job link
           span.label                  -> "Published by X"
           div.mjs-card__description p -> location
           div.mjs-card__tags span.mjs-tag__secondary -> tags (type, salary,
              "Closing on dd/mm/yyyy")
           the first tag div's title attribute holds "posted - closing"
              as UK dd/mm/yyyy
  JOB    https://myjobscotland.gov.uk/councils/{council-slug}/jobs/{title-slug}-{id}
         one JobPosting JSON-LD: title, datePosted, validThrough,
         employmentType, baseSalary.value{minValue,maxValue,unitText},
         hiringOrganization.name, jobLocation.address (addressCountry GB only,
         no town), description.
  APPLY  https://myjobscotland.gov.uk + the Apply href from the card
         (/apply?jobId=...), whose data-job-id is the job id.

robots.txt disallows only /core/, /profiles/ and similar internals, so the
search and job pages are allowed.  Minimum 1 s between requests (--delay may
never go below it), 30 s timeout, honest User-Agent only.  HTTP 403/429/503 or
a verification page stops the run with exit code 2 and no retry.

Complete feed: after a full run (collected ~= stated total) the stored jobs
that were not returned have closed.  A partial run closes nothing.

Run:  python myjobscotland.py [--limit N] [--pages N] [--delay S]
      [--demo] [--selftest]
"""

import argparse
import contextlib
import csv
import io
import json
import math
import os
import re
import sys
import tempfile
import time
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common          # noqa: E402  (provides init_db, save_job, is_known, clean,
                       #  money, export_csv, UNK, CSV_COLUMNS)
import requests        # noqa: E402
from bs4 import BeautifulSoup   # noqa: E402

SOURCE = "myjobscotland"
USER_AGENT = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 1.0
TIMEOUT = 30
BASE = "https://myjobscotland.gov.uk"
LIST_URL = BASE + "/search-jobs?page={page}"
HEADERS = {"User-Agent": USER_AGENT, "Accept": "text/html,application/json"}
PAGE_SIZE = 25
PER_PAGE = 25

HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "myjobscotland.sqlite")
CSV_FILE = os.path.join(HERE, "myjobscotland_jobs.csv")

DELAY = MIN_DELAY
CONN = None
CHECKS = 0

# --------------------------------------------------------------------------- #
# sample records copied from pack R03 (used by --selftest and --demo only)
# --------------------------------------------------------------------------- #

SAMPLE_CARD_HTML = """
<div class="mjs-card__body">
 <div title="27/10/2026 - 10/11/2026" data-source="cornerstone" class="mjs-card__tag mjs-card__tags">...Promoted...</div>
 <h3 class="mjs-card__title mjs-card__title--medium no-margin"><a href="https://myjobscotland.gov.uk/councils/renfrewshire-council/jobs/registered-manager-permanentfull-time-494353">Registered Manager (Permanent)(Full Time)</a></h3>
 <span class="label">Published by Renfrewshire Council</span>
 <div class="mjs-card__description"><p>Mile End Centre, Paisley</p></div>
 <div class="mjs-card__tags"><span class="mjs-tag mjs-tag__secondary">Full Time</span><span class="mjs-tag mjs-tag__secondary">Permanent</span><span class="mjs-tag mjs-tag__secondary">£51,647.00 - £54,786.00</span><span class="mjs-tag mjs-tag__secondary">Closing on 10/11/2026</span></div>
</div>
<a href="/apply?jobId=PXOFK026203F3VBQB798M8MZY-657628" class="js-apply mjs-btn mjs-btn--primary" data-job-id="494353">Apply</a>
<span data-date="2026-10-27T00:00:00" class="job-date-added label" title="27/10/2026">Added 1 week ago</span>
"""

SAMPLE_CARD_NO_SALARY_HTML = """
<div class="mjs-card__body">
 <div title="01/11/2026 - 20/11/2026" class="mjs-card__tag mjs-card__tags">New</div>
 <h3 class="mjs-card__title mjs-card__title--medium no-margin"><a href="/councils/test-council/jobs/some-job-494354">Some Job</a></h3>
 <span class="label">Published by Test Council</span>
 <div class="mjs-card__description"><p>Somewhere</p></div>
 <div class="mjs-card__tags"><span class="mjs-tag mjs-tag__secondary">Full Time</span></div>
</div>
<a href="/apply?jobId=ABC-657629" class="js-apply" data-job-id="494354">Apply</a>
"""

SAMPLE_JOB_JSONLD = {
    "@type": "JobPosting",
    "title": "Registered Manager (Permanent)(Full Time)",
    "datePosted": "2026-10-27T00:00:00",
    "employmentType": ["FULL_TIME"],
    "validThrough": "2026-11-10T23:59:59",
    "baseSalary": {"@type": "MonetaryAmount", "currency": "GBP",
                   "value": {"@type": "QuantitativeValue",
                             "minValue": "51647.00", "maxValue": "54786.00",
                             "unitText": "YEAR"}},
    "hiringOrganization": {"@type": "Organization", "name": "Renfrewshire Council"},
    "jobLocation": {"@type": "Place",
                    "address": {"@type": "PostalAddress", "addressCountry": "GB"}},
    "description": ("Advert \nRegistered Manager - Telecare & Community Alarms\n "
                    "\nPrevious applicants need not apply.\n \nLead the Future of "
                    "Technology Enabled Care\n \nWe are looking for an inspiring "
                    "and motivated leader to manage and develop Renfrewshire's "
                    "Telecare and Community Alarms Service.")}

SAMPLE_JOB_URL = ("https://myjobscotland.gov.uk/councils/renfrewshire-council/"
                  "jobs/registered-manager-permanentfull-time-494353")

MONEY_RANGE = re.compile(
    r"[\u00a3\u20ac\$]\s*([\d,]+(?:\.\d+)?)\s*(?:-|to|\u2013)\s*"
    r"[\u00a3\u20ac\$]\s*([\d,]+(?:\.\d+)?)", re.I)
MONEY_ONE = re.compile(r"[\u00a3\u20ac\$]\s*([\d,]+(?:\.\d+)?)")
CLOSING_TAG = re.compile(r"closing on\s+(\d{1,2}/\d{1,2}/\d{4})", re.I)
SHOWING = re.compile(r"Showing\s+(\d+)\s*-\s*(\d+)\s+of\s+([\d,]+)")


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


def uk_date(value):
    """'27/10/2026' (UK day/month/year) -> '2026-10-27'.  '' when not parseable.

    Never guesses a year: a date without a year becomes ''.
    """
    raw = _text(value)
    match = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{4})$", raw)
    if not match:
        return ""
    day, month, year = int(match.group(1)), int(match.group(2)), int(match.group(3))
    if not (1 <= month <= 12 and 1 <= day <= 31 and 1900 <= year <= 2100):
        return ""
    return "%04d-%02d-%02d" % (year, month, day)


def card_salary(tags):
    """Salary text from the card tags; '' when the card has no salary."""
    for tag in tags:
        text = _text(tag)
        match = MONEY_RANGE.search(text)
        if match:
            return common.money(match.group(1), match.group(2))
        match = MONEY_ONE.search(text)
        if match:
            return common.money(match.group(1), match.group(1))
    return ""


def card_dates(tag_div):
    """The 'posted - closing' title attribute of the first tag div."""
    if tag_div is None:
        return "", ""
    title = _text(tag_div.get("title"))
    if "-" not in title:
        return "", ""
    left, right = title.split("-", 1) if title.count("-") == 1 else (None, None)
    if left is None:
        parts = [p.strip() for p in title.split()]
        return (uk_date(parts[0]) if parts else "",
                uk_date(parts[-1]) if parts else "")
    return uk_date(left.strip()), uk_date(right.strip())


def job_id_from_url(url):
    """The trailing number of the job link is the job id (pack R03)."""
    match = re.search(r"-(\d+)\s*$", _text(url))
    if not match:
        raise ValueError("myjobscotland: no job id at the end of the job link %r"
                         % _text(url))
    return match.group(1)


def parse_list_page(html):
    """One search-jobs page -> list of contract job dicts."""
    soup = BeautifulSoup(html or "", "html.parser")
    apply_links = {}
    for link in soup.select("a[data-job-id]"):
        key = _text(link.get("data-job-id"))
        href = _text(link.get("href"))
        if key and href and key not in apply_links:
            apply_links[key] = href
    jobs = []
    for card in soup.select("div.mjs-card__body"):
        link = card.select_one("h3.mjs-card__title a") or card.select_one("a[href]")
        if link is None:
            raise ValueError("myjobscotland: a job card without a title link")
        href = _text(link.get("href"))
        job_id = job_id_from_url(href)
        title = _text(link.get_text(" ", strip=True)) or common.UNK
        label = card.select_one("span.label")
        company = common.UNK
        if label is not None:
            text = _text(label.get_text(" ", strip=True))
            text = re.sub(r"(?i)^published by\s*", "", text).strip()
            company = text or common.UNK
        description_div = card.select_one("div.mjs-card__description")
        location = common.UNK
        if description_div is not None:
            text = _text(description_div.get_text(" ", strip=True))
            location = text or common.UNK
        tags = [_text(tag.get_text(" ", strip=True))
                for tag in card.select("div.mjs-card__tags span.mjs-tag__secondary")]
        tag_div = card.select_one("div.mjs-card__tag")
        posted, closing = card_dates(tag_div)
        for tag in tags:
            match = CLOSING_TAG.search(tag)
            if match and not closing:
                closing = uk_date(match.group(1))
        added = card.select_one("span.job-date-added")
        if not posted and added is not None:
            posted = iso10(added.get("data-date"))
        apply_href = apply_links.get(job_id, "")
        apply_url = urljoin(BASE, apply_href) if apply_href else ""
        raw = {"list": {"job_id": job_id, "title": title, "job_url": urljoin(BASE, href),
                        "company_label": company, "location": location,
                        "tags": tags, "dates_title": _text(tag_div.get("title"))
                        if tag_div is not None else "",
                        "apply_href": apply_href, "data_job_id": job_id}}
        jobs.append({
            "job_id": "myjobscotland:%s" % job_id,
            "source": SOURCE,
            "title": title,
            "company": company,
            "location": location,
            "salary": card_salary(tags) or common.UNK,
            "description": common.UNK,
            "posted_date": posted,
            "closing_date": closing,
            "job_url": urljoin(BASE, href),
            "apply_url": apply_url or urljoin(BASE, href),
            "raw_record": json.dumps(raw, ensure_ascii=False),
        })
    return jobs


def parse_stated_total(html):
    """'Showing 1 - 25 of 2099' -> 2099 (None when the page does not say)."""
    match = SHOWING.search(re.sub(r"\s+", " ", html or ""))
    if not match:
        return None
    return int(match.group(3).replace(",", ""))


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
            region = _text(address.get("addressRegion"))
            country = _text(address.get("addressCountry"))
            parts = [p for p in (locality, region) if p]
            place = ", ".join(parts)      # the country code alone is not a place
            if place and place not in places:
                places.append(place)
        elif _text(item.get("name")):
            name = _text(item.get("name"))
            if name not in places:
                places.append(name)
    return places


def parse_job_page(html, base_job):
    """One job page -> the base job with the JSON-LD fields filled in."""
    if not isinstance(base_job, dict):
        raise ValueError("myjobscotland: parse_job_page needs the job from the list")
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
    elif job["location"] == common.UNK:
        job["location"] = common.UNK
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
# 3. paging + detail loop
# --------------------------------------------------------------------------- #

def collect_list(max_pages=None, limit=None, db_conn=None):
    """Follow the pack's paging rule.  Returns (jobs, total, pages, complete)."""
    jobs = []
    page = 0
    total = None
    while True:
        if max_pages is not None and page >= max_pages:
            break
        if limit is not None and len(jobs) >= limit:
            break
        html = fetch_text(LIST_URL.format(page=page))
        if html is None:
            print("[list] page %d: HTTP 404, stopping" % page, flush=True)
            break
        found = parse_list_page(html)
        if total is None:
            total = parse_stated_total(html)
        pages_total = "?"
        if isinstance(total, int) and total > 0:
            pages_total = str(int(math.ceil(total / float(PER_PAGE))))
        new = 0
        kept = 0
        reached_limit = False
        for job in found:
            jobs.append(job)
            if db_conn is not None and not common.is_known(db_conn, SOURCE, job["job_id"]):
                new += 1
            kept += 1
            if limit is not None and len(jobs) >= limit:
                reached_limit = True
                break
        if reached_limit:
            print("[%d/%s] page %d: %d jobs, %d kept, %d new"
                  % (page + 1, pages_total, page, len(found), kept, new),
                  flush=True)
        else:
            print("[%d/%s] page %d: %d jobs, %d new"
                  % (page + 1, pages_total, page, len(found), new), flush=True)
        page += 1
        if not found or reached_limit:
            break
    complete = (max_pages is None and limit is None
                and isinstance(total, int) and len(jobs) == total)
    if isinstance(total, int) and len(jobs) != total and limit is None:
        print("WARNING: collected %d jobs but the site states %d in total"
              % (len(jobs), total), flush=True)
    return jobs, total, page, complete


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


def mark_closed(conn, seen_ids):
    """Complete feed: stored jobs that were not returned have closed."""
    columns = [row[1] for row in conn.execute("PRAGMA table_info(jobs)")]
    if "closed" not in columns:
        print("NOTE: the jobs table has no 'closed' column, so closed jobs are "
              "not marked", flush=True)
        return 0
    rows = conn.execute("SELECT job_id FROM jobs WHERE source=?", (SOURCE,)).fetchall()
    stale = [row[0] for row in rows if row[0] not in seen_ids]
    for job_id in stale:
        conn.execute("UPDATE jobs SET closed=1 WHERE source=? AND job_id=?",
                     (SOURCE, job_id))
    conn.commit()
    if stale:
        print("closed: %d job(s) were not in this complete run" % len(stale),
              flush=True)
    return len(stale)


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
        description="Collect every job from myjobscotland.gov.uk.")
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
    stated = 0
    try:
        print("=== myjobscotland search-jobs (25 jobs per page, N starts at 0) ===",
              flush=True)
        jobs, total, pages, complete = collect_list(max_pages=args.pages,
                                                    limit=args.limit,
                                                    db_conn=conn)
        if args.limit is not None:
            jobs = jobs[:args.limit]
        if isinstance(total, int):
            stated = total
        if jobs:
            print("list: %d job(s) on %d page(s); now fetching each job page "
                  "(1 request per job)" % (len(jobs), pages), flush=True)
            added, described = fetch_details(jobs)
            collected = len(jobs)
            new = added
            with_desc = described
        else:
            print("no jobs found", flush=True)
        if complete:
            mark_closed(conn, set(job["job_id"] for job in jobs))
    except BaseException:
        export_csv_now()          # the CSV is written after any early stop too
        raise
    export_csv_now()
    if args.limit is not None:
        print("SUMMARY source=%s jobs_collected=%d new=%d with_description=%d "
              "stated_total=%s (NOTE: --limit %d given, the run is partial)"
              % (SOURCE, collected, new, with_desc,
                 stated if stated else "?", args.limit), flush=True)
    elif stated:
        print("SUMMARY source=%s jobs_collected=%d new=%d with_description=%d "
              "collected %d of %d" % (SOURCE, collected, new, with_desc,
                                      collected, stated), flush=True)
        if collected != stated:
            print("WARNING: collected %d jobs but the site states %d - the run "
                  "is incomplete" % (collected, stated), flush=True)
    else:
        print("SUMMARY source=%s jobs_collected=%d new=%d with_description=%d"
              % (SOURCE, collected, new, with_desc), flush=True)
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


def _fake_get_factory(pages_by_number, job_pages_by_url, status=200):
    """Fake requests.get: canned list pages by ?page=N, canned job pages by url."""
    state = {"calls": 0}

    def fake_get(url, headers=None, timeout=None, **kwargs):
        state["calls"] += 1
        if url in job_pages_by_url:
            return FakeResponse(text=job_pages_by_url[url], status_code=status)
        match = re.search(r"[?&]page=(\d+)", url)
        number = int(match.group(1)) if match else 0
        if number not in pages_by_number:
            return FakeResponse(text="<html><body>no cards</body></html>")
        return FakeResponse(text=pages_by_number[number])

    fake_get.state = state
    return fake_get


def _install(fake_get):
    real_get = requests.get
    requests.get = fake_get
    return real_get


def _restore(real_get):
    requests.get = real_get


def _list_page(cards, showing=None):
    """Build a fake search page.  `showing` is the text after 'Showing'."""
    body = "".join(cards)
    if showing:
        body += ("<div class='mjs-search-results__summary'>Showing %s available "
                 "jobs</div>" % showing)
    return "<html><body>%s</body></html>" % body


def run_demo():
    """Run the real pipeline against the pack samples; no internet, no real DB."""
    global DELAY, CONN, DB_FILE, CSV_FILE
    DELAY = 0
    pages = {0: _list_page([SAMPLE_CARD_HTML, SAMPLE_CARD_NO_SALARY_HTML],
                           "1 - 25 of 2")}
    job_pages = {SAMPLE_JOB_URL: _job_page_html(SAMPLE_JOB_JSONLD)}
    fake_get = _fake_get_factory(pages, job_pages)
    real = _install(fake_get)
    tmpdir = tempfile.mkdtemp(prefix="myjobscotland_demo_")
    DB_FILE = os.path.join(tmpdir, "myjobscotland.sqlite")
    CSV_FILE = os.path.join(tmpdir, "myjobscotland_jobs.csv")
    CONN = None
    print("DEMO myjobscotland.py - sample data only, no internet, nothing "
          "written to %s" % os.path.join(HERE, "myjobscotland.sqlite"), flush=True)
    try:
        code = run(build_parser().parse_args([]))
    finally:
        _restore(real)
    rows = CONN.execute("SELECT job_id, title, company, location, salary, "
                        "posted_date, closing_date, job_url, apply_url, "
                        "description FROM jobs ORDER BY job_id").fetchall()
    for row in rows:
        print("ROW %s | %s | %s | %s | %s | posted %s | closes %s" %
              (row[0], row[1], row[2], row[3], row[4], row[5] or "-",
               row[6] or "-"), flush=True)
        print("    job_url   %s" % row[7], flush=True)
        print("    apply_url %s" % row[8], flush=True)
        print("    desc %d chars: %s" % (len(row[9] or ""),
                                         (row[9] or "").replace("\n", " / ")[:100]),
              flush=True)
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
    check("%s: job_id has the myjobscotland: prefix" % label,
          job["job_id"].startswith("myjobscotland:"))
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
    check("card: job_id", job["job_id"] == "myjobscotland:494353", job["job_id"])
    check("card: title", job["title"] == "Registered Manager (Permanent)(Full Time)",
          job["title"])
    check("card: company from the 'Published by' label",
          job["company"] == "Renfrewshire Council", job["company"])
    check("card: location from the card description",
          job["location"] == "Mile End Centre, Paisley", job["location"])
    check("card: salary from the card tag", job["salary"] == "\u00a351,647 - \u00a354,786",
          job["salary"])
    check("card: posted_date from the tag title", job["posted_date"] == "2026-10-27",
          job["posted_date"])
    check("card: closing_date from the tag title", job["closing_date"] == "2026-11-10",
          job["closing_date"])
    check("card: job_url", job["job_url"] == SAMPLE_JOB_URL, job["job_url"])
    check("card: apply_url is the site plus the Apply href",
          job["apply_url"] == "https://myjobscotland.gov.uk/apply?jobId="
                              "PXOFK026203F3VBQB798M8MZY-657628", job["apply_url"])
    check("card: description is _unknown_ on the list page",
          job["description"] == common.UNK)
    _contract_checks(job, "card")

    # the date title on its own
    check("date title '27/10/2026 - 10/11/2026' parses to ISO",
          card_dates(BeautifulSoup(SAMPLE_CARD_HTML, "html.parser")
                     .select_one("div.mjs-card__tag")) == ("2026-10-27", "2026-11-10"))
    check("uk_date reads day/month/year", uk_date("01/02/2026") == "2026-02-01")
    check("uk_date refuses a date with no year", uk_date("01/02") == "")

    # a card with no salary tag
    no_salary = parse_list_page(SAMPLE_CARD_NO_SALARY_HTML)
    check("card without a salary tag gives _unknown_",
          no_salary[0]["salary"] == common.UNK, no_salary[0]["salary"])
    check("card without a salary tag still has the other fields",
          no_salary[0]["job_id"] == "myjobscotland:494354"
          and no_salary[0]["company"] == "Test Council")

    # the job page JSON-LD
    detailed = parse_job_page(_job_page_html(SAMPLE_JOB_JSONLD), job)
    check("job page: job_id", detailed["job_id"] == "myjobscotland:494353")
    check("job page: title from the JSON-LD",
          detailed["title"] == "Registered Manager (Permanent)(Full Time)")
    check("job page: company from hiringOrganization",
          detailed["company"] == "Renfrewshire Council", detailed["company"])
    check("job page: location stays the card location (no town in the JSON-LD)",
          detailed["location"] == "Mile End Centre, Paisley", detailed["location"])
    check("job page: salary from baseSalary min/max",
          detailed["salary"] == "\u00a351,647 - \u00a354,786", detailed["salary"])
    check("job page: posted_date", detailed["posted_date"] == "2026-10-27",
          detailed["posted_date"])
    check("job page: closing_date", detailed["closing_date"] == "2026-11-10",
          detailed["closing_date"])
    check("job page: description is the stripped JSON-LD description",
          detailed["description"].startswith("Advert")
          and "Previous applicants need not apply." in detailed["description"],
          detailed["description"][:80])
    check("job page: description keeps the paragraph breaks",
          "\n" in detailed["description"])
    check("job page: job_url unchanged", detailed["job_url"] == SAMPLE_JOB_URL)
    check("job page: raw_record keeps the list card and the JSON-LD",
          "list" in json.loads(detailed["raw_record"])
          and "detail" in json.loads(detailed["raw_record"]))
    _contract_checks(detailed, "job page")


def test_edge_cases():
    # escaped HTML in the JSON-LD description
    escaped = dict(SAMPLE_JOB_JSONLD)
    escaped["description"] = "&lt;p&gt;Escaped &amp; entity&lt;/p&gt;"
    job = parse_list_page(SAMPLE_CARD_HTML)[0]
    check("edge: escaped HTML in the description is decoded once",
          parse_job_page(_job_page_html(escaped), job)["description"]
          == "Escaped & entity")
    # a date with no year on the card
    no_year = SAMPLE_CARD_HTML.replace("27/10/2026 - 10/11/2026",
                                       "27/10 - 10/11")
    dates = card_dates(BeautifulSoup(no_year, "html.parser")
                       .select_one("div.mjs-card__tag"))
    check("edge: a card date with no year gives '' twice", dates == ("", ""),
          str(dates))
    # missing fields on the card
    empty_card = ('<div class="mjs-card__body">'
                  '<h3 class="mjs-card__title"><a href="/jobs/x-494355">T</a></h3>'
                  '<div class="mjs-card__description"><p>   </p></div>'
                  '<div class="mjs-card__tags"></div></div>')
    parsed = parse_list_page(empty_card)[0]
    check("edge: an empty location becomes _unknown_",
          parsed["location"] == common.UNK, parsed["location"])
    check("edge: no salary tag becomes _unknown_",
          parsed["salary"] == common.UNK)
    check("edge: no dates gives '' for both",
          parsed["posted_date"] == "" and parsed["closing_date"] == "")
    check("edge: no company label becomes _unknown_",
          parsed["company"] == common.UNK, parsed["company"])
    # a job link without a trailing id fails loudly
    broken = ('<div class="mjs-card__body">'
              '<h3 class="mjs-card__title"><a href="/jobs/no-id-here">T</a></h3>'
              '</div>')
    try:
        parse_list_page(broken)
        raised = False
    except ValueError as exc:
        raised = "job id" in str(exc)
    check("edge: a job link without an id fails loudly", raised)
    # several places in one jobLocation list
    multi = dict(SAMPLE_JOB_JSONLD)
    multi["jobLocation"] = [
        {"@type": "Place", "address": {"addressLocality": "Glasgow",
                                       "addressRegion": "Scotland",
                                       "addressCountry": "GB"}},
        {"@type": "Place", "address": {"addressLocality": "Edinburgh",
                                       "addressRegion": "Scotland",
                                       "addressCountry": "GB"}},
        {"@type": "Place", "address": {"addressLocality": "Glasgow",
                                       "addressRegion": "Scotland",
                                       "addressCountry": "GB"}}]
    check("edge: several jobLocation places are joined with '; ' and de-duplicated",
          parse_job_page(_job_page_html(multi), job)["location"]
          == "Glasgow, Scotland; Edinburgh, Scotland",
          parse_job_page(_job_page_html(multi), job)["location"])
    # a JSON-LD wrapped in @graph (as the live site serves it)
    wrapped = {"@context": "https://schema.org",
               "@graph": [SAMPLE_JOB_JSONLD]}
    check("edge: a JobPosting inside @graph is found",
          parse_job_page(_job_page_html(wrapped), job)["company"]
          == "Renfrewshire Council")
    # a page without JSON-LD keeps the list values
    check("edge: a job page without JSON-LD keeps the list values",
          parse_job_page("<html><body>nothing</body></html>", job)["description"]
          == common.UNK)
    # min == max gives one figure
    same = dict(SAMPLE_JOB_JSONLD)
    same["baseSalary"] = {"value": {"minValue": "30000", "maxValue": "30000"}}
    check("edge: min == max gives one figure",
          parse_job_page(_job_page_html(same), job)["salary"] == "\u00a330,000")
    # no baseSalary at all keeps the card salary
    no_salary = dict(SAMPLE_JOB_JSONLD)
    del no_salary["baseSalary"]
    check("edge: no baseSalary keeps the card salary",
          parse_job_page(_job_page_html(no_salary), job)["salary"]
          == "\u00a351,647 - \u00a354,786")
    # the stated total
    check("stated total: 'Showing 1 - 25 of 2099' parses to 2099",
          parse_stated_total(_list_page([], "1 - 25 of 2099")) == 2099)
    check("stated total: a page without the text gives None",
          parse_stated_total("<html>nothing</html>") is None)


def test_paging_fake():
    page1 = _list_page([SAMPLE_CARD_HTML] * 25, "1 - 25 of 45")
    page2 = _list_page([SAMPLE_CARD_NO_SALARY_HTML] * 20, "26 - 45 of 45")
    pages = {0: page1, 1: page2}
    fake_get = _fake_get_factory(pages, {})
    real = _install(fake_get)
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, total, page_count, complete = collect_list()
    finally:
        _restore(real)
    out = buffer.getvalue()
    check("paging: N starts at 0 and stops on the first page with no cards "
          "(3 requests)", page_count == 3, str(page_count))
    check("paging: 45 jobs collected", len(jobs) == 45, str(len(jobs)))
    check("paging: stated total 45", total == 45, str(total))
    check("paging: every page visited", fake_get.state["calls"] == 3,
          str(fake_get.state["calls"]))
    check("paging: no warning when collected == stated total", "WARNING" not in out,
          out)
    check("paging: complete flag set", complete is True)
    check("paging: progress lines printed for every page read",
          out.count("jobs,") == 3, out)

    pages = {0: page1}                      # states 45, only 25 returned
    fake_get = _fake_get_factory(pages, {})
    real = _install(fake_get)
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, total, page_count, complete = collect_list()
    finally:
        _restore(real)
    out = buffer.getvalue()
    check("paging: an empty page stops the loop", page_count == 2, str(page_count))
    check("paging: WARNING printed when collected != stated total",
          "WARNING" in out and "45" in out, out)
    check("paging: complete flag not set", complete is False)

    pages = {0: page1, 1: page2}
    fake_get = _fake_get_factory(pages, {})
    real = _install(fake_get)
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, total, page_count, complete = collect_list(max_pages=1)
    finally:
        _restore(real)
    check("paging: --pages 1 stops after one page",
          page_count == 1 and len(jobs) == 25, "%s/%s" % (page_count, len(jobs)))
    check("paging: --pages 1 is not complete", complete is False)

    pages = {0: page1, 1: page2}
    fake_get = _fake_get_factory(pages, {})
    real = _install(fake_get)
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, total, page_count, complete = collect_list(limit=5)
    finally:
        _restore(real)
    check("paging: --limit 5 stops the list after 5 jobs",
          len(jobs) == 5 and page_count == 1, "%s/%s" % (len(jobs), page_count))


def test_block_stops_run():
    global CONN, DB_FILE, CSV_FILE
    tmpdir = tempfile.mkdtemp(prefix="myjobscotland_selftest_")
    DB_FILE = os.path.join(tmpdir, "myjobscotland.sqlite")
    CSV_FILE = os.path.join(tmpdir, "myjobscotland_jobs.csv")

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

    # a full run against the sample data
    pages = {0: _list_page([SAMPLE_CARD_HTML, SAMPLE_CARD_NO_SALARY_HTML],
                           "1 - 25 of 2")}
    job_pages = {SAMPLE_JOB_URL: _job_page_html(SAMPLE_JOB_JSONLD),
                 "https://myjobscotland.gov.uk/councils/test-council/jobs/"
                 "some-job-494354": _job_page_html(dict(SAMPLE_JOB_JSONLD))}
    fake_get = _fake_get_factory(pages, job_pages)
    real = _install(fake_get)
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
    tmpdir = tempfile.mkdtemp(prefix="myjobscotland_db_")
    path = os.path.join(tmpdir, "myjobscotland.sqlite")
    csv_path = os.path.join(tmpdir, "myjobscotland_jobs.csv")
    conn = common.init_db(path)
    job = parse_job_page(_job_page_html(SAMPLE_JOB_JSONLD),
                         parse_list_page(SAMPLE_CARD_HTML)[0])
    check("db: first save is new", common.save_job(conn, job) is True)
    list_only = parse_list_page(SAMPLE_CARD_HTML)[0]      # a re-run of the list
    check("db: a list-only re-run is not new",
          common.save_job(conn, list_only) is False)
    stored = conn.execute("SELECT description, salary, closing_date FROM jobs"
                          ).fetchone()
    check("db: a list-only re-run does not wipe the description",
          stored[0] == job["description"])
    check("db: a list-only re-run does not wipe the salary",
          stored[1] == job["salary"])
    check("db: a list-only re-run does not wipe the closing date",
          stored[2] == job["closing_date"])
    rows = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    check("db: saving twice leaves one row", rows == 1, str(rows))
    other = parse_list_page(SAMPLE_CARD_NO_SALARY_HTML)[0]
    common.save_job(conn, other)
    mark_closed(conn, set([job["job_id"]]))
    closed = conn.execute("SELECT job_id FROM jobs WHERE closed=1").fetchall()
    check("db: a job missing from a complete run is marked closed",
          [row[0] for row in closed] == ["myjobscotland:494354"],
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
    check("honesty: no /core/ or /profiles/ path is requested",
          "core" not in LIST_URL and "profiles" not in LIST_URL)


def run_selftest():
    global DELAY
    DELAY = 0
    print("SELFTEST myjobscotland.py (source myjobscotland, pack R03)",
          flush=True)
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
