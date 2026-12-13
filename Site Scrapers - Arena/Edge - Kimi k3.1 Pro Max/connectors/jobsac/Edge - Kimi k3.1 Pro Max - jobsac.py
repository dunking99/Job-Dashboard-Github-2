#!/usr/bin/env python3
"""jobs.ac.uk connector, built only from recon pack R04. Python 3.10+."""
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
from urllib.parse import urlencode, urljoin

import requests
from bs4 import BeautifulSoup

SOURCE = "jobsac"
UA = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 1.0
TIMEOUT = 30
PAGE_SIZE = 25
PAGE_CAP = 100
BASE = "https://www.jobs.ac.uk"
KEYWORDS = ["policy", "economics", "public affairs", "politics", "government",
            "research assistant", "analyst", "finance", "regulation"]
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "jobsac.sqlite")
CSV_FILE = os.path.join(HERE, "jobsac_jobs.csv")
_DELAY = MIN_DELAY
_LAST_REQUEST = 0.0

SAMPLE_CARD = r'''<div class="j-search-result__result ie-border-left" data-advert-id="1090317">
 <div class="j-search-result__text">
  <a href="/job/DTF127/quality-and-policy-manager"> Quality and Policy Manager </a>
  <div class="j-search-result__department"> Education &amp; Student Outcomes </div>
  <div class="j-search-result__employer"> <b>University of Cambridge</b> </div>
  <div>Location: Cambridge </div>
  <div class="j-search-result__info"> <strong>Salary: </strong> £35,608 to £46,049 </div>
  <div> <strong>Date Placed: </strong>08 Oct </div>
 </div>
 <div class="j-search-result__date-logos"><div class="j-search-result__date"><span class="j-search-result__date-span j-search-result__date">Closes</span> <span class="j-search-result__date-span j-search-result__date--blue ">13 Nov</span></div></div>
</div>'''
SAMPLE_JOB = r'''<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Quality and Policy Manager","datePosted":"2026-10-08T00:00:00+00:00","validThrough":"2026-11-13T00:00:00+00:00","employmentType":"Full Time,Permanent","hiringOrganization":{"@type":"Organization","name":"University of Cambridge","department":{"@type":"Organization","name":"Education & Student Outcomes"}},"jobLocation":[{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"Cambridge","addressRegion":"England","addressCountry":"United Kingdom"}}],"baseSalary":{"@type":"MonetaryAmount","currency":"GBP","value":{"@type":"QuantitativeValue","unitText":"YEAR","minValue":"35608.00","maxValue":"46049.00"}},"description":"<p></p><p><strong>The Education Quality and Policy Office (EQPO) seeks a dedicated individual to join o...</strong></p>"}</script></head><body></body></html>'''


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
    link = card.select_one(".j-search-result__text a[href]") or card.select_one("a[href]")
    if link is None:
        raise ValueError("jobs.ac.uk card has no job link")
    job_url = urljoin(BASE, link.get("href", ""))
    match = re.search(r"/job/([^/]+)/", job_url)
    if not match:
        raise ValueError(f"jobs.ac.uk job code missing from URL: {job_url}")
    code = match.group(1)
    employer = card.select_one(".j-search-result__employer")
    salary_node = card.select_one(".j-search-result__info")
    card_text = card.get_text(" ", strip=True)
    placed = re.search(r"Date Placed:\s*([^ ]+\s+[^ ]+)", card_text)
    closes_node = card.select_one(".j-search-result__date--blue")
    location = common.UNK
    for div in card.select(".j-search-result__text > div"):
        text = div.get_text(" ", strip=True)
        if text.startswith("Location:"):
            location = text[len("Location:"):].strip() or common.UNK
    job = blank_job()
    job.update({
        "job_id": f"jobsac:{code}", "source": SOURCE,
        "title": link.get_text(" ", strip=True) or common.UNK,
        "company": employer.get_text(" ", strip=True) if employer else common.UNK,
        "location": location,
        "salary": salary_text(salary_node.get_text(" ", strip=True)) if salary_node else common.UNK,
        "description": common.UNK, "posted_date": "", "closing_date": "",
        "job_url": job_url, "apply_url": job_url,
        "raw_record": json.dumps({"advert_id": card.get("data-advert-id"),
                                  "code": code, "card_html": str(card),
                                  "card_date_placed": placed.group(1).strip() if placed else "",
                                  "card_closes": closes_node.get_text(" ", strip=True) if closes_node else ""},
                                 ensure_ascii=False),
    })
    return job


def parse_list_page(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select("div.j-search-result__result[data-advert-id]")
    match = re.search(r"Page\s+(\d+)\s+of\s+(\d+)", soup.get_text(" ", strip=True), re.I)
    return {"jobs": [parse_card(card) for card in cards],
            "page": int(match.group(1)) if match else None,
            "shown_total": int(match.group(2)) if match else None}


def job_posting(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    scripts = soup.find_all("script", attrs={"type": "application/ld+json"})
    if not scripts:
        raise ValueError("jobs.ac.uk job page has no application/ld+json script")
    for script in scripts:
        try:
            data = json.loads(script.string or script.get_text())
        except json.JSONDecodeError as exc:
            raise ValueError(f"jobs.ac.uk JSON-LD is invalid: {exc}") from exc
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    raise ValueError("jobs.ac.uk JSON-LD contains no JobPosting object")


def locations_text(value: Any) -> str:
    entries = value if isinstance(value, list) else ([value] if isinstance(value, dict) else [])
    places = []
    for entry in entries:
        address = entry.get("address") if isinstance(entry, dict) else None
        if not isinstance(address, dict):
            continue
        parts = [str(address.get(key) or "").strip() for key in ("addressLocality", "addressCountry")]
        place = ", ".join(part for part in parts if part)
        if place:
            places.append(place)
    return "; ".join(places) if places else common.UNK


def parse_job_page(html: str, base_job: dict[str, Any]) -> dict[str, Any]:
    data = job_posting(html)
    job = dict(base_job)
    job["title"] = str(data.get("title") or "").strip() or common.UNK
    organisation = data.get("hiringOrganization")
    job["company"] = (str(organisation.get("name") or "").strip() or common.UNK) if isinstance(organisation, dict) else common.UNK
    job["location"] = locations_text(data.get("jobLocation"))
    value = data.get("baseSalary", {}).get("value", {}) if isinstance(data.get("baseSalary"), dict) else {}
    if isinstance(value, dict) and (value.get("minValue") not in (None, "") or value.get("maxValue") not in (None, "")):
        job["salary"] = common.money(value.get("minValue", value.get("maxValue")),
                                     value.get("maxValue", value.get("minValue"))) or common.UNK
    else:
        job["salary"] = common.UNK
    job["posted_date"] = iso_prefix(data.get("datePosted"))
    job["closing_date"] = iso_prefix(data.get("validThrough"))
    job["description"] = html_text(data.get("description")) or common.UNK
    return job


def looks_like_verification(text: str) -> bool:
    sample = text[:200000].lower()
    return any(mark in sample for mark in (
        "<title>just a moment", "checking your browser", "verify you are human",
        "cf-chl-challenge", "attention required! | cloudflare",
    ))


def fetch(url: str) -> requests.Response:
    """The only internet-touching function; honest UA and no retries."""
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
        raise FetchError(f"HTTP {response.status_code} from {url}")
    return response


def live_transport(url: str) -> str:
    return fetch(url).text


def search_url(keyword: str, start_index: int) -> str:
    return BASE + "/search/?" + urlencode({"keywords": keyword, "sortOrder": 0,
                                           "pageSize": PAGE_SIZE, "startIndex": start_index})


def collect_search(keyword: str, transport: Callable[[str], str], pages: int | None = None,
                   limit: int | None = None, excluded: set[str] | None = None) -> dict[str, Any]:
    jobs: list[dict[str, Any]] = []
    seen = set(excluded or set())
    own: set[str] = set()
    start_index = 1
    pages_read = 0
    shown_total: int | None = None
    ended = False
    stopped_early = capped = False
    while True:
        if pages is not None and pages_read >= pages:
            stopped_early = True
            break
        parsed = parse_list_page(transport(search_url(keyword, start_index)))
        if parsed["jobs"] and (parsed["page"] is None or parsed["shown_total"] is None):
            raise ValueError(f"jobs.ac.uk search for {keyword!r} has cards but no 'Page N of M' text")
        if parsed["shown_total"] is not None:
            shown_total = parsed["shown_total"]
        pages_read += 1
        page_new = 0
        for job in parsed["jobs"]:
            if job["job_id"] in seen or job["job_id"] in own:
                continue
            own.add(job["job_id"])
            jobs.append(job)
            page_new += 1
            if limit is not None and len(jobs) >= limit:
                stopped_early = True
                break
        current = parsed["page"] if parsed["page"] is not None else pages_read
        print(f"[{current}/{shown_total if shown_total is not None else '?'}] {keyword} page {current}: {len(parsed['jobs'])} jobs, {page_new} new", flush=True)
        if stopped_early:
            break
        if not parsed["jobs"]:
            ended = True
            if shown_total is not None and current < shown_total:
                print(f"WARNING search {keyword!r} ended on page {current} of {shown_total}", flush=True)
            break
        if page_new == 0 and not excluded:
            raise ValueError(f"jobs.ac.uk search {keyword!r} repeated every job code; refusing to loop")
        if current >= PAGE_CAP:
            capped = True
            print(f"WARNING search {keyword!r} reached the 100-page cap (about 2,500 jobs); use more specific searches", flush=True)
            ended = shown_total == current
            break
        if shown_total is not None and current >= shown_total:
            ended = True
            break
        start_index += PAGE_SIZE
    print(f"SEARCH {keyword!r}: pages = {pages_read} of the shown total {shown_total if shown_total is not None else 'unknown'}; jobs collected {len(jobs)}", flush=True)
    return {"jobs": jobs, "pages": pages_read, "shown_total": shown_total,
            "complete": ended and not stopped_early and not capped, "capped": capped}


def ensure_closure_table(conn: Any) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS connector_closed (
        source TEXT NOT NULL, job_id TEXT NOT NULL, closed_on TEXT NOT NULL,
        PRIMARY KEY(source, job_id))""")
    conn.commit()


def mark_expired(conn: Any, today: str | None = None) -> int:
    """R04 is a search source: only a passed closing date marks a job closed."""
    ensure_closure_table(conn)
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


def run(conn: Any, transport: Callable[[str], str], keywords: list[str],
        limit: int | None, pages: int | None) -> dict[str, int]:
    all_seen: set[str] = set()
    collected = new_count = described = 0
    for keyword in keywords:
        remaining = None if limit is None else limit - collected
        if remaining is not None and remaining <= 0:
            break
        result = collect_search(keyword, transport, pages, remaining, all_seen)
        for base in result["jobs"]:
            all_seen.add(base["job_id"])
            job = parse_job_page(transport(base["job_url"]), base)
            is_new = not common.is_known(conn, SOURCE, job["job_id"])
            common.save_job(conn, job)
            collected += 1
            new_count += int(is_new)
            described += int(job["description"] != common.UNK)
            print(f"[{collected}/{limit if limit is not None else '?'}] {job['job_id']}: detail saved ({'new' if is_new else 'existing'})", flush=True)
        if limit is not None and collected >= limit:
            break
    expired = mark_expired(conn)
    print(f"Search-source closure rule: {expired} stored jobs have passed closing dates", flush=True)
    print(f"SUMMARY jobs collected {collected}, new {new_count}, with descriptions {described}; searches run {len(keywords) if limit is None or collected < limit else 'partial'}", flush=True)
    return {"collected": collected, "new": new_count, "described": described}


def demo() -> int:
    def fake(url: str) -> str:
        if "/search/" in url:
            return "Page 1 of 1" + SAMPLE_CARD
        return SAMPLE_JOB
    result = collect_search("policy", fake)
    for base in result["jobs"]:
        print(json.dumps(parse_job_page(fake(base["job_url"]), base), ensure_ascii=False, sort_keys=True), flush=True)
    print("DEMO SUMMARY jobs collected 1, new 1, with descriptions 1", flush=True)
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

    real = parse_list_page("Page 1 of 28" + SAMPLE_CARD)["jobs"][0]
    detailed = parse_job_page(SAMPLE_JOB, real)

    def fixture_real() -> None:
        expected = {"job_id": "jobsac:DTF127", "title": "Quality and Policy Manager",
                    "company": "University of Cambridge", "location": "Cambridge, United Kingdom",
                    "salary": "£35,608 - £46,049", "posted_date": "2026-10-08",
                    "closing_date": "2026-11-13",
                    "job_url": "https://www.jobs.ac.uk/job/DTF127/quality-and-policy-manager"}
        for key, value in expected.items():
            assert detailed[key] == value, (key, detailed[key], value)
        assert detailed["apply_url"] == expected["job_url"]
        assert json.loads(real["raw_record"])["advert_id"] == "1090317"
    check("R04 job DTF127 expected answers and advert id", fixture_real)

    def yearless_card() -> None:
        assert real["posted_date"] == "" and real["closing_date"] == ""
        raw = json.loads(real["raw_record"])
        assert raw["card_date_placed"] == "08 Oct" and raw["card_closes"] == "13 Nov"
        assert real["salary"] == "£35,608 - £46,049"
    check("yearless card dates never become guessed ISO years", yearless_card)

    def messy_detail() -> None:
        assert detailed["description"].startswith("The Education Quality and Policy Office")
        assert "<p>" not in detailed["description"]
        multi = [{"address": {"addressLocality": "Cambridge", "addressRegion": "England", "addressCountry": "United Kingdom"}},
                 {"address": {"addressLocality": "London", "addressCountry": "United Kingdom"}}]
        assert locations_text(multi) == "Cambridge, United Kingdom; London, United Kingdom"
        assert locations_text([]) == common.UNK
    check("empty HTML paragraphs multiple locations and empty location", messy_detail)

    def contract() -> None:
        for row in (real, detailed):
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("jobsac:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == ""
                       for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
            assert row["title"] and row["salary"]
    check("12-key contract dates and raw JSON", contract)

    def missing_salary() -> None:
        card = SAMPLE_CARD.replace("£35,608 to £46,049", "")
        row = parse_list_page("Page 1 of 1" + card)["jobs"][0]
        assert row["salary"] == common.UNK
        assert salary_text("Salary: £30,000 to £30,000") == "£30,000"
    check("empty and equal-min-max card salaries", missing_salary)

    def make_card(number: int) -> str:
        return SAMPLE_CARD.replace('data-advert-id="1090317"', f'data-advert-id="{number}"').replace("/job/DTF127/", f"/job/T{number}/")

    def two_page_transport(calls: list[str], shown: int = 2, stop_early: bool = False) -> Callable[[str], str]:
        def fake(url: str) -> str:
            calls.append(url)
            start = int(re.search(r"startIndex=(\d+)", url).group(1))
            page = (start - 1) // 25 + 1
            if stop_early and page == 2:
                return f"Page {page} of {shown}"
            cards = "".join(make_card(n) for n in range((page - 1) * 25, page * 25 if page == 1 else 30))
            return f"Page {page} of {shown}" + cards
        return fake

    def paging_ok() -> None:
        calls: list[str] = []
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = collect_search("policy", two_page_transport(calls))
        assert len(result["jobs"]) == 30 and result["pages"] == 2 and result["complete"]
        assert "startIndex=1" in calls[0] and "startIndex=26" in calls[1] and len(calls) == 2
        assert "pages = 2 of the shown total 2" in output.getvalue()
    check("paging uses startIndex 1 then 26 and stops at shown total", paging_ok)

    def paging_mismatch() -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = collect_search("policy", two_page_transport([], shown=5, stop_early=True))
        assert result["pages"] == 2 and "WARNING" in output.getvalue()
    check("early empty page warns against shown page total", paging_mismatch)

    def cap_warning() -> None:
        def fake(url: str) -> str:
            start = int(re.search(r"startIndex=(\d+)", url).group(1))
            page = (start - 1) // 25 + 1
            return f"Page {page} of 100" + make_card(10000 + page)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = collect_search("policy", fake)
        assert result["pages"] == 100 and result["capped"] and "100-page cap" in output.getvalue()
    check("100-page search prints explicit cap warning", cap_warning)

    def page_limit() -> None:
        calls: list[str] = []
        with contextlib.redirect_stdout(io.StringIO()):
            result = collect_search("policy", two_page_transport(calls), pages=1)
        assert len(result["jobs"]) == 25 and len(calls) == 1 and not result["complete"]
    check("--pages limits each search and marks it partial", page_limit)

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
                    code = main(["--keyword", "policy"])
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

    def expired_rule() -> None:
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "c.sqlite"))
            common.save_job(conn, detailed)
            assert mark_expired(conn, "2026-11-14") == 1
            assert mark_expired(conn, "2026-11-13") == 0
            assert conn.execute("SELECT COUNT(*) FROM connector_closed").fetchone()[0] == 0
            conn.close()
    check("search source closes only after closing_date passes", expired_rule)
    print(f"SELFTEST PASSED ({checks} checks)", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    global _DELAY
    parser = argparse.ArgumentParser(description="Collect jobs.ac.uk keyword searches into SQLite and CSV")
    parser.add_argument("--limit", type=int, help="stop after N jobs across all searches")
    parser.add_argument("--pages", type=int, help="stop each search after N list pages")
    parser.add_argument("--delay", type=float, default=MIN_DELAY, help="seconds between requests (minimum 1)")
    parser.add_argument("--demo", action="store_true", help="run sample pipeline without internet or database")
    parser.add_argument("--selftest", action="store_true", help="run offline fixture and integration tests")
    parser.add_argument("--keyword", action="append", help="search this keyword; repeat for several (default: R04 list)")
    parser.add_argument("--sitemap", action="store_true", help="reserved optional route; unavailable without R04 sitemap samples")
    args = parser.parse_args(argv)
    if args.selftest:
        return selftest()
    if args.demo:
        return demo()
    if args.sitemap:
        print("ERROR --sitemap is unavailable: R04 names sitemapindex.xml but provides no XML sample; refusing to guess its parser", flush=True)
        return 1
    if args.limit is not None and args.limit < 1 or args.pages is not None and args.pages < 1:
        print("ERROR --limit and --pages must be positive integers", flush=True)
        return 1
    if args.delay < MIN_DELAY:
        print("ERROR --delay may not be below 1 second", flush=True)
        return 1
    _DELAY = args.delay
    keywords = args.keyword or KEYWORDS
    conn = common.init_db(DB_FILE)
    status = 0
    try:
        print(f"jobs.ac.uk: {len(keywords)} searches, one list request per 25 jobs plus one detail request per unique job; delay {_DELAY}s", flush=True)
        print("Empty-keyword results are believed capped near 100 pages; every search is capped and reported at page 100", flush=True)
        run(conn, live_transport, keywords, args.limit, args.pages)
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
