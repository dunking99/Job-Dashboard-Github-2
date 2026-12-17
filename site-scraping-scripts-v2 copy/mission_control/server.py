"""Mission Control: a blank page in the Job Finder design, to build on.

Run:  python server.py        (then open http://127.0.0.1:7600)
Needs nothing installed: Python's standard library only. Reads and writes no job data.
The AI account dropdown reads account names (never keys) from OmniRoute and saves the choice in ../ai/account.json.
/open/<name> (see APPS) starts that app if needed, then sends the browser to it.
Fonts come from the per-site finder (../finders/bright/static/fonts).
"""
import json
import os
import socket
import sqlite3
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
FONTS = HERE.parent / "finders" / "bright" / "static" / "fonts"
PORT = 7600
# Sidebar buttons that open another app: name -> (folder or launcher next to this one, port).
APPS = {
    "jobs": ("finders/all_sites", 7507),
    "jobs-in": ("jobs_in", 7640),
    "interview": ("gym", 7610),
    "graduate-radar": ("radar", 7620),
    "companies": ("dossiers", 7630),
    "cv-lab": ("apply", int(os.environ.get("DESK_PORT", "7513"))),
}
# Helpers that must be up whenever an app is opened: app -> (folder, port, script). Checked on every open, so one
# that has been closed comes back the next time Start All or the sidebar button is used.
ALSO = {"jobs": ("apply", 7513, "desk.py")}
START_LOCK = threading.Lock()
ACCOUNT_FILE = HERE.parent / "ai" / "account.json"
OMNIROUTE_DB = Path.home() / ".omniroute" / "storage.sqlite"
HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}
MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml"}


def listening(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


def start_app(folder, port, script="server.py"):
    """True once the app is answering; starts it first if it is not running."""
    with START_LOCK:
        if listening(port):
            return True
        home = HERE.parent / folder
        if home.suffix == ".command":
            if not home.is_file() or not os.access(home, os.X_OK):
                return False
            command, cwd = [str(home)], home.parent
        else:
            if not (home / script).is_file():
                return False
            command, cwd = [sys.executable, script], home
        child = subprocess.Popen(command, cwd=cwd, env=dict(os.environ, FEATURE_PORT=str(port)),
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            if listening(port):
                return True
            if child.poll() is not None:
                break
            time.sleep(0.2)
        return False


def accounts():
    """Active agy accounts, in OmniRoute's order. Only id and name are read."""
    try:
        con = sqlite3.connect(OMNIROUTE_DB.as_uri() + "?mode=ro", uri=True, timeout=3)
        try:
            rows = con.execute("SELECT id, name FROM provider_connections WHERE provider='agy' AND is_active=1 "
                               "ORDER BY priority, name").fetchall()
        finally:
            con.close()
    except sqlite3.Error:
        return []
    return [{"id": i, "label": f"#{n} {name}"} for n, (i, name) in enumerate(rows, 1)]


def chosen():
    try:
        return str(json.loads(ACCOUNT_FILE.read_text(encoding="utf-8"))["connection"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, code, data):
        self.send(code, json.dumps(data).encode(), "application/json")

    def do_POST(self):
        origin = (self.headers.get("Origin") or "").removeprefix("http://")
        if (urlparse(self.path).path != "/api/ai-account" or self.headers.get("Host") not in HOSTS or origin not in HOSTS
                or self.headers.get("Content-Type") != "application/json"):
            return self.send_json(403, {"error": "refused"})
        try:
            wanted = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 1000)))["connection"]
        except (ValueError, KeyError, TypeError):
            return self.send_json(400, {"error": "bad request"})
        if wanted != "" and wanted not in [a["id"] for a in accounts()]:
            return self.send_json(400, {"error": "unknown account"})
        tmp = ACCOUNT_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps({"connection": wanted}), encoding="utf-8")
        os.replace(tmp, ACCOUNT_FILE)
        self.send_json(200, {"selected": wanted})

    def do_GET(self):
        rel = urlparse(self.path).path.lstrip("/") or "index.html"
        if rel == "api/ai-account":
            if self.headers.get("Host") not in HOSTS:
                return self.send_json(403, {"error": "refused"})
            return self.send_json(200, {"accounts": accounts(), "selected": chosen()})
        if rel.startswith("open/") and rel[len("open/"):] in APPS:
            name = rel[len("open/"):]
            folder, port = APPS[name]
            if not start_app(folder, port, "desk.py" if name == "cv-lab" else "server.py"):
                return self.send(500, f"It did not start. Try the launcher in the {folder} folder.".encode(), "text/plain")
            if name in ALSO:
                start_app(*ALSO[name])   # if it fails, the app itself still opens
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{port}/{'lab' if name == 'cv-lab' else ''}")
            self.send_header("Content-Length", "0")
            return self.end_headers()
        base = STATIC
        if rel.startswith("fonts/"):
            base, rel = FONTS, rel[len("fonts/"):]
        f = (base / rel).resolve()
        if base.resolve() in f.parents and f.is_file():
            return self.send(200, f.read_bytes(), MIME.get(f.suffix, "application/octet-stream"))
        self.send(404, b"Not found", "text/plain")


def main():
    import os as _os, sys as _sys; _sys.path.append(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../apply")); from cvlab import security as _lab_security; _lab_security.install(Handler)   # Host and Origin checks
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Mission Control running at http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
