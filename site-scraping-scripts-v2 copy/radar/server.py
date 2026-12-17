"""Graduate Scheme Radar - local web server (127.0.0.1 only, standard library only).

    python server.py                 start on port 7620 (FEATURE_PORT overrides)
    python server.py --root PATH     use PATH/site-scraping-scripts (testing with fake data)
    python server.py --selftest      run the built-in tests on temporary data
"""
import argparse
import datetime as dt
import json
import os
import sys
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import radarcore as rc  # noqa: E402

STATIC = os.path.join(HERE, "static")
MAX_BODY = 6 * 1024 * 1024
MISSION_CONTROL = ("http://127.0.0.1:7600", "http://localhost:7600")
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; base-uri 'none'; form-action 'self'; "
       "frame-ancestors 'self' http://127.0.0.1:7600 http://localhost:7600")
PAGES = {"/": "index.html", "/index.html": "index.html", "/job": "index.html", "/company": "index.html",
         "/app.js": "app.js", "/app.css": "app.css"}
FONT_FILES = {"/fonts/bricolage-grotesque.woff2", "/fonts/figtree.woff2"}
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8"}


class Raw:
    def __init__(self, body, ctype, headers=None):
        self.body = body if isinstance(body, bytes) else body.encode("utf-8")
        self.ctype = ctype
        self.headers = headers or {}


# ---------------------------------------------------------------- GET routes
def g_health(app, q):
    return {"ok": True, "key": rc.APP_KEY}


def g_summary(app, q):
    return rc.summary_payload(app)


def g_entries(app, q):
    return rc.entries_payload(app)


def g_alerts(app, q):
    return rc.alerts_payload(app)


def g_matches(app, q):
    return rc.list_matches(app, q.get("status", "pending"))


def g_insights(app, q):
    return rc.insights_payload(app)


def g_sources(app, q):
    return rc.sources_payload(app)


def g_seeds(app, q):
    own = app.db()
    try:
        return {"seeds": rc.seed_list(own)}
    finally:
        own.close()


def g_job(app, q):
    return rc.lookup_job(app, q.get("site", ""), q.get("job_id", ""))


def g_company(app, q):
    return rc.company_lookup(app, q.get("name", ""))


def g_check_status(app, q):
    s = app.check_state
    return {"running": s["running"], "current": s["current"], "progress": s["progress"][-30:],
            "result": s["result"], "error": s["error"]}


def g_export(app, q):
    own = app.db()
    try:
        text = rc.export_csv(own)
    finally:
        own.close()
    return Raw(text, "text/csv; charset=utf-8", {"Content-Disposition": 'attachment; filename="radar-watchlist.csv"'})


def g_ics(app, q):
    own = app.db()
    try:
        text = rc.build_ics(own)
    finally:
        own.close()
    return Raw(text, "text/calendar; charset=utf-8", {"Content-Disposition": 'attachment; filename="graduate-scheme-radar.ics"'})


GET_ROUTES = {"/api/health": g_health, "/api/summary": g_summary, "/api/entries": g_entries,
              "/api/alerts": g_alerts, "/api/matches": g_matches, "/api/insights": g_insights,
              "/api/sources": g_sources, "/api/seeds": g_seeds, "/api/job": g_job, "/api/company": g_company,
              "/api/check/status": g_check_status, "/api/export.csv": g_export, "/api/calendar.ics": g_ics}
CORS_OK = ("/api/health", "/api/summary")    # read-only, so Mission Control may read them from its page


# --------------------------------------------------------------- POST routes
def _with_db(app, fn):
    own = app.db()
    try:
        return fn(own)
    finally:
        own.close()


def p_entry_save(app, b):
    eid = b.get("id")
    new_id = _with_db(app, lambda o: rc.save_entry(o, b, int(eid) if eid else None))
    return {"ok": True, "id": new_id}


def p_entry_delete(app, b):
    _with_db(app, lambda o: rc.delete_entry(o, int(b.get("id") or 0)))
    return {"ok": True}


def p_checklist(app, b):
    _with_db(app, lambda o: rc.set_checklist(o, int(b.get("id") or 0), str(b.get("key") or ""), b.get("done")))
    return {"ok": True}


def p_from_job(app, b):
    return {"ok": True, "id": rc.add_from_job(app, b)}


def p_decide(app, b):
    ids = b.get("ids") if isinstance(b.get("ids"), list) else [b.get("id")]
    msgs = _with_db(app, lambda o: rc.decide_matches(o, ids, str(b.get("decision") or ""),
                                                      bool(b.get("apply_dates")), b.get("entry_id")))
    return {"ok": True, "messages": msgs}


def p_seen(app, b):
    _with_db(app, lambda o: rc.mark_seen(o, b.get("ids") if isinstance(b.get("ids"), list) else None))
    return {"ok": True}


def p_check(app, b):
    return {"ok": True, "started": app.start_check(bool(b.get("full")))}


def p_import(app, b):
    return _with_db(app, lambda o: rc.import_csv(o, str(b.get("csv") or "")))


def p_seed_add(app, b):
    from seeds import SEEDS
    if b.get("all"):
        own = app.db()
        try:
            states = {r["seed_id"]: r["state"] for r in own.execute("SELECT seed_id, state FROM seed_state")}
        finally:
            own.close()
        ids = [s["id"] for s in SEEDS if states.get(s["id"]) not in ("added", "dismissed")]
    else:
        ids = [str(i) for i in (b.get("ids") or [])]
    return {"ok": True, "added": _with_db(app, lambda o: rc.seed_add(o, ids))}


def p_seed_state(state):
    def fn(app, b):
        _with_db(app, lambda o: rc.seed_set_state(o, str(b.get("id") or ""), state))
        return {"ok": True}
    return fn


def p_settings(app, b):
    return {"ok": True, "settings": _with_db(app, lambda o: rc.set_settings(o, b))}


POST_ROUTES = {"/api/entries/save": p_entry_save, "/api/entries/delete": p_entry_delete,
               "/api/entries/checklist": p_checklist, "/api/entries/from_job": p_from_job,
               "/api/matches/decide": p_decide, "/api/matches/seen": p_seen, "/api/check": p_check,
               "/api/import": p_import, "/api/seeds/add": p_seed_add,
               "/api/seeds/dismiss": p_seed_state("dismissed"), "/api/seeds/restore": p_seed_state("new"),
               "/api/settings": p_settings}


# ------------------------------------------------------------------- server
class RadarServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = (os.name != "nt")   # on Windows this option would let a second program share the port


class Handler(BaseHTTPRequestHandler):
    server_version = "GradRadar/1.0"
    sys_version = ""

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype, extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", CSP)
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code=200, extra=None):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8", extra)

    def _gate(self, is_post):
        host = (self.headers.get("Host") or "").strip().lower()
        if host not in self.server.allowed_hosts:
            self._json({"error": "Unexpected Host header."}, 403)
            return False
        if is_post:
            origin = self.headers.get("Origin")
            if origin is not None and origin.strip().lower() not in self.server.allowed_origins:
                self._json({"error": "Requests from other websites are not accepted."}, 403)
                return False
            sfs = (self.headers.get("Sec-Fetch-Site") or "").lower()
            if sfs and sfs not in ("same-origin", "none"):
                self._json({"error": "Requests from other websites are not accepted."}, 403)
                return False
            ct = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ct != "application/json":
                self._json({"error": "Content-Type must be application/json."}, 415)
                return False
        return True

    def _read_raw(self):
        """Read the request body first, so early refusals never leave unread data on the socket."""
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return b"", "Bad Content-Length."
        if n > MAX_BODY:
            return b"", "That upload is too large."
        return (self.rfile.read(n) if n > 0 else b""), ""

    def _body(self):
        raw, err = self._raw
        if err:
            raise ValueError(err)
        data = json.loads(raw.decode("utf-8")) if raw else {}
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object.")
        return data

    def do_GET(self):
        self._handle(False)

    def do_POST(self):
        self._handle(True)

    def _handle(self, is_post):
        try:
            if is_post:
                self._raw = self._read_raw()
            if not self._gate(is_post):
                return
            u = urllib.parse.urlsplit(self.path)
            path = u.path
            app = self.server.app
            if is_post:
                fn = POST_ROUTES.get(path)
                if fn is None:
                    return self._json({"error": "Not found."}, 404)
                return self._json(fn(app, self._body()))
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query, keep_blank_values=True).items()}
            fn = GET_ROUTES.get(path)
            if fn is not None:
                out = fn(app, q)
                if isinstance(out, Raw):
                    return self._send(200, out.body, out.ctype, out.headers)
                extra = {}
                origin = (self.headers.get("Origin") or "").strip().lower()
                if path in CORS_OK and origin in MISSION_CONTROL:
                    extra["Access-Control-Allow-Origin"] = origin
                return self._json(out, 200, extra)
            if path in FONT_FILES:
                with open(os.path.join(STATIC, path.lstrip("/")), "rb") as f:
                    return self._send(200, f.read(), "font/woff2", {"Cache-Control": "max-age=86400"})
            name = PAGES.get(path)
            if name:
                with open(os.path.join(STATIC, name), "rb") as f:
                    body = f.read()
                return self._send(200, body, TYPES[os.path.splitext(name)[1]])
            self._json({"error": "Not found."}, 404)
        except ValueError as e:
            self._json({"error": str(e)}, 400)
        except Exception:
            traceback.print_exc()
            self._json({"error": "Something went wrong inside the radar. Details are in the terminal window."}, 500)


def make_server(app, port):
    import os as _os, sys as _sys; _sys.path.append(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../apply")); from cvlab import security as _lab_security; _lab_security.install(Handler)   # Host and Origin checks
    srv = RadarServer(("127.0.0.1", port), Handler)
    srv.app = app
    p = srv.server_address[1]
    srv.allowed_hosts = {"127.0.0.1:%d" % p, "localhost:%d" % p}
    srv.allowed_origins = {"http://127.0.0.1:%d" % p, "http://localhost:%d" % p}
    return srv


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description="Graduate Scheme Radar web server")
    ap.add_argument("--root", help="use PATH/site-scraping-scripts (for testing)")
    ap.add_argument("--data", help="path of the radar's own database file")
    ap.add_argument("--port", type=int)
    ap.add_argument("--today", help="pretend today is YYYY-MM-DD (testing)")
    ap.add_argument("--selftest", action="store_true", help="run the built-in tests on temporary data")
    a = ap.parse_args(argv)
    if a.today:
        rc.set_today(dt.date.fromisoformat(a.today))
    if a.selftest:
        import selftest
        return selftest.run(a.root)
    port = a.port
    if not port:
        try:
            port = int(os.environ.get("FEATURE_PORT") or rc.manifest_port())
        except ValueError:
            port = rc.manifest_port()
    app = rc.make_app(a.root, a.data)
    try:
        srv = make_server(app, port)
    except OSError as e:
        print("Could not start on port %d: %s" % (port, e))
        print("Is the radar already running? Open http://127.0.0.1:%d" % port)
        return 1
    print("Graduate Scheme Radar: http://127.0.0.1:%d   (Ctrl+C to stop)" % port)
    print("Reading job databases from: %s" % app.scripts)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
