"""Build a FAKE project for testing:  python make_fake_data.py DEST

Creates DEST/site-scraping-scripts/ with a sources.py and every database the two apps read,
using the exact tables from the brief. Nothing here comes from your real data.
It only ever deletes a folder it made itself (one that has a '.fake_project' marker file).
"""
import json
import os
import shutil
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import reader_logic as rl  # noqa: E402

FULL = ("CREATE TABLE jobs (job_id TEXT NOT NULL, source TEXT NOT NULL, title TEXT, company TEXT, location TEXT, "
        "salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT, job_url TEXT, apply_url TEXT, "
        "raw_record TEXT NOT NULL, first_seen TEXT, last_seen TEXT, PRIMARY KEY (source, job_id));")
OLD = FULL.replace(", first_seen TEXT, last_seen TEXT", "")

DESC_GRAD = ("Acme Consulting is hiring a Graduate Analyst to join our London team. Salary: \u00a328,000 to \u00a332,000 per year. "
             "This is a hybrid role, with three days in the office. You will need a 2:1 degree in economics, finance or a "
             "related subject. No previous experience is required, although two years of internship experience is helpful. "
             "We cannot offer visa sponsorship. Applicants must be eligible to work in the UK. The process has an online "
             "numerical test followed by an assessment centre. Closing date: 31 December 2099. This is a permanent position.")
GENERIC = ("We are looking for a motivated person to join our team. You will support senior colleagues, help prepare "
           "reports and take part in projects across the business. Training and development will be provided from day one.")
DESC_COMM = ("<b>Sales</b> role for ambitious graduates. <script>alert('x')</script> This is a Commission only position "
             "with no basic salary. Uncapped earnings. Join our friendly team at our Manchester office and start "
             "immediately; training is provided on the job.")
DESC_UNPAID = ("Unpaid internship supporting the policy team at the Cabinet Office. This is an unpaid voluntary role with "
               "expenses only for travel. You will research briefings and attend meetings with policy advisers across government.")
U = "https://example.com/"

SOURCES_PY = '''import os
HERE = os.path.dirname(os.path.abspath(__file__))


def _d(name):
    return os.path.join(HERE, name)


SOURCES = {
    "indeed": {"label": "Indeed", "icon": "I", "dir": _d("indeed"), "script": "run.py", "db": "indeed.sqlite", "csv": "indeed.csv", "status": "indeed.json"},
    "adzuna": {"label": "Adzuna", "icon": "A", "dir": _d("adzuna"), "script": "run.py", "db": "adzuna.sqlite", "csv": "adzuna.csv", "status": "adzuna.json"},
    "efinancial": {"label": "eFinancialCareers", "icon": "E", "dir": _d("efinancial"), "script": "run.py", "db": "efinancial.sqlite", "csv": "ef.csv", "status": "ef.json"},
    "ghost": {"label": "Ghost Board", "icon": "G", "dir": _d("ghost"), "script": "run.py", "db": "ghost.sqlite", "csv": "g.csv", "status": "g.json"},
}


def db_path(key):
    s = SOURCES[key]
    return os.path.join(s["dir"], s["db"])
'''

# (job_id, title, company, location, salary, description, posted, closing, url, first_seen, last_seen)
INDEED = [
    ("ind-1001", "Graduate Analyst", "Acme Consulting Ltd", "London", "\u00a328,000 - \u00a332,000 a year", DESC_GRAD, "2025-02-01", "2099-12-31", U + "j/1001", "2025-02-02", "2025-03-01"),
    ("ind-1002", "Junior Analyst", "ACME CONSULTING LIMITED", "London, UK", "Competitive", GENERIC, "2025-03-01", "_unknown_", "javascript:alert(1)", "2025-03-02", "2025-03-02"),
    ("ind-1003", "Business Development Graduate", "Acme Consulting", "Manchester", "_unknown_", DESC_COMM, "2025-01-05", "2000-01-01", U + "j/1003", "2025-01-06", "2025-02-01"),
    ("ind-1004", "Policy Intern", "Cabinet Office", "London", "_unknown_", DESC_UNPAID, "_unknown_", "2099-12-31", U + "j/1004", None, None),
    ("ind-1005", "Graduate Banking Analyst", "Barclays", "London", "\u00a335,000", GENERIC, "2025-01-10", "", U + "j/1005", "2025-01-11", "2025-03-02"),
    ("ind-1007", "Summer Intern", "Barclays Bank UK PLC", "London", "_unknown_", GENERIC, "2025-02-20", "", U + "j/1007", "2025-02-21", "2025-02-21"),
    ("ind-1008", "Operations Analyst", "Northwind Traders", "Leeds", "\u00a324k", "", "2025-03-01", "", U + "j/1008", "2025-03-02", "2025-03-02"),
    ("ind-1009", "Trainee <i>Accountant</i> & Co", "Smith & Webb LLP", "Leeds", "\u00a320k-\u00a325k", GENERIC, "2025-02-10", "", U + "j/1009", "2025-02-11", "2025-02-11"),
]
ADZUNA = [
    ("greenhouse:acme:4940752101", "Graduate Analyst", "Acme Consulting Limited", "London", "_unknown_", DESC_GRAD, "2025-02-05", "", U + "g/1", "2025-02-06", "2025-03-01"),
    ("greenhouse:barclays:77", "Graduate Banking Analyst", "BARCLAYS PLC", "London", "\u00a335,000", GENERIC, "2025-01-12", "", U + "g/77", "2025-01-13", "2025-03-01"),
]
EFIN = [
    ("ef-1", "Quantitative Analyst", "Barclays", "New York, London, Singapore", "_unknown_", None, "2025-02-01", "", U + "e/1"),
    ("ef-2", "Credit Risk Graduate", "Northwind Traders", "Leeds", "_unknown_", GENERIC, "2025-02-15", "", U + "e/2"),
]
FINDAJOB = [
    ("fj-1", "Graduate Banking Analyst", "Barclays", "London", "\u00a335,000", GENERIC, "2025-01-14", "", U + "f/1", "2025-01-15", "2025-03-01"),
    ("fj-2", "Programme Officer", "NHS England", "Leeds", "\u00a330,000", GENERIC, "2025-02-14", "", U + "f/2", "2025-02-15", "2025-03-01"),
    ("fj-3", "Graduate Engineer", "Zenith Dynamics Ltd", "Bristol", "_unknown_", GENERIC, "2025-02-16", "", U + "f/3", "2025-02-17", "2025-03-01"),
]
POLICY = [
    ("po-1", "Research Assistant", "Meridian Policy Institute", "London", "\u00a327,000", GENERIC, "2025-02-01", "2099-12-31", U + "p/1", "2025-02-02", "2025-03-01"),
    ("po-2", "Policy Officer", "Meridian Policy Institute", "London", "\u00a329,000", GENERIC, "2025-01-01", "2099-12-31", U + "p/2", "2025-01-02", "2025-03-01"),
]

# (site key, job_id, title, company, location, score, band, confidence, reasons, uk, sector, level, years, dup, dup_count)
SCORES = [
    ("indeed", "ind-1001", "Graduate Analyst", "Acme Consulting Ltd", "London", 82, "Strong", "High", "35:1,30:2,5:3", "UK", "Finance", "Graduate", 0, 0, 1),
    ("indeed", "ind-1002", "Junior Analyst", "ACME CONSULTING LIMITED", "London, UK", 55, "Possible", "Medium", "30:2", "UK", "Finance", "early (site tag)", None, 0, 0),
    ("indeed", "ind-1003", "Business Development Graduate", "Acme Consulting", "Manchester", 35, "Weak", "Low", "20:2,-5:3", "UK", "Sales", "Graduate", None, 0, 0),
    ("indeed", "ind-1004", "Policy Intern", "Cabinet Office", "London", 71, "Strong", "Medium", "35:1", "UK", "Politics", "Internship", None, 0, 0),
    ("indeed", "ind-1005", "Graduate Banking Analyst", "Barclays", "London", 75, "Strong", "High", "35:1,30:2", "UK", "Finance", "Graduate", None, 0, 2),
    ("indeed", "ind-1007", "Summer Intern", "Barclays Bank UK PLC", "London", 40, "Weak", "Low", "30:2", "UK", "Finance", "Internship", None, 0, 0),
    ("adzuna", "greenhouse:acme:4940752101", "Graduate Analyst", "Acme Consulting Limited", "London", 82, "Strong", "High", "35:1,30:2", "UK", "Finance", "Graduate", 0, 1, 0),
    ("adzuna", "greenhouse:barclays:77", "Graduate Banking Analyst", "BARCLAYS PLC", "London", 75, "Strong", "High", "35:1,30:2", "UK", "Finance", "Graduate", None, 1, 0),
    ("efinancial", "ef-1", "Quantitative Analyst", "Barclays", "New York, London, Singapore", 72, "Strong", "Low", "30:2", "Unclear", "Finance", "", None, 0, 0),
    ("efinancial", "ef-2", "Credit Risk Graduate", "Northwind Traders", "Leeds", 10, "No", "Low", "", "UK", "Finance", "Graduate", None, 0, 0),
    ("findajob", "fj-1", "Graduate Banking Analyst", "Barclays", "London", 75, "Strong", "High", "35:1,30:2", "UK", "Finance", "Graduate", None, 1, 0),
    ("findajob", "fj-2", "Programme Officer", "NHS England", "Leeds", 45, "Weak", "Low", "30:2", "UK", "Public", "mid", None, 0, 0),
    ("policy_orgs", "po-1", "Research Assistant", "Meridian Policy Institute", "London", 90, "Strong", "High", "35:1,30:2,5:3", "UK", "Policy", "early (site tag)", None, 0, 0),
    ("policy_orgs", "po-2", "Policy Officer", "Meridian Policy Institute", "London", 70, "Strong", "Medium", "30:2", "UK", "Policy", "mid", None, 0, 0),
]
CH_COLS = "name, number, status, category, sic1, sic2, sic3, sic4, post_town, key"
NONE = "None Supplied"
PRIV, PLC = "Private Limited Company", "Public Limited Company"
CH = [
    ("ACME CONSULTING LIMITED", "01234567", "Active", PRIV, "70229 - Management consultancy activities other than financial management", "", "", "", "LONDON", "acme consulting"),
    ("ACME CONSULTING GROUP LTD", "07654321", "Dissolved", PRIV, NONE, "", "", "", "BRISTOL", "acme consulting group"),
    ("ACME CONSULTING SERVICES LTD", "08888888", "Active", PRIV, "82990 - Other business support service activities n.e.c.", "", "", "", "LEEDS", "acme consulting services"),
    ("NORTHWIND TRADERS LTD", "00111111", "Active", PRIV, "46900 - Non-specialised wholesale trade", "", "", "", "LEEDS", "northwind traders"),
    ("NORTHWIND TRADERS LTD", "00222222", "Active", PRIV, "46900 - Non-specialised wholesale trade", "", "", "", "BRISTOL", "northwind traders"),
    ("NORTHWIND TRADING LIMITED", "00333333", "Active", PRIV, "46900 - Non-specialised wholesale trade", "", "", "", "MANCHESTER", "northwind trading"),
    ("BARCLAYS PLC", "00048839", "Active", PLC, "64191 - Banks", "", "", "", "LONDON", "barclays"),
    ("BARCLAYS BANK PLC", "01026167", "Active", PLC, "64191 - Banks", "", "", "", "LONDON", "barclays bank"),
    ("BARCLAYS BANK UK PLC", "09740322", "Active", PLC, "64191 - Banks", "", "", "", "LONDON", "barclays bank"),
    ("NHS ENGLAND LTD", "09999999", "Active", PRIV, NONE, "", "", "", "LEEDS", "nhs england"),
    ("ZENITH DYNAMICS LTD", "05555555", "Dissolved", PRIV, NONE, "", "", "", "BRISTOL", "zenith dynamics"),
    ("SMITH AND WEBB LLP", "OC300001", "Active", "Limited Liability Partnership", "69201 - Accounting and auditing activities", "", "", "", "LEEDS", "smith and webb"),
    ("MERIDIAN POLICY INSTITUTE LTD", "04444444", "Active", PRIV, NONE, "", "", "", "LONDON", "meridian policy institute"),
]
DOSSIER_SCHEMA = """
CREATE TABLE IF NOT EXISTS notes(ekey TEXT PRIMARY KEY, name TEXT, notes TEXT, questions TEXT, pinned INTEGER DEFAULT 0, updated_at TEXT);
CREATE TABLE IF NOT EXISTS choice(ekey TEXT PRIMARY KEY, choice TEXT, ckey TEXT, number TEXT, snapshot TEXT, chosen_at TEXT);
"""


def _db(path, schema=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    if schema:
        con.executescript(schema)
    return con


def _jobs(path, key, rows, old=False, order=None):
    con = _db(path, OLD if old else FULL)
    for r in rows:
        jid, title, comp, loc, sal, desc, posted, closing, url = r[:9]
        raw = json.dumps({"id": jid, "title": title})
        if old:
            con.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                        (jid, key, title, comp, loc, sal, desc, posted, closing, url, url, raw))
        else:
            con.execute("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (jid, key, title, comp, loc, sal, desc, posted, closing, url, url, raw, r[9], r[10]))
    if order is not None:
        con.execute("CREATE TABLE job_order (job_id TEXT PRIMARY KEY, pos INTEGER NOT NULL)")
        for i, jid in enumerate(order):
            con.execute("INSERT INTO job_order VALUES (?,?)", (jid, i))
    con.commit()
    con.close()


def build(dest):
    scripts = os.path.join(os.path.abspath(dest), "site-scraping-scripts")
    marker = os.path.join(scripts, ".fake_project")
    if os.path.isdir(scripts):
        if not os.path.isfile(marker):
            raise SystemExit(f"{scripts} already exists and was not made by this script. Choose another DEST.")
        shutil.rmtree(scripts)
    os.makedirs(scripts)
    open(marker, "w").write("fake data for testing\n")
    p = lambda *a: os.path.join(scripts, *a)
    with open(p("sources.py"), "w", encoding="utf-8") as f:
        f.write(SOURCES_PY)
    real_ai = os.path.join(os.path.dirname(HERE), "ai", "ai_client.py")
    if os.path.isfile(real_ai):
        os.makedirs(p("ai"), exist_ok=True)
        shutil.copyfile(real_ai, p("ai", "ai_client.py"))
    else:
        print("Warning: ../ai/ai_client.py not found, so it was not copied into the fake project.")

    _jobs(p("indeed", "indeed.sqlite"), "indeed", INDEED)
    _jobs(p("adzuna", "adzuna.sqlite"), "adzuna", ADZUNA)
    _jobs(p("efinancial", "efinancial.sqlite"), "efinancial", EFIN, old=True)       # no first_seen / last_seen
    _jobs(p("findajob", "findajob.sqlite"), "findajob", FINDAJOB, order=[])          # job_order exists but is empty
    _jobs(p("policy_orgs", "policy_orgs.sqlite"), "policy_orgs", POLICY, order=["po-1"])   # po-2 counts as closed

    con = _db(p("relevance", "scores.sqlite"),
              "CREATE TABLE scores(site TEXT, job_id TEXT, title TEXT, company TEXT, location TEXT, job_url TEXT, score INTEGER, "
              "band TEXT, confidence TEXT, reasons TEXT, uk TEXT, sector TEXT, level TEXT, field TEXT, years INTEGER, dup INTEGER, "
              "dup_count INTEGER, PRIMARY KEY(site, job_id)) WITHOUT ROWID;"
              "CREATE TABLE reason_text(id INTEGER PRIMARY KEY, text TEXT);CREATE TABLE sites(site TEXT PRIMARY KEY, label TEXT);"
              "CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);")
    for s in SCORES:
        con.execute("INSERT INTO scores VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (s[0], s[1], s[2], s[3], s[4], U, s[5], s[6], s[7], s[8], s[9], s[10], s[11], "", s[12], s[13], s[14]))
    con.executemany("INSERT INTO reason_text VALUES (?,?)", [(1, "'graduat*' in title (Graduate)"), (2, "UK location (London)"), (3, "'sales' in title")])
    con.execute("INSERT INTO meta VALUES ('scored_at','2025-03-01 09:00')")
    con.commit()
    con.close()

    con = _db(p("lifecycle.sqlite"), "CREATE TABLE status(site TEXT, job_id TEXT, first_seen TEXT, last_seen TEXT, closing_date TEXT, "
                                    "status TEXT, reason TEXT, runs_missed INTEGER, closed_on TEXT, PRIMARY KEY(site, job_id)) WITHOUT ROWID;")
    for r in [("Indeed", "ind-1001", "2025-02-02", "2025-03-01", "2099-12-31", "open", "", 0, None),
              ("Indeed", "ind-1002", "2025-03-02", "2025-03-02", None, "stale", "", 1, None),
              ("Adzuna", "greenhouse:acme:4940752101", "2025-02-06", "2025-03-01", None, "open", "", 0, None),
              ("Indeed", "ind-1005", "2025-01-11", "2025-03-02", None, "closed", "no longer listed", 3, "2025-03-10"),
              ("Policy organisations", "po-1", None, None, None, "unknown", "", 0, None)]:
        con.execute("INSERT INTO status VALUES (?,?,?,?,?,?,?,?,?)", r)
    con.commit()
    con.close()

    con = _db(p("shortlist.sqlite"), "CREATE TABLE IF NOT EXISTS shortlist(site TEXT NOT NULL, job_id TEXT NOT NULL, title TEXT, company TEXT, "
                                    "location TEXT, salary TEXT, closing_date TEXT, job_url TEXT, sector TEXT, saved_at TEXT, note TEXT DEFAULT '', "
                                    "PRIMARY KEY(site, job_id));")
    con.execute("INSERT INTO shortlist VALUES ('Adzuna','greenhouse:acme:4940752101','Graduate Analyst','Acme Consulting Limited','London','','',?,'Finance','2025-03-01T12:00:00','Looks good')", (U + "g/1",))
    con.commit()
    con.close()

    con = _db(p("apply", "desk.sqlite"), "CREATE TABLE track(key TEXT PRIMARY KEY, status TEXT, applied_at TEXT, updated_at TEXT, notes TEXT);"
                                         "CREATE TABLE events(at TEXT, key TEXT, what TEXT);")
    for r in [("adzuna:greenhouse:acme:4940752101", "interview", "2025-03-02T09:00:00", "2025-03-04T09:00:00", "Phone screen done"),
              ("indeed:ind-1005", "applied", "2025-03-05T10:00:00", "2025-03-05T10:00:00", ""),
              ("indeed:ind-1003", "to do", "", "2025-03-03T08:00:00", ""),
              ("findajob:fj-2", "skip", "", "2025-03-01T08:00:00", "")]:
        con.execute("INSERT INTO track VALUES (?,?,?,?,?)", r)
    con.execute("INSERT INTO events VALUES ('2025-03-02T09:00:00','adzuna:greenhouse:acme:4940752101','applied')")
    con.execute("INSERT INTO events VALUES ('2025-03-04T09:00:00','adzuna:greenhouse:acme:4940752101','interview')")
    con.commit()
    con.close()

    con = _db(p("companies_house.sqlite"), "CREATE TABLE companies(name TEXT, number TEXT, status TEXT, category TEXT, sic1 TEXT, sic2 TEXT, "
                                           "sic3 TEXT, sic4 TEXT, post_town TEXT, key TEXT); CREATE INDEX ix_key ON companies(key);")
    con.executemany(f"INSERT INTO companies({CH_COLS}) VALUES (?,?,?,?,?,?,?,?,?,?)", CH)
    con.commit()
    con.close()

    # The other app's database, as each app reads the other's (read-only).
    con = _db(p("job_reader", "reader.sqlite"), rl.RESULTS_SCHEMA)
    facts1 = {"level": {"value": "graduate", "quote": "Graduate Analyst", "status": "confirmed"},
              "years": {"value": 2, "quote": "two years of internship experience", "status": "confirmed"},
              "sponsorship": {"value": "not offered", "quote": "We cannot offer visa sponsorship", "status": "confirmed"},
              "stages": {"value": ["online numerical test", "assessment centre"], "items": [], "quote": "", "status": "confirmed"}}
    d1 = {"fingerprint": "x1", "parts": {"facts": facts1, "review": {"warnings": [], "summary": "A graduate analyst role. It is hybrid."}}, "rules": [], "errors": {}}
    d2 = {"fingerprint": "x3", "parts": {"facts": {"level": {"value": "entry", "quote": "ambitious graduates", "status": "confirmed"}},
                                         "review": {"warnings": [], "summary": None}},
          "rules": [{"type": "commission_only", "quote": "Commission only position with no basic salary", "why": "Commission only.", "status": "confirmed", "source": "rules"}],
          "errors": {}}
    row = "INSERT INTO results VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
    con.execute(row, ("indeed", "ind-1001", "Graduate Analyst", "Acme Consulting Ltd", "acme consulting", "x1", "2025-03-06T10:00:00", "fake",
                      json.dumps(d1), "", "", "facts,review", "graduate", 2, 28000, 32000, "hybrid", "permanent", "not offered", "2099-12-31", 0, "good", "required"))
    con.execute(row, ("indeed", "ind-1003", "Business Development Graduate", "Acme Consulting", "acme consulting", "x3", "2025-03-06T10:05:00", "fake",
                      json.dumps(d2), "", "", "facts,review", "entry", None, None, None, None, None, None, None, 1, None, None))
    con.commit()
    con.close()
    con = _db(p("dossiers", "dossiers.sqlite"), DOSSIER_SCHEMA)
    con.execute("INSERT INTO notes VALUES ('acme consulting','Acme Consulting','Spoke to the recruiter; ask about rotations.','',1,'2025-03-04T10:00:00')")
    con.commit()
    con.close()
    return scripts


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    print("Built fake project in", build(sys.argv[1]))
