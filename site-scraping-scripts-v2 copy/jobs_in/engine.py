"""The part that does the work: the queue, talking to the finders, keeping history and building what the page shows.

Updates are driven only through each finder's own endpoints (/api/scrape/start, /status, /stop, /api/jobs). Nothing
here scrapes. The only network traffic is to 127.0.0.1 (the local finders); no job site is ever contacted.
"""
import json
import re
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import dbcheck
import health
from catalogue import DEFAULT_EVERY_DAYS
from store import ACTIVE, OPEN_STATES

FACTS_EVERY = 10.0            # seconds between full refreshes of every site
MISS_LIMIT = 3                # polls in a row that get no answer before a run is called cut off
LAUNCH_WAIT = 30.0            # how long to wait for a finder we started to answer
DEFAULT_PARALLEL = 3
HOST = "127.0.0.1"
GOOD = ("done", "partial")    # ended well enough to count as a completed update
WAIT_WORDS = re.compile(r"quick check is showing|complete (it|the check)|tick (the|it)\b|waiting for you|please (solve|complete|tick|pass)|"
                        r"captcha|are you (a )?human|verify you", re.I)
PROGRESS = re.compile(r"\[\s*\d+\s*/\s*\d+\s*\]")
STATUS_TEXT = {"done": "Finished", "partial": "Finished, some jobs failed", "failed": "Failed", "blocked": "Blocked by the site",
               "paused": "Paused", "interrupted": "Cut off", "cancelled": "Called off", "queued": "Queued", "running": "Updating",
               "waiting_me": "Waiting for you", "stopping": "Pausing"}


class FinderClient:
    """Plain HTTP to a finder on this computer. Always 127.0.0.1."""

    def __init__(self, timeout=3.0):
        self.timeout = timeout

    def get(self, port, path, timeout=None):
        try:
            with urllib.request.urlopen("http://%s:%d%s" % (HOST, port, path), timeout=timeout or self.timeout) as r:
                raw = r.read()
                ctype = r.headers.get("Content-Type", "")
            return True, (json.loads(raw) if "json" in ctype else raw.decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            return False, "HTTP %s" % e.code
        except (OSError, ValueError) as e:
            return False, str(e)

    def post(self, port, path, body, timeout=None):
        """-> (http status or 0, parsed json or {})."""
        req = urllib.request.Request("http://%s:%d%s" % (HOST, port, path), data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
                code, raw = r.status, r.read()
        except urllib.error.HTTPError as e:
            code, raw = e.code, e.read()
        except (OSError, ValueError):
            return 0, {}
        try:
            return code, json.loads(raw or b"{}")
        except ValueError:
            return code, {}


def classify(result):
    """The finder's own end-of-run sentence -> (status, error text)."""
    r = (result or "").strip()
    low = r.lower()
    if low.startswith("stopped: the site blocked") or "blocked the run" in low:
        return "blocked", r
    if low in ("stopped.", "stopped"):
        return "paused", ""
    if low.startswith("stopped:"):
        return "failed", r
    if low.startswith("finished, but some jobs failed"):
        return "partial", ""
    if low.startswith("finished"):
        return "done", ""
    if not low:
        return "failed", "The finder did not say how the update ended."
    return "failed", r


def cap_log(lines, keep=3000):
    if len(lines) <= keep:
        return list(lines)
    return lines[:500] + ["... %d lines left out here to keep the history small ..." % (len(lines) - keep)] + lines[-(keep - 500):]


def clean_options(site, raw):
    """Keep only the fields this site's form has, coerced to the right kind. Everything else is dropped."""
    out = {}
    raw = raw if isinstance(raw, dict) else {}
    for f in site["fields"]:
        name = f["name"]
        if name not in raw:
            continue
        v, t = raw[name], f["type"]
        try:
            if t == "checkbox":
                out[name] = bool(v)
            elif t == "number":
                x = float(v)
                x = max(f.get("min", x), min(f.get("max", x), x))
                out[name] = int(x) if x == int(x) else x
            elif t == "select":
                if v in [c[0] for c in f["choices"]]:
                    out[name] = v
            elif t == "text":
                out[name] = str(v).strip()[:100]
            elif t == "types":
                out[name] = [str(x)[:100] for x in v][:60] if isinstance(v, list) else []
        except (TypeError, ValueError):
            continue
    return out


def describe_options(site, opts):
    parts = []
    for f in site["fields"]:
        name = f["name"]
        if name not in opts or opts[name] == f["default"]:
            continue
        v = opts[name]
        if f["type"] == "checkbox":
            parts.append(f["label"] if v else "no: " + f["label"][0].lower() + f["label"][1:])
        elif f["type"] == "select":
            parts.append(dict((c[0], c[1]) for c in f["choices"]).get(v, str(v)).split(" (")[0])
        elif f["type"] == "types":
            parts.append("only " + (", ".join(v) if v else "everything"))
        else:
            parts.append("%s: %s" % (f["label"].split(" (")[0].rstrip(":"), v))
    return "; ".join(parts) if parts else "Default options"


class Engine:
    def __init__(self, sites, store, starter=None, client=None, clock=time.time):
        self.sites = sites
        self.by_key = {s["key"]: s for s in sites}
        self.store = store
        self.starter = starter
        self.client = client or FinderClient()
        self.clock = clock
        self.lock = threading.RLock()
        self.facts = {}
        self.logs = {}
        self.activity = {}
        self.miss = {}
        self.starting = {}
        self._facts_at = 0.0
        self.pool = ThreadPoolExecutor(8)
        self.wake_event = threading.Event()
        self.stop_event = threading.Event()
        self.thread = None
        self.restarted_with = 0          # queued items found when this server started

    # ------------------------------------------------------------------ starting up
    def recover(self):
        """Called once when the server starts. Queued items stay queued but HELD: nothing starts by itself after a restart.
        Runs that were going when the server stopped are looked up at their finders by the first tick."""
        queued = self.store.runs_with(("queued",))
        self.restarted_with = len(queued)
        if queued and self.store.get("queue_held", "0") != "1":
            self.store.put("queue_held", "1")
            self.store.put("held_reason", "restart")

    def start_background(self):
        self.recover()
        self.tick(force_facts=True)

        def loop():
            while not self.stop_event.is_set():
                try:
                    self.tick()
                except Exception as e:           # never let the loop die
                    print("tick failed: %r" % (e,))
                self.wake_event.wait(1.5)
                self.wake_event.clear()
        self.thread = threading.Thread(target=loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.stop_event.set()
        self.wake_event.set()

    def wake(self):
        self.wake_event.set()

    # ------------------------------------------------------------------ facts about every site
    def _probe(self, site):
        jobs_ok, jobs = self.client.get(site["port"], "/api/jobs?limit=1")
        st_ok, st = self.client.get(site["port"], "/api/scrape/status?since=1000000000")
        return site["key"], (jobs if jobs_ok and isinstance(jobs, dict) else None), (st if st_ok and isinstance(st, dict) else None), \
            ("" if (jobs_ok or st_ok) else str(jobs))

    def refresh_facts(self, force=False):
        now = self.clock()
        finders = [s for s in self.sites if s["kind"] == "finder"]
        for key, jobs, st, err in self.pool.map(self._probe, finders):
            up = jobs is not None or st is not None
            self.facts[key] = {"up": up, "error": err, "open": jobs.get("total") if jobs else None,
                               "stored": jobs.get("all") if jobs else None, "status": st, "at": now}
        for s in self.sites:
            disk = dbcheck.inspect(s["db"], force=force)
            if disk["state"] == "ok":
                self.store.note_counts(s["key"], now, disk["stored"], disk["open"])
        for s in finders:                      # an update somebody started on the finder's own page
            fin = self.facts[s["key"]]
            st = fin["status"]
            if st and st.get("running") and not self.store.open_run(s["key"]):
                started = st.get("started") or now
                self.store.add_run(s["key"], "running", "external", st.get("options") or {}, queued_at=started, start_requested=started,
                                   started_at=started, finder_started=started, confirmed=1,
                                   note="Started from the finder's own page, not from here.")
        self._facts_at = now

    def fin(self, key):
        return self.facts.get(key) or {"up": False, "error": "not checked yet", "open": None, "stored": None, "status": None}

    # ------------------------------------------------------------------ the loop
    def tick(self, force_facts=False):
        with self.lock:
            now = self.clock()
            if force_facts or now - self._facts_at >= FACTS_EVERY:
                self.refresh_facts()
            active = self.store.runs_with(ACTIVE)
            if active:
                def fetch(run):
                    site = self.by_key.get(run["site"])
                    if not site or site["port"] is None:
                        return run, None
                    since = len(self.logs.get(run["id"], []))
                    ok, st = self.client.get(site["port"], "/api/scrape/status?since=%d" % since)
                    return run, (st if ok and isinstance(st, dict) else None)
                for run, st in list(self.pool.map(fetch, active)):
                    self._advance(run, st)
            self._launch()

    def _advance(self, run, st):
        rid, now = run["id"], self.clock()
        if st is None:
            self.miss[rid] = self.miss.get(rid, 0) + 1
            if self.miss[rid] >= MISS_LIMIT:
                self._finish(run, "interrupted", error="The finder stopped answering during the update (it was closed or it crashed), "
                                                       "so I cannot tell how far it got.")
            return
        self.miss.pop(rid, None)
        fs, running = st.get("started"), bool(st.get("running"))
        requested = run["start_requested"] or run["started_at"] or 0
        if run["finder_started"] is None:
            if fs and fs >= requested - 5 and (running or st.get("finished")):
                self.store.update_run(rid, finder_started=fs, started_at=run["started_at"] or fs)
                run["finder_started"] = fs
            else:
                if now - requested > 10:
                    self._finish(run, "interrupted", error="The finder has no record of this update, so it was probably restarted just after it began.")
                return
        elif fs != run["finder_started"]:
            self._finish(run, "interrupted", error="The finder was restarted (or a different update was started on it), so this update was cut off.")
            return
        # still the same run at the finder: take its new log lines
        mem = self.logs.setdefault(rid, [])
        lines = st.get("log") or []
        if len(mem) + len(lines) == st.get("log_total", len(mem) + len(lines)):
            if lines:
                mem.extend(lines)
                self.activity[rid] = now
        self.activity.setdefault(rid, now)
        if st.get("progress") != run["progress"] or st.get("new") != run["new"] or st.get("refreshed") != run["refreshed"]:
            self.activity[rid] = now
        fields = {"new": int(st.get("new") or 0), "refreshed": int(st.get("refreshed") or 0), "progress": st.get("progress") or "",
                  "step": st.get("step") or "", "log_total": len(mem)}
        if running:
            site = self.by_key[run["site"]]
            if run["stop_requested"] or st.get("stopping"):
                status = "stopping"
            elif self._waiting_for_me(site, st, mem):
                status = "waiting_me"
            else:
                status = "running"
            fields["status"] = status
            self.store.update_run(rid, **fields)
        else:
            status, error = classify(st.get("result"))
            self.store.update_run(rid, **fields)
            self._finish(run, status, error=error, result=st.get("result") or "")

    def _waiting_for_me(self, site, st, lines):
        if "contacted" in st and not st.get("contacted"):
            return True
        for line in reversed(lines[-8:]):
            if PROGRESS.search(line):
                return False
            if WAIT_WORDS.search(line) and "if it appears" not in line and "if the site shows" not in line:
                return True
        return False

    def waiting_text(self, site, st, lines):
        if "contacted" in st and not st.get("contacted"):
            return "paste the script into your logged-in tab"
        return "complete the check in the browser window"

    def _finish(self, run, status, error="", result=""):
        rid = run["id"]
        site = self.by_key[run["site"]]
        lines = self.logs.pop(rid, None)
        if not lines and status in ("interrupted", "failed"):
            lines, _ = dbcheck.log_tail(site["dir"])
        self.activity.pop(rid, None)
        self.miss.pop(rid, None)
        now = self.clock()
        if status in ("failed", "blocked", "interrupted") and not error:
            error = dbcheck.last_error_line(lines or []) or result
        site_total = None
        if status in GOOD:
            full = dbcheck.last_full_run(site["dir"])
            if full and full.get("site_total") is not None and full.get("date") == time.strftime("%Y-%m-%d", time.localtime(now)):
                site_total = full["site_total"]
        fresh = self._fresh_counts(site)
        self._facts_at = 0.0                   # look at every finder again on the next tick
        self.store.update_run(rid, status=status, ended_at=now, error=error[:500], result=result[:500], log="\n".join(cap_log(lines or [])),
                              log_total=len(lines or []), site_total=site_total, stored_after=fresh, step="")
        self.wake()

    def _fresh_counts(self, site):
        disk = dbcheck.inspect(site["db"], force=True)
        if disk["state"] == "ok":
            self.store.note_counts(site["key"], self.clock(), disk["stored"], disk["open"])
            return disk["stored"]
        return None

    # ------------------------------------------------------------------ starting queued runs
    def _launch(self):
        if self.store.get("queue_held", "0") == "1":
            return
        max_par = int(self.store.get("max_parallel", DEFAULT_PARALLEL) or DEFAULT_PARALLEL)
        active = self.store.runs_with(ACTIVE)
        for q in self.store.runs_with(("queued",)):
            if len(active) >= max_par:
                break
            site = self.by_key.get(q["site"])
            if not site or site["kind"] != "finder":
                self.store.update_run(q["id"], status="cancelled", ended_at=self.clock(), error="This site has no finder to run.")
                continue
            if site["needs"]:
                if not q["confirmed"]:
                    self.store.update_run(q["id"], status="cancelled", ended_at=self.clock(),
                                          error="It needs you and was not confirmed, so it was not started.")
                    continue
                if any(self.by_key[a["site"]]["needs"] for a in active if a["site"] in self.by_key):
                    continue                       # only one thing at a time can ask for you
            if q["trigger"] in ("bulk", "due") and self.store.site_settings(q["site"], DEFAULT_EVERY_DAYS)["on_hold"]:
                self.store.update_run(q["id"], status="cancelled", ended_at=self.clock(), error="The site was put on hold after it was queued.")
                continue
            if not self._finder_up(site):
                if not self._start_finder(q, site):
                    continue
            if self._start_run(q, site):
                active.append(q)

    def _finder_up(self, site):
        ok, _ = self.client.get(site["port"], "/api/scrape/status?since=1000000000", timeout=1.5)
        return ok

    def _start_finder(self, q, site):
        """True when the finder now answers. Otherwise waits (returns False) or fails the run."""
        key, now = site["key"], self.clock()
        if key not in self.starting:
            if not self.starter:
                self.store.update_run(q["id"], status="failed", ended_at=now,
                                      error="The finder for %s is not running and I cannot start it from here." % site["label"])
                return False
            try:
                self.starter(site)
            except Exception as e:
                self.store.update_run(q["id"], status="failed", ended_at=now, error="I could not start the finder: %s" % e)
                return False
            self.starting[key] = now
            self.store.update_run(q["id"], note="Starting the finder first.")
            return False
        if self._finder_up(site):
            self.starting.pop(key, None)
            return True
        if now - self.starting[key] > LAUNCH_WAIT:
            self.starting.pop(key, None)
            self.store.update_run(q["id"], status="failed", ended_at=now,
                                  error="I started the finder for %s but it did not answer within %d seconds. "
                                        "See finders/all_sites/logs/%s.log." % (site["label"], LAUNCH_WAIT, key))
        return False

    def _start_run(self, q, site):
        now = self.clock()
        stored = (self.fin(site["key"]).get("stored"))
        if stored is None:
            stored = dbcheck.inspect(site["db"])["stored"]
        code, body = self.client.post(site["port"], "/api/scrape/start", q["options"], timeout=8)
        if code == 200 and body.get("ok", True):
            fields = {"status": "running", "start_requested": now, "started_at": None, "stored_before": stored}
            ok, st = self.client.get(site["port"], "/api/scrape/status?since=1000000000")    # tie this run to the finder's own run now
            if ok and isinstance(st, dict) and st.get("running") and (st.get("started") or 0) >= now - 5:
                fields.update(finder_started=st["started"], started_at=st["started"])
            self.store.update_run(q["id"], **fields)
            q["status"] = "running"
            return True
        if code == 409:
            self.store.update_run(q["id"], status="failed", ended_at=now,
                                  error="The finder said: %s" % (body.get("error") or "an update is already running there."))
        elif code == 0:
            self.store.update_run(q["id"], status="failed", ended_at=now, error="The finder did not answer when I asked it to start.")
        else:
            self.store.update_run(q["id"], status="failed", ended_at=now, error="The finder refused to start (HTTP %s): %s" % (code, body.get("error", "")))
        return False

    # ------------------------------------------------------------------ what the user can ask for
    def _view_basics(self, key):
        return self.by_key.get(key)

    def plan(self, mode, keys=None, options=None):
        """What would happen. Starts nothing."""
        options = options or {}
        if mode == "due":
            keys = [s["key"] for s in self.sites if s["kind"] == "finder"]
        auto, needs, skipped = [], [], []
        held = self.store.get("queue_held", "0") == "1"
        for key in keys or []:
            s = self.by_key.get(key)
            if not s:
                continue
            base = {"key": key, "label": s["label"]}
            if s["kind"] != "finder":
                skipped.append(dict(base, reason="It has no finder yet (check only)."))
                continue
            run = self.store.open_run(key)
            if run:
                skipped.append(dict(base, reason="Already %s." % ("queued" if run["status"] == "queued" else "updating")))
                continue
            settings = self.store.site_settings(key, DEFAULT_EVERY_DAYS)
            if settings["on_hold"] and mode != "site":
                skipped.append(dict(base, reason="On hold."))
                continue
            if mode in ("due", "selected"):
                latest = self.store.latest(key)
                if latest and latest["status"] == "blocked":
                    skipped.append(dict(base, reason="The site blocked the last update. Wait a few hours, then run it by itself (Update… on its row)."))
                    continue
            opts, note = self._options_for(s, mode, options.get(key))
            if opts is None:
                skipped.append(dict(base, reason=note))
                continue
            if mode == "due":
                f = self._facts_for(s)
                due, days = health.due_info(f)
                if not due:
                    skipped.append(dict(base, reason="Not due: updated %d days ago, wanted every %g." % (days, settings["every_days"])))
                    continue
            item = dict(base, options=opts, summary=describe_options(s, opts), note=note,
                        finder_up=bool(self.fin(key)["up"]), resume=s["resume"], resume_note=s["resume_note"],
                        note_auto=s["note_auto"])
            if s["needs"]:
                item.update(needs=s["needs"], why=s["needs_why"], do=s["needs_do"])
                needs.append(item)
            else:
                auto.append(item)
        return {"mode": mode, "auto": auto, "needs_me": needs, "skipped": skipped, "queue_held": held,
                "max_parallel": int(self.store.get("max_parallel", DEFAULT_PARALLEL) or DEFAULT_PARALLEL)}

    def _options_for(self, site, mode, raw):
        """-> (options, note) or (None, reason). A resume reuses the last run's options."""
        if mode == "resume":
            last = self.store.latest(site["key"])
            if not last or last["status"] not in ("paused", "interrupted", "failed", "partial", "blocked"):
                return None, "Nothing to resume."
            opts = dict(last["options"])
            note = ""
            if opts.get("mode") == "all":
                opts["mode"] = "new"
                note = "It was reading everything again; that cannot carry on from where it stopped, so it carries on in 'new jobs only' mode."
            return opts, note
        return clean_options(site, raw), ""

    def enqueue(self, mode, keys, options=None, confirm_needs=(), trigger=None):
        """Put runs in the queue. A site that needs you is only queued when its key is in confirm_needs.
        Asking twice for the same site gives the same run (no duplicates)."""
        options = options or {}
        confirm_needs = set(confirm_needs or ())
        trigger = trigger or {"due": "due", "selected": "bulk", "site": "manual", "resume": "resume"}.get(mode, "manual")
        queued, skipped = [], []
        with self.lock:
            plan = self.plan(mode, keys, options)
            for item in plan["auto"] + plan["needs_me"]:
                key = item["key"]
                if item.get("needs") and key not in confirm_needs:
                    skipped.append({"key": key, "reason": "It needs you and was not confirmed."})
                    continue
                last = self.store.latest(key) if mode == "resume" else None
                rid = self.store.add_run(key, "queued", trigger, item["options"], confirmed=1,
                                         resume_of=last["id"] if last else None, note=item.get("note") or "")
                queued.append({"key": key, "run": rid})
            skipped += [{"key": s["key"], "reason": s["reason"]} for s in plan["skipped"]]
        self.wake()
        return {"queued": queued, "skipped": skipped, "queue_held": plan["queue_held"]}

    def pause(self, key, by_all=False):
        with self.lock:
            run = self.store.open_run(key)
            site = self.by_key.get(key)
            if not run or not site:
                return {"ok": False, "error": "Nothing is running or queued for this site."}
            if run["status"] == "queued":
                self.store.update_run(run["id"], status="cancelled", ended_at=self.clock(), error="Called off before it started.")
                return {"ok": True, "result": "cancelled"}
            if run["status"] == "stopping":
                return {"ok": True, "result": "stopping"}
            code, _ = self.client.post(site["port"], "/api/scrape/stop", {})
            if code != 200:
                return {"ok": False, "error": "The finder did not accept the stop request (is it still running?)."}
            self.store.update_run(run["id"], status="stopping", stop_requested=1, paused_by_all=1 if by_all else 0)
            self.wake()
            return {"ok": True, "result": "stopping"}

    def pause_all(self):
        with self.lock:
            self.store.put("queue_held", "1")
            self.store.put("held_reason", "user")
            results = [dict(key=r["site"], **self.pause(r["site"], by_all=True)) for r in self.store.runs_with(ACTIVE)]
        return {"ok": True, "paused": results}

    def resume_all(self):
        with self.lock:
            self.store.put("queue_held", "0")
            self.store.put("held_reason", "")
            resumed, needs_you = [], []
            seen = set()
            for r in reversed(self.store.runs_with(("paused",))):
                if r["site"] in seen or not r["paused_by_all"] or self.store.resumed(r["id"]):
                    continue
                if self.store.latest(r["site"])["id"] != r["id"]:
                    continue
                seen.add(r["site"])
                if self.by_key[r["site"]]["needs"]:
                    needs_you.append(r["site"])
                    continue
                res = self.enqueue("resume", [r["site"]])
                resumed += [q["key"] for q in res["queued"]]
        self.wake()
        return {"ok": True, "resumed": resumed, "needs_you": needs_you}

    def start_finder(self, key):
        site = self.by_key.get(key)
        if not site or site["kind"] != "finder":
            return {"ok": False, "error": "No finder for this site."}
        if not self.starter:
            return {"ok": False, "error": "This copy cannot start finders."}
        try:
            text = self.starter(site)
        except Exception as e:
            return {"ok": False, "error": "Could not start it: %s" % e}
        self._facts_at = 0.0
        self.wake()
        return {"ok": True, "status": text}

    def hold_queue(self, held):
        self.store.put("queue_held", "1" if held else "0")
        self.store.put("held_reason", "user" if held else "")
        self.wake()

    def set_hold(self, key, on):
        self.store.set_site_settings(key, on_hold=on)

    def set_every_days(self, key, days):
        days = float(days)
        if not 0.04 <= days <= 365:
            raise ValueError("Choose between 1 hour and 365 days.")
        self.store.set_site_settings(key, every_days=days)

    def set_max_parallel(self, n):
        n = int(n)
        if not 1 <= n <= 8:
            raise ValueError("Choose a number from 1 to 8.")
        self.store.put("max_parallel", n)
        self.wake()

    # ------------------------------------------------------------------ what the page shows
    def _facts_for(self, site):
        key, now = site["key"], self.clock()
        disk = dbcheck.inspect(site["db"])
        fin = self.fin(key) if site["kind"] == "finder" else {"up": None, "open": None, "stored": None, "status": None, "error": ""}
        run = self.store.open_run(key)
        latest = self.store.latest(key)
        last_run = latest if latest and latest["status"] not in OPEN_STATES else None
        log_error = None
        if run is None and (last_run is None or last_run["status"] in ("failed", "blocked", "interrupted", "partial")):
            lines = last_run["log"].split("\n") if last_run and last_run.get("log") else []
            if not lines:
                lines, _ = dbcheck.log_tail(site["dir"], max_lines=200, max_bytes=40000)
            log_error = dbcheck.last_error_line(lines)
        activity = self.activity.get(run["id"]) if run else None
        return {"site": site, "now": now, "finder": fin, "disk": disk, "full": dbcheck.last_full_run(site["dir"]),
                "settings": self.store.site_settings(key, DEFAULT_EVERY_DAYS), "run": run, "last_run": last_run,
                "last_ok_run": self.store.last_with(key, GOOD), "log_error": log_error,
                "peaks": self.store.peak_since(key, now - health.WINDOW_DAYS * health.DAY),
                "idle_secs": (now - activity) if activity else None}

    def site_view(self, site):
        f = self._facts_for(site)
        key, d, fin, run, last = site["key"], f["disk"], f["finder"], f["run"], f["last_run"]
        issues = health.diagnose(f)
        score, why = health.attention(issues, run)
        live = bool(fin["up"] and fin.get("open") is not None)
        open_n = fin["open"] if live else d.get("open")
        stored_n = fin["stored"] if live else d.get("stored")
        due, days = health.due_info(f)
        full = f["full"]
        missing = None
        if full and full.get("site_total") is not None and open_n is not None:
            missing = max(0, full["site_total"] - open_n)
        state = self._state(site, f)
        rv = None
        if run:
            rv = {"id": run["id"], "status": run["status"], "trigger": run["trigger"], "progress": run["progress"], "step": run["step"],
                  "new": run["new"], "refreshed": run["refreshed"], "started_at": run["started_at"] or run["queued_at"], "note": run["note"],
                  "options_text": describe_options(site, run["options"]), "idle_secs": f["idle_secs"]}
            if run["status"] == "waiting_me":
                rv["waiting"] = self.waiting_text(site, (fin.get("status") or {}), self.logs.get(run["id"], []))
        view = {
            "key": key, "label": site["label"], "kind": site["kind"], "port": site["port"], "needs": site["needs"],
            "needs_why": site["needs_why"], "needs_do": site["needs_do"], "note_auto": site["note_auto"],
            "script": bool(site["script_path"]), "resume": site["resume"], "resume_note": site["resume_note"],
            "open": open_n, "stored": stored_n, "live": live, "finder_up": fin["up"],
            "updated": d.get("mtime"), "last_completed": health.last_completed_ts(f), "days_since": days, "due": due and site["kind"] == "finder",
            "full": full, "missing": missing, "records_site_total": site["records_site_total"],
            "newest": d.get("newest_first_seen"), "null_first_seen": d.get("null_first_seen"), "stored_disk": d.get("stored"),
            "db_state": d["state"], "db_detail": d["detail"], "db_path": d["path"],
            "state": state[0], "state_label": state[1], "run": rv, "last_end": self._last_end(last, f["now"]),
            "settings": f["settings"], "issues": issues, "attention": score, "why": why,
        }
        return view

    def _state(self, site, f):
        run, last, settings = f["run"], f["last_run"], f["settings"]
        if site["kind"] != "finder":
            return "check_only", "Check only"
        if run:
            return {"queued": ("queued", "Queued"), "running": ("updating", "Updating"), "waiting_me": ("waiting", "Waiting for you"),
                    "stopping": ("stopping", "Pausing…")}[run["status"]]
        if last and last["status"] == "paused":
            return "paused", "Paused"
        if settings["on_hold"]:
            return "on_hold", "On hold"
        if last and last["status"] == "blocked":
            return "blocked", "Blocked"
        if last and last["status"] == "failed":
            return "failed", "Failed"
        if last and last["status"] == "interrupted":
            return "cut_off", "Cut off"
        if not f["finder"]["up"]:
            return "finder_down", "Finder not running"
        return "idle", "Idle"

    def _last_end(self, last, now):
        if not last:
            return None
        text = STATUS_TEXT.get(last["status"], last["status"])
        bits = []
        if last["status"] in ("done", "partial", "paused", "interrupted", "failed", "blocked"):
            bits.append("%d new, %d refreshed" % (last["new"], last["refreshed"]))
        return {"id": last["id"], "status": last["status"], "label": text, "ended_at": last["ended_at"], "when": health.ago(now - last["ended_at"]) if last["ended_at"] else "",
                "detail": ", ".join(bits), "error": last["error"], "result": last["result"]}

    def state(self):
        now = self.clock()
        rows = [self.site_view(s) for s in self.sites]
        rows.sort(key=lambda r: (-r["attention"], r["kind"] != "finder", r["label"].lower()))
        fin_rows = [r for r in rows if r["kind"] == "finder"]
        held = self.store.get("queue_held", "0") == "1"
        queued = self.store.runs_with(("queued",))
        summary = {
            "waiting": sum(1 for r in fin_rows if r["state"] == "waiting"),
            "updating": sum(1 for r in fin_rows if r["state"] in ("updating", "stopping")),
            "queued": len(queued),
            "failed": sum(1 for r in fin_rows if r["state"] in ("failed", "blocked", "cut_off")),
            "paused": sum(1 for r in fin_rows if r["state"] == "paused"),
            "due": sum(1 for r in fin_rows if r["due"] and r["state"] not in ("on_hold", "updating", "queued", "waiting", "stopping")),
            "problems": sum(1 for r in rows if r["issues"] and r["issues"][0]["level"] == "problem"),
            "on_hold": sum(1 for r in fin_rows if r["state"] == "on_hold"),
        }
        return {"now": now, "facts_age": now - self._facts_at if self._facts_at else None, "sites": rows, "summary": summary,
                "queue": {"held": held, "reason": self.store.get("held_reason", ""), "waiting": len(queued),
                          "max_parallel": int(self.store.get("max_parallel", DEFAULT_PARALLEL) or DEFAULT_PARALLEL),
                          "after_restart": self.restarted_with if (held and self.store.get("held_reason", "") == "restart") else 0}}

    def detail(self, key):
        site = self.by_key.get(key)
        if not site:
            return None
        view = self.site_view(site)
        choices = {}
        if site["kind"] == "finder" and self.fin(key)["up"]:
            ok, opt = self.client.get(site["port"], "/api/scrape/options")
            if ok and isinstance(opt, dict) and isinstance(opt.get("types"), list):
                choices["types"] = [t["name"] if isinstance(t, dict) else str(t) for t in opt["types"]]
        hist = self.store.history(key, 30)
        for h in hist:
            h["options_text"] = describe_options(site, h["options"])
            h["status_label"] = STATUS_TEXT.get(h["status"], h["status"])
        return {"site": view, "fields": site["fields"], "choices": choices, "history": hist, "db": dbcheck.inspect(site["db"]),
                "backups": dbcheck.backups_info(site["dir"])}

    def log(self, key, run_id=None, since=0):
        """The log to show: a given past run's saved log, else the live one, else the latest saved, else the finder's file on disk."""
        site = self.by_key.get(key)
        if not site:
            return None
        if run_id:
            r = self.store.run(int(run_id))
            if not r or r["site"] != key:
                return None
            lines = self.logs.get(r["id"]) if r["status"] in OPEN_STATES and r["id"] in self.logs else r["log"].split("\n") if r["log"] else []
            return {"run": r["id"], "source": "this run's saved log", "total": len(lines), "lines": lines[since:], "status": r["status"]}
        run = self.store.open_run(key)
        if run and run["id"] in self.logs:
            lines = self.logs[run["id"]]
            return {"run": run["id"], "source": "live", "total": len(lines), "lines": lines[since:], "status": run["status"]}
        latest = self.store.history(key, 1, with_log=True)
        if latest and latest[0]["log"]:
            lines = latest[0]["log"].split("\n")
            return {"run": latest[0]["id"], "source": "saved with the last run", "total": len(lines), "lines": lines[since:], "status": latest[0]["status"]}
        lines, mtime = dbcheck.log_tail(site["dir"])
        return {"run": None, "source": "the finder's own log file" if lines else "no log yet", "total": len(lines), "lines": lines[since:], "status": ""}

    def health_report(self, key=None, fresh=False):
        """The same diagnosis for one site or all. fresh=True looks again at the finders and files first (still only local)."""
        with self.lock:
            if fresh:
                self.refresh_facts(force=True)
        sites = [self.by_key[key]] if key else self.sites
        out = []
        for s in sites:
            v = self.site_view(s)
            worst = v["issues"][0]["level"] if v["issues"] else "ok"
            out.append({"key": s["key"], "label": s["label"], "kind": s["kind"], "worst": worst, "issues": v["issues"]})
        counts = {lv: sum(1 for o in out if o["worst"] == lv) for lv in ("problem", "warning", "note", "ok")}
        return {"checked_at": self.clock(), "counts": counts, "sites": out}
