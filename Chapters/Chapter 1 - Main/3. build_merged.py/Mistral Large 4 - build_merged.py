"""
=====================================================================
PIECE 1.3  -  CHAPTER 1: FINDING
REQUIREMENT: Read all source databases (read-only) and build the one merged list (merged.sqlite with jobs_merged + merged_sources).
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python build_merged.py --demo     |     python build_merged.py --selftest
Depends on: 1.1 (normalise.py), 1.2 (find_duplicates.py)
=====================================================================
"""

import json
import sqlite3
import sys
import tempfile
import time
from datetime import date
from pathlib import Path

from normalise import UNKNOWN
from find_duplicates import find_groups, group_id, best_member, is_redirect_link

BASE = Path(__file__).resolve().parent

# (source name, path to its sqlite file) - EDIT the paths for your real data.
SOURCES = [
    ("ats", BASE / "ats" / "ats.sqlite"),
    ("reed", BASE / "reed" / "reed.sqlite"),
    ("adzuna", BASE / "adzuna" / "adzuna.sqlite"),
    ("jooble", BASE / "jooble" / "jooble.sqlite"),
    ("prospects", BASE / "prospects" / "prospects_jobs.sqlite"),
    ("totaljobs", BASE / "totaljobs" / "totaljobs.sqlite"),
]

JOBS_COLS = ["job_id", "source", "title", "company", "location", "salary",
             "description", "posted_date", "closing_date", "job_url",
             "apply_url", "raw_record"]


def read_source(name, path):
    """Open ONE source file READ-ONLY (we must never change source data)
    and return its rows as dicts. A missing file is a warning, not an error."""
    p = Path(path)
    if not p.exists():
        print(f"  WARNING: source file missing, skipped: {p}")
        return []
    conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True)  # mode=ro = read-only
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("SELECT * FROM jobs").fetchall()
    except sqlite3.Error as e:
        print(f"  WARNING: could not read {p}: {e}")
        return []
    finally:
        conn.close()
    out = []
    for r in rows:
        d = {}
        for c in JOBS_COLS:
            v = r[c] if c in r.keys() else None
            d[c] = "" if v is None else str(v)
        d["source"] = name  # trust our own SOURCES list for the source name
        out.append(d)
    return out


def build_merged(sources, out_db):
    """Read every source, group duplicates (piece 1.2), write merged.sqlite.
    Safe to run again and again: merged_id is the key, existing rows keep
    their first_seen, everything else is updated. Nothing is ever deleted."""
    t0 = time.perf_counter()
    all_jobs = []
    per_source = {}
    for name, path in sources:
        rows = read_source(name, path)
        per_source[name] = len(rows)
        all_jobs.extend(rows)
    print(f"Read {len(all_jobs)} rows total: "
          + ", ".join(f"{k}={v}" for k, v in per_source.items()))

    groups = find_groups(all_jobs)
    multi = sum(1 for g in groups if len({m["source"] for m in g.members}) > 1)
    print(f"Groups: {len(groups)} total, {multi} with more than one source")

    today = date.today().isoformat()
    conn = sqlite3.connect(out_db)
    conn.execute("""CREATE TABLE IF NOT EXISTS jobs_merged(
        merged_id TEXT PRIMARY KEY, title TEXT, company TEXT, location TEXT,
        salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT,
        apply_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT,
        closed_on TEXT, source_count INTEGER, full_description INTEGER, flags TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS merged_sources(
        merged_id TEXT, source TEXT, job_id TEXT, job_url TEXT,
        apply_url TEXT, last_seen TEXT)""")

    job_rows = []
    src_rows = []
    for g in groups:
        best = best_member(g)
        mid = group_id(g)
        # main fields come from the best member only (never mixed between jobs)
        title = best.get("title") or UNKNOWN
        company = best.get("company") or UNKNOWN
        description = best.get("description") or UNKNOWN
        location = (best.get("location") or "").strip()
        salary = (best.get("salary") or "").strip()
        apply_url = (best.get("apply_url") or "").strip()
        # fill _unknown_/empty gaps for these three fields ONLY, from other members
        if salary in ("", UNKNOWN):
            for m in g.members:
                v = (m.get("salary") or "").strip()
                if v and v != UNKNOWN:
                    salary = v
                    break
        if location in ("", UNKNOWN):
            for m in g.members:
                v = (m.get("location") or "").strip()
                if v and v != UNKNOWN:
                    location = v
                    break
        if apply_url in ("", UNKNOWN):
            for m in g.members:
                v = (m.get("apply_url") or "").strip()
                if v and v != UNKNOWN:
                    apply_url = v
                    break
        # prefer a real employer apply link over a redirect link
        if is_redirect_link(apply_url):
            for m in g.members:
                v = (m.get("apply_url") or "").strip()
                if v and v != UNKNOWN and not is_redirect_link(v):
                    apply_url = v
                    break
        if location == "":
            location = UNKNOWN
        if salary == "":
            salary = UNKNOWN
        if apply_url == "":
            apply_url = UNKNOWN
        # earliest posted date across members, latest closing date across members
        posted = min([m.get("posted_date") for m in g.members if m.get("posted_date")], default="")
        closing = max([m.get("closing_date") for m in g.members if m.get("closing_date")], default="")
        source_count = len({m["source"] for m in g.members})
        # full text only if long AND the source is not a snippet-only source
        full_desc = 1 if (len(description) > 600 and best.get("source") not in ("adzuna", "jooble")) else 0
        # lifecycle fields are piece 1.4's job and flags are piece 1.5's job;
        # set safe defaults here and say so out loud
        job_rows.append((mid, title, company, location, salary, description,
                         posted, closing, apply_url, today, today,
                         "unknown", "", source_count, full_desc, "[]"))
        for m in g.members:
            src_rows.append((mid, m["source"], m.get("job_id") or "",
                             m.get("job_url") or "", m.get("apply_url") or "", today))

    # one transaction + executemany: fast even for 50,000 rows
    with conn:
        conn.executemany("""INSERT INTO jobs_merged(
            merged_id, title, company, location, salary, description, posted_date,
            closing_date, apply_url, first_seen, last_seen, status, closed_on,
            source_count, full_description, flags)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            ON CONFLICT(merged_id) DO UPDATE SET
              title=excluded.title, company=excluded.company, location=excluded.location,
              salary=excluded.salary, description=excluded.description,
              posted_date=excluded.posted_date, closing_date=excluded.closing_date,
              apply_url=excluded.apply_url,
              first_seen=jobs_merged.first_seen,   -- first_seen never changes
              last_seen=excluded.last_seen, status=excluded.status,
              closed_on=excluded.closed_on, source_count=excluded.source_count,
              full_description=excluded.full_description, flags=excluded.flags""",
            job_rows)
        mids = [(r[0],) for r in job_rows]
        conn.executemany("DELETE FROM merged_sources WHERE merged_id=?", mids)
        conn.executemany("INSERT OR REPLACE INTO merged_sources VALUES (?,?,?,?,?,?)", src_rows)
    print(f"Wrote {len(job_rows)} merged rows and {len(src_rows)} source rows to {out_db}")
    print(f"Done in {time.perf_counter() - t0:.2f}s")
    print("NOTE: first_seen/last_seen set to today, status='unknown', flags='[]' "
          "because pieces 1.4 (lifecycle) and 1.5 (flags) are separate pieces.")
    conn.close()
    return len(job_rows)


# ------------------------------------------------------------------
# demo / selftest: build three tiny FAKE source databases in a temp
# folder, with overlapping jobs, then run the real build on them.
# ------------------------------------------------------------------
JOBS_SCHEMA = """CREATE TABLE jobs(
    job_id TEXT, source TEXT, title TEXT, company TEXT, location TEXT,
    salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT,
    job_url TEXT, apply_url TEXT, raw_record TEXT, PRIMARY KEY(source, job_id))"""


def _make_source(path, rows):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute(JOBS_SCHEMA)
    conn.executemany("INSERT INTO jobs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    conn.commit()
    conn.close()


def _demo_sources(tmp):
    """Three fake sources; the Barclays job exists in all three."""
    long_desc = "Work on real deals with real clients. " * 30
    ats = tmp / "ats" / "ats.sqlite"
    reed = tmp / "reed" / "reed.sqlite"
    adz = tmp / "adzuna" / "adzuna.sqlite"
    _make_source(ats, [(
        "g1", "ats", "Graduate Analyst", "Barclays Bank PLC", "London, United Kingdom",
        "_unknown_", long_desc, "2026-01-02", "", "https://x/1",
        "https://apply.barclays.com/g1?gh_src=ats", "")])
    _make_source(reed, [
        ("r1", "reed", "Graduate Analyst (m/f/d) - London", "Barclays", "London",
         "£30,000", "short snippet", "2026-01-05", "", "https://x/2",
         "https://apply.barclays.com/g1?utm_source=reed", ""),
        ("r2", "reed", "Analyst", "Acme Ltd", "Manchester", "£28,000",
         "A normal length description for a different job.", "2026-01-03", "",
         "https://x/3", "https://acme.example.com/jobs/9", "")])
    _make_source(adz, [(
        "a1", "adzuna", "Graduate Analyst - London", "Barclays", "London, UK",
        "_unknown_", "tiny snippet", "2026-01-04", "", "https://x/4",
        "https://www.adzuna.co.uk/jobs/land/abc", "")])
    return [("ats", ats), ("reed", reed), ("adzuna", adz), ("ghost", tmp / "nope.sqlite")]


def demo():
    print("=== PIECE 1.3 DEMO (build_merged.py) ===")
    tmp = Path(tempfile.mkdtemp(prefix="piece13_demo_"))
    out = tmp / "merged.sqlite"
    build_merged(_demo_sources(tmp), out)
    conn = sqlite3.connect(out)
    conn.row_factory = sqlite3.Row
    print("--- first 5 merged rows ---")
    for r in conn.execute("SELECT * FROM jobs_merged LIMIT 5"):
        print(dict(r))
    print("--- merged_sources ---")
    for r in conn.execute("SELECT * FROM merged_sources"):
        print(dict(r))
    conn.close()


def selftest():
    tmp = Path(tempfile.mkdtemp(prefix="piece13_test_"))
    sources = _demo_sources(tmp)  # includes one missing file on purpose
    out = tmp / "merged.sqlite"
    build_merged(sources, out)
    conn = sqlite3.connect(out)
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM jobs_merged").fetchall()
    # the same job in all three sources becomes ONE row with source_count == 3
    barclays = [r for r in rows if r["company"] and "Barclays" in r["company"]]
    assert len(barclays) == 1, "expected one merged Barclays row"
    assert barclays[0]["source_count"] == 3
    # _unknown_ gap filling: best member (ats, longest desc) had salary _unknown_, reed had a real one
    assert barclays[0]["salary"] == "£30,000", "gap fill failed"
    # earliest posted_date wins
    assert barclays[0]["posted_date"] == "2026-01-02"
    # apply_url prefers the real employer link over the adzuna redirect link
    assert "apply.barclays.com" in barclays[0]["apply_url"]
    # merged_sources has one row per member
    n = conn.execute("SELECT COUNT(*) c FROM merged_sources WHERE merged_id=?",
                     (barclays[0]["merged_id"],)).fetchone()["c"]
    assert n == 3
    # full_description: ats job has a long description -> 1; adzuna-only would be 0
    assert barclays[0]["full_description"] == 1
    acme = [r for r in rows if r["company"] and "Acme" in r["company"]][0]
    assert acme["source_count"] == 1 and acme["full_description"] == 0
    # missing source file did not crash (we got here), rows exist
    assert len(rows) >= 2
    # re-running does not change the row count
    build_merged(sources, out)
    n2 = conn.execute("SELECT COUNT(*) c FROM jobs_merged").fetchone()["c"]
    assert n2 == len(rows), "re-run changed row count"
    conn.close()
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        print("Building merged.sqlite from SOURCES list at the top of the file...")
        build_merged(SOURCES, BASE / "merged.sqlite")
        print("Run with --demo or --selftest to use fake data instead.")
