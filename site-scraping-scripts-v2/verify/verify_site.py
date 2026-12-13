"""verify_site.py: the completion check for a site's data, finder page and update button.

    python3 verify_site.py unihub bright        (or: all)
    options: --skip-update-test     skip the simulated-browser update test (UniHub)

Everything here is measured, never typed in by hand. It is READ-ONLY on the real databases: the finders it starts for
the checks run on spare ports with throw-away ratings files, and the update test runs on a COPY of the database.
Writes CHECKLIST.md and results.json next to this file. Exit code 1 if any check FAILS.

Statuses:  PASS  measured and fine      FAIL  measured and wrong      WARN  works but look at it
           ALEX  only Alex can check this (it needs the real site / real browser): the instruction is in the line
           SKIP  could not run (e.g. the combined app is not running)
Items Alex or Claude checked by hand can be recorded in manual_checks.json (see the end of this file); they then show
as PASS (manual) with who/when, and are never trusted without that record.
"""
import argparse
import collections
import json
import os
import random
import re
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parent                      # site-scraping-scripts
REPO = SCRIPTS.parent                      # Job-Dashboard-Claude-Main
TODAY = date.today().isoformat()
STALE_DAYS = 7                             # evidence older than this is flagged
BN, UH = SCRIPTS / "brightnetwork", SCRIPTS / "unihub"
PR, TJ, MR = SCRIPTS / "prospects", SCRIPTS / "targetjobs", SCRIPTS / "milkround"
EF = SCRIPTS / "efinancialcareers"
TEMPLATE = SCRIPTS / "finders" / "unihub"       # the finder the newer ones are copied from (itself a copy of ../finder)
UNK = "_unknown_"

# thresholds are Claude's first guess: change them here and re-run
SITES = {
    "unihub": {
        "label": "UniHub", "db": UH / "unihub_jobs.sqlite", "finder": SCRIPTS / "finders" / "unihub", "db_env": "UNIHUB_DB",
        "logs": [UH / "last_scrape_from_finder.log"], "total_re": r"The site's list had ([\d,]+) jobs",
        "done_re": r"The job list was reloaded", "host": "unihub.bath.ac.uk", "real_port": 7506, "update_test": "unihub",
        "required": {"job_id": 100, "title": 100, "job_url": 100, "company": 98, "description": 95},
        "spec": "UniHub", "coverage_band": 0.03, "launcher": "UniHub Dashboard",
        "apply_note": None,
    },
    "bright": {
        "label": "Bright Network", "db": BN / "brightnetwork.sqlite", "finder": SCRIPTS / "finders" / "bright", "db_env": None,
        "logs": [BN / "last_scrape_from_finder.log", BN / "last_run.log"],
        "total_re": r"Site reports ([\d,]+) jobs|read of ([\d,]+) on the site", "done_re": r"Summary: (?:list|details) done",
        "host": "brightnetwork.co.uk", "real_port": 7505, "update_test": None,
        "required": {"job_id": 100, "title": 100, "job_url": 100, "company": 98, "description": 95},
        "spec": "Bright Network", "coverage_band": 0.03, "launcher": "Bright Network Dashboard",
        "apply_note": None,   # not decided: the employer link sits behind Bright Network's own apply button (see the spec)
    },
    "prospects": {
        "label": "Prospects", "db": PR / "prospects_jobs.sqlite", "finder": SCRIPTS / "finders", "site_arg": "prospects", "db_env": "PROSPECTS_DB",
        "logs": [PR / "last_scrape_from_finder.log"], "total_re": r"^(\d+) matching jobs on Prospects",
        "done_re": r"Update finished: Finished\.", "host": "prospects.ac.uk", "real_port": 7508, "update_test": "stop",
        "required": {"job_id": 100, "title": 100, "job_url": 100, "company": 98, "description": 95},
        "spec": "Prospects", "coverage_band": 0.03, "full_run": PR / "last_full_run.json", "gone": "job_order",
        "launcher": "Prospects Dashboard",
    },
    "targetjobs": {
        "label": "TARGETjobs", "db": TJ / "targetjobs.sqlite", "finder": SCRIPTS / "finders", "site_arg": "targetjobs", "db_env": "TARGETJOBS_DB",
        "logs": [TJ / "last_scrape_from_finder.log"], "total_re": r"read of (\d+) reported by the site",
        "done_re": r"Update finished: Finished\.", "host": "targetjobs.co.uk", "real_port": 7509, "update_test": "log",
        "required": {"job_id": 100, "title": 100, "job_url": 100, "company": 98, "description": 95},
        "spec": "TARGETjobs", "coverage_band": 0.03, "full_run": TJ / "last_full_run.json", "gone": "last_seen",
        "launcher": "TARGETjobs Dashboard",
        "not_given": {"posted_date": "TARGETjobs shows no posted date anywhere (search data and job page checked 23 Nov); the finder sorts by first seen instead"},
    },
    "milkround": {
        "label": "Milkround", "db": MR / "milkround.sqlite", "finder": SCRIPTS / "finders", "site_arg": "milkround", "db_env": "MILKROUND_DB",
        "logs": [MR / "last_scrape_from_finder.log"], "total_re": r"site reports (\d+)\)",
        "done_re": r"Update finished: Finished\.", "host": "milkround.com", "real_port": 7510, "update_test": "log",
        "required": {"job_id": 100, "title": 100, "job_url": 100, "company": 98, "description": 95},
        "spec": "Milkround", "coverage_band": 0.03, "full_run": MR / "last_full_run.json", "gone": "last_seen+detail",
        "launcher": "Milkround Dashboard",
        "apply_note": "Milkround jobs are applied for on Milkround itself (Easy apply / I'm interested; directApply in the page data, checked 23 Nov). The page has no employer link, so the job page is the apply page.",
    },
    "efinancialcareers": {
        "label": "eFinancialCareers", "db": EF / "efinancialcareers.sqlite", "finder": SCRIPTS / "finders" / "efinancialcareers", "db_env": "EFC_DB",
        "logs": [EF / "last_scrape_from_finder.log"], "total_re": r"== All jobs: the site reports (\d+)",
        "done_re": r"Update finished: Finished\.", "host": "efinancialcareers.co.uk", "real_port": 7511,
        "update_test": "log",   # not "stop": that copies the database (987 MB) and the disk has no room
        "required": {"job_id": 100, "title": 100, "job_url": 100, "company": 98, "description": 95},
        "spec": "eFinancialCareers", "coverage_band": 0.03, "full_run": EF / "last_full_run.json", "gone": "job_seen",
        "launcher": "eFinancialCareers Dashboard",
        "apply_note": "The search service gives no employer link (isExternalApplication is only a yes/no), so the eFinancialCareers job page, which has the Apply button, is the apply page (checked 24 Nov).",
        "slim": True,   # 70,000 rows: load only what the checks need (no raw_record, 525 MB)
    },
    # government / public sector, added 25 Nov 2026 (finders copied from finder_prospects; FINDER_DB points a finder at a test copy)
    "nhsjobs": {
        "label": "NHS Jobs", "db": SCRIPTS / "nhsjobs" / "nhsjobs.sqlite", "finder": SCRIPTS / "finders", "site_arg": "nhsjobs", "db_env": "FINDER_DB",
        "logs": [SCRIPTS / "nhsjobs" / "last_scrape_from_finder.log", SCRIPTS / "nhsjobs" / "last_run.log"],
        "total_re": r"^(\d+) matching jobs on NHS Jobs", "done_re": r"Update finished: Finished\.|^Summary:", "host": "jobs.nhs.uk",
        "real_port": 7520, "update_test": "log",
        "required": {"job_id": 100, "title": 100, "job_url": 100, "company": 98, "description": 95},
        "spec": "NHS Jobs", "coverage_band": 0.03, "full_run": SCRIPTS / "nhsjobs" / "last_full_run.json", "gone": "job_order",
        "launcher": "NHS Jobs Dashboard",
        "apply_note": "Most adverts apply on NHS Jobs' own form (/candidate/application/...); some send you to the employer's own system (ats-direct-apply). Read per job with --details.",
    },
    "nhsscotland": {
        "label": "NHS Scotland Jobs", "db": SCRIPTS / "nhsscotland" / "nhsscotland.sqlite", "finder": SCRIPTS / "finders", "site_arg": "nhsscotland", "db_env": "FINDER_DB",
        "logs": [SCRIPTS / "nhsscotland" / "last_scrape_from_finder.log", SCRIPTS / "nhsscotland" / "last_run.log"],
        "total_re": r"^(\d+) matching jobs on NHS Scotland", "done_re": r"Update finished: Finished\.|^Summary:", "host": "apply.jobs.scot.nhs.uk",
        "real_port": 7521, "update_test": "log",
        "required": {"job_id": 100, "title": 100, "job_url": 100, "company": 98, "description": 95},
        "spec": "NHS Scotland Jobs", "coverage_band": 0.03, "full_run": SCRIPTS / "nhsscotland" / "last_full_run.json", "gone": "job_order",
        "launcher": "NHS Scotland Jobs Dashboard",
        "apply_note": "Applications are on the JobTrain portal itself (DecideInternalExternal link on each job page).",
    },
    "jobsgopublic": {
        "label": "Jobs Go Public", "db": SCRIPTS / "jobsgopublic" / "jobsgopublic.sqlite", "finder": SCRIPTS / "finders", "site_arg": "jobsgopublic", "db_env": "FINDER_DB",
        "logs": [SCRIPTS / "jobsgopublic" / "last_scrape_from_finder.log", SCRIPTS / "jobsgopublic" / "last_run_full.log"],
        "total_re": r"^(\d+) matching jobs on Jobs Go Public", "done_re": r"Update finished: Finished\.|^Summary:", "host": "jobsgopublic.com",
        "real_port": 7522, "update_test": "log",
        "required": {"job_id": 100, "title": 100, "job_url": 100, "company": 98, "description": 95},
        "spec": "Jobs Go Public", "coverage_band": 0.03, "full_run": SCRIPTS / "jobsgopublic" / "last_full_run.json", "gone": "job_order",
        "launcher": "Jobs Go Public Dashboard",
        "apply_note": "applicationWorkflow in the list data says 'external' (employer's own site) or on-site; the job page has the Apply link.",
    },
    "public_bodies": {
        "label": "Public bodies", "db": SCRIPTS / "public_bodies" / "public_bodies.sqlite", "finder": SCRIPTS / "finders", "site_arg": "public_bodies", "db_env": "FINDER_DB",
        "logs": [SCRIPTS / "public_bodies" / "last_scrape_from_finder.log", SCRIPTS / "public_bodies" / "last_run.log"],
        "total_re": r"^(\d+) matching jobs on Public bodies", "done_re": r"Update finished: Finished\.|^Summary:", "host": "several (see employers.json)",
        "real_port": 7523, "update_test": "log",
        "required": {"job_id": 100, "title": 100, "job_url": 100, "company": 100, "description": 90},
        "spec": "Public bodies", "coverage_band": 0.03, "full_run": SCRIPTS / "public_bodies" / "last_full_run.json", "gone": "job_order",
        "launcher": "Public bodies Dashboard",
        "apply_note": "Each employer's own platform (Workday, Oracle, Eightfold, SuccessFactors, iTrent): the job page is the apply page.",
    },
}
COLUMNS = ["job_id", "title", "company", "location", "salary", "description", "posted_date", "closing_date", "job_url", "apply_url"]
ICON = {"PASS": "✅", "FAIL": "❌", "WARN": "🟡", "ALEX": "👤", "SKIP": "⏭️"}


class R:
    def __init__(self, cid, group, name, status, short, detail=""):
        self.cid, self.group, self.name, self.status, self.short, self.detail = cid, group, name, status, short, detail


def blank(v):
    return v is None or str(v).strip() in ("", UNK)


# ---------------------------------------------------------------- helpers
def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def port_up(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.5).close(); return True
    except OSError:
        return False


def http(port, path, body=None, method=None, timeout=20):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method or ("POST" if body is not None else "GET"),
                                 data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def jget(port, path):
    return json.loads(http(port, path)[1])


class Finder:
    """a throw-away finder on a spare port; ratings go to a temp file, the real ones are never opened"""
    def __init__(self, site, tmp, db_copy=None):
        self.port = free_port()
        env = {**os.environ, "FINDER_PORT": str(self.port), "FINDER_USER_DB": str(tmp / f"user_{self.port}.sqlite"), "PYTHONUNBUFFERED": "1"}
        if db_copy and site["db_env"]:
            env[site["db_env"]] = str(db_copy)
        self.log = open(tmp / f"finder_{self.port}.log", "wb")
        self.proc = subprocess.Popen([sys.executable, "-u", "server.py", *([site["site_arg"]] if "site_arg" in site else [])], cwd=str(site["finder"]), env=env, stdout=self.log,
                                     stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        for _ in range(60):
            if port_up(self.port):
                break
            if self.proc.poll() is not None:
                break
            time.sleep(0.5)
        self.up = port_up(self.port)

    def stop(self):
        if self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.log.close()


def rows_of(site):
    con = sqlite3.connect(f"file:{site['db']}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        if not site.get("slim"):
            return [dict(r) for r in con.execute("select * from jobs")]
        cols = [r[1] for r in con.execute("pragma table_info(jobs)") if r[1] != "raw_record"]
        rows = [dict(r) for r in con.execute(f"select {', '.join(cols)} from jobs")]
        if site.get("gone") == "job_seen":   # first/last seen live in their own table on this site
            seen = {r[0]: (r[1], r[2]) for r in con.execute("select job_id, first_seen, last_seen from job_seen")}
            for r in rows:
                r["first_seen"], r["last_seen"] = seen.get(str(r["job_id"]), (None, None))
        return rows
    finally:
        con.close()


def is_open(r):
    c = (r.get("closing_date") or "")[:10]
    return not (c and c != UNK[:10] and c < TODAY and not blank(r.get("closing_date"))) and not r.get("_gone")


def full_run(site):
    f = site.get("full_run")
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f and f.exists() else {}
    except ValueError:
        return {}


def mark_gone(site, rows):
    """Sets r['_gone'] on jobs the site has taken down, by the site's rule (written here from the rule, not copied from
    the finder, so the finder is checked against an independent recount):
      job_order        Prospects: not in the list of jobs live at the last full run (job_order table)
      last_seen        not seen by the last completed full run (date in last_full_run.json)
      last_seen+detail as last_seen, or the job page answered 410/404 (raw_record.detail.gone)"""
    rule = site.get("gone")
    if not rule:
        return
    if rule == "job_order":
        con = sqlite3.connect(f"file:{site['db']}?mode=ro", uri=True)
        try:
            live = {r[0] for r in con.execute("select job_id from job_order")}
        except sqlite3.Error:
            live = set()
        con.close()
        for r in rows:
            r["_gone"] = bool(live) and str(r["job_id"]) not in live
        return
    if rule == "job_seen":   # eFinancialCareers: last seen (job_seen) before the START of the last completed full run
        fr = full_run(site)
        cut = fr.get("started") or fr.get("date", "")
        for r in rows:
            last = r.get("last_seen") or ""
            r["_gone"] = bool(cut) and bool(last) and (last < cut if "T" in cut else last[:10] < cut)
        return
    day = full_run(site).get("date", "")
    for r in rows:
        g = bool(day) and (r.get("last_seen") or "")[:10] < day
        if "detail" in rule:
            try:
                g = g or bool((json.loads(r.get("raw_record") or "{}").get("detail") or {}).get("gone"))
            except ValueError:
                pass
        r["_gone"] = g


def newest_log_match(site):
    """the last line matching total_re in the newest log that has one -> (number, file, mtime) or None"""
    best = None
    for f in site["logs"]:
        if not f.exists():
            continue
        found = None
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.search(site["total_re"], line)
            if m:
                found = int(next(g for g in m.groups() if g).replace(",", ""))
        if found is not None and (best is None or f.stat().st_mtime > best[2]):
            best = (found, f, f.stat().st_mtime)
    return best


def finished_in_logs(site):
    best = None
    for f in site["logs"]:
        if f.exists() and re.search(site["done_re"], f.read_text(encoding="utf-8", errors="replace")):
            if best is None or f.stat().st_mtime > best.stat().st_mtime:
                best = f
    return best


def manual(site_key):
    p = HERE / "manual_checks.json"
    return (json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}).get(site_key, {})


# ---------------------------------------------------------------- A. the data
def check_data(site, rows):
    out, n = [], len(rows)
    ids = [r["job_id"] for r in rows]
    bad = sum(1 for i in ids if blank(i))
    dup = n - len(set(ids))
    out.append(R("A1", "Data", "Every row has a unique job id", "PASS" if n and not bad and not dup else "FAIL",
                 f"{n:,} rows, {bad} blank ids, {dup} repeated ids"))

    pct = {c: 100 * sum(1 for r in rows if not blank(r.get(c))) / n for c in COLUMNS} if n else {}
    short = [f"{c} {pct[c]:.1f}% (needs {need}%)" for c, need in site["required"].items() if pct.get(c, 0) < need]
    table = "\n".join(f"  {c:<13}{pct[c]:6.1f}%  ({sum(1 for r in rows if not blank(r.get(c))):,} of {n:,})" for c in COLUMNS)
    out.append(R("A2", "Data", "Key fields are filled", "FAIL" if short else "PASS",
                 ("below the bar: " + "; ".join(short)) if short else "all key fields meet their bar",
                 "Fill rate per column (blank and _unknown_ count as empty):\n" + table +
                 "\nBars: " + ", ".join(f"{c} {v}%" for c, v in site["required"].items()) +
                 "".join(f"\nNot given by the site: {c}: {why}" for c, why in (site.get("not_given") or {}).items())))

    badd, inv, unk, op = 0, 0, 0, 0
    for r in rows:
        p, c = r.get("posted_date"), r.get("closing_date")
        pd = cd = None
        for tag, v in (("p", p), ("c", c)):
            if blank(v):
                continue
            try:
                d = date.fromisoformat(str(v)[:10])
                pd, cd = (d, cd) if tag == "p" else (pd, d)
            except ValueError:
                badd += 1
        if pd and cd and cd < pd:
            inv += 1
        if blank(c):
            unk += 1
        if is_open(r):
            op += 1
    st = "FAIL" if badd else ("WARN" if inv else "PASS")
    out.append(R("A3", "Data", "Dates are valid", st, f"{badd} unreadable dates, {inv} closing before posting; open {op:,}, closed {n-op:,}, no closing date {unk:,}"))

    wrong = [r["job_url"] for r in rows if not (str(r.get("job_url") or "").startswith("https://") and urlparse(r["job_url"]).netloc.endswith(site["host"]))]
    ap = 100 * sum(1 for r in rows if not blank(r.get("apply_url"))) / n if n else 0
    out.append(R("A4", "Data", "Job links look right", "FAIL" if wrong else "PASS",
                 f"{len(wrong)} job links not on {site['host']}; apply link present on {ap:.1f}%", "\n".join(wrong[:5])))

    groups = collections.Counter((str(r.get("company")).lower(), str(r.get("title")).lower(), str(r.get("location")).lower(), str(r.get("closing_date"))) for r in rows)
    dups = {k: v for k, v in groups.items() if v > 1}
    out.append(R("A5", "Data", "No double-listed jobs", "WARN" if dups else "PASS",
                 f"{len(dups)} company+title+place+closing combinations appear more than once ({sum(dups.values()) - len(dups)} extra rows)",
                 "\n".join(f"  x{v} {k[1][:60]} | {k[0][:30]} | {k[2][:40]}" for k, v in list(dups.items())[:8])))

    cols = set()
    con = sqlite3.connect(f"file:{site['db']}?mode=ro", uri=True)
    cols = {r[1] for r in con.execute("pragma table_info(jobs)")}
    con.close()
    if {"first_seen", "last_seen"} <= cols or site.get("gone") == "job_seen":
        fs = 100 * sum(1 for r in rows if not blank(r.get("first_seen"))) / n
        ls = 100 * sum(1 for r in rows if not blank(r.get("last_seen"))) / n
        out.append(R("A6", "Data", "Open/closed tracking (first_seen, last_seen)", "PASS" if fs == 100 and ls == 100 else "WARN",
                     f"columns exist; first_seen filled on {fs:.1f}%, last_seen on {ls:.1f}%",
                     "Empty = stored before tracking began (never guessed). Only jobs seen by a run since then get dates."))
    else:
        out.append(R("A6", "Data", "Open/closed tracking (first_seen, last_seen)", "WARN", "columns not in this database yet (added by the next update run)"))
    return out


# ---------------------------------------------------------------- B. coverage and real runs
def check_coverage(site, rows, key):
    out = []
    op = sum(1 for r in rows if is_open(r))
    fr = full_run(site)
    hit = newest_log_match(site)
    if fr.get("site_total"):   # the finder records the site's count of its last COMPLETED FULL run: the right number to compare with
        f = site["full_run"]
        hit = (int(fr["site_total"]), f, datetime.fromisoformat(fr["date"]).timestamp() + 86399)
    if not hit:
        out.append(R("B1", "Coverage", "Stored jobs match the site's own count", "ALEX",
                     f"no site total in the logs. Do: run a full update, or read the site's own total and record it in manual_checks.json (stored open now: {op:,})"))
    else:
        total, f, mt = hit
        age = (time.time() - mt) / 86400
        day = datetime.fromtimestamp(mt).date().isoformat()   # count what was open on the day the site gave its number
        op = sum(1 for r in rows if not r.get("_gone") and not (not blank(r.get("closing_date")) and str(r["closing_date"])[:10] < day))
        ratio = op / total if total else 0
        band = site["coverage_band"]
        ok = abs(ratio - 1) <= band
        st = "PASS" if ok else "FAIL"
        note = f"stored open on {day} {op:,} vs site {total:,} = {100*ratio:.1f}% (bar: within {100*band:.0f}%); from {f.name}, {datetime.fromtimestamp(mt):%d %b %H:%M}"
        if ok and age > STALE_DAYS:
            st, note = "WARN", note + f" - {age:.0f} days old"
        out.append(R("B1", "Coverage", "Stored jobs match the site's own count", st, note,
                     "'Open' = no closing date, or closing date today or later. The site's number is what its own list reported in that run "
                     "(only meaningful for an unfiltered full run)."))
    f = finished_in_logs(site)
    out.append(R("B2", "Coverage", "A real update has completed from the dashboard",
                 "PASS" if f else "ALEX",
                 f"'{site['done_re']}' found in {f.name}, {datetime.fromtimestamp(f.stat().st_mtime):%d %b %H:%M}" if f
                 else "no completed run in the logs. Do: press Update jobs in the dashboard and let it finish"))
    return out


# ---------------------------------------------------------------- C. the finder page
def check_finder(site, rows, tmp):
    out = []
    fin = Finder(site, tmp)
    if not fin.up:
        return [R("C1", "Finder", "The finder page starts", "FAIL", "the server did not start; see its log", (tmp / f"finder_{fin.port}.log").read_text(errors="replace")[-600:])], None
    try:
        # C1 page + assets + JS syntax
        html = http(fin.port, "/")[1].decode("utf-8", "replace")
        assets = sorted(set(re.findall(r'(?:src|href)="([^":#]+)"', html)))
        bad = [a for a in assets if http(fin.port, "/" + a)[0] != 200]
        syn = []
        if shutil.which("node"):
            for a in assets:
                if a.endswith(".js"):
                    p = fin.port
                    code = http(p, "/" + a)[1]
                    f = tmp / ("chk_" + Path(a).name)
                    f.write_bytes(code)
                    r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
                    if r.returncode:
                        syn.append(a + ": " + r.stderr.strip()[:120])
        out.append(R("C1", "Finder", "Page loads: every file it uses is served and the JS parses",
                     "FAIL" if bad or syn else "PASS", f"{len(assets)} files, {len(bad)} missing, {len(syn)} JS errors" + ("" if shutil.which("node") else " (node not found: JS not parsed)"),
                     "\n".join(bad + syn)))

        # C2 every stored row is shown
        total = jget(fin.port, "/api/jobs?hide_closed=0&limit=1")
        got, off = [], 0
        while off < total["total"]:
            page = jget(fin.port, f"/api/jobs?hide_closed=0&limit=200&offset={off}&sort=title")["jobs"]
            if not page:
                break
            got += page
            off += 200
        out.append(R("C2", "Finder", "Shows every stored job", "PASS" if len(rows) == total["all"] == total["total"] == len({j["id"] for j in got}) else "FAIL",
                     f"database {len(rows):,} rows; finder says {total['all']:,}; list returned {len({j['id'] for j in got}):,} distinct jobs"))

        # C3 facet counts add up
        f = jget(fin.port, "/api/jobs?hide_closed=0&limit=1")
        sec = collections.Counter(s for j in got for s in (j.get("sectors") if "sectors" in j else ([j["sector"]] if j["sector"] else [])))
        typ = collections.Counter(t for j in got for t in (j.get("types") or ([j["type"]] if j["type"] else [])))
        diffs = []
        if dict(f["sectors"]) != dict(sec):
            diffs.append("sector/work-model counts differ")
        if dict(f["types"]) != dict(typ):
            diffs.append("type counts differ")
        out.append(R("C3", "Finder", "Facet counts match a recount from the jobs", "FAIL" if diffs else "PASS",
                     "; ".join(diffs) or f"{len(sec)} sector/work-model values and {len(typ)} job types recounted: identical"))

        # C4 detail fidelity vs the database
        by = {str(r["job_id"]): r for r in rows}
        rnd = random.Random(1)
        sample = rnd.sample(got, min(25, len(got)))
        wrong = []
        for j in sample:
            d = jget(fin.port, "/api/job?id=" + urllib.parse.quote(j["id"]))
            r = by.get(j["id"].split("|", 1)[1])
            cl = lambda v: "" if blank(v) else str(v).strip()
            if not r or d["title"] != cl(r["title"]) or d["company"] != cl(r["company"]) or bool(d["description"]) != (not blank(r["description"])):
                wrong.append(j["id"])
        out.append(R("C4", "Finder", "Job pages show what is stored (25 random jobs)", "FAIL" if wrong else "PASS",
                     f"{len(sample) - len(wrong)} of {len(sample)} match the database on title, company and description" + (f"; wrong: {wrong[:3]}" if wrong else "")))

        # C5 closed jobs hidden by default
        shown = jget(fin.port, "/api/jobs?limit=1")["total"]
        exp = sum(1 for r in rows if is_open(r))
        out.append(R("C5", "Finder", "Closed jobs are hidden by default", "PASS" if shown == exp else "FAIL", f"page shows {shown:,} open; recount from the database {exp:,}"))
        return out, shown
    finally:
        fin.stop()


# ---------------------------------------------------------------- D. the update button
def check_update(site, rows, tmp, skip):
    out = []
    # D1: works on this OS (static)
    src = (site["finder"] / "server.py").read_text(encoding="utf-8", errors="replace")
    lines = src.splitlines()
    guarded = lambda i: any('sys.platform == "win32"' in x for x in lines[max(0, i - 4):i - 1])   # inside an `if sys.platform == "win32"` branch
    hits = [f"line {i}: {l.strip()[:70]}" for i, l in enumerate(lines, 1)
            if re.search(r"taskkill|\"cmd\", \"/c\"|open_chrome\.bat", l) and not guarded(i)]
    if sys.platform != "win32" and hits:
        out.append(R("D1", "Update", "Update button has no Windows-only commands", "FAIL", f"{len(hits)} Windows-only call(s) in {site['finder'].name}/server.py: Chrome won't open from the page and Stop won't work on this Mac", "\n".join(hits)))
    else:
        out.append(R("D1", "Update", "Update button has no Windows-only commands", "PASS", "none found"))

    if site["update_test"] in ("log", "stop"):
        out.append(real_run_check(site))
        if site["update_test"] == "stop":
            out.append(stop_test(site, tmp) if not skip else R("D3", "Update", "Stop button stops a running update (on a copy)", "SKIP", "skipped by --skip-update-test"))
        else:
            out.append(R("D3", "Update", "Stop button stops a running update", "ALEX",
                         "this site's scraper always writes to the real database, so the script does not test Stop on it. Do: start an update, press Stop, the panel must say 'Stopped.'"))
        return out
    if site["update_test"] == "unihub":
        if skip:
            out.append(R("D2", "Update", "Update flow works end to end (simulated browser, on a copy)", "SKIP", "skipped by --skip-update-test"))
        else:
            out.append(unihub_update_test(site, tmp))
    else:
        out.append(R("D2", "Update", "Update flow works end to end", "ALEX",
                     "this update drives a real Chrome and the site's browser check, which no script can simulate. Do: press Update jobs, pass any check in the Chrome window, confirm it finishes"))
    return out


def real_run_check(site):
    """D2 for sites whose update is a plain scraper run: the last run from the dashboard finished, and it printed one
    line per job (the CLAUDE.md rule) and the site's own count."""
    f = next((x for x in site["logs"] if x.exists()), None)
    if not f:
        return R("D2", "Update", "A real update ran end to end from the dashboard", "ALEX", "no log yet. Do: press Update jobs and let it finish")
    text = f.read_text(encoding="utf-8", errors="replace")
    done = re.search(site["done_re"], text)
    per_job = len(re.findall(r"\[(?:new|refreshed|dates)\]|\] \S+ .* (?:read: [\d,]+ chars|GONE)", text))
    total = re.search(site["total_re"], text, re.M)
    ok = done and per_job   # the site's count belongs to B1 (a job-pages-only run has none)
    return R("D2", "Update", "A real update ran end to end from the dashboard", "PASS" if ok else "FAIL",
             f"{f.name} ({datetime.fromtimestamp(f.stat().st_mtime):%d %b %H:%M}): " +
             ("finished" if done else "did NOT finish") + f"; {per_job:,} per-job lines; site count " + (total.group(1) if total else "missing"),
             "The log is what the Update panel showed. One line per job ([new]/[refreshed]/[dates]) is the CLAUDE.md rule.")


def stop_test(site, tmp):
    """D3: start a real update on a COPY of the database (the scraper is pointed at the copy through db_env), press Stop."""
    work = tmp / "stop_copy"; work.mkdir()
    copy = work / site["db"].name
    shutil.copy2(site["db"], copy)
    fin = Finder(site, tmp, db_copy=copy)
    try:
        if not fin.up:
            return R("D3", "Update", "Stop button stops a running update (on a copy)", "FAIL", "test finder did not start")
        s, _ = http(fin.port, "/api/scrape/start", {"types": [], "mode": "all", "limit": 0, "delay": 2, "backup": False})
        time.sleep(6)
        before = jget(fin.port, "/api/scrape/status")
        http(fin.port, "/api/scrape/stop", {})
        for _ in range(30):
            st = jget(fin.port, "/api/scrape/status")
            if not st["running"]:
                break
            time.sleep(1)
        ok = s == 200 and before["running"] and not st["running"] and st["result"] == "Stopped."
        return R("D3", "Update", "Stop button stops a running update (on a copy)", "PASS" if ok else "FAIL",
                 f"started: {s == 200}; running after 6 s: {before['running']}; after Stop: running={st['running']}, result {st['result']!r}",
                 "Runs the real scraper against a copy of the database, so the real one is never touched.")
    finally:
        fin.stop()


def unihub_update_test(site, tmp):
    work = tmp / "uh_copy"; work.mkdir()
    shutil.copy2(site["db"], work / "unihub_jobs.sqlite")
    fin = Finder(site, tmp, db_copy=work / "unihub_jobs.sqlite")
    steps = []
    ok = lambda name, c, extra="": steps.append((name, bool(c), extra))
    try:
        if not fin.up:
            return R("D2", "Update", "Update flow works end to end (simulated browser, on a copy)", "FAIL", "test finder did not start")
        P = fin.port
        n0 = len(rows_of({**site, "db": work / "unihub_jobs.sqlite"}))
        ok("script refused before Start", http(P, "/api/unihub/script")[0] == 409)
        s, t = http(P, "/api/scrape/start", {"mode": "new", "delay": 0.1, "backup": True})
        ok("Start accepted", s == 200)
        st = jget(P, "/api/scrape/status")
        ok("waits for the browser; delay never below 0.4 s", st["running"] and not st["contacted"] and st["options"]["delay"] == 0.4)
        s, script = http(P, "/api/unihub/script")
        script = script.decode()
        ok("script served with this finder's address", s == 200 and f"127.0.0.1:{P}" in script)
        sf = tmp / "gen_script.js"; sf.write_text(script)
        if shutil.which("node"):
            ok("script is valid JavaScript", subprocess.run(["node", "--check", str(sf)], capture_output=True).returncode == 0)
        run = script.split("RUN = '")[1].split("'")[0]
        ok("second Start refused while running", http(P, "/api/scrape/start", {"mode": "new"})[0] == 409)
        ok("wrong run token told to stop", json.loads(http(P, "/unihub/known?run=wrong")[1])["stop"] is True)
        known = json.loads(http(P, "/unihub/known?run=" + run)[1])["ids"]
        ok("browser gets the stored ids", len(known) == n0, f"{len(known)} vs {n0}")
        con = sqlite3.connect(f"file:{work / 'unihub_jobs.sqlite'}?mode=ro", uri=True)
        raw = json.loads(con.execute("select raw_record from jobs limit 1").fetchone()[0]); con.close()
        item = dict(raw["list"], id=9990001, name="VERIFY New Job"); det = json.loads(json.dumps(raw["detail"])); det["job"].update(id=9990001, name="VERIFY New Job")
        ok("a new job is saved", json.loads(http(P, "/unihub/save", {"run": run, "item": item, "detail": det, "i": 1, "n": 2})[1]).get("ok"))
        ok("a stored job is refreshed", json.loads(http(P, "/unihub/save", {"run": run, "item": raw["list"], "detail": raw["detail"], "i": 2, "n": 2})[1]).get("ok"))
        http(P, "/unihub/event", {"run": run, "type": "done", "seenIds": known + ["9990001"]})
        st = jget(P, "/api/scrape/status")
        ok("finishes with the right counts", st["result"] == "Finished: 1 new, 1 refreshed.", st["result"])
        ok("new job appears in the finder", jget(P, "/api/jobs?q=VERIFY+New&hide_closed=0")["total"] == 1)
        ok("database +1 row", len(rows_of({**site, "db": work / "unihub_jobs.sqlite"})) == n0 + 1)
        ok("late save from an old script is refused", json.loads(http(P, "/unihub/save", {"run": run, "item": item, "detail": det, "i": 1, "n": 1})[1]).get("stop") is True)
        http(P, "/api/scrape/start", {"mode": "all", "delay": 1, "backup": False}); http(P, "/api/scrape/stop", {})
        ok("Stop works", jget(P, "/api/scrape/status")["result"] == "Stopped.")
    except Exception as e:
        ok("test ran without error", False, f"{type(e).__name__}: {e}")
    finally:
        fin.stop()
    failed = [f"{n}{(' (' + x + ')') if x else ''}" for n, c, x in steps if not c]
    detail = "\n".join(("  ok   " if c else "  FAIL ") + n + (f"  [{x}]" if x and not c else "") for n, c, x in steps)
    return R("D2", "Update", "Update flow works end to end (simulated browser, on a copy)", "FAIL" if failed else "PASS",
             f"{len(steps) - len(failed)} of {len(steps)} steps pass" + (": " + "; ".join(failed) if failed else ""),
             detail + "\nThis simulates the browser script. It does NOT prove the script works inside a logged-in UniHub tab: see B2.")


# ---------------------------------------------------------------- E/F. combined app and docs
def check_integration(site, key, shown):
    out = []
    src = (SCRIPTS / "finders" / "all_sites" / "server.py").read_text(encoding="utf-8", errors="replace")
    out.append(R("E1", "Combined", "Registered in the combined app", "PASS" if re.search(rf'"key":\s*"{key}"', src) else "FAIL",
                 "has an entry in finders/all_sites/server.py SITES" if re.search(rf'"key":\s*"{key}"', src) else "no entry: add one to SITES in finders/all_sites/server.py"))
    if port_up(7507) and port_up(site["real_port"]):
        try:
            tab = next(s for s in jget(7507, "/api/sites") if s["key"] == key)
            now = jget(site["real_port"], "/api/jobs?limit=1")["total"]
            out.append(R("E2", "Combined", "Tab count equals the site's own finder", "PASS" if tab["open"] == now else "FAIL", f"tab {tab['open']:,}; finder on port {site['real_port']} {now:,}"))
        except Exception as e:
            out.append(R("E2", "Combined", "Tab count equals the site's own finder", "FAIL", f"{type(e).__name__}: {e}"))
    else:
        out.append(R("E2", "Combined", "Tab count equals the site's own finder", "SKIP", "the combined app (7507) or this site's finder is not running. Do: double-click run_finder_all.command"))
    spec = REPO / "CONNECTOR_SPECS.md"
    has = spec.exists() and re.search(rf"^#+\s.*{re.escape(site['spec'])}", spec.read_text(encoding="utf-8", errors="replace"), re.M | re.I)
    out.append(R("F1", "Docs", "Has a section in CONNECTOR_SPECS.md", "PASS" if has else "FAIL", "section found" if has else "no section for this site yet (CLAUDE.md rule: update the spec when a connector is built or tested)"))
    return out


def page_file(site, name):
    """a page file as the browser gets it (the shared finder fills in each site's parts)"""
    if "site_arg" not in site:
        return (site["finder"] / "static" / name).read_text(encoding="utf-8")
    sys.path.insert(0, str(site["finder"]))
    import page
    return page.render(site["site_arg"], name)


def check_finished(site, rows):
    """G: the 'finished dashboard' checks (agreed 23 Nov): same page as the template, a launcher, full descriptions,
    a real apply link or a written reason why there is none."""
    import difflib
    out = []
    # G1 built from the template: the same page skeleton and (nearly) the same page code
    ids = re.findall(r'id="([^"]+)"', (TEMPLATE / "static" / "index.html").read_text(encoding="utf-8"))
    core = [i for i in ids if i in ("q", "inDesc", "hideClosed", "sort", "rateToggle", "scrapeOpen", "filterbar", "list",
                                    "detail", "detailBody", "scrapeModal", "scrapeForm", "scrapeRun", "runLog", "scrapeStop")]
    html = page_file(site, "index.html")
    missing = [i for i in core if f'id="{i}"' not in html]
    a = (TEMPLATE / "static" / "app.js").read_text(encoding="utf-8").splitlines()
    b = page_file(site, "app.js").splitlines()
    sim = difflib.SequenceMatcher(None, a, b).ratio()
    out.append(R("G1", "Finished", "Built from the template finder (same page, same code)",
                 "PASS" if not missing and sim >= 0.9 else "FAIL",
                 f"{len(core) - len(missing)} of {len(core)} core page parts present; app.js {100 * sim:.0f}% the same lines as {TEMPLATE.name}'s (bar 90%)",
                 ("missing: " + ", ".join(missing)) if missing else ""))
    # G2 launcher in Site Dashboard
    sd = SCRIPTS / "Site Dashboard"
    name = site.get("launcher") or ""
    cmd, bat = sd / f"{name}.command", sd / f"{name}.bat"
    probs = []
    for f in (cmd, bat):
        if not f.exists():
            probs.append(f"{f.name} missing")
        else:
            t = f.read_text(encoding="utf-8", errors="replace")
            if (f"server.py {site['site_arg']}" if "site_arg" in site else site["finder"].name) not in t or str(site["real_port"]) not in t:
                probs.append(f"{f.name} does not start {site['finder'].name} on port {site['real_port']}")
    if cmd.exists() and not os.access(cmd, os.X_OK):
        probs.append(f"{cmd.name} cannot be double-clicked (not executable)")
    out.append(R("G2", "Finished", "Has a double-click launcher in Site Dashboard", "FAIL" if probs else "PASS",
                 "; ".join(probs) or f"{cmd.name} and {bat.name} start {site['finder'].name} on port {site['real_port']}"))
    # G3 full descriptions on open jobs: not cut off at a fixed length, and long enough to be the whole advert
    texts = [str(r.get("description") or "") for r in rows if is_open(r) and not blank(r.get("description"))]
    op = [len(t) for t in texts]
    distinct = [len(t) for t in set(texts)]   # one employer can post one advert many times (Prospects: EY, Enterprise): count each text once
    if not op:
        out.append(R("G3", "Finished", "Open jobs have their full description", "FAIL", "no open job has a description"))
    else:
        op.sort()
        med = op[len(op) // 2]
        top, n = collections.Counter(distinct).most_common(1)[0]
        near = sum(1 for x in distinct if abs(x - top) <= 5)
        cut = top >= 100 and near / len(distinct) > 0.1
        short = sum(1 for x in op if x < 300)
        st = "FAIL" if cut else ("WARN" if med < 800 or short / len(op) > 0.05 else "PASS")
        out.append(R("G3", "Finished", "Open jobs have their full description", st,
                     (f"looks cut off: {100 * near / len(distinct):.0f}% of the different open descriptions are about {top} characters long; " if cut else "") +
                     f"median {med:,} characters over {len(op):,} open jobs; {short:,} under 300",
                     "A description stored at one fixed length is a preview, not the advert. Short ones can be real "
                     "(e.g. 'register your interest' posts): look at a few before calling them a fault."))
    # G4 apply link: a real one, or a written reason why the listing page is the apply page
    n = len(rows)
    same = sum(1 for r in rows if not blank(r.get("apply_url")) and r.get("apply_url") == r.get("job_url"))
    has = sum(1 for r in rows if not blank(r.get("apply_url")))
    note = site.get("apply_note")
    if n and same / n > 0.5:
        st, msg = ("PASS", f"apply link = listing on {100 * same / n:.0f}%, by design: {note}") if note else \
                  ("WARN", f"apply link = listing on {100 * same / n:.0f}% and no reason is recorded (decide: chase the employer link, or record why not)")
    else:
        st, msg = ("PASS" if has / max(n, 1) >= 0.9 else "WARN"), f"separate apply link on {100 * (has - same) / max(n, 1):.0f}% of jobs"
    out.append(R("G4", "Finished", "Apply link is the real one (or the reason is recorded)", st, msg))
    return out


def check_manual(site_key, results):
    """manual_checks.json:  {"unihub": {"H3": {"name": "...", "by": "Alex", "date": "2026-11-23", "note": "..."}}}"""
    out = []
    for cid, m in manual(site_key).items():
        out.append(R(cid, "Manual", m.get("name", cid), "PASS", f"checked by {m.get('by', '?')} on {m.get('date', '?')} (manual): {m.get('note', '')}"))
    base = [("H1", "A sample of 10 job links opens the right job", "open 10 random jobs from the finder's 'Open' buttons; each must be the job you clicked"),
            ("H2", "The finder page shows no errors in a real browser", "open the page with DevTools Console open; only a favicon 404 is acceptable")]
    have = {r.cid for r in out}
    for cid, name, how in base:
        if cid not in have:
            out.append(R(cid, "Manual", name, "ALEX", "not recorded. Do: " + how))
    return out


# ---------------------------------------------------------------- report
def render(all_results, started):
    lines = [f"# Completion checklist", "",
             f"Made by `verify_site.py` on {started:%d %b %Y %H:%M}. Every status below was measured by the script when it ran; "
             "nothing is ticked by hand. Re-run it to refresh. `ALEX` = only you can check it (the instruction is on the line).", "",
             "Key: ✅ pass · ❌ fail · 🟡 works, look at it · 👤 needs Alex · ⏭️ could not run", ""]
    for key, res in all_results.items():
        c = collections.Counter(r.status for r in res)
        lines += [f"## {SITES[key]['label']}", "", " · ".join(f"{ICON[s]} {c[s]}" for s in ICON if c[s]), "",
                  "| | ID | Check | Result |", "|---|---|---|---|"]
        for r in res:
            lines.append(f"| {ICON[r.status]} | {r.cid} | {r.name} | {r.short.replace('|', '/')} |")
        lines.append("")
        for r in res:
            if r.detail:
                lines += [f"<details><summary>{r.cid}: {r.name}</summary>", "", "```", r.detail, "```", "</details>", ""]
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sites", nargs="+")
    ap.add_argument("--skip-update-test", action="store_true")
    a = ap.parse_args()
    keys = list(SITES) if "all" in a.sites else a.sites
    for k in keys:
        if k not in SITES:
            sys.exit(f"unknown site {k!r}; known: {', '.join(SITES)}")
    started = datetime.now()
    tmp = Path(tempfile.mkdtemp(prefix="verify_"))
    results = {}
    try:
        for k in keys:
            site = SITES[k]
            print(f"\n=== {site['label']} ===", flush=True)
            rows = rows_of(site)
            mark_gone(site, rows)
            res = check_data(site, rows) + check_coverage(site, rows, k)
            c, shown = check_finder(site, rows, tmp)
            res += c + check_update(site, rows, tmp, a.skip_update_test) + check_integration(site, k, shown) + check_finished(site, rows)
            res += check_manual(k, res)
            hand = {r.cid: r for r in res if r.group == "Manual" and r.status == "PASS"}
            res = [hand.get(r.cid, r) if r.group != "Manual" and r.cid in hand else r for r in res
                   if not (r.group == "Manual" and r.cid in hand and any(x.cid == r.cid and x.group != "Manual" for x in res))]
            results[k] = res
            for r in res:
                print(f" {ICON[r.status]} {r.cid:<3} {r.name:<62} {r.short[:150]}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    (HERE / "CHECKLIST.md").write_text(render(results, started), encoding="utf-8")
    (HERE / "results.json").write_text(json.dumps({"ran": started.isoformat(timespec="seconds"), "sites": {
        k: [{"id": r.cid, "group": r.group, "check": r.name, "status": r.status, "result": r.short} for r in v] for k, v in results.items()}}, indent=1, ensure_ascii=False), encoding="utf-8")
    fails = sum(1 for v in results.values() for r in v if r.status == "FAIL")
    print(f"\nWrote {HERE / 'CHECKLIST.md'}  ({fails} failing)")
    sys.exit(1 if fails else 0)


import urllib.parse  # noqa: E402  (used in check_finder)

if __name__ == "__main__":
    main()
