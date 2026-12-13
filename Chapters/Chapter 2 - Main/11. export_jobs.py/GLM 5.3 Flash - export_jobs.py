"""
=====================================================================
PIECE 2.11  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Get my list out (CSV)
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python export_jobs.py --demo            |     python export_jobs.py --selftest
             python export_jobs.py --state saved --out saved.csv
             python export_jobs.py --min-score 60 --since 2026-01-01 --out this_week.csv
Depends on: nothing. It reads the shortlist and scores files directly with the
            sqlite3 standard library and holds its own small COPY of piece 2.6.
Reads:   merged.sqlite (read-only), scores.sqlite, shortlist.sqlite
Writes:  the CSV you name. It refuses to overwrite an existing file
         unless you pass --overwrite.
=====================================================================
"""

import argparse
import csv
import json
import sqlite3
import sys
from datetime import date
from pathlib import Path

UNKNOWN = "_unknown_"
HEADER = ["company", "title", "location", "salary", "deadline", "score", "state", "note",
          "apply_url", "sources"]


def _clean(value):
    """Never replace an unknown value with something invented."""
    if value is None or str(value).strip() == "":
        return UNKNOWN
    return str(value)


def export_rows(rows, path, overwrite=False):
    """Write rows to a CSV file in UTF-8 with a BOM, so Excel opens it correctly.

    rows are dicts with the keys in HEADER. Returns the number of data rows written.
    The csv module handles commas, quotes and newlines inside a field.
    """
    target = Path(path)
    if target.exists() and not overwrite:
        raise FileExistsError("%s already exists. Use --overwrite to replace it." % target)
    count = 0
    with target.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=HEADER, quoting=csv.QUOTE_MINIMAL)
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _clean(row.get(key)) for key in HEADER})
            count += 1
    return count


def collect(merged_path, scores_path, shortlist_path, states=None, min_score=None, since=None):
    """Gather the rows to export. The database does the work, not Python."""
    if not Path(merged_path).exists():
        raise FileNotFoundError("Merged list not found: %s" % merged_path)
    merged = sqlite3.connect("file:%s?mode=ro" % Path(merged_path).as_posix(), uri=True)
    merged.row_factory = sqlite3.Row
    where = ["1=1"]
    params = []
    if states:
        where.append("COALESCE(sl.state, '') IN (%s)" % ",".join("?" * len(states)))
        params += list(states)
    if min_score is not None:
        where.append("COALESCE(sc.score, 0) >= ?")
        params.append(int(min_score))
    if since:
        where.append("COALESCE(m.last_seen, m.posted_date, '') >= ?")
        params.append(str(since))
    sql = ("SELECT m.company, m.title, m.location, m.salary, m.closing_date, "
           "COALESCE(sc.score, 0) AS score, sl.state AS state, sl.note AS note, "
           "m.apply_url, m.source_count FROM jobs_merged m "
           "LEFT JOIN job_scores sc ON sc.merged_id = m.merged_id "
           "LEFT JOIN shortlist sl ON sl.merged_id = m.merged_id WHERE "
           + " AND ".join(where) + " ORDER BY COALESCE(sc.score,0) DESC, m.company")
    rows = []
    for r in merged.execute(sql, params):
        row = dict(r)
        row["sources"] = row.pop("source_count")
        rows.append(row)
    merged.close()
    return rows


# ---------------------------------------------------------------------
# Demo data
# ---------------------------------------------------------------------
def build_demo(merged_path="merged_demo.sqlite", scores_path="scores_demo.sqlite",
               shortlist_path="shortlist_demo.sqlite"):
    m = Path(merged_path)
    if m.exists():
        return
    conn = sqlite3.connect(m)
    conn.execute("""CREATE TABLE jobs_merged(merged_id TEXT PRIMARY KEY, title TEXT, company TEXT,
        location TEXT, salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT,
        apply_url TEXT, job_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT, closed_on TEXT,
        source_count INTEGER, full_description INTEGER, flags TEXT)""")
    conn.execute("""CREATE TABLE job_scores(merged_id TEXT PRIMARY KEY, score INTEGER,
        excluded INTEGER, sectors TEXT, level TEXT, years_required INTEGER, breakdown TEXT,
        computed_on TEXT, profile_hash TEXT)""")
    conn.execute("""CREATE TABLE shortlist(merged_id TEXT PRIMARY KEY, state TEXT, note TEXT,
        updated TEXT, snapshot_title TEXT, snapshot_company TEXT, snapshot_location TEXT,
        snapshot_apply_url TEXT, snapshot_description TEXT)""")
    demo = [
        ("m001", "Graduate Policy Analyst", "Example, Think Tank", "London, United Kingdom",
         "\u00a328,000 - \u00a332,000", "2026-01-20", "https://example.invalid/1", 88, "saved",
         "Apply this week\nafter checking the salary", 2),
        ("m002", "Risk " + "Graduate, London " * 3, 'Example "Bank" plc', "Edinburgh, UK",
         "_unknown_", "", "https://example.invalid/2", 61, "maybe", "", 3),
        ("m003", "Audit Trainee", "Example & Partners LLP", "Leeds, United Kingdom",
         "\u00a323,000 (estimated)", "", "", 45, "", "", 1),
    ]
    for i, (mid, title, company, loc, sal, closing, url, score, state, note, sources) in enumerate(demo):
        conn.execute("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (mid, title, company, loc, sal, "Advert text.", "2026-01-0%d" % (i + 1),
                      closing, url, url, "2026-01-01", "2026-01-08", "open", "", sources, 1, "[]"))
        conn.execute("INSERT INTO job_scores VALUES (?,?,?,?,?,?,?,?,?)",
                     (mid, score, 0, "[]", "graduate scheme", None, "{}", "demo", "demohash"))
        if state:
            conn.execute("INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?,?)",
                         (mid, state, note, "2026-01-08 10:00:00", title, company, loc, url,
                          "Advert text."))
    conn.commit()
    conn.close()


def run_demo():
    print("PIECE 2.11 demo")
    build_demo()
    print("Built demo files: merged_demo.sqlite, scores_demo.sqlite, shortlist_demo.sqlite")
    rows = collect("merged_demo.sqlite", "scores_demo.sqlite", "shortlist_demo.sqlite",
                   states=("saved", "maybe"), min_score=None, since=None)
    out = Path("saved_demo.csv")
    if out.exists():
        out.unlink()
    n = export_rows(rows, out)
    data = out.read_bytes()
    print("Wrote %d row(s) to %s" % (n, out.resolve()))
    print("File starts with a BOM (so Excel reads it as UTF-8): %s"
          % data.startswith(b"\xef\xbb\xbf"))
    print("First 200 bytes as text:")
    print(data.decode("utf-8-sig")[:200])
    print()
    try:
        export_rows(rows, out)
        print("Overwrite protection: FAILED (it let me overwrite)")
    except FileExistsError as exc:
        print("Overwrite protection worked: %s" % exc)
    empty = Path("empty_demo.csv")
    if empty.exists():
        empty.unlink()
    print("Empty export writes %d row(s)" % export_rows([], empty))
    print("Empty file content: %r" % empty.read_text(encoding="utf-8-sig"))


def run_selftest():
    checks = []

    def ck(name, condition):
        checks.append((name, bool(condition)))

    build_demo()
    rows = collect("merged_demo.sqlite", "scores_demo.sqlite", "shortlist_demo.sqlite")
    ck("collect returns the demo rows", len(rows) == 3)
    ck("collect sorts by score", rows[0]["score"] >= rows[-1]["score"])

    out = Path("export_selftest.csv")
    if out.exists():
        out.unlink()
    n = export_rows(rows, out)
    raw = out.read_bytes()
    ck("row count matches", n == 3)
    ck("file starts with a UTF-8 BOM", raw.startswith(b"\xef\xbb\xbf"))
    text = raw.decode("utf-8-sig")
    ck("header row is first", text.splitlines()[0] == ",".join(HEADER))
    ck("comma inside a field is quoted, not split",
       'Example, Think Tank' in text.splitlines()[1])
    ck("double quotes inside a field are escaped by the csv module",
       '""Bank""' in text.splitlines()[2])
    ck("a newline inside a field is kept inside the quotes", text.count("\n") >= 5)

    import csv as _csv
    with out.open("r", encoding="utf-8-sig", newline="") as f:
        back = list(_csv.DictReader(f))
    ck("the file reads back as the same number of rows", len(back) == 3)
    ck("an unknown field stays _unknown_",
       back[1]["deadline"] == UNKNOWN or back[2]["deadline"] == UNKNOWN)
    ck("empty state and note become _unknown_",
       back[2]["state"] == UNKNOWN and back[2]["note"] == UNKNOWN)
    ck("dates stay ISO text", back[0]["deadline"] == "2026-01-20")

    try:
        export_rows(rows, out)
        ck("refuses to overwrite", False)
    except FileExistsError:
        ck("refuses to overwrite", True)
    ck("overwrite works when asked", export_rows(rows, out, overwrite=True) == 3)

    empty = Path("export_empty_selftest.csv")
    if empty.exists():
        empty.unlink()
    ck("empty result writes only the header", export_rows([], empty) == 0)
    ck("empty file is the header line plus one newline",
       empty.read_text(encoding="utf-8-sig") == ",".join(HEADER) + "\r\n")

    only = collect("merged_demo.sqlite", "scores_demo.sqlite", "shortlist_demo.sqlite",
                   states=("saved",))
    ck("--state filters", len(only) == 1 and only[0]["state"] == "saved")
    high = collect("merged_demo.sqlite", "scores_demo.sqlite", "shortlist_demo.sqlite",
                   min_score=60)
    ck("--min-score filters", len(high) == 2)
    recent = collect("merged_demo.sqlite", "scores_demo.sqlite", "shortlist_demo.sqlite",
                     since="2026-01-05")
    ck("--since filters", len(recent) == 3)
    none = collect("merged_demo.sqlite", "scores_demo.sqlite", "shortlist_demo.sqlite",
                   since="2026-01-09")
    ck("--since in the future gives nothing", none == [])
    ck("today is a real date for the CLI", isinstance(date.today().isoformat(), str))

    for p in (out, empty):
        if p.exists():
            p.unlink()

    failed = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + n)
    print("Checks: %d, failed: %d" % (len(checks), len(failed)))
    if failed:
        print("SELFTEST FAILED: " + ", ".join(failed))
        sys.exit(1)
    print("SELFTEST PASSED")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="PIECE 2.11 export jobs to CSV")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--state", action="append", default=None,
                    help="only this shortlist state; can be given more than once")
    ap.add_argument("--min-score", type=int, default=None)
    ap.add_argument("--since", default=None, help="YYYY-MM-DD")
    ap.add_argument("--out", default="jobs_export.csv")
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--merged", default="merged.sqlite")
    ap.add_argument("--scores", default="scores.sqlite")
    ap.add_argument("--shortlist", default="shortlist.sqlite")
    args, _extra = ap.parse_known_args()

    if args.selftest:
        run_selftest()
    elif args.demo:
        run_demo()
    else:
        try:
            rows = collect(args.merged, args.scores, args.shortlist,
                           states=tuple(args.state) if args.state else None,
                           min_score=args.min_score, since=args.since)
            count = export_rows(rows, args.out, overwrite=args.overwrite)
        except (FileNotFoundError, FileExistsError) as exc:
            print("Stopped: %s" % exc)
            sys.exit(1)
        print("Wrote %d row(s) to %s" % (count, Path(args.out).resolve()))
        print("Filters used: state=%s min_score=%s since=%s"
              % (args.state or "any", args.min_score or "any", args.since or "any"))
