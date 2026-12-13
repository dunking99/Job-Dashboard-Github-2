#!/usr/bin/env python3
# SmartRecruiters connector (pack R02): public GET JSON API per company. Stand-alone file.
import sys, os, io, json, re, time, argparse, contextlib, tempfile
from html import unescape
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common
import requests
from bs4 import BeautifulSoup

SITE = "smartrecruiters"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "smartrecruiters.sqlite")
CSV_FILE = os.path.join(BASE_DIR, "smartrecruiters_jobs.csv")
UA = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 0.5
TIMEOUT = 30
LIST_URL = "https://api.smartrecruiters.com/v1/companies/{c}/postings?limit=100&offset={o}"
DETAIL_URL = "https://api.smartrecruiters.com/v1/companies/{c}/postings/{i}"
KEYS = ["job_id","source","title","company","location","salary","description","posted_date","closing_date","job_url","apply_url","raw_record"]

class Blocked(Exception): pass

def log(m): print(m, flush=True)

def html_to_text(html):
    if not html: return ""
    soup = BeautifulSoup(unescape(html), "html.parser")
    for br in soup.find_all("br"): br.replace_with("\n")
    for t in soup.find_all(["p","li","div","ul","ol","h1","h2","h3","h4","tr","section"]):
        t.append("\n")
    return "\n".join(l for l in (re.sub(r"\s+", " ", x).strip() for x in unescape(soup.get_text()).splitlines()) if l)

def looks_blocked(body):
    low = (body or "")[:6000].lower()
    return any(m in low for m in ("just a moment","cf-chl","verify you are human","enable javascript and cookies","are you a robot"))

def check_response(status, body):
    if status in (403, 429, 503): raise Blocked(f"HTTP {status} - stopped, no retry")
    if looks_blocked(body): raise Blocked("verification page detected - stopped, no retry")
    if status >= 400: raise RuntimeError(f"HTTP {status}")

_last = [0.0]
def fetch(url, method="GET", payload=None, data=None, delay=MIN_DELAY):
    if delay < MIN_DELAY: delay = MIN_DELAY
    w = delay - (time.time() - _last[0])
    if w > 0: time.sleep(w)
    r = requests.request(method, url, headers={"User-Agent": UA}, data=data, json=payload, timeout=TIMEOUT)
    _last[0] = time.time()
    if r.status_code == 404: return None
    check_response(r.status_code, r.text)
    return r.text

def parse_list_page(text): return json.loads(text)
def parse_detail_page(text): return json.loads(text)

def loc_from(rec):
    loc = rec.get("location") or {}
    full = (loc.get("fullLocation") or "").strip()
    s = ", ".join(p.strip() for p in full.split(",") if p.strip()) if full else ""
    if loc.get("remote"): s = (s + "; Remote") if s else "Remote"
    return s or common.UNK

def record_to_job(company, rec):
    return {"job_id": f"smartrecruiters:{company}:{rec.get('id','')}", "source": SITE,
        "title": (rec.get("name") or "").strip() or common.UNK,
        "company": (rec.get("company") or {}).get("name") or company,
        "location": loc_from(rec), "salary": common.UNK, "description": common.UNK,
        "posted_date": (rec.get("releasedDate") or "")[:10], "closing_date": "",
        "job_url": common.UNK, "apply_url": common.UNK,
        "raw_record": json.dumps(rec, ensure_ascii=False)}

def salary_from_comp(comp):
    if not comp or comp.get("min") is None or comp.get("max") is None: return common.UNK
    per = {"MONTHLY": "month", "YEARLY": "year", "HOURLY": "hour"}.get((comp.get("period") or "").upper(), (comp.get("period") or "period").lower())
    cur = comp.get("currency") or ""
    if comp["min"] == comp["max"]: return f"{cur} {comp['min']:,} per {per}"
    return f"{cur} {comp['min']:,} - {comp['max']:,} per {per}"

def detail_fields(det, job):
    job = dict(job)
    job["salary"] = salary_from_comp(det.get("compensation"))
    secs = (det.get("jobAd") or {}).get("sections") or {}
    parts = []
    for k in ("companyDescription","jobDescription","qualifications","additionalInformation"):
        s = secs.get(k)
        if s and s.get("text"): parts.append(html_to_text(s["text"]))
    job["description"] = "\n\n".join(parts) or common.UNK
    job["job_url"] = det.get("postingUrl") or common.UNK
    job["apply_url"] = det.get("applyUrl") or job["job_url"]
    return job

def scrape_company(fetch_fn, company, limit=0, pages=0, delay=MIN_DELAY):
    jobs, offset, page_no, total = [], 0, 0, None
    while True:
        text = fetch_fn(LIST_URL.format(c=company, o=offset), delay=delay)
        if text is None: return jobs, page_no, None
        data = parse_list_page(text)
        content, total = data.get("content") or [], data.get("totalFound")
        page_no += 1
        new = 0
        for rec in content:
            if limit and len(jobs) >= limit: break
            job = record_to_job(company, rec)
            d = fetch_fn(DETAIL_URL.format(c=company, i=rec.get("id")), delay=delay)
            if d: job = detail_fields(parse_detail_page(d), job)
            jobs.append(job); new += 1
            log(f"[{len(jobs)}/{total if total is not None else '?'}] page {page_no}: {job['title'][:70]}")
        log(f"[{len(jobs)}/{total if total is not None else '?'}] page {page_no}: {len(content)} jobs, {new} new")
        offset += 100
        if not content: break
        if total is not None and offset >= total: break
        if limit and len(jobs) >= limit: break
        if pages and page_no >= pages: break
    return jobs, page_no, total

def completeness(collected, total):
    if total is None: return f"collected {collected} jobs (no total reported)"
    msg = f"collected {collected} of {total}"
    if collected != total: msg += "  WARNING: counts differ"
    return msg

def store(conn, job):
    if job.get("description") == common.UNK:
        row = conn.execute("SELECT description FROM jobs WHERE source=? AND job_id=?", (job["source"], job["job_id"])).fetchone()
        if row and row[0] and row[0] != common.UNK:
            job = dict(job); job["description"] = row[0]
    common.save_job(conn, job)

def run_demo(args):
    def fake(url, method="GET", payload=None, data=None, delay=0):
        if url.endswith("offset=0"): return json.dumps({"offset": 0, "limit": 100, "totalFound": 1, "content": [LIST_RECORD]})
        return json.dumps(DETAIL_RECORD)
    log("DEMO mode: fake fetch over pack samples, no internet")
    jobs, pg, total = scrape_company(fake, "Wise", args.limit, args.pages, 0)
    for j in jobs:
        show = dict(j); show["description"] = j["description"][:100] + "..."
        log(json.dumps(show, ensure_ascii=False))
    log(f"demo: collected {len(jobs)} of {total}")
    return 0

def main(argv=None):
    ap = argparse.ArgumentParser(description="SmartRecruiters connector (pack R02)")
    ap.add_argument("--company", action="append", default=[])
    ap.add_argument("--companies-file", help="one company id per line")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pages", type=int, default=0)
    ap.add_argument("--delay", type=float, default=MIN_DELAY)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest: return run_selftest()
    if args.delay < MIN_DELAY:
        log(f"--delay {args.delay}s below pack minimum {MIN_DELAY}s -> using {MIN_DELAY}s"); args.delay = MIN_DELAY
    companies = list(args.company)
    if args.companies_file:
        companies += [l.strip() for l in open(args.companies_file, encoding="utf-8") if l.strip() and not l.startswith("#")]
    if not companies:
        log("ERROR: no company given. Use --company Wise (repeatable) and/or --companies-file FILE (one company id per line).")
        return 1
    if args.demo: return run_demo(args)
    conn = common.init_db(DB_FILE)
    all_jobs, new_count, desc_count = [], 0, 0
    try:
        for c in companies:
            jobs, pg, total = scrape_company(fetch, c, args.limit, args.pages, args.delay)
            for j in jobs:
                if not common.is_known(conn, SITE, j["job_id"]): new_count += 1
                store(conn, j); all_jobs.append(j)
                if j["description"] != common.UNK: desc_count += 1
            log(completeness(len(jobs), total))
            if not args.limit and not args.pages and total is not None and len(jobs) == total:
                seen = {j["job_id"] for j in jobs}
                rows = conn.execute("SELECT job_id FROM jobs WHERE source=?", (SITE,)).fetchall()
                gone = [r[0] for r in rows if r[0].startswith(f"smartrecruiters:{c}:") and r[0] not in seen]
                if gone: log(f"[{c}] {len(gone)} stored jobs no longer in the feed (closed); rows kept")
    except Blocked as e:
        log(f"STOPPED (block/quota, exit 2): {e}")
        n = common.export_csv(conn, SITE, CSV_FILE); log(f"CSV written after stop: {CSV_FILE} ({n} rows)")
        return 2
    except Exception as e:
        log(f"ERROR (exit 1): {e}")
        n = common.export_csv(conn, SITE, CSV_FILE); log(f"CSV written after error: {CSV_FILE} ({n} rows)")
        return 1
    log(f"SUMMARY: collected {len(all_jobs)} jobs, {new_count} new, {desc_count} with descriptions")
    n = common.export_csv(conn, SITE, CSV_FILE)
    log(f"CSV: {CSV_FILE} ({n} rows)")
    return 0

LIST_RECORD = {"id": "744000159404203", "name": "Senior Staff Software Engineer", "uuid": "f18e99d1-6768-4074-9e23-d09741ccd1b6",
 "jobAdId": "e6860489-9e0c-4628-ab7d-7ad69840c2fe", "defaultJobAd": True, "refNumber": "R9946",
 "company": {"identifier": "Wise", "name": "Wise"}, "releasedDate": "2026-11-03T14:52:33.620Z",
 "location": {"city": "Budapest", "country": "hu", "address": "Vaci ut, 80", "postalCode": "1133", "remote": False, "hybrid": True,
   "hybridDescription": "We are visiting the office twice per a week.", "fullLocation": "Budapest, , Hungary"},
 "industry": {"id": "financial_services", "label": "Financial Services"}, "department": {},
 "function": {"id": "engineering", "label": "Engineering"}, "typeOfEmployment": {"id": "permanent", "label": "Full-time"},
 "experienceLevel": {"id": "mid_senior_level", "label": "Mid-Senior Level"}}
DETAIL_RECORD = {"id": "744000159404203", "name": "Senior Staff Software Engineer",
 "postingUrl": "https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer",
 "applyUrl": "https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer?oga=true",
 "compensation": {"min": 2700000, "max": 3750000, "currency": "HUF", "period": "MONTHLY"},
 "jobAd": {"sections": {
   "jobDescription": {"title": "Job Description", "text": "<p><strong>The team you'll be working with: Mitigation Platform Squad</strong></p><p>At Wise, we're on a mission to make financial services faster, si...</p>"},
   "qualifications": {"title": "Qualifications", "text": "<ul><li>5+ years of software engineering experience.</li></ul>"}}}}

C = [0]
def check(cond, msg):
    C[0] += 1
    if not cond:
        print(f"FAIL {C[0]} - {msg}", flush=True)
        sys.exit(f"SELFTEST FAILED at check {C[0]}: {msg}")
    print(f"ok {C[0]} - {msg}", flush=True)

def contract(job, prefix, label):
    check(set(job.keys()) == set(KEYS) and all(v is not None for v in job.values()), f"{label}: exactly 12 keys, none None")
    check(job["source"] == SITE, f"{label}: source == {SITE}")
    check(job["job_id"].startswith(prefix), f"{label}: job_id prefix {prefix}")
    check(all(job[k] == "" or re.fullmatch(r"\d{4}-\\d{2}-\\d{2}", job[k]) for k in ("posted_date","closing_date")), f"{label}: dates ISO or empty")
    try: json.loads(job["raw_record"]); ok = True
    except Exception: ok = False
    check(ok and all(job[k] != "" for k in ("title","company","location","salary","description","job_url","apply_url")), f"{label}: raw_record JSON, text fields non-empty")

def run_selftest():
    job = record_to_job("Wise", LIST_RECORD)
    det = detail_fields(parse_detail_page(json.dumps(DETAIL_RECORD)), job)
    check(det["job_id"] == "smartrecruiters:Wise:744000159404203", "job_id")
    check(det["title"] == "Senior Staff Software Engineer", "title")
    check(det["company"] == "Wise", "company")
    check(det["location"] == "Budapest, Hungary", "fullLocation empty part dropped, 2-letter code not used")
    check(det["salary"] == "HUF 2,700,000 - 3,750,000 per month", "salary from compensation")
    check(det["posted_date"] == "2026-11-03", "posted_date releasedDate[:10]")
    check(det["closing_date"] == "", "closing_date empty")
    check(det["job_url"] == "https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer", "job_url postingUrl")
    check(det["apply_url"] == "https://jobs.smartrecruiters.com/Wise/744000159404203-senior-staff-software-engineer?oga=true", "apply_url with ?oga=true")
    contract(det, "smartrecruiters:Wise:", "real record")
    check(loc_from({"location": {"fullLocation": "London, , United Kingdom"}}) == "London, United Kingdom", "messy fullLocation 'London, , United Kingdom'")
    check(loc_from({"location": {}}) == common.UNK, "missing fullLocation -> _unknown_")
    check(loc_from({"location": {"fullLocation": "Budapest, Hungary", "remote": True}}) == "Budapest, Hungary; Remote", "remote appends '; Remote'")
    check(salary_from_comp(None) == common.UNK, "no compensation key -> salary _unknown_")
    check(salary_from_comp({"min": 30000, "max": 35000, "currency": "GBP", "period": "YEARLY"}) == "GBP 30,000 - 35,000 per year", "GBP YEARLY compensation")
    check("Mitigation Platform Squad" in det["description"] and "<p>" not in det["description"], "description from sections, HTML stripped")
    def fake_ok(url, method="GET", payload=None, data=None, delay=0):
        if "offset=0" in url: return json.dumps({"totalFound": 250, "content": [{"id": "A%d" % i, "name": "J%d" % i, "releasedDate": "2026-11-01T00:00:00Z", "location": {"fullLocation": "X"}} for i in range(100)]})
        if "offset=100" in url: return json.dumps({"totalFound": 250, "content": [{"id": "B%d" % i, "name": "J%d" % i, "releasedDate": "2026-11-01T00:00:00Z", "location": {"fullLocation": "X"}} for i in range(100)]})
        if "offset=200" in url: return json.dumps({"totalFound": 250, "content": [{"id": "C%d" % i, "name": "J%d" % i, "releasedDate": "2026-11-01T00:00:00Z", "location": {"fullLocation": "X"}} for i in range(50)]})
        return json.dumps({"description": "<p>d</p>"})
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        jobs, pg, total = scrape_company(fake_ok, "Wise", 0, 0, 0)
    check(len(jobs) == 250 and total == 250, "paging fake: 100+100+50 -> 250 of totalFound 250")
    check("WARNING" not in completeness(250, 250), "no warning when collected == totalFound")
    check("WARNING" in completeness(250, 260), "warning when collected != totalFound")
    calls = [0]
    def fake_blocked(url, method="GET", payload=None, data=None, delay=0):
        calls[0] += 1
        raise Blocked("HTTP 403")
    try:
        scrape_company(fake_blocked, "Wise", 0, 0, 0); check(False, "blocked must raise")
    except Blocked:
        check(calls[0] == 1, "block: fetch called exactly once, no retry")
    try:
        check_response(403, "x"); check(False, "403 must raise")
    except Blocked:
        check(True, "check_response(403) raises Blocked")
    check_response(200, "<html>postings</html>"); check(True, "check_response(200, normal) passes")
    try:
        check_response(200, "<title>Just a moment...</title>"); check(False, "verification must raise")
    except Blocked:
        check(True, "verification page raises Blocked")
    check(UA == "PersonalJobFinder/1.0 (personal use)", "honest User-Agent constant")
    with tempfile.TemporaryDirectory() as td:
        conn = common.init_db(os.path.join(td, "t.sqlite"))
        store(conn, det); store(conn, det)
        check(conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1, "db: same job twice -> 1 row")
        j2 = dict(det); j2["description"] = common.UNK
        store(conn, j2)
        row = conn.execute("SELECT description FROM jobs WHERE job_id=?", (det["job_id"],)).fetchone()
        check(row is not None and row[0] == det["description"], "db: re-run keeps old description")
        csvp = os.path.join(td, "t.csv")
        check(common.export_csv(conn, SITE, csvp) == 1, "db: export_csv 1 row")
        import csv as _csv
        rows = list(_csv.reader(open(csvp, newline="", encoding="utf-8")))
        check(all(k in rows[0] for k in KEYS) and len(rows) == 2, "db: CSV header 12 keys + 1 row")
    print(f"SELFTEST PASSED ({C[0]} checks)", flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
