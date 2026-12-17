"""Jobs In  -  http://127.0.0.1:7640

One page to see every job site, update any or all of them, pause and resume, and find out what is wrong.
Run:  python server.py      (the port comes from FEATURE_PORT, default 7640)
Standard library only (Python 3.9+). Reads the job databases read-only; keeps its own history in data/jobs_in.sqlite.
It drives each site's own finder (the ports come from ../finders/all_sites/server.py) and never contacts a job site.
"""
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
from catalogue import load_catalogue  # noqa: E402
from engine import Engine  # noqa: E402
from store import Store  # noqa: E402

STATIC = HERE / "static"
FONTS = HERE.parent / "finders" / "bright" / "static" / "fonts"      # the same fonts Mission Control uses
DEFAULT_PORT = 7640
MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8",
        ".woff2": "font/woff2", ".svg": "image/svg+xml"}
MAX_BODY = 200000


def make_handler(engine):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        # ---- helpers
        def hosts(self):
            port = self.server.server_address[1]
            return {"127.0.0.1:%d" % port, "localhost:%d" % port}

        def send(self, code, body, ctype, extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def json(self, code, data):
            self.send(code, json.dumps(data).encode("utf-8"), "application/json")

        def host_ok(self):
            return self.headers.get("Host") in self.hosts()

        def origin_ok(self):
            """Anything that starts or stops work must come from this page itself: right Host, right Origin, JSON."""
            origin = (self.headers.get("Origin") or "")
            if origin.startswith("http://"):
                origin = origin[len("http://"):]
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip()
            return self.host_ok() and origin in self.hosts() and ctype == "application/json"

        # ---- GET
        def do_GET(self):
            u = urlparse(self.path)
            qs = parse_qs(u.query)
            if u.path.startswith("/api/"):
                if not self.host_ok():
                    return self.json(403, {"error": "refused"})
                return self.api_get(u.path, qs)
            if not self.host_ok():
                return self.send(403, b"refused", "text/plain")
            rel = u.path.lstrip("/") or "index.html"
            base = STATIC
            if rel.startswith("fonts/"):
                base, rel = FONTS, rel[len("fonts/"):]
            f = (base / unquote(rel)).resolve()
            if base.resolve() in f.parents and f.is_file():
                return self.send(200, f.read_bytes(), MIME.get(f.suffix, "application/octet-stream"))
            self.send(404, b"Not found", "text/plain")

        def api_get(self, path, qs):
            g = lambda k, d="": (qs.get(k) or [d])[0]
            parts = path.strip("/").split("/")
            try:
                if path == "/api/state":
                    return self.json(200, engine.state())
                if path == "/api/health":
                    key = g("site") or None
                    if key and key not in engine.by_key:
                        return self.json(404, {"error": "unknown site"})
                    return self.json(200, engine.health_report(key, fresh=g("fresh") == "1"))
                if len(parts) == 3 and parts[:2] == ["api", "sites"]:
                    d = engine.detail(parts[2])
                    return self.json(200, d) if d else self.json(404, {"error": "unknown site"})
                if len(parts) == 4 and parts[:2] == ["api", "sites"] and parts[3] == "log":
                    out = engine.log(parts[2], g("run") or None, int(g("since", "0") or 0))
                    return self.json(200, out) if out else self.json(404, {"error": "no such log"})
                if len(parts) == 4 and parts[:2] == ["api", "sites"] and parts[3] == "script":
                    return self.script(parts[2])
            except (ValueError, TypeError):
                return self.json(400, {"error": "bad request"})
            self.json(404, {"error": "not found"})

        def script(self, key):
            """UniHub's paste-in script, fetched from its finder (this computer) so the page can show and copy it."""
            site = engine.by_key.get(key)
            if not site or not site["script_path"]:
                return self.json(404, {"error": "this site has no script"})
            if self.headers.get("Sec-Fetch-Site") == "cross-site":
                return self.json(403, {"error": "refused"})
            ok, text = engine.client.get(site["port"], site["script_path"])
            if not ok:
                return self.json(409, {"error": "The finder has no script right now: start the update first (%s)." % text})
            self.send(200, text.encode("utf-8"), "text/plain; charset=utf-8")

        # ---- POST
        def do_POST(self):
            u = urlparse(self.path)
            if not self.origin_ok():
                return self.json(403, {"error": "refused"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_BODY:
                    return self.json(413, {"error": "too big"})
                body = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return self.json(400, {"error": "bad request"})
            parts = u.path.strip("/").split("/")
            try:
                return self.api_post(u.path, parts, body)
            except (ValueError, TypeError, KeyError) as e:
                return self.json(400, {"error": str(e) or "bad request"})

        def api_post(self, path, parts, body):
            keys = [k for k in (body.get("sites") or []) if isinstance(k, str)]
            mode = body.get("mode") if body.get("mode") in ("site", "selected", "due", "resume") else "selected"
            if path == "/api/plan":
                return self.json(200, engine.plan(mode, keys, body.get("options") or {}))
            if path == "/api/queue":
                confirm = [k for k in (body.get("confirm_needs") or []) if isinstance(k, str)]
                return self.json(200, engine.enqueue(mode, keys, body.get("options") or {}, confirm))
            if path == "/api/pause-all":
                return self.json(200, engine.pause_all())
            if path == "/api/resume-all":
                return self.json(200, engine.resume_all())
            if path == "/api/settings":
                if "max_parallel" in body:
                    engine.set_max_parallel(body["max_parallel"])
                return self.json(200, {"ok": True})
            if len(parts) == 4 and parts[:2] == ["api", "sites"]:
                key, action = parts[2], parts[3]
                if key not in engine.by_key:
                    return self.json(404, {"error": "unknown site"})
                if action == "pause":
                    return self.json(200, engine.pause(key))
                if action == "hold":
                    engine.set_hold(key, bool(body.get("on")))
                    return self.json(200, {"ok": True})
                if action == "settings":
                    if "every_days" in body:
                        engine.set_every_days(key, body["every_days"])
                    return self.json(200, {"ok": True})
                if action == "start-finder":
                    return self.json(200, engine.start_finder(key))
            self.json(404, {"error": "not found"})

    import os as _os, sys as _sys; _sys.path.append(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../apply")); from cvlab import security as _lab_security; _lab_security.install(Handler)   # Host and Origin checks
    return Handler


def build_engine(data_dir=None):
    data = Path(data_dir or os.environ.get("JOBS_IN_DATA") or HERE / "data")
    sites, starter = load_catalogue()
    return Engine(sites, Store(data / "jobs_in.sqlite"), starter=starter)


def create_server(engine, port):
    return ThreadingHTTPServer(("127.0.0.1", port), make_handler(engine))


def main():
    port = int(os.environ.get("FEATURE_PORT") or DEFAULT_PORT)
    engine = build_engine()
    try:
        srv = create_server(engine, port)
    except OSError as e:
        sys.exit("Could not use port %d (%s). Is Jobs In already open? Try http://127.0.0.1:%d" % (port, e, port))
    engine.start_background()
    print("Jobs In running at http://127.0.0.1:%d  (Ctrl+C to stop)" % port)
    print("Closing this window does not stop an update that a finder is already running.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        engine.stop()


if __name__ == "__main__":
    main()
