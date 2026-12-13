#!/usr/bin/env python3
"""W4MP connector, built only from recon pack R07. Python 3.10+."""
import sys, os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common   # provides init_db, save_job, is_known, clean, money, export_csv, UNK, CSV_COLUMNS

import argparse
import contextlib
import csv
import datetime as dt
import html as html_lib
import io
import json
import re
import tempfile
import time
from typing import Any, Callable
from urllib.parse import parse_qs, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

SOURCE = "w4mp"
UA = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 1.0
TIMEOUT = 30
BASE = "https://www.w4mpjobs.org"
LIST_URL = BASE + "/SearchJobs.aspx?search=alljobs"
NEXT_TARGET = "ctl00$MainContent$DataPager1$ctl02$ctl00"
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "w4mp.sqlite")
CSV_FILE = os.path.join(HERE, "w4mp_jobs.csv")
_DELAY = MIN_DELAY
_LAST_REQUEST = 0.0

SAMPLE_CARD = r'''<div itemscope itemtype="http://schema.org/JobPosting">
 <div class="jobadvertdetailbox" id="jobid"><strong><a href="JobDetails.aspx?jobid=100635" title="Look at full details of this job">100635</a></strong>/<span itemprop="title">Digital Campaign Manager</span>, for <span itemprop="hiringOrganization">Somerset Conservatives</span></div>
 <div class="jobadvertdetailbox" id="location" itemprop="jobLocation">Location: Somerset</div>
 <div class="jobadvertdetailbox" id="salary" itemprop="baseSalary">Salary: competitive</div>
 <div class="jobadvertdetailbox" id="dates">Posted on <span itemprop="datePosted">2 November 2026</span>, closes on 12 November 2026</div>
</div>'''
HIDDEN_FIELDS = r'''<input type="hidden" name="__VIEWSTATE" value="view&amp;state"><input type="hidden" name="__EVENTVALIDATION" value="event&amp;validation"><input type="hidden" name="__VIEWSTATEGENERATOR" value="generator">'''
NEXT_LINK = r'''<a href="javascript:__doPostBack('ctl00$MainContent$DataPager1$ctl02$ctl00','')">Next Page</a>'''
SAMPLE_LIST_PAGE = "<html><body>114 jobs" + HIDDEN_FIELDS + SAMPLE_CARD + NEXT_LINK + "</body></html>"
SAMPLE_JOB = r'''<html><body><h1>Job Details</h1>
<div>Reference : 100635</div><div>Date Added : 2 November 2026</div>
<div>Closing Date : 12 November 2026</div><div>Job Title : Digital Campaign Manager</div>
<div>Working For : Somerset Conservatives</div><div>Location : Somerset</div>
<div>Salary : competitive</div><div>Length of Contract : Until May 2027</div>
<h2>Job Details</h2><p>Somerset Conservatives are looking for an ambitious, creative and motivated Digital Campaign Manager to help deliver a high-impact digital campaign ahead of the May 2027 local elections.</p>
<p>Campaign &amp; communications experience is useful.</p></body></html>'''

MONTHS = {name.lower(): number for number, name in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], 1)}


class BlockedRun(Exception):
    pass


class FetchError(Exception):
    pass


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


def english_date(value: Any) -> str:
    match = re.fullmatch(r"\s*(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})\s*", str(value or ""))
    if not match or match.group(2).lower() not in MONTHS:
        return ""
    try:
        return dt.date(int(match.group(3)), MONTHS[match.group(2).lower()], int(match.group(1))).isoformat()
    except ValueError:
        return ""


def after_label(value: Any, label: str) -> str:
    text = str(value or "").strip()
    return text[len(label):].strip() if text.startswith(label) else text


def parse_card(card: Any) -> dict[str, Any]:
    link = card.select_one(".jobadvertdetailbox a[href]")
    if link is None:
        raise ValueError("W4MP JobPosting wrapper has no JobDetails link")
    href = link.get("href", "")
    query = parse_qs(urlparse(href).query)
    job_id = str(query.get("jobid", [""])[0]).strip()
    if not re.fullmatch(r"\d+", job_id):
        raise ValueError(f"W4MP JobDetails link has no numeric jobid: {href}")
    title_node = card.select_one('[itemprop="title"]')
    company_node = card.select_one('[itemprop="hiringOrganization"]')
    location_node = card.select_one('[itemprop="jobLocation"]')
    salary_node = card.select_one('[itemprop="baseSalary"]')
    posted_node = card.select_one('[itemprop="datePosted"]')
    closing = ""
    for node in card.select(".jobadvertdetailbox"):
        text = node.get_text(" ", strip=True)
        match = re.search(r"closes on\s+(\d{1,2}\s+[A-Za-z]+\s+\d{4})", text, re.I)
        if match:
            closing = english_date(match.group(1))
            break
    job_url = urljoin(BASE + "/", href)
    job = blank_job()
    job.update({
        "job_id": f"w4mp:{job_id}", "source": SOURCE,
        "title": title_node.get_text(" ", strip=True) if title_node else common.UNK,
        "company": company_node.get_text(" ", strip=True) if company_node else common.UNK,
        "location": after_label(location_node.get_text(" ", strip=True), "Location:") if location_node else common.UNK,
        "salary": (after_label(salary_node.get_text(" ", strip=True), "Salary:") or common.UNK) if salary_node else common.UNK,
        "description": common.UNK,
        "posted_date": english_date(posted_node.get_text(" ", strip=True)) if posted_node else "",
        "closing_date": closing, "job_url": job_url, "apply_url": job_url,
        "raw_record": json.dumps({"job_id": job_id, "card_html": str(card),
                                  "length_of_contract": ""}, ensure_ascii=False),
    })
    if not job["title"]:
        job["title"] = common.UNK
    if not job["company"]:
        job["company"] = common.UNK
    if not job["location"]:
        job["location"] = common.UNK
    return job


def hidden_fields(soup: BeautifulSoup, required: bool = False) -> dict[str, str]:
    fields: dict[str, str] = {}
    for name in ("__VIEWSTATE", "__EVENTVALIDATION", "__VIEWSTATEGENERATOR"):
        node = soup.find("input", attrs={"name": name, "type": "hidden"})
        if node is not None:
            fields[name] = html_lib.unescape(node.get("value", ""))
        elif required:
            raise ValueError(f"W4MP postback requires hidden field {name}, but it is missing")
    return fields


def next_page(soup: BeautifulSoup) -> tuple[str, str] | None:
    for link in soup.find_all("a", href=True):
        if "next page" not in link.get_text(" ", strip=True).lower():
            continue
        href = html_lib.unescape(link["href"])
        match = re.search(r"__doPostBack\('([^']+)','([^']*)'\)", href)
        if not match:
            raise ValueError("W4MP Next Page link does not contain the expected __doPostBack target")
        return match.group(1), match.group(2)
    return None


def parse_list_page(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.find_all(attrs={"itemtype": "http://schema.org/JobPosting"})
    match = re.search(r"\b([\d,]+)\s+jobs\b", soup.get_text(" ", strip=True), re.I)
    return {"jobs": [parse_card(card) for card in cards],
            "total": int(match.group(1).replace(",", "")) if match else None,
            "hidden": hidden_fields(soup), "next": next_page(soup)}


def parse_job_page(html: str, base_job: dict[str, Any]) -> dict[str, Any]:
    text = html_text(html)
    lines = text.splitlines()
    labels = {"Reference": "reference", "Date Added": "date_added", "Closing Date": "closing_date",
              "Job Title": "title", "Working For": "company", "Location": "location",
              "Salary": "salary", "Length of Contract": "length_of_contract"}
    meta: dict[str, str] = {}
    for line in lines:
        for label, key in labels.items():
            match = re.match(rf"^{re.escape(label)}\s*:\s*(.*)$", line, re.I)
            if match:
                meta[key] = match.group(1).strip()
    if meta.get("reference") and meta["reference"] != base_job["job_id"].split(":", 1)[1]:
        raise ValueError(f"W4MP detail reference {meta['reference']} does not match requested {base_job['job_id']}")
    headings = [index for index, line in enumerate(lines) if line == "Job Details"]
    if len(headings) < 2:
        raise ValueError("W4MP detail page lacks the second 'Job Details' heading; cannot locate advert text")
    description = "\n".join(lines[headings[1] + 1:]).strip()
    job = dict(base_job)
    job["title"] = meta.get("title") or common.UNK
    job["company"] = meta.get("company") or common.UNK
    job["location"] = meta.get("location") or common.UNK
    job["salary"] = meta.get("salary") or common.UNK
    job["posted_date"] = english_date(meta.get("date_added"))
    job["closing_date"] = english_date(meta.get("closing_date"))
    job["description"] = description or common.UNK
    raw = json.loads(base_job["raw_record"])
    raw["length_of_contract"] = meta.get("length_of_contract", "")
    raw["detail_reference"] = meta.get("reference", "")
    job["raw_record"] = json.dumps(raw, ensure_ascii=False, sort_keys=True)
    return job


def looks_like_verification(text: str) -> bool:
    sample = text[:200000].lower()
    return any(mark in sample for mark in (
        "<title>just a moment", "checking your browser", "verify you are human",
        "cf-chl-challenge", "attention required! | cloudflare",
    ))


def fetch(url: str, method: str = "GET", data: dict[str, str] | None = None) -> requests.Response:
    """The only internet-touching function. Supports the observed ASP.NET POST only."""
    global _LAST_REQUEST
    wait = _DELAY - (time.monotonic() - _LAST_REQUEST)
    if wait > 0:
        time.sleep(wait)
    headers = {"User-Agent": UA}
    kwargs: dict[str, Any] = {"headers": headers, "timeout": TIMEOUT}
    if method == "POST":
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        kwargs["data"] = data or {}
    _LAST_REQUEST = time.monotonic()
    try:
        response = requests.request(method, url, **kwargs)
    except requests.RequestException as exc:
        raise FetchError(f"Request failed for {url}: {exc}") from exc
    if response.status_code in (403, 429, 503):
        raise BlockedRun(f"HTTP {response.status_code} from {url}; stopping without retry")
    if looks_like_verification(response.text):
        raise BlockedRun(f"Verification page detected at {url}; stopping without retry")
    if response.status_code >= 400:
        raise FetchError(f"HTTP {response.status_code} from {url}")
    return response


def live_transport(url: str, method: str = "GET", data: dict[str, str] | None = None) -> str:
    return fetch(url, method, data).text


def collect_jobs(transport: Callable[..., str], limit: int | None = None,
                 pages: int | None = None) -> dict[str, Any]:
    jobs: list[dict[str, Any]] = []
    seen: set[str] = set()
    total: int | None = None
    page = 0
    ended = stopped_early = False
    method = "GET"
    post_data: dict[str, str] | None = None
    while True:
        if pages is not None and page >= pages:
            stopped_early = True
            break
        parsed = parse_list_page(transport(LIST_URL, method, post_data))
        page += 1
        if parsed["total"] is not None:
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
        print(f"[{len(jobs)}/{total if total is not None else '?'}] page {page}: {len(parsed['jobs'])} jobs, {page_new} new", flush=True)
        if stopped_early:
            break
        if not parsed["next"]:
            ended = True
            break
        if not parsed["jobs"] or page_new == 0:
            raise ValueError(f"W4MP page {page} has a Next Page link but no new cards; refusing to post back repeatedly")
        target, argument = parsed["next"]
        # Re-read all three hidden fields from this exact page for the next POST.
        post_data = dict(parsed["hidden"])
        missing = {"__VIEWSTATE", "__EVENTVALIDATION", "__VIEWSTATEGENERATOR"} - set(post_data)
        if missing:
            raise ValueError("W4MP postback missing hidden fields: " + ", ".join(sorted(missing)))
        post_data["__EVENTTARGET"] = target
        post_data["__EVENTARGUMENT"] = argument
        method = "POST"
    if total is not None and len(jobs) != total:
        print(f"WARNING collected {len(jobs)} of {total}; count differs (partial or changed feed)", flush=True)
    return {"jobs": jobs, "total": total, "pages": page,
            "complete": ended and not stopped_early}


def ensure_closure_table(conn: Any) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS connector_closed (
        source TEXT NOT NULL, job_id TEXT NOT NULL, closed_on TEXT NOT NULL,
        PRIMARY KEY(source, job_id))""")
    conn.commit()


def close_missing(conn: Any, jobs: list[dict[str, Any]]) -> int:
    ensure_closure_table(conn)
    seen = {job["job_id"] for job in jobs}
    stored = [row[0] for row in conn.execute("SELECT job_id FROM jobs WHERE source=?", (SOURCE,))]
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


def run(conn: Any, transport: Callable[..., str], limit: int | None,
        pages: int | None) -> dict[str, int]:
    result = collect_jobs(transport, limit, pages)
    new_count = described = 0
    for index, base in enumerate(result["jobs"], 1):
        job = parse_job_page(transport(base["job_url"], "GET", None), base)
        is_new = not common.is_known(conn, SOURCE, job["job_id"])
        common.save_job(conn, job)
        new_count += int(is_new)
        described += int(job["description"] != common.UNK)
        print(f"[{index}/{len(result['jobs'])}] {job['job_id']}: detail saved ({'new' if is_new else 'existing'})", flush=True)
    if result["complete"] and result["total"] == len(result["jobs"]):
        print(f"Complete feed: marked {close_missing(conn, result['jobs'])} missing jobs closed", flush=True)
    else:
        print("Partial or count-mismatched run: no jobs marked closed", flush=True)
    total = result["total"] if result["total"] is not None else "unknown"
    print(f"SUMMARY jobs collected {len(result['jobs'])}, new {new_count}, with descriptions {described}; collected {len(result['jobs'])} of {total}", flush=True)
    return {"collected": len(result["jobs"]), "new": new_count, "described": described}


def demo() -> int:
    last_page = "<html><body>1 jobs" + HIDDEN_FIELDS + SAMPLE_CARD + "</body></html>"
    def fake(url: str, method: str = "GET", data: dict[str, str] | None = None) -> str:
        return last_page if "SearchJobs.aspx" in url else SAMPLE_JOB
    result = collect_jobs(fake)
    for base in result["jobs"]:
        print(json.dumps(parse_job_page(fake(base["job_url"]), base), ensure_ascii=False, sort_keys=True), flush=True)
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

    parsed = parse_list_page(SAMPLE_LIST_PAGE)
    real = parsed["jobs"][0]
    detailed = parse_job_page(SAMPLE_JOB, real)

    def fixture_real() -> None:
        expected = {"job_id": "w4mp:100635", "title": "Digital Campaign Manager",
                    "company": "Somerset Conservatives", "location": "Somerset",
                    "salary": "competitive", "posted_date": "2026-11-02", "closing_date": "2026-11-12",
                    "job_url": "https://www.w4mpjobs.org/JobDetails.aspx?jobid=100635"}
        for key, value in expected.items():
            assert detailed[key] == value, (key, detailed[key], value)
        assert detailed["apply_url"] == expected["job_url"]
    check("R07 job 100635 expected answers", fixture_real)

    def postback_parser() -> None:
        assert parsed["total"] == 114 and parsed["next"] == (NEXT_TARGET, "")
        assert parsed["hidden"] == {"__VIEWSTATE": "view&state", "__EVENTVALIDATION": "event&validation",
                                    "__VIEWSTATEGENERATOR": "generator"}
        assert json.loads(detailed["raw_record"])["length_of_contract"] == "Until May 2027"
    check("real Next Page target hidden values and contract length", postback_parser)

    def description() -> None:
        assert detailed["description"].startswith("Somerset Conservatives are looking for an ambitious, creative and motivated Digital Campaign Manager")
        assert "Campaign & communications experience" in detailed["description"]
        assert "<p>" not in detailed["description"] and "Reference :" not in detailed["description"]
    check("advert text starts after second Job Details heading", description)

    def contract() -> None:
        for row in (real, detailed):
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("w4mp:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == ""
                       for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
            assert row["title"] and row["salary"]
    check("12-key contract dates and raw JSON", contract)

    def messy_cards() -> None:
        duplicate_ids = SAMPLE_CARD + SAMPLE_CARD.replace("100635", "100634")
        rows = parse_list_page(duplicate_ids)["jobs"]
        assert len(rows) == 2 and rows[1]["job_id"] == "w4mp:100634"
        empty_salary = SAMPLE_CARD.replace("Salary: competitive", "Salary: ")
        missing_company = re.sub(r' itemprop="hiringOrganization"', "", empty_salary)
        row = parse_list_page(missing_company)["jobs"][0]
        assert row["salary"] == common.UNK and row["company"] == common.UNK
        assert english_date("2 November") == "" and english_date("31 February 2026") == ""
    check("repeated HTML ids empty salary missing company and bad dates", messy_cards)

    def missing_hidden() -> None:
        soup = BeautifulSoup("<html></html>", "html.parser")
        try:
            hidden_fields(soup, required=True)
        except ValueError as exc:
            assert "__VIEWSTATE" in str(exc)
        else:
            raise AssertionError("missing hidden fields did not fail loudly")
    check("missing ASP.NET hidden fields fail loudly", missing_hidden)

    def make_card(number: int) -> str:
        return SAMPLE_CARD.replace("100635", str(number))

    def fake_pages(total: int, calls: list[tuple[str, str, dict[str, str] | None]]) -> Callable[..., str]:
        cards = ["".join(make_card(n) for n in range(400000, 400020)),
                 "".join(make_card(n) for n in range(400020, 400040)),
                 "".join(make_card(n) for n in range(400040, 400045))]
        def hidden(number: int) -> str:
            return (f'<input type="hidden" name="__VIEWSTATE" value="vs{number}">'
                    f'<input type="hidden" name="__EVENTVALIDATION" value="ev{number}">'
                    f'<input type="hidden" name="__VIEWSTATEGENERATOR" value="gen{number}">')
        def fake(url: str, method: str = "GET", data: dict[str, str] | None = None) -> str:
            index = len(calls)
            calls.append((url, method, dict(data) if data is not None else None))
            next_link = NEXT_LINK if index < 2 else ""
            return f"<html><body>{total} jobs{hidden(index + 1)}{cards[index]}{next_link}</body></html>"
        return fake

    def paging_ok() -> None:
        calls: list[tuple[str, str, dict[str, str] | None]] = []
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = collect_jobs(fake_pages(45, calls))
        assert len(result["jobs"]) == 45 and result["pages"] == 3 and result["complete"]
        assert [call[1] for call in calls] == ["GET", "POST", "POST"]
        assert calls[1][2]["__VIEWSTATE"] == "vs1" and calls[2][2]["__VIEWSTATE"] == "vs2"
        assert calls[1][2]["__EVENTTARGET"] == NEXT_TARGET and calls[1][2]["__EVENTARGUMENT"] == ""
        assert "WARNING" not in output.getvalue()
    check("ASP.NET GET then fresh-field POSTs visit 20/20/5 pages", paging_ok)

    def paging_warning() -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = collect_jobs(fake_pages(50, []))
        assert len(result["jobs"]) == 45 and "WARNING collected 45 of 50" in output.getvalue()
    check("stated total 50 versus 45 prints warning", paging_warning)

    def page_limit() -> None:
        calls: list[tuple[str, str, dict[str, str] | None]] = []
        with contextlib.redirect_stdout(io.StringIO()):
            result = collect_jobs(fake_pages(45, calls), pages=2)
        assert len(result["jobs"]) == 40 and len(calls) == 2 and not result["complete"]
    check("--pages stops postbacks and marks run partial", page_limit)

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
    check("SQLite duplicate description preservation and CSV", database)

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
                    code = main([])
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
        captured: list[dict[str, Any]] = []
        try:
            def fake_request(method: str, url: str, **kwargs: Any) -> FakeResponse:
                captured.append(dict(kwargs))
                return FakeResponse(200, "ok")
            requests.request, time.sleep = fake_request, lambda seconds: None
            _LAST_REQUEST = 0.0
            fetch("https://example.invalid")
            fetch("https://example.invalid", "POST", {"a": "b"})
            assert captured[0]["headers"]["User-Agent"] == UA and captured[0]["timeout"] == 30
            assert captured[1]["headers"]["Content-Type"] == "application/x-www-form-urlencoded"
            assert captured[1]["data"] == {"a": "b"}
        finally:
            requests.request, time.sleep = original_request, original_sleep
    check("honest User-Agent timeout and observed form POST content type", honesty)

    def closure_rule() -> None:
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "c.sqlite"))
            common.save_job(conn, detailed)
            assert close_missing(conn, []) == 1
            assert close_missing(conn, [detailed]) == 0
            assert conn.execute("SELECT COUNT(*) FROM connector_closed").fetchone()[0] == 0
            conn.close()
    check("complete-feed closure bookkeeping is reversible", closure_rule)
    print(f"SELFTEST PASSED ({checks} checks)", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    global _DELAY
    parser = argparse.ArgumentParser(description="Collect the complete W4MP alljobs feed into SQLite and CSV")
    parser.add_argument("--limit", type=int, help="stop after N jobs")
    parser.add_argument("--pages", type=int, help="stop after N list pages/postbacks")
    parser.add_argument("--delay", type=float, default=MIN_DELAY, help="seconds between requests (minimum 1)")
    parser.add_argument("--demo", action="store_true", help="run sample pipeline without internet or database")
    parser.add_argument("--selftest", action="store_true", help="run offline fixture and integration tests")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.demo:
        return demo()
    if args.limit is not None and args.limit < 1 or args.pages is not None and args.pages < 1:
        print("ERROR --limit and --pages must be positive integers", flush=True)
        return 1
    if args.delay < MIN_DELAY:
        print("ERROR --delay may not be below 1 second", flush=True)
        return 1
    _DELAY = args.delay
    conn = common.init_db(DB_FILE)
    status = 0
    try:
        print("W4MP alljobs: 6 list requests (initial GET plus postbacks) plus 114 detail requests at the captured size; minimum 1s", flush=True)
        run(conn, live_transport, args.limit, args.pages)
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
