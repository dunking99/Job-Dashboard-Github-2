#!/usr/bin/env python3
# Workable connector (pack R01): public JSON API per employer slug. Stand-alone file.
import sys, os, io, json, re, time, argparse, contextlib, tempfile
from html import unescape
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common   # provides init_db, save_job, is_known, clean, money, export_csv, UNK, CSV_COLUMNS
import requests
from bs4 import BeautifulSoup

SITE = "workable"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "workable.sqlite")
CSV_FILE = os.path.join(BASE_DIR, "workable_jobs.csv")
UA = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 0.5
TIMEOUT = 30
LIST_URL = "https://apply.workable.com/api/v3/accounts/{slug}/jobs"
DETAIL_URL = "https://apply.workable.com/api/v2/accounts/{slug}/jobs/{code}"
PAGE_URL = "https://apply.workable.com/{slug}/j/{code}/"
KEYS = ["job_id","source","title","company","location","salary","description","posted_date","closing_date","job_url","apply_url","raw_record"]

class Blocked(Exception): pass

def log(m): print(m, flush=True)

def html_to_text(html, unescape_first=True, unescape_after=True):
    if not html: return ""
    if unescape_first: html = unescape(html)
    soup = BeautifulSoup(html, "html.parser")
    for br in soup.find_all("br"): br.replace_with("\n")
    for t in soup.find_all(["p","li","div","ul","ol","h1","h2","h3","h4","tr","section","table"]):
        t.append("\n")
    text = soup.get_text()
    if unescape_after: text = unescape(text)
    return "\n".join(l for l in (re.sub(r"\s+", " ", x).strip() for x in text.splitlines()) if l)

def looks_blocked(body):
    low = (body or "")[:6000].lower()
    return any(m in low for m in ("just a moment","cf-chl","verify you are human","enable javascript and cookies","are you a robot"))

def check_response(status, body):
    if status in (403, 429, 503): raise Blocked(f"HTTP {status} - stopped, no retry")
    if looks_blocked(body): raise Blocked("verification page detected - stopped, no retry")
    if status >= 400: raise RuntimeError(f"HTTP {status}")

_last = [0.0]
def fetch(url, method="GET", payload=None, delay=MIN_DELAY):
    if delay < MIN_DELAY: delay = MIN_DELAY
    w = delay - (time.time() - _last[0])
    if w > 0: time.sleep(w)
    r = requests.request(method, url, headers={"User-Agent": UA}, json=payload, timeout=TIMEOUT)
    _last[0] = time.time()
    if r.status_code == 404: return None
    check_response(r.status_code, r.text)
    return r.text

def parse_list_page(text): return json.loads(text)
def parse_detail_page(text): return json.loads(text)

def place(loc):
    parts = [(loc.get("city") or "").strip(), (loc.get("country") or "").strip()]
    return ", ".join(p for p in parts if p)

def record_to_job(slug, company_name, rec):
    places = [p for p in (place(l) for l in (rec.get("locations") or [])) if p]
    if not places and rec.get("location"):
        p = place(rec["location"])
        if p: places = [p]
    if rec.get("remote"): places.append("Remote")
    code = rec.get("shortcode") or ""
    return {"job_id": f"workable:{slug}:{code}", "source": SITE,
        "title": (rec.get("title") or "").strip() or common.UNK,
        "company": company_name or slug,
        "location": "; ".join(places) if places else common.UNK,
        "salary": common.UNK, "description": common.UNK,
        "posted_date": (rec.get("published") or "")[:10], "closing_date": "",
        "job_url": PAGE_URL.format(slug=slug, code=code),
        "apply_url": PAGE_URL.format(slug=slug, code=code),
        "raw_record": json.dumps(rec, ensure_ascii=False)}

def detail_description(det):
    parts = [html_to_text(det[k]) for k in ("description","requirements","benefits") if det.get(k)]
    return "\n\n".join(p for p in parts if p) or common.UNK

def scrape_slug(fetch_fn, slug, company_name, limit=0, pages=0, delay=MIN_DELAY):
    jobs, body, page_no, total = [], {"query":"","location":[],"department":[],"worktype":[],"remote":[]}, 0, None
    while True:
        text = fetch_fn(LIST_URL.format(slug=slug), method="POST", payload=body, delay=delay)
        if text is None:
            log(f"[{slug}] HTTP 404: slug not on Workable -> 0 jobs")
            return jobs, page_no, None
        data = parse_list_page(text)
        results, total = data.get("results") or [], data.get("total")
        page_no += 1
        new = 0
        for rec in results:
            if limit and len(jobs) >= limit: break
            job = record_to_job(slug, company_name, rec)
            d = fetch_fn(DETAIL_URL.format(slug=slug, code=rec.get("shortcode") or ""), delay=delay)
            if d: job["description"] = detail_description(parse_detail_page(d))
            jobs.append(job); new += 1
            log(f"[{len(jobs)}/{total if total is not None else '?'}] page {page_no}: {job['title'][:70]}")
        log(f"[{len(jobs)}/{total if total is not None else '?'}] page {page_no}: {len(results)} jobs, {new} new")
        if limit and len(jobs) >= limit: break
        if pages and page_no >= pages: break
        token = data.get("nextPage")
        if not token or not results: break
        body["token"] = token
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

def read_companies_file(path):
    out = []
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        if not line or line.startswith("#"): continue
        if "\t" in line: s, n = line.split("\t", 1)
        elif "," in line: s, n = line.split(",", 1)
        else: s, n = line, ""
        out.append((s.strip(), n.strip()))
    return out

def run_demo(entries, args):
    def fake(url, method="GET", payload=None, delay=0):
        if "/api/v3/" in url:
            return json.dumps({"results": [LIST_RECORD, MESSY_RECORD], "total": 2})
        return json.dumps(DETAIL_RECORD)
    log("DEMO mode: fake fetch over pack samples, no internet")
    for slug, name in entries:
        jobs, pg, total = scrape_slug(fake, slug, name or slug, args.limit, args.pages, 0)
        for j in jobs:
            show = dict(j); show["description"] = j["description"][:100] + "..."
            log(json.dumps(show, ensure_ascii=False))
        log(f"demo: collected {len(jobs)} of {total} for {slug}")
    return 0

def main(argv=None):
    ap = argparse.ArgumentParser(description="Workable connector (pack R01)")
    ap.add_argument("--slug", action="append", default=[])
    ap.add_argument("--companies-file")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pages", type=int, default=0)
    ap.add_argument("--delay", type=float, default=MIN_DELAY)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest: return run_selftest()
    if args.delay < MIN_DELAY:
        log(f"--delay {args.delay}s is below the pack minimum {MIN_DELAY}s -> using {MIN_DELAY}s"); args.delay = MIN_DELAY
    entries = [(s, "") for s in args.slug]
    if args.companies_file: entries += read_companies_file(args.companies_file)
    if not entries:
        log("ERROR: no employer given. Use --slug SLUG (repeatable) and/or --companies-file FILE (lines 'slug<TAB>Display Name').")
        return 1
    if args.demo: return run_demo(entries, args)
    conn = common.init_db(DB_FILE)
    all_jobs, new_count, desc_count = [], 0, 0
    try:
        for slug, name in entries:
            jobs, pg, total = scrape_slug(fetch, slug, name or slug, args.limit, args.pages, args.delay)
            for j in jobs:
                if not common.is_known(conn, SITE, j["job_id"]): new_count += 1
                store(conn, j); all_jobs.append(j)
                if j["description"] != common.UNK: desc_count += 1
            log(completeness(len(jobs), total))
            if not args.limit and not args.pages and total is not None and len(jobs) == total:
                seen = {j["job_id"] for j in jobs}
                rows = conn.execute("SELECT job_id FROM jobs WHERE source=?", (SITE,)).fetchall()
                gone = [r[0] for r in rows if r[0].startswith(f"workable:{slug}:") and r[0] not in seen]
                if gone: log(f"[{slug}] {len(gone)} stored jobs no longer in the feed (closed); rows kept, not deleted")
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

# ---- fixtures from pack R01 (used by --demo and --selftest only) ----
LIST_RECORD = {"id": 6037118, "shortcode": "A57043FDA8", "title": "Junior Technical Project Manager - Engine by Starling",
 "remote": False, "location": {"city": "London", "country": "United Kingdom", "countryCode": "GB", "region": "England"},
 "locations": [{"city": "London", "country": "United Kingdom", "countryCode": "GB", "hidden": False, "region": "England"}],
 "state": "published", "isInternal": False, "code": "IC3", "published": "2026-11-03T00:00:00.000Z", "type": "full",
 "language": "en", "department": ["Engine by Starling", "Technology"],
 "accountUid": "e38f5710-8c23-45fa-b817-25db4de2b59a", "approvalStatus": "approved", "workplace": "hybrid"}
MESSY_RECORD = {"id": 6240364, "shortcode": "EB69241DF2", "title": "Red Team Operator (Cyber Resilience)", "remote": False,
 "location": {"city": "London", "country": "United Kingdom", "countryCode": "GB", "region": "England"},
 "locations": [{"city": "London", "country": "United Kingdom", "countryCode": "GB", "hidden": False, "region": "England"},
  {"city": "Manchester", "country": "United Kingdom", "countryCode": "GB", "hidden": False, "region": "England"},
  {"city": "Cardiff", "country": "United Kingdom", "countryCode": "GB", "hidden": False, "region": "Wales"},
  {"city": "Southampton", "country": "United Kingdom", "countryCode": "GB", "hidden": False, "region": "England"},
  {"city": "Dublin", "country": "Ireland", "countryCode": "IE", "hidden": False, "region": "County Dublin"}],
 "state": "published", "isInternal": False, "code": "IC4", "published": "2026-11-02T00:00:00.000Z", "type": "full",
 "language": "en", "department": ["Technology", "Technology Risk & Controls"],
 "accountUid": "e38f5710-8c23-45fa-b817-25db4de2b59a", "approvalStatus": "approved", "workplace": "hybrid"}
DETAIL_RECORD = {"shortcode": "A57043FDA8", "title": "Junior Technical Project Manager - Engine by Starling",
 "description": "<p>At Engine by Starling, we are on a mission to find and work with leading banks all around the world who have the ambition to build rapid growth businesses, on our technology.&nbsp;</p><p>Engine is ...</p>",
 "requirements": "<p><strong>Ideally you will have:</strong></p><ul><li>End-to-end Project or Programme Management experience, ideally within a technology or financial services environment.</li><li>Proven experience wo...</li></ul>",
 "benefits": "<ul><li>33 days holiday (including public holidays, which you can take when it works best for you)</li><li>An extra day's holiday for your birthday</li></ul>"}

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
    j = record_to_job("starling-bank", "Starling Bank", LIST_RECORD)
    check(j["job_id"] == "workable:starling-bank:A57043FDA8", "job_id")
    check(j["title"] == "Junior Technical Project Manager - Engine by Starling", "title")
    check(j["company"] == "Starling Bank", "company from employer list")
    check(j["location"] == "London, United Kingdom", "location")
    check(j["salary"] == common.UNK, "salary _unknown_ (not in API)")
    check(j["posted_date"] == "2026-11-03", "posted_date published[:10]")
    check(j["closing_date"] == "", "closing_date empty (not in API)")
    check(j["job_url"] == "https://apply.workable.com/starling-bank/j/A57043FDA8/" and j["apply_url"] == j["job_url"], "job_url and apply_url")
    contract(j, "workable:starling-bank:", "list record")
    m = record_to_job("starling-bank", "Starling Bank", MESSY_RECORD)
    check(m["location"] == "London, United Kingdom; Manchester, United Kingdom; Cardiff, United Kingdom; Southampton, United Kingdom; Dublin, Ireland", "messy multi-country location joined with '; '")
    check(m["posted_date"] == "2026-11-02", "messy posted_date")
    contract(m, "workable:starling-bank:", "messy record")
    d = detail_description(parse_detail_page(json.dumps(DETAIL_RECORD)))
    check(d.startswith("At Engine by Starling"), "detail description starts with description text")
    check("33 days holiday" in d, "benefits list item kept")
    check("<p>" not in d and "&nbsp;" not in d and "<li>" not in d, "HTML stripped from description")
    check("End-to-end Project" in d, "requirements kept")
    def fake_ok(url, method="GET", payload=None, delay=0):
        if "/api/v3/" in url:
            t = (payload or {}).get("token")
            if not t: return json.dumps({"results": [{"shortcode": "S%07d" % i, "title": "Job %d" % i, "published": "2026-11-01T00:00:00.000Z", "locations": [{"city": "London", "country": "United Kingdom"}]} for i in range(10)], "total": 25, "nextPage": "tok1"})
            if t == "tok1": return json.dumps({"results": [{"shortcode": "T%07d" % i, "title": "Job T%d" % i, "published": "2026-11-01T00:00:00.000Z", "locations": []} for i in range(10)], "total": 25, "nextPage": "tok2"})
            return json.dumps({"results": [{"shortcode": "U%07d" % i, "title": "Job U%d" % i, "published": "2026-11-01T00:00:00.000Z", "locations": []} for i in range(5)], "total": 25})
        return json.dumps({"description": "<p>detail</p>"})
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        jobs, pg, total = scrape_slug(fake_ok, "acme", "Acme", 0, 0, 0)
    check(len(jobs) == 25 and total == 25, "paging fake: pages 10+10+5 -> 25 jobs, total 25")
    check("WARNING" not in completeness(25, 25), "no warning when collected == total")
    check("WARNING" in completeness(25, 30), "warning when collected != total")
    calls = [0]
    def fake_blocked(url, method="GET", payload=None, delay=0):
        calls[0] += 1
        raise Blocked("HTTP 403")
    try:
        scrape_slug(fake_blocked, "acme", "Acme", 0, 0, 0); check(False, "blocked run must raise")
    except Blocked:
        check(calls[0] == 1, "block: fetch called exactly once, no retry")
    try:
        check_response(403, "x"); check(False, "403 must raise")
    except Blocked:
        check(True, "check_response(403) raises Blocked")
    check_response(200, "<html>jobs list</html>"); check(True, "check_response(200, normal page) passes")
    try:
        check_response(200, "<title>Just a moment...</title>"); check(False, "verification must raise")
    except Blocked:
        check(True, "verification page raises Blocked")
    check(UA == "PersonalJobFinder/1.0 (personal use)", "honest User-Agent constant")
    with tempfile.TemporaryDirectory() as td:
        conn = common.init_db(os.path.join(td, "t.sqlite"))
        jd = dict(j); jd["description"] = d
        store(conn, jd); store(conn, jd)
        check(conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1, "db: same job saved twice -> 1 row")
        store(conn, j)
        row = conn.execute("SELECT description FROM jobs WHERE job_id=?", (j["job_id"],)).fetchone()
        check(row is not None and row[0] == d, "db: re-run does not overwrite description with _unknown_")
        csvp = os.path.join(td, "t.csv")
        check(common.export_csv(conn, SITE, csvp) == 1, "db: export_csv writes 1 row")
        import csv as _csv
        rows = list(_csv.reader(open(csvp, newline="", encoding="utf-8")))
        check(all(k in rows[0] for k in KEYS) and len(rows) == 2, "db: CSV header has 12 keys + 1 data row")
    print(f"SELFTEST PASSED ({C[0]} checks)", flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
