"""A pretend finder for tests: the same endpoints and the same words as the real ones, scripted by the test.
It runs no scraper and contacts nothing. Everything is on 127.0.0.1 on a port the operating system picks."""
import json
import re
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

SCHEMA = ("CREATE TABLE jobs(job_id TEXT, source TEXT, title TEXT, company TEXT, location TEXT, salary TEXT, description TEXT, "
          "posted_date TEXT, closing_date TEXT, job_url TEXT, apply_url TEXT, raw_record TEXT, first_seen TEXT, last_seen TEXT, "
          "PRIMARY KEY(source, job_id))")


def make_db(path, rows=()):
    """rows: dicts with any of the jobs columns; the rest are the string _unknown_ (as the real scrapers store them)."""
    con = sqlite3.connect(str(path))
    con.execute(SCHEMA)
    cols = ["job_id", "source", "title", "company", "location", "salary", "description", "posted_date", "closing_date",
            "job_url", "apply_url", "raw_record", "first_seen", "last_seen"]
    for i, r in enumerate(rows):
        row = {c: "_unknown_" for c in cols}
        row.update({"job_id": "j%d" % i, "source": "fake", "title": "t", "raw_record": "{}", "first_seen": None, "last_seen": None})
        row.update(r)
        con.execute("INSERT INTO jobs VALUES (%s)" % ",".join("?" * len(cols)), [row[c] for c in cols])
    con.commit()
    con.close()


class FakeFinder:
    def __init__(self, open_jobs=0, all_jobs=0, chrome=False, script=False):
        self.open_jobs, self.all_jobs, self.chrome, self.script = open_jobs, all_jobs, chrome, script
        self.lock = threading.Lock()
        self.start_calls, self.stop_calls = [], 0
        self.start_reply = None            # set to (code, body) to make the next start fail
        self.on_start = None               # optional callable(fake), run in a thread when an update starts
        self.auto_stop = False             # True: a stop request ends the run at once with "Stopped."
        self.srv = None
        self.reset()
        self._open_server(0)

    def reset(self):
        """What a restarted finder looks like: it has forgotten everything."""
        with self.lock:
            self.sc = {"running": False, "stopping": False, "step": "", "log": [], "progress": "", "new": 0, "refreshed": 0,
                       "started": None, "finished": None, "result": "", "options": {}, "contacted": False}

    def _open_server(self, port):
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def reply(self, code, data, ctype="application/json"):
                body = data.encode() if isinstance(data, str) else json.dumps(data).encode()
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                u = urlparse(self.path)
                qs = parse_qs(u.query)
                if u.path == "/api/jobs":
                    return self.reply(200, {"total": fake.open_jobs, "all": fake.all_jobs, "jobs": []})
                if u.path == "/api/scrape/options":
                    return self.reply(200, {"have": fake.all_jobs, "types": [{"name": "Graduate job", "have": 1}, {"name": "Internship", "have": 2}]})
                if u.path == "/api/scrape/status":
                    return self.reply(200, fake.status(int((qs.get("since") or ["0"])[0])))
                if u.path == "/api/unihub/script":
                    with fake.lock:
                        running = fake.sc["running"]
                    return self.reply(200, "console.log('fake script')", "text/plain") if running else self.reply(409, "No update is running.", "text/plain")
                self.reply(404, {})

            def do_POST(self):
                u = urlparse(self.path)
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                if u.path == "/api/scrape/start":
                    with fake.lock:
                        if fake.start_reply:
                            code, data = fake.start_reply
                            fake.start_reply = None
                            return self.reply(code, data)
                        if fake.sc["running"]:
                            return self.reply(409, {"ok": False, "error": "An update is already running."})
                        fake.start_calls.append(body)
                        fake.sc.update(running=True, stopping=False, step="Starting", log=[], progress="", new=0, refreshed=0,
                                       started=time.time(), finished=None, result="", options=body, contacted=False)
                    if fake.on_start:
                        threading.Thread(target=fake.on_start, args=(fake,), daemon=True).start()
                    return self.reply(200, {"ok": True, "error": ""})
                if u.path == "/api/scrape/stop":
                    with fake.lock:
                        fake.stop_calls += 1
                        fake.sc["stopping"] = True
                    if fake.auto_stop:
                        fake.complete("Stopped.")
                    return self.reply(200, {"ok": True})
                self.reply(404, {})

        self.srv = ThreadingHTTPServer(("127.0.0.1", port or getattr(self, "port", 0)), H)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    # ---- what the test can do to it
    def status(self, since=0):
        with self.lock:
            out = {k: self.sc[k] for k in ("running", "stopping", "step", "progress", "new", "refreshed", "started", "finished", "result", "options")}
            out["log"] = self.sc["log"][since:]
            out["log_total"] = len(self.sc["log"])
            if self.chrome:
                out["chrome"] = True
            if self.script:
                out["contacted"] = self.sc["contacted"]
                out.pop("stopping")
        return out

    def emit(self, *lines):
        with self.lock:
            for line in lines:
                self.sc["log"].append(line)
                if "[new]" in line:
                    self.sc["new"] += 1
                elif "[refreshed]" in line:
                    self.sc["refreshed"] += 1
                m = re.search(r"\[\s*(\d+)/(\d+)\]", line)
                if m:
                    self.sc["progress"] = "%s of %s" % (m.group(1), m.group(2))
            self.sc["step"] = "Updating"

    def contact(self):
        with self.lock:
            self.sc["contacted"] = True

    def complete(self, result="Finished."):
        with self.lock:
            self.sc.update(running=False, stopping=False, step="", finished=time.time(), result=result)

    def shutdown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def restart_server(self):
        self._open_server(self.port)
