"""Build a small, disposable job-dashboard fixture for offline testing."""

import argparse
import json
import os
import sqlite3
from datetime import date, timedelta


SOURCE_ROWS = [
    ("indeed", "Indeed", "I", "indeed/indeed.sqlite", True),
    ("linkedin", "LinkedIn", "in", "linkedin/linkedin.sqlite", False),
    ("gradcracker", "Gradcracker", "G", "gradcracker/gradcracker.sqlite", False),
    ("jooble_site", "Jooble (website)", "J", "jooble/jooble_site.sqlite", False),
    ("findajob", "Find a Job", "F", "findajob/findajob.sqlite", False),
    ("policy_orgs", "Policy organisations", "P", "policy_orgs/policy_orgs.sqlite", False),
    ("intl_orgs", "International bodies", "W", "intl_orgs/intl_orgs.sqlite", False),
    ("eurobrussels", "EuroBrussels", "E", "eurobrussels/eurobrussels.sqlite", False),
    ("public_extra", "Public bodies (extra)", "UK", "public_extra/public_extra.sqlite", True),
    ("efinancialcareers", "eFinancialCareers", "eF", "efinancialcareers/efinancialcareers.sqlite", False),
]


def _create_jobs_db(path, include_tracking_columns=True, with_order=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    con = sqlite3.connect(path)
    extra = ", first_seen TEXT, last_seen TEXT" if include_tracking_columns else ""
    con.execute(
        "CREATE TABLE jobs (job_id TEXT NOT NULL, source TEXT NOT NULL, title TEXT, company TEXT, "
        "location TEXT, salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT, "
        "job_url TEXT, apply_url TEXT, raw_record TEXT NOT NULL" + extra + ", "
        "PRIMARY KEY (source, job_id))"
    )
    if with_order:
        con.execute("CREATE TABLE job_order (job_id TEXT PRIMARY KEY, pos INTEGER NOT NULL)")
    return con


def make_fake_project(destination):
    destination = os.path.abspath(destination)
    scripts_dir = os.path.join(destination, "site-scraping-scripts")
    os.makedirs(scripts_dir, exist_ok=True)
    source_map = {}
    for key, label, icon, relative_db, missing in SOURCE_ROWS:
        db_name = os.path.basename(relative_db)
        relative_dir = os.path.dirname(relative_db)
        source_dir = os.path.join(scripts_dir, relative_dir)
        source_map[key] = {
            "label": label,
            "icon": icon,
            "dir": source_dir,
            "script": "",
            "db": db_name,
            "csv": "",
            "status": "not found" if missing else "ready",
        }

    source_lines = ["import os", "", "SOURCES = {"]
    for key, values in source_map.items():
        source_lines.append("    " + repr(key) + ": " + repr(values) + ",")
    source_lines.extend([
        "}",
        "",
        "def db_path(key):",
        "    source = SOURCES[key]",
        "    return os.path.join(source['dir'], source['db'])",
        "",
    ])
    with open(os.path.join(scripts_dir, "sources.py"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(source_lines))

    today = date.today()
    future = (today + timedelta(days=60)).isoformat()
    past = (today - timedelta(days=2)).isoformat()
    jobs = {
        "indeed": [
            {
                "job_id": "greenhouse:acme:4940752101",
                "source": "indeed",
                "title": "Graduate Finance Analyst",
                "company": "Acme Treasury & Advisory",
                "location": "London, United Kingdom",
                "salary": "£31,000 - £34,000",
                "description": "<h2>About the role</h2>\n<p>Support cash-flow forecasts and monthly variance analysis for public and private clients.</p>\n<p>Use Excel to review financial data and explain findings to colleagues.</p>\n<p>Prepare concise written briefings for senior stakeholders; accuracy and clear communication matter.</p>\n<p>Learn from a small team and contribute to client research.</p>\n<script>this is untrusted text, not code</script>\n<p>More information: https://example.test/acme-role</p>",
                "posted_date": today.isoformat(),
                "closing_date": future,
                "job_url": "https://example.test/jobs/4940752101",
                "apply_url": "javascript:alert(1)",
            },
            {
                "job_id": "stale-indeed-02",
                "source": "indeed",
                "title": "Closed Accounts Assistant",
                "company": "Old Ledger Ltd",
                "location": "Leeds",
                "salary": "_unknown_",
                "description": "A deliberately closed role.",
                "posted_date": past,
                "closing_date": past,
                "job_url": "https://example.test/closed",
                "apply_url": "",
            },
            {
                "job_id": "unknown-03",
                "source": "indeed",
                "title": "_unknown_",
                "company": "",
                "location": None,
                "salary": "Competitive",
                "description": "",
                "posted_date": None,
                "closing_date": "_unknown_",
                "job_url": "data:text/html,unsafe",
                "apply_url": None,
            },
        ],
        "linkedin": [
            {
                "job_id": "li-policy-002",
                "source": "linkedin",
                "title": "Graduate Policy Researcher",
                "company": "Civic Evidence Unit",
                "location": "Manchester, UK",
                "salary": "£28,500",
                "description": "Research public policy questions, assess evidence quality and write briefings for decision-makers. Work with stakeholders across local services.",
                "posted_date": today.isoformat(),
                "closing_date": future,
                "job_url": "https://example.test/jobs/policy-002",
                "apply_url": "https://example.test/apply/policy-002",
            },
        ],
        "gradcracker": [
            {
                "job_id": "gc-003",
                "source": "gradcracker",
                "title": "Junior Data Associate",
                "company": "North Star Group",
                "location": "Bristol",
                "salary": "_unknown_",
                "description": "Help maintain reporting tables and check data quality. Training is provided.",
                "posted_date": None,
                "closing_date": None,
                "job_url": "https://example.test/jobs/gc-003",
                "apply_url": "",
            },
        ],
        "efinancialcareers": [
            {
                "job_id": "ef:toronto:14",
                "source": "efinancialcareers",
                "title": "Analyst, Corporate Finance",
                "company": "Maple Capital",
                "location": "Toronto, Canada",
                "salary": "Competitive",
                "description": "A non-UK example used to test free-text location handling.",
                "posted_date": today.isoformat(),
                "closing_date": future,
                "job_url": "https://example.test/jobs/ef-14",
                "apply_url": "https://example.test/apply/ef-14",
            },
        ],
    }

    for key, _, _, _, intentionally_missing in SOURCE_ROWS:
        if intentionally_missing:
            continue
        rows = jobs.get(key, [])
        path = os.path.join(source_map[key]["dir"], source_map[key]["db"])
        con = _create_jobs_db(path, include_tracking_columns=(key != "indeed"), with_order=(key == "indeed"))
        for row in rows:
            values = [row[name] for name in (
                "job_id", "source", "title", "company", "location", "salary", "description",
                "posted_date", "closing_date", "job_url", "apply_url",
            )]
            values.append(json.dumps({"fixture": True, "title": row["title"]}, ensure_ascii=False))
            if key != "indeed":
                values.extend([today.isoformat(), today.isoformat()])
                placeholders = ",".join("?" for _ in range(14))
            else:
                placeholders = ",".join("?" for _ in range(12))
            con.execute("INSERT INTO jobs VALUES (" + placeholders + ")", values)
        if key == "indeed":
            con.execute("INSERT INTO job_order VALUES (?, ?)", ("greenhouse:acme:4940752101", 1))
            con.execute("INSERT INTO job_order VALUES (?, ?)", ("unknown-03", 2))
        con.commit()
        con.close()

    shortlist_path = os.path.join(scripts_dir, "shortlist.sqlite")
    os.makedirs(scripts_dir, exist_ok=True)
    con = sqlite3.connect(shortlist_path)
    con.execute(
        "CREATE TABLE shortlist(site TEXT NOT NULL, job_id TEXT NOT NULL, title TEXT, company TEXT, "
        "location TEXT, salary TEXT, closing_date TEXT, job_url TEXT, sector TEXT, saved_at TEXT, "
        "note TEXT DEFAULT '', PRIMARY KEY(site, job_id))"
    )
    con.execute(
        "INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        ("Indeed", "greenhouse:acme:4940752101", "Graduate Finance Analyst", "Acme Treasury & Advisory",
         "London, United Kingdom", "£31,000 - £34,000", future, "https://example.test/jobs/4940752101",
         "Finance", today.isoformat(), "Favourite role"),
    )
    con.execute(
        "INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        ("LinkedIn", "li-policy-002", "Graduate Policy Researcher", "Civic Evidence Unit",
         "Manchester, UK", "£28,500", future, "https://example.test/jobs/policy-002",
         "Policy", today.isoformat(), "Markup stays text: <img src=x onerror=alert(1)>"),
    )
    con.commit()
    con.close()

    apply_dir = os.path.join(scripts_dir, "apply")
    os.makedirs(apply_dir, exist_ok=True)
    desk_path = os.path.join(apply_dir, "desk.sqlite")
    con = sqlite3.connect(desk_path)
    con.execute("CREATE TABLE track(key TEXT PRIMARY KEY, status TEXT, applied_at TEXT, updated_at TEXT, notes TEXT)")
    con.execute("CREATE TABLE events(at TEXT, key TEXT, what TEXT)")
    con.execute(
        "INSERT INTO track VALUES (?,?,?,?,?)",
        ("indeed:greenhouse:acme:4940752101", "interview", today.isoformat() + "T09:00:00", today.isoformat() + "T09:00:00", "Interview status, no date stored here"),
    )
    con.execute(
        "INSERT INTO track VALUES (?,?,?,?,?)",
        ("linkedin:li-policy-002", "applied", today.isoformat() + "T10:30:00", today.isoformat() + "T10:30:00", "Application note"),
    )
    con.execute("INSERT INTO events VALUES (?,?,?)", (today.isoformat() + "T10:30:00", "linkedin:li-policy-002", "applied"))
    con.commit()
    con.close()
    return scripts_dir


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", help="parent folder for DEST/site-scraping-scripts")
    args = parser.parse_args(argv)
    scripts_dir = make_fake_project(args.destination)
    print("Fake project created:", scripts_dir)
    print("One requested source database is intentionally missing: public_extra")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())