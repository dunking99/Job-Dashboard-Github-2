"""Starts the real Jobs In server against FAKE finders and made-up databases, so the page can be looked at and clicked.
    python tests/demo_world.py            (prints the address; Ctrl+C stops it and removes the temporary files)
No real scraper runs and no job site is contacted: every "finder" here is tests/fakefinder.py."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
JOBS_IN = HERE.parent
sys.path.insert(0, str(JOBS_IN))
sys.path.insert(0, str(HERE))
from fakefinder import FakeFinder, make_db  # noqa: E402
from store import Store  # noqa: E402

DAY = 86400


def rows(n, desc_missing=0, first_seen=True):
    out = []
    for i in range(n):
        out.append({"job_id": "j%d" % i, "title": "Graduate role %d" % i, "company": "Acme", "closing_date": "2999-01-01" if i % 3 else "",
                    "description": "_unknown_" if i < desc_missing else "A description.", "apply_url": "https://example.invalid/%d" % i,
                    "first_seen": ("2026-0%d-1%d" % (1 + i % 9, i % 9)) if first_seen else None})
    return out


def scripted(lines, pause, end, grow=0):
    """An update that prints `lines` jobs, one per `pause` seconds, then ends with the sentence `end`."""
    def run(fake):
        for i in range(1, lines + 1):
            time.sleep(pause)
            with fake.lock:
                if not fake.sc["running"]:
                    return
                if fake.sc["stopping"]:
                    break
            fake.emit("[%d/%d] [%s] Job %d - Acme Ltd" % (i, lines, "new" if i % 3 else "refreshed", i))
        if end is None:
            return
        fake.complete("Stopped." if fake.sc["stopping"] else end)
    return run


def waits_for_me(lines, pause):
    def run(fake):
        fake.emit("Opening Chrome (leave that window open; pass the site's browser check there if it appears).")
        time.sleep(pause * 2)
        fake.emit("Quick Check is showing: please complete it in the Chrome window. Waiting...")
        while True:
            time.sleep(0.4)
            with fake.lock:
                if not fake.sc["running"] or fake.sc["contacted"]:
                    break
        scripted(lines, pause, "Finished.")(fake)
    return run


class Demo:
    def __init__(self, port=0):
        self.tmp = Path(tempfile.mkdtemp(prefix="jobsin-demo-"))
        self.fakes, sites = {}, []
        spec = [
            ("prospects", "Prospects", 3412, 3980, 120, "", 2.5), ("targetjobs", "TARGETjobs", 3883, 3883, 0, "", 1),
            ("bright", "Bright Network", 3970, 4003, 90, "chrome", 4), ("unihub", "UniHub", 690, 697, 0, "script", 14),
            ("nhsjobs", "NHS Jobs", 11500, 11884, 40, "", 3), ("prosple", "Prosple", 3579, 3835, 0, "", 5),
            ("milkround", "Milkround", 5200, 5659, 0, "chrome", 2), ("w4mp", "W4MP", 160, 174, 100, "", 0.5),
            ("civilservice", "Civil Service Jobs", 1333, 1333, 0, "check", 20), ("giveagradago", "Give a Grad a Go", 30, 30, 0, "", 0.2),
        ]
        now = time.time()
        self.store = Store(self.tmp / "data" / "jobs_in.sqlite")
        for key, label, open_, all_, nodesc, needs, age in spec:
            folder = self.tmp / key
            folder.mkdir()
            db = folder / (key + ".sqlite")
            make_db(db, rows(60, nodesc // 2, first_seen=key != "unihub"))
            fake = FakeFinder(open_, all_, chrome=needs in ("chrome", "check"), script=needs == "script")
            self.fakes[key] = fake
            site = {"key": key, "label": label, "port": fake.port, "dir": str(folder), "db": str(db), "kind": "finder", "meta": {}}
            if needs:
                site["meta"] = {"needs": needs, "needs_why": "Opens its own Chrome window and the site may show a browser check.", "needs_do": "Leave the window alone; tick the check if it appears."}
                if needs == "script":
                    site["meta"].update(script_path="/api/unihub/script", needs_why="Reads UniHub through your own logged-in tab.", needs_do="Paste the script into the UniHub tab.")
            sites.append(site)
            if key not in ("bright", "unihub", "civilservice", "milkround"):
                (folder / "last_full_run.json").write_text(json.dumps({"date": time.strftime("%Y-%m-%d", time.localtime(now - age * DAY)), "site_total": all_ + (60 if key == "prosple" else 0)}))
            if age < 50:
                rid = self.store.add_run(key, "done", "manual")
                self.store.update_run(rid, started_at=now - age * DAY - 600, ended_at=now - age * DAY, new=14, refreshed=30)
        for fk in self.fakes.values():
            fk.auto_stop = True                       # a stop request ends the run, as the real finders do
        # behaviours
        f = self.fakes
        f["prospects"].on_start = scripted(40, 0.7, "Finished.")
        f["targetjobs"].on_start = scripted(8, 0.4, "Finished.")
        f["bright"].on_start = waits_for_me(20, 0.7)
        f["unihub"].on_start = lambda fake: None
        f["nhsjobs"].on_start = scripted(5, 0.5, "The scraper stopped with an error (exit code 3). See the log.")
        f["prosple"].on_start = scripted(6, 0.5, "Stopped: the site blocked the run (see the log).")
        f["milkround"].on_start = scripted(12, 0.5, "Finished.")
        f["w4mp"].on_start = scripted(10, 0.5, "Finished.")
        f["civilservice"].on_start = waits_for_me(10, 0.5)
        f["giveagradago"].on_start = scripted(4, 0.4, "Finished, but some jobs failed. Run it again to retry them.")
        # a past failure and a block, a long gap, and one that was paused
        for key, status, err in (("nhsjobs", "failed", "ReadTimeout: the site did not answer"), ("prosple", "blocked", "Stopped: the site blocked the run (see the log).")):
            rid = self.store.add_run(key, status, "manual")
            self.store.update_run(rid, started_at=now - 3600, ended_at=now - 3000, error=err, new=3, refreshed=1, log="Backed up\n[1/9] [new] x\nHTTP 403 Forbidden")
        rid = self.store.add_run("giveagradago", "paused", "manual", {"limit": 10})
        self.store.update_run(rid, started_at=now - 7200, ended_at=now - 7000, new=2)
        (self.tmp / "nhsjobs" / "last_scrape_from_finder.log").write_text("Backed up\nHTTP 403 Forbidden\n")
        # prospects: counts used to be higher (a drop worth reporting)
        self.store.note_counts("prospects", now - 5 * DAY, 400, 380)
        f["milkround"].shutdown()                     # a finder that is not running
        catalogue = {"sites": sites + [
            {"key": "reed", "label": "Reed", "port": None, "kind": "check-only", "dir": str(self.tmp / "reed"), "db": str(self.tmp / "reed" / "reed.sqlite")},
            {"key": "adzuna", "label": "Adzuna", "port": None, "kind": "check-only", "dir": str(self.tmp / "adzuna"), "db": str(self.tmp / "adzuna" / "adzuna.sqlite")}]}
        (self.tmp / "reed").mkdir()
        (self.tmp / "adzuna").mkdir()
        make_db(self.tmp / "reed" / "reed.sqlite", rows(30))
        (self.tmp / "adzuna" / "adzuna.sqlite").write_bytes(b"")
        (self.tmp / "catalogue.json").write_text(json.dumps(catalogue))
        self.port = port or self.free_port()
        env = dict(os.environ, FEATURE_PORT=str(self.port), JOBS_IN_DATA=str(self.tmp / "data"), JOBS_IN_CATALOGUE=str(self.tmp / "catalogue.json"))
        self.proc = subprocess.Popen([sys.executable, str(JOBS_IN / "server.py")], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        for _ in range(50):
            try:
                import socket
                socket.create_connection(("127.0.0.1", self.port), timeout=0.3).close()
                break
            except OSError:
                time.sleep(0.2)

    @staticmethod
    def free_port():
        import socket
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        p = s.getsockname()[1]
        s.close()
        return p

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(5)
        except subprocess.TimeoutExpired:
            self.proc.kill()
        for fk in self.fakes.values():
            try:
                fk.shutdown()
            except Exception:
                pass
        shutil.rmtree(self.tmp, ignore_errors=True)


if __name__ == "__main__":
    d = Demo(int(sys.argv[1]) if len(sys.argv) > 1 else 0)
    print("Demo with fake finders: http://127.0.0.1:%d   (Ctrl+C to stop)" % d.port)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        d.stop()
