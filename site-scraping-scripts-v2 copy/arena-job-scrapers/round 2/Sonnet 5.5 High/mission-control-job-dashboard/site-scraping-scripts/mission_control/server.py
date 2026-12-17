#!/usr/bin/env python3
"""Mission Control - one home for your UK job hunt.

    python server.py                  start it (http://127.0.0.1:8600)
    python server.py --root PATH      use another project folder (PATH/site-scraping-scripts) - for testing
    python server.py --selftest       run the self-test on fake data (no network)
    python server.py --speedtest --jobs 253000     build a big fake data set and time the index and searches

Standard library only. Binds to 127.0.0.1 only. Never writes to the job databases.
"""
import argparse
import atexit
import json
import mimetypes
import os
import sys
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))

from config import Config, clean, safe_url  # noqa: E402
from indexer import Indexer  # noqa: E402
from procs import Features, Runner, Tools, http_json  # noqa: E402
from queries import QueryError, Queries  # noqa: E402
from userdata import McState, UserData, UserError  # noqa: E402

CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; connect-src 'self'; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
MAX_BODY = 200_000


class App:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.idx = Indexer(cfg)
        self.ud = UserData(cfg)
        self.mc = McState(cfg)
        self.q = Queries(cfg, self.idx, self.ud, self.mc)
        self.features = Features(cfg)
        self.q.features = self.features
        self.tools = Tools(cfg)
        self.runner = Runner(cfg, on_done=lambda: self.idx.request_refresh())

    def start_background(self):
        self.idx.start_background()
        self.features.start_monitor()

    def shutdown(self):
        self.idx.stopping = True
        self.features.shutdown()
        self.tools.shutdown()

    # ------------------------------------------------------------------ helpers
    def check_job(self, b):
        src, jid = b.get("src"), b.get("job_id")
        if src not in self.cfg.by_key or not isinstance(jid, str) or not jid or len(jid) > 600:
            raise UserError("Unknown job.")
        return src, jid

    def details(self, src, jid):
        with self.q.pool.get() as con:
            ir = con.execute("SELECT * FROM jobs WHERE src=? AND job_id=?", (src, jid)).fetchone()
        live = self.q.live_job(src, jid) or {}
        if not ir and not live:
            raise UserError("That job is not in the index or its database.")
        return dict(title=(ir["title"] if ir else None) or clean(live.get("title")),
                    company=(ir["company"] if ir else None) or clean(live.get("company")),
                    location=(ir["location"] if ir else None) or clean(live.get("location")),
                    salary=(ir["salary"] if ir else None) or clean(live.get("salary")),
                    closing_date=(ir["closing"] if ir else None) or clean(live.get("closing_date")),
                    job_url=clean(live.get("job_url")), sector=ir["sector"] if ir else None)

    # ------------------------------------------------------------------ GET API
    def api_get(self, path, p):
        q = self.q
        if path == "/api/health":
            return dict(ok=True, app="mission_control")
        if path == "/api/meta":
            return dict(today=self.cfg.today(), port=self.cfg.port, fts=self.idx.fts, version=self.idx.version,
                        sources=[dict(key=s["key"], label=s["label"], icon=s["icon"]) for s in self.cfg.sources],
                        facets=q.facets(), baseline=self.mc.baseline(), index=dict(self.idx.status),
                        features=self.features.listing())
        if path == "/api/home":
            return q.home()
        if path == "/api/search":
            return q.search(p)
        if path == "/api/job":
            src, jid = (p.get("src") or [""])[0], (p.get("job_id") or [""])[0]
            d = q.job_detail(src, jid)
            if d is None:
                raise LookupError("No such job.")
            return d
        if path == "/api/triage":
            return q.triage(p)
        if path == "/api/applications":
            return q.applications()
        if path == "/api/employers":
            return q.employers(p)
        if path == "/api/insights":
            return q.insights()
        if path == "/api/sources":
            return dict(sources=q.sources_health(), overview=q.health_overview())
        if path == "/api/saved_searches":
            return dict(searches=q.saved_searches(counts=(p.get("counts") or ["1"])[0] != "0"))
        if path == "/api/features":
            return dict(features=self.features.listing())
        if path == "/api/features/cards":
            return dict(features=self.features.cards())
        if path == "/api/tools":
            return dict(tools=self.tools.listing())
        if path == "/api/run/status":
            try:
                since = int((p.get("since") or ["0"])[0])
            except ValueError:
                since = 0
            return self.runner.status(since)
        if path == "/api/index/status":
            return dict(self.idx.status, version=self.idx.version, size_mb=round(self.idx.size_bytes() / 1048576, 1))
        raise LookupError("No such page.")

    # ------------------------------------------------------------------ POST API
    def api_post(self, path, b):
        if path == "/api/save":
            src, jid = self.check_job(b)
            self.ud.save_job(src, jid, self.details(src, jid), note=b.get("note") if isinstance(b.get("note"), str) else None)
            return dict(ok=True)
        if path == "/api/unsave":
            src, jid = self.check_job(b)
            self.ud.unsave_job(src, jid)
            return dict(ok=True)
        if path == "/api/note":
            src, jid = self.check_job(b)
            note = b.get("note")
            if not isinstance(note, str):
                raise UserError("Note must be text.")
            self.ud.set_note(src, jid, note, self.details(src, jid))
            return dict(ok=True)
        if path == "/api/app":
            src, jid = self.check_job(b)
            status, notes = b.get("status"), b.get("notes")
            if status is not None and not isinstance(status, str) or notes is not None and not isinstance(notes, str):
                raise UserError("Bad values.")
            self.ud.set_application(src, jid, status, notes)
            return dict(ok=True)
        if path == "/api/dismiss":
            src, jid = self.check_job(b)
            self.mc.dismiss(src, jid, undo=bool(b.get("undo")))
            return dict(ok=True)
        if path == "/api/search/save":
            params = b.get("params")
            if not isinstance(params, dict):
                raise UserError("Nothing to save.")
            clean_params = {str(k)[:30]: ([str(x)[:200] for x in v][:20] if isinstance(v, list) else str(v)[:200])
                            for k, v in params.items() if k not in ("page",)}
            return dict(ok=True, id=self.mc.add_search(b.get("name"), clean_params))
        if path == "/api/search/delete":
            self.mc.delete_search(b.get("id"))
            return dict(ok=True)
        if path == "/api/mark_seen":
            self.mc.mark_seen()
            return dict(ok=True)
        if path == "/api/features/start":
            return self.features.start(b.get("key"))
        if path == "/api/tools/start":
            return self.tools.start(b.get("key"))
        if path == "/api/run/start":
            ok, msg = self.runner.start(b.get("key"))
            if not ok:
                raise UserError(msg)
            return dict(ok=True)
        if path == "/api/index/refresh":
            self.idx.request_refresh(force=bool(b.get("force")))
            return dict(ok=True)
        raise LookupError("No such action.")


def make_handler(app: App):
    cfg = app.cfg

    class Handler(BaseHTTPRequestHandler):
        server_version = "MissionControl"
        sys_version = ""

        def log_message(self, fmt, *args):
            pass

        # ---- safety
        def allowed_hosts(self):
            port = self.server.server_address[1]
            return {"127.0.0.1:%d" % port, "localhost:%d" % port}

        def guard(self, post=False):
            hosts = self.allowed_hosts()
            if (self.headers.get("Host") or "").lower() not in hosts:
                self.fail(403, "Wrong Host header.")
                return False
            sfs = (self.headers.get("Sec-Fetch-Site") or "").lower()
            if sfs and sfs not in ("same-origin", "none"):
                self.fail(403, "Cross-site request refused.")
                return False
            if post:
                origin = self.headers.get("Origin")
                if origin is not None and origin.lower() not in {"http://" + h for h in hosts}:
                    self.fail(403, "Request from another website refused.")
                    return False
                ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
                if ctype != "application/json":
                    self.fail(415, "Expected JSON.")
                    return False
            return True

        # ---- output
        def send(self, code, body, ctype, extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Security-Policy", CSP)
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def json(self, obj, code=200):
            self.send(code, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"),
                      "application/json; charset=utf-8")

        def fail(self, code, msg):
            self.json(dict(error=msg), code)

        # ---- routing
        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            try:
                if not self.guard():
                    return
                u = urlparse(self.path)
                path, p = u.path, parse_qs(u.query, keep_blank_values=False)
                if path.startswith("/api/"):
                    try:
                        self.json(app.api_get(path, p))
                    except LookupError as e:
                        self.fail(404, str(e))
                    except (QueryError, UserError) as e:
                        self.fail(400, str(e))
                    return
                if path.startswith("/go/"):
                    return self.go(path, {k: v[0] for k, v in p.items()})
                return self.static(path)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception:
                traceback.print_exc()
                try:
                    self.fail(500, "Something went wrong inside Mission Control (details are in the terminal).")
                except Exception:
                    pass

        def do_POST(self):
            try:
                if not self.guard(post=True):
                    return
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_BODY:
                    return self.fail(413, "Too large.")
                raw = self.rfile.read(n) if n else b"{}"
                try:
                    body = json.loads(raw.decode("utf-8") or "{}")
                    if not isinstance(body, dict):
                        raise ValueError
                except ValueError:
                    return self.fail(400, "Bad JSON.")
                path = urlparse(self.path).path
                try:
                    self.json(app.api_post(path, body))
                except LookupError as e:
                    self.fail(404, str(e))
                except (QueryError, UserError) as e:
                    self.fail(400, str(e))
                except OSError as e:
                    self.fail(500, "Could not write: %s" % e)
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as e:
                traceback.print_exc()
                try:
                    self.fail(500, "Something went wrong inside Mission Control: %s" % type(e).__name__)
                except Exception:
                    pass

        def static(self, path):
            if path in ("/", "/index.html"):
                name = "index.html"
            elif path.startswith("/static/"):
                name = path[len("/static/"):]
            else:
                return self.fail(404, "Not found.")
            f = (cfg.static / name).resolve()
            if cfg.static.resolve() not in f.parents or not f.is_file():
                return self.fail(404, "Not found.")
            ctype = mimetypes.guess_type(str(f))[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype.endswith("javascript") or ctype.endswith("json") or ctype.endswith("svg+xml"):
                ctype += "; charset=utf-8"
            self.send(200, f.read_bytes(), ctype)

        def redirect(self, url):
            self.send(302, b"", "text/plain", {"Location": url})

        def go_error(self, msg):
            page = ("<!doctype html><meta charset=utf-8><title>Could not open</title>"
                    "<body style='font-family:sans-serif;max-width:40em;margin:3em auto'>"
                    "<h2>Could not open that</h2><p>%s</p><p><a href='/'>Back to Mission Control</a></p>" % (
                        msg.replace("&", "&amp;").replace("<", "&lt;")))
            self.send(502, page.encode("utf-8"), "text/html; charset=utf-8")

        def go(self, path, q):
            """Open a plug-in or tool, starting it first when it is not running."""
            if path == "/go/feature":
                f, msg = app.features.ensure_running(q.get("key", ""), timeout=9)
                if not f:
                    return self.go_error(msg)
                return self.redirect(app.features.target_url(f, q.get("kind", ""), q))
            if path == "/go/tool":
                t = app.tools.get(q.get("key", ""))
                if not t:
                    return self.go_error("Unknown tool.")
                ok, msg = app.tools.ensure_running(t["key"], timeout=12)
                if not ok:
                    return self.go_error(msg)
                base = "http://127.0.0.1:%d" % t["port"]
                if t["key"] == "desk" and q.get("kind") == "job" and q.get("src") in cfg.by_key and q.get("job_id"):
                    return self.redirect(base + "/job?key=" + quote("%s:%s" % (q["src"], q["job_id"]), safe=""))
                return self.redirect(base + "/")
            self.go_error("Unknown link.")

    return Handler


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"     # on Windows this would let another program steal the port


def build_server(app, port=None):
    port = app.cfg.port if port is None else port
    srv = Server(("127.0.0.1", port), make_handler(app))
    app.cfg.port = srv.server_address[1]
    return srv


def main(argv=None):
    ap = argparse.ArgumentParser(description="Mission Control - your job hunt, in one place.")
    ap.add_argument("--root", help="use PATH/site-scraping-scripts instead of this folder's parent (testing)")
    ap.add_argument("--port", type=int, help="port (default 8600, or MC_PORT)")
    ap.add_argument("--no-browser", action="store_true", help="do not open a browser window")
    ap.add_argument("--reindex", action="store_true", help="re-read every database from scratch")
    ap.add_argument("--selftest", action="store_true", help="run the self-test on fake data")
    ap.add_argument("--speedtest", action="store_true", help="time the index and searches on fake data")
    ap.add_argument("--jobs", type=int, default=253000, help="fake job count for --speedtest")
    args = ap.parse_args(argv)
    if args.selftest or args.speedtest:
        import selftest
        return selftest.run() if args.selftest else selftest.speed(args.jobs)

    cfg = Config(root=args.root, port=args.port)
    url_for = lambda port: "http://127.0.0.1:%d/" % port
    try:
        app = App(cfg)
        srv = build_server(app)
    except OSError as e:
        try:
            info = http_json("http://127.0.0.1:%d/api/health" % cfg.port, 1.0)
        except Exception:
            info = None
        if isinstance(info, dict) and info.get("app") == "mission_control":
            print("Mission Control is already running - opening it.")
            if not args.no_browser:
                webbrowser.open(url_for(cfg.port))
            return 0
        print("Could not start: port %d is busy or not allowed (%s). Set MC_PORT to use another port." % (cfg.port, e))
        return 1
    atexit.register(app.shutdown)
    if args.reindex:
        app.idx.force_next = True
    app.start_background()
    print("Mission Control is running at %s" % url_for(cfg.port))
    print("Reading job databases under: %s" % cfg.scripts)
    print("Press Ctrl+C (or close this window) to stop.")
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url_for(cfg.port))).start()
    try:
        srv.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        srv.server_close()
        app.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
