"""Apply Desk: one local page to work through the good jobs and apply.

Run:  venv-mac/bin/python site-scraping-scripts/apply/desk.py      (or double-click "Apply Desk.command")
Open: http://127.0.0.1:7513

Pages
  /          Queue: open, non-duplicate Strong jobs (Possible too if ticked), soonest deadline first
  /job?key=  One job: advert, why it scored, tailored CV (preview + PDF), cover letter, form answers, status, notes,
             "Open form and fill" (Greenhouse: apply.py fill; others: opens the link in the apply Chrome on port 9224)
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
import apply                                    # noqa: E402  (db, norm, candidate_jobs, platform_of, load_me, answer_for, profile_key, best_option)
import cv_render                                # noqa: E402

PORT = int(os.environ.get("DESK_PORT", "7513"))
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
    if r and r[0] == "Greenhouse":
        return r[1] == "read"
    if r and r[1] == "gone":
        return False
    plat = (r and r[0]) or (row_by_key(key) or {}).get("platform")
    return apply.has_filler(plat)          # every platform with a module in apply/fillers/


def run_fill(key):
    try:
        # other platforms may wait for you (sign-in, email code): keep it inside the 5-minute limit; no page-by-page wait
        extra = [] if (apply.db().execute("select platform from jobs where key=?", (key,)).fetchone() or [""])[0] == "Greenhouse" \
            else ["--wait", "240", "--no-watch"]
        p = subprocess.run([sys.executable, "-u", str(HERE / "apply.py"), "fill", key] + extra, capture_output=True, text=True,
                           timeout=300, cwd=str(HERE), env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        return p.returncode, (p.stdout or "") + (("\n" + p.stderr) if p.stderr else "")
    except subprocess.TimeoutExpired as ex:
        return 1, (ex.stdout or "") + "\nStopped after 5 minutes."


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
nav a{color:var(--rail-ink);text-decoration:none;font-weight:600;padding:7px 12px;border-radius:10px}nav a.on,nav a:hover{background:var(--rail-2)}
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
    nav = "".join(f"<a href='{h}' class='{'on' if on == n else ''}'>{n}</a>" for h, n in (("/", "Queue"), ("/tracker", "Tracker")))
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
    f_status, f_plat, f_draft, f_search = one("status", "open"), one("platform"), one("drafted"), one("q").strip()
    f_possible, f_passed, pg = one("possible") == "1", one("passed") == "1", max(1, int(one("page", "1") or 1))
    c = ddb()
    track = {k: (s, a) for k, s, a in c.execute("select key, status, applied_at from track")}
    drafted = {k for (k,) in c.execute("select distinct key from drafts where kind in ('cover','answer','cv_summary')")}
    c.close()
    today = date.today()
    rows = []
    for r in STATE["rows"]:
        if r["band"] != "Strong" and not f_possible:
            continue
        if r["deadline"] and r["deadline"] < today.isoformat() and not f_passed:
            continue
        st = track.get(r["key"], ("", ""))[0] or ""
        if f_status == "open" and st in ("applied", "interview", "offer", "rejected", "skip"):
            continue
        if f_status == "new" and st:
            continue
        if f_status not in ("open", "all", "new") and st != f_status:
            continue
        plat = r["platform"] or "unknown"
        if f_plat and plat != f_plat:
            continue
        dr = r["key"] in drafted
        if f_draft == "yes" and not dr or f_draft == "no" and dr:
            continue
        if f_search and f_search.lower() not in f"{r['title']} {r['company']} {r['location']} {site_label(r['site'])}".lower():
            continue
        rows.append((r, st, dr, plat))
    rows.sort(key=lambda x: (x[0]["deadline"] == "", x[0]["deadline"], -(x[0]["score"] or 0)))
    plats = {}
    for r in STATE["rows"]:
        if r["band"] == "Strong" or f_possible:
            p = r["platform"] or "unknown"
            plats[p] = plats.get(p, 0) + 1
    n, pages = len(rows), max(1, (len(rows) + PAGE - 1) // PAGE)
    pg = min(pg, pages)
    params = {k: one(k) for k in ("status", "platform", "drafted", "q", "possible", "passed")}
    opt = lambda val, cur, label: f"<option value='{e(val)}'{' selected' if val == cur else ''}>{e(label)}</option>"
    body = [f"<div class='row' style='justify-content:space-between'><div><h1>Queue</h1>"
            f"<p class='muted' style='margin:0 0 14px'>{n:,} jobs · soonest deadline first, then score. Closed and duplicate jobs are left out.</p></div>"
            "<div class='row'><form method='post' action='/reload-drafts'><button class='ghost'>Reload drafts</button></form>"
            "<form method='post' action='/rebuild'><button class='ghost'>Refresh job list</button></form></div></div>"]
    if msg:
        body.append(f"<div class='banner ok'>{e(msg)}</div>")
    if STATE["error"]:
        body.append(f"<div class='banner bad'>Job list refresh failed: {e(STATE['error'])}</div>")
    if not STATE["rows"]:
        body.append("<div class='banner'>The job list is being built for the first time (about 30 seconds). Reload this page.</div>")
    body.append("<form class='filters' method='get' action='/'>"
                f"<input type='search' name='q' value='{e(f_search)}' placeholder='Search title, company, place'>"
                "<select name='status'>" + opt("open", f_status, "Status: not done yet") + opt("all", f_status, "Status: all")
                + opt("new", f_status, "new (untouched)") + "".join(opt(s, f_status, s) for s in STATUSES) + "</select>"
                "<select name='platform'>" + opt("", f_plat, "Platform: all")
                + "".join(opt(p, f_plat, f"{p} ({k})") for p, k in sorted(plats.items(), key=lambda x: -x[1])) + "</select>"
                "<select name='drafted'>" + opt("", f_draft, "Drafted: any") + opt("yes", f_draft, "Drafted: yes") + opt("no", f_draft, "Drafted: no") + "</select>"
                f"<label class='chk'><input type='checkbox' name='possible' value='1'{' checked' if f_possible else ''}> include Possible</label>"
                f"<label class='chk'><input type='checkbox' name='passed' value='1'{' checked' if f_passed else ''}> show passed deadlines</label>"
                "<button>Show</button></form>")
    body.append("<table class='list'><thead><tr><th>Score</th><th>Job</th><th>Company</th><th>Location</th><th>Deadline</th>"
                "<th>Platform</th><th>Status</th><th>Drafted</th></tr></thead><tbody>")
    for r, st, dr, plat in rows[(pg - 1) * PAGE: pg * PAGE]:
        k = urllib.parse.quote(r["key"], safe="")
        body.append(f"<tr><td><span class='score b-{e(r['band'])}' title='{e(r['band'])}'>{r['score']}</span></td>"
                    f"<td class='t'><a href='/job?key={k}'>{e(r['title'])}</a><div class='small muted'>{e(site_label(r['site']))}</div></td>"
                    f"<td>{e(r['company'])}</td><td class='small'>{e(r['location'][:60])}</td><td class='small'>{deadline_html(r['deadline'], today)}</td>"
                    f"<td class='small'>{e(plat)}</td><td>{status_pill(st)}</td><td>{'yes' if dr else '<span class=muted>-</span>'}</td></tr>")
    if not rows:
        body.append("<tr><td colspan='8' class='muted'>No jobs match these filters.</td></tr>")
    body.append("</tbody></table><div class='pager'>")
    if pg > 1:
        body.append(f"<a class='btn ghost' href='{e(qs_link(params, page=pg - 1))}'>Previous</a>")
    body.append(f"<span class='muted'>Page {pg} of {pages}</span>")
    if pg < pages:
        body.append(f"<a class='btn ghost' href='{e(qs_link(params, page=pg + 1))}'>Next</a>")
    body.append("</div>")
    return page("Queue", "".join(body), "Queue")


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
    # actions
    fill_label = "Open form and fill" if can_autofill(key) else "Open form in apply Chrome"
    body.append("<div class='card'><div class='row'>"
                + (f"<a class='btn ghost' href='{e(link)}' target='_blank' rel='noopener'>Job advert</a>" if link else "")
                + (f"<a class='btn ghost' href='{e(applyu)}' target='_blank' rel='noopener'>Apply link</a>" if applyu and applyu != link else "")
                + f"<form method='post' action='/fill'><input type='hidden' name='key' value='{e(key)}'><button class='go'>{fill_label}</button></form>"
                f"<form method='post' action='/status' class='row' style='margin-left:auto'><input type='hidden' name='key' value='{e(key)}'>"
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
    cov = d["cover"]
    body.append(f"<div class='card'><h2>Cover letter</h2><form method='post' action='/save-cover'><input type='hidden' name='key' value='{e(key)}'>"
                f"<p class='small muted'>{'Your edited version' if cov and cov['source'] == 'alex' else 'Draft by Claude: check every line' if cov else 'No draft yet.'}</p>"
                f"<textarea name='text' rows='16' data-wc='wc_cover'>{e(cov['text'] if cov else '')}</textarea>"
                "<div class='row' style='justify-content:space-between'><span class='wc' id='wc_cover'></span><button>Save cover letter</button></div></form></div>")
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
    return page(r["title"], "".join(body))


def questions_html(key, r, me, d):
    qs = job_questions(key)
    A = apply.db()
    comp = r["company"]
    out = [f"<div class='card'><h2>Application questions</h2>"]
    if not qs:
        out.append("<p class='small muted'>No question list read for this job (apply.py reads Greenhouse forms only so far).</p>")
    out.append(f"<form method='post' action='/save-answers'><input type='hidden' name='key' value='{e(key)}'>")
    used = set()
    for pos, field, label, kind, req, opts, wl in qs:
        n = apply.norm(label)
        used.add(n)
        reqs = " <span class='req'>*</span>" if req else ""
        head = f"<div class='q'><div class='lab'>{e(label)}{reqs}</div>"
        if kind == "file":
            p = me.get(apply.FILE_FIELDS.get(field, ""), "")
            out.append(head + f"<div class='src'>File from applicant.json: {e(p) if p else 'not set'}</div></div>")
            continue
        pk = apply.profile_key(label)
        if pk and me.get(pk):
            out.append(head + f"<div>{e(str(me[pk]))}</div><div class='src'>from applicant.json ({e(pk)})</div></div>")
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
        else:
            cur, src = "", "no answer yet"
        fid = f"a_{pos}"
        o = json.loads(opts or "[]")
        if kind == "written":
            box = (f"<textarea name='{fid}' rows='6' data-wc='wc_{pos}' data-limit='{wl or ''}'>{e(cur)}</textarea><span class='wc' id='wc_{pos}'></span>")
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


# ---------------------------------------------------------------- CV
def cv_build(key, pdf):
    j = job_text_for(key)
    return cv_render.build(key, j["text"], j["summary"], j["focus"], pdf=pdf)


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
            if u.path == "/":
                return self.send(200, queue_page(q, msg))
            if u.path == "/tracker":
                return self.send(200, tracker_page())
            if u.path == "/job":
                p = job_page(key, msg)
                return self.send(200, p) if p else self.send(404, page("Not found", f"<h1>No job {e(key)}</h1><p><a href='/'>Queue</a></p>"))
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
            u = urllib.parse.urlparse(self.path)
            f = self.form()
            key = f.get("key", "")
            back = "/job?key=" + urllib.parse.quote(key, safe="")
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
                set_draft(c, key, "cover", "", f.get("text", ""))
                log_event(c, key, "cover letter saved")
                c.commit(), c.close()
                return self.redirect(back + "&msg=" + urllib.parse.quote("Cover letter saved."))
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
                    out = run_fill(key)
                    c = ddb(); log_event(c, key, "fill run"); c.commit(); c.close()
                    return self.send(200, job_page(key, fill_out=out))
                url = (r or {}).get("form_url") or (r or {}).get("apply_url") or (r or {}).get("job_url")
                if not url:
                    return self.redirect(back + "&msg=" + urllib.parse.quote("This job has no link stored."))
                if not cdp_alive():
                    return self.send(200, job_page(key, fill_out=(1, "The apply Chrome is not open.\nDouble-click apply/open_chrome_apply.command, then press the button again.")))
                cdp_open(url)
                return self.send(200, job_page(key, fill_out=(0, f"Opened in the apply Chrome:\n{url}\n\nThis site has no automatic filler yet: "
                                                                   "copy your answers from this page. Do not forget to press Submit yourself when it is right.")))
            self.send(404, "not found", "text/plain")
        except Exception:
            self.send(500, page("Error", f"<h1>Something broke</h1><pre class='out'>{e(traceback.format_exc())}</pre>"))


def main():
    ddb().close()
    n, kept, bad = import_drafts()
    print(f"Drafts imported: {n} new/updated, {kept} kept (edited by you){', bad files: ' + str(bad) if bad else ''}")
    load_queue()
    print(f"Job list from last time: {len(STATE['rows'])} jobs. Refreshing it in the background...")
    rebuild_async()
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), H)
    print(f"Apply Desk on http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
