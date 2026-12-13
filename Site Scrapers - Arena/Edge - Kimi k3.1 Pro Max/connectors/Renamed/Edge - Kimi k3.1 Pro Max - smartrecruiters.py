#!/usr/bin/env python3
"""SmartRecruiters connector, built only from recon pack R02. Python 3.10+."""
import sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common   # provides init_db, save_job, is_known, clean, money, export_csv, UNK, CSV_COLUMNS

import argparse
import contextlib
import csv
import datetime as dt
import io
import json
import re
import tempfile
import time
from typing import Any, Callable

import requests
from bs4 import BeautifulSoup

SOURCE = "smartrecruiters"
UA = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 0.5
TIMEOUT = 30
PAGE_SIZE = 100
BASE = "https://api.smartrecruiters.com/v1/companies"
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "smartrecruiters.sqlite")
CSV_FILE = os.path.join(HERE, "smartrecruiters_jobs.csv")
_DELAY = MIN_DELAY
_LAST_REQUEST = 0.0

SAMPLE_LIST = r'''{"id": "744000159404203", "name": "Senior Staff Software Engineer", "uuid": "f18e99d1-6768-4074-9e23-d09741ccd1b6", "jobAdId": "e6860489-9e0c-4628-ab7d-7ad69840c2fe", "defaultJobAd": true, "refNumber": "R9946", "company": {"identifier": "Wise", "name": "Wise"}, "releasedDate": "2026-11-03T14:52:33.620Z", "location": {"city": "Budapest", "country": "hu", "address": "Váci út, 80", "postalCode": "1133", "remote": false, "hybrid": true, "hybridDescription": "We are visiting the office twice per a week.", "fullLocation": "Budapest, , Hungary"}, "industry": {"id": "financial_services", "label": "Financial Services"}, "department": {}, "function": {"id": "engineering", "label": "Engineering"}, "typeOfEmployment": {"id": "permanent", "label": "Full-time"}, "experienceLevel": {"id": "mid_senior_level", "label": "Mid-Senior Level"}}'''
SAMPLE_DETAIL = r'''{"id":"744000159404203","name":"Senior Staff Software Engineer","postingUrl":"https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer","applyUrl":"https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer?oga=true","compensation":{"min":2700000,"max":3750000,"currency":"HUF","period":"MONTHLY"},"jobAd":{"sections":{"jobDescription":{"title":"Job Description","text":"<p><strong>The team you’ll be working with: Mitigation Platform Squad</strong></p><p>At Wise, we’re on a mission to make financial services faster, si...</p>"}}}}'''


class BlockedRun(Exception):
    pass


class FetchError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def blank_job() -> dict[str, Any]:
    return {key: ("" if key in ("posted_date", "closing_date") else common.UNK)
            for key in common.CSV_COLUMNS}


def html_text(value: Any) -> str:
    if not value:
        return ""
    soup = BeautifulSoup(str(value), "html.parser")
    for tag in soup.find_all(["br", "p", "li", "div", "h1", "h2", "h3", "h4", "tr"]):
        tag.append("\n")
    lines = [re.sub(r"[\t \xa0]+", " ", line).strip()
             for line in soup.get_text("").splitlines()]
    return "\n".join(line for line in lines if line)


def iso_prefix(value: Any) -> str:
    text = str(value or "")[:10]
    return text if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else ""


def format_location(location: Any) -> str:
    if not isinstance(location, dict) or not location.get("fullLocation"):
        return common.UNK
    parts = [part.strip() for part in str(location["fullLocation"]).split(",") if part.strip()]
    text = ", ".join(parts) if parts else common.UNK
    if location.get("remote") is True:
        text = "Remote" if text == common.UNK else text + "; Remote"
    return text


def format_salary(compensation: Any) -> str:
    if not isinstance(compensation, dict):
        return common.UNK
    required = ("min", "max", "currency", "period")
    if any(compensation.get(key) is None or compensation.get(key) == "" for key in required):
        return common.UNK
    periods = {"MONTHLY": "month", "YEARLY": "year", "HOURLY": "hour"}
    period_key = str(compensation["period"]).upper()
    if period_key not in periods:
        raise ValueError(f"Unsupported SmartRecruiters compensation period: {compensation['period']}")
    def number(value: Any) -> str:
        try:
            amount = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid SmartRecruiters compensation amount: {value}") from exc
        return f"{amount:,.0f}" if amount.is_integer() else f"{amount:,.2f}"
    return (f"{compensation['currency']} {number(compensation['min'])} - "
            f"{number(compensation['max'])} per {periods[period_key]}")


def parse_record(record: dict[str, Any], company_id: str) -> dict[str, Any]:
    posting_id = str(record.get("id") or "").strip()
    if not posting_id:
        raise ValueError("SmartRecruiters list record has no id; cannot construct job_id")
    company = record.get("company") if isinstance(record.get("company"), dict) else {}
    job = blank_job()
    job.update({
        "job_id": f"smartrecruiters:{company_id}:{posting_id}", "source": SOURCE,
        "title": str(record.get("name") or "").strip() or common.UNK,
        "company": str(company.get("name") or "").strip() or common.UNK,
        "location": format_location(record.get("location")), "salary": common.UNK,
        "description": common.UNK, "posted_date": iso_prefix(record.get("releasedDate")),
        "closing_date": "", "job_url": common.UNK, "apply_url": common.UNK,
        "raw_record": json.dumps(record, ensure_ascii=False, sort_keys=True),
    })
    return job


def parse_list_page(json_text: str, company_id: str) -> dict[str, Any]:
    try:
        payload = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"SmartRecruiters list response is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("content"), list):
        raise ValueError("SmartRecruiters list response lacks a content list")
    try:
        total = int(payload.get("totalFound", 0))
        offset = int(payload.get("offset", 0))
    except (TypeError, ValueError) as exc:
        raise ValueError("SmartRecruiters offset/totalFound must be integers") from exc
    return {"jobs": [parse_record(item, company_id) for item in payload["content"]],
            "total": total, "offset": offset}


def parse_job_page(json_text: str, base_job: dict[str, Any]) -> dict[str, Any]:
    try:
        detail = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"SmartRecruiters detail response is not valid JSON: {exc}") from exc
    if not isinstance(detail, dict):
        raise ValueError("SmartRecruiters detail response is not a JSON object")
    job = dict(base_job)
    job["salary"] = format_salary(detail.get("compensation"))
    job["job_url"] = str(detail.get("postingUrl") or "").strip() or job["job_url"]
    job["apply_url"] = str(detail.get("applyUrl") or "").strip() or job["apply_url"]
    job_ad = detail.get("jobAd") if isinstance(detail.get("jobAd"), dict) else {}
    sections = job_ad.get("sections") if isinstance(job_ad.get("sections"), dict) else {}
    parts = []
    for key in ("companyDescription", "jobDescription", "qualifications", "additionalInformation"):
        section = sections.get(key)
        if isinstance(section, dict):
            text = html_text(section.get("text"))
            if text:
                parts.append(text)
    job["description"] = "\n\n".join(parts) or common.UNK
    return job


def looks_like_verification(text: str) -> bool:
    sample = text[:200000].lower()
    return any(mark in sample for mark in (
        "<title>just a moment", "checking your browser", "verify you are human",
        "cf-chl-challenge", "attention required! | cloudflare",
    ))


def fetch(url: str) -> requests.Response:
    """The only internet-touching function: GET, honest UA, no retries."""
    global _LAST_REQUEST
    wait = _DELAY - (time.monotonic() - _LAST_REQUEST)
    if wait > 0:
        time.sleep(wait)
    _LAST_REQUEST = time.monotonic()
    try:
        response = requests.request("GET", url, headers={"User-Agent": UA}, timeout=TIMEOUT)
    except requests.RequestException as exc:
        raise FetchError(f"Request failed for {url}: {exc}") from exc
    if response.status_code in (403, 429, 503):
        raise BlockedRun(f"HTTP {response.status_code} from {url}; stopping without retry")
    if looks_like_verification(response.text):
        raise BlockedRun(f"Verification page detected at {url}; stopping without retry")
    if response.status_code >= 400:
        raise FetchError(f"HTTP {response.status_code} from {url}", response.status_code)
    return response


def live_transport(url: str) -> str:
    return fetch(url).text


def collect_jobs(company_id: str, transport: Callable[[str], str],
                 limit: int | None = None, pages: int | None = None) -> dict[str, Any]:
    jobs: list[dict[str, Any]] = []
    seen: set[str] = set()
    offset = 0
    total: int | None = None
    page = 0
    ended = False
    stopped_early = False
    while True:
        if pages is not None and page >= pages:
            stopped_early = True
            break
        url = f"{BASE}/{company_id}/postings?limit={PAGE_SIZE}&offset={offset}"
        parsed = parse_list_page(transport(url), company_id)
        page += 1
        total = parsed["total"]
        page_new = 0
        for job in parsed["jobs"]:
            if job["job_id"] in seen:
                continue
            seen.add(job["job_id"])
            jobs.append(job)
            page_new += 1
            if limit is not None and len(jobs) >= limit:
                stopped_early = True
                break
        print(f"[{len(jobs)}/{total}] page {page}: {len(parsed['jobs'])} jobs, {page_new} new", flush=True)
        if stopped_early:
            break
        offset += PAGE_SIZE
        if not parsed["jobs"] or offset >= total:
            ended = True
            break
    if total is not None and len(jobs) != total:
        print(f"WARNING collected {len(jobs)} of {total}; count differs (partial or changed feed)", flush=True)
    return {"jobs": jobs, "total": total, "pages": page,
            "complete": ended and not stopped_early}


def ensure_closure_table(conn: Any) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS connector_closed (
        source TEXT NOT NULL, job_id TEXT NOT NULL, closed_on TEXT NOT NULL,
        PRIMARY KEY(source, job_id))""")
    conn.commit()


def close_missing(conn: Any, company_id: str, jobs: list[dict[str, Any]]) -> int:
    ensure_closure_table(conn)
    prefix = f"smartrecruiters:{company_id}:"
    seen = {job["job_id"] for job in jobs}
    stored = [row[0] for row in conn.execute(
        "SELECT job_id FROM jobs WHERE source=?", (SOURCE,)).fetchall()
        if row[0].startswith(prefix)]
    closed = 0
    for job_id in stored:
        if job_id not in seen:
            conn.execute("INSERT OR REPLACE INTO connector_closed VALUES (?,?,?)",
                         (SOURCE, job_id, dt.date.today().isoformat()))
            closed += 1
    for job_id in seen:
        conn.execute("DELETE FROM connector_closed WHERE source=? AND job_id=?", (SOURCE, job_id))
    conn.commit()
    return closed


def run_employer(conn: Any, company_id: str, transport: Callable[[str], str],
                 limit: int | None, pages: int | None) -> dict[str, int]:
    result = collect_jobs(company_id, transport, limit, pages)
    jobs = result["jobs"]
    new_count = described = 0
    for index, base in enumerate(jobs, 1):
        posting_id = base["job_id"].rsplit(":", 1)[-1]
        raw = transport(f"{BASE}/{company_id}/postings/{posting_id}")
        job = parse_job_page(raw, base)
        is_new = not common.is_known(conn, SOURCE, job["job_id"])
        common.save_job(conn, job)
        new_count += int(is_new)
        described += int(job["description"] != common.UNK)
        print(f"[{index}/{len(jobs)}] {posting_id}: detail saved ({'new' if is_new else 'existing'})", flush=True)
    if result["complete"] and result["total"] == len(jobs):
        closed = close_missing(conn, company_id, jobs)
        print(f"Complete feed: marked {closed} missing jobs closed for {company_id}", flush=True)
    else:
        print("Partial or count-mismatched run: no jobs marked closed", flush=True)
    print(f"SUMMARY {company_id}: jobs collected {len(jobs)}, new {new_count}, with descriptions {described}; collected {len(jobs)} of {result['total']}", flush=True)
    return {"collected": len(jobs), "new": new_count, "described": described}


def read_companies_file(path: str) -> list[str]:
    companies = []
    with open(path, encoding="utf-8-sig") as handle:
        for raw in handle:
            line = raw.strip()
            if line and not line.startswith("#"):
                companies.append(re.split(r"\t|,|=", line, maxsplit=1)[0].strip())
    return [company for company in companies if company]


def demo() -> int:
    def fake(url: str) -> str:
        if url.endswith("/postings/744000159404203"):
            return SAMPLE_DETAIL
        return json.dumps({"offset": 0, "limit": 100, "totalFound": 1,
                           "content": [json.loads(SAMPLE_LIST)]})
    result = collect_jobs("Wise", fake)
    for base in result["jobs"]:
        job = parse_job_page(fake(f"{BASE}/Wise/postings/744000159404203"), base)
        print(json.dumps(job, ensure_ascii=False, sort_keys=True), flush=True)
    print("DEMO SUMMARY jobs collected 1, new 1, with descriptions 1; collected 1 of 1", flush=True)
    return 0


def selftest() -> int:
    checks = 0
    def check(name: str, function: Callable[[], None]) -> None:
        nonlocal checks
        try:
            function()
        except Exception as exc:
            print(f"FAIL - {name}: {exc}", flush=True)
            raise
        checks += 1
        print(f"ok {checks} - {name}", flush=True)

    real = parse_list_page(json.dumps({"offset": 0, "totalFound": 1,
                                       "content": [json.loads(SAMPLE_LIST)]}), "Wise")["jobs"][0]
    detailed = parse_job_page(SAMPLE_DETAIL, real)

    def fixture_real() -> None:
        expected = {
            "job_id": "smartrecruiters:Wise:744000159404203",
            "title": "Senior Staff Software Engineer", "company": "Wise",
            "location": "Budapest, Hungary", "salary": "HUF 2,700,000 - 3,750,000 per month",
            "posted_date": "2026-11-03", "closing_date": "",
            "job_url": "https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer",
            "apply_url": "https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer?oga=true",
        }
        for key, value in expected.items():
            assert detailed[key] == value, (key, detailed[key], value)
    check("R02 real LIST and DETAIL expected answers", fixture_real)

    def supplied_messy_cases() -> None:
        assert format_location({"fullLocation": "London, , United Kingdom"}) == "London, United Kingdom"
        assert format_location({}) == common.UNK
        assert format_salary(None) == common.UNK
        assert format_salary({"min": 30000, "max": 35000, "currency": "GBP", "period": "YEARLY"}) == "GBP 30,000 - 35,000 per year"
    check("R02 supplied messy location and salary cases", supplied_messy_cases)

    def description() -> None:
        assert detailed["description"].startswith("The team you’ll be working with: Mitigation Platform Squad")
        assert "At Wise, we’re on a mission" in detailed["description"]
        assert "<p>" not in detailed["description"] and "\n" in detailed["description"]
    check("detail jobAd HTML becomes plain paragraph text", description)

    def contract() -> None:
        for row in (real, detailed):
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("smartrecruiters:Wise:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == ""
                       for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
            assert row["salary"] and row["location"]
    check("12-key contract dates and valid raw JSON", contract)

    def more_edges() -> None:
        assert format_location({"fullLocation": "Paris, France", "remote": True}) == "Paris, France; Remote"
        record = json.loads(SAMPLE_LIST)
        record["location"] = {"remote": False}
        record["name"] = ""
        record["releasedDate"] = None
        row = parse_record(record, "Wise")
        assert row["location"] == common.UNK and row["title"] == common.UNK
        assert row["posted_date"] == "" and row["closing_date"] == "" and row["salary"] == common.UNK
        try:
            format_salary({"min": 1, "max": 2, "currency": "GBP", "period": "WEEKLY"})
        except ValueError as exc:
            assert "period" in str(exc)
        else:
            raise AssertionError("unknown salary period did not fail loudly")
    check("remote missing fields and unsupported period edge cases", more_edges)

    def make_records(start: int, count: int) -> list[dict[str, Any]]:
        output = []
        for number in range(start, start + count):
            item = dict(json.loads(SAMPLE_LIST))
            item["id"] = str(744000159404203 + number)
            output.append(item)
        return output

    def fake_transport(sizes: list[int], total: int, urls: list[str]) -> Callable[[str], str]:
        def fake(url: str) -> str:
            index = len(urls)
            urls.append(url)
            offset = index * 100
            return json.dumps({"offset": offset, "limit": 100, "totalFound": total,
                               "content": make_records(offset, sizes[index])})
        return fake

    def paging_ok() -> None:
        urls: list[str] = []
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = collect_jobs("Wise", fake_transport([100, 100, 50], 250, urls))
        assert len(result["jobs"]) == 250 and result["pages"] == 3 and result["complete"]
        assert len({row["job_id"] for row in result["jobs"]}) == 250
        assert [int(re.search(r"offset=(\d+)", url).group(1)) for url in urls] == [0, 100, 200]
        assert "WARNING" not in output.getvalue()
    check("paging visits offsets 0/100/200 for 250 jobs", paging_ok)

    def paging_warning() -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = collect_jobs("Wise", fake_transport([100, 100, 50], 260, []))
        assert len(result["jobs"]) == 250 and "WARNING collected 250 of 260" in output.getvalue()
    check("paging warns when totalFound is 260 but 250 arrive", paging_warning)

    def empty_content_stops() -> None:
        urls: list[str] = []
        with contextlib.redirect_stdout(io.StringIO()):
            result = collect_jobs("Wise", fake_transport([100], 250, urls), pages=1)
        assert result["pages"] == 1 and len(result["jobs"]) == 100 and not result["complete"]
        empty_urls: list[str] = []
        def empty(url: str) -> str:
            empty_urls.append(url)
            return json.dumps({"offset": 0, "totalFound": 999, "content": []})
        with contextlib.redirect_stdout(io.StringIO()):
            stopped = collect_jobs("Wise", empty)
        assert stopped["complete"] and len(empty_urls) == 1 and not stopped["jobs"]
    check("page limit and empty content stop paging", empty_content_stops)

    def database() -> None:
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "test.sqlite"))
            csv_path = os.path.join(folder, "test.csv")
            common.save_job(conn, detailed)
            common.save_job(conn, detailed)
            assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1
            common.save_job(conn, real)
            assert conn.execute("SELECT description FROM jobs").fetchone()[0] == detailed["description"]
            assert common.export_csv(conn, SOURCE, csv_path) == 1
            with open(csv_path, encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.reader(handle))
            assert rows[0] == common.CSV_COLUMNS and len(rows) == 2
            conn.close()
    check("SQLite upsert description preservation and CSV", database)

    class FakeResponse:
        def __init__(self, status: int, text: str):
            self.status_code, self.text = status, text

    def blocked_exit() -> None:
        global DB_FILE, CSV_FILE, _LAST_REQUEST
        old_db, old_csv = DB_FILE, CSV_FILE
        original_request, original_sleep = requests.request, time.sleep
        calls = []
        try:
            with tempfile.TemporaryDirectory() as folder:
                DB_FILE = os.path.join(folder, "b.sqlite")
                CSV_FILE = os.path.join(folder, "b.csv")
                def fake_request(method: str, url: str, **kwargs: Any) -> FakeResponse:
                    calls.append(kwargs)
                    return FakeResponse(403, "Forbidden")
                requests.request, time.sleep = fake_request, lambda seconds: None
                _LAST_REQUEST = 0.0
                with contextlib.redirect_stdout(io.StringIO()):
                    code = main(["--company", "Wise"])
                assert code == 2 and len(calls) == 1 and os.path.exists(CSV_FILE)
        finally:
            requests.request, time.sleep = original_request, original_sleep
            DB_FILE, CSV_FILE = old_db, old_csv
    check("403 exits 2 writes CSV and never retries", blocked_exit)

    def verification() -> None:
        global _LAST_REQUEST
        original_request, original_sleep = requests.request, time.sleep
        calls = []
        try:
            requests.request = lambda *args, **kwargs: (calls.append(1) or FakeResponse(200, "<title>Just a moment...</title>"))
            time.sleep = lambda seconds: None
            _LAST_REQUEST = 0.0
            try:
                fetch("https://example.invalid")
            except BlockedRun:
                pass
            else:
                raise AssertionError("verification page was not stopped")
            assert len(calls) == 1
        finally:
            requests.request, time.sleep = original_request, original_sleep
    check("verification page stops without retry", verification)

    def honesty() -> None:
        global _LAST_REQUEST
        original_request, original_sleep = requests.request, time.sleep
        captured: dict[str, Any] = {}
        try:
            def fake_request(method: str, url: str, **kwargs: Any) -> FakeResponse:
                captured.update(kwargs)
                return FakeResponse(200, "ok")
            requests.request, time.sleep = fake_request, lambda seconds: None
            _LAST_REQUEST = 0.0
            fetch("https://example.invalid")
            assert captured["headers"]["User-Agent"] == UA and captured["timeout"] == 30
        finally:
            requests.request, time.sleep = original_request, original_sleep
    check("honest User-Agent and 30-second timeout", honesty)

    def closure_rule() -> None:
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "c.sqlite"))
            common.save_job(conn, detailed)
            assert close_missing(conn, "Wise", []) == 1
            assert close_missing(conn, "Wise", [detailed]) == 0
            assert conn.execute("SELECT COUNT(*) FROM connector_closed").fetchone()[0] == 0
            conn.close()
    check("complete-feed closure bookkeeping is reversible", closure_rule)
    print(f"SELFTEST PASSED ({checks} checks)", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    global _DELAY
    parser = argparse.ArgumentParser(description="Collect SmartRecruiters employer feeds into SQLite and CSV")
    parser.add_argument("--limit", type=int, help="stop after N jobs per company")
    parser.add_argument("--pages", type=int, help="stop after N list pages per company")
    parser.add_argument("--delay", type=float, default=MIN_DELAY, help="seconds between requests (minimum 0.5)")
    parser.add_argument("--demo", action="store_true", help="run sample pipeline without internet or database")
    parser.add_argument("--selftest", action="store_true", help="run offline fixture and integration tests")
    parser.add_argument("--company", help="case-sensitive company identifier, for example Wise")
    parser.add_argument("--slug", help="alias for --company")
    parser.add_argument("--companies-file", help="UTF-8 file with one case-sensitive identifier per line")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.demo:
        return demo()
    if args.limit is not None and args.limit < 1 or args.pages is not None and args.pages < 1:
        print("ERROR --limit and --pages must be positive integers", flush=True)
        return 1
    if args.delay < MIN_DELAY:
        print(f"ERROR --delay may not be below {MIN_DELAY} seconds", flush=True)
        return 1
    if args.company and args.slug and args.company != args.slug:
        print("ERROR --company and --slug disagree; use only --company", flush=True)
        return 1
    _DELAY = args.delay
    companies = read_companies_file(args.companies_file) if args.companies_file else []
    if args.company or args.slug:
        companies.append(args.company or args.slug)
    companies = list(dict.fromkeys(companies))
    if not companies:
        print("ERROR provide --company COMPANY or --companies-file PATH", flush=True)
        return 1
    conn = common.init_db(DB_FILE)
    status = 0
    try:
        for company in companies:
            print(f"SmartRecruiters {company}: one list request per 100 jobs plus one detail request per job; delay {_DELAY}s", flush=True)
            run_employer(conn, company, live_transport, args.limit, args.pages)
    except BlockedRun as exc:
        print(f"BLOCKED: {exc}. No retry or workaround attempted.", flush=True)
        status = 2
    except (FetchError, ValueError, OSError, requests.RequestException) as exc:
        print(f"ERROR: {exc}", flush=True)
        status = 1
    finally:
        try:
            count = common.export_csv(conn, SOURCE, CSV_FILE)
            print(f"CSV written: {CSV_FILE} ({count} rows)", flush=True)
        finally:
            conn.close()
    return status


if __name__ == "__main__":
    sys.exit(main())
