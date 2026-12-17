"""All the questions the web pages ask: search, home, job view, applications, health, ...

Search runs against Mission Control's own index (fast). The job view reads the source database
live (full description, links) and the tool databases live (reasons, tracker row).
"""
import datetime as dt
import json
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote, urlencode

from config import (DONE_STATUSES, MAX_DISK_MB, Config, clean, days_between, file_mtime, file_size, file_sig,
                    html_to_text, ro_connect, safe_url)
from indexer import Indexer
from userdata import McState, UserData

GOOD = ("Strong", "Possible")
SORTS = {
    "best": "j.score DESC, j.id DESC",
    "newest": "j.rec DESC, j.id DESC",
    "closing": "j.closing IS NULL, j.closing ASC, j.score DESC",
    "company": "lower(COALESCE(j.company,'~')), j.title",
    "title": "lower(COALESCE(j.title,'~')), j.id",
}


class QueryError(Exception):
    pass


class Pool:
    """A few reusable read-only connections to the index."""

    def __init__(self, path):
        self.path = path
        self.free = []
        self.lock = threading.Lock()

    @contextmanager
    def get(self):
        with self.lock:
            con = self.free.pop() if self.free else None
        if con is None:
            con = sqlite3.connect(Path(self.path).resolve().as_uri() + "?mode=ro", uri=True, timeout=15,
                                  check_same_thread=False)
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA cache_size=-64000")
        try:
            yield con
        finally:
            with self.lock:
                if len(self.free) < 8:
                    self.free.append(con)
                    con = None
            if con is not None:
                con.close()


def pl(p, name):
    v = p.get(name)
    if v is None:
        return []
    if isinstance(v, (str, int)):
        v = [v]
    return [str(x) for x in v if str(x) != ""]


def pv(p, name, default=""):
    v = pl(p, name)
    return v[0] if v else default


def ids_for(con, pairs):
    out = set()
    for s, j in pairs:
        r = con.execute("SELECT id FROM jobs WHERE src=? AND job_id=?", (s, j)).fetchone()
        if r:
            out.add(r[0])
    return out


def id_list(ids):
    return ",".join(str(int(i)) for i in ids) or "NULL"


_TOK = re.compile(r'(-?)"([^"]*)"|(\S+)')
_WORD = re.compile(r"[^\W_]+")


def parse_terms(q):
    """'grad* "policy lab" -senior a OR b' -> [(text, negated, quoted)] and OR markers (None)."""
    terms = []
    for m in _TOK.finditer(q or ""):
        if m.group(3) is not None:
            raw, neg, quoted = m.group(3), False, False
            if raw == "OR":
                if terms and terms[-1] is not None:
                    terms.append(None)
                continue
            if raw.startswith("-") and len(raw) > 1:
                neg, raw = True, raw[1:]
        else:
            raw, neg, quoted = m.group(2), m.group(1) == "-", True
        words = [w[:40] for w in _WORD.findall(raw)]
        if words:
            terms.append((" ".join(words), neg, quoted))
        if len([t for t in terms if t]) >= 10:
            break
    while terms and terms[-1] is None:
        terms.pop()
    return terms


def fts_match(terms, with_desc):
    pos, neg = [], []
    for t in terms:
        if t is None:
            pos.append("OR")
            continue
        text, isneg, quoted = t
        expr = '"%s"' % text if (quoted or " " in text) else '"%s"*' % text
        (neg if isneg else pos).append(expr)
    if not [x for x in pos if x != "OR"]:
        return None
    body = "(%s)" % " ".join(pos)
    if neg:
        body = "(%s NOT (%s))" % (body, " OR ".join(neg))
    if not with_desc:
        body = "{title company location} : %s" % body
    return body


def like_esc(s):
    return "%" + s.lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


class Queries:
    def __init__(self, cfg: Config, idx: Indexer, ud: UserData, mc: McState):
        self.cfg, self.idx, self.ud, self.mc = cfg, idx, ud, mc
        self.pool = Pool(cfg.index_path)
        self.features = None          # set by the app (plug-ins and tools)
        self._cache = {}
        self._clock = threading.Lock()

    # ------------------------------------------------------------------ small helpers
    def cached(self, name, ttl, fn):
        k = (name, self.idx.version, self.cfg.today())
        with self._clock:
            hit = self._cache.get(name)
            if hit and hit[0] == k and time.time() - hit[1] < ttl:
                return hit[2]
        val = fn()
        with self._clock:
            self._cache[name] = (k, time.time(), val)
        return val

    def closed_sql(self, today):
        return "(j.cs=1 OR (j.closing IS NOT NULL AND j.closing < ?))", [today]

    @staticmethod
    def closed_info(r, today):
        if r["ordc"]:
            return True, "no longer on the site's latest list"
        if r["lc"] == "closed":
            return True, "the open/closed tracker says closed"
        if r["closing"] and r["closing"] < today:
            return True, "closing date has passed (%s)" % r["closing"]
        return False, ""

    def label(self, src):
        return self.cfg.label_of(src)

    def row_out(self, r, us, dis, baseline, today):
        key = (r["src"], r["job_id"])
        closed, reason = self.closed_info(r, today)
        tr = us["track"].get(key)
        return dict(
            src=r["src"], source=self.label(r["src"]), job_id=r["job_id"], title=r["title"], company=r["company"],
            location=r["location"], salary=r["salary"], posted=r["posted"], closing=r["closing"],
            days_left=days_between(today, r["closing"]) if r["closing"] else None,
            score=r["score"], band=r["band"], uk=r["uk"], sector=r["sector"], level=r["level"],
            dup=bool(r["dup"]), dupc=r["dupc"] or 0, lc=r["lc"], closed=closed, closed_reason=reason,
            rate=r["rate"], saved=key in us["saved"], app=(tr["status"] if tr else None),
            dismissed=key in dis, is_new=bool(r["newat"] and r["newat"] > baseline))

    def rows_out(self, rows, today=None):
        today = today or self.cfg.today()
        us, dis, base = self.ud.state(), self.mc.dismissed(), self.mc.baseline()
        return [self.row_out(r, us, dis, base, today) for r in rows]

    # ------------------------------------------------------------------ filters
    def keyword_cond(self, q, with_desc):
        terms = parse_terms(q)
        if not [t for t in terms if t]:
            return None, []
        if self.idx.fts:
            m = fts_match(terms, with_desc)
            if not m:
                return None, []
            return "j.id IN (SELECT rowid FROM fts WHERE fts MATCH ?)", [m]
        conds, args, cur = [], [], []
        groups = [[]]
        for t in terms:
            if t is None:
                groups.append([])
            else:
                groups[-1].append(t)
        ors = []
        for g in groups:
            parts = []
            for text, neg, _ in g:
                like = like_esc(text)
                one = ("(lower(COALESCE(j.title,'')) LIKE ? ESCAPE '\\' OR lower(COALESCE(j.company,'')) LIKE ? ESCAPE '\\' "
                       "OR lower(COALESCE(j.location,'')) LIKE ? ESCAPE '\\'")
                a = [like, like, like]
                if with_desc:
                    one += " OR j.id IN (SELECT id FROM jdesc WHERE lower(d) LIKE ? ESCAPE '\\')"
                    a.append(like)
                one += ")"
                parts.append(("NOT " if neg else "") + one)
                args.extend(a)
            if parts:
                ors.append("(" + " AND ".join(parts) + ")")
        return "(" + " OR ".join(ors) + ")", args

    @staticmethod
    def multi(col, vals):
        real = [v for v in vals if v != "(none)"]
        parts, args = [], []
        if real:
            parts.append("%s IN (%s)" % (col, ",".join("?" * len(real))))
            args += real
        if "(none)" in vals:
            parts.append("%s IS NULL" % col)
        return "(" + " OR ".join(parts) + ")", args

    def where(self, con, p, extra=None):
        today = self.cfg.today()
        w, a = [], []
        q = pv(p, "q").strip()
        if q:
            c, args = self.keyword_cond(q, bool(pv(p, "desc")))
            if c:
                w.append(c)
                a += args
        srcs = pl(p, "src")
        if srcs:
            w.append("j.src IN (%s)" % ",".join("?" * len(srcs)))
            a += srcs
        bands = pl(p, "band")
        if bands:
            parts = []
            real = [b for b in bands if b != "unscored"]
            if real:
                parts.append("j.band IN (%s)" % ",".join("?" * len(real)))
                a += real
            if "unscored" in bands:
                parts.append("j.score IS NULL")
            w.append("(" + " OR ".join(parts) + ")")
        for name, col in (("level", "j.level"), ("sector", "j.sector"), ("uk", "j.uk")):
            vals = pl(p, name)
            if vals:
                c, args = self.multi(col, vals)
                w.append(c)
                a += args
        state = pv(p, "state", "live")
        cs, ca = self.closed_sql(today)
        if state == "live":
            w.append("NOT " + cs)
            a += ca
        elif state == "closed":
            w.append(cs)
            a += ca
        elif state.startswith("lc:"):
            w.append("j.lc=?")
            a.append(state[3:])
        closing = pv(p, "closing")
        if closing in ("7", "14", "30"):
            end = (dt.date.fromisoformat(today) + dt.timedelta(days=int(closing))).isoformat()
            w.append("j.closing >= ? AND j.closing <= ?")
            a += [today, end]
        elif closing == "none":
            w.append("j.closing IS NULL")
        elif closing == "any":
            w.append("j.closing IS NOT NULL")
        us = self.ud.state()
        saved = pv(p, "saved")
        if saved in ("yes", "no"):
            ids = ids_for(con, us["saved"].keys())
            w.append("j.id %s IN (%s)" % ("" if saved == "yes" else "NOT", id_list(ids)))
        app = pv(p, "app")
        if app:
            if app == "tracked":
                keys = [k for k, v in us["track"].items() if v["status"]]
                ids = ids_for(con, keys)
                w.append("j.id IN (%s)" % id_list(ids))
            elif app == "untracked":
                keys = [k for k, v in us["track"].items() if v["status"]]
                w.append("j.id NOT IN (%s)" % id_list(ids_for(con, keys)))
            else:
                keys = [k for k, v in us["track"].items() if v["status"] == app]
                w.append("j.id IN (%s)" % id_list(ids_for(con, keys)))
        rating = pv(p, "rating")
        if rating == "unrated":
            w.append("j.rate IS NULL")
        elif rating in ("love", "okay", "no"):
            w.append("j.rate=?")
            a.append(rating)
        if not pv(p, "dups"):
            w.append("COALESCE(j.dup,0)=0")
        if pv(p, "new"):
            w.append("j.newat > ?")
            a.append(self.mc.baseline())
        if pv(p, "company"):
            w.append("lower(j.company)=?")
            a.append(pv(p, "company").lower())
        if pv(p, "min_score"):
            try:
                w.append("j.score >= ?")
                a.append(int(pv(p, "min_score")))
            except ValueError:
                pass
        for sql, args in (extra or []):
            w.append(sql)
            a += args
        return (" AND ".join(w) or "1"), a

    # ------------------------------------------------------------------ search
    def search(self, p):
        t0 = time.time()
        try:
            page = max(1, int(pv(p, "page", "1")))
            per = min(100, max(5, int(pv(p, "per", "30"))))
        except ValueError:
            page, per = 1, 30
        order = SORTS.get(pv(p, "sort", "best"), SORTS["best"])
        with self.pool.get() as con:
            w, a = self.where(con, p)
            try:
                total = con.execute("SELECT COUNT(*) FROM jobs j WHERE " + w, a).fetchone()[0]
                rows = con.execute("SELECT j.* FROM jobs j WHERE %s ORDER BY %s LIMIT ? OFFSET ?" % (w, order),
                                   a + [per, (page - 1) * per]).fetchall()
            except sqlite3.OperationalError as e:
                raise QueryError("That search could not be understood (%s)." % e)
        return dict(total=total, page=page, per=per, pages=max(1, -(-total // per)),
                    rows=self.rows_out(rows), ms=int((time.time() - t0) * 1000))

    def count(self, p):
        with self.pool.get() as con:
            w, a = self.where(con, p)
            return con.execute("SELECT COUNT(*) FROM jobs j WHERE " + w, a).fetchone()[0]

    def facets(self):
        def build():
            with self.pool.get() as con:
                def grp(col, lim):
                    return [dict(value=r[0], n=r[1]) for r in con.execute(
                        "SELECT %s, COUNT(*) FROM jobs WHERE %s IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT %d" % (col, col, lim))]
                bands = {r[0]: r[1] for r in con.execute("SELECT COALESCE(band,'unscored'), COUNT(*) FROM jobs GROUP BY 1")}
                return dict(level=grp("level", 40), sector=grp("sector", 60), uk=grp("uk", 10), bands=bands)
        return self.cached("facets", 120, build)

    # ------------------------------------------------------------------ "good job" building blocks
    def excluded_ids(self, con):
        us = self.ud.state()
        ids = ids_for(con, [k for k, v in us["track"].items() if v["status"] in DONE_STATUSES])
        ids |= ids_for(con, self.mc.dismissed())
        return ids

    def good_conds(self, con, bands, today):
        cs, ca = self.closed_sql(today)
        conds = ["j.band IN (%s)" % ",".join("?" * len(bands)), "COALESCE(j.dup,0)=0",
                 "COALESCE(j.uk,'Unclear')<>'Not UK'", "NOT " + cs, "COALESCE(j.rate,'')<>'no'",
                 "j.id NOT IN (%s)" % id_list(self.excluded_ids(con))]
        return conds, list(bands) + ca

    # ------------------------------------------------------------------ home
    def home(self):
        t0 = time.time()
        today = self.cfg.today()
        baseline = self.mc.visit()
        us = self.ud.state()
        out = dict(today=today, baseline=baseline)
        with self.pool.get() as con:
            conds, args = self.good_conds(con, ["Strong"], today)
            wsql = " AND ".join(conds)
            out["picks_total"] = con.execute("SELECT COUNT(*) FROM jobs j WHERE " + wsql, args).fetchone()[0]
            rows = con.execute("SELECT j.* FROM jobs j WHERE %s ORDER BY j.score DESC, j.closing IS NULL, j.closing LIMIT 10"
                               % wsql, args).fetchall()
            out["picks"] = self.rows_out(rows, today)

            conds, args = self.good_conds(con, list(GOOD), today)
            nsql = " AND ".join(conds + ["j.newat > ?"])
            out["new_good"] = con.execute("SELECT COUNT(*) FROM jobs j WHERE " + nsql, args + [baseline]).fetchone()[0]
            out["new_strong"] = con.execute("SELECT COUNT(*) FROM jobs j WHERE " + nsql + " AND j.band='Strong'",
                                            args + [baseline]).fetchone()[0]
            cs, ca = self.closed_sql(today)
            out["new_all"] = con.execute("SELECT COUNT(*) FROM jobs j WHERE j.newat > ? AND COALESCE(j.dup,0)=0 AND NOT " + cs,
                                         [baseline] + ca).fetchone()[0]
            rows = con.execute("SELECT j.* FROM jobs j WHERE %s ORDER BY j.score DESC LIMIT 8" % nsql, args + [baseline]).fetchall()
            out["new"] = self.rows_out(rows, today)

            # deadlines for things on my list
            tracked_ids, items = set(), []
            pairs = set(us["saved"].keys()) | set(us["track"].keys())
            for key in pairs:
                tr = us["track"].get(key)
                stage = tr["status"] if tr else ""
                if stage in DONE_STATUSES:
                    continue
                r = con.execute("SELECT * FROM jobs WHERE src=? AND job_id=?", key).fetchone()
                sv = us["saved"].get(key)
                title = (r["title"] if r else None) or (sv or {}).get("title") or key[1]
                company = (r["company"] if r else None) or (sv or {}).get("company")
                closing = (r["closing"] if r else None) or (sv or {}).get("closing_date")
                closing = closing if closing and re.match(r"^\d{4}-\d\d-\d\d", closing) else None
                if closing:
                    closing = closing[:10]
                if r:
                    tracked_ids.add(r["id"])
                items.append(dict(src=key[0], job_id=key[1], title=title, company=company, closing=closing,
                                  days_left=days_between(today, closing) if closing else None,
                                  stage=stage or "saved", band=r["band"] if r else None, score=r["score"] if r else None))
            soon = sorted([i for i in items if i["days_left"] is not None and 0 <= i["days_left"] <= 14],
                          key=lambda i: (i["days_left"], i["title"] or ""))
            out["deadlines"] = soon
            out["expired_on_list"] = len([i for i in items if i["days_left"] is not None and i["days_left"] < 0])
            days = []
            for n in range(15):
                d = (dt.date.fromisoformat(today) + dt.timedelta(days=n)).isoformat()
                days.append(dict(date=d, items=[i for i in soon if i["closing"] == d]))
            out["timeline"] = days

            conds, args = self.good_conds(con, list(GOOD), today)
            end = (dt.date.fromisoformat(today) + dt.timedelta(days=7)).isoformat()
            conds += ["j.closing >= ? AND j.closing <= ?", "j.id NOT IN (%s)" % id_list(
                ids_for(con, pairs))]
            rows = con.execute("SELECT j.* FROM jobs j WHERE %s ORDER BY j.closing, j.score DESC LIMIT 6" % " AND ".join(conds),
                               args + [today, end]).fetchall()
            out["closing_soon"] = self.rows_out(rows, today)
            out["total_jobs"] = con.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]

        counts = {s: 0 for s in ("to do", "ready", "applied", "interview", "offer", "rejected", "skip")}
        week_ago = (self.cfg.now() - dt.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%S")
        applied_week = 0
        for key, tr in us["track"].items():
            if tr["status"] in counts:
                counts[tr["status"]] += 1
            if tr.get("applied_at") and tr["applied_at"] >= week_ago:
                applied_week += 1
        out["app_counts"] = counts
        out["saved_count"] = len(us["saved"])
        out["saved_only"] = len([k for k in us["saved"] if not us["track"].get(k, {}).get("status")])
        out["applied_week"] = applied_week
        out["health"] = self.health_overview()
        out["briefing"] = self.briefing(out)
        out["ms"] = int((time.time() - t0) * 1000)
        return out

    def briefing(self, h):
        lines = []
        if h["picks_total"]:
            lines.append(dict(text="%d strong open job%s worth a look today." % (h["picks_total"], "" if h["picks_total"] == 1 else "s"),
                              href="#/triage"))
        else:
            lines.append(dict(text="No strong open jobs waiting - a quiet day, or time to re-score.", href="#/tools"))
        if h["new_good"]:
            lines.append(dict(text="%d new Strong/Possible job%s since your last visit." % (h["new_good"], "" if h["new_good"] == 1 else "s"),
                              href="#/search?new=1&band=Strong&band=Possible&sort=best"))
        if h["deadlines"]:
            d = h["deadlines"][0]
            when = "today" if d["days_left"] == 0 else "tomorrow" if d["days_left"] == 1 else "in %d days" % d["days_left"]
            lines.append(dict(text="%d deadline%s in the next 14 days; first is %s at %s, %s." % (
                len(h["deadlines"]), "" if len(h["deadlines"]) == 1 else "s", d["title"] or "a job", d["company"] or "?", when),
                href="#/applications"))
        todo = h["app_counts"]["to do"] + h["app_counts"]["ready"]
        if todo:
            lines.append(dict(text="%d application%s waiting for you (to do / ready)." % (todo, "" if todo == 1 else "s"),
                              href="#/applications"))
        if h["saved_only"]:
            lines.append(dict(text="%d saved job%s still undecided." % (h["saved_only"], "" if h["saved_only"] == 1 else "s"),
                              href="#/applications"))
        for w in h["health"].get("warnings", [])[:2]:
            lines.append(dict(text=w["text"], href="#/sources", warn=True))
        return lines

    # ------------------------------------------------------------------ triage
    def triage(self, p):
        today = self.cfg.today()
        with self.pool.get() as con:
            bands = pl(p, "band") or list(GOOD)
            bands = [b for b in bands if b in GOOD] or list(GOOD)
            conds, args = self.good_conds(con, bands, today)
            us = self.ud.state()
            done = ids_for(con, set(us["saved"].keys()) | {k for k, v in us["track"].items() if v["status"]})
            conds.append("j.id NOT IN (%s)" % id_list(done))
            if pl(p, "src"):
                conds.append("j.src IN (%s)" % ",".join("?" * len(pl(p, "src"))))
                args += pl(p, "src")
            if pv(p, "new"):
                conds.append("j.newat > ?")
                args.append(self.mc.baseline())
            sql = " AND ".join(conds)
            total = con.execute("SELECT COUNT(*) FROM jobs j WHERE " + sql, args).fetchone()[0]
            rows = con.execute("SELECT j.* FROM jobs j WHERE %s ORDER BY j.score DESC, j.id LIMIT 60" % sql, args).fetchall()
        return dict(total=total, rows=self.rows_out(rows, today))

    # ------------------------------------------------------------------ job detail
    def live_job(self, src, job_id):
        s = self.cfg.by_key.get(src)
        if not s or not s["path"].is_file():
            return None
        con = ro_connect(s["path"], 10)
        con.row_factory = sqlite3.Row
        try:
            cols = [r[1] for r in con.execute("PRAGMA table_info(jobs)")]
            names = ["job_id", "source", "title", "company", "location", "salary", "description", "posted_date",
                     "closing_date", "job_url", "apply_url", "first_seen", "last_seen"]
            sel = ", ".join('"%s"' % n if n in cols else "NULL AS %s" % n for n in names)
            cands = [src, s["label"], s["label"].lower()]
            with self.pool.get() as icon:
                m = icon.execute("SELECT stats FROM src_meta WHERE key=?", (src,)).fetchone()
            if m and m[0]:
                cands += json.loads(m[0]).get("source_values", [])
            cands = list(dict.fromkeys(cands))
            row = None
            if "source" in cols:
                row = con.execute("SELECT %s FROM jobs WHERE source IN (%s) AND job_id=?" % (sel, ",".join("?" * len(cands))),
                                  cands + [job_id]).fetchone()
            if row is None:
                row = con.execute("SELECT %s FROM jobs WHERE job_id=? LIMIT 1" % sel, (job_id,)).fetchone()
            if row is None:
                return None
            d = dict(row)
            d["has_first_seen"] = "first_seen" in cols
            if d["job_id"] is not None:
                d["job_id"] = str(d["job_id"])
            order_state = None
            if con.execute("SELECT 1 FROM sqlite_master WHERE name='job_order' AND type='table'").fetchone():
                if con.execute("SELECT 1 FROM job_order LIMIT 1").fetchone():
                    order_state = bool(con.execute("SELECT 1 FROM job_order WHERE job_id=?", (job_id,)).fetchone())
            d["in_order"] = order_state
            return d
        finally:
            con.close()

    def live_score(self, src, job_id):
        if not self.cfg.scores_path.is_file():
            return None
        try:
            con = ro_connect(self.cfg.scores_path, 5)
            con.row_factory = sqlite3.Row
            try:
                r = con.execute("SELECT * FROM scores WHERE site=? AND job_id=?", (src, job_id)).fetchone()
                if not r:
                    return None
                d = dict(r)
                texts = {}
                try:
                    texts = {x[0]: x[1] for x in con.execute("SELECT id, text FROM reason_text")}
                except sqlite3.Error:
                    pass
                reasons = []
                for part in str(d.get("reasons") or "").split(","):
                    pts, sep, rid = part.strip().partition(":")
                    if not sep:
                        continue
                    try:
                        n, i = int(pts), int(rid)
                    except ValueError:
                        continue
                    t = texts.get(i, "reason #%d" % i)
                    reasons.append(dict(points=n, text=t, label="%+d %s" % (n, t)))
                d["reason_list"] = reasons
                return d
            finally:
                con.close()
        except sqlite3.Error:
            return None

    def live_lifecycle(self, src, job_id):
        if not self.cfg.lifecycle_path.is_file():
            return None
        try:
            con = ro_connect(self.cfg.lifecycle_path, 5)
            con.row_factory = sqlite3.Row
            try:
                r = con.execute("SELECT * FROM status WHERE site=? AND job_id=?", (self.label(src), job_id)).fetchone()
                return dict(r) if r else None
            finally:
                con.close()
        except sqlite3.Error:
            return None

    def job_detail(self, src, job_id):
        today = self.cfg.today()
        if src not in self.cfg.by_key:
            raise QueryError("Unknown source.")
        with self.pool.get() as con:
            ir = con.execute("SELECT * FROM jobs WHERE src=? AND job_id=?", (src, job_id)).fetchone()
            rating = con.execute("SELECT label, rated_at FROM rating WHERE src=? AND job_id=?", (src, job_id)).fetchone()
        live = self.live_job(src, job_id)
        us = self.ud.state()
        key = (src, job_id)
        if not ir and not live and key not in us["saved"] and key not in us["track"]:
            return None
        sv, tr = us["saved"].get(key), us["track"].get(key)
        score = self.live_score(src, job_id)
        life = self.live_lifecycle(src, job_id)
        base = self.mc.baseline()
        dis = key in self.mc.dismissed()
        f = live or {}
        title = f.get("title") or (ir["title"] if ir else None) or (sv or {}).get("title")
        company = clean(f.get("company")) or (ir["company"] if ir else None) or (sv or {}).get("company")
        closing = (ir["closing"] if ir else None)
        # closed rules (section 3 + tracker)
        reasons = []
        if life and (life.get("status") or "").lower() == "closed":
            reasons.append("The open/closed tracker says closed%s." % (
                " (%s)" % life["reason"] if life.get("reason") else ""))
        if live and live.get("in_order") is False:
            reasons.append("It is not in the site's latest full list (job_order), so the site no longer shows it.")
        if closing and closing < today:
            reasons.append("The closing date (%s) has passed." % closing)
        status_word = (life.get("status") if life else None) or "no tracker row"
        d = dict(
            src=src, source=self.label(src), job_id=job_id, in_index=bool(ir), in_source=bool(live),
            title=clean(title), company=company, location=clean(f.get("location")) or (ir["location"] if ir else None),
            salary=clean(f.get("salary")) or (ir["salary"] if ir else None),
            posted=clean(f.get("posted_date")), closing_raw=clean(f.get("closing_date")), closing=closing,
            days_left=days_between(today, closing) if closing else None,
            first_seen=clean(f.get("first_seen")), last_seen=clean(f.get("last_seen")),
            description=html_to_text(clean(f.get("description")))[:60000] if f else "",
            description_known=bool(live and clean(f.get("description"))),
            job_url_text=clean(f.get("job_url")) or (sv or {}).get("job_url"), apply_url_text=clean(f.get("apply_url")),
            job_url=safe_url(f.get("job_url")) or safe_url((sv or {}).get("job_url")), apply_url=safe_url(f.get("apply_url")),
            closed=bool(reasons), closed_reasons=reasons, tracker=status_word,
            tracker_detail=dict(life) if life else None,
            score=dict(value=score["score"], band=score["band"], confidence=score.get("confidence"),
                       uk=score.get("uk"), sector=score.get("sector"), level=score.get("level"),
                       field=score.get("field"), years=score.get("years"), reasons=score["reason_list"]) if score else None,
            dup=bool(score and score.get("dup")), dupc=(score or {}).get("dup_count") or 0,
            rating=dict(label=rating[0], at=rating[1]) if rating else None,
            saved=dict(sv) if sv else None, track=dict(tr) if tr else None,
            events=self.ud.events(src, job_id), dismissed=dis,
            is_new=bool(ir and ir["newat"] and ir["newat"] > base),
            company_jobs=None)
        d["links"] = self.features.links_for_job(src, job_id, company) if self.features else []
        d["why"] = self.why(ir, score, life, tr, dis, d, today)
        return d

    def why(self, ir, score, life, tr, dismissed, d, today):
        """'Why am I not seeing this job?' - every reason it could be hidden, in plain English."""
        checks = []

        def add(ok, good, bad):
            checks.append(dict(ok=ok, text=good if ok else bad))

        if not ir:
            checks.append(dict(ok=False, text="Mission Control has not indexed this job (its database may be missing or still being read)."))
            return checks
        if score is None:
            add(False, "", "It has no score yet, so it can never appear in Today's picks. Run 'Re-score all jobs' (Tools page).")
        else:
            add(score["band"] == "Strong", "Score %s is Strong (70+)." % score["score"],
                "Score %s is '%s'; Today's picks only shows Strong (70+). Search and Triage still show it." % (score["score"], score["band"]))
            add(not score.get("dup"), "It is not a duplicate.", "It is a repeat of another advert, so it is hidden by default (turn on 'show duplicates').")
            add((score.get("uk") or "Unclear") != "Not UK", "Location looks UK or unclear.", "It was scored as not in the UK.")
        add(not d["closed"], "It is still open.", "It counts as closed: " + " ".join(d["closed_reasons"]))
        add(not dismissed, "You have not dismissed it.", "You dismissed it in triage (open the job and press Restore).")
        add(not (tr and tr["status"] in DONE_STATUSES), "No finished application status.",
            "Your application status is '%s', so it is left out of the picks." % (tr["status"] if tr else ""))
        add(not (ir["rate"] == "no"), "You have not rated it 'no'.", "You rated it 'no'.")
        return checks

    # ------------------------------------------------------------------ applications
    @staticmethod
    def next_action(stage, days_left, applied_at, today):
        urgent = days_left is not None and 0 <= days_left <= 3
        if stage in ("rejected", "skip"):
            return "", 99
        if stage == "offer":
            return "Decide on the offer", 1
        if stage == "interview":
            return "Prepare for the interview", 5
        if stage == "applied":
            n = days_between((applied_at or "")[:10], today) if applied_at else None
            if n is not None and n >= 14:
                return "No news for %d days - consider a polite follow-up" % n, 30
            return "Waiting for a reply", 60
        base = {"ready": ("Submit it", 10), "to do": ("Do the application", 20), "": ("Decide: apply or drop?", 40)}[stage]
        text, pri = base
        if days_left is not None:
            if days_left < 0:
                return "Closing date passed - drop it or check the advert", 70
            if days_left <= 7:
                pri -= (8 - days_left) * 3
                text += " - closes %s" % ("today" if days_left == 0 else "in %d day%s" % (days_left, "" if days_left == 1 else "s"))
        return text, pri

    def applications(self):
        today = self.cfg.today()
        us = self.ud.state()
        items = []
        with self.pool.get() as con:
            for key in set(us["saved"]) | set(us["track"]):
                tr, sv = us["track"].get(key), us["saved"].get(key)
                r = con.execute("SELECT * FROM jobs WHERE src=? AND job_id=?", key).fetchone()
                stage = tr["status"] if tr else ""
                closing = (r["closing"] if r else None) or (sv or {}).get("closing_date")
                closing = closing[:10] if closing and re.match(r"^\d{4}-\d\d-\d\d", closing) else None
                dl = days_between(today, closing) if closing else None
                text, pri = self.next_action(stage, dl, tr.get("applied_at") if tr else None, today)
                items.append(dict(
                    src=key[0], source=self.label(key[0]), job_id=key[1],
                    title=(r["title"] if r else None) or (sv or {}).get("title") or key[1],
                    company=(r["company"] if r else None) or (sv or {}).get("company"),
                    location=(r["location"] if r else None) or (sv or {}).get("location"),
                    closing=closing, days_left=dl, stage=stage or ("saved" if sv else "new"),
                    score=r["score"] if r else None, band=r["band"] if r else None,
                    saved_at=(sv or {}).get("saved_at"), note=(sv or {}).get("note"),
                    applied_at=(tr or {}).get("applied_at"), updated_at=(tr or {}).get("updated_at"),
                    notes=(tr or {}).get("notes"), next=text, priority=pri,
                    closed=bool(r and self.closed_info(r, today)[0]), in_index=bool(r)))
        for u in us["unmapped"]:
            items.append(dict(src=None, source=u.get("site"), job_id=u.get("job_id"), title=u.get("title"),
                              company=u.get("company"), location=u.get("location"), closing=None, days_left=None,
                              stage="saved", score=None, band=None, saved_at=u.get("saved_at"), note=u.get("note"),
                              next="Source not recognised - open it from the shortlist", priority=80, in_index=False))
        items.sort(key=lambda i: (i["priority"], i["days_left"] if i["days_left"] is not None else 9999, i["title"] or ""))
        return dict(items=items, today=today,
                    attention=[i for i in items if i["priority"] < 40][:8])

    # ------------------------------------------------------------------ employers
    def employers(self, p):
        p = dict(p)
        if not pl(p, "band"):
            p["band"] = list(GOOD)
        p.pop("company", None)
        try:
            page = max(1, int(pv(p, "page", "1")))
        except ValueError:
            page = 1
        per = 40
        with self.pool.get() as con:
            w, a = self.where(con, p)
            total = con.execute("SELECT COUNT(DISTINCT lower(j.company)) FROM jobs j WHERE j.company IS NOT NULL AND " + w, a).fetchone()[0]
            rows = con.execute(
                "SELECT MIN(j.company) AS name, COUNT(*) AS n, SUM(j.band='Strong') AS strong, SUM(j.band='Possible') AS possible, "
                "MAX(j.score) AS best, MIN(j.closing) AS soonest, COUNT(DISTINCT j.src) AS sources "
                "FROM jobs j WHERE j.company IS NOT NULL AND %s GROUP BY lower(j.company) "
                "ORDER BY strong DESC, best DESC, n DESC LIMIT ? OFFSET ?" % w, a + [per, (page - 1) * per]).fetchall()
        return dict(total=total, page=page, pages=max(1, -(-total // per)), rows=[dict(r) for r in rows])

    # ------------------------------------------------------------------ insights
    def insights(self):
        def build():
            today = self.cfg.today()
            start = (dt.date.fromisoformat(today) - dt.timedelta(days=29)).isoformat()
            with self.pool.get() as con:
                cs, ca = self.closed_sql(today)
                perday = {r[0]: dict(date=r[0], all=r[1], strong=r[2] or 0, possible=r[3] or 0) for r in con.execute(
                    "SELECT substr(newat,1,10), COUNT(*), SUM(band='Strong'), SUM(band='Possible') FROM jobs "
                    "WHERE newat >= ? AND COALESCE(dup,0)=0 GROUP BY 1", (start,))}
                days = []
                for n in range(30):
                    d = (dt.date.fromisoformat(start) + dt.timedelta(days=n)).isoformat()
                    days.append(perday.get(d, dict(date=d, all=0, strong=0, possible=0)))
                bands = [dict(label=r[0], n=r[1]) for r in con.execute(
                    "SELECT COALESCE(band,'not scored'), COUNT(*) FROM jobs j WHERE COALESCE(dup,0)=0 AND NOT %s GROUP BY 1" % cs, ca)]
                good = "band IN ('Strong','Possible') AND COALESCE(j.dup,0)=0 AND NOT " + cs
                levels = [dict(label=r[0] or "(not stated)", n=r[1]) for r in con.execute(
                    "SELECT level, COUNT(*) FROM jobs j WHERE %s GROUP BY 1 ORDER BY 2 DESC LIMIT 8" % good, ca)]
                sectors = [dict(label=r[0] or "(not stated)", n=r[1]) for r in con.execute(
                    "SELECT sector, COUNT(*) FROM jobs j WHERE %s GROUP BY 1 ORDER BY 2 DESC LIMIT 8" % good, ca)]
                bysrc = [dict(label=self.label(r[0]), n=r[1]) for r in con.execute(
                    "SELECT src, COUNT(*) FROM jobs j WHERE %s GROUP BY 1 ORDER BY 2 DESC" % good, ca)]
                end = (dt.date.fromisoformat(today) + dt.timedelta(days=55)).isoformat()
                weeks = [0] * 8
                for r in con.execute("SELECT closing, COUNT(*) FROM jobs j WHERE %s AND closing >= ? AND closing <= ? GROUP BY 1"
                                     % good, ca + [today, end]):
                    weeks[min(7, days_between(today, r[0]) // 7)] += r[1]
                employers = [dict(label=r[0], n=r[1]) for r in con.execute(
                    "SELECT MIN(company), COUNT(*) FROM jobs j WHERE company IS NOT NULL AND j.band='Strong' AND "
                    "COALESCE(j.dup,0)=0 AND NOT %s GROUP BY lower(company) ORDER BY 2 DESC LIMIT 10" % cs, ca)]
            us = self.ud.state()
            funnel = [dict(label="saved", n=len(us["saved"]))]
            for s in ("to do", "ready", "applied", "interview", "offer", "rejected"):
                funnel.append(dict(label=s, n=len([1 for v in us["track"].values() if v["status"] == s])))
            return dict(perday=days, bands=bands, levels=levels, sectors=sectors, by_source=bysrc, closing_weeks=weeks,
                        employers=employers, funnel=funnel)
        return self.cached("insights", 60, build)

    # ------------------------------------------------------------------ health
    def scored_at(self):
        p = self.cfg.scores_path
        if not p.is_file():
            return None
        try:
            c = ro_connect(p, 3)
            try:
                r = c.execute("SELECT value FROM meta WHERE key='scored_at'").fetchone()
                return r[0] if r else None
            finally:
                c.close()
        except sqlite3.Error:
            return None

    def disk_usage(self):
        total = 0
        for name in ("index.sqlite", "index.sqlite-wal", "index.sqlite-shm", "mc.sqlite", "mc.sqlite-wal"):
            total += file_size(self.cfg.home / name)
        for d in (self.cfg.backups, self.cfg.logs):
            if d.is_dir():
                for f in d.iterdir():
                    total += file_size(f)
        return total

    def sources_health(self):
        def build():
            today = self.cfg.today()
            now = self.cfg.now()
            scored_at = self.scored_at()
            sc_dt = None
            if scored_at:
                try:
                    sc_dt = dt.datetime.strptime(scored_at[:16], "%Y-%m-%d %H:%M")
                except ValueError:
                    pass
            lc_m = file_mtime(self.cfg.lifecycle_path)
            lc_dt = dt.datetime.fromtimestamp(lc_m) if lc_m else None
            with self.pool.get() as con:
                metas = {r["key"]: r for r in con.execute("SELECT * FROM src_meta")}
                agg = {r["src"]: {k: (r[k] or 0) if k != "src" else r[k] for k in r.keys()} for r in con.execute(
                    "SELECT src, COUNT(*) n, COUNT(score) scored, SUM(cs) closed, SUM(lc='open') lc_open, SUM(lc='stale') lc_stale, "
                    "SUM(lc='missing') lc_missing, SUM(lc='unknown') lc_unknown, SUM(lc IS NULL) lc_none, "
                    "SUM(closing IS NOT NULL AND closing < ?) date_closed, SUM(band='Strong') strong FROM jobs GROUP BY src", (today,))}
            out = []
            for s in self.cfg.sources:
                m = metas.get(s["key"])
                a = agg.get(s["key"])
                path = s["path"]
                exists = path.is_file()
                st = json.loads(m["stats"]) if m and m["stats"] else {}
                mt = file_mtime(path)
                warns = []
                status = "ok"
                if not exists:
                    status = "missing"
                    warns.append(dict(level="info", text="Database not found - skipped."))
                elif m is None:
                    status = "waiting"
                    warns.append(dict(level="info", text="Not indexed yet."))
                elif m["status"] == "error":
                    status = "error"
                    warns.append(dict(level="bad", text="Could not be read: %s (will retry)." % (m["error"] or "unknown error")))
                row = dict(key=s["key"], label=s["label"], icon=s["icon"], path=str(path), origin=s["origin"], status=status,
                           n=(a["n"] if a else 0), file_time=dt.datetime.fromtimestamp(mt).strftime("%Y-%m-%d %H:%M") if mt else None,
                           size_mb=round(file_size(path) / 1048576, 1), indexed_at=m["indexed_at"] if m else None,
                           newest_first_seen=st.get("newest_first_seen"), newest_last_seen=st.get("newest_last_seen"),
                           newest_posted=st.get("newest_posted"), fields=st.get("fields", {}), has_first_seen=st.get("has_first_seen"),
                           scored=(a["scored"] if a else 0), strong=(a["strong"] if a and a["strong"] else 0),
                           closed=(a["closed"] if a and a["closed"] else 0),
                           lc=dict(open=a["lc_open"] or 0, stale=a["lc_stale"] or 0, missing=a["lc_missing"] or 0,
                                   unknown=a["lc_unknown"] or 0, none=a["lc_none"] or 0) if a else None,
                           warnings=warns)
                if status == "ok" and a:
                    n = a["n"]
                    if n == 0:
                        warns.append(dict(level="warn", text="The database has no jobs."))
                    else:
                        if mt:
                            age = (now - dt.datetime.fromtimestamp(mt)).days
                            row["age_days"] = age
                            if age >= 7:
                                warns.append(dict(level="warn", text="Database last changed %d days ago." % age))
                        un = n - a["scored"]
                        if not self.cfg.scores_path.is_file():
                            pass
                        elif un / n > 0.05:
                            warns.append(dict(level="warn", text="%d jobs (%d%%) have no score yet - re-run scoring." % (un, round(100 * un / n))))
                        if sc_dt and mt and dt.datetime.fromtimestamp(mt) > sc_dt + dt.timedelta(hours=1) and a["scored"] < n:
                            warns.append(dict(level="warn", text="Scores (%s) are older than this source's data." % scored_at))
                        if lc_dt and mt and dt.datetime.fromtimestamp(mt) > lc_dt + dt.timedelta(days=1):
                            warns.append(dict(level="warn", text="Open/closed data is older than this source's data."))
                        if self.cfg.lifecycle_path.is_file() and a["lc_none"] / n > 0.2:
                            warns.append(dict(level="info", text="%d jobs have no open/closed row yet (newer jobs?)." % a["lc_none"]))
                        if a["lc_stale"] / n > 0.5:
                            warns.append(dict(level="info", text="Most jobs are 'stale' (not confirmed recently); they are NOT hidden."))
                        f = st.get("fields", {})
                        if f.get("description", 100) < 10:
                            warns.append(dict(level="info", text="Almost no descriptions - keyword search covers titles only."))
                        if f.get("closing", 100) < 10:
                            warns.append(dict(level="info", text="Few closing dates - deadlines will be missing."))
                        if st.get("has_first_seen") is False:
                            warns.append(dict(level="info", text="Older database (no first_seen) - 'new' is judged from when Mission Control first saw each job."))
                        if st.get("order_rows") and st.get("order_closed"):
                            warns.append(dict(level="info", text="%d jobs are not in the site's latest list, so count as closed." % st["order_closed"]))
                out.append(row)
            return out
        return self.cached("health", 20, build)

    def health_overview(self):
        src = self.sources_health()
        ok = [s for s in src if s["status"] == "ok"]
        warns = []
        scored_at = self.scored_at()
        if not self.cfg.scores_path.is_file():
            warns.append(dict(level="warn", text="No scores database found - jobs show as 'not scored'."))
        elif scored_at:
            try:
                age = (self.cfg.now() - dt.datetime.strptime(scored_at[:16], "%Y-%m-%d %H:%M")).days
                if age >= 3:
                    warns.append(dict(level="warn", text="Scores are %d days old (scored %s)." % (age, scored_at)))
            except ValueError:
                pass
        lm = file_mtime(self.cfg.lifecycle_path)
        if not self.cfg.lifecycle_path.is_file():
            warns.append(dict(level="warn", text="No open/closed tracker found."))
        elif lm:
            age = (self.cfg.now() - dt.datetime.fromtimestamp(lm)).days
            if age >= 3:
                warns.append(dict(level="warn", text="Open/closed data is %d days old." % age))
        bad = [s for s in src if s["status"] == "error"]
        if bad:
            warns.append(dict(level="bad", text="%d source%s could not be read." % (len(bad), "" if len(bad) == 1 else "s")))
        disk = self.disk_usage() + 0
        if disk > MAX_DISK_MB * 1048576 * 0.8:
            warns.append(dict(level="bad", text="Mission Control is using %d MB of its %d MB limit." % (disk // 1048576, MAX_DISK_MB)))
        total = sum(s["n"] for s in ok)
        scored = sum(s["scored"] for s in ok)
        return dict(sources_ok=len(ok), sources_total=len(src), sources_missing=len([s for s in src if s["status"] == "missing"]),
                    jobs=total, scored_pct=round(100.0 * scored / total) if total else 0, scored_at=scored_at,
                    lifecycle_time=dt.datetime.fromtimestamp(lm).strftime("%Y-%m-%d %H:%M") if lm else None,
                    disk_mb=round(disk / 1048576, 1), disk_limit_mb=MAX_DISK_MB, warnings=warns,
                    index=dict(self.idx.status))

    # ------------------------------------------------------------------ saved searches
    def saved_searches(self, counts=True):
        out = []
        for s in self.mc.searches():
            if not counts:
                out.append(dict(s, total=None, new=None))
                continue
            try:
                total = self.count(s["params"])
                p2 = dict(s["params"])
                p2["new"] = "1"
                new = self.count(p2)
            except Exception:
                total = new = None
            out.append(dict(s, total=total, new=new))
        return out
