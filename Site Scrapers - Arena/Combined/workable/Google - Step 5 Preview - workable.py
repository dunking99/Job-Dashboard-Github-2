#!/usr/bin/env python3
"""workable.py - collect every job from ONE Workable employer feed.

Source pack: R01 (captured live 2026-11-03 against employer `starling-bank`).

Access (from the pack, nothing guessed):
  LIST   POST https://apply.workable.com/api/v3/accounts/{slug}/jobs
         JSON body {"query":"","location":[],"department":[],"worktype":[],"remote":[]}
         answer keys: results (10 per page), total, nextPage (absent on last page)
  PAGE   same body plus "token": "<nextPage>" until nextPage is missing
  DETAIL GET  https://apply.workable.com/api/v2/accounts/{slug}/jobs/{shortcode}
         extra keys: description, requirements, benefits (all HTML)
  Human page (HTTP 200): https://apply.workable.com/{slug}/j/{shortcode}/

Complete feed: one run returns an employer's whole current list.  A job that is
missing from a later full run has closed.  Nothing is closed after a partial
or failed run.

Politeness (pack + rules): honest User-Agent only, minimum 0.5 s between calls
(--delay may never go below it), 30 s timeout, no CAPTCHA solving, no proxies,
no fake browser headers.  HTTP 403/429/503 or a verification page stops the run
with exit code 2 and no retry.

Run:  python workable.py [--slug S] [--companies-file F] [--limit N]
      [--pages N] [--delay S] [--demo] [--selftest]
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

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common          # noqa: E402  (provides init_db, save_job, is_known, clean,
                       #  money, export_csv, UNK, CSV_COLUMNS)
import requests        # noqa: E402

SOURCE = "workable"
USER_AGENT = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 0.5
TIMEOUT = 30
BASE = "https://apply.workable.com"
LIST_URL = BASE + "/api/v3/accounts/{slug}/jobs"
DETAIL_URL = BASE + "/api/v2/accounts/{slug}/jobs/{shortcode}"
JOB_URL = BASE + "/{slug}/j/{shortcode}/"
HEADERS = {"User-Agent": USER_AGENT, "Accept": "application/json",
           "Content-Type": "application/json"}
LIST_BODY = {"query": "", "location": [], "department": [], "worktype": [],
             "remote": []}
PAGE_SIZE = 10

HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "workable.sqlite")
CSV_FILE = os.path.join(HERE, "workable_jobs.csv")
COMPANIES_FILE = os.path.join(HERE, "companies.txt")

DELAY = MIN_DELAY
CONN = None
CHECKS = 0

# --------------------------------------------------------------------------- #
# sample records copied from pack R01 (used by --selftest and --demo only)
# --------------------------------------------------------------------------- #

SAMPLE_LIST_REAL = {
    "id": 6037118, "shortcode": "A57043FDA8",
    "title": "Junior Technical Project Manager - Engine by Starling",
    "remote": False,
    "location": {"city": "London", "country": "United Kingdom",
                 "countryCode": "GB", "region": "England"},
    "locations": [{"city": "London", "country": "United Kingdom",
                   "countryCode": "GB", "hidden": False, "region": "England"}],
    "state": "published", "isInternal": False, "code": "IC3",
    "published": "2026-11-03T00:00:00.000Z", "type": "full", "language": "en",
    "department": ["Engine by Starling", "Technology"],
    "accountUid": "e38f5710-8c23-45fa-b817-25db4de2b59a",
    "approvalStatus": "approved", "workplace": "hybrid"}

SAMPLE_LIST_MESSY = {
    "id": 6240364, "shortcode": "EB69241DF2",
    "title": "Red Team Operator (Cyber Resilience)", "remote": False,
    "location": {"city": "London", "country": "United Kingdom",
                 "countryCode": "GB", "region": "England"},
    "locations": [
        {"city": "London", "country": "United Kingdom", "countryCode": "GB",
         "hidden": False, "region": "England"},
        {"city": "Manchester", "country": "United Kingdom", "countryCode": "GB",
         "hidden": False, "region": "England"},
        {"city": "Cardiff", "country": "United Kingdom", "countryCode": "GB",
         "hidden": False, "region": "Wales"},
        {"city": "Southampton", "country": "United Kingdom", "countryCode": "GB",
         "hidden": False, "region": "England"},
        {"city": "Dublin", "country": "Ireland", "countryCode": "IE",
         "hidden": False, "region": "County Dublin"}],
    "state": "published", "isInternal": False, "code": "IC4",
    "published": "2026-11-02T00:00:00.000Z", "type": "full", "language": "en",
    "department": ["Technology", "Technology Risk & Controls"],
    "accountUid": "e38f5710-8c23-45fa-b817-25db4de2b59a",
    "approvalStatus": "approved", "workplace": "hybrid"}

SAMPLE_DETAIL = {
    "shortcode": "A57043FDA8",
    "title": "Junior Technical Project Manager - Engine by Starling",
    "description": ("<p>At Engine by Starling, we are on a mission to find and "
                    "work with leading banks all around the world who have the "
                    "ambition to build rapid growth businesses, on our "
                    "technology.&nbsp;</p><p>Engine is ..."),
    "requirements": ("<p><strong>Ideally you will have:</strong></p><ul><li>"
                     "End-to-end Project or Programme Management experience, "
                     "ideally within a technology or financial services "
                     "environment.</li><li>Proven experience wo..."),
    "benefits": ("<ul><li>33 days holiday (including public holidays, which you "
                 "can take when it works best for you)</li><li>An extra "
                 "day\u2019s holiday for your birthday</li><li>Annual leave is "
                 "increased with length of ser...")}

SAMPLE_SLUG = "starling-bank"
SAMPLE_COMPANY = "Starling Bank"


# --------------------------------------------------------------------------- #
# 1. pure parsers (text/dict in, job dict out; no network)
# --------------------------------------------------------------------------- #

def _text(value):
    if value is None:
        return ""
    return str(value).strip()


def iso10(value):
    """First 10 characters of an ISO timestamp, or '' when it is not ISO.

    Never guesses a year: a value that is not YYYY-MM-DD... becomes ''.
    """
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


def _place_from(location):
    """'city, country' with empty parts skipped (pack R01 field map)."""
    if not isinstance(location, dict):
        return ""
    parts = [p for p in (_text(location.get("city")), _text(location.get("country"))) if p]
    return ", ".join(parts)


def format_locations(record):
    places = []
    locations = record.get("locations")
    if isinstance(locations, list) and locations:
        for location in locations:
            place = _place_from(location)
            if place and place not in places:
                places.append(place)
    if not places:
        place = _place_from(record.get("location"))
        if place:
            places.append(place)
    if record.get("remote") is True and "Remote" not in places:
        places.append("Remote")
    if not places:
        return common.UNK
    return "; ".join(places)


def parse_list_record(record, slug, company):
    """One record from the v3 list answer -> contract job dict."""
    if not isinstance(record, dict):
        raise ValueError("workable list record is not a JSON object: %r" % (record,))
    slug = _text(slug)
    if not slug:
        raise ValueError("workable: an employer slug is required to build job ids")
    shortcode = _text(record.get("shortcode"))
    if not shortcode:
        raise ValueError("workable list record has no shortcode: %s"
                         % json.dumps(record, ensure_ascii=False)[:200])
    url = JOB_URL.format(slug=slug, shortcode=shortcode)
    return {
        "job_id": "workable:%s:%s" % (slug, shortcode),
        "source": SOURCE,
        "title": _text(record.get("title")) or common.UNK,
        "company": _text(company) or slug,
        "location": format_locations(record),
        "salary": common.UNK,                 # not in the API (pack R01)
        "description": common.UNK,            # filled by the detail call
        "posted_date": iso10(record.get("published")),
        "closing_date": "",                   # not in the API (pack R01)
        "job_url": url,
        "apply_url": url,
        "raw_record": json.dumps(record, ensure_ascii=False),
    }


def parse_list_answer(answer, slug, company):
    """A whole v3 list page -> list of job dicts (may be empty)."""
    if not isinstance(answer, dict):
        raise ValueError("workable list answer is not a JSON object: %r" % (answer,))
    jobs = []
    for record in answer.get("results") or []:
        jobs.append(parse_list_record(record, slug, company))
    return jobs


def detail_text(detail):
    """description + requirements + benefits, HTML stripped (pack R01)."""
    if not isinstance(detail, dict):
        raise ValueError("workable detail answer is not a JSON object: %r" % (detail,))
    parts = []
    for key in ("description", "requirements", "benefits"):
        chunk = common.clean(detail.get(key))
        if chunk:
            parts.append(chunk)
    return "\n\n".join(parts)


def apply_detail(job, detail):
    """Fill the description from the v2 detail answer.  Never blanks it."""
    text = detail_text(detail)
    if text:
        job["description"] = text
    return job


def shortcode_of(job):
    return job["job_id"].split(":")[-1]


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


def _request(method, url, json_body=None):
    """One honest request.  Raises Blocked (exit 2) or FetchError (exit 1)."""
    _sleep()
    try:
        if method == "POST":
            resp = requests.post(url, headers=HEADERS, json=json_body, timeout=TIMEOUT)
        else:
            resp = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise FetchError("network error on %s %s: %s" % (method, url, exc))
    if CONN is not None:
        try:
            common.log_api_call(CONN, SOURCE, method, url, resp.status_code, "")
        except Exception:                                   # pragma: no cover
            pass
    if resp.status_code in (403, 429, 503):
        raise Blocked("stopped: %s %s returned HTTP %s. Not retrying, not "
                      "working around it." % (method, url, resp.status_code),
                      resp.status_code)
    if _looks_like_verification(resp):
        raise Blocked("stopped: %s %s returned a verification / bot-check page. "
                      "Not retrying, not working around it." % (method, url),
                      resp.status_code)
    if resp.status_code == 404:
        return None
    if resp.status_code >= 400:
        raise FetchError("%s %s returned HTTP %s" % (method, url, resp.status_code))
    return resp


def fetch_json(url, method="GET", json_body=None):
    """GET/POST one URL and decode JSON.  None means HTTP 404."""
    resp = _request(method, url, json_body)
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

def collect_list(slug, company, max_pages=None, limit=None, db_conn=None):
    """Follow the pack's paging rule.  Returns (jobs, total, pages, complete)."""
    jobs = []
    token = None
    pages = 0
    total = None
    while True:
        if max_pages is not None and pages >= max_pages:
            break
        body = dict(LIST_BODY)
        if token:
            body["token"] = token
        answer = fetch_json(LIST_URL.format(slug=slug), "POST", body)
        if answer is None:
            print("[list] slug %r: HTTP 404 - this employer has no feed here, "
                  "0 jobs" % slug, flush=True)
            return jobs, total, pages, True
        results = answer.get("results") or []
        if total is None:
            total = answer.get("total")
        pages += 1
        new = 0
        for record in results:
            job = parse_list_record(record, slug, company)
            jobs.append(job)
            if db_conn is not None and not common.is_known(db_conn, SOURCE, job["job_id"]):
                new += 1
        pages_total = "?"
        if isinstance(total, int) and total > 0:
            pages_total = str((total + PAGE_SIZE - 1) // PAGE_SIZE)
        print("[%d/%s] page %d: %d jobs, %d new" % (pages, pages_total, pages,
                                                    len(results), new), flush=True)
        token = answer.get("nextPage")
        if not token or not results:
            break
    complete = (max_pages is None and limit is None
                and (not isinstance(total, int) or len(jobs) == total))
    if isinstance(total, int) and len(jobs) != total and limit is None:
        print("WARNING: collected %d jobs but the feed states total=%d for slug %r"
              % (len(jobs), total, slug), flush=True)
    return jobs, total, pages, complete


def fetch_details(jobs, slug):
    """Fetch the description of every job and store the row."""
    total = len(jobs)
    new_count = 0
    with_desc = 0
    for index, job in enumerate(jobs, 1):
        answer = fetch_json(DETAIL_URL.format(slug=slug,
                                              shortcode=shortcode_of(job)), "GET")
        if answer is None:
            print("[%d/%d] %s: detail HTTP 404 (job may have closed), keeping "
                  "the stored description" % (index, total, job["job_id"]),
                  flush=True)
        else:
            apply_detail(job, answer)
        if common.save_job(CONN, job):
            new_count += 1
        if job["description"] != common.UNK:
            with_desc += 1
        print("[%d/%d] %s: description %d chars"
              % (index, total, job["job_id"], len(job["description"])), flush=True)
    return new_count, with_desc


def mark_closed(conn, slug, seen_ids):
    """Complete feed: jobs of this slug that were not returned have closed."""
    columns = [row[1] for row in conn.execute("PRAGMA table_info(jobs)")]
    if "closed" not in columns:
        print("NOTE: the jobs table has no 'closed' column, so closed jobs are "
              "not marked", flush=True)
        return 0
    prefix = "workable:%s:" % slug
    rows = conn.execute("SELECT job_id FROM jobs WHERE source=?", (SOURCE,)).fetchall()
    stale = [row[0] for row in rows if row[0].startswith(prefix) and row[0] not in seen_ids]
    for job_id in stale:
        conn.execute("UPDATE jobs SET closed=1 WHERE source=? AND job_id=?",
                     (SOURCE, job_id))
    conn.commit()
    if stale:
        print("closed: %d job(s) of slug %r were not in this complete run"
              % (len(stale), slug), flush=True)
    return len(stale)


# --------------------------------------------------------------------------- #
# 4. command line
# --------------------------------------------------------------------------- #

def read_companies(path):
    """Read slug -> display name lines.  'slug' alone means name = slug."""
    if not os.path.isfile(path):
        raise FetchError("companies file not found: %s (create it with one "
                         "'slug' or 'slug, Display Name' per line, or pass "
                         "--slug)" % path)
    pairs = []
    with open(path, "r", encoding="utf-8-sig") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "," in line:
                slug, name = line.split(",", 1)
            elif "\t" in line:
                slug, name = line.split("\t", 1)
            else:
                slug, name = line, line
            slug = slug.strip()
            name = name.strip()
            if not slug:
                continue
            pairs.append((slug, name or slug))
    if not pairs:
        raise FetchError("companies file %s holds no slugs" % path)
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
    parser = argparse.ArgumentParser(description="Collect every job from one "
                                                 "Workable employer feed.")
    parser.add_argument("--slug", help="one employer slug, e.g. starling-bank")
    parser.add_argument("--companies-file",
                        help="file with 'slug' or 'slug, Display Name' lines "
                             "(default: companies.txt next to this script)")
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
    if args.slug:
        pairs = [(args.slug, args.slug)]
        known = {}
        if os.path.isfile(COMPANIES_FILE):
            try:
                known = dict(read_companies(COMPANIES_FILE))
            except FetchError:
                known = {}
        if args.slug in known:
            pairs = [(args.slug, known[args.slug])]
    elif args.companies_file:
        pairs = read_companies(args.companies_file)
    else:
        pairs = read_companies(COMPANIES_FILE)

    conn = common.init_db(DB_FILE)
    CONN = conn
    collected = new = with_desc = 0
    stated = 0
    try:
        for slug, name in pairs:
            print("=== workable slug %r (company %r) ===" % (slug, name), flush=True)
            jobs, total, pages, complete = collect_list(
                slug, name, max_pages=args.pages, limit=args.limit, db_conn=conn)
            if args.limit is not None:
                jobs = jobs[:args.limit]
            if not jobs:
                print("no jobs for slug %r" % slug, flush=True)
                if complete:
                    mark_closed(conn, slug, set())
                continue
            added, described = fetch_details(jobs, slug)
            collected += len(jobs)
            new += added
            with_desc += described
            if isinstance(total, int):
                stated += total
            print("slug %r: collected %d of %s (%d page(s))"
                  % (slug, len(jobs), total if total is not None else "?",
                     pages), flush=True)
            if complete:
                mark_closed(conn, slug, set(job["job_id"] for job in jobs))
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
            print("WARNING: collected %d jobs but the feeds state %d in total - "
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

def _fake_post_factory(pages, total):
    """Fake requests.post returning canned list pages in order."""
    state = {"calls": 0}

    def fake_post(url, headers=None, json=None, timeout=None, **kwargs):
        state["calls"] += 1
        index = state["calls"] - 1
        if index >= len(pages):
            return FakeResponse({"results": [], "total": total})
        return FakeResponse(pages[index])

    fake_post.state = state
    return fake_post


def _fake_get_factory(details, status=200):
    """Fake requests.get returning canned detail answers by shortcode."""
    state = {"calls": 0}

    def fake_get(url, headers=None, timeout=None, **kwargs):
        state["calls"] += 1
        shortcode = url.rsplit("/", 1)[-1]
        if shortcode not in details:
            return FakeResponse(status_code=404, payload=None)
        return FakeResponse(details[shortcode], status_code=status)

    fake_get.state = state
    return fake_get


def _install(fake_post, fake_get):
    real_post, real_get = requests.post, requests.get
    requests.post, requests.get = fake_post, fake_get
    return real_post, real_get


def _restore(real):
    requests.post, requests.get = real


def _fake_pages(counts, total, token_prefix="tok"):
    """Build canned list pages: counts = [10, 10, 5]."""
    pages = []
    for index, count in enumerate(counts):
        results = []
        for offset in range(count):
            number = index * 100 + offset + 1
            results.append({"id": 6000000 + number,
                            "shortcode": "FAKE%05d" % number,
                            "title": "Fake job %d" % number,
                            "remote": False,
                            "location": {"city": "London",
                                         "country": "United Kingdom"},
                            "locations": [{"city": "London",
                                           "country": "United Kingdom"}],
                            "published": "2026-11-0%dT00:00:00.000Z"
                                         % (1 + number % 9)})
        page = {"results": results, "total": total}
        if index < len(counts) - 1:
            page["nextPage"] = "%s%d" % (token_prefix, index + 1)
        pages.append(page)
    return pages


def run_demo():
    """Run the real pipeline against the pack samples; no internet, no real DB."""
    global DELAY, CONN, DB_FILE, CSV_FILE
    DELAY = 0
    pages = [{"results": [SAMPLE_LIST_REAL, SAMPLE_LIST_MESSY],
              "total": 2}]
    details = {SAMPLE_LIST_REAL["shortcode"]: SAMPLE_DETAIL,
               SAMPLE_LIST_MESSY["shortcode"]: dict(SAMPLE_DETAIL)}
    fake_post = _fake_post_factory(pages, 2)
    fake_get = _fake_get_factory(details)
    real = _install(fake_post, fake_get)
    tmpdir = tempfile.mkdtemp(prefix="workable_demo_")
    DB_FILE = os.path.join(tmpdir, "workable.sqlite")
    CSV_FILE = os.path.join(tmpdir, "workable_jobs.csv")
    CONN = None
    print("DEMO workable.py - sample data only, no internet, nothing written to "
          "%s" % os.path.join(HERE, "workable.sqlite"), flush=True)
    try:
        code = run(build_parser().parse_args(["--slug", SAMPLE_SLUG]))
    finally:
        _restore(real)
    rows = CONN.execute("SELECT job_id, title, company, location, salary, "
                        "posted_date, closing_date, description FROM jobs "
                        "ORDER BY job_id").fetchall()
    for row in rows:
        print("ROW %s | %s | %s | %s | %s | posted %s | closes %s | desc %d chars"
              % (row[0], row[1], row[2], row[3], row[4], row[5] or "-",
                 row[6] or "-", len(row[7] or "")), flush=True)
    print("DEMO finished with exit code %d; rows above are the rows it would "
          "save" % code, flush=True)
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
          set(job.keys()) == set(common.CSV_COLUMNS),
          "keys=%s" % sorted(job.keys()))
    check("%s: no None values" % label, all(v is not None for v in job.values()))
    check("%s: source is %s" % (label, SOURCE), job["source"] == SOURCE)
    check("%s: job_id has the workable: prefix" % label,
          job["job_id"].startswith("workable:"))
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
    job = parse_list_record(SAMPLE_LIST_REAL, SAMPLE_SLUG, SAMPLE_COMPANY)
    check("real record: job_id", job["job_id"] == "workable:starling-bank:A57043FDA8",
          job["job_id"])
    check("real record: title",
          job["title"] == "Junior Technical Project Manager - Engine by Starling",
          job["title"])
    check("real record: company", job["company"] == "Starling Bank", job["company"])
    check("real record: location", job["location"] == "London, United Kingdom",
          job["location"])
    check("real record: salary", job["salary"] == "_unknown_", job["salary"])
    check("real record: posted_date", job["posted_date"] == "2026-11-03",
          job["posted_date"])
    check("real record: closing_date is empty", job["closing_date"] == "",
          repr(job["closing_date"]))
    check("real record: job_url",
          job["job_url"] == "https://apply.workable.com/starling-bank/j/A57043FDA8/",
          job["job_url"])
    check("real record: apply_url equals job_url",
          job["apply_url"] == job["job_url"])
    _contract_checks(job, "real record")

    messy = parse_list_record(SAMPLE_LIST_MESSY, SAMPLE_SLUG, SAMPLE_COMPANY)
    check("messy record: five places joined with '; '",
          messy["location"] == ("London, United Kingdom; Manchester, United "
                                "Kingdom; Cardiff, United Kingdom; Southampton, "
                                "United Kingdom; Dublin, Ireland"),
          messy["location"])
    check("messy record: posted_date", messy["posted_date"] == "2026-11-02",
          messy["posted_date"])
    _contract_checks(messy, "messy record")

    detailed = apply_detail(parse_list_record(SAMPLE_LIST_REAL, SAMPLE_SLUG,
                                              SAMPLE_COMPANY), SAMPLE_DETAIL)
    check("detail: description starts with the description field",
          detailed["description"].startswith("At Engine by Starling"),
          detailed["description"][:60])
    check("detail: requirements are appended",
          "Ideally you will have:" in detailed["description"])
    check("detail: benefits are appended", "33 days holiday" in detailed["description"])
    check("detail: no HTML tags left", "<" not in detailed["description"])
    check("detail: salary stays _unknown_", detailed["salary"] == "_unknown_")
    check("detail: list items kept as line breaks",
          "\nEnd-to-end Project" in detailed["description"],
          repr(detailed["description"][:400]))
    check("detail: title still the list title",
          detailed["title"] == "Junior Technical Project Manager - Engine by Starling")


def test_edge_cases():
    # empty salary: workable never has one
    job = parse_list_record(SAMPLE_LIST_REAL, SAMPLE_SLUG, SAMPLE_COMPANY)
    check("edge: salary is _unknown_ for every job", job["salary"] == common.UNK)
    # duplicate locations
    dup = dict(SAMPLE_LIST_REAL)
    dup["locations"] = [{"city": "London", "country": "United Kingdom"},
                        {"city": "London", "country": "United Kingdom"}]
    check("edge: duplicate locations collapse to one",
          parse_list_record(dup, SAMPLE_SLUG, SAMPLE_COMPANY)["location"]
          == "London, United Kingdom")
    # escaped HTML in the description: unescape once, then strip the tags
    escaped = {"description": "&lt;p&gt;Escaped &amp; entity&lt;/p&gt;"}
    text = detail_text(escaped)
    check("edge: escaped HTML is unescaped and stripped",
          text == "Escaped & entity", repr(text))
    check("edge: double-escaped HTML is decoded only once",
          detail_text({"description": "&amp;amp;lt;p&amp;amp;gt;"})
          == "&amp;lt;p&amp;gt;")
    # a date with no year / not ISO
    noyear = dict(SAMPLE_LIST_REAL)
    noyear["published"] = "03/11/2026"
    check("edge: a date with no year gives '' not a guess",
          parse_list_record(noyear, SAMPLE_SLUG, SAMPLE_COMPANY)["posted_date"] == "",
          parse_list_record(noyear, SAMPLE_SLUG, SAMPLE_COMPANY)["posted_date"])
    missing_date = dict(SAMPLE_LIST_REAL)
    del missing_date["published"]
    check("edge: missing published gives ''",
          parse_list_record(missing_date, SAMPLE_SLUG, SAMPLE_COMPANY)["posted_date"]
          == "")
    # missing title / locations
    notitle = dict(SAMPLE_LIST_REAL)
    notitle["title"] = ""
    check("edge: empty title becomes _unknown_",
          parse_list_record(notitle, SAMPLE_SLUG, SAMPLE_COMPANY)["title"]
          == common.UNK)
    noloc = dict(SAMPLE_LIST_REAL)
    noloc["locations"] = []
    noloc["location"] = {}
    check("edge: no location becomes _unknown_",
          parse_list_record(noloc, SAMPLE_SLUG, SAMPLE_COMPANY)["location"]
          == common.UNK)
    remote = dict(SAMPLE_LIST_REAL)
    remote["remote"] = True
    check("edge: remote adds a Remote place",
          parse_list_record(remote, SAMPLE_SLUG, SAMPLE_COMPANY)["location"]
          == "London, United Kingdom; Remote")
    # locations with an empty city
    partial = dict(SAMPLE_LIST_REAL)
    partial["locations"] = [{"city": "", "country": "United Kingdom"}]
    check("edge: empty city part is skipped",
          parse_list_record(partial, SAMPLE_SLUG, SAMPLE_COMPANY)["location"]
          == "United Kingdom")
    # company name falls back to the slug
    check("edge: company falls back to the slug",
          parse_list_record(SAMPLE_LIST_REAL, "some-employer", "")["company"]
          == "some-employer")
    check("edge: a slug with no name and no slug text is _unknown_",
          parse_list_record(SAMPLE_LIST_REAL, "some-employer", "  ")["company"]
          == "some-employer")
    try:
        parse_list_record(SAMPLE_LIST_REAL, "", SAMPLE_COMPANY)
        raised = False
    except ValueError as exc:
        raised = "slug" in str(exc)
    check("edge: a missing slug fails loudly", raised)
    # a record without a shortcode fails loudly
    broken = dict(SAMPLE_LIST_REAL)
    del broken["shortcode"]
    try:
        parse_list_record(broken, SAMPLE_SLUG, SAMPLE_COMPANY)
        raised = False
    except ValueError as exc:
        raised = "shortcode" in str(exc)
    check("edge: a record without a shortcode fails loudly", raised)


def test_paging_fake():
    global CONN
    pages = _fake_pages([10, 10, 5], 25)
    fake_post = _fake_post_factory(pages, 25)
    real = _install(fake_post, _fake_get_factory({}))
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, total, page_count, complete = collect_list(
                SAMPLE_SLUG, SAMPLE_COMPANY, db_conn=None)
    finally:
        _restore(real)
    out = buffer.getvalue()
    check("paging: three pages read", page_count == 3, str(page_count))
    check("paging: 25 jobs collected", len(jobs) == 25, str(len(jobs)))
    check("paging: total from the feed is 25", total == 25, str(total))
    check("paging: every page visited", fake_post.state["calls"] == 3,
          str(fake_post.state["calls"]))
    check("paging: no warning when collected == total", "WARNING" not in out, out)
    check("paging: complete flag set", complete is True)
    check("paging: progress lines printed for every page",
          out.count("jobs,") == 3, out)

    pages = _fake_pages([10, 10, 5], 30)
    fake_post = _fake_post_factory(pages, 30)
    real = _install(fake_post, _fake_get_factory({}))
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, total, page_count, complete = collect_list(
                SAMPLE_SLUG, SAMPLE_COMPANY, db_conn=None)
    finally:
        _restore(real)
    out = buffer.getvalue()
    check("paging: 25 jobs collected when the feed states 30", len(jobs) == 25)
    check("paging: WARNING printed when collected != total",
          "WARNING" in out and "total=30" in out, out)
    check("paging: complete flag not set", complete is False)

    # --pages stops early and warns about nothing extra
    pages = _fake_pages([10, 10, 5], 25)
    fake_post = _fake_post_factory(pages, 25)
    real = _install(fake_post, _fake_get_factory({}))
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            jobs, total, page_count, complete = collect_list(
                SAMPLE_SLUG, SAMPLE_COMPANY, max_pages=2, db_conn=None)
    finally:
        _restore(real)
    check("paging: --pages 2 stops after 2 pages",
          page_count == 2 and len(jobs) == 20, "%s/%s" % (page_count, len(jobs)))
    check("paging: --pages 2 made 2 requests", fake_post.state["calls"] == 2)
    check("paging: --pages 2 is not complete", complete is False)


def test_block_stops_run():
    global CONN, DB_FILE, CSV_FILE
    tmpdir = tempfile.mkdtemp(prefix="workable_selftest_")
    DB_FILE = os.path.join(tmpdir, "workable.sqlite")
    CSV_FILE = os.path.join(tmpdir, "workable_jobs.csv")

    def always_403(url, headers=None, json=None, timeout=None, **kwargs):
        always_403.calls += 1
        return FakeResponse(status_code=403, payload=None,
                            text="Forbidden", content_type="text/plain")
    always_403.calls = 0
    real = _install(always_403, _fake_get_factory({}))
    try:
        code = main(["--slug", SAMPLE_SLUG])
    finally:
        _restore(real)
    check("block: HTTP 403 exits with code 2", code == 2, str(code))
    check("block: exactly one request, no retry", always_403.calls == 1,
          str(always_403.calls))
    check("block: CSV still written after the early stop",
          os.path.isfile(CSV_FILE))

    def verification(url, headers=None, json=None, timeout=None, **kwargs):
        verification.calls += 1
        return FakeResponse(status_code=200, payload=None,
                            text="<html><head><title>Just a moment...</title>"
                                 "</head><body>Checking your browser</body></html>",
                            content_type="text/html")
    verification.calls = 0
    real = _install(verification, _fake_get_factory({}))
    try:
        code = main(["--slug", SAMPLE_SLUG])
    finally:
        _restore(real)
    check("block: a 'Just a moment' page exits with code 2", code == 2, str(code))
    check("block: the verification page is not retried", verification.calls == 1,
          str(verification.calls))

    def http_500(url, headers=None, json=None, timeout=None, **kwargs):
        http_500.calls += 1
        return FakeResponse(status_code=500, payload=None, text="boom",
                            content_type="text/plain")
    http_500.calls = 0
    real = _install(http_500, _fake_get_factory({}))
    try:
        code = main(["--slug", SAMPLE_SLUG])
    finally:
        _restore(real)
    check("error: HTTP 500 exits with code 1, not 2", code == 1, str(code))

    # an unknown slug is not an error: the feed answers with 0 jobs
    empty = _fake_post_factory([{"results": [], "total": 0}], 0)
    real = _install(empty, _fake_get_factory({}))
    try:
        code = main(["--slug", "no-such-employer"])
    finally:
        _restore(real)
    check("empty feed: an unknown slug is not an error", code == 0, str(code))


def test_database():
    tmpdir = tempfile.mkdtemp(prefix="workable_db_")
    path = os.path.join(tmpdir, "workable.sqlite")
    csv_path = os.path.join(tmpdir, "workable_jobs.csv")
    conn = common.init_db(path)
    job = apply_detail(parse_list_record(SAMPLE_LIST_REAL, SAMPLE_SLUG,
                                         SAMPLE_COMPANY), SAMPLE_DETAIL)
    check("db: first save is new", common.save_job(conn, job) is True)
    check("db: is_known is true after the save",
          common.is_known(conn, SOURCE, job["job_id"]))
    again = dict(job)
    again["description"] = common.UNK
    again["salary"] = common.UNK
    check("db: second save is not new", common.save_job(conn, again) is False)
    rows = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    check("db: saving the same job twice leaves one row", rows == 1, str(rows))
    stored = conn.execute("SELECT description, salary FROM jobs").fetchone()
    check("db: a re-run does not wipe the description with _unknown_",
          stored[0] == job["description"])
    check("db: a re-run does not wipe the salary with _unknown_",
          stored[1] == job["salary"])
    common.save_job(conn, parse_list_record(SAMPLE_LIST_MESSY, SAMPLE_SLUG,
                                            SAMPLE_COMPANY))
    count = common.export_csv(conn, SOURCE, csv_path)
    with open(csv_path, "r", encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    check("db: CSV has the right columns",
          rows[0] == common.CSV_COLUMNS, str(rows[0]))
    check("db: CSV row count matches the jobs", count == 2 and len(rows) == 3,
          "%s/%s" % (count, len(rows)))
    # closed marking
    common.save_job(conn, parse_list_record(SAMPLE_LIST_MESSY, SAMPLE_SLUG,
                                            SAMPLE_COMPANY))
    mark_closed(conn, SAMPLE_SLUG, set([job["job_id"]]))
    closed = conn.execute("SELECT job_id FROM jobs WHERE closed=1").fetchall()
    check("db: a job missing from a complete run is marked closed",
          [row[0] for row in closed] == ["workable:starling-bank:EB69241DF2"],
          str([row[0] for row in closed]))
    common.save_job(conn, job)                       # a returned job is stored again
    common.save_job(conn, parse_list_record(SAMPLE_LIST_MESSY, SAMPLE_SLUG,
                                            SAMPLE_COMPANY))
    mark_closed(conn, SAMPLE_SLUG, set([job["job_id"],
                                        "workable:starling-bank:EB69241DF2"]))
    still = conn.execute("SELECT COUNT(*) FROM jobs WHERE closed=1").fetchone()[0]
    check("db: a returned job is not closed", still == 0, str(still))


def test_honesty():
    check("honesty: the User-Agent is the honest one",
          HEADERS["User-Agent"] == "PersonalJobFinder/1.0 (personal use)",
          HEADERS.get("User-Agent"))
    check("honesty: no fake browser headers",
          set(HEADERS.keys()) == {"User-Agent", "Accept", "Content-Type"},
          str(sorted(HEADERS.keys())))
    check("honesty: the minimum delay is 0.5 s", MIN_DELAY == 0.5, str(MIN_DELAY))
    check("honesty: the timeout is 30 s", TIMEOUT == 30, str(TIMEOUT))
    parser = build_parser()
    args = parser.parse_args(["--delay", "0.1"])
    check("honesty: --delay below the minimum is refused by main",
          main(["--delay", "0.1"]) == 1)
    check("honesty: the CLI exposes every documented flag",
          all(flag in parser.format_help() for flag in
              ("--slug", "--companies-file", "--limit", "--pages", "--delay",
               "--demo", "--selftest")))


def run_selftest():
    global DELAY
    DELAY = 0
    print("SELFTEST workable.py (source workable, pack R01)", flush=True)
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
