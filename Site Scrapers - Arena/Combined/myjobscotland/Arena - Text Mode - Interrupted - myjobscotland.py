#!/usr/bin/env python3
# myjobscotland connector (pack R03): HTML list + JobPosting JSON-LD on job pages. Stand-alone.
import sys, os, io, json, re, time, argparse, contextlib, tempfile
from html import unescape
from pathlib import Path
from urllib.parse import urljoin
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import common
import requests
from bs4 import BeautifulSoup

SITE = "myjobscotland"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_FILE = os.path.join(BASE_DIR, "myjobscotland.sqlite")
CSV_FILE = os.path.join(BASE_DIR, "myjobscotland_jobs.csv")
UA = "PersonalJobFinder/1.0 (personal use)"
MIN_DELAY = 1.0
TIMEOUT = 30
BASE = "https://myjobscotland.gov.uk"
LIST_URL = BASE + "/search-jobs?page={n}"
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

def parse_list_page(html):
    soup = BeautifulSoup(html, "html.parser")
    apply_map = {a["data-job-id"].strip(): a.get("href", "") for a in soup.select("a[data-job-id]")}
    cards = []
    for body in soup.select("div.mjs-card__body"):
        a = body.select_one("h3 a") or body.select_one("a[href*='/jobs/']")
        if not a: continue
        href = a.get("href", "")
        m = re.search(r"-(\d+)\s*$", href)
        jid = m.group(1) if m else ""
        lab = body.select_one("span.label")
        company = re.sub(r"^Published by\s+", "", lab.get_text(" ", strip=True), flags=re.I).strip() if lab else ""
        desc = body.select_one("div.mjs-card__description")
        tags = [s.get_text(" ", strip=True) for s in body.select("div.mjs-card__tags span")]
        dt = body.select_one("div[title]")
        cards.append({"id": jid, "job_url": urljoin(BASE, href), "title": a.get_text(strip=True),
            "company": company, "location": desc.get_text(" ", strip=True) if desc else "",
            "tags": tags, "salary_tag": next((t for t in tags if "£" in t), ""),
            "date_title": dt.get("title", "") if dt else "", "apply_href": apply_map.get(jid, "")})
    return cards

def stated_total(html):
    m = re.search(r"Showing\s+([\d,]+)\s*-\s*([\d,]+)\s*of\s*([\d,]+)", html)
    return int(m.group(3).replace(",", "")) if m else None

def parse_ddmmyyyy(s):
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s.strip())
    return f"{int(m.group(3)):04d}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else ""

def parse_date_title(t):
    parts = [p for p in re.split(r"\s+-\\s+", (t or "").strip()) if p]
    if len(parts) >= 2: return parse_ddmmyyyy(parts[0]), parse_ddmmyyyy(parts[1])
    if parts: return parse_ddmmyyyy(parts[0]), ""
    return "", ""

def card_to_job(card):
    posted, closing = parse_date_title(card.get("date_title", ""))
    sal = re.sub(r"\.00\b", "", card.get("salary_tag", "")).strip()
    return {"job_id": f"myjobscotland:{card['id']}", "source": SITE,
        "title": card["title"] or common.UNK, "company": card["company"] or common.UNK,
        "location": card["location"] or common.UNK, "salary": sal or common.UNK,
        "description": common.UNK, "posted_date": posted, "closing_date": closing,
        "job_url": card["job_url"],
        "apply_url": urljoin(BASE, card["apply_href"]) if card.get("apply_href") else common.UNK,
        "raw_record": json.dumps(card, ensure_ascii=False)}

def parse_job_page(html):
    soup = BeautifulSoup(html, "html.parser")
    for s in soup.find_all("script", type="application/ld+json"):
        try: data = json.loads(s.string or s.get_text())
        except Exception: continue
        for d in (data if isinstance(data, list) else [data]):
            if isinstance(d, dict) and d.get("@type") == "JobPosting": return d
    return {}

def salary_from_ld(data):
    v = (data.get("baseSalary") or {}).get("value") or {}
    lo = v.get("minValue", v.get("value")); hi = v.get("maxValue", v.get("value"))
    try: return common.money(int(round(float(lo))), int(round(float(hi))))
    except (TypeError, ValueError): return ""

def apply_job_page(data, job):
    job = dict(job)
    if data.get("title"): job["title"] = str(data["title"]).strip()
    org = data.get("hiringOrganization") or {}
    if isinstance(org, dict) and org.get("name"): job["company"] = str(org["name"]).strip()
    s = salary_from_ld(data)
    if s: job["salary"] = s
    if data.get("datePosted"): job["posted_date"] = str(data["datePosted"])[:10]
    if data.get("validThrough"): job["closing_date"] = str(data["validThrough"])[:10]
    if data.get("description"): job["description"] = html_to_text(str(data["description"])) or common.UNK
    return job

def scrape(fetch_fn, limit=0, pages=0, delay=MIN_DELAY):
    jobs, seen, n, total, pages_read = [], set(), 0, None, 0
    while True:
        text = fetch_fn(LIST_URL.format(n=n), delay=delay)
        if text is None: break
        cards = parse_list_page(text)
        t = stated_total(text)
        if t: total = t
        if not cards:
            log(f"[page {n}] no job cards -> stop")
            break
        pages_read += 1; n += 1
        new = 0
        for c in cards:
            if limit and len(jobs) >= limit: break
            if c["id"] in seen: continue
            seen.add(c["id"])
            job = card_to_job(c)
            d = fetch_fn(job["job_url"], delay=delay)
            if d: job = apply_job_page(parse_job_page(d), job)
            jobs.append(job); new += 1
            log(f"[{len(jobs)}/{total or '?'}] page {n-1}: {job['title'][:70]}")
        log(f"[{len(jobs)}/{total or '?'}] page {n-1}: {len(cards)} cards, {new} new")
        if limit and len(jobs) >= limit: break
        if pages and pages_read >= pages: break
    return jobs, pages_read, total

def completeness(collected, total):
    if total is None: return f"collected {collected} jobs (no stated total found)"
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
        if "search-jobs" in url: return LIST_PAGE_HTML
        return JOB_PAGE_HTML
    log("DEMO mode: fake fetch over pack samples, no internet")
    jobs, pr, total = scrape(fake, args.limit, args.pages, 0)
    for j in jobs:
        show = dict(j); show["description"] = j["description"][:100] + "..."
        log(json.dumps(show, ensure_ascii=False))
    log(f"demo: collected {len(jobs)} of {total}, pages read {pr}")
    return 0

def main(argv=None):
    ap = argparse.ArgumentParser(description="myjobscotland connector (pack R03)")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--pages", type=int, default=0)
    ap.add_argument("--delay", type=float, default=MIN_DELAY)
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest: return run_selftest()
    if args.delay < MIN_DELAY:
        log(f"--delay {args.delay}s below pack minimum {MIN_DELAY}s -> using {MIN_DELAY}s"); args.delay = MIN_DELAY
    if args.demo: return run_demo(args)
    conn = common.init_db(DB_FILE)
    try:
        jobs, pages_read, total = scrape(fetch, args.limit, args.pages, args.delay)
        new_count = desc_count = 0
        for j in jobs:
            if not common.is_known(conn, SITE, j["job_id"]): new_count += 1
            store(conn, j)
            if j["description"] != common.UNK: desc_count += 1
        full = not args.limit and not args.pages
        log(completeness(len(jobs), total) if full else f"collected {len(jobs)} jobs (limited run), pages read {pages_read}")
        if full and total is not None and len(jobs) == total:
            seen = {j["job_id"] for j in jobs}
            rows = conn.execute("SELECT job_id FROM jobs WHERE source=?", (SITE,)).fetchall()
            gone = [r[0] for r in rows if r[0] not in seen]
            if gone: log(f"{len(gone)} stored jobs no longer in the list (closed); rows kept")
    except Blocked as e:
        log(f"STOPPED (block/quota, exit 2): {e}")
        n = common.export_csv(conn, SITE, CSV_FILE); log(f"CSV written after stop: {CSV_FILE} ({n} rows)")
        return 2
    except Exception as e:
        log(f"ERROR (exit 1): {e}")
        n = common.export_csv(conn, SITE, CSV_FILE); log(f"CSV written after error: {CSV_FILE} ({n} rows)")
        return 1
    log(f"SUMMARY: collected {len(jobs)} jobs, {new_count} new, {desc_count} with descriptions, pages read {pages_read}")
    n = common.export_csv(conn, SITE, CSV_FILE)
    log(f"CSV: {CSV_FILE} ({n} rows)")
    return 0

LIST_PAGE_HTML = """
<div>Showing 1 - 25 of 2092</div>
<div class="mjs-card">
 <div class="mjs-card__body">
  <div title="27/10/2026 - 10/11/2026" data-source="cornerstone" class="mjs-card__tag mjs-card__tags">Promoted</div>
  <h3 class="mjs-card__title mjs-card__title--medium no-margin"><a href="https://myjobscotland.gov.uk/councils/renfrewshire-council/jobs/registered-manager-permanentfull-time-494353">Registered Manager (Permanent)(Full Time)</a></h3>
  <span class="label">Published by Renfrewshire Council</span>
  <div class="mjs-card__description"><p>Mile End Centre, Paisley</p></div>
  <div class="mjs-card__tags"><span class="mjs-tag mjs-tag__secondary">Full Time</span><span class="mjs-tag mjs-tag__secondary">Permanent</span><span class="mjs-tag mjs-tag__secondary">£51,647.00 - £54,786.00</span><span class="mjs-tag mjs-tag__secondary">Closing on 10/11/2026</span></div>
 </div>
 <a href="/apply?jobId=PXOFK026203F3VBQB798M8MZY-657628" class="js-apply" data-job-id="494353">Apply</a>
 <span data-date="2026-10-27T00:00:00" class="job-date-added label" title="27/10/2026">Added 1 week ago</span>
</div>"""
JOB_PAGE_HTML = """<html><head><script type="application/ld+json">
{"@type":"JobPosting","title":"Registered Manager (Permanent)(Full Time)","datePosted":"2026-10-27T00:00:00","validThrough":"2026-11-10T23:59:59","employmentType":["FULL_TIME"],"baseSalary":{"value":{"minValue":"51647.00","maxValue":"54786.00","unitText":"YEAR"}},"hiringOrganization":{"name":"Renfrewshire Council"},"jobLocation":{"address":{"addressCountry":"GB"}},"description":"Advert  Registered Manager - Telecare &amp; Community Alarms   Previous applicants need not apply.   Lead the Future of Tech..."}
</script></head><body>job page</body></html>"""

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

def card_html(jid, title, salary=True):
    sal = '<span class="mjs-tag mjs-tag__secondary">£40,000.00 - £45,000.00</span>' if salary else ""
    return f"""<div class="mjs-card"><div class="mjs-card__body">
    <div title="01/11/2026 - 20/11/2026" class="mjs-card__tag">Promoted</div>
    <h3><a href="https://myjobscotland.gov.uk/councils/x/jobs/t-{jid}">{title}</a></h3>
    <span class="label">Published by X Council</span>
    <div class="mjs-card__description"><p>Somewhere</p></div>
    <div class="mjs-card__tags"><span>Full Time</span>{sal}</div></div>
    <a href="/apply?jobId=ABC-{jid}" data-job-id="{jid}">Apply</a></div>"""

def run_selftest():
    cards = parse_list_page(LIST_PAGE_HTML)
    check(len(cards) == 1 and cards[0]["id"] == "494353", "card id from link tail")
    c = cards[0]
    check(c["title"] == "Registered Manager (Permanent)(Full Time)", "card title")
    check(c["company"] == "Renfrewshire Council", "company from 'Published by'")
    check(c["location"] == "Mile End Centre, Paisley", "location from card description")
    check(c["salary_tag"] == "£51,647.00 - £54,786.00", "salary tag text")
    job = card_to_job(c)
    check(job["salary"] == "£51,647 - £54,786", "card salary .00 stripped")
    check(parse_date_title(c["date_title"]) == ("2026-10-27", "2026-11-10"), "dd/mm/yyyy card title -> ISO pair")
    check(job["apply_url"] == "https://myjobscotland.gov.uk/apply?jobId=PXOFK026203F3VBQB798M8MZY-657628", "apply_url from data-job-id link")
    check(stated_total(LIST_PAGE_HTML) == 2092, "stated total 2092")
    full = apply_job_page(parse_job_page(JOB_PAGE_HTML), job)
    check(full["job_id"] == "myjobscotland:494353" and full["job_url"] == "https://myjobscotland.gov.uk/councils/renfrewshire-council/jobs/registered-manager-permanentfull-time-494353", "job_id and job_url")
    check(full["company"] == "Renfrewshire Council", "company from JSON-LD")
    check(full["salary"] == "£51,647 - £54,786", "salary from baseSalary min/max")
    check(full["posted_date"] == "2026-10-27", "posted_date datePosted[:10]")
    check(full["closing_date"] == "2026-11-10", "closing_date validThrough[:10]")
    check(full["location"] == "Mile End Centre, Paisley", "location kept from card (JSON-LD has only country)")
    check("Registered Manager - Telecare & Community Alarms" in full["description"] and "<" not in full["description"], "description stripped")
    contract(full, "myjobscotland:", "job 494353")
    nosal = card_to_job(parse_list_page(card_html("777", "No Salary Job", salary=False))[0])
    check(nosal["salary"] == common.UNK, "card with no salary tag -> _unknown_")
    def fake(url, method="GET", payload=None, data=None, delay=0):
        if "page=0" in url: return "<div>Showing 1 - 25 of 4</div>" + card_html("9001", "A") + card_html("9002", "B")
        if "page=1" in url: return "<div>Showing 26 - 50 of 4</div>" + card_html("9003", "C") + card_html("9004", "D")
        if "page=2" in url: return "<div>Showing 51 - 75 of 4</div>"
        return JOB_PAGE_HTML
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        jobs, pr, total = scrape(fake, 0, 0, 0)
    check(len(jobs) == 4 and total == 4 and pr == 2, "paging fake: stops at empty page, 4 of 4")
    check("WARNING" not in completeness(4, 4), "no warning when equal")
    check("WARNING" in completeness(4, 5), "warning when differs")
    calls = [0]
    def fake_blocked(url, method="GET", payload=None, data=None, delay=0):
        calls[0] += 1
        raise Blocked("HTTP 503")
    try:
        scrape(fake_blocked, 0, 0, 0); check(False, "blocked must raise")
    except Blocked:
        check(calls[0] == 1, "block: exactly one fetch call, no retry")
    try:
        check_response(403, "x"); check(False, "403 must raise")
    except Blocked:
        check(True, "check_response(403) raises Blocked")
    check_response(200, "<html>ok</html>"); check(True, "check_response(200, normal) passes")
    try:
        check_response(200, "Just a moment..."); check(False, "verification must raise")
    except Blocked:
        check(True, "verification page raises Blocked")
    check(UA == "PersonalJobFinder/1.0 (personal use)", "honest User-Agent constant")
    with tempfile.TemporaryDirectory() as td:
        conn = common.init_db(os.path.join(td, "t.sqlite"))
        store(conn, full); store(conn, full)
        check(conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 1, "db: same job twice -> 1 row")
        j2 = dict(full); j2["description"] = common.UNK
        store(conn, j2)
        row = conn.execute("SELECT description FROM jobs WHERE job_id=?", (full["job_id"],)).fetchone()
        check(row is not None and row[0] == full["description"], "db: re-run keeps old description")
        csvp = os.path.join(td, "t.csv")
        check(common.export_csv(conn, SITE, csvp) == 1, "db: export_csv 1 row")
        import csv as _csv
        rows = list(_csv.reader(open(csvp, newline="", encoding="utf-8")))
        check(all(k in rows[0] for k in KEYS) and len(rows) == 2, "db: CSV header 12 keys + 1 row")
    print(f"SELFTEST PASSED ({C[0]} checks)", flush=True)
    return 0

if __name__ == "__main__":
    sys.exit(main())
