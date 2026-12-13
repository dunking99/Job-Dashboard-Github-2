"""
=====================================================================
PIECE 2.11  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: get my list out
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python export_jobs.py --demo     |     python export_jobs.py --selftest
Depends on: nothing
=====================================================================
"""
BANNER = "PIECE 2.11 | CHAPTER 2: FILTERING AND SHORTLISTING | get my list out"
UNKNOWN = "_unknown_"
COLUMNS = ["company", "title", "location", "salary", "deadline", "score",
           "state", "note", "apply_url", "sources"]

import argparse
import csv
import datetime
import json
import sqlite3
import sys
import tempfile
from pathlib import Path


def _value(value):
    """No guessing: missing and unknown stay as the literal _unknown_."""
    if value is None or str(value).strip() in ("", UNKNOWN):
        return UNKNOWN
    return str(value)


def export_rows(rows, path, overwrite=False):
    """Write rows to UTF-8-with-BOM CSV. Returns the number of rows written."""
    target = Path(path)
    if target.exists() and not overwrite:
        raise FileExistsError("Refusing to overwrite " + str(target) + ". Add --overwrite if you mean it.")
    target.parent.mkdir(parents=True, exist_ok=True)
    with open(target, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, extrasaction="ignore",
                                quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        count = 0
        for row in rows or []:
            clean = {key: _value(dict(row).get(key)) for key in COLUMNS}
            writer.writerow(clean)
            count += 1
    print(f"Wrote {count} rows to {target}")
    return count


def load_rows(paths, states=None, min_score=0, since=""):
    """Read a filtered view in SQL. All real database files are opened read-only."""
    for key, path in paths.items():
        if not Path(path).exists():
            print("Missing database:", key, "->", path, "| could not export; no data invented.")
            return []
    conn = sqlite3.connect(Path(paths["shortlist"]).resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("ATTACH DATABASE ? AS merged", (str(paths["merged"]),))
    conn.execute("ATTACH DATABASE ? AS scores", (str(paths["scores"]),))
    where, params = ["1=1"], []
    if states:
        where.append("sh.state IN (" + ",".join("?" for _ in states) + ")")
        params.extend(states)
    if min_score:
        where.append("COALESCE(s.score,0) >= ?")
        params.append(int(min_score))
    if since:
        datetime.date.fromisoformat(since)  # fail early on a bad date, do not guess
        where.append("COALESCE(m.first_seen,'') >= ?")
        params.append(since)
    sql = ("SELECT COALESCE(m.company, sh.snapshot_company) AS company, "
           "COALESCE(m.title, sh.snapshot_title) AS title, "
           "COALESCE(m.location, sh.snapshot_location) AS location, "
           "COALESCE(m.salary, '" + UNKNOWN + "') AS salary, "
           "COALESCE(m.closing_date, '') AS deadline, "
           "COALESCE(s.score, 0) AS score, sh.state AS state, sh.note AS note, "
           "COALESCE(m.apply_url, sh.snapshot_apply_url) AS apply_url, "
           "(SELECT GROUP_CONCAT(ms.source, '; ') FROM merged.merged_sources ms "
           " WHERE ms.merged_id = sh.merged_id) AS sources "
           "FROM shortlist sh "
           "LEFT JOIN merged.jobs_merged m ON m.merged_id = sh.merged_id "
           "LEFT JOIN scores.job_scores s ON s.merged_id = sh.merged_id "
           "WHERE " + " AND ".join(where) + " ORDER BY COALESCE(s.score,0) DESC LIMIT 5000 OFFSET 0")
    rows = [dict(r) for r in conn.execute(sql, params)]
    conn.close()
    print("Selected", len(rows), "rows from the databases (limit 5000).")
    return rows


def _demo_files(folder):
    folder.mkdir(parents=True, exist_ok=True)
    paths = {"shortlist": folder / "shortlist.sqlite", "merged": folder / "merged.sqlite",
             "scores": folder / "scores.sqlite"}
    sh = sqlite3.connect(str(paths["shortlist"]))
    sh.execute("CREATE TABLE shortlist (merged_id TEXT PRIMARY KEY, state TEXT, note TEXT, "
               "updated TEXT, snapshot_title TEXT, snapshot_company TEXT, snapshot_location TEXT, "
               "snapshot_apply_url TEXT, snapshot_description TEXT)")
    sh.execute("INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?,?)", (
        "d1", "saved", 'A note with a comma, a "quote" and\na newline', "2026-06-10",
        "Policy Graduate", "Example Trust", "London, United Kingdom",
        "https://example.invalid/apply", "Fake text"))
    sh.execute("INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?,?)", (
        "d2", "maybe", "", "2026-06-11", "Risk Intern", "Example Bank",
        "_unknown_", "_unknown_", "Fake text"))
    sh.commit(); sh.close()
    m = sqlite3.connect(str(paths["merged"]))
    m.execute("CREATE TABLE jobs_merged (merged_id TEXT PRIMARY KEY, title TEXT, company TEXT, "
              "location TEXT, salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT, "
              "apply_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT, closed_on TEXT, "
              "source_count INTEGER, full_description INTEGER, flags TEXT)")
    m.execute("CREATE TABLE merged_sources (merged_id TEXT, source TEXT, job_id TEXT, "
              "job_url TEXT, apply_url TEXT, last_seen TEXT)")
    m.execute("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
        "d1", "Policy Graduate", "Example Trust", "London, United Kingdom", "£30,000",
        "Fake text", "2026-06-01", "2026-06-30", "https://example.invalid/apply",
        "2026-06-01", "2026-06-15", "open", "", 2, 1, "[]"))
    m.execute("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
        "d2", "Risk Intern", "Example Bank", "_unknown_", "_unknown_", "Fake text",
        "2026-06-02", "", "https://example.invalid/apply", "2026-06-02",
        "2026-06-15", "open", "", 1, 1, "[]"))
    m.execute("INSERT INTO merged_sources VALUES (?,?,?,?,?,?)", (
        "d1", "reed", "r1", "https://example.invalid/job/d1", "https://example.invalid/apply",
        "2026-06-15"))
    m.commit(); m.close()
    s = sqlite3.connect(str(paths["scores"]))
    s.execute("CREATE TABLE job_scores (merged_id TEXT PRIMARY KEY, score INTEGER, excluded INTEGER, "
              "sectors TEXT, level TEXT, years_required INTEGER, breakdown TEXT, "
              "computed_on TEXT, profile_hash TEXT)")
    s.executemany("INSERT INTO job_scores VALUES (?,?,?,?,?,?,?,?,?)", [
        ("d1", 82, 0, "[]", "graduate scheme", None, "[]", "2026-06-15", "fake"),
        ("d2", 46, 0, "[]", "internship", None, "[]", "2026-06-15", "fake")])
    s.commit(); s.close()
    return paths


def demo():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    folder = Path(tempfile.mkdtemp(prefix="_demo_2_11_", dir=Path(__file__).resolve().parent))
    paths = _demo_files(folder)
    rows = load_rows(paths, states=["saved", "maybe"], min_score=40, since="2026-06-01")
    out = folder / "export_demo.csv"
    export_rows(rows, out)
    print("CSV preview:")
    for line in out.read_text(encoding="utf-8-sig").splitlines()[:4]:
        print("  ", line[:130])
    import shutil
    shutil.rmtree(folder)
    print("Removed the temporary demo folder. No real data was touched.")


def selftest():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    checks = 0
    def check(ok, name):
        nonlocal checks
        assert ok, "FAILED: " + name
        checks += 1
    folder = Path(tempfile.mkdtemp(prefix="_selftest_2_11_", dir=Path(__file__).resolve().parent))
    try:
        out = folder / "out.csv"
        rows = [{"company": "Example, Ltd", "title": 'A "quoted" title\nwith a newline',
                 "location": "London", "salary": "_unknown_", "deadline": "2026-06-30",
                 "score": 80, "state": "saved", "note": "", "apply_url": "https://example.invalid/a",
                 "sources": "reed; adzuna"}]
        count = export_rows(rows, out)
        raw = out.read_bytes()
        check(raw.startswith(b"\xef\xbb\xbf"), "UTF-8 BOM present")
        text = raw.decode("utf-8-sig")
        check(text.splitlines()[0] == ",".join(COLUMNS), "header row with the right columns")
        with open(out, encoding="utf-8-sig", newline="") as handle:
            read_back = list(csv.DictReader(handle))
        check(len(read_back) == 1 and count == 1, "one row written and counted")
        check(read_back[0]["company"] == "Example, Ltd", "comma is quoted safely")
        check(read_back[0]["title"] == 'A "quoted" title\nwith a newline',
              "quote and newline are handled by the csv module")
        check(read_back[0]["salary"] == UNKNOWN and read_back[0]["note"] == UNKNOWN,
              "unknown stays _unknown_")
        check(read_back[0]["deadline"] == "2026-06-30", "ISO date kept")
        try:
            export_rows(rows, out)
            check(False, "overwrite protection")
        except FileExistsError:
            check(True, "overwrite protection")
        check(export_rows(rows, out, overwrite=True) == 1, "--overwrite works")
        empty = folder / "empty.csv"
        check(export_rows([], empty) == 0, "empty result writes zero rows")
        check(empty.read_text(encoding="utf-8-sig").strip() == ",".join(COLUMNS),
              "empty result still writes only a header")
        paths = _demo_files(folder / "dbs")
        loaded = load_rows(paths, states=["saved"], min_score=50, since="2026-06-01")
        check(len(loaded) == 1 and loaded[0]["title"] == "Policy Graduate", "state and score filter")
        check(load_rows(paths, states=["saved"], min_score=90, since="2026-06-01") == [],
              "high score filter returns nothing")
        check(load_rows({"shortlist": folder / "missing.sqlite"}) == [],
              "missing database gives no invented rows")
    finally:
        import shutil
        shutil.rmtree(folder)
    print(f"SELFTEST PASSED ({checks} checks)")


def main():
    if "--selftest" in sys.argv:
        selftest()
        return
    if "--demo" in sys.argv:
        demo()
        return
    parser = argparse.ArgumentParser(description="Export a filtered job list to CSV.")
    parser.add_argument("--state", action="append", default=[],
                        help="shortlist state to include; repeatable")
    parser.add_argument("--out", default="exported_jobs.csv", help="output CSV path")
    parser.add_argument("--min-score", type=int, default=0, help="minimum score")
    parser.add_argument("--since", default="", help="first seen on or after YYYY-MM-DD")
    parser.add_argument("--overwrite", action="store_true", help="allow replacing an existing file")
    args = parser.parse_args()
    print(BANNER)
    here = Path(__file__).resolve().parent
    paths = {"shortlist": here / "shortlist.sqlite", "merged": here / "merged.sqlite",
             "scores": here / "scores.sqlite"}
    rows = load_rows(paths, args.state, args.min_score, args.since)
    export_rows(rows, args.out, overwrite=args.overwrite)


if __name__ == "__main__":
    main()

# Assumptions
# - --since compares with jobs_merged.first_seen; change the field if you mean a different date.
# - Empty / missing / _unknown_ values are all written as _unknown_.
# - sources is a semicolon-separated list from merged_sources.
# - Real databases are opened read-only; only the named CSV is written.
# - A missing database produces a clear message and no invented data.
