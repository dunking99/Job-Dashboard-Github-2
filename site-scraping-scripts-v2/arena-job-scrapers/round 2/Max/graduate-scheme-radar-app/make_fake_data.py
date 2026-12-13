#!/usr/bin/env python3
"""make_fake_data.py DEST

Builds a fake project so Graduate Scheme Radar can be tested without touching
real data:

    DEST/site-scraping-scripts/
        sources.py                     SOURCES dict + db_path()
        .radar-fake                    marker: "this is a fake project"
        indeed/indeed.sqlite           full columns, job_order, markup, NULLs
        linkedin/linkedin.sqlite       OLDER table: no first_seen/last_seen
        gradcracker/gradcracker.sqlite
        findajob/findajob.sqlite
        policy_orgs/policy_orgs.sqlite
        intl_orgs/intl_orgs.sqlite
        eurobrussels/eurobrussels.sqlite
        public_extra/public_extra.sqlite
        efinancial/efinancial.sqlite   a source NOT in radar's own list
        (jooble/ is deliberately absent -> "not found")
        relevance/scores.sqlite        scores / reason_text / sites / meta
        shortlist.sqlite               site = LABEL
        apply/desk.sqlite              key = KEY:job_id

Awkward cases included on purpose: '_unknown_' and empty company names, a NULL
title, colon-bearing job ids, HTML markup in text, a job whose closing date has
passed, a job missing from job_order (therefore closed), a duplicate-flagged
score, and a job with no score at all.
"""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

MARKER = ".radar-fake"

JOBS_HEAD = (
    "job_id TEXT NOT NULL, source TEXT NOT NULL, title TEXT, company TEXT, "
    "location TEXT, salary TEXT, description TEXT, posted_date TEXT, "
    "closing_date TEXT, job_url TEXT, apply_url TEXT, raw_record TEXT NOT NULL")
TRACKING = ", first_seen TEXT, last_seen TEXT"

SOURCE_ROWS = [
    # key, label, folder, db file, script, in radar's EXTRA list?
    ("indeed",       "Indeed",               "indeed",       "indeed.sqlite"),
    ("linkedin",     "LinkedIn",             "linkedin",     "linkedin.sqlite"),
    ("gradcracker",  "Gradcracker",          "gradcracker",  "gradcracker.sqlite"),
    ("jooble_site",  "Jooble (website)",     "jooble",       "jooble_site.sqlite"),
    ("findajob",     "Find a Job",           "findajob",     "findajob.sqlite"),
    ("policy_orgs",  "Policy organisations", "policy_orgs",  "policy_orgs.sqlite"),
    ("intl_orgs",    "International bodies", "intl_orgs",    "intl_orgs.sqlite"),
    ("eurobrussels", "EuroBrussels",         "eurobrussels", "eurobrussels.sqlite"),
    ("public_extra", "Public bodies (extra)", "public_extra", "public_extra.sqlite"),
    # not in radar's own list: proves radar reads whatever sources.py declares
    ("efinancial",   "eFinancialCareers",    "efinancial",   "efinancial.sqlite"),
]


def _row(job_id, source, title, company, posted="", closing="",
         location="London", tracking=True, first_seen="__default__",
         last_seen="__default__", description=""):
    d = {
        "job_id": job_id, "source": source, "title": title, "company": company,
        "location": location, "salary": "Competitive",
        "description": description, "posted_date": posted,
        "closing_date": closing,
        "job_url": "https://example.com/jobs/" + str(job_id).replace(":", "-"),
        "apply_url": "",
        "raw_record": json.dumps({"id": job_id, "title": title,
                                  "company": company}, ensure_ascii=False),
    }
    if tracking:
        d["first_seen"] = (posted if first_seen == "__default__" else first_seen)
        d["last_seen"] = ("2026-11-23" if last_seen == "__default__" else last_seen)
    return d


def _jobs(path, rows, tracking=True, job_order=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    conn = sqlite3.connect(str(path))
    try:
        conn.execute("CREATE TABLE jobs (%s%s, PRIMARY KEY (source, job_id))" %
                     (JOBS_HEAD, TRACKING if tracking else ""))
        for r in rows:
            cols = list(r.keys())
            conn.execute(
                "INSERT INTO jobs (%s) VALUES (%s)" %
                (",".join('"%s"' % c for c in cols), ",".join("?" * len(cols))),
                [r[c] for c in cols])
        if job_order is not None:
            conn.execute("CREATE TABLE job_order (job_id TEXT PRIMARY KEY, "
                         "pos INTEGER NOT NULL)")
            for i, jid in enumerate(job_order):
                conn.execute("INSERT INTO job_order VALUES(?,?)", (jid, i))
        conn.commit()
    finally:
        conn.close()


def _write_sources(scripts: Path):
    lines = ["import os",
             "BASE = os.path.dirname(os.path.abspath(__file__))",
             "SOURCES = {"]
    for key, label, folder, db in SOURCE_ROWS:
        lines.append(
            '    "%s": {"label": "%s", "icon": "", '
            '"dir": os.path.join(BASE, "%s"), "script": "%s.py", '
            '"db": "%s", "csv": "%s.csv", "status": "ok"},'
            % (key, label, folder, key, db, key))
    lines.append("}")
    lines.append("")
    lines.append("def db_path(key):")
    lines.append("    m = SOURCES[key]")
    lines.append("    return os.path.join(m['dir'], m['db'])")
    (scripts / "sources.py").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _scores(scripts: Path):
    p = scripts / "relevance" / "scores.sqlite"
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        p.unlink()
    conn = sqlite3.connect(str(p))
    try:
        conn.execute(
            "CREATE TABLE scores(site TEXT, job_id TEXT, title TEXT, company TEXT, "
            "location TEXT, job_url TEXT, score INTEGER, band TEXT, "
            "confidence TEXT, reasons TEXT, uk TEXT, sector TEXT, level TEXT, "
            "field TEXT, years INTEGER, dup INTEGER, dup_count INTEGER, "
            "PRIMARY KEY(site, job_id)) WITHOUT ROWID")
        rows = [
            ("indeed", "1001", "Graduate Analyst - Risk", "Deloitte LLP", 72,
             "Strong", "high", "35:1,30:234,5:3", "UK", "finance", "Graduate",
             "finance", 0, 0, 1),
            ("indeed", "1002", "Senior Manager, Tax", "Deloitte", 12, "No",
             "high", "30:234", "UK", "finance", "senior", "tax", 10, 0, 0),
            ("indeed", "1006", "<b>Graduate</b> Analyst", "Bank of England", 61,
             "Possible", "medium", "35:1", "UK", "public policy", "Graduate",
             "economics", 0, 0, 0),
            ("indeed", "1008", "Graduate Analyst, London", "KPMG LLP", 65,
             "Possible", "medium", "30:234", "UK", "finance", "Graduate",
             "audit", 0, 1, 3),
            ("linkedin", "li:1", "Trainee Programme - Policy",
             "Institute for Government", 58, "Possible", "medium", "5:3", "UK",
             "public policy", "Graduate", "policy", 0, 0, 0),
            ("gradcracker", "gc:1", "Graduate Programme",
             "Lloyds Banking Group plc", 70, "Strong", "high", "35:1", "UK",
             "finance", "Graduate", "banking", 0, 0, 0),
            ("indeed", "1007", "Graduate Analyst", "Deloitte", None, None,
             None, "", "UK", "finance", "Graduate", "", 0, 0, 0),
        ]
        for (site, jid, title, company, score, band, conf, reasons, uk,
             sector, level, field, years, dup, dupc) in rows:
            cols = ["site", "job_id", "title", "company", "location", "job_url",
                    "score", "band", "confidence", "reasons", "uk", "sector",
                    "level", "field", "years", "dup", "dup_count"]
            conn.execute(
                "INSERT INTO scores(%s) VALUES(%s)" %
                (",".join(cols), ",".join(["?"] * len(cols))),
                (site, jid, title, company, "London",
                 "https://example.com/jobs/" + jid.replace(":", "-"),
                 score, band, conf, reasons, uk, sector, level, field, years,
                 dup, dupc))
        conn.execute("CREATE TABLE reason_text(id INTEGER PRIMARY KEY, text TEXT)")
        conn.execute("INSERT INTO reason_text VALUES(1, ?)",
                     ("'graduat*' in title (Graduate)",))
        conn.execute("INSERT INTO reason_text VALUES(234, ?)",
                     ("'scheme' in title",))
        conn.execute("INSERT INTO reason_text VALUES(3, ?)",
                     ("UK location",))
        conn.execute("CREATE TABLE sites(site TEXT PRIMARY KEY, label TEXT)")
        for k, lab in (("indeed", "Indeed"), ("linkedin", "LinkedIn"),
                       ("gradcracker", "Gradcracker"), ("findajob", "Find a Job"),
                       ("policy_orgs", "Policy organisations"),
                       ("intl_orgs", "International bodies"),
                       ("eurobrussels", "EuroBrussels"),
                       ("public_extra", "Public bodies (extra)"),
                       ("efinancial", "eFinancialCareers")):
            conn.execute("INSERT INTO sites VALUES(?,?)", (k, lab))
        conn.execute("CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT)")
        conn.execute("INSERT INTO meta VALUES('scored_at', '2026-11-24 03:12')")
        conn.commit()
    finally:
        conn.close()


def _shortlist(scripts: Path):
    p = scripts / "shortlist.sqlite"
    if p.exists():
        p.unlink()
    conn = sqlite3.connect(str(p))
    try:
        conn.execute(
            "CREATE TABLE shortlist(site TEXT NOT NULL, job_id TEXT NOT NULL, "
            "title TEXT, company TEXT, location TEXT, salary TEXT, "
            "closing_date TEXT, job_url TEXT, sector TEXT, saved_at TEXT, "
            "note TEXT DEFAULT '', PRIMARY KEY(site, job_id))")
        # site = LABEL on purpose
        cols = ["site", "job_id", "title", "company", "saved_at", "note"]
        conn.execute(
            "INSERT INTO shortlist(%s) VALUES(%s)" %
            (",".join(cols), ",".join(["?"] * len(cols))),
            ("Indeed", "1001", "Graduate Analyst - Risk", "Deloitte LLP",
             "2026-11-24T09:00:00", "Look at the scheme dates first"))
        conn.commit()
    finally:
        conn.close()


def _desk(scripts: Path):
    p = scripts / "apply" / "desk.sqlite"
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        p.unlink()
    conn = sqlite3.connect(str(p))
    try:
        conn.execute(
            "CREATE TABLE track(key TEXT PRIMARY KEY, status TEXT, "
            "applied_at TEXT, updated_at TEXT, notes TEXT)")
        conn.execute(
            "CREATE TABLE events(at TEXT, key TEXT, what TEXT)")
        # key = '<source KEY>:<job_id>' - note the colon-bearing job id
        conn.execute("INSERT INTO track VALUES('indeed:1007','applied',"
                     "'2026-06-02T10:15:00','2026-06-02T10:15:00','')")
        conn.execute("INSERT INTO track VALUES('indeed:1002','skip','',"
                     "'2026-06-03T08:00:00','')")
        conn.execute("INSERT INTO track VALUES("
                     "'indeed:greenhouse:acme:4940752101','to do','',"
                     "'2026-06-03T08:05:00','')")   # splits at FIRST colon
        conn.execute("INSERT INTO events VALUES("
                     "'2026-06-02T10:15:00','indeed:1007','applied')")
        conn.commit()
    finally:
        conn.close()


def build(dest):
    """Create the fake project under DEST. Returns a small summary dict."""
    root = Path(dest)
    scripts = root / "site-scraping-scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / MARKER).write_text(
        "Fake project created by make_fake_data.py - safe to delete.\n",
        encoding="utf-8")

    _write_sources(scripts)

    # --- Indeed: full modern schema, job_order present, markup, NULLs, colon id
    _jobs(
        scripts / "indeed" / "indeed.sqlite",
        [
            _row("1001", "indeed", "Graduate Analyst - Risk", "Deloitte LLP",
                 posted="2026-11-02"),
            _row("1002", "indeed", "Senior Manager, Tax", "Deloitte",
                 posted="2026-11-01"),
            _row("1003", "indeed", "Graduate Scheme", "Sage Academy",
                 posted="2026-11-03"),
            _row("1004", "indeed", "Graduate Programme", "Sage Group Limited",
                 posted="2026-11-04"),
            _row("1005", "indeed", "Placement Student", "_unknown_",
                 posted="2026-11-05"),
            _row("1006", "indeed", "<b>Graduate</b> Analyst &amp; Trainee",
                 "Bank of England", posted="2026-11-06",
                 description="<script>alert('x')</script> Policy analyst. "
                             "Salary &pound;32,000."),
            _row("1007", "indeed", "Graduate Analyst", "Deloitte",
                 posted="2019-05-01", closing="2020-06-30",
                 first_seen=None),          # NULL = stored before tracking
            _row("1008", "indeed", "Graduate Analyst, London", "KPMG LLP",
                 posted="2026-11-07"),
            _row("greenhouse:acme:4940752101", "indeed",
                 "Graduate Software Engineer", "Deloitte", posted="2026-11-08"),
        ],
        tracking=True,
        job_order=["1001", "1004", "1006", "1007",
                   "greenhouse:acme:4940752101"]),   # 1008 absent => closed
    )

    # --- LinkedIn: OLDER schema, no first_seen / last_seen columns at all
    _jobs(
        scripts / "linkedin" / "linkedin.sqlite",
        [
            _row("li:1", "linkedin", "Trainee Programme - Policy",
                 "Institute for Government", posted="2026-11-09"),
            _row("li:2", "linkedin", None, None, posted=""),   # NULLs everywhere
        ],
        tracking=False,
    )

    _jobs(scripts / "gradcracker" / "gradcracker.sqlite",
          [_row("gc:1", "gradcracker", "Graduate Programme",
                "Lloyds Banking Group plc", posted="2026-11-10"),
           _row("gc:2", "gradcracker", "Analyst - Commercial Banking",
                "Lloyds Banking Group", posted="2026-11-10")])

    # --- unwatched employers: must produce no matches
    _jobs(scripts / "findajob" / "findajob.sqlite",
          [_row("fj:1", "findajob", "Graduate Scheme, Policy",
                "Policy Exchange", posted="2026-11-11")])
    _jobs(scripts / "policy_orgs" / "policy_orgs.sqlite",
          [_row("p:1", "policy_orgs", "Research Assistant", "Policy Exchange",
                posted="2026-11-11")])
    _jobs(scripts / "intl_orgs" / "intl_orgs.sqlite",
          [_row("io:1", "intl_orgs", "Programme Officer", "_unknown_",
                posted="2026-11-12")])
    _jobs(scripts / "eurobrussels" / "eurobrussels.sqlite",
          [_row("eb:1", "eurobrussels", "Consultant", "Deloitte",
                posted="2026-11-12")])
    _jobs(scripts / "public_extra" / "public_extra.sqlite",
          [_row("pe:1", "public_extra", "Economist", "Bank of England",
                posted="2026-11-13")])
    _jobs(scripts / "efinancial" / "efinancial.sqlite",
          [_row("ef:1", "efinancial", "Senior Python Engineer", "Deloitte",
                posted="2026-11-13", location="New York")])

    # jooble/ is NOT created: radar must report "not found" for it.

    _scores(scripts)
    _shortlist(scripts)
    _desk(scripts)

    return {"scripts": str(scripts),
            "sources": len(SOURCE_ROWS),
            "missing": "jooble_site"}


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    if not argv:
        print(__doc__)
        return 2
    dest = Path(argv[0])
    summary = build(dest)
    print("Fake project written to %s" % dest)
    print("  sources declared : %d (jooble deliberately missing)" %
          summary["sources"])
    print("  marker           : %s" % (Path(summary["scripts"]) / MARKER))
    print("Try:  python server.py --selftest --root %s" % dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())
