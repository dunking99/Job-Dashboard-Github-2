#!/usr/bin/env python3
"""Jobs Go Public connector; resumable list mode and explicitly bounded detail mode."""
import argparse
import csv
import html as html_module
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
from datetime import date
from pathlib import Path
from unittest import mock

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # provides init_db, save_job, is_known, clean, money, export_csv, UNK, CSV_COLUMNS

SOURCE = "jobsgopublic"
MIN_DELAY = 10.0
PAGE_SIZE = 10
BASE_URL = "https://www.jobsgopublic.com"
LIST_URL = BASE_URL + "/jobs"
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobsgopublic.sqlite")
CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobsgopublic_jobs.csv")
USER_AGENT = "PersonalJobFinder/1.0 (personal use)"
REQUEST_DELAY = MIN_DELAY
_last_request = None

CARD_SAMPLE = r'''<div class="jcl-job-teaser-content">
 <div class="jcl-job-teaser-title"><a data-avoid-redirect="true" href="/job/senior-economic-development-tourism-officer-103898">Senior Economic Development &amp; Tourism Officer</a></div>
 <div class="jcl-job-teaser-company"><div class="jobTeaser_companyName___rhEr"><a id="job-teaser-company-link" href="/organization/ashford-borough-council">Ashford Borough Council</a></div></div>
 <div class="jcl-job-teaser-location" data-testid="jcl-job-teaser-location"><span class="popoverlist-no-list-item">Ashford</span></div>
 <div class="jcl-job-teaser-remote">Hybrid</div>
 <div class="jcl-job-teaser-salary">£42,552 - £45,858 per year</div>
</div>'''
LIST_PAGE_SAMPLE = "<html><body><h1>9,252 jobs</h1>" + CARD_SAMPLE + "</body></html>"
JOB_PAGE_SAMPLE = r'''<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Senior Workforce Project Lead","datePosted":"2026-10-30T11:14:21+00:00","validThrough":"2026-11-09T23:59:21+00:00","employmentType":"FULL_TIME","hiringOrganization":{"@type":"Organization","name":"Royal College of Pathologists"},"jobLocation":{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"City of London","addressCountry":"GB","addressRegion":"","postalCode":""}},"baseSalary":{"@type":"MonetaryAmount","currency":"GBP","value":{"@type":"QuantitativeValue","unitText":"YEAR","value":"","minValue":44694,"maxValue":44694}},"description":"&lt;p&gt;&lt;strong&gt;Senior Workforce Project Lead&lt;/strong&gt;&lt;br&gt;&lt;strong&gt;£44,694&lt;/strong&gt;&lt;/p&gt;&lt;p&gt;Project lead advert text &amp;amp; details.&lt;/p&gt;"}</script></head><body></body></html>'''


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
    """Only internet function. Crawl-delay 10 is enforced by REQUEST_DELAY >= 10."""
    if urllib.parse.urlsplit(url).path.startswith("/api/gmapi"):
        raise FetchError(f"Refusing robots.txt-disallowed Jobs Go Public path: {url}")
    _wait()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status = response.getcode()
            body = response.read()
            charset = response.headers.get_content_charset() if hasattr(response, "headers") and hasattr(response.headers, "get_content_charset") else None
            text = body.decode(charset or "utf-8", errors="replace")
            if status in (403, 429, 503):
                raise BlockStop(f"Jobs Go Public returned HTTP {status}; stopping without retry: {url}")
            if _looks_blocked(text):
                raise BlockStop(f"Jobs Go Public returned a verification page; stopping without retry: {url}")
            return text
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429, 503):
            raise BlockStop(f"Jobs Go Public returned HTTP {exc.code}; stopping without retry: {url}") from exc
        raise FetchError(f"Jobs Go Public HTTP {exc.code} for {url}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FetchError(f"Jobs Go Public request failed for {url}: {exc}") from exc


def html_to_text(value, unescape_first=False):
    if not value:
        return ""
    source = html_module.unescape(str(value)) if unescape_first else str(value)
    marked = re.sub(r"(?i)<br\s*/?>", "\n", source)
    marked = re.sub(r"(?i)</(?:p|li|h[1-6]|div|section|ul|ol)>", "\n", marked)
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip()
             for line in common.clean(marked).split("\n")]
    return "\n".join(line for line in lines if line)


def iso_prefix(value):
    if not isinstance(value, str):
        return ""
    candidate = value[:10]
    return candidate if re.fullmatch(r"\d{4}-\d{2}-\d{2}", candidate) else ""


def salary_from_text(text):
    amounts = re.findall(r"£\s*([\d,]+(?:\.\d{1,2})?)", text or "")
    if not amounts:
        return common.UNK
    amount = common.money(amounts[0], amounts[1] if len(amounts) > 1 else amounts[0])
    period = re.search(r"\bper\s+(day|hour|week|month|year)\b", text or "", re.I)
    suffix = "" if not period or period.group(1).lower() == "year" else " per " + period.group(1).lower()
    return amount + suffix if amount else common.UNK


def salary_from_posting(posting, fallback=common.UNK):
    base = posting.get("baseSalary")
    value = base.get("value") if isinstance(base, dict) else None
    if not isinstance(value, dict):
        return fallback
    amount = common.money(value.get("minValue"), value.get("maxValue"))
    if not amount:
        return fallback
    unit = str(value.get("unitText") or "YEAR").upper()
    periods = {"YEAR": "", "DAY": " per day", "HOUR": " per hour", "WEEK": " per week", "MONTH": " per month"}
    if unit not in periods:
        raise ValueError(f"Jobs Go Public baseSalary has unsupported unitText {unit!r}")
    return amount + periods[unit]


def parse_list_card(card):
    anchor = card.select_one(".jcl-job-teaser-title a[href]")
    if anchor is None:
        raise ValueError("Jobs Go Public teaser has no stable .jcl-job-teaser-title link")
    href = anchor.get("href", "")
    path = urllib.parse.urlsplit(href).path
    match = re.match(r"^/job/(.+-(\d+))/?$", path)
    if not match:
        raise ValueError(f"Jobs Go Public job URL has no slug and trailing id: {href}")
    slug_id, identifier = match.group(1), match.group(2)
    job_url = f"{BASE_URL}/job/{slug_id}"
    company_node = card.select_one(".jcl-job-teaser-company")
    location_node = card.select_one(".jcl-job-teaser-location") or card.select_one('[data-testid="jcl-job-teaser-location"]')
    remote_node = card.select_one(".jcl-job-teaser-remote")
    salary_node = card.select_one(".jcl-job-teaser-salary")
    raw = {"id": identifier, "slug_id": slug_id, "title": anchor.get_text(" ", strip=True),
           "company": company_node.get_text(" ", strip=True) if company_node else "",
           "location": location_node.get_text(" ", strip=True) if location_node else "",
           "remote_text": remote_node.get_text(" ", strip=True) if remote_node else "",
           "salary_text": salary_node.get_text(" ", strip=True) if salary_node else "", "job_url": job_url}
    return {"job_id": f"jobsgopublic:{identifier}", "source": SOURCE, "title": raw["title"] or common.UNK,
            "company": raw["company"] or common.UNK, "location": raw["location"] or common.UNK,
            "salary": salary_from_text(raw["salary_text"]), "description": common.UNK,
            "posted_date": "", "closing_date": "", "job_url": job_url, "apply_url": job_url,
            "raw_record": json.dumps(raw, ensure_ascii=False)}


def parse_list_page(html):
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select("div.jcl-job-teaser-content")
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
    total_match = re.search(r"\b([\d,]+)\s+jobs\b", text, re.I)
    total = int(total_match.group(1).replace(",", "")) if total_match else None
    return [parse_list_card(card) for card in cards], total


def job_posting_from_page(html):
    soup = BeautifulSoup(html, "html.parser")
    scripts = soup.find_all("script", attrs={"type": "application/ld+json"})
    if not scripts:
        raise ValueError("Jobs Go Public job page has no application/ld+json script")
    for script in scripts:
        try:
            payload = json.loads(script.string or script.get_text())
        except json.JSONDecodeError as exc:
            raise ValueError(f"Jobs Go Public JSON-LD is invalid: {exc}") from exc
        candidates = payload if isinstance(payload, list) else payload.get("@graph", [payload]) if isinstance(payload, dict) else []
        for candidate in candidates:
            if isinstance(candidate, dict) and candidate.get("@type") == "JobPosting":
                return candidate
    raise ValueError("Jobs Go Public job page has no JobPosting JSON-LD")


def parse_job_page(html, base_job):
    posting = job_posting_from_page(html)
    job = dict(base_job)
    job["title"] = str(posting.get("title") or "").strip() or base_job["title"]
    organization = posting.get("hiringOrganization")
    if isinstance(organization, dict):
        job["company"] = str(organization.get("name") or "").strip() or base_job["company"]
    place = posting.get("jobLocation")
    address = place.get("address") if isinstance(place, dict) else None
    if isinstance(address, dict):
        job["location"] = str(address.get("addressLocality") or "").strip() or base_job["location"]
    job["salary"] = salary_from_posting(posting, base_job["salary"])
    job["posted_date"] = iso_prefix(posting.get("datePosted"))
    job["closing_date"] = iso_prefix(posting.get("validThrough"))
    job["description"] = html_to_text(posting.get("description"), unescape_first=True) or common.UNK
    job["apply_url"] = job["job_url"]
    old_raw = json.loads(base_job["raw_record"])
    card_raw = old_raw.get("card", old_raw) if isinstance(old_raw, dict) else old_raw
    job["raw_record"] = json.dumps({"card": card_raw, "job_posting": posting}, ensure_ascii=False)
    return job


def init_state(conn):
    conn.execute("CREATE TABLE IF NOT EXISTS jgp_state (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
    conn.commit()


def get_state(conn, key, default):
    row = conn.execute("SELECT value FROM jgp_state WHERE key=?", (key,)).fetchone()
    return row[0] if row else default


def set_state(conn, last_page, seen_ids, complete=False):
    init_state(conn)
    conn.execute("INSERT INTO jgp_state(key,value) VALUES('last_page',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (str(last_page),))
    conn.execute("INSERT INTO jgp_state(key,value) VALUES('seen_ids',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (json.dumps(sorted(seen_ids)),))
    conn.execute("INSERT INTO jgp_state(key,value) VALUES('complete',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", ("1" if complete else "0",))
    conn.commit()


def store_job(conn, job):
    old = conn.execute("SELECT description FROM jobs WHERE source=? AND job_id=?",
                       (SOURCE, job["job_id"])).fetchone()
    final = dict(job)
    if old and old[0] and old[0] != common.UNK and final["description"] == common.UNK:
        final["description"] = old[0]
    common.save_job(conn, final)
    return final


def load_job(conn, identifier):
    columns = ",".join(common.CSV_COLUMNS)
    row = conn.execute(f"SELECT {columns} FROM jobs WHERE source=? AND job_id=?",
                       (SOURCE, f"jobsgopublic:{identifier}")).fetchone()
    return dict(zip(common.CSV_COLUMNS, row)) if row else None


def crawl_list(fetch_fn, conn, limit=0, pages=0):
    """Resume after the last fully stored page; a mid-page limit replays that page safely."""
    init_state(conn)
    last_page = int(get_state(conn, "last_page", "0"))
    seen = set(json.loads(get_state(conn, "seen_ids", "[]")))
    if get_state(conn, "complete", "0") == "1":
        last_page, seen = 0, set()
        set_state(conn, 0, seen)
    page = last_page + 1
    jobs, new_count, pages_read = [], 0, 0
    stated_total = None
    stopped_early = False
    while True:
        url = LIST_URL if page == 1 else f"{LIST_URL}?page={page}"
        page_jobs, total = parse_list_page(fetch_fn(url))
        pages_read += 1
        if stated_total is None and total is not None:
            stated_total = total
        added = 0
        page_finished = True
        for job in page_jobs:
            if job["job_id"] in seen:
                continue
            if limit and len(jobs) >= limit:
                stopped_early, page_finished = True, False
                break
            seen.add(job["job_id"])
            if not common.is_known(conn, SOURCE, job["job_id"]):
                new_count += 1
            jobs.append(store_job(conn, job))
            added += 1
        if page_finished:
            set_state(conn, page, seen)
        else:
            set_state(conn, last_page, seen)
        scan_count = len(seen)
        expected_pages = max(1, math.ceil((stated_total or 0) / PAGE_SIZE))
        print(f"[{page}/{expected_pages}] page {page}: {len(page_jobs)} cards, {added} stored this run, {scan_count} this scan", flush=True)
        if not page_jobs:
            complete_count = len(seen)
            if stated_total is not None and complete_count != stated_total:
                print(f"WARNING: collected {complete_count} of {stated_total}; counts differ", flush=True)
            set_state(conn, 0, set(), complete=True)
            return jobs, new_count, stated_total, True, complete_count, pages_read
        if stopped_early:
            break
        if pages and pages_read >= pages:
            stopped_early = True
            break
        last_page = page
        page += 1
    return jobs, new_count, stated_total, False, len(seen), pages_read


def jobs_from_ids_file(conn, path):
    identifiers = []
    with open(path, encoding="utf-8-sig") as handle:
        for line in handle:
            value = line.strip()
            if not value or value.startswith("#"):
                continue
            if value.isdigit():
                identifier = value
            else:
                match = re.search(r"-(\d+)/?$", urllib.parse.urlsplit(value).path)
                if not match:
                    raise ValueError(f"ids-file line is neither a numeric job id nor a stored Jobs Go Public job URL: {value}")
                identifier = match.group(1)
            if identifier not in identifiers:
                identifiers.append(identifier)
    if not identifiers:
        raise ValueError("--ids-file contains no job ids")
    jobs, missing = [], []
    for identifier in identifiers:
        job = load_job(conn, identifier)
        if job is None:
            missing.append(identifier)
        else:
            jobs.append(job)
    if missing:
        raise ValueError("ids not found in jobsgopublic.sqlite: " + ", ".join(missing) +
                         "; run --list first so the observed slug and URL are stored (no URL is guessed)")
    return jobs


def expired_stored(conn, today=None):
    day = today or date.today().isoformat()
    rows = conn.execute("SELECT job_id, closing_date FROM jobs WHERE source=?", (SOURCE,)).fetchall()
    return [row[0] for row in rows if row[1] and row[1] < day]


def export_and_summary(conn, csv_path, jobs, new_count, total=None, complete=False, scan_count=None, pages_read=0):
    descriptions = sum(job["description"] != common.UNK for job in jobs)
    common.export_csv(conn, SOURCE, csv_path)
    line = f"SUMMARY: pages read {pages_read}, jobs collected {len(jobs)}, new {new_count}, with descriptions {descriptions}"
    if total is not None:
        count = len(jobs) if scan_count is None else scan_count
        line += f", collected {count} of {total}"
        if count != total:
            line += " WARNING counts differ" + ("" if complete else " (partial run)")
    print(line + f"; CSV {csv_path}", flush=True)


def fake_fetch_factory(total=25, mismatch_total=None, blocked=False):
    calls = []
    def fake(url):
        calls.append(url)
        if blocked:
            raise BlockStop("fake HTTP 403")
        if url.rsplit("?", 1)[0] == LIST_URL:
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            page = int(query.get("page", ["1"])[0])
            start, end = (page - 1) * PAGE_SIZE, min(page * PAGE_SIZE, total)
            cards = []
            for index in range(start, max(start, end)):
                cards.append(CARD_SAMPLE.replace("103898", str(103898 + index)))
            shown = mismatch_total if mismatch_total is not None else total
            return f"<html><body><h1>{shown:,} jobs</h1>{''.join(cards)}</body></html>"
        return JOB_PAGE_SAMPLE
    return fake, calls


def run_demo():
    fake, _ = fake_fetch_factory(6)
    conn = common.init_db(":memory:")
    init_state(conn)
    jobs, new_count, total, complete, scan_count, pages_read = crawl_list(fake, conn)
    for job in jobs:
        print(json.dumps(job, ensure_ascii=False), flush=True)
    export_and_summary(conn, os.path.join(tempfile.gettempdir(), "jobsgopublic_demo_jobs.csv"),
                       jobs, new_count, total, complete, scan_count, pages_read)
    conn.close()
    return 0


def selftest():
    checks = []
    def check(name, function): checks.append((name, function))

    def card_expected():
        jobs, total = parse_list_page(LIST_PAGE_SAMPLE)
        job = jobs[0]
        expected = {"job_id": "jobsgopublic:103898", "title": "Senior Economic Development & Tourism Officer",
                    "company": "Ashford Borough Council", "location": "Ashford", "salary": "£42,552 - £45,858",
                    "posted_date": "", "closing_date": "", "description": common.UNK}
        assert len(jobs) == 1 and total == 9252
        assert all(job[key] == value for key, value in expected.items()), job
        assert job["job_url"] == "https://www.jobsgopublic.com/job/senior-economic-development-tourism-officer-103898"
        assert json.loads(job["raw_record"])["remote_text"] == "Hybrid"
    check("real stable-class card matches every hand-written list answer", card_expected)

    def detail_expected():
        base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
        base["job_id"] = "jobsgopublic:113533"
        job = parse_job_page(JOB_PAGE_SAMPLE, base)
        expected = {"job_id": "jobsgopublic:113533", "title": "Senior Workforce Project Lead",
                    "company": "Royal College of Pathologists", "location": "City of London", "salary": "£44,694",
                    "posted_date": "2026-10-30", "closing_date": "2026-11-09"}
        assert all(job[key] == value for key, value in expected.items()), job
        assert job["description"].startswith("Senior Workforce Project Lead")
        assert "&lt;" not in job["description"] and "<p>" not in job["description"]
        assert "£44,694" in job["description"] and "Project lead advert text & details" in job["description"]
    check("real detail 113533 and once-unescaped HTML description", detail_expected)

    def salary_edges():
        assert salary_from_text("£42,552 - £45,858 per year") == "£42,552 - £45,858"
        assert salary_from_text("") == common.UNK
        assert salary_from_text("£100 per day") == "£100 per day"
        posting = job_posting_from_page(JOB_PAGE_SAMPLE)
        assert posting["baseSalary"]["value"]["value"] == "" and salary_from_posting(posting) == "£44,694"
        posting["baseSalary"]["value"].update({"minValue": 30000, "maxValue": 35000})
        assert salary_from_posting(posting) == "£30,000 - £35,000"
    check("empty salary annual/day suffix empty value and min/max ranges", salary_edges)

    def messy_card():
        card = CARD_SAMPLE.replace("£42,552 - £45,858 per year", "")
        card = card.replace('<div class="jcl-job-teaser-location" data-testid="jcl-job-teaser-location"><span class="popoverlist-no-list-item">Ashford</span></div>', "")
        job = parse_list_page(card)[0][0]
        assert job["salary"] == common.UNK and job["location"] == common.UNK
        assert job["title"] == "Senior Economic Development & Tourism Officer"
    check("missing salary/location and escaped ampersand in card", messy_card)

    def contracts():
        base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
        for row in (base, parse_job_page(JOB_PAGE_SAMPLE, base)):
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("jobsgopublic:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == "" for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
    check("12-key contract prefix ISO-or-empty dates and raw JSON", contracts)

    def paging_ok():
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "db.sqlite")); init_state(conn)
            fake, calls = fake_fetch_factory(25)
            output = io.StringIO()
            with redirect_stdout(output):
                jobs, new_count, total, complete, scan_count, pages_read = crawl_list(fake, conn)
            assert len(jobs) == 25 and new_count == 25 and total == 25 and complete and scan_count == 25 and pages_read == 4
            assert len(calls) == 4 and get_state(conn, "last_page", "") == "0" and get_state(conn, "complete", "") == "1"
            assert "WARNING" not in output.getvalue()
            conn.close()
    check("fake 10+10+5+empty full scan has matching count and resets", paging_ok)

    def paging_warning():
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "db.sqlite")); init_state(conn)
            fake, _ = fake_fetch_factory(25, mismatch_total=30)
            output = io.StringIO()
            with redirect_stdout(output):
                jobs, _, total, complete, scan_count, _ = crawl_list(fake, conn)
            assert len(jobs) == 25 and total == 30 and complete and scan_count == 25
            assert "WARNING" in output.getvalue() and "25 of 30" in output.getvalue()
            conn.close()
    check("stated 30 versus scan 25 prints clear count warning", paging_warning)

    def resume():
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "db.sqlite")); init_state(conn)
            fake, calls = fake_fetch_factory(35)
            with redirect_stdout(io.StringIO()):
                first, _, _, complete1, scan1, _ = crawl_list(fake, conn, pages=2)
            assert len(first) == 20 and not complete1 and scan1 == 20 and get_state(conn, "last_page", "") == "2"
            calls.clear()
            with redirect_stdout(io.StringIO()):
                second, _, _, complete2, scan2, _ = crawl_list(fake, conn, pages=2)
            assert len(second) == 15 and not complete2 and scan2 == 35 and calls[0].endswith("?page=3")
            assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 35
            calls.clear()
            with redirect_stdout(io.StringIO()):
                third, _, _, complete3, scan3, _ = crawl_list(fake, conn)
            assert third == [] and complete3 and scan3 == 35 and len(calls) == 1
            conn.close()
    check("resume starts after last finished page without duplicate rows", resume)

    def midpage_limit_resume():
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "db.sqlite")); init_state(conn)
            fake, calls = fake_fetch_factory(20)
            with redirect_stdout(io.StringIO()):
                first, _, _, complete1, scan1, _ = crawl_list(fake, conn, limit=5)
            assert len(first) == 5 and not complete1 and scan1 == 5 and get_state(conn, "last_page", "") == "0"
            calls.clear()
            with redirect_stdout(io.StringIO()):
                second, _, _, _, scan2, _ = crawl_list(fake, conn, limit=5)
            assert len(second) == 5 and scan2 == 10 and calls[0] == LIST_URL
            assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 10
            conn.close()
    check("mid-page --limit replays unfinished page and skips stored ids", midpage_limit_resume)

    def detail_ids_file():
        with tempfile.TemporaryDirectory() as folder:
            db = os.path.join(folder, "db.sqlite"); csv_path = os.path.join(folder, "out.csv")
            conn = common.init_db(db); init_state(conn)
            base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
            store_job(conn, base); conn.close()
            ids = os.path.join(folder, "ids.txt")
            with open(ids, "w", encoding="utf-8") as handle: handle.write("103898\n")
            fake, calls = fake_fetch_factory(0)
            with redirect_stdout(io.StringIO()):
                code = main(["--details", "--ids-file", ids], fetch_fn=fake, db_path=db, csv_path=csv_path)
            assert code == 0 and len(calls) == 1 and calls[0] == base["job_url"]
            check_conn = common.init_db(db)
            row = check_conn.execute("SELECT posted_date,description FROM jobs").fetchone()
            assert row[0] == "2026-10-30" and row[1].startswith("Senior Workforce Project Lead")
            check_conn.close()
    check("--details --ids-file uses stored URL and no list request", detail_ids_file)

    def database():
        with tempfile.TemporaryDirectory() as folder:
            conn = common.init_db(os.path.join(folder, "db.sqlite"))
            base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
            detail = parse_job_page(JOB_PAGE_SAMPLE, base)
            store_job(conn, detail); store_job(conn, detail)
            assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1
            store_job(conn, base)
            assert conn.execute("SELECT description FROM jobs").fetchone()[0] == detail["description"]
            path = os.path.join(folder, "jobs.csv")
            assert common.export_csv(conn, SOURCE, path) == 1
            with open(path, newline="", encoding="utf-8") as handle: rows = list(csv.reader(handle))
            assert rows[0] == common.CSV_COLUMNS and len(rows) == 2
            conn.close()
    check("database upsert list rerun keeps description and CSV is valid", database)

    def honesty_and_robots():
        calls = []
        class Response:
            headers = {}
            def getcode(self): return 200
            def read(self): return LIST_PAGE_SAMPLE.encode()
            def __enter__(self): return self
            def __exit__(self, *args): return False
        def opener(request, timeout): calls.append((request, timeout)); return Response()
        global _last_request
        _last_request = None
        with mock.patch("urllib.request.urlopen", opener), mock.patch("time.sleep", lambda _: None):
            fetch(LIST_URL)
        assert calls[0][0].get_header("User-agent") == USER_AGENT and calls[0][1] == 30 and len(calls) == 1
        try:
            fetch(BASE_URL + "/api/gmapi")
            assert False, "disallowed API was requested"
        except FetchError as exc:
            assert "Refusing" in str(exc)
        assert len(calls) == 1
    check("honest User-Agent timeout and /api/gmapi is never requested", honesty_and_robots)

    def no_retry():
        calls = []
        def denied(request, timeout): calls.append(request); raise urllib.error.HTTPError(request.full_url, 503, "Blocked", {}, None)
        global _last_request
        _last_request = None
        with mock.patch("urllib.request.urlopen", denied), mock.patch("time.sleep", lambda _: None):
            try:
                fetch(LIST_URL)
                assert False, "503 did not stop"
            except BlockStop:
                pass
        assert len(calls) == 1
    check("HTTP 503 stops after one request without retry", no_retry)

    def delay_floor():
        with tempfile.TemporaryDirectory() as folder:
            with redirect_stdout(io.StringIO()):
                code = main(["--delay", "9.9"], fetch_fn=fake_fetch_factory(0)[0], db_path=os.path.join(folder, "d.sqlite"), csv_path=os.path.join(folder, "d.csv"))
            assert code == 1
    check("--delay below robots Crawl-delay 10 is rejected", delay_floor)

    def blocked_main():
        with tempfile.TemporaryDirectory() as folder:
            fake, calls = fake_fetch_factory(blocked=True)
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(["--list", "--pages", "1"], fetch_fn=fake, db_path=os.path.join(folder, "b.sqlite"), csv_path=os.path.join(folder, "b.csv"))
            assert code == 2 and len(calls) == 1 and os.path.exists(os.path.join(folder, "b.csv"))
            assert "exit code 2" in output.getvalue()
    check("blocked list run exits 2 writes early CSV and no retry", blocked_main)

    def verification():
        with tempfile.TemporaryDirectory() as folder:
            calls = []
            def verify(url): calls.append(url); raise BlockStop("Just a moment verification")
            with redirect_stdout(io.StringIO()):
                code = main([], fetch_fn=verify, db_path=os.path.join(folder, "v.sqlite"), csv_path=os.path.join(folder, "v.csv"))
            assert code == 2 and len(calls) == 1
    check("verification page exits 2 without another request", verification)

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
    parser = argparse.ArgumentParser(description="Collect Jobs Go Public slowly and resume list pages safely.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="List cards only (default)")
    mode.add_argument("--details", action="store_true", help="Fetch details only with --ids-file or --limit N")
    parser.add_argument("--ids-file", help="One numeric id per line; ids must already exist from --list")
    parser.add_argument("--limit", type=int, default=0, help="Stop after N jobs; required for --details without --ids-file")
    parser.add_argument("--pages", type=int, default=0, help="Read at most N list pages this run")
    parser.add_argument("--delay", type=float, default=MIN_DELAY, help="Seconds between requests; robots minimum 10")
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
    print("Jobs Go Public size/time: 9,252 jobs, about 926 list pages; LIST alone about 2.6 hours at 10 s/request; every detail page about 25 hours", flush=True)
    if args.delay < MIN_DELAY:
        print("ERROR: --delay may not be below robots.txt Crawl-delay 10 seconds", flush=True)
        return 1
    if args.limit < 0 or args.pages < 0:
        print("ERROR: --limit and --pages must be positive or zero", flush=True)
        return 1
    if args.ids_file and not args.details:
        print("ERROR: --ids-file applies only to --details", flush=True)
        return 1
    if args.details and not args.ids_file and not args.limit:
        print("ERROR: --details requires --ids-file or --limit N; an unbounded 25-hour detail run is refused", flush=True)
        return 1
    if args.details and args.ids_file and args.limit:
        print("ERROR: use either --ids-file or --limit with --details, not both", flush=True)
        return 1
    if args.details and args.ids_file and args.pages:
        print("ERROR: --pages does not apply to --details --ids-file", flush=True)
        return 1
    REQUEST_DELAY = args.delay
    transport = fetch_fn or fetch
    conn = common.init_db(db_path or DB_FILE)
    init_state(conn)
    output_csv = csv_path or CSV_FILE
    stored, new_count = [], 0
    stated_total, complete, scan_count, pages_read = None, False, None, 0
    code = 0
    try:
        if args.details and args.ids_file:
            bases = jobs_from_ids_file(conn, args.ids_file)
        else:
            bases, new_count, stated_total, complete, scan_count, pages_read = crawl_list(
                transport, conn, args.limit, args.pages)
        if args.details:
            for index, base in enumerate(bases, 1):
                job = parse_job_page(transport(base["job_url"]), base)
                print(f"[{index}/{len(bases)}] detail {job['job_id']}: {job['title'][:55]}", flush=True)
                stored.append(store_job(conn, job))
        else:
            stored = bases
        expired = expired_stored(conn)
        print(f"{len(expired)} stored jobs have a closing_date before today (closed by Jobs Go Public rule)", flush=True)
    except BlockStop as exc:
        print(f"STOP: {exc}; stopped for a block or quota, exit code 2", flush=True)
        code = 2
    except (FetchError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", flush=True)
        code = 1
    finally:
        export_and_summary(conn, output_csv, stored, new_count, stated_total, complete, scan_count, pages_read)
        conn.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
