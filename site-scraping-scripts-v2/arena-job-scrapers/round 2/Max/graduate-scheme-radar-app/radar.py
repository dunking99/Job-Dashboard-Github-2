#!/usr/bin/env python3
"""Graduate Scheme Radar - core library and command line tool.

Runs entirely offline with the Python standard library. Reads the job
databases read-only, keeps its own small database inside this folder, and
exposes the functions that server.py serves over HTTP.

Commands:
    python radar.py check            scan every job database for new matches
    python radar.py serve            start the local web app
    python radar.py status           print a short summary
    python radar.py export-csv       write the watchlist to stdout
    python radar.py export-ics       write a calendar file to stdout
    python radar.py seeds            load/refresh the built-in seed list

Options that matter: --root PATH  (use PATH/site-scraping-scripts as SCRIPTS)
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
import unicodedata
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

APP = "radar"
DEFAULT_PORT = 8620
CLOSING_SOON_DAYS = 7        # "closes in N days" alert
OPENING_SOON_DAYS = 14       # "opens soon" alert
CLASH_DAYS = 3               # two deadlines within N days of each other
MIN_CYCLES_FOR_ESTIMATE = 2  # one cycle is not a pattern

# --------------------------------------------------------------------------
# Databases we always look for, in addition to whatever sources.py declares.
# This list is meant to be edited by hand.
# (key, label, path under SCRIPTS)
# --------------------------------------------------------------------------
EXTRA_SOURCES = [
    ("indeed",          "Indeed",               "indeed/indeed.sqlite"),
    ("linkedin",        "LinkedIn",             "linkedin/linkedin.sqlite"),
    ("gradcracker",     "Gradcracker",          "gradcracker/gradcracker.sqlite"),
    ("jooble_site",     "Jooble (website)",     "jooble/jooble_site.sqlite"),
    ("findajob",        "Find a Job",           "findajob/findajob.sqlite"),
    ("policy_orgs",     "Policy organisations", "policy_orgs/policy_orgs.sqlite"),
    ("intl_orgs",       "International bodies", "intl_orgs/intl_orgs.sqlite"),
    ("eurobrussels",    "EuroBrussels",         "eurobrussels/eurobrussels.sqlite"),
    ("public_extra",    "Public bodies (extra)", "public_extra/public_extra.sqlite"),
]

# --------------------------------------------------------------------------
# Seed list: well-known UK graduate schemes, finance + politics/public policy.
# DATES ARE DELIBERATELY BLANK. We never invent a date; you fill these in
# from the employer's own careers page (or a source you trust) and the
# certainty field records how you know.
# (employer, sector, scheme name, careers url, note)
# --------------------------------------------------------------------------
SEEDS = [
    ("Civil Service", "Civil service", "Civil Service Fast Stream",
     "https://www.faststream.civilservice.gov.uk/", "The main central-government intake."),
    ("Civil Service", "Civil service", "Civil Service Direct Entry",
     "https://www.civilservicejobs.service.gov.uk/csr/", "Individual department roles."),
    ("Government Economic Service", "Civil service", "GES Economist Scheme",
     "", "Economics route into government."),
    ("Government Statistical Service", "Civil service", "GSS Statistician Scheme",
     "", "Analysis route into government."),
    ("UK Parliament", "Parliament", "Parliamentary Apprenticeship",
     "https://www.parliament.uk/about/working/working-in-parliament/", ""),
    ("House of Commons", "Parliament", "House of Commons Graduate Programme",
     "https://www.parliament.uk/about/working/working-in-parliament/", ""),
    ("House of Lords", "Parliament", "House of Lords vacancies",
     "https://www.parliament.uk/about/working/working-in-parliament/", ""),
    ("Electoral Commission", "Public body", "Graduate roles",
     "https://www.electoralcommission.org.uk/", ""),
    ("National Audit Office", "Public body", "Audit & Assurance graduate programme",
     "https://www.nao.org.uk/work-with-us/", "Finance-adjacent, public audit."),
    ("Bank of England", "Regulator", "Bank of England Graduate Programme",
     "https://www.bankofengland.co.uk/about/careers", "Monetary policy, financial stability."),
    ("Prudential Regulation Authority", "Regulator", "PRA graduate programme",
     "", "Banking and insurance supervision."),
    ("Financial Conduct Authority", "Regulator", "FCA Graduate Programme",
     "https://www.fca.org.uk/careers", "Markets and conduct regulation."),
    ("Ofcom", "Regulator", "Ofcom Graduate Scheme",
     "https://www.ofcom.org.uk/about-ofcom/careers", "Communications regulation."),
    ("Competition and Markets Authority", "Regulator", "CMA graduate scheme",
     "https://www.gov.uk/government/organisations/competition-and-markets-authority", ""),
    ("Ofgem", "Regulator", "Ofgem graduate programme",
     "https://www.ofgem.gov.uk/", "Energy regulation."),
    ("Information Commissioner's Office", "Regulator", "ICO graduate scheme",
     "https://ico.org.uk/", "Data protection."),
    ("Charity Commission", "Public body", "Charity Commission roles",
     "https://www.gov.uk/government/organisations/charity-commission", ""),
    ("Institute for Government", "Think tank", "Graduate / research assistant roles",
     "https://www.instituteforgovernment.org.uk/careers", "Public policy research."),
    ("Resolution Foundation", "Think tank", "Research assistant scheme",
     "https://resolutionfoundation.org/work-with-us/", "Living standards and pay policy."),
    ("Institute of Economic Affairs", "Think tank", "Research roles",
     "https://iea.org/", ""),
    ("Policy Exchange", "Think tank", "Research assistant roles",
     "https://policyexchange.org.uk/", ""),
    ("Centre for Policy Studies", "Think tank", "Research roles",
     "https://cps.org.uk/", ""),
    ("Onward", "Think tank", "Research roles",
     "https://www.onward.uk.com/", ""),
    ("UK in a Changing Europe", "Think tank", "Research assistant roles",
     "", "EU/UK relations."),
    ("Nuffield Trust", "Think tank", "Health policy assistant roles",
     "https://www.nuffieldtrust.org.uk/", "Health policy."),
    ("Local Government Association", "Public body", "Graduate roles",
     "https://www.local.gov.uk/", ""),
    ("Goldman Sachs", "Investment bank", "New Analyst programme",
     "https://www.goldmansachs.com/careers/", "Summer analyst / full-time analyst."),
    ("JPMorgan Chase", "Investment bank", "Analyst & Associate programmes",
     "https://careers.jpmorgan.com/", ""),
    ("Morgan Stanley", "Investment bank", "Analyst programme",
     "https://www.morganstanley.com/careers", ""),
    ("Citi", "Investment bank", "Analyst programme",
     "https://www.citigroup.com/careers", ""),
    ("Bank of America", "Investment bank", "Analyst programme",
     "https://careers.bankofamerica.com/", ""),
    ("Barclays", "Bank", "Analyst graduate programme",
     "https://home.barclays/careers/", ""),
    ("HSBC", "Bank", "Graduate programmes",
     "https://www.hsbc.com/careers", ""),
    ("Lloyds Banking Group", "Bank", "Graduate programme",
     "https://www.lloydsbankinggroupcareers.com/", ""),
    ("NatWest Group", "Bank", "Graduate programme",
     "https://www.natwestgroup.com/", ""),
    ("Standard Chartered", "Bank", "Graduate programme",
     "https://www.sc.com/en/careers/", ""),
    ("Deloitte", "Accountancy", "Graduate programme",
     "https://apply.deloitte.com/", "Audit, consulting, financial advisory."),
    ("PwC", "Accountancy", "Graduate programme",
     "https://www.pwc.co.uk/careers", ""),
    ("EY", "Accountancy", "Graduate programme",
     "https://www.ey.com/uk_en/careers", ""),
    ("KPMG", "Accountancy", "Graduate programme",
     "", "Add a spelling if you see 'KPMG Consulting' style names."),
    ("Grant Thornton", "Accountancy", "Graduate programme",
     "", ""),
    ("BDO", "Accountancy", "Graduate programme",
     "", ""),
    ("Mazars", "Accountancy", "Graduate programme",
     "", ""),
    ("McKinsey & Company", "Consulting", "Business Analyst programme",
     "https://www.mckinsey.com/careers", ""),
    ("Boston Consulting Group", "Consulting", "Associate programme",
     "https://www.bcg.com/careers", ""),
    ("Bain & Company", "Consulting", "Associate consultant intake",
     "https://www.bain.com/careers/", ""),
    ("Accenture", "Consulting", "Graduate programme",
     "https://www.accenture.com/gb-en/careers", ""),
    ("Oliver Wyman", "Consulting", "Analyst programme",
     "", ""),
    ("L.E.K. Consulting", "Consulting", "Analyst programme",
     "", ""),
    ("Schroders", "Asset management", "Graduate programme",
     "https://www.schroders.com/en-uk/careers/", ""),
    ("Aberdeen Investments", "Asset management", "Graduate programme",
     "", ""),
    ("Legal & General", "Insurance", "Graduate programme",
     "", ""),
    ("Aviva", "Insurance", "Graduate programme",
     "https://www.aviva.com/careers/", ""),
    ("M&G", "Asset management", "Graduate programme",
     "", ""),
    ("Fidelity International", "Asset management", "Graduate programme",
     "", ""),
    ("Man Group", "Asset management", "Graduate programme",
     "", ""),
]

STOPWORDS = {
    "of", "and", "the", "for", "in", "at", "on", "to", "by", "uk", "usa",
    "ltd", "limited", "llp", "plc", "inc", "co", "company", "cie",
    "new", "great", "britain", "england", "british",
}

# Words that make an advert look like a graduate scheme.
GRAD_RE = re.compile(
    r"graduat|trainee|traineeship|\bscheme\b|programme|\bprogram\b|apprentic"
    r"|placement|year in industry|industrial year|entry[- ]level|foundation year",
    re.I,
)

DATE_RE = re.compile(r"^(\d{4})-(\d{2})-(\d{2})")


# ---------------------------------------------------------------- helpers --
def _insert_sql(table, cols, literals=None):
    """Build an INSERT whose placeholder count matches the column list exactly
    (counting '?' by hand is how bugs get in)."""
    literals = literals or {}
    marks = [literals.get(c, "?") for c in cols]
    return "INSERT INTO %s(%s) VALUES(%s)" % (
        table, ",".join(cols), ",".join(marks))


def clean(value) -> str:
    """Normalise an unknown database value to a stripped string."""
    if value is None:
        return ""
    s = str(value).strip()
    if s.lower() in {"_unknown_", "none", "null", "n/a", "na", "-"}:
        return ""
    return s


def parse_date(value):
    """Return a datetime.date for a YYYY-MM-DD value, else None. Never guesses."""
    s = clean(value)
    if not s:
        return None
    m = DATE_RE.match(s)
    if not m:
        return None
    try:
        return date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def iso(d) -> str:
    return d.isoformat() if isinstance(d, date) else ""


def today_now() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def days_between(a: date, b: date) -> int:
    return (a - b).days


def fmt_date(d) -> str:
    if not d:
        return ""
    return d.strftime("%d %b %Y")


def safe_http(url) -> str:
    """Only http/https links are ever handed to the front end as clickable."""
    u = clean(url)
    if re.match(r"^https?://", u, re.I):
        return u
    return ""


# ---------------------------------------------------------- name matching --
def raw_tokens(text) -> frozenset:
    """Lower-case word tokens with stopwords removed (any length)."""
    s = clean(text)
    if not s:
        return frozenset()
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-z0-9]+", " ", s.lower())
    return frozenset(t for t in s.split() if t not in STOPWORDS)


def core_tokens(text) -> frozenset:
    """The distinctive tokens: three characters or more."""
    return frozenset(t for t in raw_tokens(text) if len(t) >= 3)


def name_matches(company, variants) -> bool:
    """Does this advert's company name refer to one of our employers?

    Deliberately conservative: a shared short word is not enough.
    "Deloitte" catches "Deloitte LLP" and "Deloitte Touche";
    "Sage Group" does NOT catch "Sage Academy"; "KPMG" does not catch
    "KPMG Consulting" (add a spelling for that, if you want it).
    """
    company_raw = raw_tokens(company)
    if not company_raw:
        return False                     # '_unknown_', '', None
    company_core = frozenset(t for t in company_raw if len(t) >= 3)

    for variant in variants:
        v_raw = raw_tokens(variant)
        if not v_raw:
            continue
        v_core = frozenset(t for t in v_raw if len(t) >= 3)

        if v_raw == company_raw:                      # "EY" == "EY"
            return True
        if v_core and v_core == company_core:         # "Deloitte" == "Deloitte"
            return True
        if v_core and v_core <= company_core:         # "Deloitte" in "Deloitte Touche"
            if len(v_core) >= 2 or max(len(t) for t in v_core) >= 5:
                return True
        if company_core and company_core <= v_core:   # "Deloitte" advert, "Deloitte Touche" watched
            if len(company_core) >= 2 or max(len(t) for t in company_core) >= 5:
                return True
    return False


def build_matcher(employers):
    """Return (index, matcher). index maps a token to employer ids for pruning."""
    index = {}
    prepared = {}
    for e in employers:
        variants = [e.get("name", "")] + (e.get("spellings") or [])
        prepared[e["id"]] = [v for v in variants if clean(v)]
        for v in prepared[e["id"]]:
            for t in raw_tokens(v):
                index.setdefault(t, set()).add(e["id"])

    def candidates(company):
        ids = set()
        for t in raw_tokens(company):
            if t in index:
                ids |= index[t]
        return ids

    def matcher(company):
        ids = candidates(company)
        if not ids:
            return []
        out = []
        for eid in ids:
            if name_matches(company, prepared[eid]):
                out.append(eid)
        return out

    return matcher


# ------------------------------------------------------------------ paths --
def resolve_paths(root=None):
    """Return (SCRIPTS, RADAR_DIR)."""
    here = Path(__file__).resolve().parent
    if root:
        scripts = Path(root).expanduser().resolve() / "site-scraping-scripts"
        radar_dir = scripts / APP
    else:
        scripts = here.parent
        radar_dir = here
    return scripts, radar_dir


def _ro_uri(path: Path) -> str:
    s = str(path)
    if os.name == "nt":
        s = "/" + s.replace("\\", "/")
    return "file:" + quote(s, safe="/:") + "?mode=ro"


def ro_connect(path, tries=3):
    """Open a database strictly read-only. Retries while a scraper holds a lock."""
    last = None
    for i in range(tries):
        try:
            conn = sqlite3.connect(_ro_uri(Path(path)), uri=True, timeout=5.0)
            conn.execute("PRAGMA query_only = 1")
            return conn
        except sqlite3.Error as e:      # locked, malformed, disappearing file
            last = e
            time.sleep(0.25 * (i + 1))
    raise sqlite3.OperationalError(str(last))


def table_columns(conn, table):
    try:
        return [r[1] for r in conn.execute('PRAGMA table_info("%s")' % table)]
    except sqlite3.Error:
        return []


def table_exists(conn, name):
    try:
        row = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)
        ).fetchone()
        return row is not None
    except sqlite3.Error:
        return False


# ---------------------------------------------------------------- sources --
def load_sources(scripts: Path):
    """List of {"key","label","path","status"} for every job database."""
    found = {}
    errors = []
    src_py = scripts / "sources.py"
    if src_py.exists():
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("_radar_sources", str(src_py))
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            sources = getattr(mod, "SOURCES", {}) or {}
            db_path = getattr(mod, "db_path", None)
            for key, meta in sources.items():
                if not isinstance(meta, dict):
                    continue
                path = None
                if callable(db_path):
                    try:
                        p = db_path(key)
                        if p:
                            path = Path(p)
                    except Exception:
                        path = None
                if path is None and meta.get("dir") and meta.get("db"):
                    path = Path(str(meta["dir"])) / str(meta["db"])
                found[key] = {"key": key, "label": str(meta.get("label", key)), "path": path}
        except Exception as e:                       # noqa: BLE001 - report, never crash
            errors.append("sources.py could not be read: %s" % e)

    for key, label, rel in EXTRA_SOURCES:
        rel_path = scripts / rel
        if key not in found:
            found[key] = {"key": key, "label": label, "path": rel_path}
        else:
            existing = found[key].get("path")
            if (existing is None or not Path(existing).exists()) and rel_path.exists():
                found[key]["path"] = rel_path
            if not found[key].get("label"):
                found[key]["label"] = label

    out = []
    for key in sorted(found, key=lambda k: [e[0] for e in EXTRA_SOURCES].index(k)
                      if k in [e[0] for e in EXTRA_SOURCES] else 999):
        item = found[key]
        path = item.get("path")
        if path is None or not Path(path).exists():
            item["status"] = "not found"
        else:
            item["status"] = "ok"
            item["path"] = str(Path(path))
        out.append(item)
    return out, errors


# ------------------------------------------------------------------ store --
SCHEMA = """
CREATE TABLE IF NOT EXISTS employer(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL UNIQUE COLLATE NOCASE,
  sector TEXT DEFAULT '',
  spellings TEXT DEFAULT '',
  notes TEXT DEFAULT '',
  created_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS scheme(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  employer_id INTEGER NOT NULL,
  name TEXT DEFAULT '',
  cycle_year INTEGER,
  opens TEXT DEFAULT '',
  closes TEXT DEFAULT '',
  stage TEXT DEFAULT '',
  url TEXT DEFAULT '',
  certainty TEXT DEFAULT '',
  notes TEXT DEFAULT '',
  created_at TEXT DEFAULT '',
  updated_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS match(
  job_key TEXT PRIMARY KEY,
  site TEXT, job_id TEXT, employer_id INTEGER, scheme_id INTEGER,
  title TEXT DEFAULT '', company TEXT DEFAULT '', url TEXT DEFAULT '',
  status TEXT DEFAULT 'proposed',
  reason TEXT DEFAULT '',
  closed INTEGER DEFAULT 0,
  score INTEGER, band TEXT DEFAULT '', level TEXT DEFAULT '',
  first_found TEXT DEFAULT '', last_found TEXT DEFAULT '',
  notified INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS match_status ON match(status);
CREATE INDEX IF NOT EXISTS match_employer ON match(employer_id);
CREATE TABLE IF NOT EXISTS seen(
  job_key TEXT PRIMARY KEY, site TEXT, job_id TEXT, at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS event(
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, kind TEXT,
  title TEXT DEFAULT '', detail TEXT DEFAULT '', job_key TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS alert(key TEXT PRIMARY KEY, at TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS run(
  id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT, checked INTEGER DEFAULT 0,
  new_matches INTEGER DEFAULT 0, ms INTEGER DEFAULT 0, note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS seed(
  slug TEXT PRIMARY KEY, name TEXT, sector TEXT, scheme TEXT,
  url TEXT, notes TEXT, state TEXT DEFAULT 'pending'
);
CREATE TABLE IF NOT EXISTS checklist(
  scheme_id INTEGER NOT NULL, item TEXT NOT NULL, done INTEGER DEFAULT 0,
  PRIMARY KEY(scheme_id, item)
);
CREATE TABLE IF NOT EXISTS config(key TEXT PRIMARY KEY, value TEXT DEFAULT '');
"""


class Store:
    """Radar's own small database. Lives inside this folder; nothing else."""

    def __init__(self, radar_dir):
        self.dir = Path(radar_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / (APP + ".sqlite")
        self.db = sqlite3.connect(str(self.path), timeout=10.0)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = 1")
        for stmt in SCHEMA.split(";"):
            if stmt.strip():
                self.db.execute(stmt)
        self.db.commit()

    # -- basics
    def close(self):
        try:
            self.db.close()
        except sqlite3.Error:
            pass

    def config(self, key, default=""):
        row = self.db.execute("SELECT value FROM config WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_config(self, key, value):
        self.db.execute(
            "INSERT INTO config(key,value) VALUES(?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )
        self.db.commit()

    # -- employers
    def employers(self):
        rows = self.db.execute(
            "SELECT * FROM employer ORDER BY sector, name COLLATE NOCASE"
        ).fetchall()
        out = []
        for r in rows:
            spellings = [s.strip() for s in (r["spellings"] or "").split("|") if s.strip()]
            out.append({
                "id": r["id"], "name": r["name"], "sector": r["sector"] or "",
                "spellings": spellings, "spellings_text": r["spellings"] or "",
                "notes": r["notes"] or "", "created_at": r["created_at"] or "",
            })
        return out

    def employer(self, employer_id):
        for e in self.employers():
            if e["id"] == employer_id:
                return e
        return None

    def add_employer(self, name, sector="", spellings=None, notes=""):
        name = clean(name)
        if not name:
            raise ValueError("Employer name is required.")
        spellings = [clean(s) for s in (spellings or []) if clean(s)]
        existing = self.db.execute(
            "SELECT id FROM employer WHERE name = ? COLLATE NOCASE", (name,)
        ).fetchone()
        if existing:
            eid = existing["id"]
            self.db.execute(
                "UPDATE employer SET sector=COALESCE(NULLIF(?,''),sector), "
                "spellings=CASE WHEN ?='' THEN spellings ELSE ? END, "
                "notes=COALESCE(NULLIF(?,''),notes) WHERE id=?",
                (clean(sector), "|".join(spellings), "|".join(spellings),
                 clean(notes), eid),
            )
        else:
            cur = self.db.execute(
                "INSERT INTO employer(name,sector,spellings,notes,created_at) "
                "VALUES(?,?,?,?,?)",
                (name, clean(sector), "|".join(spellings), clean(notes), today_now()),
            )
            eid = cur.lastrowid
        self.db.commit()
        return eid

    def delete_employer(self, employer_id):
        ids = [r["id"] for r in self.db.execute(
            "SELECT id FROM scheme WHERE employer_id=?", (employer_id,))]
        for sid in ids:
            self.db.execute("DELETE FROM checklist WHERE scheme_id=?", (sid,))
        self.db.execute("DELETE FROM scheme WHERE employer_id=?", (employer_id,))
        self.db.execute("DELETE FROM match WHERE employer_id=?", (employer_id,))
        self.db.execute("DELETE FROM employer WHERE id=?", (employer_id,))
        self.db.commit()

    # -- schemes
    def schemes(self):
        rows = self.db.execute(
            "SELECT s.*, e.name AS employer, e.sector AS sector "
            "FROM scheme s JOIN employer e ON e.id = s.employer_id "
            "ORDER BY s.closes IS NULL, s.closes, e.name COLLATE NOCASE"
        ).fetchall()
        return [dict(r) for r in rows]

    def add_scheme(self, employer_id, name="", cycle_year=None, opens="", closes="",
                   stage="", url="", certainty="", notes=""):
        now = today_now()
        cols = ["employer_id", "name", "cycle_year", "opens", "closes", "stage",
                "url", "certainty", "notes", "created_at", "updated_at"]
        vals = {"employer_id": int(employer_id), "name": clean(name),
                "cycle_year": (int(cycle_year) if cycle_year else None),
                "opens": clean(opens), "closes": clean(closes),
                "stage": clean(stage), "url": clean(url),
                "certainty": clean(certainty), "notes": clean(notes),
                "created_at": now, "updated_at": now}
        cur = self.db.execute(_insert_sql("scheme", cols),
                              [vals[c] for c in cols])
        self.db.commit()
        return cur.lastrowid

    def update_scheme(self, scheme_id, **fields):
        allowed = {"name", "cycle_year", "opens", "closes", "stage", "url",
                   "certainty", "notes", "employer_id"}
        sets, vals = [], []
        for k, v in fields.items():
            if k not in allowed:
                continue
            sets.append("%s=?" % k)
            if k in ("cycle_year", "employer_id"):
                try:
                    vals.append(int(v) if v not in ("", None) else None)
                except (TypeError, ValueError):
                    vals.append(None)
            else:
                vals.append("" if v is None else v)
        if not sets:
            return
        sets.append("updated_at=?")
        vals.append(today_now())
        vals.append(int(scheme_id))
        self.db.execute("UPDATE scheme SET %s WHERE id=?" % ", ".join(sets), vals)
        self.db.commit()

    def delete_scheme(self, scheme_id):
        self.db.execute("DELETE FROM checklist WHERE scheme_id=?", (scheme_id,))
        self.db.execute("UPDATE match SET scheme_id=NULL WHERE scheme_id=?", (scheme_id,))
        self.db.execute("DELETE FROM scheme WHERE id=?", (scheme_id,))
        self.db.commit()

    # -- matches / seen
    def matches(self, status=None):
        sql = ("SELECT m.*, e.name AS employer, s.name AS scheme_name, "
               "s.closes AS scheme_closes, s.opens AS scheme_opens "
               "FROM match m LEFT JOIN employer e ON e.id=m.employer_id "
               "LEFT JOIN scheme s ON s.id=m.scheme_id")
        args = ()
        if status:
            sql += " WHERE m.status=?"
            args = (status,)
        sql += " ORDER BY m.last_found DESC"
        return [dict(r) for r in self.db.execute(sql, args)]

    def seen_keys(self):
        return {r["job_key"] for r in self.db.execute("SELECT job_key FROM seen")}

    def mark_seen(self, job_key, site, job_id):
        self.db.execute(
            "INSERT OR IGNORE INTO seen(job_key,site,job_id,at) VALUES(?,?,?,?)",
            (job_key, site, job_id, today_now()),
        )

    def propose_match(self, job_key, site, job_id, employer_id, scheme_id, title,
                      company, url, reason, closed=0, score=None, band="",
                      level=""):
        now = today_now()
        vals = {"job_key": job_key, "site": site, "job_id": job_id,
                "employer_id": employer_id, "scheme_id": scheme_id,
                "title": title, "company": company, "url": url,
                "status": "proposed", "reason": reason, "closed": closed,
                "score": score, "band": band, "level": level,
                "first_found": now, "last_found": now}
        cols = ["job_key", "site", "job_id", "employer_id", "scheme_id", "title",
                "company", "url", "status", "reason", "closed", "score", "band",
                "level", "first_found", "last_found"]
        self.db.execute(
            _insert_sql("match", cols, {"status": "'proposed'"}),
            [vals[c] for c in cols if c != "status"])
        self.mark_seen(job_key, site, job_id)
        self.db.commit()

    def set_match_status(self, job_key, status):
        if status == "forget":
            self.db.execute("DELETE FROM match WHERE job_key=?", (job_key,))
        else:
            self.db.execute("UPDATE match SET status=? WHERE job_key=?", (status, job_key))
        self.db.commit()

    def touch_match(self, job_key, closed=None, score=None, band=None, level=None):
        sets, vals = ["last_found=?"], [today_now()]
        if closed is not None:
            sets.append("closed=?")
            vals.append(int(closed))
        if score is not None:
            sets.append("score=?")
            vals.append(score)
        if band is not None:
            sets.append("band=?")
            vals.append(band)
        if level is not None:
            sets.append("level=?")
            vals.append(level)
        vals.append(job_key)
        self.db.execute("UPDATE match SET %s WHERE job_key=?" % ", ".join(sets), vals)

    def link_scheme(self, job_key, scheme_id):
        self.db.execute("UPDATE match SET scheme_id=? WHERE job_key=?",
                        (scheme_id, job_key))
        self.db.commit()

    # -- events / alerts / runs
    def add_event(self, kind, title, detail="", job_key=""):
        self.db.execute(
            "INSERT INTO event(at,kind,title,detail,job_key) VALUES(?,?,?,?,?)",
            (today_now(), kind, title, detail, job_key),
        )
        self.db.commit()

    def events(self, limit=60):
        rows = self.db.execute(
            "SELECT * FROM event ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    def alert_seen(self, key):
        return self.db.execute("SELECT 1 FROM alert WHERE key=?", (key,)).fetchone() \
            is not None

    def mark_alert(self, key):
        self.db.execute("INSERT OR IGNORE INTO alert(key,at) VALUES(?,?)",
                        (key, today_now()))

    def add_run(self, checked, new_matches, ms, note=""):
        self.db.execute(
            "INSERT INTO run(at,checked,new_matches,ms,note) VALUES(?,?,?,?,?)",
            (today_now(), int(checked), int(new_matches), int(ms), note),
        )
        self.db.commit()

    def runs(self, limit=15):
        rows = self.db.execute(
            "SELECT * FROM run ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [dict(r) for r in rows]

    # -- seeds
    def load_seeds(self):
        for name, sector, scheme, url, note in SEEDS:
            slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
            cols = ["slug", "name", "sector", "scheme", "url", "notes", "state"]
            self.db.execute(
                _insert_sql("seed", cols, {"state": "'pending'"}),
                [slug, name, sector, scheme, url, note],
            )
        self.db.commit()

    def seeds(self):
        self.load_seeds()
        return [dict(r) for r in self.db.execute(
            "SELECT * FROM seed ORDER BY sector, name COLLATE NOCASE")]

    def set_seed(self, slug, state):
        self.db.execute("UPDATE seed SET state=? WHERE slug=?", (state, slug))
        self.db.commit()

    # -- checklist
    def checklist(self, scheme_id):
        return {r["item"]: bool(r["done"]) for r in self.db.execute(
            "SELECT item, done FROM checklist WHERE scheme_id=?", (scheme_id,))}

    def set_checklist(self, scheme_id, item, done):
        self.db.execute(
            "INSERT INTO checklist(scheme_id,item,done) VALUES(?,?,?) "
            "ON CONFLICT(scheme_id,item) DO UPDATE SET done=excluded.done",
            (int(scheme_id), str(item), 1 if done else 0))
        self.db.commit()


# ---------------------------------------------------------------- scores --
class Scores:
    """Read-only view of relevance/scores.sqlite (site = source KEY)."""

    def __init__(self, scripts: Path):
        self.conn = None
        self.reasons = {}
        path = scripts / "relevance" / "scores.sqlite"
        if path.exists():
            try:
                self.conn = ro_connect(path)
            except sqlite3.Error:
                self.conn = None
            if self.conn is not None:
                try:            # older score databases may lack reason_text
                    self.reasons = {r[0]: r[1] for r in
                                    self.conn.execute("SELECT id, text FROM reason_text")}
                except sqlite3.Error:
                    self.reasons = {}

    def get(self, site, job_id):
        if self.conn is None:
            return None
        for key in {site, _label_for(site)}:
            try:
                row = self.conn.execute(
                    "SELECT score, band, confidence, reasons, uk, sector, level, "
                    "field, dup, dup_count FROM scores WHERE site=? AND job_id=?",
                    (key, job_id)).fetchone()
            except sqlite3.Error:
                return None
            if row:
                return dict(row)
        return None

    def explain(self, reasons_text):
        """'35:1,30:234' -> ['+35 \\"graduat*\\" in title', ...]"""
        out = []
        for pair in clean(reasons_text).split(","):
            if ":" not in pair:
                continue
            pts, _, rid = pair.partition(":")
            try:
                points = int(pts)
            except ValueError:
                continue
            text = self.reasons.get(int(rid)) or ("reason #%s" % rid)
            out.append("%+d %s" % (points, text))
        return out


_LABEL_CACHE = {}


def _label_for(key):
    """scores.sites maps KEY -> label; shortlist uses the LABEL."""
    return _LABEL_CACHE.get(key, "")


def load_site_labels(scripts: Path):
    path = scripts / "relevance" / "scores.sqlite"
    if path.exists():
        try:
            conn = ro_connect(path)
            for k, v in conn.execute("SELECT site, label FROM sites"):
                _LABEL_CACHE[k] = v or ""
            conn.close()
        except sqlite3.Error:
            pass


class Desk:
    """Read-only view of apply/desk.sqlite (key = '<KEY>:<job_id>')."""

    def __init__(self, scripts: Path):
        self.track = {}
        self.labels = {}
        path = scripts / "apply" / "desk.sqlite"
        if path.exists():
            try:
                conn = ro_connect(path)
                for r in conn.execute("SELECT key, status, applied_at FROM track"):
                    self.track[r["key"]] = {"status": (r["status"] or "").strip(),
                                            "applied_at": r["applied_at"] or ""}
                conn.close()
            except sqlite3.Error:
                pass
        # shortlist.sqlite uses the LABEL as site
        sl = scripts / "shortlist.sqlite"
        if sl.exists():
            try:
                conn = ro_connect(sl)
                for r in conn.execute("SELECT site, job_id FROM shortlist"):
                    self.labels[(r["site"] or "", r["job_id"] or "")] = True
                conn.close()
            except sqlite3.Error:
                pass

    def status_for(self, site, job_id):
        for k in (site, _label_for(site)):
            hit = self.track.get("%s:%s" % (k, job_id))
            if hit:
                return hit
        return None

    def is_shortlisted(self, site, job_id):
        for k in (site, _label_for(site)):
            if self.labels.get((k, job_id)):
                return True
        return False


APPLIED_STATUSES = {"applied", "interview", "offer"}


# ------------------------------------------------------------ job scanning --
def _closed_from_job_order(conn):
    """Return the set of live job ids if job_order exists and is not empty."""
    if not table_exists(conn, "job_order"):
        return None
    try:
        n = conn.execute("SELECT COUNT(*) FROM job_order").fetchone()[0]
        if not n:
            return None
        return {r[0] for r in conn.execute("SELECT job_id FROM job_order")}
    except sqlite3.Error:
        return None


def scan(scripts: Path, store: Store, scores: Scores, desk: Desk, today=None):
    """Walk every job database. Reports only jobs we have never reported."""
    today = today or date.today()
    sources, src_errors = load_sources(scripts)
    load_site_labels(scripts)
    employers = store.employers()
    matcher = build_matcher(employers)
    emp_by_id = {e["id"]: e for e in employers}
    schemes = store.schemes()
    scheme_by_emp = {}
    for s in schemes:
        scheme_by_emp.setdefault(s["employer_id"], []).append(s)

    seen = store.seen_keys()
    known = {m["job_key"]: m for m in store.matches()}
    new_matches = []
    checked = 0
    considered = 0

    for src in sources:
        src["rows"] = 0
        src["new"] = 0
        if src["status"] != "ok":
            continue
        started = time.time()
        try:
            conn = ro_connect(src["path"])
        except sqlite3.Error as e:
            src["status"] = "locked" if "lock" in str(e).lower() else "error"
            src["detail"] = str(e)
            continue
        try:
            cols = table_columns(conn, "jobs")
            if not cols:
                src["status"] = "no jobs table"
                continue
            want = [c for c in ("job_id", "source", "title", "company", "location",
                                "closing_date", "job_url", "apply_url", "posted_date")
                    if c in cols]
            if "job_id" not in want:
                src["status"] = "no job_id column"
                continue
            order = _closed_from_job_order(conn)
            sql = 'SELECT %s FROM jobs' % ",".join('"%s"' % c for c in want)
            pos = {c: i for i, c in enumerate(want)}
            cur = conn.execute(sql)
            while True:
                rows = cur.fetchmany(3000)
                if not rows:
                    break
                for row in rows:
                    checked += 1
                    job_id = clean(row[pos["job_id"]])
                    if not job_id:
                        continue
                    company = clean(row[pos["company"]]) if "company" in pos else ""
                    title = clean(row[pos["title"]]) if "title" in pos else ""
                    if not company:
                        continue
                    hits = matcher(company)
                    if not hits:
                        continue
                    considered += 1
                    src["rows"] += 1

                    closing = parse_date(row[pos["closing_date"]]) if "closing_date" in pos else None
                    closed = 0
                    if order is not None and job_id not in order:
                        closed = 1
                    elif closing and closing < today:
                        closed = 1

                    site = src["key"]
                    source_col = clean(row[pos["source"]]) if "source" in pos else ""
                    job_key = "%s:%s" % (site, job_id)
                    sc = scores.get(source_col or site, job_id) or scores.get(site, job_id)
                    level = (sc or {}).get("level") or ""
                    grad = bool(GRAD_RE.search(title)) or level == "Graduate"
                    if not grad:
                        continue

                    reason = ""
                    if not GRAD_RE.search(title):
                        reason = "score level = Graduate"
                    else:
                        reason = "title looks like a scheme (%s)" % _title_hit(title)
                    if sc:
                        explained = scores.explain(sc.get("reasons"))
                        if explained:
                            reason = "; ".join([reason] + explained[:4])

                    if job_key in known:
                        store.touch_match(job_key, closed=closed,
                                          score=(sc or {}).get("score"),
                                          band=(sc or {}).get("band"), level=level)
                        continue
                    if job_key in seen:
                        continue

                    eid = hits[0]
                    sid = None
                    for s in scheme_by_emp.get(eid, []):
                        sid = s["id"]
                        break
                    url = ""
                    for c in ("job_url", "apply_url"):
                        if c in pos:
                            url = safe_http(row[pos[c]])
                            if url:
                                break
                    store.propose_match(job_key, site, job_id, eid, sid, title,
                                        company, url, reason, closed=closed,
                                        score=(sc or {}).get("score"),
                                        band=(sc or {}).get("band") or "", level=level)
                    known[job_key] = {"job_key": job_key, "status": "proposed"}
                    new_matches.append({
                        "job_key": job_key, "site": site, "label": src["label"],
                        "job_id": job_id, "title": title, "company": company,
                        "employer": emp_by_id.get(eid, {}).get("name", ""),
                        "url": url, "reason": reason,
                    })
                    src["new"] += 1
            src["ms"] = int((time.time() - started) * 1000)
        except sqlite3.Error as e:
            src["status"] = "error"
            src["detail"] = str(e)
        finally:
            try:
                conn.close()
            except sqlite3.Error:
                pass

    store.db.commit()
    return {"sources": sources, "source_errors": src_errors,
            "new_matches": new_matches, "checked": checked,
            "considered": considered}


def _title_hit(title):
    m = GRAD_RE.search(title or "")
    if not m:
        return ""
    return m.group(0).lower()


# ------------------------------------------------------- stage & estimates --
MANUAL_STAGES = {"applied", "open", "not open", "closed", "closing soon"}


def compute_stage(scheme, today, applied=False):
    """Return (stage, source) where source is 'manual', 'dates' or 'unknown'."""
    manual = clean(scheme.get("stage")).lower()
    if manual in MANUAL_STAGES:
        return (manual, "manual")
    opens = parse_date(scheme.get("opens"))
    closes = parse_date(scheme.get("closes"))
    if applied:
        return ("applied", "desk")
    if closes and today > closes:
        return ("closed", "dates")
    if opens and today < opens:
        return ("not open", "dates")
    if closes:
        if days_between(closes, today) <= CLOSING_SOON_DAYS:
            return ("closing soon", "dates")
        return ("open", "dates" if opens else "closing known")
    if opens:
        return ("not open" if today < opens else "open", "dates")
    return ("no dates", "unknown")


def _median_date(evidence, target_year):
    """Median month/day across cycles, applied to target_year. Never guesses
    a year that has no evidence: the year comes from the caller."""
    parts = sorted((d.month, d.day) for _, d in evidence)
    mid = parts[len(parts) // 2]
    try:
        return date(target_year, mid[0], mid[1])
    except ValueError:                      # 29 February in a non-leap year
        return date(target_year, mid[0], 28)


def scheme_estimate(scheme, all_schemes, today):
    """Estimate the next cycle from *recorded* cycles only.

    Returns None when there is fewer than MIN_CYCLES_FOR_ESTIMATE cycles of
    evidence. Anything returned is labelled 'estimate' and carries its evidence.
    """
    group_name = clean(scheme.get("name")).lower()
    employer_id = scheme.get("employer_id")
    same = [s for s in all_schemes
            if s.get("employer_id") == employer_id
            and clean(s.get("name")).lower() == group_name]

    open_ev, close_ev, years = [], [], set()
    for s in same:
        try:
            y = int(s.get("cycle_year")) if s.get("cycle_year") not in (None, "") \
                else None
        except (TypeError, ValueError):
            y = None                      # a hand-edited CSV must not crash us
        o, c = parse_date(s.get("opens")), parse_date(s.get("closes"))
        if y and (o or c):
            years.add(y)
        if y and o:
            open_ev.append((y, o))
        if y and c:
            close_ev.append((y, c))
    n_cycles = len(years)
    evidence = {
        "cycles": n_cycles,
        "years": sorted(years),
        "opens": [{"cycle_year": y, "date": iso(d)} for y, d in sorted(open_ev)],
        "closes": [{"cycle_year": y, "date": iso(d)} for y, d in sorted(close_ev)],
    }
    if n_cycles < MIN_CYCLES_FOR_ESTIMATE:
        evidence["note"] = ("Not enough evidence: %d cycle%s recorded. "
                            "One cycle is not a pattern." %
                            (n_cycles, "" if n_cycles == 1 else "s"))
        return {"label": "estimate", "enough": False, "evidence": evidence,
                "open": "", "close": ""}

    target = max(max(years) + 1, today.year)
    out = {"label": "estimate", "enough": True, "evidence": evidence,
           "target_cycle_year": target, "open": "", "close": "",
           "open_text": "", "close_text": ""}
    if open_ev:
        d = _median_date(open_ev, target)
        out["open"] = iso(d)
        out["open_text"] = "expected to open around %s (estimate)" % fmt_date(d)
    if close_ev:
        d = _median_date(close_ev, target)
        out["close"] = iso(d)
        out["close_text"] = "expected to close around %s (estimate)" % fmt_date(d)
    return out


def estimate_explanation(est):
    """Plain-English evidence line. Always says the word 'estimate'."""
    if not est:
        return ""
    ev = est.get("evidence", {})
    if not ev.get("enough") and not est.get("enough"):
        return ev.get("note", "Not enough evidence for an estimate.")
    bits = []
    for kind in ("opens", "closes"):
        rows = ev.get(kind) or []
        if rows:
            bits.append("%s: %s" % ("opens" if kind == "opens" else "closes",
                                    ", ".join("%s in %s" % (fmt_date(parse_date(r["date"])),
                                                            r["cycle_year"])
                                              for r in rows)))
    years = ev.get("years") or []
    return ("ESTIMATE from %d cycles (%s). %s" %
            (len(years), ", ".join(str(y) for y in years), " ".join(bits)))


# ------------------------------------------------------- readiness & clash --
AUTO_CHECKS = [
    ("Source link recorded", lambda s: bool(safe_http(s.get("url")))),
    ("Opening date known", lambda s: bool(parse_date(s.get("opens")))),
    ("Closing date known", lambda s: bool(parse_date(s.get("closes")))),
    ("At least one other spelling recorded",
     lambda s: bool(_employer_spellings.get(s.get("employer_id")))),
]
MANUAL_CHECKS = ["CV tailored to this employer", "Cover note drafted",
                 "References / availability checked"]
_employer_spellings = {}


def readiness(scheme, store, desk_matches):
    _employer_spellings.clear()
    for e in store.employers():
        _employer_spellings[e["id"]] = e["spellings"]
    saved = store.checklist(scheme["id"])
    items = []
    for label, fn in AUTO_CHECKS:
        try:
            ok = bool(fn(scheme))
        except Exception:
            ok = False
        items.append({"item": label, "done": ok, "auto": True})
    for label in MANUAL_CHECKS:
        items.append({"item": label, "done": bool(saved.get(label)), "auto": False})
    applied = any(m.get("status") in ("confirmed",) and
                  m.get("applied") for m in desk_matches)
    items.append({"item": "Application submitted (tracked in desk)",
                  "done": applied, "auto": True})
    done = sum(1 for i in items if i["done"])
    return items, "%d of %d" % (done, len(items))


def find_clashes(schemes, today):
    """Deadlines that sit within CLASH_DAYS of each other."""
    dated = []
    for s in schemes:
        d = parse_date(s.get("closes"))
        if d and d >= today and clean(s.get("stage")).lower() not in ("applied",):
            dated.append((d, s))
    dated.sort(key=lambda x: x[0])
    clashes = []
    for i in range(len(dated) - 1):
        a, b = dated[i], dated[i + 1]
        if days_between(b[0], a[0]) <= CLASH_DAYS:
            clashes.append({
                "days": days_between(b[0], a[0]),
                "date": iso(a[0]),
                "a": {"id": a[1]["id"], "employer": a[1]["employer"],
                      "name": a[1]["name"]},
                "b": {"id": b[1]["id"], "employer": b[1]["employer"],
                      "name": b[1]["name"]},
            })
    return clashes


# --------------------------------------------------------------- run check --
def run_check(scripts: Path, store: Store, today=None, notify=None):
    """Full daily check: scan, update stages, raise alerts, record a run."""
    started = time.time()
    today = today or date.today()
    scores = Scores(scripts)
    desk = Desk(scripts)
    scan_result = scan(scripts, store, scores, desk, today=today)

    new_matches = scan_result["new_matches"]
    for nm in new_matches:
        store.add_event("match", "New match: %s" % nm["employer"],
                        "%s — %s" % (nm["title"], nm["company"]), nm["job_key"])
        store.mark_alert("new:" + nm["job_key"])

    schemes = store.schemes()
    applied_by_emp = _applied_employers(store, desk)
    alerts = []
    for s in schemes:
        stage, _src = compute_stage(s, today, applied=s["employer_id"] in applied_by_emp)
        closes = parse_date(s.get("closes"))
        opens = parse_date(s.get("opens"))
        if stage == "closing soon" and closes:
            key = "close:%s:%s" % (s["id"], iso(closes))
            if not store.alert_seen(key):
                store.mark_alert(key)
                left = days_between(closes, today)
                store.add_event("closing", "Closes in %d day%s: %s" %
                                (left, "" if left == 1 else "s",
                                 "%s %s" % (s["employer"], s["name"])))
                alerts.append({"kind": "closing", "days": left,
                               "text": "%s %s closes in %d day%s" %
                                       (s["employer"], s["name"], left,
                                        "" if left == 1 else "s")})
        if opens and 0 <= days_between(opens, today) <= OPENING_SOON_DAYS:
            key = "open:%s:%s" % (s["id"], iso(opens))
            if not store.alert_seen(key):
                store.mark_alert(key)
                store.add_event("opening", "Opens soon: %s %s" %
                                (s["employer"], s["name"]))
                alerts.append({"kind": "opening",
                               "text": "%s %s opens on %s" %
                                       (s["employer"], s["name"], fmt_date(opens))})
        est = scheme_estimate(s, schemes, today)
        if est and est.get("enough") and est.get("open"):
            od = parse_date(est["open"])
            if od and 0 <= days_between(od, today) <= OPENING_SOON_DAYS:
                # one alert per employer+scheme+date, not one per cycle row
                key = "est:%s:%s:%s" % (s["employer_id"],
                                        clean(s.get("name")).lower(), est["open"])
                if not store.alert_seen(key):
                    store.mark_alert(key)
                    store.add_event("estimate",
                                    "Expected to open (estimate): %s %s" %
                                    (s["employer"], s["name"]))
                    alerts.append({"kind": "estimate", "text": est["open_text"] +
                                   " — " + s["employer"] + " " + s["name"]})

    ms = int((time.time() - started) * 1000)
    note = "%d source(s), %d row(s) matched an employer" % (
        len([s for s in scan_result["sources"] if s["status"] == "ok"]),
        scan_result["considered"])
    store.add_run(scan_result["checked"], len(new_matches), ms, note)
    store.db.commit()

    if notify:
        text = "%d new match(es)" % len(new_matches)
        if alerts:
            text += ", %d alert(s): %s" % (len(alerts), alerts[0]["text"])
        mac_notification(text)

    return {"new_matches": new_matches, "alerts": alerts,
            "sources": scan_result["sources"],
            "source_errors": scan_result["source_errors"],
            "checked": scan_result["checked"], "ms": ms}


def _applied_employers(store, desk):
    """Employers with at least one confirmed job tracked as applied."""
    out = set()
    for m in store.matches("confirmed"):
        st = desk.status_for(m["site"], m["job_id"])
        if st and st["status"] in APPLIED_STATUSES:
            out.add(m["employer_id"])
    return out


def mac_notification(text, title="Graduate Scheme Radar"):
    """Optional, off by default. Text is passed as an argument, never spliced
    into the AppleScript source."""
    if sys.platform != "darwin":
        return False
    try:
        subprocess.run(
            ["osascript",
             "-e", "on run argv",
             "-e", "display notification (item 1 of argv) with title \"%s\"" %
                   title.replace('"', ""),
             "-e", "end run",
             "--", str(text)],
            timeout=10, check=False, capture_output=True)
        return True
    except Exception:
        return False


# -------------------------------------------------------------- ICS export --
def _ics_escape(text):
    s = clean(text)
    return (s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,")
             .replace("\r\n", "\\n").replace("\n", "\\n"))


def _ics_fold(line):
    """Fold at 75 octets, as RFC 5545 requires."""
    raw = line.encode("utf-8")
    if len(raw) <= 75:
        return line
    out, cur = [], b""
    for ch in line:
        b = ch.encode("utf-8")
        if len(cur) + len(b) > 74:
            out.append(cur.decode("utf-8"))
            cur = b" " + b
        else:
            cur += b
    out.append(cur.decode("utf-8"))
    return "\r\n".join(out)


def build_ics(schemes, today=None, include_estimates=True):
    """Calendar file with stable UIDs: importing twice never duplicates."""
    today = today or date.today()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0",
             "PRODID:-//Graduate Scheme Radar//EN",
             "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             "X-WR-CALNAME:Graduate Scheme Radar"]

    def event(uid, summary, day, desc, alarm_days=(7, 1)):
        d = day.strftime("%Y%m%d")
        out = ["BEGIN:VEVENT",
               "UID:%s" % uid,
               "DTSTAMP:%s" % stamp,
               "DTSTART;VALUE=DATE:%s" % d,
               "DTEND;VALUE=DATE:%s" % (day + timedelta(days=1)).strftime("%Y%m%d"),
               "SUMMARY:%s" % _ics_escape(summary),
               "DESCRIPTION:%s" % _ics_escape(desc),
               "STATUS:CONFIRMED",
               "TRANSP:TRANSPARENT"]
        for n in alarm_days:
            out += ["BEGIN:VALARM", "ACTION:DISPLAY",
                    "DESCRIPTION:%s" % _ics_escape(summary),
                    "TRIGGER:-P%dD" % n, "END:VALARM"]
        out.append("END:VEVENT")
        return out

    seen_uids = set()
    seen_est = set()
    for s in schemes:
        emp = clean(s.get("employer"))
        name = clean(s.get("name")) or "graduate scheme"
        cyc = s.get("cycle_year") or ""
        base = "radar.scheme.%s.%s" % (s["id"], cyc)
        desc = "%s — %s. Certainty: %s. %s" % (
            emp, name, clean(s.get("certainty")) or "not recorded",
            clean(s.get("notes")))
        opens, closes = parse_date(s.get("opens")), parse_date(s.get("closes"))
        if opens:
            uid = "%s.open@radar.local" % base
            if uid not in seen_uids:
                seen_uids.add(uid)
                lines += event(uid, "%s: %s opens" % (emp, name), opens, desc)
        if closes:
            uid = "%s.close@radar.local" % base
            if uid not in seen_uids:
                seen_uids.add(uid)
                lines += event(uid, "%s: %s closes" % (emp, name), closes, desc,
                               alarm_days=(14, 7, 1))
        if include_estimates:
            est = scheme_estimate(s, schemes, today)
            # one estimate event per employer + scheme + cycle, however many
            # historical rows share the group
            est_key = (s.get("employer_id"), clean(s.get("name")).lower(),
                       est.get("open") if est else "")
            if est and est.get("enough") and est.get("open") \
                    and est_key not in seen_est:
                od = parse_date(est["open"])
                if od:
                    seen_est.add(est_key)
                    uid = "%s.estopen@radar.local" % base
                    if uid not in seen_uids:
                        seen_uids.add(uid)
                        lines += event(
                            uid, "[estimate] %s: %s expected to open" % (emp, name),
                            od, estimate_explanation(est), alarm_days=(14,))
    lines.append("END:VCALENDAR")
    return "\r\n".join(_ics_fold(l) for l in lines) + "\r\n"


# ---------------------------------------------------------------- CSV I/O --
CSV_FIELDS = ["employer", "sector", "spellings", "scheme", "cycle_year", "opens",
              "closes", "stage", "url", "certainty", "notes"]


def export_csv(store):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_FIELDS, lineterminator="\n")
    w.writeheader()
    emp = {e["id"]: e for e in store.employers()}
    for s in store.schemes():
        e = emp.get(s["employer_id"], {})
        w.writerow({
            "employer": e.get("name", ""), "sector": e.get("sector", ""),
            "spellings": "|".join(e.get("spellings", [])),
            "scheme": s.get("name", ""),
            "cycle_year": s.get("cycle_year") or "",
            "opens": s.get("opens") or "", "closes": s.get("closes") or "",
            "stage": s.get("stage") or "", "url": s.get("url") or "",
            "certainty": s.get("certainty") or "",
            "notes": s.get("notes") or "",
        })
    # employers with no schemes yet still deserve a row
    with_scheme = {s["employer_id"] for s in store.schemes()}
    for e in store.employers():
        if e["id"] not in with_scheme:
            w.writerow({"employer": e["name"], "sector": e["sector"],
                        "spellings": "|".join(e["spellings"]),
                        "notes": e["notes"]})
    return buf.getvalue()


def import_csv(store, text):
    """Upsert a watchlist CSV. Blank dates stay blank - never invented."""
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValueError("That file has no header row.")
    added_e = added_s = skipped = 0
    for row in reader:
        row = {clean(k): clean(v) for k, v in row.items() if k}
        name = row.get("employer") or row.get("name") or ""
        if not name:
            skipped += 1
            continue
        spellings = [s for s in re.split(r"[|;]", row.get("spellings", "")) if s.strip()]
        before = store.db.execute(
            "SELECT 1 FROM employer WHERE name=? COLLATE NOCASE", (name,)).fetchone()
        eid = store.add_employer(name, sector=row.get("sector", ""),
                                 spellings=spellings, notes=row.get("notes", ""))
        if not before:
            added_e += 1
        scheme_name = row.get("scheme", "")
        existing = store.db.execute(
            "SELECT id FROM scheme WHERE employer_id=? AND name=? AND "
            "IFNULL(cycle_year,0)=IFNULL(?,0)",
            (eid, scheme_name, int(row["cycle_year"]) if row.get("cycle_year") else None)
        ).fetchone()
        if existing:
            store.update_scheme(
                existing["id"],
                opens=row.get("opens", ""), closes=row.get("closes", ""),
                stage=row.get("stage", ""), url=row.get("url", ""),
                certainty=row.get("certainty", ""),
                notes=row.get("notes", ""))
        else:
            store.add_scheme(
                eid, name=scheme_name,
                cycle_year=int(row["cycle_year"]) if row.get("cycle_year") else None,
                opens=row.get("opens", ""), closes=row.get("closes", ""),
                stage=row.get("stage", ""), url=row.get("url", ""),
                certainty=row.get("certainty", ""), notes=row.get("notes", ""))
            added_s += 1
    return {"employers_added": added_e, "schemes_added": added_s,
            "skipped": skipped}


# ------------------------------------------------------------ state for UI --
def build_state(scripts: Path, store: Store, today=None):
    """Everything the page needs, in one JSON-able dict."""
    today = today or date.today()
    load_site_labels(scripts)
    desk = Desk(scripts)
    scores = Scores(scripts)
    sources, src_errors = load_sources(scripts)
    employers = store.employers()
    schemes = store.schemes()
    applied_emp = _applied_employers(store, desk)
    emp_by_id = {e["id"]: e for e in employers}

    scheme_rows = []
    for s in schemes:
        stage, src_stage = compute_stage(s, today, applied=s["employer_id"] in applied_emp)
        est = scheme_estimate(s, schemes, today)
        items, score_txt = readiness(s, store, [])
        closes, opens = parse_date(s.get("closes")), parse_date(s.get("opens"))
        row = dict(s)
        row.update({
            "stage": stage, "stage_source": src_stage,
            "employer_name": s.get("employer", ""),
            "days_to_close": days_between(closes, today) if closes else None,
            "days_to_open": days_between(opens, today) if opens else None,
            "estimate": est, "estimate_text": estimate_explanation(est),
            "readiness": items, "readiness_score": score_txt,
            "applied": s["employer_id"] in applied_emp,
        })
        scheme_rows.append(row)

    match_rows = []
    for m in store.matches():
        st = desk.status_for(m["site"], m["job_id"])
        row = dict(m)
        row["label"] = _label_for(m["site"]) or m["site"]
        row["desk_status"] = st["status"] if st else ""
        row["applied"] = bool(st and st["status"] in APPLIED_STATUSES)
        row["shortlisted"] = desk.is_shortlisted(m["site"], m["job_id"])
        # the plain-English reasons were written at scan time
        row["reasons"] = [p for p in (m.get("reason") or "").split("; ") if p]
        sc = scores.get(m["site"], m["job_id"]) or {}
        row["dup"] = sc.get("dup") == 1            # repeats are hidden by default
        row["dup_count"] = sc.get("dup_count")
        row["uk"] = sc.get("uk") or ""             # UK / Not UK / Unclear
        row["confidence"] = sc.get("confidence") or ""
        row["score_band"] = sc.get("band") or m.get("band") or ""
        match_rows.append(row)

    # readiness now knows which applications are actually tracked as applied
    for row in scheme_rows:
        items, score_txt = readiness(row, store, match_rows)
        row["readiness"] = items
        row["readiness_score"] = score_txt

    seeds = store.seeds()
    events = store.events(80)
    runs = store.runs(10)
    return {
        "today": iso(today),
        "employers": employers,
        "schemes": scheme_rows,
        "matches": match_rows,
        "seeds": seeds,
        "events": events,
        "runs": runs,
        "sources": sources,
        "source_errors": src_errors,
        "clashes": find_clashes(scheme_rows, today),
        "config": {"notify": store.config("notify", "0") == "1",
                   "closing_soon_days": CLOSING_SOON_DAYS,
                   "opening_soon_days": OPENING_SOON_DAYS},
        "counts": {
            "employers": len(employers),
            "schemes": len(scheme_rows),
            "proposed": sum(1 for m in match_rows if m["status"] == "proposed"),
            "confirmed": sum(1 for m in match_rows if m["status"] == "confirmed"),
        },
    }


def summary_cards(store, today=None):
    """Mission Control cards: cheap, own database only."""
    today = today or date.today()
    proposed = store.db.execute(
        "SELECT COUNT(*) c FROM match WHERE status='proposed'").fetchone()["c"]
    closing = opening = 0
    for s in store.schemes():
        stage, _ = compute_stage(s, today)
        if stage == "closing soon":
            closing += 1
        opens = parse_date(s.get("opens"))
        if opens and 0 <= days_between(opens, today) <= OPENING_SOON_DAYS:
            opening += 1
    cards = [
        {"title": "New matches", "value": str(proposed),
         "detail": "waiting for you to confirm" if proposed else "nothing new to confirm",
         "path": "/#/matches"},
        {"title": "Closing soon", "value": str(closing),
         "detail": "within %d days" % CLOSING_SOON_DAYS,
         "path": "/#/year"},
        {"title": "Opening soon", "value": str(opening),
         "detail": "within %d days" % OPENING_SOON_DAYS,
         "path": "/#/year"},
    ]
    return {"cards": cards}


# ------------------------------------------------------- job / company add --
def job_detail(scripts: Path, site, job_id):
    """Read one advert (read-only) for the 'Add to radar' page."""
    sources, _ = load_sources(scripts)
    src = next((s for s in sources if s["key"] == site), None)
    if not src or src["status"] != "ok":
        return None
    labels = {_label_for(site), site}
    conn = ro_connect(src["path"])
    try:
        cols = table_columns(conn, "jobs")
        want = [c for c in ("job_id", "source", "title", "company", "location",
                            "salary", "closing_date", "posted_date", "job_url",
                            "apply_url") if c in cols]
        q = "SELECT %s FROM jobs WHERE job_id=? AND source IN (%s)" % (
            ",".join('"%s"' % c for c in want),
            ",".join("?" * len(labels)))
        row = conn.execute(q, [job_id] + list(labels)).fetchone()
        if row is None:
            row = conn.execute(
                "SELECT %s FROM jobs WHERE job_id=?" %
                ",".join('"%s"' % c for c in want), (job_id,)).fetchone()
        if row is None:
            return None
        out = {c: clean(v) for c, v in zip(want, row)}
        out["site"] = site
        out["label"] = src["label"]
        out["job_url"] = safe_http(out.get("job_url"))
        out["apply_url"] = safe_http(out.get("apply_url"))
        return out
    finally:
        conn.close()


def add_job(scripts: Path, store: Store, site, job_id, employer_id=None,
            employer_name="", scheme_name="", cycle_year=None):
    """Turn an advert into a confirmed watchlist match. Called by a POST."""
    load_site_labels(scripts)
    detail = job_detail(scripts, site, job_id)
    if not detail:
        raise ValueError("That advert was not found in %s." % site)
    if not employer_id:
        if not clean(employer_name):
            raise ValueError("Choose or type an employer.")
        employer_id = store.add_employer(employer_name)
    emp = store.employer(employer_id)
    if not emp:
        raise ValueError("Unknown employer.")
    reason = "added by hand from an advert"
    if not name_matches(detail.get("company"), [emp["name"]] + emp["spellings"]):
        # Do not silently accept a mismatched company: say so in the record.
        reason += "; company on the advert was '%s'" % clean(detail.get("company"))
    sid = None
    if clean(scheme_name):
        sid = store.add_scheme(employer_id, name=scheme_name,
                               cycle_year=cycle_year or date.today().year)
    job_key = "%s:%s" % (site, job_id)
    url = detail.get("job_url") or detail.get("apply_url") or ""
    cols = ["job_key", "site", "job_id", "employer_id", "scheme_id", "title",
            "company", "url", "status", "reason", "first_found", "last_found"]
    vals = {"job_key": job_key, "site": site, "job_id": job_id,
            "employer_id": employer_id, "scheme_id": sid,
            "title": detail.get("title", ""), "company": detail.get("company", ""),
            "url": url, "status": "confirmed", "reason": reason,
            "first_found": today_now(), "last_found": today_now()}
    store.db.execute(
        _insert_sql("match", cols, {"status": "'confirmed'"}) +
        " ON CONFLICT(job_key) DO UPDATE SET status='confirmed', "
        "employer_id=excluded.employer_id, "
        "scheme_id=COALESCE(excluded.scheme_id, scheme_id), "
        "reason=excluded.reason",
        [vals[c] for c in cols if c != "status"])
    store.mark_seen(job_key, site, job_id)
    store.add_event("match", "Watched: %s" % emp["name"],
                    detail.get("title", ""), job_key)
    store.db.commit()
    return {"job_key": job_key, "employer_id": employer_id, "employer": emp["name"]}


# ------------------------------------------------------------------- CLI ---
def cmd_check(args):
    scripts, radar_dir = resolve_paths(args.root)
    store = Store(radar_dir)
    try:
        notify = args.notify or store.config("notify", "0") == "1"
        result = run_check(scripts, store, notify=notify)
        if args.json:
            print(json.dumps(result, indent=2, default=str))
            return 0
        print("Graduate Scheme Radar — check at %s" % today_now())
        print("Scanned %d adverts in %d ms." % (result["checked"], result["ms"]))
        for s in result["sources"]:
            line = "  %-22s %s" % (s["label"], s["status"])
            if s["status"] == "ok":
                line += "  (%d employer rows, %d new)" % (s.get("rows", 0),
                                                          s.get("new", 0))
            elif s.get("detail"):
                line += "  — " + str(s["detail"])[:80]
            print(line)
        for e in result["source_errors"]:
            print("  ! " + e)
        if result["new_matches"]:
            print("\n%d new match(es):" % len(result["new_matches"]))
            for nm in result["new_matches"]:
                print("  [%s] %s — %s (%s)" % (nm["label"], nm["employer"],
                                               nm["title"], nm["company"]))
        else:
            print("\nNo new matches.")
        if result["alerts"]:
            print("\nAlerts:")
            for a in result["alerts"]:
                print("  - " + a["text"])
        return 0
    finally:
        store.close()


def cmd_status(args):
    scripts, radar_dir = resolve_paths(args.root)
    store = Store(radar_dir)
    try:
        state = build_state(scripts, store)
        print(json.dumps({"counts": state["counts"],
                          "sources": [{"label": s["label"], "status": s["status"]}
                                      for s in state["sources"]],
                          "runs": state["runs"][:3]}, indent=2))
    finally:
        store.close()


def cmd_serve(args):
    import server
    return server.main(["server.py", "--root", args.root] if args.root
                       else ["server.py"])


def cmd_export(args, kind):
    scripts, radar_dir = resolve_paths(args.root)
    store = Store(radar_dir)
    try:
        if kind == "csv":
            sys.stdout.write(export_csv(store))
        else:
            sys.stdout.write(build_ics(store.schemes()))
    finally:
        store.close()


def cmd_seeds(args):
    _scripts, radar_dir = resolve_paths(args.root)
    store = Store(radar_dir)
    try:
        store.load_seeds()
        print("Seed list loaded: %d employers waiting for you to accept or "
              "remove them." % len(store.seeds()))
    finally:
        store.close()


def main(argv=None):
    ap = argparse.ArgumentParser(prog="radar.py",
                                 description="Graduate Scheme Radar")
    ap.add_argument("--root", default=None,
                    help="project folder containing site-scraping-scripts/")
    sub = ap.add_subparsers(dest="cmd")

    c = sub.add_parser("check", help="scan every job database for new matches")
    c.add_argument("--json", action="store_true")
    c.add_argument("--notify", action="store_true",
                   help="send a macOS notification (off by default)")
    c.set_defaults(fn=cmd_check)

    s = sub.add_parser("status", help="short JSON summary")
    s.set_defaults(fn=cmd_status)

    v = sub.add_parser("serve", help="start the local web app")
    v.set_defaults(fn=cmd_serve)

    e = sub.add_parser("export-csv", help="watchlist as CSV on stdout")
    e.set_defaults(fn=lambda a: cmd_export(a, "csv"))

    i = sub.add_parser("export-ics", help="calendar as .ics on stdout")
    i.set_defaults(fn=lambda a: cmd_export(a, "ics"))

    d = sub.add_parser("seeds", help="load the built-in seed list")
    d.set_defaults(fn=cmd_seeds)

    args = ap.parse_args(argv)
    if not getattr(args, "fn", None):
        ap.print_help()
        return 0
    return args.fn(args) or 0


if __name__ == "__main__":
    sys.exit(main())
