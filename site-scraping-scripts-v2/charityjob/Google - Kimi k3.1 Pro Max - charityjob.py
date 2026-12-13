#!/usr/bin/env python3
"""CharityJob connector; HTML cards plus JobPosting JSON-LD, no shared framework."""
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

SOURCE = "charityjob"
MIN_DELAY = 1.0
BASE_URL = "https://www.charityjob.co.uk"
LIST_URL = BASE_URL + "/jobs"
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "charityjob.sqlite")
CSV_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "charityjob_jobs.csv")
USER_AGENT = "PersonalJobFinder/1.0 (personal use)"
REQUEST_DELAY = MIN_DELAY
_last_request = None

CARD_SAMPLE = r'''<article job-id="1089669" is-future-job="false" is-expired-job="false" partner-id="..." data-result-position="1" class="job-card-wrapper example">
 <div class="job-title"><span class="hidden-xs hidden-sm">Membership Communications Officer </span>
   <a href="https://www.charityjob.co.uk/jobs/hospice-uk/membership-communications-officer/1089669" class="hidden-md hidden-lg">Membership Communications Officer</a></div>
 <div class="organisation">Hospice UK, Multiple Locations (Hybrid)</div>
 <div class="job-summary-item"><i class="cj-icon icon-pound"></i><span>£34,480 per year</span></div>
 <div class="posted-item"> Posted today </div>
</article>'''
LIST_PAGE_SAMPLE = "<html><body><h1>3,000 charity jobs</h1><p>Page 1 of 111</p>" + CARD_SAMPLE + "</body></html>"
JOB_PAGE_SAMPLE = r'''<html><head><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting","identifier":{"@type":"PropertyValue","name":"Hospice UK","value":"1089669"},"title":"Membership Communications Officer","datePosted":"2026-11-03","validThrough":"2026-11-23","employmentType":"FULL_TIME","baseSalary":{"@type":"MonetaryAmount","currency":"GBP","value":{"@type":"QuantitativeValue","minValue":34480,"maxValue":34480,"unitText":"YEAR"}},"hiringOrganization":{"@type":"Organization","name":"Hospice UK"},"industry":["Communications","Content Writing / Copywriting","Engagement / Outreach","Charities","Health","Membership Organisations"],"jobLocation":[{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"London","addressRegion":"England","addressCountry":"GB","postalCode":"WC2N"}},{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"London","addressRegion":"England","addressCountry":"GB","postalCode":"WC1X"}},{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"London","addressRegion":"England","addressCountry":"GB","postalCode":"WC2N"}},{"@type":"Place","address":{"@type":"PostalAddress","addressLocality":"London","addressRegion":"England","addressCountry":"GB"}}],"description":"<p>Membership Communications Officer</p><ul><li>Communications &amp; engagement</li></ul>"}</script></head><body></body></html>'''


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
    """Only internet function; never visits robots-disallowed feed/invoice/attachment paths."""
    path = urllib.parse.urlsplit(url).path.lower()
    if path.startswith(("/feeds/", "/invoice/", "/attachments/", "/meet/", "/interview")):
        raise FetchError(f"Refusing robots.txt-disallowed CharityJob path: {url}")
    _wait()
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            status = response.getcode()
            body = response.read()
            charset = response.headers.get_content_charset() if hasattr(response, "headers") and hasattr(response.headers, "get_content_charset") else None
            text = body.decode(charset or "utf-8", errors="replace")
            if status in (403, 429, 503):
                raise BlockStop(f"CharityJob returned HTTP {status}; stopping without retry: {url}")
            if _looks_blocked(text):
                raise BlockStop(f"CharityJob returned a verification page; stopping without retry: {url}")
            return text
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429, 503):
            raise BlockStop(f"CharityJob returned HTTP {exc.code}; stopping without retry: {url}") from exc
        raise FetchError(f"CharityJob HTTP {exc.code} for {url}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise FetchError(f"CharityJob request failed for {url}: {exc}") from exc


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


def salary_from_text(text):
    amounts = re.findall(r"£\s*([\d,]+(?:\.\d{1,2})?)", text or "")
    if not amounts:
        return common.UNK
    amount = common.money(amounts[0], amounts[1] if len(amounts) > 1 else amounts[0])
    period = re.search(r"\bper\s+(day|hour|week|month|year)\b", text or "", re.I)
    suffix = "" if not period or period.group(1).lower() == "year" else " per " + period.group(1).lower()
    return amount + suffix if amount else common.UNK


def salary_from_posting(posting):
    base = posting.get("baseSalary")
    value = base.get("value") if isinstance(base, dict) else None
    if not isinstance(value, dict):
        return common.UNK
    amount = common.money(value.get("minValue"), value.get("maxValue"))
    if not amount:
        return common.UNK
    unit = str(value.get("unitText") or "YEAR").upper()
    periods = {"YEAR": "", "DAY": " per day", "HOUR": " per hour", "WEEK": " per week", "MONTH": " per month"}
    if unit not in periods:
        raise ValueError(f"CharityJob baseSalary has unsupported unitText {unit!r}")
    return amount + periods[unit]


def parse_list_card(card):
    identifier = str(card.get("job-id") or "").strip()
    if not identifier.isdigit():
        raise ValueError("CharityJob article has no numeric job-id attribute")
    anchor = card.select_one(".job-title a[href]")
    if anchor is None:
        raise ValueError(f"CharityJob card {identifier} has no .job-title job link")
    job_url = urllib.parse.urljoin(BASE_URL, anchor.get("href", ""))
    match = re.search(r"/(\d+)/?$", urllib.parse.urlsplit(job_url).path)
    if not match or match.group(1) != identifier:
        raise ValueError(f"CharityJob URL id and job-id attribute differ for {identifier}: {job_url}")
    organisation = card.select_one(".organisation")
    salary_node = card.select_one(".job-summary-item")
    posted_node = card.select_one(".posted-item")
    title = anchor.get_text(" ", strip=True)
    raw = {"id": identifier, "title": title, "job_url": job_url,
           "organisation_text": organisation.get_text(" ", strip=True) if organisation else "",
           "salary_text": salary_node.get_text(" ", strip=True) if salary_node else "",
           "posted_text": posted_node.get_text(" ", strip=True) if posted_node else "",
           "is_future_job": card.get("is-future-job"), "is_expired_job": card.get("is-expired-job"),
           "result_position": card.get("data-result-position"), "top_job": "Top job" in card.get_text(" ", strip=True)}
    return {"job_id": f"charityjob:{identifier}", "source": SOURCE, "title": title or common.UNK,
            "company": common.UNK, "location": common.UNK, "salary": salary_from_text(raw["salary_text"]),
            "description": common.UNK, "posted_date": "", "closing_date": "",
            "job_url": job_url, "apply_url": job_url, "raw_record": json.dumps(raw, ensure_ascii=False)}


def parse_list_metadata(soup):
    text = re.sub(r"\s+", " ", soup.get_text(" ", strip=True))
    page = re.search(r"\bPage\s+(\d+)\s+of\s+(\d+)\b", text, re.I)
    headline = re.search(r"\b([\d,]{2,})\s+(?:charity\s+)?jobs\b", text, re.I)
    current, shown = (int(page.group(1)), int(page.group(2))) if page else (None, None)
    headline_number = int(headline.group(1).replace(",", "")) if headline else None
    return current, shown, headline_number


def parse_list_page(html):
    soup = BeautifulSoup(html, "html.parser")
    cards = soup.select("article[job-id]")
    current, shown, headline = parse_list_metadata(soup)
    return [parse_list_card(card) for card in cards], current, shown, headline


def job_posting_from_page(html):
    soup = BeautifulSoup(html, "html.parser")
    scripts = soup.find_all("script", attrs={"type": "application/ld+json"})
    if not scripts:
        raise ValueError("CharityJob job page has no application/ld+json script")
    for script in scripts:
        try:
            payload = json.loads(script.string or script.get_text())
        except json.JSONDecodeError as exc:
            raise ValueError(f"CharityJob JSON-LD is invalid: {exc}") from exc
        candidates = payload if isinstance(payload, list) else payload.get("@graph", [payload]) if isinstance(payload, dict) else []
        for candidate in candidates:
            if isinstance(candidate, dict) and candidate.get("@type") == "JobPosting":
                return candidate
    raise ValueError("CharityJob job page has no JobPosting JSON-LD")


def posting_locations(posting):
    locations = posting.get("jobLocation")
    if isinstance(locations, dict):
        locations = [locations]
    output = []
    if isinstance(locations, list):
        for place in locations:
            address = place.get("address") if isinstance(place, dict) else None
            if not isinstance(address, dict):
                continue
            locality = str(address.get("addressLocality") or "").strip()
            region = str(address.get("addressRegion") or "").strip()
            label = ", ".join(part for part in (locality, region) if part)
            if label and label not in output:
                output.append(label)
    return "; ".join(output) if output else common.UNK


def parse_job_page(html, base_job):
    posting = job_posting_from_page(html)
    identifier = posting.get("identifier")
    if isinstance(identifier, dict) and str(identifier.get("value") or "") != base_job["job_id"].split(":", 1)[1]:
        raise ValueError(f"CharityJob JSON-LD identifier {identifier.get('value')!r} differs from card {base_job['job_id']}")
    job = dict(base_job)
    job["title"] = str(posting.get("title") or "").strip() or base_job["title"]
    organization = posting.get("hiringOrganization")
    job["company"] = str(organization.get("name") or "").strip() if isinstance(organization, dict) else ""
    job["company"] = job["company"] or common.UNK
    job["location"] = posting_locations(posting)
    job["salary"] = salary_from_posting(posting)
    job["posted_date"] = iso_prefix(posting.get("datePosted"))
    job["closing_date"] = iso_prefix(posting.get("validThrough"))
    job["description"] = html_to_text(posting.get("description")) or common.UNK
    job["apply_url"] = job["job_url"]
    job["raw_record"] = json.dumps({"card": json.loads(base_job["raw_record"]), "job_posting": posting}, ensure_ascii=False)
    return job


def crawl_list(fetch_fn, limit=0, pages=0):
    jobs, seen = [], set()
    page = 1
    pages_read = 0
    shown_total = None
    headline = None
    stopped_early = False
    while True:
        url = LIST_URL if page == 1 else f"{LIST_URL}?page={page}"
        page_jobs, reported_page, reported_total, page_headline = parse_list_page(fetch_fn(url))
        pages_read += 1
        if reported_page is not None and reported_page != page:
            raise ValueError(f"CharityJob paging requested page {page} but response says Page {reported_page}")
        if shown_total is None:
            shown_total = reported_total
        if headline is None:
            headline = page_headline
        added = 0
        for job in page_jobs:
            if job["job_id"] in seen:
                continue
            if limit and len(jobs) >= limit:
                stopped_early = True
                break
            seen.add(job["job_id"]); jobs.append(job); added += 1
        print(f"[{page}/{shown_total if shown_total is not None else '?'}] page {page}: {len(page_jobs)} jobs, {added} new", flush=True)
        if not page_jobs:
            break
        if (limit and len(jobs) >= limit) or stopped_early:
            stopped_early = True
            break
        if pages and pages_read >= pages:
            stopped_early = True
            break
        if shown_total is not None and page > shown_total + 1:
            raise ValueError("CharityJob continued returning cards beyond its shown page total; stopping loudly")
        page += 1
    if headline is not None:
        print(f"WARNING: the site headline figure was {headline:,}; it may be rounded or capped and was not used as a total", flush=True)
    print(f"LIST SUMMARY: pages read {pages_read}, jobs collected {len(jobs)}", flush=True)
    return jobs, pages_read, headline, not stopped_early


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


def export_and_summary(conn, csv_path, jobs, new_count, pages_read):
    descriptions = sum(job["description"] != common.UNK for job in jobs)
    common.export_csv(conn, SOURCE, csv_path)
    print(f"SUMMARY: pages read {pages_read}, jobs collected {len(jobs)}, new {new_count}, with descriptions {descriptions}; CSV {csv_path}", flush=True)


def fake_fetch_factory(total=35, shown_pages=3, blocked=False):
    calls = []
    def fake(url):
        calls.append(url)
        if blocked:
            raise BlockStop("fake HTTP 403")
        if url.rsplit("?", 1)[0] == LIST_URL:
            query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
            page = int(query.get("page", ["1"])[0])
            start, end = (page - 1) * 15, min(page * 15, total)
            cards = []
            for index in range(start, max(start, end)):
                identifier = str(1089669 + index)
                cards.append(CARD_SAMPLE.replace("1089669", identifier))
            return f"<html><body><h1>3,000 charity jobs</h1><p>Page {page} of {shown_pages}</p>{''.join(cards)}</body></html>"
        posting = job_posting_from_page(JOB_PAGE_SAMPLE)
        identifier = base_identifier_from_url(url)
        posting["identifier"]["value"] = identifier
        return '<html><script type="application/ld+json">' + json.dumps(posting) + "</script></html>"
    return fake, calls


def base_identifier_from_url(url):
    match = re.search(r"/(\d+)/?$", urllib.parse.urlsplit(url).path)
    if not match:
        raise ValueError(f"fake CharityJob detail URL has no id: {url}")
    return match.group(1)


def run_demo():
    fake, _ = fake_fetch_factory(6, shown_pages=1)
    jobs, pages_read, _, _ = crawl_list(fake)
    conn = common.init_db(":memory:")
    stored, new_count = [], 0
    for index, base in enumerate(jobs, 1):
        job = parse_job_page(fake(base["job_url"]), base)
        print(f"[{index}/{len(jobs)}] detail {job['job_id']}", flush=True)
        new_count += 0 if common.is_known(conn, SOURCE, job["job_id"]) else 1
        saved = store_job(conn, job); stored.append(saved)
        print(json.dumps(saved, ensure_ascii=False), flush=True)
    export_and_summary(conn, os.path.join(tempfile.gettempdir(), "charityjob_demo_jobs.csv"), stored, new_count, pages_read)
    conn.close()
    return 0


def selftest():
    checks = []
    def check(name, function): checks.append((name, function))

    def card_expected():
        jobs, current, shown, headline = parse_list_page(LIST_PAGE_SAMPLE)
        job = jobs[0]
        assert len(jobs) == 1 and current == 1 and shown == 111 and headline == 3000
        assert job["job_id"] == "charityjob:1089669" and job["title"] == "Membership Communications Officer"
        assert job["salary"] == "£34,480" and job["posted_date"] == "" and job["closing_date"] == ""
        assert job["job_url"] == "https://www.charityjob.co.uk/jobs/hospice-uk/membership-communications-officer/1089669"
        assert json.loads(job["raw_record"])["posted_text"] == "Posted today"
    check("real card id title salary URL Page 1 of 111 and headline", card_expected)

    def detail_expected():
        base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
        job = parse_job_page(JOB_PAGE_SAMPLE, base)
        expected = {"job_id": "charityjob:1089669", "title": "Membership Communications Officer", "company": "Hospice UK",
                    "location": "London, England", "salary": "£34,480", "posted_date": "2026-11-03", "closing_date": "2026-11-23",
                    "job_url": "https://www.charityjob.co.uk/jobs/hospice-uk/membership-communications-officer/1089669"}
        assert all(job[key] == value for key, value in expected.items()), job
        assert "Communications & engagement" in job["description"] and "<p>" not in job["description"]
    check("real JSON-LD detail matches every hand-written answer", detail_expected)

    def location_edges():
        posting = job_posting_from_page(JOB_PAGE_SAMPLE)
        assert len(posting["jobLocation"]) == 4 and posting_locations(posting) == "London, England"
        posting["jobLocation"] = []
        assert posting_locations(posting) == common.UNK
        posting["jobLocation"] = [{"address": {"addressLocality": "London", "addressRegion": "England", "addressCountry": "GB"}},
                                  {"address": {"addressLocality": "Bristol", "addressRegion": "England", "addressCountry": "GB"}}]
        assert posting_locations(posting) == "London, England; Bristol, England"
    check("four London places dedupe and empty/multiple locations work", location_edges)

    def salary_edges():
        posting = job_posting_from_page(JOB_PAGE_SAMPLE)
        posting["baseSalary"]["value"].update({"minValue": 30000, "maxValue": 35000})
        assert salary_from_posting(posting) == "£30,000 - £35,000"
        posting["baseSalary"]["value"].update({"minValue": 34480, "maxValue": 34480})
        assert salary_from_posting(posting) == "£34,480"
        del posting["baseSalary"]
        assert salary_from_posting(posting) == common.UNK
        assert salary_from_text("") == common.UNK
    check("min equals max one figure min differs range empty salary unknown", salary_edges)

    def messy_card():
        card = CARD_SAMPLE.replace("£34,480 per year", "")
        card = card.replace("Membership Communications Officer</a>", "Membership &amp; Communications Officer</a>")
        job = parse_list_page(card)[0][0]
        assert job["salary"] == common.UNK and job["title"] == "Membership & Communications Officer"
        assert job["posted_date"] == "" and json.loads(job["raw_record"])["posted_text"] == "Posted today"
    check("empty salary escaped HTML and Posted today gets no guessed date", messy_card)

    def contracts():
        base = parse_list_page(LIST_PAGE_SAMPLE)[0][0]
        for row in (base, parse_job_page(JOB_PAGE_SAMPLE, base)):
            assert set(row) == set(common.CSV_COLUMNS) and len(row) == 12
            assert all(value is not None for value in row.values())
            assert row["source"] == SOURCE and row["job_id"].startswith("charityjob:")
            assert all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", row[key]) or row[key] == "" for key in ("posted_date", "closing_date"))
            assert isinstance(json.loads(row["raw_record"]), dict) and row["raw_record"]
    check("12-key contract prefix ISO dates and valid raw JSON", contracts)

    def paging_ok():
        fake, calls = fake_fetch_factory(35, 3)
        output = io.StringIO()
        with redirect_stdout(output):
            jobs, pages_read, headline, complete = crawl_list(fake)
        assert len(jobs) == 35 and pages_read == 4 and len(calls) == 4 and complete and headline == 3000
        assert calls[0] == LIST_URL and calls[1].endswith("?page=2") and calls[2].endswith("?page=3") and calls[3].endswith("?page=4")
        assert "pages read 4, jobs collected 35" in output.getvalue()
        assert "headline figure was 3,000" in output.getvalue()
    check("paging visits 15+15+5+empty and warns about 3,000 headline", paging_ok)

    def limits():
        fake, calls = fake_fetch_factory(60, 4)
        with redirect_stdout(io.StringIO()):
            jobs, pages_read, _, complete = crawl_list(fake, pages=3)
        assert len(jobs) == 45 and pages_read == 3 and len(calls) == 3 and not complete
        fake2, _ = fake_fetch_factory(60, 4)
        with redirect_stdout(io.StringIO()):
            limited, _, _, complete2 = crawl_list(fake2, limit=5)
        assert len(limited) == 5 and not complete2
    check("--pages 3 yields 45 and --limit yields five partial jobs", limits)

    def duplicate_cards():
        duplicate = "<p>Page 1 of 1</p>" + CARD_SAMPLE + CARD_SAMPLE
        jobs, _, _, _ = parse_list_page(duplicate)
        fake, _ = fake_fetch_factory(0, 1)
        # Two identical cards parse independently; crawl_list is responsible for id dedupe.
        assert len(jobs) == 2 and jobs[0]["job_id"] == jobs[1]["job_id"]
        page = "<p>Page 1 of 2</p>" + CARD_SAMPLE
        responses = iter([page, page.replace("Page 1 of 2", "Page 2 of 2"), "<p>Page 3 of 2</p>"])
        with redirect_stdout(io.StringIO()):
            collected, _, _, _ = crawl_list(lambda _: next(responses))
        assert len(collected) == 1
    check("duplicate job links are de-duplicated by numeric id", duplicate_cards)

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
            fetch(LIST_URL)
        assert calls[0][0].get_header("User-agent") == USER_AGENT and calls[0][1] == 30 and len(calls) == 1
    check("honest User-Agent timeout and robots-safe URL", honesty)

    def no_retry():
        calls = []
        def denied(request, timeout): calls.append(request); raise urllib.error.HTTPError(request.full_url, 429, "Quota", {}, None)
        global _last_request
        _last_request = None
        with mock.patch("urllib.request.urlopen", denied), mock.patch("time.sleep", lambda _: None):
            try:
                fetch(LIST_URL)
                assert False, "429 did not stop"
            except BlockStop:
                pass
        assert len(calls) == 1
    check("HTTP 429 stops after one request without retry", no_retry)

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
    parser = argparse.ArgumentParser(description="Collect CharityJob cards and every selected job description.")
    parser.add_argument("--limit", type=int, default=0, help="Stop after N jobs")
    parser.add_argument("--pages", type=int, default=0, help="Stop after N list pages")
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
    stored, new_count, pages_read = [], 0, 0
    code = 0
    try:
        jobs, pages_read, _, complete = crawl_list(transport, args.limit, args.pages)
        for index, base in enumerate(jobs, 1):
            job = parse_job_page(transport(base["job_url"]), base)
            print(f"[{index}/{len(jobs)}] detail {job['job_id']}: {job['title'][:55]}", flush=True)
            new_count += 0 if common.is_known(conn, SOURCE, job["job_id"]) else 1
            stored.append(store_job(conn, job))
        if not complete:
            print("Partial search run; absence is not treated as closure", flush=True)
        expired = expired_stored(conn)
        print(f"{len(expired)} stored jobs have a closing_date before today (closed by CharityJob rule)", flush=True)
    except BlockStop as exc:
        print(f"STOP: {exc}; stopped for a block or quota, exit code 2", flush=True)
        code = 2
    except (FetchError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", flush=True)
        code = 1
    finally:
        export_and_summary(conn, output_csv, stored, new_count, pages_read)
        conn.close()
    return code


if __name__ == "__main__":
    sys.exit(main())
