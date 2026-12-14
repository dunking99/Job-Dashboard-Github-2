"""Job Finder: a small local web app for browsing the collected job list.

Run:  python server.py        (then open http://127.0.0.1:7504)
Needs nothing installed: Python's standard library only. Reads the per-source
sqlite files read-only. To add a site later: add it to SITES and, if it keeps
sector / job type / deadline text in a different place, add a reader to
EXTRACTORS.
"""
import json
import os
import random
import shutil
import socket
import subprocess
import re
import sqlite3
import sys
import threading
import time
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
STATIC = HERE / "static"
sys.path.insert(0, str(ROOT))
import live_reload
PORT = int(__import__("os").environ.get("FINDER_PORT", "7505"))
UNK = "_unknown_"
USER_DB = Path(__import__("os").environ.get("FINDER_USER_DB") or ROOT.parent / "user_data" / "user.sqlite")   # your own data (ratings). Never rebuilt from the job data.
RATE_SIZE = 50

# label -> sqlite path. Add more sites here later.
SITES = {
    "Bright Network": ROOT / "brightnetwork" / "brightnetwork.sqlite",
}


def clean(v):
    v = (v or "").strip()
    return "" if v == UNK else v


def bright_network(raw):
    """sector, job type, deadline wording from Bright Network's raw_record."""
    try:
        j = json.loads(raw or "{}")
    except ValueError:
        return "", "", "", ""
    panel = (j.get("detail") or {}).get("panel") or {}
    deadline = (panel.get("Deadline") or j.get("deadline") or "").replace("Deadline:", "").strip()
    return panel.get("Subsector") or "", panel.get("Job Type") or j.get("list_job_type") or "", deadline, j.get("employer_slug") or ""


EXTRACTORS = {"Bright Network": bright_network}   # each returns (sector, job type, deadline wording, company key for logos)

LOGO_INDEX = STATIC / "logos" / "index.json"   # written by brightnetwork/brightnetwork_logos.py
_logo_cache = {"mtime": None, "data": {}}


def logo_for(j):
    """File name inside static/logos for this job's company, or ''. Re-read whenever the logo script updates the index."""
    try:
        m = LOGO_INDEX.stat().st_mtime
    except OSError:
        return ""
    if m != _logo_cache["mtime"]:
        try:
            _logo_cache.update(mtime=m, data=json.loads(LOGO_INDEX.read_text(encoding="utf-8")))
        except ValueError:
            return ""
    return (_logo_cache["data"].get(j["logo_key"]) or {}).get("file", "") if j["logo_key"] else ""


def load_jobs():
    live_reload.mark_db(*SITES.values())
    jobs = []
    for site, path in SITES.items():
        if not path.exists():
            print(f"  missing: {path}")
            continue
        extract = EXTRACTORS.get(site, lambda raw: ("", "", "", ""))
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        rows = con.execute(
            "select job_id,title,company,location,salary,posted_date,closing_date,"
            "job_url,apply_url,description,raw_record from jobs"
        ).fetchall()
        con.close()
        for (jid, title, company, loc, sal, posted, closing, url, apply_url, desc, raw) in rows:
            sector, jtype, deadline, logo_key = extract(raw)
            jobs.append({
                "id": f"{site}|{jid}",
                "site": site,
                "title": clean(title),
                "company": clean(company),
                "location": clean(loc),
                "salary": clean(sal),
                "posted": clean(posted)[:10],
                "closing": clean(closing)[:10],
                "deadline_text": deadline,
                "sector": sector,
                "type": jtype,
                "logo_key": logo_key,
                "url": clean(url),
                "apply_url": clean(apply_url),
                "description": clean(desc),
            })
    for j in jobs:
        j["_search"] = " ".join([j["title"], j["company"], j["location"], j["sector"], j["type"]]).lower()
        j["_desc"] = j["description"].lower()
        # location without Bright Network's " | +2 more" tail (the extra places are not stored)
        j["loc"] = re.sub(r"\s*\|\s*\+\d+ more\s*$", "", j["location"]).strip()
    return jobs


JOBS = load_jobs()
BY_ID = {j["id"]: j for j in JOBS}
TODAY = date.today().isoformat()


def reload_jobs():
    """Re-read the sqlite files (after a scrape) without restarting the server."""
    global JOBS, BY_ID, TODAY
    jobs = load_jobs()
    JOBS, BY_ID, TODAY = jobs, {j["id"]: j for j in jobs}, date.today().isoformat()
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
    con.execute("update ratings set label='okay' where label='yes'")   # the first version had Yes/No; Yes became Okay
    con.execute("drop table if exists rating_set")   # old fixed list, replaced by a sample built from the chosen job types
    return con


DEFAULT_RATE_TYPES = ["Graduate job", "Internship"]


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


def build_rating_set(types):
    """Up to 50 open jobs of the chosen types, spread over many sectors (round robin over sectors, one per company+title).
    Uses no opinion about what is 'good'. The same types always give the same 50, so the list does not shuffle on reload."""
    key = tuple(sorted(types))
    if key in _rate_cache:
        return _rate_cache[key]
    rnd = random.Random(2026)
    by, seen = {}, set()
    for j in JOBS:
        if j["type"] not in types or (j["closing"] and j["closing"] < TODAY):
            continue
        k = (j["company"].lower(), j["title"].lower())
        if k in seen:
            continue
        seen.add(k)
        by.setdefault(j["sector"] or "(none)", []).append(j)
    for v in by.values():
        rnd.shuffle(v)
    sectors = sorted(k for k, v in by.items() if len(v) >= 5)
    rnd.shuffle(sectors)
    picked, i = [], 0
    while len(picked) < RATE_SIZE and sectors and any(by[k] for k in sectors):
        k = sectors[i % len(sectors)]; i += 1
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
        "id", "site", "title", "company", "location", "salary", "posted",
        "closing", "deadline_text", "sector", "type")} | {"has_desc": bool(j["description"]), "logo": logo_for(j),
                                                          "rating": RATINGS.get(j["id"], "")}


def counts(rows, key):
    out = {}
    for j in rows:
        v = j[key]
        if v:
            out[v] = out.get(v, 0) + 1
    return sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))


def sort_key(sort):
    if sort == "closing":   # soonest first, unknown last
        return lambda j: (not j["closing"], j["closing"] or "9999")
    if sort == "company":
        return lambda j: (j["company"].lower() or "~", j["title"].lower())
    if sort == "title":
        return lambda j: j["title"].lower()
    return None  # newest posted, handled below


def query(params):
    g = lambda k, d="": (params.get(k) or [d])[0]
    q = g("q").strip().lower()
    in_desc = g("desc") == "1"
    sectors = set(params.get("sector", []))
    types = set(params.get("type", []))
    locs = set(params.get("location", []))
    sites = set(params.get("site", []))
    hide_closed = g("hide_closed", "1") == "1"
    sort = g("sort", "newest")
    offset = int(g("offset", "0") or 0)
    limit = min(int(g("limit", "80") or 80), 200)

    def base(j, skip=None):
        if sites and j["site"] not in sites:
            return False
        if hide_closed and j["closing"] and j["closing"] < TODAY:
            return False
        if q:
            words = q.split()
            hay = j["_search"] + (" " + j["_desc"] if in_desc else "")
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
        open_jobs = [j for j in JOBS if not (j["closing"] and j["closing"] < TODAY)]
        return {"total": len(rows), "all": len(JOBS), "closed_hidden": 0, "jobs": [summary(j) for j in rows],
                "sectors": [], "types": [], "locations": [], "sites": counts(JOBS, "site"), "today": TODAY,
                "rate": {"done": sum(1 for j in rows if j["id"] in RATINGS), "size": len(rows),
                         "love": sum(1 for j in rows if RATINGS.get(j["id"]) == "love"),
                         "okay": sum(1 for j in rows if RATINGS.get(j["id"]) == "okay"),
                         "no": sum(1 for j in rows if RATINGS.get(j["id"]) == "no"),
                         "types": counts(open_jobs, "type"), "selected": sorted(chosen)}}

    pool = [j for j in JOBS if base(j)]
    rows = [j for j in pool
            if (not sectors or j["sector"] in sectors) and (not types or j["type"] in types)
            and (not locs or j["loc"] in locs)]
    # facet counts: each facet ignores its own selection so you can see what ticking adds
    sec_pool = [j for j in pool if (not types or j["type"] in types) and (not locs or j["loc"] in locs)]
    typ_pool = [j for j in pool if (not sectors or j["sector"] in sectors) and (not locs or j["loc"] in locs)]
    loc_pool = [j for j in pool if (not sectors or j["sector"] in sectors) and (not types or j["type"] in types)]

    if sort == "newest":
        rows.sort(key=lambda j: j["posted"], reverse=True)
        rows.sort(key=lambda j: not j["posted"])  # stable: unknown dates last
    else:
        rows.sort(key=sort_key(sort))

    closed_hidden = sum(1 for j in JOBS if j["closing"] and j["closing"] < TODAY) if hide_closed else 0
    return {
        "total": len(rows),
        "all": len(JOBS),
        "closed_hidden": closed_hidden,
        "jobs": [summary(j) for j in rows[offset:offset + limit]],
        "sectors": counts(sec_pool, "sector"),
        "types": counts(typ_pool, "type"),
        "locations": counts(loc_pool, "loc"),
        "sites": counts(JOBS, "site"),
        "today": TODAY,
    }


# ---------- scraping from the page (Bright Network) ----------
SCRAPER_DIR = ROOT / "brightnetwork"
SCRAPER = SCRAPER_DIR / "brightnetwork_dom.py"   # copy of brightnetwork.py that also reads descriptions from the page text (the site dropped its JSON-LD, 23 Nov)
BACKUPS = SCRAPER_DIR / "backups"
SCRAPE_LOG = SCRAPER_DIR / "last_scrape_from_finder.log"
CDP_PORT = 9222
KNOWN_TYPES = ["Degree Apprenticeship", "Graduate job", "Immediate Start", "Industrial placement", "Internship",
               "Knowledge Transfer Partnership", "Other", "Training contract", "Vacation scheme", "Volunteering",
               "Work Experience"]   # the site's list on 23 Nov 2026; types found in the database are added to it
SORTS_OK = {"recent", "relevant", "deadline"}
SC = {"running": False, "stopping": False, "step": "", "log": [], "progress": "", "new": 0, "refreshed": 0, "started": None,
      "finished": None, "result": "", "proc": None, "options": {}}
SC_LOCK = threading.Lock()


def scrape_log(line):
    line = line.rstrip()
    with SC_LOCK:
        SC["log"].append(line)   # never trimmed during a run, so the page can show every line
        if "[new]" in line:
            SC["new"] += 1
        elif "[refreshed]" in line:
            SC["refreshed"] += 1
        m = re.search(r"\[(\d+)/(\d+)\]", line)
        if m:
            SC["progress"] = f"{m.group(1)} of {m.group(2)}"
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
    """Open the Chrome the scraper attaches to (port 9222, its own profile): .bat on Windows, .command on Mac/Linux."""
    if sys.platform == "win32":
        subprocess.Popen(["cmd", "/c", "start", "", str(SCRAPER_DIR / "open_chrome.bat")], cwd=str(SCRAPER_DIR))
    else:
        subprocess.Popen(["/bin/bash", str(SCRAPER_DIR / "open_chrome.command")], cwd=str(SCRAPER_DIR),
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


def scrape_options():
    have = {}
    for j in JOBS:
        if j["type"]:
            have[j["type"]] = have.get(j["type"], 0) + 1
    types = sorted(set(KNOWN_TYPES) | set(have))
    return {"types": [{"name": t, "have": have.get(t, 0)} for t in types], "have": len(JOBS)}


def build_command(o):
    cmd = [sys.executable, "-X", "utf8", "-u", str(SCRAPER), "--sort", o["sort"] if o["sort"] in SORTS_OK else "recent"]
    if o["depth"] == "list":
        cmd.append("--no-details")
    elif o["depth"] == "details":
        cmd.append("--details-only")
    for t in o["types"]:
        cmd += ["--job-type", t]
    if o["keyword"]:
        cmd += ["--keyword", o["keyword"]]
    if o["scope"] == "newest" and not o["plan"]:   # --plan only works on a full search; with --newest it would really scrape
        cmd += ["--newest", "--pages", str(o["pages"])]
    if o["limit"]:
        cmd += ["--limit", str(o["limit"])]
    if o["delay"]:
        cmd += ["--delay", str(o["delay"])]
    if o["plan"]:
        cmd += ["--plan", "--no-details"]
    if o["auto_click"]:
        cmd.append("--auto-click")   # brightnetwork.py then tries to tick the browser-check box itself (falls back to waiting for you)
    return cmd


def run_cmd(label, cmd, cwd):
    with SC_LOCK:
        SC["step"] = label
    scrape_log(f"--- {label} ---")
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
    with SC_LOCK:
        SC["proc"] = proc
    for line in proc.stdout:
        scrape_log(line)
    code = proc.wait()
    with SC_LOCK:
        SC["proc"] = None
    return code


def scrape_worker(o):
    result = "Finished."
    try:
        SCRAPE_LOG.write_text("", encoding="utf-8")
        if not o["plan"] and o["backup"] and (SCRAPER_DIR / "brightnetwork.sqlite").exists():
            BACKUPS.mkdir(exist_ok=True)
            dest = BACKUPS / time.strftime("brightnetwork-%Y%m%d-%H%M%S.sqlite")
            shutil.copy2(SCRAPER_DIR / "brightnetwork.sqlite", dest)
            scrape_log(f"Backed up the database to {dest.name}")
        if not chrome_up():
            with SC_LOCK:
                SC["step"] = "Opening Chrome"
            scrape_log("Opening Chrome (leave that window open; pass the site's browser check there if it appears).")
            launch_chrome()
            for _ in range(30):
                if chrome_up():
                    break
                time.sleep(1)
            else:
                raise RuntimeError("Chrome did not open on port 9222. Run the open_chrome file in the brightnetwork folder, then try again.")
            time.sleep(2)
        if not chrome_connectable():   # a Chrome is listening on 9222 but Playwright cannot drive it (seen on this Mac: a Chrome left open for hours)
            raise RuntimeError("A Chrome window is already open on port 9222, but the scraper cannot control it. "
                               "Quit that Chrome (the one opened by open_chrome, Cmd+Q) and press Start again: a fresh one opens by itself.")
        code = run_cmd("Scraping Bright Network", build_command(o), SCRAPER_DIR)
        if SC["stopping"]:
            result = "Stopped."
        elif code not in (0, 1):
            result = f"The scraper stopped with an error (exit code {code}). See the log."
        elif code == 1:
            result = "Finished, but some jobs failed. Run it again to retry them."
        if not SC["stopping"] and code in (0, 1) and not o["plan"] and o["logos"]:
            code2 = run_cmd("Fetching missing logos", [sys.executable, "-X", "utf8", "-u", str(SCRAPER_DIR / "brightnetwork_logos.py")], SCRAPER_DIR)
            if code2 not in (0, 1):
                result += " Logos step failed."
        if not o["plan"]:
            reload_jobs()
            scrape_log(f"The job list was reloaded: {len(JOBS):,} jobs.")
    except Exception as e:
        result = f"Could not run: {e}"
        scrape_log(result)
    with SC_LOCK:
        SC.update(running=False, stopping=False, step="", finished=time.time(), result=result)


def scrape_start(body):
    def num(k, d, lo, hi):
        try:
            return max(lo, min(hi, int(body.get(k, d))))
        except (TypeError, ValueError):
            return d
    valid = set(KNOWN_TYPES) | {j["type"] for j in JOBS if j["type"]}
    o = {"types": [t for t in (body.get("types") or []) if t in valid],
         "depth": body.get("depth") if body.get("depth") in ("list", "details", "both") else "both",
         "scope": "newest" if body.get("scope") == "newest" else "all",
         "pages": num("pages", 10, 1, 100), "limit": num("limit", 0, 0, 100000),
         "sort": str(body.get("sort") or "recent"), "keyword": str(body.get("keyword") or "").strip()[:100],
         "delay": num("delay", 2, 2, 30), "backup": bool(body.get("backup", True)),
         "logos": bool(body.get("logos")), "plan": bool(body.get("plan")),
         "auto_click": bool(body.get("auto_click"))}
    with SC_LOCK:
        if SC["running"]:
            return False, "A scrape is already running."
        SC.update(running=True, stopping=False, step="Starting", log=[], progress="", new=0, refreshed=0, started=time.time(), finished=None,
                  result="", options=o)
    threading.Thread(target=scrape_worker, args=(o,), daemon=True).start()
    return True, ""


def scrape_stop():
    with SC_LOCK:
        SC["stopping"] = True
        proc = SC["proc"]
    if proc and proc.poll() is None:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
        else:   # Mac/Linux: stop the scraper (it has no child processes of its own)
            proc.terminate()


def scrape_status(since=0):
    with SC_LOCK:
        out = {k: SC[k] for k in ("running", "stopping", "step", "progress", "new", "refreshed", "started", "finished", "result", "options")}
        out["log"] = SC["log"][since:]
        out["log_total"] = len(SC["log"])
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
        if u.path == "/api/rate":
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except ValueError:
                return self.send(400, b"{}", "application/json")
            jid, label = body.get("id", ""), body.get("label", "")
            if jid not in BY_ID:
                return self.send(404, b"{}", "application/json")
            set_rating(jid, label)
            return self.send(200, json.dumps({"ok": True, "rating": RATINGS.get(jid, "")}).encode(), "application/json")
        if u.path in ("/api/scrape/start", "/api/scrape/stop"):
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
            except ValueError:
                return self.send(400, b"{}", "application/json")
            if u.path.endswith("stop"):
                scrape_stop()
                return self.send(200, b'{"ok": true}', "application/json")
            ok, why = scrape_start(body)
            return self.send(200 if ok else 409, json.dumps({"ok": ok, "error": why}).encode(), "application/json")
        self.send(404, b"Not found", "text/plain")

    def do_GET(self):
        u = urlparse(self.path)
        if live_reload.db_changed(*SITES.values()):
            reload_jobs()
        if u.path == "/api/scrape/status":
            return self.send(200, json.dumps(scrape_status(int((parse_qs(u.query).get("since") or ["0"])[0] or 0))).encode(), "application/json")
        if u.path == "/api/scrape/options":
            return self.send(200, json.dumps(scrape_options()).encode(), "application/json")
        if u.path == "/api/jobs":
            return self.send(200, json.dumps(query(parse_qs(u.query))).encode(), "application/json")
        if u.path == "/api/version":
            return self.send(200, json.dumps({"v": version()}).encode(), "application/json")
        if u.path == "/api/job":
            j = BY_ID.get((parse_qs(u.query).get("id") or [""])[0])
            if not j:
                return self.send(404, b"{}", "application/json")
            out = summary(j) | {"description": j["description"], "url": j["url"], "apply_url": j["apply_url"]}
            return self.send(200, json.dumps(out).encode(), "application/json")
        rel = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
        f = (STATIC / rel).resolve()
        if STATIC.resolve() in f.parents and f.is_file():
            return self.send(200, f.read_bytes(), MIME.get(f.suffix, "application/octet-stream"))
        self.send(404, b"Not found", "text/plain")


if __name__ == "__main__":
    print(f"Loaded {len(JOBS):,} jobs from {', '.join(SITES)}")
    live_reload.watch(busy=lambda: SC["running"])
    import os as _os, sys as _sys; _sys.path.append(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../apply")); from cvlab import security as _lab_security; _lab_security.install(Handler)   # Host and Origin checks
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Job Finder running at http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
