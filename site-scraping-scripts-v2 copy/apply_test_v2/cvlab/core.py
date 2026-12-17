"""Shared helpers for the CV lab: paths, the one database, safe file writes, dates. Standard library only.

Every path is read from the environment when it is used (not when this file loads), so tests can point
everything at a temporary folder and never touch the real files."""
import hashlib
import html
import json
import os
import re
import shutil
import sqlite3
import tempfile
import time
import unicodedata
from datetime import date, datetime
from pathlib import Path

APPLY = Path(__file__).resolve().parent.parent
ROOT = APPLY.parent
UNK = "_unknown_"
esc = html.escape


def db_path():
    return Path(os.environ.get("CVLAB_DB") or APPLY / "cvlab.sqlite")


def data_dir(*sub):
    p = Path(os.environ.get("CVLAB_DATA") or APPLY / "cvlab_data").joinpath(*sub)
    p.mkdir(parents=True, exist_ok=True)
    return p


def applicant_path():
    return Path(os.environ.get("APPLICANT_JSON") or APPLY / "applicant.json")


def settings_path():
    return Path(os.environ.get("CVLAB_SETTINGS") or APPLY / "cvlab_settings.json")


def now():
    return datetime.now().isoformat(timespec="seconds")


def today():
    """Today's date in this computer's own time zone. CVLAB_TODAY lets tests fix it."""
    return os.environ.get("CVLAB_TODAY") or date.today().isoformat()


def norm(s):
    s = unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def sha(*parts, n=16):
    h = hashlib.sha256()
    for p in parts:
        h.update(json.dumps(p, sort_keys=True, ensure_ascii=False).encode("utf-8") if not isinstance(p, (str, bytes)) else (p if isinstance(p, bytes) else p.encode("utf-8")))
        h.update(b"\x1f")
    return h.hexdigest()[:n]


def safe_name(key, limit=60):
    """A file-name-safe piece of a job key. Never use alone: add key_hash() so two keys cannot collide."""
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", unicodedata.normalize("NFKD", key).encode("ascii", "ignore").decode())
    return s.strip("_")[:limit] or "job"


def key_hash(key):
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]


def split_key(key):
    """'<site>:<job id>' - the job id may contain colons, so only the first colon splits."""
    site, _, jid = (key or "").partition(":")
    return site, jid


# ------------------------------------------------------------------ safe files
def atomic_write(path, data):
    """Write to a temp file in the same folder, flush to disk, then replace. A failure (full disk) leaves the old file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    b = data if isinstance(data, bytes) else data.encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(b)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def backup_file(path, keep=30):
    """Copy a file into <folder>/backups/ with the time in its name before changing it. Returns the copy or None."""
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        return None
    d = path.parent / "backups"
    d.mkdir(exist_ok=True)
    dest = d / f"{path.stem}.{datetime.now().strftime('%Y%m%d-%H%M%S-%f')}{path.suffix}"
    shutil.copy2(path, dest)
    old = sorted(d.glob(f"{path.stem}.*{path.suffix}"))
    for p in old[:-keep]:
        try:
            p.unlink()
        except OSError:
            pass
    return dest


def read_json(path, default=None):
    """Read a JSON file. Missing, empty or broken -> default; a broken file is copied aside (never overwritten silently)."""
    path = Path(path)
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return default
    except OSError:
        return default
    if not raw.strip():
        return default
    try:
        return json.loads(raw)
    except ValueError:
        try:
            shutil.copy2(path, path.with_name(path.name + ".broken-" + datetime.now().strftime("%Y%m%d-%H%M%S")))
        except OSError:
            pass
        return default


# ------------------------------------------------------------------ database
SCHEMA = """
CREATE TABLE IF NOT EXISTS statements(
  id TEXT PRIMARY KEY, kind TEXT NOT NULL, section TEXT DEFAULT '', item_id TEXT DEFAULT '',
  text TEXT NOT NULL DEFAULT '', short TEXT DEFAULT '', long TEXT DEFAULT '', tags TEXT DEFAULT '[]', numbers TEXT DEFAULT '[]',
  state TEXT NOT NULL DEFAULT 'unconfirmed', group_id TEXT DEFAULT '', flags TEXT DEFAULT '[]', source TEXT DEFAULT 'manual',
  import_key TEXT UNIQUE, sort INTEGER DEFAULT 0, meta TEXT DEFAULT '{}', confirmed_hash TEXT DEFAULT '',
  created_at TEXT, updated_at TEXT, confirmed_at TEXT);
CREATE TABLE IF NOT EXISTS job_field(key TEXT PRIMARY KEY, field TEXT, by TEXT, word TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS job_pick(key TEXT, statement_id TEXT, mode TEXT, pos INTEGER DEFAULT 0, PRIMARY KEY(key, statement_id));
CREATE TABLE IF NOT EXISTS adverts(key TEXT PRIMARY KEY, text TEXT, source TEXT, method TEXT, fetched_at TEXT, status TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS letters(key TEXT PRIMARY KEY, company TEXT, text TEXT, hash TEXT, approved_at TEXT, statement_ids TEXT, issues TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS answer_bank(id TEXT PRIMARY KEY, title TEXT, kind TEXT, text TEXT, short TEXT, statement_ids TEXT,
  employer TEXT DEFAULT '', locked INTEGER DEFAULT 0, state TEXT DEFAULT 'draft', approved_hash TEXT DEFAULT '', word_limit INTEGER, created_at TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS gap_decisions(term TEXT PRIMARY KEY, decision TEXT, statement_id TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS sent(id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT, company TEXT, title TEXT, sent_at TEXT, link TEXT, field TEXT,
  cv_file TEXT, docx_file TEXT, letter_text TEXT, answers_json TEXT, facts_json TEXT, statement_ids TEXT, statements_json TEXT, advert_text TEXT,
  status TEXT DEFAULT 'applied', notes TEXT DEFAULT '', next_action TEXT DEFAULT '', next_action_date TEXT DEFAULT '', manifest TEXT);
CREATE TABLE IF NOT EXISTS sent_events(id INTEGER PRIMARY KEY AUTOINCREMENT, sent_id INTEGER, at TEXT, status TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS dup_member(member TEXT PRIMARY KEY, gid TEXT, best INTEGER DEFAULT 0, why TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS dup_split(member TEXT PRIMARY KEY, gid TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS qgroup_answer(gid TEXT PRIMARY KEY, label TEXT, kind TEXT, answer TEXT, updated_at TEXT);
CREATE TABLE IF NOT EXISTS qgroup_split(qtext TEXT PRIMARY KEY, at TEXT);
CREATE TABLE IF NOT EXISTS watch(key TEXT PRIMARY KEY, title TEXT, company TEXT, closing TEXT, saved_at TEXT, last_seen_in_source TEXT, note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS events(at TEXT, what TEXT);
CREATE TABLE IF NOT EXISTS builds(key TEXT, hash TEXT, at TEXT, uploaded INTEGER DEFAULT 0, title TEXT DEFAULT '', company TEXT DEFAULT '', PRIMARY KEY(key, hash));
"""
VERSION = 2


def connect():
    p = db_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(str(p), timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA busy_timeout=30000")
    try:
        c.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        pass
    if c.execute("PRAGMA user_version").fetchone()[0] < VERSION:
        c.executescript(SCHEMA)                      # every statement is IF NOT EXISTS: safe to run twice or after a crash
        c.execute(f"PRAGMA user_version={VERSION}")
        c.commit()
    return c


def log(c, what):
    c.execute("INSERT INTO events VALUES(?,?)", (now(), what[:500]))


def uid(prefix="s"):
    return prefix + hashlib.sha1(f"{time.time_ns()}{os.getpid()}{os.urandom(4).hex()}".encode()).hexdigest()[:10]


def clean(v):
    v = (v or "").strip() if isinstance(v, str) else ""
    return "" if v == UNK else v


_LEG = re.compile(r"\s(limited|ltd|plc|llp|lp|inc|llc|gmbh|ag|uk|co)$")


def company_key(name):
    """The employer key used everywhere (same rule as dossiers/jobcore.key: legal endings go, nothing else is merged)."""
    n = (name or "").lower().replace("&", " and ").replace("'", "").replace("\u2019", "")
    n = re.sub(r"[^a-z0-9]+", " ", n).strip()
    n = re.sub(r"^the ", "", n)
    while True:
        m = _LEG.sub("", n)
        if m == n:
            return n
        n = m
