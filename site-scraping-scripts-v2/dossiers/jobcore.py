"""Shared plumbing for the AI Job Reader and the Employer Dossiers.

The very same file sits in both folders so each app works on its own. If you edit it
(for example the EXTRA_SOURCES list below), make the same edit in both copies.
Standard library only. Nothing here ever writes to your job databases.
"""
import html
import importlib.util
import json
import os
import re
import sqlite3
import sys
import time
import traceback
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# ---------------------------------------------------------------------------
# EDIT HERE: extra job databases. Each is added to your SOURCES unless its key
# or its database path is already listed there. (key, label, path under SCRIPTS)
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

# My own tool databases, relative to SCRIPTS (all opened read-only).
TOOLS = {"scores": ("relevance", "scores.sqlite"), "lifecycle": ("lifecycle.sqlite",),
         "shortlist": ("shortlist.sqlite",), "desk": ("apply", "desk.sqlite"),
         "ch": ("companies_house.sqlite",)}

STATE = {"scripts": "", "app_dir": "", "sources": {}}
JOB_COLS = ["title", "company", "location", "salary", "posted_date", "closing_date",
            "job_url", "apply_url", "first_seen", "last_seen"]


# ------------------------------------------------------------------ setup
def find_scripts(root, app_dir):
    if root:
        return os.path.join(os.path.abspath(root), "site-scraping-scripts")
    return os.path.dirname(os.path.abspath(app_dir))


def init(scripts, app_dir):
    sys.dont_write_bytecode = True   # importing sources.py / ai_client must never drop __pycache__ folders in SCRIPTS
    STATE["scripts"] = os.path.abspath(scripts)
    STATE["app_dir"] = os.path.abspath(app_dir)
    STATE["sources"] = _load_sources(STATE["scripts"])


def spath(*parts):
    return os.path.join(STATE["scripts"], *parts)


def data_dir():
    d = os.environ.get("FEATURE_DATA_DIR") or STATE["app_dir"]
    os.makedirs(d, exist_ok=True)
    return d


def _load_sources(scripts):
    out, mod = {}, None
    path = os.path.join(scripts, "sources.py")
    if os.path.isfile(path):
        try:
            spec = importlib.util.spec_from_file_location("_user_sources", path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception as e:
            print("Could not load sources.py:", e)
            mod = None
    if mod is not None:
        for k, v in dict(getattr(mod, "SOURCES", {})).items():
            try:
                p = mod.db_path(k)
            except Exception:
                p = None
            if not p:
                p = os.path.join(v.get("dir", ""), v.get("db", ""))
            out[k] = {"label": v.get("label", k), "icon": v.get("icon", ""), "path": os.path.abspath(p)}
    listed = {os.path.normcase(e["path"]) for e in out.values()}
    for k, label, rel in EXTRA_SOURCES:
        p = os.path.abspath(os.path.join(scripts, *rel.split("/")))
        if k in out or os.path.normcase(p) in listed:
            continue
        out[k] = {"label": label, "icon": "", "path": p}
    return out


def sources():
    for s in STATE["sources"].values():
        s["exists"] = os.path.isfile(s["path"])
    return STATE["sources"]


def label_of(key):
    return (sources().get(key) or {}).get("label", key)


def peer_port(folder, default):
    try:
        with open(spath(folder, "feature.json"), encoding="utf-8") as f:
            return int(json.load(f)["port"])
    except Exception:
        return default


def load_ai():
    d = os.path.join(STATE["scripts"], "ai")
    if d not in sys.path:
        sys.path.insert(0, d)
    try:
        import ai_client
        return ai_client
    except Exception:
        return None


# ------------------------------------------------------------ small helpers
def today():
    return date.today().isoformat()


def now_iso():
    return datetime.now().isoformat(timespec="seconds")


def known(v):
    return v is not None and str(v).strip() not in ("", "_unknown_")


def clean(v):
    return str(v).strip() if known(v) else ""


def chunks(seq, n):
    seq = list(seq)
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


def qs(items):
    return ",".join("?" * len(items))


def safe_url(u):
    u = (u or "").strip()
    try:
        p = urlparse(u)
    except ValueError:
        return ""
    return u if p.scheme in ("http", "https") and p.netloc else ""


def plain(s):
    """Advert text as plain text: markup removed, scripts dropped, spacing tidied."""
    if not known(s):
        return ""
    s = str(s)
    s = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", " ", s)
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>|</h[1-6]>", "\n", s)
    s = re.sub(r"</?[A-Za-z][^>]*>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"[ \t\r\f\v\u00a0]+", " ", s)
    s = re.sub(r" ?\n ?", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


LEG = r"(limited|ltd|plc|llp|lp|inc|llc|gmbh|ag|uk|co)"


def key(n):
    """Company key, made exactly as the Companies House file's key column was made."""
    n = (n or "").lower().replace("&", " and ").replace("'", "").replace("\u2019", "")
    n = re.sub(r"[^a-z0-9]+", " ", n).strip()
    n = re.sub(r"^the ", "", n)
    while True:
        m = re.sub(r"\s" + LEG + r"$", "", n)
        if m == n:
            return n
        n = m


# ------------------------------------------------------ read-only databases
def ro(path, deadline=None):
    uri = Path(os.path.abspath(path)).as_uri() + "?mode=ro"
    con = sqlite3.connect(uri, uri=True, timeout=5.0, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA query_only=ON")
    con.execute("SELECT 1 FROM sqlite_master LIMIT 1")
    if deadline:
        end = time.monotonic() + deadline
        con.set_progress_handler(lambda: 1 if time.monotonic() > end else 0, 20000)
    return con


def try_ro(path, deadline=None):
    if not os.path.isfile(path):
        return None
    try:
        return ro(path, deadline)
    except sqlite3.Error:
        return None


def tool(name, deadline=None):
    return try_ro(spath(*TOOLS[name]), deadline)


def rows(con, sql, args=()):
    for attempt in range(3):
        try:
            return [dict(r) for r in con.execute(sql, tuple(args)).fetchall()]
        except sqlite3.OperationalError as e:
            if "locked" in str(e) or "busy" in str(e):
                time.sleep(0.5 * (attempt + 1))
                continue
            raise
    raise sqlite3.OperationalError("the database stayed locked")


def srows(con, sql, args=()):
    try:
        return rows(con, sql, args)
    except sqlite3.Error:
        return []


def has_table(con, name):
    return bool(srows(con, "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)))


def source_values(con):
    out, cur = [], None
    while len(out) < 20:
        if cur is None:
            r = con.execute("SELECT source FROM jobs ORDER BY source LIMIT 1").fetchone()
        else:
            r = con.execute("SELECT source FROM jobs WHERE source > ? ORDER BY source LIMIT 1", (cur,)).fetchone()
        if not r:
            break
        cur = r[0]
        out.append(cur)
    return out


def order_checker(con):
    """None if the database has no usable job_order, else a function: is this job in the site's last list?"""
    try:
        if not has_table(con, "job_order") or not con.execute("SELECT 1 FROM job_order LIMIT 1").fetchone():
            return None
    except sqlite3.Error:
        return None
    return lambda jid: con.execute("SELECT 1 FROM job_order WHERE job_id=?", (jid,)).fetchone() is not None


def closed_state(closing, in_order):
    """(closed?, why). in_order is None when the source has no usable job_order."""
    if in_order is False:
        return True, "not in the site's latest full list"
    if closing and re.fullmatch(r"\d{4}-\d{2}-\d{2}", closing) and closing < today():
        return True, "closing date has passed"
    return False, ""


def fetch_jobs(site_key, ids, desc=False):
    """{job_id: dict} for adverts in one source database. Missing columns come back empty."""
    src, out = sources().get(site_key), {}
    ids = list(dict.fromkeys(ids))
    if not src or not src["exists"] or not ids:
        return out
    con = try_ro(src["path"])
    if con is None:
        return out
    try:
        cols = {r["name"] for r in con.execute("PRAGMA table_info(jobs)")}
        sel = ", ".join((c if c in cols else "NULL") + " AS " + c for c in JOB_COLS)
        sel += ", LENGTH(description) AS dlen" + (", description" if desc else "")
        svals = source_values(con)
        inside = order_checker(con)
        for part in chunks(ids, 400):
            sql = (f"SELECT job_id, {sel} FROM jobs WHERE source IN ({qs(svals)}) "
                   f"AND job_id IN ({qs(part)})")
            for r in rows(con, sql, svals + part):
                d = {c: clean(r[c]) for c in JOB_COLS}
                d["job_id"], d["site"], d["source"] = r["job_id"], site_key, src["label"]
                d["dlen"] = r["dlen"] or 0
                d["has_desc"] = d["dlen"] > 40
                if desc:
                    d["description"] = r["description"] if known(r["description"]) else ""
                d["closed"], d["closed_why"] = closed_state(d["closing_date"], None if inside is None else inside(r["job_id"]))
                out[r["job_id"]] = d
    except sqlite3.Error as e:
        print(f"Could not read {site_key}: {e}")
    finally:
        con.close()
    return out


def lifecycle_map(site_key, ids):
    con, out = tool("lifecycle"), {}
    if con is None:
        return out
    try:
        for part in chunks(ids, 400):
            for r in rows(con, "SELECT job_id, status, reason, first_seen, last_seen, closed_on, runs_missed FROM status "
                               f"WHERE site IN (?,?) AND job_id IN ({qs(part)})", [label_of(site_key), site_key] + part):
                out[r["job_id"]] = r
    except sqlite3.Error:
        pass
    finally:
        con.close()
    return out


def score_map(site_key, ids):
    con, out = tool("scores"), {}
    if con is None:
        return out
    try:
        for part in chunks(ids, 400):
            for r in rows(con, "SELECT job_id, score, band, confidence, reasons, uk, sector, level, field, years, dup, dup_count "
                               f"FROM scores WHERE site=? AND job_id IN ({qs(part)})", [site_key] + part):
                out[r["job_id"]] = r
    except sqlite3.Error:
        pass
    finally:
        con.close()
    return out


def reason_texts():
    con = tool("scores")
    if con is None:
        return {}
    try:
        return {r["id"]: r["text"] for r in rows(con, "SELECT id, text FROM reason_text")}
    except sqlite3.Error:
        return {}
    finally:
        con.close()


def decode_reasons(s, texts):
    out = []
    for part in str(s or "").split(","):
        a, _, b = part.partition(":")
        try:
            pts, rid = int(a), int(b)
        except ValueError:
            continue
        out.append({"points": pts, "text": texts.get(rid, f"reason #{rid}")})
    return out


def scored_at():
    con = tool("scores")
    if con is None:
        return ""
    try:
        r = srows(con, "SELECT value FROM meta WHERE key='scored_at'")
        return r[0]["value"] if r else ""
    finally:
        con.close()


def shortlist_map():
    con, out = tool("shortlist"), {}
    if con is None:
        return out
    l2k = {s["label"]: k for k, s in sources().items()}
    try:
        for r in rows(con, "SELECT site, job_id, title, company, saved_at, note FROM shortlist"):
            out[(l2k.get(r["site"], r["site"]), r["job_id"])] = r
    except sqlite3.Error:
        pass
    finally:
        con.close()
    return out


def track_map():
    con, out = tool("desk"), {}
    if con is None:
        return out
    try:
        for r in rows(con, "SELECT key, status, applied_at, updated_at, notes FROM track"):
            site, _, jid = (r["key"] or "").partition(":")
            out[(site, jid)] = r
    except sqlite3.Error:
        pass
    finally:
        con.close()
    return out


def events_for(site_key, job_id):
    con = tool("desk")
    if con is None:
        return []
    try:
        return srows(con, "SELECT at, what FROM events WHERE key=? ORDER BY at", (f"{site_key}:{job_id}",))
    finally:
        con.close()


# ------------------------------------------------------- my own databases
def dbx(path, schema, sql, args=()):
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(schema)
        with con:
            cur = con.execute(sql, tuple(args))
            return [dict(r) for r in cur.fetchall()] if cur.description else []
    finally:
        con.close()


def dbtx(path, schema, fn):
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        con.executescript(schema)
        with con:
            return fn(con)
    finally:
        con.close()


# ------------------------------------------------------------- web server
class HttpError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


class Raw:
    def __init__(self, body, ctype="text/html; charset=utf-8", status=200):
        self.body, self.ctype, self.status = body, ctype, status


class Req:
    def __init__(self, path, query, body):
        self.path, self.q, self.body = path, query, body

    def arg(self, name, default=""):
        return self.q.get(name, default)


MIME = {".woff2": "font/woff2", ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'")
CORS_PATHS = ("/api/health", "/api/summary")
CORS_ORIGINS = ("http://127.0.0.1:7600", "http://localhost:7600")


def make_server(port, routes, static_dir, pages):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, status, body, ctype, path=""):
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy", CSP)
            origin = self.headers.get("Origin")
            if origin in CORS_ORIGINS and path in CORS_PATHS and self.command == "GET":
                self.send_header("Access-Control-Allow-Origin", origin)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, status=200, path=""):
            self._send(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", path)

        def _dispatch(self, method):
            path = ""
            try:
                u = urlparse(self.path)
                path = u.path
                p = self.server.server_address[1]
                if (self.headers.get("Host") or "").lower() not in (f"127.0.0.1:{p}", f"localhost:{p}"):
                    raise HttpError(403, "Unexpected Host header")
                body = {}
                if method == "POST":
                    origin = self.headers.get("Origin")
                    if origin is None:
                        if self.headers.get("Sec-Fetch-Site") not in (None, "same-origin", "none"):
                            raise HttpError(403, "Request from another website refused")
                    elif origin not in (f"http://127.0.0.1:{p}", f"http://localhost:{p}"):
                        raise HttpError(403, "Request from another website refused")
                    if "application/json" not in (self.headers.get("Content-Type") or "").lower():
                        raise HttpError(415, "JSON required")
                    n = int(self.headers.get("Content-Length") or 0)
                    if n > 2_000_000:
                        raise HttpError(413, "Request too large")
                    raw = self.rfile.read(n) if n else b"{}"
                    try:
                        body = json.loads(raw or b"{}")
                    except ValueError:
                        raise HttpError(400, "Bad JSON") from None
                    if not isinstance(body, dict):
                        raise HttpError(400, "JSON object required")
                query = {k: v[0] for k, v in parse_qs(u.query, keep_blank_values=True).items()}
                fn = routes.get(method, {}).get(path)
                if fn is not None:
                    result = fn(Req(path, query, body))
                elif method == "GET" and path in pages:
                    result = self._static("index.html")
                elif method == "GET" and path.startswith("/static/"):
                    result = self._static(path[len("/static/"):])
                else:
                    raise HttpError(404, "Not found")
                if isinstance(result, Raw):
                    self._send(result.status, result.body, result.ctype, path)
                else:
                    self._json(result, 200, path)
            except HttpError as e:
                self._json({"error": e.message}, e.code)
            except Exception as e:
                traceback.print_exc()
                self._json({"error": f"{type(e).__name__}: {e}"}, 500)

        def _static(self, rel):
            base = os.path.realpath(static_dir)
            p = os.path.realpath(os.path.join(base, rel))
            if not p.startswith(base + os.sep) or not os.path.isfile(p):
                raise HttpError(404, "Not found")
            with open(p, "rb") as f:
                return Raw(f.read(), MIME.get(os.path.splitext(p)[1].lower(), "application/octet-stream"))

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

    ThreadingHTTPServer.daemon_threads = True
    import os as _os, sys as _sys; _sys.path.append(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../apply")); from cvlab import security as _lab_security; _lab_security.install(H)   # Host and Origin checks
    return ThreadingHTTPServer(("127.0.0.1", port), H)


def base_routes(feature_key, summary_fn):
    def health(req):
        return {"ok": True, "key": feature_key}

    def summary(req):
        try:
            return {"cards": summary_fn()}
        except Exception:
            traceback.print_exc()
            return {"cards": []}
    return {"GET": {"/api/health": health, "/api/summary": summary}, "POST": {}}


def serve(feature_key, default_port, routes, static_dir, pages):
    port = int(os.environ.get("FEATURE_PORT") or default_port)
    try:
        srv = make_server(port, routes, static_dir, pages)
    except OSError as e:
        print(f"Could not start on port {port}: {e}. Is it already running?")
        return 1
    print(f"{feature_key} is running at http://127.0.0.1:{port}   (press Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0
