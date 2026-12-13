"""Mission Control - settings, the list of job databases, and small shared helpers.

Everything you might want to edit lives at the top of this file:
  * EXTRA_SOURCES  - job databases added on top of sources.py
  * TOOLS / JOBS   - your existing tools and the two "run" buttons
"""
import datetime as dt
import html as _html
import importlib.util
import os
import re
import sqlite3
import sys
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent

# --------------------------------------------------------------------------
# EDIT ME: extra job databases.  (key, label, path under site-scraping-scripts)
# They are added unless sources.py already lists the same database file.
# A database that does not exist is simply shown as "not found".
# --------------------------------------------------------------------------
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

DESK_PORT = int(os.environ.get("DESK_PORT", "8513") or 8513)

# Existing tools that can be opened (and started when they are not running).
# folder/args are relative to site-scraping-scripts; each runs from its own folder.
TOOLS = [
    dict(key="finder_all", label="Per-site dashboards", icon="🗂", port=8507,
         folder="finder_all", args=["server.py"], env={},
         note="All the per-site dashboards in one tabbed page"),
    dict(key="relevance", label="Score viewer", icon="🎯", port=8512,
         folder="relevance", args=["view.py", "--port", "8512"], env={},
         note="Browse every score and band"),
    dict(key="desk", label="Application desk", icon="📝", port=DESK_PORT,
         folder="apply", args=["desk.py"], env={"DESK_PORT": str(DESK_PORT)},
         note="CVs and application forms"),
]

# Commands that run to completion (with a live log, one at a time).
JOBS = [
    dict(key="score", label="Re-score all jobs", folder="relevance", args=["score.py"],
         note="Takes a few minutes. Rewrites the relevance scores.", rewrites="relevance/scores.sqlite"),
    dict(key="lifecycle", label="Recompute open / closed", folder=".", args=["lifecycle.py", "update"],
         note="Rewrites the open/closed tracker.", rewrites="lifecycle.sqlite"),
]

STATUSES = ["", "to do", "ready", "applied", "interview", "offer", "rejected", "skip"]
DONE_STATUSES = {"applied", "interview", "offer", "rejected", "skip"}   # no longer "to apply"
MAX_DISK_MB = 600
DESC_CHARS = int(os.environ.get("MC_DESC_CHARS", "300"))   # description text kept for search


class Config:
    def __init__(self, root=None, port=None, today=None):
        self.root_given = bool(root)
        if root:
            self.scripts = Path(root).resolve() / "site-scraping-scripts"
            self.home = self.scripts / "mission_control"      # test data: keep our files with it
        else:
            self.scripts = HERE.parent
            self.home = HERE
        self.static = HERE / "static"
        self.home.mkdir(parents=True, exist_ok=True)
        self.backups = self.home / "backups"
        self.logs = self.home / "logs"
        self.index_path = self.home / "index.sqlite"
        self.mc_path = self.home / "mc.sqlite"
        self.scores_path = self.scripts / "relevance" / "scores.sqlite"
        self.lifecycle_path = self.scripts / "lifecycle.sqlite"
        self.shortlist_path = self.scripts / "shortlist.sqlite"
        self.desk_path = self.scripts / "apply" / "desk.sqlite"
        self.ratings_dir = self.scripts.parent / "user_data"
        self.port = int(port if port is not None else (os.environ.get("MC_PORT") or 8600))
        self._today = today or os.environ.get("MC_TODAY") or None
        self.sources = load_sources(self.scripts)
        self.by_key = {s["key"]: s for s in self.sources}
        self.by_label = {s["label"].lower(): s for s in self.sources}

    # time helpers (a pinned "today" makes tests repeatable)
    def now(self):
        n = dt.datetime.now()
        if self._today:
            d = dt.date.fromisoformat(self._today)
            n = n.replace(year=d.year, month=d.month, day=d.day)
        return n

    def today(self):
        return self.now().date().isoformat()

    def now_str(self):
        return self.now().strftime("%Y-%m-%d %H:%M:%S")

    def label_of(self, key):
        s = self.by_key.get(key)
        return s["label"] if s else key

    def key_of_label(self, label):
        s = self.by_label.get((label or "").strip().lower())
        return s["key"] if s else None


def load_sources(scripts):
    """Sources from sources.py (if present) plus EXTRA_SOURCES. Never raises."""
    out, seen_paths, seen_keys = [], set(), set()

    def norm(p):
        return os.path.normcase(os.path.realpath(str(p)))

    sp = Path(scripts) / "sources.py"
    if sp.is_file():
        old_flag = sys.dont_write_bytecode
        sys.dont_write_bytecode = True               # never leave a __pycache__ in your scripts folder
        try:
            spec = importlib.util.spec_from_file_location("_mc_user_sources", str(sp))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            for key, info in dict(getattr(mod, "SOURCES", {})).items():
                try:
                    path = mod.db_path(key)
                except Exception:
                    path = os.path.join(info.get("dir", ""), info.get("db", ""))
                if not path or key in seen_keys:
                    continue
                out.append(dict(key=str(key), label=str(info.get("label", key)),
                                icon=str(info.get("icon", "") or ""), path=Path(path), origin="sources.py"))
                seen_paths.add(norm(path))
                seen_keys.add(key)
        except Exception as e:                       # a broken sources.py must not stop us
            print("warning: could not read sources.py:", e, file=sys.stderr)
        finally:
            sys.dont_write_bytecode = old_flag
    for key, label, rel in EXTRA_SOURCES:
        p = Path(scripts) / rel
        if norm(p) in seen_paths or key in seen_keys:
            continue
        out.append(dict(key=key, label=label, icon="", path=p, origin="extra"))
        seen_paths.add(norm(p))
        seen_keys.add(key)
    return out


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def ro_connect(path, timeout=5.0):
    """Open a SQLite file strictly read-only."""
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=timeout, check_same_thread=False)
    con.execute("PRAGMA busy_timeout=%d" % int(timeout * 1000))
    return con


def file_sig(path):
    """Cheap change signature for a database: size + mtime of the file and its -wal."""
    parts = []
    for suf in ("", "-wal"):
        try:
            st = os.stat(str(path) + suf)
            parts.append("%d:%d" % (st.st_size, st.st_mtime_ns))
        except OSError:
            parts.append("-")
    return "|".join(parts)


def file_mtime(path):
    best = None
    for suf in ("", "-wal"):
        try:
            m = os.stat(str(path) + suf).st_mtime
            best = m if best is None or m > best else best
        except OSError:
            pass
    return best


def file_size(path):
    try:
        return os.stat(str(path)).st_size
    except OSError:
        return 0


_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean(v):
    """Unknown ('_unknown_', '', NULL) -> None; otherwise a tidy string."""
    if v is None:
        return None
    s = _CTRL.sub("", str(v)).strip()
    if s == "" or s == "_unknown_":
        return None
    return s


_DATE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")
_DT = re.compile(r"^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})(?::(\d{2}))?")


def norm_date(v):
    s = clean(v)
    if not s:
        return None
    m = _DATE.match(s)
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if not (1990 <= y <= 2100 and 1 <= mo <= 12 and 1 <= d <= 31):
        return None
    return "%04d-%02d-%02d" % (y, mo, d)


def norm_dt(v):
    """-> 'YYYY-MM-DD HH:MM:SS'; a bare date means 'sometime that day' (noon)."""
    s = clean(v)
    if not s:
        return None
    m = _DT.match(s)
    if m:
        d = norm_date(s)
        if d:
            return "%s %s:%s:%s" % (d, m.group(4), m.group(5), m.group(6) or "00")
    d = norm_date(s)
    return d + " 12:00:00" if d else None


_TAGS = re.compile(r"<[^>]*>")
_WS = re.compile(r"\s+")
_BLOCK = re.compile(r"(?i)</?(?:p|div|br|li|ul|ol|h[1-6]|tr|table|section)[^>]*>")


def strip_html(s):
    if not s:
        return ""
    return _WS.sub(" ", _html.unescape(_TAGS.sub(" ", str(s)))).strip()


def html_to_text(s):
    """Readable text with paragraph breaks. Returned as plain text; the browser escapes it."""
    if not s:
        return ""
    s = _BLOCK.sub("\n", str(s))
    s = _html.unescape(_TAGS.sub("", s))
    s = _CTRL.sub("", s).replace("\r", "")
    s = re.sub(r"[ \t\xa0]+", " ", s)
    s = re.sub(r"\n\s*\n\s*(\n\s*)+", "\n\n", s)
    return s.strip()


def safe_url(u):
    """Only http/https links are allowed to be clickable."""
    if not u:
        return None
    u = str(u).strip()
    if _CTRL.search(u) or len(u) > 2000:
        return None
    try:
        p = urlparse(u)
    except ValueError:
        return None
    if p.scheme.lower() in ("http", "https") and p.netloc:
        return u
    return None


def days_between(a, b):
    """b - a in days for 'YYYY-MM-DD' strings (None if invalid)."""
    try:
        return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days
    except (TypeError, ValueError):
        return None
