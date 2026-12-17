"""Job Finder for UniHub: the same local web app as ../finder (Bright Network), showing the UniHub jobs.

Run:  python server.py        (then open http://127.0.0.1:7506)
Needs nothing installed: Python's standard library only. Reads unihub/unihub_jobs.sqlite read-only.

The "Update jobs" button is different from Bright Network's. UniHub needs the student's login, so the reading
happens inside YOUR logged-in browser tab (a script you paste into the console). This server only receives the job
data that script sends to 127.0.0.1; no cookie or password ever reaches it. (Same idea as unihub/receiver.py, which
is left untouched.)
"""
import json
import os
import random
import re
import secrets
import shutil
import sqlite3
import sys
import threading
import time
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent                                   # site-scraping-scripts
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))                    # for common.py (used only while updating)
STATIC = HERE / "static"
sys.path.insert(0, str(ROOT))
import live_reload
PORT = int(os.environ.get("FINDER_PORT", "7506"))
UNK = "_unknown_"
USER_DB = Path(os.environ.get("FINDER_USER_DB") or ROOT.parent / "user_data" / "user_unihub.sqlite")   # your own data (ratings), kept apart from the Bright Network finder's
RATE_SIZE = 50
UNIHUB_DIR = ROOT / "unihub"
DB_PATH = Path(os.environ.get("UNIHUB_DB") or UNIHUB_DIR / "unihub_jobs.sqlite")
CSV_PATH = DB_PATH.parent / "unihub_jobs.csv"
BACKUPS = DB_PATH.parent / "backups"
SCRAPE_LOG = DB_PATH.parent / "last_scrape_from_finder.log"
UNIHUB_ORIGIN = "https://unihub.bath.ac.uk"
SOURCE = "unihub"
JOB_BASE = "https://unihub.bath.ac.uk/s/myfuture/jobs/"

# label -> sqlite path
SITES = {"UniHub": DB_PATH}


def clean(v):
    v = (v or "").strip()
    return "" if v == UNK else v


HOURS = {"FullTime": "Full-time", "PartTime": "Part-time", "Casual": "Casual"}


def unihub(raw):
    """What UniHub keeps in raw_record that has no column of its own: opportunity types (a job can have several),
    work model, contract wording and the expected start date."""
    try:
        j = json.loads(raw or "{}")
    except ValueError:
        j = {}
    lst = j.get("list") or {}
    job = (j.get("detail") or {}).get("job") or {}
    hours = HOURS.get(job.get("contractHours") or lst.get("contractHours") or "", "")
    ctype = job.get("contractType") or lst.get("contractType") or ""
    return {
        "types": [t for t in (job.get("typesOfWork") or []) if t],
        "model": job.get("workModelDisplay") or lst.get("workModelDisplay") or "",
        "contract": ", ".join(x for x in (hours, ctype) if x),
        "commences": (job.get("commences") or "").strip(),
    }


def tidy_location(s):
    """'Bristol, England, Bristol, England, BS4 3AR, United Kingdom' -> 'Bristol, England, BS4 3AR, United Kingdom'
    (UniHub repeats place names; display only, the database is not changed)."""
    out = []
    for p in (x.strip() for x in s.split(",")):
        if p and p not in out:
            out.append(p)
    return ", ".join(out)


def load_jobs():
    live_reload.mark_db(*SITES.values())
    jobs = []
    for site, path in SITES.items():
        if not path.exists():
            print(f"  missing: {path}")
            continue
        con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
        rows = con.execute(
            "select job_id,title,company,location,salary,posted_date,closing_date,"
            "job_url,apply_url,description,raw_record from jobs"
        ).fetchall()
        con.close()
        for (jid, title, company, loc, sal, posted, closing, url, apply_url, desc, raw) in rows:
            ex = unihub(raw)
            location = tidy_location(clean(loc))
            jobs.append({
                "id": f"{site}|{jid}",
                "site": site,
                "title": clean(title),
                "company": clean(company),
                "location": location,
                "salary": clean(sal),
                "posted": clean(posted)[:10],
                "closing": clean(closing)[:10],
                "deadline_text": "",
                "sector": ex["model"],            # UniHub has no sector: this facet shows the work model instead
                "types": ex["types"],
                "type": ex["types"][0] if ex["types"] else "",
                "contract": ex["contract"],
                "commences": ex["commences"],
                "logo_key": "",
                "url": clean(url),
                "apply_url": clean(apply_url),
                "description": clean(desc),
            })
    for j in jobs:
        j["_search"] = " ".join([j["title"], j["company"], j["location"], j["sector"], " ".join(j["types"])]).lower()
        j["_desc"] = j["description"].lower()
        j["loc"] = j["location"] if j["location"].lower().startswith("multiple") else j["location"].split(",")[0].strip()   # the town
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
    m = max([f.stat().st_mtime for f in STATIC.rglob("*") if f.is_file() and f.suffix in (".html", ".css", ".js")] or [0])
    return STARTED + "-" + str(m)


def user_db():
    USER_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(USER_DB)
    con.execute("create table if not exists ratings (id text primary key, label text not null, rated_at text not null)")
    con.execute("create table if not exists settings (key text primary key, value text not null)")
    return con


DEFAULT_RATE_TYPES = ["Graduate roles - starting after your course", "Graduate roles - immediate start"]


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
    return not (j["closing"] and j["closing"] < TODAY)


def has_type(j, types):
    return not types or any(t in types for t in j["types"])


def build_rating_set(types):
    """Up to 50 open jobs of the chosen types, spread over the work models (round robin, one per company+title).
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
    groups = sorted(k for k, v in by.items() if len(v) >= 5)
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
        "id", "site", "title", "company", "location", "salary", "posted",
        "closing", "deadline_text", "sector", "type", "types")} | {"has_desc": bool(j["description"]), "logo": "",
                                                                  "rating": RATINGS.get(j["id"], "")}


def counts(rows, key):
    out = {}
    for j in rows:
        v = j[key]
        if v:
            out[v] = out.get(v, 0) + 1
    return sorted(out.items(), key=lambda kv: (-kv[1], kv[0]))


def counts_types(rows):
    """like counts(), but a job with two opportunity types counts once under each"""
    out = {}
    for j in rows:
        for t in j["types"]:
            out[t] = out.get(t, 0) + 1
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
                         "types": counts_types(open_jobs), "selected": sorted(chosen)}}

    pool = [j for j in JOBS if base(j)]
    rows = [j for j in pool
            if (not sectors or j["sector"] in sectors) and has_type(j, types) and (not locs or j["loc"] in locs)]
    # facet counts: each facet ignores its own selection so you can see what ticking adds
    sec_pool = [j for j in pool if has_type(j, types) and (not locs or j["loc"] in locs)]
    typ_pool = [j for j in pool if (not sectors or j["sector"] in sectors) and (not locs or j["loc"] in locs)]
    loc_pool = [j for j in pool if (not sectors or j["sector"] in sectors) and has_type(j, types)]

    if sort == "newest":
        rows.sort(key=lambda j: j["posted"], reverse=True)
        rows.sort(key=lambda j: not j["posted"])  # stable: unknown dates last
    else:
        rows.sort(key=sort_key(sort))

    closed_hidden = sum(1 for j in JOBS if not is_open(j)) if hide_closed else 0
    return {
        "total": len(rows),
        "all": len(JOBS),
        "closed_hidden": closed_hidden,
        "jobs": [summary(j) for j in rows[offset:offset + limit]],
        "sectors": counts(sec_pool, "sector"),
        "types": counts_types(typ_pool),
        "locations": counts(loc_pool, "loc"),
        "sites": counts(JOBS, "site"),
        "today": TODAY,
    }


# ---------- updating from the page (UniHub) ----------
# UniHub needs the student's login, so the reading is done by a script the user pastes into the console of their own
# logged-in UniHub tab. The script sends each job to this server (127.0.0.1 only); this server saves it.
SC = {"running": False, "contacted": False, "step": "", "log": [], "progress": "", "new": 0, "refreshed": 0,
      "started": None, "finished": None, "result": "", "options": {}, "run": "", "known": set()}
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


def stored_ids():
    if not DB_PATH.exists():
        return set()
    con = sqlite3.connect(f"file:{DB_PATH.as_posix()}?mode=ro", uri=True)
    try:
        return {str(r[0]) for r in con.execute("select job_id from jobs where source = ?", (SOURCE,))}
    finally:
        con.close()


def scrape_options():
    mt = DB_PATH.stat().st_mtime if DB_PATH.exists() else None
    return {"have": len(JOBS), "updated": datetime.fromtimestamp(mt).strftime("%d %b %Y") if mt else ""}


def scrape_start(body):
    mode = "all" if body.get("mode") == "all" else "new"
    try:
        delay = float(body.get("delay", 0.5))
    except (TypeError, ValueError):
        delay = 0.5
    delay = max(0.4, min(10.0, delay))   # never faster than the original script's 400 ms
    with SC_LOCK:
        if SC["running"]:
            return False, "An update is already running."
    try:
        known = stored_ids()
    except sqlite3.Error as e:
        return False, f"Could not read the database: {e}"
    if SCRAPE_LOG.parent.exists():
        SCRAPE_LOG.write_text("", encoding="utf-8")
    note = ""
    if body.get("backup", True) and DB_PATH.exists():
        BACKUPS.mkdir(exist_ok=True)
        dest = BACKUPS / time.strftime("unihub-%Y%m%d-%H%M%S.sqlite")
        shutil.copy2(DB_PATH, dest)
        note = f"Backed up the database to {dest.name}"
    with SC_LOCK:
        SC.update(running=True, contacted=False, step="Waiting for your browser", log=[], progress="", new=0, refreshed=0,
                  started=time.time(), finished=None, result="", run=secrets.token_hex(6), known=known,
                  options={"mode": mode, "delay": delay})
    if note:
        scrape_log(note)
    scrape_log(f"{len(known):,} jobs are stored now. Mode: " + ("everything again" if mode == "all" else "new jobs only") + f", pause {delay:g} s.")
    scrape_log("Waiting for the script in your UniHub tab...")
    return True, ""


def finish_run(result):
    with SC_LOCK:
        if not SC["running"]:
            return
        SC.update(running=False, step="", finished=time.time(), result=result)
    try:
        con = sqlite3.connect(DB_PATH)
        export_csv(con)
        con.close()
    except Exception as e:   # the jobs are safe in the sqlite file
        scrape_log(f"(could not update the CSV: {type(e).__name__})")
    reload_jobs()
    scrape_log(f"The job list was reloaded: {len(JOBS):,} jobs.")


def scrape_stop():
    scrape_log("Stopped from the page.")
    finish_run("Stopped.")   # a script still running in the browser is told to stop on its next message


def scrape_status(since=0):
    with SC_LOCK:
        out = {k: SC[k] for k in ("running", "contacted", "step", "progress", "new", "refreshed", "started", "finished", "result", "options")}
        out["log"] = SC["log"][since:]
        out["log_total"] = len(SC["log"])
    return out


def run_ok(run):
    with SC_LOCK:
        return SC["running"] and bool(run) and run == SC["run"]


def touch():
    with SC_LOCK:
        first = not SC["contacted"]
        SC["contacted"] = True
    if first:
        scrape_log("Your browser connected.")


# --- turning UniHub's data into a jobs row (same as unihub/receiver.py build(); kept in step with it) ---
def to_text(v):
    if v is None:
        return None
    if isinstance(v, (list, tuple)):
        return "; ".join(filter(None, (to_text(x) for x in v))) or None
    if isinstance(v, dict):
        return ", ".join(str(x) for x in v.values() if x) or None
    return str(v)


def date_only(v):
    return v[:10] if isinstance(v, str) and v else None


def build_row(item, detail):
    from common import clean as clean_text   # imported late: common.py lives one folder up
    job = dict((detail or {}).get("job") or {})
    org = (detail or {}).get("organisation") or {}
    raw = {"list": item, "detail": {k: v for k, v in (detail or {}).items() if k != "jobSeekerEmail"}}   # never store the user's own details the API echoes back
    jid = str(item["id"])
    dh = job.get("detailsHtml") or ""
    if job.get("detailsIsHtml", True):
        dh = re.sub(r"(?i)<br\s*/?>|</(p|div|h[1-6]|li|ul|ol)>", "\n", dh)
        desc = re.sub(r"\n{3,}", "\n\n", clean_text(dh))
    else:
        desc = dh
    return {
        "job_id": jid, "source": SOURCE,
        "title": item.get("name") or job.get("name"),
        "company": item.get("employerName") or (detail or {}).get("employerName"),
        "location": item.get("location") or to_text(job.get("locations")),
        "salary": to_text(job.get("remuneration")),
        "description": desc or to_text(job.get("summary")),
        "posted_date": date_only(item.get("published") or job.get("publish")),
        "closing_date": date_only(job.get("expire")),
        "job_url": JOB_BASE + jid,
        "apply_url": job.get("applicationUrl") or org.get("website"),
        "raw_record": json.dumps(raw, ensure_ascii=False),
    }


def export_csv(con):
    import csv
    rows = con.execute(
        "SELECT job_id, title, company, location, salary, posted_date, closing_date, job_url FROM jobs WHERE source = ? "
        "ORDER BY posted_date DESC, CAST(job_id AS INTEGER) DESC", (SOURCE,)).fetchall()
    tmp = str(CSV_PATH) + ".tmp"
    with open(tmp, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Job ID", "Title", "Company", "Location", "Salary", "Posted Date", "Closing Date", "Link"])
        for jid, title, company, loc, salary, posted, closing, url in rows:
            w.writerow([jid, title or "", company or "", loc or "", salary or "", (posted or "")[:10], (closing or "")[:10], url or ""])
    os.replace(tmp, CSV_PATH)


def api_known(run):
    if not run_ok(run):
        return {"stop": True, "ids": []}
    touch()
    with SC_LOCK:
        return {"stop": False, "ids": sorted(SC["known"])}


def api_save(body):
    if not run_ok(body.get("run")):
        return {"stop": True}
    touch()
    try:
        row = build_row(body["item"], body.get("detail"))
        from common import init_db, save_job
        con = init_db(str(DB_PATH))
        try:
            save_job(con, row)
        finally:
            con.close()
    except Exception as e:   # report, don't crash the run
        scrape_log(f"save failed: {type(e).__name__}: {e}")
        return {"stop": False, "ok": False}
    with SC_LOCK:
        SC["step"] = "Reading job pages"
        was_known = row["job_id"] in SC["known"]
    scrape_log(f"[{int(body.get('i') or 0)}/{int(body.get('n') or 0)}] [{'refreshed' if was_known else 'new'}] {row['title']} - {row['company']}")
    return {"stop": False, "ok": True}


def api_event(body):
    if not run_ok(body.get("run")):
        return {"stop": True}
    touch()
    kind = body.get("type")
    if kind == "scan":
        with SC_LOCK:
            SC["step"] = "Reading the site's list"
            SC["progress"] = f"{int(body.get('page') or 0)} of {int(body.get('totalPages') or 0)}"
        scrape_log(f"list page {body.get('page')}/{body.get('totalPages')}: {body.get('found')} to read so far ({body.get('seen')} seen)")
    elif kind == "skipped":
        scrape_log(f"skipped job {body.get('id')} (404, probably withdrawn)")
    elif kind == "error":
        scrape_log("ERROR: " + str(body.get("message"))[:300])
        finish_run("Stopped: " + str(body.get("message"))[:200])
        return {"stop": True}
    elif kind == "done":
        with SC_LOCK:
            new, refreshed, known = SC["new"], SC["refreshed"], set(SC["known"])
            mode = SC["options"].get("mode")
        seen = {str(x) for x in (body.get("seenIds") or [])}
        if seen:
            gone = len(known - seen)
            scrape_log(f"The site's list had {len(seen):,} jobs; {gone:,} stored jobs were not in it (probably closed or withdrawn). They are kept.")
        finish_run(f"Finished: {new} new, {refreshed} refreshed." if (new or refreshed) else "Finished: nothing new.")
        return {"stop": True}
    with SC_LOCK:
        return {"stop": not SC["running"]}


SCRIPT = r"""// UniHub update for the Job Finder.
// Paste into the Console of a logged-in https://unihub.bath.ac.uk tab (Chrome: Cmd+Option+J), press Enter.
// Plain GETs only (saveAsRecent=false: it does NOT send the "viewed" request that opening a job page sends).
// Your login stays in this tab. Only the job data is sent, to the Job Finder on this computer (127.0.0.1).
(async () => {
  const DASH = '__DASH__', RUN = '__RUN__', MODE = '__MODE__', DELAY_MS = __DELAY__, SITE = 2, SIZE = 20;
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const send = async (path, obj) => {
    try {
      const r = await fetch(DASH + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ run: RUN, ...obj }) });
      return await r.json();
    } catch (e) { return { stop: true, unreachable: true }; }
  };
  const fail = async (message) => { console.error(message); await send('/unihub/event', { type: 'error', message }); };
  try {
    let known;
    try {
      const k = await (await fetch(DASH + '/unihub/known?run=' + RUN)).json();
      if (k.stop) { console.error('This script belongs to a run that has ended. Press Start in the Job Finder again.'); return; }
      known = new Set(k.ids);
    } catch (e) { console.error('Cannot reach the Job Finder at ' + DASH + ' (is it running, and did you press Start there?)', e); return; }
    // 1. read the site's whole list (about 20 jobs per request) and note which jobs still need opening
    let page = 0, totalPages = 1; const todo = [], seenIds = [];
    while (page < totalPages) {
      const r = await fetch(`/services/students/jobs/search?studentSiteId=${SITE}&pageIndex=${page}&pageSize=${SIZE}&saveAsRecent=false`);
      if (!r.ok) { await fail(`List page ${page + 1} returned HTTP ${r.status}` + (r.status === 401 || r.status === 403 ? ' (are you logged in to UniHub?)' : '')); return; }
      let j; try { j = (await r.json()).items; } catch (e) { await fail('The list did not come back as data. Are you logged in to UniHub in this tab?'); return; }
      totalPages = j.totalPages;
      for (const it of j.items) { seenIds.push(String(it.id)); if (MODE === 'all' || !known.has(String(it.id))) todo.push(it); }
      const a = await send('/unihub/event', { type: 'scan', page: page + 1, totalPages, found: todo.length, seen: seenIds.length });
      if (a.stop) { console.warn('Stopped from the Job Finder.'); return; }
      console.log(`list page ${page + 1}/${totalPages}: ${todo.length} to read`);
      page++; await sleep(DELAY_MS);
    }
    // 2. open each of those jobs and send it over
    let n = 0;
    for (const it of todo) {
      await sleep(DELAY_MS);
      const d = await fetch(`/services/students/jobs/${it.id}?studentSiteId=${SITE}`);
      if (d.status === 404) { await send('/unihub/event', { type: 'skipped', id: it.id }); continue; }
      if (!d.ok) { await fail(`Job ${it.id} returned HTTP ${d.status}`); return; }
      const a = await send('/unihub/save', { item: it, detail: await d.json(), i: ++n, n: todo.length });
      if (a.stop) { console.warn('Stopped from the Job Finder.'); return; }
      console.log(`job ${n}/${todo.length}: ${it.name} - ${it.employerName}`);
    }
    await send('/unihub/event', { type: 'done', seenIds });
    console.log(`FINISHED. ${n} jobs sent.`);
  } catch (e) { await fail('Script error: ' + e); }
})();
"""


def unihub_script(run):
    with SC_LOCK:
        mode, delay = SC["options"].get("mode", "new"), SC["options"].get("delay", 0.5)
    return (SCRIPT.replace("__DASH__", f"http://127.0.0.1:{PORT}").replace("__RUN__", run)
            .replace("__MODE__", mode).replace("__DELAY__", str(int(round(delay * 1000)))))


MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype, cors=False):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if cors:   # only the UniHub site's own page may talk to the /unihub/ endpoints
            self.send_header("Access-Control-Allow-Origin", UNIHUB_ORIGIN)
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Vary", "Origin")
        self.end_headers()
        self.wfile.write(body)

    def json_body(self):
        try:
            return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            return None

    def do_OPTIONS(self):
        self.send(204, b"", "text/plain", cors=True)

    def do_POST(self):
        u = urlparse(self.path)
        body = self.json_body()
        if body is None:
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
        if u.path == "/unihub/save":
            return self.send(200, json.dumps(api_save(body)).encode(), "application/json", cors=True)
        if u.path == "/unihub/event":
            return self.send(200, json.dumps(api_event(body)).encode(), "application/json", cors=True)
        self.send(404, b"Not found", "text/plain")

    def do_GET(self):
        u = urlparse(self.path)
        if live_reload.db_changed(*SITES.values()):
            reload_jobs()
        qs = parse_qs(u.query)
        if u.path == "/unihub/known":
            return self.send(200, json.dumps(api_known((qs.get("run") or [""])[0])).encode(), "application/json", cors=True)
        if u.path == "/api/unihub/script":   # the page asks for the script of the run it just started
            with SC_LOCK:
                run, running = SC["run"], SC["running"]
            if not running:
                return self.send(409, b"No update is running. Press Start first.", "text/plain")
            return self.send(200, unihub_script(run).encode("utf-8"), "text/plain; charset=utf-8")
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
            out = summary(j) | {"description": j["description"], "url": j["url"], "apply_url": j["apply_url"],
                                "contract": j["contract"], "commences": j["commences"]}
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
    print(f"Job Finder (UniHub) running at http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
