"""Read-only look at what is on disk for one source: its sqlite file, last_full_run.json, log and backups.

Never writes, never creates a file, never opens a job site. A missing file, a 0-byte file, a file that is not a
database and a database with no `jobs` table each give a plain answer (state) instead of an exception.
"""
import json
import os
import sqlite3
import time
from datetime import date
from pathlib import Path

UNK = "_unknown_"
LOG_NAME = "last_scrape_from_finder.log"
_cache = {}


def _stamp(path):
    parts = []
    for p in (path, Path(str(path) + "-wal")):
        try:
            st = p.stat()
            parts.append((st.st_size, st.st_mtime_ns))
        except OSError:
            parts.append(None)
    return tuple(parts)


def _missing(col):
    """SQL that is 1 when a text column holds nothing useful."""
    return "CASE WHEN %s IS NULL OR trim(%s) IN ('', '%s') THEN 1 ELSE 0 END" % (col, col, UNK)


def inspect(db_path, today=None, force=False):
    """-> dict with state: missing | empty | unreadable | no_table | ok, and the counts when ok."""
    path = Path(db_path)
    today = today or date.today().isoformat()
    key = (str(path), today)
    stamp = _stamp(path)
    if not force and key in _cache and _cache[key][0] == stamp:
        return dict(_cache[key][1])
    out = _inspect(path, today)
    _cache[key] = (stamp, out)
    return dict(out)


def _inspect(path, today):
    out = {"path": str(path), "state": "missing", "detail": "", "size": 0, "mtime": None, "stored": None, "open": None,
           "missing_description": None, "missing_closing": None, "missing_apply": None, "newest_first_seen": None,
           "null_first_seen": None, "columns": []}
    try:
        st = path.stat()
    except OSError:
        out["detail"] = "There is no file at this path."
        return out
    out["size"], out["mtime"] = st.st_size, st.st_mtime
    if not path.is_file():
        out.update(state="unreadable", detail="This path is not a file.")
        return out
    if st.st_size == 0:
        out.update(state="empty", detail="The file is 0 bytes: it has never been filled (or was emptied).")
        return out
    try:
        con = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=2)
    except (sqlite3.Error, OSError, ValueError) as e:
        out.update(state="unreadable", detail="Cannot open it: %s" % e)
        return out
    try:
        cols = [r[1] for r in con.execute("PRAGMA table_info(jobs)")]
        if not cols:
            out.update(state="no_table", detail="It is a database but has no 'jobs' table.")
            return out
        out["columns"] = cols
        has = set(cols)
        parts = ["count(*)"]
        if "closing_date" in has:
            parts.append("coalesce(sum(CASE WHEN closing_date IS NULL OR trim(closing_date) IN ('', '%s') OR closing_date >= ? "
                         "THEN 1 ELSE 0 END), 0)" % UNK)
            args = [today]
        else:
            parts.append("count(*)")
            args = []
        for col in ("description", "closing_date", "apply_url"):
            parts.append("coalesce(sum(%s), 0)" % _missing(col) if col in has else "NULL")
        if "first_seen" in has:
            parts.append("max(first_seen)")
            parts.append("coalesce(sum(CASE WHEN first_seen IS NULL OR trim(first_seen) = '' THEN 1 ELSE 0 END), 0)")
        else:
            parts += ["NULL", "NULL"]
        row = con.execute("SELECT " + ", ".join(parts) + " FROM jobs", args).fetchone()
        out.update(state="ok", stored=row[0], open=row[1], missing_description=row[2], missing_closing=row[3],
                   missing_apply=row[4], newest_first_seen=(str(row[5])[:10] if row[5] else None),
                   null_first_seen=row[6] if "first_seen" in has else None)
        out["detail"] = "%d jobs stored." % row[0]
    except sqlite3.Error as e:
        text = str(e)
        if "locked" in text or "busy" in text:
            out.update(state="unreadable", detail="The database is busy right now (%s). Try again in a moment." % text)
        else:
            out.update(state="unreadable", detail="It could not be read: %s" % text)
    finally:
        con.close()
    return out


def read_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def last_full_run(folder):
    """{"date": "YYYY-MM-DD", "site_total": N} from last_full_run.json, or None. Odd values are dropped, not guessed."""
    data = read_json(Path(folder) / "last_full_run.json")
    if not data:
        return None
    d = data.get("date") if isinstance(data.get("date"), str) and len(data["date"]) >= 10 else None
    t = data.get("site_total")
    t = t if isinstance(t, int) and not isinstance(t, bool) and t >= 0 else None
    return {"date": d[:10] if d else None, "site_total": t} if (d or t is not None) else None


def log_tail(folder, max_lines=400, max_bytes=200000):
    """Last lines of last_scrape_from_finder.log (the finder's own log of its most recent run) + its mtime."""
    path = Path(folder) / LOG_NAME
    try:
        size = path.stat().st_size
        with open(path, "rb") as f:
            f.seek(max(0, size - max_bytes))
            raw = f.read()
        mtime = path.stat().st_mtime
    except OSError:
        return [], None
    lines = raw.decode("utf-8", "replace").splitlines()
    return lines[-max_lines:], mtime


def backups_info(folder):
    d = Path(folder) / "backups"
    try:
        files = sorted((p for p in d.iterdir() if p.is_file()), key=lambda p: p.stat().st_mtime)
    except OSError:
        return {"count": 0, "latest": None, "latest_name": None}
    if not files:
        return {"count": 0, "latest": None, "latest_name": None}
    return {"count": len(files), "latest": files[-1].stat().st_mtime, "latest_name": files[-1].name}


ERROR_WORDS = ("error", "traceback", "exception", "failed", "blocked", "could not", "cannot", "refused", "timed out", "timeout", "denied", "403", "429")


def last_error_line(lines):
    """The most recent log line that looks like an error (None if there is none)."""
    for line in reversed(lines):
        low = line.lower()
        if line.strip() and any(w in low for w in ERROR_WORDS) and "0 failed" not in low and "failed: 0" not in low:
            return line.strip()[:300]
    return None
