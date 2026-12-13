"""Graduate Scheme Radar - core logic.  Python standard library only.

Everything the web server (server.py) and the command line (radar.py) need lives
here.  The job databases and your other tool databases are only ever opened
read-only.  The radar writes only to its own small database in radar/data/.
"""
import csv
import datetime as dt
import hashlib
import io
import json
import os
import re
import sqlite3
import statistics
import subprocess
import sys
import threading
import time
import unicodedata
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
APP_KEY = "radar"
DEFAULT_PORT = 7620
DB_TIMEOUT = 5.0            # seconds to wait for a locked job database
FULL_RESCAN_DAYS = 7        # a full re-read of each database at least this often

# ---------------------------------------------------------------------------
# EASY TO EDIT: extra job databases added to the ones listed in sources.py.
# (key, label, path under SCRIPTS).  Skipped if sources.py already has the path.
# ---------------------------------------------------------------------------
EXTRA_SOURCES = [
    ("indeed", "Indeed", "indeed/indeed.sqlite"),
    ("linkedin", "LinkedIn", "linkedin/linkedin.sqlite"),
    ("gradcracker", "Gradcracker", "gradcracker/gradcracker.sqlite"),
    ("jooble_site", "Jooble (website)", "jooble/jooble_site.sqlite"),
    ("findajob", "Find a Job", "findajob/findajob.sqlite"),
    ("policy_orgs", "Policy organisations", "policy_orgs/policy_orgs.sqlite"),
    ("intl_orgs", "International bodies", "intl_orgs/intl_orgs.sqlite"),
    ("eurobrussels", "EuroBrussels", "eurobrussels/eurobrussels.sqlite"),
    ("public_extra", "Public bodies (extra)", "public_extra/public_extra.sqlite"),
]

# EASY TO EDIT: what makes an advert "look like a graduate scheme".
GRAD_WORDS = re.compile(
    r"\b(graduates?|grad|schemes?|trainees?|traineeships?|fast ?stream|"
    r"early (?:careers?|talent)|apprentice(?:ship)?s?|intern(?:ship)?s?|"
    r"placements?|junior|entry[- ]level|programmes?|programs?)\b", re.I)
NOT_PROGRAMME = re.compile(
    r"(programmes?|programs?)\s+(manager|director|lead|officer|coordinator|co-ordinator|"
    r"analyst|delivery|administrator|head|management|assistant)", re.I)
NOT_SCHEME_BEFORE = ("pension ", "incentive ", "bonus ", "reward ", "benefit ", "share ")
SCORE_LEVELS = ("Graduate", "Trainee")   # level values in scores.sqlite that also qualify
MATCH_CONFIG_VERSION = "1"               # bump when the rules above change (forces a re-read)

STAGES = ["not open", "open", "closing soon", "closed", "applied"]
CONFIDENCE = ["confirmed", "advert", "estimate"]
CHECKLIST = [
    ("eligibility", "Eligibility checked (degree class, right to work, graduation year)"),
    ("cv", "CV tailored for this scheme"),
    ("statement", "Cover letter / personal statement drafted"),
    ("tests", "Online tests practised (numerical, verbal, situational judgement)"),
    ("references", "Referee details and transcripts ready"),
    ("video", "Video interview practised"),
    ("calendar", "Deadline added to my calendar"),
    ("submitted", "Application submitted"),
]
DEFAULT_SETTINGS = {"close_days": 7, "open_days": 14, "expect_days": 30, "notify": 0}

# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
_TODAY = None


def set_today(d):
    """Testing aid: pretend today is date d (or None for the real date)."""
    global _TODAY
    _TODAY = d


def today():
    return _TODAY or dt.date.today()


def now_str():
    return "%s %s" % (today().isoformat(), dt.datetime.now().strftime("%H:%M:%S"))


_UNKNOWN = {"", "_unknown_", "unknown", "none", "null", "n/a", "nan"}
_DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")


def parse_date(v):
    """Return a date, or None when unknown / not a real date.  Never guesses."""
    if v is None:
        return None
    s = str(v).strip()
    if s.lower() in _UNKNOWN:
        return None
    m = _DATE_RE.match(s)
    if not m:
        return None
    try:
        d = dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None
    if d.year < 2000 or d.year > 2100:
        return None
    return d


def iso(d):
    return d.isoformat() if d else ""


def clean(v, limit=None):
    if v is None:
        return ""
    s = str(v).strip()
    if s.lower() == "_unknown_":
        s = ""
    if limit:
        s = s[:limit]
    return s


def safe_http(u):
    """Return u only if it is a plain http/https link, else ''."""
    u = clean(u)
    if re.match(r"^https?://[^\s]+$", u, re.I):
        return u
    return ""


def split_key(k):
    """Desk keys look like '<source key>:<job_id>'; split at the FIRST colon only."""
    k = str(k or "")
    if ":" not in k:
        return k, ""
    a, b = k.split(":", 1)
    return a, b


def plural(n, word):
    return "%d %s%s" % (n, word, "" if n == 1 else "s")


# ---------------------------------------------------------------------------
# Employer name matching
# ---------------------------------------------------------------------------
GENERIC_TAIL = {"ltd", "limited", "llp", "plc", "uk", "gb", "group", "holdings", "holding",
                "inc", "incorporated", "corp", "corporation", "co", "company", "and",
                "lp", "llc", "gmbh", "ag", "sa"}


def norm_name(s):
    """Normalise a company name so spellings like 'Deloitte LLP' and 'Deloitte' agree.

    Lower-case, no accents, '&' becomes 'and', punctuation dropped, a leading 'the'
    dropped, and legal/geographic endings (ltd, llp, plc, uk, group ...) dropped from
    the END only.  Whole-name equality is then used, never 'contains', so
    'Deloitte Digital' and 'Bank of America' do not match 'Deloitte' / 'Bank of England'.
    """
    s = unicodedata.normalize("NFKD", str(s or ""))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    s = s.replace("&", " and ")
    s = re.sub(r"[\u2019'`.]", "", s)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    toks = s.split()
    while len(toks) > 1 and toks[0] == "the":
        toks.pop(0)
    while len(toks) > 1 and toks[-1] in GENERIC_TAIL:
        toks.pop()
    return " ".join(toks)


class Matcher:
    """Maps any watched name or spelling to one employer 'group' (its normalised name)."""

    def __init__(self, entries):
        self.map = {}
        self.groups = {}
        self.conflicts = []
        for e in sorted(entries, key=lambda x: x.get("id", 0)):
            gk = norm_name(e["name"])
            if not gk:
                continue
            self.groups.setdefault(gk, e["name"])
            for nm in [e["name"]] + list(e.get("aliases") or []):
                k = norm_name(nm)
                if not k:
                    continue
                prev = self.map.get(k)
                if prev is None:
                    self.map[k] = gk
                elif prev != gk:
                    self.conflicts.append("'%s' is used by both %s and %s" % (nm, self.groups[prev], e["name"]))
        self._cache = {}

    def group_for(self, company):
        if company is None:
            return None
        try:
            return self._cache[company]
        except (KeyError, TypeError):
            pass
        c = str(company)
        if c.strip().lower() in ("", "_unknown_"):
            g = None
        else:
            g = self.map.get(norm_name(c))
        if len(self._cache) < 400000:
            self._cache[company] = g
        return g

    def signature(self):
        blob = json.dumps([MATCH_CONFIG_VERSION, list(SCORE_LEVELS), sorted(self.map.items())])
        return hashlib.sha1(blob.encode("utf-8")).hexdigest()


def looks_like_grad(title):
    """Title words that suggest a graduate / junior scheme.  Returns the words found."""
    t = title or ""
    words = []
    for m in GRAD_WORDS.finditer(t):
        w = m.group(1).lower()
        if w.startswith("program"):
            if NOT_PROGRAMME.match(t[m.start():m.start() + 40]):
                continue
        if w.startswith("scheme"):
            if t[:m.start()].lower().endswith(NOT_SCHEME_BEFORE):
                continue
        if w not in words:
            words.append(w)
    return words


# ---------------------------------------------------------------------------
# Finding the job databases (read-only)
# ---------------------------------------------------------------------------
def _pkey(p):
    return os.path.normcase(os.path.abspath(str(p)))


def load_sources(scripts):
    """Return [{'key','label','path','origin'}] from SCRIPTS/sources.py plus EXTRA_SOURCES."""
    scripts = Path(scripts)
    out, seen_paths, seen_keys = [], set(), set()
    sp = scripts / "sources.py"
    if sp.is_file():
        try:
            code = compile(sp.read_text(encoding="utf-8"), str(sp), "exec")
            ns = {"__file__": str(sp), "__name__": "sources_readonly"}
            exec(code, ns)   # your file only imports os; compiled in memory so no .pyc is written
            table = ns.get("SOURCES") or {}
            dbp = ns.get("db_path")
            for key, meta in table.items():
                meta = meta if isinstance(meta, dict) else {}
                path = None
                if callable(dbp):
                    try:
                        path = dbp(key)
                    except Exception:
                        path = None
                if not path and meta.get("db"):
                    path = meta["db"]
                    if not os.path.isabs(str(path)) and meta.get("dir"):
                        path = os.path.join(meta["dir"], str(path))
                path = str(path or "")
                out.append({"key": str(key), "label": str(meta.get("label") or key), "path": path,
                            "origin": "sources.py"})
                seen_keys.add(str(key))
                if path:
                    seen_paths.add(_pkey(path))
        except Exception as e:   # a broken sources.py must not stop the radar
            sys.stderr.write("Could not read sources.py (%s); using the built-in list.\n" % e)
    for key, label, rel in EXTRA_SOURCES:
        p = scripts / rel
        if _pkey(p) in seen_paths or key in seen_keys:
            continue
        out.append({"key": key, "label": label, "path": str(p), "origin": "radar default"})
        seen_paths.add(_pkey(p))
        seen_keys.add(key)
    return out


def _text_factory(b):
    return b.decode("utf-8", "replace")


def open_ro(path, timeout=None):
    """Open a database strictly read-only."""
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=DB_TIMEOUT if timeout is None else timeout)
    con.text_factory = _text_factory
    con.execute("PRAGMA query_only=ON")
    return con


def open_tool(path):
    p = Path(path)
    if not p.is_file():
        return None
    try:
        return open_ro(p)
    except sqlite3.Error:
        return None


def table_cols(con, table):
    return [r[1] for r in con.execute("PRAGMA table_info(%s)" % table)]


def tool_paths(scripts):
    scripts = Path(scripts)
    return {"scores": scripts / "relevance" / "scores.sqlite",
            "shortlist": scripts / "shortlist.sqlite",
            "desk": scripts / "apply" / "desk.sqlite"}


class Tools:
    """Read-only views of scores, shortlist and the application desk.  All optional."""

    def __init__(self, app):
        p = tool_paths(app.scripts)
        self.scores = open_tool(p["scores"])
        self.short = open_tool(p["shortlist"])
        self.desk = open_tool(p["desk"])
        self.labels = {s["key"]: s["label"] for s in app.sources}
        self._rt = {}

    def close(self):
        for c in (self.scores, self.short, self.desk):
            if c is not None:
                try:
                    c.close()
                except sqlite3.Error:
                    pass

    def level(self, site, job_id):
        if self.scores is None:
            return None
        try:
            r = self.scores.execute("SELECT level FROM scores WHERE site=? AND job_id=?", (site, job_id)).fetchone()
        except sqlite3.Error:
            return None
        return r[0] if r else None

    def reason_text(self, rid):
        if rid in self._rt:
            return self._rt[rid]
        t = None
        try:
            r = self.scores.execute("SELECT text FROM reason_text WHERE id=?", (rid,)).fetchone()
            t = r[0] if r else None
        except sqlite3.Error:
            pass
        self._rt[rid] = t
        return t

    def decode(self, reasons):
        out = []
        for part in str(reasons or "").split(","):
            if ":" not in part:
                continue
            a, b = part.strip().split(":", 1)
            try:
                pts, rid = int(a), int(b)
            except ValueError:
                continue
            text = self.reason_text(rid) or ("reason #%d" % rid)
            out.append("%+d %s" % (pts, text))
        return out

    def score(self, site, job_id):
        if self.scores is None:
            return None
        try:
            r = self.scores.execute(
                "SELECT score, band, confidence, reasons, uk, sector, level, field, years, dup, dup_count "
                "FROM scores WHERE site=? AND job_id=?", (site, job_id)).fetchone()
        except sqlite3.Error:
            return None
        if not r or r[0] is None:
            return None
        return {"score": r[0], "band": r[1] or "", "confidence": r[2] or "", "uk": r[4] or "",
                "sector": r[5] or "", "level": r[6] or "", "field": r[7] or "", "years": r[8],
                "dup": bool(r[9]), "dup_count": r[10] or 0, "reasons": self.decode(r[3])}

    def scored_at(self):
        if self.scores is None:
            return ""
        try:
            r = self.scores.execute("SELECT value FROM meta WHERE key='scored_at'").fetchone()
            return r[0] if r else ""
        except sqlite3.Error:
            return ""

    def shortlisted(self, site, job_id):
        if self.short is None:
            return False
        label = self.labels.get(site, site)    # shortlist uses the LABEL, not the key
        try:
            return self.short.execute("SELECT 1 FROM shortlist WHERE site=? AND job_id=?", (label, job_id)).fetchone() is not None
        except sqlite3.Error:
            return False

    def desk_status(self, site, job_id):
        if self.desk is None:
            return ""
        try:
            r = self.desk.execute("SELECT status FROM track WHERE key=?", ("%s:%s" % (site, job_id),)).fetchone()
        except sqlite3.Error:
            return ""
        return (r[0] or "") if r else ""

    def applied_set(self):
        out = set()
        if self.desk is None:
            return out
        try:
            for k, st in self.desk.execute("SELECT key, status FROM track WHERE status IN ('applied','interview','offer')"):
                out.add(split_key(k))
        except sqlite3.Error:
            pass
        return out


# ---------------------------------------------------------------------------
# The radar's own database
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS entries(
  id INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT UNIQUE NOT NULL,
  name TEXT NOT NULL, aliases TEXT DEFAULT '[]', sector TEXT DEFAULT '', scheme TEXT DEFAULT '',
  cycle_year INTEGER, opens TEXT DEFAULT '', closes TEXT DEFAULT '', stage_override TEXT DEFAULT '',
  source_url TEXT DEFAULT '', confidence TEXT DEFAULT 'estimate', notes TEXT DEFAULT '',
  checklist TEXT DEFAULT '{}', seed_id TEXT DEFAULT '', created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS matches(
  id INTEGER PRIMARY KEY AUTOINCREMENT, site TEXT NOT NULL, job_id TEXT NOT NULL, src TEXT DEFAULT '',
  grp TEXT NOT NULL, title TEXT DEFAULT '', company TEXT DEFAULT '', location TEXT DEFAULT '',
  job_url TEXT DEFAULT '', apply_url TEXT DEFAULT '', posted TEXT DEFAULT '', closing TEXT DEFAULT '',
  first_seen TEXT DEFAULT '', why TEXT DEFAULT '', closed INTEGER DEFAULT 0, closed_why TEXT DEFAULT '',
  status TEXT DEFAULT 'pending', seen INTEGER DEFAULT 0, found_at TEXT, decided_at TEXT, check_id INTEGER,
  UNIQUE(site, job_id));
CREATE TABLE IF NOT EXISTS scan_state(
  site TEXT PRIMARY KEY, max_rowid INTEGER, signature TEXT, full_at TEXT, last_at TEXT,
  status TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS checks(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, new_count INTEGER, summary TEXT);
CREATE TABLE IF NOT EXISTS seed_state(seed_id TEXT PRIMARY KEY, state TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS notified(k TEXT PRIMARY KEY, at TEXT);
"""


class App:
    def __init__(self, scripts, db_file):
        self.scripts = Path(scripts)
        self.db_file = Path(db_file)
        self.db_file.parent.mkdir(parents=True, exist_ok=True)
        self.sources = load_sources(self.scripts)
        self.state_lock = threading.Lock()
        self.check_state = {"running": False, "current": "", "progress": [], "result": None, "error": ""}
        self.db().close()

    def db(self):
        con = sqlite3.connect(str(self.db_file), timeout=15)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(SCHEMA)
        return con

    # -- background check used by the web page ---------------------------------
    def start_check(self, full=False):
        with self.state_lock:
            if self.check_state["running"]:
                return False
            self.check_state = {"running": True, "current": "starting", "progress": [], "result": None, "error": ""}
        threading.Thread(target=self._run, args=(bool(full),), daemon=True).start()
        return True

    def _progress(self, key, label, status):
        self.check_state["current"] = label if status == "scanning" else self.check_state["current"]
        self.check_state["progress"].append({"key": key, "label": label, "status": status})

    def _run(self, full):
        try:
            res = run_check(self, full=full, progress=self._progress)
            self.check_state["result"] = res
        except Exception as e:   # shown on the page
            self.check_state["error"] = "The check stopped: %s" % e
        finally:
            self.check_state["running"] = False


def manifest_port():
    try:
        with open(HERE / "feature.json", "r", encoding="utf-8") as f:
            return int(json.load(f).get("port", DEFAULT_PORT))
    except Exception:
        return DEFAULT_PORT


def make_app(root=None, data=None):
    if root:
        scripts = Path(root) / "site-scraping-scripts"
    else:
        scripts = HERE.parent
    if data:
        db_file = Path(data)
    elif root:
        h = hashlib.sha1(str(Path(root).resolve()).encode("utf-8")).hexdigest()[:8]
        db_file = HERE / "data" / ("radar-test-%s.sqlite" % h)
    else:
        db_file = HERE / "data" / "radar.sqlite"
    return App(scripts, db_file)


def get_settings(own):
    s = dict(DEFAULT_SETTINGS)
    for r in own.execute("SELECT key, value FROM settings"):
        if r["key"] in s:
            try:
                s[r["key"]] = int(r["value"])
            except ValueError:
                pass
    return s


def set_settings(own, data):
    for k, v in data.items():
        if k not in DEFAULT_SETTINGS:
            continue
        try:
            iv = int(v)
        except (TypeError, ValueError):
            raise ValueError("%s must be a whole number." % k)
        lo, hi = (0, 1) if k == "notify" else (1, 365)
        if not lo <= iv <= hi:
            raise ValueError("%s must be between %d and %d." % (k, lo, hi))
        own.execute("INSERT OR REPLACE INTO settings(key, value) VALUES(?,?)", (k, str(iv)))
    own.commit()
    return get_settings(own)


# ---------------------------------------------------------------------------
# Watchlist entries
# ---------------------------------------------------------------------------
def aliases_of(text):
    try:
        v = json.loads(text or "[]")
    except (TypeError, ValueError):
        v = []
    return [str(x) for x in v if str(x).strip()] if isinstance(v, list) else []


def parse_alias_input(v):
    items = v if isinstance(v, list) else re.split(r"[\n;|]+", str(v or ""))
    out, seen = [], set()
    for x in items:
        x = clean(x, 200)
        if x and x.lower() not in seen:
            seen.add(x.lower())
            out.append(x)
    return out[:30]


def date_field(v, label):
    s = clean(v)
    if not s:
        return ""
    d = parse_date(s)
    if not d:
        raise ValueError("%s: '%s' is not a valid date. Use YYYY-MM-DD." % (label, s[:20]))
    return d.isoformat()


def load_entries(own):
    out = []
    for r in own.execute("SELECT * FROM entries ORDER BY id"):
        d = dict(r)
        d["aliases"] = aliases_of(d.get("aliases"))
        out.append(d)
    return out


def regroup(own, old_name, new_name, entry_id):
    o, n = norm_name(old_name), norm_name(new_name)
    if o == n or not o or not n:
        return
    for r in own.execute("SELECT name FROM entries WHERE id!=?", (entry_id,)):
        if norm_name(r["name"]) == o:
            return
    own.execute("UPDATE matches SET grp=? WHERE grp=?", (n, o))


def save_entry(own, data, entry_id=None):
    name = clean(data.get("name"), 200)
    if not name:
        raise ValueError("Please give the employer a name.")
    opens = date_field(data.get("opens"), "Opening date")
    closes = date_field(data.get("closes"), "Closing date")
    if opens and closes and opens > closes:
        raise ValueError("The opening date is after the closing date.")
    conf = clean(data.get("confidence")).lower()
    if conf not in CONFIDENCE:
        conf = "estimate"
    ov = clean(data.get("stage_override")).lower()
    if ov not in STAGES:
        ov = ""
    cy = data.get("cycle_year")
    if cy is None or str(cy).strip() in ("", "None"):
        cy = None
    else:
        try:
            cy = int(cy)
        except (TypeError, ValueError):
            raise ValueError("Cycle year must be a number such as 2027.")
        if not 2000 <= cy <= 2100:
            raise ValueError("Cycle year must be between 2000 and 2100.")
    row = (name, json.dumps(parse_alias_input(data.get("aliases")), ensure_ascii=False),
           clean(data.get("sector"), 100), clean(data.get("scheme"), 200), cy, opens, closes, ov,
           clean(data.get("source_url"), 500), conf, clean(data.get("notes"), 4000))
    now = now_str()
    if entry_id:
        old = own.execute("SELECT name FROM entries WHERE id=?", (entry_id,)).fetchone()
        if not old:
            raise ValueError("That entry no longer exists.")
        own.execute("UPDATE entries SET name=?, aliases=?, sector=?, scheme=?, cycle_year=?, opens=?, closes=?, "
                    "stage_override=?, source_url=?, confidence=?, notes=?, updated_at=? WHERE id=?",
                    row + (now, entry_id))
        regroup(own, old["name"], name, entry_id)
    else:
        uid = clean(data.get("uid"))
        if not re.match(r"^[0-9a-f]{32}$", uid) or own.execute("SELECT 1 FROM entries WHERE uid=?", (uid,)).fetchone():
            uid = uuid.uuid4().hex
        cur = own.execute(
            "INSERT INTO entries(name, aliases, sector, scheme, cycle_year, opens, closes, stage_override, "
            "source_url, confidence, notes, uid, created_at, updated_at, seed_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            row + (uid, now, now, clean(data.get("seed_id"), 80)))
        entry_id = cur.lastrowid
    own.commit()
    return entry_id


def delete_entry(own, entry_id):
    r = own.execute("SELECT seed_id FROM entries WHERE id=?", (entry_id,)).fetchone()
    if not r:
        raise ValueError("That entry no longer exists.")
    if r["seed_id"]:
        own.execute("INSERT OR REPLACE INTO seed_state(seed_id, state) VALUES(?,?)", (r["seed_id"], "dismissed"))
    own.execute("DELETE FROM entries WHERE id=?", (entry_id,))
    own.commit()


def _load_checklist(text):
    try:
        v = json.loads(text or "{}")
        return v if isinstance(v, dict) else {}
    except ValueError:
        return {}


def set_checklist(own, entry_id, key, done):
    if key not in dict(CHECKLIST):
        raise ValueError("Unknown checklist item.")
    r = own.execute("SELECT checklist FROM entries WHERE id=?", (entry_id,)).fetchone()
    if not r:
        raise ValueError("That entry no longer exists.")
    cl = _load_checklist(r["checklist"])
    cl[key] = bool(done)
    own.execute("UPDATE entries SET checklist=? WHERE id=?", (json.dumps(cl), entry_id))
    own.commit()


# ---------------------------------------------------------------------------
# Stage, estimates and predictions
# ---------------------------------------------------------------------------
def _derived_stage(e, today_, close_days):
    o, c = parse_date(e.get("opens")), parse_date(e.get("closes"))
    if e.get("confidence", "estimate") == "estimate":
        # An estimate is never shown as fact.
        return "not open", ("dates are an estimate - check the employer's site" if (o or c) else "")
    if c and c < today_:
        return "closed", ""
    if o and o > today_:
        return "not open", ""
    if c:
        return ("closing soon" if (c - today_).days <= close_days else "open"), ""
    if o:
        return "open", "no closing date known"
    return "not open", ""


def stage_for(e, today_, close_days, applied_desk=False):
    """Return (stage, note).  Your manual choice wins; then your application desk; then dates."""
    ov = e.get("stage_override") or ""
    derived, note = _derived_stage(e, today_, close_days)
    if ov:
        return ov, "set by you"
    if applied_desk and derived != "closed":
        return "applied", "your application desk shows you applied"
    return derived, note


def _ref_yday(d):
    ref = dt.date(2001, 2, 28) if (d.month == 2 and d.day == 29) else dt.date(2001, d.month, d.day)
    return ref.timetuple().tm_yday


def _safe_date(y, m, d):
    try:
        return dt.date(y, m, d)
    except ValueError:
        return dt.date(y, 2, 28)


def load_confirmed(own):
    out = {}
    for r in own.execute("SELECT grp, site, job_id, posted, closing FROM matches WHERE status='confirmed'"):
        out.setdefault(r["grp"], []).append(
            {"site": r["site"], "job_id": r["job_id"], "posted": r["posted"], "closing": r["closing"]})
    return out


def compute_predictions(entries, confirmed, today_):
    """Estimate the next opening date per employer scheme from PAST cycles.

    Only dates marked 'confirmed' or 'advert' count as evidence (an estimate never
    feeds another estimate).  One observation per year (the earliest opening).
    Every result lists its evidence and says how many cycles it rests on.
    """
    tracks = {}
    for e in entries:
        k = (norm_name(e["name"]), re.sub(r"\s+", " ", (e.get("scheme") or "").strip().lower()))
        tracks.setdefault(k, []).append(e)
    by_grp = {}
    for k in tracks:
        by_grp.setdefault(k[0], []).append(k)
    out = []
    for k, es in tracks.items():
        # A cycle that is running or still to come is already known; no prediction needed.
        live = False
        for e in es:
            if e["confidence"] in ("confirmed", "advert"):
                last = parse_date(e["closes"]) or parse_date(e["opens"])
                if last and last >= today_:
                    live = True
        if live:
            continue
        obs = {}

        def add_obs(o, c, src):
            cur = obs.get(o.year)
            if cur is None or o < cur[0]:
                obs[o.year] = (o, c, src)

        for e in es:
            o, c = parse_date(e["opens"]), parse_date(e["closes"])
            if o and e["confidence"] in ("confirmed", "advert"):
                add_obs(o, c, "your watchlist (%s)" % ("confirmed by you" if e["confidence"] == "confirmed" else "from an advert"))
        if len(by_grp[k[0]]) == 1:
            for m in confirmed.get(k[0], []):
                o, c = parse_date(m["posted"]), parse_date(m["closing"])
                if o:
                    add_obs(o, c, "advert you confirmed (%s)" % m["site"])
        if not obs:
            continue
        have_years = {parse_date(e["opens"]).year for e in es if parse_date(e["opens"])}
        offs = [_ref_yday(o) for (o, c, s) in obs.values()]
        durs = [(c - o).days for (o, c, s) in obs.values() if c and c >= o]
        med = statistics.median_low(offs)
        ref = dt.date(2001, 1, 1) + dt.timedelta(days=med - 1)
        target = None
        for y in (today_.year, today_.year + 1, today_.year + 2):
            if y in obs or y in have_years:
                continue
            d = _safe_date(y, ref.month, ref.day)
            if d >= today_ - dt.timedelta(days=45):
                target = d
                break
        if target is None:
            continue
        cycles = len(obs)
        if cycles == 1:
            strength = "one cycle only - not a pattern yet"
        elif cycles == 2:
            strength = "2 cycles - a rough pattern"
        else:
            strength = "%d cycles" % cycles
        exp_close = ""
        if durs:
            exp_close = (target + dt.timedelta(days=statistics.median_low(durs))).isoformat()
        out.append({
            "track": "%s|%s" % k, "grp": k[0], "name": es[0]["name"], "scheme": es[0].get("scheme") or "",
            "expected_open": target.isoformat(), "expected_close": exp_close, "cycles": cycles,
            "strength": strength, "spread_days": max(offs) - min(offs), "estimate": True,
            "already_due": target < today_, "entry_ids": [e["id"] for e in es],
            "evidence": [{"year": y, "opens": v[0].isoformat(), "closes": iso(v[1]), "source": v[2]}
                         for y, v in sorted(obs.items())]})
    out.sort(key=lambda p: p["expected_open"])
    return out


def entry_views(own, applied_set=None):
    today_ = today()
    settings = get_settings(own)
    entries = load_entries(own)
    confirmed = load_confirmed(own)
    counts = {}
    for r in own.execute("SELECT grp, status, closed, COUNT(*) AS n FROM matches GROUP BY grp, status, closed"):
        c = counts.setdefault(r["grp"], {"pending": 0, "confirmed": 0, "rejected": 0, "open_confirmed": 0})
        if r["status"] in c:
            c[r["status"]] += r["n"]
        if r["status"] == "confirmed" and not r["closed"]:
            c["open_confirmed"] += r["n"]
    applied_groups = set()
    if applied_set:
        for g, ms in confirmed.items():
            if any((m["site"], m["job_id"]) in applied_set for m in ms):
                applied_groups.add(g)
    preds = compute_predictions(entries, confirmed, today_)
    views = []
    for e in entries:
        grp = norm_name(e["name"])
        stage, note = stage_for(e, today_, settings["close_days"], grp in applied_groups)
        dstage = _derived_stage(e, today_, settings["close_days"])[0]
        o, c = parse_date(e["opens"]), parse_date(e["closes"])
        cl = _load_checklist(e["checklist"])
        done = sum(1 for k, _ in CHECKLIST if cl.get(k))
        views.append({
            "id": e["id"], "uid": e["uid"], "name": e["name"], "aliases": e["aliases"], "grp": grp,
            "sector": e["sector"] or "", "scheme": e["scheme"] or "", "cycle_year": e["cycle_year"],
            "opens": e["opens"] or "", "closes": e["closes"] or "", "stage": stage, "stage_note": note,
            "stage_dates": dstage, "stage_override": e["stage_override"] or "",
            "confidence": e["confidence"], "estimate": e["confidence"] == "estimate",
            "source_url": e["source_url"] or "", "notes": e["notes"] or "", "seed": bool(e["seed_id"]),
            "checklist": {k: bool(cl.get(k)) for k, _ in CHECKLIST}, "checklist_done": done,
            "checklist_total": len(CHECKLIST),
            "days_to_open": (o - today_).days if o else None,
            "days_to_close": (c - today_).days if c else None,
            "track": "%s|%s" % (grp, re.sub(r"\s+", " ", (e["scheme"] or "").strip().lower())),
            "matches": counts.get(grp, {"pending": 0, "confirmed": 0, "rejected": 0, "open_confirmed": 0})})
    return views, preds, settings, today_


def entries_payload(app):
    own = app.db()
    try:
        tools = Tools(app)
        try:
            applied = tools.applied_set()
        finally:
            tools.close()
        views, preds, settings, today_ = entry_views(own, applied)
    finally:
        own.close()
    return {"today": today_.isoformat(), "entries": views, "predictions": preds, "settings": settings,
            "checklist": [{"key": k, "label": l} for k, l in CHECKLIST]}


# ---------------------------------------------------------------------------
# Alerts
# ---------------------------------------------------------------------------
def compute_alerts(own, views, preds, settings, today_):
    out = []
    names = {}
    for v in views:
        names.setdefault(v["grp"], v["name"])

    def add(kind, key, level, title, detail, date="", estimate=False, entry_id=None):
        out.append({"kind": kind, "key": key, "level": level, "title": title, "detail": detail,
                    "date": date, "estimate": estimate, "entry_id": entry_id})

    rows = own.execute("SELECT grp, COUNT(*) AS n, MAX(id) AS mx FROM matches "
                       "WHERE status='pending' AND seen=0 GROUP BY grp").fetchall()
    if rows:
        total = sum(r["n"] for r in rows)
        mx = max(r["mx"] for r in rows)
        who = ", ".join("%s (%d)" % (names.get(r["grp"], r["grp"]), r["n"]) for r in rows[:6])
        add("new_match", "new:%d" % mx, "info",
            "%d new possible match%s to review" % (total, "" if total == 1 else "es"), who)
    applied_grps = {v["grp"] for v in views if v["stage"] == "applied"}
    for v in views:
        if v["stage"] in ("applied", "closed"):
            continue
        o, c = parse_date(v["opens"]), parse_date(v["closes"])
        est = v["estimate"]
        label = v["name"] + (" - " + v["scheme"] if v["scheme"] else "")
        if o and not est and v["stage"] == "not open" and today_ < o <= today_ + dt.timedelta(days=settings["open_days"]):
            d = (o - today_).days
            add("opens_soon", "opens:%s:%s" % (v["uid"], o), "info",
                "%s opens in %s" % (label, plural(d, "day")), "Opening date %s" % o.isoformat(), o.isoformat(), False, v["id"])
        if c and not est and v["stage"] in ("open", "closing soon") and today_ <= c <= today_ + dt.timedelta(days=settings["close_days"]):
            d = (c - today_).days
            when = "today" if d == 0 else "in %s" % plural(d, "day")
            add("closes_soon", "closes:%s:%s" % (v["uid"], c), "urgent" if d <= 3 else "warn",
                "%s closes %s" % (label, when), "Closing date %s" % c.isoformat(), c.isoformat(), False, v["id"])
        if o and est and today_ <= o <= today_ + dt.timedelta(days=settings["expect_days"]):
            add("expected_open", "estopen:%s:%s" % (v["uid"], o), "info",
                "%s: estimated to open around %s" % (label, o.isoformat()),
                "This date is your own estimate, not confirmed.", o.isoformat(), True, v["id"])
    for p in preds:
        d0 = parse_date(p["expected_open"])
        if d0 and today_ - dt.timedelta(days=45) <= d0 <= today_ + dt.timedelta(days=settings["expect_days"]):
            label = p["name"] + (" - " + p["scheme"] if p["scheme"] else "")
            ev = ", ".join(e["opens"] for e in p["evidence"])
            if p["already_due"]:
                title = "%s: was expected to open around %s" % (label, p["expected_open"])
                detail = "Nothing recorded yet - worth checking the site. Estimate from %s (%s)." % (plural(p["cycles"], "cycle"), ev)
            else:
                title = "%s: expected to open around %s" % (label, p["expected_open"])
                detail = "Estimate from %s (%s): %s." % (plural(p["cycles"], "cycle"), ev, p["strength"])
            add("expected_open", "pred:%s:%s" % (p["track"], p["expected_open"]), "info", title, detail,
                p["expected_open"], True, p["entry_ids"][0] if p["entry_ids"] else None)
    for r in own.execute("SELECT id, grp, title, company, closing FROM matches "
                         "WHERE status='confirmed' AND closed=0 AND closing!=''"):
        c = parse_date(r["closing"])
        if c and today_ <= c <= today_ + dt.timedelta(days=settings["close_days"]) and r["grp"] not in applied_grps:
            d = (c - today_).days
            when = "today" if d == 0 else "in %s" % plural(d, "day")
            add("closes_soon", "mclose:%d:%s" % (r["id"], c), "urgent" if d <= 3 else "warn",
                "%s (%s) closes %s" % (r["title"] or "Advert", names.get(r["grp"], r["company"]), when),
                "Confirmed advert, closing %s" % c.isoformat(), c.isoformat())
    weight = {"urgent": 0, "warn": 1, "info": 2}
    out.sort(key=lambda a: (weight.get(a["level"], 3), a["date"] or "9999"))
    return out


def alerts_payload(app):
    own = app.db()
    try:
        views, preds, settings, today_ = entry_views(own)
        alerts = compute_alerts(own, views, preds, settings, today_)
        m = {r["status"]: r["n"] for r in own.execute("SELECT status, COUNT(*) AS n FROM matches GROUP BY status")}
        unseen = own.execute("SELECT COUNT(*) FROM matches WHERE status='pending' AND seen=0").fetchone()[0]
        last = own.execute("SELECT at, new_count FROM checks ORDER BY id DESC LIMIT 1").fetchone()
    finally:
        own.close()
    return {"alerts": alerts, "matches": {"pending": m.get("pending", 0), "confirmed": m.get("confirmed", 0),
                                          "rejected": m.get("rejected", 0), "unseen": unseen},
            "last_check": dict(last) if last else None}


def notify_mac(title, text):
    """Optional macOS notification.  Text is passed as separate arguments (never into the script)."""
    if sys.platform != "darwin":
        return False
    try:
        subprocess.run(["osascript", "-e", "on run argv", "-e",
                        "display notification (item 1 of argv) with title (item 2 of argv)",
                        "-e", "end run", "\u2022 " + text[:220], title],
                       check=False, timeout=15, capture_output=True)
        return True
    except (OSError, subprocess.SubprocessError):
        return False


def send_notifications(own, alerts):
    fresh = []
    for a in alerts:
        if own.execute("SELECT 1 FROM notified WHERE k=?", (a["key"],)).fetchone() is None:
            fresh.append(a)
    if not fresh:
        return 0
    text = "; ".join(a["title"] for a in fresh[:3])
    if len(fresh) > 3:
        text += " (+%d more)" % (len(fresh) - 3)
    sent = notify_mac("Graduate Scheme Radar", text)
    if sent:
        for a in fresh:
            own.execute("INSERT OR REPLACE INTO notified(k, at) VALUES(?,?)", (a["key"], now_str()))
        own.commit()
    return len(fresh) if sent else 0


def summary_payload(app):
    own = app.db()
    try:
        views, preds, settings, today_ = entry_views(own)
        alerts = compute_alerts(own, views, preds, settings, today_)
        pend = own.execute("SELECT COUNT(*) FROM matches WHERE status='pending'").fetchone()[0]
        unseen = own.execute("SELECT COUNT(*) FROM matches WHERE status='pending' AND seen=0").fetchone()[0]
    finally:
        own.close()
    closes = [a for a in alerts if a["kind"] == "closes_soon"]
    opens = [a for a in alerts if a["kind"] == "opens_soon"]
    est = [a for a in alerts if a["kind"] == "expected_open"]
    return {"cards": [
        {"title": "New matches", "value": str(unseen), "detail": "%d waiting for your review" % pend, "path": "/#matches"},
        {"title": "Closing soon", "value": str(len(closes)),
         "detail": closes[0]["title"] if closes else "Nothing closes in the next %d days" % settings["close_days"],
         "path": "/#today"},
        {"title": "Opening soon", "value": str(len(opens)),
         "detail": (opens[0]["title"] if opens else "Nothing confirmed to open in the next %d days" % settings["open_days"])
                   + (" (+%d estimated)" % len(est) if est else ""),
         "path": "/#calendar"}]}


# ---------------------------------------------------------------------------
# Checking the job databases
# ---------------------------------------------------------------------------
DETAIL_COLS = ("title", "company", "location", "posted_date", "closing_date", "job_url", "apply_url", "first_seen")


def fetch_detail(con, cols, rowid=None, src=None, job_id=None):
    want = [c for c in DETAIL_COLS if c in cols]
    if not want:
        return {}
    if rowid:
        where, args = "WHERE rowid=?", (rowid,)
    elif src is not None:
        where, args = "WHERE source=? AND job_id=?", (src, job_id)
    else:
        where, args = "WHERE job_id=?", (job_id,)
    r = con.execute("SELECT %s FROM jobs %s LIMIT 1" % (",".join(want), where), args).fetchone()
    return dict(zip(want, r)) if r else None


def closed_state(con, has_jo, job_id, closing):
    d = parse_date(closing)
    if d and d < today():
        return 1, "closing date has passed"
    if has_jo:
        r = con.execute("SELECT 1 FROM job_order WHERE job_id=? LIMIT 1", (job_id,)).fetchone()
        if r is None:
            return 1, "no longer on the site's latest list"
    return 0, ""


def scan_source(own, src, matcher, tools, full, check_id):
    key, label, path = src["key"], src["label"], src["path"]
    res = {"key": key, "label": label, "status": "ok", "detail": "", "scanned": 0, "candidates": 0,
           "new": [], "mode": ""}
    if not path or not os.path.isfile(path):
        res["status"] = "not found"
        return res
    con = None
    try:
        con = open_ro(path)
        cols = table_cols(con, "jobs")
        if not cols:
            res["status"] = "no jobs table"
            return res
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        has_jo = "job_order" in tables and con.execute("SELECT 1 FROM job_order LIMIT 1").fetchone() is not None
        use_rowid = True
        try:
            maxrow = con.execute("SELECT max(rowid) FROM jobs").fetchone()[0] or 0
        except sqlite3.OperationalError as e:
            if "no such column" in str(e).lower():
                use_rowid, maxrow = False, 0
            else:
                raise
        sig = matcher.signature()
        st = own.execute("SELECT * FROM scan_state WHERE site=?", (key,)).fetchone()
        full_at = parse_date(st["full_at"]) if st else None
        do_full = bool(full or not use_rowid or st is None or st["signature"] != sig
                       or maxrow < (st["max_rowid"] or 0) or full_at is None
                       or (today() - full_at).days >= FULL_RESCAN_DAYS)
        start = 0 if do_full else (st["max_rowid"] or 0)
        res["mode"] = "everything" if do_full else "new rows only"
        has_src_col = "source" in cols
        cands = []
        if do_full or maxrow > start:
            if use_rowid:
                q = "SELECT rowid, %s, job_id, title, company FROM jobs WHERE rowid > ? ORDER BY rowid" % ("source" if has_src_col else "''")
                cur = con.execute(q, (start,))
            else:
                cur = con.execute("SELECT 0, %s, job_id, title, company FROM jobs" % ("source" if has_src_col else "''"))
            for rowid, srcv, job_id, title, company in cur:
                res["scanned"] += 1
                grp = matcher.group_for(company)
                if grp is None or job_id is None:
                    continue
                job_id = str(job_id)
                words = looks_like_grad(title)
                why = ""
                if words:
                    why = "title words: " + ", ".join(words)
                else:
                    lv = tools.level(key, job_id) if tools else None
                    if lv in SCORE_LEVELS:
                        why = "your scoring tool marks it level: " + lv
                if why:
                    cands.append((rowid, srcv, job_id, grp, why))
        known = {r["job_id"] for r in own.execute("SELECT job_id FROM matches WHERE site=?", (key,))}
        known_before = set(known)
        now = now_str()
        for rowid, srcv, job_id, grp, why in cands:
            res["candidates"] += 1
            if job_id in known:
                continue
            d = fetch_detail(con, cols, rowid=rowid, src=srcv, job_id=job_id)
            if d is None:
                continue
            closing = iso(parse_date(d.get("closing_date")))
            closed, cwhy = closed_state(con, has_jo, job_id, closing)
            cur2 = own.execute(
                "INSERT OR IGNORE INTO matches(site, job_id, src, grp, title, company, location, job_url, apply_url, "
                "posted, closing, first_seen, why, closed, closed_why, status, seen, found_at, check_id) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'pending',0,?,?)",
                (key, job_id, clean(srcv), grp, clean(d.get("title"), 300), clean(d.get("company"), 200),
                 clean(d.get("location"), 300), clean(d.get("job_url"), 600), clean(d.get("apply_url"), 600),
                 iso(parse_date(d.get("posted_date"))), closing, clean(d.get("first_seen"), 40), why,
                 closed, cwhy, now, check_id))
            if cur2.rowcount:
                known.add(job_id)
                res["new"].append({"site": key, "label": label, "job_id": job_id, "grp": grp,
                                   "title": clean(d.get("title"), 300), "company": clean(d.get("company"), 200)})
        # Refresh adverts we already know (closing dates move, adverts disappear).
        rows = own.execute("SELECT id, src, job_id, posted, closing FROM matches WHERE site=? AND status!='rejected' "
                           "ORDER BY id DESC LIMIT 4000", (key,)).fetchall()
        for r in rows:
            if r["job_id"] not in known_before:
                continue
            d = fetch_detail(con, cols, src=r["src"] if has_src_col else None, job_id=r["job_id"])
            if d is None:
                own.execute("UPDATE matches SET closed=1, closed_why=? WHERE id=?", ("no longer listed", r["id"]))
                continue
            closing = iso(parse_date(d.get("closing_date"))) or r["closing"]
            posted = iso(parse_date(d.get("posted_date"))) or r["posted"]
            closed, cwhy = closed_state(con, has_jo, r["job_id"], closing)
            own.execute("UPDATE matches SET closing=?, posted=?, closed=?, closed_why=? WHERE id=?",
                        (closing, posted, closed, cwhy, r["id"]))
        new_full_at = today().isoformat() if do_full else (st["full_at"] if st else "")
        own.execute("INSERT OR REPLACE INTO scan_state(site, max_rowid, signature, full_at, last_at, status, detail) "
                    "VALUES(?,?,?,?,?,?,?)", (key, maxrow, sig, new_full_at, now, "ok", ""))
        own.commit()
    except sqlite3.OperationalError as e:
        own.rollback()
        msg = str(e).lower()
        res["status"] = "locked" if ("locked" in msg or "busy" in msg) else "error"
        res["detail"] = str(e)[:200]
        res["new"] = []
    except sqlite3.DatabaseError as e:
        own.rollback()
        res["status"] = "unreadable"
        res["detail"] = str(e)[:200]
        res["new"] = []
    finally:
        if con is not None:
            con.close()
    if res["status"] not in ("ok", "not found"):
        own.execute("UPDATE scan_state SET status=?, detail=?, last_at=? WHERE site=?",
                    (res["status"], res["detail"], now_str(), key))
        own.commit()
    return res


def run_check(app, full=False, progress=None, notify=False):
    t0 = time.perf_counter()
    app.sources = load_sources(app.scripts)
    own = app.db()
    try:
        entries = load_entries(own)
        matcher = Matcher(entries)
        result = {"at": now_str(), "full": bool(full), "sources": [], "new": [], "new_count": 0,
                  "watched": len(matcher.groups), "conflicts": matcher.conflicts[:10], "elapsed": 0.0, "note": ""}
        if not matcher.map:
            result["note"] = "Your watchlist is empty, so there is nothing to look for yet."
            check_id = own.execute("INSERT INTO checks(at, new_count, summary) VALUES(?,0,'')", (result["at"],)).lastrowid
            own.commit()
        else:
            keep = list(matcher.groups)
            own.execute("DELETE FROM matches WHERE status='pending' AND grp NOT IN (%s)" % ",".join("?" * len(keep)), keep)
            own.commit()
            check_id = own.execute("INSERT INTO checks(at, new_count, summary) VALUES(?,0,'')", (result["at"],)).lastrowid
            own.commit()
            tools = Tools(app)
            try:
                for src in app.sources:
                    if progress:
                        progress(src["key"], src["label"], "scanning")
                    r = scan_source(own, src, matcher, tools, full, check_id)
                    if progress:
                        progress(src["key"], src["label"], r["status"])
                    result["new"].extend(r.pop("new"))
                    result["sources"].append(r)
            finally:
                tools.close()
        result["new_count"] = len(result["new"])
        result["new"] = result["new"][:300]
        result["elapsed"] = round(time.perf_counter() - t0, 2)
        own.execute("UPDATE checks SET new_count=?, summary=? WHERE id=?",
                    (result["new_count"], json.dumps({"elapsed": result["elapsed"]}), check_id))
        own.commit()
        settings = get_settings(own)
        if notify or settings["notify"]:
            views, preds, st2, today_ = entry_views(own)
            result["notified"] = send_notifications(own, compute_alerts(own, views, preds, st2, today_))
        return result
    finally:
        own.close()


# ---------------------------------------------------------------------------
# Matches
# ---------------------------------------------------------------------------
def list_matches(app, status="pending", limit=1500):
    if status not in ("pending", "confirmed", "rejected"):
        status = "pending"
    own = app.db()
    try:
        names = {}
        for e in load_entries(own):
            names.setdefault(norm_name(e["name"]), e["name"])
        counts = {r["status"]: r["n"] for r in own.execute("SELECT status, COUNT(*) AS n FROM matches GROUP BY status")}
        rows = own.execute("SELECT * FROM matches WHERE status=? ORDER BY closed ASC, id DESC LIMIT ?", (status, limit)).fetchall()
    finally:
        own.close()
    labels = {s["key"]: s["label"] for s in app.sources}
    tools = Tools(app)
    out = []
    try:
        for r in rows:
            out.append({
                "id": r["id"], "site": r["site"], "site_label": labels.get(r["site"], r["site"]),
                "job_id": r["job_id"], "grp": r["grp"], "employer": names.get(r["grp"], r["grp"]),
                "title": r["title"], "company": r["company"], "location": r["location"],
                "url": safe_http(r["job_url"]), "apply_url": safe_http(r["apply_url"]),
                "posted": r["posted"], "closing": r["closing"], "first_seen": r["first_seen"],
                "why": r["why"], "closed": bool(r["closed"]), "closed_why": r["closed_why"],
                "status": r["status"], "seen": bool(r["seen"]), "found_at": r["found_at"],
                "score": tools.score(r["site"], r["job_id"]),
                "shortlisted": tools.shortlisted(r["site"], r["job_id"]),
                "desk_status": tools.desk_status(r["site"], r["job_id"])})
        scored_at = tools.scored_at()
        have_scores = tools.scores is not None
    finally:
        tools.close()
    return {"matches": out, "counts": {"pending": counts.get("pending", 0), "confirmed": counts.get("confirmed", 0),
                                       "rejected": counts.get("rejected", 0)},
            "scored_at": scored_at, "have_scores": have_scores, "limited": len(rows) >= limit}


def apply_match_to_entry(own, match_id, entry_id=None):
    m = own.execute("SELECT * FROM matches WHERE id=?", (match_id,)).fetchone()
    if not m:
        return []
    group = [e for e in load_entries(own) if norm_name(e["name"]) == m["grp"]]
    target = None
    if entry_id:
        target = next((e for e in group if e["id"] == int(entry_id)), None)
    if target is None and group:
        target = sorted(group, key=lambda e: (e["cycle_year"] or 0, e["opens"] or "", e["id"]))[-1]
    msgs = []
    o, c = iso(parse_date(m["posted"])), iso(parse_date(m["closing"]))
    if target is None:
        eid = save_entry(own, {"name": m["company"] or m["grp"], "scheme": m["title"], "opens": o, "closes": c,
                               "confidence": "advert" if (o or c) else "estimate",
                               "source_url": safe_http(m["job_url"])})
        return ["Created a new watchlist entry from this advert."]
    data = {k: target[k] for k in ("name", "aliases", "sector", "scheme", "cycle_year", "opens", "closes",
                                   "stage_override", "source_url", "confidence", "notes")}
    changed = False
    protect = target["confidence"] == "confirmed"
    for field, val, label in (("opens", o, "opening"), ("closes", c, "closing")):
        if not val:
            continue
        if not target[field] or not protect:
            if target[field] != val:
                data[field] = val
                changed = True
        elif target[field] != val:
            msgs.append("Kept your confirmed %s date (%s); the advert says %s." % (label, target[field], val))
    if changed and not protect:
        data["confidence"] = "advert"
    if not data["source_url"] and safe_http(m["job_url"]):
        data["source_url"] = safe_http(m["job_url"])
        changed = True
    if changed:
        if data["opens"] and data["closes"] and data["opens"] > data["closes"]:
            msgs.append("The advert's dates were not used because they clash with the dates already stored.")
        else:
            save_entry(own, data, target["id"])
            msgs.append("Updated '%s' from the advert (dates marked 'from an advert')." % target["name"])
    return msgs


def decide_matches(own, ids, decision, apply_dates=False, entry_id=None):
    if decision not in ("pending", "confirmed", "rejected"):
        raise ValueError("Unknown decision.")
    try:
        ids = [int(i) for i in ids][:2000]
    except (TypeError, ValueError):
        raise ValueError("Bad match id.")
    now = now_str()
    for i in ids:
        own.execute("UPDATE matches SET status=?, decided_at=?, seen=1 WHERE id=?", (decision, now, i))
    own.commit()
    msgs = []
    if decision == "confirmed" and apply_dates and len(ids) == 1:
        msgs = apply_match_to_entry(own, ids[0], entry_id)
    return msgs


def mark_seen(own, ids=None):
    if ids:
        for i in ids:
            own.execute("UPDATE matches SET seen=1 WHERE id=?", (int(i),))
    else:
        own.execute("UPDATE matches SET seen=1 WHERE status='pending'")
    own.commit()


def lookup_job(app, site, job_id):
    site, job_id = clean(site), clean(job_id)
    src = next((s for s in app.sources if s["key"] == site), None)
    if not src:
        raise ValueError("The radar does not know a source called '%s'." % site[:40])
    if not os.path.isfile(src["path"]):
        raise ValueError("The %s database was not found." % src["label"])
    try:
        con = open_ro(src["path"])
    except sqlite3.Error:
        raise ValueError("The %s database could not be opened." % src["label"])
    try:
        cols = table_cols(con, "jobs")
        guesses = []
        if "source" in cols:
            r = con.execute("SELECT source FROM jobs LIMIT 1").fetchone()
            guesses = [g for g in (r[0] if r else None, site, src["label"]) if g]
        d, found_src = None, ""
        for g in guesses:
            d = fetch_detail(con, cols, src=g, job_id=job_id)
            if d:
                found_src = g
                break
        if not d:
            d = fetch_detail(con, cols, job_id=job_id)
    except sqlite3.Error:
        raise ValueError("The database is busy or unreadable just now. Please try again in a moment.")
    finally:
        con.close()
    if not d:
        raise ValueError("That advert was not found in %s." % src["label"])
    tools = Tools(app)
    try:
        extra = {"score": tools.score(site, job_id), "shortlisted": tools.shortlisted(site, job_id),
                 "desk_status": tools.desk_status(site, job_id)}
    finally:
        tools.close()
    out = {"site": site, "site_label": src["label"], "job_id": job_id, "src": found_src,
           "title": clean(d.get("title"), 300), "company": clean(d.get("company"), 200),
           "location": clean(d.get("location"), 300), "posted": iso(parse_date(d.get("posted_date"))),
           "closing": iso(parse_date(d.get("closing_date"))), "url": safe_http(d.get("job_url")),
           "apply_url": safe_http(d.get("apply_url"))}
    out.update(extra)
    return out


def company_lookup(app, name):
    name = clean(name, 200)
    own = app.db()
    try:
        entries = load_entries(own)
    finally:
        own.close()
    k = norm_name(name)
    hits = []
    for e in entries:
        if k and k in {norm_name(x) for x in [e["name"]] + e["aliases"]}:
            hits.append({"id": e["id"], "name": e["name"], "scheme": e["scheme"], "cycle_year": e["cycle_year"]})
    return {"name": name, "watched": hits}


def add_from_job(app, data):
    job = lookup_job(app, data.get("site"), data.get("job_id"))
    form = dict(data)
    company = job["company"]
    form["name"] = clean(data.get("name")) or company
    form["scheme"] = clean(data.get("scheme")) if "scheme" in data else job["title"]
    if "opens" not in data:
        form["opens"] = job["posted"]
    if "closes" not in data:
        form["closes"] = job["closing"]
    if not clean(data.get("source_url")):
        form["source_url"] = job["url"] or job["apply_url"]
    if not clean(data.get("confidence")):
        form["confidence"] = "advert" if (form.get("opens") or form.get("closes")) else "estimate"
    aliases = parse_alias_input(data.get("aliases"))
    if company and norm_name(company) != norm_name(form["name"]) and company not in aliases:
        aliases.append(company)
    form["aliases"] = aliases
    own = app.db()
    try:
        eid = save_entry(own, form)
        grp = norm_name(form["name"])
        now = now_str()
        own.execute("INSERT OR IGNORE INTO matches(site, job_id, src, grp, title, company, location, job_url, apply_url, "
                    "posted, closing, first_seen, why, closed, closed_why, status, seen, found_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,'','added by hand',0,'','confirmed',1,?)",
                    (job["site"], job["job_id"], job["src"], grp, job["title"], company, job["location"],
                     job["url"], job["apply_url"], job["posted"], job["closing"], now))
        own.execute("UPDATE matches SET status='confirmed', grp=?, seen=1 WHERE site=? AND job_id=?",
                    (grp, job["site"], job["job_id"]))
        own.commit()
    finally:
        own.close()
    return eid


# ---------------------------------------------------------------------------
# Insights
# ---------------------------------------------------------------------------
def _clash(cur):
    return {"from": cur[0][0].isoformat(), "to": cur[-1][0].isoformat(),
            "items": [{"id": v["id"], "name": v["name"], "scheme": v["scheme"], "closes": v["closes"],
                       "estimate": v["estimate"]} for c, v in cur]}


def compute_insights(views, preds, today_):
    horizon = today_ + dt.timedelta(days=200)
    items = []
    for v in views:
        c = parse_date(v["closes"])
        if not c or c < today_ or c > horizon or v["stage"] in ("applied", "closed"):
            continue
        items.append((c, v))
    items.sort(key=lambda x: (x[0], x[1]["name"]))
    clashes, cur = [], []
    for it in items:
        if cur and (it[0] - cur[-1][0]).days <= 3:
            cur.append(it)
        else:
            if len(cur) > 1:
                clashes.append(_clash(cur))
            cur = [it]
    if len(cur) > 1:
        clashes.append(_clash(cur))
    by_entry = {}
    for p in preds:
        for i in p["entry_ids"]:
            by_entry[i] = p
    missed = []
    for v in views:
        if v["stage"] == "closed":
            missed.append({"id": v["id"], "name": v["name"], "scheme": v["scheme"], "cycle_year": v["cycle_year"],
                           "opens": v["opens"], "closes": v["closes"], "confidence": v["confidence"],
                           "returns": by_entry.get(v["id"])})
    missed.sort(key=lambda m: m["closes"] or "", reverse=True)
    return {"clashes": clashes, "missed": missed, "due_unrecorded": [p for p in preds if p["already_due"]],
            "patterns": preds}


def insights_payload(app):
    own = app.db()
    try:
        tools = Tools(app)
        try:
            applied = tools.applied_set()
        finally:
            tools.close()
        views, preds, settings, today_ = entry_views(own, applied)
    finally:
        own.close()
    return compute_insights(views, preds, today_)


# ---------------------------------------------------------------------------
# Sources page
# ---------------------------------------------------------------------------
def sources_payload(app):
    app.sources = load_sources(app.scripts)
    own = app.db()
    try:
        states = {r["site"]: dict(r) for r in own.execute("SELECT * FROM scan_state")}
        settings = get_settings(own)
    finally:
        own.close()
    out = []
    for s in app.sources:
        found = bool(s["path"]) and os.path.isfile(s["path"])
        size = 0
        if found:
            try:
                size = os.path.getsize(s["path"])
            except OSError:
                pass
        st = states.get(s["key"], {})
        out.append({"key": s["key"], "label": s["label"], "path": s["path"], "origin": s["origin"], "found": found,
                    "size": size, "last_at": st.get("last_at") or "", "status": st.get("status") or "",
                    "detail": st.get("detail") or "", "rows_seen": st.get("max_rowid") or 0,
                    "full_at": st.get("full_at") or ""})
    tp = tool_paths(app.scripts)
    tools = Tools(app)
    try:
        scored_at = tools.scored_at()
    finally:
        tools.close()
    return {"sources": out, "settings": settings, "scored_at": scored_at,
            "tools": {k: os.path.isfile(str(p)) for k, p in tp.items()}}


# ---------------------------------------------------------------------------
# Seeds
# ---------------------------------------------------------------------------
def seed_list(own):
    from seeds import SEEDS
    states = {r["seed_id"]: r["state"] for r in own.execute("SELECT seed_id, state FROM seed_state")}
    return [dict(s, state=states.get(s["id"], "new")) for s in SEEDS]


def seed_add(own, ids):
    from seeds import SEEDS
    by = {s["id"]: s for s in SEEDS}
    states = {r["seed_id"]: r["state"] for r in own.execute("SELECT seed_id, state FROM seed_state")}
    n = 0
    for i in ids:
        s = by.get(i)
        if not s or states.get(i) == "added":
            continue
        save_entry(own, {"name": s["name"], "aliases": s["aliases"], "sector": s["sector"], "scheme": s["scheme"],
                         "confidence": "estimate", "source_url": s.get("url", ""),
                         "notes": "Seed entry: no dates filled in. Check the employer's careers page and add them yourself. "
                                  + s.get("note", ""), "seed_id": i})
        own.execute("INSERT OR REPLACE INTO seed_state(seed_id, state) VALUES(?,?)", (i, "added"))
        n += 1
    own.commit()
    return n


def seed_set_state(own, seed_id, state):
    if state == "new":
        own.execute("DELETE FROM seed_state WHERE seed_id=?", (seed_id,))
    else:
        own.execute("INSERT OR REPLACE INTO seed_state(seed_id, state) VALUES(?,?)", (seed_id, state))
    own.commit()


# ---------------------------------------------------------------------------
# CSV import / export
# ---------------------------------------------------------------------------
CSV_FIELDS = ["uid", "name", "aliases", "sector", "scheme", "cycle_year", "opens", "closes", "stage",
              "source_url", "confidence", "notes"]
_SYN = {"employer": "name", "company": "name", "organisation": "name", "organization": "name",
        "scheme_name": "scheme", "programme": "scheme", "cycle": "cycle_year", "year": "cycle_year",
        "open": "opens", "opening": "opens", "opening_date": "opens", "opens_on": "opens",
        "close": "closes", "closing": "closes", "closing_date": "closes", "deadline": "closes",
        "url": "source_url", "link": "source_url", "source": "source_url", "source_link": "source_url",
        "how_sure": "confidence", "other_spellings": "aliases", "alternate_names": "aliases",
        "other_names": "aliases"}


def _csv_safe(x):
    s = "" if x is None else str(x)
    if s and s[0] in "=+-@\t\r":
        return "'" + s
    return s


def _csv_unsafe(s):
    if len(s) > 1 and s[0] == "'" and s[1] in "=+-@\t\r":
        return s[1:]
    return s


def export_csv(own):
    views = entry_views(own)[0]
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(CSV_FIELDS)
    for v in views:
        w.writerow([_csv_safe(x) for x in [
            v["uid"], v["name"], "; ".join(v["aliases"]), v["sector"], v["scheme"], v["cycle_year"] or "",
            v["opens"], v["closes"], v["stage_override"] or v["stage_dates"], v["source_url"], v["confidence"],
            v["notes"]]])
    return "\ufeff" + buf.getvalue()


def _norm_conf(s):
    s = clean(s).lower()
    if s.startswith("confirm"):
        return "confirmed"
    if "advert" in s:
        return "advert"
    return "estimate"


def import_csv(own, text):
    text = (text or "").lstrip("\ufeff")
    if len(text) > 5000000:
        raise ValueError("That file is too large for an import.")
    first = text.split("\n", 1)[0]
    delim = max([",", ";", "\t"], key=lambda d: first.count(d))
    rdr = csv.reader(io.StringIO(text), delimiter=delim)
    try:
        header = next(rdr)
    except StopIteration:
        raise ValueError("The file is empty.")
    cols = []
    for h in header:
        k = re.sub(r"[^a-z0-9]+", "_", h.strip().lower()).strip("_")
        cols.append(_SYN.get(k, k))
    if "name" not in cols:
        raise ValueError("The first row must be a header with at least a 'name' column.")
    existing = load_entries(own)
    added = updated = skipped = 0
    msgs = []
    for n, row in enumerate(rdr, start=2):
        if not any((c or "").strip() for c in row):
            continue
        d = {cols[i]: _csv_unsafe(row[i].strip()) for i in range(min(len(cols), len(row)))}
        if not clean(d.get("name")):
            skipped += 1
            msgs.append("Row %d: no name, skipped." % n)
            continue
        for f in ("opens", "closes"):
            if clean(d.get(f)) and not parse_date(d.get(f)):
                msgs.append("Row %d: '%s' is not a YYYY-MM-DD date, so the %s date was left blank."
                            % (n, d[f][:20], "opening" if f == "opens" else "closing"))
                d[f] = ""
        d["confidence"] = _norm_conf(d.get("confidence"))
        d["aliases"] = parse_alias_input(d.get("aliases"))
        match = None
        if d.get("uid"):
            match = next((e for e in existing if e["uid"] == d["uid"]), None)
        if match is None:
            match = next((e for e in existing if norm_name(e["name"]) == norm_name(d["name"])
                          and (e["scheme"] or "").strip().lower() == clean(d.get("scheme")).lower()
                          and str(e["cycle_year"] or "") == clean(d.get("cycle_year"))), None)
        d["stage_override"] = "applied" if clean(d.get("stage")).lower() == "applied" else (match["stage_override"] if match else "")
        try:
            if match:
                save_entry(own, d, match["id"])
                updated += 1
            else:
                save_entry(own, d)
                added += 1
            existing = load_entries(own)
        except ValueError as e:
            skipped += 1
            msgs.append("Row %d: %s" % (n, e))
    return {"added": added, "updated": updated, "skipped": skipped, "messages": msgs[:25]}


# ---------------------------------------------------------------------------
# Calendar (.ics)
# ---------------------------------------------------------------------------
UID_DOMAIN = "scheme-radar.local"


def ics_escape(s):
    s = str(s or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
    return re.sub(r"\r\n|\r|\n", lambda m: "\\n", s)


def ics_fold(line):
    if len(line.encode("utf-8")) <= 75:
        return line
    out, cur, curb = [], "", 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if curb + n > 75:
            out.append(cur)
            cur, curb = " " + ch, 1 + n
        else:
            cur += ch
            curb += n
    out.append(cur)
    return "\r\n".join(out)


def build_ics(own):
    views, preds, settings, today_ = entry_views(own)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Graduate Scheme Radar//EN", "CALSCALE:GREGORIAN",
             "METHOD:PUBLISH", "X-WR-CALNAME:Graduate Scheme Radar"]

    def vevent(uid, day, summary, desc, tentative, url, alarms):
        lines.extend(["BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:" + stamp,
                      "DTSTART;VALUE=DATE:" + day.strftime("%Y%m%d"),
                      "DTEND;VALUE=DATE:" + (day + dt.timedelta(days=1)).strftime("%Y%m%d"),
                      "SUMMARY:" + ics_escape(summary), "DESCRIPTION:" + ics_escape(desc),
                      "STATUS:" + ("TENTATIVE" if tentative else "CONFIRMED"), "TRANSP:TRANSPARENT"])
        if safe_http(url):
            lines.append("URL:" + safe_http(url))
        for trig in alarms:
            lines.extend(["BEGIN:VALARM", "TRIGGER:" + trig, "ACTION:DISPLAY",
                          "DESCRIPTION:" + ics_escape(summary), "END:VALARM"])
        lines.append("END:VEVENT")

    conf_text = {"confirmed": "Dates confirmed by you.", "advert": "Dates taken from an advert.",
                 "estimate": "ESTIMATE - these dates are not confirmed."}
    for v in views:
        label = v["name"] + (": " + v["scheme"] if v["scheme"] else "")
        est = v["estimate"]
        pre = "ESTIMATE: " if est else ""
        desc = "\n".join(x for x in [conf_text[v["confidence"]], v["notes"]] if x)
        quiet = v["stage"] in ("applied", "closed")
        for field, word, alarms in (("opens", "opens", ["-PT15H"]), ("closes", "closes", ["-P6DT15H", "-PT15H"])):
            d = parse_date(v[field])
            if not d:
                continue
            vevent("radar-%s-%s@%s" % (v["uid"], field, UID_DOMAIN), d, "%s%s %s" % (pre, label, word), desc,
                   est, v["source_url"], [] if (quiet or d < today_) else alarms)
    for r in own.execute("SELECT id, site, job_id, title, company, closing, job_url FROM matches "
                         "WHERE status='confirmed' AND closed=0 AND closing!=''"):
        d = parse_date(r["closing"])
        if d:
            uid = "radar-job-%s@%s" % (hashlib.sha1(("%s|%s" % (r["site"], r["job_id"])).encode("utf-8")).hexdigest()[:20], UID_DOMAIN)
            vevent(uid, d, "Closes: %s (%s)" % (r["title"], r["company"]), "Advert you confirmed on %s." % r["site"],
                   False, r["job_url"], [] if d < today_ else ["-P6DT15H", "-PT15H"])
    for p in preds:
        d = parse_date(p["expected_open"])
        if not d:
            continue
        label = p["name"] + (": " + p["scheme"] if p["scheme"] else "")
        uid = "radar-pred-%s@%s" % (hashlib.sha1(("%s|%s" % (p["track"], d.year)).encode("utf-8")).hexdigest()[:20], UID_DOMAIN)
        ev = "; ".join("%s opened %s" % (e["year"], e["opens"]) for e in p["evidence"])
        vevent(uid, d, "ESTIMATE: %s expected to open" % label,
               "ESTIMATE from %s (%s). Not confirmed - check the employer's site." % (plural(p["cycles"], "cycle"), ev),
               True, "", [])
    lines.append("END:VCALENDAR")
    return "\r\n".join(ics_fold(l) for l in lines) + "\r\n"
