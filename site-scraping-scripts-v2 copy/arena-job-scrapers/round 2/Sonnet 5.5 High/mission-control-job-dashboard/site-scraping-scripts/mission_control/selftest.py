"""Self-test and speed test.   python server.py --selftest      python server.py --speedtest --jobs 253000

Uses fake data in a temporary folder. No network (only 127.0.0.1). Every expected value below was typed
by hand from the fake-data design in make_fake_data.py (today is pinned to 2026-06-15) - none is computed
by the code being tested.
"""
import hashlib
import http.client
import json
import os
import re
import shutil
import socket
import sqlite3
import statistics
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import quote, urlencode

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import indexer  # noqa: E402
import make_fake_data  # noqa: E402
from config import Config  # noqa: E402
from server import App, build_server  # noqa: E402

TODAY = "2026-06-15"
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok)))
    print(("  PASS  " if ok else "  FAIL  ") + name + ("" if ok else "   <-- %s" % (detail,)))


def free_ports(n):
    socks, ports = [], []
    for _ in range(n):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        socks.append(s)
        ports.append(s.getsockname()[1])
    for s in socks:
        s.close()
    return ports


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def protected_files(dest):
    """Files Mission Control must never change (everything except shortlist, desk.sqlite and its own folder)."""
    S = Path(dest) / "site-scraping-scripts"
    out = []
    for p in S.rglob("*"):
        if not p.is_file() or "mission_control" in p.parts:
            continue
        if p.name in ("shortlist.sqlite", "desk.sqlite") or p.suffix in (".log",):
            continue
        out.append(p)
    out += list((Path(dest) / "user_data").glob("*"))
    return sorted(out)


class Client:
    def __init__(self, port):
        self.port = port

    def req(self, method, path, body=None, headers=None, host=None, ctype="application/json"):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {"Host": host or "127.0.0.1:%d" % self.port}
        if method == "POST":
            h["Content-Type"] = ctype
        h.update(headers or {})
        c.request(method, path, body=json.dumps(body) if body is not None else None, headers=h)
        r = c.getresponse()
        data = r.read()
        hdrs = dict(r.getheaders())
        c.close()
        try:
            obj = json.loads(data.decode("utf-8"))
        except ValueError:
            obj = None
        return r.status, obj, hdrs

    def get(self, path, **kw):
        s, o, _ = self.req("GET", path, **kw)
        return s, o

    def post(self, path, body, **kw):
        s, o, _ = self.req("POST", path, body, **kw)
        return s, o


def wait_for(fn, timeout=10, step=0.2):
    end = time.time() + timeout
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(step)
    return fn()


def start_app(dest, today=TODAY):
    cfg = Config(root=dest, today=today, port=0)
    app = App(cfg)
    srv = build_server(app, 0)
    threading.Thread(target=srv.serve_forever, kwargs=dict(poll_interval=0.1), daemon=True).start()
    return app, srv, Client(srv.server_address[1])


# ======================================================================================
def run():
    indexer.SOURCE_TIMEOUT = 1
    t_start = time.time()
    tmp = tempfile.mkdtemp(prefix="mc_selftest_")
    print("Mission Control self-test (fake data in %s)\n" % tmp)
    try:
        main_checks(os.path.join(tmp, "main"))
        fallback_checks(os.path.join(tmp, "nofts"))
        bulk_checks(os.path.join(tmp, "bulk"))
    except Exception:
        import traceback
        traceback.print_exc()
        check("self-test ran to the end without crashing", False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    bad = [n for n, ok in RESULTS if not ok]
    print("\n%d checks, %d passed, %d failed  (%.1fs)" % (len(RESULTS), len(RESULTS) - len(bad), len(bad), time.time() - t_start))
    if bad:
        print("FAILED:", "; ".join(bad))
    return 1 if bad else 0


def ids(c, qs):
    s, o = c.get("/api/search?" + qs)
    assert s == 200, (qs, s, o)
    return [r["job_id"] for r in o["rows"]], o["total"]


def main_checks(dest):
    ports = free_ports(4)
    S = make_fake_data.build(dest, jobs=0, today=TODAY, ports=ports)
    before = {str(p): sha(p) for p in protected_files(dest)}
    app, srv, c = start_app(dest)
    app.mc.set("baseline", "2026-06-12 00:00:00")
    t0 = time.time()
    app.idx.refresh()
    print("[index]  built in %.2fs" % (time.time() - t0))
    app.features.start_monitor()

    LI2 = "greenhouse:acme:4940752101"
    # ---------------------------------------------------------------- sources and index
    s, o = c.get("/api/sources")
    srcs = {x["key"]: x for x in o["sources"]}
    check("11 sources known (5 from sources.py + 6 extras; indeed/linkedin/findajob not doubled)", len(srcs) == 11, len(srcs))
    check("7 databases found, 4 reported not found",
          sorted(k for k, v in srcs.items() if v["status"] == "missing") == ["gradcracker", "intl_orgs", "jooble_site", "public_extra"]
          and len([1 for v in srcs.values() if v["status"] == "ok"]) == 7)
    check("job counts per source", [srcs[k]["n"] for k in ("indeed", "linkedin", "adzuna", "efinancialcareers", "findajob", "policy_orgs", "eurobrussels")]
          == [10, 2, 1, 2, 3, 1, 1])
    check("12-column and 14-column databases both indexed", srcs["linkedin"]["has_first_seen"] is False and srcs["indeed"]["has_first_seen"] is True)
    check("source health reports newest first_seen", srcs["indeed"]["newest_first_seen"] == "2026-06-14 08:30:00", srcs["indeed"]["newest_first_seen"])
    s, o = c.get("/api/home")
    check("20 jobs indexed in total", o["total_jobs"] == 20, o["total_jobs"])

    # ---------------------------------------------------------------- search and filters
    r, t = ids(c, "q=graduate")
    check("search 'graduate' (live, no duplicates), best score first", r == ["in1", LI2, "ef1", "fa1"] and t == 4, (r, t))
    r, t = ids(c, "q=graduate&dups=1&state=all")
    check("search 'graduate' incl. duplicates and closed", sorted(r) == sorted(["in1", "in3", "in8", LI2, "ef1", "fa1"]) and t == 6, r)
    r, t = ids(c, "q=" + quote('"policy lab"'))
    check("phrase search 'policy lab' (company field)", sorted(r) == ["az1", "in2", "po1"], r)
    r, t = ids(c, "q=quant")
    check("prefix search 'quant' finds title and company", sorted(r) == ["ef1", "ef2"], r)
    r, t = ids(c, "q=grad")
    check("prefix search 'grad' also finds 'Grad Trader' (in8 closed, in3 duplicate hidden)", sorted(r) == sorted(["in1", "in9", LI2, "ef1", "fa1"]), r)
    r, t = ids(c, "q=" + quote("graduate -quant"))
    check("exclusion: 'graduate -quant'", sorted(r) == sorted(["in1", LI2, "fa1"]), r)
    r, t = ids(c, "q=" + quote("policy OR quant"))
    check("OR search", len(r) == 8, r)
    r, t = ids(c, "q=programme")
    check("'programme' without description search: title only", r == [LI2], r)
    r, t = ids(c, "q=programme&desc=1")
    check("'programme' with description search finds in1 as well", sorted(r) == sorted(["in1", LI2]), r)
    r, t = ids(c, "q=alert")
    check("markup in a job title is searchable as plain text", r == ["in7"], r)
    for weird in ('"', "((", "AND", "a -", "%27%3B--", "*", "-"):
        s, o = c.get("/api/search?q=" + quote(weird) if not weird.startswith("%") else "/api/search?q=" + weird)
        check("odd search text %r does not break" % weird, s == 200, s)
    r, t = ids(c, "")
    check("default search hides closed jobs and duplicates (16 of 20)", t == 16, t)
    r, t = ids(c, "dups=1")
    check("showing duplicates gives 17", t == 17, t)
    r, t = ids(c, "band=Strong")
    check("band=Strong, best first", r == ["in9", "in1", LI2, "ef1", "fa1", "in2", "in10"], r)
    r, t = ids(c, "band=Strong&uk=UK")
    check("Strong + UK", r == ["in1", LI2, "fa1", "in2"], r)
    r, t = ids(c, "band=unscored")
    check("unscored jobs are found and not shown as 0 (and the label-keyed trap row is ignored)", sorted(r) == ["ef2", "in6", "in7"], r)
    r, t = ids(c, "src=linkedin")
    check("filter by source", sorted(r) == sorted(["li1", LI2]), r)
    r, t = ids(c, "level=Graduate")
    check("filter by level", sorted(r) == sorted(["in1", "in9", LI2, "ef1", "fa1"]), r)
    r, t = ids(c, "level=" + quote("(none)"))
    check("filter 'no level'", sorted(r) == ["ef2", "in6", "in7"], r)
    r, t = ids(c, "sector=Politics")
    check("filter by sector", t == 7, r)
    r, t = ids(c, "closing=7")
    check("closing within 7 days", sorted(r) == sorted(["in1", LI2, "fa2", "po1"]), r)
    r, t = ids(c, "closing=14")
    check("closing within 14 days", sorted(r) == sorted(["in1", LI2, "fa2", "po1", "li1"]), r)
    r, t = ids(c, "sort=closing&closing=any")
    check("sort by closing date, soonest first", r[:4] == [LI2, "po1", "in1", "fa2"], r)
    r, t = ids(c, "saved=yes")
    check("saved filter (shortlist is keyed by LABEL)", sorted(r) == sorted(["in1", LI2, "fa2"]), r)
    r, t = ids(c, "app=applied")
    check("application status filter 'applied'", r == ["in1"], r)
    r, t = ids(c, "app=" + quote("to do"))
    check("application filter finds a colon job id (key split at first colon)", r == [LI2], r)
    r, t = ids(c, "state=closed")
    check("closed = closing date passed OR tracker closed OR not in job_order", sorted(r) == ["fa3", "in5", "in8"], r)
    r, t = ids(c, "state=lc:stale")
    check("tracker 'stale' filter (stale jobs are NOT hidden by default)", r == ["in2"] and "in2" in ids(c, "")[0], r)
    r, t = ids(c, "new=1")
    check("new since last visit (first_seen after 2026-06-12)", sorted(r) == ["ef1", "in1", "in10", "po1"], r)
    r, t = ids(c, "rating=love")
    check("rating filter love", r == ["in2"], r)
    r, t = ids(c, "rating=no")
    check("ratings from several files, keyed by LABEL", sorted(r) == ["az1", "in10"], r)
    s, o = c.get("/api/search?per=5&page=2")
    check("paging: 16 jobs, 5 per page, page 2", o["pages"] == 4 and len(o["rows"]) == 5 and o["total"] == 16, (o["pages"], len(o["rows"])))
    s, o = c.get("/api/search?per=5&page=4")
    check("paging: last page has 1 row", len(o["rows"]) == 1)
    s, o = c.get("/api/search?q=graduate")
    row = o["rows"][0]
    check("search rows carry saved/app/new flags", row["job_id"] == "in1" and row["saved"] and row["app"] == "applied" and row["is_new"] and row["dupc"] == 1, row)

    # ---------------------------------------------------------------- joins and job view
    def job(src, jid):
        s, o = c.get("/api/job?src=%s&job_id=%s" % (src, quote(jid, safe="")))
        assert s == 200, (src, jid, s, o)
        return o
    d = job("adzuna", "az1")
    check("JOIN by key and label: Adzuna scored by key 'adzuna', tracker by label 'Adzuna'",
          d["score"]["value"] == 40 and d["score"]["band"] == "Weak" and d["tracker"] == "open", (d["score"], d["tracker"]))
    check("JOIN: rating by label", d["rating"]["label"] == "no")
    d = job("efinancialcareers", "ef1")
    check("Not-UK job keeps its uk flag", d["score"]["uk"] == "Not UK" and d["location"] == "New York, London, Singapore")
    d = job("indeed", "in6")
    check("job with no score row shows 'not scored' (None), not 0", d["score"] is None and d["first_seen"] is None)
    check("job with no tracker row is not closed", d["closed"] is False and d["tracker"] == "no tracker row")
    d = job("indeed", "in4")
    check("trap row keyed by KEY in lifecycle does not close the job", d["closed"] is False)
    d = job("linkedin", LI2)
    check("colon job id works end to end; plain-English reasons",
          d["title"] == "Graduate Programme" and [r["label"] for r in d["score"]["reasons"]] ==
          ["+35 'graduat*' in title (Graduate)", "+30 UK location (London)", "-5 salary not stated"], d["score"])
    check("saved note and application status shown", d["saved"]["note"] == "call recruiter" and d["track"]["status"] == "to do")
    check("full description read live", "rotational" in d["description"])
    d = job("indeed", "in5")
    check("closed by closing date", d["closed"] and "closing date" in d["closed_reasons"][0], d["closed_reasons"])
    d = job("indeed", "in8")
    check("closed by tracker", d["closed"] and "tracker" in d["closed_reasons"][0], d["closed_reasons"])
    d = job("findajob", "fa3")
    check("closed because not in non-empty job_order", d["closed"] and "job_order" in d["closed_reasons"][0], d["closed_reasons"])
    check("job in job_order stays open", job("findajob", "fa1")["closed"] is False)
    check("empty job_order does not close anything", job("policy_orgs", "po1")["closed"] is False)
    d = job("indeed", "in3")
    check("duplicate flag; kept advert has dup_count", d["dup"] is True and job("indeed", "in1")["dupc"] == 1)
    d = job("indeed", "in2")
    check("unknown description/closing are empty, not '_unknown_'", d["description"] == "" and d["closing"] is None and d["description_known"] is False)
    d = job("eurobrussels", "eb:2026:77")
    check("second colon id", d["title"] == "EU Policy Trainee")
    d = job("indeed", "in7")
    check("javascript: link is NOT clickable (job_url None), shown as text only", d["job_url"] is None and d["job_url_text"] == "javascript:alert(1)")
    check("https apply link is clickable", d["apply_url"] == "https://example.com/apply/in7")
    check("markup stays plain text in the API (browser escapes it)", d["title"].startswith("<script>") and "<img" not in d["description"] and "<script" not in d["description"])
    js = "\n".join(f.read_text(encoding="utf-8") for f in sorted((HERE / "static").glob("*.js")))
    check("front end never uses innerHTML / document.write / eval", not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(", js))
    s, o, hdr = c.req("GET", "/")
    check("security headers (CSP, nosniff)", "script-src 'self'" in hdr.get("Content-Security-Policy", "") and hdr.get("X-Content-Type-Options") == "nosniff")
    s, o = c.get("/api/job?src=indeed&job_id=nope")
    check("unknown job -> 404, not a crash", s == 404)

    # ---------------------------------------------------------------- home / triage / applications
    s, h = c.get("/api/home")
    check("Today's picks: Strong, not duplicate, UK/unclear, open, not applied, not rated 'no'",
          [p["job_id"] for p in h["picks"]] == [LI2, "fa1", "in2"] and h["picks_total"] == 3, [p["job_id"] for p in h["picks"]])
    check("new since last visit: 4 new jobs, but only po1 is a good one (in1 applied, in10 rated no, ef1 not UK)",
          h["new_all"] == 4 and h["new_good"] == 1 and h["new_strong"] == 0 and [x["job_id"] for x in h["new"]] == ["po1"],
          (h["new_all"], h["new_good"], h["new_strong"], [x["job_id"] for x in h["new"]]))
    check("deadlines in 14 days for saved/tracked (applied ones excluded)",
          [(d["job_id"], d["days_left"]) for d in h["deadlines"]] == [(LI2, 3), ("fa2", 6)], h["deadlines"])
    check("good jobs closing soon that are not on my list", [x["job_id"] for x in h["closing_soon"]] == ["po1"])
    check("application counts", h["app_counts"]["to do"] == 1 and h["app_counts"]["applied"] == 1 and h["saved_count"] == 3 and h["saved_only"] == 1, h["app_counts"])
    check("briefing sentences exist", len(h["briefing"]) >= 3 and "3 strong open jobs" in h["briefing"][0]["text"])
    s, o = c.get("/api/triage")
    check("triage queue: good open jobs I have not saved/tracked/rated no", [r["job_id"] for r in o["rows"]] == ["fa1", "in2", "eb:2026:77", "li1", "po1"] and o["total"] == 5, [r["job_id"] for r in o["rows"]])
    s, o = c.get("/api/applications")
    check("applications: next actions in priority order",
          [(i["job_id"], i["next"]) for i in o["items"]] == [
              (LI2, "Do the application - closes in 3 days"), ("fa2", "Decide: apply or drop? - closes in 6 days"), ("in1", "Waiting for a reply")], o["items"])
    s, o = c.get("/api/job?src=indeed&job_id=in10")
    check("'why am I not seeing this job?' explains a 'no' rating", any((not w["ok"]) and "rated it 'no'" in w["text"] for w in o["why"]))
    s, o = c.get("/api/employers")
    check("employers grouped (Acme Bank first: 2 Strong)", o["rows"][0]["name"] in ("Acme Bank", "NYC Capital") and any(r["name"] == "Acme Bank" and r["strong"] == 2 and r["n"] == 3 for r in o["rows"]), o["rows"][:3])

    # ---------------------------------------------------------------- website-safety rules
    s, o = c.post("/api/dismiss", {"src": "indeed", "job_id": "in2"}, headers={"Origin": "http://evil.example"})
    check("POST from another website (bad Origin) is refused", s == 403, s)
    s, o = c.post("/api/dismiss", {"src": "indeed", "job_id": "in2"}, host="evil.example")
    check("POST with wrong Host header is refused", s == 403, s)
    s, o = c.get("/api/health", host="evil.example:80")
    check("GET with wrong Host (DNS rebinding) is refused", s == 403, s)
    s, o = c.post("/api/dismiss", {"src": "indeed", "job_id": "in2"}, headers={"Sec-Fetch-Site": "cross-site"})
    check("cross-site fetch metadata is refused", s == 403, s)
    s, o = c.post("/api/dismiss", {"src": "indeed", "job_id": "in2"}, ctype="text/plain")
    check("form-style POST (text/plain) is refused", s == 415, s)
    check("nothing was changed by the refused requests", ("indeed", "in2") not in app.mc.dismissed())
    s, o = c.post("/api/dismiss", {"src": "../etc", "job_id": "x"})
    check("bad source name rejected", s == 400, s)

    # ---------------------------------------------------------------- dismiss / undo
    s, o = c.post("/api/dismiss", {"src": "findajob", "job_id": "fa1"})
    s, h = c.get("/api/home")
    check("dismissed job leaves Today's picks", [p["job_id"] for p in h["picks"]] == [LI2, "in2"], [p["job_id"] for p in h["picks"]])
    s, o = c.get("/api/job?src=findajob&job_id=fa1")
    check("'why' mentions the dismissal", any("dismissed" in w["text"] and not w["ok"] for w in o["why"]))
    c.post("/api/dismiss", {"src": "findajob", "job_id": "fa1", "undo": True})
    s, h = c.get("/api/home")
    check("undo brings it back", [p["job_id"] for p in h["picks"]] == [LI2, "fa1", "in2"])

    # ---------------------------------------------------------------- shortlist writes
    sl = S / "shortlist.sqlite"

    def srow(site, jid):
        con = sqlite3.connect(str(sl))
        con.row_factory = sqlite3.Row
        r = con.execute("SELECT * FROM shortlist WHERE site=? AND job_id=?", (site, jid)).fetchone()
        con.close()
        return dict(r) if r else None
    check("no backup exists before the first write", not list((S / "mission_control" / "backups").glob("*")) if (S / "mission_control" / "backups").exists() else True)
    s, o = c.post("/api/save", {"src": "indeed", "job_id": "in1"})
    r = srow("Indeed", "in1")
    check("re-saving keeps saved_at and note, refreshes copied details",
          s == 200 and r["saved_at"] == "2026-06-11 18:30" and r["note"] == "" and r["title"] == "Graduate Analyst" and r["sector"] == "Finance", r)
    b1 = S / "mission_control" / "backups" / ("shortlist-%s.sqlite" % TODAY)
    check("shortlist was backed up before the first write of the day (old content)", b1.exists() and sqlite3.connect(str(b1)).execute(
        "SELECT title FROM shortlist WHERE job_id='in1'").fetchone()[0] == "Old title")
    s, o = c.post("/api/note", {"src": "linkedin", "job_id": LI2, "note": "emailed Sam"})
    s, o = c.post("/api/save", {"src": "linkedin", "job_id": LI2})
    r = srow("LinkedIn", LI2)
    check("note edit then re-save: note and saved_at kept", r["note"] == "emailed Sam" and r["saved_at"] == "2026-06-10 09:00" and r["title"] == "Graduate Programme", r)
    check("job_url copied for a colon job id", r["job_url"] == "https://example.com/jobs/li2")
    s, o = c.post("/api/save", {"src": "indeed", "job_id": "in9"})
    r = srow("Indeed", "in9")
    check("new save: stored by LABEL with saved_at 'YYYY-MM-DD HH:MM'", r and re.match(r"^2026-06-15 \d\d:\d\d$", r["saved_at"]) and r["note"] == "" and r["company"] == "NYC Capital", r)
    s, o = c.post("/api/unsave", {"src": "indeed", "job_id": "in9"})
    check("unsave removes only that row", srow("Indeed", "in9") is None and srow("Indeed", "in1") is not None)
    check("still exactly one shortlist backup for the day", len(list((S / "mission_control" / "backups").glob("shortlist-*.sqlite"))) == 1)

    # ---------------------------------------------------------------- application tracking
    dp = S / "apply" / "desk.sqlite"

    def trow(key):
        con = sqlite3.connect(str(dp))
        con.row_factory = sqlite3.Row
        r = con.execute("SELECT * FROM track WHERE key=?", (key,)).fetchone()
        con.close()
        return dict(r) if r else None

    def events(key):
        con = sqlite3.connect(str(dp))
        r = [x[0] for x in con.execute("SELECT what FROM events WHERE key=? ORDER BY rowid", (key,))]
        con.close()
        return r
    s, o = c.post("/api/app", {"src": "indeed", "job_id": "in1", "status": "interview"})
    r = trow("indeed:in1")
    check("status change keeps the original applied_at", r["status"] == "interview" and r["applied_at"] == "2026-06-12T10:00:00" and r["notes"] == "sent CV v3", r)
    c.post("/api/app", {"src": "indeed", "job_id": "in1", "status": "applied"})
    check("setting 'applied' again does NOT overwrite applied_at", trow("indeed:in1")["applied_at"] == "2026-06-12T10:00:00")
    check("an event is added for each change", events("indeed:in1") == ["status applied", "status interview", "status applied"], events("indeed:in1"))
    s, o = c.post("/api/app", {"src": "linkedin", "job_id": LI2, "status": "applied"})
    r = trow("linkedin:" + LI2)
    stamp = r["applied_at"]
    check("first 'applied' sets applied_at (YYYY-MM-DDTHH:MM:SS) on the colon-id key", re.match(r"^2026-06-15T\d\d:\d\d:\d\d$", stamp or "") and r["status"] == "applied", r)
    c.post("/api/app", {"src": "linkedin", "job_id": LI2, "status": "interview"})
    c.post("/api/app", {"src": "linkedin", "job_id": LI2, "status": "applied"})
    check("applied_at survives interview -> applied again", trow("linkedin:" + LI2)["applied_at"] == stamp)
    con = sqlite3.connect(str(dp))
    check("no duplicate track rows", con.execute("SELECT COUNT(*) FROM track").fetchone()[0] == 2)
    con.close()
    s, o = c.post("/api/app", {"src": "indeed", "job_id": "in9", "status": "bogus"})
    check("unknown status rejected", s == 400 and trow("indeed:in9") is None, s)
    c.post("/api/app", {"src": "indeed", "job_id": "in9", "notes": "look at this"})
    r = trow("indeed:in9")
    check("notes on an untracked job create a row with empty status", r["status"] == "" and r["notes"] == "look at this" and events("indeed:in9") == ["notes updated"], r)
    b2 = S / "mission_control" / "backups" / ("desk-%s.sqlite" % TODAY)
    con = sqlite3.connect(str(b2))
    check("desk.sqlite backed up before first write (2 original track rows)", con.execute("SELECT COUNT(*) FROM track").fetchone()[0] == 2)
    con.close()
    con = sqlite3.connect(str(dp))
    tables = sorted(x[0] for x in con.execute("SELECT name FROM sqlite_master WHERE type='table'"))
    con.close()
    check("only track and events exist in desk.sqlite (nothing else touched)", tables == ["events", "track"], tables)
    s, o = c.get("/api/applications")
    check("applications page reflects changes", {i["job_id"]: i["stage"] for i in o["items"]}["in1"] == "applied")

    # ---------------------------------------------------------------- saved searches
    s, o = c.post("/api/search/save", {"name": "Grad roles", "params": {"q": "graduate", "page": "3"}})
    s, o = c.get("/api/saved_searches")
    sv = o["searches"][0]
    check("saved search with live counts (4 matches, 2 new)", sv["name"] == "Grad roles" and sv["total"] == 4 and sv["new"] == 2 and "page" not in sv["params"], sv)
    c.post("/api/search/delete", {"id": sv["id"]})
    s, o = c.get("/api/saved_searches")
    check("saved search deleted", o["searches"] == [])

    # ---------------------------------------------------------------- plug-ins
    s, o = c.get("/api/features")
    fl = {f["key"]: f for f in o["features"]}
    check("plug-ins discovered (radar, crashy, slowpoke ok; 2 broken ones listed with errors)",
          fl["radar"]["ok"] and fl["crashy"]["ok"] and fl["slowpoke"]["ok"] and sum(1 for f in o["features"] if not f["ok"]) == 2, list(fl))
    check("broken feature.json is reported, not fatal", any(f["state"] == "broken" and f["error"] for f in o["features"]))
    check("plug-ins ordered by 'order'", [f["key"] for f in o["features"] if f["ok"]] == ["radar", "crashy", "slowpoke"])
    s, o = c.post("/api/features/start", {"key": "radar"})
    ok = wait_for(lambda: c.get("/api/features")[1]["features"] and {f["key"]: f for f in c.get("/api/features")[1]["features"]}["radar"]["state"] == "running", 12)
    check("example plug-in starts on demand and passes /api/health", ok)
    app.features.poll_once()
    s, o = c.get("/api/features/cards")
    rc = {f["key"]: f for f in o["features"]}["radar"]
    check("plug-in card shown from /api/summary", rc["state"] == "running" and rc["cards"] and rc["cards"][0]["title"] == "Scheme deadlines" and rc["cards"][0]["value"] == "3", rc)
    d = job("indeed", "in1")
    labels = [l["label"] for l in d["links"]]
    check("job page gets plug-in action links (job + company)", "Check scheme dates" in labels and "Employer dossier" in labels, labels)
    s, o, hdr = c.req("GET", "/go/feature?" + urlencode(dict(key="radar", kind="job", src="indeed", job_id="in1")))
    check("job action link redirects to <feature>/job?site=<KEY>&job_id=<id>",
          s == 302 and hdr["Location"] == "http://127.0.0.1:%d/job?site=indeed&job_id=in1" % ports[0], (s, hdr.get("Location")))
    s, o, hdr = c.req("GET", "/go/feature?" + urlencode(dict(key="radar", kind="company", name="Acme Bank")))
    check("company action link", s == 302 and hdr["Location"] == "http://127.0.0.1:%d/company?name=Acme+Bank" % ports[0], hdr.get("Location"))
    s, o, hdr = c.req("GET", "/go/feature?key=radar&kind=job", headers={"Sec-Fetch-Site": "cross-site"})
    check("/go links refuse cross-site requests", s == 403, s)
    # broken + slow plug-ins must be harmless
    c.post("/api/features/start", {"key": "crashy"})
    c.post("/api/features/start", {"key": "slowpoke"})
    failed = wait_for(lambda: {f["key"]: f for f in c.get("/api/features")[1]["features"]}["crashy"]["state"] == "failed", 10)
    check("a crashing plug-in is reported as failed (with its error)", failed and "boom" in {f["key"]: f for f in c.get("/api/features")[1]["features"]}["crashy"]["detail"])
    t = time.time()
    th = threading.Thread(target=app.features.poll_once)
    th.start()
    s, h = c.get("/api/home")
    s2, o2 = c.get("/api/features/cards")
    el = time.time() - t
    check("home page and cards stay fast while a plug-in never answers (<1.5s)", s == 200 and s2 == 200 and el < 1.5, el)
    th.join(6)
    check("health polling itself is bounded (never hangs on the slow plug-in)", not th.is_alive())
    sl_state = {f["key"]: f for f in c.get("/api/features")[1]["features"]}["slowpoke"]["state"]
    check("slow plug-in is never reported as running", sl_state in ("starting", "unresponsive"), sl_state)
    t = time.time()
    s, o, hdr = c.req("GET", "/go/feature?" + urlencode(dict(key="crashy", kind="job", src="indeed", job_id="in1")))
    check("opening a crashed plug-in gives a friendly error page, not a crash", s == 502 and time.time() - t < 12, s)
    ok_all = all(c.get(p)[0] == 200 for p in ("/api/home", "/api/meta", "/api/search?q=graduate", "/api/sources", "/api/applications", "/api/features"))
    check("everything else still works with broken plug-ins around", ok_all)

    # ---------------------------------------------------------------- tools and runner
    s, o = c.get("/api/tools")
    tl = {t["key"]: t for t in o["tools"]}
    check("tools listed; missing tool shown as not installed", tl["finder_all"]["state"] == "not installed" and tl["desk"]["installed"] and tl["relevance"]["installed"], tl)
    s, o = c.post("/api/tools/start", {"key": "finder_all"})
    check("starting a missing tool fails politely", o["state"] == "not installed")
    s, o = c.post("/api/run/start", {"key": "score"})
    s2, o2 = c.post("/api/run/start", {"key": "lifecycle"})
    check("only one long job at a time", s == 200 and s2 == 400 and "already running" in o2["error"], (s, s2, o2))
    done = wait_for(lambda: c.get("/api/run/status")[1]["running"] is False and c.get("/api/run/status")[1]["exit"] is not None, 15)
    st = c.get("/api/run/status")[1]
    check("live log captured and job finished with exit 0", done and st["exit"] == 0 and "scoring batch 1" in st["lines"] and "done" in st["lines"], st["lines"])
    st2 = c.get("/api/run/status?since=%d" % (st["next"] - 1))[1]
    check("log can be read incrementally", len(st2["lines"]) == 1)
    c.post("/api/run/start", {"key": "lifecycle"})
    wait_for(lambda: c.get("/api/run/status")[1]["running"] is False and c.get("/api/run/status")[1]["exit"] is not None, 15)
    check("second job (lifecycle update) runs after the first", any("lifecycle ['update']" in l for l in c.get("/api/run/status")[1]["lines"]))
    s, o = c.post("/api/run/start", {"key": "rm -rf"})
    check("unknown job name rejected", s == 400)

    # ---------------------------------------------------------------- the big one: nothing read-only changed
    after = {str(p): sha(p) for p in protected_files(dest)}
    changed = [Path(k).name for k in before if before[k] != after.get(k)]
    check("SOURCE and tool databases are byte-for-byte unchanged (%d files hashed)" % len(before), not changed and before.keys() == after.keys(),
          (changed, set(after) ^ set(before)))
    check("decoy private files untouched", sha(S / "apply" / "applicant.json") == before[str(S / "apply" / "applicant.json")])
    total_mb = app.q.disk_usage() / 1048576
    check("Mission Control's own files stay far below 600 MB (%.2f MB)" % total_mb, total_mb < 600)
    # everything we wrote lives in mission_control/ (plus the two permitted files)
    stray = [p for p in S.rglob("*") if p.is_file() and "mission_control" not in p.parts and p not in set(protected_files(dest))
             and p.name not in ("shortlist.sqlite", "desk.sqlite", "shortlist.sqlite-journal", "desk.sqlite-journal", "feature-radar.log")
]
    check("no stray files written outside mission_control/ (except the 2 permitted databases)", not stray, stray)

    # ---------------------------------------------------------------- refresh: only changed sources, locks, overlays
    check("nothing changed -> refresh does no work at all", app.idx.refresh() is False)
    ipath = S / "indeed" / "indeed.sqlite"
    con = sqlite3.connect(str(ipath))
    con.execute("INSERT INTO jobs VALUES('in11','Indeed','Newcomer Graduate Analyst','Fresh Co','London','£31k','Brand new','2026-06-15','','https://example.com/jobs/in11','','{}',NULL,NULL)")
    con.commit()
    con.close()
    app.idx.refresh()
    check("only the changed source was re-read (11 rows of indeed, not all 20)", app.idx.status["rows"] == 11, app.idx.status["rows"])
    r, t = ids(c, "q=newcomer")
    s, o = c.get("/api/search?q=newcomer")
    check("new job appears after refresh and is marked new even without first_seen", r == ["in11"] and o["rows"][0]["is_new"] and o["rows"][0]["band"] is None, o["rows"])
    r, t = ids(c, "q=" + quote("trainee accountant") + "&state=all")
    s, o = c.get("/api/search?q=accountant")
    check("older job without first_seen is not 'new'", o["rows"][0]["job_id"] == "in6" and not o["rows"][0]["is_new"])
    sc = sqlite3.connect(str(S / "relevance" / "scores.sqlite"))
    sc.execute("INSERT INTO scores VALUES('indeed','in11','t','c','l','u',88,'Strong','high','35:1','UK','Finance','Graduate','f',0,0,0)")
    sc.commit()
    sc.close()
    lc = sqlite3.connect(str(S / "lifecycle.sqlite"))
    lc.execute("UPDATE status SET status='closed', reason='gone' WHERE site='Indeed' AND job_id='in2'")
    lc.commit()
    lc.close()
    app.idx.refresh()
    check("score + tracker changes picked up without re-reading any source", app.idx.status["rows"] == 0, app.idx.status["rows"])
    s, o = c.get("/api/search?q=newcomer")
    check("new score applied", o["rows"][0]["score"] == 88 and o["rows"][0]["band"] == "Strong")
    r, t = ids(c, "state=closed")
    check("tracker closure applied", "in2" in r, r)
    # a scraper holding a write lock must not crash us
    lockcon = sqlite3.connect(str(ipath), timeout=1)
    lockcon.isolation_level = None
    lockcon.execute("BEGIN EXCLUSIVE")
    con = sqlite3.connect(str(S / "linkedin" / "linkedin.sqlite"))   # just to have a changed linkedin too
    con.close()
    app.idx.refresh(force=True)
    lockcon.execute("ROLLBACK")
    lockcon.close()
    s, o = c.get("/api/sources")
    ind = {x["key"]: x for x in o["sources"]}["indeed"]
    check("locked source database: error shown, old rows still searchable", ind["status"] == "error" and ids(c, "q=newcomer")[1] == 1, ind["status"])
    app.idx.refresh(force=True)
    s, o = c.get("/api/sources")
    check("after the lock is released it recovers", {x["key"]: x for x in o["sources"]}["indeed"]["status"] == "ok")
    app.shutdown()
    srv.shutdown()


def fallback_checks(dest):
    """Same answers without SQLite FTS5."""
    print("\n[fallback] search without FTS5")
    real = indexer.has_fts5
    indexer.has_fts5 = lambda: False
    try:
        make_fake_data.build(dest, jobs=0, today=TODAY, ports=free_ports(4))
        app, srv, c = start_app(dest)
        app.mc.set("baseline", "2026-06-12 00:00:00")
        app.idx.refresh()
        check("fallback mode active", app.idx.fts is False)
        LI2 = "greenhouse:acme:4940752101"
        r, t = ids(c, "q=graduate")
        check("fallback: 'graduate'", sorted(r) == sorted(["in1", LI2, "ef1", "fa1"]), r)
        r, t = ids(c, "q=" + quote('"policy lab"'))
        check("fallback: phrase", sorted(r) == ["az1", "in2", "po1"], r)
        r, t = ids(c, "q=" + quote("graduate -quant"))
        check("fallback: exclusion", sorted(r) == sorted(["in1", LI2, "fa1"]), r)
        r, t = ids(c, "q=programme&desc=1")
        check("fallback: description search", sorted(r) == sorted(["in1", LI2]), r)
        r, t = ids(c, "q=" + quote("100%") )
        check("fallback: % in the search text is literal", r == [])
        app.shutdown()
        srv.shutdown()
    finally:
        indexer.has_fts5 = real


def bulk_checks(dest):
    print("\n[bulk] 3,000 random jobs on top of the 20 scripted ones")
    make_fake_data.build(dest, jobs=3000, today=TODAY, ports=free_ports(4))
    app, srv, c = start_app(dest)
    t0 = time.time()
    app.idx.refresh()
    check("3,020 jobs indexed (%.1fs)" % (time.time() - t0), c.get("/api/home")[1]["total_jobs"] == 3020)
    t0 = time.time()
    s, o = c.get("/api/search?q=graduate+analyst&band=Possible")
    check("search on 3,020 jobs is instant (%d ms)" % o["ms"], s == 200 and time.time() - t0 < 1.0)
    s, o = c.get("/api/search?q=graduate&desc=1")
    check("description search works on random text", s == 200 and o["total"] > 0)
    app.shutdown()
    srv.shutdown()


# ======================================================================================
def speed(jobs):
    print("Mission Control speed test with %d fake jobs\n" % jobs)
    tmp = tempfile.mkdtemp(prefix="mc_speed_")
    try:
        t0 = time.time()
        last = [0]

        def prog(key, n):
            if time.time() - last[0] > 10:
                last[0] = time.time()
                print("   ...generating %s: %d rows" % (key, n), flush=True)
        S = make_fake_data.build(tmp, jobs=jobs, today=make_fake_data.dt.date.today().isoformat(), ports=free_ports(4), progress=prog)
        gen = time.time() - t0
        dbs = sum(p.stat().st_size for p in S.rglob("*.sqlite"))
        print("fake data built in %.0fs, %.0f MB of source databases" % (gen, dbs / 1048576))
        app, srv, c = start_app(tmp, today=make_fake_data.dt.date.today().isoformat())
        t0 = time.time()
        app.idx.refresh()
        build = time.time() - t0
        print("\nINDEX BUILD   %.1f s for %d rows (%s)" % (build, app.idx.status["rows"], "FTS5" if app.idx.fts else "no FTS5"))
        print("INDEX SIZE    %.1f MB   (limit 600 MB for everything Mission Control creates)" % (app.idx.size_bytes() / 1048576))
        print("TOTAL FILES   %.1f MB in mission_control/" % (app.q.disk_usage() / 1048576))
        t0 = time.time()
        app.idx.refresh()
        print("REFRESH, nothing changed: %.3f s" % (time.time() - t0))
        con = sqlite3.connect(str(S / "eurobrussels" / "eurobrussels.sqlite"))
        con.execute("INSERT INTO jobs VALUES('x1','EuroBrussels','Speed Test Trainee','X','Brussels','','d','2026-01-01','','u','','{}')")
        con.commit()
        con.close()
        t0 = time.time()
        app.idx.refresh()
        print("REFRESH, one small source changed: %.2f s (only that source re-read: %d rows)" % (time.time() - t0, app.idx.status["rows"]))

        queries = [
            ("keyword 'graduate'", "q=graduate"),
            ("keyword 'policy analyst'", "q=policy+analyst"),
            ("keyword 'graduate' + descriptions", "q=graduate&desc=1"),
            ("rare word", "q=quant"),
            ("no keyword, best score first", ""),
            ("Strong only", "band=Strong"),
            ("Possible + UK + closing in 14 days", "band=Possible&uk=UK&closing=14"),
            ("source=indeed, newest first", "src=indeed&sort=newest"),
            ("graduate, sorted by closing date", "q=graduate&sort=closing&closing=any"),
            ("company A-Z, page 200", "sort=company&page=200"),
            ("level+sector filters", "level=Graduate&sector=Finance"),
            ("new since last visit", "new=1"),
            ("saved shortlist", "saved=yes"),
        ]
        print("\nSEARCH (median of 5, first run in brackets), over %d jobs:" % app.q.home()["total_jobs"])
        worst = 0
        for name, qs in queries:
            times = []
            for i in range(6):
                t0 = time.time()
                s, o = c.get("/api/search?" + qs)
                times.append((time.time() - t0) * 1000)
            med = statistics.median(times[1:])
            worst = max(worst, med)
            print("  %-42s %7.0f ms  (first %5.0f)   %s matches" % (name, med, times[0], o["total"]))
        for name, fn in (("home page", lambda: app.q.home()), ("sources health", lambda: app.q.sources_health()),
                         ("employers", lambda: app.q.employers({})), ("insights", lambda: app.q.insights()),
                         ("triage queue", lambda: app.q.triage({}))):
            t0 = time.time()
            fn()
            print("  %-42s %7.0f ms" % (name, (time.time() - t0) * 1000))
        s, o = c.get("/api/search?q=analyst")
        r = o["rows"][0]
        t0 = time.time()
        s, d = c.get("/api/job?src=%s&job_id=%s" % (r["src"], quote(r["job_id"], safe="")))
        print("  %-42s %7.0f ms" % ("job view (live read of source database)", (time.time() - t0) * 1000))
        print("\nslowest search median: %.0f ms -> %s" % (worst, "under 1 second" if worst < 1000 else "SLOWER THAN 1 SECOND"))
        app.shutdown()
        srv.shutdown()
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
