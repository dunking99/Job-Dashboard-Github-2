"""Builds and refreshes Mission Control's own search index (index.sqlite).

* Reads each job database strictly read-only, in a stream (5,000 rows at a time).
* Never copies raw_record. Keeps only short fields plus the first few hundred characters of
  the description (for keyword search).  The full description is always read live.
* A source is re-read only when its database file (or its -wal) changed.
* Scores / open-closed / ratings are "overlays": copied in as small columns, refreshed when
  their own files change.
* The index can be deleted at any time; it is rebuilt automatically.
"""
import json
import sqlite3
import threading
import time
import traceback
from collections import Counter

from config import (DESC_CHARS, Config, clean, file_sig, file_size, norm_date, norm_dt,
                    ro_connect, strip_html)

SCHEMA_VERSION = "5"
BATCH = 5000
SOURCE_TIMEOUT = 15      # seconds to wait for a locked source database before giving up and retrying later


def has_fts5():
    try:
        c = sqlite3.connect(":memory:")
        c.execute("CREATE VIRTUAL TABLE t USING fts5(a)")
        c.close()
        return True
    except sqlite3.Error:
        return False


class Indexer:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.path = cfg.index_path
        self.lock = threading.Lock()
        self.wake = threading.Event()
        self.force_next = False
        self.stopping = False
        self.fts = has_fts5()
        self.version = 0
        self.status = dict(running=False, phase="", done=0, total=0, rows=0, first_build=False,
                           error=None, last_finished=None, last_seconds=None, fts=self.fts)
        self.init_schema()

    # ------------------------------------------------------------------ connections
    def rw(self):
        con = sqlite3.connect(str(self.path), uri=True, timeout=30, check_same_thread=False)
        con.isolation_level = None            # we manage transactions ourselves
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA synchronous=NORMAL")
        con.execute("PRAGMA cache_size=-100000")
        return con

    def init_schema(self):
        con = self.rw()
        try:
            cur = con.execute("SELECT name FROM sqlite_master WHERE name='meta'").fetchone()
            ver = None
            if cur:
                r = con.execute("SELECT v FROM meta WHERE k='schema'").fetchone()
                ver = r[0] if r else None
            want = "%s-%s" % (SCHEMA_VERSION, "fts" if self.fts else "nofts")
            if ver != want:
                for t in ("fts", "jdesc", "jobs", "src_meta", "meta", "rating"):
                    con.execute("DROP TABLE IF EXISTS %s" % t)
                con.executescript("""
                CREATE TABLE jobs(
                  id INTEGER PRIMARY KEY, src TEXT NOT NULL, job_id TEXT NOT NULL,
                  title TEXT, company TEXT, location TEXT, salary TEXT,
                  posted TEXT, closing TEXT, newat TEXT, rec TEXT,
                  score INTEGER, band TEXT, uk TEXT, sector TEXT, level TEXT, dup INTEGER, dupc INTEGER,
                  lc TEXT, ordc INTEGER DEFAULT 0, cs INTEGER DEFAULT 0, rate TEXT);
                CREATE UNIQUE INDEX ix_key ON jobs(src, job_id);
                CREATE INDEX ix_score ON jobs(score);
                CREATE INDEX ix_closing ON jobs(closing);
                CREATE INDEX ix_newat ON jobs(newat);
                CREATE INDEX ix_rec ON jobs(rec);
                CREATE TABLE jdesc(id INTEGER PRIMARY KEY, d TEXT);
                CREATE TABLE src_meta(key TEXT PRIMARY KEY, label TEXT, path TEXT, status TEXT, sig TEXT,
                                      n INTEGER, indexed_at TEXT, stats TEXT, error TEXT, error_at REAL);
                CREATE TABLE meta(k TEXT PRIMARY KEY, v TEXT);
                CREATE TABLE rating(src TEXT, job_id TEXT, label TEXT, rated_at TEXT, PRIMARY KEY(src, job_id));
                """)
                if self.fts:
                    con.execute("CREATE VIRTUAL TABLE fts USING fts5(title, company, location, d, "
                                "content='', tokenize='unicode61 remove_diacritics 2')")
                con.execute("INSERT INTO meta VALUES('schema', ?)", (want,))
        finally:
            con.close()

    def size_bytes(self):
        return sum(file_size(str(self.path) + s) for s in ("", "-wal", "-shm"))

    def get_meta(self, con, k, default=None):
        r = con.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
        return r[0] if r else default

    # ------------------------------------------------------------------ background loop
    def start_background(self):
        t = threading.Thread(target=self._loop, name="indexer", daemon=True)
        t.start()
        return t

    def _loop(self):
        while not self.stopping:
            try:
                force, self.force_next = self.force_next, False
                self.refresh(force=force)
            except Exception:
                self.status["error"] = traceback.format_exc(limit=3)
            self.wake.wait(30)
            self.wake.clear()

    def request_refresh(self, force=False):
        if force:
            self.force_next = True
        self.wake.set()

    # ------------------------------------------------------------------ overlays
    def overlay_sigs(self):
        cfg = self.cfg
        rt = "|".join(file_sig(f) for f in sorted(cfg.ratings_dir.glob("*.sqlite"))) if cfg.ratings_dir.is_dir() else "-"
        return {"sc": file_sig(cfg.scores_path), "lc": file_sig(cfg.lifecycle_path), "rt": rt}

    def _attach(self, con):
        att = set()
        for name, path, table in (("sc", self.cfg.scores_path, "scores"), ("lc", self.cfg.lifecycle_path, "status")):
            if not path.is_file():
                continue
            try:
                con.execute("ATTACH DATABASE ? AS %s" % name, (path.resolve().as_uri() + "?mode=ro",))
                if con.execute("SELECT 1 FROM %s.sqlite_master WHERE name=?" % name, (table,)).fetchone():
                    att.add(name)
            except sqlite3.Error as e:
                self.status["error"] = "could not read %s: %s" % (path.name, e)
        return att

    def _detach(self, con):
        for name in ("sc", "lc"):
            try:
                con.execute("DETACH DATABASE %s" % name)
            except sqlite3.Error:
                pass

    def enrich(self, con, key, att, which=("sc", "lc", "rt")):
        """Copy scores / tracker state / ratings onto the index rows of one source. Caller holds a transaction."""
        if "sc" in att and "sc" in which:
            if sqlite3.sqlite_version_info >= (3, 15, 0):
                con.execute(
                    "UPDATE jobs SET (score,band,uk,sector,level,dup,dupc)=("
                    "SELECT s.score,s.band,NULLIF(s.uk,''),NULLIF(s.sector,''),NULLIF(s.level,''),s.dup,s.dup_count "
                    "FROM sc.scores s WHERE s.site=jobs.src AND s.job_id=jobs.job_id) WHERE src=?", (key,))
            else:
                for col, expr in (("score", "s.score"), ("band", "s.band"), ("uk", "NULLIF(s.uk,'')"),
                                  ("sector", "NULLIF(s.sector,'')"), ("level", "NULLIF(s.level,'')"),
                                  ("dup", "s.dup"), ("dupc", "s.dup_count")):
                    con.execute("UPDATE jobs SET %s=(SELECT %s FROM sc.scores s WHERE s.site=jobs.src "
                                "AND s.job_id=jobs.job_id) WHERE src=?" % (col, expr), (key,))
        if "lc" in att and "lc" in which:
            label = self.cfg.label_of(key)
            con.execute("UPDATE jobs SET lc=(SELECT lower(l.status) FROM lc.status l WHERE l.site=? "
                        "AND l.job_id=jobs.job_id) WHERE src=?", (label, key))
        if "rt" in which:
            con.execute("UPDATE jobs SET rate=(SELECT r.label FROM rating r WHERE r.src=jobs.src "
                        "AND r.job_id=jobs.job_id) WHERE src=?", (key,))
        con.execute("UPDATE jobs SET cs=CASE WHEN ordc=1 OR lc='closed' THEN 1 ELSE 0 END WHERE src=?", (key,))

    def load_ratings(self, con):
        """Ratings files are read-only for us. Several files may exist; newest rating wins."""
        best = {}
        d = self.cfg.ratings_dir
        if d.is_dir():
            for f in sorted(d.glob("*.sqlite")):
                try:
                    rc = ro_connect(f, 3)
                    try:
                        for rid, label, at in rc.execute("SELECT id,label,rated_at FROM ratings"):
                            lab, sep, jid = str(rid).partition("|")
                            key = self.cfg.key_of_label(lab)
                            if not sep or not key or label not in ("love", "okay", "no"):
                                continue
                            if (key, jid) not in best or str(at) > best[(key, jid)][1]:
                                best[(key, jid)] = (label, str(at))
                    finally:
                        rc.close()
                except sqlite3.Error:
                    continue
        con.execute("DELETE FROM rating")
        con.executemany("INSERT INTO rating VALUES(?,?,?,?)", [(k, j, v[0], v[1]) for (k, j), v in best.items()])

    # ------------------------------------------------------------------ main refresh
    def refresh(self, force=False):
        if not self.lock.acquire(blocking=False):
            return False
        t0 = time.time()
        st = self.status
        con = None
        did_work = False
        try:
            con = self.rw()
            prev = {}
            for r in con.execute("SELECT key,status,sig,error_at,indexed_at FROM src_meta"):
                prev[r[0]] = dict(status=r[1], sig=r[2], error_at=r[3], indexed_at=r[4])
            built = self.get_meta(con, "built")
            sigs = self.overlay_sigs()
            changed = {k for k in sigs if self.get_meta(con, "sig_" + k) != sigs[k]}
            pending = []
            for s in self.cfg.sources:
                m = prev.get(s["key"])
                sig = file_sig(s["path"]) if s["path"].is_file() else "missing"
                if force or m is None or m["sig"] != sig:
                    if (not force and m and m["status"] == "error" and m["error_at"]
                            and time.time() - m["error_at"] < 300 and m["sig"] == sig):
                        continue
                    pending.append(s)
            if not pending and not changed:
                return False
            did_work = True
            st.update(running=True, phase="Starting", done=0, total=len(pending), rows=0,
                      first_build=built is None, error=None)
            att = self._attach(con)
            if "rt" in changed or built is None:
                con.execute("BEGIN IMMEDIATE")
                self.load_ratings(con)
                con.execute("COMMIT")
            done_keys = set()
            for s in pending:
                st["phase"] = "Indexing %s" % s["label"]
                try:
                    self.refresh_source(con, s, att, prev.get(s["key"]))
                    done_keys.add(s["key"])
                except Exception as e:
                    try:
                        con.execute("ROLLBACK")
                    except sqlite3.Error:
                        pass
                    msg = "%s: %s" % (type(e).__name__, e)
                    cur = con.execute("UPDATE src_meta SET status='error', error=?, error_at=? WHERE key=?",
                                      (msg, time.time(), s["key"]))
                    if cur.rowcount == 0:
                        con.execute("INSERT INTO src_meta(key,label,path,status,sig,n,error,error_at) VALUES(?,?,?,?,?,0,?,?)",
                                    (s["key"], s["label"], str(s["path"]), "error", "", msg, time.time()))
                st["done"] += 1
                self.version += 1
            # overlays that changed since the last run, for sources we did not just re-read
            if changed or built is None:
                st["phase"] = "Updating scores and open/closed data"
                con.execute("BEGIN IMMEDIATE")
                try:
                    which = tuple(changed) if built is not None else ("sc", "lc", "rt")
                    if "rt" in which:
                        self.load_ratings(con)
                    for r in con.execute("SELECT key FROM src_meta WHERE status='ok'").fetchall():
                        if r[0] not in done_keys or "rt" in which:
                            self.enrich(con, r[0], att, which)
                    con.execute("COMMIT")
                except Exception:
                    con.execute("ROLLBACK")
                    raise
                for k, v in sigs.items():
                    con.execute("INSERT OR REPLACE INTO meta VALUES(?,?)", ("sig_" + k, v))
            if built is None:
                con.execute("INSERT OR REPLACE INTO meta VALUES('built', ?)", (self.cfg.now_str(),))
            con.execute("INSERT OR REPLACE INTO meta VALUES('refreshed', ?)", (self.cfg.now_str(),))
            self._detach(con)
            try:
                con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            except sqlite3.Error:
                pass
            self.version += 1
            return True
        finally:
            if con is not None:
                con.close()
            st.update(running=False, phase="")
            if did_work:
                st.update(last_finished=time.time(), last_seconds=round(time.time() - t0, 1))
            self.lock.release()

    def refresh_source(self, con, s, att, prev):
        cfg = self.cfg
        key, path = s["key"], s["path"]
        now = cfg.now_str()
        if not path.is_file():
            con.execute("BEGIN IMMEDIATE")
            self._delete_rows(con, key)
            con.execute("INSERT OR REPLACE INTO src_meta(key,label,path,status,sig,n,indexed_at,stats,error) "
                        "VALUES(?,?,?,?,?,0,?,?,NULL)", (key, s["label"], str(path), "missing", "missing", now, "{}"))
            con.execute("COMMIT")
            return
        sig = file_sig(path)
        prev_indexed = bool(prev and prev["status"] == "ok")
        src = ro_connect(path, timeout=SOURCE_TIMEOUT)
        try:
            cols = [r[1] for r in src.execute("PRAGMA table_info(jobs)")]
            if "job_id" not in cols:
                raise RuntimeError("no jobs table")

            def col(name, expr=None):
                return (expr or '"%s"' % name) if name in cols else "NULL"

            sel = ", ".join([col("job_id"), col("source"), col("title"), col("company"), col("location"),
                             col("salary"), col("description", "substr(description,1,2000)"), col("posted_date"),
                             col("closing_date"), col("first_seen"), col("last_seen")])
            order = None
            ordc_rows = 0
            if src.execute("SELECT 1 FROM sqlite_master WHERE name='job_order' AND type='table'").fetchone():
                ordc_rows = src.execute("SELECT COUNT(*) FROM job_order").fetchone()[0]
                if ordc_rows:
                    order = {str(r[0]) for r in src.execute("SELECT job_id FROM job_order")}

            con.execute("BEGIN IMMEDIATE")
            old_newat = {}
            if prev_indexed:
                old_newat = dict(con.execute("SELECT job_id, newat FROM jobs WHERE src=?", (key,)).fetchall())
            self._delete_rows(con, key)
            next_id = (con.execute("SELECT COALESCE(MAX(id),0) FROM jobs").fetchone()[0] or 0) + 1

            known = dict.fromkeys(("title", "company", "location", "salary", "description",
                                   "posted", "closing", "first_seen", "last_seen"), 0)
            mx = {"first_seen": "", "last_seen": "", "posted": ""}
            svals = Counter()
            seen_ids = set()
            n = order_closed = 0
            jobs_b, desc_b, fts_b = [], [], []

            def flush():
                con.executemany("INSERT INTO jobs(id,src,job_id,title,company,location,salary,posted,closing,newat,rec,ordc)"
                                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", jobs_b)
                if desc_b:
                    con.executemany("INSERT INTO jdesc VALUES(?,?)", desc_b)
                if self.fts and fts_b:
                    con.executemany("INSERT INTO fts(rowid,title,company,location,d) VALUES(?,?,?,?,?)", fts_b)
                del jobs_b[:], desc_b[:], fts_b[:]

            cur = src.execute("SELECT %s FROM jobs" % sel)
            while True:
                rows = cur.fetchmany(BATCH)
                if not rows:
                    break
                for r in rows:
                    jid = str(r[0])
                    if jid in seen_ids:
                        continue
                    seen_ids.add(jid)
                    title, company, location, salary = clean(r[2]), clean(r[3]), clean(r[4]), clean(r[5])
                    d = ""
                    if clean(r[6]) is not None:
                        known["description"] += 1
                        if DESC_CHARS:
                            d = strip_html(r[6])[:DESC_CHARS]
                    posted, closing = norm_date(r[7]), norm_date(r[8])
                    fs_raw, ls_raw = clean(r[9]), clean(r[10])
                    fs = norm_dt(fs_raw)
                    if fs:
                        newat = fs
                    elif jid in old_newat:
                        newat = old_newat[jid]
                    else:
                        newat = now if prev_indexed else ""
                    rec = newat[:10] if newat else posted
                    ordc = 1 if (order is not None and jid not in order) else 0
                    order_closed += ordc
                    for k, v in (("title", title), ("company", company), ("location", location), ("salary", salary),
                                 ("posted", posted), ("closing", closing), ("first_seen", fs_raw), ("last_seen", ls_raw)):
                        if v:
                            known[k] += 1
                    if posted and posted > mx["posted"]:
                        mx["posted"] = posted
                    if fs_raw and fs_raw > mx["first_seen"]:
                        mx["first_seen"] = fs_raw
                    if ls_raw and ls_raw > mx["last_seen"]:
                        mx["last_seen"] = ls_raw
                    if len(svals) < 20 and r[1] is not None:
                        svals[str(r[1])] += 1
                    elif r[1] is not None and str(r[1]) in svals:
                        svals[str(r[1])] += 1
                    jobs_b.append((next_id, key, jid, title, company, location, salary, posted, closing, newat, rec, ordc))
                    if d:
                        desc_b.append((next_id, d))
                    if self.fts:
                        fts_b.append((next_id, title or "", company or "", location or "", d))
                    next_id += 1
                    n += 1
                flush()
                self.status["rows"] += len(rows)
            self.enrich(con, key, att)
            stats = dict(
                n=n, cols=len(cols), has_first_seen="first_seen" in cols, has_last_seen="last_seen" in cols,
                fields={k: (round(100.0 * v / n, 1) if n else 0.0) for k, v in known.items()},
                newest_first_seen=mx["first_seen"] or None, newest_last_seen=mx["last_seen"] or None,
                newest_posted=mx["posted"] or None, order_rows=ordc_rows, order_closed=order_closed,
                source_values=list(svals.keys()), db_bytes=file_size(path))
            con.execute("INSERT OR REPLACE INTO src_meta(key,label,path,status,sig,n,indexed_at,stats,error,error_at) "
                        "VALUES(?,?,?,?,?,?,?,?,NULL,NULL)",
                        (key, s["label"], str(path), "ok", sig, n, now, json.dumps(stats)))
            con.execute("COMMIT")
        except BaseException:
            try:
                con.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            src.close()
        try:
            con.execute("PRAGMA wal_checkpoint(PASSIVE)")
        except sqlite3.Error:
            pass

    def _delete_rows(self, con, key):
        """Remove one source's rows from jobs, jdesc and the search index. Caller holds a transaction."""
        if self.fts:
            cur = con.execute("SELECT j.id, COALESCE(j.title,''), COALESCE(j.company,''), COALESCE(j.location,''), "
                              "COALESCE(d.d,'') FROM jobs j LEFT JOIN jdesc d ON d.id=j.id WHERE j.src=?", (key,))
            while True:
                rows = cur.fetchmany(BATCH)
                if not rows:
                    break
                con.executemany("INSERT INTO fts(fts,rowid,title,company,location,d) VALUES('delete',?,?,?,?,?)", rows)
        con.execute("DELETE FROM jdesc WHERE id IN (SELECT id FROM jobs WHERE src=?)", (key,))
        con.execute("DELETE FROM jobs WHERE src=?", (key,))
