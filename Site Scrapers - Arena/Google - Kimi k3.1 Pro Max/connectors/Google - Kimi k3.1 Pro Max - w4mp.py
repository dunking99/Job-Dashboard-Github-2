#!/usr/bin/env python3
"""W4MP connector; ASP.NET alljobs postback paging and visible-text job details."""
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
from datetime import datetime
from pathlib import Path
from unittest import mock

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common  # provides init_db, save_job, is_known, clean, money, export_csv, UNK, CSV_COLUMNS

SOURCE = "w4mp"
MIN_DELAY = 1.0
PAGE_SIZE = 20
BASE_URL = "https://www.w4mpjobs.org"
LIST_URL = BASE_URL + "/SearchJobs.aspx?search=alljobs"
DETAIL_URL = BASE_URL + "/JobDetails.aspx?jobid={identifier}"
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "w4mp.sqlite")
CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "w4mp_jobs.csv")
USER_AGENT = "PersonalJobFinder/1.0 (personal use)"
REQUEST_DELAY = MIN_DELAY
_last_request = None

CARD_SAMPLE = r'''<div itemscope itemtype="http://schema.org/JobPosting">
 <div class="jobadvertdetailbox" id="jobid"><strong><a href="JobDetails.aspx?jobid=100635" title="Look at full details of this job">100635</a></strong>/<span itemprop="title">Digital Campaign Manager</span>, for <span itemprop="hiringOrganization">Somerset Conservatives</span></div>
 <div class="jobadvertdetailbox" id="location" itemprop="jobLocation">Location: Somerset</div>
 <div class="jobadvertdetailbox" id="salary" itemprop="baseSalary">Salary: competitive</div>
 <div class="jobadvertdetailbox" id="dates">Posted on <span itemprop="datePosted">2 November 2026</span>, closes on 12 November 2026</div>
</div>'''
LIST_PAGE_SAMPLE = r'''<html><body><p>114 jobs</p><input type="hidden" name="__VIEWSTATE" value="VIEW&amp;STATE"><input type="hidden" name="__EVENTVALIDATION" value="EVENT&amp;VALID"><input type="hidden" name="__VIEWSTATEGENERATOR" value="GEN&amp;1">''' + CARD_SAMPLE + r'''<a href="javascript:__doPostBack('ctl00$MainContent$DataPager1$ctl02$ctl00','')">Next Page</a></body></html>'''
JOB_PAGE_SAMPLE = r'''<html><body>
<h1>Job Details</h1>
<div>Reference : 100635</div><div>Date Added : 2 November 2026</div><div>Closing Date : 12 November 2026</div>
<div>Job Title : Digital Campaign Manager</div><div>Working For : Somerset Conservatives</div>
<div>Location : Somerset</div><div>Salary : competitive</div><div>Length of Contract : Until May 2027</div>
<h2>Job Details</h2><p>Somerset Conservatives are looking for an ambitious, creative and motivated Digital Campaign Manager to help deliver a high-impact digital campaign ahead of the May 2027 local elections.</p><p>Campaign &amp; communications experience is required.</p>
</body></html>'''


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


def fetch(url, data=None):
    """Only internet function; GET or the pack's form POST, honest UA, no retry."""
    _wait()
    headers = {"User-Agent": USER_AGENT}
    if data is not None:
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    payload = data.encode("utf-8") if isinstance(data, str) else data
    request = urllib.request.Request(url, data=payload, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status = response.getcode()
            body = response.read()
            charset = response.headers.get_content_charset() if hasattr(response, "headers") and hasattr(response.headers, "get_content_charset") else None
            text = body.decode(charset or "utf-8", errors="replace")
            if status in (403, 429, 503):
                raise BlockStop(f"W4MP returned HTTP {status}; stopping without retry: {url}")
            if _looks_blocked(text):
                raise BlockStop(f"W4MP returned a verification page; stopping without retry: {url}")
            return text
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429, 503):
            raise BlockStop(f"W4MP returned HTTP {exc.code}; stopping without retry: {url}") from exc
        raise FetchError(f"W4MP HTTP {exc.code} for {url}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FetchError(f"W4MP request failed for {url}: {exc}") from exc


def iso_prefix(value):
    if not isinstance(value, str):
        return ""
    candidate = value[:10]
    return candidate if re.fullmatch(r"\d{4}-\d{2}-\d{2}", candidate) else ""


def parse_long_date(value):
    if not isinstance(value, str):
        return ""
    try:
        return datetime.strptime(value.strip(), "%d %B %Y").date().isoformat()
    except ValueError:
        return ""


def after_label(text, label):
    return re.sub(r"^\s*" + re.escape(label) + r"\s*:\s*", "", text or "", flags=re.I).strip()


def parse_list_card(card):
    anchor = card.find("a", href=re.compile(r"JobDetails\.aspx\?jobid=", re.I))
    if anchor is None:
        raise ValueError("W4MP JobPosting wrapper has no JobDetails.aspx job link")
    href = html_module.unescape(anchor.get("href", ""))
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(href).query)
    identifier = query.get("jobid", [""])[0]
    if not identifier.isdigit():
        raise ValueError(f"W4MP job link has no numeric jobid: {href}")
    if anchor.get_text(strip=True) and anchor.get_text(strip=True) != identifier:
        raise ValueError(f"W4MP link text id differs from jobid query for {identifier}")
    title_node = card.find(attrs={"itemprop": "title"})
    company_node = card.find(attrs={"itemprop": "hiringOrganization"})
    location_node = card.find(attrs={"itemprop": "jobLocation"})
    salary_node = card.find(attrs={"itemprop": "baseSalary"})
    posted_node = card.find(attrs={"itemprop": "datePosted"})
    title = title_node.get_text(" ", strip=True) if title_node else ""
    company = company_node.get_text(" ", strip=True) if company_node else ""
    location_text = location_node.get_text(" ", strip=True) if location_node else ""
    salary_text = salary_node.get_text(" ", strip=True) if salary_node else ""
    location = after_label(location_text, "Location")
    salary = after_label(salary_text, "Salary")
    posted_text = posted_node.get_text(" ", strip=True) if posted_node else ""
    dates_text = posted_node.parent.get_text(" ", strip=True) if posted_node and posted_node.parent else ""
    closing_match = re.search(r"\bcloses\s+on\s+(.+?)\s*$", dates_text, re.I)
    closing_text = closing_match.group(1).strip() if closing_match else ""
    job_url = DETAIL_URL.format(identifier=identifier)
    raw = {"id": identifier, "title": title, "company": company, "location_text": location_text,
           "salary_text": salary_text, "posted_text": posted_text, "closing_text": closing_text,
           "length_of_contract": "", "job_url": job_url}
    return {"job_id": f"w4mp:{identifier}", "source": SOURCE, "title": title or common.UNK,
            "company": company or common.UNK, "location": location or common.UNK,
            "salary": salary or common.UNK, "description": common.UNK,
            "posted_date": parse_long_date(posted_text), "closing_date": parse_long_date(closing_text),
            "job_url": job_url, "apply_url": job_url, "raw_record": json.dumps(raw, ensure_ascii=False)}


def parse_list_page(html):
    """Return cards, stated total, next target, and unescaped ASP.NET hidden fields."""
    soup = BeautifulSoup(html, "html.parser")
    wrappers = soup.select('[itemscope][itemtype$="/JobPosting"]')
    jobs = [parse_list_card(card) for card in wrappers]
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
    total_match = re.search(r"\b([\d,]+)\s+jobs\b", text, re.I)
    total = int(total_match.group(1).replace(",", "")) if total_match else None
    next_target = None
    for anchor in soup.find_all("a", href=True):
        if "next" not in anchor.get_text(" ", strip=True).lower():
            continue
        match = re.match(r"\s*javascript:__doPostBack\('([^']+)',''\)\s*;?", anchor["href"])
        if match:
            next_target = html_module.unescape(match.group(1))
            break
    hidden = {}
    for name in ("__VIEWSTATE", "__EVENTVALIDATION", "__VIEWSTATEGENERATOR"):
        field = soup.find("input", attrs={"name": name, "type": re.compile("hidden", re.I)})
        if field is not None:
            hidden[name] = html_module.unescape(field.get("value", ""))
    return jobs, total, next_target, hidden


def visible_detail_fields(html):
    soup = BeautifulSoup(html, "html.parser")
    for unwanted in soup(["script", "style"]):
        unwanted.decompose()
    lines = [re.sub(r"\s+", " ", line).strip() for line in soup.get_text("\n", strip=True).splitlines()]
    lines = [line for line in lines if line]
    labels = {"Reference": "reference", "Date Added": "date_added", "Closing Date": "closing_date",
              "Job Title": "title", "Working For": "company", "Location": "location",
              "Salary": "salary", "Length of Contract": "length_of_contract"}
    fields = {}
    for line in lines:
        for label, key in labels.items():
            if re.match(r"^" + re.escape(label) + r"\s*:", line, re.I):
                fields[key] = line.split(":", 1)[1].strip()
    headings = [index for index, line in enumerate(lines) if line.lower() == "job details"]
    if len(headings) < 2:
        raise ValueError("W4MP job page does not contain two visible 'Job Details' headings; advert start is unknown")
    description = "\n".join(lines[headings[1] + 1:]).strip()
    return fields, description


def parse_job_page(html, base_job):
    fields, description = visible_detail_fields(html)
    identifier = base_job["job_id"].split(":", 1)[1]
    if fields.get("reference") and fields["reference"] != identifier:
        raise ValueError(f"W4MP detail Reference {fields['reference']} differs from list id {identifier}")
    job = dict(base_job)
    if "title" in fields:
        job["title"] = fields["title"] or common.UNK
    if "company" in fields:
        job["company"] = fields["company"] or common.UNK
    if "location" in fields:
        job["location"] = fields["location"] or common.UNK
    if "salary" in fields:
        job["salary"] = fields["salary"] or common.UNK
    if "date_added" in fields:
        job["posted_date"] = parse_long_date(fields["date_added"])
    if "closing_date" in fields:
        job["closing_date"] = parse_long_date(fields["closing_date"])
    job["description"] = description or common.UNK
    raw = {"card": json.loads(base_job["raw_record"]), "details": fields,
           "length_of_contract": fields.get("length_of_contract", "")}
    job["raw_record"] = json.dumps(raw, ensure_ascii=False)
    return job


def crawl_list(fetch_fn, limit=0, pages=0):
    jobs, seen = [], set()
    html = fetch_fn(LIST_URL)
    requests = 1
    page = 0
    stated_total = None
    stopped_early = False
    while True:
        page += 1
        page_jobs, total, next_target, hidden = parse_list_page(html)
        if stated_total is None:
            stated_total = total
        added = 0
        for job in page_jobs:
            if job["job_id"] in seen:
                continue
            if limit and len(jobs) >= limit:
                stopped_early = True
                break
            seen.add(job["job_id"]); jobs.append(job); added += 1
        expected_pages = max(1, math.ceil((stated_total or 0) / PAGE_SIZE))
        print(f"[{page}/{expected_pages}] page {page}: {len(page_jobs)} cards, {added} new", flush=True)
        if (limit and len(jobs) >= limit) or stopped_early:
            stopped_early = True
            break
        if pages and page >= pages:
            stopped_early = True
            break
        if not next_target:
            break
        missing = [name for name in ("__VIEWSTATE", "__EVENTVALIDATION", "__VIEWSTATEGENERATOR") if name not in hidden]
        if missing:
            raise ValueError("W4MP Next Page exists but required hidden fields are missing: " + ", ".join(missing))
        form = dict(hidden)
        form["__EVENTTARGET"] = next_target
        form["__EVENTARGUMENT"] = ""
        html = fetch_fn(LIST_URL, urllib.parse.urlencode(form))
        requests += 1
    complete = not stopped_early
    if complete and stated_total is not None and len(jobs) != stated_total:
        print(f"WARNING: collected {len(jobs)} of {stated_total}; counts differ", flush=True)
    if complete and stated_total is None:
        print("WARNING: W4MP stated job total was not found; completeness cannot be verified", flush=True)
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


def fake_page(page, total, page_count, ids):
    cards = []
    for number in ids:
        cards.append(CARD_SAMPLE.replace("100635", str(number)))
    next_link = ""
    if page < page_count:
        target = f"ctl00$MainContent$DataPager1$ctl0{page + 1}$ctl00"
        next_link = f'<a href="javascript:__doPostBack(\'{target}\',\'\')">Next Page</a>'
    return (f'<html><body><p>{total} jobs</p>'
            f'<input type="hidden" name="__VIEWSTATE" value="VIEW{page}&amp;STATE">'
            f'<input type="hidden" name="__EVENTVALIDATION" value="EVENT{page}&amp;VALID">'
            f'<input type="hidden" name="__VIEWSTATEGENERATOR" value="GEN{page}&amp;VALUE">'
            + "".join(cards) + next_link + "</body></html>")


def fake_fetch_factory(total=45, mismatch_total=None, blocked=False):
    calls = []
    identifiers = [100635 - index for index in range(total)]
    page_count = max(1, math.ceil(total / PAGE_SIZE))
    def fake(url, data=None):
        calls.append((url, data))
        if blocked:
            raise BlockStop("fake HTTP 403")
        if data is None:
            page = 1
        else:
            form = urllib.parse.parse_qs(data, keep_blank_values=True)
            target = form["__EVENTTARGET"][0]
            match = re.search(r"DataPager1\$ctl0(\d+)\$ctl00", target)
            if not match:
                raise ValueError(f"fake W4MP received unknown postback target {target}")
            page = int(match.group(1))
        start, end = (page - 1) * PAGE_SIZE, min(page * PAGE_SIZE, total)
        if url == LIST_URL:
            return fake_page(page, mismatch_total if mismatch_total is not None else total,
                             page_count, identifiers[start:end])
        posting = JOB_PAGE_SAMPLE
        match = re.search(r"jobid=(\d+)", url)
        if match:
            posting = posting.replace("100635", match.group(1))
        return posting
    return fake, calls


def run_demo():
    fake, _ = fake_fetch_factory(5)
    jobs, total, complete, _ = crawl_list(fake)
    conn = common.init_db(":memory:")
    stored, new_count = [], 0
    for index, base in enumerate(jobs, 1):
        job = parse_job_page(fake(base["job_url"]), base)
        print(f"[{index}/{len(jobs)}] detail {job['job_id']}", flush=True)
        new_count += 0 if common.is_known(conn, SOURCE, job["job_id"]) else 1
        saved = store_job(conn, job); stored.append(saved)
        print(json.dumps(saved, ensure_ascii=False), flush=True)
    export_and_summary(conn, os.path.join(tempfile.gettempdir(), "w4mp_demo_jobs.csv"), stored, new_count, total, complete)
    conn.close()
    return 0


def selftest():
    checks = []
    def check(name, function): checks.append((name, function))

    def card_expected():
        jobs, total, next_target, hidden = parse_list_page(LIST_PAGE_SAMPLE)
        job = jobs[0]
        expected = {"job_id": "w4mp:100635", "title": "Digital Campaign Manager", "company": "Somerset Conservatives",
                    "location": "Somerset", "salary": "competitive", "posted_date": "2026-11-02", "closing_date": "2026-11-12",
                    "job_url": "https://www.w4mpjobs.org/JobDetails.aspx?jobid=100635"}
        assert len(jobs) == 1 and total == 114 and next_target == "ctl00$MainContent$DataPager1$ctl02$ctl00"
        assert all(job[key] == value for key, value in expected.items()), job
        assert hidden == {"__VIEWSTATE": "VIEW&STATE", "__EVENTVALIDATION": "EVENT&VALID", "__VIEWSTATEGENERATOR": "GEN&1"}
    check("real microdata card expected fields Next target and hidden fields", card_expected)

    def detail_expected():
        base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
        job = parse_job_page(JOB_PAGE_SAMPLE, base)
        expected = {"job_id": "w4mp:100635", "title": "Digital Campaign Manager", "company": "Somerset Conservatives",
                    "location": "Somerset", "salary": "competitive", "posted_date": "2026-11-02", "closing_date": "2026-11-12",
                    "job_url": "https://www.w4mpjobs.org/JobDetails.aspx?jobid=100635"}
        assert all(job[key] == value for key, value in expected.items()), job
        assert job["description"].startswith("Somerset Conservatives are looking for an ambitious")
        assert "Campaign & communications experience" in job["description"] and "<p>" not in job["description"]
        assert json.loads(job["raw_record"])["length_of_contract"] == "Until May 2027"
    check("real visible-label detail and advert after second Job Details", detail_expected)

    def long_dates():
        assert parse_long_date("2 November 2026") == "2026-11-02"
        assert parse_long_date("12 November 2026") == "2026-11-12"
        assert parse_long_date("02 November 2026") == "2026-11-02"
        assert parse_long_date("November 2026") == "" and parse_long_date("31 February 2026") == ""
    check("day month-name year dates convert and missing years stay empty", long_dates)

    def messy_card():
        card = CARD_SAMPLE.replace("Salary: competitive", "Salary: ")
        card = card.replace("Digital Campaign Manager</span>", "Digital &amp; Campaign Manager</span>")
        job = parse_list_page(card)[0][0]
        assert job["salary"] == common.UNK and job["title"] == "Digital & Campaign Manager"
        no_location = CARD_SAMPLE.replace("Location: Somerset", "Location: ")
        assert parse_list_page(no_location)[0][0]["location"] == common.UNK
    check("empty salary/location and escaped HTML use safe values", messy_card)

    def missing_detail_heading():
        base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
        try:
            parse_job_page("<html><h1>Job Details</h1><p>Reference : 100635</p></html>", base)
            assert False, "missing second heading did not fail"
        except ValueError as exc:
            assert "two visible" in str(exc)
    check("missing second Job Details heading fails loudly", missing_detail_heading)

    def contracts():
        base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
        for row in (base, parse_job_page(JOB_PAGE_SAMPLE, base)):
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("w4mp:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == "" for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
    check("12-key contract prefix ISO dates and valid raw JSON", contracts)

    def paging_ok():
        fake, calls = fake_fetch_factory(45)
        output = io.StringIO()
        with redirect_stdout(output):
            jobs, total, complete, requests = crawl_list(fake)
        assert len(jobs) == 45 and total == 45 and complete and requests == 3 and len(calls) == 3
        assert calls[0][1] is None and calls[1][1] and calls[2][1]
        form2 = urllib.parse.parse_qs(calls[1][1], keep_blank_values=True)
        form3 = urllib.parse.parse_qs(calls[2][1], keep_blank_values=True)
        assert form2["__EVENTTARGET"] == ["ctl00$MainContent$DataPager1$ctl02$ctl00"]
        assert form3["__EVENTTARGET"] == ["ctl00$MainContent$DataPager1$ctl03$ctl00"]
        assert form2["__VIEWSTATE"] == ["VIEW1&STATE"] and form3["__VIEWSTATE"] == ["VIEW2&STATE"]
        assert form2["__EVENTARGUMENT"] == [""] and "WARNING" not in output.getvalue()
    check("fake postbacks visit 20+20+5 with fresh targets/fields no warning", paging_ok)

    def paging_warning():
        fake, _ = fake_fetch_factory(45, mismatch_total=50)
        output = io.StringIO()
        with redirect_stdout(output):
            jobs, total, complete, _ = crawl_list(fake)
        assert len(jobs) == 45 and total == 50 and complete
        assert "WARNING" in output.getvalue() and "45 of 50" in output.getvalue()
    check("stated total 50 versus 45 collected prints warning", paging_warning)

    def limits_and_dedup():
        fake, calls = fake_fetch_factory(45)
        with redirect_stdout(io.StringIO()):
            jobs, _, complete, requests = crawl_list(fake, pages=2)
        assert len(jobs) == 40 and requests == 2 and len(calls) == 2 and not complete
        fake2, _ = fake_fetch_factory(45)
        with redirect_stdout(io.StringIO()):
            limited, _, complete2, _ = crawl_list(fake2, limit=5)
        assert len(limited) == 5 and not complete2
        duplicate = CARD_SAMPLE + CARD_SAMPLE
        parsed = parse_list_page(duplicate)[0]
        assert len(parsed) == 2 and parsed[0]["job_id"] == parsed[1]["job_id"]
    check("page/job limits and repeated microdata wrappers are handled", limits_and_dedup)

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
    check("database upsert description retention and CSV columns/count", database)

    def honesty_post():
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
            fetch(LIST_URL, "__EVENTTARGET=x&__EVENTARGUMENT=")
        request, timeout = calls[0]
        assert request.get_header("User-agent") == USER_AGENT and timeout == 30
        assert request.get_header("Content-type") == "application/x-www-form-urlencoded" and len(calls) == 1
    check("honest User-Agent form content type timeout and no fake headers", honesty_post)

    def no_retry():
        calls = []
        def denied(request, timeout): calls.append(request); raise urllib.error.HTTPError(request.full_url, 403, "Denied", {}, None)
        global _last_request
        _last_request = None
        with mock.patch("urllib.request.urlopen", denied), mock.patch("time.sleep", lambda _: None):
            try:
                fetch(LIST_URL)
                assert False, "403 did not stop"
            except BlockStop:
                pass
        assert len(calls) == 1
    check("HTTP 403 stops after one request without retry", no_retry)

    def blocked_main():
        with tempfile.TemporaryDirectory() as folder:
            fake, calls = fake_fetch_factory(blocked=True)
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(["--pages", "1"], fetch_fn=fake, db_path=os.path.join(folder, "b.sqlite"), csv_path=os.path.join(folder, "b.csv"))
            assert code == 2 and len(calls) == 1 and os.path.exists(os.path.join(folder, "b.csv"))
            assert "exit code 2" in output.getvalue()
    check("blocked run exits 2 writes early CSV and does not retry", blocked_main)

    def verification():
        with tempfile.TemporaryDirectory() as folder:
            calls = []
            def verify(url, data=None): calls.append((url, data)); raise BlockStop("Just a moment verification")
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
    parser = argparse.ArgumentParser(description="Collect W4MP alljobs via verified ASP.NET postbacks and fetch job details.")
    parser.add_argument("--limit", type=int, default=0, help="Stop after N jobs")
    parser.add_argument("--pages", type=int, default=0, help="Stop after N list pages")
    parser.add_argument("--delay", type=float, default=MIN_DELAY, help="Seconds between requests; chosen minimum 1")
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
            print(f"{len(missing)} previously stored jobs absent from this complete alljobs feed (closed candidates)", flush=True)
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
