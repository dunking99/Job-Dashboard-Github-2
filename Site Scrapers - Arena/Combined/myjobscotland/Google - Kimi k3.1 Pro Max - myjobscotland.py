#!/usr/bin/env python3
"""myjobscotland connector; pure parsers, thin urllib transport, no framework."""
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
from datetime import datetime
from pathlib import Path
from unittest import mock

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # provides init_db, save_job, is_known, clean, money, export_csv, UNK, CSV_COLUMNS

SOURCE = "myjobscotland"
MIN_DELAY = 1.0
PAGE_SIZE = 25
BASE_URL = "https://myjobscotland.gov.uk"
LIST_URL = BASE_URL + "/search-jobs?page={page}"
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "myjobscotland.sqlite")
CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "myjobscotland_jobs.csv")
USER_AGENT = "PersonalJobFinder/1.0 (personal use)"
REQUEST_DELAY = MIN_DELAY
_last_request = None

CARD_SAMPLE = r'''<div class="mjs-card">
 <div class="mjs-card__body">
 <div title="27/10/2026 - 10/11/2026" data-source="cornerstone" class="mjs-card__tag mjs-card__tags">...Promoted...</div>
 <h3 class="mjs-card__title mjs-card__title--medium no-margin"><a href="https://myjobscotland.gov.uk/councils/renfrewshire-council/jobs/registered-manager-permanentfull-time-494353">Registered Manager (Permanent)(Full Time)</a></h3>
 <span class="label">Published by Renfrewshire Council</span>
 <div class="mjs-card__description"><p>Mile End Centre, Paisley</p></div>
 <div class="mjs-card__tags"><span class="mjs-tag mjs-tag__secondary">Full Time</span><span class="mjs-tag mjs-tag__secondary">Permanent</span><span class="mjs-tag mjs-tag__secondary">£51,647.00 - £54,786.00</span><span class="mjs-tag mjs-tag__secondary">Closing on 10/11/2026</span></div>
</div>
<a href="/apply?jobId=PXOFK026203F3VBQB798M8MZY-657628" class="js-apply button" data-job-id="494353">Apply</a>
<span data-date="2026-10-27T00:00:00" class="job-date-added label" title="27/10/2026">Added 1 week ago</span>
</div>'''
LIST_PAGE_SAMPLE = "<html><body><p>Showing 1 - 25 of 2092</p>" + CARD_SAMPLE + "</body></html>"
JOB_PAGE_SAMPLE = r'''<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Registered Manager (Permanent)(Full Time)","datePosted":"2026-10-27T00:00:00","employmentType":["FULL_TIME"],"validThrough":"2026-11-10T23:59:59","baseSalary":{"@type":"MonetaryAmount","currency":"GBP","value":{"@type":"QuantitativeValue","minValue":"51647.00","maxValue":"54786.00","unitText":"YEAR"}},"hiringOrganization":{"@type":"Organization","name":"Renfrewshire Council"},"jobLocation":{"@type":"Place","address":{"@type":"PostalAddress","addressCountry":"GB"}},"description":"Advert  Registered Manager - Telecare &amp; Community Alarms   Previous applicants need not apply.   Lead the Future of Tech..."}</script></head><body><h1>Registered Manager</h1></body></html>'''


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
    """The only internet function. No retries, proxy use, or browser impersonation."""
    _wait()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status = response.getcode()
            body = response.read()
            charset = response.headers.get_content_charset() if hasattr(response, "headers") and hasattr(response.headers, "get_content_charset") else None
            text = body.decode(charset or "utf-8", errors="replace")
            if status in (403, 429, 503):
                raise BlockStop(f"myjobscotland returned HTTP {status}; stopping without retry: {url}")
            if _looks_blocked(text):
                raise BlockStop(f"myjobscotland returned a verification page; stopping without retry: {url}")
            return text
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429, 503):
            raise BlockStop(f"myjobscotland returned HTTP {exc.code}; stopping without retry: {url}") from exc
        raise FetchError(f"myjobscotland HTTP {exc.code} for {url}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FetchError(f"myjobscotland request failed for {url}: {exc}") from exc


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


def parse_uk_date_title(value):
    if not isinstance(value, str):
        return "", ""
    match = re.fullmatch(r"\s*(\d{2}/\d{2}/\d{4})\s*-\s*(\d{2}/\d{2}/\d{4})\s*", value)
    if not match:
        return "", ""
    try:
        posted = datetime.strptime(match.group(1), "%d/%m/%Y").date().isoformat()
        closing = datetime.strptime(match.group(2), "%d/%m/%Y").date().isoformat()
    except ValueError:
        return "", ""
    return posted, closing


def salary_with_period(minimum, maximum, unit):
    amount = common.money(minimum, maximum)
    if not amount:
        return common.UNK
    periods = {"YEAR": "", "DAY": " per day", "HOUR": " per hour", "WEEK": " per week", "MONTH": " per month"}
    key = str(unit or "YEAR").upper()
    if key not in periods:
        raise ValueError(f"myjobscotland baseSalary has unsupported unitText {unit!r}")
    return amount + periods[key]


def card_salary(body):
    for tag in body.select(".mjs-card__tags .mjs-tag"):
        text = tag.get_text(" ", strip=True)
        if "£" not in text:
            continue
        amounts = re.findall(r"£\s*([\d,]+(?:\.\d{1,2})?)", text)
        if amounts:
            amount = common.money(amounts[0], amounts[1] if len(amounts) > 1 else amounts[0])
            suffix = ""
            period = re.search(r"\bper\s+(day|hour|week|month|year)\b", text, re.I)
            if period and period.group(1).lower() != "year":
                suffix = " per " + period.group(1).lower()
            return (amount + suffix) if amount else common.UNK
    return common.UNK


def parse_list_card(body):
    """Take one .mjs-card__body element and return a 12-key job row."""
    anchor = body.select_one("h3.mjs-card__title a[href]")
    if anchor is None:
        raise ValueError("myjobscotland card has no h3.mjs-card__title link")
    job_url = urllib.parse.urljoin(BASE_URL, anchor.get("href", ""))
    match = re.search(r"-(\d+)/?$", urllib.parse.urlsplit(job_url).path)
    if not match:
        raise ValueError(f"myjobscotland job URL has no trailing numeric id: {job_url}")
    identifier = match.group(1)
    container = body.parent
    apply = container.find("a", attrs={"data-job-id": True}) if container else None
    if apply is not None and str(apply.get("data-job-id")) != identifier:
        raise ValueError(f"myjobscotland URL id {identifier} differs from Apply data-job-id {apply.get('data-job-id')}")
    company = common.UNK
    for label in body.select("span.label"):
        text = label.get_text(" ", strip=True)
        if text.startswith("Published by "):
            company = text[len("Published by "):].strip() or common.UNK
            break
    locations = []
    for paragraph in body.select(".mjs-card__description p"):
        text = paragraph.get_text(" ", strip=True)
        if text and text not in locations:
            locations.append(text)
    date_title = ""
    promoted = body.select_one(".mjs-card__tag[title]")
    if promoted:
        date_title = promoted.get("title", "")
    posted, closing = parse_uk_date_title(date_title)
    apply_url = urllib.parse.urljoin(BASE_URL, apply.get("href", "")) if apply is not None else common.UNK
    raw = {"id": identifier, "title": anchor.get_text(" ", strip=True), "company": company,
           "locations": locations, "salary_text": card_salary(body), "date_title": date_title,
           "job_url": job_url, "apply_url": apply_url,
           "apply_data_job_id": apply.get("data-job-id") if apply is not None else None}
    return {"job_id": f"myjobscotland:{identifier}", "source": SOURCE,
            "title": anchor.get_text(" ", strip=True) or common.UNK, "company": company,
            "location": "; ".join(locations) if locations else common.UNK,
            "salary": card_salary(body), "description": common.UNK,
            "posted_date": posted, "closing_date": closing, "job_url": job_url,
            "apply_url": apply_url, "raw_record": json.dumps(raw, ensure_ascii=False)}


def parse_stated_total(soup):
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
    match = re.search(r"\bShowing\s+[\d,]+\s*-\s*[\d,]+\s+of\s+([\d,]+)\b", text, re.I)
    return int(match.group(1).replace(",", "")) if match else None


def parse_list_page(html):
    soup = BeautifulSoup(html, "html.parser")
    bodies = soup.select(".mjs-card__body")
    return [parse_list_card(body) for body in bodies], parse_stated_total(soup)


def job_posting_from_page(html):
    soup = BeautifulSoup(html, "html.parser")
    scripts = soup.find_all("script", attrs={"type": "application/ld+json"})
    if not scripts:
        raise ValueError("myjobscotland job page has no application/ld+json script")
    errors = []
    for script in scripts:
        try:
            payload = json.loads(script.string or script.get_text())
        except json.JSONDecodeError as exc:
            errors.append(str(exc))
            continue
        candidates = payload if isinstance(payload, list) else payload.get("@graph", [payload]) if isinstance(payload, dict) else []
        for candidate in candidates:
            if isinstance(candidate, dict) and candidate.get("@type") == "JobPosting":
                return candidate
    raise ValueError("myjobscotland job page has no JobPosting JSON-LD" + (f": {errors}" if errors else ""))


def parse_job_page(html, base_job):
    posting = job_posting_from_page(html)
    job = dict(base_job)
    organization = posting.get("hiringOrganization")
    if isinstance(organization, dict) and str(organization.get("name") or "").strip():
        job["company"] = str(organization["name"]).strip()
    value = posting.get("baseSalary", {}).get("value") if isinstance(posting.get("baseSalary"), dict) else None
    if isinstance(value, dict):
        job["salary"] = salary_with_period(value.get("minValue"), value.get("maxValue"), value.get("unitText", "YEAR"))
    else:
        job["salary"] = common.UNK
    job["posted_date"] = iso_prefix(posting.get("datePosted"))
    job["closing_date"] = iso_prefix(posting.get("validThrough"))
    job["description"] = html_to_text(posting.get("description")) or common.UNK
    raw = {"card": json.loads(base_job["raw_record"]), "job_posting": posting}
    job["raw_record"] = json.dumps(raw, ensure_ascii=False)
    return job


def crawl_list(fetch_fn, limit=0, pages=0):
    jobs, seen = [], set()
    page = 0
    stated_total = None
    stopped_early = False
    requests = 0
    while True:
        html = fetch_fn(LIST_URL.format(page=page))
        requests += 1
        page_jobs, total = parse_list_page(html)
        if stated_total is None and total is not None:
            stated_total = total
        elif total is not None and stated_total is not None and total != stated_total:
            print(f"WARNING: stated total changed during run: {stated_total} then {total}", flush=True)
        for job in page_jobs:
            if job["job_id"] in seen:
                continue
            if limit and len(jobs) >= limit:
                stopped_early = True
                break
            seen.add(job["job_id"])
            jobs.append(job)
        expected_pages = max(1, math.ceil((stated_total or 0) / PAGE_SIZE))
        print(f"[{page + 1}/{expected_pages}] page {page}: {len(page_jobs)} jobs, {len(jobs)} collected", flush=True)
        page += 1
        if not page_jobs:
            break
        if (limit and len(jobs) >= limit) or stopped_early:
            stopped_early = True
            break
        if pages and page >= pages:
            stopped_early = True
            break
    complete = not stopped_early
    if complete and stated_total is not None and len(jobs) != stated_total:
        print(f"WARNING: collected {len(jobs)} of {stated_total}; counts differ", flush=True)
    if complete and stated_total is None:
        print("WARNING: no 'Showing ... of ...' total was found; completeness cannot be verified", flush=True)
    return jobs, stated_total, complete, requests


def store_job(conn, job):
    old = conn.execute("SELECT description FROM jobs WHERE source=? AND job_id=?",
                       (SOURCE, job["job_id"])).fetchone()
    final = dict(job)
    if old and old[0] and old[0] != common.UNK and final["description"] == common.UNK:
        final["description"] = old[0]
    common.save_job(conn, final)
    return final


def closed_candidates(conn, seen_ids):
    rows = conn.execute("SELECT job_id FROM jobs WHERE source=?", (SOURCE,)).fetchall()
    return [row[0] for row in rows if row[0] not in seen_ids]


def export_and_summary(conn, csv_path, jobs, new_count, total=None, complete=False):
    descriptions = sum(job["description"] != common.UNK for job in jobs)
    common.export_csv(conn, SOURCE, csv_path)
    line = f"SUMMARY: jobs collected {len(jobs)}, new {new_count}, with descriptions {descriptions}"
    if total is not None:
        line += f", collected {len(jobs)} of {total}"
        if len(jobs) != total:
            line += " WARNING counts differ" + ("" if complete else " (partial run)")
    print(line + f"; CSV {csv_path}", flush=True)


def fake_fetch_factory(total=30, mismatch_total=None, blocked=False):
    calls = []
    def fake(url):
        calls.append(url)
        if blocked:
            raise BlockStop("fake HTTP 403")
        if "/search-jobs?" in url:
            page = int(urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)["page"][0])
            start, end = page * PAGE_SIZE, min((page + 1) * PAGE_SIZE, total)
            cards = []
            for index in range(start, max(start, end)):
                identifier = str(494353 + index)
                cards.append(CARD_SAMPLE.replace("494353", identifier))
            shown_total = mismatch_total if mismatch_total is not None else total
            return f"<html><body><p>Showing {start + 1 if cards else 0} - {end if cards else 0} of {shown_total}</p>{''.join(cards)}</body></html>"
        return JOB_PAGE_SAMPLE
    return fake, calls


def run_demo():
    fake, _ = fake_fetch_factory(6)
    jobs, total, complete, _ = crawl_list(fake)
    conn = common.init_db(":memory:")
    stored, new_count = [], 0
    for index, base in enumerate(jobs, 1):
        job = parse_job_page(fake(base["job_url"]), base)
        print(f"[{index}/{len(jobs)}] detail {job['job_id']}", flush=True)
        new_count += 0 if common.is_known(conn, SOURCE, job["job_id"]) else 1
        saved = store_job(conn, job)
        stored.append(saved)
        print(json.dumps(saved, ensure_ascii=False), flush=True)
    export_and_summary(conn, os.path.join(tempfile.gettempdir(), "myjobscotland_demo_jobs.csv"), stored, new_count, total, complete)
    conn.close()
    return 0


def selftest():
    checks = []
    def check(name, function): checks.append((name, function))

    def card_expected():
        jobs, total = parse_list_page(LIST_PAGE_SAMPLE)
        job = jobs[0]
        expected = {"job_id": "myjobscotland:494353", "title": "Registered Manager (Permanent)(Full Time)",
                    "company": "Renfrewshire Council", "location": "Mile End Centre, Paisley",
                    "salary": "£51,647 - £54,786", "posted_date": "2026-10-27", "closing_date": "2026-11-10",
                    "job_url": "https://myjobscotland.gov.uk/councils/renfrewshire-council/jobs/registered-manager-permanentfull-time-494353"}
        assert total == 2092 and len(jobs) == 1
        assert all(job[key] == value for key, value in expected.items()), job
        assert job["apply_url"] == "https://myjobscotland.gov.uk/apply?jobId=PXOFK026203F3VBQB798M8MZY-657628"
    check("real card matches hand-written fields total and Apply URL", card_expected)

    def detail_expected():
        base, _ = parse_list_page(LIST_PAGE_SAMPLE)
        job = parse_job_page(JOB_PAGE_SAMPLE, base[0])
        assert job["job_id"] == "myjobscotland:494353" and job["company"] == "Renfrewshire Council"
        assert job["location"] == "Mile End Centre, Paisley" and job["salary"] == "£51,647 - £54,786"
        assert job["posted_date"] == "2026-10-27" and job["closing_date"] == "2026-11-10"
        assert job["description"].startswith("Advert Registered Manager - Telecare & Community Alarms")
        assert "<p>" not in job["description"] and "&amp;" not in job["description"]
    check("real JobPosting JSON-LD detail and plain description", detail_expected)

    def uk_dates():
        assert parse_uk_date_title("27/10/2026 - 10/11/2026") == ("2026-10-27", "2026-11-10")
        assert parse_uk_date_title("10/11/2026 - 27/10/2026") == ("2026-11-10", "2026-10-27")
        assert parse_uk_date_title("31/02/2026 - 10/11/2026") == ("", "")
        assert parse_uk_date_title("not supplied") == ("", "")
    check("UK card date title converts day month year without guessing", uk_dates)

    def salary_edges():
        assert salary_with_period("51647.00", "51647.00", "YEAR") == "£51,647"
        assert salary_with_period("100", "120", "DAY") == "£100 - £120 per day"
        assert salary_with_period(None, None, "YEAR") == common.UNK
    check("equal salary bounds one figure day period and empty salary", salary_edges)

    def messy_card():
        html = CARD_SAMPLE.replace('<span class="mjs-tag mjs-tag__secondary">£51,647.00 - £54,786.00</span>', "")
        html = html.replace("<p>Mile End Centre, Paisley</p>", "<p>Mile End Centre, Paisley</p><p>Mile End Centre, Paisley</p><p>Glasgow &amp; West</p>")
        job = parse_list_page(html)[0][0]
        assert job["salary"] == common.UNK
        assert job["location"] == "Mile End Centre, Paisley; Glasgow & West"
        no_location = parse_list_page(re.sub(r'<div class="mjs-card__description">.*?</div>', "", CARD_SAMPLE))[0][0]
        assert no_location["location"] == common.UNK
    check("missing salary duplicate locations and escaped HTML", messy_card)

    def missing_fields():
        posting = job_posting_from_page(JOB_PAGE_SAMPLE)
        del posting["baseSalary"]
        del posting["datePosted"]
        html = '<script type="application/ld+json">' + json.dumps(posting) + "</script>"
        job = parse_job_page(html, parse_list_page(LIST_PAGE_SAMPLE)[0][0])
        assert job["salary"] == common.UNK and job["posted_date"] == ""
        try:
            parse_job_page("<html><p>No metadata</p></html>", parse_list_page(LIST_PAGE_SAMPLE)[0][0])
            assert False, "missing JSON-LD did not fail loudly"
        except ValueError as exc:
            assert "no application/ld+json" in str(exc)
    check("missing salary/date fields and missing JSON-LD fail safely", missing_fields)

    def contracts():
        base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
        for row in (base, parse_job_page(JOB_PAGE_SAMPLE, base)):
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("myjobscotland:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == "" for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
            assert ";  " not in row["location"]
    check("12-key contract prefix dates JSON raw record and locations", contracts)

    def paging_ok():
        fake, calls = fake_fetch_factory(30)
        output = io.StringIO()
        with redirect_stdout(output):
            jobs, total, complete, requests = crawl_list(fake)
        assert len(jobs) == 30 and total == 30 and complete and requests == 3 and len(calls) == 3
        assert "page=0" in calls[0] and "page=1" in calls[1] and "page=2" in calls[2]
        assert "WARNING" not in output.getvalue()
    check("zero-based paging visits 25+5+empty and stops without warning", paging_ok)

    def paging_warning():
        fake, _ = fake_fetch_factory(30, mismatch_total=35)
        output = io.StringIO()
        with redirect_stdout(output):
            jobs, total, complete, _ = crawl_list(fake)
        assert len(jobs) == 30 and total == 35 and complete
        assert "WARNING" in output.getvalue() and "30 of 35" in output.getvalue()
    check("stated total mismatch prints explicit warning", paging_warning)

    def limits():
        fake, calls = fake_fetch_factory(60)
        with redirect_stdout(io.StringIO()):
            jobs, _, complete, requests = crawl_list(fake, pages=2)
        assert len(jobs) == 50 and requests == 2 and len(calls) == 2 and not complete
        fake2, _ = fake_fetch_factory(60)
        with redirect_stdout(io.StringIO()):
            limited, _, complete2, _ = crawl_list(fake2, limit=5)
        assert len(limited) == 5 and not complete2
    check("--pages 2 yields 50 and --limit truncates partial run", limits)

    def database():
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "db.sqlite"))
            base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
            detail = parse_job_page(JOB_PAGE_SAMPLE, base)
            store_job(conn, detail)
            store_job(conn, detail)
            assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1
            store_job(conn, base)
            assert conn.execute("SELECT description FROM jobs").fetchone()[0] == detail["description"]
            path = os.path.join(folder, "jobs.csv")
            assert common.export_csv(conn, SOURCE, path) == 1
            with open(path, newline="", encoding="utf-8") as handle:
                rows = list(csv.reader(handle))
            assert rows[0] == common.CSV_COLUMNS and len(rows) == 2
            conn.close()
    check("database duplicate protection description retention and CSV", database)

    def honesty():
        calls = []
        class Response:
            headers = {}
            def getcode(self): return 200
            def read(self): return LIST_PAGE_SAMPLE.encode()
            def __enter__(self): return self
            def __exit__(self, *args): return False
        def fake_urlopen(request, timeout):
            calls.append((request, timeout)); return Response()
        global _last_request
        _last_request = None
        with mock.patch("urllib.request.urlopen", fake_urlopen), mock.patch("time.sleep", lambda _: None):
            fetch("https://example.test/search-jobs?page=0")
        assert calls[0][0].get_header("User-agent") == USER_AGENT and calls[0][1] == 30 and len(calls) == 1
    check("honest User-Agent and 30-second timeout", honesty)

    def no_retry():
        calls = []
        def denied(request, timeout):
            calls.append(request); raise urllib.error.HTTPError(request.full_url, 503, "Blocked", {}, None)
        global _last_request
        _last_request = None
        with mock.patch("urllib.request.urlopen", denied), mock.patch("time.sleep", lambda _: None):
            try:
                fetch("https://example.test/")
                assert False, "503 did not stop"
            except BlockStop:
                pass
        assert len(calls) == 1
    check("HTTP 503 stops once without retry", no_retry)

    def blocked_main():
        with tempfile.TemporaryDirectory() as folder:
            fake, calls = fake_fetch_factory(blocked=True)
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(["--pages", "1"], fetch_fn=fake, db_path=os.path.join(folder, "b.sqlite"), csv_path=os.path.join(folder, "b.csv"))
            assert code == 2 and len(calls) == 1 and os.path.exists(os.path.join(folder, "b.csv"))
            assert "exit code 2" in output.getvalue()
    check("blocked run exits 2 and writes CSV", blocked_main)

    def verification():
        with tempfile.TemporaryDirectory() as folder:
            calls = []
            def verify(url):
                calls.append(url); raise BlockStop("Just a moment verification")
            with redirect_stdout(io.StringIO()):
                code = main([], fetch_fn=verify, db_path=os.path.join(folder, "v.sqlite"), csv_path=os.path.join(folder, "v.csv"))
            assert code == 2 and len(calls) == 1
    check("verification page stop exits 2 without retry", verification)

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
    parser = argparse.ArgumentParser(description="Collect the complete current myjobscotland list and job descriptions.")
    parser.add_argument("--limit", type=int, default=0, help="Stop after N jobs")
    parser.add_argument("--pages", type=int, default=0, help="Stop after N zero-based list pages")
    parser.add_argument("--delay", type=float, default=MIN_DELAY, help="Seconds between requests; minimum 1")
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
        print("ERROR: --delay may not be below 1 second", flush=True)
        return 1
    if args.limit < 0 or args.pages < 0:
        print("ERROR: --limit and --pages must be positive or zero", flush=True)
        return 1
    REQUEST_DELAY = args.delay
    transport = fetch_fn or fetch
    conn = common.init_db(db_path or DB_FILE)
    output_csv = csv_path or CSV_FILE
    stored, new_count = [], 0
    stated_total, complete = None, False
    code = 0
    try:
        jobs, stated_total, complete, _ = crawl_list(transport, args.limit, args.pages)
        for index, base in enumerate(jobs, 1):
            job = parse_job_page(transport(base["job_url"]), base)
            print(f"[{index}/{len(jobs)}] detail {job['job_id']}: {job['title'][:55]}", flush=True)
            new_count += 0 if common.is_known(conn, SOURCE, job["job_id"]) else 1
            stored.append(store_job(conn, job))
        if complete:
            missing = closed_candidates(conn, {job["job_id"] for job in jobs})
            print(f"{len(missing)} previously stored jobs absent from this complete feed (closed candidates)", flush=True)
        else:
            print("Partial run; closed-job check skipped", flush=True)
    except BlockStop as exc:
        print(f"STOP: {exc}; stopped for a block or quota, exit code 2", flush=True)
        code = 2
    except (FetchError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", flush=True)
        code = 1
    finally:
        export_and_summary(conn, output_csv, stored, new_count, stated_total, complete)
        conn.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
