#!/usr/bin/env python3
"""myjobscotland connector, built only from recon pack R03. Python 3.10+."""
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

SOURCE = "myjobscotland"
UA = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 1.0
TIMEOUT = 30
BASE = "https://myjobscotland.gov.uk"
LIST_URL = BASE + "/search-jobs?page={page}"
HERE = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(HERE, "myjobscotland.sqlite")
CSV_FILE = os.path.join(HERE, "myjobscotland_jobs.csv")
_DELAY = MIN_DELAY
_LAST_REQUEST = 0.0

SAMPLE_CARD = r'''<div class="search-result-wrapper"><div class="mjs-card__body">
 <div title="27/10/2026 - 10/11/2026" data-source="cornerstone" class="mjs-card__tag mjs-card__tags">...Promoted...</div>
 <h3 class="mjs-card__title mjs-card__title--medium no-margin"><a href="https://myjobscotland.gov.uk/councils/renfrewshire-council/jobs/registered-manager-permanentfull-time-494353">Registered Manager (Permanent)(Full Time)</a></h3>
 <span class="label">Published by Renfrewshire Council</span>
 <div class="mjs-card__description"><p>Mile End Centre, Paisley</p></div>
 <div class="mjs-card__tags"><span class="mjs-tag mjs-tag__secondary">Full Time</span><span class="mjs-tag mjs-tag__secondary">Permanent</span><span class="mjs-tag mjs-tag__secondary">£51,647.00 - £54,786.00</span><span class="mjs-tag mjs-tag__secondary">Closing on 10/11/2026</span></div>
</div>
<a href="/apply?jobId=PXOFK026203F3VBQB798M8MZY-657628" class="js-apply button" data-job-id="494353">Apply</a>
<span data-date="2026-10-27T00:00:00" class="job-date-added label" title="27/10/2026">Added 1 week ago</span></div>'''
SAMPLE_JOB = r'''<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Registered Manager (Permanent)(Full Time)","datePosted":"2026-10-27T00:00:00","validThrough":"2026-11-10T23:59:59","employmentType":["FULL_TIME"],"baseSalary":{"@type":"MonetaryAmount","currency":"GBP","value":{"@type":"QuantitativeValue","minValue":"51647.00","maxValue":"54786.00","unitText":"YEAR"}},"hiringOrganization":{"@type":"Organization","name":"Renfrewshire Council"},"jobLocation":{"@type":"Place","address":{"@type":"PostalAddress","addressCountry":"GB"}},"description":"<p>Advert  Registered Manager - Telecare &amp; Community Alarms</p><p>Previous applicants need not apply.</p><p>Lead the Future of Tech...</p>"}</script></head><body><h1>Registered Manager</h1></body></html>'''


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


def uk_date(value: Any) -> str:
    text = str(value or "").strip()
    try:
        return dt.datetime.strptime(text, "%d/%m/%Y").date().isoformat()
    except ValueError:
        return ""


def card_date_range(value: Any) -> tuple[str, str]:
    dates = re.findall(r"\b\d{2}/\d{2}/\d{4}\b", str(value or ""))
    if len(dates) != 2:
        return "", ""
    return uk_date(dates[0]), uk_date(dates[1])


def salary_text(text: Any) -> str:
    raw = str(text or "")
    amounts = re.findall(r"£\s*([\d,]+(?:\.\d+)?)", raw)
    if not amounts:
        return common.UNK
    low = amounts[0]
    high = amounts[1] if len(amounts) > 1 else amounts[0]
    result = common.money(low, high) or common.UNK
    period = re.search(r"\bper\s+(day|hour|week|month)\b", raw, re.I)
    if result != common.UNK and period:
        result += " per " + period.group(1).lower()
    return result


def parse_card(body: Any) -> dict[str, Any]:
    link = body.select_one("h3.mjs-card__title a[href]") or body.select_one("h3 a[href]")
    if link is None:
        raise ValueError("myjobscotland card has no job link in the known title element")
    job_url = urljoin(BASE, link.get("href", ""))
    container = body.parent
    apply = container.select_one("a.js-apply[data-job-id]") if container else None
    match = re.search(r"-(\d+)/?$", job_url)
    job_number = match.group(1) if match else (apply.get("data-job-id") if apply else "")
    if not job_number:
        raise ValueError(f"myjobscotland card has no numeric id in {job_url} or Apply data-job-id")
    job = blank_job()
    company = common.UNK
    for label in body.select("span.label"):
        text = label.get_text(" ", strip=True)
        if text.startswith("Published by "):
            company = text[len("Published by "):].strip() or common.UNK
            break
    locations = [p.get_text(" ", strip=True) for p in body.select(".mjs-card__description p")]
    locations = list(dict.fromkeys(text for text in locations if text))
    date_title = ""
    dated = body.select_one("div.mjs-card__tag[title]") or body.select_one("div.mjs-card__tags[title]")
    if dated:
        date_title = dated.get("title", "")
    posted, closing = card_date_range(date_title)
    salary = common.UNK
    for tag in body.select(".mjs-card__tags .mjs-tag"):
        text = tag.get_text(" ", strip=True)
        if "£" in text:
            salary = salary_text(text)
        elif text.startswith("Closing on ") and not closing:
            closing = uk_date(text[len("Closing on "):])
    job.update({
        "job_id": f"myjobscotland:{job_number}", "source": SOURCE,
        "title": link.get_text(" ", strip=True) or common.UNK,
        "company": company, "location": "; ".join(locations) or common.UNK,
        "salary": salary, "description": common.UNK,
        "posted_date": posted, "closing_date": closing, "job_url": job_url,
        "apply_url": urljoin(BASE, apply.get("href", "")) if apply else common.UNK,
        "raw_record": json.dumps({"card_html": str(container or body),
                                  "date_title": date_title,
                                  "apply_href": apply.get("href") if apply else None},
                                 ensure_ascii=False),
    })
    return job


def parse_list_page(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    bodies = soup.select("div.mjs-card__body")
    text = soup.get_text(" ", strip=True)
    match = re.search(r"Showing\s+\d+\s*-\s*\d+\s+of\s+([\d,]+)", text, re.I)
    total = int(match.group(1).replace(",", "")) if match else None
    return {"jobs": [parse_card(body) for body in bodies], "total": total}


def job_posting(html: str) -> dict[str, Any]:
    soup = BeautifulSoup(html, "html.parser")
    scripts = soup.find_all("script", attrs={"type": "application/ld+json"})
    if not scripts:
        raise ValueError("myjobscotland job page has no application/ld+json script")
    for script in scripts:
        try:
            data = json.loads(script.string or script.get_text())
        except json.JSONDecodeError as exc:
            raise ValueError(f"myjobscotland JSON-LD is invalid: {exc}") from exc
        candidates = data if isinstance(data, list) else [data]
        for item in candidates:
            if isinstance(item, dict) and item.get("@type") == "JobPosting":
                return item
    raise ValueError("myjobscotland JSON-LD contains no JobPosting object")


def parse_job_page(html: str, base_job: dict[str, Any]) -> dict[str, Any]:
    data = job_posting(html)
    job = dict(base_job)
    organisation = data.get("hiringOrganization")
    if isinstance(organisation, dict) and organisation.get("name"):
        job["company"] = str(organisation["name"]).strip()
    value = data.get("baseSalary", {}).get("value", {}) if isinstance(data.get("baseSalary"), dict) else {}
    if isinstance(value, dict) and (value.get("minValue") not in (None, "") or value.get("maxValue") not in (None, "")):
        low = value.get("minValue", value.get("maxValue"))
        high = value.get("maxValue", value.get("minValue"))
        job["salary"] = common.money(low, high) or common.UNK
    else:
        job["salary"] = common.UNK
    job["posted_date"] = iso_prefix(data.get("datePosted"))
    job["closing_date"] = iso_prefix(data.get("validThrough"))
    job["description"] = html_text(data.get("description")) or common.UNK
    # R03 says JSON-LD jobLocation has no town: retain the list-card location.
    return job


def looks_like_verification(text: str) -> bool:
    sample = text[:200000].lower()
    return any(mark in sample for mark in (
        "<title>just a moment", "checking your browser", "verify you are human",
        "cf-chl-challenge", "attention required! | cloudflare",
    ))


def fetch(url: str) -> requests.Response:
    """The only internet-touching function; no retry or block workaround."""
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


def collect_jobs(transport: Callable[[str], str], limit: int | None = None,
                 pages: int | None = None) -> dict[str, Any]:
    jobs: list[dict[str, Any]] = []
    seen: set[str] = set()
    total: int | None = None
    page = 0
    ended = False
    stopped_early = False
    while True:
        if pages is not None and page >= pages:
            stopped_early = True
            break
        parsed = parse_list_page(transport(LIST_URL.format(page=page)))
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
        page += 1
        if stopped_early:
            break
        if not parsed["jobs"]:
            ended = True
            break
        if page_new == 0:
            raise ValueError(f"myjobscotland page {page - 1} repeated all job ids; refusing to loop")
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


def run(conn: Any, transport: Callable[[str], str], limit: int | None,
        pages: int | None) -> dict[str, int]:
    result = collect_jobs(transport, limit, pages)
    jobs = result["jobs"]
    new_count = described = 0
    for index, base in enumerate(jobs, 1):
        job = parse_job_page(transport(base["job_url"]), base)
        is_new = not common.is_known(conn, SOURCE, job["job_id"])
        common.save_job(conn, job)
        new_count += int(is_new)
        described += int(job["description"] != common.UNK)
        print(f"[{index}/{len(jobs)}] {job['job_id']}: detail saved ({'new' if is_new else 'existing'})", flush=True)
    if result["complete"] and result["total"] == len(jobs):
        print(f"Complete feed: marked {close_missing(conn, jobs)} missing jobs closed", flush=True)
    else:
        print("Partial or count-mismatched run: no jobs marked closed", flush=True)
    total = result["total"] if result["total"] is not None else "unknown"
    print(f"SUMMARY jobs collected {len(jobs)}, new {new_count}, with descriptions {described}; collected {len(jobs)} of {total}", flush=True)
    return {"collected": len(jobs), "new": new_count, "described": described}


def demo() -> int:
    def fake(url: str) -> str:
        if "search-jobs?page=0" in url:
            return "Showing 1 - 1 of 1" + SAMPLE_CARD
        if "search-jobs?page=1" in url:
            return "<html><body>No job cards</body></html>"
        return SAMPLE_JOB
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

    parsed = parse_list_page("Showing 1 - 25 of 2092" + SAMPLE_CARD)
    real = parsed["jobs"][0]
    detailed = parse_job_page(SAMPLE_JOB, real)

    def fixture_real() -> None:
        expected = {"job_id": "myjobscotland:494353",
                    "title": "Registered Manager (Permanent)(Full Time)",
                    "company": "Renfrewshire Council", "location": "Mile End Centre, Paisley",
                    "salary": "£51,647 - £54,786", "posted_date": "2026-10-27",
                    "closing_date": "2026-11-10",
                    "job_url": "https://myjobscotland.gov.uk/councils/renfrewshire-council/jobs/registered-manager-permanentfull-time-494353"}
        for key, value in expected.items():
            assert detailed[key] == value, (key, detailed[key], value)
        assert real["apply_url"] == "https://myjobscotland.gov.uk/apply?jobId=PXOFK026203F3VBQB798M8MZY-657628"
    check("R03 job 494353 expected answers and Apply URL", fixture_real)
    check("card UK date range converts to ISO", lambda: (_ for _ in ()).throw(AssertionError(card_date_range("27/10/2026 - 10/11/2026"))) if card_date_range("27/10/2026 - 10/11/2026") != ("2026-10-27", "2026-11-10") else None)

    def no_salary() -> None:
        without = re.sub(r'<span class="mjs-tag mjs-tag__secondary">£51,647\.00 - £54,786\.00</span>', "", SAMPLE_CARD)
        row = parse_list_page(without)["jobs"][0]
        assert row["salary"] == common.UNK
    check("card without salary tag gives _unknown_", no_salary)

    def detail_messy() -> None:
        assert detailed["description"].startswith("Advert Registered Manager - Telecare & Community Alarms")
        assert "<p>" not in detailed["description"] and "&amp;" not in detailed["description"]
        assert detailed["location"] == "Mile End Centre, Paisley"
        same = salary_text("£30,000 - £30,000")
        assert same == "£30,000"
    check("JSON-LD HTML entities no-town rule and equal salary", detail_messy)

    def contract() -> None:
        for row in (real, detailed):
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("myjobscotland:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == ""
                       for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
            assert row["title"] and row["location"]
    check("12-key contract dates and raw JSON", contract)

    def missing_fields() -> None:
        card = SAMPLE_CARD.replace("Mile End Centre, Paisley", "").replace("Published by Renfrewshire Council", "")
        row = parse_list_page(card)["jobs"][0]
        assert row["location"] == common.UNK and row["company"] == common.UNK
        assert card_date_range("no dates") == ("", "")
        assert uk_date("2026-11-10") == ""
    check("empty card fields and invalid UK dates stay unknown", missing_fields)

    def make_card(number: int) -> str:
        return SAMPLE_CARD.replace("494353", str(number))

    def fake_pages(total: int, calls: list[str]) -> Callable[[str], str]:
        pages = ["Showing 1 - 25 of %d%s" % (total, "".join(make_card(n) for n in range(500000, 500025))),
                 "".join(make_card(n) for n in range(500025, 500050)),
                 "".join(make_card(n) for n in range(500050, 500055)), "<html></html>"]
        def fake(url: str) -> str:
            calls.append(url)
            page = int(re.search(r"page=(\d+)", url).group(1))
            return pages[page]
        return fake

    def paging_ok() -> None:
        calls: list[str] = []
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = collect_jobs(fake_pages(55, calls))
        assert len(result["jobs"]) == 55 and result["pages"] == 4 and result["complete"]
        assert len(calls) == 4 and calls[-1].endswith("page=3")
        assert "WARNING" not in output.getvalue()
    check("zero-based paging visits 25/25/5 then empty page", paging_ok)

    def paging_warning() -> None:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            result = collect_jobs(fake_pages(60, []))
        assert len(result["jobs"]) == 55 and "WARNING collected 55 of 60" in output.getvalue()
    check("stated-total mismatch prints warning", paging_warning)

    def page_limit() -> None:
        calls: list[str] = []
        with contextlib.redirect_stdout(io.StringIO()):
            result = collect_jobs(fake_pages(55, calls), pages=2)
        assert len(result["jobs"]) == 50 and len(calls) == 2 and not result["complete"]
    check("--pages 2 stores 50 list records and is partial", page_limit)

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
            assert close_missing(conn, []) == 1
            assert close_missing(conn, [detailed]) == 0
            assert conn.execute("SELECT COUNT(*) FROM connector_closed").fetchone()[0] == 0
            conn.close()
    check("complete-feed closure bookkeeping is reversible", closure_rule)
    print(f"SELFTEST PASSED ({checks} checks)", flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    global _DELAY
    parser = argparse.ArgumentParser(description="Collect every current myjobscotland job into SQLite and CSV")
    parser.add_argument("--limit", type=int, help="stop after N jobs")
    parser.add_argument("--pages", type=int, help="stop after N zero-based list pages")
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
        print("myjobscotland: about 84 list requests plus one detail request per job; minimum 1s between requests", flush=True)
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
