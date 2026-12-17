"""Job Finder: one local web app for every site that works the same way.

Run:  python server.py <site>      e.g. python server.py gradfind
Each site's settings and its own rules are in sites/<site>.py; its page wording is in sites/<site>.html.
Bright Network, UniHub and eFinancialCareers work differently and have their own folders next to this file.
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
ROOT = HERE.parent                                   # site-scraping-scripts
STATIC = HERE / "static"
sys.path.insert(0, str(HERE.parent))
import live_reload
sys.path.insert(0, str(HERE))
import page
UNK = "_unknown_"
RATE_SIZE = 50

SITE_KEY = globals().get("SITE_KEY") or (sys.argv[1] if len(sys.argv) > 1 else "")   # the combined page sets it before loading
SITE_FILE = HERE / "sites" / f"{SITE_KEY}.py"
if not SITE_FILE.is_file():
    sys.exit("Usage: python server.py <site>, one of: " + ", ".join(sorted(p.stem for p in (HERE / "sites").glob("*.py"))))
exec(compile(SITE_FILE.read_text(encoding="utf-8"), str(SITE_FILE), "exec"))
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
                           f"description, raw_record{seen} from jobs where source = ?", (SOURCE,)).fetchall()
        ex = site_extras(con)
    finally:
        con.close()
    jobs = []
    for r in rows:
        j = {"id": f"{LABEL}|{r['job_id']}", "site": LABEL, "title": clean(r["title"]), "company": clean(r["company"]),
             "salary": clean(r["salary"]), "posted": clean(r["posted_date"])[:10], "closing": clean(r["closing_date"])[:10],
             "url": clean(r["job_url"]), "apply_url": clean(r["apply_url"]), "description": clean(r["description"]),
             "first_seen": (r["first_seen"] or "")[:10], "last_seen": (r["last_seen"] or "")[:10], "logo_key": ""}
        j.update(row_to_job(r, ex))
        if j["apply_url"] == j["url"]:
            j["apply_url"] = ""   # the "Apply" button would only repeat the "View" one
        j["type"] = j["types"][0] if j["types"] else ""
        j["sector"] = j["sectors"][0] if j["sectors"] else ""
        j["_search"] = " ".join([j["title"], j["company"], j["location"], " ".join(j["sectors"]), " ".join(j["types"])]).lower()
        j["_desc"] = j["description"].lower()
        j["_sort_date"] = j["posted"] or j["first_seen"]
        jobs.append(j)
    return jobs


JOBS = load_jobs()
BY_ID = {j["id"]: j for j in JOBS}
TODAY = date.today().isoformat()


def reload_jobs():
    """Re-read the sqlite file (after an update) without restarting the server."""
    global JOBS, BY_ID, TODAY
    jobs = load_jobs()
    JOBS, BY_ID, TODAY = jobs, {j["id"]: j for j in jobs}, date.today().isoformat()
    _rate_cache.clear()


STARTED = str(time.time())


def version():
    """changes when the server restarts or any page file changes; the page polls this and reloads itself"""
    m = max([f.stat().st_mtime for f in [*STATIC.rglob("*"), *(HERE / "sites").glob(f"{SITE_KEY}.*")] if f.is_file() and f.suffix in (".html", ".css", ".js")] or [0])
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
        "sector", "sectors", "type", "types", "first_seen")} | {"has_desc": bool(j["description"]), "logo": "",
                                                               "rating": RATINGS.get(j["id"], ""), "gone": j["gone"]}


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
    sectors = set(params.get("sector", []))
    types = set(params.get("type", []))
    locs = set(params.get("location", []))
    sites = set(params.get("site", []))
    hide_closed = g("hide_closed", "1") == "1"
    sort = g("sort", "newest")
    offset = int(g("offset", "0") or 0)
    limit = min(int(g("limit", "80") or 80), 200)

    def base(j):
        if sites and j["site"] not in sites:
            return False
        if hide_closed and not is_open(j):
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
        open_jobs = [j for j in JOBS if is_open(j)]
        return {"total": len(rows), "all": len(JOBS), "closed_hidden": 0, "jobs": [summary(j) for j in rows],
                "sectors": [], "types": [], "locations": [], "sites": counts(JOBS, "site"), "today": TODAY,
                "rate": {"done": sum(1 for j in rows if j["id"] in RATINGS), "size": len(rows),
                         "love": sum(1 for j in rows if RATINGS.get(j["id"]) == "love"),
                         "okay": sum(1 for j in rows if RATINGS.get(j["id"]) == "okay"),
                         "no": sum(1 for j in rows if RATINGS.get(j["id"]) == "no"),
                         "types": counts_list(open_jobs, "types"), "selected": sorted(chosen)}}

    pool = [j for j in JOBS if base(j)]
    rows = [j for j in pool if has_any(j["sectors"], sectors) and has_any(j["types"], types) and (not locs or j["loc"] in locs)]
    # facet counts: each facet ignores its own selection so you can see what ticking adds
    sec_pool = [j for j in pool if has_any(j["types"], types) and (not locs or j["loc"] in locs)]
    typ_pool = [j for j in pool if has_any(j["sectors"], sectors) and (not locs or j["loc"] in locs)]
    loc_pool = [j for j in pool if has_any(j["sectors"], sectors) and has_any(j["types"], types)]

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
        "sectors": counts_list(sec_pool, "sectors"),
        "types": counts_list(typ_pool, "types"),
        "locations": counts(loc_pool, "loc"),
        "sites": counts(JOBS, "site"),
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
            SC["new"], SC["refreshed"] = int(m.group(1)), int(m.group(2) or 0)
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
        if o["backup"] and DB_PATH.exists():
            BACKUPS.mkdir(exist_ok=True)
            dest = BACKUPS / time.strftime(f"{SOURCE}-%Y%m%d-%H%M%S.sqlite")
            shutil.copy2(DB_PATH, dest)
            scrape_log(f"Backed up the database to {dest.name}")
        if NEEDS_CHROME:
            ensure_chrome()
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
            FULL_RUN.write_text(json.dumps({"date": date.today().isoformat(), "site_total": total}), encoding="utf-8")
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
            out = summary(j) | {k: j[k] for k in ("description", "url", "apply_url", "contract", "commences", "gone_note", "last_seen")}
            return self.send(200, json.dumps(out).encode(), "application/json")
        rel = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
        f = (STATIC / rel).resolve()
        if STATIC.resolve() in f.parents and f.is_file():
            body = page.render(SITE_KEY, rel).encode() if rel in ("index.html", "app.js") else f.read_bytes()
            return self.send(200, body, MIME.get(f.suffix, "application/octet-stream"))
        self.send(404, b"Not found", "text/plain")


if __name__ == "__main__":
    print(f"Loaded {len(JOBS):,} jobs from {LABEL}")
    live_reload.watch(busy=lambda: SC["running"], extra=[SITE_FILE])
    import os as _os, sys as _sys; _sys.path.append(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../apply")); from cvlab import security as _lab_security; _lab_security.install(Handler)   # Host and Origin checks
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Job Finder ({LABEL}) running at http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
