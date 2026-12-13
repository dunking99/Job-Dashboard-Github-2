#!/usr/bin/env python3
"""Jobs Go Public connector, built only from recon pack R06. Python 3.10+."""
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
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

SOURCE = "jobsgopublic"
UA = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 10.0
TIMEOUT = 30
BASE = "https://www.jobsgopublic.com"
LIST_BASE = BASE + "/jobs"
STATED_TOTAL = 9252
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "jobsgopublic.sqlite")
CSV_FILE = os.path.join(HERE, "jobsgopublic_jobs.csv")
_DELAY = MIN_DELAY
_LAST_REQUEST = 0.0

SAMPLE_CARD = r'''<div class="jcl-job-teaser-content">
 <div class="jcl-job-teaser-title"><a data-avoid-redirect="true" href="/job/senior-economic-development-tourism-officer-103898">Senior Economic Development &amp; Tourism Officer</a></div>
 <div class="jcl-job-teaser-company"><div class="jobTeaser_companyName___rhEr"><a id="job-teaser-company-link" href="/organization/ashford-borough-council">Ashford Borough Council</a></div></div>
 <div class="jcl-job-teaser-location" data-testid="jcl-job-teaser-location"><span class="popoverlist-no-list-item">Ashford</span></div>
 <div class="jcl-job-teaser-remote">Hybrid</div>
 <div class="jcl-job-teaser-salary">£42,552 - £45,858 per year</div>
</div>'''
SAMPLE_JOB = r'''<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Senior Workforce Project Lead","datePosted":"2026-10-30T11:14:21+00:00","validThrough":"2026-11-09T23:59:21+00:00","employmentType":"FULL_TIME","hiringOrganization":{"@type":"Organization","name":"Royal College of Pathologists"},"jobLocation":{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"City of London","addressCountry":"GB","addressRegion":"","postalCode":""}},"baseSalary":{"@type":"MonetaryAmount","currency":"GBP","value":{"@type":"QuantitativeValue","unitText":"YEAR","value":"","minValue":44694,"maxValue":44694}},"description":"&lt;p&gt;&lt;strong&gt;Senior Workforce Project Lead&lt;/strong&gt;&lt;br&gt;&lt;strong&gt;£44,694&lt;/strong&gt;&lt;/p&gt;&lt;p&gt;Project detail...&lt;/p&gt;"}</script></head><body></body></html>'''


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


def iso_prefix(value: Any) -> str:
    text = str(value or "")[:10]
    return text if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text) else ""


def salary_text(value: Any) -> str:
    text = str(value or "")
    amounts = re.findall(r"£\s*([\d,]+(?:\.\d+)?)", text)
    if not amounts:
        return common.UNK
    result = common.money(amounts[0], amounts[1] if len(amounts) > 1 else amounts[0]) or common.UNK
    period = re.search(r"\bper\s+(day|hour|week|month)\b", text, re.I)
    if result != common.UNK and period:
        result += " per " + period.group(1).lower()
    return result


def parse_card(card: Any) -> dict[str, Any]:
    link = card.select_one(".jcl-job-teaser-title a[href]")
    if link is None:
        raise ValueError("Jobs Go Public card lacks stable .jcl-job-teaser-title link")
    job_url = urljoin(BASE, link.get("href", ""))
    match = re.search(r"-(\d+)/?$", job_url)
    if not match:
        raise ValueError(f"Jobs Go Public numeric job id missing from URL: {job_url}")
    job_id = match.group(1)
    company_node = card.select_one(".jcl-job-teaser-company")
    salary_node = card.select_one(".jcl-job-teaser-salary")
    remote_node = card.select_one(".jcl-job-teaser-remote")
    locations = [node.get_text(" ", strip=True) for node in card.select(".jcl-job-teaser-location span")]
    if not locations:
        location_node = card.select_one(".jcl-job-teaser-location")
        locations = [location_node.get_text(" ", strip=True)] if location_node else []
    locations = list(dict.fromkeys(text for text in locations if text))
    job = blank_job()
    job.update({
        "job_id": f"jobsgopublic:{job_id}", "source": SOURCE,
        "title": link.get_text(" ", strip=True) or common.UNK,
        "company": company_node.get_text(" ", strip=True) if company_node else common.UNK,
        "location": "; ".join(locations) or common.UNK,
        "salary": salary_text(salary_node.get_text(" ", strip=True)) if salary_node else common.UNK,
        "description": common.UNK, "posted_date": "", "closing_date": "",
        "job_url": job_url, "apply_url": job_url,
        "raw_record": json.dumps({"job_id": job_id, "card_html": str(card),
                                  "remote": remote_node.get_text(" ", strip=True) if remote_node else ""},
                                 ensure_ascii=False),
    })
    return job


def parse_list_page(html: str) -> list[dict[str, Any]]:
    soup = BeautifulSoup(html, "html.parser")
    return [parse_card(card) for card in soup.select("div.jcl-job-teaser-content")]


def job_posting(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    scripts = soup.find_all("script", attrs={"type": "application/ld+json"})
    if not scripts:
        raise ValueError("Jobs Go Public job page has no application/ld+json script")
    for script in scripts:
        try:
            data = json.loads(script.string or script.get_text())
        except json.JSONDecodeError as exc:
            raise ValueError(f"Jobs Go Public JSON-LD is invalid: {exc}") from exc
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    raise ValueError("Jobs Go Public JSON-LD contains no JobPosting object")


def base_from_url(job_url: str) -> dict[str, Any]:
    match = re.search(r"-(\d+)/?$", job_url)
    if not match or not job_url.startswith(BASE + "/job/"):
        raise ValueError(f"Not a pack-form Jobs Go Public job URL: {job_url}")
    job = blank_job()
    job.update({"job_id": f"jobsgopublic:{match.group(1)}", "source": SOURCE,
                "job_url": job_url, "apply_url": job_url,
                "raw_record": json.dumps({"job_url": job_url})})
    return job


def parse_job_page(html: str, base_job: dict[str, Any]) -> dict[str, Any]:
    data = job_posting(html)
    job = dict(base_job)
    job["title"] = str(data.get("title") or "").strip() or common.UNK
    organisation = data.get("hiringOrganization")
    if isinstance(organisation, dict) and organisation.get("name"):
        job["company"] = str(organisation["name"]).strip()
    location = data.get("jobLocation")
    address = location.get("address") if isinstance(location, dict) else None
    if isinstance(address, dict) and str(address.get("addressLocality") or "").strip():
        job["location"] = str(address["addressLocality"]).strip()
    value = data.get("baseSalary", {}).get("value", {}) if isinstance(data.get("baseSalary"), dict) else {}
    if isinstance(value, dict) and (value.get("minValue") not in (None, "") or value.get("maxValue") not in (None, "")):
        job["salary"] = common.money(value.get("minValue", value.get("maxValue")),
                                     value.get("maxValue", value.get("minValue"))) or common.UNK
    job["posted_date"] = iso_prefix(data.get("datePosted"))
    job["closing_date"] = iso_prefix(data.get("validThrough"))
    unescaped = html_lib.unescape(str(data.get("description") or ""))
    job["description"] = html_text(unescaped) or common.UNK
    return job


def looks_like_verification(text: str) -> bool:
    sample = text[:200000].lower()
    return any(mark in sample for mark in (
        "<title>just a moment", "checking your browser", "verify you are human",
        "cf-chl-challenge", "attention required! | cloudflare",
    ))


def fetch(url: str) -> requests.Response:
    """The only internet-touching function; robots Crawl-delay is mandatory."""
    global _LAST_REQUEST
    if "/api/gmapi" in url:
        raise FetchError(f"Refusing robots.txt-disallowed Jobs Go Public path: {url}")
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
        raise FetchError(f"HTTP {response.status_code} from {url}")
    return response


def live_transport(url: str) -> str:
    return fetch(url).text


def list_url(page: int) -> str:
    return LIST_BASE if page == 1 else f"{LIST_BASE}?page={page}"


def crawl_list(transport: Callable[[str], str], start_page: int = 1,
               pages: int | None = None, limit: int | None = None,
               on_page: Callable[[int, list[dict[str, Any]], bool], None] | None = None,
               stated_total: int | None = STATED_TOTAL) -> dict[str, Any]:
    jobs: list[dict[str, Any]] = []
    seen: set[str] = set()
    page = start_page
    pages_read = 0
    last_completed = start_page - 1
    ended = stopped_early = False
    while True:
        if pages is not None and pages_read >= pages:
            stopped_early = True
            break
        parsed = parse_list_page(transport(list_url(page)))
        pages_read += 1
        if not parsed:
            ended = True
            print(f"[{len(jobs)}/{stated_total if stated_total is not None else '?'}] page {page}: 0 jobs, 0 new", flush=True)
            break
        page_jobs: list[dict[str, Any]] = []
        for job in parsed:
            if job["job_id"] in seen:
                continue
            seen.add(job["job_id"])
            jobs.append(job)
            page_jobs.append(job)
            if limit is not None and len(jobs) >= limit:
                stopped_early = True
                break
        full_page = not stopped_early and len(page_jobs) == len(parsed)
        print(f"[{len(jobs)}/{stated_total if stated_total is not None else '?'}] page {page}: {len(parsed)} jobs, {len(page_jobs)} new", flush=True)
        if on_page:
            on_page(page, page_jobs, full_page)
        if full_page:
            last_completed = page
        if stopped_early:
            break
        if not page_jobs:
            raise ValueError(f"Jobs Go Public page {page} repeated every job id; refusing to loop")
        page += 1
    if stated_total is not None and len(jobs) != stated_total:
        print(f"WARNING collected {len(jobs)} of {stated_total}; count differs (partial, resumed, or changed feed)", flush=True)
    return {"jobs": jobs, "pages": pages_read, "last_completed": last_completed,
            "complete": ended and not stopped_early}


def ensure_state_table(conn: Any) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS connector_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.execute("""CREATE TABLE IF NOT EXISTS connector_closed (
        source TEXT NOT NULL, job_id TEXT NOT NULL, closed_on TEXT NOT NULL,
        PRIMARY KEY(source, job_id))""")
    conn.commit()


def get_last_page(conn: Any) -> int:
    ensure_state_table(conn)
    row = conn.execute("SELECT value FROM connector_state WHERE key='last_page'").fetchone()
    return int(row[0]) if row else 0


def set_last_page(conn: Any, page: int) -> None:
    ensure_state_table(conn)
    conn.execute("INSERT OR REPLACE INTO connector_state VALUES ('last_page', ?)", (str(page),))
    conn.commit()


def save_list(conn: Any, transport: Callable[[str], str], pages: int | None,
              limit: int | None, stated_total: int | None = STATED_TOTAL) -> dict[str, Any]:
    start_page = get_last_page(conn) + 1
    print(f"Resuming after last completed page {start_page - 1}; first page this run is {start_page}", flush=True)
    stats = {"new": 0, "described": 0}
    def save_page(page: int, page_jobs: list[dict[str, Any]], full_page: bool) -> None:
        for index, base in enumerate(page_jobs, 1):
            is_new = not common.is_known(conn, SOURCE, base["job_id"])
            common.save_job(conn, base)
            stats["new"] += int(is_new)
            stored_desc = conn.execute("SELECT description FROM jobs WHERE source=? AND job_id=?",
                                       (SOURCE, base["job_id"])).fetchone()[0]
            stats["described"] += int(stored_desc != common.UNK)
            print(f"[{index}/{len(page_jobs)}] {base['job_id']}: card saved ({'new' if is_new else 'existing'})", flush=True)
        if full_page:
            set_last_page(conn, page)
            print(f"Checkpoint: completed list page {page}", flush=True)
    result = crawl_list(transport, start_page, pages, limit, save_page, stated_total)
    if result["complete"]:
        set_last_page(conn, 0)
        print("Reached an empty list page; checkpoint reset for the next full pass", flush=True)
    result.update(stats)
    return result


def mark_expired(conn: Any, today: str | None = None) -> int:
    ensure_state_table(conn)
    day = today or dt.date.today().isoformat()
    rows = conn.execute("SELECT job_id, closing_date FROM jobs WHERE source=?", (SOURCE,)).fetchall()
    closed = 0
    for job_id, closing in rows:
        if closing and closing < day:
            conn.execute("INSERT OR REPLACE INTO connector_closed VALUES (?,?,?)", (SOURCE, job_id, closing))
            closed += 1
        else:
            conn.execute("DELETE FROM connector_closed WHERE source=? AND job_id=?", (SOURCE, job_id))
    conn.commit()
    return closed


def fetch_details(conn: Any, transport: Callable[[str], str], bases: list[dict[str, Any]]) -> dict[str, int]:
    new_count = described = 0
    for index, base in enumerate(bases, 1):
        job = parse_job_page(transport(base["job_url"]), base)
        is_new = not common.is_known(conn, SOURCE, job["job_id"])
        common.save_job(conn, job)
        new_count += int(is_new)
        described += int(job["description"] != common.UNK)
        print(f"[{index}/{len(bases)}] {job['job_id']}: detail saved ({'new' if is_new else 'existing'})", flush=True)
    return {"new": new_count, "described": described}


def stored_job(conn: Any, job_id: str) -> dict[str, Any] | None:
    row = conn.execute("SELECT " + ", ".join(common.CSV_COLUMNS) +
                       " FROM jobs WHERE source=? AND job_id=?",
                       (SOURCE, f"jobsgopublic:{job_id}")).fetchone()
    return dict(zip(common.CSV_COLUMNS, row)) if row else None


def detail_bases_from_file(conn: Any, path: str) -> list[dict[str, Any]]:
    bases: list[dict[str, Any]] = []
    seen: set[str] = set()
    with open(path, encoding="utf-8-sig") as handle:
        for line_number, raw in enumerate(handle, 1):
            value = raw.strip()
            if not value or value.startswith("#"):
                continue
            if value.startswith(BASE + "/job/"):
                match = re.search(r"-(\d+)/?$", value)
                if not match:
                    raise ValueError(f"Line {line_number} has no numeric id at the end of its job URL")
                base = stored_job(conn, match.group(1)) or base_from_url(value)
            elif re.fullmatch(r"\d+", value):
                base = stored_job(conn, value)
                if base is None:
                    raise ValueError(f"ID {value} on line {line_number} is not stored; run --list first or use its full job URL (slug unknown)")
            else:
                raise ValueError(f"Line {line_number} must be a numeric id or full {BASE}/job/ URL")
            if base["job_id"] not in seen:
                seen.add(base["job_id"])
                bases.append(base)
    if not bases:
        raise ValueError(f"--ids-file {path} contains no job ids or URLs")
    return bases


def print_summary(collected: int, new: int, described: int, total: int | None = None) -> None:
    suffix = f"; collected {collected} of {total}" if total is not None else ""
    print(f"SUMMARY jobs collected {collected}, new {new}, with descriptions {described}{suffix}", flush=True)


def demo() -> int:
    def fake(url: str) -> str:
        return SAMPLE_CARD if url == LIST_BASE else "<html></html>"
    result = crawl_list(fake, stated_total=1)
    for row in result["jobs"]:
        print(json.dumps(row, ensure_ascii=False, sort_keys=True), flush=True)
    detail_base = base_from_url(BASE + "/job/senior-workforce-project-lead-113533")
    print(json.dumps(parse_job_page(SAMPLE_JOB, detail_base), ensure_ascii=False, sort_keys=True), flush=True)
    print("DEMO SUMMARY jobs collected 2, new 2, with descriptions 1", flush=True)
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

    real = parse_list_page(SAMPLE_CARD)[0]
    detail_base = base_from_url(BASE + "/job/senior-workforce-project-lead-113533")
    detailed = parse_job_page(SAMPLE_JOB, detail_base)

    def card_fixture() -> None:
        expected = {"job_id": "jobsgopublic:103898", "title": "Senior Economic Development & Tourism Officer",
                    "company": "Ashford Borough Council", "location": "Ashford",
                    "salary": "£42,552 - £45,858", "posted_date": "", "closing_date": "",
                    "description": common.UNK}
        for key, value in expected.items():
            assert real[key] == value, (key, real[key], value)
        assert real["job_url"] == BASE + "/job/senior-economic-development-tourism-officer-103898"
    check("R06 list-only card expected answers", card_fixture)

    def detail_fixture() -> None:
        expected = {"job_id": "jobsgopublic:113533", "title": "Senior Workforce Project Lead",
                    "company": "Royal College of Pathologists", "location": "City of London",
                    "salary": "£44,694", "posted_date": "2026-10-30", "closing_date": "2026-11-09"}
        for key, value in expected.items():
            assert detailed[key] == value, (key, detailed[key], value)
        assert detailed["description"].startswith("Senior Workforce Project Lead")
        assert "&lt;" not in detailed["description"] and "<p>" not in detailed["description"]
    check("R06 job 113533 detail and escaped-HTML expected answers", detail_fixture)

    def contract() -> None:
        for row in (real, detailed):
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("jobsgopublic:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == ""
                       for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
            assert row["title"] and row["salary"]
    check("12-key contract dates and raw JSON", contract)

    def messy_fields() -> None:
        assert json.loads(BeautifulSoup(SAMPLE_JOB, "html.parser").find("script").string)["baseSalary"]["value"]["value"] == ""
        card = SAMPLE_CARD.replace("£42,552 - £45,858 per year", "")
        row = parse_list_page(card)[0]
        assert row["salary"] == common.UNK and row["description"] == common.UNK
        assert row["posted_date"] == row["closing_date"] == ""
        assert salary_text("£100 per day") == "£100 per day"
    check("empty salary value list-only blanks and nonannual period", messy_fields)

    def make_card(number: int) -> str:
        return SAMPLE_CARD.replace("103898", str(number))

    def fake_pages(calls: list[str]) -> Callable[[str], str]:
        pages = {1: "".join(make_card(n) for n in range(300000, 300010)),
                 2: "".join(make_card(n) for n in range(300010, 300020)),
                 3: "".join(make_card(n) for n in range(300020, 300025)), 4: "<html></html>"}
        def fake(url: str) -> str:
            calls.append(url)
            page = int(re.search(r"page=(\d+)", url).group(1)) if "page=" in url else 1
            return pages[page]
        return fake

    def paging_ok() -> None:
        calls: list[str] = []
        completed: list[int] = []
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = crawl_list(fake_pages(calls), on_page=lambda page, jobs, full: completed.append(page) if full else None,
                                stated_total=25)
        assert len(result["jobs"]) == 25 and result["pages"] == 4 and result["complete"]
        assert completed == [1, 2, 3] and result["last_completed"] == 3 and len(calls) == 4
        assert "WARNING" not in output.getvalue()
    check("paging visits 10/10/5 then empty with checkpoints", paging_ok)

    def paging_warning() -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = crawl_list(fake_pages([]), stated_total=30)
        assert len(result["jobs"]) == 25 and "WARNING collected 25 of 30" in output.getvalue()
    check("stated-total mismatch prints warning", paging_warning)

    def partial_checkpoint() -> None:
        completed: list[int] = []
        calls: list[str] = []
        with contextlib.redirect_stdout(io.StringIO()):
            result = crawl_list(fake_pages(calls), limit=15,
                                on_page=lambda page, jobs, full: completed.append(page) if full else None,
                                stated_total=25)
        assert len(result["jobs"]) == 15 and completed == [1] and result["last_completed"] == 1
        assert not result["complete"] and len(calls) == 2
    check("mid-page limit does not advance resume checkpoint", partial_checkpoint)

    def resume_state() -> None:
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "r.sqlite"))
            assert get_last_page(conn) == 0
            set_last_page(conn, 3)
            assert get_last_page(conn) == 3
            set_last_page(conn, 0)
            assert get_last_page(conn) == 0
            conn.close()
    check("resume state remembers and resets last completed page", resume_state)

    def database() -> None:
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "test.sqlite"))
            csv_path = os.path.join(folder, "test.csv")
            common.save_job(conn, detailed)
            common.save_job(conn, detailed)
            assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1
            list_version = dict(detailed, description=common.UNK, posted_date="", closing_date="")
            common.save_job(conn, list_version)
            assert conn.execute("SELECT description FROM jobs").fetchone()[0] == detailed["description"]
            assert common.export_csv(conn, SOURCE, csv_path) == 1
            with open(csv_path, encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.reader(handle))
            assert rows[0] == common.CSV_COLUMNS and len(rows) == 2
            conn.close()
    check("SQLite duplicate list rerun preserves description and CSV", database)

    def ids_file() -> None:
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "i.sqlite"))
            common.save_job(conn, real)
            path = os.path.join(folder, "ids.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("103898\n" + BASE + "/job/senior-workforce-project-lead-113533\n")
            bases = detail_bases_from_file(conn, path)
            assert [row["job_id"] for row in bases] == ["jobsgopublic:103898", "jobsgopublic:113533"]
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("999999\n")
            try:
                detail_bases_from_file(conn, path)
            except ValueError as exc:
                assert "slug unknown" in str(exc)
            else:
                raise AssertionError("unknown numeric id did not fail loudly")
            conn.close()
    check("ids-file uses stored slugs or full URLs and fails loudly", ids_file)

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
                    code = main(["--list"])
                assert code == 2 and len(calls) == 1 and os.path.exists(CSV_FILE)
        finally:
            requests.request, time.sleep = original_request, original_sleep
            DB_FILE, CSV_FILE = old_db, old_csv
    check("403 exits 2 writes CSV and never retries", blocked_exit)

    def verification_and_robots() -> None:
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
            try:
                fetch(BASE + "/api/gmapi")
            except FetchError:
                pass
            else:
                raise AssertionError("disallowed /api/gmapi path was requested")
            assert len(calls) == 1
        finally:
            requests.request, time.sleep = original_request, original_sleep
    check("verification stops and /api/gmapi is never requested", verification_and_robots)

    def honesty_and_delay() -> None:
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
            with contextlib.redirect_stdout(io.StringIO()):
                assert main(["--delay", "9", "--list"]) == 1
        finally:
            requests.request, time.sleep = original_request, original_sleep
    check("honest User-Agent timeout and delay below 10 rejected", honesty_and_delay)

    def expired_rule() -> None:
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "c.sqlite"))
            common.save_job(conn, detailed)
            assert mark_expired(conn, "2026-11-10") == 1
            assert mark_expired(conn, "2026-11-09") == 0
            assert conn.execute("SELECT COUNT(*) FROM connector_closed").fetchone()[0] == 0
            conn.close()
    check("search source closes only after known closing_date passes", expired_rule)
    print(f"SELFTEST PASSED ({checks} checks)", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    global _DELAY
    parser = argparse.ArgumentParser(description="Collect Jobs Go Public slowly and resumably into SQLite and CSV")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="list cards only (default)")
    mode.add_argument("--details", action="store_true", help="fetch details only for --ids-file or --limit N")
    parser.add_argument("--ids-file", help="numeric stored ids or full job URLs, one per line; with --details")
    parser.add_argument("--limit", type=int, help="stop after N jobs; required for --details without --ids-file")
    parser.add_argument("--pages", type=int, help="stop after N list pages this run")
    parser.add_argument("--delay", type=float, default=MIN_DELAY, help="seconds between requests (robots minimum 10)")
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
        print("ERROR --delay may not be below robots.txt Crawl-delay: 10", flush=True)
        return 1
    if args.ids_file and not args.details:
        print("ERROR --ids-file applies only to --details", flush=True)
        return 1
    if args.details and not args.ids_file and args.limit is None:
        print("ERROR --details requires --ids-file or --limit N so it cannot trigger a 25-hour full detail crawl", flush=True)
        return 1
    _DELAY = args.delay
    conn = common.init_db(DB_FILE)
    status = 0
    try:
        print("Jobs Go Public: list states 9,252 jobs, about 926 pages. LIST alone about 2.6 hours; every detail page about 25 hours at 10s/request.", flush=True)
        print(f"Current delay {_DELAY}s; /api/gmapi is never used; mode {'details' if args.details else 'list'}", flush=True)
        if args.details and args.ids_file:
            if args.pages is not None or args.limit is not None:
                print("ERROR --ids-file detail mode does not use --pages or --limit", flush=True)
                return 1
            bases = detail_bases_from_file(conn, args.ids_file)
            stats = fetch_details(conn, live_transport, bases)
            mark_expired(conn)
            print_summary(len(bases), stats["new"], stats["described"])
        elif args.details:
            result = save_list(conn, live_transport, args.pages, args.limit)
            stats = fetch_details(conn, live_transport, result["jobs"])
            mark_expired(conn)
            print_summary(len(result["jobs"]), stats["new"], stats["described"], STATED_TOTAL)
        else:
            result = save_list(conn, live_transport, args.pages, args.limit)
            mark_expired(conn)
            print_summary(len(result["jobs"]), result["new"], result["described"], STATED_TOTAL)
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
