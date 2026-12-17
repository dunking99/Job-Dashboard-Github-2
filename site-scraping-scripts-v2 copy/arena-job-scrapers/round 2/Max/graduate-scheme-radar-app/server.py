#!/usr/bin/env python3
"""Graduate Scheme Radar - local web server.

Standard library only, bound to 127.0.0.1. Serves one page plus a JSON API.
Every request that changes data is a POST and is rejected if it did not come
from this machine's own copy of the app (Host + Origin checks).

    python server.py                 start on the feature.json / FEATURE_PORT port
    python server.py --root PATH     use PATH/site-scraping-scripts as SCRIPTS
    python server.py --selftest      run the offline test suite (no network)
    python server.py --selftest --root DEST   test against a fake project
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from contextlib import contextmanager
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import radar  # noqa: E402

INDEX = HERE / "index.html"


def feature_port():
    try:
        data = json.loads((HERE / "feature.json").read_text(encoding="utf-8"))
        return int(data.get("port") or radar.DEFAULT_PORT)
    except Exception:
        return radar.DEFAULT_PORT


def allowed_origins(port):
    return {"http://127.0.0.1:%d" % port, "http://localhost:%d" % port,
            "http://[::1]:%d" % port}


def check_request(headers, port, mutating):
    """Return None when a request is acceptable, otherwise a reason string.

    headers: any mapping (the tests use a plain dict).
    """
    host = str(headers.get("Host") or "").split(",")[0].strip().lower()
    ok_hosts = {"127.0.0.1:%d" % port, "localhost:%d" % port,
                "[::1]:%d" % port}
    if host not in ok_hosts:
        return "Host header is not this machine (%r)" % host
    if not mutating:
        return None
    origin = str(headers.get("Origin") or "").strip().rstrip("/")
    if origin:
        if origin not in allowed_origins(port):
            return "cross-site Origin (%r)" % origin
        return None
    site = str(headers.get("Sec-Fetch-Site") or "").strip().lower()
    if site:
        if site not in ("same-origin", "none"):
            return "cross-site request (Sec-Fetch-Site=%r)" % site
        return None
    referer = str(headers.get("Referer") or "").strip()
    if referer:
        if not any(referer.startswith(o) for o in allowed_origins(port)):
            return "cross-site Referer (%r)" % referer
        return None
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "GraduateSchemeRadar/1.0"
    protocol_version = "HTTP/1.1"

    # ------------------------------------------------------------- plumbing
    def log_message(self, fmt, *args):
        if getattr(self.server, "verbose", False):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    @property
    def cfg(self):
        return self.server.cfg

    def _send(self, code, body, ctype="text/plain; charset=utf-8",
              extra=None):
        if isinstance(body, str):
            body = body.encode("utf-8", "replace")
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'unsafe-inline'; "
                             "style-src 'unsafe-inline'; img-src data:; "
                             "connect-src 'self'; form-action 'self'; "
                             "base-uri 'none'; frame-ancestors 'none'")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, obj, code=200):
        self._send(code, json.dumps(obj, default=str),
                   "application/json; charset=utf-8")

    def _page(self):
        try:
            self._send(200, INDEX.read_text(encoding="utf-8"),
                       "text/html; charset=utf-8")
        except OSError:
            self._send(500, "index.html is missing from the radar folder.")

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0 or n > 4_000_000:
            raise ValueError("Missing or oversized request body.")
        raw = self.rfile.read(n)
        try:
            return json.loads(raw.decode("utf-8"))
        except Exception as e:                     # noqa: BLE001
            raise ValueError("Request body must be JSON: %s" % e)

    @contextmanager
    def _store(self):
        store = radar.Store(self.cfg["radar_dir"])
        try:
            yield store
        finally:
            store.close()

    # ---------------------------------------------------------------- GET
    def do_GET(self):                              # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        q = {k: v[0] for k, v in parse_qs(parsed.query).items()}

        err = check_request(self.headers, self.cfg["port"], mutating=False)
        if err:
            self._json({"ok": False, "error": err}, 403)
            return

        try:
            if path in ("/", "/index.html", "/job", "/company"):
                self._page()
            elif path == "/api/health":
                self._json({"ok": True, "key": radar.APP})
            elif path == "/api/summary":
                with self._store() as store:
                    self._json(radar.summary_cards(store))
            elif path == "/api/state":
                with self._store() as store:
                    self._json(radar.build_state(self.cfg["scripts"], store))
            elif path == "/api/job":
                detail = radar.job_detail(self.cfg["scripts"],
                                          q.get("site", ""), q.get("job_id", ""))
                self._json({"ok": detail is not None, "job": detail})
            elif path == "/api/company":
                name = q.get("name", "")
                with self._store() as store:
                    watched = store.db.execute(
                        "SELECT id, name FROM employer WHERE name=? COLLATE NOCASE",
                        (name,)).fetchone()
                self._json({"ok": True, "name": name,
                            "watched": bool(watched),
                            "employer_id": watched["id"] if watched else None})
            elif path in ("/export/csv", "/export.ics", "/export/ics",
                          "/export.csv"):
                with self._store() as store:
                    if "csv" in path:
                        data = radar.export_csv(store)
                        self._send(200, data, "text/csv; charset=utf-8",
                                   {"Content-Disposition":
                                    'attachment; filename="radar-watchlist.csv"'})
                    else:
                        data = radar.build_ics(store.schemes())
                        self._send(200, data, "text/calendar; charset=utf-8",
                                   {"Content-Disposition":
                                    'attachment; filename="radar.ics"'})
            else:
                self._json({"ok": False, "error": "not found"}, 404)
        except Exception as e:                     # noqa: BLE001
            traceback.print_exc()
            self._json({"ok": False, "error": str(e)}, 500)

    # --------------------------------------------------------------- POST
    def do_POST(self):                             # noqa: N802
        path = urlparse(self.path).path
        err = check_request(self.headers, self.cfg["port"], mutating=True)
        if err:
            self._json({"ok": False, "error": err}, 403)
            return
        try:
            data = self._body()
        except ValueError as e:
            self._json({"ok": False, "error": str(e)}, 400)
            return
        try:
            out = self._route_post(path, data)
            self._json(out)
        except ValueError as e:
            self._json({"ok": False, "error": str(e)}, 400)
        except Exception as e:                     # noqa: BLE001
            traceback.print_exc()
            self._json({"ok": False, "error": str(e)}, 500)

    def _route_post(self, path, d):
        with self._store() as store:
            if path == "/api/employer":
                action = d.get("action", "save")
                if action == "delete":
                    store.delete_employer(int(d.get("id") or 0))
                    return {"ok": True, "deleted": True}
                sp = d.get("spellings") or []
                if isinstance(sp, str):
                    sp = [s for s in sp.replace(";", "|").split("|")]
                eid = store.add_employer(d.get("name", ""), sector=d.get("sector", ""),
                                         spellings=sp, notes=d.get("notes", ""))
                if d.get("id") and int(d["id"]) != eid:
                    pass
                return {"ok": True, "employer_id": eid}

            if path == "/api/scheme":
                action = d.get("action", "save")
                if action == "delete":
                    store.delete_scheme(int(d.get("id") or 0))
                    return {"ok": True, "deleted": True}
                fields = {k: d.get(k) for k in
                          ("name", "cycle_year", "opens", "closes", "stage",
                           "url", "certainty", "notes")}
                if d.get("employer_id"):        # never clear it by omission
                    fields["employer_id"] = d.get("employer_id")
                if d.get("id"):
                    store.update_scheme(int(d["id"]), **fields)
                    sid = int(d["id"])
                else:
                    if not d.get("employer_id"):
                        raise ValueError("Choose an employer for this scheme.")
                    sid = store.add_scheme(
                        int(d.get("employer_id")),
                        name=fields.get("name") or "",
                        cycle_year=fields.get("cycle_year") or None,
                        opens=fields.get("opens") or "",
                        closes=fields.get("closes") or "",
                        stage=fields.get("stage") or "",
                        url=fields.get("url") or "",
                        certainty=fields.get("certainty") or "",
                        notes=fields.get("notes") or "")
                return {"ok": True, "scheme_id": sid}

            if path == "/api/match":
                key = d.get("job_key", "")
                action = d.get("action", "")
                statuses = {"propose": "proposed", "confirm": "confirmed",
                            "reject": "rejected", "forget": "forget"}
                if action not in statuses:
                    raise ValueError("Unknown match action.")
                if d.get("employer_id"):
                    eid = int(d["employer_id"])
                    own = store.db.execute(
                        "SELECT id FROM scheme WHERE employer_id=? ORDER BY id "
                        "LIMIT 1", (eid,)).fetchone()
                    store.db.execute(
                        "UPDATE match SET employer_id=?, scheme_id=? WHERE job_key=?",
                        (eid, own["id"] if own else None, key))
                    store.db.commit()
                store.set_match_status(key, statuses[action])
                if action == "confirm":
                    store.add_event("match", "Confirmed: %s" % key)
                if action == "reject":
                    store.add_event("match", "Rejected: %s" % key)
                return {"ok": True, "job_key": key, "status": statuses[action]}

            if path == "/api/seeds":
                action = d.get("action")
                if action in ("accept", "remove", "pending"):
                    store.set_seed(d.get("slug", ""), action)
                    if action == "accept":
                        self._accept_seed(store, d.get("slug", ""))
                elif action == "accept_all":
                    rows = store.seeds()
                    for r in rows:
                        if d.get("sector") and r["sector"] != d["sector"]:
                            continue
                        if r["state"] == "pending":
                            store.set_seed(r["slug"], "accepted")
                            self._accept_seed(store, r["slug"])
                return {"ok": True}

            if path == "/api/check":
                result = radar.run_check(self.cfg["scripts"], store)
                return {"ok": True, "result": result}

            if path == "/api/import":
                res = radar.import_csv(store, d.get("csv", ""))
                return {"ok": True, "imported": res}

            if path == "/api/job":
                res = radar.add_job(
                    self.cfg["scripts"], store, d.get("site", ""),
                    d.get("job_id", ""), employer_id=d.get("employer_id") or None,
                    employer_name=d.get("employer_name", ""),
                    scheme_name=d.get("scheme_name", ""),
                    cycle_year=d.get("cycle_year") or None)
                return {"ok": True, **res}

            if path == "/api/config":
                if "notify" in d:
                    store.set_config("notify", "1" if d["notify"] else "0")
                return {"ok": True, "notify": store.config("notify", "0") == "1"}

            if path == "/api/checklist":
                store.set_checklist(int(d.get("scheme_id") or 0),
                                    d.get("item", ""), bool(d.get("done")))
                return {"ok": True}
        raise ValueError("Unknown endpoint %s" % path)

    @staticmethod
    def _accept_seed(store, slug):
        rows = {r["slug"]: r for r in store.seeds()}
        r = rows.get(slug)
        if not r:
            return
        eid = store.add_employer(r["name"], sector=r["sector"],
                                 notes=r["notes"])
        exists = store.db.execute(
            "SELECT id FROM scheme WHERE employer_id=? AND name=?",
            (eid, r["scheme"])).fetchone()
        if not exists:
            store.add_scheme(eid, name=r["scheme"],
                             cycle_year=date.today().year, url=r["url"],
                             notes="Dates not recorded yet - fill them in "
                                   "from the employer's own careers page.",
                             certainty="")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def build_server(root=None, port=None, verbose=False):
    scripts, radar_dir = radar.resolve_paths(root)
    port = int(port or os.environ.get("FEATURE_PORT") or feature_port())
    srv = Server(("127.0.0.1", port), Handler)
    srv.verbose = verbose
    srv.cfg = {"scripts": scripts, "radar_dir": radar_dir, "port": port}
    return srv


def main(argv=None):
    ap = argparse.ArgumentParser(prog="server.py")
    ap.add_argument("--root", default=None,
                    help="project folder containing site-scraping-scripts/")
    ap.add_argument("--port", default=None)
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--selftest", action="store_true",
                    help="run the offline tests and exit")
    args = ap.parse_args(argv)

    if args.selftest:
        import selftest
        return selftest.run(root=args.root)

    srv = build_server(root=args.root, port=args.port, verbose=args.verbose)
    port = srv.cfg["port"]
    print("Graduate Scheme Radar")
    print("  address   http://127.0.0.1:%d/" % port)
    print("  scripts   %s" % srv.cfg["scripts"])
    print("  radar db  %s" % (srv.cfg["radar_dir"] / (radar.APP + ".sqlite")))
    print("  stop with Ctrl-C")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
