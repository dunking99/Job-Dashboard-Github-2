#!/usr/bin/env python3
"""Build a fake project to try Mission Control on:

    python make_fake_data.py DEST [--jobs N] [--today YYYY-MM-DD]
    python server.py --root DEST

Creates DEST/site-scraping-scripts/ with a sources.py, job databases (12- and 14-column tables, colon job ids,
duplicates, unknown values, markup in job text, a missing database, an empty job_order ...), every tool
database with the exact tables from the brief, and example plug-ins (one good, several broken).

There are always 20 hand-written "scripted" jobs. --jobs N adds N random ones (for speed tests).
"""
import argparse
import datetime as dt
import json
import os
import random
import sqlite3
import sys
from pathlib import Path

COLS12 = ("job_id TEXT NOT NULL, source TEXT NOT NULL, title TEXT, company TEXT, location TEXT, salary TEXT, "
          "description TEXT, posted_date TEXT, closing_date TEXT, job_url TEXT, apply_url TEXT, raw_record TEXT NOT NULL")
COLS14 = COLS12 + ", first_seen TEXT, last_seen TEXT"

SOURCES_PY = '''"""Fake sources.py for Mission Control tests (only imports os)."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))
SOURCES = {
%s}


def db_path(key):
    s = SOURCES[key]
    return os.path.join(s["dir"], s["db"])
'''

# key, label, folder, columns, has job_order ('full' / 'empty' / None)
FAKE_SOURCES = [
    ("indeed", "Indeed", "indeed", 14, None),
    ("linkedin", "LinkedIn", "linkedin", 12, None),
    ("adzuna", "Adzuna", "adzuna", 12, None),
    ("efinancialcareers", "eFinancialCareers", "efinancialcareers", 14, None),
    ("findajob", "Find a Job", "findajob", 14, "full"),
    ("policy_orgs", "Policy organisations", "policy_orgs", 14, "empty"),
    ("eurobrussels", "EuroBrussels", "eurobrussels", 12, None),
]
IN_SOURCES_PY = {"indeed", "linkedin", "adzuna", "efinancialcareers", "findajob"}

REASONS = {1: "'graduat*' in title (Graduate)", 2: "UK location (London)", 3: "salary not stated",
           4: "finance employer (bank)"}


def scripted(T):
    """The 20 hand-written jobs. T = today (date). Dates are offsets from T."""
    d = lambda n: (T + dt.timedelta(days=n)).isoformat()
    U = "_unknown_"
    J = []

    def job(src, jid, title, company, loc, salary, desc, posted, closing, fs, ls, url, apply, sc=None, lc=None):
        J.append(dict(src=src, id=jid, title=title, company=company, location=loc, salary=salary, desc=desc,
                      posted=posted, closing=closing, fs=fs, ls=ls, url=url, apply=apply, sc=sc, lc=lc))

    def sc(score, band, uk, level, sector, dup=0, dupc=0, reasons="", conf="high", field="finance", years=0):
        return dict(score=score, band=band, uk=uk, level=level, sector=sector, dup=dup, dupc=dupc, reasons=reasons,
                    conf=conf, field=field, years=years)

    # --- indeed (14 columns)
    job("indeed", "in1", "Graduate Analyst", "Acme Bank", "London", "£30,000", "<p>Join our <b>graduate</b> programme.</p><ul><li>Excel</li></ul>",
        d(-3), d(5), d(-1) + " 08:00:00", d(-1) + " 08:00:00", "https://example.com/jobs/in1", "https://example.com/apply/in1",
        sc(85, "Strong", "UK", "Graduate", "Finance", 0, 1, "35:1,30:2,20:4"), ("open", "seen in the latest run"))
    job("indeed", "in2", "Junior Policy Researcher", "Policy Lab", "Westminster, London", "Competitive", U,
        d(-40), U, d(-45), d(-2), "https://example.com/jobs/in2", "",
        sc(72, "Strong", "UK", "Junior", "Politics", reasons="30:2,25:1", field="policy"), ("stale", "not confirmed for 9 days"))
    job("indeed", "in3", "Graduate Analyst", "Acme Bank", "London", "£30,000", "<p>Join our <b>graduate</b> programme.</p>",
        d(-3), d(5), d(-1) + " 08:30:00", d(-1) + " 08:30:00", "https://example.com/jobs/in3", "",
        sc(85, "Strong", "UK", "Graduate", "Finance", 1, 0, "35:1,30:2,20:4"))
    job("indeed", "in4", "Senior Risk Manager", "Big Bank", "London", "£90,000", "Ten years of risk experience required.",
        d(-20), d(20), d(-20), d(-1), "https://example.com/jobs/in4", "",
        sc(20, "No", "UK", "senior", "Finance", years=10))
    job("indeed", "in5", "Finance Intern", "Ledger & Co", "Leeds", "£22,000", "Summer internship.",
        d(-30), d(-14), d(-30), d(-14), "https://example.com/jobs/in5", "", sc(75, "Strong", "UK", "Internship", "Finance"))
    job("indeed", "in6", "Trainee Accountant", "Ledger & Co", "Leeds", "", "Train with us.", "", "", None, None,
        "https://example.com/jobs/in6", "")
    job("indeed", "in7", "<script>alert(1)</script> Analyst", "A&B <b>Ltd</b>", "London", "£1 <i>million</i>",
        "<img src=x onerror=alert(1)>Hello <script>evil()</script> world &amp; more", "", "", None, None,
        "javascript:alert(1)", "https://example.com/apply/in7")
    job("indeed", "in8", "Graduate Economist", "Treasury Watch", "London", "£34,000", "Economics graduates wanted.",
        d(-25), d(30), d(-25), d(-3), "https://example.com/jobs/in8", "",
        sc(80, "Strong", "UK", "Graduate", "Finance"), ("closed", "advert removed from the site"))
    job("indeed", "in9", "Grad Trader", "NYC Capital", "New York", "$120,000", "Trading desk.", d(-10), d(15),
        d(-26), d(-1), "https://example.com/jobs/in9", "", sc(90, "Strong", "Not UK", "Graduate", "Finance"))
    job("indeed", "in10", "Policy Analyst", "Think Tank X", "", "", "Analyse policy.", d(-5), "", d(-2), d(-1),
        "https://example.com/jobs/in10", "", sc(71, "Strong", "Unclear", "early (site tag)", "Politics"))
    # --- linkedin (12 columns, colon job id)
    job("linkedin", "li1", "Junior Finance Analyst", "Acme Bank", "London", "Competitive", "Junior role in finance.",
        d(-2), d(10), None, None, "https://example.com/jobs/li1", "", sc(60, "Possible", "UK", "Junior", "Finance"))
    job("linkedin", "greenhouse:acme:4940752101", "Graduate Programme", "Acme Bank", "London", "£32,000",
        "Two-year rotational programme.", d(-4), d(3), None, None, "https://example.com/jobs/li2", "https://example.com/apply/li2",
        sc(78, "Strong", "UK", "Graduate", "Finance", reasons="35:1,30:2,-5:3"), ("open", "seen in the latest run"))
    # --- adzuna (key adzuna, label Adzuna)
    job("adzuna", "az1", "Policy Intern", "Policy Lab", "Edinburgh", "Unpaid", "Internship in policy.", d(-6), "", None, None,
        "https://example.com/jobs/az1", "", sc(40, "Weak", "UK", "Internship", "Politics"), ("open", "seen in the latest run"))
    # --- eFinancialCareers (label differs from key)
    job("efinancialcareers", "ef1", "Graduate Quant", "Global Quants", "New York, London, Singapore", "Competitive",
        "Quant graduate.", d(-1), "", d(0) + " 07:00:00", d(0) + " 07:00:00", "https://example.com/jobs/ef1", "",
        sc(77, "Strong", "Not UK", "Graduate", "Finance"))
    job("efinancialcareers", "ef2", "Risk Analyst", "Global Quants", "London", U, "Risk analysis.", d(-30), "", d(-30), d(-1),
        "https://example.com/jobs/ef2", "")
    # --- findajob (job_order holds fa1 and fa2 only)
    job("findajob", "fa1", "Graduate Civil Servant", "Civil Service", "Manchester", "£28,000", "Fast stream style role.",
        d(-20), "", d(-20), d(-1), "https://example.com/jobs/fa1", "", sc(74, "Strong", "UK", "Graduate", "Politics"))
    job("findajob", "fa2", "Policy Assistant", "Civil Service", "London", "£26,000", "Assist policy teams.", d(-18), d(6),
        d(-18), d(-1), "https://example.com/jobs/fa2", "", sc(55, "Possible", "UK", "early (site tag)", "Politics"))
    job("findajob", "fa3", "Admin Trainee", "Civil Service", "Cardiff", "£22,000", "Admin trainee.", d(-18), "", d(-18), d(-8),
        "https://example.com/jobs/fa3", "", sc(73, "Strong", "UK", "Trainee", "Politics"))
    # --- policy_orgs (job_order exists but is empty -> rule does not apply)
    job("policy_orgs", "po1", "Research Assistant", "Policy Lab", "London", "£27,000", "Research support.", d(-9), d(4),
        d(-1) + " 12:00:00", d(-1) + " 12:00:00", "https://example.com/jobs/po1", "", sc(52, "Possible", "UK", "Junior", "Politics"))
    # --- eurobrussels (12 columns, colon id)
    job("eurobrussels", "eb:2026:77", "EU Policy Trainee", "Euro Think", "Brussels", "€1,500", "Traineeship.", d(-3), "", None, None,
        "https://example.com/jobs/eb1", "", sc(65, "Possible", "Unclear", "Trainee", "Politics"))
    return J


# ---------------------------------------------------------------------------------------------
WORDS = ("analyst research policy finance graduate programme team client market risk audit tax economics data "
         "reporting stakeholder legislation parliament committee briefing portfolio equity fund compliance "
         "regulatory banking insurance consulting public sector committee advice evidence write present excel").split()
TITLES_A = ["Graduate", "Junior", "Trainee", "Assistant", "Associate", "Senior", "Lead", "Intern", "Entry Level"]
TITLES_B = ["Analyst", "Researcher", "Accountant", "Policy Adviser", "Auditor", "Economist", "Officer", "Consultant",
            "Engineer", "Manager", "Administrator", "Underwriter"]
LOCS = ["London", "Manchester", "Leeds", "Edinburgh", "Birmingham", "Bristol", "Cardiff", "Brussels", "New York",
        "Remote", "London, Manchester", "Frankfurt, London, Paris", "Glasgow"]
SECTORS = ["Finance", "Politics", "Public policy", "Technology", "Law", "Other"]
LEVELS = ["Graduate", "Internship", "Trainee", "early (site tag)", "mid", "senior-ish", "senior", ""]
UKS = ["UK", "UK", "UK", "Not UK", "Unclear"]
SOURCE_WEIGHTS = [("indeed", 30), ("efinancialcareers", 28), ("linkedin", 12), ("adzuna", 8), ("findajob", 10),
                  ("policy_orgs", 4), ("eurobrussels", 8)]


def filler(srckey, n, T, rnd, label, ncols):
    """Yield n random job rows for one source. Each row: dict like scripted()."""
    companies = ["%s %s" % (a, b) for a in ("Northern", "Capital", "Civic", "Union", "Harbour", "Summit", "Meridian", "Crown")
                 for b in ("Bank", "Partners", "Institute", "Council", "Group", "Trust", "Advisory", "Research", "Fund")]
    for i in range(n):
        title = "%s %s" % (rnd.choice(TITLES_A), rnd.choice(TITLES_B))
        company = rnd.choice(companies)
        desc = " ".join(rnd.choice(WORDS) for _ in range(rnd.randint(120, 220)))
        posted = (T - dt.timedelta(days=rnd.randint(0, 120))).isoformat()
        closing = (T + dt.timedelta(days=rnd.randint(-20, 60))).isoformat() if rnd.random() < 0.6 else "_unknown_"
        fs = (T - dt.timedelta(days=rnd.randint(0, 200))).isoformat() + " 09:00:00" if ncols == 14 and rnd.random() < 0.9 else None
        s = None
        if rnd.random() < 0.9:
            r = rnd.random()
            score = rnd.randint(70, 99) if r < 0.015 else rnd.randint(50, 69) if r < 0.09 else rnd.randint(30, 49) if r < 0.3 else rnd.randint(0, 29)
            band = "Strong" if score >= 70 else "Possible" if score >= 50 else "Weak" if score >= 30 else "No"
            dup = 1 if rnd.random() < 0.04 else 0
            s = dict(score=score, band=band, uk=rnd.choice(UKS), level=rnd.choice(LEVELS), sector=rnd.choice(SECTORS), dup=dup,
                     dupc=0 if dup else (rnd.randint(1, 3) if rnd.random() < 0.05 else 0), reasons="%d:1,%d:2" % (rnd.randint(5, 40), rnd.randint(5, 30)),
                     conf="medium", field="finance", years=rnd.randint(0, 5))
        lc = None
        r = rnd.random()
        if r < 0.3:
            lc = (rnd.choices(["unknown", "stale", "open", "closed"], [40, 35, 20, 5])[0], "filler")
        yield dict(src=srckey, id="fill-%s-%d" % (srckey, i), title=title, company=company, location=rnd.choice(LOCS),
                   salary=rnd.choice(["Competitive", "£25,000", "£30,000 - £35,000", "", "_unknown_"]), desc=desc,
                   posted=posted, closing=closing, fs=fs, ls=fs, url="https://example.com/%s/%d" % (srckey, i), apply="",
                   sc=s, lc=lc)


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


FEATURE_SERVER = '''import html, json, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
PORT = int(os.environ.get("FEATURE_PORT", "%(port)d"))
KEY = "%(key)s"
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/health":
            body, ctype = json.dumps({"ok": True, "key": KEY}), "application/json"
        elif u.path == "/api/summary":
            body, ctype = json.dumps({"cards": [{"title": "Scheme deadlines", "value": "3", "detail": "graduate schemes close this month", "path": "/"}]}), "application/json"
        else:
            q = {k: v[0] for k, v in parse_qs(u.query).items()}
            body = "<!doctype html><meta charset=utf-8><h1>Example feature</h1><p>%%s %%s</p>" %% (html.escape(u.path), html.escape(json.dumps(q)))
            ctype = "text/html"
        b = body.encode()
        self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
'''

SLOW_SERVER = '''import os, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
PORT = int(os.environ.get("FEATURE_PORT", "%(port)d"))
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        time.sleep(30)
ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
'''


def build(dest, jobs=0, today=None, ports=(8620, 8621, 8622, 8623), seed=7, progress=None):
    T = dt.date.fromisoformat(today) if today else dt.date.today()
    dest = Path(dest).resolve()
    S = dest / "site-scraping-scripts"
    S.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(seed)
    # sources.py
    entries = ""
    for key, label, folder, ncols, order in FAKE_SOURCES:
        if key in IN_SOURCES_PY:
            entries += '    %r: {"label": %r, "icon": "", "dir": os.path.join(HERE, %r), "script": "%s.py", "db": "%s.sqlite", ' \
                       '"csv": "%s.csv", "status": "ok"},\n' % (key, label, folder, key, key, key)
    write(S / "sources.py", SOURCES_PY % entries)

    jobs_by_src = {}
    for j in scripted(T):
        jobs_by_src.setdefault(j["src"], []).append(j)
    # random extras
    counts = {}
    if jobs:
        tot = sum(w for _, w in SOURCE_WEIGHTS)
        left = jobs
        for i, (k, w) in enumerate(SOURCE_WEIGHTS):
            counts[k] = left if i == len(SOURCE_WEIGHTS) - 1 else int(jobs * w / tot)
            left -= counts[k]

    scores, lifecycle = [], []
    order_ids = {"findajob": ["fa1", "fa2"]}
    for key, label, folder, ncols, order in FAKE_SOURCES:
        p = S / folder / ("%s.sqlite" % key)
        p.parent.mkdir(parents=True, exist_ok=True)
        if p.exists():
            p.unlink()
        con = sqlite3.connect(str(p))
        con.execute("CREATE TABLE jobs (%s, PRIMARY KEY (source, job_id))" % (COLS14 if ncols == 14 else COLS12))
        if order:
            con.execute("CREATE TABLE job_order (job_id TEXT PRIMARY KEY, pos INTEGER NOT NULL)")
            for pos, jid in enumerate(order_ids.get(key, []) if order == "full" else []):
                con.execute("INSERT INTO job_order VALUES(?,?)", (jid, pos))

        def rows():
            yield from jobs_by_src.get(key, [])
            if counts.get(key):
                yield from filler(key, counts[key], T, rnd, label, ncols)

        batch, n = [], 0
        ph = ",".join("?" * ncols)
        for j in rows():
            raw = json.dumps(dict(id=j["id"], title=j["title"], company=j["company"], blob="x" * 400))
            vals = [j["id"], label, j["title"], j["company"], j["location"], j["salary"], j["desc"], j["posted"], j["closing"],
                    j["url"], j["apply"], raw]
            if ncols == 14:
                vals += [j["fs"], j["ls"]]
            batch.append(vals)
            if j["sc"]:
                s = j["sc"]
                scores.append((key, j["id"], j["title"], j["company"], j["location"], j["url"], s["score"], s["band"], s["conf"],
                               s["reasons"], s["uk"], s["sector"], s["level"], s["field"], s["years"], s["dup"], s["dupc"]))
            if j["lc"]:
                lifecycle.append((label, j["id"], j["fs"], j["ls"], j["closing"], j["lc"][0], j["lc"][1], 0,
                                  (T - dt.timedelta(days=2)).isoformat() if j["lc"][0] == "closed" else None))
            n += 1
            if len(batch) >= 5000:
                con.executemany("INSERT INTO jobs VALUES (%s)" % ph, batch)
                batch = []
                if progress:
                    progress(key, n)
        if batch:
            con.executemany("INSERT INTO jobs VALUES (%s)" % ph, batch)
        con.commit()
        con.close()

    # trap rows: wrong key/label usage must NOT join
    scores.append(("Indeed", "in6", "x", "x", "x", "x", 99, "Strong", "high", "", "UK", "Finance", "Graduate", "", 0, 0, 0))
    lifecycle.append(("indeed", "in4", None, None, None, "closed", "wrong site key", 0, None))

    # relevance/scores.sqlite
    rel = S / "relevance"
    rel.mkdir(parents=True, exist_ok=True)
    sp = rel / "scores.sqlite"
    if sp.exists():
        sp.unlink()
    con = sqlite3.connect(str(sp))
    con.executescript("""
    CREATE TABLE scores(site TEXT, job_id TEXT, title TEXT, company TEXT, location TEXT, job_url TEXT,
      score INTEGER, band TEXT, confidence TEXT, reasons TEXT, uk TEXT, sector TEXT, level TEXT, field TEXT,
      years INTEGER, dup INTEGER, dup_count INTEGER, PRIMARY KEY(site, job_id)) WITHOUT ROWID;
    CREATE TABLE reason_text(id INTEGER PRIMARY KEY, text TEXT);
    CREATE TABLE sites(site TEXT PRIMARY KEY, label TEXT);
    CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);""")
    con.executemany("INSERT OR REPLACE INTO scores VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", scores)
    con.executemany("INSERT INTO reason_text VALUES(?,?)", list(REASONS.items()))
    con.executemany("INSERT INTO sites VALUES(?,?)", [(k, l) for k, l, *_ in FAKE_SOURCES])
    con.execute("INSERT INTO meta VALUES('scored_at', ?)", ((T - dt.timedelta(days=1)).isoformat() + " 03:00",))
    con.commit()
    con.close()
    write(rel / "score.py", 'import time\nfor i in range(3):\n    print("scoring batch", i + 1)\n    time.sleep(0.3)\nprint("done")\n')
    write(rel / "view.py", "print('fake viewer')\n")

    # lifecycle.sqlite
    lp = S / "lifecycle.sqlite"
    if lp.exists():
        lp.unlink()
    con = sqlite3.connect(str(lp))
    con.execute("CREATE TABLE status(site TEXT, job_id TEXT, first_seen TEXT, last_seen TEXT, closing_date TEXT, "
                "status TEXT, reason TEXT, runs_missed INTEGER, closed_on TEXT, PRIMARY KEY(site, job_id)) WITHOUT ROWID")
    con.executemany("INSERT OR REPLACE INTO status VALUES(?,?,?,?,?,?,?,?,?)", lifecycle)
    con.commit()
    con.close()
    write(S / "lifecycle.py", 'import sys, time\nprint("lifecycle", sys.argv[1:])\ntime.sleep(0.3)\nprint("ok")\n')

    # shortlist.sqlite
    sl = S / "shortlist.sqlite"
    if sl.exists():
        sl.unlink()
    con = sqlite3.connect(str(sl))
    con.execute("CREATE TABLE IF NOT EXISTS shortlist(site TEXT NOT NULL, job_id TEXT NOT NULL, title TEXT, company TEXT, "
                "location TEXT, salary TEXT, closing_date TEXT, job_url TEXT, sector TEXT, saved_at TEXT, note TEXT DEFAULT '', "
                "PRIMARY KEY(site, job_id))")
    con.executemany("INSERT INTO shortlist VALUES(?,?,?,?,?,?,?,?,?,?,?)", [
        ("LinkedIn", "greenhouse:acme:4940752101", "Old title", "Acme Bank", "London", "£32,000", (T + dt.timedelta(days=3)).isoformat(),
         "https://example.com/jobs/li2", "Finance", "2026-06-10 09:00", "call recruiter"),
        ("Indeed", "in1", "Old title", "Acme Bank", "London", "£30,000", (T + dt.timedelta(days=5)).isoformat(),
         "https://example.com/jobs/in1", "Finance", "2026-06-11 18:30", ""),
        ("Find a Job", "fa2", "Policy Assistant", "Civil Service", "London", "£26,000", (T + dt.timedelta(days=6)).isoformat(),
         "https://example.com/jobs/fa2", "Politics", "2026-06-12 08:15", "")])
    con.commit()
    con.close()

    # apply/desk.sqlite (+ decoys that must never be read)
    ap = S / "apply"
    ap.mkdir(parents=True, exist_ok=True)
    dp = ap / "desk.sqlite"
    if dp.exists():
        dp.unlink()
    con = sqlite3.connect(str(dp))
    con.execute("CREATE TABLE track(key TEXT PRIMARY KEY, status TEXT, applied_at TEXT, updated_at TEXT, notes TEXT)")
    con.execute("CREATE TABLE events(at TEXT, key TEXT, what TEXT)")
    con.execute("INSERT INTO track VALUES('indeed:in1','applied','2026-06-12T10:00:00','2026-06-12T10:00:00','sent CV v3')")
    con.execute("INSERT INTO track VALUES('linkedin:greenhouse:acme:4940752101','to do',NULL,'2026-06-13T09:00:00','')")
    con.execute("INSERT INTO events VALUES('2026-06-12T10:00:00','indeed:in1','status applied')")
    con.commit()
    con.close()
    write(ap / "desk.py", "print('fake desk')\n")
    write(ap / "applicant.json", '{"secret": "never read this"}')
    write(ap / "me" / "cv.txt", "private")

    # user_data ratings (two files)
    ud = dest / "user_data"
    ud.mkdir(parents=True, exist_ok=True)
    for name, rows in (("ratings_a.sqlite", [("Indeed|in2", "love"), ("Adzuna|az1", "no"),
                                              ("LinkedIn|greenhouse:acme:4940752101", "okay")]),
                       ("ratings_b.sqlite", [("Indeed|in10", "no")])):
        rp = ud / name
        if rp.exists():
            rp.unlink()
        con = sqlite3.connect(str(rp))
        con.execute("CREATE TABLE ratings (id TEXT PRIMARY KEY, label TEXT NOT NULL, rated_at TEXT NOT NULL)")
        con.executemany("INSERT INTO ratings VALUES(?,?,'2026-06-10T12:00:00')", rows)
        con.commit()
        con.close()

    # plug-ins
    fp = list(ports) + [8630, 8631, 8632]
    write(S / "radar" / "feature.json", json.dumps(
        {"key": "radar", "label": "Graduate Scheme Radar", "port": fp[0], "start": "server.py", "order": 30,
         "job_action": {"label": "Check scheme dates", "path": "/job"}, "company_action": {"label": "Employer dossier", "path": "/company"}}))
    write(S / "radar" / "server.py", FEATURE_SERVER % dict(port=fp[0], key="radar"))
    write(S / "crashy" / "feature.json", json.dumps(
        {"key": "crashy", "label": "Crashy (broken on purpose)", "port": fp[1], "start": "server.py", "order": 40,
         "job_action": {"label": "Crash me", "path": "/job"}}))
    write(S / "crashy" / "server.py", "raise RuntimeError('boom - this plug-in is broken on purpose')\n")
    write(S / "slowpoke" / "feature.json", json.dumps(
        {"key": "slowpoke", "label": "Slowpoke (never answers)", "port": fp[2], "start": "server.py", "order": 50}))
    write(S / "slowpoke" / "server.py", SLOW_SERVER % dict(port=fp[2]))
    write(S / "badjson" / "feature.json", "{this is not json")
    write(S / "badstart" / "feature.json", json.dumps({"key": "badstart", "label": "No start file", "port": fp[3], "start": "nothing.py"}))
    return S


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dest")
    ap.add_argument("--jobs", type=int, default=0, help="extra random jobs (default 0)")
    ap.add_argument("--today", help="pin 'today' for the dates, YYYY-MM-DD")
    a = ap.parse_args(argv)
    S = build(a.dest, a.jobs, a.today)
    print("Fake project built in", S)
    print("Try it:  python server.py --root %s" % a.dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
