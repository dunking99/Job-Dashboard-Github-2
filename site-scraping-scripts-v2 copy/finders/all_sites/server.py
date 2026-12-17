"""Job Finder (all sites): one page with a tab per site, one step up from the per-site finders.

Run:  python server.py        (then open http://127.0.0.1:7507)
Needs nothing installed: Python's standard library only.

This app keeps NO job data and NO copy of any site's code. Every tab is that site's own finder
(../finder = Bright Network, ../finder_unihub = UniHub, ../finder_prospects, ../finder_targetjobs, ../finder_milkround, ../finder_efinancialcareers) running on its own port, and this server only
  - starts a site's finder if it is not already running (and stops only the ones it started itself),
  - asks each finder for its live numbers (the counts on the tabs),
  - serves the tab bar page.
So updating a site (its own "Update jobs" button) shows up here at once, and each finder still works on its own.

To add a site later: build its finder the same way (a server.py that listens on FINDER_PORT), then add one entry to SITES.
"""
import atexit
import json
import os
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent                                   # site-scraping-scripts
STATIC = HERE / "static"
sys.path.insert(0, str(ROOT))
import live_reload
LOGS = HERE / "logs"
PORT = int(os.environ.get("FINDER_ALL_PORT", "7507"))

# One entry per site. "dir" = the folder of that site's finder (it must have a server.py that reads FINDER_PORT).
SITES = [
    # the combined page: every site's open jobs in one list (it reads the other finders' databases)
    {"key": "all", "label": "All Jobs", "dir": ROOT / "finders" / "jobs", "port": 7524},
    {"key": "bright", "label": "Bright Network", "dir": ROOT / "finders" / "bright", "port": 7505},
    {"key": "unihub", "label": "UniHub", "dir": ROOT / "finders" / "unihub", "port": 7506},
    {"key": "prospects", "label": "Prospects", "dir": ROOT / "finders", "args": ["prospects"], "port": 7508},
    {"key": "targetjobs", "label": "TARGETjobs", "dir": ROOT / "finders", "args": ["targetjobs"], "port": 7509},
    {"key": "milkround", "label": "Milkround", "dir": ROOT / "finders", "args": ["milkround"], "port": 7510},
    {"key": "efinancialcareers", "label": "eFinancialCareers", "dir": ROOT / "finders" / "efinancialcareers", "port": 7511},
    {"key": "nhsjobs", "label": "NHS Jobs", "dir": ROOT / "finders", "args": ["nhsjobs"], "port": 7520},
    {"key": "nhsscotland", "label": "NHS Scotland Jobs", "dir": ROOT / "finders", "args": ["nhsscotland"], "port": 7521},
    {"key": "jobsgopublic", "label": "Jobs Go Public", "dir": ROOT / "finders", "args": ["jobsgopublic"], "port": 7522},
    {"key": "public_bodies", "label": "Public bodies", "dir": ROOT / "finders", "args": ["public_bodies"], "port": 7523},
    {"key": "prosple", "label": "Prosple", "dir": ROOT / "finders", "args": ["prosple"], "port": 7527},
    {"key": "giveagradago", "label": "Give a Grad a Go", "dir": ROOT / "finders", "args": ["giveagradago"], "port": 7526},
    {"key": "gradfind", "label": "GradFind", "dir": ROOT / "finders", "args": ["gradfind"], "port": 7525},
    {"key": "w4mp", "label": "W4MP", "dir": ROOT / "finders", "args": ["w4mp"], "port": 7528},
    {"key": "civilservice", "label": "Civil Service Jobs", "dir": ROOT / "finders", "args": ["civilservice"], "port": 7529},
    {"key": "policy_orgs", "label": "Policy organisations", "dir": ROOT / "finders", "args": ["policy_orgs"], "port": 7530},
]
for _o in filter(None, os.environ.get("FINDER_ALL_PORTS", "").split(",")):   # test hook, e.g. "bright=8595,unihub=8596"
    _k, _, _p = _o.partition("=")
    for _s in SITES:
        if _s["key"] == _k.strip():
            _s["port"] = int(_p)
BY_KEY = {s["key"]: s for s in SITES}
# Not a tab: every job's Apply button opens here, so it is started along with the finders.
APPLY_DESK = {"key": "applydesk", "dir": ROOT / "apply", "port": 7513, "script": "desk.py"}

CHILDREN = {}          # key -> Popen of the finders THIS server started
LOCK = threading.Lock()


def port_up(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
        return True
    except OSError:
        return False


def start_site(site):
    """Start the site's finder unless something is already listening on its port. Returns a short status."""
    if port_up(site["port"]):
        return "already running"
    with LOCK:
        proc = CHILDREN.get(site["key"])
        if proc and proc.poll() is None:
            return "starting"
        LOGS.mkdir(exist_ok=True)
        log = open(LOGS / f"{site['key']}.log", "ab")
        env = {**os.environ, "FINDER_PORT": str(site["port"]), "PYTHONUNBUFFERED": "1"}
        CHILDREN[site["key"]] = subprocess.Popen(
            [sys.executable, "-u", site.get("script", "server.py"), *site.get("args", [])], cwd=str(site["dir"]), env=env,
            stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
    return "started"


def stop_children():
    """Stop only the finders this server started. One that was already running before is left alone."""
    for proc in CHILDREN.values():
        if proc.poll() is None:
            proc.terminate()
    for proc in CHILDREN.values():
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def site_info(site):
    up = port_up(site["port"])
    info = {"key": site["key"], "label": site["label"], "port": site["port"], "up": up, "open": None, "all": None,
            "mine": site["key"] in CHILDREN and CHILDREN[site["key"]].poll() is None}
    if up:
        try:   # the finder's own numbers: open jobs (closed hidden, its default) and everything stored
            with urllib.request.urlopen(f"http://127.0.0.1:{site['port']}/api/jobs?limit=1", timeout=4) as r:
                d = json.load(r)
            info["open"], info["all"] = d.get("total"), d.get("all")
        except Exception:
            info["up"] = False
    return info


MIME = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8", ".woff2": "font/woff2", ".svg": "image/svg+xml"}
STARTED = str(time.time())


def version():
    m = max([f.stat().st_mtime for f in STATIC.rglob("*") if f.is_file() and f.suffix in (".html", ".css", ".js")] or [0])
    return STARTED + "-" + str(m)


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

    def do_POST(self):
        u = urlparse(self.path)
        try:
            body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        except ValueError:
            return self.send(400, b"{}", "application/json")
        if u.path == "/api/sites/start":
            site = BY_KEY.get(body.get("key"))
            if not site:
                return self.send(404, b"{}", "application/json")
            return self.send(200, json.dumps({"ok": True, "status": start_site(site)}).encode(), "application/json")
        self.send(404, b"Not found", "text/plain")

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/sites":
            return self.send(200, json.dumps([site_info(s) for s in SITES]).encode(), "application/json")
        if u.path == "/api/version":
            return self.send(200, json.dumps({"v": version()}).encode(), "application/json")
        rel = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
        f = (STATIC / rel).resolve()
        if STATIC.resolve() in f.parents and f.is_file():
            return self.send(200, f.read_bytes(), MIME.get(f.suffix, "application/octet-stream"))
        self.send(404, b"Not found", "text/plain")


def main():
    for s in SITES:
        print(f"  {s['label']}: " + start_site(s) + f" (port {s['port']})")
    print(f"  Apply Desk: " + start_site(APPLY_DESK) + f" (port {APPLY_DESK['port']})")
    atexit.register(stop_children)
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))   # so a plain `kill` also stops the finders we started
    live_reload.watch(busy=lambda: False)
    import os as _os, sys as _sys; _sys.path.append(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "../../apply")); from cvlab import security as _lab_security; _lab_security.install(Handler)   # Host and Origin checks
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"Job Finder (all sites) running at http://127.0.0.1:{PORT}  (Ctrl+C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
