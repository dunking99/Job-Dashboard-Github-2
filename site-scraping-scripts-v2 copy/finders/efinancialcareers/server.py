"""Job Finder for eFinancialCareers: the same local web app as ../finder_prospects (copied from it 24 Nov), showing the
eFinancialCareers jobs.

Run:  python server.py        (then open http://127.0.0.1:7511)
The page needs nothing installed (Python's standard library only) and reads efinancialcareers/efinancialcareers.sqlite
read-only. The "Update jobs" button runs efinancialcareers/efinancialcareers_full.py (a copy of efinancialcareers.py, which
is unchanged), which needs the `requests` package (in venv-mac / venv).

Differences from the other finders (all here, in this one file):
  - the site is worldwide: the page starts on United Kingdom only (Country filter; one click for every country);
  - extra filters: Country, Job type, Work arrangement; Seniority takes the "Type of job" place;
  - descriptions are NOT kept in memory (70,000 jobs, 340 MB of text): a job's text is read from the database when you
    open it, and "Search descriptions too" loads them once, the first time it is ticked;
  - taken down = last seen (job_seen table) before the start of the last completed full run; the site's
    2050-01-01 closing date means "no closing date" and is shown that way.
"""
import json
import os
import random
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent                                   # site-scraping-scripts
STATIC = HERE / "static"
sys.path.insert(0, str(ROOT))
import live_reload
UNK = "_unknown_"
RATE_SIZE = 50

# =============================================================== SITE: eFinancialCareers
LABEL = "eFinancialCareers"
SOURCE = "efinancialcareers"
PORT = int(os.environ.get("FINDER_PORT", "7511"))
SITE_DIR = ROOT / "efinancialcareers"
DB_PATH = Path(os.environ.get("EFC_DB") or SITE_DIR / "efinancialcareers.sqlite")
USER_DB = Path(os.environ.get("FINDER_USER_DB") or ROOT.parent / "user_data" / "user_efinancialcareers.sqlite")   # your ratings, kept apart from the other finders'
SCRAPER = SITE_DIR / "efinancialcareers_full.py"   # copy of efinancialcareers.py; the only change is the EFC_DB test hook
NEEDS_CHROME = False
DEFAULT_RATE_TYPES = ["Intern / Graduate", "Junior", "Analyst"]
TOTAL_RE = r"== All jobs: the site reports (\d+)"          # printed by a --scope all run
COUNTS_RE = r"Summary: (\d+) new, (\d+) refreshed"
DEFAULT_COUNTRY = "United Kingdom"                         # the page starts on this country; one click shows every country
NO_DEADLINE = "2050-01-01"                                 # the site's stand-in for "no closing date" (57,408 jobs on 6 Nov)
LEVELS = {"INTERN_GRADUATE": "Intern / Graduate", "JUNIOR": "Junior", "ANALYST": "Analyst"}   # the scraper's --levels
SENIORITY = {"Intern/Graduate": "Intern / Graduate", "Junior": "Junior", "Analyst": "Analyst",
             "ASSOCIATE_MID_LEVEL": "Associate / Mid-level", "AVP_SENIOR": "AVP / Senior", "VP_PRINCIPAL": "VP / Principal",
             "SVP_HEAD_OF": "SVP / Head of", "DIRECTOR": "Director", "MANAGING_DIRECTOR": "Managing Director", "C_SUITE": "C-suite"}
NOT_RECORDED = "Level not recorded"   # the full run only tags a level where it had to cut the list by level (never one of the first three)
FACET_ORDER = {"types": list(SENIORITY.values()) + [NOT_RECORDED]}   # Seniority in the site's own order, graduate levels first
SECTOR_NAMES = {"ACCOUNTING_FINANCE": "Accounting & finance", "COMPLIANCE_LEGAL": "Compliance & legal", "SALES_MARKETING": "Sales & marketing",
                "PRIVATE_BANKING_WEALTH_MANAGEMENT": "Private banking & wealth management", "HR_RECRUITMENT": "HR & recruitment",
                "INVESTMENT_BANKING_M_A": "Investment banking / M&A", "GRADUATES_INTERNSHIPS": "Graduates & internships",
                "PRIVATE_EQUITY_VENTURE_CAPITAL": "Private equity & venture capital", "INVESTOR_RELATIONS_PR": "Investor relations & PR",
                "DEBT_FIXED_INCOME": "Debt & fixed income", "FX_MONEY_MARKETS": "FX & money markets", "FINTECH": "Fintech"}


def pretty(code):
    """INFORMATION_TECHNOLOGY -> Information technology (the site sends codes, not names)"""
    if code in SECTOR_NAMES:
        return SECTOR_NAMES[code]
    words = code.replace("M_A", "M&A").replace("_", " ").lower().replace("m&a", "M&A")
    return words[:1].upper() + words[1:]


def site_extras(con):
    """Read once per load: the site's tags (job_tags) and when each job was first/last seen (job_seen)."""
    tags = {}
    for jid, kind, value in con.execute("select job_id, kind, value from job_tags"):
        tags.setdefault((jid, kind), []).append(value)
    seen = {jid: (f or "", l or "") for jid, f, l in con.execute("select job_id, first_seen, last_seen from job_seen")}
    fr = full_run()
    return {"tags": tags, "seen": seen, "cutoff": fr.get("started") or fr.get("date") or ""}


def row_to_job(r, ex):
    """One database row -> what the page shows. Everything but the description comes from job_tags / job_seen."""
    jid = str(r["job_id"])
    t = lambda kind: ex["tags"].get((jid, kind)) or []
    country = (t("country") or [""])[0]
    location = clean(r["location"])
    loc = location[:-len(", " + country)] if country and location.endswith(", " + country) else location
    levels = [SENIORITY.get(v, v) for v in t("seniority")] or [NOT_RECORDED]
    subs = sorted({pretty(s.split("/")[0]) + (" / " + pretty(s.split("/")[1]) if "/" in s and s.split("/")[1] != "OTHER" else "") for s in t("sector")})
    first, last = ex["seen"].get(jid, ("", ""))
    cut = ex["cutoff"]
    gone = bool(cut) and bool(last) and (last < cut if "T" in cut else last[:10] < cut)
    closing = clean(r["closing_date"])[:10]
    return {
        "location": location,
        "loc": loc,
        "country": country,
        "jobtype": (t("job_type") or [""])[0],
        "work": (t("work_arrangement") or ["Not given"])[0],
        "types": sorted(set(levels), key=FACET_ORDER["types"].index if all(l in FACET_ORDER["types"] for l in levels) else str),
        "sectors": sorted({pretty(s.split("/")[0]) for s in t("sector")}),
        "subsectors": subs,
        "contract": ", ".join(t("employment_type") + t("job_type")),
        "commences": "",
        "closing": "" if closing == NO_DEADLINE else closing,
        "deadline_text": "No closing date given" if closing == NO_DEADLINE else "",
        "first_seen": first[:10], "last_seen": last[:10],
        "gone": gone,
        "gone_note": "Not in eFinancialCareers' list at the last full update: probably taken down." if gone else "",
    }


EST = {"graduate": "about 3 minutes (about 8,500 jobs; measured 6 Nov)",
       "all": "about 14 minutes (about 70,000 jobs; measured 6 Nov: first job saved 14:17:39, last 14:31:24)"}


def update_form():
    """The options the Update panel offers (sent to the page)."""
    have = {}
    for j in JOBS:
        for t in j["types"]:
            if t in LEVELS.values():
                have[t] = have.get(t, 0) + 1
    return {"types": [{"name": n, "have": have.get(n, 0)} for n in LEVELS.values()], "estimates": EST,
            "db_mb": round(DB_PATH.stat().st_size / 1e6) if DB_PATH.exists() else 0,
            "free_mb": round(shutil.disk_usage(DB_PATH.parent).free / 1e6) if DB_PATH.parent.exists() else 0}


def build_command(o):
    """Page options -> the efinancialcareers_full.py command line. Ticked levels go to --levels (nothing ticked = all three)."""
    cmd = [sys.executable, "-X", "utf8", "-u", str(SCRAPER), "--scope", o["scope"], "--delay", str(o["delay"])]
    codes = [k for k, v in LEVELS.items() if v in o["types"]]
    if codes and len(codes) < len(LEVELS):
        cmd += ["--levels", *codes]
    if o["pages"]:
        cmd += ["--pages", str(o["pages"])]
    if o["limit"]:
        cmd += ["--limit", str(o["limit"])]
    if o["preview"]:
        cmd.append("--preview")
    return cmd


def parse_options(body, num):
    valid = set(LEVELS.values())
    return {"types": [t for t in (body.get("types") or []) if t in valid],
            "scope": "all" if body.get("scope") == "all" else "graduate",
            "pages": num("pages", 0, 0, 100),
            "limit": num("limit", 0, 0, 100000),
            "delay": max(2.0, min(30.0, float(body.get("delay") or 2))),   # the scraper never goes below 2 s
            "preview": bool(body.get("preview", False)),
            "mode": "new",
            "backup": bool(body.get("backup", False))}


def is_full(o):
    """A full run: every job (scope all), all three graduate levels, no page or job limit, really saved."""
    return o["scope"] == "all" and (not o["types"] or len(o["types"]) == len(LEVELS)) and not o["pages"] and not o["limit"] and not o["preview"]
# =============================================================== end of SITE
FULL_RUN = DB_PATH.parent / "last_full_run.json"   # written after a completed full run: the date and the site's own count


def full_run():
    try:
        return json.loads(FULL_RUN.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def clean(v):
    v = (v or "").strip()
    return "" if v == UNK else v


def load_jobs():
    live_reload.mark_db(DB_PATH)
    if not DB_PATH.exists():
        print(f"  missing: {DB_PATH}")
        return []
    con = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        cols = {r[1] for r in con.execute("pragma table_info(jobs)")}
        seen = ", first_seen, last_seen" if {"first_seen", "last_seen"} <= cols else ", null as first_seen, null as last_seen"
        rows = con.execute("select job_id, title, company, location, salary, posted_date, closing_date, job_url, apply_url, "
                           "case when description is null or trim(description) in ('', ?) then 0 else 1 end as has_desc"
                           f"{seen} from jobs where source = ?", (UNK, SOURCE)).fetchall()
        ex = site_extras(con)
    finally:
        con.close()
    jobs = []
    for r in rows:
        j = {"id": f"{LABEL}|{r['job_id']}", "site": LABEL, "title": clean(r["title"]), "company": clean(r["company"]),
             "salary": clean(r["salary"]), "posted": clean(r["posted_date"])[:10], "closing": clean(r["closing_date"])[:10],
             "url": clean(r["job_url"]), "apply_url": clean(r["apply_url"]), "has_desc": bool(r["has_desc"]),
             "first_seen": (r["first_seen"] or "")[:10], "last_seen": (r["last_seen"] or "")[:10], "logo_key": ""}
        j.update(row_to_job(r, ex))
        if j["apply_url"] == j["url"]:
            j["apply_url"] = ""   # the "Apply" button would only repeat the "View" one
        j["type"] = j["types"][0] if j["types"] else ""
        j["sector"] = j["sectors"][0] if j["sectors"] else ""
        j["_search"] = " ".join([j["title"], j["company"], j["location"], " ".join(j["subsectors"]), " ".join(j["types"])]).lower()
        j["_sort_date"] = j["posted"] or j["first_seen"]
        jobs.append(j)
    return jobs


def description(j):
    """the job's full text, read from the database when it is opened (not kept in memory)"""
    con = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    try:
        row = con.execute("select description from jobs where source = ? and job_id = ?", (SOURCE, j["id"].split("|", 1)[1])).fetchone()
    finally:
        con.close()
    return clean(row[0]) if row else ""


DESC = {}            # job id -> lower-case description; filled the first time "Search descriptions too" is used
DESC_LOCK = threading.Lock()


def desc_index():
    with DESC_LOCK:
        if not DESC and JOBS:
            con = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
            try:
                for jid, d in con.execute("select job_id, description from jobs where source = ?", (SOURCE,)):
                    DESC[f"{LABEL}|{jid}"] = clean(d).lower()
            finally:
                con.close()
    return DESC


JOBS = load_jobs()
BY_ID = {j["id"]: j for j in JOBS}
TODAY = date.today().isoformat()


def reload_jobs():
    """Re-read the sqlite file (after an update) without restarting the server."""
    global JOBS, BY_ID, TODAY
    jobs = load_jobs()
    JOBS, BY_ID, TODAY = jobs, {j["id"]: j for j in jobs}, date.today().isoformat()
    _rate_cache.clear()
    DESC.clear()


STARTED = str(time.time())


def version():
    """changes when the server restarts or any page file changes; the page polls this and reloads itself"""
    m = max([f.stat().st_mtime for f in STATIC.rglob("*") if f.is_file() and f.suffix in (".html", ".css", ".js")] or [0])
    return STARTED + "-" + str(m)


def user_db():
    USER_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(USER_DB)
    con.execute("create table if not exists ratings (id text primary key, label text not null, rated_at text not null)")
    con.execute("create table if not exists settings (key text primary key, value text not null)")
    return con


def get_rate_types():
    con = user_db()
    row = con.execute("select value from settings where key='rate_types'").fetchone()
    con.close()
    return json.loads(row[0]) if row else list(DEFAULT_RATE_TYPES)


def save_rate_types(types):
    con = user_db()
    con.execute("insert or replace into settings values ('rate_types', ?)", (json.dumps(sorted(types)),))
    con.commit(); con.close()


_rate_cache = {}


def is_open(j):
    """Open = not taken down (see the SITE block) and the closing date, if any, is today or later."""
    return not j["gone"] and not (j["closing"] and j["closing"] < TODAY)


def has_any(values, chosen):
    return not chosen or any(v in chosen for v in values)


def build_rating_set(types):
    """Up to 50 open jobs of the chosen types, spread over the sectors (round robin, one per company+title).
    Uses no opinion about what is 'good'. The same types always give the same 50, so the list does not shuffle on reload."""
    key = tuple(sorted(types))
    if key in _rate_cache:
        return _rate_cache[key]
    rnd = random.Random(2026)
    by, seen = {}, set()
    for j in JOBS:
        if not any(t in types for t in j["types"]) or not is_open(j):
            continue
        k = (j["company"].lower(), j["title"].lower())
        if k in seen:
            continue
        seen.add(k)
        by.setdefault(j["sector"] or "(none)", []).append(j)
    for v in by.values():
        rnd.shuffle(v)
    groups = sorted(k for k, v in by.items() if len(v) >= 5) or sorted(by)
    rnd.shuffle(groups)
    picked, i = [], 0
    while len(picked) < RATE_SIZE and groups and any(by[k] for k in groups):
        k = groups[i % len(groups)]; i += 1
        if by[k]:
            picked.append(by[k].pop())
    rnd.shuffle(picked)
    _rate_cache[key] = [j["id"] for j in picked]
    return _rate_cache[key]


def load_ratings():
    con = user_db()
    ratings = dict(con.execute("select id, label from ratings").fetchall())
    con.close()
    return ratings


RATINGS = load_ratings()


def set_rating(jid, label):
    con = user_db()
    if label in ("love", "okay", "no"):
        con.execute("insert or replace into ratings values (?,?,datetime('now'))", (jid, label)); RATINGS[jid] = label
    else:
        con.execute("delete from ratings where id=?", (jid,)); RATINGS.pop(jid, None)
    con.commit(); con.close()


def summary(j):
    return {k: j[k] for k in (
        "id", "site", "title", "company", "location", "salary", "posted", "closing", "deadline_text",
        "sector", "sectors", "type", "types", "first_seen", "country", "jobtype", "work")} | {"has_desc": j["has_desc"], "logo": "",
                                                               "rating": RATINGS.get(j["id"], ""), "gone": j["gone"]}


# page filter name -> (query parameter, job field, a job can have several values)
FACETS = {"sectors": ("sector", "sectors", True), "types": ("type", "types", True), "locations": ("location", "loc", False),
          "countries": ("country", "country", False), "jobtypes": ("jobtype", "jobtype", False), "works": ("work", "work", False)}


def counts(rows, key):
    out = {}
    for j in rows:
        v = j[key]
        if v:
            out[v] = out.get(v, 0) + 1
    return sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))


def counts_list(rows, key):
    """like counts(), but a job with two values (two types, two sectors) counts once under each"""
    out = {}
    for j in rows:
        for t in j[key]:
            out[t] = out.get(t, 0) + 1
    return sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))


def sort_key(sort):
    if sort == "closing":   # soonest first, unknown last
        return lambda j: (not j["closing"], j["closing"] or "9999")
    if sort == "company":
        return lambda j: (j["company"].lower() or "~", j["title"].lower())
    if sort == "title":
        return lambda j: j["title"].lower()
    return None  # newest, handled below


def query(params):
    g = lambda k, d="": (params.get(k) or [d])[0]
    q = g("q").strip().lower()
    in_desc = g("desc") == "1"
    sites = set(params.get("site", []))
    hide_closed = g("hide_closed", "1") == "1"
    sort = g("sort", "newest")
    offset = int(g("offset", "0") or 0)
    limit = min(int(g("limit", "80") or 80), 200)

    dx = desc_index() if in_desc and q else {}

    def base(j):
        if sites and j["site"] not in sites:
            return False
        if hide_closed and not is_open(j):
            return False
        if q:
            words = q.split()
            hay = j["_search"] + (" " + dx.get(j["id"], "") if in_desc else "")
            if not all(w in hay for w in words):
                return False
        return True

    if g("rate") == "1":   # rating mode: a saved-order sample of the chosen job types, ignoring all other filters
        if params.get("rt"):                      # the page sends rt=1 plus one rtype per ticked type
            chosen = set(params.get("rtype", []))
            save_rate_types(chosen)
        else:
            chosen = set(get_rate_types())
        rows = [BY_ID[i] for i in build_rating_set(chosen) if i in BY_ID]
        open_jobs = [j for j in JOBS if is_open(j)]
        return {"total": len(rows), "all": len(JOBS), "closed_hidden": 0, "jobs": [summary(j) for j in rows],
                **{k: [] for k in FACETS}, "sites": counts(JOBS, "site"), "today": TODAY, "default_country": DEFAULT_COUNTRY,
                "rate": {"done": sum(1 for j in rows if j["id"] in RATINGS), "size": len(rows),
                         "love": sum(1 for j in rows if RATINGS.get(j["id"]) == "love"),
                         "okay": sum(1 for j in rows if RATINGS.get(j["id"]) == "okay"),
                         "no": sum(1 for j in rows if RATINGS.get(j["id"]) == "no"),
                         "types": counts_list(open_jobs, "types"), "selected": sorted(chosen)}}

    pool = [j for j in JOBS if base(j)]
    chosen = {name: set(params.get(param, [])) for name, (param, _, _) in FACETS.items()}

    def keep(j, skip=None):
        for name, (_, field, many) in FACETS.items():
            if name != skip and chosen[name] and not (has_any(j[field], chosen[name]) if many else j[field] in chosen[name]):
                return False
        return True

    rows = [j for j in pool if keep(j)]
    # facet counts: each facet ignores its own selection so you can see what ticking adds
    facet_counts = {}
    for name, (_, field, many) in FACETS.items():
        sub = [j for j in pool if keep(j, name)]
        c = counts_list(sub, field) if many else counts(sub, field)
        if name in FACET_ORDER:
            order = FACET_ORDER[name]
            c.sort(key=lambda kv: (order.index(kv[0]) if kv[0] in order else len(order), kv[0]))
        facet_counts[name] = c

    if sort == "newest":   # posted date; a site with none (TARGETjobs) uses the day we first saw the job
        rows.sort(key=lambda j: j["_sort_date"], reverse=True)
        rows.sort(key=lambda j: not j["_sort_date"])  # stable: unknown dates last
    else:
        rows.sort(key=sort_key(sort))

    closed_hidden = sum(1 for j in JOBS if not is_open(j)) if hide_closed else 0
    return {
        "total": len(rows),
        "all": len(JOBS),
        "closed_hidden": closed_hidden,
        "jobs": [summary(j) for j in rows[offset:offset + limit]],
        **facet_counts,
        "sites": counts(JOBS, "site"),
        "default_country": DEFAULT_COUNTRY,
        "today": TODAY,
    }


# ---------- updating from the page: runs the site's own scraper and shows its output ----------
BACKUPS = DB_PATH.parent / "backups"
SCRAPE_LOG = DB_PATH.parent / "last_scrape_from_finder.log"
CDP_PORT = 9223
SC = {"running": False, "stopping": False, "step": "", "log": [], "progress": "", "new": 0, "refreshed": 0, "started": None,
      "finished": None, "result": "", "proc": None, "options": {}, "site_total": None}
SC_LOCK = threading.Lock()


def scrape_log(line):
    line = line.rstrip()
    with SC_LOCK:
        SC["log"].append(line)   # never trimmed during a run, so the page can show every line
        if "[new]" in line:
            SC["new"] += 1
        elif "[refreshed]" in line:
            SC["refreshed"] += 1
        m = re.search(r"\[\s*(\d+)/(\d+)\]", line)
        if m:
            SC["progress"] = f"{m.group(1)} of {m.group(2)}"
        m = re.search(TOTAL_RE, line)
        if m:
            SC["site_total"] = int(m.group(1))
        m = COUNTS_RE and re.search(COUNTS_RE, line)
        if m:
            SC["new"], SC["refreshed"] = int(m.group(1)), int(m.group(2))
    try:
        with open(SCRAPE_LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def chrome_up():
    try:
        socket.create_connection(("127.0.0.1", CDP_PORT), timeout=1).close()
        return True
    except OSError:
        return False


def launch_chrome():
    """Open the Chrome the scraper attaches to (its own profile): .bat on Windows, .command on Mac/Linux."""
    if sys.platform == "win32":
        subprocess.Popen(["cmd", "/c", "start", "", str(SITE_DIR / "open_chrome.bat")], cwd=str(SITE_DIR))
    else:
        subprocess.Popen(["/bin/bash", str(SITE_DIR / "open_chrome.command")], cwd=str(SITE_DIR),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)


def chrome_connectable():
    """True if Playwright can really attach to the Chrome on the port (the port being open is not enough)."""
    code = ("from playwright.sync_api import sync_playwright\n"
            "with sync_playwright() as p:\n"
            f"    b = p.chromium.connect_over_cdp('http://127.0.0.1:{CDP_PORT}', timeout=10000)\n"
            "    assert b.contexts\n")
    try:
        return subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, timeout=30).returncode == 0
    except (subprocess.TimeoutExpired, OSError):
        return False


def ensure_chrome():
    if not chrome_up():
        with SC_LOCK:
            SC["step"] = "Opening Chrome"
        scrape_log("Opening Chrome (leave that window open; if the site shows a check that needs you, pass it there).")
        launch_chrome()
        for _ in range(30):
            if chrome_up():
                break
            time.sleep(1)
        else:
            raise RuntimeError(f"Chrome did not open on port {CDP_PORT}. Run the open_chrome file in the {SITE_DIR.name} folder, then try again.")
        time.sleep(2)
    if not chrome_connectable():
        raise RuntimeError(f"A Chrome window is already open on port {CDP_PORT}, but the scraper cannot control it. "
                           "Quit that Chrome (Cmd+Q) and press Start again: a fresh one opens by itself.")


def run_cmd(label, cmd, cwd):
    with SC_LOCK:
        SC["step"] = label
    scrape_log(f"--- {label} ---")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, env=env)
    with SC_LOCK:
        SC["proc"] = proc
    for line in proc.stdout:
        scrape_log(line)
    code = proc.wait()
    with SC_LOCK:
        SC["proc"] = None
    return code


def scrape_options():
    mt = DB_PATH.stat().st_mtime if DB_PATH.exists() else None
    return {"have": len(JOBS), "open": sum(1 for j in JOBS if is_open(j)),
            "updated": datetime.fromtimestamp(mt).strftime("%d %b %Y") if mt else "", "last_full": full_run()} | update_form()


def scrape_worker(o):
    result = "Finished."
    try:
        SCRAPE_LOG.write_text("", encoding="utf-8")
        free = shutil.disk_usage(DB_PATH.parent).free if DB_PATH.exists() else 0
        if o["backup"] and DB_PATH.exists() and free < DB_PATH.stat().st_size + 2_000_000_000:
            scrape_log(f"No backup made: it needs {DB_PATH.stat().st_size / 1e9:.1f} GB and only {free / 1e9:.1f} GB is free "
                       "(the run goes ahead; keep 2 GB spare after the copy).")
        elif o["backup"] and DB_PATH.exists():
            BACKUPS.mkdir(exist_ok=True)
            dest = BACKUPS / time.strftime(f"{SOURCE}-%Y%m%d-%H%M%S.sqlite")
            shutil.copy2(DB_PATH, dest)
            scrape_log(f"Backed up the database to {dest.name}")
        if NEEDS_CHROME:
            ensure_chrome()
        run_started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")   # same form as job_seen.last_seen
        code = run_cmd(f"Updating {LABEL}", build_command(o), SCRAPER.parent)
        if SC["stopping"]:
            result = "Stopped."
        elif code == 2:
            result = "Stopped: the site blocked the run (see the log)."
        elif code not in (0, 1):
            result = f"The scraper stopped with an error (exit code {code}). See the log."
        elif code == 1:
            result = "Finished, but some jobs failed. Run it again to retry them."
        with SC_LOCK:
            total = SC["site_total"]
        if result == "Finished." and is_full(o) and total:
            FULL_RUN.write_text(json.dumps({"date": date.today().isoformat(), "started": run_started, "site_total": total}), encoding="utf-8")
            scrape_log(f"Full run recorded: the site listed {total:,} jobs today. Stored jobs it no longer lists are now hidden as closed.")
        reload_jobs()
        scrape_log(f"The job list was reloaded: {len(JOBS):,} jobs, {sum(1 for j in JOBS if is_open(j)):,} open.")
    except Exception as e:
        result = f"Could not run: {e}"
        scrape_log(result)
    scrape_log(f"Update finished: {result}")
    with SC_LOCK:
        SC.update(running=False, stopping=False, step="", finished=time.time(), result=result)


def scrape_start(body):
    def num(k, d, lo, hi):
        try:
            return max(lo, min(hi, int(body.get(k, d))))
        except (TypeError, ValueError):
            return d
    try:
        o = parse_options(body, num)
    except (TypeError, ValueError) as e:
        return False, f"Bad option: {e}"
    with SC_LOCK:
        if SC["running"]:
            return False, "An update is already running."
        SC.update(running=True, stopping=False, step="Starting", log=[], progress="", new=0, refreshed=0, started=time.time(),
                  finished=None, result="", options=o, site_total=None)
    threading.Thread(target=scrape_worker, args=(o,), daemon=True).start()
    return True, ""


def scrape_stop():
    with SC_LOCK:
        SC["stopping"] = True
        proc = SC["proc"]
    if proc and proc.poll() is None:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        else:   # Mac/Linux: the scraper has no child processes of its own (its Chrome is a separate app and stays open)
            proc.terminate()


def scrape_status(since=0):
    with SC_LOCK:
        out = {k: SC[k] for k in ("running", "stopping", "step", "progress", "new", "refreshed", "started", "finished", "result", "options")}
        out["log"] = SC["log"][since:]
        out["log_total"] = len(SC["log"])
    if NEEDS_CHROME:
        out["chrome"] = chrome_up()
    return out


MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        u = urlparse(self.path)
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            return self.send(400, b"{}", "application/json")
        if u.path == "/api/rate":
            jid, label = body.get("id", ""), body.get("label", "")
            if jid not in BY_ID:
                return self.send(404, b"{}", "application/json")
            set_rating(jid, label)
            return self.send(200, json.dumps({"ok": True, "rating": RATINGS.get(jid, "")}).encode(), "application/json")
        if u.path == "/api/scrape/stop":
            scrape_stop()
            return self.send(200, b'{"ok": true}', "application/json")
        if u.path == "/api/scrape/start":
            ok, why = scrape_start(body)
            return self.send(200 if ok else 409, json.dumps({"ok": ok, "error": why}).encode(), "application/json")
        self.send(404, b"Not found", "text/plain")

    def do_GET(self):
        u = urlparse(self.path)
        if live_reload.db_changed(DB_PATH):
            reload_jobs()
        qs = parse_qs(u.query)
        if u.path == "/api/scrape/status":
            return self.send(200, json.dumps(scrape_status(int((qs.get("since") or ["0"])[0] or 0))).encode(), "application/json")
        if u.path == "/api/scrape/options":
            return self.send(200, json.dumps(scrape_options()).encode(), "application/json")
        if u.path == "/api/jobs":
            return self.send(200, json.dumps(query(qs)).encode(), "application/json")
        if u.path == "/api/version":
            return self.send(200, json.dumps({"v": version()}).encode(), "application/json")
        if u.path == "/api/job":
            j = BY_ID.get((qs.get("id") or [""])[0])
            if not j:
                return self.send(404, b"{}", "application/json")
            out = summary(j) | {k: j[k] for k in ("url", "apply_url", "contract", "commences", "gone_note", "last_seen", "subsectors")}
            out["description"] = description(j)
            return self.send(200, json.dumps(out).encode(), "application/json")
        rel = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
        f = (STATIC / rel).resolve()
        if STATIC.resolve() in f.parents and f.is_file():
            return self.send(200, f.read_bytes(), MIME.get(f.suffix, "application/octet-stream"))
        self.send(404, b"Not found", "text/plain")


if __name__ == "__main__":
    print(f"Loaded {len(JOBS):,} jobs from {LABEL}")
    live_reload.watch(busy=lambda: SC["running"])
    import os as _os, sys as _sys; _sys.path.append(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../apply")); from cvlab import security as _lab_security; _lab_security.install(Handler)   # Host and Origin checks
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Job Finder ({LABEL}) running at http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
