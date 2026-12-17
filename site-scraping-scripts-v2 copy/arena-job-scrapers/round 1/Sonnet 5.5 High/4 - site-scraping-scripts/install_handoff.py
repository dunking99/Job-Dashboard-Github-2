#!/usr/bin/env python3
"""install_handoff.py - finishes the hand-off: three new dashboards, registrations, one bug fix, seven spec sections.

Run it from anywhere; it finds the project from its own location (this file sits in site-scraping-scripts/).

    python install_handoff.py                dry run: prints every planned change, writes nothing
    python install_handoff.py --apply        writes the changes
    python install_handoff.py --verbose      dry run that also shows the text changes of modified files
    python install_handoff.py --apply --force   also rebuild finder_* folders that already exist (old files are backed up)

What it does:
  A. copies finder_public_bodies to finder_findajob, finder_policy_orgs, finder_intl_orgs and changes the docstring,
     the SITE block and the texts in static/index.html (app.js and app.css are copied byte for byte);
  B. adds the three sources to finder_all/server.py, sources.py, verify/verify_site.py, Site Dashboard/ (launchers) and
     apply/NEW_SOURCE_PLATFORMS.md;
  C. fixes the "next start page for a resumed run" line in findajob/findajob.py;
  D. adds sections 18-24 (text read from arena_handoff/SPEC_SECTIONS.md) and the index rows G6, G7 to ../CONNECTOR_SPECS.md.
What it never does: open, move or change a .sqlite or .csv file; run a scraper; use the network.
Every anchor is checked first. If one does not match exactly once, nothing at all is changed.
Standard library only. Python 3.10 or newer.
"""
import argparse
import difflib
import hashlib
import os
import py_compile
import re
import shutil
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

try:
    sys.stdout.reconfigure(errors="replace")
except Exception:
    pass

SCRIPTS = Path(__file__).resolve().parent
PROJECT = SCRIPTS.parent
ARENA = SCRIPTS / "arena_handoff"
BACKUP = ARENA / "backup"
SPEC_FILE = ARENA / "SPEC_SECTIONS.md"
SPECS_MD = PROJECT / "CONNECTOR_SPECS.md"
SRC_FINDER = SCRIPTS / "finder_public_bodies"

SECTIONS = [(18, "NHS Jobs"), (19, "NHS Scotland Jobs"), (20, "Jobs Go Public"), (21, "Public bodies"),
            (22, "Find a Job"), (23, "Policy organisations"), (24, "International bodies")]

# ---------------------------------------------------------------------------------------------------- the three sources
NEW = [
    {
        "key": "findajob", "folder": "finder_findajob", "label": "Find a Job", "source": "findajob", "port": 8524,
        "kind": "findajob", "icon": "🔎",
        "status": "built 2026-11-25: capped test only (894 stored of the site's 102,958, stopped at page 19); full run (about 2,060 pages) not done; needs Chrome on port 9230; dashboard 8524 not tested",
        "total": r"^(\d+) matching jobs on Find a Job", "host": "www.jobs.service.gov.uk",
        "apply_note": "Links out: /jobs/<id>/apply?applyMethod=WEBSITE redirects to the employer's or agency's site (see apply/NEW_SOURCE_PLATFORMS.md); the scraper stores no apply_url.",
        "ui": {
            "group": "Employers",
            "read_new": "<b>New jobs only</b>: reads the search pages from page 1 (50 jobs per page, newest first) and saves the jobs not stored yet. Stored jobs are skipped.",
            "read_all": "<b>Everything again</b>: saves every job on every page again, also the ones already stored.",
            "empl_hint": "Not used for Find a Job: every page of the site is read.",
            "much_hint": "A run with no limit is a <b>full update</b>: about 2,060 pages (about 55 minutes, about 300 MB). <b>Only a full run from page 1 updates the live list</b> of jobs the site still lists; a run with a limit, or one you stop, does not. Only after such a full run are stored jobs that the site no longer lists hidden as closed.",
            "foot_hint": "Find a Job needs Chrome: the update opens its own Chrome window (port 9230); leave it open until the update ends. Known limitation: this dashboard loads every stored job, with its description, into memory when it starts, so with about 100,000 jobs it will be slow and heavy. It has not been redesigned.",
        },
    },
    {
        "key": "policy_orgs", "folder": "finder_policy_orgs", "label": "Policy organisations", "source": "policy_orgs", "port": 8530,
        "kind": "orgs", "icon": "🧭",
        "status": "built 2026-11-25: full run tested on 25 Nov (92 organisations read, 130 jobs listed, 9 failed, 2 blocked; 137 stored); 14 of the 100 organisations in the list need a real Chrome (--chrome); dashboard 8530 not tested",
        "total": r"^(\d+) jobs listed across \d+ organisations", "host": "several (see the list in policy_orgs.py)",
        "apply_note": "Inferred from the reader type, not checked: the organisation's own applicant-tracking system or careers page.",
        "ui": {
            "group": "Organisations",
            "read_new": "<b>Normal</b>: reads every organisation's own job list (applicant-tracking feed or careers page) and saves what it finds: new jobs are added and stored jobs are refreshed. A full run took 3 min 14 s on 25 Nov 2026.",
            "read_all": "<b>Everything again</b>: the same as Normal. policy_orgs.py has no switch for re-reading stored jobs (no --force), so both choices run the same command.",
            "empl_hint": "Nothing ticked = every organisation. A ticked name also matches any organisation whose name contains it.",
            "much_hint": "With no organisation ticked and no limit this is a <b>full update</b>: it also notes which jobs the organisations still list, and stored jobs they no longer list are hidden as closed. Organisations that refuse plain requests (marked chrome_only in policy_orgs.py) are skipped. When some organisations fail, the run still counts as a full run (policy_orgs.py then ends with exit code 1).",
            "foot_hint": "Policy organisations needs no login and no browser: the update runs in the background on this computer. Pages that need a real Chrome are only read when you run policy_orgs.py by hand with --chrome.",
        },
    },
    {
        "key": "intl_orgs", "folder": "finder_intl_orgs", "label": "International bodies", "source": "intl_orgs", "port": 8531,
        "kind": "orgs", "icon": "🌍",
        "status": "built 2026-11-25: only United Nations tested (434 listed, 3 saved in a test); UNDP failed with a connection error; the other bodies not tested; no full run; dashboard 8531 not tested",
        "total": r"^(\d+) jobs listed across \d+ organisations", "host": "several (see the list in intl_orgs.py)",
        "apply_note": "Inferred from the reader type, not checked: each body's own career site (UN Careers, Oracle, Workday, SuccessFactors, Avature ...).",
        "ui": {
            "group": "Bodies",
            "read_new": "<b>Normal</b>: reads every body's own vacancy list and saves what it finds: new jobs are added and stored jobs are refreshed. Only the United Nations has been tested so far (25 Nov 2026); the other bodies have not.",
            "read_all": "<b>Everything again</b>: the same as Normal. intl_orgs.py has no switch for re-reading stored jobs (no --force), so both choices run the same command.",
            "empl_hint": "Nothing ticked = every body. A ticked name also matches any body whose name contains it.",
            "much_hint": "With no body ticked and no limit this is a <b>full update</b>: it also notes which jobs the bodies still list, and stored jobs they no longer list are hidden as closed. OECD, the European Investment Bank and the Council of the EU refuse plain requests (chrome_only) and are skipped. When some bodies fail, the run still counts as a full run (intl_orgs.py then ends with exit code 1).",
            "foot_hint": "International bodies needs no login. The update runs in the background on this computer. Some bodies (World Bank, OSCE, NATO) are read by the script in a headless browser; that part has not been tested. Pages that need a real Chrome are only read when you run intl_orgs.py by hand with --chrome.",
        },
    },
]

PLATFORM_ROWS = [
    ("| Policy organisations | policy_orgs/ | **Inferred from the reader type, not checked:** the organisation's own applicant-tracking system "
     "(Greenhouse, Lever, Ashby, Workable, SmartRecruiters, Recruitee, Teamtailor, Personio, BambooHR, Pinpoint, Workday, SuccessFactors, iCIMS) "
     "or its own careers page. Only 30 of 137 stored jobs have an apply_url (29 Nov 2026). |"),
    ("| International bodies | intl_orgs/ | **Inferred from the reader type, not checked:** each body's own career site: UN Careers (careers.un.org), "
     "UNDP (Oracle Recruiting Cloud), UNICEF (jobs.unicef.org), World Bank (Cornerstone), IMF (Workday), EBRD (SuccessFactors), "
     "Council of Europe and ECB (Avature), OSCE (vacancies.osce.org), NATO (Taleo), EPSO and European Parliament (Gestmax). |"),
]

INDEX_ROWS = {
    6: ("| G6 | Policy organisations (think tanks, policy institutes, research foundations, policy-minded charities) | Each organisation's "
        "applicant-tracking feed or careers page, read by `policy_orgs/feeds.py` through the shared loop `policy_orgs/runner.py` | "
        "**built, full run tested** (25 Nov: 92 organisations read, 130 jobs listed, 9 failed, 2 blocked; 137 stored); dashboard 8530 not tested, see 23 | no |"),
    7: ("| G7 | International bodies (UN, IMF, EBRD, World Bank, ...) | Each body's own career site, read by `intl_orgs/intl_orgs.py` "
        "through the same loop `policy_orgs/runner.py` | **built, only United Nations tested** (25 Nov: 434 listed, 3 saved in a test); "
        "UNDP failed; other bodies not tested; no full run; dashboard 8531 not tested, see 24 | no |"),
}

# ---------------------------------------------------------------------------------------------------- SITE block pieces
HEAD_FINDAJOB = r'''LABEL = "@LABEL@"
SOURCE = "@SRC@"
PORT = int(os.environ.get("FINDER_PORT", "@PORT@"))
SITE_DIR = ROOT / "@SRC@"
DB_PATH = Path(os.environ.get("FINDER_DB") or SITE_DIR / "@SRC@.sqlite")
USER_DB = Path(os.environ.get("FINDER_USER_DB") or ROOT.parent / "user_data" / "user_@SRC@.sqlite")   # your ratings, kept apart from the other finders
SCRAPER = SITE_DIR / "@SRC@.py"
NEEDS_CHROME = True                                      # findajob.py works inside a real Chrome (port 9230)
DEFAULT_RATE_TYPES = []
TOTAL_RE = r"^(\d+) matching jobs on "                   # the site's own count, printed by the scraper
COUNTS_RE = r"New jobs saved: (\d+)\s+Refreshed: (\d+)"
EMPLOYERS = {}                                           # no tick list for this source'''

HEAD_ORGS = r'''LABEL = "@LABEL@"
SOURCE = "@SRC@"
PORT = int(os.environ.get("FINDER_PORT", "@PORT@"))
SITE_DIR = ROOT / "@SRC@"
DB_PATH = Path(os.environ.get("FINDER_DB") or SITE_DIR / "@SRC@.sqlite")
USER_DB = Path(os.environ.get("FINDER_USER_DB") or ROOT.parent / "user_data" / "user_@SRC@.sqlite")   # your ratings, kept apart from the other finders
SCRAPER = SITE_DIR / "@SRC@.py"
NEEDS_CHROME = False
DEFAULT_RATE_TYPES = []
TOTAL_RE = r"^(\d+) jobs listed across \d+ organisations"   # printed by runner.py at the end of every run
COUNTS_RE = r"New jobs saved: (\d+)\s+Refreshed: (\d+)"


def org_names():
    """The organisation names, read from the scraper file's text. The file is parsed, never imported or run,
    because it needs packages this dashboard does not."""
    import ast
    try:
        text = SCRAPER.read_text(encoding="utf-8")
    except OSError:
        return []
    names = []

    def add(n):
        if isinstance(n, str) and n.strip() and n not in names:
            names.append(n)
    try:
        for node in ast.walk(ast.parse(text)):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "O"
                    and node.args and isinstance(node.args[0], ast.Constant)):
                add(node.args[0].value)
            elif isinstance(node, ast.Dict):
                d = {k.value: v for k, v in zip(node.keys, node.values) if isinstance(k, ast.Constant)}
                if "platform" in d and isinstance(d.get("name"), ast.Constant):
                    add(d["name"].value)
    except SyntaxError:
        for line in text.splitlines():
            if not line.lstrip().startswith("#"):
                for m in re.finditer(r"(?<![\w.])O\(\s*([\"'])(.+?)\1\s*,", line):
                    add(m.group(2))
    return names


EMPLOYERS = {n: n for n in org_names()}                  # name -> name (the tick list)'''

BODY = r'''def cap(s):
    return s[:1].upper() + s[1:] if s else s


def site_extras(con):
    """The jobs the site listed at the last complete run (job_order, written by the scraper)."""
    try:
        live = {r[0] for r in con.execute("select job_id from job_order")}
    except sqlite3.Error:
        live = set()
    return {"live": live}


def row_to_job(r, ex):
    try:
        raw = json.loads(r["raw_record"] or "{}")
    except ValueError:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    j_company = clean(r["company"])
    jid = str(r["job_id"])
    gone = bool(ex["live"]) and jid not in ex["live"]
    if SOURCE == "findajob":
        tags = raw.get("tags") if isinstance(raw.get("tags"), list) else []
        types = [cap(str(t)) for t in tags if t]
        sectors = []
    else:
        types = [cap(str(t)) for t in ([j_company] if j_company else []) if t]
        sectors = [cap(str(t)) for t in ([raw.get("platform")] if raw.get("platform") else []) if t]
    return {
        "location": clean(r["location"]),
        "loc": clean(r["location"]).split(";")[0].split(",")[-1].strip() if clean(r["location"]) else "",
        "types": types, "sectors": sectors, "contract": "", "commences": "", "deadline_text": "",
        "gone": gone,
        "gone_note": f"Not in the {LABEL} list at the last full update: probably taken down." if gone else "",
    }


def update_form():
    have = {}
    for j in JOBS:
        for t in j["types"]:
            have[t] = have.get(t, 0) + 1
    if EMPLOYERS:
        return {"types": [{"name": n, "have": have.get(n, 0)} for n in sorted(EMPLOYERS)]}
    return {"types": []}
'''

TAIL_FINDAJOB = r'''def build_command(o):
    """Page options -> findajob.py's command line. Only flags that script has: --delay --limit --force --all.
    A run with no limit starts at page 1 and is a full run: the scraper then saves the list of live jobs."""
    cmd = [sys.executable, "-X", "utf8", "-u", str(SCRAPER), "--delay", str(o["delay"]), "--all"]
    if o["limit"]:
        cmd += ["--limit", str(o["limit"])]
    if o["mode"] == "all":
        cmd.append("--force")
    return cmd


def parse_options(body, num):
    return {"types": [],
            "keyword": "",
            "limit": num("limit", 0, 0, 100000),
            "delay": max(0.5, min(10.0, float(body.get("delay") or 1.0))),
            "mode": "all" if body.get("mode") == "all" else "new",
            "backup": bool(body.get("backup", True))}


def is_full(o):
    return not o["types"] and not o["limit"]'''

TAIL_ORGS = r'''def build_command(o):
    """Page options -> runner.py's command line. Only flags it has: --delay --limit --org (repeatable) --all.
    It has no --force and no --only. Nothing ticked and no limit = a full run."""
    cmd = [sys.executable, "-X", "utf8", "-u", str(SCRAPER), "--delay", str(o["delay"]), "--all"]
    for t in o["types"]:
        cmd += ["--org", t]
    if o["limit"]:
        cmd += ["--limit", str(o["limit"])]
    return cmd


def parse_options(body, num):
    valid = set(EMPLOYERS)
    return {"types": [t for t in (body.get("types") or []) if t in valid],
            "keyword": "",
            "limit": num("limit", 0, 0, 100000),
            "delay": max(1.0, min(10.0, float(body.get("delay") or 1.0))),
            "mode": "all" if body.get("mode") == "all" else "new",
            "backup": bool(body.get("backup", True))}


def is_full(o):
    return not o["types"] and not o["limit"]'''

# ---------------------------------------------------------------------------------------------------- launcher templates
CMD_TMPL = r'''#!/bin/bash
# Double-click to open the Public bodies dashboard. Starts what it needs; if it is already running it just opens the page.
SCRIPTS="$(cd "$(dirname "$0")/.." && pwd)"
PORT=8523
if lsof -ti tcp:$PORT >/dev/null 2>&1; then
  echo "Public bodies dashboard is already running: opening it."
  open "http://127.0.0.1:$PORT"
  exit 0
fi
cd "$SCRIPTS/finder_public_bodies" || exit 1
(sleep 2 && open "http://127.0.0.1:$PORT") &
if [ -x "$SCRIPTS/../venv-mac/bin/python" ]; then PY="$SCRIPTS/../venv-mac/bin/python"; else PY=python3; fi
echo "Public bodies dashboard: http://127.0.0.1:$PORT   (close this window, or press Ctrl+C, to stop it)"
"$PY" server.py
read -p "Stopped. Press Enter to close..."
'''

BAT_TMPL = r'''@echo off
rem Double-click to open the Public bodies dashboard (Windows). Starts it, then opens the page.
cd /d "%~dp0..\finder_public_bodies"
start "" cmd /c "timeout /t 3 >nul & start http://127.0.0.1:8523"
if exist "%~dp0..\..\venv\Scripts\python.exe" ( "%~dp0..\..\venv\Scripts\python.exe" server.py ) else ( python server.py )
pause
'''

VERIFY_TMPL = r'''    "@KEY@": {
        "label": "@LABEL@", "db": SCRIPTS / "@SRC@" / "@SRC@.sqlite", "finder": SCRIPTS / "@FOLDER@", "db_env": "FINDER_DB",
        "logs": [SCRIPTS / "@SRC@" / "last_scrape_from_finder.log", SCRIPTS / "@SRC@" / "last_run.log"],
        "total_re": r"@TOTAL@", "done_re": r"Update finished: Finished\.|^Summary:", "host": "@HOST@",
        "real_port": @PORT@, "update_test": "log",
        "required": {"job_id": 100, "title": 100, "job_url": 100, "company": 100, "description": 90},
        "spec": "@LABEL@", "coverage_band": 0.03, "full_run": SCRIPTS / "@SRC@" / "last_full_run.json", "gone": "job_order",
        "launcher": "@LABEL@ Dashboard",
        "apply_note": "@NOTE@",
    },'''

SOURCES_TMPL = r'''    "@KEY@": {
        "label": "@LABEL@", "icon": "@ICON@", "dir": os.path.join(BASE_DIR, "@SRC@"), "script": "@SRC@.py",
        "db": "@SRC@.sqlite", "csv": "@SRC@_jobs.csv", "status": "@STATUS@",
    },'''

# ---------------------------------------------------------------------------------------------------- bookkeeping
PROBLEMS = []     # anchors that failed etc.: if any, nothing is written
PLAN = []         # files to write
SKIPPED = []      # things already done / left alone
WARNINGS = []
CREATED_FINDERS = []


def problem(msg):
    PROBLEMS.append(msg)


def rel(p):
    try:
        return Path(p).resolve().relative_to(PROJECT).as_posix()
    except ValueError:
        return str(p)


def read_text(path):
    txt = path.read_bytes().decode("utf-8")
    eol = "\r\n" if "\r\n" in txt else "\n"
    return txt.replace("\r\n", "\n"), eol


def to_bytes(txt, eol):
    return (txt.replace("\n", "\r\n") if eol == "\r\n" else txt).encode("utf-8")


def _pat_text(pat):
    return pat if isinstance(pat, str) else pat.pattern


def check_once(text, pat, owner, label):
    n = text.count(pat) if isinstance(pat, str) else len(list(pat.finditer(text)))
    if n != 1:
        problem(f"{owner}: anchor '{label}' matches {n} times (must be exactly 1): {_pat_text(pat)[:110]!r}")
        return False
    return True


def apply_one(text, pat, repl):
    if isinstance(pat, str):
        i = text.index(pat)
        r = repl(None) if callable(repl) else repl
        return text[:i] + r + text[i + len(pat):]
    return pat.sub(lambda m: repl(m) if callable(repl) else repl, text, count=1)


def do_edits(text, owner, items):
    """items: (label, literal-or-compiled-regex, replacement-or-callable). All anchors are checked before any change."""
    ok = True
    for label, pat, _ in items:
        ok &= check_once(text, pat, owner, label)
    if not ok:
        return None
    for _, pat, repl in items:
        text = apply_one(text, pat, repl)
    return text


def plan_write(path, new, note, exe=False):
    if path.suffix.lower() in (".sqlite", ".csv"):
        raise RuntimeError(f"refusing to touch {path}")
    old = path.read_bytes() if path.exists() else None
    if old == new:
        SKIPPED.append(f"{rel(path)}: already up to date")
        return
    if path.suffix == ".py":
        try:
            compile(new.decode("utf-8"), str(path), "exec")
        except SyntaxError as e:
            problem(f"{rel(path)}: the new text would not compile: {e}")
            return
    PLAN.append({"path": path, "old": old, "new": new, "note": note, "exe": exe})


def modify(path, fn):
    """fn(text_with_LF, owner) -> (new_text or None, [notes]). Keeps the file's line endings."""
    if not path.exists():
        problem(f"{rel(path)}: file not found")
        return
    try:
        text, eol = read_text(path)
    except UnicodeDecodeError as e:
        problem(f"{rel(path)}: not UTF-8 ({e})")
        return
    before = len(PROBLEMS)
    new, notes = fn(text, rel(path))
    if new is None or len(PROBLEMS) > before:
        return
    if new == text:
        SKIPPED.append(f"{rel(path)}: nothing to change (already done)")
        return
    plan_write(path, to_bytes(new, eol), "; ".join(notes))


def after_entry(text, anchor, owner):
    """Position just after the '},' that closes the dict entry holding `anchor`, if the closing '}' of the dict follows."""
    if not check_once(text, anchor, owner, "last entry of the dict"):
        return None
    end = text.index(anchor) + len(anchor)
    m = re.compile(r"(\s*\},)\s*\}").match(text, end)
    if not m:
        problem(owner + ": the entry holding the anchor is not followed by its closing brace and the closing brace of the dict")
        return None
    return m.end(1)


def has_key(text, key):
    return re.search(r'^\s*"%s":\s*\{' % re.escape(key), text, re.M) is not None


# ---------------------------------------------------------------------------------------------------- B: registrations
FA_ANCHOR = '{"key": "public_bodies", "label": "Public bodies", "dir": ROOT / "finder_public_bodies", "port": 8523},'


def fn_finder_all(text, owner):
    missing = [s for s in NEW if f'"key": "{s["key"]}"' not in text]
    if not missing:
        return text, []
    if not check_once(text, FA_ANCHOR, owner, "SITES: public_bodies line"):
        return None, []
    add = "".join('\n    {"key": "%s", "label": "%s", "dir": ROOT / "%s", "port": %d},' % (s["key"], s["label"], s["folder"], s["port"])
                  for s in missing)
    return text.replace(FA_ANCHOR, FA_ANCHOR + add, 1), ["SITES: add " + ", ".join(s["key"] for s in missing)]


SRC_ANCHOR = ('"status": "built 2026-11-25: one script, employers in public_bodies/employers.json (BoE, FCA, Ofcom, ICO, '
              'National Archives, British Council, BBC, Scottish Government, NI Assembly)",')


def fill(tmpl, s):
    return (tmpl.replace("@KEY@", s["key"]).replace("@LABEL@", s["label"]).replace("@SRC@", s["source"])
            .replace("@FOLDER@", s["folder"]).replace("@TOTAL@", s.get("total", "")).replace("@HOST@", s.get("host", ""))
            .replace("@PORT@", str(s["port"])).replace("@NOTE@", s.get("apply_note", ""))
            .replace("@ICON@", s["icon"]).replace("@STATUS@", s["status"]))


def fn_sources(text, owner):
    missing = [s for s in NEW if not has_key(text, s["key"])]
    if not missing:
        return text, []
    pos = after_entry(text, SRC_ANCHOR, owner)
    if pos is None:
        return None, []
    block = "\n    # Added by install_handoff.py: finders on ports 8524, 8530, 8531\n" + "\n".join(fill(SOURCES_TMPL, s) for s in missing)
    return text[:pos] + block + text[pos:], ["SOURCES: add " + ", ".join(s["key"] for s in missing)]


VERIFY_ANCHOR = ('"apply_note": "Each employer\'s own platform (Workday, Oracle, Eightfold, SuccessFactors, iTrent): '
                 'the job page is the apply page.",')


def fn_verify(text, owner):
    missing = [s for s in NEW if not has_key(text, s["key"])]
    if not missing:
        return text, []
    pos = after_entry(text, VERIFY_ANCHOR, owner)
    if pos is None:
        return None, []
    block = "\n" + "\n".join(fill(VERIFY_TMPL, s) for s in missing)
    return text[:pos] + block + text[pos:], ["SITES: add " + ", ".join(s["key"] for s in missing)]


NOT_BUILT_ANCHOR = "| Not built: UKHSA, CMA, Ofgem, AI Security Institute, ONS | civilservice/ |"


def fn_platforms(text, owner):
    rows = [r for r in PLATFORM_ROWS if r.split("|")[1].strip() + " | " + r.split("|")[2].strip() not in text]
    if not rows:
        return text, []
    if not check_once(text, NOT_BUILT_ANCHOR, owner, "'Not built:' row"):
        return None, []
    i = text.index(NOT_BUILT_ANCHOR)
    i = text.rfind("\n", 0, i) + 1
    return text[:i] + "\n".join(rows) + "\n" + text[i:], [f"add {len(rows)} rows before the 'Not built:' row"]


def launcher_text(tmpl, s):
    return tmpl.replace("finder_public_bodies", s["folder"]).replace("Public bodies", s["label"]).replace("8523", str(s["port"]))


def plan_launchers(s, force):
    d = SCRIPTS / "Site Dashboard"
    for ext, tmpl, eol, exe in ((".command", CMD_TMPL, "\n", True), (".bat", BAT_TMPL, "\r\n", False)):
        p = d / f"{s['label']} Dashboard{ext}"
        data = launcher_text(tmpl, s).replace("\n", eol).encode("utf-8")
        if p.exists() and not force:
            SKIPPED.append(f"{rel(p)}: " + ("already there" if p.read_bytes() == data else "exists with other content, left alone (use --force)"))
            continue
        plan_write(p, data, "launcher" + (" (made executable)" if exe else " (CRLF)"), exe)


# ---------------------------------------------------------------------------------------------------- A: the dashboards
def src_files():
    skip_dirs = {"__pycache__", ".git", "backups"}
    skip_ext = {".log", ".sqlite", ".csv", ".pyc", ".db"}
    out = []
    for p in sorted(SRC_FINDER.rglob("*")):
        if not p.is_file():
            continue
        rp = p.relative_to(SRC_FINDER)
        if set(rp.parts[:-1]) & skip_dirs:
            continue
        if p.suffix.lower() in skip_ext or p.name == ".DS_Store" or p.name.endswith(("-wal", "-shm", "-journal")):
            continue
        out.append(rp)
    return out


def block_for(s):
    head = HEAD_FINDAJOB if s["kind"] == "findajob" else HEAD_ORGS
    tail = TAIL_FINDAJOB if s["kind"] == "findajob" else TAIL_ORGS
    text = head + "\n\n\n" + BODY + "\n\n" + tail
    return text.replace("@LABEL@", s["label"]).replace("@SRC@", s["source"]).replace("@PORT@", str(s["port"]))


def transform_server(s, text, owner):
    start_re = re.compile(r"^# =+ SITE:[^\n]*$", re.M)
    end_re = re.compile(r"^# =+ end of SITE[^\n]*$", re.M)
    block_re = re.compile(r"^(# =+ SITE:)[^\n]*\n.*?^(# =+ end of SITE[^\n]*)$", re.M | re.S)
    doc_re = re.compile(r'\A"""Job Finder for Public bodies:.*?"""', re.S)
    today = date.today().strftime("%d %b %Y").lstrip("0")
    doc = ('"""Job Finder for %s: a copy of ../finder_public_bodies (same page and code; only the SITE block and a few strings differ), '
           'made %s.\n\nRun:  python server.py        (then open http://127.0.0.1:%d)\n'
           'Reads %s/%s.sqlite read-only. The "Update jobs" button runs %s/%s.py.\n"""'
           % (s["label"], today, s["port"], s["source"], s["source"], s["source"], s["source"]))
    block = block_for(s)
    items = [
        ("SITE block start marker", start_re, lambda m: m.group(0)),
        ("SITE block end marker", end_re, lambda m: m.group(0)),
        ("whole SITE block", block_re, lambda m: m.group(1) + " " + s["label"] + "\n" + block + "\n" + m.group(2)),
        ("docstring", doc_re, doc),
    ]
    if s["kind"] == "findajob":
        items.append(("CDP_PORT line", "CDP_PORT = 9223", "CDP_PORT = 9230"))
    else:
        items.append(("full-run test in scrape_worker", 'if result == "Finished." and is_full(o) and total:',
                      'if code == 1 and not SC["stopping"] and is_full(o) and total:\n'
                      '            scrape_log("Exit code 1 means some organisations failed. This was a full run and a total was printed, so it is '
                      'recorded as a full run anyway (runner.py returns 1 on every full run today).")\n'
                      '        if (result == "Finished." or (code == 1 and not SC["stopping"])) and is_full(o) and total:'))
        items.append(("exit code 1 message", 'result = "Finished, but some jobs failed. Run it again to retry them."',
                      'result = "Finished, but some organisations failed (see the log). Run it again to retry them."'))
    # the three SITE-block anchors are overlapping views of the same text: check them all, apply only the block
    ok = True
    for label, pat, _ in items:
        ok &= check_once(text, pat, owner, label)
    if not ok:
        return None
    for label, pat, repl in items:
        if label in ("SITE block start marker", "SITE block end marker"):
            continue
        text = apply_one(text, pat, repl)
    return text


def transform_index(s, text, owner):
    u = s["ui"]
    label = s["label"]
    legend_re = re.compile(r'<fieldset>(\s*)<legend>Employers (<button class="linkish" id="typesAll")')

    def legend(m):
        if s["kind"] == "findajob":
            return f'<fieldset hidden style="display:none">{m.group(1)}<legend>Employers {m.group(2)}'
        return f'<fieldset>{m.group(1)}<legend>{u["group"]} {m.group(2)}'

    items = [
        ("title", "<title>Job Finder - Public bodies</title>", f"<title>Job Finder - {label}</title>"),
        ("side label", '<div class="brand-sub" id="siteLine">Public bodies</div>', f'<div class="brand-sub" id="siteLine">{label}</div>'),
        ("window heading", '<h2 id="scrapeTitle">Update Public bodies jobs</h2>', f'<h2 id="scrapeTitle">Update {label} jobs</h2>'),
        ("What to read: new", "<b>New jobs only</b>: reads every employer's own job list (Bank of England, FCA, Ofcom, ICO, BBC, British Council, "
                              "Scottish Government, NI Assembly ...) and opens only the jobs not stored yet. A few minutes.", u["read_new"]),
        ("What to read: all", "<b>Everything again</b>: re-reads every job page too.", u["read_all"]),
        ("employers fieldset legend", legend_re, legend),
        ("employers hint", "Nothing ticked = every employer.", u["empl_hint"]),
        ("full update hint", "With no employer ticked and no limit this is a <b>full update</b>: it also notes which jobs Public bodies still lists, "
                             "and stored jobs it no longer lists are hidden as closed.", u["much_hint"]),
        ("footer hint", "Public bodies needs no login and no browser: the update runs in the background on this computer.", u["foot_hint"]),
    ]
    if s["kind"] == "findajob":
        items.append(("delay input", 'data-opt="delay" value="1" min="1" max="10"', 'data-opt="delay" value="1" min="0.5" max="10"'))
    return do_edits(text, owner, items)


def leftovers(path_label, text):
    for n, line in enumerate(text.splitlines(), 1):
        if "a copy of ../finder_public_bodies" in line:
            continue                                     # the new docstring names its model on purpose
        if re.search(r"public.bodies|8523", line, re.I):
            WARNINGS.append(f"{path_label} line {n} still mentions public bodies / 8523: {line.strip()[:100]}")


def plan_finder(s, force):
    dest = SCRIPTS / s["folder"]
    if dest.exists() and not force:
        SKIPPED.append(f"{rel(dest)}/: folder exists, left alone (use --force to rebuild it; old files are backed up)")
        return
    if not SRC_FINDER.is_dir():
        problem(f"{rel(SRC_FINDER)}: source dashboard folder not found")
        return
    files = src_files()
    for need in ("server.py", "static/index.html", "static/app.js", "static/app.css"):
        if Path(need) not in files:
            problem(f"{rel(SRC_FINDER)}/{need}: file not found")
            return
    for rp in files:
        src = SRC_FINDER / rp
        key = rp.as_posix()
        owner = f"{rel(src)} -> {s['folder']}/{key}"
        data = src.read_bytes()
        note = "copied unchanged"
        if key in ("server.py", "static/index.html"):
            try:
                txt = data.decode("utf-8")
            except UnicodeDecodeError as e:
                problem(f"{owner}: not UTF-8 ({e})")
                continue
            eol = "\r\n" if "\r\n" in txt else "\n"
            txt = txt.replace("\r\n", "\n")
            new = transform_server(s, txt, owner) if key == "server.py" else transform_index(s, txt, owner)
            if new is None:
                continue
            leftovers(f"{s['folder']}/{key}", new if key == "static/index.html" else re.sub(
                r"(?s)^(# =+ SITE:).*?^(# =+ end of SITE)", "", new, flags=re.M))
            data = to_bytes(new, eol)
            note = "copied; docstring, SITE block and strings replaced" if key == "server.py" else "copied; texts replaced"
        plan_write(dest / rp, data, note)
    CREATED_FINDERS.append(s)


# ---------------------------------------------------------------------------------------------------- C: the bug
def fn_findajob_py(text, owner):
    if "resume, bad_page = a.start_page, None" in text:
        return text, []
    items = [
        ("start variables", "page, read, last = a.start_page, 0, None",
         "page, read, last = a.start_page, 0, None\n"
         "    resume, bad_page = a.start_page, None   # resume: first page not completely processed; bad_page: lowest page that failed"),
        ("failed page", 'run.fail(f"page {page}", e)',
         'run.fail(f"page {page}", e)\n'
         '                if bad_page is None:\n'
         '                    bad_page = page   # a failed page was not processed'),
        ("after each page", "run.conn.commit()",
         'run.conn.commit()\n'
         '            if not (a.limit and run.n >= a.limit) or all(x["job_id"] in run.order for x in jobs):\n'
         '                resume = page + 1   # this page is completely processed'),
        ("last line", 'print(f"Pages read: {read} (last page {page}); next start page for a resumed run: {page + 1}", flush=True)',
         'next_page = bad_page if bad_page is not None else resume\n'
         '    print(f"Pages read: {read} (last page {page}); next start page for a resumed run: {next_page}", flush=True)'),
    ]
    new = do_edits(text, owner, items)
    return new, ["'next start page' now names the first page not completely processed"]


# ---------------------------------------------------------------------------------------------------- D: documentation
def load_spec():
    if not SPEC_FILE.exists():
        problem(f"{rel(SPEC_FILE)}: file not found (it holds the text of sections 18-24)")
        return None
    t = SPEC_FILE.read_text(encoding="utf-8").replace("\r\n", "\n").strip("\n")
    got = [(a, re.sub(r"\s*\(.*$", "", b).strip()) for a, b in re.findall(r"^# (\d+)\. (.*)$", t, re.M)]
    want = [(str(n), name) for n, name in SECTIONS]
    if got != want:
        problem(f"{rel(SPEC_FILE)}: the level-1 headings must be exactly {want}, found {got}")
        return None
    return t


def fn_specs(spec_text):
    def fn(text, owner):
        notes = []
        for n, sec in zip(range(1, 6), range(18, 23)):
            rows = list(re.finditer(r"^\| G%d \|[^\n]*$" % n, text, re.M))
            if len(rows) != 1:
                problem(f"{owner}: index row G{n} matches {len(rows)} times (must be exactly 1)")
                continue
            row = rows[0].group(0)
            old = 'see "Gov %d"' % n
            if row.count(old) == 1:
                if text.count(row) != 1:
                    problem(f"{owner}: index row G{n} text is not unique")
                    continue
                text = text.replace(row, row.replace(old, f"see {sec}"), 1)
                notes.append(f'G{n}: {old} -> see {sec}')
            elif f"see {sec}" not in row:
                problem(f"{owner}: index row G{n} has neither {old} nor 'see {sec}'")
        for n, after in ((6, 5), (7, 6)):
            if re.search(r"^\| G%d \|" % n, text, re.M):
                continue
            m = list(re.finditer(r"^\| G%d \|[^\n]*$" % after, text, re.M))
            if len(m) != 1:
                problem(f"{owner}: cannot place row G{n}: row G{after} matches {len(m)} times (must be exactly 1)")
                continue
            text = text[:m[0].end()] + "\n" + INDEX_ROWS[n] + text[m[0].end():]
            notes.append(f"add index row G{n}")
        present = [bool(re.search(r"^# %d\. %s\b" % (n, re.escape(name)), text, re.M)) for n, name in SECTIONS]
        numbers = re.findall(r"^# (1[89]|2[0-4])\. ", text, re.M)
        if all(present):
            pass
        elif any(present) or numbers:
            problem(f"{owner}: some of the headings 18-24 already exist ({len(numbers)} found) but not all seven with the right names")
        elif spec_text is not None and check_once(text, re.compile(r"^# 17\. eFinancialCareers", re.M), owner, "section 17 heading"):
            text = text.rstrip("\n") + "\n\n" + spec_text.strip("\n") + "\n"
            notes.append("append sections 18-24")
        return text, notes
    return fn


# ---------------------------------------------------------------------------------------------------- apply
def backup_path(p):
    b = BACKUP / p.resolve().relative_to(PROJECT)
    if b.exists():
        b = b.with_name(b.name + "." + time.strftime("%Y%m%d-%H%M%S"))
    return b


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def apply_plan():
    for it in PLAN:                                   # 1. every backup first
        if it["old"] is not None:
            b = backup_path(it["path"])
            b.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(it["path"], b)
            print(f"  backup  {rel(it['path'])} -> {rel(b)}")
    for it in PLAN:                                   # 2. then the writes
        p = it["path"]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(it["new"])
        if it["exe"]:
            os.chmod(p, p.stat().st_mode | 0o755)
        print(f"  wrote   {rel(p)}")
    print("\npy_compile on every Python file created or changed:")
    bad = 0
    with tempfile.TemporaryDirectory() as td:
        for i, it in enumerate(x for x in PLAN if x["path"].suffix == ".py"):
            try:
                py_compile.compile(str(it["path"]), cfile=os.path.join(td, f"{i}.pyc"), doraise=True)
                print(f"  OK      {rel(it['path'])}")
            except py_compile.PyCompileError as e:
                bad += 1
                print(f"  FAILED  {rel(it['path'])}: {e}")
    print("\nStatic files of the new dashboards (must be byte-identical to finder_public_bodies):")
    for s in CREATED_FINDERS:
        for name in ("app.js", "app.css"):
            same = sha(SRC_FINDER / "static" / name) == sha(SCRIPTS / s["folder"] / "static" / name)
            print(f"  {'identical' if same else 'DIFFERENT'}  {s['folder']}/static/{name}")
            bad += 0 if same else 1
    return bad


def main():
    ap = argparse.ArgumentParser(description="Finish the hand-off (default: dry run).")
    ap.add_argument("--apply", action="store_true", help="write the changes")
    ap.add_argument("--force", action="store_true", help="rebuild finder_* folders and launchers that already exist (old files are backed up)")
    ap.add_argument("--verbose", "-v", action="store_true", help="dry run: also show the text changes of modified files")
    args = ap.parse_args()

    print(f"Project: {PROJECT}\nScripts: {SCRIPTS}\nMode:    {'APPLY' if args.apply else 'DRY RUN (nothing is written; add --apply)'}\n")
    if SCRIPTS.name != "site-scraping-scripts":
        WARNINGS.append(f"this script's folder is called '{SCRIPTS.name}', not 'site-scraping-scripts'")

    spec_text = load_spec()
    for s in NEW:
        plan_finder(s, args.force)
    modify(SCRIPTS / "finder_all" / "server.py", fn_finder_all)
    modify(SCRIPTS / "sources.py", fn_sources)
    modify(SCRIPTS / "verify" / "verify_site.py", fn_verify)
    for s in NEW:
        plan_launchers(s, args.force)
    modify(SCRIPTS / "apply" / "NEW_SOURCE_PLATFORMS.md", fn_platforms)
    modify(SCRIPTS / "findajob" / "findajob.py", fn_findajob_py)
    modify(SPECS_MD, fn_specs(spec_text))

    if PROBLEMS:
        print("STOPPED: these anchors or checks failed. NOTHING was changed.\n")
        for p in PROBLEMS:
            print("  -", p)
        return 2

    print("Planned changes:")
    for it in PLAN:
        kind = "MODIFY " if it["old"] is not None else "CREATE "
        print(f"  {kind} {rel(it['path'])}  [{it['note']}]")
        if args.verbose and not args.apply and it["old"] is not None and it["path"].suffix in (".py", ".md", ".html"):
            a = it["old"].decode("utf-8").splitlines()
            b = it["new"].decode("utf-8").splitlines()
            for line in difflib.unified_diff(a, b, "before", "after", lineterm="", n=1):
                print("      " + line[:160])
    if SKIPPED:
        print("\nSkipped:")
        for x in SKIPPED:
            print("  -", x)
    if WARNINGS:
        print("\nWarnings (not blocking):")
        for w in WARNINGS:
            print("  !", w)
    if not PLAN:
        print("\nNothing to do.")
        return 0
    if not args.apply:
        print(f"\nDry run: {len(PLAN)} file(s) would be written. Run again with --apply to write them. Backups go to {rel(BACKUP)}/.")
        return 0

    print("\nWriting:")
    bad = apply_plan()
    print("\nDone." if not bad else f"\nDone, but {bad} check(s) failed: see above. Originals are in {rel(BACKUP)}/.")
    return 0 if not bad else 3


if __name__ == "__main__":
    sys.exit(main())
