"""Stack every source's jobs into ONE table: jobs_all.sqlite, and write jobs_all.csv from that same table.

Run:  python build_jobs_all.py
- Reads each source database READ-ONLY. Nothing in the sources is changed.
- Removes nothing and merges nothing: every source row becomes one row (this is not the dedupe step).
- The CSV is written from jobs_all.sqlite in the same run, then both row counts are checked
  against each other and against the sources. If anything differs, the old files are kept and it says so.
- Rebuild after any scrape; both files always come out with the same number of rows.
CSV has no description or raw_record (too big for Excel); those stay in the sqlite.
Exit codes: 0 ok, 1 counts did not match (nothing replaced).
"""
import csv
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_DB = os.path.join(HERE, "jobs_all.sqlite")
OUT_CSV = os.path.join(HERE, "jobs_all.csv")

# site name -> sqlite file (same 21 sites as All_Sources_Jobs.xlsx)
SOURCES = [
    ("Indeed", "indeed/indeed.sqlite"), ("eFinancialCareers", "efinancialcareers/efinancialcareers.sqlite"),
    ("Employer ATS", "ats/ats.sqlite"), ("SmartRecruiters", "smartrecruiters/smartrecruiters.sqlite"),
    ("CV-Library", "cvlibrary/cvlibrary.sqlite"), ("Adzuna", "adzuna/adzuna.sqlite"),
    ("Workable", "workable/workable.sqlite"), ("Milkround", "milkround/milkround.sqlite"),
    ("Bright Network", "brightnetwork/brightnetwork.sqlite"), ("TARGETjobs", "targetjobs/targetjobs.sqlite"),
    ("Reed", "reed/reed.sqlite"), ("CharityJob", "charityjob/charityjob.sqlite"),
    ("Civil Service Jobs", "civilservice/civilservice.sqlite"), ("Prospects", "prospects/prospects_jobs.sqlite"),
    ("UniHub", "unihub/unihub_jobs.sqlite"), ("Jooble (API)", "jooble/jooble.sqlite"),
    ("StudentJob", "studentjob/studentjob_jobs.sqlite"), ("W4MP", "w4mp/w4mp.sqlite"),
    ("LinkedIn", "linkedin/linkedin.sqlite"), ("Totaljobs", "totaljobs/totaljobs.sqlite"),
    ("Jooble (website)", "jooble/jooble_site.sqlite"),
]
COLS = ["job_id", "source", "title", "company", "location", "salary", "description",
        "posted_date", "closing_date", "job_url", "apply_url", "raw_record"]
CSV_COLS = ["source", "job_id", "company", "title", "location", "salary",
            "posted_date", "closing_date", "job_url", "apply_url"]


def main():
    tmp_db, tmp_csv = OUT_DB + ".tmp", OUT_CSV + ".tmp"
    for f in (tmp_db, tmp_csv):
        if os.path.exists(f):
            os.remove(f)
    out = sqlite3.connect(tmp_db)
    out.execute(f"CREATE TABLE jobs_all (site TEXT, {', '.join(c + ' TEXT' for c in COLS)}, PRIMARY KEY (source, job_id))")
    ins = f"INSERT INTO jobs_all VALUES ({','.join('?' * (len(COLS) + 1))})"
    expected, problems = {}, []
    for site, rel in SOURCES:
        src = sqlite3.connect("file:" + os.path.join(HERE, rel).replace("\\", "/") + "?mode=ro", uri=True)
        n = src.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
        expected[site] = n
        cur = src.execute(f"SELECT {', '.join(COLS)} FROM jobs ORDER BY rowid")
        while True:
            batch = cur.fetchmany(5000)
            if not batch:
                break
            out.executemany(ins, [(site,) + tuple(r) for r in batch])
        got = out.execute("SELECT COUNT(*) FROM jobs_all WHERE site=?", (site,)).fetchone()[0]
        flag = "" if got == n else "   <-- MISMATCH"
        if got != n:
            problems.append(f"{site}: source {n}, copied {got}")
        print(f"{site:20s} {got:>8,}{flag}", flush=True)
    out.commit()

    # CSV is written from the new sqlite, not from the sources
    with open(tmp_csv, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["site"] + CSV_COLS)
        for row in out.execute(f"SELECT site, {', '.join(CSV_COLS)} FROM jobs_all ORDER BY rowid"):
            w.writerow(["" if v is None else v for v in row])
    db_total = out.execute("SELECT COUNT(*) FROM jobs_all").fetchone()[0]
    out.close()
    with open(tmp_csv, encoding="utf-8-sig", newline="") as f:
        csv_total = sum(1 for _ in csv.reader(f)) - 1

    print(f"\nsqlite rows: {db_total:,}   csv rows: {csv_total:,}   sources added up: {sum(expected.values()):,}")
    if problems or db_total != csv_total or db_total != sum(expected.values()):
        print("COUNTS DO NOT MATCH; old files kept:", problems)
        return 1
    os.replace(tmp_db, OUT_DB)
    os.replace(tmp_csv, OUT_CSV)
    print("Done: jobs_all.sqlite and jobs_all.csv written, same row count.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
