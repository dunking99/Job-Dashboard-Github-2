"""Jobs In's own small sqlite file: run history, per-site settings, count snapshots, queue settings.

It never touches a job database. It also never deletes a row: queued runs that are called off are marked
'cancelled', and history only grows.
"""
import json
import sqlite3
import threading
from pathlib import Path

ACTIVE = ("running", "waiting_me", "stopping")          # something is going on at the finder
OPEN_STATES = ("queued",) + ACTIVE                       # not finished yet
SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
  id INTEGER PRIMARY KEY AUTOINCREMENT, site TEXT NOT NULL, status TEXT NOT NULL, trigger TEXT NOT NULL DEFAULT 'manual',
  queued_at REAL, start_requested REAL, started_at REAL, ended_at REAL, options TEXT NOT NULL DEFAULT '{}',
  new INTEGER NOT NULL DEFAULT 0, refreshed INTEGER NOT NULL DEFAULT 0, progress TEXT NOT NULL DEFAULT '', step TEXT NOT NULL DEFAULT '',
  result TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT '', log TEXT NOT NULL DEFAULT '', log_total INTEGER NOT NULL DEFAULT 0,
  finder_started REAL, confirmed INTEGER NOT NULL DEFAULT 0, resume_of INTEGER, site_total INTEGER,
  stored_before INTEGER, stored_after INTEGER, paused_by_all INTEGER NOT NULL DEFAULT 0, stop_requested INTEGER NOT NULL DEFAULT 0,
  note TEXT NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS ix_runs_site ON runs(site, id);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS site_settings(site TEXT PRIMARY KEY, on_hold INTEGER NOT NULL DEFAULT 0, every_days REAL);
CREATE TABLE IF NOT EXISTS snapshots(id INTEGER PRIMARY KEY AUTOINCREMENT, site TEXT NOT NULL, ts REAL NOT NULL, stored INTEGER, open INTEGER);
CREATE INDEX IF NOT EXISTS ix_snap_site ON snapshots(site, ts);
"""
RUN_COLS = ("id", "site", "status", "trigger", "queued_at", "start_requested", "started_at", "ended_at", "options", "new", "refreshed",
            "progress", "step", "result", "error", "log", "log_total", "finder_started", "confirmed", "resume_of", "site_total",
            "stored_before", "stored_after", "paused_by_all", "stop_requested", "note")


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.con = sqlite3.connect(str(self.path), check_same_thread=False, timeout=10)
        self.con.row_factory = sqlite3.Row
        with self.lock:
            self.con.executescript(SCHEMA)
            self.con.commit()

    # ---- helpers
    def _run(self, row):
        if row is None:
            return None
        d = {k: row[k] for k in row.keys()}
        try:
            d["options"] = json.loads(d["options"] or "{}")
        except ValueError:
            d["options"] = {}
        return d

    def _exec(self, sql, args=()):
        with self.lock:
            cur = self.con.execute(sql, args)
            self.con.commit()
            return cur

    def _all(self, sql, args=()):
        with self.lock:
            return self.con.execute(sql, args).fetchall()

    # ---- settings
    def get(self, key, default=None):
        rows = self._all("SELECT value FROM settings WHERE key=?", (key,))
        return rows[0][0] if rows else default

    def put(self, key, value):
        self._exec("INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, str(value)))

    def site_settings(self, site, default_days):
        rows = self._all("SELECT on_hold, every_days FROM site_settings WHERE site=?", (site,))
        if not rows:
            return {"on_hold": False, "every_days": default_days}
        return {"on_hold": bool(rows[0][0]), "every_days": rows[0][1] if rows[0][1] else default_days}

    def set_site_settings(self, site, on_hold=None, every_days=None):
        cur = self._all("SELECT on_hold, every_days FROM site_settings WHERE site=?", (site,))
        old_hold, old_days = (cur[0][0], cur[0][1]) if cur else (0, None)
        hold = old_hold if on_hold is None else int(bool(on_hold))
        days = old_days if every_days is None else float(every_days)
        self._exec("INSERT INTO site_settings(site, on_hold, every_days) VALUES(?,?,?) "
                   "ON CONFLICT(site) DO UPDATE SET on_hold=excluded.on_hold, every_days=excluded.every_days", (site, hold, days))

    # ---- runs
    def add_run(self, site, status, trigger="manual", options=None, **extra):
        import time
        fields = {"site": site, "status": status, "trigger": trigger, "options": json.dumps(options or {}),
                  "queued_at": extra.pop("queued_at", time.time())}
        fields.update(extra)
        cols = ", ".join(fields)
        marks = ", ".join("?" for _ in fields)
        return self._exec("INSERT INTO runs(%s) VALUES(%s)" % (cols, marks), list(fields.values())).lastrowid

    def update_run(self, run_id, **fields):
        if not fields:
            return
        if "options" in fields and not isinstance(fields["options"], str):
            fields["options"] = json.dumps(fields["options"])
        sets = ", ".join("%s=?" % k for k in fields)
        self._exec("UPDATE runs SET %s WHERE id=?" % sets, list(fields.values()) + [run_id])

    def run(self, run_id):
        rows = self._all("SELECT * FROM runs WHERE id=?", (run_id,))
        return self._run(rows[0]) if rows else None

    def runs_with(self, statuses, site=None):
        marks = ",".join("?" for _ in statuses)
        sql = "SELECT * FROM runs WHERE status IN (%s)" % marks
        args = list(statuses)
        if site:
            sql += " AND site=?"
            args.append(site)
        return [self._run(r) for r in self._all(sql + " ORDER BY id", args)]

    def open_run(self, site):
        rows = self._all("SELECT * FROM runs WHERE site=? AND status IN (%s) ORDER BY id DESC LIMIT 1" % ",".join("?" for _ in OPEN_STATES),
                         (site,) + OPEN_STATES)
        return self._run(rows[0]) if rows else None

    def history(self, site, limit=30, with_log=False):
        cols = "*" if with_log else ", ".join(c for c in RUN_COLS if c != "log")
        rows = self._all("SELECT %s FROM runs WHERE site=? ORDER BY id DESC LIMIT ?" % cols, (site, limit))
        return [self._run(r) for r in rows]

    def last_with(self, site, statuses):
        rows = self._all("SELECT * FROM runs WHERE site=? AND status IN (%s) ORDER BY id DESC LIMIT 1" % ",".join("?" for _ in statuses),
                         (site,) + tuple(statuses))
        return self._run(rows[0]) if rows else None

    def latest(self, site):
        rows = self._all("SELECT * FROM runs WHERE site=? ORDER BY id DESC LIMIT 1", (site,))
        return self._run(rows[0]) if rows else None

    def resumed(self, run_id):
        return bool(self._all("SELECT 1 FROM runs WHERE resume_of=? LIMIT 1", (run_id,)))

    # ---- counts over time (to notice a drop)
    def note_counts(self, site, ts, stored, open_):
        rows = self._all("SELECT stored, open FROM snapshots WHERE site=? ORDER BY id DESC LIMIT 1", (site,))
        if rows and rows[0][0] == stored and rows[0][1] == open_:
            return
        self._exec("INSERT INTO snapshots(site, ts, stored, open) VALUES(?,?,?,?)", (site, ts, stored, open_))

    def peak_since(self, site, since_ts):
        """Highest stored and open count remembered since since_ts, with the time each was seen."""
        out = {}
        for col in ("stored", "open"):
            rows = self._all("SELECT %s, ts FROM snapshots WHERE site=? AND ts>=? AND %s IS NOT NULL ORDER BY %s DESC, ts ASC LIMIT 1"
                             % (col, col, col), (site, since_ts))
            out[col] = (rows[0][0], rows[0][1]) if rows else None
        return out
