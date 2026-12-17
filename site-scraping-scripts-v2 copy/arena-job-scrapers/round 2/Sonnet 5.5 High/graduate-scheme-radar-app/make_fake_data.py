"""Build a FAKE project to try the radar on.

    python make_fake_data.py DEST
    python server.py --root DEST --today 2026-12-01

Creates DEST/site-scraping-scripts/ with a sources.py and small databases that use the exact
tables from the brief, including awkward cases: unknown values, missing first_seen/last_seen
columns, colon job IDs, a missing database, markup in text, a repeat advert, and a site
whose shortlist/score names use the label instead of the key.

The adverts below are made up.  The selftest depends on exactly these rows.
"""
import os
import sqlite3
import sys
from pathlib import Path

JOBS_NEW = ("CREATE TABLE jobs (job_id TEXT NOT NULL, source TEXT NOT NULL, title TEXT, company TEXT, location TEXT, "
            "salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT, job_url TEXT, apply_url TEXT, "
            "raw_record TEXT NOT NULL, first_seen TEXT, last_seen TEXT, PRIMARY KEY (source, job_id))")
JOBS_OLD = ("CREATE TABLE jobs (job_id TEXT NOT NULL, source TEXT NOT NULL, title TEXT, company TEXT, location TEXT, "
            "salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT, job_url TEXT, apply_url TEXT, "
            "raw_record TEXT NOT NULL, PRIMARY KEY (source, job_id))")
JOB_ORDER = "CREATE TABLE job_order (job_id TEXT PRIMARY KEY, pos INTEGER NOT NULL)"


def R(job_id, title, company, location="London", salary="Competitive", description="", posted="", closing="",
      url="", apply="", fs=None, ls=None):
    return (job_id, title, company, location, salary, description, posted, closing, url, apply, fs, ls)


INDEED = [
    R("in-001", "Graduate Audit Associate", "Deloitte LLP", posted="2026-11-10", closing="2026-12-20",
      description="Join our graduate audit scheme.", url="https://example.com/indeed/in-001",
      apply="https://example.com/apply/in-001", fs="2026-11-23", ls="2026-11-30"),
    R("in-002", "Senior Tax Manager", "Deloitte", salary="GBP 90,000", posted="2026-11-12", closing="_unknown_",
      url="https://example.com/indeed/in-002"),
    R("in-003", "Graduate Analyst", "Bank of America", posted="2026-11-12", url="https://example.com/indeed/in-003"),
    R("in-004", "Trainee Economist", "Bank of England", salary="_unknown_", posted="2026-11-20", closing="",
      url="https://example.com/indeed/in-004", fs="2026-11-24"),
    R("in-005", "Graduate Programme 2027", "Deloitte Digital", location="Manchester", posted="2026-11-14"),
    R("in-006", "Graduate Scheme", "Deloitte UK", location="Leeds", posted="2026-09-01", closing="2026-10-15",
      url="https://example.com/indeed/in-006"),
    R("in-007", "Graduate <script>alert(1)</script> Analyst", "KPMG LLP", posted="2026-11-15",
      description="<img src=x onerror=alert(1)> markup in an advert", url="javascript:alert(1)",
      apply="https://example.com/apply/in-007"),
    R("greenhouse:aviva:4940752101", "Graduate Programme", "Aviva plc", location="Norwich", posted="2026-11-25",
      closing="2027-01-15", url="https://example.com/indeed/gh-4940752101"),
    R("in-009", "Analyst", "Aviva", location="Norwich", posted="2026-11-26", url="https://example.com/indeed/in-009"),
    R("in-010", "Graduate Trainee", "_unknown_", posted="2026-11-26"),
    R("in-011", "Graduate Scheme", "Deloitte", location="Bristol", posted="2026-08-01", closing=""),
    R("in-012", "Programme Manager, Finance Transformation", "Deloitte", posted="2026-11-01"),
    R("in-013", "Pension Scheme Administrator", "Aviva", location="Norwich", posted="2026-11-01"),
]
LINKEDIN = [
    R("in-001", "Graduate Associate", "Deloitte", posted="2026-11-18", closing=None,
      url="https://example.com/linkedin/in-001"),
    R("li-001", "Graduate Scheme \u2013 Policy", "Institute for Fiscal Studies", posted="_unknown_", closing=None),
    R("li-002", "Graduate Analyst", "Ernst & Young LLP", posted="2026-11-21", url="https://example.com/linkedin/li-002"),
    R("li-003", "Honey Pot Graduate", "Honey Ltd", location="Leeds", posted="2026-11-21"),
]
ADZUNA = [
    R("az-001", "Graduate Policy Advisor", "Civil Service", posted="2026-11-27", closing="2026-12-31",
      url="https://example.com/adzuna/az-001"),
    R("az-002", "Policy Officer", "Civil Service Commission", posted="2026-11-27"),
]
POLICY_ORGS = [
    R("po-001", "Junior Research Assistant", "Resolution Foundation", posted="2026-11-26",
      url="https://example.com/policy/po-001", fs="2026-11-26"),
    R("po-002", "Head of Communications", "Resolution Foundation", posted="2026-11-26"),
]
EFC = [
    R("ef-001", "Graduate Trader", "Goldman Sachs", location="New York; London; Hong Kong; Singapore; Mumbai",
      posted="2026-11-20", fs="2026-11-23"),
]

SOURCES_PY = '''"""FAKE sources.py for testing Graduate Scheme Radar. Only imports os."""
import os

_HERE = os.path.dirname(os.path.abspath(__file__))


def _s(label, icon, folder, db):
    return {"label": label, "icon": icon, "dir": os.path.join(_HERE, folder), "script": folder + ".py",
            "db": db, "csv": folder + ".csv", "status": "ready"}


SOURCES = {
    "indeed": _s("Indeed", "I", "indeed", "indeed.sqlite"),
    "linkedin": _s("LinkedIn", "L", "linkedin", "linkedin.sqlite"),
    "gradcracker": _s("Gradcracker", "G", "gradcracker", "gradcracker.sqlite"),
    "adzuna": _s("Adzuna", "A", "adzuna", "adzuna.sqlite"),
    "policy_orgs": _s("Policy organisations", "P", "policy_orgs", "policy_orgs.sqlite"),
    "efinancialcareers": _s("eFinancialCareers", "E", "efinancialcareers", "efinancialcareers.sqlite"),
}


def db_path(key):
    s = SOURCES[key]
    return os.path.join(s["dir"], s["db"])
'''


def _make_jobs_db(path, rows, source, with_seen, job_order=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    con = sqlite3.connect(str(path))
    con.execute(JOBS_NEW if with_seen else JOBS_OLD)
    for r in rows:
        if with_seen:
            con.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (r[0], source, r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], "{}", r[10], r[11]))
        else:
            con.execute("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                        (r[0], source, r[1], r[2], r[3], r[4], r[5], r[6], r[7], r[8], r[9], "{}"))
    if job_order is not None:
        con.execute(JOB_ORDER)
        for i, jid in enumerate(job_order):
            con.execute("INSERT INTO job_order VALUES(?,?)", (jid, i))
    con.commit()
    con.close()


def build(dest):
    dest = Path(dest)
    sc = dest / "site-scraping-scripts"
    sc.mkdir(parents=True, exist_ok=True)
    (sc / "sources.py").write_text(SOURCES_PY, encoding="utf-8")
    (dest / "FAKE_PROJECT.txt").write_text("Fake data made by make_fake_data.py. Safe to delete.\n", encoding="utf-8")

    _make_jobs_db(sc / "indeed" / "indeed.sqlite", INDEED, "indeed", True,
                  job_order=[r[0] for r in INDEED if r[0] != "in-011"])
    _make_jobs_db(sc / "linkedin" / "linkedin.sqlite", LINKEDIN, "linkedin", False)          # no first_seen/last_seen
    _make_jobs_db(sc / "adzuna" / "adzuna.sqlite", ADZUNA, "adzuna", False)
    _make_jobs_db(sc / "policy_orgs" / "policy_orgs.sqlite", POLICY_ORGS, "policy_orgs", True, job_order=[])  # empty job_order
    _make_jobs_db(sc / "efinancialcareers" / "efinancialcareers.sqlite", EFC, "efinancialcareers", True)
    # gradcracker is listed in sources.py but has NO database file: "not found" is normal.

    # Scores (site = source KEY)
    p = sc / "relevance" / "scores.sqlite"
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        p.unlink()
    con = sqlite3.connect(str(p))
    con.executescript("""
CREATE TABLE scores(site TEXT, job_id TEXT, title TEXT, company TEXT, location TEXT, job_url TEXT,
  score INTEGER, band TEXT, confidence TEXT, reasons TEXT, uk TEXT, sector TEXT, level TEXT, field TEXT,
  years INTEGER, dup INTEGER, dup_count INTEGER, PRIMARY KEY(site, job_id)) WITHOUT ROWID;
CREATE TABLE reason_text(id INTEGER PRIMARY KEY, text TEXT);
CREATE TABLE sites(site TEXT PRIMARY KEY, label TEXT);
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);""")
    rows = [
        ("indeed", "in-001", "Graduate Audit Associate", "Deloitte LLP", "London", "", 82, "Strong", "high", "35:1,30:2,17:3", "UK", "finance", "Graduate", "audit", 0, 0, 2),
        ("indeed", "in-002", "Senior Tax Manager", "Deloitte", "London", "", 10, "No", "high", "-10:4", "UK", "finance", "senior", "tax", 8, 0, 0),
        ("indeed", "in-004", "Trainee Economist", "Bank of England", "London", "", 63, "Possible", "medium", "35:1", "UK", "finance", "Trainee", "economics", 0, 0, 0),
        ("indeed", "in-007", "Graduate Analyst", "KPMG LLP", "London", "", 58, "Possible", "medium", "35:1", "UK", "finance", "Graduate", "audit", 0, 1, 0),
        ("indeed", "in-009", "Analyst", "Aviva", "Norwich", "", 55, "Possible", "low", "35:2", "UK", "finance", "Graduate", "analysis", 0, 0, 0),
        ("linkedin", "li-002", "Graduate Analyst", "Ernst & Young LLP", "London", "", 66, "Possible", "medium", "35:1", "Unclear", "finance", "Graduate", "audit", 0, 0, 0),
        ("adzuna", "az-001", "Graduate Policy Advisor", "Civil Service", "London", "", 71, "Strong", "high", "35:1,36:2", "UK", "policy", "Graduate", "policy", 0, 0, 0),
    ]
    con.executemany("INSERT INTO scores VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    con.executemany("INSERT INTO reason_text VALUES(?,?)", [
        (1, "'graduat*' in title (Graduate)"), (2, "employer is on a graduate-recruiter list"),
        (3, "salary looks entry-level"), (4, "'senior' in title"), (36, "government employer")])
    con.executemany("INSERT INTO sites VALUES(?,?)", [("indeed", "Indeed"), ("linkedin", "LinkedIn"),
                                                       ("adzuna", "Adzuna"), ("policy_orgs", "Policy organisations")])
    con.execute("INSERT INTO meta VALUES('scored_at','2026-11-29 04:10')")
    con.commit()
    con.close()

    # Shortlist (site = LABEL, not key)
    p = sc / "shortlist.sqlite"
    if p.exists():
        p.unlink()
    con = sqlite3.connect(str(p))
    con.execute("CREATE TABLE IF NOT EXISTS shortlist(site TEXT NOT NULL, job_id TEXT NOT NULL, title TEXT, company TEXT, "
                "location TEXT, salary TEXT, closing_date TEXT, job_url TEXT, sector TEXT, saved_at TEXT, "
                "note TEXT DEFAULT '', PRIMARY KEY(site, job_id))")
    con.execute("INSERT INTO shortlist VALUES('Adzuna','az-001','Graduate Policy Advisor','Civil Service','London','',"
                "'2026-12-31','https://example.com/adzuna/az-001','policy','2026-11-28T09:00:00','good one')")
    con.execute("INSERT INTO shortlist VALUES('Indeed','in-001','Graduate Audit Associate','Deloitte LLP','London','',"
                "'2026-12-20','https://example.com/indeed/in-001','finance','2026-11-24T09:00:00','')")
    con.commit()
    con.close()

    # Application desk (key = "<source KEY>:<job_id>", job ids can contain colons)
    p = sc / "apply" / "desk.sqlite"
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        p.unlink()
    con = sqlite3.connect(str(p))
    con.executescript("CREATE TABLE track(key TEXT PRIMARY KEY, status TEXT, applied_at TEXT, updated_at TEXT, notes TEXT);"
                      "CREATE TABLE events(at TEXT, key TEXT, what TEXT);")
    con.execute("INSERT INTO track VALUES('indeed:in-001','applied','2026-11-24T10:00:00','2026-11-24T10:00:00','Submitted online')")
    con.execute("INSERT INTO track VALUES('indeed:greenhouse:aviva:4940752101','to do',NULL,'2026-11-26T09:00:00','')")
    con.execute("INSERT INTO track VALUES('adzuna:az-001','',NULL,'2026-11-27T09:00:00','')")
    con.execute("INSERT INTO events VALUES('2026-11-24T10:00:00','indeed:in-001','applied')")
    con.commit()
    con.close()
    return dest


def main():
    if len(sys.argv) != 2:
        print("Usage: python make_fake_data.py DEST")
        return 2
    d = build(sys.argv[1])
    print("Fake project written to %s" % (d / "site-scraping-scripts"))
    print("Try:  python server.py --root %s --today 2026-12-01" % d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
