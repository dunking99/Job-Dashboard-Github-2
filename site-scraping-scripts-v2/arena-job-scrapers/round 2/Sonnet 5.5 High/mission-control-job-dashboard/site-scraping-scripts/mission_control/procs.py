"""Plug-in features, your existing tools, and the two long-running commands.

Rule number one: a missing, slow or broken plug-in must never break or delay Mission Control.
 * Plug-in health is checked by a background thread with short timeouts; pages only read the cache.
 * Starting a plug-in happens in the background; the pages never wait for it.
 * Only 127.0.0.1 is ever contacted.
"""
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, wait
from urllib.parse import quote, urlencode

from config import JOBS, TOOLS, Config

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")


def http_json(url, timeout=1.0, limit=200000):
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with _OPENER.open(req, timeout=timeout) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise ValueError("response too large")
    return json.loads(data.decode("utf-8", "replace"))


def port_open(port, timeout=0.25):
    try:
        with socket.create_connection(("127.0.0.1", int(port)), timeout=timeout):
            return True
    except OSError:
        return False


def popen_kwargs():
    if os.name == "nt":
        return dict(creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    return dict(start_new_session=True)


def s(v, n):
    return v.strip()[:n] if isinstance(v, str) else ""


def good_path(p):
    return isinstance(p, str) and p.startswith("/") and not p.startswith("//") and "\\" not in p \
        and not re.search(r"[\x00-\x1f\s]", p) and len(p) < 500


class Features:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.lock = threading.RLock()
        self.procs = {}
        self.health = {}      # key -> dict(ok, port_open, ts)
        self.cards_cache = {}  # key -> (ts, cards)
        self._disc = (0.0, [])
        self.stopping = False
        self.pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="feat")

    # ------------------------------------------------------------------ discovery
    def discover(self):
        now = time.time()
        with self.lock:
            if now - self._disc[0] < 3:
                return self._disc[1]
        out, seen = [], set()
        for fp in sorted(self.cfg.scripts.glob("*/feature.json")):
            folder = fp.parent
            if folder.name == "mission_control":
                continue
            f = dict(folder=str(folder), folder_name=folder.name, ok=False, error=None, key=folder.name,
                     label=folder.name, port=None, start=None, order=1000, job_action=None, company_action=None)
            try:
                raw = json.loads(fp.read_text(encoding="utf-8-sig"))
                if not isinstance(raw, dict):
                    raise ValueError("feature.json must be an object")
                key = raw.get("key")
                if not isinstance(key, str) or not KEY_RE.match(key):
                    raise ValueError("'key' must be lowercase letters, digits, - or _")
                f["key"] = key
                f["label"] = s(raw.get("label"), 60) or key
                port = raw.get("port")
                if not isinstance(port, int) or isinstance(port, bool) or not (1024 <= port <= 65535) or port == self.cfg.port:
                    raise ValueError("'port' must be a number between 1024 and 65535 (and not Mission Control's own)")
                f["port"] = port
                start = raw.get("start")
                if not isinstance(start, str) or not start:
                    raise ValueError("'start' missing")
                sp = (folder / start).resolve()
                if folder.resolve() not in sp.parents or not sp.is_file():
                    raise ValueError("'start' file not found inside the feature folder")
                f["start"] = start
                o = raw.get("order", 1000)
                f["order"] = o if isinstance(o, (int, float)) and not isinstance(o, bool) else 1000
                for act in ("job_action", "company_action"):
                    a = raw.get(act)
                    if isinstance(a, dict) and good_path(a.get("path")):
                        f[act] = dict(label=s(a.get("label"), 60) or f["label"], path=a["path"])
                if key in seen:
                    raise ValueError("another feature already uses key '%s'" % key)
                seen.add(key)
                f["ok"] = True
            except Exception as e:
                f["error"] = "%s: %s" % (type(e).__name__, e)
            out.append(f)
        out.sort(key=lambda f: (f["order"], f["label"]))
        with self.lock:
            self._disc = (now, out)
        return out

    def get(self, key):
        for f in self.discover():
            if f["ok"] and f["key"] == key:
                return f
        return None

    # ------------------------------------------------------------------ health (background)
    def check_health(self, f, timeout=0.8):
        try:
            d = http_json("http://127.0.0.1:%d/api/health" % f["port"], timeout)
            return isinstance(d, dict) and d.get("ok") is True and d.get("key") == f["key"]
        except Exception:
            return False

    def fetch_cards(self, f):
        try:
            d = http_json("http://127.0.0.1:%d/api/summary" % f["port"], 1.5)
            cards = []
            for c in (d.get("cards") or [])[:6]:
                if isinstance(c, dict):
                    cards.append(dict(title=s(c.get("title"), 80), value=s(str(c.get("value", "")), 80),
                                      detail=s(c.get("detail"), 200), path=c["path"] if good_path(c.get("path")) else ""))
            return cards
        except Exception:
            return None

    def poll_once(self):
        feats = [f for f in self.discover() if f["ok"]]

        def one(f):
            ok = self.check_health(f)
            self.health[f["key"]] = dict(ok=ok, port_open=ok or port_open(f["port"]), ts=time.time())
            if ok and time.time() - self.cards_cache.get(f["key"], (0, None))[0] > 30:
                c = self.fetch_cards(f)
                self.cards_cache[f["key"]] = (time.time(), c if c is not None else [])
            elif not ok:
                self.cards_cache.pop(f["key"], None)

        futs = [self.pool.submit(one, f) for f in feats]
        wait(futs, timeout=3)

    def start_monitor(self):
        def loop():
            while not self.stopping:
                try:
                    self.poll_once()
                except Exception:
                    pass
                time.sleep(5)
        threading.Thread(target=loop, name="feature-monitor", daemon=True).start()

    # ------------------------------------------------------------------ state
    def state(self, f):
        h = self.health.get(f["key"])
        if h and h["ok"]:
            return "running", ""
        p = self.procs.get(f["key"])
        if p:
            code = p["p"].poll()
            if code is None:
                return ("starting", "") if time.time() - p["t"] < 15 else ("unresponsive", "Started but not answering /api/health.")
            return "failed", "Exited with code %s. %s" % (code, self.log_tail(p["log"]))
        if h and h["port_open"]:
            return "unresponsive", "Something is listening on port %d but it is not this feature." % f["port"]
        return "stopped", ""

    def log_tail(self, path, n=400):
        try:
            with open(path, "rb") as fh:
                fh.seek(0, os.SEEK_END)
                size = fh.tell()
                fh.seek(max(0, size - n))
                return fh.read().decode("utf-8", "replace").strip()[-n:]
        except OSError:
            return ""

    def start(self, key):
        f = self.get(key)
        if not f:
            return dict(state="error", detail="Unknown or invalid feature.")
        st, detail = self.state(f)
        if st in ("running", "starting"):
            return dict(state=st, detail=detail)
        if self.check_health(f, 0.5):
            self.health[key] = dict(ok=True, port_open=True, ts=time.time())
            return dict(state="running", detail="")
        folder = f["folder"]
        try:
            self.cfg.logs.mkdir(parents=True, exist_ok=True)
            log = self.cfg.logs / ("feature-%s.log" % key)
            env = dict(os.environ, FEATURE_PORT=str(f["port"]), PYTHONUNBUFFERED="1")
            with open(log, "wb") as lf:
                proc = subprocess.Popen([sys.executable, "-u", f["start"]], cwd=folder, env=env, stdin=subprocess.DEVNULL,
                                        stdout=lf, stderr=subprocess.STDOUT, **popen_kwargs())
            self.procs[key] = dict(p=proc, t=time.time(), log=str(log))
        except Exception as e:
            return dict(state="failed", detail=str(e))
        threading.Thread(target=self._wait_ready, args=(f, 12), daemon=True).start()
        return dict(state="starting", detail="")

    def _wait_ready(self, f, timeout):
        end = time.time() + timeout
        while time.time() < end and not self.stopping:
            if self.check_health(f, 0.6):
                self.health[f["key"]] = dict(ok=True, port_open=True, ts=time.time())
                return True
            p = self.procs.get(f["key"])
            if p and p["p"].poll() is not None:
                return False
            time.sleep(0.3)
        return False

    def ensure_running(self, key, timeout=8):
        f = self.get(key)
        if not f:
            return None, "That plug-in is not available."
        r = self.start(key)
        if r["state"] in ("failed", "error"):
            return None, r["detail"] or "It did not start."
        if self._wait_ready(f, timeout):
            return f, ""
        st, detail = self.state(f)
        return None, "It did not answer in time (%s). %s" % (st, detail)

    # ------------------------------------------------------------------ what the pages see
    def listing(self):
        out = []
        for f in self.discover():
            if not f["ok"]:
                out.append(dict(key=f["key"], label=f["label"], ok=False, error=f["error"], folder=f["folder_name"],
                                state="broken", detail=f["error"], order=f["order"]))
                continue
            st, detail = self.state(f)
            out.append(dict(key=f["key"], label=f["label"], ok=True, port=f["port"], order=f["order"], state=st,
                            detail=detail, folder=f["folder_name"], has_job_action=bool(f["job_action"]),
                            has_company_action=bool(f["company_action"])))
        return out

    def cards(self):
        out = []
        for f in self.discover():
            if not f["ok"]:
                continue
            st, _ = self.state(f)
            cached = self.cards_cache.get(f["key"])
            out.append(dict(key=f["key"], label=f["label"], state=st, cards=(cached[1] if cached and st == "running" else [])))
        return out

    def links_for_job(self, src, job_id, company):
        out = []
        for f in self.discover():
            if not f["ok"]:
                continue
            if f["job_action"]:
                out.append(dict(label=f["job_action"]["label"], feature=f["label"],
                                href="/go/feature?" + urlencode(dict(key=f["key"], kind="job", src=src, job_id=job_id))))
            if f["company_action"] and company:
                out.append(dict(label=f["company_action"]["label"], feature=f["label"],
                                href="/go/feature?" + urlencode(dict(key=f["key"], kind="company", name=company))))
        return out

    def target_url(self, f, kind, q):
        base = "http://127.0.0.1:%d" % f["port"]
        if kind == "job" and f["job_action"]:
            return base + f["job_action"]["path"] + "?" + urlencode(dict(site=q.get("src", ""), job_id=q.get("job_id", "")))
        if kind == "company" and f["company_action"]:
            return base + f["company_action"]["path"] + "?" + urlencode(dict(name=q.get("name", "")))
        if kind == "card" and good_path(q.get("path")):
            return base + q["path"]
        return base + "/"

    def shutdown(self):
        self.stopping = True
        for p in self.procs.values():
            terminate(p["p"])


def terminate(proc):
    try:
        if proc.poll() is None:
            proc.terminate()
    except Exception:
        pass


class Tools:
    """Your existing tools: link to them and start them when they are not running."""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.procs = {}

    def get(self, key):
        return next((t for t in TOOLS if t["key"] == key), None)

    def script_path(self, t):
        return self.cfg.scripts / t["folder"] / t["args"][0]

    def listing(self):
        out = []
        for t in TOOLS:
            installed = self.script_path(t).is_file()
            up = port_open(t["port"])
            out.append(dict(key=t["key"], label=t["label"], icon=t["icon"], note=t["note"], port=t["port"],
                            url="http://127.0.0.1:%d" % t["port"], installed=installed,
                            state="running" if up else ("stopped" if installed else "not installed")))
        return out

    def start(self, key):
        t = self.get(key)
        if not t:
            return dict(state="error", detail="Unknown tool.")
        if port_open(t["port"]):
            return dict(state="running", detail="")
        if not self.script_path(t).is_file():
            return dict(state="not installed", detail="%s was not found." % self.script_path(t))
        p = self.procs.get(key)
        if p and p["p"].poll() is None and time.time() - p["t"] < 20:
            return dict(state="starting", detail="")
        self.cfg.logs.mkdir(parents=True, exist_ok=True)
        log = self.cfg.logs / ("tool-%s.log" % key)
        env = dict(os.environ, PYTHONUNBUFFERED="1", **t["env"])
        with open(log, "wb") as lf:
            proc = subprocess.Popen([sys.executable, "-u"] + t["args"], cwd=str(self.cfg.scripts / t["folder"]), env=env,
                                    stdin=subprocess.DEVNULL, stdout=lf, stderr=subprocess.STDOUT, **popen_kwargs())
        self.procs[key] = dict(p=proc, t=time.time(), log=str(log))
        return dict(state="starting", detail="")

    def ensure_running(self, key, timeout=10):
        r = self.start(key)
        if r["state"] in ("error", "not installed"):
            return False, r["detail"]
        t = self.get(key)
        end = time.time() + timeout
        while time.time() < end:
            if port_open(t["port"]):
                return True, ""
            p = self.procs.get(key)
            if p and p["p"].poll() is not None:
                return False, "It exited straight away. See logs/tool-%s.log" % key
            time.sleep(0.3)
        return False, "It did not open its port in time."

    def shutdown(self):
        for p in self.procs.values():
            terminate(p["p"])


class Runner:
    """Runs score.py / lifecycle.py one at a time, with a live log. Output goes to a file so the job
    survives even if Mission Control is closed."""

    def __init__(self, cfg: Config, on_done=None):
        self.cfg = cfg
        self.on_done = on_done
        self.lock = threading.Lock()
        self.job = None
        self.label = ""
        self.running = False
        self.exit = None
        self.started = None
        self.finished = None
        self.lines = []
        self.base = 0

    def _add(self, line):
        self.lines.append(line[:2000])
        if len(self.lines) > 3000:
            del self.lines[:500]
            self.base += 500

    def start(self, key):
        j = next((x for x in JOBS if x["key"] == key), None)
        if not j:
            return False, "Unknown job."
        folder = self.cfg.scripts / j["folder"]
        script = folder / j["args"][0]
        if not script.is_file():
            return False, "%s was not found." % script
        with self.lock:
            if self.running:
                return False, "'%s' is already running - one at a time." % self.label
            self.cfg.logs.mkdir(parents=True, exist_ok=True)
            log = self.cfg.logs / ("run-%s.log" % key)
            lf = open(log, "wb")
            try:
                proc = subprocess.Popen([sys.executable, "-u"] + j["args"], cwd=str(folder), stdin=subprocess.DEVNULL,
                                        stdout=lf, stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONUNBUFFERED="1"),
                                        **popen_kwargs())
            except Exception as e:
                lf.close()
                return False, str(e)
            self.job, self.label, self.running, self.exit = key, j["label"], True, None
            self.started, self.finished, self.lines, self.base = time.time(), None, [], 0
            self._add("Started: %s" % " ".join([os.path.basename(sys.executable)] + j["args"]))
        threading.Thread(target=self._follow, args=(proc, log, lf), daemon=True).start()
        return True, ""

    def _follow(self, proc, log, lf):
        pos, buf = 0, b""
        try:
            while True:
                done = proc.poll() is not None
                with open(log, "rb") as fh:
                    fh.seek(pos)
                    chunk = fh.read()
                pos += len(chunk)
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    with self.lock:
                        self._add(line.decode("utf-8", "replace").rstrip("\r"))
                if done and not chunk:
                    break
                time.sleep(0.4)
            if buf:
                with self.lock:
                    self._add(buf.decode("utf-8", "replace"))
        finally:
            lf.close()
            with self.lock:
                self.exit = proc.returncode
                self.running = False
                self.finished = time.time()
                self._add("Finished with exit code %s." % proc.returncode)
            if self.on_done:
                try:
                    self.on_done()
                except Exception:
                    pass

    def status(self, since=0):
        with self.lock:
            start = max(0, since - self.base)
            return dict(job=self.job, label=self.label, running=self.running, exit=self.exit, started=self.started,
                        finished=self.finished, lines=self.lines[start:], next=self.base + len(self.lines),
                        jobs=[dict(key=j["key"], label=j["label"], note=j["note"],
                                   installed=(self.cfg.scripts / j["folder"] / j["args"][0]).is_file()) for j in JOBS])
