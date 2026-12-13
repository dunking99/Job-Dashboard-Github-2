#!/usr/bin/env python3
"""Workable connector. Python 3.10; stand-alone apart from Alex's common.py."""
import argparse
import csv
import io
import json
import math
import os
import re
import sys
import tempfile
import time
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # provides init_db, save_job, is_known, clean, money, export_csv, UNK, CSV_COLUMNS

SOURCE = "workable"
MIN_DELAY = 0.5
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "workable.sqlite")
CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "workable_jobs.csv")
LIST_URL = "https://apply.workable.com/api/v3/accounts/{slug}/jobs"
DETAIL_URL = "https://apply.workable.com/api/v2/accounts/{slug}/jobs/{shortcode}"
JOB_URL = "https://apply.workable.com/{slug}/j/{shortcode}/"
USER_AGENT = "PersonalJobFinder/1.0 (personal use)"
REQUEST_DELAY = MIN_DELAY
_last_request = None

LIST_SAMPLE = r'''{"id": 6037118, "shortcode": "A57043FDA8", "title": "Junior Technical Project Manager - Engine by Starling", "remote": false, "location": {"city": "London", "country": "United Kingdom", "countryCode": "GB", "region": "England"}, "locations": [{"city": "London", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}], "state": "published", "isInternal": false, "code": "IC3", "published": "2026-11-03T00:00:00.000Z", "type": "full", "language": "en", "department": ["Engine by Starling", "Technology"], "accountUid": "e38f5710-8c23-45fa-b817-25db4de2b59a", "approvalStatus": "approved", "workplace": "hybrid"}'''
MESSY_SAMPLE = r'''{"id": 6240364, "shortcode": "EB69241DF2", "title": "Red Team Operator (Cyber Resilience)", "remote": false, "location": {"city": "London", "country": "United Kingdom", "countryCode": "GB", "region": "England"}, "locations": [{"city": "London", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}, {"city": "Manchester", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}, {"city": "Cardiff", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "Wales"}, {"city": "Southampton", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}, {"city": "Dublin", "country": "Ireland", "countryCode": "IE", "hidden": false, "region": "County Dublin"}], "state": "published", "isInternal": false, "code": "IC4", "published": "2026-11-02T00:00:00.000Z", "type": "full", "language": "en", "department": ["Technology", "Technology Risk & Controls"], "accountUid": "e38f5710-8c23-45fa-b817-25db4de2b59a", "approvalStatus": "approved", "workplace": "hybrid"}'''
DETAIL_SAMPLE = r'''{"shortcode": "A57043FDA8", "title": "Junior Technical Project Manager - Engine by Starling", "description": "<p>At Engine by Starling, we are on a mission to find and work with leading banks all around the world who have the ambition to build rapid growth businesses, on our technology.&nbsp;</p><p>Engine is ...</p>", "requirements": "<p><strong>Ideally you will have:</strong></p><ul><li>End-to-end Project or Programme Management experience, ideally within a technology or financial services environment.</li><li>Proven experience wo...</li></ul>", "benefits": "<ul><li>33 days holiday (including public holidays, which you can take when it works best for you)</li><li>An extra day’s holiday for your birthday</li><li>Annual leave is increased with length of ser...</li></ul>"}'''


class BlockStop(RuntimeError):
    """A block, quota response, or verification page: exit 2, never retry."""


class FetchError(RuntimeError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def _wait():
    global _last_request
    now = time.monotonic()
    if _last_request is not None:
        remaining = REQUEST_DELAY - (now - _last_request)
        if remaining > 0:
            time.sleep(remaining)
    _last_request = time.monotonic()


def _looks_blocked(text):
    sample = text[:200000].lower()
    markers = ("just a moment", "cf-chl-", "cf-browser-verification", "verify you are human",
               "checking your browser", "attention required! | cloudflare", "g-recaptcha")
    return any(marker in sample for marker in markers)


def fetch(url, data=None, content_type=None):
    """The only internet function. No redirects are invented and no retries occur."""
    global _last_request
    _wait()
    headers = {"User-Agent": USER_AGENT}
    if content_type:
        headers["Content-Type"] = content_type
    payload = data.encode("utf-8") if isinstance(data, str) else data
    request = urllib.request.Request(url, data=payload, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status = response.getcode()
            body = response.read()
            charset = response.headers.get_content_charset() if hasattr(response, "headers") and hasattr(response.headers, "get_content_charset") else None
            text = body.decode(charset or "utf-8", errors="replace")
            if status in (403, 429, 503):
                raise BlockStop(f"Workable returned HTTP {status}; stopping without retry: {url}")
            if _looks_blocked(text):
                raise BlockStop(f"Workable returned a verification page; stopping without retry: {url}")
            return text
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429, 503):
            raise BlockStop(f"Workable returned HTTP {exc.code}; stopping without retry: {url}") from exc
        raise FetchError(f"Workable HTTP {exc.code} for {url}", exc.code) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FetchError(f"Workable request failed for {url}: {exc}") from exc


def html_to_text(value):
    if not value:
        return ""
    marked = re.sub(r"(?i)<br\s*/?>", "\n", str(value))
    marked = re.sub(r"(?i)</(?:p|li|h[1-6]|div|section|ul|ol)>", "\n", marked)
    text = common.clean(marked)
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line)


def iso_prefix(value):
    if not isinstance(value, str):
        return ""
    candidate = value[:10]
    return candidate if re.fullmatch(r"\d{4}-\d{2}-\d{2}", candidate) else ""


def format_location(record):
    places = record.get("locations") or []
    if not places and isinstance(record.get("location"), dict):
        places = [record["location"]]
    output = []
    for place in places:
        if not isinstance(place, dict):
            continue
        parts = [str(place.get(key) or "").strip() for key in ("city", "country")]
        label = ", ".join(part for part in parts if part)
        if label and label not in output:
            output.append(label)
    if record.get("remote") is True and "Remote" not in output:
        output.append("Remote")
    return "; ".join(output) if output else common.UNK


def parse_list_record(record, slug, company_name):
    if not isinstance(record, dict) or not record.get("shortcode"):
        raise ValueError("Workable list record has no shortcode; cannot construct its job_id")
    shortcode = str(record["shortcode"]).strip()
    title = str(record.get("title") or "").strip() or common.UNK
    return {
        "job_id": f"workable:{slug}:{shortcode}",
        "source": SOURCE,
        "title": title,
        "company": company_name or slug,
        "location": format_location(record),
        "salary": common.UNK,
        "description": common.UNK,
        "posted_date": iso_prefix(record.get("published")),
        "closing_date": "",
        "job_url": JOB_URL.format(slug=slug, shortcode=shortcode),
        "apply_url": JOB_URL.format(slug=slug, shortcode=shortcode),
        "raw_record": json.dumps(record, ensure_ascii=False),
    }


def parse_list_page(text, slug, company_name):
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Workable list response was not valid JSON: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise ValueError("Workable list response has no results list")
    total = payload.get("total", 0)
    if not isinstance(total, int):
        raise ValueError("Workable list response total is not an integer")
    jobs = [parse_list_record(item, slug, company_name) for item in payload["results"]]
    token = payload.get("nextPage")
    return jobs, total, str(token) if token else None


def parse_job_page(text, base_job):
    try:
        detail = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Workable detail response was not valid JSON: {exc}") from exc
    if not isinstance(detail, dict):
        raise ValueError("Workable detail response is not an object")
    sections = [html_to_text(detail.get(key)) for key in ("description", "requirements", "benefits")]
    sections = [section for section in sections if section]
    job = dict(base_job)
    job["description"] = "\n\n".join(sections) if sections else common.UNK
    return job


def crawl_list(fetch_fn, slug, company_name, limit=0, pages=0):
    """Follow nextPage tokens exactly; return jobs, total, complete, request count."""
    jobs = []
    seen = set()
    token = None
    page = 0
    stated_total = None
    stopped_early = False
    while True:
        page += 1
        body = {"query": "", "location": [], "department": [], "worktype": [], "remote": []}
        if token is not None:
            body["token"] = token
        try:
            text = fetch_fn(LIST_URL.format(slug=slug), json.dumps(body), "application/json")
        except FetchError as exc:
            if exc.status == 404 and page == 1:
                print(f"[0/0] {slug}: HTTP 404 means no jobs for this employer", flush=True)
                return [], 0, True, page
            raise
        page_jobs, total, next_token = parse_list_page(text, slug, company_name)
        if stated_total is None:
            stated_total = total
        elif total != stated_total:
            print(f"WARNING: {slug} total changed during run: {stated_total} then {total}", flush=True)
        added = 0
        for job in page_jobs:
            if job["job_id"] in seen:
                continue
            if limit and len(jobs) >= limit:
                stopped_early = True
                break
            seen.add(job["job_id"])
            jobs.append(job)
            added += 1
        expected_pages = max(1, math.ceil((stated_total or 0) / 10))
        print(f"[{page}/{expected_pages}] page {page}: {added} jobs, {len(jobs)} collected", flush=True)
        if (limit and len(jobs) >= limit) or stopped_early:
            stopped_early = True
            break
        if pages and page >= pages:
            stopped_early = True
            break
        if not next_token:
            break
        token = next_token
    complete = not stopped_early
    if complete and stated_total is not None and len(jobs) != stated_total:
        print(f"WARNING: collected {len(jobs)} of {stated_total} for {slug}; counts differ", flush=True)
    return jobs, stated_total or 0, complete, page


def fetch_details(fetch_fn, slug, jobs):
    detailed = []
    total = len(jobs)
    for index, job in enumerate(jobs, 1):
        shortcode = job["job_id"].rsplit(":", 1)[-1]
        text = fetch_fn(DETAIL_URL.format(slug=slug, shortcode=shortcode))
        detailed.append(parse_job_page(text, job))
        print(f"[{index}/{total}] detail {shortcode}: {job['title'][:60]}", flush=True)
    return detailed


def store_job(conn, job):
    row = conn.execute("SELECT description FROM jobs WHERE source=? AND job_id=?",
                       (job["source"], job["job_id"])).fetchone()
    final = dict(job)
    if row and row[0] and row[0] != common.UNK and final["description"] == common.UNK:
        final["description"] = row[0]
    common.save_job(conn, final)
    return final


def read_companies(path):
    """UTF-8 CSV: identifier,display name. Header is optional."""
    mapping = {}
    with open(path, newline="", encoding="utf-8-sig") as handle:
        for row in csv.reader(handle):
            if not row or not row[0].strip() or row[0].lstrip().startswith("#"):
                continue
            identifier = row[0].strip()
            if identifier.lower() in ("slug", "company", "identifier") and len(row) > 1:
                continue
            mapping[identifier] = row[1].strip() if len(row) > 1 and row[1].strip() else identifier
    if not mapping:
        raise ValueError(f"companies file has no usable rows: {path}")
    return mapping


def closed_candidates(conn, slug, seen_ids):
    prefix = f"workable:{slug}:"
    rows = conn.execute("SELECT job_id FROM jobs WHERE source=?", (SOURCE,)).fetchall()
    return [row[0] for row in rows if row[0].startswith(prefix) and row[0] not in seen_ids]


def export_and_summary(conn, csv_path, collected, new_count, stated_total=None, complete=False):
    descriptions = sum(1 for job in collected if job["description"] != common.UNK)
    common.export_csv(conn, SOURCE, csv_path)
    line = f"SUMMARY: jobs collected {len(collected)}, new {new_count}, with descriptions {descriptions}"
    if stated_total is not None:
        line += f", collected {len(collected)} of {stated_total}"
        if len(collected) != stated_total:
            line += " WARNING counts differ" + ("" if complete else " (partial run)")
    print(line + f"; CSV {csv_path}", flush=True)


def fake_fetch_factory(total=25, mismatch_total=None, blocked=False, verification=False):
    calls = []
    shortcodes = [f"FAKE{index:05d}" for index in range(total)]

    def fake(url, data=None, content_type=None):
        calls.append((url, data, content_type))
        if blocked:
            raise BlockStop("fake HTTP 403; no retry")
        if verification:
            return "<html><title>Just a moment...</title></html>"
        if "/api/v3/" in url:
            body = json.loads(data or "{}")
            token = body.get("token")
            start = int(token) if token is not None else 0
            end = min(start + 10, total)
            results = []
            for index in range(start, end):
                record = json.loads(LIST_SAMPLE)
                record["shortcode"] = shortcodes[index]
                record["id"] = 9000000 + index
                record["title"] = f"Fake Workable job {index + 1}"
                results.append(record)
            response = {"results": results, "total": mismatch_total if mismatch_total is not None else total}
            if end < total:
                response["nextPage"] = str(end)
            return json.dumps(response)
        shortcode = url.rsplit("/", 1)[-1]
        detail = json.loads(DETAIL_SAMPLE)
        detail["shortcode"] = shortcode
        return json.dumps(detail)
    return fake, calls


def run_demo():
    fake, _ = fake_fetch_factory(25)
    jobs, total, _, _ = crawl_list(fake, "demo-employer", "Demo Employer")
    jobs = fetch_details(fake, "demo-employer", jobs)
    conn = common.init_db(":memory:")
    new_count = 0
    stored = []
    for job in jobs:
        new_count += 0 if common.is_known(conn, SOURCE, job["job_id"]) else 1
        stored.append(store_job(conn, job))
        print(json.dumps(job, ensure_ascii=False), flush=True)
    export_and_summary(conn, os.path.join(tempfile.gettempdir(), "workable_demo_jobs.csv"),
                       stored, new_count, total, True)
    conn.close()
    return 0


def selftest():
    checks = []

    def check(name, function):
        checks.append((name, function))

    def real_expected():
        job = parse_list_record(json.loads(LIST_SAMPLE), "starling-bank", "Starling Bank")
        expected = {"job_id": "workable:starling-bank:A57043FDA8", "title": "Junior Technical Project Manager - Engine by Starling",
                    "company": "Starling Bank", "location": "London, United Kingdom", "salary": "_unknown_",
                    "posted_date": "2026-11-03", "closing_date": "", "job_url": "https://apply.workable.com/starling-bank/j/A57043FDA8/"}
        assert all(job[key] == value for key, value in expected.items()), job
    check("real LIST record matches all hand-written expected fields", real_expected)

    def messy_expected():
        job = parse_list_record(json.loads(MESSY_SAMPLE), "starling-bank", "Starling Bank")
        assert job["location"] == "London, United Kingdom; Manchester, United Kingdom; Cardiff, United Kingdom; Southampton, United Kingdom; Dublin, Ireland"
        assert job["posted_date"] == "2026-11-02"
    check("messy multi-country locations and posted date", messy_expected)

    def detail_expected():
        base = parse_list_record(json.loads(LIST_SAMPLE), "starling-bank", "Starling Bank")
        job = parse_job_page(DETAIL_SAMPLE, base)
        assert "At Engine by Starling" in job["description"]
        assert "Ideally you will have:\nEnd-to-end Project" in job["description"]
        assert "33 days holiday" in job["description"]
        assert "<p>" not in job["description"] and "&nbsp;" not in job["description"]
        assert json.loads(job["raw_record"])["shortcode"] == "A57043FDA8"
    check("detail joins description requirements benefits as plain text", detail_expected)

    def edges():
        record = json.loads(LIST_SAMPLE)
        record.update({"title": "", "remote": True, "published": None,
                       "locations": [{"city": "London", "country": ""}, {"city": "London", "country": ""},
                                     {"city": "", "country": ""}]})
        job = parse_list_record(record, "slug-without-name", "")
        assert job["title"] == common.UNK and job["company"] == "slug-without-name"
        assert job["location"] == "London; Remote" and job["posted_date"] == ""
        assert job["salary"] == common.UNK and job["closing_date"] == ""
        detail = parse_job_page('{"description":"<p>A &amp; B</p>","requirements":"","benefits":null}', job)
        assert detail["description"] == "A & B"
    check("empty fields duplicate locations Remote and escaped HTML", edges)

    def contracts():
        rows = [parse_list_record(json.loads(LIST_SAMPLE), "starling-bank", "Starling Bank"),
                parse_list_record(json.loads(MESSY_SAMPLE), "starling-bank", "Starling Bank")]
        rows.append(parse_job_page(DETAIL_SAMPLE, rows[0]))
        for row in rows:
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("workable:starling-bank:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == ""
                       for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
            assert all(row[key] for key in ("title", "company", "location", "salary", "description", "job_url", "apply_url"))
    check("12-key row contract ISO dates JSON raw records and prefixes", contracts)

    def paging_ok():
        fake, calls = fake_fetch_factory(25)
        output = io.StringIO()
        with redirect_stdout(output):
            jobs, total, complete, pages = crawl_list(fake, "starling-bank", "Starling Bank")
        assert len(jobs) == 25 and total == 25 and complete and pages == 3
        assert len([call for call in calls if "/api/v3/" in call[0]]) == 3
        assert "WARNING" not in output.getvalue()
    check("fake paging visits 10+10+5 pages and has no count warning", paging_ok)

    def paging_warning():
        fake, _ = fake_fetch_factory(25, mismatch_total=30)
        output = io.StringIO()
        with redirect_stdout(output):
            jobs, total, complete, _ = crawl_list(fake, "starling-bank", "Starling Bank")
        assert len(jobs) == 25 and total == 30 and complete
        assert "WARNING" in output.getvalue() and "25 of 30" in output.getvalue()
    check("stated total 30 versus 25 collected prints warning", paging_warning)

    def paging_limits():
        fake, calls = fake_fetch_factory(25)
        with redirect_stdout(io.StringIO()):
            jobs, _, complete, pages = crawl_list(fake, "starling-bank", "Starling Bank", pages=2)
        assert len(jobs) == 20 and pages == 2 and not complete
        assert len(calls) == 2
        fake2, _ = fake_fetch_factory(25)
        with redirect_stdout(io.StringIO()):
            limited, _, complete2, _ = crawl_list(fake2, "starling-bank", "Starling Bank", limit=5)
        assert len(limited) == 5 and not complete2
    check("page and job limits stop early and never claim completeness", paging_limits)

    def database():
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "test.sqlite"))
            base = parse_list_record(json.loads(LIST_SAMPLE), "starling-bank", "Starling Bank")
            store_job(conn, base)
            store_job(conn, base)
            count = conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
            assert count == 1
            detailed = parse_job_page(DETAIL_SAMPLE, base)
            store_job(conn, detailed)
            store_job(conn, base)
            saved = conn.execute("SELECT description FROM jobs").fetchone()[0]
            assert saved == detailed["description"] and saved != common.UNK
            csv_path = os.path.join(folder, "jobs.csv")
            assert common.export_csv(conn, SOURCE, csv_path) == 1
            with open(csv_path, newline="", encoding="utf-8") as handle:
                rows = list(csv.reader(handle))
            assert rows[0] == common.CSV_COLUMNS and len(rows) == 2
            conn.close()
    check("SQLite upsert description protection and CSV columns/count", database)

    def honesty():
        captured = []

        class Response:
            status = 200
            headers = {}
            def getcode(self): return 200
            def read(self): return b'{"results":[],"total":0}'
            def __enter__(self): return self
            def __exit__(self, *args): return False

        def fake_urlopen(request, timeout):
            captured.append((request, timeout))
            return Response()
        global _last_request
        _last_request = None
        with mock.patch("urllib.request.urlopen", fake_urlopen), mock.patch("time.sleep", lambda _: None):
            fetch("https://example.test/api")
        request, timeout = captured[0]
        assert request.get_header("User-agent") == USER_AGENT and timeout == 30
        assert len(captured) == 1
    check("network wrapper sends honest User-Agent and 30-second timeout", honesty)

    def no_retry_403():
        calls = []
        def denied(request, timeout):
            calls.append(request)
            raise urllib.error.HTTPError(request.full_url, 403, "Denied", {}, None)
        global _last_request
        _last_request = None
        with mock.patch("urllib.request.urlopen", denied), mock.patch("time.sleep", lambda _: None):
            try:
                fetch("https://example.test/api")
                assert False, "403 did not stop"
            except BlockStop:
                pass
        assert len(calls) == 1
    check("HTTP 403 raises BlockStop after exactly one request", no_retry_403)

    def main_block_exit():
        with tempfile.TemporaryDirectory() as folder:
            fake, calls = fake_fetch_factory(blocked=True)
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(["--slug", "starling-bank"], fetch_fn=fake,
                            db_path=os.path.join(folder, "b.sqlite"), csv_path=os.path.join(folder, "b.csv"))
            assert code == 2 and len(calls) == 1
            assert os.path.exists(os.path.join(folder, "b.csv"))
            assert "stopped for a block or quota" in output.getvalue()
    check("blocked run exits 2 writes early CSV and does not retry", main_block_exit)

    def verification_exit():
        with tempfile.TemporaryDirectory() as folder:
            fake, calls = fake_fetch_factory(verification=True)
            # A fake transport is not the real wrapper, so detect verification at the same boundary.
            def checked(*args):
                text = fake(*args)
                if _looks_blocked(text):
                    raise BlockStop("fake verification page")
                return text
            with redirect_stdout(io.StringIO()):
                code = main(["--slug", "starling-bank"], fetch_fn=checked,
                            db_path=os.path.join(folder, "v.sqlite"), csv_path=os.path.join(folder, "v.csv"))
            assert code == 2 and len(calls) == 1
    check("verification page exits 2 without another page request", verification_exit)

    passed = 0
    for name, function in checks:
        try:
            function()
        except Exception as exc:
            print(f"FAIL {name}: {type(exc).__name__}: {exc}", flush=True)
            print(f"SELFTEST FAILED after {passed} checks", flush=True)
            return 1
        passed += 1
        print(f"PASS {name}", flush=True)
    print(f"SELFTEST PASSED ({passed} checks)", flush=True)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Collect every current Workable job for one or more employer slugs.")
    parser.add_argument("--slug", action="append", default=[], help="Workable employer slug; repeatable")
    parser.add_argument("--company", action="append", default=[], help="Alias for --slug; repeatable")
    parser.add_argument("--companies-file", help="UTF-8 CSV mapping slug,display name; also selects slugs")
    parser.add_argument("--limit", type=int, default=0, help="Stop after N jobs per employer")
    parser.add_argument("--pages", type=int, default=0, help="Stop after N list pages per employer")
    parser.add_argument("--delay", type=float, default=MIN_DELAY, help=f"Seconds between requests; minimum {MIN_DELAY}")
    parser.add_argument("--demo", action="store_true", help="Run with canned pages and no internet")
    parser.add_argument("--selftest", action="store_true", help="Run offline fixture/contract/paging/database tests")
    return parser


def main(argv=None, fetch_fn=None, db_path=None, csv_path=None):
    global REQUEST_DELAY
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.demo:
        return run_demo()
    if args.delay < MIN_DELAY:
        print(f"ERROR: --delay may not be below {MIN_DELAY} seconds", flush=True)
        return 1
    if args.limit < 0 or args.pages < 0:
        print("ERROR: --limit and --pages must be positive or zero", flush=True)
        return 1
    REQUEST_DELAY = args.delay
    transport = fetch_fn or fetch
    companies = {}
    try:
        if args.companies_file:
            companies.update(read_companies(args.companies_file))
        direct = args.slug + args.company
        for slug in direct:
            companies.setdefault(slug, slug)
        if not companies:
            print("ERROR: provide --slug, --company, or --companies-file", flush=True)
            return 1
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", flush=True)
        return 1
    database = db_path or DB_FILE
    output_csv = csv_path or CSV_FILE
    conn = common.init_db(database)
    all_stored = []
    new_count = 0
    stated_sum = 0
    all_complete = True
    exit_code = 0
    try:
        for slug, display_name in companies.items():
            jobs, stated_total, complete, _ = crawl_list(transport, slug, display_name, args.limit, args.pages)
            jobs = fetch_details(transport, slug, jobs)
            all_complete = all_complete and complete
            stated_sum += stated_total
            for job in jobs:
                if not common.is_known(conn, SOURCE, job["job_id"]):
                    new_count += 1
                all_stored.append(store_job(conn, job))
            if complete:
                missing = closed_candidates(conn, slug, {job["job_id"] for job in jobs})
                print(f"{slug}: {len(missing)} previously stored jobs absent from this complete feed (closed candidates)", flush=True)
            else:
                print(f"{slug}: partial run; closed-job check skipped", flush=True)
    except BlockStop as exc:
        print(f"STOP: {exc}; stopped for a block or quota, exit code 2", flush=True)
        exit_code = 2
    except (FetchError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", flush=True)
        exit_code = 1
    finally:
        export_and_summary(conn, output_csv, all_stored, new_count,
                           stated_sum if stated_sum or all_complete else None, all_complete)
        conn.close()
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
