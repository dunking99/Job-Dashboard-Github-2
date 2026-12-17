"""Everything that is saved: your shortlist, application tracking, and Mission Control's own state.

Writes happen ONLY to:
  * shortlist.sqlite  (table shortlist)             - section 4.3
  * apply/desk.sqlite (tables track and events)     - section 4.4
  * mission_control/mc.sqlite                       - our own data (saved searches, dismissed jobs, last visit)
Before the first write of each day to shortlist.sqlite / desk.sqlite the file is copied into
mission_control/backups/ (the last 7 copies of each are kept).
"""
import datetime as dt
import json
import os
import sqlite3
import threading

from config import STATUSES, Config, ro_connect

SHORTLIST_SQL = ("CREATE TABLE IF NOT EXISTS shortlist(site TEXT NOT NULL, job_id TEXT NOT NULL, title TEXT, "
                 "company TEXT, location TEXT, salary TEXT, closing_date TEXT, job_url TEXT, sector TEXT, "
                 "saved_at TEXT, note TEXT DEFAULT '', PRIMARY KEY(site, job_id))")
TRACK_SQL = "CREATE TABLE IF NOT EXISTS track(key TEXT PRIMARY KEY, status TEXT, applied_at TEXT, updated_at TEXT, notes TEXT)"
EVENTS_SQL = "CREATE TABLE IF NOT EXISTS events(at TEXT, key TEXT, what TEXT)"
KEEP_BACKUPS = 7


class UserError(Exception):
    pass


class McState:
    """Mission Control's own small database."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.lock = threading.Lock()
        con = self.con()
        con.executescript("""
        CREATE TABLE IF NOT EXISTS state(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE IF NOT EXISTS dismissed(src TEXT, job_id TEXT, at TEXT, PRIMARY KEY(src, job_id));
        CREATE TABLE IF NOT EXISTS saved_search(id INTEGER PRIMARY KEY, name TEXT, params TEXT, created TEXT);
        """)
        con.close()

    def con(self):
        c = sqlite3.connect(str(self.cfg.mc_path), timeout=10, check_same_thread=False)
        return c

    def get(self, k, default=None):
        c = self.con()
        try:
            r = c.execute("SELECT v FROM state WHERE k=?", (k,)).fetchone()
            return r[0] if r else default
        finally:
            c.close()

    def set(self, k, v):
        with self.lock:
            c = self.con()
            try:
                c.execute("INSERT OR REPLACE INTO state VALUES(?,?)", (k, v))
                c.commit()
            finally:
                c.close()

    # "new since my last visit"
    def baseline(self):
        b = self.get("baseline")
        if b is None:
            b = (self.cfg.now() - dt.timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S")
            self.set("baseline", b)
        return b

    def visit(self):
        """Called when the home page loads. After 8+ hours away, 'since last visit' moves forward."""
        now = self.cfg.now()
        b = self.baseline()
        last = self.get("last_open")
        if last:
            try:
                if now - dt.datetime.strptime(last, "%Y-%m-%d %H:%M:%S") > dt.timedelta(hours=8):
                    b = last
                    self.set("baseline", b)
            except ValueError:
                pass
        self.set("last_open", self.cfg.now_str())
        return b

    def mark_seen(self):
        self.set("baseline", self.cfg.now_str())

    # dismissed jobs ("not interested")
    def dismissed(self):
        c = self.con()
        try:
            return {(r[0], r[1]) for r in c.execute("SELECT src, job_id FROM dismissed")}
        finally:
            c.close()

    def dismiss(self, src, job_id, undo=False):
        with self.lock:
            c = self.con()
            try:
                if undo:
                    c.execute("DELETE FROM dismissed WHERE src=? AND job_id=?", (src, job_id))
                else:
                    c.execute("INSERT OR REPLACE INTO dismissed VALUES(?,?,?)", (src, job_id, self.cfg.now_str()))
                c.commit()
            finally:
                c.close()

    # saved searches
    def searches(self):
        c = self.con()
        try:
            return [dict(id=r[0], name=r[1], params=json.loads(r[2] or "{}"), created=r[3])
                    for r in c.execute("SELECT id,name,params,created FROM saved_search ORDER BY id")]
        finally:
            c.close()

    def add_search(self, name, params):
        name = (name or "").strip()[:60]
        if not name:
            raise UserError("Give the search a name.")
        if len(self.searches()) >= 30:
            raise UserError("That is a lot of saved searches - delete one first.")
        with self.lock:
            c = self.con()
            try:
                cur = c.execute("INSERT INTO saved_search(name,params,created) VALUES(?,?,?)",
                                (name, json.dumps(params), self.cfg.now_str()))
                c.commit()
                return cur.lastrowid
            finally:
                c.close()

    def delete_search(self, sid):
        with self.lock:
            c = self.con()
            try:
                c.execute("DELETE FROM saved_search WHERE id=?", (int(sid),))
                c.commit()
            finally:
                c.close()


class UserData:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.wlock = threading.Lock()
        self._cache = None
        self._cache_sig = None

    # ------------------------------------------------------------------ reading
    def _sig(self):
        out = []
        for p in (self.cfg.shortlist_path, self.cfg.desk_path):
            for suf in ("", "-wal"):
                try:
                    st = os.stat(str(p) + suf)
                    out.append((st.st_size, st.st_mtime_ns))
                except OSError:
                    out.append(None)
        return tuple(out)

    def invalidate(self):
        self._cache = None

    def state(self):
        """{'saved': {(src, job_id): row}, 'track': {(src, job_id): row}, 'unmapped': [...]}"""
        sig = self._sig()
        if self._cache is not None and sig == self._cache_sig:
            return self._cache
        saved, track, unmapped = {}, {}, []
        if self.cfg.shortlist_path.is_file():
            try:
                c = ro_connect(self.cfg.shortlist_path, 3)
                c.row_factory = sqlite3.Row
                for r in c.execute("SELECT * FROM shortlist"):
                    d = dict(r)
                    d["src"] = self.cfg.key_of_label(d.get("site"))
                    if d["src"]:
                        saved[(d["src"], d["job_id"])] = d
                    else:
                        unmapped.append(d)
                c.close()
            except sqlite3.Error:
                pass
        if self.cfg.desk_path.is_file():
            try:
                c = ro_connect(self.cfg.desk_path, 3)
                c.row_factory = sqlite3.Row
                for r in c.execute("SELECT * FROM track"):
                    d = dict(r)
                    src, sep, jid = str(d["key"]).partition(":")
                    if sep:
                        d["src"], d["job_id"] = src, jid
                        d["status"] = d.get("status") or ""
                        track[(src, jid)] = d
                c.close()
            except sqlite3.Error:
                pass
        self._cache = dict(saved=saved, track=track, unmapped=unmapped)
        self._cache_sig = sig
        return self._cache

    def events(self, src, job_id, limit=30):
        if not self.cfg.desk_path.is_file():
            return []
        try:
            c = ro_connect(self.cfg.desk_path, 3)
            try:
                return [dict(at=r[0], what=r[1]) for r in c.execute(
                    "SELECT at, what FROM events WHERE key=? ORDER BY at DESC LIMIT ?", ("%s:%s" % (src, job_id), limit))]
            finally:
                c.close()
        except sqlite3.Error:
            return []

    # ------------------------------------------------------------------ backups
    def backup_once(self, kind, path):
        """Copy a database into backups/ the first time we write to it on a given day."""
        if not path.is_file():
            return None
        self.cfg.backups.mkdir(parents=True, exist_ok=True)
        dst = self.cfg.backups / ("%s-%s.sqlite" % (kind, self.cfg.today()))
        if dst.exists():
            return dst
        src = ro_connect(path, 10)
        tmp = str(dst) + ".partial"
        try:
            out = sqlite3.connect(tmp)
            try:
                src.backup(out)
            finally:
                out.close()
            os.replace(tmp, dst)
        finally:
            src.close()
            if os.path.exists(tmp):
                os.remove(tmp)
        olds = sorted(p for p in self.cfg.backups.glob(kind + "-*.sqlite"))
        for p in olds[:-KEEP_BACKUPS]:
            try:
                p.unlink()
            except OSError:
                pass
        return dst

    def _rw(self, path):
        c = sqlite3.connect(str(path), timeout=15, check_same_thread=False)
        c.isolation_level = None
        c.execute("PRAGMA busy_timeout=15000")
        return c

    # ------------------------------------------------------------------ shortlist writes
    def save_job(self, src, job_id, d, note=None):
        """Save to the shortlist. Re-saving refreshes the copied details but keeps saved_at and note."""
        label = self.cfg.label_of(src)
        with self.wlock:
            self.backup_once("shortlist", self.cfg.shortlist_path)
            c = self._rw(self.cfg.shortlist_path)
            try:
                c.execute(SHORTLIST_SQL)
                c.execute("BEGIN IMMEDIATE")
                row = c.execute("SELECT saved_at, note FROM shortlist WHERE site=? AND job_id=?", (label, job_id)).fetchone()
                vals = (d.get("title"), d.get("company"), d.get("location"), d.get("salary"),
                        d.get("closing_date"), d.get("job_url"), d.get("sector"))
                if row:
                    c.execute("UPDATE shortlist SET title=?, company=?, location=?, salary=?, closing_date=?, "
                              "job_url=?, sector=? WHERE site=? AND job_id=?", vals + (label, job_id))
                    if note is not None and not (row[1] or ""):
                        c.execute("UPDATE shortlist SET note=? WHERE site=? AND job_id=?", (note, label, job_id))
                else:
                    c.execute("INSERT INTO shortlist(site,job_id,title,company,location,salary,closing_date,job_url,"
                              "sector,saved_at,note) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                              (label, job_id) + vals + (self.cfg.now().strftime("%Y-%m-%d %H:%M"), note or ""))
                c.execute("COMMIT")
            except BaseException:
                try:
                    c.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                c.close()
        self.invalidate()

    def unsave_job(self, src, job_id):
        label = self.cfg.label_of(src)
        if not self.cfg.shortlist_path.is_file():
            return
        with self.wlock:
            self.backup_once("shortlist", self.cfg.shortlist_path)
            c = self._rw(self.cfg.shortlist_path)
            try:
                c.execute("DELETE FROM shortlist WHERE site=? AND job_id=?", (label, job_id))
            finally:
                c.close()
        self.invalidate()

    def set_note(self, src, job_id, note, details=None):
        """Edit the shortlist note. A note on an unsaved job saves it first."""
        if (src, job_id) not in self.state()["saved"]:
            self.save_job(src, job_id, details or {}, note=note)
        label = self.cfg.label_of(src)
        with self.wlock:
            self.backup_once("shortlist", self.cfg.shortlist_path)
            c = self._rw(self.cfg.shortlist_path)
            try:
                c.execute("UPDATE shortlist SET note=? WHERE site=? AND job_id=?", (note[:5000], label, job_id))
            finally:
                c.close()
        self.invalidate()

    # ------------------------------------------------------------------ desk writes
    def set_application(self, src, job_id, status=None, notes=None):
        if status is not None and status not in STATUSES:
            raise UserError("Unknown status: %r" % status)
        if not self.cfg.desk_path.parent.is_dir():
            raise UserError("The application desk folder (apply/) was not found.")
        key = "%s:%s" % (src, job_id)
        with self.wlock:
            self.backup_once("desk", self.cfg.desk_path)
            c = self._rw(self.cfg.desk_path)
            try:
                c.execute(TRACK_SQL)
                c.execute(EVENTS_SQL)
                c.execute("BEGIN IMMEDIATE")
                row = c.execute("SELECT status, applied_at, notes FROM track WHERE key=?", (key,)).fetchone()
                now = self.cfg.now().strftime("%Y-%m-%dT%H:%M:%S")
                old_status = (row[0] or "") if row else None
                old_notes = (row[2] or "") if row else ""
                new_status = old_status if status is None else status
                new_notes = old_notes if notes is None else notes[:5000]
                applied_at = row[1] if row else None
                if new_status == "applied" and not applied_at:
                    applied_at = now
                if row:
                    c.execute("UPDATE track SET status=?, applied_at=?, updated_at=?, notes=? WHERE key=?",
                              (new_status or "", applied_at, now, new_notes, key))
                else:
                    c.execute("INSERT INTO track(key,status,applied_at,updated_at,notes) VALUES(?,?,?,?,?)",
                              (key, new_status or "", applied_at, now, new_notes))
                if status is not None and (status or "") != (old_status or ""):
                    c.execute("INSERT INTO events(at,key,what) VALUES(?,?,?)", (now, key, "status " + (status or "new")))
                if notes is not None and new_notes != old_notes:
                    c.execute("INSERT INTO events(at,key,what) VALUES(?,?,?)", (now, key, "notes updated"))
                c.execute("COMMIT")
            except BaseException:
                try:
                    c.execute("ROLLBACK")
                except sqlite3.Error:
                    pass
                raise
            finally:
                c.close()
        self.invalidate()
