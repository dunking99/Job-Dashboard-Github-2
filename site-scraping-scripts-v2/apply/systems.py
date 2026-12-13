"""Systems page for Apply Desk (/systems): which application systems can be filled, how far each one really gets, what
the owner must do first, what broke last time, and a safe way to test one.  Logic lives here; desk.py only has the nav
item, the routes and the imports.  Standard library + Playwright (through apply.py) only.

Honesty rules the page keeps (see ladder()):
  Ran   = a row in a database says it happened (fill_runs / fills / questions / system_tests on a real address);
  Noted = written in FILLERS.md or HANDOVER_fillers.md (25 Nov); the quote is checked against the file on every load;
  Never tried = neither.  A rung is never shown as working without Ran or Noted.
Test runs (apply.py fill --test) are kept apart: they live in desk.sqlite.system_tests, never in fill_runs/fills, never
change a job's status and never appear as an application.
"""
import html
import json
import os
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
e = html.escape
D = None                                   # the desk module (set by install)
TEST_LIMIT_S = int(os.environ.get("SYSTEMS_TEST_LIMIT", "180"))
RUNS_DIR = Path(os.environ.get("SYSTEMS_RUNS_DIR") or Path(tempfile.gettempdir()) / "apply-desk-system-tests")
RUNGS = [("questions", "Questions read"), ("opened", "Form opened"), ("page1", "Page 1 filled"),
         ("signin", "Past sign-in"), ("later", "Later pages filled"), ("ready", "Ready to submit")]
LEGACY_TEST_VALUES = ("test.person@example.com",)          # what applicant.test.json types; marks old test rows
OPTIONAL_KEYS = ["address_line1", "address_line2", "postcode", "county", "nationality", "current_employer", "current_title",
                 "date_of_birth", "secondary_school", "phone_type", "gender", "ethnicity", "disability"]   # FILLERS.md
DOCS = ["FILLERS.md", "HANDOVER_fillers.md"]

# ---------------------------------------------------------------- what the two notes files say (each quote is verified)
NOTED = {
    "greenhouse": {"opened": ("FILLERS.md", "yes (QRT, Qube)"), "page1": ("FILLERS.md", "yes (QRT, Qube)"),
                   "ready": ("HANDOVER_fillers.md", "Submit was not pressed")},
    "ashby": {k: ("FILLERS.md", 'stopped at "Submit Application"') for k in ("opened", "page1", "ready")},
    "lever": {k: ("FILLERS.md", "6 of 9 filled") for k in ("opened", "page1")},
    "smartrecruiters": {k: ("FILLERS.md", "page 1 (names, emails, CV, phone)") for k in ("opened", "page1")},
    "pinpoint": {k: ("FILLERS.md", "Dixon Wilson: contact, address, university") for k in ("opened", "page1")},
    "workday": {"opened": ("FILLERS.md", "Sign in with email, then stopped (BDO)")},
    "oracle": {k: ("FILLERS.md", "JPMC: Apply Now, then email filled, then stopped") for k in ("opened", "page1")},
    "icims": {k: ("FILLERS.md", "Aon: Apply, then email page filled") for k in ("opened", "page1")},
    "successfactors": {"opened": ("FILLERS.md", 'MHA: "Apply now »", then stopped at sign-in')},
    "oleeo": {"opened": ("FILLERS.md", "RSM: eligibility page read")},
    "nhsjobs": {"opened": ("FILLERS.md", "Apply for this job, then stopped at sign-in")},
}
NEEDS_NOTED = {   # system -> [(need, file, quote, text)]
    "civilservice": [("robot", "FILLERS.md", "robot check came first", "Robot check: tick it yourself in the apply Chrome")],
    "milkround": [("blocked", "FILLERS.md", '"Access Denied" in a fresh Chrome', "Site refused a fresh Chrome (\"Access Denied\"); needs a UK connection")],
    "oracle": [("code", "FILLERS.md", "Oracle emails a code", "Email code after Next: type it in the apply Chrome")],
    "oleeo": [("press", "FILLERS.md", 'press its "SUBMIT" on each page yourself', "Press the page's own SUBMIT button yourself, on every page")],
    "workable": [("link", "FILLERS.md", "often send you to another site", "jobs.workable.com listings often point to another site: use the employer's link")],
}


def _docs_text():
    out = {}
    for n in DOCS:
        try:
            out[n] = re.sub(r"\s+", " ", (HERE / n).read_text(encoding="utf-8"))
        except OSError:
            out[n] = ""
    return out


def noted_for(mod, rung, docs=None):
    """(file, quote) when the notes files still contain the quote, else None."""
    ent = NOTED.get(mod, {}).get(rung)
    if not ent:
        return None
    docs = docs or _docs_text()
    return ent if re.sub(r"\s+", " ", ent[1]) in docs.get(ent[0], "") else None


# ---------------------------------------------------------------- the lock: one Chrome, one job at a time
class ChromeLock:
    """The apply Chrome (port 9224) is shared by Auto-Fill, 'Open form and fill' and Systems tests."""

    def __init__(self):
        self._l = threading.Lock()
        self.holder = ""

    def acquire(self, who, block=False):
        ok = self._l.acquire(blocking=block)
        if ok:
            self.holder = who
        return ok

    def release(self):
        self.holder = ""
        try:
            self._l.release()
        except RuntimeError:
            pass


CHROME = ChromeLock()
RUN = {}                                    # the current / last test run (in memory); history is in system_tests
RUN_LOCK = threading.Lock()


def install(desk):
    """Called once by desk.py. Wires the lock into Auto-Fill and 'Open form and fill' so a test can never overlap them."""
    global D
    D = desk
    init_tables()
    if getattr(desk, "_systems_wired", False):
        return
    desk._systems_wired = True
    orig_item, orig_fill = desk.process_queue_item, desk.run_fill

    def process_queue_item(item):
        with _Held("auto-fill"):                 # waits while a test is running; the item stays 'pending' meanwhile
            return orig_item(item)

    def run_fill(key):
        if not CHROME.acquire("fill"):
            return 1, f"Not started: {busy_reason()} The Chrome is shared; try again when it has finished."
        try:
            return orig_fill(key)
        finally:
            CHROME.release()
    desk.process_queue_item, desk.run_fill = process_queue_item, run_fill


class _Held:
    def __init__(self, who):
        self.who = who

    def __enter__(self):
        CHROME.acquire(self.who, block=True)

    def __exit__(self, *a):
        CHROME.release()


def busy_reason():
    h = CHROME.holder
    if h == "test":
        return "A Systems test is running."
    if h == "auto-fill":
        return "The Auto-Fill worker is filling a job."
    if h:
        return "'Open form and fill' is running."
    return ""


def _db_busy():
    """Auto-Fill rows marked running in desk.sqlite (covers a worker in another process)."""
    try:
        c = _ddb()
        n = c.execute("select count(*) from auto_fill_queue where status='running'").fetchone()[0]
        c.close()
        return n > 0
    except sqlite3.Error:
        return False


# ---------------------------------------------------------------- databases
def _ddb():
    if D is not None:
        return D.ddb()
    c = sqlite3.connect(os.environ.get("DESK_DB") or HERE / "desk.sqlite", timeout=20)
    return c


def _adb():
    import apply
    return apply.db()


def _portals_path():
    return getattr(D, "PORTALS", HERE / "portals.sqlite") if D else HERE / "portals.sqlite"


def init_tables():
    c = _ddb()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS system_tests(id INTEGER PRIMARY KEY AUTOINCREMENT, started_at TEXT, finished_at TEXT,
        system TEXT, key TEXT, url TEXT, platform TEXT, outcome TEXT, status TEXT, reason TEXT, page INTEGER,
        filled INTEGER, left_count INTEGER, req_left INTEGER, final_url TEXT, fake_page INTEGER DEFAULT 0,
        is_test INTEGER DEFAULT 1, screenshot TEXT, log_tail TEXT, result_json TEXT);
    """)
    # a run that was still 'running' when the Desk stopped cannot be running now
    c.execute("update system_tests set outcome='interrupted', finished_at=? where outcome='running'", (_now(),))
    c.commit()
    c.close()


def _now():
    return datetime.now().isoformat(timespec="seconds")


# ---------------------------------------------------------------- systems
def system_defs():
    """One entry per module: id (module file), name, aliases (platform names sharing it), file, flags."""
    import importlib
    import fillers
    out = {}
    for m, plats in fillers.modules().items():
        try:
            mod = importlib.import_module(f"fillers.{m}")
        except Exception:
            continue
        name = getattr(mod, "NAME", m)
        aliases = sorted(p for p in plats if p and p != name)
        out[m] = {"id": m, "name": name if m != "employer" else "Boards & unknown links",
                  "aliases": aliases, "file": f"fillers/{m}.py", "account": bool(getattr(mod, "ACCOUNT", False)) and m != "employer",
                  "one_page": bool(getattr(mod, "ONE_PAGE", False)) or m == "greenhouse",
                  "has_read": hasattr(mod, "read"), "generic": m == "employer", "platforms": set(plats), "primary": name}
    if "greenhouse" in out:
        out["greenhouse"]["file"] = "apply.py (Greenhouse code) + fillers/greenhouse.py"
    return out


def system_of(platform):
    import fillers
    return fillers.name_for(platform)


def gather(ca=None, cd=None, portals=None):
    """Everything the page needs from the databases, in one dict. Connections can be passed in (tests)."""
    own = []
    if ca is None:
        ca = _adb()
        own.append(ca)
    if cd is None:
        cd = _ddb()
        own.append(cd)
    G = {"queue": [], "queue_built": False, "portals": {}, "q_read": {}, "runs": [], "tests": [], "blanks": {}, "boxes": {}}
    try:
        cols = [d[1] for d in cd.execute("pragma table_info(queue)")]
        G["queue"] = [dict(zip(cols, r)) for r in cd.execute("select * from queue")]
        G["queue_built"] = bool(G["queue"])
    except sqlite3.Error:
        pass
    pp = portals or _portals_path()
    try:
        p = sqlite3.connect(f"file:{pp}?mode=ro", uri=True, timeout=5)
        G["portals"] = {(a or ""): n for a, n in p.execute("select platform, count(*) from portals group by 1")}
        p.close()
    except sqlite3.Error:
        pass
    try:
        for plat, n, jobs in ca.execute("select j.platform, count(*), count(distinct q.key) from questions q join jobs j on j.key=q.key group by 1"):
            G["q_read"][plat or ""] = (n, jobs)
        legacy = {(k, r) for k, r in ca.execute(
            "select distinct key, run_at from fills where value in (%s)" % ",".join("?" * len(LEGACY_TEST_VALUES)), LEGACY_TEST_VALUES)}
        boxes = {}
        for k, r, pg, filled, tot in ca.execute("select key, run_at, page, sum(value != ''), count(*) from fills group by key, run_at, page"):
            boxes.setdefault((k, r), {})[pg] = (filled or 0, tot)
        for rid, k, r, st, why, pg, fc, lc, shot, plat, comp, title in ca.execute(
                "select r.id, r.key, r.run_at, r.status, r.reason, r.page, r.filled_count, r.left_count, r.screenshot, j.platform, j.company, j.title "
                "from fill_runs r join jobs j on j.key = r.key order by r.run_at desc, r.id desc"):
            G["runs"].append({"id": rid, "key": k, "run_at": r, "status": st, "reason": why or "", "page": pg or 1, "filled": fc or 0,
                              "left": lc or 0, "shot": shot or "", "platform": plat or "", "company": comp or "", "title": title or "",
                              "legacy_test": (k, r) in legacy, "boxes": boxes.get((k, r), {})})
        for plat, q, why, req, n, nj in ca.execute(
                "select j.platform, f.question, f.why_blank, f.required, count(*), count(distinct f.key) from fills f join jobs j on j.key=f.key "
                "where f.value = '' group by 1,2,3,4 order by 5 desc"):
            G["blanks"].setdefault(plat or "", []).append({"question": q, "why": why, "req": req, "n": n, "jobs": nj})
    except sqlite3.Error:
        pass
    try:
        cols = [d[1] for d in cd.execute("pragma table_info(system_tests)")]
        G["tests"] = [dict(zip(cols, r)) for r in cd.execute("select * from system_tests order by id desc limit 300")]
    except sqlite3.Error:
        pass
    for c in own:
        c.close()
    return G


def real_runs(G, sdef):
    return [r for r in G["runs"] if system_of(r["platform"]) == sdef["id"] and not r["legacy_test"] and r["status"] != "running"]


def counting_tests(G, sdef):
    """Tests on real addresses only; tests on local fake pages prove the filler code, not the real system."""
    return [t for t in G["tests"] if t["system"] == sdef["id"] and not t.get("fake_page") and t["outcome"] in
            ("ready_to_submit", "needs_you", "stuck", "error", "closed")]


def ladder(sdef, G, docs=None):
    """Six rungs. Each: {key, label, state: ran|noted|never|na, source, text}.  Never 'ran'/'noted' without evidence."""
    runs, tests = real_runs(G, sdef), counting_tests(G, sdef)
    plats = sdef["platforms"]
    qn = sum(G["q_read"].get(p, (0, 0))[0] for p in plats)
    qj = sum(G["q_read"].get(p, (0, 0))[1] for p in plats)
    out = []

    def rung(key, state, text, source=""):
        out.append({"key": key, "label": dict(RUNGS)[key], "state": state, "text": text, "source": source})

    def noted(key):
        return noted_for(sdef["id"], key, docs)

    def ran_or_noted(key, real_hits, test_hits, ran_text):
        if real_hits:
            return rung(key, "ran", ran_text(real_hits), "a row in fill_runs / fills")
        if test_hits:
            return rung(key, "ran", f"{len(test_hits)} test run(s) on real pages (fake person)", "a row in system_tests (test only)")
        n = noted(key)
        if n:
            return rung(key, "noted", f"“{n[1]}”", n[0] + ", 25 Nov")
        return rung(key, "never", "Never tried", "")

    rung("questions", "ran", f"{qn} questions read on {qj} jobs", "a row in apply.sqlite.questions") if qn else \
        rung("questions", "never", "No questions read yet" if sdef["has_read"] else "Never tried", "")
    opened = [r for r in runs if r["status"] in ("ready_to_submit", "needs_you", "stuck") or r["boxes"]]
    ran_or_noted("opened", opened, [t for t in tests if t["status"] != "error"], lambda h: f"{len(h)} real run(s) reached the form")
    p1 = [r for r in runs if r["boxes"].get(1, (0, 0))[0] > 0]
    ran_or_noted("page1", p1, [t for t in tests if (t.get("filled") or 0) > 0], lambda h: f"boxes filled on page 1 in {len(h)} real run(s)")
    if not sdef["account"]:
        rung("signin", "na", "This system has no sign-in step", "")
    else:
        later = [r for r in runs if any(pg >= 2 and v[0] > 0 for pg, v in r["boxes"].items()) or (r["status"] == "ready_to_submit" and r["page"] >= 2)]
        ran_or_noted("signin", later, [], lambda h: f"{len(h)} real run(s) got past sign-in")
    if sdef["one_page"]:
        rung("later", "na", "One-page form: no later pages", "")
    else:
        later = [r for r in runs if any(pg >= 2 and v[0] > 0 for pg, v in r["boxes"].items())]
        ran_or_noted("later", later, [], lambda h: f"pages after the first filled in {len(h)} real run(s)")
    ready = [r for r in runs if r["status"] == "ready_to_submit"]
    ran_or_noted("ready", ready, [], lambda h: f"{len(h)} real run(s) stopped ready to submit")
    return out


def furthest(rungs):
    """Index of the last rung proven by Ran or Noted (-1 if none); n/a rungs are skipped."""
    best = -1
    for i, r in enumerate(rungs):
        if r["state"] in ("ran", "noted"):
            best = i
    return best


# ---------------------------------------------------------------- keychain (names only)
_KC = {"at": 0, "val": None}


def keychain_names(force=False):
    """(available, set of service names). Never reads a password. Not on a Mac: (False, set())."""
    if sys.platform != "darwin" or not shutil.which("security"):
        return False, set()
    if not force and time.time() - _KC["at"] < 60 and _KC["val"] is not None:
        return _KC["val"]
    try:
        import keychain
        val = (True, {s for s, _ in keychain.list_items()})
    except Exception:
        val = (False, set())
    _KC.update(at=time.time(), val=val)
    return val


def tenants_for(sdef, G):
    import fillers  # noqa: F401
    from fillers import engine
    out = {}
    for r in G["queue"]:
        if system_of(r.get("platform")) == sdef["id"]:
            u = r.get("form_url") or r.get("apply_url") or r.get("job_url") or ""
            if u:
                out.setdefault(engine.tenant_of(u), []).append(r["key"])
    return out


def needs(sdef, G, kc=None, unanswered=None, docs=None):
    """List of {kind, text, source} the owner must deal with for this system."""
    import keychain
    out = []
    if sdef["account"]:
        ten = tenants_for(sdef, G)
        avail, names = kc if kc is not None else keychain_names()
        name = sdef["primary"]
        if not ten:
            out.append({"kind": "account", "text": "Needs an account on each employer's site (no queued jobs yet)", "source": "ACCOUNT flag in the module"})
        elif not avail:
            out.append({"kind": "account", "text": f"Account on each of {len(ten)} employer site(s); saved passwords: can't check (no macOS Keychain here)",
                        "source": "keychain.py"})
        else:
            have = [t for t in ten if keychain.service(name, t) in names]
            miss = [t for t in ten if t not in have]
            out.append({"kind": "account", "text": f"Account per employer: {len(have)} of {len(ten)} have a saved password"
                        + (f"; missing: {', '.join(sorted(miss)[:6])}{'…' if len(miss) > 6 else ''}" if miss else ""), "source": "Keychain names"})
    for kind, f, quote, text in NEEDS_NOTED.get(sdef["id"], []):
        d = docs or _docs_text()
        if re.sub(r"\s+", " ", quote) in d.get(f, ""):
            out.append({"kind": kind, "text": text, "source": f"Noted in {f}"})
    runs = real_runs(G, sdef)
    if runs:
        why = runs[0]["reason"]
        if re.search(r"robot|code|sign-?in|account|password", why, re.I):
            out.append({"kind": "last", "text": f"Last run stopped: {why[:140]}", "source": "Ran (fill_runs)"})
    if unanswered and unanswered.get(sdef["id"], (0, 0))[0]:
        n, j = unanswered[sdef["id"]]
        out.append({"kind": "answers", "text": f"{n} required question(s) have no saved answer ({j} job(s))", "source": "questions + answers"})
    return out


_UNANS = {"at": 0, "val": None}


def unanswered_required(force=False):
    """{system id: (required questions with no answer, jobs)} using the same matcher the filler uses (apply.answer_for)."""
    if not force and _UNANS["val"] is not None and time.time() - _UNANS["at"] < 120:
        return _UNANS["val"]
    import apply
    out = {}
    try:
        ca, me = _adb(), apply.load_me(False)
        rows = ca.execute("select q.key, q.field, q.label, q.kind, j.company, j.platform from questions q join jobs j on j.key=q.key "
                          "where q.required=1 and j.state in ('read','browser') limit 6000").fetchall()
        jobs = {}
        for key, field, label, kind, comp, plat in rows:
            sid = system_of(plat)
            if not sid:
                continue
            try:
                ans, _ = apply.answer_for(ca, me, key, comp or "", field, label, kind)
            except Exception:
                ans = True
            if ans is None:
                n, js = out.get(sid, (0, set()))
                js = set(js)
                js.add(key)
                out[sid] = (n + 1, js)
        out = {k: (n, len(js)) for k, (n, js) in out.items()}
        ca.close()
    except Exception:
        out = {}
    _UNANS.update(at=time.time(), val=out)
    return out


def missing_details():
    import apply
    me = apply.load_me(False)
    return [k for k in OPTIONAL_KEYS if not str(me.get(k, "")).strip()]


# ---------------------------------------------------------------- where to start
def overview_rows(G, docs=None, kc=None, unanswered=None):
    defs = system_defs()
    rows = []
    for sid, s in defs.items():
        qjobs = [r for r in G["queue"] if system_of(r.get("platform")) == sid]
        lad = ladder(s, G, docs)
        runs = real_runs(G, s)
        tests = [t for t in G["tests"] if t["system"] == sid and t["outcome"] != "running"]
        proven = furthest(lad)
        rows.append({"def": s, "queued": len(qjobs), "jobs": qjobs, "ladder": lad, "last": runs[0] if runs else None,
                     "last_test": tests[0] if tests else None, "furthest": proven,
                     "portal_jobs": sum(G["portals"].get(p, 0) for p in s["platforms"]) + (sum(n for p, n in G["portals"].items() if system_of(p) == sid and p not in s["platforms"])),
                     "q": sum(G["q_read"].get(p, (0, 0))[0] for p in s["platforms"]),
                     "needs": needs(s, G, kc, unanswered, docs)})
    return rows


def no_filler_rows(G):
    """Platform names that appear in the data but have no module (and are not a board / unknown bucket)."""
    seen = {}
    for p, n in G["portals"].items():
        if p and not system_of(p) and not p.startswith("Gone"):
            seen[p] = seen.get(p, 0) + n
    for r in G["queue"]:
        p = r.get("platform") or ""
        if p and not system_of(p) and not p.startswith("Gone"):
            seen.setdefault(p, 0)
    queued = {}
    for r in G["queue"]:
        queued[r.get("platform") or ""] = queued.get(r.get("platform") or "", 0) + 1
    return sorted(((p, n, queued.get(p, 0)) for p, n in seen.items()), key=lambda x: (-x[2], -x[1]))


def start_here(rows, nofill):
    """Order by queued jobs a fix would unlock: systems whose page 1 is not yet proven, with the most queued jobs first."""
    p1 = [i for i, (k, _) in enumerate(RUNGS) if k == "page1"][0]
    todo = []
    for r in rows:
        if r["queued"] and r["furthest"] < p1 and not r["def"]["generic"]:
            todo.append((r["queued"], r["def"]["name"], r))
    todo.sort(key=lambda t: (-t[0], t[1]))
    nxt = None
    for q, name, r in todo:
        if r["jobs"]:
            nxt = r
            break
    employer = [r for r in rows if r["def"]["generic"]]
    return {"order": [(name, q, r) for q, name, r in todo], "next": nxt, "nofill": [x for x in nofill if x[2]],
            "employer": employer[0] if employer else None}


# ---------------------------------------------------------------- the fix report (no typed values, no personal details)
def _applicant_secrets():
    import apply
    vals = set()
    for test in (False,):
        for k, v in apply.load_me(test).items():
            if isinstance(v, str) and len(v.strip()) >= 4 and k not in ("cv_file", "cover_letter_file"):
                vals.add(v.strip())
                if k in ("first_name", "last_name", "preferred_name"):
                    vals.update(x for x in re.split(r"\s+", v.strip()) if len(x) >= 3)
                if k == "email":
                    vals.add(v.split("@")[0])
            elif isinstance(v, (int, float)):
                continue
    for k in ("cv_file", "cover_letter_file"):
        v = apply.load_me(False).get(k)
        if v:
            vals.add(Path(v).name)
            vals.add(v)
    return sorted(vals, key=len, reverse=True)


def scrub(text, secrets=None):
    """Remove anything that could be a typed value or a personal detail."""
    t = str(text or "")
    t = re.sub(r"(<-\s*)'[^'\n]*'", r"\1[value hidden]", t)
    t = re.sub(r"(<-\s*)\"[^\"\n]*\"", r"\1[value hidden]", t)
    t = re.sub(r"((?:already filled|already chosen)[^=\n]*=\s*)'[^'\n]*'", r"\1[value hidden]", t)
    t = re.sub(r"Could not fill answer \([^)\n]*\)", "Could not fill answer (value hidden)", t)
    t = re.sub(r"(signing in as )\S+", r"\1[email]", t)
    t = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "[email]", t)
    t = re.sub(r"(?<![\w-])\+?\d[\d\s().]{8,}\d(?![\w-])", "[number]", t)
    t = re.sub(r"https?://(?:www\.)?(?:linkedin|github|twitter|x)\.com/\S+", "[profile link]", t)
    t = re.sub(r"(password[^\n]{0,20}[:=]\s*)\S+", r"\1[hidden]", t, flags=re.I)
    for s in (secrets if secrets is not None else _applicant_secrets()):
        t = re.sub(re.escape(s), "[hidden]", t, flags=re.I)
    return t


def clean_address(u):
    p = urllib.parse.urlparse(u or "")
    return urllib.parse.urlunparse((p.scheme, p.netloc, p.path, "", "", "")) if p.scheme else ""


def run_record(G, sid, run_id=None):
    """Pick a run to report on: id 't<n>' (test) or 'r<n>' (real); default = the most recent of either, for this system."""
    s = system_defs()[sid]
    cands = []
    for t in G["tests"]:
        if t["system"] == sid and t["outcome"] != "running":
            cands.append(("t%d" % t["id"], t["started_at"] or "", t))
    for r in real_runs(G, s):
        cands.append(("r%d" % r["id"], (r["run_at"] or "").replace(" ", "T"), r))
    if run_id:
        for c in cands:
            if c[0] == run_id:
                return c
        return None
    cands.sort(key=lambda c: c[1], reverse=True)
    return cands[0] if cands else None


def fix_report(sid, G=None, run_id=None, secrets=None, blank_rows=None):
    """Short text to paste to an AI. Contains NO typed values, no applicant details, no passwords."""
    G = G or gather()
    defs = system_defs()
    s = defs.get(sid)
    if not s:
        return "Unknown system."
    rec = run_record(G, sid, run_id)
    L = ["APPLY DESK FIX REPORT", f"System: {s['name']}", f"Module file: site-scraping-scripts-v2/apply/{s['file']}",
         f"Platform names in the data: {', '.join(sorted(s['platforms'] - {''}) ) or '(none)'}"]
    if not rec:
        L += ["Run: none yet.", "", f"Ask: read {s['file']} and the engine (fillers/engine.py) and say what is likely to fail on a real {s['name']} form; "
              "do not weaken the rule that nothing ever presses Submit / Apply / Send."]
        return scrub("\n".join(L), secrets)
    rid, _, r = rec
    is_test = rid.startswith("t")
    if is_test:
        addr, key, step, status, reason = clean_address(r.get("final_url") or r.get("url")), r.get("key") or "", r.get("page") or 1, r.get("status") or r.get("outcome"), r.get("reason") or ""
        blanks = [(b.get("question", ""), b.get("why", ""), b.get("req", 0)) for b in json.loads(r.get("result_json") or "{}").get("left", [])]
        log = (r.get("log_tail") or "").strip().splitlines()[-25:]
        if r.get("outcome") in ("timeout", "stopped", "failed", "interrupted"):
            reason = f"[{r['outcome']}] {reason}"
    else:
        addr = clean_address(next((q.get("form_url") or q.get("apply_url") or q.get("job_url") for q in G["queue"] if q["key"] == r["key"]), ""))
        key, step, status, reason = r["key"], r["page"], r["status"], r["reason"]
        blanks = blank_rows if blank_rows is not None else _blanks_of_run(r["key"], r["run_at"])
        log = ["(no log is kept for real runs; the status, reason and blank boxes above come from the database)"]
    L += [f"Run type: {'TEST run (fake person, nothing signed in, Next never pressed)' if is_test else 'real run'}",
          f"Page address: {addr or '(not recorded)'}", f"Step: page {step}", f"Status: {status}", f"Reason: {reason}"]
    L.append(f"Boxes left blank ({len(blanks)}):" if blanks else "Boxes left blank: none recorded")
    for q, why, req in blanks[:25]:
        L.append(f" - {'[required] ' if req else ''}{q[:90]}  (why_blank: {why or 'no reason recorded'})")
    L.append("End of the log (typed values removed):")
    L += ["  " + x for x in log] or ["  (empty)"]
    plat = s["primary"] if not s["generic"] else "Employer site (platform not seen)"
    if is_test:
        L.append(f'Re-run: cd site-scraping-scripts-v2/apply && python3 apply.py fill --url "{addr}" --platform "{plat}" --test --no-watch --max-pages 1 --screenshot /tmp/fix.png' if addr and not key else
                 f"Re-run: cd site-scraping-scripts-v2/apply && python3 apply.py fill {key} --test --no-watch --max-pages 1 --screenshot /tmp/fix.png")
    else:
        L.append(f"Re-run (safe): cd site-scraping-scripts-v2/apply && python3 apply.py fill {key} --test --no-watch --max-pages 1 --screenshot /tmp/fix.png")
    L.append("Rules: never add anything that presses Submit / Apply / Send; passwords stay in the macOS Keychain; fix the module, not the engine safety rules.")
    return scrub("\n".join(L), secrets)


def _blanks_of_run(key, run_at):
    try:
        ca = _adb()
        rows = ca.execute("select question, why_blank, required from fills where key=? and run_at=? and value='' order by page, id", (key, run_at)).fetchall()
        ca.close()
        return rows
    except sqlite3.Error:
        return []


# ---------------------------------------------------------------- test runs
def fake_applicant_file():
    """A copy of the FAKE applicant (applicant.test.json) with a fake CV file; lives outside the repo."""
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    pdf = RUNS_DIR / "fake_cv.pdf"
    if not pdf.exists():
        pdf.write_bytes(b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
                        b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")
    me = json.loads((HERE / "applicant.test.json").read_text(encoding="utf-8"))
    me["cv_file"], me["cover_letter_file"] = str(pdf), ""
    f = RUNS_DIR / "fake_applicant.json"
    f.write_text(json.dumps(me), encoding="utf-8")
    return f


def is_fake_address(u):
    h = (urllib.parse.urlparse(u or "").hostname or "").lower()
    return h in ("localhost", "127.0.0.1", "0.0.0.0", "::1") or h.endswith(".localhost")


def build_argv(sid, key="", url="", shot="", result="", cdp=None):
    s = system_defs()[sid]
    plat = "Employer site (platform not seen)" if s["generic"] else s["primary"]
    a = [sys.executable, "-u", str(HERE / "apply.py"), "fill"]
    a += [key] if key else ["--url", url, "--platform", plat]
    a += ["--test", "--no-watch", "--wait", "20", "--max-pages", "1", "--screenshot", shot, "--result-json", result,
          "--me", str(fake_applicant_file()), "--cdp", cdp or (D.CDP if D else "http://127.0.0.1:9224")]
    return a


def start_test(sid, key="", url="", limit=None, argv=None, cdp=None):
    """Start ONE test run in the background. Returns (ok, message). Refuses when Chrome is in use."""
    defs = system_defs()
    key, url = (key or "").strip(), (url or "").strip()
    if sid not in defs:
        return False, "Pick a system first."
    if bool(key) == bool(url):
        return False, "Give either one job or one link."
    if url:
        p = urllib.parse.urlparse(url)
        if p.scheme not in ("http", "https") or not p.netloc:
            return False, "The link must start with http:// or https://"
    elif not re.fullmatch(r"[A-Za-z0-9_.:\-]{1,200}", key):
        return False, "That does not look like a job key (site:job_id)."
    if not CHROME.acquire("test"):
        return False, (busy_reason() or "Chrome is busy.") + " Nothing was started."
    if _db_busy():
        CHROME.release()
        return False, "The Auto-Fill worker is filling a job. Nothing was started."
    try:
        RUNS_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        base = RUNS_DIR / f"test-{stamp}-{sid}"
        shot, res, logp = str(base) + ".png", str(base) + ".json", Path(str(base) + ".log")
        argv = argv or build_argv(sid, key, url, shot, res, cdp)
        c = _ddb()
        cur = c.execute("insert into system_tests(started_at, system, key, url, platform, outcome, fake_page, is_test, screenshot) values(?,?,?,?,?,?,?,1,?)",
                        (_now(), sid, key, url, defs[sid]["primary"], "running", int(is_fake_address(url)), shot))
        rid = cur.lastrowid
        c.commit()
        c.close()
        out = open(logp, "wb")
        env = {**os.environ, "PYTHONIOENCODING": "utf-8", "APPLY_DESK_TEST": "1"}
        proc = subprocess.Popen(argv, stdout=out, stderr=subprocess.STDOUT, cwd=str(HERE), env=env, start_new_session=True)
        with RUN_LOCK:
            RUN.clear()
            RUN.update(id=rid, system=sid, key=key, url=url, started=time.time(), limit=limit or TEST_LIMIT_S, proc=proc, stop=False,
                       log=logp, result=res, shot=shot, outcome="running", done=False)
        threading.Thread(target=_watch, args=(rid,), daemon=True, name="systems-test").start()
        return True, f"Test started (limit {limit or TEST_LIMIT_S} s). Fake person; nothing is signed in, Next is never pressed."
    except Exception as ex:
        CHROME.release()
        return False, f"Could not start the test: {ex}"


def _kill(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError, OSError):
        pass
    for _ in range(30):
        if proc.poll() is not None:
            return
        time.sleep(0.1)
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        pass


def _watch(rid):
    with RUN_LOCK:
        R = RUN
        proc, limit = R["proc"], R["limit"]
    outcome = None
    while proc.poll() is None:
        if R.get("stop"):
            outcome = "stopped"
        elif time.time() - R["started"] > limit:
            outcome = "timeout"
        if outcome:
            _kill(proc)
            break
        time.sleep(0.15)
    proc.wait()
    _finish(rid, outcome)


def _tail(path, n=6000):
    try:
        b = Path(path).read_bytes()[-n:]
        return b.decode("utf-8", "replace")
    except OSError:
        return ""


def _finish(rid, outcome):
    res = {}
    try:
        res = json.loads(Path(RUN["result"]).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    log = _tail(RUN["log"])
    status = res.get("status") or ""
    outcome = outcome or (status if status in ("ready_to_submit", "needs_you", "stuck", "error", "closed") else "failed")
    reason = res.get("reason") or {"timeout": f"Stopped: the {RUN['limit']} s time limit ran out.", "stopped": "Stopped with the Stop button.",
                                   "failed": "The filler produced no result (see the log)."}.get(outcome, "")
    st = res.get("stats") or {}
    try:
        c = _ddb()
        c.execute("update system_tests set finished_at=?, outcome=?, status=?, reason=?, page=?, filled=?, left_count=?, req_left=?, final_url=?,"
                  " screenshot=?, log_tail=?, result_json=? where id=?",
                  (_now(), outcome, status, reason, res.get("page") or 1, st.get("filled", 0), st.get("left", 0), st.get("req_left", 0),
                   res.get("url", ""), res.get("screenshot") or RUN["shot"], log, json.dumps(res), rid))
        c.commit()
        c.close()
    finally:
        with RUN_LOCK:
            RUN.update(outcome=outcome, done=True)
        CHROME.release()


def stop_test():
    with RUN_LOCK:
        if RUN and not RUN.get("done"):
            RUN["stop"] = True
            return True
    return False


def status_json():
    with RUN_LOCK:
        if not RUN:
            return {"running": False, "busy": busy_reason()}
        return {"running": not RUN["done"], "id": RUN["id"], "system": RUN["system"], "elapsed": int(time.time() - RUN["started"]),
                "limit": RUN["limit"], "outcome": RUN["outcome"], "log": scrub(_tail(RUN["log"], 5000)), "busy": busy_reason()}


# ---------------------------------------------------------------- HTML
CSS = """
.sys-sum{display:flex;gap:12px;flex-wrap:wrap;margin:10px 0 16px}.sys-sum .card{margin:0;padding:12px 16px;min-width:150px}
.sys-sum b{font:700 24px/1 var(--display);display:block}
.rungs{display:grid;grid-template-columns:repeat(6,minmax(64px,1fr));gap:4px;min-width:430px}
.rung{border-radius:8px;padding:4px 6px;font-size:11.5px;line-height:1.25;border:1.5px solid var(--line);background:var(--surface)}
.rung b{display:block;font-size:10.5px;text-transform:uppercase;letter-spacing:.04em}
.rung.ran{background:oklch(0.92 0.08 150);border-color:oklch(0.78 0.12 150);color:oklch(0.3 0.09 150)}
.rung.noted{background:oklch(0.95 0.06 85);border-color:oklch(0.8 0.12 85);color:oklch(0.38 0.09 70)}
.rung.never{background:oklch(0.96 0.008 285);color:var(--ink-3)}
.rung.na{border-style:dashed;color:var(--ink-3);background:transparent}
table.list td.sysn{min-width:170px}.sysn a{font-weight:700;text-decoration:none;color:var(--ink);font-size:15px}
.chip{display:inline-block;font-size:11.5px;border-radius:8px;padding:0 6px;background:oklch(0.94 0.02 285);color:var(--ink-2);margin:2px 3px 0 0}
.nofill{background:oklch(0.93 0.05 18);color:oklch(0.45 0.15 18)}
.st-ready_to_submit{background:oklch(0.92 0.08 150);color:oklch(0.35 0.1 150)}.st-needs_you{background:oklch(0.94 0.06 85);color:oklch(0.4 0.09 70)}
.st-stuck,.st-error,.st-timeout,.st-failed,.st-interrupted{background:oklch(0.93 0.05 18);color:oklch(0.45 0.15 18)}
.st-closed,.st-stopped,.st-running{background:oklch(0.93 0.01 285);color:var(--ink-3)}
pre.out,pre.live{background:oklch(0.985 0.006 285);border:1px solid var(--line);border-radius:12px;padding:10px 12px;font:12.5px/1.45 ui-monospace,Menlo,monospace;max-height:340px;overflow:auto;white-space:pre-wrap;margin:8px 0}
.start li{margin:3px 0}.legend span{margin-right:14px;font-size:13px}.legend i{display:inline-block;width:12px;height:12px;border-radius:4px;vertical-align:-1px;margin-right:4px;border:1.5px solid var(--line)}
.two{display:grid;grid-template-columns:minmax(0,1.4fr) minmax(0,1fr);gap:18px}@media(max-width:1000px){.two{grid-template-columns:1fr}}
.needs{margin:0;padding-left:16px;font-size:13px}.needs li{margin:2px 0}.src{color:var(--ink-3);font-size:11.5px}
.warn{background:oklch(0.95 0.06 85);border:1px solid oklch(0.8 0.12 85);border-radius:12px;padding:8px 12px;margin:8px 0;font-size:13.5px}
.shot{max-width:100%;border:1px solid var(--line);border-radius:12px}
"""


def pill(text, cls=""):
    return f"<span class='pill {cls}'>{e(str(text))}</span>"


def _stpill(st):
    st = st or "none"
    return pill(st.replace("_", " "), "st-" + re.sub(r"[^a-z_]", "", st))


def rungs_html(lad):
    cells = []
    for r in lad:
        tag = {"ran": "Ran", "noted": "Noted", "never": "Never tried", "na": "n/a"}[r["state"]]
        tip = f"{r['label']}: {r['text']}" + (f" ({r['source']})" if r["source"] else "")
        cells.append(f"<div class='rung {r['state']}' title='{e(tip)}'><b>{e(r['label'])}</b>{e(tag)}</div>")
    return "<div class='rungs'>" + "".join(cells) + "</div>"


def last_run_html(r, t=None):
    out = []
    if r:
        out.append(f"{_stpill(r['status'])} <span class='small'>{e(r['run_at'][:16])}</span><div class='small muted'>{e(r['reason'][:130])}</div>")
    else:
        out.append("<span class='muted small'>No real run yet</span>")
    if t:
        out.append(f"<div class='small'>Test: {_stpill(t['outcome'])} <span class='muted'>{e((t['started_at'] or '')[:16])}{' · fake page' if t.get('fake_page') else ''}</span></div>")
    return "".join(out)


def test_form(sid="", jobs=(), systems=None, running=False):
    opts = ""
    if systems:
        opts = "<select name='system'><option value=''>— pick a system —</option>" + "".join(f"<option value='{e(k)}'{' selected' if k == sid else ''}>{e(n)}</option>" for k, n in systems) + "</select> "
    else:
        opts = f"<input type='hidden' name='system' value='{e(sid)}'>"
    jsel = ""
    if jobs:
        jsel = "<select name='key'><option value=''>— pick a queued job —</option>" + "".join(
            f"<option value='{e(j['key'])}'>{e((j.get('company') or '')[:30])} · {e((j.get('title') or '')[:50])}</option>" for j in jobs[:60]) + "</select> or "
    dis = " disabled" if running else ""
    return (f"<form method='post' action='/systems/test' class='filters'>{opts}{jsel}"
            f"<input type='text' name='url' placeholder='paste a link to the application page' size='46'>"
            f"<button class='go'{dis}>Run test</button></form>"
            "<div class='small muted'>Test mode only: fake person, never signs in, never presses Next or Submit. "
            f"Time limit {TEST_LIMIT_S} s. Opens the page in the apply Chrome and types the fake details into it, so use it on a page you are happy to open.</div>")


LIVE_JS = """
<script>(function(){var box=document.getElementById('live');if(!box)return;var was=box.dataset.running==='1';
function tick(){fetch('/systems/status').then(r=>r.json()).then(function(s){
 var pre=document.getElementById('livelog'),h=document.getElementById('livehead');
 if(pre){pre.textContent=s.log||'';pre.scrollTop=pre.scrollHeight}
 if(h)h.textContent=s.running?('Running: '+s.elapsed+' s of '+s.limit+' s'):('Finished: '+(s.outcome||''));
 if(was&&!s.running){location.reload();return}
 if(s.running||was)setTimeout(tick,1200)}).catch(function(){setTimeout(tick,3000)})}
tick()})()</script>"""

COPY_JS = """<script>function copyReport(id,btn){var t=document.getElementById(id);t.select();var ok=false;
try{ok=document.execCommand('copy')}catch(x){}
if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(t.value).then(function(){btn.textContent='Copied'})}
else{btn.textContent=ok?'Copied':'Press Ctrl/Cmd+C'}}</script>"""


def live_panel():
    s = status_json()
    if not RUN:
        return ""
    run = s.get("running")
    body = (f"<div class='card' id='live' data-running='{1 if run else 0}'><h2>Test run {'in progress' if run else 'just finished'}</h2>"
            f"<div id='livehead' class='small'>{'Running…' if run else 'Finished: ' + e(s.get('outcome', ''))}</div>"
            f"<pre class='live' id='livelog'>{e(s.get('log', ''))}</pre>")
    if run:
        body += "<form method='post' action='/systems/stop'><button class='ghost'>Stop</button></form>"
    return body + "</div>" + LIVE_JS


def render_overview(G=None, msg=""):
    G = G or gather()
    docs = _docs_text()
    kc = keychain_names()
    ua = unanswered_required()
    rows = overview_rows(G, docs, kc, ua)
    nof = no_filler_rows(G)
    plan = start_here(rows, nof)
    rows.sort(key=lambda r: (-r["queued"], r["def"]["generic"], r["def"]["name"].lower()))
    avail_kc = kc[0]
    nq = len(G["queue"])
    with_filler = len(rows)
    proven_p1 = sum(1 for r in rows if r["furthest"] >= 2)
    never = sum(1 for r in rows if r["furthest"] < 0)
    B = [f"<h1>Systems</h1><p class='muted'>Which application systems can be filled, how far each one really gets, what you must do first, and what broke last time. "
         f"Nothing here ever presses Submit.</p>"]
    if msg:
        B.append(f"<div class='warn'>{e(msg)}</div>")
    if not nq:
        B.append("<div class='warn'>The job list has not been built yet, so the queue counts are 0. Open the queue and wait for “Job list built”.</div>")
    B.append(f"<div class='sys-sum'><div class='card'><b>{with_filler}</b>systems with a filler</div><div class='card'><b>{proven_p1}</b>proved page 1 (Ran or Noted)</div>"
             f"<div class='card'><b>{never}</b>never tried at all</div><div class='card'><b>{nq}</b>jobs in the queue</div>"
             f"<div class='card'><b>{len(plan['nofill'])}</b>queued systems with no filler</div></div>")
    # where to start
    s = ["<div class='card start'><h2>Where to start</h2>"]
    if plan["order"]:
        nx = plan["next"]
        if nx:
            j = nx["jobs"][0]
            s.append(f"<p><b>Test next: {e(nx['def']['name'])}</b> — {nx['queued']} queued job(s) wait on it and page 1 is not proven yet. "
                     f"<a href='/systems?s={e(nx['def']['id'])}'>Open it</a>; a good job to try: <a href='/job?key={urllib.parse.quote(j['key'])}'>{e((j.get('company') or '')[:40])}</a>.</p>")
        s.append("<ol>" + "".join(f"<li><a href='/systems?s={e(r['def']['id'])}'>{e(n)}</a>: a fix unlocks <b>{q}</b> queued job(s); proven so far: "
                                  f"{e(RUNGS[r['furthest']][1]) if r['furthest'] >= 0 else 'nothing'}</li>" for n, q, r in plan["order"][:8]) + "</ol>")
    else:
        s.append("<p class='muted'>Every system with queued jobs has page 1 proven, or the queue is empty.</p>")
    if plan["nofill"]:
        s.append("<p>No filler yet for: " + ", ".join(f"{e(p)} ({q} queued)" for p, n, q in plan["nofill"][:8]) + "</p>")
    emp = plan["employer"]
    if emp and emp["queued"]:
        s.append(f"<p class='small'><b>{emp['queued']}</b> queued jobs are on a job board or an unidentified employer site. The “Boards &amp; unknown links” filler presses Apply, "
                 f"follows the link and hands over to the right filler. <a href='/systems?s=employer'>Details</a></p>")
    s.append("</div>")
    B.append("".join(s))
    # what needs me (global)
    miss = missing_details()
    kcn = ("Saved passwords: names only, never the passwords." if avail_kc else "Saved passwords: can't check here (no macOS Keychain on this computer).")
    B.append(f"<div class='card'><h2>What needs you before anything runs</h2><ul class='needs'>"
             f"<li>{e(kcn)}</li>"
             f"<li>Applicant details still blank in applicant.json (used only when a form asks): {e(', '.join(miss)) if miss else 'none'}</li>"
             f"<li>Robot checks and email codes: the filler waits for you in the apply Chrome (it needs the apply Chrome open, <code>open_chrome_apply.command</code>).</li></ul></div>")
    # test + live
    sel = [(r["def"]["id"], r["def"]["name"]) for r in rows]
    B.append(live_panel())
    B.append("<div class='card'><h2>Test one</h2>" + test_form("", [], sel, bool(RUN) and not RUN.get("done")) + "</div>")
    # table
    B.append("<div class='legend small' style='margin:6px 0'><span><i style='background:oklch(0.92 0.08 150)'></i>Ran = a row in a database</span>"
             "<span><i style='background:oklch(0.95 0.06 85)'></i>Noted = written in FILLERS.md / HANDOVER_fillers.md (25 Nov)</span>"
             "<span><i style='background:oklch(0.96 0.008 285)'></i>Never tried</span><span><i style='border-style:dashed'></i>n/a for this system</span></div>")
    T = ["<table class='list'><tr><th>System</th><th>Queue</th><th>Questions</th><th>How far it really gets</th><th>Last run</th><th>What I must do</th></tr>"]
    for r in rows:
        d = r["def"]
        al = "".join(f"<span class='chip'>{e(a)}</span>" for a in d["aliases"][:4]) + (f"<span class='chip'>+{len(d['aliases']) - 4}</span>" if len(d["aliases"]) > 4 else "")
        nd = "<ul class='needs'>" + "".join(f"<li>{e(n['text'])}<div class='src'>{e(n['source'])}</div></li>" for n in r["needs"]) + "</ul>" if r["needs"] else "<span class='muted small'>Nothing known yet</span>"
        T.append(f"<tr><td class='sysn'><a href='/systems?s={e(d['id'])}'>{e(d['name'])}</a><div class='src'>{e(d['file'])}</div>{al}</td>"
                 f"<td><b>{r['queued']}</b><div class='src'>{r['portal_jobs']} known</div></td><td>{r['q']}</td><td>{rungs_html(r['ladder'])}</td>"
                 f"<td>{last_run_html(r['last'], r['last_test'])}</td><td>{nd}</td></tr>")
    for p, n, q in nof:
        T.append(f"<tr><td class='sysn'><b>{e(p)}</b><div><span class='chip nofill'>no filler</span></div></td><td><b>{q}</b><div class='src'>{n} known</div></td><td>0</td>"
                 f"<td class='muted small'>No filler: the link opens in Chrome for you to fill by hand.</td><td></td><td></td></tr>")
    T.append("</table>")
    B.append("".join(T))
    # coverage of unknowns
    gone = sum(n for p, n in G["portals"].items() if p.startswith("Gone"))
    unk = sorted(((p or "(blank)", n) for p, n in G["portals"].items() if system_of(p) == "employer"), key=lambda x: -x[1])
    B.append("<div class='card' style='margin-top:18px'><h2>Jobs with no known system</h2><p class='small muted'>From portals.sqlite. These links are boards or employer sites; "
             "the “Boards &amp; unknown links” filler follows them and hands over to a real filler when the address shows one.</p><table class='list'>"
             "<tr><th>What portals.sqlite says</th><th>Jobs</th></tr>" + "".join(f"<tr><td>{e(p)}</td><td>{n}</td></tr>" for p, n in unk[:14]) +
             f"<tr><td>Gone (page removed): nothing to fill</td><td>{gone}</td></tr></table></div>")
    B.append(COPY_JS)
    return "<style>" + CSS + "</style>" + "".join(B)


def render_detail(sid, G=None, msg="", run_id=None):
    G = G or gather()
    defs = system_defs()
    if sid not in defs:
        return None
    docs = _docs_text()
    rows = overview_rows(G, docs, keychain_names(), unanswered_required())
    r = next(x for x in rows if x["def"]["id"] == sid)
    d = r["def"]
    B = [f"<p class='small'><a href='/systems'>← All systems</a></p><h1>{e(d['name'])}</h1>"
         f"<p class='muted'>Module <code>{e(d['file'])}</code>"
         f"{' · also used for: ' + e(', '.join(d['aliases'])) if d['aliases'] else ''}. {r['queued']} queued job(s), {r['q']} questions read.</p>"]
    if msg:
        B.append(f"<div class='warn'>{e(msg)}</div>")
    B.append("<div class='card'><h2>How far it really gets</h2>" + rungs_html(r["ladder"]) + "<table class='list' style='margin-top:10px'><tr><th>Rung</th><th>Claim</th><th>Where it comes from</th></tr>" +
             "".join(f"<tr><td>{e(x['label'])}</td><td>{e(x['text'])}</td><td>{e({'ran': 'Ran', 'noted': 'Noted', 'never': 'Never tried', 'na': 'n/a'}[x['state']])}"
                     f"{' — ' + e(x['source']) if x['source'] else ''}</td></tr>" for x in r["ladder"]) + "</table></div>")
    nd = "".join(f"<li>{e(n['text'])} <span class='src'>({e(n['source'])})</span></li>" for n in r["needs"]) or "<li class='muted'>Nothing known yet.</li>"
    B.append(f"<div class='card'><h2>What needs me</h2><ul class='needs'>{nd}</ul></div>")
    running = bool(RUN) and not RUN.get("done")
    B.append(live_panel())
    B.append("<div class='card'><h2>Test one</h2>" + test_form(sid, r["jobs"], None, running) + "</div>")
    # runs
    runs = real_runs(G, d)[:12]
    tests = [t for t in G["tests"] if t["system"] == sid][:12]
    T = ["<div class='card'><h2>Recent runs</h2>"]
    if runs:
        T.append("<table class='list'><tr><th>When</th><th>Job</th><th>Status</th><th>Page</th><th>Filled / left</th><th>Reason</th></tr>" + "".join(
            f"<tr><td>{e(x['run_at'][:16])}</td><td><a href='/job?key={urllib.parse.quote(x['key'])}'>{e((x['company'] or x['key'])[:34])}</a></td><td>{_stpill(x['status'])}</td><td>{x['page']}</td>"
            f"<td>{x['filled']} / {x['left']}</td><td class='small'>{e(x['reason'][:160])}</td></tr>" for x in runs) + "</table>")
    else:
        T.append("<p class='muted'>No real run recorded for this system.</p>")
    if tests:
        T.append("<h2 style='margin-top:14px'>Test runs <span class='small muted'>(not real runs; they never count as an application)</span></h2><table class='list'><tr><th>When</th><th>Target</th><th>Outcome</th><th>Filled / left</th><th>Reason</th><th></th></tr>" + "".join(
            f"<tr><td>{e((t['started_at'] or '')[:16])}</td><td class='small'>{e(t['key'] or clean_address(t['url'])[:50])}{' · fake page' if t.get('fake_page') else ''}</td><td>{_stpill(t['outcome'])}</td>"
            f"<td>{t.get('filled') or 0} / {t.get('left_count') or 0}</td><td class='small'>{e((t.get('reason') or '')[:150])}</td>"
            f"<td><a href='/systems?s={e(sid)}&run=t{t['id']}'>report</a></td></tr>" for t in tests) + "</table>")
    T.append("</div>")
    B.append("".join(T))
    # blanks
    bl = G["blanks"]
    mine = [b for p in d["platforms"] for b in bl.get(p, [])]
    latest = next((t for t in tests if t["outcome"] in ("ready_to_submit", "needs_you", "stuck", "error")), None)
    tb = json.loads(latest["result_json"] or "{}").get("left", []) if latest else []
    B.append("<div class='card'><h2>Boxes left blank</h2>")
    if tb:
        B.append("<p class='small muted'>Last test run (question wording only; no typed values):</p><table class='list'><tr><th>Question</th><th>Required</th><th>why_blank</th></tr>" + "".join(
            f"<tr><td>{e(b['question'][:110])}</td><td>{'yes' if b['req'] else ''}</td><td>{e(scrub(b['why']))}</td></tr>" for b in tb[:25]) + "</table>")
    if mine:
        B.append("<p class='small muted'>Real runs, most common first:</p><table class='list'><tr><th>Question</th><th>Required</th><th>why_blank</th><th>Times</th><th>Jobs</th></tr>" + "".join(
            f"<tr><td>{e((b['question'] or '')[:110])}</td><td>{'yes' if b['req'] else ''}</td><td>{e(scrub(b['why']))}</td><td>{b['n']}</td><td>{b['jobs']}</td></tr>" for b in sorted(mine, key=lambda b: -b["n"])[:25]) + "</table>")
    if not tb and not mine:
        B.append("<p class='muted'>No blank boxes recorded yet.</p>")
    B.append("</div>")
    # screenshot
    shot = None
    for t in tests:
        if t.get("screenshot") and Path(t["screenshot"]).exists():
            shot = f"/systems/shot?t={t['id']}"
            break
    if not shot:
        for x in runs:
            if x["shot"] and Path(x["shot"]).exists():
                shot = f"/systems/shot?r={x['id']}"
                break
    B.append("<div class='card'><h2>Screenshot of the last run</h2>" + (f"<img class='shot' src='{shot}' alt='screenshot of the last run'>" if shot else "<p class='muted'>No screenshot saved.</p>") + "</div>")
    # fix report
    rep = fix_report(sid, G, run_id)
    B.append("<div class='card'><h2>Fix from here</h2><p class='small muted'>Short text to paste to an AI. It contains no typed values, no personal details and no passwords.</p>"
             f"<textarea id='rep' rows='14' readonly style='font:12.5px/1.4 ui-monospace,Menlo,monospace'>{e(rep)}</textarea>"
             "<p><button type='button' onclick=\"copyReport('rep',this)\">Copy fix report</button></p></div>")
    # jobs
    B.append(f"<div class='card'><h2>Jobs on this system ({r['queued']})</h2>")
    if r["jobs"]:
        B.append("<table class='list'><tr><th>Job</th><th>Employer</th><th>Platform name</th></tr>" + "".join(
            f"<tr><td class='t'><a href='/job?key={urllib.parse.quote(j['key'])}'>{e((j.get('title') or j['key'])[:70])}</a></td><td>{e((j.get('company') or '')[:40])}</td><td class='small'>{e(j.get('platform') or '(blank)')}</td></tr>"
            for j in r["jobs"][:60]) + "</table>" + (f"<p class='small muted'>and {r['queued'] - 60} more</p>" if r["queued"] > 60 else ""))
    else:
        B.append("<p class='muted'>No queued job is on this system.</p>")
    B.append("</div>" + COPY_JS)
    return "<style>" + CSS + "</style>" + "".join(B)


# ---------------------------------------------------------------- routes (desk.py calls these)
def handle_get(path, q):
    """-> (status, body, content-type) or None when the path is not ours."""
    page = D.page
    if path == "/systems":
        sid = (q.get("s") or [""])[0]
        msg = (q.get("msg") or [""])[0]
        if sid:
            b = render_detail(sid, None, msg, (q.get("run") or [""])[0] or None)
            return (200, page("System · " + sid, b, "Systems"), "text/html; charset=utf-8") if b else (404, page("Not found", "<h1>No such system</h1><p><a href='/systems'>Systems</a></p>", "Systems"), "text/html; charset=utf-8")
        return 200, page("Systems", render_overview(None, msg), "Systems"), "text/html; charset=utf-8"
    if path == "/systems/status":
        return 200, json.dumps(status_json()), "application/json"
    if path == "/systems/report":
        sid = (q.get("s") or [""])[0]
        return 200, fix_report(sid, None, (q.get("run") or [""])[0] or None), "text/plain; charset=utf-8"
    if path == "/systems/shot":
        G = gather()
        p = None
        if (q.get("t") or [""])[0].isdigit():
            p = next((t["screenshot"] for t in G["tests"] if t["id"] == int(q["t"][0])), None)
        elif (q.get("r") or [""])[0].isdigit():
            p = next((r["shot"] for r in G["runs"] if r["id"] == int(q["r"][0])), None)
        if p and Path(p).suffix.lower() in (".png", ".jpg", ".jpeg") and Path(p).exists():
            return 200, Path(p).read_bytes(), "image/png" if p.lower().endswith(".png") else "image/jpeg"
        return 404, "no screenshot", "text/plain"
    return None


def handle_post(path, f):
    """Origin was already checked by desk.do_POST. -> redirect location, or None when the path is not ours."""
    if path == "/systems/test":
        sid = f.get("system", "")
        ok, m = start_test(sid, f.get("key", ""), f.get("url", ""))
        return f"/systems?s={urllib.parse.quote(sid)}&msg={urllib.parse.quote(m)}" if sid else f"/systems?msg={urllib.parse.quote(m)}"
    if path == "/systems/stop":
        m = "Stopping the test…" if stop_test() else "No test is running."
        s = RUN.get("system") if RUN else ""
        return (f"/systems?s={urllib.parse.quote(s)}&" if s else "/systems?") + "msg=" + urllib.parse.quote(m)
    return None
