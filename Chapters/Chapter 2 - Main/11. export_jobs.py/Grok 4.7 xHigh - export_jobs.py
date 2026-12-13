"""
=====================================================================
PIECE 2.11  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Export a filtered view or my shortlist to CSV
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python export_jobs.py --demo     |     python export_jobs.py --selftest
Depends on: nothing
=====================================================================

What this piece does: writes a list of jobs to a CSV file that Excel can
open, with a header row and quoted fields.

What it deliberately does NOT do: it does not change the shortlist, it
does not score jobs, and it does not overwrite an existing file unless
you pass --overwrite.
"""

import argparse
import csv
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Column order is fixed so a later tool can rely on it.
COLUMNS = [
    "company",
    "title",
    "location",
    "salary",
    "deadline",
    "score",
    "state",
    "note",
    "apply_url",
    "sources",
]


def _cell(column, value):
    """
    Keep _unknown_ as _unknown_. Do not invent a value.
    An empty deadline stays empty, because an unknown date is "" in this project.
    Other missing text becomes _unknown_.
    """
    if column == "deadline":
        if value is None:
            return ""
        return str(value)
    if value is None or value == "":
        return "_unknown_"
    return str(value)


def filter_rows(rows, states=None, min_score=None, since=""):
    """
    Keep rows that match the optional filters.
    since compares posted_date. A row with no posted_date is left out,
    because this piece will not guess whether it is new enough.
    """
    chosen = []
    wanted_states = set(states or [])
    for row in rows:
        if wanted_states and row.get("state") not in wanted_states:
            continue
        if min_score is not None:
            try:
                score = int(row.get("score"))
            except (TypeError, ValueError):
                continue
            if score < int(min_score):
                continue
        if since:
            posted = str(row.get("posted_date") or "")
            if not posted or posted < since:
                continue
        chosen.append(row)
    return chosen


def export_rows(rows, path, overwrite=False):
    """
    Write rows to CSV in UTF-8 with a BOM, so Excel opens the accents correctly.
    Raises FileExistsError if the file is already there and overwrite is false.
    Returns how many data rows were written (the header is not counted).
    """
    file_path = Path(path)
    if file_path.exists() and not overwrite:
        raise FileExistsError(
            "Refusing to overwrite %s. Pass --overwrite if you mean to replace it." % file_path
        )
    file_path.parent.mkdir(parents=True, exist_ok=True)
    # utf-8-sig writes the BOM. newline="" lets the csv module own the line endings.
    with file_path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=COLUMNS,
            extrasaction="ignore",
            quoting=csv.QUOTE_MINIMAL,
        )
        writer.writeheader()
        count = 0
        for row in rows:
            writer.writerow({column: _cell(column, row.get(column)) for column in COLUMNS})
            count += 1
    return count


def sample_rows():
    """Obviously fake rows for the demo and the self-test."""
    return [
        {
            "company": "Example Bank",
            "title": "Graduate Analyst",
            "location": "London, United Kingdom",
            "salary": "£32,000",
            "deadline": "2026-05-20",
            "score": 82,
            "state": "saved",
            "note": "Alex Example would apply",
            "apply_url": "https://example.invalid/bank",
            "sources": "reed; adzuna",
            "posted_date": "2026-04-02",
        },
        {
            "company": "Example Think Tank",
            "title": 'Policy Intern, "research"',
            "location": "Edinburgh",
            "salary": "_unknown_",
            "deadline": "",
            "score": 61,
            "state": "maybe",
            "note": "He said \"check this\",\nthen left it.",
            "apply_url": "https://example.invalid/policy",
            "sources": "ats",
            "posted_date": "2026-03-01",
        },
        {
            "company": "Blocked Recruiters Ltd",
            "title": "Unpaid internship",
            "location": "New York, NY, United States",
            "salary": "Competitive",
            "deadline": "2026-04-01",
            "score": 0,
            "state": "ignored",
            "note": "",
            "apply_url": "https://example.invalid/no",
            "sources": "jooble",
            "posted_date": "2026-01-15",
        },
    ]


def run_demo(out_path=None, states=None, min_score=None, since="", overwrite=False):
    folder = HERE / "demo_2_11"
    folder.mkdir(exist_ok=True)
    path = Path(out_path) if out_path else folder / "saved_demo.csv"
    if path.exists() and not out_path and not overwrite:
        # The demo's own default file may be replaced so the demo can be run twice.
        path.unlink()
        overwrite = True
    rows = filter_rows(sample_rows(), states=states or ["saved", "maybe"], min_score=min_score, since=since)
    count = export_rows(rows, path, overwrite=overwrite or not path.exists())
    print("PIECE 2.11 demo - export jobs")
    print("Wrote %s data rows to %s" % (count, path))
    print("The file starts with a UTF-8 BOM so Excel reads it as Unicode.")
    print("These are fake rows. A real export reads shortlist.sqlite if you do not pass --demo.")
    print("")
    print("Assumptions:")
    print("- Missing text becomes _unknown_. An empty deadline stays empty.")
    print("- --since uses posted_date. Rows with no posted_date are left out of a since filter.")
    print("- sources is a text field the caller fills, often a semicolon-separated list.")
    print("- This demo does not read a real database.")
    return count


def run_selftest():
    import tempfile
    folder = Path(tempfile.mkdtemp(prefix="piece_2_11_"))
    try:
        path = folder / "out.csv"
        rows = sample_rows()
        count = export_rows(rows[:1], path, overwrite=False)
        assert count == 1, "returns the number of data rows"
        raw = path.read_bytes()
        assert raw.startswith(b"\xef\xbb\xbf"), "BOM present"
        text = raw.decode("utf-8-sig")
        assert text.splitlines()[0] == ",".join(COLUMNS), "header row"

        # Commas, quotes and newlines must be quoted by the csv module, not broken apart.
        tricky = folder / "tricky.csv"
        export_rows([{
            "company": "Example, Bank",
            "title": 'She said "hello"',
            "location": "London",
            "salary": "_unknown_",
            "deadline": "",
            "score": 10,
            "state": "saved",
            "note": "line one\nline two",
            "apply_url": "https://example.invalid/x",
            "sources": "reed",
        }], tricky, overwrite=False)
        with tricky.open("r", encoding="utf-8-sig", newline="") as handle:
            read_back = list(csv.DictReader(handle))
        assert len(read_back) == 1, "one data row read back"
        assert read_back[0]["company"] == "Example, Bank", "quoting keeps the comma inside the field"
        assert read_back[0]["title"] == 'She said "hello"', "quoting keeps the quote"
        assert read_back[0]["note"] == "line one\nline two", "quoting keeps the newline"
        assert read_back[0]["salary"] == "_unknown_", "unknown stays _unknown_"
        assert read_back[0]["deadline"] == "", "empty deadline stays empty"

        try:
            export_rows(rows, tricky, overwrite=False)
            raise AssertionError("overwrite should have been refused")
        except FileExistsError:
            pass
        # The refused write must leave the original row in place.
        with tricky.open("r", encoding="utf-8-sig", newline="") as handle:
            still = list(csv.DictReader(handle))
        assert len(still) == 1 and still[0]["company"] == "Example, Bank", "overwrite protection"

        replaced = export_rows([], tricky, overwrite=True)
        assert replaced == 0, "empty result writes no data rows"
        empty_text = tricky.read_text(encoding="utf-8-sig")
        assert empty_text.strip() == ",".join(COLUMNS), "empty result writes only the header"

        saved = filter_rows(sample_rows(), states=["saved"], min_score=80, since="2026-04-01")
        assert len(saved) == 1 and saved[0]["company"] == "Example Bank", "state, score and since filters"
        none = filter_rows(sample_rows(), states=["saved"], since="2026-12-01")
        assert none == [], "since filter can exclude every row"
    except AssertionError as error:
        print("SELFTEST FAILED: " + str(error))
        sys.exit(1)
    print("SELFTEST PASSED")


def _build_parser():
    parser = argparse.ArgumentParser(
        description="PIECE 2.11 - export jobs to CSV. This is one stand-alone piece, not an app.",
    )
    parser.add_argument("--state", action="append", default=[], help="State to include. Repeat for more than one.")
    parser.add_argument("--min-score", type=int, default=None, dest="min_score")
    parser.add_argument("--since", default="", help="Keep rows posted on or after this ISO date.")
    parser.add_argument("--out", default="", help="Output CSV path.")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    return parser


def _connect_ro(path):
    """Open a SQLite file read-only. Used for a real export, never for --demo."""
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def read_shortlist_export(folder=None):
    """
    Read my shortlist, and fill in live job fields when the merged list still has them.
    Returns None if shortlist.sqlite is not next to this script.
    """
    folder = Path(folder) if folder else HERE
    shortlist_path = folder / "shortlist.sqlite"
    if not shortlist_path.exists():
        return None
    conn = _connect_ro(shortlist_path)
    merged_path = folder / "merged.sqlite"
    scores_path = folder / "scores.sqlite"
    merged = {}
    sources = {}
    scores = {}
    if merged_path.exists():
        merged_conn = _connect_ro(merged_path)
        for row in merged_conn.execute("SELECT * FROM jobs_merged"):
            merged[row["merged_id"]] = dict(row)
        try:
            for row in merged_conn.execute(
                "SELECT merged_id, source FROM merged_sources ORDER BY source"
            ):
                sources.setdefault(row["merged_id"], []).append(row["source"])
        except sqlite3.Error:
            pass
        merged_conn.close()
    if scores_path.exists():
        scores_conn = _connect_ro(scores_path)
        try:
            for row in scores_conn.execute("SELECT merged_id, score FROM job_scores"):
                scores[row["merged_id"]] = row["score"]
        except sqlite3.Error:
            pass
        scores_conn.close()
    rows = []
    for row in conn.execute("SELECT * FROM shortlist"):
        live = merged.get(row["merged_id"], {})
        source_names = sources.get(row["merged_id"]) or []
        rows.append({
            "company": live.get("company") or row["snapshot_company"] or "_unknown_",
            "title": live.get("title") or row["snapshot_title"] or "_unknown_",
            "location": live.get("location") or row["snapshot_location"] or "_unknown_",
            "salary": live.get("salary") or "_unknown_",
            "deadline": live.get("closing_date") or "",
            "score": scores.get(row["merged_id"], ""),
            "state": row["state"],
            "note": row["note"],
            "apply_url": live.get("apply_url") or row["snapshot_apply_url"] or "_unknown_",
            "sources": "; ".join(source_names) if source_names else "_unknown_",
            "posted_date": live.get("posted_date") or "",
        })
    conn.close()
    return rows


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.selftest:
        run_selftest()
        return
    if args.demo:
        try:
            run_demo(
                out_path=args.out or None,
                states=args.state or None,
                min_score=args.min_score,
                since=args.since,
                overwrite=args.overwrite,
            )
        except FileExistsError as error:
            print(str(error))
            sys.exit(2)
        return
    if not args.out:
        print("PIECE 2.11 export jobs. This file is one stand-alone piece, not an app.")
        print("Demo:      python export_jobs.py --demo")
        print("Self-test: python export_jobs.py --selftest")
        print("Export:    python export_jobs.py --state saved --out saved.csv")
        return
    loaded = read_shortlist_export(HERE)
    if loaded is None:
        print("No shortlist.sqlite next to this script, so there is nothing to export.")
        print("Run python export_jobs.py --demo to write a fake CSV, or point this file at your shortlist later.")
        sys.exit(1)
    rows = filter_rows(loaded, states=args.state, min_score=args.min_score, since=args.since)
    try:
        count = export_rows(rows, args.out, overwrite=args.overwrite)
    except FileExistsError as error:
        print(str(error))
        sys.exit(2)
    print("Wrote %s data rows to %s" % (count, args.out))


if __name__ == "__main__":
    main()
