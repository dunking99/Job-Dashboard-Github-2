#!/usr/bin/env python3
"""SmartRecruiters connector; one stand-alone file plus Alex's common.py."""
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
import urllib.parse
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # provides init_db, save_job, is_known, clean, money, export_csv, UNK, CSV_COLUMNS

SOURCE = "smartrecruiters"
MIN_DELAY = 0.5
PAGE_SIZE = 100
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "smartrecruiters.sqlite")
CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "smartrecruiters_jobs.csv")
LIST_URL = "https://api.smartrecruiters.com/v1/companies/{company}/postings?limit=100&offset={offset}"
DETAIL_URL = "https://api.smartrecruiters.com/v1/companies/{company}/postings/{job_id}"
USER_AGENT = "PersonalJobFinder/1.0 (personal use)"
REQUEST_DELAY = MIN_DELAY
_last_request = None

LIST_SAMPLE = r'''{"id": "744000159404203", "name": "Senior Staff Software Engineer", "uuid": "f18e99d1-6768-4074-9e23-d09741ccd1b6", "jobAdId": "e6860489-9e0c-4628-ab7d-7ad69840c2fe", "defaultJobAd": true, "refNumber": "R9946", "company": {"identifier": "Wise", "name": "Wise"}, "releasedDate": "2026-11-03T14:52:33.620Z", "location": {"city": "Budapest", "country": "hu", "address": "Váci út, 80", "postalCode": "1133", "remote": false, "hybrid": true, "hybridDescription": "We are visiting the office twice per a week.", "fullLocation": "Budapest, , Hungary"}, "industry": {"id": "financial_services", "label": "Financial Services"}, "department": {}, "function": {"id": "engineering", "label": "Engineering"}, "typeOfEmployment": {"id": "permanent", "label": "Full-time"}, "experienceLevel": {"id": "mid_senior_level", "label": "Mid-Senior Level"}}'''
DETAIL_SAMPLE = r'''{"id": "744000159404203", "name": "Senior Staff Software Engineer", "postingUrl": "https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer", "applyUrl": "https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer?oga=true", "compensation": {"min": 2700000, "max": 3750000, "currency": "HUF", "period": "MONTHLY"}, "jobAd": {"sections": {"companyDescription": {"title": "Company Description", "text": "<p>Wise company text.</p>"}, "jobDescription": {"title": "Job Description", "text": "<p><strong>The team you’ll be working with: Mitigation Platform Squad</strong></p><p>At Wise, we’re on a mission to make financial services faster, si...</p>"}, "qualifications": {"title": "Qualifications", "text": "<ul><li>Relevant engineering experience</li></ul>"}, "additionalInformation": {"title": "Additional Information", "text": "<p>Additional text &amp; details.</p>"}}}}'''


class BlockStop(RuntimeError):
    pass


class FetchError(RuntimeError):
    pass


def _wait():
    global _last_request
    now = time.monotonic()
    if _last_request is not None:
        remaining = REQUEST_DELAY - (now - _last_request)
        if remaining > 0:
            time.sleep(remaining)
    _last_request = time.monotonic()


def _looks_blocked(text):
    lowered = text[:200000].lower()
    return any(marker in lowered for marker in (
        "just a moment", "cf-chl-", "cf-browser-verification", "verify you are human",
        "checking your browser", "attention required! | cloudflare", "g-recaptcha"))


def fetch(url):
    """Only network entry point: honest UA, 30 s timeout, no retry or evasion."""
    _wait()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status = response.getcode()
            body = response.read()
            charset = response.headers.get_content_charset() if hasattr(response, "headers") and hasattr(response.headers, "get_content_charset") else None
            text = body.decode(charset or "utf-8", errors="replace")
            if status in (403, 429, 503):
                raise BlockStop(f"SmartRecruiters returned HTTP {status}; stopping without retry: {url}")
            if _looks_blocked(text):
                raise BlockStop(f"SmartRecruiters returned a verification page; stopping without retry: {url}")
            return text
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429, 503):
            raise BlockStop(f"SmartRecruiters returned HTTP {exc.code}; stopping without retry: {url}") from exc
        raise FetchError(f"SmartRecruiters HTTP {exc.code} for {url}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FetchError(f"SmartRecruiters request failed for {url}: {exc}") from exc


def html_to_text(value):
    if not value:
        return ""
    marked = re.sub(r"(?i)<br\s*/?>", "\n", str(value))
    marked = re.sub(r"(?i)</(?:p|li|h[1-6]|div|section|ul|ol)>", "\n", marked)
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip()
             for line in common.clean(marked).split("\n")]
    return "\n".join(line for line in lines if line)


def iso_prefix(value):
    if not isinstance(value, str):
        return ""
    candidate = value[:10]
    return candidate if re.fullmatch(r"\d{4}-\d{2}-\d{2}", candidate) else ""


def format_location(location):
    if not isinstance(location, dict):
        return common.UNK
    full = location.get("fullLocation")
    if not isinstance(full, str) or not full.strip():
        return "Remote" if location.get("remote") is True else common.UNK
    parts = []
    for part in full.split(","):
        cleaned = part.strip()
        if cleaned and cleaned not in parts:
            parts.append(cleaned)
    result = ", ".join(parts) if parts else common.UNK
    if location.get("remote") is True:
        result = (result + "; Remote") if result != common.UNK else "Remote"
    return result


def _number(value):
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return int(number) if number.is_integer() else number


def _comma(value):
    number = _number(value)
    if number is None:
        return None
    return f"{number:,}" if isinstance(number, int) else f"{number:,.2f}"


def format_compensation(compensation):
    if not isinstance(compensation, dict):
        return common.UNK
    minimum, maximum = _comma(compensation.get("min")), _comma(compensation.get("max"))
    currency = str(compensation.get("currency") or "").strip()
    period_key = str(compensation.get("period") or "").strip().upper()
    periods = {"MONTHLY": "month", "YEARLY": "year", "HOURLY": "hour"}
    if not minimum and not maximum:
        return common.UNK
    if not currency or period_key not in periods:
        raise ValueError(f"SmartRecruiters compensation has unsupported/missing currency or period: {compensation!r}")
    period = periods[period_key]
    if minimum and maximum:
        return f"{currency} {minimum} - {maximum} per {period}"
    return f"{currency} {minimum or maximum} per {period}"


def parse_list_record(record, company_identifier):
    if not isinstance(record, dict) or not record.get("id"):
        raise ValueError("SmartRecruiters list record has no id; cannot construct its job_id")
    job_id = str(record["id"]).strip()
    company = record.get("company") if isinstance(record.get("company"), dict) else {}
    return {
        "job_id": f"smartrecruiters:{company_identifier}:{job_id}",
        "source": SOURCE,
        "title": str(record.get("name") or "").strip() or common.UNK,
        "company": str(company.get("name") or "").strip() or common.UNK,
        "location": format_location(record.get("location")),
        "salary": common.UNK,
        "description": common.UNK,
        "posted_date": iso_prefix(record.get("releasedDate")),
        "closing_date": "",
        "job_url": common.UNK,
        "apply_url": common.UNK,
        "raw_record": json.dumps(record, ensure_ascii=False),
    }


def parse_list_page(text, company_identifier):
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"SmartRecruiters list response was not valid JSON: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("content"), list):
        raise ValueError("SmartRecruiters list response has no content list")
    total = payload.get("totalFound")
    if not isinstance(total, int):
        raise ValueError("SmartRecruiters list response has no integer totalFound")
    jobs = [parse_list_record(record, company_identifier) for record in payload["content"]]
    return jobs, total


def parse_job_page(text, base_job):
    try:
        detail = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"SmartRecruiters detail response was not valid JSON: {exc}") from exc
    if not isinstance(detail, dict):
        raise ValueError("SmartRecruiters detail response is not an object")
    job = dict(base_job)
    job["salary"] = format_compensation(detail.get("compensation"))
    sections = detail.get("jobAd", {}).get("sections", {}) if isinstance(detail.get("jobAd"), dict) else {}
    if not isinstance(sections, dict):
        raise ValueError("SmartRecruiters jobAd.sections is not an object")
    texts = []
    for key in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"):
        section = sections.get(key)
        if isinstance(section, dict):
            text_value = html_to_text(section.get("text"))
            if text_value:
                texts.append(text_value)
    job["description"] = "\n\n".join(texts) if texts else common.UNK
    job["job_url"] = str(detail.get("postingUrl") or "").strip() or common.UNK
    job["apply_url"] = str(detail.get("applyUrl") or "").strip() or common.UNK
    return job


def crawl_list(fetch_fn, company, limit=0, pages=0):
    jobs = []
    seen = set()
    offset = 0
    page = 0
    stated_total = None
    stopped_early = False
    while True:
        page += 1
        text = fetch_fn(LIST_URL.format(company=company, offset=offset))
        page_jobs, total = parse_list_page(text, company)
        if stated_total is None:
            stated_total = total
        elif total != stated_total:
            print(f"WARNING: {company} totalFound changed during run: {stated_total} then {total}", flush=True)
        for job in page_jobs:
            if job["job_id"] in seen:
                continue
            if limit and len(jobs) >= limit:
                stopped_early = True
                break
            seen.add(job["job_id"])
            jobs.append(job)
        offset += PAGE_SIZE
        expected_pages = max(1, math.ceil((stated_total or 0) / PAGE_SIZE))
        print(f"[{page}/{expected_pages}] offset {offset - PAGE_SIZE}: {len(page_jobs)} jobs, {len(jobs)} collected", flush=True)
        if (limit and len(jobs) >= limit) or stopped_early:
            stopped_early = True
            break
        if pages and page >= pages:
            stopped_early = True
            break
        if not page_jobs or offset >= (stated_total or 0):
            break
    complete = not stopped_early
    if complete and stated_total is not None and len(jobs) != stated_total:
        print(f"WARNING: collected {len(jobs)} of {stated_total} for {company}; counts differ", flush=True)
    return jobs, stated_total or 0, complete


def store_job(conn, job):
    old = conn.execute("SELECT description FROM jobs WHERE source=? AND job_id=?",
                       (SOURCE, job["job_id"])).fetchone()
    final = dict(job)
    if old and old[0] and old[0] != common.UNK and final["description"] == common.UNK:
        final["description"] = old[0]
    common.save_job(conn, final)
    return final


def read_companies(path):
    """UTF-8 CSV with company identifier in column one; optional display name in column two."""
    identifiers = []
    with open(path, newline="", encoding="utf-8-sig") as handle:
        for row in csv.reader(handle):
            if not row or not row[0].strip() or row[0].lstrip().startswith("#"):
                continue
            value = row[0].strip()
            if value.lower() in ("company", "identifier", "slug"):
                continue
            if value not in identifiers:
                identifiers.append(value)
    if not identifiers:
        raise ValueError(f"companies file has no usable rows: {path}")
    return identifiers


def closed_candidates(conn, company, seen_ids):
    prefix = f"smartrecruiters:{company}:"
    rows = conn.execute("SELECT job_id FROM jobs WHERE source=?", (SOURCE,)).fetchall()
    return [row[0] for row in rows if row[0].startswith(prefix) and row[0] not in seen_ids]


def export_and_summary(conn, csv_path, jobs, new_count, total=None, complete=False):
    descriptions = sum(job["description"] != common.UNK for job in jobs)
    common.export_csv(conn, SOURCE, csv_path)
    line = f"SUMMARY: jobs collected {len(jobs)}, new {new_count}, with descriptions {descriptions}"
    if total is not None:
        line += f", collected {len(jobs)} of {total}"
        if len(jobs) != total:
            line += " WARNING counts differ" + ("" if complete else " (partial run)")
    print(line + f"; CSV {csv_path}", flush=True)


def fake_fetch_factory(total=250, mismatch_total=None, blocked=False):
    calls = []

    def fake(url):
        calls.append(url)
        if blocked:
            raise BlockStop("fake HTTP 403")
        if "/postings?" in url:
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            offset = int(query["offset"][0])
            content = []
            for index in range(offset, min(offset + PAGE_SIZE, total)):
                record = json.loads(LIST_SAMPLE)
                record["id"] = str(800000000000000 + index)
                record["name"] = f"Fake SmartRecruiters job {index + 1}"
                content.append(record)
            return json.dumps({"offset": offset, "limit": PAGE_SIZE,
                               "totalFound": mismatch_total if mismatch_total is not None else total,
                               "content": content})
        detail = json.loads(DETAIL_SAMPLE)
        detail["id"] = url.rsplit("/", 1)[-1]
        return json.dumps(detail)
    return fake, calls


def run_demo():
    fake, _ = fake_fetch_factory(12)
    jobs, total, complete = crawl_list(fake, "Wise")
    conn = common.init_db(":memory:")
    stored, new_count = [], 0
    for index, job in enumerate(jobs, 1):
        detail = parse_job_page(fake(DETAIL_URL.format(company="Wise", job_id=job["job_id"].rsplit(":", 1)[-1])), job)
        print(f"[{index}/{len(jobs)}] detail {detail['job_id']}", flush=True)
        new_count += 0 if common.is_known(conn, SOURCE, job["job_id"]) else 1
        saved = store_job(conn, detail)
        stored.append(saved)
        print(json.dumps(saved, ensure_ascii=False), flush=True)
    export_and_summary(conn, os.path.join(tempfile.gettempdir(), "smartrecruiters_demo_jobs.csv"), stored, new_count, total, complete)
    conn.close()
    return 0


def selftest():
    checks = []
    def check(name, function): checks.append((name, function))

    def real_expected():
        base = parse_list_record(json.loads(LIST_SAMPLE), "Wise")
        job = parse_job_page(DETAIL_SAMPLE, base)
        expected = {"job_id": "smartrecruiters:Wise:744000159404203", "title": "Senior Staff Software Engineer",
                    "company": "Wise", "location": "Budapest, Hungary", "salary": "HUF 2,700,000 - 3,750,000 per month",
                    "posted_date": "2026-11-03", "closing_date": "",
                    "job_url": "https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer",
                    "apply_url": "https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer?oga=true"}
        assert all(job[key] == value for key, value in expected.items()), job
    check("real list plus detail matches every hand-written expected field", real_expected)

    def location_edges():
        assert format_location({"fullLocation": "London, , United Kingdom"}) == "London, United Kingdom"
        assert format_location({}) == common.UNK
        assert format_location({"fullLocation": "London, , United Kingdom", "remote": True}) == "London, United Kingdom; Remote"
        assert format_location({"fullLocation": "Paris, France, Paris, France"}) == "Paris, France"
    check("empty fullLocation parts missing location Remote and duplicates", location_edges)

    def salary_edges():
        base = parse_list_record(json.loads(LIST_SAMPLE), "Wise")
        detail = json.loads(DETAIL_SAMPLE)
        del detail["compensation"]
        assert parse_job_page(json.dumps(detail), base)["salary"] == common.UNK
        assert format_compensation({"min": 30000, "max": 35000, "currency": "GBP", "period": "YEARLY"}) == "GBP 30,000 - 35,000 per year"
        assert format_compensation({"min": 20, "max": 25, "currency": "GBP", "period": "HOURLY"}) == "GBP 20 - 25 per hour"
    check("missing compensation and GBP yearly/hourly formatting", salary_edges)

    def detail_text():
        job = parse_job_page(DETAIL_SAMPLE, parse_list_record(json.loads(LIST_SAMPLE), "Wise"))
        description = job["description"]
        assert description.index("Wise company text") < description.index("The team you’ll") < description.index("Relevant engineering") < description.index("Additional text & details")
        assert "<p>" not in description and "&amp;" not in description
        assert json.loads(job["raw_record"])["department"] == {}
    check("four detail sections retain order and strip escaped HTML", detail_text)

    def missing_fields():
        record = json.loads(LIST_SAMPLE)
        record.update({"name": "", "releasedDate": None, "company": {}, "location": {}})
        job = parse_list_record(record, "Wise")
        assert job["title"] == common.UNK and job["company"] == common.UNK
        assert job["location"] == common.UNK and job["posted_date"] == ""
        assert job["salary"] == common.UNK and job["closing_date"] == ""
    check("missing title company location and date use safe sentinels", missing_fields)

    def contracts():
        base = parse_list_record(json.loads(LIST_SAMPLE), "Wise")
        for row in (base, parse_job_page(DETAIL_SAMPLE, base)):
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("smartrecruiters:Wise:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == "" for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
    check("12-key contract prefixes ISO dates and valid raw JSON", contracts)

    def paging_ok():
        fake, calls = fake_fetch_factory(250)
        output = io.StringIO()
        with redirect_stdout(output):
            jobs, total, complete = crawl_list(fake, "Wise")
        assert len(jobs) == 250 and total == 250 and complete and len(calls) == 3
        assert "offset=0" in calls[0] and "offset=100" in calls[1] and "offset=200" in calls[2]
        assert "WARNING" not in output.getvalue()
    check("fake totalFound 250 visits offsets 0 100 200 without warning", paging_ok)

    def paging_warning():
        fake, calls = fake_fetch_factory(250, mismatch_total=260)
        output = io.StringIO()
        with redirect_stdout(output):
            jobs, total, complete = crawl_list(fake, "Wise")
        assert len(jobs) == 250 and total == 260 and complete and len(calls) == 3
        assert "WARNING" in output.getvalue() and "250 of 260" in output.getvalue()
    check("totalFound 260 with 250 returned prints count warning", paging_warning)

    def paging_stop():
        fake, calls = fake_fetch_factory(250)
        with redirect_stdout(io.StringIO()):
            jobs, _, complete = crawl_list(fake, "Wise", pages=2)
        assert len(jobs) == 200 and len(calls) == 2 and not complete
        fake2, _ = fake_fetch_factory(250)
        with redirect_stdout(io.StringIO()):
            limited, _, complete2 = crawl_list(fake2, "Wise", limit=5)
        assert len(limited) == 5 and not complete2
        empty, calls3 = fake_fetch_factory(0)
        with redirect_stdout(io.StringIO()):
            none, total3, complete3 = crawl_list(empty, "Wise")
        assert none == [] and total3 == 0 and complete3 and len(calls3) == 1
    check("page limit job limit and empty content stop correctly", paging_stop)

    def database():
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "db.sqlite"))
            base = parse_list_record(json.loads(LIST_SAMPLE), "Wise")
            detail = parse_job_page(DETAIL_SAMPLE, base)
            store_job(conn, detail)
            store_job(conn, detail)
            assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1
            store_job(conn, base)
            assert conn.execute("SELECT description FROM jobs").fetchone()[0] == detail["description"]
            path = os.path.join(folder, "out.csv")
            assert common.export_csv(conn, SOURCE, path) == 1
            with open(path, newline="", encoding="utf-8") as handle:
                rows = list(csv.reader(handle))
            assert rows[0] == common.CSV_COLUMNS and len(rows) == 2
            conn.close()
    check("database upsert description retention and CSV shape", database)

    def honesty():
        calls = []
        class Response:
            headers = {}
            def getcode(self): return 200
            def read(self): return b'{"totalFound":0,"content":[]}'
            def __enter__(self): return self
            def __exit__(self, *args): return False
        def fake_urlopen(request, timeout):
            calls.append((request, timeout))
            return Response()
        global _last_request
        _last_request = None
        with mock.patch("urllib.request.urlopen", fake_urlopen), mock.patch("time.sleep", lambda _: None):
            fetch("https://example.test/postings")
        assert calls[0][0].get_header("User-agent") == USER_AGENT and calls[0][1] == 30 and len(calls) == 1
    check("honest User-Agent and 30-second timeout on real wrapper", honesty)

    def no_retry():
        calls = []
        def denied(request, timeout):
            calls.append(request)
            raise urllib.error.HTTPError(request.full_url, 429, "Quota", {}, None)
        global _last_request
        _last_request = None
        with mock.patch("urllib.request.urlopen", denied), mock.patch("time.sleep", lambda _: None):
            try:
                fetch("https://example.test/postings")
                assert False, "429 did not stop"
            except BlockStop:
                pass
        assert len(calls) == 1
    check("HTTP 429 stops after one request without retry", no_retry)

    def blocked_main():
        with tempfile.TemporaryDirectory() as folder:
            fake, calls = fake_fetch_factory(blocked=True)
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(["--company", "Wise"], fetch_fn=fake, db_path=os.path.join(folder, "x.sqlite"), csv_path=os.path.join(folder, "x.csv"))
            assert code == 2 and len(calls) == 1 and os.path.exists(os.path.join(folder, "x.csv"))
            assert "exit code 2" in output.getvalue()
    check("blocked pipeline exits 2 and writes early CSV", blocked_main)

    def verification():
        with tempfile.TemporaryDirectory() as folder:
            calls = []
            def verifying(url):
                calls.append(url)
                raise BlockStop("Just a moment verification page")
            with redirect_stdout(io.StringIO()):
                code = main(["--company", "Wise"], fetch_fn=verifying, db_path=os.path.join(folder, "v.sqlite"), csv_path=os.path.join(folder, "v.csv"))
            assert code == 2 and len(calls) == 1
    check("verification stop exits 2 without a second request", verification)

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
    parser = argparse.ArgumentParser(description="Collect every current SmartRecruiters posting for employer identifiers.")
    parser.add_argument("--company", action="append", default=[], help="Case-sensitive company identifier; repeatable")
    parser.add_argument("--slug", action="append", default=[], help="Alias for --company; repeatable")
    parser.add_argument("--companies-file", help="UTF-8 CSV; company identifier in first column")
    parser.add_argument("--limit", type=int, default=0, help="Stop after N jobs per company")
    parser.add_argument("--pages", type=int, default=0, help="Stop after N list pages per company")
    parser.add_argument("--delay", type=float, default=MIN_DELAY, help=f"Seconds between requests; minimum {MIN_DELAY}")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    return parser


def main(argv=None, fetch_fn=None, db_path=None, csv_path=None):
    global REQUEST_DELAY
    args = build_parser().parse_args(argv)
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
    try:
        companies = read_companies(args.companies_file) if args.companies_file else []
        for company in args.company + args.slug:
            if company not in companies:
                companies.append(company)
        if not companies:
            print("ERROR: provide --company, --slug, or --companies-file", flush=True)
            return 1
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", flush=True)
        return 1
    conn = common.init_db(db_path or DB_FILE)
    output_csv = csv_path or CSV_FILE
    stored, new_count, stated_sum = [], 0, 0
    all_complete = True
    code = 0
    try:
        for company in companies:
            jobs, stated_total, complete = crawl_list(transport, company, args.limit, args.pages)
            stated_sum += stated_total
            all_complete = all_complete and complete
            for index, base in enumerate(jobs, 1):
                identifier = base["job_id"].rsplit(":", 1)[-1]
                text = transport(DETAIL_URL.format(company=company, job_id=identifier))
                job = parse_job_page(text, base)
                print(f"[{index}/{len(jobs)}] detail {identifier}: {job['title'][:60]}", flush=True)
                new_count += 0 if common.is_known(conn, SOURCE, job["job_id"]) else 1
                stored.append(store_job(conn, job))
            if complete:
                missing = closed_candidates(conn, company, {job["job_id"] for job in jobs})
                print(f"{company}: {len(missing)} previously stored jobs absent from this complete feed (closed candidates)", flush=True)
            else:
                print(f"{company}: partial run; closed-job check skipped", flush=True)
    except BlockStop as exc:
        print(f"STOP: {exc}; stopped for a block or quota, exit code 2", flush=True)
        code = 2
    except (FetchError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", flush=True)
        code = 1
    finally:
        export_and_summary(conn, output_csv, stored, new_count, stated_sum if stated_sum or all_complete else None, all_complete)
        conn.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
