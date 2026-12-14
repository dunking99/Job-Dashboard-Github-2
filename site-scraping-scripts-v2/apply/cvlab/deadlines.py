"""Closing dates and the one timeline. A date is shown only if it can be read exactly; anything else is 'unknown closing date'."""
import os
import re
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from . import core, settings

MONTHS = {m: i for i, m in enumerate(["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
MONTHS["sept"] = 9


def parse_date(raw):
    """ISO date or a plainly written one -> 'YYYY-MM-DD'; anything else -> None (never a guess)."""
    s = (raw or "").strip() if isinstance(raw, str) else ""
    if not s or s == core.UNK:
        return None
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})(?:[T ].*)?", s)
    parts = None
    if m:
        parts = (int(m[1]), int(m[2]), int(m[3]))
    else:
        m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", s)
        if m:
            parts = (int(m[3]), int(m[2]), int(m[1]))
        else:
            m = re.fullmatch(r"(?:[A-Za-z]+,?\s+)?(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})", s)
            if m and m[2].lower() in MONTHS:
                parts = (int(m[3]), MONTHS[m[2].lower()], int(m[1]))
            else:
                m = re.fullmatch(r"([A-Za-z]{3,9})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})", s)
                if m and m[1].lower() in MONTHS:
                    parts = (int(m[3]), MONTHS[m[1].lower()], int(m[2]))
    if not parts:
        return None
    try:
        return date(*parts).isoformat()
    except ValueError:
        return None


def days_left(iso, today=None):
    t = date.fromisoformat(today or core.today())
    return (date.fromisoformat(iso) - t).days


def build_timeline(jobs, sent, today=None, soon=None, exists=None):
    """jobs: dicts {key,title,company,closing,status,started,saved}  (status: 'to do'|'ready'|'applied'|...)
    sent: dicts from the sent table. exists(key)->bool says whether a job is still on its source (None = unknown).
    -> {group: [rows]} plus 'warnings'."""
    today = today or core.today()
    soon = soon if soon is not None else settings.get()["closing_soon_days"]
    g = {k: [] for k in ("closing_soon", "saved_not_started", "started_not_sent", "waiting", "interviews", "followups", "unknown_closing", "closed", "gone")}
    warnings = []
    applied_keys = {s["key"] for s in sent}
    for j in jobs:
        if j.get("status") in ("applied", "interview", "offer", "rejected", "skip") or j["key"] in applied_keys:
            continue
        iso = parse_date(j.get("closing"))
        row = dict(j, closing_iso=iso, days=days_left(iso, today) if iso else None)
        live = j.get("saved") or j.get("started") or j.get("status") in ("to do", "ready")
        if iso is None:
            if live:
                g["unknown_closing"].append(row)
        elif row["days"] < 0:
            if live:
                g["closed"].append(row)
        elif row["days"] <= soon:
            g["closing_soon"].append(row)
            if live:
                warnings.append(f"{j.get('title') or j['key']} at {j.get('company', '')} closes in {row['days']} day{'s' if row['days'] != 1 else ''} ({iso}).")
        if j.get("started"):
            g["started_not_sent"].append(row)
        elif j.get("saved"):
            g["saved_not_started"].append(row)
        if exists is not None and live and exists(j["key"]) is False:
            g["gone"].append(row)
            warnings.append(f"{j.get('title') or j['key']} at {j.get('company', '')} is no longer on its source site. It may have closed.")
    for s in sent:
        row = dict(s)
        if s["status"] == "applied":
            g["waiting"].append(row)
        elif s["status"] == "interview":
            g["interviews"].append(row)
        if s["status"] in ("applied", "interview") and s.get("next_action_date") and s["next_action_date"] <= today:
            g["followups"].append(row)
            warnings.append(f"Follow-up due for {s.get('title') or s['key']} at {s.get('company', '')}: {s.get('next_action') or 'check in'} ({s['next_action_date']}).")
    g["closing_soon"].sort(key=lambda r: r["days"])
    g["warnings"] = warnings
    return g


def gather(today=None, exists=None):
    """Reads desk.sqlite, apply.sqlite and our own database (read only for the first two). Never fails the page: missing files give empty lists."""
    desk_db = Path(os.environ.get("DESK_DB") or core.APPLY / "desk.sqlite")
    apply_db = Path(os.environ.get("APPLY_DB") or core.APPLY / "apply.sqlite")
    jobs = {}
    if desk_db.exists():
        try:
            d = sqlite3.connect(f"file:{desk_db}?mode=ro", uri=True, timeout=5)
            d.row_factory = sqlite3.Row
            tr = {r["key"]: dict(r) for r in d.execute("SELECT * FROM track")} if d.execute("SELECT 1 FROM sqlite_master WHERE name='track'").fetchone() else {}
            q = {r["key"]: dict(r) for r in d.execute("SELECT * FROM queue")} if d.execute("SELECT 1 FROM sqlite_master WHERE name='queue'").fetchone() else {}
            dr = {r[0] for r in d.execute("SELECT DISTINCT key FROM drafts")} if d.execute("SELECT 1 FROM sqlite_master WHERE name='drafts'").fetchone() else set()
            d.close()
            for k in set(tr) | set(q):
                t, qq = tr.get(k, {}), q.get(k, {})
                jobs[k] = {"key": k, "title": qq.get("title", ""), "company": qq.get("company", ""), "closing": qq.get("deadline") or qq.get("deadline_raw") or "",
                           "status": t.get("status") or "", "saved": bool(t) or bool(qq), "started": k in dr}
        except sqlite3.Error:
            pass
    if apply_db.exists():
        try:
            a = sqlite3.connect(f"file:{apply_db}?mode=ro", uri=True, timeout=5)
            for (k,) in a.execute("SELECT DISTINCT key FROM fill_runs"):
                if k in jobs:
                    jobs[k]["started"] = True
            a.close()
        except sqlite3.Error:
            pass
    c = core.connect()
    try:
        sent = [dict(r) for r in c.execute("SELECT id,key,company,title,sent_at,status,next_action,next_action_date FROM sent ORDER BY sent_at DESC")]
        for r in c.execute("SELECT * FROM watch"):
            jobs.setdefault(r["key"], {"key": r["key"], "title": r["title"], "company": r["company"], "closing": r["closing"], "status": "", "saved": True, "started": False})
    finally:
        c.close()
    return build_timeline(list(jobs.values()), sent, today, exists=exists)


def stale_sources(today=None):
    """Sites whose newest job was last seen longer ago than their refresh interval. Reads each source database read only."""
    out = []
    try:
        sys_path = str(core.ROOT)
        import sys
        if sys_path not in sys.path:
            sys.path.insert(0, sys_path)
        import sources
    except Exception:
        return out
    t = date.fromisoformat(today or core.today())
    for k in sources.SOURCES:
        try:
            p = sources.db_path(k)
            if not os.path.exists(p) or os.path.getsize(p) == 0:
                continue
            c = sqlite3.connect(f"file:{p}?mode=ro", uri=True, timeout=3)
            r = c.execute("SELECT max(last_seen) FROM jobs").fetchone()
            c.close()
        except sqlite3.Error:
            continue
        iso = parse_date((r[0] or "")[:10]) if r and r[0] else None
        if not iso:
            continue
        age = (t - date.fromisoformat(iso)).days
        due = settings.refresh_days_for(k)
        if age > due:
            out.append({"site": k, "last_seen": iso, "age_days": age, "refresh_days": due})
    return sorted(out, key=lambda x: -x["age_days"])


def _ics_escape(s):
    return (s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\r", "").replace("\n", "\\n")


def _fold(line):
    b, out = line.encode("utf-8"), []
    while len(b) > 75:
        cut = 75
        while cut > 0 and (b[cut] & 0xC0) == 0x80:
            cut -= 1
        out.append(b[:cut].decode("utf-8"))
        b = b[cut:]
        b = b" " + b
    out.append(b.decode("utf-8"))
    return "\r\n".join(out)


def ics(events):
    """events: [{uid, date 'YYYY-MM-DD', summary, description}] -> text of an .ics file (all-day events, CRLF lines)."""
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//CV lab//Job dates//EN", "CALSCALE:GREGORIAN"]
    for e in events:
        iso = parse_date(e.get("date"))
        if not iso:
            continue
        d0 = date.fromisoformat(iso)
        lines += ["BEGIN:VEVENT", f"UID:{core.sha(e['uid'], iso, n=20)}@cvlab.local", f"DTSTAMP:{stamp}",
                  f"DTSTART;VALUE=DATE:{d0:%Y%m%d}", f"DTEND;VALUE=DATE:{d0 + timedelta(days=1):%Y%m%d}",
                  f"SUMMARY:{_ics_escape(e['summary'])}", f"DESCRIPTION:{_ics_escape(e.get('description', ''))}", "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(_fold(x) for x in lines) + "\r\n"


def events_from(tl):
    ev = []
    for grp, label in (("closing_soon", "Closes"), ("saved_not_started", "Closes"), ("started_not_sent", "Closes")):
        for r in tl[grp]:
            if r.get("closing_iso"):
                ev.append({"uid": r["key"], "date": r["closing_iso"], "summary": f"{label}: {r.get('title', '')} ({r.get('company', '')})", "description": r["key"]})
    for r in tl["followups"] + tl["waiting"] + tl["interviews"]:
        if r.get("next_action_date"):
            ev.append({"uid": f"fu{r['id']}", "date": r["next_action_date"], "summary": f"Follow up: {r.get('title', '')} ({r.get('company', '')})", "description": r.get("next_action", "")})
    seen, out = set(), []
    for e in ev:
        k = (e["uid"], e["date"])
        if k not in seen:
            seen.add(k)
            out.append(e)
    return out
