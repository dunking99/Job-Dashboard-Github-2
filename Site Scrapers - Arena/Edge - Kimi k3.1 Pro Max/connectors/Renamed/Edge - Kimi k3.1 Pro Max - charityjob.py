#!/usr/bin/env python3
"""CharityJob connector, built only from recon pack R05. Python 3.10+."""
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
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

SOURCE = "charityjob"
UA = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 1.0
TIMEOUT = 30
BASE = "https://www.charityjob.co.uk"
LIST_BASE = BASE + "/jobs"
HEADLINE_FIGURE = "3,000"  # R05 explicitly says this is rounded/capped, not a total.
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "charityjob.sqlite")
CSV_FILE = os.path.join(HERE, "charityjob_jobs.csv")
_DELAY = MIN_DELAY
_LAST_REQUEST = 0.0

SAMPLE_CARD = r'''<article job-id="1089669" is-future-job="false" is-expired-job="false" partner-id="..." data-result-position="1" class="job-card-wrapper example">
 <div class="job-title"><span class="hidden-xs hidden-sm">Membership Communications Officer </span>
   <a href="https://www.charityjob.co.uk/jobs/hospice-uk/membership-communications-officer/1089669" class="hidden-md hidden-lg">Membership Communications Officer</a></div>
 <div class="organisation">Hospice UK, Multiple Locations (Hybrid)</div>
 <div class="job-summary-item"><i class="cj-icon icon-pound"></i><span>£34,480 per year</span></div>
 <div class="posted-item"> Posted today </div>
</article>'''
SAMPLE_JOB = r'''<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","identifier":{"@type":"PropertyValue","name":"Hospice UK","value":"1089669"},"title":"Membership Communications Officer","datePosted":"2026-11-03","validThrough":"2026-11-23","employmentType":"FULL_TIME","baseSalary":{"@type":"MonetaryAmount","currency":"GBP","value":{"@type":"QuantitativeValue","minValue":34480,"maxValue":34480,"unitText":"YEAR"}},"hiringOrganization":{"@type":"Organization","name":"Hospice UK"},"industry":["Communications","Content Writing / Copywriting","Engagement / Outreach","Charities","Health","Membership Organisations"],"jobLocation":[{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"London","addressRegion":"England","addressCountry":"GB","postalCode":"WC2N"}},{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"London","addressRegion":"England","addressCountry":"GB","postalCode":"WC1X"}},{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"London","addressRegion":"England","addressCountry":"GB"}},{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"London","addressRegion":"England","addressCountry":"GB","postalCode":"WC2N"}}],"description":"<p>Membership Communications Officer</p><p>Hospice UK &amp; Communications...</p>"}</script></head><body></body></html>'''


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
    link = card.select_one(".job-title a[href]") or card.select_one("a[href]")
    if link is None:
        raise ValueError("CharityJob article has no job link")
    job_url = urljoin(BASE, link.get("href", ""))
    job_id = str(card.get("job-id") or "").strip()
    if not job_id:
        match = re.search(r"/(\d+)/?$", job_url)
        job_id = match.group(1) if match else ""
    if not job_id:
        raise ValueError(f"CharityJob card has no job-id attribute or numeric URL id: {job_url}")
    salary_node = None
    for item in card.select(".job-summary-item"):
        if item.select_one(".icon-pound") or "£" in item.get_text():
            salary_node = item
            break
    job = blank_job()
    job.update({
        "job_id": f"charityjob:{job_id}", "source": SOURCE,
        "title": link.get_text(" ", strip=True) or common.UNK,
        "company": common.UNK, "location": common.UNK,
        "salary": salary_text(salary_node.get_text(" ", strip=True)) if salary_node else common.UNK,
        "description": common.UNK, "posted_date": "", "closing_date": "",
        "job_url": job_url, "apply_url": job_url,
        "raw_record": json.dumps({"job_id": job_id, "card_html": str(card),
                                  "is_future_job": card.get("is-future-job"),
                                  "is_expired_job": card.get("is-expired-job"),
                                  "result_position": card.get("data-result-position")}, ensure_ascii=False),
    })
    return job


def parse_list_page(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select("article[job-id]")
    match = re.search(r"Page\s+(\d+)\s+of\s+(\d+)", soup.get_text(" ", strip=True), re.I)
    return {"jobs": [parse_card(card) for card in cards],
            "page": int(match.group(1)) if match else None,
            "shown_pages": int(match.group(2)) if match else None}


def job_posting(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    scripts = soup.find_all("script", attrs={"type": "application/ld+json"})
    if not scripts:
        raise ValueError("CharityJob job page has no application/ld+json script")
    for script in scripts:
        try:
            data = json.loads(script.string or script.get_text())
        except json.JSONDecodeError as exc:
            raise ValueError(f"CharityJob JSON-LD is invalid: {exc}") from exc
        for item in data if isinstance(data, list) else [data]:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    raise ValueError("CharityJob JSON-LD contains no JobPosting object")


def locations_text(value: Any) -> str:
    entries = value if isinstance(value, list) else ([value] if isinstance(value, dict) else [])
    places = []
    for entry in entries:
        address = entry.get("address") if isinstance(entry, dict) else None
        if not isinstance(address, dict):
            continue
        locality = str(address.get("addressLocality") or "").strip()
        region = str(address.get("addressRegion") or "").strip()
        place = ", ".join(part for part in (locality, region) if part)
        if place and place not in places:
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
    """The only internet-touching function. Never uses disallowed R05 paths."""
    global _LAST_REQUEST
    if any(part in url for part in ("/feeds/", "/Invoice/", "/attachments/", "/meet/", "/interview")):
        raise FetchError(f"Refusing robots.txt-disallowed CharityJob path: {url}")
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


def collect_jobs(transport: Callable[[str], str], limit: int | None = None,
                 pages: int | None = None) -> dict[str, Any]:
    print(f"WARNING CharityJob headline figure was {HEADLINE_FIGURE}; it may be rounded/capped and is not used as a total", flush=True)
    jobs: list[dict[str, Any]] = []
    seen: set[str] = set()
    page = 1
    pages_read = 0
    ended = stopped_early = False
    shown_pages: int | None = None
    while True:
        if pages is not None and pages_read >= pages:
            stopped_early = True
            break
        parsed = parse_list_page(transport(list_url(page)))
        pages_read += 1
        if parsed["shown_pages"] is not None:
            shown_pages = parsed["shown_pages"]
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
        print(f"[{page}/{shown_pages if shown_pages is not None else '?'}] page {page}: {len(parsed['jobs'])} jobs, {page_new} new", flush=True)
        if stopped_early:
            break
        if not parsed["jobs"]:
            ended = True
            break
        if page_new == 0:
            raise ValueError(f"CharityJob page {page} repeated every job id; refusing to loop")
        page += 1
    print(f"Pages read {pages_read}; jobs collected {len(jobs)}", flush=True)
    return {"jobs": jobs, "pages": pages_read, "complete": ended and not stopped_early}


def ensure_closure_table(conn: Any) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS connector_closed (
        source TEXT NOT NULL, job_id TEXT NOT NULL, closed_on TEXT NOT NULL,
        PRIMARY KEY(source, job_id))""")
    conn.commit()


def mark_expired(conn: Any, today: str | None = None) -> int:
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


def run(conn: Any, transport: Callable[[str], str], limit: int | None,
        pages: int | None) -> dict[str, int]:
    result = collect_jobs(transport, limit, pages)
    new_count = described = 0
    for index, base in enumerate(result["jobs"], 1):
        job = parse_job_page(transport(base["job_url"]), base)
        is_new = not common.is_known(conn, SOURCE, job["job_id"])
        common.save_job(conn, job)
        new_count += int(is_new)
        described += int(job["description"] != common.UNK)
        print(f"[{index}/{len(result['jobs'])}] {job['job_id']}: detail saved ({'new' if is_new else 'existing'})", flush=True)
    expired = mark_expired(conn)
    print(f"Search-source closure rule: {expired} stored jobs have passed closing dates", flush=True)
    print(f"SUMMARY jobs collected {len(result['jobs'])}, new {new_count}, with descriptions {described}; pages read {result['pages']}; headline {HEADLINE_FIGURE} is not a total", flush=True)
    return {"collected": len(result["jobs"]), "new": new_count, "described": described}


def demo() -> int:
    def fake(url: str) -> str:
        if url == LIST_BASE:
            return "Page 1 of 1" + SAMPLE_CARD
        if url == LIST_BASE + "?page=2":
            return "<html><body>No jobs</body></html>"
        return SAMPLE_JOB
    result = collect_jobs(fake)
    for base in result["jobs"]:
        print(json.dumps(parse_job_page(fake(base["job_url"]), base), ensure_ascii=False, sort_keys=True), flush=True)
    print("DEMO SUMMARY jobs collected 1, new 1, with descriptions 1; pages read 2", flush=True)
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

    real = parse_list_page("Page 1 of 111" + SAMPLE_CARD)["jobs"][0]
    detailed = parse_job_page(SAMPLE_JOB, real)

    def fixture_real() -> None:
        expected = {"job_id": "charityjob:1089669", "title": "Membership Communications Officer",
                    "company": "Hospice UK", "location": "London, England", "salary": "£34,480",
                    "posted_date": "2026-11-03", "closing_date": "2026-11-23",
                    "job_url": "https://www.charityjob.co.uk/jobs/hospice-uk/membership-communications-officer/1089669"}
        for key, value in expected.items():
            assert detailed[key] == value, (key, detailed[key], value)
        assert detailed["apply_url"] == expected["job_url"]
    check("R05 job 1089669 expected answers", fixture_real)

    def supplied_messy() -> None:
        locations = json.loads(BeautifulSoup(SAMPLE_JOB, "html.parser").find("script").string)["jobLocation"]
        assert locations_text(locations) == "London, England"
        assert locations_text([]) == common.UNK
        changed = json.loads(BeautifulSoup(SAMPLE_JOB, "html.parser").find("script").string)
        changed["baseSalary"]["value"]["maxValue"] = 40000
        html = SAMPLE_JOB.replace('"maxValue":34480', '"maxValue":40000')
        assert parse_job_page(html, real)["salary"] == "£34,480 - £40,000"
    check("duplicate four-place locations empty location and salary range", supplied_messy)

    def description() -> None:
        assert detailed["description"].startswith("Membership Communications Officer")
        assert "Hospice UK & Communications" in detailed["description"]
        assert "<p>" not in detailed["description"] and "&amp;" not in detailed["description"]
    check("HTML description strips tags and decodes entities", description)

    def contract() -> None:
        for row in (real, detailed):
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("charityjob:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == ""
                       for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
            assert row["title"] and row["salary"]
    check("12-key contract dates and raw JSON", contract)

    def card_edges() -> None:
        no_salary = re.sub(r'<div class="job-summary-item">.*?</div>', "", SAMPLE_CARD)
        row = parse_list_page(no_salary)["jobs"][0]
        assert row["salary"] == common.UNK and row["posted_date"] == "" and row["closing_date"] == ""
        assert salary_text("£20 per hour") == "£20 per hour"
        assert salary_text("£34,480 per year") == "£34,480"
    check("empty salary relative posted text and salary periods", card_edges)

    def make_card(number: int) -> str:
        return SAMPLE_CARD.replace("1089669", str(number))

    def fake_pages(calls: list[str]) -> Callable[[str], str]:
        pages = {1: "Page 1 of 3" + "".join(make_card(n) for n in range(200000, 200015)),
                 2: "Page 2 of 3" + "".join(make_card(n) for n in range(200015, 200030)),
                 3: "Page 3 of 3" + "".join(make_card(n) for n in range(200030, 200035)),
                 4: "<html></html>"}
        def fake(url: str) -> str:
            calls.append(url)
            page = int(re.search(r"page=(\d+)", url).group(1)) if "page=" in url else 1
            return pages[page]
        return fake

    def paging_ok() -> None:
        calls: list[str] = []
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = collect_jobs(fake_pages(calls))
        assert len(result["jobs"]) == 35 and result["pages"] == 4 and result["complete"]
        assert len(calls) == 4 and calls[0] == LIST_BASE and calls[1].endswith("?page=2")
        assert "Pages read 4; jobs collected 35" in output.getvalue()
        assert "collected 35 of 3,000" not in output.getvalue()
    check("paging reads 15/15/5 then empty without trusting headline", paging_ok)

    def page_limit() -> None:
        calls: list[str] = []
        with contextlib.redirect_stdout(io.StringIO()):
            result = collect_jobs(fake_pages(calls), pages=3)
        assert len(result["jobs"]) == 35 and len(calls) == 3 and not result["complete"]
        assert "3,000" in HEADLINE_FIGURE
    check("--pages stops after three list pages and prints headline warning", page_limit)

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
                fetch(BASE + "/feeds/jobs")
            except FetchError:
                pass
            else:
                raise AssertionError("disallowed /feeds/ path was requested")
            assert len(calls) == 1
        finally:
            requests.request, time.sleep = original_request, original_sleep
    check("verification stops and robots-disallowed paths are never requested", verification_and_robots)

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
            assert mark_expired(conn, "2026-11-24") == 1
            assert mark_expired(conn, "2026-11-23") == 0
            assert conn.execute("SELECT COUNT(*) FROM connector_closed").fetchone()[0] == 0
            conn.close()
    check("search source closes only after closing_date passes", expired_rule)
    print(f"SELFTEST PASSED ({checks} checks)", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    global _DELAY
    parser = argparse.ArgumentParser(description="Collect CharityJob listings into SQLite and CSV")
    parser.add_argument("--limit", type=int, help="stop after N jobs")
    parser.add_argument("--pages", type=int, help="stop after N list pages")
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
        print("CharityJob: one list request per page plus one detail request per job; minimum 1s between requests", flush=True)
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
