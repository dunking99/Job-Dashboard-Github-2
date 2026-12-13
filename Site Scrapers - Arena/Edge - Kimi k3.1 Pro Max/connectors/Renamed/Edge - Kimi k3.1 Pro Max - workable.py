#!/usr/bin/env python3
"""Workable connector, built only from recon pack R01. Python 3.10+."""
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

SOURCE = "workable"
UA = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 0.5
TIMEOUT = 30
BASE = "https://apply.workable.com"
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "workable.sqlite")
CSV_FILE = os.path.join(HERE, "workable_jobs.csv")
_DELAY = MIN_DELAY
_LAST_REQUEST = 0.0

SAMPLE_LIST = r'''{"id": 6037118, "shortcode": "A57043FDA8", "title": "Junior Technical Project Manager - Engine by Starling", "remote": false, "location": {"city": "London", "country": "United Kingdom", "countryCode": "GB", "region": "England"}, "locations": [{"city": "London", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}], "state": "published", "isInternal": false, "code": "IC3", "published": "2026-11-03T00:00:00.000Z", "type": "full", "language": "en", "department": ["Engine by Starling", "Technology"], "accountUid": "e38f5710-8c23-45fa-b817-25db4de2b59a", "approvalStatus": "approved", "workplace": "hybrid"}'''
MESSY_LIST = r'''{"id": 6240364, "shortcode": "EB69241DF2", "title": "Red Team Operator (Cyber Resilience)", "remote": false, "location": {"city": "London", "country": "United Kingdom", "countryCode": "GB", "region": "England"}, "locations": [{"city": "London", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}, {"city": "Manchester", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}, {"city": "Cardiff", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "Wales"}, {"city": "Southampton", "country": "United Kingdom", "countryCode": "GB", "hidden": false, "region": "England"}, {"city": "Dublin", "country": "Ireland", "countryCode": "IE", "hidden": false, "region": "County Dublin"}], "state": "published", "isInternal": false, "code": "IC4", "published": "2026-11-02T00:00:00.000Z", "type": "full", "language": "en", "department": ["Technology", "Technology Risk & Controls"], "accountUid": "e38f5710-8c23-45fa-b817-25db4de2b59a", "approvalStatus": "approved", "workplace": "hybrid"}'''
SAMPLE_DETAIL = r'''{"shortcode":"A57043FDA8","title":"Junior Technical Project Manager - Engine by Starling","description":"<p>At Engine by Starling, we are on a mission to find and work with leading banks all around the world who have the ambition to build rapid growth businesses, on our technology.&nbsp;</p><p>Engine is ...</p>","requirements":"<p><strong>Ideally you will have:</strong></p><ul><li>End-to-end Project or Programme Management experience, ideally within a technology or financial services environment.</li><li>Proven experience wo...</li></ul>","benefits":"<ul><li>33 days holiday (including public holidays, which you can take when it works best for you)</li><li>An extra day’s holiday for your birthday</li><li>Annual leave is increased with length of ser...</li></ul>"}'''


class BlockedRun(Exception):
    """A block/quota response: caller must exit 2 without retrying."""


class FetchError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


def blank_job() -> dict[str, Any]:
    return {key: ("" if key in ("posted_date", "closing_date") else common.UNK)
            for key in common.CSV_COLUMNS}


def html_text(value: Any) -> str:
    """Strip HTML while retaining paragraph and list-item line breaks."""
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


def place_text(place: Any) -> str:
    if not isinstance(place, dict):
        return ""
    return ", ".join(str(place.get(key) or "").strip()
                     for key in ("city", "country") if str(place.get(key) or "").strip())


def location_text(record: dict[str, Any]) -> str:
    source = record.get("locations") or ([record.get("location")] if record.get("location") else [])
    places = [place_text(item) for item in source]
    places = [item for item in places if item]
    if record.get("remote") is True:
        places.append("Remote")
    return "; ".join(places) if places else common.UNK


def parse_record(record: dict[str, Any], slug: str, company: str) -> dict[str, Any]:
    shortcode = str(record.get("shortcode") or "").strip()
    if not shortcode:
        raise ValueError("Workable list record has no shortcode; cannot construct job_id")
    job = blank_job()
    url = f"{BASE}/{slug}/j/{shortcode}/"
    job.update({
        "job_id": f"workable:{slug}:{shortcode}", "source": SOURCE,
        "title": str(record.get("title") or "").strip() or common.UNK,
        "company": company.strip() or slug, "location": location_text(record),
        "salary": common.UNK, "description": common.UNK,
        "posted_date": iso_prefix(record.get("published")), "closing_date": "",
        "job_url": url, "apply_url": url,
        "raw_record": json.dumps(record, ensure_ascii=False, sort_keys=True),
    })
    return job


def parse_list_page(json_text: str, slug: str, company: str) -> dict[str, Any]:
    try:
        payload = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Workable list response is not valid JSON: {exc}") from exc
    if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
        raise ValueError("Workable list response lacks a results list")
    return {
        "jobs": [parse_record(item, slug, company) for item in payload["results"]],
        "total": payload.get("total"), "next_page": payload.get("nextPage"),
    }


def parse_job_page(json_text: str, base_job: dict[str, Any]) -> dict[str, Any]:
    try:
        detail = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Workable detail response is not valid JSON: {exc}") from exc
    if not isinstance(detail, dict):
        raise ValueError("Workable detail response is not a JSON object")
    job = dict(base_job)
    parts = [html_text(detail.get(key)) for key in ("description", "requirements", "benefits")]
    job["description"] = "\n\n".join(part for part in parts if part) or common.UNK
    return job


def looks_like_verification(text: str) -> bool:
    sample = text[:200000].lower()
    return any(mark in sample for mark in (
        "<title>just a moment", "checking your browser", "verify you are human",
        "cf-chl-challenge", "attention required! | cloudflare",
    ))


def fetch(url: str, method: str = "GET", payload: dict[str, Any] | None = None,
          allow_404: bool = False) -> requests.Response:
    """The only internet-touching function. Never retries or evades a block."""
    global _LAST_REQUEST
    wait = _DELAY - (time.monotonic() - _LAST_REQUEST)
    if wait > 0:
        time.sleep(wait)
    headers = {"User-Agent": UA}
    kwargs: dict[str, Any] = {"headers": headers, "timeout": TIMEOUT}
    if method == "POST":
        headers["Content-Type"] = "application/json"
        kwargs["json"] = payload if payload is not None else {}
    _LAST_REQUEST = time.monotonic()
    try:
        response = requests.request(method, url, **kwargs)
    except requests.RequestException as exc:
        raise FetchError(f"Request failed for {url}: {exc}") from exc
    if response.status_code in (403, 429, 503):
        raise BlockedRun(f"HTTP {response.status_code} from {url}; stopping without retry")
    if looks_like_verification(response.text):
        raise BlockedRun(f"Verification page detected at {url}; stopping without retry")
    if response.status_code == 404 and allow_404:
        return response
    if response.status_code >= 400:
        raise FetchError(f"HTTP {response.status_code} from {url}", response.status_code)
    return response


def live_transport(url: str, method: str = "GET", payload: dict[str, Any] | None = None) -> str:
    is_list = method == "POST"
    response = fetch(url, method, payload, allow_404=is_list)
    if response.status_code == 404 and is_list:
        return '{"results":[],"total":0}'
    return response.text


def collect_jobs(slug: str, company: str, transport: Callable[..., str],
                 limit: int | None = None, pages: int | None = None) -> dict[str, Any]:
    jobs: list[dict[str, Any]] = []
    seen: set[str] = set()
    seen_tokens: set[str] = set()
    token: str | None = None
    total: int | None = None
    page = 0
    ended = False
    stopped_early = False
    while True:
        if pages is not None and page >= pages:
            stopped_early = True
            break
        body: dict[str, Any] = {"query": "", "location": [], "department": [],
                                "worktype": [], "remote": []}
        if token:
            body["token"] = token
        raw = transport(f"{BASE}/api/v3/accounts/{slug}/jobs", "POST", body)
        parsed = parse_list_page(raw, slug, company)
        page += 1
        if total is None and parsed["total"] is not None:
            try:
                total = int(parsed["total"])
            except (TypeError, ValueError) as exc:
                raise ValueError("Workable total is not an integer") from exc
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
        shown_total = total if total is not None else "?"
        print(f"[{len(jobs)}/{shown_total}] page {page}: {len(parsed['jobs'])} jobs, {page_new} new", flush=True)
        if stopped_early:
            break
        next_page = parsed["next_page"]
        if not next_page:
            ended = True
            break
        if not parsed["jobs"]:
            raise ValueError("Workable returned nextPage with an empty results page; refusing to loop")
        if next_page in seen_tokens:
            raise ValueError("Workable repeated a nextPage token; refusing to loop")
        seen_tokens.add(str(next_page))
        token = str(next_page)
    if total is not None and len(jobs) != total:
        print(f"WARNING collected {len(jobs)} of {total}; count differs (partial or changed feed)", flush=True)
    return {"jobs": jobs, "total": total, "pages": page,
            "complete": ended and not stopped_early}


def ensure_closure_table(conn: Any) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS connector_closed (
        source TEXT NOT NULL, job_id TEXT NOT NULL, closed_on TEXT NOT NULL,
        PRIMARY KEY(source, job_id))""")
    conn.commit()


def close_missing(conn: Any, slug: str, jobs: list[dict[str, Any]]) -> int:
    """Close only after a complete, count-matching employer feed."""
    ensure_closure_table(conn)
    prefix = f"workable:{slug}:"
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


def run_employer(conn: Any, slug: str, company: str, transport: Callable[..., str],
                 limit: int | None, pages: int | None) -> dict[str, int]:
    result = collect_jobs(slug, company, transport, limit, pages)
    jobs = result["jobs"]
    new_count = 0
    described = 0
    for index, base in enumerate(jobs, 1):
        code = base["job_id"].rsplit(":", 1)[-1]
        raw = transport(f"{BASE}/api/v2/accounts/{slug}/jobs/{code}", "GET", None)
        job = parse_job_page(raw, base)
        is_new = not common.is_known(conn, SOURCE, job["job_id"])
        common.save_job(conn, job)
        new_count += int(is_new)
        described += int(job["description"] != common.UNK)
        print(f"[{index}/{len(jobs)}] {code}: detail saved ({'new' if is_new else 'existing'})", flush=True)
    if result["complete"] and result["total"] == len(jobs):
        closed = close_missing(conn, slug, jobs)
        print(f"Complete feed: marked {closed} missing jobs closed for {slug}", flush=True)
    else:
        print("Partial or count-mismatched run: no jobs marked closed", flush=True)
    total = result["total"] if result["total"] is not None else "unknown"
    print(f"SUMMARY {slug}: jobs collected {len(jobs)}, new {new_count}, with descriptions {described}; collected {len(jobs)} of {total}", flush=True)
    return {"collected": len(jobs), "new": new_count, "described": described}


def read_companies_file(path: str) -> list[tuple[str, str]]:
    entries: list[tuple[str, str]] = []
    with open(path, encoding="utf-8-sig") as handle:
        for number, raw in enumerate(handle, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            parts = re.split(r"\t|,|=", line, maxsplit=1)
            slug = parts[0].strip()
            if not slug:
                raise ValueError(f"Empty slug on line {number} of {path}")
            entries.append((slug, parts[1].strip() if len(parts) > 1 and parts[1].strip() else slug))
    return entries


def demo() -> int:
    records = [json.loads(SAMPLE_LIST), json.loads(MESSY_LIST)]
    details = {"A57043FDA8": SAMPLE_DETAIL,
               "EB69241DF2": json.dumps({"description": "<p>Red team detail demo.</p>"})}
    def fake(url: str, method: str = "GET", payload: dict[str, Any] | None = None) -> str:
        if method == "POST":
            return json.dumps({"results": records, "total": 2})
        return details[url.rsplit("/", 1)[-1]]
    result = collect_jobs("starling-bank", "Starling Bank", fake)
    for base in result["jobs"]:
        code = base["job_id"].rsplit(":", 1)[-1]
        job = parse_job_page(fake(f"{BASE}/api/v2/accounts/starling-bank/jobs/{code}"), base)
        print(json.dumps(job, ensure_ascii=False, sort_keys=True), flush=True)
    print(f"DEMO SUMMARY jobs collected {len(result['jobs'])}, new {len(result['jobs'])}, with descriptions {len(result['jobs'])}; collected {len(result['jobs'])} of 2", flush=True)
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

    real = parse_list_page(json.dumps({"results": [json.loads(SAMPLE_LIST)], "total": 1}),
                           "starling-bank", "Starling Bank")["jobs"][0]
    messy = parse_record(json.loads(MESSY_LIST), "starling-bank", "Starling Bank")
    detailed = parse_job_page(SAMPLE_DETAIL, real)

    def fixture_real() -> None:
        expected = {"job_id": "workable:starling-bank:A57043FDA8",
                    "title": "Junior Technical Project Manager - Engine by Starling",
                    "company": "Starling Bank", "location": "London, United Kingdom",
                    "salary": common.UNK, "posted_date": "2026-11-03", "closing_date": "",
                    "job_url": "https://apply.workable.com/starling-bank/j/A57043FDA8/"}
        for key, value in expected.items():
            assert real[key] == value, (key, real[key], value)
        assert real["apply_url"] == expected["job_url"]
    check("R01 real LIST record expected answers", fixture_real)
    check("R01 messy multi-country locations and date", lambda: (
        (_ for _ in ()).throw(AssertionError(messy["location"])) if messy["location"] != "London, United Kingdom; Manchester, United Kingdom; Cardiff, United Kingdom; Southampton, United Kingdom; Dublin, Ireland" else None,
        (_ for _ in ()).throw(AssertionError(messy["posted_date"])) if messy["posted_date"] != "2026-11-02" else None))

    def detail_sections() -> None:
        assert detailed["description"].startswith("At Engine by Starling")
        assert "Ideally you will have:" in detailed["description"]
        assert "33 days holiday" in detailed["description"]
        assert "<p>" not in detailed["description"] and "\n" in detailed["description"]
    check("detail joins description requirements benefits as text", detail_sections)

    def contract() -> None:
        for row in (real, messy, detailed):
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("workable:starling-bank:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == ""
                       for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
            assert row["title"] and row["salary"]
    check("12-key row contract and valid raw JSON", contract)

    def edge_cases() -> None:
        fallback = dict(json.loads(SAMPLE_LIST), locations=[], remote=True, title="  ")
        row = parse_record(fallback, "slug-without-name", "")
        assert row["location"] == "London, United Kingdom; Remote"
        assert row["company"] == "slug-without-name" and row["title"] == common.UNK
        empty = dict(json.loads(SAMPLE_LIST), locations=[], location={}, remote=False, published=None)
        row2 = parse_record(empty, "s", "c")
        assert row2["location"] == common.UNK and row2["salary"] == common.UNK
        assert row2["posted_date"] == "" and row2["closing_date"] == ""
    check("empty fields fallback location remote and dates", edge_cases)

    def missing_shortcode() -> None:
        try:
            parse_record({"title": "No id"}, "s", "c")
        except ValueError as exc:
            assert "shortcode" in str(exc)
        else:
            raise AssertionError("missing shortcode did not fail loudly")
    check("missing shortcode fails loudly", missing_shortcode)

    def fake_transport(page_records: list[list[dict[str, Any]]], total: int, calls: list[dict[str, Any]]) -> Callable[..., str]:
        def fake(url: str, method: str = "GET", payload: dict[str, Any] | None = None) -> str:
            index = len(calls)
            calls.append(dict(payload or {}))
            body = {"results": page_records[index], "total": total}
            if index < len(page_records) - 1:
                body["nextPage"] = f"token-{index + 1}"
            return json.dumps(body)
        return fake

    def make_records(start: int, count: int) -> list[dict[str, Any]]:
        output = []
        for number in range(start, start + count):
            item = dict(json.loads(SAMPLE_LIST))
            item["shortcode"] = f"CODE{number:03d}"
            output.append(item)
        return output

    def paging_ok() -> None:
        calls: list[dict[str, Any]] = []
        transport = fake_transport([make_records(0, 10), make_records(10, 10), make_records(20, 5)], 25, calls)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = collect_jobs("s", "c", transport)
        assert len(result["jobs"]) == 25 and result["pages"] == 3 and result["complete"]
        assert len({row["job_id"] for row in result["jobs"]}) == 25
        assert calls[1]["token"] == "token-1" and calls[2]["token"] == "token-2"
        assert "WARNING" not in output.getvalue()
    check("paging visits 10/10/5 pages with opaque tokens", paging_ok)

    def paging_warning() -> None:
        transport = fake_transport([make_records(0, 10), make_records(10, 10), make_records(20, 5)], 30, [])
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = collect_jobs("s", "c", transport)
        assert len(result["jobs"]) == 25 and "WARNING collected 25 of 30" in output.getvalue()
    check("paging prints stated-total mismatch warning", paging_warning)

    def early_page_stop() -> None:
        transport = fake_transport([make_records(0, 10), make_records(10, 10), make_records(20, 5)], 25, [])
        with contextlib.redirect_stdout(io.StringIO()):
            result = collect_jobs("s", "c", transport, pages=1)
        assert len(result["jobs"]) == 10 and result["pages"] == 1 and not result["complete"]
    check("--pages stops and prevents closure eligibility", early_page_stop)

    def database() -> None:
        with tempfile.TemporaryDirectory() as folder:
            db_path = os.path.join(folder, "test.sqlite")
            csv_path = os.path.join(folder, "test.csv")
            conn = common.init_db(db_path)
            common.save_job(conn, detailed)
            common.save_job(conn, detailed)
            assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1
            common.save_job(conn, real)
            stored = conn.execute("SELECT description FROM jobs").fetchone()[0]
            assert stored == detailed["description"] and stored != common.UNK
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
        calls: list[dict[str, Any]] = []
        original_request, original_sleep = requests.request, time.sleep
        try:
            with tempfile.TemporaryDirectory() as folder:
                DB_FILE, CSV_FILE = os.path.join(folder, "b.sqlite"), os.path.join(folder, "b.csv")
                def fake_request(method: str, url: str, **kwargs: Any) -> FakeResponse:
                    calls.append(kwargs)
                    return FakeResponse(403, "Forbidden")
                requests.request, time.sleep = fake_request, lambda seconds: None
                _LAST_REQUEST = 0.0
                with contextlib.redirect_stdout(io.StringIO()):
                    code = main(["--slug", "fake"])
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
            assert captured["headers"]["User-Agent"] == UA
            assert captured["timeout"] == 30
        finally:
            requests.request, time.sleep = original_request, original_sleep
    check("honest User-Agent and 30-second timeout", honesty)

    def closure_rule() -> None:
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "c.sqlite"))
            common.save_job(conn, real)
            assert close_missing(conn, "starling-bank", []) == 1
            assert conn.execute("SELECT COUNT(*) FROM connector_closed").fetchone()[0] == 1
            assert close_missing(conn, "starling-bank", [real]) == 0
            assert conn.execute("SELECT COUNT(*) FROM connector_closed").fetchone()[0] == 0
            conn.close()
    check("complete-feed closure bookkeeping is reversible", closure_rule)
    print(f"SELFTEST PASSED ({checks} checks)", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    global _DELAY
    parser = argparse.ArgumentParser(description="Collect Workable employer feeds into SQLite and CSV")
    parser.add_argument("--limit", type=int, help="stop after N jobs per employer")
    parser.add_argument("--pages", type=int, help="stop after N list pages per employer")
    parser.add_argument("--delay", type=float, default=MIN_DELAY, help="seconds between requests (minimum 0.5)")
    parser.add_argument("--demo", action="store_true", help="run sample pipeline without internet or database")
    parser.add_argument("--selftest", action="store_true", help="run offline fixture and integration tests")
    parser.add_argument("--slug", help="Workable employer slug")
    parser.add_argument("--company", help="display name for --slug (defaults to the slug)")
    parser.add_argument("--companies-file", help="UTF-8 lines: slug,Display Name (or slug=name / tab)")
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
    _DELAY = args.delay
    entries = read_companies_file(args.companies_file) if args.companies_file else []
    if args.slug:
        entries.append((args.slug, args.company or args.slug))
    if not entries:
        print("ERROR provide --slug SLUG or --companies-file PATH", flush=True)
        return 1
    conn = common.init_db(DB_FILE)
    status = 0
    try:
        for slug, company in entries:
            print(f"Workable {slug}: one list request per 10 jobs plus one detail request per job; delay {_DELAY}s", flush=True)
            run_employer(conn, slug, company, live_transport, args.limit, args.pages)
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
