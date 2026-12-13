#!/usr/bin/env python3
"""smartrecruiters.py - collect every job from ONE SmartRecruiters employer.

Source pack: R02 (captured live 2026-11-03 against employer `Wise`).

Access (from the pack, nothing guessed):
  LIST   GET https://api.smartrecruiters.com/v1/companies/{company}/postings
             ?limit=100&offset=0
         answer keys: offset, limit, totalFound, content
         increase offset by 100 until offset >= totalFound or content is empty
  DETAIL GET https://api.smartrecruiters.com/v1/companies/{company}/postings/{id}
         jobAd.sections holds companyDescription, jobDescription,
         qualifications and additionalInformation, each {"title","text"}
         (observed live: sections is an object keyed by those four names)
  The company identifier is case sensitive (`Wise`).

Complete feed per company: a job missing from a later full run has closed.
Nothing is closed after a partial or failed run.

Politeness (pack + rules): honest User-Agent only, minimum 0.5 s between calls
(--delay may never go below it), 30 s timeout, no CAPTCHA solving, no proxies,
no fake browser headers.  HTTP 403/429/503 or a verification page stops the run
with exit code 2 and no retry.

Run:  python smartrecruiters.py [--company C] [--slug C] [--companies-file F]
      [--limit N] [--pages N] [--delay S] [--demo] [--selftest]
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
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common          # noqa: E402  (provides init_db, save_job, is_known, clean,
                       #  money, export_csv, UNK, CSV_COLUMNS)
import requests        # noqa: E402

SOURCE = "smartrecruiters"
USER_AGENT = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 0.5
TIMEOUT = 30
BASE = "https://api.smartrecruiters.com"
LIST_URL = BASE + "/v1/companies/{company}/postings?limit=100&offset={offset}"
DETAIL_URL = BASE + "/v1/companies/{company}/postings/{id}"
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json"}
PAGE_SIZE = 100
SECTION_ORDER = ("companyDescription", "jobDescription", "qualifications",
                 "additionalInformation")
PERIODS = {"MONTHLY": "month", "YEARLY": "year", "HOURLY": "hour",
           "WEEKLY": "week", "DAILY": "day", "ANNUALLY": "year"}

HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "smartrecruiters.sqlite")
CSV_FILE = os.path.join(HERE, "smartrecruiters_jobs.csv")
COMPANIES_FILE = os.path.join(HERE, "companies.txt")

DELAY = MIN_DELAY
CONN = None
CHECKS = 0

# --------------------------------------------------------------------------- #
# sample records copied from pack R02 (used by --selftest and --demo only)
# --------------------------------------------------------------------------- #

SAMPLE_LIST = {
    "id": "744000159404203", "name": "Senior Staff Software Engineer",
    "uuid": "f18e99d1-6768-4074-9e23-d09741ccd1b6",
    "jobAdId": "e6860489-9e0c-4628-ab7d-7ad69840c2fe",
    "defaultJobAd": True, "refNumber": "R9946",
    "company": {"identifier": "Wise", "name": "Wise"},
    "releasedDate": "2026-11-03T14:52:33.620Z",
    "location": {"city": "Budapest", "country": "hu",
                 "address": "Vaci ut, 80", "postalCode": "1133",
                 "remote": False, "hybrid": True,
                 "hybridDescription": "We are visiting the office twice per a week.",
                 "fullLocation": "Budapest, , Hungary"},
    "industry": {"id": "financial_services", "label": "Financial Services"},
    "department": {},
    "function": {"id": "engineering", "label": "Engineering"},
    "typeOfEmployment": {"id": "permanent", "label": "Full-time"},
    "experienceLevel": {"id": "mid_senior_level", "label": "Mid-Senior Level"}}

SAMPLE_DETAIL = {
    "id": "744000159404203",
    "name": "Senior Staff Software Engineer",
    "company": {"identifier": "Wise", "name": "Wise"},
    "releasedDate": "2026-11-03T14:52:33.620Z",
    "location": {"city": "Budapest", "country": "hu", "remote": False,
                 "fullLocation": "Budapest, , Hungary"},
    "postingUrl": ("https://jobs.smartrecruiters.com/Wise/"
                   "744000159404203-senior-staff-software-engineer"),
    "applyUrl": ("https://jobs.smartrecruiters.com/Wise/"
                 "744000159404203-senior-staff-software-engineer?oga=true"),
    "compensation": {"min": 2700000, "max": 3750000, "currency": "HUF",
                     "period": "MONTHLY"},
    "jobAd": {"sections": {
        "companyDescription": {"title": "Company Description",
                               "text": "<p>Wise is a global technology company."
                                       "</p>"},
        "jobDescription": {"title": "Job Description",
                           "text": "<p><strong>The team you\u2019ll be working "
                                   "with: Mitigation Platform Squad</strong></p>"
                                   "<p>At Wise, we\u2019re on a mission to make "
                                   "financial services faster, si..."},
        "qualifications": {"title": "Qualifications",
                           "text": "<ul><li>Experience with distributed systems"
                                   "</li></ul>"},
        "additionalInformation": {"title": "Additional Information",
                                  "text": "<p>We are an equal opportunities "
                                          "employer.</p>"}}}}

SAMPLE_COMPANY = "Wise"


# --------------------------------------------------------------------------- #
# 1. pure parsers (text/dict in, job dict out; no network)
# --------------------------------------------------------------------------- #

def _text(value):
    if value is None:
        return ""
    return str(value).strip()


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


def format_location(location):
    """fullLocation with empty parts dropped; '; Remote' appended when remote."""
    if not isinstance(location, dict):
        return common.UNK
    parts = [p.strip() for p in _text(location.get("fullLocation")).split(",")]
    parts = [p for p in parts if p]
    if not parts:
        return common.UNK
    text = ", ".join(parts)
    if location.get("remote") is True:
        text = text + "; Remote"
    return text


def _number(value):
    if value is None:
        return ""
    raw = _text(value).replace(",", "")
    if raw == "":
        return ""
    try:
        number = float(raw)
    except ValueError:
        return ""
    if number == int(number):
        return "{:,}".format(int(number))
    return "{:,.2f}".format(number)


def format_compensation(compensation):
    """'{CUR} {min:,} - {max:,} per {period}'; one figure when min == max."""
    if not isinstance(compensation, dict):
        return common.UNK
    low = _number(compensation.get("min"))
    high = _number(compensation.get("max"))
    if not low and not high:
        return common.UNK
    currency = _text(compensation.get("currency"))
    head = (currency + " ") if currency else ""
    period = _text(compensation.get("period"))
    tail = ""
    if period:
        word = PERIODS.get(period.upper(), period.lower())
        tail = " per " + word
    if low and high and low != high:
        return "%s%s - %s%s" % (head, low, high, tail)
    return "%s%s%s" % (head, low or high, tail)


def section_texts(detail):
    """The four jobAd sections in the pack's order, HTML stripped."""
    if not isinstance(detail, dict):
        return []
    job_ad = detail.get("jobAd")
    sections = job_ad.get("sections") if isinstance(job_ad, dict) else None
    texts = []
    if isinstance(sections, dict):
        for key in SECTION_ORDER:
            section = sections.get(key)
            if isinstance(section, dict):
                chunk = common.clean(section.get("text"))
                if chunk:
                    texts.append(chunk)
            elif isinstance(section, str):
                chunk = common.clean(section)
                if chunk:
                    texts.append(chunk)
    elif isinstance(sections, list):
        for section in sections:
            if isinstance(section, dict):
                chunk = common.clean(section.get("text"))
                if chunk:
                    texts.append(chunk)
    return texts


def parse_list_record(record, company):
    """One record from the list answer -> contract job dict."""
    if not isinstance(record, dict):
        raise ValueError("smartrecruiters list record is not a JSON object: %r"
                         % (record,))
    company = _text(company)
    if not company:
        raise ValueError("smartrecruiters: a company identifier is required to "
                         "build job ids")
    job_id = _text(record.get("id"))
    if not job_id:
        raise ValueError("smartrecruiters list record has no id: %s"
                         % json.dumps(record, ensure_ascii=False)[:200])
    company_block = record.get("company")
    company_name = (_text(company_block.get("name")) if isinstance(company_block, dict)
                    else "") or company
    return {
        "job_id": "smartrecruiters:%s:%s" % (company, job_id),
        "source": SOURCE,
        "title": _text(record.get("name")) or common.UNK,
        "company": company_name,
        "location": format_location(record.get("location")),
        "salary": common.UNK,                 # compensation comes from the detail
        "description": common.UNK,            # filled by the detail call
        "posted_date": iso10(record.get("releasedDate")),
        "closing_date": "",                   # not in the API (pack R02)
        "job_url": common.UNK,                # filled by the detail call
        "apply_url": common.UNK,
        "raw_record": json.dumps(record, ensure_ascii=False),
    }


def parse_list_answer(answer, company):
    if not isinstance(answer, dict):
        raise ValueError("smartrecruiters list answer is not a JSON object: %r"
                         % (answer,))
    return [parse_list_record(record, company) for record in answer.get("content") or []]


def apply_detail(job, detail):
    """Fill salary, description and the urls from the detail answer."""
    if not isinstance(detail, dict):
        raise ValueError("smartrecruiters detail answer is not a JSON object: %r"
                         % (detail,))
    job["salary"] = format_compensation(detail.get("compensation"))
    texts = section_texts(detail)
    if texts:
        job["description"] = "\n\n".join(texts)
    posting = _text(detail.get("postingUrl"))
    apply_url = _text(detail.get("applyUrl"))
    if posting:
        job["job_url"] = posting
    elif apply_url:
        job["job_url"] = apply_url
    if apply_url:
        job["apply_url"] = apply_url
    elif posting:
        job["apply_url"] = posting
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

    def __init__(self, payload=None, status_code=200, text="",
                 content_type="application/json"):
        self.status_code = status_code
        self._payload = payload
        self.text = text if text else ("" if payload is None
                                       else json.dumps(payload, ensure_ascii=False))
        self.headers = {"content-type": content_type}

    def json(self):
        if self._payload is None:
            raise ValueError("no JSON body")
        return self._payload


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


def _request(method, url):
    """One honest request.  Raises Blocked (exit 2) or FetchError (exit 1)."""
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


def fetch_json(url):
    """GET one URL and decode JSON.  None means HTTP 404."""
    resp = _request("GET", url)
    if resp is None:
        return None
    try:
        return resp.json()
    except ValueError as exc:
        raise FetchError("answer from %s is not JSON (%s); starts: %r"
                         % (url, exc, (resp.text or "")[:120]))


# --------------------------------------------------------------------------- #
# 3. paging + detail loop
# --------------------------------------------------------------------------- #

def collect_list(company, max_pages=None, limit=None, db_conn=None):
    """Follow the pack's paging rule.  Returns (jobs, total, pages, complete)."""
    jobs = []
    offset = 0
    pages = 0
    total = None
    while True:
        if max_pages is not None and pages >= max_pages:
            break
        answer = fetch_json(LIST_URL.format(company=company, offset=offset))
        if answer is None:
            print("[list] company %r: HTTP 404 - no postings here, 0 jobs"
                  % company, flush=True)
            return jobs, total, pages, True
        content = answer.get("content") or []
        if total is None:
            total = answer.get("totalFound")
        pages += 1
        new = 0
        for record in content:
            job = parse_list_record(record, company)
            jobs.append(job)
            if db_conn is not None and not common.is_known(db_conn, SOURCE, job["job_id"]):
                new += 1
        print("[%d/%s] page %d: %d jobs, %d new (offset %d)"
              % (pages, _page_count(total), pages, len(content), new, offset),
              flush=True)
        offset += PAGE_SIZE
        if not content:
            break
        if isinstance(total, int) and offset >= total:
            break
    complete = (max_pages is None and limit is None
                and (not isinstance(total, int) or len(jobs) == total))
    if isinstance(total, int) and len(jobs) != total and limit is None:
        print("WARNING: collected %d jobs but the API states totalFound=%d for "
              "company %r" % (len(jobs), total, company), flush=True)
    return jobs, total, pages, complete


def _page_count(total):
    if isinstance(total, int) and total > 0:
        return str((total + PAGE_SIZE - 1) // PAGE_SIZE)
    return "?"


def fetch_details(jobs, company):
    total = len(jobs)
    new_count = 0
    with_desc = 0
    for index, job in enumerate(jobs, 1):
        job_id = job["job_id"].split(":")[-1]
        answer = fetch_json(DETAIL_URL.format(company=company, id=job_id))
        if answer is None:
            print("[%d/%d] %s: detail HTTP 404 (job may have closed), keeping "
                  "the stored values" % (index, total, job["job_id"]), flush=True)
        else:
            apply_detail(job, answer)
        if common.save_job(CONN, job):
            new_count += 1
        if job["description"] != common.UNK:
            with_desc += 1
        print("[%d/%d] %s: %s | %s" % (index, total, job["job_id"],
                                       job["salary"], len(job["description"])),
              flush=True)
    return new_count, with_desc


def mark_closed(conn, company, seen_ids):
    """Complete feed: jobs of this company that were not returned have closed."""
    columns = [row[1] for row in conn.execute("PRAGMA table_info(jobs)")]
    if "closed" not in columns:
        print("NOTE: the jobs table has no 'closed' column, so closed jobs are "
              "not marked", flush=True)
        return 0
    prefix = "smartrecruiters:%s:" % company
    rows = conn.execute("SELECT job_id FROM jobs WHERE source=?", (SOURCE,)).fetchall()
    stale = [row[0] for row in rows
             if row[0].startswith(prefix) and row[0] not in seen_ids]
    for job_id in stale:
        conn.execute("UPDATE jobs SET closed=1 WHERE source=? AND job_id=?",
                     (SOURCE, job_id))
    conn.commit()
    if stale:
        print("closed: %d job(s) of company %r were not in this complete run"
              % (len(stale), company), flush=True)
    return len(stale)


# --------------------------------------------------------------------------- #
# 4. command line
# --------------------------------------------------------------------------- #

def read_companies(path):
    """Read 'identifier' or 'identifier, Display Name' lines."""
    if not os.path.isfile(path):
        raise FetchError("companies file not found: %s (create it with one "
                         "'company' or 'company, Display Name' per line, or "
                         "pass --company)" % path)
    pairs = []
    with open(path, "r", encoding="utf-8-sig") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "," in line:
                company, name = line.split(",", 1)
            elif "\t" in line:
                company, name = line.split("\t", 1)
            else:
                company, name = line, line
            company = company.strip()
            name = name.strip()
            if not company:
                continue
            pairs.append((company, name or company))
    if not pairs:
        raise FetchError("companies file %s holds no company identifiers" % path)
    return pairs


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
        description="Collect every job from one SmartRecruiters employer.")
    parser.add_argument("--company", help="company identifier, case sensitive "
                                          "(e.g. Wise)")
    parser.add_argument("--slug", help="same as --company (SmartRecruiters "
                                       "calls it the company identifier)")
    parser.add_argument("--companies-file",
                        help="file with 'company' or 'company, Display Name' "
                             "lines (default: companies.txt next to this script)")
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
    if args.company or args.slug:
        company = args.company or args.slug
        pairs = [(company, company)]
        if os.path.isfile(COMPANIES_FILE):
            try:
                known = dict(read_companies(COMPANIES_FILE))
            except FetchError:
                known = {}
            if company in known:
                pairs = [(company, known[company])]
    elif args.companies_file:
        pairs = read_companies(args.companies_file)
    else:
        pairs = read_companies(COMPANIES_FILE)

    conn = common.init_db(DB_FILE)
    CONN = conn
    collected = new = with_desc = 0
    stated = 0
    try:
        for company, name in pairs:
            print("=== smartrecruiters company %r (display name %r) ==="
                  % (company, name), flush=True)
            jobs, total, pages, complete = collect_list(
                company, max_pages=args.pages, limit=args.limit, db_conn=conn)
            if args.limit is not None:
                jobs = jobs[:args.limit]
            if not jobs:
                print("no jobs for company %r" % company, flush=True)
                if complete:
                    mark_closed(conn, company, set())
                continue
            added, described = fetch_details(jobs, company)
            collected += len(jobs)
            new += added
            with_desc += described
            if isinstance(total, int):
                stated += total
            print("company %r: collected %d of %s (%d page(s))"
                  % (company, len(jobs), total if total is not None else "?",
                     pages), flush=True)
            if complete:
                mark_closed(conn, company, set(job["job_id"] for job in jobs))
    except BaseException:
        export_csv_now()          # the CSV is written after any early stop too
        raise
    export_csv_now()
    if args.limit is not None:
        print("SUMMARY source=%s jobs_collected=%d new=%d with_description=%d "
              "stated_total=%d (NOTE: --limit %d given, the run is partial)"
              % (SOURCE, collected, new, with_desc, stated, args.limit), flush=True)
    elif stated:
        print("SUMMARY source=%s jobs_collected=%d new=%d with_description=%d "
              "collected %d of %d" % (SOURCE, collected, new, with_desc,
                                      collected, stated), flush=True)
        if collected != stated:
            print("WARNING: collected %d jobs but the API states %d in total - "
                  "the run is incomplete" % (collected, stated), flush=True)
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

def _fake_get_factory(pages_by_offset, details=None, total=0, status=200):
    """Fake requests.get: canned list pages by offset, canned details by id."""
    state = {"calls": 0}

    def fake_get(url, headers=None, timeout=None, **kwargs):
        state["calls"] += 1
        if "/postings/" in url and url.count("/") > 5:
            job_id = url.rsplit("/", 1)[-1]
            if not details or job_id not in details:
                return FakeResponse(status_code=404, payload=None)
            return FakeResponse(details[job_id], status_code=status)
        query = parse_qs(urlsplit(url).query)
        offset = int((query.get("offset") or ["0"])[0])
        page = pages_by_offset.get(offset)
        if page is None:
            return FakeResponse({"offset": offset, "limit": PAGE_SIZE,
                                 "totalFound": total, "content": []})
        return FakeResponse(page)

    fake_get.state = state
    return fake_get


def _install(fake_get):
    real_get = requests.get
    requests.get = fake_get
    return real_get


def _restore(real_get):
    requests.get = real_get


def _fake_records(count, start=1):
    records = []
    for number in range(start, start + count):
        records.append({"id": "7440001594042%02d" % number,
                        "name": "Fake job %d" % number,
                        "uuid": "f18e99d1-6768-4074-9e23-d09741ccd1b6",
                        "jobAdId": "e6860489-9e0c-4628-ab7d-7ad69840c2fe",
                        "defaultJobAd": True, "refNumber": "R9946",
                        "company": {"identifier": "Wise", "name": "Wise"},
                        "releasedDate": "2026-11-03T14:52:33.620Z",
                        "location": {"city": "London", "country": "gb",
                                     "remote": False,
                                     "fullLocation": "London, , United Kingdom"},
                        "department": {},
                        "function": {"id": "engineering", "label": "Engineering"}})
    return records


def _fake_list_pages(counts, total):
    pages = {}
    start = 1
    for index, count in enumerate(counts):
        pages[index * PAGE_SIZE] = {"offset": index * PAGE_SIZE,
                                    "limit": PAGE_SIZE,
                                    "totalFound": total,
                                    "content": _fake_records(count, start)}
        start += count
    return pages


def run_demo():
    """Run the real pipeline against the pack samples; no internet, no real DB."""
    global DELAY, CONN, DB_FILE, CSV_FILE
    DELAY = 0
    pages = {0: {"offset": 0, "limit": PAGE_SIZE, "totalFound": 1,
                 "content": [SAMPLE_LIST]}}
    fake_get = _fake_get_factory(pages, {SAMPLE_LIST["id"]: SAMPLE_DETAIL}, 1)
    real = _install(fake_get)
    tmpdir = tempfile.mkdtemp(prefix="smartrecruiters_demo_")
    DB_FILE = os.path.join(tmpdir, "smartrecruiters.sqlite")
    CSV_FILE = os.path.join(tmpdir, "smartrecruiters_jobs.csv")
    CONN = None
    print("DEMO smartrecruiters.py - sample data only, no internet, nothing "
          "written to %s" % os.path.join(HERE, "smartrecruiters.sqlite"), flush=True)
    try:
        code = run(build_parser().parse_args(["--company", SAMPLE_COMPANY]))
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
                                         (row[9] or "").replace("\n", " / ")[:120]),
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
    check("%s: job_id has the smartrecruiters: prefix" % label,
          job["job_id"].startswith("smartrecruiters:"))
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
    job = apply_detail(parse_list_record(SAMPLE_LIST, SAMPLE_COMPANY), SAMPLE_DETAIL)
    check("real record: job_id", job["job_id"] == "smartrecruiters:Wise:744000159404203",
          job["job_id"])
    check("real record: title", job["title"] == "Senior Staff Software Engineer",
          job["title"])
    check("real record: company", job["company"] == "Wise", job["company"])
    check("real record: location drops the empty part and the country code",
          job["location"] == "Budapest, Hungary", job["location"])
    check("real record: salary",
          job["salary"] == "HUF 2,700,000 - 3,750,000 per month", job["salary"])
    check("real record: posted_date", job["posted_date"] == "2026-11-03",
          job["posted_date"])
    check("real record: closing_date is empty", job["closing_date"] == "",
          repr(job["closing_date"]))
    check("real record: job_url",
          job["job_url"] == ("https://jobs.smartrecruiters.com/Wise/"
                             "744000159404203-senior-staff-software-engineer"),
          job["job_url"])
    check("real record: apply_url",
          job["apply_url"] == ("https://jobs.smartrecruiters.com/Wise/"
                               "744000159404203-senior-staff-software-engineer"
                               "?oga=true"), job["apply_url"])
    check("real record: description joins the four sections",
          job["description"].startswith("Wise is a global technology company.")
          and "Mitigation Platform Squad" in job["description"]
          and "Experience with distributed systems" in job["description"]
          and "equal opportunities employer" in job["description"],
          job["description"][:120])
    check("real record: sections joined in the pack's order",
          job["description"].index("Mitigation Platform Squad")
          < job["description"].index("Experience with distributed systems")
          < job["description"].index("equal opportunities employer"))
    check("real record: description has no HTML left",
          "<" not in job["description"])
    check("real record: list items kept as line breaks",
          "\nExperience with distributed systems" in job["description"])
    check("real record: an empty department object does not break the parser",
          "department" in json.loads(job["raw_record"]))
    _contract_checks(job, "real record")

    # the pack's messy cases with the pack's expected answers
    london = dict(SAMPLE_LIST)
    london["location"] = {"city": "London", "country": "gb",
                          "fullLocation": "London, , United Kingdom"}
    check("messy: 'London, , United Kingdom' becomes 'London, United Kingdom'",
          parse_list_record(london, SAMPLE_COMPANY)["location"]
          == "London, United Kingdom")
    no_loc = dict(SAMPLE_LIST)
    no_loc["location"] = {}
    check("messy: a missing fullLocation gives _unknown_",
          parse_list_record(no_loc, SAMPLE_COMPANY)["location"] == common.UNK)
    no_comp = dict(SAMPLE_DETAIL)
    del no_comp["compensation"]
    check("messy: no compensation key gives salary _unknown_",
          format_compensation(no_comp.get("compensation")) == common.UNK)
    check("messy: GBP YEARLY compensation",
          format_compensation({"min": 30000, "max": 35000, "currency": "GBP",
                               "period": "YEARLY"})
          == "GBP 30,000 - 35,000 per year",
          format_compensation({"min": 30000, "max": 35000, "currency": "GBP",
                               "period": "YEARLY"}))
    check("messy: a missing compensation value gives _unknown_",
          format_compensation(None) == common.UNK
          and format_compensation({}) == common.UNK)


def test_edge_cases():
    remote = dict(SAMPLE_LIST)
    remote["location"] = {"city": "London", "country": "gb", "remote": True,
                          "fullLocation": "London, , United Kingdom"}
    check("edge: remote appends '; Remote'",
          parse_list_record(remote, SAMPLE_COMPANY)["location"]
          == "London, United Kingdom; Remote",
          parse_list_record(remote, SAMPLE_COMPANY)["location"])
    escaped = dict(SAMPLE_DETAIL)
    escaped["jobAd"] = {"sections": {"jobDescription": {
        "title": "Job Description", "text": "&lt;p&gt;Escaped &amp; more&lt;/p&gt;"}}}
    check("edge: escaped HTML in a section is decoded once and stripped",
          section_texts(escaped) == ["Escaped & more"], str(section_texts(escaped)))
    empty_sections = dict(SAMPLE_DETAIL)
    empty_sections["jobAd"] = {"sections": {}}
    check("edge: no sections leaves the description _unknown_",
          section_texts(empty_sections) == [])
    no_date = dict(SAMPLE_LIST)
    del no_date["releasedDate"]
    check("edge: a missing releasedDate gives ''",
          parse_list_record(no_date, SAMPLE_COMPANY)["posted_date"] == "")
    bad_date = dict(SAMPLE_LIST)
    bad_date["releasedDate"] = "03/11/2026"
    check("edge: a date with no year gives '' not a guess",
          parse_list_record(bad_date, SAMPLE_COMPANY)["posted_date"] == "")
    no_name = dict(SAMPLE_LIST)
    no_name["name"] = "   "
    check("edge: an empty name becomes _unknown_",
          parse_list_record(no_name, SAMPLE_COMPANY)["title"] == common.UNK)
    no_company = dict(SAMPLE_LIST)
    no_company["company"] = {}
    check("edge: an empty company block falls back to the identifier",
          parse_list_record(no_company, SAMPLE_COMPANY)["company"] == "Wise")
    no_id = dict(SAMPLE_LIST)
    del no_id["id"]
    try:
        parse_list_record(no_id, SAMPLE_COMPANY)
        raised = False
    except ValueError as exc:
        raised = "id" in str(exc)
    check("edge: a record without an id fails loudly", raised)
    # salary edge cases
    check("edge: min == max gives one figure",
          format_compensation({"min": 30000, "max": 30000, "currency": "GBP",
                               "period": "YEARLY"}) == "GBP 30,000 per year")
    check("edge: only a minimum is shown",
          format_compensation({"min": 30000, "currency": "GBP",
                               "period": "YEARLY"}) == "GBP 30,000 per year")
    check("edge: an unknown period is lower-cased",
          format_compensation({"min": 1, "max": 2, "currency": "GBP",
                               "period": "FORTNIGHTLY"})
          == "GBP 1 - 2 per fortnightly")
    check("edge: a missing currency is left out",
          format_compensation({"min": 1, "max": 2, "period": "HOURLY"})
          == "1 - 2 per hour")
    check("edge: a missing period is left out",
          format_compensation({"min": 1, "max": 2, "currency": "GBP"})
          == "GBP 1 - 2")
    check("edge: fractional amounts keep two decimals",
          format_compensation({"min": 5750, "max": 7083.33, "currency": "EUR",
                               "period": "MONTHLY"})
          == "EUR 5,750 - 7,083.33 per month")
    try:
        apply_detail(parse_list_record(SAMPLE_LIST, SAMPLE_COMPANY), "not a dict")
        raised = False
    except ValueError:
        raised = True
    check("edge: a detail answer that is not an object fails loudly", raised)


def test_paging_fake():
    pages = _fake_list_pages([100, 100, 50], 250)
    fake_get = _fake_get_factory(pages, {}, 250)
    real = _install(fake_get)
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, total, page_count, complete = collect_list(SAMPLE_COMPANY)
    finally:
        _restore(real)
    out = buffer.getvalue()
    check("paging: three pages read", page_count == 3, str(page_count))
    check("paging: 250 jobs collected", len(jobs) == 250, str(len(jobs)))
    check("paging: totalFound is 250", total == 250, str(total))
    check("paging: every page visited", fake_get.state["calls"] == 3,
          str(fake_get.state["calls"]))
    check("paging: no warning when collected == totalFound", "WARNING" not in out, out)
    check("paging: complete flag set", complete is True)

    pages = _fake_list_pages([100, 100, 50], 260)
    fake_get = _fake_get_factory(pages, {}, 260)
    real = _install(fake_get)
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, total, page_count, complete = collect_list(SAMPLE_COMPANY)
    finally:
        _restore(real)
    out = buffer.getvalue()
    check("paging: 250 jobs collected when the API states 260", len(jobs) == 250)
    check("paging: WARNING printed when collected != totalFound",
          "WARNING" in out and "totalFound=260" in out, out)
    check("paging: complete flag not set", complete is False)

    pages = _fake_list_pages([100, 100, 50], 250)
    fake_get = _fake_get_factory(pages, {}, 250)
    real = _install(fake_get)
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, total, page_count, complete = collect_list(
                SAMPLE_COMPANY, max_pages=2)
    finally:
        _restore(real)
    check("paging: --pages 2 stops after 2 pages",
          page_count == 2 and len(jobs) == 200, "%s/%s" % (page_count, len(jobs)))
    check("paging: --pages 2 made 2 requests", fake_get.state["calls"] == 2)
    check("paging: --pages 2 is not complete", complete is False)

    # an empty page stops the paging even when the offset is below totalFound
    pages = _fake_list_pages([100], 250)
    fake_get = _fake_get_factory(pages, {}, 250)
    real = _install(fake_get)
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, total, page_count, complete = collect_list(SAMPLE_COMPANY)
    finally:
        _restore(real)
    check("paging: an empty page stops the loop",
          page_count == 2 and len(jobs) == 100, "%s/%s" % (page_count, len(jobs)))
    check("paging: an empty page after a short page warns",
          "WARNING" in buffer.getvalue())


def test_block_stops_run():
    global CONN, DB_FILE, CSV_FILE
    tmpdir = tempfile.mkdtemp(prefix="smartrecruiters_selftest_")
    DB_FILE = os.path.join(tmpdir, "smartrecruiters.sqlite")
    CSV_FILE = os.path.join(tmpdir, "smartrecruiters_jobs.csv")

    def always_403(url, headers=None, timeout=None, **kwargs):
        always_403.calls += 1
        return FakeResponse(status_code=403, payload=None, text="Forbidden",
                            content_type="text/plain")
    always_403.calls = 0
    real = _install(always_403)
    try:
        code = main(["--company", SAMPLE_COMPANY])
    finally:
        _restore(real)
    check("block: HTTP 403 exits with code 2", code == 2, str(code))
    check("block: exactly one request, no retry", always_403.calls == 1,
          str(always_403.calls))
    check("block: CSV still written after the early stop", os.path.isfile(CSV_FILE))

    def always_429(url, headers=None, timeout=None, **kwargs):
        always_429.calls += 1
        return FakeResponse(status_code=429, payload=None, text="slow down",
                            content_type="text/plain")
    always_429.calls = 0
    real = _install(always_429)
    try:
        code = main(["--company", SAMPLE_COMPANY])
    finally:
        _restore(real)
    check("block: HTTP 429 exits with code 2 with no retry",
          code == 2 and always_429.calls == 1, "%s/%s" % (code, always_429.calls))

    def verification(url, headers=None, timeout=None, **kwargs):
        verification.calls += 1
        return FakeResponse(status_code=200, payload=None,
                            text="<html><title>Just a moment...</title>"
                                 "<body>Checking your browser</body></html>",
                            content_type="text/html")
    verification.calls = 0
    real = _install(verification)
    try:
        code = main(["--company", SAMPLE_COMPANY])
    finally:
        _restore(real)
    check("block: a 'Just a moment' page exits with code 2", code == 2, str(code))
    check("block: the verification page is not retried", verification.calls == 1,
          str(verification.calls))

    def http_500(url, headers=None, timeout=None, **kwargs):
        http_500.calls += 1
        return FakeResponse(status_code=500, payload=None, text="boom",
                            content_type="text/plain")
    http_500.calls = 0
    real = _install(http_500)
    try:
        code = main(["--company", SAMPLE_COMPANY])
    finally:
        _restore(real)
    check("error: HTTP 500 exits with code 1, not 2", code == 1, str(code))

    empty = _fake_get_factory({0: {"offset": 0, "limit": PAGE_SIZE,
                                   "totalFound": 0, "content": []}}, {}, 0)
    real = _install(empty)
    try:
        code = main(["--company", "NoSuchCompany"])
    finally:
        _restore(real)
    check("empty feed: an unknown company is not an error", code == 0, str(code))


def test_database():
    tmpdir = tempfile.mkdtemp(prefix="smartrecruiters_db_")
    path = os.path.join(tmpdir, "smartrecruiters.sqlite")
    csv_path = os.path.join(tmpdir, "smartrecruiters_jobs.csv")
    conn = common.init_db(path)
    job = apply_detail(parse_list_record(SAMPLE_LIST, SAMPLE_COMPANY), SAMPLE_DETAIL)
    check("db: first save is new", common.save_job(conn, job) is True)
    again = dict(job)
    again["description"] = common.UNK
    again["salary"] = common.UNK
    again["job_url"] = common.UNK
    check("db: second save is not new", common.save_job(conn, again) is False)
    rows = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    check("db: saving the same job twice leaves one row", rows == 1, str(rows))
    stored = conn.execute("SELECT description, salary, job_url FROM jobs").fetchone()
    check("db: a re-run does not wipe the description with _unknown_",
          stored[0] == job["description"])
    check("db: a re-run does not wipe the salary with _unknown_",
          stored[1] == job["salary"])
    check("db: a re-run does not wipe the url with _unknown_",
          stored[2] == job["job_url"])
    count = common.export_csv(conn, SOURCE, csv_path)
    with open(csv_path, "r", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    check("db: CSV has the right columns", rows[0] == common.CSV_COLUMNS,
          str(rows[0]))
    check("db: CSV row count matches the jobs", count == 1 and len(rows) == 2,
          "%s/%s" % (count, len(rows)))
    other = parse_list_record(_fake_records(1)[0], SAMPLE_COMPANY)
    common.save_job(conn, other)
    mark_closed(conn, SAMPLE_COMPANY, set([job["job_id"]]))
    closed = conn.execute("SELECT job_id FROM jobs WHERE closed=1").fetchall()
    check("db: a job missing from a complete run is marked closed",
          [row[0] for row in closed] == ["smartrecruiters:Wise:744000159404201"],
          str([row[0] for row in closed]))
    check("db: closed marking only touches this company",
          conn.execute("SELECT COUNT(*) FROM jobs WHERE closed=1 AND source=?",
                       (SOURCE,)).fetchone()[0] == 1)


def test_honesty():
    check("honesty: the User-Agent is the honest one",
          HEADERS["User-Agent"] == "PersonalJobFinder/1.0 (personal use)",
          HEADERS.get("User-Agent"))
    check("honesty: no fake browser headers",
          set(HEADERS.keys()) == {"User-Agent", "Accept"}, str(sorted(HEADERS.keys())))
    check("honesty: the minimum delay is 0.5 s", MIN_DELAY == 0.5, str(MIN_DELAY))
    check("honesty: the timeout is 30 s", TIMEOUT == 30, str(TIMEOUT))
    check("honesty: --delay below the minimum is refused",
          main(["--delay", "0.2"]) == 1)
    parser = build_parser()
    check("honesty: the CLI exposes every documented flag",
          all(flag in parser.format_help() for flag in
              ("--company", "--slug", "--companies-file", "--limit", "--pages",
               "--delay", "--demo", "--selftest")))
    check("honesty: --slug works as an alias of --company",
          parser.parse_args(["--slug", "Wise"]).slug == "Wise")


def run_selftest():
    global DELAY
    DELAY = 0
    print("SELFTEST smartrecruiters.py (source smartrecruiters, pack R02)",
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
