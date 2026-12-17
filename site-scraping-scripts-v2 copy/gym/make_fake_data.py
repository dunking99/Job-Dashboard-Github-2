#!/usr/bin/env python3
"""Build a small fake project for testing the gym:   python make_fake_data.py DEST

Creates DEST/site-scraping-scripts/ with sources.py, several job databases (using the exact tables from the brief),
shortlist.sqlite, apply/desk.sqlite and ai/ai_client.py. It includes awkward cases on purpose: unknown values,
databases without first_seen/last_seen, colon job IDs, a declared-but-missing database, markup and a javascript: link.
Then run:   python server.py --selftest --root DEST
"""
import os
import shutil
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

SOURCES_PY = '''"""Fake sources.py for testing. Imports only os."""
import os
HERE = os.path.dirname(os.path.abspath(__file__))


def _s(key, label, icon):
    return {"label": label, "icon": icon, "dir": os.path.join(HERE, key), "script": key + ".py", "db": key + ".sqlite", "csv": key + ".csv", "status": "ok"}


SOURCES = {
    "indeed": _s("indeed", "Indeed", "I"),
    "adzuna": _s("adzuna", "Adzuna", "A"),
    "policy_orgs": _s("policy_orgs", "Policy organisations", "P"),
    "reed": _s("reed", "Reed", "R"),
}


def db_path(key):
    s = SOURCES[key]
    return os.path.join(s["dir"], s["db"])
'''

JOBS_SQL = """CREATE TABLE jobs (
  job_id TEXT NOT NULL, source TEXT NOT NULL, title TEXT, company TEXT, location TEXT,
  salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT,
  job_url TEXT, apply_url TEXT, raw_record TEXT NOT NULL{extra},
PRIMARY KEY (source, job_id))"""

ROW = ("job_id", "source", "title", "company", "location", "salary", "description", "posted_date", "closing_date", "job_url", "apply_url")

INDEED = [
    ("ind-001", "indeed", "Graduate Policy Analyst", "Westbridge Council", "London", "£28,000",
     "<p>Join our <b>policy</b> team. You will <script>alert('x')</script>write briefings for ministers and councillors, analyse data in Excel, and work with stakeholders across government. Strong written communication is essential. Graduate scheme with rotations.</p>",
     "2025-05-01", "2099-12-31", "https://example.org/jobs/1", "javascript:alert(1)"),
    ("ind-002", "indeed", "Junior Finance Analyst", "Northgate Bank", "Leeds", "Competitive",
     "Support financial modelling and forecasting for the risk team. Work under tight deadlines with accurate figures and attention to detail.",
     "2019-12-01", "2020-01-01", "https://example.org/jobs/2", "https://example.org/apply/2"),
    ("ind-003", "indeed", "Graduate Economist", "Treasury Partners", "_unknown_", "_unknown_", "", "_unknown_", "", "https://example.org/jobs/3", "_unknown_"),
    ("ind-004", "indeed", "Investment Banking Analyst", "Alder & Co <b>Capital</b>", "London", "£55,000",
     "Work on equity and bond transactions in fast-paced markets. Present to clients and manage multiple projects against deadlines.",
     "2025-06-01", "2099-06-30", "https://example.org/jobs/4", "https://example.org/apply/4"),
    ("ind-005", "indeed", None, "", None, None, None, None, None, "ftp://example.org/5", None),
]
ADZUNA = [
    ("greenhouse:acme:4940752101", "Adzuna", "Policy Research Assistant", "Acme Policy Institute", "Manchester", "£24,000 - £26,000",
     "Support our research team. You will analyse evidence, draft reports, and build relationships with stakeholders in the public sector and local government. Good teamwork and communication skills needed.",
     "2025-04-02", "2099-01-01", "https://example.org/acme/4940752101", "https://example.org/acme/apply"),
    ("adz-2", "Adzuna", "Graduate Trainee Auditor", "Fenwick LLP", "Bristol", "Competitive",
     "Audit and compliance work on client accounts. Attention to detail is vital. Graduate scheme including assessment centre and rotation.",
     "2025-04-10", "", "https://example.org/adz/2", ""),
    ("adz-3", "Adzuna", "Data Analyst (Graduate)", "Hollis Data", "Remote UK", "_unknown_",
     "Analyse data and present insight to the team.", "2019-01-01", "2000-01-01", "https://example.org/adz/3", ""),
]
POLICY = [
    ("po-1", "policy_orgs", "Policy Intern", "Resolution Think Tank", "London", "_unknown_", "_unknown_", "2025-05-05", "2099-02-02", "https://example.org/po/1", ""),
    ("po-2", "policy_orgs", "Communications Officer", "Brightwell Trust", "Edinburgh", "", "", "", "", "https://example.org/po/2", ""),
]


def make_jobs_db(path, rows, tracking, order=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(path)
    extra = ", first_seen TEXT, last_seen TEXT" if tracking else ""
    con.execute(JOBS_SQL.format(extra=extra))
    for r in rows:
        vals = list(r) + ['{"fake": true}'] + (["2025-06-01", None] if tracking else [])
        cols = ", ".join(ROW + ("raw_record",) + (("first_seen", "last_seen") if tracking else ()))
        con.execute(f"INSERT INTO jobs({cols}) VALUES ({','.join('?' * len(vals))})", vals)
    if order is not None:
        con.execute("CREATE TABLE job_order (job_id TEXT PRIMARY KEY, pos INTEGER NOT NULL)")
        for i, jid in enumerate(order):
            con.execute("INSERT INTO job_order VALUES (?,?)", (jid, i))
    con.commit()
    con.close()


def build(dest):
    scripts = os.path.join(os.path.abspath(dest), "site-scraping-scripts")
    os.makedirs(scripts, exist_ok=True)
    with open(os.path.join(scripts, "sources.py"), "w", encoding="utf-8") as f:
        f.write(SOURCES_PY)
    with open(os.path.join(scripts, "FAKE_PROJECT.txt"), "w") as f:
        f.write("Fake project made by make_fake_data.py. The self-test knows exactly what is inside.\n")
    # indeed: older database without first_seen/last_seen, job_order is non-empty (ind-003 is NOT in it, so it is closed)
    make_jobs_db(os.path.join(scripts, "indeed", "indeed.sqlite"), INDEED, False, ["ind-001", "ind-002", "ind-004", "ind-005"])
    # adzuna: newer, with tracking columns, job_order exists but is empty (so nothing is closed by it)
    make_jobs_db(os.path.join(scripts, "adzuna", "adzuna.sqlite"), ADZUNA, True, [])
    # policy_orgs: no descriptions, no job_order table
    make_jobs_db(os.path.join(scripts, "policy_orgs", "policy_orgs.sqlite"), POLICY, True, None)
    # reed is listed in sources.py but its database does not exist (normal)
    path = os.path.join(scripts, "shortlist.sqlite")
    if os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE IF NOT EXISTS shortlist(site TEXT NOT NULL, job_id TEXT NOT NULL, title TEXT, company TEXT, location TEXT, salary TEXT, closing_date TEXT, job_url TEXT, sector TEXT, saved_at TEXT, note TEXT DEFAULT '', PRIMARY KEY(site, job_id))")
    for r in [("Adzuna", "greenhouse:acme:4940752101", "Policy Research Assistant", "Acme Policy Institute", "Manchester", "£24,000", "2099-01-01", "https://example.org/acme", "policy", "2025-06-02T10:00:00", "looks good"),
              ("Indeed", "ind-001", "Graduate Policy Analyst", "Westbridge Council", "London", "£28,000", "2099-12-31", "https://example.org/jobs/1", "public", "2025-06-03T09:00:00", ""),
              ("Policy organisations", "po-1", "Policy Intern", "Resolution Think Tank", "London", "_unknown_", "", "", "policy", "2025-06-04T09:00:00", ""),
              ("Mystery Board", "x-1", "Unknown source job", "Nobody Ltd", "", "", "", "", "", "2025-06-05T09:00:00", "")]:
        con.execute("INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?,?,?,?)", r)
    con.commit()
    con.close()
    path = os.path.join(scripts, "apply", "desk.sqlite")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        os.remove(path)
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE track(key TEXT PRIMARY KEY, status TEXT, applied_at TEXT, updated_at TEXT, notes TEXT)")
    con.execute("CREATE TABLE events(at TEXT, key TEXT, what TEXT)")
    for r in [("adzuna:greenhouse:acme:4940752101", "interview", "2025-06-01T09:00:00", "2025-06-10T12:00:00", ""),
              ("indeed:ind-001", "applied", "2025-06-02T09:00:00", "2025-06-02T09:00:00", ""),
              ("indeed:ind-004", "to do", "", "2025-06-03T09:00:00", ""),
              ("indeed:ind-002", "", "", "2025-06-03T09:00:00", ""),
              ("policy_orgs:po-1", "skip", "", "2025-06-04T09:00:00", "")]:
        con.execute("INSERT INTO track VALUES (?,?,?,?,?)", r)
    con.execute("INSERT INTO events VALUES ('2025-06-10T12:00:00','adzuna:greenhouse:acme:4940752101','status: interview')")
    con.commit()
    con.close()
    ai_dir = os.path.join(scripts, "ai")
    os.makedirs(ai_dir, exist_ok=True)
    shutil.copyfile(os.path.join(HERE, "fixtures", "ai_client.py"), os.path.join(ai_dir, "ai_client.py"))
    return scripts


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    print("Built", build(sys.argv[1]))
