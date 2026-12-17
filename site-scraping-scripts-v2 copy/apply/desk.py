"""Apply Desk: one local page to work through the good jobs and apply.

Run:  venv-mac/bin/python site-scraping-scripts/apply/desk.py      (or double-click "Apply Desk.command")
Open: http://127.0.0.1:8513

Pages
  /          Queue: open, non-duplicate Strong jobs (Possible too if ticked), soonest deadline first
  /job?key=  One job: advert, why it scored, tailored CV (preview + PDF), cover letter, form answers, status, notes,
             "Open form and fill" (Supported platforms: fills via apply.py; others: opens the link in the apply Chrome on port 9224)
  /tracker   Counts per status, applied this week, upcoming deadlines, applied list

Nothing here ever clicks Submit. Your own data (status, notes, edited drafts) is in apply/desk.sqlite; saved answers
go into apply/apply.sqlite (answers table) so apply.py fill uses them. Drafts from apply/drafts/*.json are imported on
start and with "Reload drafts"; a draft you have edited (source 'alex') is never overwritten.
Standard library only (plus Playwright inside apply.py fill).
"""
import html
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
import answer_types
import apply                                    # noqa: E402  (db, norm, candidate_jobs, platform_of, load_me, answer_for, profile_key, best_option)
import cv_render                                # noqa: E402
import cover_letter                              # noqa: E402
import link_test                                 # noqa: E402
import live_reload                               # noqa: E402
from cover_letter import cover_need, write_letter, letter_pdf, is_letter_approved, approve_letter, unapprove_letter  # noqa: E402

PORT = int(os.environ.get("DESK_PORT", "8513"))
DESK_DB = Path(os.environ.get("DESK_DB") or HERE / "desk.sqlite")
DRAFTS = Path(os.environ.get("DESK_DRAFTS") or HERE / "drafts")
PORTALS = HERE / "portals.sqlite"
CDP = os.environ.get("DESK_CDP") or "http://127.0.0.1:9224"
FONTS = ROOT / "finders" / "bright" / "static" / "fonts"
STATUSES = ["to do", "ready", "applied", "interview", "offer", "rejected", "skip"]
PAGE = 50
e = html.escape


# ---------------------------------------------------------------- desk.sqlite
def ddb():
    c = sqlite3.connect(DESK_DB, timeout=20)
    c.executescript("""
    CREATE TABLE IF NOT EXISTS track(key TEXT PRIMARY KEY, status TEXT, applied_at TEXT, updated_at TEXT, notes TEXT);
    CREATE TABLE IF NOT EXISTS drafts(key TEXT, kind TEXT, qtext TEXT, text TEXT, source TEXT, updated_at TEXT,
        label TEXT, file TEXT, PRIMARY KEY(key, kind, qtext));
    CREATE TABLE IF NOT EXISTS queue(key TEXT PRIMARY KEY, site TEXT, job_id TEXT, title TEXT, company TEXT, location TEXT,
        score INTEGER, band TEXT, confidence TEXT, reasons TEXT, job_url TEXT, apply_url TEXT, deadline TEXT,
        deadline_raw TEXT, platform TEXT, form_url TEXT);
    CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT);
    CREATE TABLE IF NOT EXISTS events(at TEXT, key TEXT, what TEXT);
    """)
    return c


def now():
    return datetime.now().isoformat(timespec="seconds")


def log_event(c, key, what):
    c.execute("insert into events values(?,?,?)", (now(), key, what))


# ---------------------------------------------------------------- drafts import
def import_drafts():
    """Read every apply/drafts/*.json. Returns (added or updated, kept because Alex edited them, bad files)."""
    c, n, kept, bad = ddb(), 0, 0, []
    if not DRAFTS.exists():
        return 0, 0, []
    for f in sorted(DRAFTS.glob("*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception as ex:
            bad.append(f"{f.name}: {ex}")
            continue
        if isinstance(data, dict):
            data = [data]
        for d in data if isinstance(data, list) else []:
            key = (d or {}).get("key")
            if not key or ":" not in key:
                continue
            rows = []
            if d.get("cover_letter"):
                rows.append(("cover", "", d["cover_letter"], ""))
            if d.get("cv_summary"):
                rows.append(("cv_summary", "", d["cv_summary"], ""))
            if d.get("cv_focus"):
                rows.append(("cv_focus", "", json.dumps(list(d["cv_focus"])), ""))
            if d.get("notes"):
                rows.append(("note", "", d["notes"], ""))
            for a in d.get("answers") or []:
                if a and a.get("question") and a.get("answer") is not None:
                    rows.append(("answer", apply.norm(a["question"]), str(a["answer"]), a["question"]))
            for kind, q, text, label in rows:
                old = c.execute("select source, text from drafts where key=? and kind=? and qtext=?", (key, kind, q)).fetchone()
                if old and old[0] == "alex":
                    kept += 1
                    continue
                if old and old[1] == text:
                    continue
                c.execute("insert or replace into drafts values(?,?,?,?,?,?,?,?)", (key, kind, q, text, "claude", now(), label, f.name))
                n += 1
    c.commit()
    return n, kept, bad


def drafts_for(c, key):
    out = {"cover": None, "cv_summary": None, "cv_focus": None, "note": None, "answers": {}}
    for kind, q, text, src, label, at in c.execute("select kind, qtext, text, source, label, updated_at from drafts where key=?", (key,)):
        rec = {"text": text, "source": src, "label": label, "at": at}
        if kind == "answer":
            out["answers"][q] = rec
        else:
            out[kind] = rec
    return out


def set_draft(c, key, kind, q, text, label=""):
    c.execute("insert or replace into drafts values(?,?,?,?,?,?,?,coalesce((select file from drafts where key=? and kind=? and qtext=?),''))",
              (key, kind, q, text, "alex", now(), label, key, kind, q))


# ---------------------------------------------------------------- job list
def clean(v):
    v = (v or "").strip()
    return "" if v == "_unknown_" else v


def good_date(s):
    """YYYY-MM-DD if it is a real date (placeholder years like 2050 count as unknown), else ''."""
    s = clean(s)[:10]
    if re.match(r"^\d{4}-\d{2}-\d{2}$", s) and "2000" < s < "2040":
        return s
    return ""


def portals_map():
    if not PORTALS.exists():
        return {}
    try:
        p = sqlite3.connect(f"file:{PORTALS}?mode=ro", uri=True, timeout=5)
        return {(s, j): (u or "", pl or "") for s, j, u, pl in p.execute("select site, job_id, final_url, platform from portals")}
    except Exception:
        return {}


STATE = {"building": False, "built_at": "", "error": "", "rows": [], "lock": threading.Lock()}


def build_queue():
    """Strong + Possible open non-duplicate jobs, with links, deadline, platform. Slow (~25 s: it reads every source DB)."""
    S = sqlite3.connect(f"file:{ROOT / 'relevance' / 'scores.sqlite'}?mode=ro", uri=True)
    extra = {(s, j): (loc, conf, rs) for s, j, loc, conf, rs in
             S.execute("select site, job_id, location, confidence, reasons from scores where dup=0 and band in ('Strong','Possible')")}
    A = apply.db()
    ajobs = {k: (pl, fu, dl, st) for k, pl, fu, dl, st in A.execute("select key, platform, form_url, deadline, state from jobs")}
    A.close()
    portals = portals_map()
    rows = []
    for site, jid, ju, au, cd, title, comp, score, band in apply.candidate_jobs(["Strong", "Possible"]):
        key = f"{site}:{jid}"
        loc, conf, rs = extra.get((site, jid), ("", "", ""))
        fin, pplat = portals.get((site, jid), ("", ""))
        aj = ajobs.get(key)
        plat = pplat or apply.platform_of(fin, clean(au), clean(ju), jid) or ""
        dl = good_date(cd) or (good_date(aj[2]) if aj else "")
        form = (aj[1] if aj and aj[3] == "read" else "") or fin
        if aj and aj[3] == "gone":
            continue                                    # Greenhouse says the job is taken down
        rows.append((key, site, jid, clean(title), clean(comp), clean(loc), score, band, conf, rs, clean(ju), clean(au), dl,
                     clean(cd), plat, form))
    c = ddb()
    c.execute("delete from queue")
    c.executemany("insert or replace into queue values(%s)" % ",".join("?" * 16), rows)
    c.execute("insert or replace into meta values('built_at', ?)", (now(),))
    c.commit()
    c.close()


def load_queue():
    c = ddb()
    cols = [d[1] for d in c.execute("pragma table_info(queue)")]
    rows = [dict(zip(cols, r)) for r in c.execute("select * from queue")]
    b = c.execute("select v from meta where k='built_at'").fetchone()
    c.close()
    STATE["rows"], STATE["built_at"] = rows, b[0] if b else ""


def rebuild_async():
    with STATE["lock"]:
        if STATE["building"]:
            return
        STATE["building"] = True

    def run():
        try:
            build_queue()
            load_queue()
            STATE["error"] = ""
        except Exception as ex:
            STATE["error"] = f"{type(ex).__name__}: {ex}"
            traceback.print_exc()
        finally:
            STATE["building"] = False
    threading.Thread(target=run, daemon=True).start()


def row_by_key(key):
    for r in STATE["rows"]:
        if r["key"] == key:
            return r
    c = ddb()
    cols = [d[1] for d in c.execute("pragma table_info(queue)")]
    r = c.execute("select * from queue where key=?", (key,)).fetchone()
    c.close()
    return dict(zip(cols, r)) if r else row_from_source(key)


def row_from_source(key):
    """A job that is not in the Queue (not scored Strong or Possible, a copy, or closed): its row is read straight from the
    source database, so the job finders' Apply button can open any advert. It is not added to the Queue."""
    site, _, jid = key.partition(":")
    if not jid or not re.fullmatch(r"[A-Za-z0-9_]+", site):
        return None
    try:
        src = source_row(site, jid)
    except sqlite3.Error:
        return None
    if not src:
        return None
    scored = None
    try:
        S = sqlite3.connect(f"file:{ROOT / 'relevance' / 'scores.sqlite'}?mode=ro", uri=True)
        scored = S.execute("select score, band, confidence, reasons from scores where site=? and job_id=?", (site, jid)).fetchone()
        S.close()
    except sqlite3.Error:
        pass
    score, band, conf, rs = scored or (None, "", "", "")
    ju, au = clean(src.get("job_url")), clean(src.get("apply_url"))
    fin, pplat = portals_map().get((site, jid), ("", ""))
    return {"key": key, "site": site, "job_id": jid, "title": clean(src.get("title")), "company": clean(src.get("company")),
            "location": clean(src.get("location")), "score": score, "band": band or "", "confidence": conf or "",
            "reasons": rs or "", "job_url": ju, "apply_url": au, "deadline": good_date(src.get("closing_date")),
            "deadline_raw": clean(src.get("closing_date")), "platform": pplat or apply.platform_of(fin, au, ju, jid) or "",
            "form_url": fin, "queued": False}


# ---------------------------------------------------------------- source DB (advert text)
_db_paths = {}


def source_db(site):
    if site in _db_paths:
        return _db_paths[site]
    import sources
    path = None
    if site in sources.SOURCES:
        try:
            path = sources.db_path(site)
        except Exception:
            path = None
    if not path or not os.path.exists(path):
        cands = [p for p in (ROOT / site).glob("*.sqlite") if p.stat().st_size > 0]
        path = str(max(cands, key=lambda p: p.stat().st_size)) if cands else None
    _db_paths[site] = path
    return path


def source_row(site, jid):
    path = source_db(site)
    if not path:
        return {}
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    try:
        for (src,) in c.execute("select distinct source from jobs").fetchall():     # uses the (source, job_id) index
            r = c.execute("select title, company, location, salary, description, posted_date, closing_date, job_url, apply_url "
                          "from jobs where source=? and job_id=?", (src, jid)).fetchone()
            if r:
                return dict(r)
    finally:
        c.close()
    return {}


def html_to_text(s):
    s = clean(s)
    if not s:
        return ""
    if "&lt;" in s and "<" not in s:
        s = html.unescape(s)
    if re.search(r"<(p|br|div|li|ul|strong|span|h\d)\b", s, re.I):
        s = re.sub(r"(?is)<(script|style).*?</\1>", "", s)
        s = re.sub(r"(?i)<br\s*/?>", "\n", s)
        s = re.sub(r"(?i)<li[^>]*>", "\n- ", s)
        s = re.sub(r"(?i)</(p|div|li|h\d|ul|ol|tr)>", "\n", s)
        s = re.sub(r"<[^>]+>", "", s)
        s = html.unescape(s)
    s = s.replace("\xa0", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n\s*\n+", "\n\n", s)
    return s.strip()


def job_text_for(key):
    """Advert text + drafted summary/focus for cv_render."""
    site, jid = key.split(":", 1)
    src = source_row(site, jid)
    r = row_by_key(key) or {}
    c = ddb()
    d = drafts_for(c, key)
    c.close()
    focus = json.loads(d["cv_focus"]["text"]) if d["cv_focus"] else []
    text = " ".join([r.get("title") or src.get("title") or "", html_to_text(src.get("description"))])
    return {"text": text, "summary": (d["cv_summary"]["text"] or None) if d["cv_summary"] else None, "focus": focus}


# ---------------------------------------------------------------- relevance reasons
_reason_cache = {}


def reasons(code):
    if not _reason_cache:
        S = sqlite3.connect(f"file:{ROOT / 'relevance' / 'scores.sqlite'}?mode=ro", uri=True)
        _reason_cache.update(dict(S.execute("select id, text from reason_text")))
        S.close()
    out = []
    for item in (code or "").split(","):
        if ":" in item:
            p, i = item.split(":", 1)
            out.append((int(p), _reason_cache.get(int(i), "?")))
    return out


# ---------------------------------------------------------------- opening forms
def cdp_alive():
    try:
        with urllib.request.urlopen(CDP + "/json/version", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def cdp_open(url):
    req = urllib.request.Request(CDP + "/json/new?" + urllib.parse.quote(url, safe=":/?&=%#+,;@~"), method="PUT")
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def can_autofill(key):
    A = apply.db()
    r = A.execute("select platform, state from jobs where key=?", (key,)).fetchone()
    A.close()
    plat = (r and r[0]) or (row_by_key(key) or {}).get("platform")
    if plat == "Greenhouse":
        return bool(r and r[1] == "read")
    if r and r[1] == "gone":
        return False
    return apply.has_filler(plat)          # every platform with a module in apply/fillers/


def run_fill(key):
    try:
        # Keep inside limit: no blocking wait, no-watch so it returns promptly when filled
        extra = ["--wait", "240", "--no-watch"]
        p = subprocess.run([sys.executable, "-u", str(HERE / "apply.py"), "fill", key] + extra, capture_output=True, text=True,
                           timeout=300, cwd=str(HERE), env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        return p.returncode, (p.stdout or "") + (("\n" + p.stderr) if p.stderr else "")
    except subprocess.TimeoutExpired as ex:
        try:
            A = apply.db()
            r = A.execute("select run_at from fill_runs where key=? and status='running' order by id desc limit 1", (key,)).fetchone()
            if r:
                curr_run_at = r[0]
            else:
                r2 = A.execute("select max(run_at) from fills where key=?", (key,)).fetchone()
                curr_run_at = r2[0] if (r2 and r2[0]) else datetime.now().strftime("%Y-%m-%d %H:%M:%S")

            boxes = A.execute("select count(*), sum(value != '') from fills where key=? and run_at=?", (key, curr_run_at)).fetchone()
            total_b = boxes[0] if (boxes and boxes[0]) else 0
            filled_b = boxes[1] if (boxes and boxes[1]) else 0
            left_b = total_b - filled_b
            A.execute(
                "update fill_runs set status='error', reason='Fill timed out after 300s', filled_count=?, left_count=? where key=? and run_at=?",
                (filled_b, left_b, key, curr_run_at)
            )
            if A.total_changes == 0:
                apply.record_fill_run(A, key, curr_run_at, "error", "Fill timed out after 300s", 1, "", 1, "", filled_b, left_b, "")
            A.commit()
            A.close()
        except Exception:
            pass
        out = ex.stdout
        if isinstance(out, bytes):
            out = out.decode("utf-8", errors="replace")
        return 1, (out or "") + "\nStopped after 5 minutes."


# ---------------------------------------------------------------- Auto-Fill Queue & Background Worker
def init_auto_fill_queue():
    c = ddb()
    c.executescript("""
    CREATE TABLE IF NOT EXISTS auto_fill_queue(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        key TEXT,
        watch INTEGER DEFAULT 1,
        include_cover INTEGER DEFAULT 1,
        status TEXT DEFAULT 'pending',
        created_at TEXT,
        started_at TEXT,
        finished_at TEXT,
        result_status TEXT,
        reason TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_afq_status ON auto_fill_queue(status);
    CREATE TABLE IF NOT EXISTS submitted_applications(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        key TEXT,
        submitted_at TEXT,
        fields_json TEXT,
        boxes_count INTEGER,
        run_at TEXT
    );
    CREATE INDEX IF NOT EXISTS idx_sub_key ON submitted_applications(key);
    """)
    # Survives Desk restarts: mark half-done runs as needing attention
    c.execute(
        "UPDATE auto_fill_queue SET status='needs_attention', result_status='needs_you', "
        "reason='Desk restarted during fill; needs attention', finished_at=? WHERE status='running'",
        (now(),)
    )
    c.commit()
    c.close()


def is_origin_allowed(origin_or_url):
    """CSRF/Origin check: only pages served from this computer."""
    if not origin_or_url:
        return False
    try:
        p = urllib.parse.urlparse(origin_or_url)
        host = (p.hostname or "").lower()
        if host in ("127.0.0.1", "localhost", "0.0.0.0"):
            return True
        return False
    except Exception:
        return False


def record_submission(key):
    """Mark job as applied/submitted and save an immutable dated snapshot of filled fields."""
    c_desk = ddb()
    try:
        _record_submission(c_desk, key)
    finally:
        c_desk.close()


def _record_submission(c_desk, key):
    sub_at = now()
    c_desk.execute("INSERT OR REPLACE INTO track(key, status, applied_at, updated_at) VALUES(?, 'applied', ?, ?)",
                   (key, sub_at, sub_at))

    # Pull latest fills snapshot from apply.sqlite
    A = apply.db()
    try:
        r_run = A.execute("SELECT run_at FROM fill_runs WHERE key=? ORDER BY id DESC LIMIT 1", (key,)).fetchone()
        target_run_at = r_run[0] if r_run else (A.execute("SELECT max(run_at) FROM fills WHERE key=?", (key,)).fetchone() or [sub_at])[0]
        boxes = apply.get_fill_boxes(A, key, target_run_at)
    finally:
        A.close()

    fields_data = [
        {"page": b[0], "field": b[1], "question": b[2], "value": b[3], "source": b[4], "required": b[5], "why_blank": b[6]}
        for b in boxes
    ]
    fields_json = json.dumps(fields_data)
    boxes_count = len(fields_data)

    c_desk.execute(
        "INSERT INTO submitted_applications(key, submitted_at, fields_json, boxes_count, run_at) VALUES(?,?,?,?,?)",
        (key, sub_at, fields_json, boxes_count, target_run_at)
    )
    log_event(c_desk, key, f"application submitted; immutable snapshot created ({boxes_count} fields)")
    c_desk.commit()


def duplicate_employer_warning(key):
    """Returns a warning string if another job has already been applied/submitted to the same employer, or None."""
    try:
        r = row_by_key(key) or {}
        comp = r.get("company", "").strip()
        if not comp:
            return None
        norm_comp = apply.norm(comp)
        if not norm_comp:
            return None

        c_desk = ddb()
        rows = c_desk.execute(
            "SELECT t.key, t.applied_at, q.title, q.company FROM track t "
            "JOIN queue q ON t.key=q.key WHERE t.status='applied' AND t.key != ?",
            (key,)
        ).fetchall()
        c_desk.close()

        for other_key, applied_at, o_title, o_comp in rows:
            if apply.norm(o_comp) == norm_comp:
                date_str = (applied_at or "")[:10]
                return f"Duplicate employer warning: You already submitted an application to {comp} ({o_title} on {date_str}). Most employers prefer a single active application."
    except Exception:
        pass
    return None


def _latest_outcomes(c_desk, A):
    """key -> (time, is_bad) for the LATEST fill run / Auto-Fill item of each job. An old failure that a later run fixed
    must not keep the job in 'Needs you'."""
    BAD = ("needs_you", "stuck", "error")
    latest = {}

    def see(key, at, bad):
        at = (at or "").replace("T", " ")
        if key not in latest or at >= latest[key][0]:
            latest[key] = (at, bad)

    try:
        for key, run_at, status in A.execute("SELECT key, run_at, status FROM fill_runs ORDER BY id"):
            see(key, run_at, status in BAD)
    except Exception:
        pass
    try:
        for key, st, res, fin, cre in c_desk.execute(
                "SELECT key, status, result_status, finished_at, created_at FROM auto_fill_queue ORDER BY id"):
            if st in ("queued", "running"):
                continue
            see(key, fin or cre, st == "needs_attention" or res in BAD)
    except Exception:
        pass
    return latest


def get_desk_four_lists():
    try:
        c_desk = ddb()
        A = apply.db()
        try:
            track_map = {row[0]: row[1] for row in c_desk.execute("SELECT key, status FROM track")}
            latest = _latest_outcomes(c_desk, A)
            cols = [d[1] for d in c_desk.execute("pragma table_info(queue)")]
            queue_rows = {r[0]: dict(zip(cols, r)) for r in c_desk.execute("SELECT * FROM queue")}
        finally:
            c_desk.close()
            A.close()

        bad_keys = {k for k, (_, bad) in latest.items() if bad}
        # Every job the Queue holds, plus any other job (e.g. from a finder page) I have tracked or that needs me.
        keys = list(queue_rows) + [k for k in list(track_map) + sorted(bad_keys) if k not in queue_rows]
        seen = set()

        to_apply, needs_you, applications, archive = [], [], [], []
        for k in keys:
            if not k or k in seen:
                continue
            seen.add(k)
            st = track_map.get(k) or ""
            if k in queue_rows:
                r = queue_rows[k]
            else:
                try:
                    r = row_by_key(k)
                except Exception:
                    r = None
                r = r or {"key": k, "title": k, "company": "", "platform": ""}
            if st in ("applied", "interview", "offer"):
                applications.append(r)
            elif st in ("archive", "rejected", "skip", "gone"):
                archive.append(r)
            elif k in bad_keys:
                needs_you.append(r)
            elif k in queue_rows:
                to_apply.append(r)
        return {
            "to_apply": to_apply,
            "needs_you": needs_you,
            "applications": applications,
            "archive": archive,
        }
    except Exception:
        return {"to_apply": [], "needs_you": [], "applications": [], "archive": []}


# ---------------------------------------------------------------- Learning from me: Remember this & Why us
def is_sensitive_or_declaration(field, question):
    t = f"{field} {question}".lower()
    if re.search(r"\b(password|passcode|secret|pin)\b", t):
        return True
    if re.search(r"\b(verification|security|access)\s+code\b", t):
        return True
    if re.search(r"\b(declaration|declare|signature|sign your name|electronic signature|certify|certif|acknowledge|consent|statement of truth|agree to the terms)\b", t):
        return True
    # "I confirm the above is true", "the information is accurate", "I agree", "terms and conditions"
    if re.search(r"\bconfirm\b[^.?!]{0,60}\b(true|accurate|correct|complete|truthful)\b|\b(true|accurate|truthful)\b[^.?!]{0,40}\bknowledge\b|\bi\s+(agree|accept)\b|\bterms\s+(and|&)\s+conditions\b|\bprivacy\s+(policy|notice)\b", t):
        return True
    return False


def is_employer_specific_question(question, comp=""):
    q = (question or "").lower()
    c = (comp or "").lower()
    if c and c in q:
        return True
    if re.search(r"\b(why us|why do you want|why are you|interest in|about this role|about this position|about our company|why this company|join us|fit for this role)\b", q):
        return True
    return False


def remember_fields(key, fields_list=None):
    """Compares changed/typed fields, stores answers/facts, excludes passwords/declarations, scopes employer-specific answers."""
    r = row_by_key(key) or {}
    comp = r.get("company", "").strip()
    norm_comp = apply.norm(comp)

    A = apply.db()
    try:
        me = apply.load_me()
    except Exception:
        me = {}

    if fields_list is None:
        r_run = A.execute("SELECT run_at FROM fill_runs WHERE key=? ORDER BY id DESC LIMIT 1", (key,)).fetchone()
        target_run_at = r_run[0] if r_run else None
        if target_run_at:
            boxes = apply.get_fill_boxes(A, key, target_run_at)
            # Only values the filler took from the stored profile are candidates. Guesses, reused
            # past answers and blanks are never saved as permanent answers.
            fields_list = [
                {"field": b[1], "question": b[2], "value": b[3]} for b in boxes
                if b[3] and b[3].strip() and (b[4] or "stored") == "stored"
            ]
        else:
            fields_list = []

    remembered = []
    for item in fields_list:
        fld = item.get("field", "")
        q = item.get("question") or fld
        val = (item.get("value") or "").strip()
        if not val:
            continue

        if is_sensitive_or_declaration(fld, q):
            continue

        norm_q = apply.norm(q)

        # Check if already saved in answers with identical value
        existing_ans = A.execute(
            "SELECT answer FROM answers WHERE scope IN (?, '*') AND qtext=? ORDER BY CASE WHEN scope=? THEN 0 ELSE 1 END LIMIT 1",
            (norm_comp, norm_q, norm_comp)
        ).fetchone()
        if existing_ans and existing_ans[0] and existing_ans[0].strip() == val:
            continue

        cur_ans, cur_src = apply.answer_for(A, me, key, comp, fld, q, "text")
        if cur_ans and str(cur_ans).strip() == val:
            continue
        if is_employer_specific_question(q, comp):
            scope = norm_comp
        else:
            scope = "*"

        A.execute(
            "INSERT OR REPLACE INTO answers(scope, qtext, answer, saved_at) VALUES(?,?,?,?)",
            (scope, norm_q, val, now())
        )
        remembered.append({"field": fld, "question": q, "value": val, "scope": scope})

    A.commit()
    A.close()

    if remembered:
        c_desk = ddb()
        log_event(c_desk, key, f"remembered {len(remembered)} field(s)")
        c_desk.commit()
        c_desk.close()

    return remembered


def draft_why_us_answer(key, qtext, word_limit=None):
    """Drafts an answer to a written 'Why us?' question using AI helper with approval step."""
    res = cover_letter.write_letter(key, qtext=qtext, word_limit=word_limit)
    txt = res.get("text", "")
    norm_q = apply.norm(qtext)

    c_desk = ddb()
    c_desk.execute(
        "INSERT OR REPLACE INTO drafts(key, kind, qtext, text, source, updated_at, label) VALUES(?, 'answer', ?, ?, 'ai', ?, ?)",
        (key, norm_q, txt, now(), qtext)
    )
    c_desk.commit()
    log_event(c_desk, key, f"drafted AI answer for '{qtext[:30]}'")
    c_desk.close()
    return res


def approve_why_us_answer(key, qtext, approved_text):
    """Approves a drafted 'Why us?' answer, saves to answers table scoped to employer, and marks draft as approved."""
    if not approved_text or not approved_text.strip():
        raise ValueError("Cannot approve an empty answer.")
    if "[ALEX:" in approved_text:
        raise ValueError("Fill in the [ALEX: ...] placeholders before approving.")

    r = row_by_key(key) or {}
    comp = r.get("company", "").strip()
    norm_comp = apply.norm(comp)
    norm_q = apply.norm(qtext)

    A = apply.db()
    A.execute(
        "INSERT OR REPLACE INTO answers(scope, qtext, answer, saved_at) VALUES(?,?,?,?)",
        (norm_comp, norm_q, approved_text.strip(), now())
    )
    A.commit()
    A.close()

    c_desk = ddb()
    c_desk.execute(
        "INSERT OR REPLACE INTO drafts(key, kind, qtext, text, source, updated_at, label) VALUES(?, 'answer', ?, ?, 'alex', ?, ?)",
        (key, norm_q, approved_text.strip(), now(), qtext)
    )
    log_event(c_desk, key, f"approved answer for '{qtext[:30]}'")
    c_desk.commit()
    c_desk.close()


def enqueue_auto_fill(key, watch=True, include_cover=True):
    init_auto_fill_queue()
    c = ddb()
    existing = c.execute("SELECT id FROM auto_fill_queue WHERE key=? AND status IN ('pending', 'running')", (key,)).fetchone()
    if existing:
        c.close()
        return existing[0]
    cur = c.execute(
        "INSERT INTO auto_fill_queue(key, watch, include_cover, status, created_at) VALUES(?,?,?,'pending',?)",
        (key, int(bool(watch)), int(bool(include_cover)), now())
    )
    qid = cur.lastrowid
    log_event(c, key, f"queued for auto-fill (qid={qid}, watch={int(bool(watch))})")
    c.commit()
    c.close()
    return qid


def get_next_queued_item(c):
    """Pick next pending job from auto_fill_queue. Unread Greenhouse read first."""
    rows = c.execute("SELECT id, key, watch, include_cover FROM auto_fill_queue WHERE status='pending' ORDER BY id ASC").fetchall()
    if not rows:
        return None
    # Check if any pending item is unread Greenhouse
    A = apply.db()
    for row in rows:
        qid, key, watch, inc_cov = row
        r_job = A.execute("SELECT platform, state FROM jobs WHERE key=?", (key,)).fetchone()
        if r_job:
            plat, state = r_job
        else:
            rj = row_by_key(key) or {}
            plat = rj.get("platform", "")
            state = "unread"
        if plat == "Greenhouse" and state != "read":
            A.close()
            return row
    A.close()
    return rows[0]


def open_in_chrome(url, cdp=apply.CDP):
    """Opens a URL in a new tab in the apply Chrome and keeps it open."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(cdp)
        ctxb = browser.contexts[0] if browser.contexts else browser.new_context()
        page = ctxb.new_page()
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
        page.bring_to_front()


def _archive_job(key, reason=""):
    c = ddb()
    c.execute("INSERT OR REPLACE INTO track(key, status, updated_at, notes) VALUES(?, 'archive', ?, ?)",
              (key, now(), (reason or "")[:200]))
    log_event(c, key, f"job archived: {(reason or '')[:100]}")
    c.commit()
    c.close()


def _finish_queue_item(qid, status, res_status, reason):
    c = ddb()
    c.execute(
        "UPDATE auto_fill_queue SET status=?, result_status=?, reason=?, finished_at=? WHERE id=?",
        (status, res_status, reason, now(), qid)
    )
    c.commit()
    c.close()


def _run_fill_job(key, watch=True, include_cover=True):
    return apply.fill_job(key=key, watch=watch, include_cover=include_cover)


def process_next_queue_item():
    c = ddb()
    item = get_next_queued_item(c)
    c.close()
    if not item:
        return None
    return process_queue_item(item)


def process_queue_item(item):
    qid, key, watch, inc_cov = item
    c = ddb()
    c.execute("UPDATE auto_fill_queue SET status='running', started_at=? WHERE id=?", (now(), qid))
    c.commit()
    c.close()

    try:
        # Platform and link resolution
        A = apply.db()
        r_job = A.execute("SELECT platform, state, form_url FROM jobs WHERE key=?", (key,)).fetchone()
        A.close()
        rj = row_by_key(key) or {}
        plat = (r_job and r_job[0]) or rj.get("platform") or ""
        form_url = (r_job and r_job[2]) or rj.get("form_url") or rj.get("apply_url") or ""

        # Unread Greenhouse read first
        if plat == "Greenhouse":
            state = r_job[1] if r_job else "browser"
            if state != "read":
                gh_state = apply.read_greenhouse_job(key)
                if gh_state == "gone":
                    _archive_job(key, "Job is closed on Greenhouse")
                    _finish_queue_item(qid, "done", "closed", "Job closed on Greenhouse")
                    return

        # No filler opens link
        if not apply.has_filler(plat):
            open_target = form_url or rj.get("apply_url") or rj.get("job_url") or ""
            if open_target:
                open_in_chrome(open_target)
                _finish_queue_item(qid, "done", "manual", f"No filler for {plat or 'site'}: opened link in Chrome")
            else:
                _finish_queue_item(qid, "error", "error", f"No filler for {plat} and no link found")
            return

        # Cover letters: needed -> fill form first, write letter, show Approve/Change; optional -> ask yes/no before run
        cov_need, cov_why = cover_letter.cover_need(key)
        if cov_need == "needed":
            c_desk = ddb()
            d = drafts_for(c_desk, key)
            cov = d.get("cover")
            cov_text = cov["text"] if cov else ""
            if not cov_text:
                res_wl = cover_letter.write_letter(key)
                cov_text = res_wl.get("text", "")
                if cov_text:
                    set_draft(c_desk, key, "cover", "", cov_text)
                    c_desk.commit()
            c_desk.close()

        # Run fill
        res = _run_fill_job(key, watch=bool(watch), include_cover=bool(inc_cov))
        res_status = res.get("status", "error") if isinstance(res, dict) else getattr(res, "status", "error")
        res_reason = res.get("reason", "") if isinstance(res, dict) else getattr(res, "reason", "")

        # Closed jobs archive
        if res_status == "closed":
            _archive_job(key, res_reason)

        _finish_queue_item(qid, "done", res_status, res_reason)
        return res

    except Exception as ex:
        traceback.print_exc()
        _finish_queue_item(qid, "error", "error", f"Fill error: {ex}")
        return None


class AutoFillWorker:
    _thread = None
    _stop_event = threading.Event()

    @classmethod
    def start(cls):
        if cls._thread and cls._thread.is_alive():
            return
        cls._stop_event.clear()
        cls._thread = threading.Thread(target=cls._run_loop, daemon=True, name="AutoFillWorker")
        cls._thread.start()

    @classmethod
    def stop(cls):
        cls._stop_event.set()

    @classmethod
    def is_running(cls):
        return cls._thread is not None and cls._thread.is_alive()

    @classmethod
    def _run_loop(cls):
        init_auto_fill_queue()
        while not cls._stop_event.is_set():
            try:
                c = ddb()
                item = get_next_queued_item(c)
                c.close()
                if item:
                    process_queue_item(item)
                elif not link_test.run_next(ddb):
                    time.sleep(1.0)
            except Exception:
                time.sleep(2.0)


# ---------------------------------------------------------------- HTML
CSS = """
@font-face{font-family:"Bricolage";src:url(/fonts/bricolage-grotesque.woff2) format("woff2");font-weight:200 800}
@font-face{font-family:"Figtree";src:url(/fonts/figtree.woff2) format("woff2");font-weight:300 900}
:root{--ground:oklch(0.972 0.014 285);--surface:oklch(0.995 0.004 285);--line:oklch(0.9 0.02 285);--ink:oklch(0.25 0.04 285);
--ink-2:oklch(0.45 0.04 285);--ink-3:oklch(0.55 0.035 285);--rail:oklch(0.4 0.2 276);--rail-2:oklch(0.35 0.19 276);
--rail-ink:oklch(0.97 0.02 280);--accent:oklch(0.62 0.22 18);--ok:oklch(0.55 0.14 150);--warn:oklch(0.55 0.19 40);
--display:"Bricolage","Segoe UI",system-ui,sans-serif;--ui:"Figtree","Segoe UI",system-ui,sans-serif}
*{box-sizing:border-box}body{margin:0;background:var(--ground);color:var(--ink);font:15px/1.5 var(--ui);-webkit-font-smoothing:antialiased;font-variant-numeric:tabular-nums}
a{color:var(--rail)}header{background:var(--rail);color:var(--rail-ink);display:flex;align-items:center;gap:26px;padding:12px 26px}
.brand{font:700 21px/1 var(--display);letter-spacing:-.01em;display:flex;gap:10px;align-items:center}
.mark{display:grid;grid-template-columns:repeat(2,10px);gap:3px}.mark i{width:10px;height:10px;border-radius:4px;display:block}
.mark i:nth-child(1){background:oklch(0.82 0.17 85)}.mark i:nth-child(2){background:oklch(0.7 0.2 18)}.mark i:nth-child(3){background:oklch(0.78 0.15 190);grid-column:1/3;width:23px;height:7px}
nav a{color:var(--rail-ink);text-decoration:none;font-weight:600;padding:7px 12px;border-radius:10px;white-space:nowrap}nav a.on,nav a:hover{background:var(--rail-2)}
header .sp{flex:1}header .meta{font-size:12.5px;opacity:.85}
main{padding:20px 26px 60px;max-width:1500px;margin:0 auto}
h1{font:700 26px/1.15 var(--display);margin:0 0 4px}h2{font:700 18px/1.2 var(--display);margin:0 0 10px}
.muted{color:var(--ink-3)}.small{font-size:13px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:16px;padding:18px 20px;margin-bottom:18px}
form.filters{display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:14px}
input[type=search],input[type=text],select,textarea{font:inherit;color:var(--ink);background:var(--surface);border:2px solid var(--line);border-radius:11px;padding:7px 10px}
input[type=search]{min-width:300px}textarea{width:100%;line-height:1.45}input[type=text].wide{width:100%}
input:focus,select:focus,textarea:focus{outline:none;border-color:oklch(0.6 0.2 276)}
button,.btn{font:600 14px var(--ui);border:0;border-radius:11px;padding:9px 15px;background:var(--rail);color:#fff;cursor:pointer;text-decoration:none;display:inline-block}
button.ghost,.btn.ghost{background:var(--surface);color:var(--ink);border:2px solid var(--line);padding:7px 13px}
button.go,.btn.go{background:var(--accent)}
label.chk{display:inline-flex;gap:6px;align-items:center;font-size:14px;color:var(--ink-2)}
table.list{width:100%;border-collapse:collapse;background:var(--surface);border:1px solid var(--line);border-radius:14px;overflow:hidden}
table.list th{font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--ink-3);text-align:left;padding:10px;border-bottom:1px solid var(--line);background:oklch(0.985 0.008 285)}
table.list td{padding:9px 10px;border-bottom:1px solid var(--line);vertical-align:top;font-size:14px}
table.list tr:hover td{background:oklch(0.975 0.015 285)}
td.t a{font-weight:600;text-decoration:none;color:var(--ink)}td.t a:hover{text-decoration:underline}
.score{font-weight:700;display:inline-block;min-width:34px;text-align:center;border-radius:8px;padding:1px 6px}
.b-Strong{background:oklch(0.92 0.08 150);color:oklch(0.35 0.1 150)}.b-Possible{background:oklch(0.94 0.06 85);color:oklch(0.4 0.09 70)}
.pill{display:inline-block;border-radius:20px;padding:1px 9px;font-size:12.5px;font-weight:600;background:oklch(0.94 0.02 285);color:var(--ink-2)}
.st-ready{background:oklch(0.92 0.08 150);color:oklch(0.35 0.1 150)}.st-applied{background:oklch(0.9 0.08 260);color:oklch(0.35 0.15 270)}
.st-interview,.st-offer{background:oklch(0.9 0.12 85);color:oklch(0.38 0.1 70)}.st-rejected,.st-skip{background:oklch(0.93 0.01 285);color:var(--ink-3)}
.st-todo{background:oklch(0.93 0.05 18);color:oklch(0.45 0.15 18)}
.soon{color:var(--accent);font-weight:700}.pager{display:flex;gap:8px;align-items:center;margin:14px 0}
.tag-stored{background:oklch(0.92 0.08 150);color:oklch(0.35 0.1 150)}
.tag-past{background:oklch(0.9 0.08 260);color:oklch(0.35 0.15 270)}
.tag-guess{background:oklch(0.94 0.06 85);color:oklch(0.4 0.09 70)}
.tag-blank{background:oklch(0.93 0.05 18);color:oklch(0.45 0.15 18)}
.grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:18px}
.desc{white-space:pre-wrap;font-size:14px;max-height:560px;overflow:auto;border-top:1px solid var(--line);padding-top:10px}
ul.reasons{list-style:none;padding:0;margin:0;font-size:13.5px}ul.reasons li{display:flex;gap:10px;padding:2px 0}
.pos{color:var(--ok);font-weight:700;min-width:34px}.neg{color:var(--warn);font-weight:700;min-width:34px}
.q{border-top:1px solid var(--line);padding:12px 0}.q:first-of-type{border-top:0}.q .lab{font-weight:600}
.q .src{font-size:12px;color:var(--ink-3)}.req{color:var(--accent)}
.banner{background:oklch(0.95 0.05 85);border:1px solid oklch(0.85 0.08 85);border-radius:12px;padding:9px 14px;margin-bottom:14px;font-size:14px}
.banner.ok{background:oklch(0.95 0.05 150);border-color:oklch(0.85 0.08 150)}.banner.bad{background:oklch(0.95 0.04 18);border-color:oklch(0.85 0.1 18)}
pre.out{white-space:pre-wrap;background:oklch(0.22 0.03 285);color:oklch(0.95 0.01 285);padding:14px;border-radius:12px;font-size:13px;max-height:600px;overflow:auto}
iframe.cv{width:100%;height:760px;border:1px solid var(--line);border-radius:10px;background:#fff}
.stats{display:flex;gap:14px;flex-wrap:wrap}.stat{background:var(--surface);border:1px solid var(--line);border-radius:14px;padding:12px 18px;min-width:120px}
.stat b{display:block;font:700 26px/1.1 var(--display)}.stat span{font-size:13px;color:var(--ink-3)}
.row{display:flex;gap:10px;align-items:center;flex-wrap:wrap}.wc{font-size:12px;color:var(--ink-3)}
"""

JS = """
document.querySelectorAll('textarea[data-wc]').forEach(t=>{const o=document.getElementById(t.dataset.wc);
 const f=()=>{const n=(t.value.trim().match(/\\S+/g)||[]).length;o.textContent=n+' words'+(t.dataset.limit?' (limit '+t.dataset.limit+')':'');
 o.style.color=(t.dataset.limit&&n>+t.dataset.limit)?'oklch(0.55 0.2 18)':''};t.addEventListener('input',f);f()});
"""


def page(title, body, on=""):
    built = STATE["built_at"].replace("T", " ")[:16]
    busy = " · refreshing the job list..." if STATE["building"] else ""
    try:
        lists_map = get_desk_four_lists()
        c_to_apply = len(lists_map["to_apply"])
        c_needs_you = len(lists_map["needs_you"])
        c_apps = len(lists_map["applications"])
        c_arch = len(lists_map["archive"])
    except Exception:
        c_to_apply = c_needs_you = c_apps = c_arch = 0

    nav_items = [
        ("http://127.0.0.1:8507/", "← Jobs", "jobs"),                       # the main dashboard, All Sites (port 8507)
        ("/?tab=to_apply", f"To apply ({c_to_apply})", "to_apply"),
        ("/?tab=needs_you", f"Needs you ({c_needs_you})", "needs_you"),
        ("/?tab=applications", f"Applications ({c_apps})", "applications"),
        ("/?tab=archive", f"Archive ({c_arch})", "archive"),
        ("/test", "Test", "Test"),
        ("http://127.0.0.1:8514/test", "Test v2", "Test v2"),
        ("/about-me", "About me", "About me"),
    ]
    nav = "".join(f"<a href='{h}' class='{'on' if on == tag else ''}'>{label}</a>" for h, label, tag in nav_items)
    return (f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>{e(title)} · Apply Desk</title>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'><style>{CSS}</style></head><body>"
            f"<header><div class='brand'><span class='mark'><i></i><i></i><i></i></span>Apply Desk</div><nav>{nav}</nav>"
            f"<span class='sp'></span><span class='meta'>Job list built {e(built) or 'never'}{busy}</span></header>"
            f"<main>{body}</main><script>{JS}</script></body></html>")


def qs_link(params, **over):
    p = {**params, **over}
    return "/?" + urllib.parse.urlencode({k: v for k, v in p.items() if v not in ("", None)})


def status_pill(st):
    if not st:
        return "<span class='pill'>new</span>"
    return f"<span class='pill st-{e(st.replace(' ', ''))}'>{e(st)}</span>"


def deadline_html(dl, today):
    if not dl:
        return "<span class='muted'>unknown</span>"
    days = (date.fromisoformat(dl) - today).days
    cls = "soon" if 0 <= days <= 7 else ("muted" if days < 0 else "")
    tail = " (passed)" if days < 0 else (" (today)" if days == 0 else f" ({days}d)" if days <= 30 else "")
    return f"<span class='{cls}'>{e(dl)}{tail}</span>"


SITE_LABELS = {}


def site_label(site):
    if not SITE_LABELS:
        try:
            S = sqlite3.connect(f"file:{ROOT / 'relevance' / 'scores.sqlite'}?mode=ro", uri=True)
            SITE_LABELS.update(dict(S.execute("select site, label from sites")))
            S.close()
        except Exception:
            pass
    if site not in SITE_LABELS:            # sites the scorer has not seen yet
        import sources
        SITE_LABELS[site] = sources.SOURCES.get(site, {}).get("label", site)
    return SITE_LABELS[site]


# ---------------------------------------------------------------- Queue
def queue_page(q, msg=""):
    one = lambda k, d="": (q.get(k) or [d])[0]
    tab = one("tab", "to_apply")
    if tab not in ("to_apply", "needs_you", "applications", "archive"):
        tab = "to_apply"

    f_status, f_plat, f_draft, f_search = one("status", "open"), one("platform"), one("drafted"), one("q").strip()
    f_possible, f_passed, pg = one("possible") == "1", one("passed") == "1", max(1, int(one("page", "1") or 1))
    c = ddb()
    track = {k: (s, a) for k, s, a in c.execute("select key, status, applied_at from track")}
    drafted = {k for (k,) in c.execute("select distinct key from drafts where kind in ('cover','answer','cv_summary')")}
    c.close()
    today = date.today()

    lists_map = get_desk_four_lists()
    pool = lists_map.get(tab, STATE["rows"])

    rows = []
    for r in pool:
        if tab == "to_apply":
            if r.get("band") != "Strong" and not f_possible:
                continue
            if r.get("deadline") and r["deadline"] < today.isoformat() and not f_passed:
                continue
        st = track.get(r["key"], ("", ""))[0] or ""
        plat = r.get("platform") or "unknown"
        if f_plat and plat != f_plat:
            continue
        dr = r["key"] in drafted
        if f_draft == "yes" and not dr or f_draft == "no" and dr:
            continue
        if f_search and f_search.lower() not in f"{r.get('title', '')} {r.get('company', '')} {r.get('location', '')} {site_label(r.get('site', ''))}".lower():
            continue
        rows.append((r, st, dr, plat))

    rows.sort(key=lambda x: (x[0].get("deadline") == "", x[0].get("deadline", ""), -(x[0].get("score") or 0)))
    plats = {}
    for r in pool:
        p = r.get("platform") or "unknown"
        plats[p] = plats.get(p, 0) + 1

    n, pages = len(rows), max(1, (len(rows) + PAGE - 1) // PAGE)
    pg = min(pg, pages)
    params = {k: one(k) for k in ("tab", "status", "platform", "drafted", "q", "possible", "passed")}
    opt = lambda val, cur, label: f"<option value='{e(val)}'{' selected' if val == cur else ''}>{e(label)}</option>"

    tab_links = [
        (f"/?tab=to_apply", f"To apply ({len(lists_map['to_apply'])})", tab == "to_apply"),
        (f"/?tab=needs_you", f"Needs you ({len(lists_map['needs_you'])})", tab == "needs_you"),
        (f"/?tab=applications", f"Applications ({len(lists_map['applications'])})", tab == "applications"),
        (f"/?tab=archive", f"Archive ({len(lists_map['archive'])})", tab == "archive"),
    ]
    tabs_html = "<div class='row' style='gap:10px;margin-bottom:16px;'>" + "".join(
        f"<a href='{h}' class='btn {'go' if active else 'ghost'}'>{lbl}</a>" for h, lbl, active in tab_links
    ) + "</div>"

    body = [f"<div class='row' style='justify-content:space-between'><div><h1>{tab.replace('_', ' ').title()}</h1>"
            f"<p class='muted' style='margin:0 0 14px'>{n:,} jobs in this list.</p></div>"
            "<div class='row'><form method='post' action='/reload-drafts'><button class='ghost'>Reload drafts</button></form>"
            "<form method='post' action='/rebuild'><button class='ghost'>Refresh job list</button></form></div></div>",
            tabs_html]
    if msg:
        body.append(f"<div class='banner ok'>{e(msg)}</div>")
    if STATE["error"]:
        body.append(f"<div class='banner bad'>Job list refresh failed: {e(STATE['error'])}</div>")
    if not STATE["rows"] and tab == "to_apply":
        body.append("<div class='banner'>The job list is being built for the first time (about 30 seconds). Reload this page.</div>")

    body.append("<form class='filters' method='get' action='/'>"
                f"<input type='hidden' name='tab' value='{e(tab)}'>"
                f"<input type='search' name='q' value='{e(f_search)}' placeholder='Search title, company, place'>"
                "<select name='platform'>" + opt("", f_plat, "Platform: all")
                + "".join(opt(p, f_plat, f"{p} ({k})") for p, k in sorted(plats.items(), key=lambda x: -x[1])) + "</select>"
                "<select name='drafted'>" + opt("", f_draft, "Drafted: any") + opt("yes", f_draft, "Drafted: yes") + opt("no", f_draft, "Drafted: no") + "</select>"
                + (f"<label class='chk'><input type='checkbox' name='possible' value='1'{' checked' if f_possible else ''}> include Possible</label>" if tab == "to_apply" else "")
                + (f"<label class='chk'><input type='checkbox' name='passed' value='1'{' checked' if f_passed else ''}> show passed deadlines</label>" if tab == "to_apply" else "")
                + "<button>Show</button></form>")

    body.append("<table class='list'><thead><tr><th>Score</th><th>Job</th><th>Company</th><th>Location</th><th>Deadline</th>"
                "<th>Platform</th><th>Status</th><th>Actions</th></tr></thead><tbody>")
    for r, st, dr, plat in rows[(pg - 1) * PAGE: pg * PAGE]:
        k = urllib.parse.quote(r.get("key", ""), safe="")
        applyu = r.get("form_url") or r.get("apply_url") or ""
        score_val = r.get("score")
        band_val = r.get("band", "")
        actions = [
            f"<a class='btn ghost' href='/job?key={k}' style='padding:3px 8px;font-size:12px;'>Details</a>",
            (f"<a class='btn ghost' href='{e(applyu)}' target='_blank' rel='noopener' style='padding:3px 8px;font-size:12px;'>Open apply page</a>" if applyu else ""),
            f"<form method='post' action='/fill' style='display:inline-flex;align-items:center;margin:0;'><input type='hidden' name='key' value='{e(r['key'])}'>"
            f"<input type='hidden' name='has_watch' value='1'><label class='chk' style='font-size:11px;margin-right:4px;'><input type='checkbox' name='watch' value='1' checked> Watch</label>"
            f"<button class='go' style='padding:3px 8px;font-size:12px;'>Auto-Fill</button></form>"
        ]
        body.append(f"<tr><td><span class='score b-{e(band_val)}' title='{e(band_val)}'>{score_val if score_val is not None else '-'}</span></td>"
                    f"<td class='t'><a href='/job?key={k}'>{e(r.get('title', ''))}</a><div class='small muted'>{e(site_label(r.get('site', '')))}</div></td>"
                    f"<td>{e(r.get('company', ''))}</td><td class='small'>{e((r.get('location') or '')[:60])}</td><td class='small'>{deadline_html(r.get('deadline'), today)}</td>"
                    f"<td class='small'>{e(plat)}</td><td>{status_pill(st)}</td><td style='white-space:nowrap;'>{' '.join(actions)}</td></tr>")
    if not rows:
        body.append("<tr><td colspan='8' class='muted'>No jobs in this list.</td></tr>")
    body.append("</tbody></table><div class='pager'>")
    if pg > 1:
        body.append(f"<a class='btn ghost' href='{e(qs_link(params, page=pg - 1))}'>Previous</a>")
    body.append(f"<span class='muted'>Page {pg} of {pages}</span>")
    if pg < pages:
        body.append(f"<a class='btn ghost' href='{e(qs_link(params, page=pg + 1))}'>Next</a>")
    body.append("</div>")
    return page(tab.replace('_', ' ').title(), "".join(body), tab)


# ---------------------------------------------------------------- Job page
def job_questions(key):
    A = apply.db()
    qs = A.execute("select pos, field, label, kind, required, options, word_limit from questions where key=? order by pos", (key,)).fetchall()
    A.close()
    return qs


def job_page(key, msg="", fill_out=None):
    r = row_by_key(key)
    if not r:
        return None
    site, jid = key.split(":", 1)
    src = source_row(site, jid)
    desc = html_to_text(src.get("description"))
    c = ddb()
    d = drafts_for(c, key)
    tr = c.execute("select status, applied_at, notes, updated_at from track where key=?", (key,)).fetchone() or ("", "", "", "")
    c.close()
    try:
        me = apply.load_me()
    except Exception:
        me = {}
    k = urllib.parse.quote(key, safe="")
    today = date.today()
    link = r["job_url"] or src.get("job_url") or ""
    applyu = r["form_url"] or r["apply_url"] or ""
    body = [f"<p class='small'><a href='/'>&larr; Queue</a></p>",
            f"<h1>{e(r['title'])}</h1><p class='muted' style='margin:0 0 14px'>{e(r['company'])} · {e(r['location'])} · "
            f"{e(site_label(site))} · deadline {deadline_html(r['deadline'], today)} · platform {e(r['platform'] or 'unknown')} · "
            + ("not scored" if r["score"] is None else f"<span class='score b-{e(r['band'])}'>{r['score']}</span> {e(r['band'])}")
            + "</p>"]
    if r.get("queued") is False:
        body.append("<div class='banner'>This job is not in your Queue (it did not score Strong or Possible, or is a copy or closed).</div>")
    if msg:
        body.append(f"<div class='banner ok'>{e(msg)}</div>")
    if fill_out is not None:
        code, out = fill_out
        body.append(f"<div class='card'><h2>Open form and fill: {'done' if code == 0 else 'problem'}</h2>"
                    f"<pre class='out'>{e(out.strip())}</pre><p class='small muted'>Nothing was submitted. Check the form in the apply Chrome and press Submit yourself.</p></div>")

    dup_warning = duplicate_employer_warning(key)
    if dup_warning:
        body.append(f"<div class='banner' style='background:#fef3c7;border-left:4px solid #f59e0b;color:#92400e;font-weight:600;'>⚠️ {e(dup_warning)}</div>")

    # actions
    body.append("<div class='card'><div class='row'>"
                + (f"<a class='btn ghost' href='{e(link)}' target='_blank' rel='noopener'>Job advert</a>" if link else "")
                + (f"<a class='btn ghost' href='{e(applyu)}' target='_blank' rel='noopener'>Open apply page</a>" if applyu else "")
                + f"<form method='post' action='/fill' class='row' style='margin:0;'><input type='hidden' name='key' value='{e(key)}'>"
                f"<input type='hidden' name='has_watch' value='1'><label class='chk' style='margin-right:6px;'><input type='checkbox' name='watch' value='1' checked> Watch</label>"
                f"<button class='go'>Auto-Fill</button></form>"
                + f"<a class='btn ghost' href='/fill?key={e(key)}' style='margin-left:8px;'>At a glance</a>"
                + f"<form method='post' action='/submitted' style='margin:0 0 0 8px;'><input type='hidden' name='key' value='{e(key)}'><button class='btn' style='background:#166534;'>I've submitted it</button></form>"
                + f"<form method='post' action='/status' class='row' style='margin-left:auto'><input type='hidden' name='key' value='{e(key)}'>"
                "<select name='status'><option value=''>new</option>"
                + "".join(f"<option{' selected' if tr[0] == s else ''}>{s}</option>" for s in STATUSES) + "</select>"
                f"<input type='text' name='notes' value='{e(tr[2] or '')}' placeholder='Notes' style='width:320px'>"
                "<button>Save status</button></form></div>"
                + (f"<p class='small muted' style='margin:8px 0 0'>Applied {e(tr[1])}</p>" if tr[1] else "")
                + (f"<p class='small muted' style='margin:8px 0 0'>Claude's note: {e(d['note']['text'])}</p>" if d["note"] else "")
                + "<p class='small muted' style='margin:8px 0 0'>Greenhouse, Workday, Oleeo, Oracle, SmartRecruiters, iCIMS, SuccessFactors, Ashby, Workable, "
                "Lever, Pinpoint, Teamtailor, Milkround, Civil Service Jobs: the form is filled from applicant.json and your saved answers "
                "(see apply/FILLERS.md). Other sites: the link opens in the apply Chrome and you fill it. Nothing ever presses Submit.</p></div>")
    # advert + reasons
    rs = reasons(r["reasons"])
    rl = "".join(f"<li><span class='{'pos' if p > 0 else 'neg'}'>{'+' if p > 0 else ''}{p}</span><span>{e(t)}</span></li>" for p, t in rs)
    facts = " · ".join(x for x in (clean(src.get("salary")) and f"Salary: {clean(src.get('salary'))}",
                                   good_date(src.get("posted_date")) and f"Posted {good_date(src.get('posted_date'))}",
                                   r["deadline_raw"] and not r["deadline"] and f"Closing: {r['deadline_raw']}") if x)
    body.append("<div class='grid'><div>"
                f"<div class='card'><h2>{'Not scored' if r['score'] is None else 'Why it scored ' + str(r['score'])}</h2><ul class='reasons'>{rl or '<li>No reasons stored.</li>'}</ul>"
                f"<p class='small muted'>Confidence: {e(r['confidence'] or '-')}</p></div>"
                f"<div class='card'><h2>The advert</h2><p class='small muted'>{e(facts)}</p>"
                f"<div class='desc'>{e(desc) if desc else '<span class=muted>No description stored for this job. Open the job advert.</span>'}</div></div>")
    # cover letter
    cov = d.get("cover")
    cov_text = cov["text"] if cov else ""
    cov_src = cov.get("source", "") if cov else ""
    reasons_rec = d.get("cover_reasons")
    reasons_text = reasons_rec["text"] if reasons_rec else ""
    meta_rec = d.get("cover_meta")
    cov_meta = json.loads(meta_rec["text"]) if meta_rec and meta_rec.get("text") else {}
    gaps = cov_meta.get("gaps", [])
    unsupported = cov_meta.get("unsupported", [])

    need, why = cover_need(key)
    need_colors = {
        "needed": "#fee2e2;color:#991b1b",
        "optional": "#fef3c7;color:#92400e",
        "none": "#f3f4f6;color:#4b5563",
        "check_at_form": "#e0e7ff;color:#3730a3",
    }
    nc = need_colors.get(need, "#f3f4f6;color:#4b5563")

    c_desk = ddb()
    approved = is_letter_approved(c_desk, key, cov_text)
    c_desk.close()

    cov_html = [f"<div class='card'><h2>Cover letter</h2>"]
    cov_html.append(f"<div style='margin-bottom:10px;'><span class='pill' style='background:{nc};font-weight:600;'>{need.upper()}</span> "
                    f"<span class='small muted'>{e(why)}</span></div>")

    if approved:
        cov_html.append(f"<div style='margin-bottom:10px;'><span class='pill' style='background:#dcfce7;color:#166534;font-weight:600;'>APPROVED</span> "
                        f"<span class='small muted'>(Approved for filing/upload)</span> "
                        f"<a class='btn' href='/cover.pdf?key={k}' target='_blank' style='margin-left:10px;padding:3px 8px;font-size:12px;'>Download PDF</a></div>")
    else:
        cov_html.append(f"<div style='margin-bottom:10px;'><span class='pill' style='background:#f3f4f6;color:#4b5563;'>NOT APPROVED</span> "
                        f"<span class='small muted'>{'Your edited version' if cov_src == 'alex' else 'AI draft: check every line' if cov else 'No draft yet.'}</span></div>")

    if gaps:
        cov_html.append("<div class='banner' style='background:#fef3c7;border-left:4px solid #f59e0b;color:#92400e;margin:10px 0;padding:8px 12px;font-size:13px;'>"
                        "<b>Gaps identified in advert:</b><ul style='margin:4px 0 0 16px;'>" +
                        "".join(f"<li>{e(g)}</li>" for g in gaps) + "</ul></div>")

    if unsupported:
        cov_html.append("<div class='banner' style='background:#fee2e2;border-left:4px solid #ef4444;color:#991b1b;margin:10px 0;padding:8px 12px;font-size:13px;'>"
                        "<b>Unsupported claims flagged:</b><ul style='margin:4px 0 0 16px;'>" +
                        "".join(f"<li>{e(u_item)}</li>" for u_item in unsupported) + "</ul></div>")

    # "Write with AI" lives inside the same form as the reasons box, so whatever is typed there is sent with it.
    overwrite_warn = ""
    if cov_src == "alex":
        overwrite_warn = "<label class='small' style='color:#b45309;margin-left:8px;'><input type='checkbox' name='force' value='1'> Overwrite my edited version</label>"
    write_row = ("<div class='row' style='align-items:center;margin-top:10px;padding-top:10px;border-top:1px solid #eee;'>"
                 f"<button type='submit' class='ghost' formaction='/write-cover'>Write with AI</button>{overwrite_warn}</div>")

    cov_html.append(f"<form method='post' action='/save-cover'><input type='hidden' name='key' value='{e(key)}'>"
                    f"<label class='small muted' style='display:block;margin-bottom:4px;'>Your reasons for wanting this job (optional, used when writing):</label>"
                    f"<textarea name='reasons' rows='2' placeholder='Why do you want this role?'>{e(reasons_text)}</textarea>"
                    f"<label class='small muted' style='display:block;margin:8px 0 4px;'>Cover letter text:</label>"
                    f"<textarea name='text' rows='16' data-wc='wc_cover'>{e(cov_text)}</textarea>"
                    f"<div class='row' style='justify-content:space-between;margin-top:8px;'>"
                    f"<span class='wc' id='wc_cover'></span>"
                    f"<div><button type='submit' class='ghost' style='margin-right:6px;'>Save edits</button>"
                    f"<button type='submit' formaction='/approve-cover'>Approve</button></div></div>"
                    f"{write_row}</form>")

    cov_html.append("</div>")
    body.append("".join(cov_html))
    body.append("</div><div>")
    # CV
    summ = d["cv_summary"]
    focus = ", ".join(json.loads(d["cv_focus"]["text"])) if d["cv_focus"] else ""
    if cv_render.CV_JSON.exists():
        cvbox = (f"<iframe class='cv' src='/cv?key={k}'></iframe>"
                 f"<div class='row' style='margin-top:10px'><a class='btn' href='/cv.pdf?key={k}'>Download PDF</a>"
                 "<span class='small muted'>Made from apply/me/cv.json by rules: best-matching wording per bullet, nothing new written. Takes a few seconds.</span></div>")
    else:
        cvbox = f"<div class='banner'>No CV file yet ({e(str(cv_render.CV_JSON))}). The preview appears once it exists.</div>"
    body.append(f"<div class='card'><h2>Tailored CV</h2>{cvbox}"
                f"<form method='post' action='/save-cv' style='margin-top:12px'><input type='hidden' name='key' value='{e(key)}'>"
                f"<label class='small muted'>Summary for this job (blank = pick the best of your summaries){' · draft by Claude' if summ and summ['source'] == 'claude' else ''}</label>"
                f"<textarea name='summary' rows='4'>{e(summ['text'] if summ else '')}</textarea>"
                f"<label class='small muted'>Focus words (comma separated: wording with these is preferred)</label>"
                f"<input type='text' class='wide' name='focus' value='{e(focus)}'>"
                "<div class='row' style='margin-top:8px;justify-content:flex-end'><button class='ghost'>Save and refresh CV</button></div></form></div>")
    # questions
    body.append(questions_html(key, r, me, d))
    body.append("</div></div>")
    # Toggle: the current design, or a blank white canvas (for working without the layout).
    toggle = ("<div id='blank-view' style='position:fixed;inset:0;background:#fff;z-index:50'>"
              f"<iframe src='/canvas?key={k}' title='Apply page' style='width:100%;height:100%;border:0'></iframe></div>"
              "<button type='button' style='position:fixed;left:16px;bottom:16px;z-index:60;padding:10px 16px;"
              "border:1.5px solid oklch(0.9 0.02 285);border-radius:12px;background:#fff;color:oklch(0.25 0.04 285);cursor:pointer;"
              "font:700 13.5px Figtree,system-ui,sans-serif;"
              "box-shadow:0 1px 3px oklch(0.3 0.02 285 / .32),0 8px 20px -8px oklch(0.3 0.05 285 / .45)' "
              "onclick=\"var b=document.getElementById('blank-view'),d=document.getElementById('design-view'),on=b.hidden;"
              "b.hidden=!on;d.hidden=on;this.textContent=on?'Current design':'Blank page'\">Current design</button>"
              # Buttons in the canvas send their action here; the real buttons in the design do the work.
              "<script>addEventListener('message',function(ev){"
              "var f=document.querySelector('#blank-view iframe');"
              "if(!f||ev.source!==f.contentWindow||!ev.data||ev.data.type!=='canvas')return;"
              "var d=document.getElementById('design-view');"
              "function press(sel){var el=d.querySelector(sel);if(el)el.click();}"
              "if(ev.data.act==='autofill')press(\"form[action='/fill'] button\");"
              "else if(ev.data.act==='submitted')press(\"form[action='/submitted'] button\");"
              "else if(ev.data.act==='save'){var s=d.querySelector(\"form[action='/status']\");"
              "s.querySelector('select[name=status]').value=ev.data.status==='new'?'':ev.data.status;"
              "s.querySelector('input[name=notes]').value=ev.data.notes;press(\"form[action='/status'] button\");}"
              "});</script>")
    return page(r["title"], f"<div id='design-view' hidden>{''.join(body)}</div>{toggle}")


CANVAS_PAGE = HERE / "canvas" / "apply-page.html"   # a copy of apply/mockups/apply-page half-size.html, two rows removed
CANVAS_JS = HERE / "canvas" / "wire.js"


def canvas_page(key):
    """The apply-page design, with this job's real data in it."""
    r = row_by_key(key)
    if not r:
        return None
    site, jid = key.split(":", 1)
    src = source_row(site, jid)
    c = ddb()
    d = drafts_for(c, key)
    tr = c.execute("select status, notes from track where key=?", (key,)).fetchone() or ("", "")
    c.close()
    k = urllib.parse.quote(key, safe="")
    link = r["job_url"] or src.get("job_url") or ""
    dl = date.fromisoformat(r["deadline"]) if r["deadline"] else None
    job = {
        "title": r["title"], "company": clean(r["company"]) or clean(src.get("company")) or "Company not stated",
        "location": r["location"] or "Not stated",
        "salary": clean(src.get("salary")) or "Not stated", "site": site_label(site),
        "platform": r["platform"] or "Unknown", "score": r["score"],
        "reasons": [[p, t] for p, t in reasons(r["reasons"])],
        "daysLeft": (dl - date.today()).days if dl else None,
        "closes": f"{dl.strftime('%a')} {dl.day} {dl.strftime('%b %Y')}" if dl else "",
        "closesShort": f"{dl.day} {dl.strftime('%b %Y')}" if dl else "",
        "closesIso": dl.isoformat() if dl else "",
        "description": html_to_text(src.get("description")),
        "applyUrl": r["form_url"] or r["apply_url"] or link,
        "fillUrl": f"/fill?key={k}", "cvUrl": f"/cv?key={k}", "pdfUrl": f"/cv.pdf?key={k}",
        "cover": "Draft" if d.get("cover") else "No draft yet",
        "status": tr[0] or "new", "notes": tr[1] or "",
    }
    data = json.dumps(job, ensure_ascii=False).replace("</", "<\\/")
    html_doc = CANVAS_PAGE.read_text(encoding="utf-8")
    end = html_doc.rfind("</body>")   # the last one: the design's own script also contains the text "</body>"
    return (html_doc[:end] + f"<script>window.JOB={data};</script>"
            f"<script>{CANVAS_JS.read_text(encoding='utf-8')}</script>" + html_doc[end:])


def questions_html(key, r, me, d):
    qs = job_questions(key)
    A = apply.db()
    comp = r["company"]
    out = [f"<div class='card'><div class='row' style='justify-content:space-between;align-items:center;margin-bottom:12px;'>"
           f"<h2 style='margin:0;'>Application questions</h2>"
           f"<form method='post' action='/remember' style='margin:0;'><input type='hidden' name='key' value='{e(key)}'>"
           f"<button class='ghost' type='submit'>Remember this?</button></form></div>"]
    if not qs:
        out.append("<p class='small muted'>No question list read for this job.</p>")
    out.append(f"<form method='post' action='/save-answers'><input type='hidden' name='key' value='{e(key)}'>")
    used = set()
    for pos, field, label, kind, req, opts, wl in qs:
        n = apply.norm(label)
        used.add(n)
        reqs = " <span class='req'>*</span>" if req else ""
        ans_val, ans_src = apply.answer_for(A, me, key, comp, field, label, kind, json.loads(opts or "[]"))
        tag = apply.answer_tag(ans_val, ans_src)
        pill = f"<span class='pill tag-{tag}'>{tag}</span>"

        why_us_btn = ""
        if kind == "written":
            why_us_btn = (
                f"<form method='post' action='/write-why-us' style='display:inline;margin:0 0 0 8px;'>"
                f"<input type='hidden' name='key' value='{e(key)}'>"
                f"<input type='hidden' name='qtext' value='{e(label)}'>"
                + (f"<input type='hidden' name='word_limit' value='{wl}'>" if wl else "") +
                f"<button type='submit' class='ghost' style='padding:2px 8px;font-size:11px;'>Why us? (AI)</button></form>"
            )

        head = f"<div class='q'><div class='lab' style='display:flex;justify-content:space-between;align-items:center'><span>{e(label)}{reqs}{why_us_btn}</span>{pill}</div>"
        if kind == "file":
            p = ans_val or me.get(apply.file_field_key(field), "")
            out.append(head + f"<div class='src'>File from applicant.json: {e(p) if p else 'not set'}</div></div>")
            continue
        if tag == "stored":
            out.append(head + f"<div>{e(str(ans_val))}</div><div class='src'>from {e(ans_src)}</div></div>")
            continue
        saved_c = A.execute("select answer from answers where scope=? and qtext=?", (apply.norm(comp), n)).fetchone()
        saved_a = None if kind == "written" else A.execute("select answer from answers where scope='*' and qtext=?", (n,)).fetchone()
        dr = d["answers"].get(n)
        if saved_c:
            cur, src = saved_c[0], "your saved answer for this company"
        elif saved_a:
            cur, src = saved_a[0], "your saved answer (used for all companies)"
        elif dr:
            cur, src = dr["text"], ("your edited draft (not saved as an answer yet)" if dr["source"] == "alex" else "draft by Claude: not saved yet")
        elif ans_val:
            cur, src = str(ans_val), ans_src or "suggested answer"
        else:
            cur, src = "", "no answer yet"
        fid = f"a_{pos}"
        o = json.loads(opts or "[]")
        if kind == "written":
            approve_btn = ""
            if dr and dr.get("source") == "ai":
                approve_btn = (
                    f"<div style='margin-top:6px;display:flex;align-items:center;gap:8px;'>"
                    f"<button type='submit' formaction='/approve-answer' class='go' style='padding:3px 9px;font-size:12px;'>Approve answer</button>"
                    f"<span class='small muted'>AI draft: check and approve for {e(comp)}</span></div>"
                )
            box = (f"<textarea name='{fid}' rows='6' data-wc='wc_{pos}' data-limit='{wl or ''}'>{e(cur)}</textarea><span class='wc' id='wc_{pos}'></span>{approve_btn}")
        elif kind == "choice" and o:
            pick = apply.best_option(cur, o)[0] if cur else ""
            box = (f"<select name='{fid}'><option value=''>-</option>"
                   + "".join(f"<option{' selected' if x == pick else ''}>{e(x)}</option>" for x in o) + "</select>")
            if cur and pick != cur:
                box += f"<div class='src'>Draft said: {e(cur)}</div>"
        elif kind == "multichoice" and o:
            box = (f"<input type='text' class='wide' name='{fid}' value='{e(cur)}'>"
                   f"<div class='src'>Separate several with ; . Choices: {e(' | '.join(o[:30]))}</div>")
        else:
            box = f"<input type='text' class='wide' name='{fid}' value='{e(cur)}'>"
        allc = "" if kind == "written" else (f"<label class='chk small'><input type='checkbox' name='all_{pos}' value='1'"
                                              f"{' checked' if saved_a and not saved_c else ''}> use for all companies</label>")
        out.append(head + box + f"<div class='row'><span class='src'>{e(src)}</span>{allc}</div></div>")
    extra = [(q, rec) for q, rec in d["answers"].items() if q not in used]
    if extra:
        out.append("<h2 style='margin-top:14px'>Other drafted answers</h2><p class='small muted'>Drafts for questions not in the form list above "
                   "(for sites whose questions apply.py cannot read yet). Copy them into the form yourself.</p>")
        for i, (q, rec) in enumerate(extra):
            out.append(f"<div class='q'><div class='lab'>{e(rec['label'] or q)}</div>"
                       f"<textarea name='x_{i}' rows='5' data-wc='wcx_{i}'>{e(rec['text'])}</textarea><input type='hidden' name='xq_{i}' value='{e(q)}'>"
                       f"<input type='hidden' name='xl_{i}' value='{e(rec['label'] or q)}'><span class='wc' id='wcx_{i}'></span>"
                       f"<div class='src'>{'your edit' if rec['source'] == 'alex' else 'draft by Claude'}</div></div>")
    A.close()
    if qs or extra:
        out.append("<div class='row' style='justify-content:flex-end;margin-top:8px'><button>Save answers</button></div>")
    out.append("</form></div>")
    return "".join(out)


def save_answers(key, form):
    r = row_by_key(key)
    comp = apply.norm(r["company"]) if r else ""
    A, c = apply.db(), ddb()
    saved = 0
    try:
        me = apply.load_me()
    except Exception:
        me = {}
    for pos, field, label, kind, req, opts, wl in job_questions(key):
        fid = f"a_{pos}"
        if fid not in form or kind == "file" or (apply.profile_key(label) and me.get(apply.profile_key(label))):
            continue                                    # files and applicant.json fields are not edited here
        val = form[fid].strip()
        n = apply.norm(label)
        scope = "*" if kind != "written" and form.get(f"all_{pos}") == "1" else comp
        if not val:
            A.execute("delete from answers where scope=? and qtext=?", (comp, n))
            continue
        old = A.execute("select answer from answers where scope=? and qtext=?", (scope, n)).fetchone()
        if not old or old[0] != val:
            A.execute("insert or replace into answers values(?,?,?,?)", (scope, n, val, now()))
            saved += 1
        if scope == "*":
            A.execute("delete from answers where scope=? and qtext=?", (comp, n))   # the company copy would win over the shared one
        dr = c.execute("select text from drafts where key=? and kind='answer' and qtext=?", (key, n)).fetchone()
        if dr and dr[0] != val:
            set_draft(c, key, "answer", n, val, label)
    i = 0
    while f"xq_{i}" in form:
        q, val = form[f"xq_{i}"], form.get(f"x_{i}", "").strip()
        dr = c.execute("select text from drafts where key=? and kind='answer' and qtext=?", (key, q)).fetchone()
        if val and (not dr or dr[0] != val):
            set_draft(c, key, "answer", q, val, form.get(f"xl_{i}", q))
            saved += 1
        i += 1
    log_event(c, key, f"answers saved ({saved})")
    A.commit(), c.commit()
    A.close(), c.close()
    return saved


# ---------------------------------------------------------------- Tracker
def tracker_page():
    c = ddb()
    tr = c.execute("select key, status, applied_at, updated_at, notes from track where status != ''").fetchall()
    c.close()
    counts = {s: 0 for s in STATUSES}
    for _, s, *_ in tr:
        counts[s] = counts.get(s, 0) + 1
    today = date.today()
    monday = (today - timedelta(days=today.weekday())).isoformat()
    applied = [t for t in tr if t[2]]
    week = sum(1 for t in applied if t[2][:10] >= monday)
    body = ["<h1>Tracker</h1><p class='muted'>Only jobs you have given a status.</p><div class='stats'>"]
    body.append(f"<div class='stat'><b>{week}</b><span>applied this week</span></div><div class='stat'><b>{len(applied)}</b><span>applied in total</span></div>")
    body += [f"<div class='stat'><b>{counts[s]}</b><span>{e(s)}</span></div>" for s in STATUSES]
    body.append("</div>")
    rows = {t[0]: t for t in tr}
    up = []
    for key, s, *_ in tr:
        if s in ("to do", "ready"):
            r = row_by_key(key)
            up.append((r["deadline"] if r and r["deadline"] else "9999", key, r, s))
    up.sort()
    body.append("<div class='card' style='margin-top:18px'><h2>Upcoming deadlines (to do and ready)</h2><table class='list'><thead><tr><th>Deadline</th><th>Job</th><th>Company</th><th>Status</th></tr></thead><tbody>")
    for dl, key, r, s in up:
        k = urllib.parse.quote(key, safe="")
        body.append(f"<tr><td class='small'>{deadline_html(dl if dl != '9999' else '', today)}</td><td class='t'><a href='/job?key={k}'>{e(r['title'] if r else key)}</a></td>"
                    f"<td>{e(r['company'] if r else '')}</td><td>{status_pill(s)}</td></tr>")
    if not up:
        body.append("<tr><td colspan='4' class='muted'>Nothing marked to do or ready.</td></tr>")
    body.append("</tbody></table></div>")
    body.append("<div class='card'><h2>Applied</h2><table class='list'><thead><tr><th>Applied</th><th>Job</th><th>Company</th><th>Status now</th><th>Notes</th></tr></thead><tbody>")
    for key, s, at, upd, notes in sorted(applied, key=lambda t: t[2], reverse=True):
        r = row_by_key(key)
        k = urllib.parse.quote(key, safe="")
        body.append(f"<tr><td class='small'>{e(at[:10])}</td><td class='t'><a href='/job?key={k}'>{e(r['title'] if r else key)}</a></td>"
                    f"<td>{e(r['company'] if r else '')}</td><td>{status_pill(s)}</td><td class='small'>{e(notes or '')}</td></tr>")
    if not applied:
        body.append("<tr><td colspan='5' class='muted'>No applications marked yet.</td></tr>")
    body.append("</tbody></table></div>")
    return page("Tracker", "".join(body), "Tracker")


# ---------------------------------------------------------------- About me
def teach_form(label, back):
    """"This is a: [type]" for one question, so the same wording is answered from that type next time."""
    if not label or apply.is_declaration_or_signature(label):
        return ""
    options = "".join(f"<option value='{e(k)}'>{e(v)}</option>"
                      for k, v in sorted(apply.FACT_DEFINITIONS.items(), key=lambda x: x[1]))
    return ("<form method='post' action='/link-fact' style='display:flex;gap:6px;margin-top:4px;'>"
            f"<input type='hidden' name='label' value='{e(label)}'><input type='hidden' name='back' value='{e(back)}'>"
            f"<select name='fact_key' required aria-label='This is a'><option value=''>This is a...</option>{options}</select>"
            "<button class='ghost' type='submit'>Teach</button></form>")


def about_me_page(msg=""):
    A = apply.db()
    me = apply.load_me()
    out = []
    if msg:
        out.append(f"<div class='card' style='background:oklch(0.94 0.08 150);border-color:var(--ok);padding:11px 16px;font-weight:600;'>{e(msg)}</div>")

    # 1. Facts editor card
    out.append("<div class='card'><h1>About me</h1><p class='muted small'>Facts stored about you once in applicant.json. "
               "The filler pulls from these when answering application forms. A wrong answer is far worse than a blank.</p>")
    out.append("<form method='post' action='/save-profile' style='display:grid;grid-template-columns:repeat(auto-fill,minmax(280px,1fr));gap:14px;margin-top:14px;'>")

    for k, lab in answer_types.FORM_FIELDS:
        val = me.get(k, "")
        out.append(f"<div><label class='small' style='font-weight:600;display:block;margin-bottom:3px;'>{e(lab)}</label>"
                   f"<input type='text' name='{e(k)}' value='{e(str(val))}' style='width:100%;'></div>")
    out.append("<div style='grid-column:1/-1;margin-top:10px;'><button class='go' type='submit'>Save facts</button></div>")
    out.append("</form></div>")

    # 2. Custom Wording Links Card
    links = apply.all_fact_links(A)
    out.append("<div class='card'><h2>Custom wording links</h2>"
               "<p class='muted small'>Specific question wordings you linked by hand to your stored facts. "
               "Whenever a form asks this, the linked fact will be used.</p>")
    if not links:
        out.append("<p class='small muted'>No custom wording links stored yet.</p>")
    else:
        out.append("<table class='list' style='margin-top:10px;'><thead><tr><th>Wording</th><th>Linked Fact</th><th>Linked At</th><th>Action</th></tr></thead><tbody>")
        for qtext, fkey, lbl, saved_at in links:
            flabel = apply.FACT_DEFINITIONS.get(fkey, fkey)
            out.append(f"<tr><td><strong>{e(lbl or qtext)}</strong></td>"
                       f"<td><span class='pill tag-stored'>{e(flabel)}</span></td>"
                       f"<td class='muted small'>{e(saved_at)}</td>"
                       f"<td><form method='post' action='/unlink-fact' style='margin:0;'><input type='hidden' name='qtext' value='{e(qtext)}'>"
                       f"<button class='ghost' style='padding:3px 8px;font-size:12px;' type='submit'>Unlink</button></form></td></tr>")
        out.append("</tbody></table>")

    # 3. Add link form
    out.append("<h2 style='margin-top:22px;font-size:16px;'>Link a new wording by hand</h2>"
               "<form method='post' action='/link-fact' style='display:flex;gap:10px;align-items:center;margin-top:8px;flex-wrap:wrap;'>"
               "<input type='text' name='label' placeholder='Paste or type question wording...' style='flex:1;min-width:280px;' required>"
               "<select name='fact_key' required><option value=''>- Choose fact -</option>")
    for fk, flab in sorted(apply.FACT_DEFINITIONS.items(), key=lambda x: x[1]):
        out.append(f"<option value='{e(fk)}'>{e(flab)}</option>")
    out.append("</select><button type='submit'>Link wording</button></form></div>")

    # 4. Unanswered / blank questions card
    q_rows = []
    try:
        q_rows = A.execute("select distinct label, kind, required from questions where label != '' order by pos").fetchall()
    except Exception:
        q_rows = []
    if not q_rows:
        for qpath in [HERE / "questions.csv", Path("/tmp/arena-coding-uploads/questions.csv")]:
            if qpath.exists():
                try:
                    seen_lbl = set()
                    with open(qpath, encoding="utf-8") as f:
                        for row in csv.DictReader(f):
                            lbl = (row.get("label") or "").strip()
                            if lbl and lbl not in seen_lbl:
                                seen_lbl.add(lbl)
                                q_rows.append((lbl, row.get("kind", "text"), int(row.get("required", 0))))
                    break
                except Exception:
                    pass

    blanks = []
    for lbl, knd, req in q_rows:
        ans, src = apply.answer_for(A, me, "", "", "", lbl, knd)
        if ans is None:
            sug = apply.suggest_fact(lbl)
            blanks.append((lbl, knd, req, sug))

    out.append(f"<div class='card'><h2>Unanswered questions ({len(blanks)})</h2>"
               f"<p class='muted small'>Questions from employer forms that currently have no answer stored. "
               f"Review suggested links below to link them in one click.</p>")
    if not blanks:
        out.append("<p class='small muted'>No blank questions found.</p>")
    else:
        out.append("<table class='list' style='margin-top:10px;'><thead><tr><th>Question wording</th><th>Type</th><th>Suggestion</th><th>Link Action</th></tr></thead><tbody>")
        for lbl, knd, req, sug in blanks[:100]:
            req_star = " <span class='req'>*</span>" if req else ""
            sug_label = apply.FACT_DEFINITIONS.get(sug, sug) if sug else "No close match"
            out.append(f"<tr><td>{e(lbl)}{req_star}</td><td class='muted small'>{e(knd)}</td>"
                       f"<td>{e(sug_label)}</td><td>")
            if sug:
                out.append(f"<form method='post' action='/link-fact' style='display:inline;margin:0;'>"
                           f"<input type='hidden' name='label' value='{e(lbl)}'>"
                           f"<input type='hidden' name='fact_key' value='{e(sug)}'>"
                           f"<button type='submit' class='go small' style='padding:3px 9px;font-size:12px;'>Link as {e(sug)}</button></form>")
            else:
                out.append(f"<form method='post' action='/link-fact' style='display:inline-flex;gap:4px;margin:0;'>"
                           f"<input type='hidden' name='label' value='{e(lbl)}'>"
                           f"<select name='fact_key' style='padding:2px 4px;font-size:11px;' required><option value=''>- link -</option>")
                for fk, flab in sorted(apply.FACT_DEFINITIONS.items(), key=lambda x: x[1]):
                    out.append(f"<option value='{e(fk)}'>{e(flab)}</option>")
                out.append("</select><button type='submit' class='small' style='padding:3px 7px;font-size:11px;'>Link</button></form>")
            out.append("</td></tr>")
        if len(blanks) > 100:
            out.append(f"<tr><td colspan='4' class='muted small' style='text-align:center;'>... and {len(blanks) - 100} more blank questions</td></tr>")
        out.append("</tbody></table>")
    out.append("</div>")

    A.close()
    return page("About me", "".join(out), "About me")


# ---------------------------------------------------------------- CV
def cv_build(key, pdf):
    j = job_text_for(key)
    return cv_render.build(key, j["text"], j["summary"], j["focus"], pdf=pdf)


# ---------------------------------------------------------------- At a glance (fill record)
def fill_glance_page(key, at=""):
    r = row_by_key(key) or {}
    comp = r.get("company", "Company")
    title = r.get("title", "Role")
    k = urllib.parse.quote(key, safe="")

    A = apply.db()
    runs = apply.get_fill_runs(A, key)

    if not runs:
        A.close()
        body = [
            f"<div class='card'><h1>At a glance: {e(title)}</h1>",
            f"<p class='muted'>{e(comp)} · <a href='/job?key={k}'>← Back to job details</a></p>",
            "<p>No fill record has been saved for this job yet.</p>",
            f"<form method='post' action='/fill'><input type='hidden' name='key' value='{e(key)}'>"
            "<button class='go'>Run fill now</button></form></div>"
        ]
        return page(f"At a glance: {title}", "".join(body))

    target_run = runs[0]
    if at:
        for ru in runs:
            if ru[0] == at:
                target_run = ru
                break

    run_at, status, reason, page_num, cv_file, cv_pages, letter_action, filled_cnt, left_cnt, screenshot = target_run
    boxes = apply.get_fill_boxes(A, key, run_at)
    A.close()

    status_colors = {
        "ready_to_submit": "#dcfce7;color:#166534",
        "needs_you": "#fef3c7;color:#92400e",
        "closed": "#f3f4f6;color:#4b5563",
        "stuck": "#fee2e2;color:#991b1b",
        "error": "#fee2e2;color:#991b1b",
    }
    sc = status_colors.get(status, "#f3f4f6;color:#4b5563")

    body = []
    # Header & summary
    body.append(f"<div class='card'><div class='row' style='justify-content:space-between;align-items:flex-start;'>")
    body.append(f"<div><h1>At a glance: {e(title)}</h1><p class='muted'>{e(comp)} · <a href='/job?key={k}'>← Back to job details</a></p></div>")
    body.append(f"<div class='row'>"
                f"<form method='post' action='/remember' style='margin:0;'><input type='hidden' name='key' value='{e(key)}'><button class='ghost'>Remember this?</button></form>"
                f"<form method='post' action='/submitted' style='margin:0 0 0 8px;'><input type='hidden' name='key' value='{e(key)}'><button class='btn' style='background:#166534;'>I've submitted it</button></form>"
                f"<form method='post' action='/fill' style='margin:0 0 0 8px;'><input type='hidden' name='key' value='{e(key)}'><button class='ghost'>Run Fill Again</button></form></div></div>")

    # Status pill & run facts
    body.append(f"<div style='margin-top:12px;padding:12px;background:#f9fafb;border-radius:10px;border:1px solid #e5e7eb;'>")
    body.append(f"<div class='row' style='align-items:center;margin-bottom:8px;'><span class='pill' style='background:{sc};font-weight:700;font-size:14px;padding:4px 10px;'>{status.upper()}</span> "
                f"<span style='font-size:15px;font-weight:500;'>{e(reason)}</span></div>")
    body.append(f"<div class='small muted' style='display:flex;gap:20px;flex-wrap:wrap;'>")
    body.append(f"<span><b>Run time:</b> {e(run_at)}</span>")
    body.append(f"<span><b>Page reached:</b> Page {page_num}</span>")
    if cv_file and ("fail" in cv_file.lower() or "error" in cv_file.lower()):
        cv_disp = f"<span style='color:#dc2626;font-weight:700;'>⚠️ {e(cv_file)}</span>"
    else:
        cv_warn = f" <span style='color:#b45309;font-weight:600;'>({cv_pages} pages)</span>" if cv_pages and cv_pages > 1 else " (1 page)"
        cv_disp = f"{e(cv_file or 'Tailored CV')}{cv_warn}"
    body.append(f"<span><b>CV:</b> {cv_disp}</span>")
    body.append(f"<span><b>Cover letter:</b> {e(letter_action or 'None')}</span>")
    body.append(f"<span><b>Counts:</b> {filled_cnt} filled, {left_cnt} left</span>")
    if screenshot:
        body.append(f"<span><b>Screenshot:</b> {e(screenshot)}</span>")
    body.append(f"</div></div></div>")

    # 1. Blanks and guesses first
    blanks_guesses = [b for b in boxes if not b[3] or b[4] in ("blank", "guess")]
    body.append("<div class='card'><h2>Blanks and guesses to check</h2>")
    if not blanks_guesses:
        body.append("<p class='small' style='color:#166534;'>✓ No blanks or guesses! Every box took an answer from stored facts or tailored files.</p>")
    else:
        body.append("<table class='tbl' style='width:100%;border-collapse:collapse;margin-top:8px;'>")
        body.append("<thead><tr style='text-align:left;border-bottom:2px solid #e5e7eb;'>"
                    "<th style='padding:6px 8px;'>Page</th><th style='padding:6px 8px;'>Question</th><th style='padding:6px 8px;'>Required</th>"
                    "<th style='padding:6px 8px;'>Value</th><th style='padding:6px 8px;'>Source</th><th style='padding:6px 8px;'>Note / Why</th></tr></thead><tbody>")
        for pg, fld, qn, val, src, req, why in blanks_guesses:
            req_badge = "<span style='color:#dc2626;font-weight:bold;'>* Yes</span>" if req else "<span class='muted'>No</span>"
            src_pill = f"<span class='pill tag-{src}'>{src}</span>"
            val_disp = f"<code>{e(val)}</code>" if val else "<span class='muted'>(blank)</span>"
            teach = "" if why.startswith("Agreement") else teach_form(qn, f"/fill?key={k}")
            body.append(f"<tr style='border-bottom:1px solid #f3f4f6;'><td style='padding:6px 8px;'>P{pg}</td>"
                        f"<td style='padding:6px 8px;'><b>{e(qn)}</b>{teach}</td><td style='padding:6px 8px;'>{req_badge}</td>"
                        f"<td style='padding:6px 8px;'>{val_disp}</td><td style='padding:6px 8px;'>{src_pill}</td>"
                        f"<td style='padding:6px 8px;color:#92400e;' class='small'>{e(why)}</td></tr>")
        body.append("</tbody></table>")
    body.append("</div>")

    # 2. Everything by page
    pages_dict = {}
    for b in boxes:
        pages_dict.setdefault(b[0], []).append(b)

    body.append("<div class='card'><h2>Everything by page</h2>")
    if not pages_dict:
        body.append("<p class='muted small'>No form boxes recorded for this run.</p>")
    for pg in sorted(pages_dict.keys()):
        body.append(f"<h3 style='margin-top:16px;margin-bottom:6px;'>Page {pg}</h3>")
        body.append("<table class='tbl' style='width:100%;border-collapse:collapse;margin-bottom:16px;'>"
                    "<thead><tr style='text-align:left;border-bottom:2px solid #e5e7eb;'>"
                    "<th style='padding:6px 8px;'>Question</th><th style='padding:6px 8px;'>Req</th>"
                    "<th style='padding:6px 8px;'>Value in box (read back)</th><th style='padding:6px 8px;'>Source</th></tr></thead><tbody>")
        for _, fld, qn, val, src, req, why in pages_dict[pg]:
            req_badge = "<span style='color:#dc2626;'>*</span>" if req else ""
            src_pill = f"<span class='pill tag-{src}'>{src}</span>"
            val_disp = e(val) if val else f"<span class='muted'>({e(why) if why else 'blank'})</span>"
            body.append(f"<tr style='border-bottom:1px solid #f3f4f6;'><td style='padding:6px 8px;'>{e(qn)} {req_badge}</td>"
                        f"<td style='padding:6px 8px;'>{'Yes' if req else 'No'}</td>"
                        f"<td style='padding:6px 8px;'>{val_disp}</td><td style='padding:6px 8px;'>{src_pill}</td></tr>")
        body.append("</tbody></table>")
    body.append("</div>")

    # 3. Older runs
    if len(runs) > 1:
        body.append("<div class='card'><h2>Older runs</h2><ul class='reasons'>")
        for ru in runs:
            is_cur = (ru[0] == run_at)
            cur_tag = " <b>(showing)</b>" if is_cur else ""
            ru_at_esc = urllib.parse.quote(ru[0], safe="")
            body.append(f"<li><a href='/fill?key={k}&at={ru_at_esc}'>"
                        f"Run on {ru[0]} — {ru[1].upper()} ({ru[7]} filled, {ru[8]} left)</a>{cur_tag}</li>")
        body.append("</ul></div>")

    return page(f"At a glance: {title}", "".join(body))


# ---------------------------------------------------------------- server
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="text/html; charset=utf-8", extra=None):
        b = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def redirect(self, to):
        self.send_response(303)
        self.send_header("Location", to)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def form(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n).decode("utf-8") if n else ""
        return {k: v[0] for k, v in urllib.parse.parse_qs(raw, keep_blank_values=True).items()}

    def do_GET(self):
        try:
            u = urllib.parse.urlparse(self.path)
            q = urllib.parse.parse_qs(u.query)
            key = (q.get("key") or [""])[0]
            msg = (q.get("msg") or [""])[0]
            if u.path in ("/", "/to-apply", "/needs-you", "/applications", "/archive"):
                if u.path == "/to-apply":
                    q.setdefault("tab", ["to_apply"])
                elif u.path == "/needs-you":
                    q.setdefault("tab", ["needs_you"])
                elif u.path == "/applications":
                    q.setdefault("tab", ["applications"])
                elif u.path == "/archive":
                    q.setdefault("tab", ["archive"])
                return self.send(200, queue_page(q, msg))
            if u.path == "/tracker":
                return self.send(200, tracker_page())
            if u.path == "/test":
                run = (q.get("run") or [""])[0]
                c = ddb()
                body = link_test.run_body(c, run, msg, teach_form) if run else link_test.list_body(c, msg)
                c.close()
                return self.send(200, page("Test", body, "Test")) if body else self.redirect("/test")
            if u.path == "/test-frame":            # ?after=N waits for a newer picture than N (the live view)
                tid, after = (q.get("run") or [""])[0], (q.get("after") or [""])[0]
                if not after:
                    jpg = link_test.frame(tid)
                    return self.send(200, jpg, "image/jpeg") if jpg else self.send(404, "no picture yet", "text/plain")
                try:
                    n, jpg = link_test.next_frame(tid, int(after))
                    if not jpg:
                        return self.send(204 if link_test.frame(tid) else 404, "", "text/plain")
                    self.send_response(200)
                    self.send_header("Content-Type", "image/jpeg")
                    self.send_header("Content-Length", str(len(jpg)))
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("X-Frame", str(n))
                    self.end_headers()
                    return self.wfile.write(jpg)
                except (BrokenPipeError, ConnectionResetError):
                    return                         # the page was closed or reloaded while waiting
            if u.path == "/test-status":
                c = ddb()
                status = link_test.status_of(c, (q.get("run") or [""])[0])
                c.close()
                return self.send(200, status, "text/plain")
            if u.path == "/about-me":
                return self.send(200, about_me_page(msg))
            if u.path == "/job":
                p = job_page(key, msg)
                return self.send(200, p) if p else self.send(404, page("Not found", f"<h1>No job {e(key)}</h1><p><a href='/'>Queue</a></p>"))
            if u.path == "/canvas":
                p = canvas_page(key)
                return self.send(200, p) if p else self.send(404, page("Not found", f"<h1>No job {e(key)}</h1><p><a href='/'>Queue</a></p>"))
            if u.path == "/fill":
                p = fill_glance_page(key, (q.get("at") or [""])[0])
                return self.send(200, p) if p else self.send(404, page("Not found", f"<h1>No fill record for {e(key)}</h1><p><a href='/'>Queue</a></p>"))
            if u.path == "/cv":
                try:
                    fit = ("<style>html{background:#fff}</style><script>function f(){document.documentElement.style.zoom="
                           "Math.min(1,(innerWidth-4)/794)}addEventListener('resize',f);f()</script></body>")
                    return self.send(200, cv_build(key, pdf=False)["html"].replace("</body>", fit))
                except FileNotFoundError as ex:
                    return self.send(200, f"<p style='font-family:sans-serif'>{e(str(ex))}</p>")
            if u.path == "/cv.pdf":
                r = cv_build(key, pdf=True)
                name = re.sub(r"[^A-Za-z0-9]+", "_", f"CV {r['tailored']['header'].get('name', '')} {(row_by_key(key) or {}).get('company', '')}").strip("_")
                return self.send(200, Path(r["pdf_path"]).read_bytes(), "application/pdf",
                                 {"Content-Disposition": f"attachment; filename=\"{name}.pdf\""})
            if u.path == "/cover.pdf":
                try:
                    pdf_path = letter_pdf(key)
                    row = row_by_key(key) or {}
                    comp = row.get("company", "Company")
                    safe_comp = re.sub(r"[^A-Za-z0-9]+", "_", comp).strip("_")
                    filename = f"Cover_Letter_{safe_comp}.pdf"
                    return self.send(200, Path(pdf_path).read_bytes(), "application/pdf",
                                     {"Content-Disposition": f"attachment; filename=\"{filename}\""})
                except ValueError as ex:
                    return self.send(400, page("Error", f"<h1>Cover letter not approved</h1><p>{e(str(ex))}</p><p><a href='/job?key={urllib.parse.quote(key)}'>Back to job</a></p>"))
                except Exception as ex:
                    return self.send(500, page("Error", f"<h1>PDF rendering failed</h1><p>{e(str(ex))}</p>"))
            if u.path.startswith("/fonts/"):
                f = FONTS / Path(u.path).name
                if f.exists():
                    return self.send(200, f.read_bytes(), "font/woff2", {"Cache-Control": "max-age=86400"})
            if u.path == "/health":
                return self.send(200, json.dumps({"rows": len(STATE["rows"]), "building": STATE["building"], "built_at": STATE["built_at"]}), "application/json")
            self.send(404, "not found", "text/plain")
        except Exception:
            self.send(500, page("Error", f"<h1>Something broke</h1><pre class='out'>{e(traceback.format_exc())}</pre>"))

    def do_POST(self):
        try:
            origin = self.headers.get("Origin") or self.headers.get("Referer")
            if origin and not is_origin_allowed(origin):
                self.send_error(403, "Forbidden: Untrusted Origin / Referer")
                return

            u = urllib.parse.urlparse(self.path)
            f = self.form()
            key = f.get("key", "")
            back = "/job?key=" + urllib.parse.quote(key, safe="")

            if u.path == "/test":
                c = ddb()
                try:
                    to = f"/test?run={link_test.add(c, f.get('url'), f.get('platform', ''), f.get('watch') == '1', f.get('mode') or 'script')}"
                except ValueError as ex:
                    to = "/test?msg=" + urllib.parse.quote(str(ex))
                c.close()
                return self.redirect(to)
            if u.path == "/test-input":          # clicks and keys on the live picture (Origin checked above)
                return self.send(200, "ok") if link_test.send_input(f) else self.send(409, "not live")
            if u.path == "/test-mark":
                c = ddb()
                link_test.set_mark(c, f.get("run", ""), f.get("mark", ""))
                c.close()
                return self.redirect("/test?run=" + urllib.parse.quote(f.get("run", "")) + "&msg=Verdict+saved.")

            if u.path == "/submitted":
                if key:
                    record_submission(key)
                return self.redirect("/?tab=applications&msg=" + urllib.parse.quote("Application marked as submitted! Immutable dated snapshot saved."))

            if u.path == "/queue-fill":
                watch = f.get("watch", "1") in ("1", "true", "on")
                inc_cov = f.get("include_cover", "1") in ("1", "true", "on")
                qid = enqueue_auto_fill(key, watch=watch, include_cover=inc_cov)
                return self.redirect(back + "&msg=" + urllib.parse.quote(f"Queued for Auto-Fill (Item #{qid})."))

            if u.path == "/remember":
                remembered = remember_fields(key)
                m = f"Remembered {len(remembered)} field(s) into your saved answers." if remembered else "No new or changed fields to remember."
                return self.redirect(back + "&msg=" + urllib.parse.quote(m))

            if u.path == "/write-why-us":
                qtext = f.get("qtext", "").strip()
                wl = int(f.get("word_limit")) if f.get("word_limit") else None
                try:
                    res = draft_why_us_answer(key, qtext, word_limit=wl)
                    m = "Answer drafted with AI. Review and approve it below."
                except Exception as ex:
                    m = f"Could not draft answer: {ex}"
                return self.redirect(back + "&msg=" + urllib.parse.quote(m))

            if u.path == "/approve-answer":
                qtext = f.get("qtext", "").strip()
                txt = f.get("text", "").strip()
                try:
                    approve_why_us_answer(key, qtext, txt)
                    m = "Answer approved and saved for this company."
                except Exception as ex:
                    m = f"Cannot approve answer: {ex}"
                return self.redirect(back + "&msg=" + urllib.parse.quote(m))

            if u.path == "/save-profile":
                data = {k: v.strip() for k, v in f.items() if k not in ("key",)}
                apply.save_me(data)
                return self.redirect("/about-me?msg=" + urllib.parse.quote("Facts saved in applicant.json."))
            if u.path == "/link-fact":
                lbl = f.get("label", "").strip()
                fkey = f.get("fact_key", "").strip()
                back = f.get("back", "")
                if not back.startswith("/") or back.startswith("//"):
                    back = "/about-me"
                join = "&" if "?" in back else "?"
                if lbl and fkey in apply.FACT_DEFINITIONS:
                    A = apply.db()
                    apply.set_fact_link(A, lbl, fkey)
                    A.close()
                    m = f"Remembered: '{lbl[:40]}' is {apply.FACT_DEFINITIONS[fkey]}. Run the fill again to use it."
                    if apply.type_answer(apply.load_me(), fkey, lbl) is None:
                        m += " You have no answer stored for that yet: add it on About me."
                    return self.redirect(back + join + "msg=" + urllib.parse.quote(m))
                return self.redirect(back + join + "msg=" + urllib.parse.quote("Missing label or fact key."))
            if u.path == "/unlink-fact":
                qtext = f.get("qtext", "").strip()
                if qtext:
                    A = apply.db()
                    apply.delete_fact_link(A, qtext)
                    A.close()
                    return self.redirect("/about-me?msg=" + urllib.parse.quote("Wording unlinked."))
                return self.redirect("/about-me")
            if u.path == "/reload-drafts":
                n, kept, bad = import_drafts()
                m = f"Drafts: {n} added or updated, {kept} kept because you had edited them." + (f" Unreadable files: {'; '.join(bad)}" if bad else "")
                return self.redirect("/?msg=" + urllib.parse.quote(m))
            if u.path == "/rebuild":
                rebuild_async()
                return self.redirect("/?msg=" + urllib.parse.quote("Refreshing the job list in the background (about 30 seconds)."))
            if u.path == "/status":
                st = f.get("status", "")
                c = ddb()
                old = c.execute("select applied_at from track where key=?", (key,)).fetchone()
                applied_at = (old[0] if old and old[0] else "") or (now() if st == "applied" else "")
                c.execute("insert or replace into track values(?,?,?,?,?)", (key, st, applied_at, now(), f.get("notes", "")))
                log_event(c, key, f"status {st or 'new'}")
                c.commit(), c.close()
                return self.redirect(back + "&msg=" + urllib.parse.quote(f"Status saved: {st or 'new'}."))
            if u.path == "/save-cover":
                c = ddb()
                txt = f.get("text", "")
                reasons_txt = f.get("reasons", "")
                set_draft(c, key, "cover", "", txt)
                if reasons_txt:
                    set_draft(c, key, "cover_reasons", "", reasons_txt)
                unapprove_letter(c, key)
                log_event(c, key, "cover letter edited and saved")
                c.commit(), c.close()
                return self.redirect(back + "&msg=" + urllib.parse.quote("Cover letter saved (unapproved)."))
            if u.path == "/approve-cover":
                c = ddb()
                # Browsers send line breaks as CRLF; keep one style so the saved text and its approval agree.
                txt = (f.get("text", "") or "").replace("\r\n", "\n").replace("\r", "\n")
                cov = drafts_for(c, key).get("cover")
                if not txt:
                    txt = cov["text"] if cov else ""
                elif not cov or cov["text"] != txt:
                    # Edited and approved without pressing Save: the edit is what gets approved, so save it too.
                    set_draft(c, key, "cover", "", txt)
                    c.commit()
                try:
                    approve_letter(c, key, txt)
                    log_event(c, key, "cover letter approved")
                    msg = "Cover letter approved!"
                except ValueError as ex:
                    msg = f"Cannot approve: {ex}"
                c.close()
                return self.redirect(back + "&msg=" + urllib.parse.quote(msg))
            if u.path == "/write-cover":
                c = ddb()
                d = drafts_for(c, key)
                cov = d.get("cover")
                force = f.get("force") == "1"
                reasons_txt = f.get("reasons", "")
                if reasons_txt:
                    set_draft(c, key, "cover_reasons", "", reasons_txt)
                elif d.get("cover_reasons"):
                    reasons_txt = d["cover_reasons"]["text"]  # nothing typed: use the reasons already saved
                if cov and cov.get("source") == "alex" and not force:
                    c.close()
                    return self.redirect(back + "&msg=" + urllib.parse.quote("You have an edited version saved (source 'alex'). Tick 'Overwrite my edited version' to replace it with an AI draft."))
                res = write_letter(key, reasons=reasons_txt)
                if res.get("text"):
                    c.execute("insert or replace into drafts values(?,?,?,?,?,?,?,?)",
                              (key, "cover", "", res["text"], "ai", now(), "", ""))
                    meta_json = json.dumps({"gaps": res.get("gaps", []), "unsupported": res.get("unsupported", [])})
                    c.execute("insert or replace into drafts values(?,?,?,?,?,?,?,?)",
                              (key, "cover_meta", "", meta_json, "ai", now(), "", ""))
                    unapprove_letter(c, key)
                    log_event(c, key, "cover letter drafted by AI")
                    msg = "Cover letter drafted with AI."
                    if res.get("unsupported"):
                        msg += f" Note: {len(res['unsupported'])} unsupported claims flagged."
                else:
                    err = res.get("error") or "Unknown error"
                    msg = f"AI draft failed: {err}"
                c.commit(), c.close()
                return self.redirect(back + "&msg=" + urllib.parse.quote(msg))
            if u.path == "/save-cv":
                c = ddb()
                s = f.get("summary", "").strip()
                set_draft(c, key, "cv_summary", "", s)        # blank + source alex = "pick the best summary", and stops a re-import
                fw = [w.strip() for w in f.get("focus", "").split(",") if w.strip()]
                set_draft(c, key, "cv_focus", "", json.dumps(fw))
                c.commit(), c.close()
                return self.redirect(back + "&msg=" + urllib.parse.quote("CV settings saved."))
            if u.path == "/save-answers":
                n = save_answers(key, f)
                return self.redirect(back + "&msg=" + urllib.parse.quote(f"Answers saved ({n} changed)."))
            if u.path == "/fill":
                r = row_by_key(key)
                if can_autofill(key):
                    # Queue it for the background worker: the page must not wait (a fill can take minutes) and Watch is honoured.
                    watch = f.get("watch", "") in ("1", "true", "on") if f.get("has_watch") else True
                    qid = enqueue_auto_fill(key, watch=watch, include_cover=True)
                    return self.redirect(back + "&msg=" + urllib.parse.quote(
                        f"Queued for Auto-Fill (item #{qid}). It runs in the background; open At a glance to see the result."))
                url = (r or {}).get("form_url") or (r or {}).get("apply_url") or (r or {}).get("job_url")
                if not url:
                    return self.redirect(back + "&msg=" + urllib.parse.quote("This job has no link stored."))
                if not (cdp_alive() or apply.ensure_apply_chrome(CDP)):
                    return self.send(200, job_page(key, fill_out=(1, "The apply Chrome would not start.\nOpen apply/open_chrome_apply.command by hand, then press the button again.")))
                cdp_open(url)
                return self.send(200, job_page(key, fill_out=(0, f"Opened in the apply Chrome:\n{url}\n\nThis site has no automatic filler: "
                                                                   "copy your answers from this page. Do not forget to press Submit yourself when it is right.")))
            self.send(404, "not found", "text/plain")
        except Exception:
            self.send(500, page("Error", f"<h1>Something broke</h1><pre class='out'>{e(traceback.format_exc())}</pre>"))


def working():
    """True while a fill or a link test is waiting or running: a code change must not restart the Desk then."""
    c = ddb()
    try:
        return any(c.execute(f"SELECT 1 FROM {t} WHERE status IN ('pending','running') LIMIT 1").fetchone()
                   for t in ("auto_fill_queue", "test_runs"))
    finally:
        c.close()


def main():
    ddb().close()
    init_auto_fill_queue()
    c = ddb()
    link_test.recover(c)
    c.close()
    AutoFillWorker.start()
    n, kept, bad = import_drafts()
    print(f"Drafts imported: {n} new/updated, {kept} kept (edited by you){', bad files: ' + str(bad) if bad else ''}")
    load_queue()
    print(f"Job list from last time: {len(STATE['rows'])} jobs. Refreshing it in the background...")
    rebuild_async()
    live_reload.watch(busy=working)           # the job list refresh is one transaction: safe to cut off
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"Apply Desk on http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
