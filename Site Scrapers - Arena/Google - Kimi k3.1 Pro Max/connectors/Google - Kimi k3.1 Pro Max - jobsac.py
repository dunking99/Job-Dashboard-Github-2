#!/usr/bin/env python3
"""jobs.ac.uk connector; keyword enumeration with JSON-LD detail parsing."""
import argparse
import csv
import io
import json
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

SOURCE = "jobsac"
MIN_DELAY = 1.0
PAGE_SIZE = 25
MAX_SEARCH_PAGES = 100
BASE_URL = "https://www.jobs.ac.uk"
LIST_URL = BASE_URL + "/search/?keywords={keyword}&sortOrder=0&pageSize=25&startIndex={start}"
KEYWORDS = ["policy", "economics", "public affairs", "politics", "government",
            "research assistant", "analyst", "finance", "regulation"]
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobsac.sqlite")
CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobsac_jobs.csv")
USER_AGENT = "PersonalJobFinder/1.0 (personal use)"
REQUEST_DELAY = MIN_DELAY
_last_request = None

CARD_SAMPLE = r'''<div class="j-search-result__result ie-border-left" data-advert-id="1090317">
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
LIST_PAGE_SAMPLE = "<html><body><p>Page 1 of 28</p>" + CARD_SAMPLE + "</body></html>"
JOB_PAGE_SAMPLE = r'''<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","title":"Quality and Policy Manager","datePosted":"2026-10-08T00:00:00+00:00","validThrough":"2026-11-13T00:00:00+00:00","employmentType":"Full Time,Permanent","hiringOrganization":{"@type":"Organization","name":"University of Cambridge","department":{"@type":"Organization","name":"Education & Student Outcomes"}},"jobLocation":[{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"Cambridge","addressRegion":"England","addressCountry":"United Kingdom"}}],"baseSalary":{"@type":"MonetaryAmount","currency":"GBP","value":{"@type":"QuantitativeValue","unitText":"YEAR","minValue":"35608.00","maxValue":"46049.00"}},"description":"<p></p><p></p><p><strong>The Education Quality and Policy Office (EQPO) seeks a dedicated individual to join o...</strong></p><ul><li>First duty</li></ul>"}</script></head><body></body></html>'''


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
    """Only internet code. Robots exclusions /job/feedback/ and /enhanced/fp/ are never used."""
    if urllib.parse.urlsplit(url).path.startswith(("/job/feedback/", "/enhanced/fp/")):
        raise FetchError(f"Refusing robots.txt-disallowed jobs.ac.uk path: {url}")
    _wait()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status = response.getcode()
            body = response.read()
            charset = response.headers.get_content_charset() if hasattr(response, "headers") and hasattr(response.headers, "get_content_charset") else None
            text = body.decode(charset or "utf-8", errors="replace")
            if status in (403, 429, 503):
                raise BlockStop(f"jobs.ac.uk returned HTTP {status}; stopping without retry: {url}")
            if _looks_blocked(text):
                raise BlockStop(f"jobs.ac.uk returned a verification page; stopping without retry: {url}")
            return text
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429, 503):
            raise BlockStop(f"jobs.ac.uk returned HTTP {exc.code}; stopping without retry: {url}") from exc
        raise FetchError(f"jobs.ac.uk HTTP {exc.code} for {url}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FetchError(f"jobs.ac.uk request failed for {url}: {exc}") from exc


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


def salary_from_card(text):
    amounts = re.findall(r"£\s*([\d,]+(?:\.\d{1,2})?)", text or "")
    if not amounts:
        return common.UNK
    salary = common.money(amounts[0], amounts[1] if len(amounts) > 1 else amounts[0])
    period = re.search(r"\bper\s+(day|hour|week|month|year)\b", text, re.I)
    suffix = "" if not period or period.group(1).lower() == "year" else " per " + period.group(1).lower()
    return salary + suffix if salary else common.UNK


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
        raise ValueError(f"jobs.ac.uk baseSalary has unsupported unitText {unit!r}")
    return amount + periods[unit]


def parse_list_card(card):
    anchor = card.select_one(".j-search-result__text a[href]")
    if anchor is None:
        raise ValueError("jobs.ac.uk result has no .j-search-result__text job link")
    href = anchor.get("href", "")
    path = urllib.parse.urlsplit(href).path
    match = re.match(r"^/job/([^/]+)/([^/]+)/?$", path)
    if not match:
        raise ValueError(f"jobs.ac.uk job link is not /job/{{code}}/{{slug}}: {href}")
    code, slug = match.group(1), match.group(2)
    job_url = f"{BASE_URL}/job/{code}/{slug}"
    employer = card.select_one(".j-search-result__employer")
    department = card.select_one(".j-search-result__department")
    text = re.sub(r"\s+", " ", card.get_text(" ", strip=True))
    location_match = re.search(r"\bLocation:\s*(.*?)(?:\s+Salary:|\s+Date Placed:|$)", text)
    placed_match = re.search(r"\bDate Placed:\s*([0-9]{1,2}\s+[A-Za-z]{3})\b", text)
    closes_match = re.search(r"\bCloses\s*([0-9]{1,2}\s+[A-Za-z]{3})\b", text)
    salary_node = card.select_one(".j-search-result__info")
    salary_text = salary_node.get_text(" ", strip=True) if salary_node else ""
    advert_id = card.get("data-advert-id")
    if not advert_id:
        raise ValueError(f"jobs.ac.uk card {code} has no data-advert-id")
    raw = {"advert_id": str(advert_id), "code": code, "slug": slug,
           "title": anchor.get_text(" ", strip=True),
           "department": department.get_text(" ", strip=True) if department else "",
           "employer": employer.get_text(" ", strip=True) if employer else "",
           "location_text": location_match.group(1).strip() if location_match else "",
           "salary_text": salary_text, "date_placed_card": placed_match.group(1) if placed_match else "",
           "closes_card": closes_match.group(1) if closes_match else "", "job_url": job_url}
    return {"job_id": f"jobsac:{code}", "source": SOURCE,
            "title": raw["title"] or common.UNK, "company": raw["employer"] or common.UNK,
            "location": raw["location_text"] or common.UNK, "salary": salary_from_card(salary_text),
            "description": common.UNK, "posted_date": "", "closing_date": "",
            "job_url": job_url, "apply_url": job_url,
            "raw_record": json.dumps(raw, ensure_ascii=False)}


def parse_page_total(soup):
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
    match = re.search(r"\bPage\s+(\d+)\s+of\s+(\d+)\b", text, re.I)
    return (int(match.group(1)), int(match.group(2))) if match else (None, None)


def parse_list_page(html):
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select("div.j-search-result__result[data-advert-id]")
    current, shown = parse_page_total(soup)
    return [parse_list_card(card) for card in cards], current, shown


def job_posting_from_page(html):
    soup = BeautifulSoup(html, "html.parser")
    scripts = soup.find_all("script", attrs={"type": "application/ld+json"})
    if not scripts:
        raise ValueError("jobs.ac.uk job page has no application/ld+json script")
    for script in scripts:
        try:
            payload = json.loads(script.string or script.get_text())
        except json.JSONDecodeError as exc:
            raise ValueError(f"jobs.ac.uk JSON-LD is invalid: {exc}") from exc
        candidates = payload if isinstance(payload, list) else payload.get("@graph", [payload]) if isinstance(payload, dict) else []
        for candidate in candidates:
            if isinstance(candidate, dict) and candidate.get("@type") == "JobPosting":
                return candidate
    raise ValueError("jobs.ac.uk job page has no JobPosting JSON-LD")


def posting_locations(posting, fallback=common.UNK):
    locations = posting.get("jobLocation")
    if isinstance(locations, dict):
        locations = [locations]
    places = []
    if isinstance(locations, list):
        for place in locations:
            address = place.get("address") if isinstance(place, dict) else None
            if not isinstance(address, dict):
                continue
            locality = str(address.get("addressLocality") or "").strip()
            country = str(address.get("addressCountry") or "").strip()
            label = ", ".join(part for part in (locality, country) if part)
            if label and label not in places:
                places.append(label)
    return "; ".join(places) if places else fallback


def parse_job_page(html, base_job):
    posting = job_posting_from_page(html)
    job = dict(base_job)
    job["title"] = str(posting.get("title") or "").strip() or base_job["title"]
    organization = posting.get("hiringOrganization")
    if isinstance(organization, dict):
        job["company"] = str(organization.get("name") or "").strip() or base_job["company"]
    job["location"] = posting_locations(posting, base_job["location"])
    job["salary"] = salary_from_posting(posting, base_job["salary"])
    job["posted_date"] = iso_prefix(posting.get("datePosted"))
    job["closing_date"] = iso_prefix(posting.get("validThrough"))
    job["description"] = html_to_text(posting.get("description")) or common.UNK
    job["apply_url"] = job["job_url"]
    job["raw_record"] = json.dumps({"card": json.loads(base_job["raw_record"]), "job_posting": posting}, ensure_ascii=False)
    return job


def crawl_searches(fetch_fn, keywords, limit=0, pages=0):
    all_jobs, seen, stats = [], set(), []
    stop_all = False
    for keyword in keywords:
        if stop_all:
            break
        start_index = 1
        pages_read = 0
        cards_seen = 0
        new_for_search = 0
        shown_total = None
        current_page = 0
        while True:
            url = LIST_URL.format(keyword=urllib.parse.quote(keyword), start=start_index)
            page_jobs, reported_page, reported_total = parse_list_page(fetch_fn(url))
            pages_read += 1
            cards_seen += len(page_jobs)
            current_page = reported_page or ((start_index - 1) // PAGE_SIZE + 1)
            if shown_total is None:
                shown_total = reported_total
            if page_jobs and reported_total is None:
                raise ValueError(f"jobs.ac.uk search {keyword!r} has cards but no 'Page N of M' text; paging cannot be verified")
            added = 0
            for job in page_jobs:
                if job["job_id"] in seen:
                    continue
                if limit and len(all_jobs) >= limit:
                    stop_all = True
                    break
                seen.add(job["job_id"])
                all_jobs.append(job)
                added += 1
            new_for_search += added
            print(f"[{current_page}/{shown_total if shown_total is not None else '?'}] {keyword} startIndex {start_index}: {len(page_jobs)} cards, {added} new", flush=True)
            if stop_all:
                break
            if not page_jobs:
                if shown_total is not None and current_page < shown_total:
                    print(f"WARNING: {keyword}: empty page {current_page} before shown last page {shown_total}", flush=True)
                break
            if pages and pages_read >= pages:
                break
            if current_page >= MAX_SEARCH_PAGES:
                break
            if shown_total is not None and current_page >= shown_total:
                break
            start_index += PAGE_SIZE
        print(f"SEARCH {keyword or '(empty)'}: pages = {pages_read} of the shown total {shown_total if shown_total is not None else '?'}; cards {cards_seen}, new unique {new_for_search}", flush=True)
        if current_page >= MAX_SEARCH_PAGES:
            print(f"WARNING: search {keyword!r} reached the 100-page cap; results may be incomplete (about 2,500 jobs)", flush=True)
        stats.append({"keyword": keyword, "pages": pages_read, "shown_total": shown_total,
                      "cards": cards_seen, "new": new_for_search, "capped": current_page >= MAX_SEARCH_PAGES})
    return all_jobs, stats


def store_job(conn, job):
    old = conn.execute("SELECT description FROM jobs WHERE source=? AND job_id=?",
                       (SOURCE, job["job_id"])).fetchone()
    final = dict(job)
    if old and old[0] and old[0] != common.UNK and final["description"] == common.UNK:
        final["description"] = old[0]
    common.save_job(conn, final)
    return final


def expired_stored(conn, today=None):
    day = today or date.today().isoformat()
    rows = conn.execute("SELECT job_id, closing_date FROM jobs WHERE source=?", (SOURCE,)).fetchall()
    return [row[0] for row in rows if row[1] and row[1] < day]


def export_and_summary(conn, csv_path, jobs, new_count):
    descriptions = sum(job["description"] != common.UNK for job in jobs)
    common.export_csv(conn, SOURCE, csv_path)
    print(f"SUMMARY: jobs collected {len(jobs)}, new {new_count}, with descriptions {descriptions}; CSV {csv_path}", flush=True)


def fake_fetch_factory(total=55, shown_pages=3, blocked=False):
    calls = []
    def fake(url):
        calls.append(url)
        if blocked:
            raise BlockStop("fake HTTP 403")
        if "/search/?" in url:
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            start = int(query["startIndex"][0])
            page = (start - 1) // PAGE_SIZE + 1
            end = min(start + PAGE_SIZE - 1, total)
            cards = []
            for number in range(start, end + 1):
                code = f"FAKE{number:05d}"
                cards.append(CARD_SAMPLE.replace("DTF127", code).replace("1090317", str(1090317 + number - 1)))
            return f"<html><body><p>Page {page} of {shown_pages}</p>{''.join(cards)}</body></html>"
        return JOB_PAGE_SAMPLE
    return fake, calls


def run_demo():
    fake, _ = fake_fetch_factory(6, shown_pages=1)
    jobs, _ = crawl_searches(fake, ["policy"])
    conn = common.init_db(":memory:")
    stored, new_count = [], 0
    for index, base in enumerate(jobs, 1):
        job = parse_job_page(fake(base["job_url"]), base)
        print(f"[{index}/{len(jobs)}] detail {job['job_id']}", flush=True)
        new_count += 0 if common.is_known(conn, SOURCE, job["job_id"]) else 1
        saved = store_job(conn, job)
        stored.append(saved)
        print(json.dumps(saved, ensure_ascii=False), flush=True)
    export_and_summary(conn, os.path.join(tempfile.gettempdir(), "jobsac_demo_jobs.csv"), stored, new_count)
    conn.close()
    return 0


def selftest():
    checks = []
    def check(name, function): checks.append((name, function))

    def card_expected():
        jobs, current, shown = parse_list_page(LIST_PAGE_SAMPLE)
        job = jobs[0]
        expected = {"job_id": "jobsac:DTF127", "title": "Quality and Policy Manager", "company": "University of Cambridge",
                    "location": "Cambridge", "salary": "£35,608 - £46,049", "posted_date": "", "closing_date": "",
                    "job_url": "https://www.jobs.ac.uk/job/DTF127/quality-and-policy-manager"}
        assert len(jobs) == 1 and current == 1 and shown == 28
        assert all(job[key] == value for key, value in expected.items()), job
        raw = json.loads(job["raw_record"])
        assert raw["advert_id"] == "1090317" and raw["date_placed_card"] == "08 Oct" and raw["closes_card"] == "13 Nov"
    check("real card fields Page 1 of 28 advert id and yearless dates", card_expected)

    def detail_expected():
        base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
        job = parse_job_page(JOB_PAGE_SAMPLE, base)
        expected = {"job_id": "jobsac:DTF127", "title": "Quality and Policy Manager", "company": "University of Cambridge",
                    "location": "Cambridge, United Kingdom", "salary": "£35,608 - £46,049",
                    "posted_date": "2026-10-08", "closing_date": "2026-11-13",
                    "job_url": "https://www.jobs.ac.uk/job/DTF127/quality-and-policy-manager"}
        assert all(job[key] == value for key, value in expected.items()), job
        assert job["apply_url"] == job["job_url"] and json.loads(job["raw_record"])["card"]["advert_id"] == "1090317"
        assert job["description"].startswith("The Education Quality and Policy Office")
        assert "<p>" not in job["description"] and "First duty" in job["description"]
    check("real JSON-LD detail matches every hand-written answer", detail_expected)

    def no_year_guessing():
        base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
        assert base["posted_date"] == "" and base["closing_date"] == ""
        raw = json.loads(base["raw_record"])
        assert "2026" not in raw["date_placed_card"] and "2026" not in raw["closes_card"]
    check("card 08 Oct and 13 Nov never receive guessed years", no_year_guessing)

    def messy():
        card = CARD_SAMPLE.replace("Education &amp; Student Outcomes", "Education &amp; Student Outcomes &amp; Policy")
        card = card.replace("£35,608 to £46,049", "")
        job = parse_list_card(BeautifulSoup(card, "html.parser").select_one("div.j-search-result__result"))
        assert job["salary"] == common.UNK and job["company"] == "University of Cambridge"
        assert json.loads(job["raw_record"])["department"] == "Education & Student Outcomes & Policy"
        posting = job_posting_from_page(JOB_PAGE_SAMPLE)
        posting["jobLocation"] = [posting["jobLocation"][0], posting["jobLocation"][0]]
        assert posting_locations(posting) == "Cambridge, United Kingdom"
        posting["jobLocation"] = []
        assert posting_locations(posting) == common.UNK
    check("empty salary escaped HTML and duplicate/empty locations", messy)

    def missing_posting_fields():
        posting = job_posting_from_page(JOB_PAGE_SAMPLE)
        del posting["datePosted"]
        del posting["validThrough"]
        del posting["baseSalary"]
        html = '<script type="application/ld+json">' + json.dumps(posting) + "</script>"
        base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
        job = parse_job_page(html, base)
        assert job["posted_date"] == "" and job["closing_date"] == "" and job["salary"] == base["salary"]
    check("missing detail dates stay empty and card salary is safe fallback", missing_posting_fields)

    def contracts():
        base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
        for row in (base, parse_job_page(JOB_PAGE_SAMPLE, base)):
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("jobsac:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == "" for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
    check("12-key contract prefix ISO-or-empty dates and raw JSON", contracts)

    def paging_ok():
        fake, calls = fake_fetch_factory(55, 3)
        output = io.StringIO()
        with redirect_stdout(output):
            jobs, stats = crawl_searches(fake, ["policy"])
        assert len(jobs) == 55 and len(calls) == 3 and stats[0]["pages"] == 3
        assert "startIndex=1" in calls[0] and "startIndex=26" in calls[1] and "startIndex=51" in calls[2]
        assert "pages = 3 of the shown total 3" in output.getvalue() and "WARNING" not in output.getvalue()
    check("fake search visits startIndex 1 26 51 and shown total", paging_ok)

    def dedup_keywords():
        fake, calls = fake_fetch_factory(30, 2)
        with redirect_stdout(io.StringIO()):
            jobs, stats = crawl_searches(fake, ["policy", "economics"])
        assert len(jobs) == 30 and len(calls) == 4 and len(stats) == 2
        assert stats[0]["new"] == 30 and stats[1]["new"] == 0
    check("two keyword searches de-duplicate repeated job codes", dedup_keywords)

    def page_limit():
        fake, calls = fake_fetch_factory(100, 4)
        with redirect_stdout(io.StringIO()):
            jobs, stats = crawl_searches(fake, ["policy"], pages=2)
        assert len(jobs) == 50 and len(calls) == 2 and stats[0]["pages"] == 2
        fake2, _ = fake_fetch_factory(100, 4)
        with redirect_stdout(io.StringIO()):
            limited, _ = crawl_searches(fake2, ["policy"], limit=5)
        assert len(limited) == 5
    check("--pages 2 stores 50 cards and --limit stops at five", page_limit)

    def cap_warning():
        fake, calls = fake_fetch_factory(2500, 100)
        output = io.StringIO()
        with redirect_stdout(output):
            jobs, stats = crawl_searches(fake, [""])
        assert len(jobs) == 2500 and len(calls) == 100 and stats[0]["capped"]
        assert "100-page cap" in output.getvalue() and "may be incomplete" in output.getvalue()
    check("empty keyword reaching page 100 prints mandatory cap warning", cap_warning)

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
            with open(path, newline="", encoding="utf-8") as handle:
                rows = list(csv.reader(handle))
            assert rows[0] == common.CSV_COLUMNS and len(rows) == 2
            conn.close()
    check("database upsert description retention and CSV columns/count", database)

    def honesty():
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
            fetch("https://www.jobs.ac.uk/search/?keywords=policy&startIndex=1")
        assert calls[0][0].get_header("User-agent") == USER_AGENT and calls[0][1] == 30 and len(calls) == 1
    check("honest User-Agent timeout and allowed robots path", honesty)

    def no_retry():
        calls = []
        def denied(request, timeout): calls.append(request); raise urllib.error.HTTPError(request.full_url, 403, "Denied", {}, None)
        global _last_request
        _last_request = None
        with mock.patch("urllib.request.urlopen", denied), mock.patch("time.sleep", lambda _: None):
            try:
                fetch("https://www.jobs.ac.uk/search/")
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
                code = main(["--keyword", "policy"], fetch_fn=fake, db_path=os.path.join(folder, "b.sqlite"), csv_path=os.path.join(folder, "b.csv"))
            assert code == 2 and len(calls) == 1 and os.path.exists(os.path.join(folder, "b.csv"))
            assert "exit code 2" in output.getvalue()
    check("blocked run exits 2 writes early CSV and does not retry", blocked_main)

    def verification():
        with tempfile.TemporaryDirectory() as folder:
            calls = []
            def verify(url): calls.append(url); raise BlockStop("Just a moment verification")
            with redirect_stdout(io.StringIO()):
                code = main(["--keyword", "policy"], fetch_fn=verify, db_path=os.path.join(folder, "v.sqlite"), csv_path=os.path.join(folder, "v.csv"))
            assert code == 2 and len(calls) == 1
    check("verification page exits 2 without a second request", verification)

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
    parser = argparse.ArgumentParser(description="Collect jobs.ac.uk through de-duplicated keyword searches (100-page cap per search).")
    parser.add_argument("--keyword", action="append", help="Search keyword; repeatable. Default: the nine pack keywords")
    parser.add_argument("--limit", type=int, default=0, help="Stop after N unique jobs across all searches")
    parser.add_argument("--pages", type=int, default=0, help="Stop each keyword after N list pages")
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
    keywords = args.keyword if args.keyword else KEYWORDS
    print("jobs.ac.uk: using searches " + ", ".join(repr(k) for k in keywords) + "; every search is capped at 100 pages", flush=True)
    conn = common.init_db(db_path or DB_FILE)
    output_csv = csv_path or CSV_FILE
    stored, new_count = [], 0
    code = 0
    try:
        jobs, _ = crawl_searches(transport, keywords, args.limit, args.pages)
        for index, base in enumerate(jobs, 1):
            job = parse_job_page(transport(base["job_url"]), base)
            print(f"[{index}/{len(jobs)}] detail {job['job_id']}: {job['title'][:55]}", flush=True)
            new_count += 0 if common.is_known(conn, SOURCE, job["job_id"]) else 1
            stored.append(store_job(conn, job))
        expired = expired_stored(conn)
        print(f"{len(expired)} stored jobs have a closing_date before today (closed by jobs.ac.uk rule)", flush=True)
    except BlockStop as exc:
        print(f"STOP: {exc}; stopped for a block or quota, exit code 2", flush=True)
        code = 2
    except (FetchError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", flush=True)
        code = 1
    finally:
        export_and_summary(conn, output_csv, stored, new_count)
        conn.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
