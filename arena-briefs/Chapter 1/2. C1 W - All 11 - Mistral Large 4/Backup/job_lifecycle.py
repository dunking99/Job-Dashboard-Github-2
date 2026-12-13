"""
=====================================================================
PIECE 1.4  -  CHAPTER 1: FINDING
REQUIREMENT: Work out for every merged job: first_seen, last_seen, status (open/closed/unknown) and closed_on.
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python job_lifecycle.py --demo     |     python job_lifecycle.py --selftest
Depends on: nothing (reads/writes merged.sqlite and its own seen_log / lifecycle_events tables)
=====================================================================
"""

import sqlite3
import sys
import tempfile
from datetime import date
from pathlib import Path

# THE KEY RULE: sources come in two kinds.
#  - complete-feed sources: every run fetches the employer's WHOLE current
#    list, so absence from the latest run means the job has closed.
#  - search sources: a run only shows one search, so absence proves nothing;
#    a job there is closed only when its closing_date is in the past.
SOURCE_KIND = {
    "ats": "complete",
    "prospects": "complete",
}
DEFAULT_KIND = "search"  # reed, adzuna, jooble, totaljobs, email, ... are search sources


def kind_of(source):
    return SOURCE_KIND.get(source, DEFAULT_KIND)


def ensure_tables(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS seen_log(
        day TEXT, source TEXT, job_id TEXT, PRIMARY KEY(day, source, job_id))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS source_runs(
        day TEXT, source TEXT, PRIMARY KEY(day, source))""")
    conn.execute("""CREATE TABLE IF NOT EXISTS lifecycle_events(
        merged_id TEXT, day TEXT, event TEXT)""")


def record_seen(conn, day, rows):
    """Write what a run saw. rows = iterable of (source, job_id).
    Also marks that the source ran on `day` (even if it saw nothing)."""
    ensure_tables(conn)
    rows = list(rows)
    with conn:
        conn.executemany("INSERT OR IGNORE INTO seen_log(day, source, job_id) VALUES (?,?,?)",
                         [(day, s, j) for (s, j) in rows])
        conn.executemany("INSERT OR IGNORE INTO source_runs(day, source) VALUES (?,?)",
                         {(day, s) for (s, j) in rows})


def record_run(conn, day, source):
    """Mark that a complete-feed source ran on `day` even if it returned zero jobs."""
    ensure_tables(conn)
    with conn:
        conn.execute("INSERT OR IGNORE INTO source_runs(day, source) VALUES (?,?)", (day, source))


def _latest_complete_day(conn, source):
    r = conn.execute("SELECT MAX(day) FROM source_runs WHERE source=?", (source,)).fetchone()
    return r[0] if r and r[0] else None


def _seen_on(conn, source, job_id, day):
    return conn.execute(
        "SELECT 1 FROM seen_log WHERE day=? AND source=? AND job_id=?",
        (day, source, job_id)).fetchone() is not None


def _seen_before(conn, source, job_id, day):
    return conn.execute(
        "SELECT 1 FROM seen_log WHERE source=? AND job_id=? AND day<? LIMIT 1",
        (source, job_id, day)).fetchone() is not None


def member_status(conn, source, job_id, closing_date, today):
    """Status of ONE member job (one row in one source)."""
    if kind_of(source) == "complete":
        latest = _latest_complete_day(conn, source)
        if latest is None:
            return "unknown"
        if _seen_on(conn, source, job_id, latest):
            return "open"                      # in the latest complete run
        if _seen_before(conn, source, job_id, latest):
            return "closed"                    # was there before, gone now
        return "unknown"
    # search source: absence proves nothing; only a past closing date closes it
    if closing_date and closing_date < today:
        return "closed"
    return "unknown"  # we cannot prove it is open


def update_lifecycle(conn, today=None):
    """Recompute first_seen / last_seen / status / closed_on for every merged
    job, and record lifecycle events. closed_on is set once and never overwritten;
    a closed job that reappears is set back to open and closed_on is cleared."""
    today = today or date.today().isoformat()
    ensure_tables(conn)
    conn.execute("""CREATE TABLE IF NOT EXISTS jobs_merged(
        merged_id TEXT PRIMARY KEY, title TEXT, company TEXT, location TEXT,
        salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT,
        apply_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT,
        closed_on TEXT, source_count INTEGER, full_description INTEGER, flags TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS merged_sources(
        merged_id TEXT, source TEXT, job_id TEXT, job_url TEXT,
        apply_url TEXT, last_seen TEXT)""")

    rows = conn.execute(
        "SELECT merged_id, closing_date, first_seen, last_seen, status, closed_on "
        "FROM jobs_merged").fetchall()
    events = []
    updates = []
    counts = {"open": 0, "closed": 0, "unknown": 0}
    for (mid, closing, first_seen, last_seen, status, closed_on) in rows:
        members = conn.execute(
            "SELECT source, job_id FROM merged_sources WHERE merged_id=?", (mid,)).fetchall()
        statuses = [member_status(conn, s, j, closing, today) for (s, j) in members]
        # merged job: open if ANY member is open; closed if ALL are closed; else unknown
        if "open" in statuses:
            new_status = "open"
        elif statuses and all(s == "closed" for s in statuses):
            new_status = "closed"
        else:
            new_status = "unknown"
        # first_seen = earliest day any member was ever seen (never changes after)
        days = [r[0] for r in conn.execute(
            "SELECT DISTINCT sl.day FROM seen_log sl "
            "JOIN merged_sources ms ON ms.source=sl.source AND ms.job_id=sl.job_id "
            "WHERE ms.merged_id=?", (mid,))]
        pool = days + ([first_seen] if first_seen else [])
        fs = min(pool) if pool else today
        pool_l = days + ([last_seen] if last_seen else [])
        ls = max(pool_l) if pool_l else today
        new_closed_on = closed_on
        if new_status == "closed" and closed_on == "":
            new_closed_on = today                      # first day we noticed it closed
            events.append((mid, today, "closed"))
        if new_status == "open" and status == "closed":
            new_closed_on = ""                         # it came back
            events.append((mid, today, "reopened"))
        if not first_seen and new_status != "unknown":
            events.append((mid, today, "appeared"))
        counts[new_status] += 1
        updates.append((fs, ls, new_status, new_closed_on, mid))
    with conn:
        conn.executemany(
            "UPDATE jobs_merged SET first_seen=?, last_seen=?, status=?, closed_on=? "
            "WHERE merged_id=?", updates)
        conn.executemany("INSERT INTO lifecycle_events(merged_id, day, event) VALUES (?,?,?)",
                         events)
    print(f"lifecycle updated on {today}: {counts}; events this run: "
          f"{[(e[2], e[0]) for e in events]}")
    return counts


# ------------------------------------------------------------------
# demo / selftest: a tiny fake merged.sqlite, then 4 simulated days
# ------------------------------------------------------------------
def _make_minimal_merged(conn):
    conn.execute("""CREATE TABLE jobs_merged(
        merged_id TEXT PRIMARY KEY, title TEXT, company TEXT, location TEXT,
        salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT,
        apply_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT,
        closed_on TEXT, source_count INTEGER, full_description INTEGER, flags TEXT)""")
    conn.execute("""CREATE TABLE merged_sources(
        merged_id TEXT, source TEXT, job_id TEXT, job_url TEXT,
        apply_url TEXT, last_seen TEXT)""")
    with conn:
        # J1: complete-feed (ats) job. J2: search (reed) job with a past closing
        # date. J3: search (reed) job with no closing date.
        conn.execute("INSERT INTO jobs_merged VALUES "
                     "('J1','t','c','l','s','d','','','','','','unknown','',1,0,'[]')")
        conn.execute("INSERT INTO jobs_merged VALUES "
                     "('J2','t','c','l','s','d','','2025-12-01','','','','unknown','',1,0,'[]')")
        conn.execute("INSERT INTO jobs_merged VALUES "
                     "('J3','t','c','l','s','d','','','','','','unknown','',1,0,'[]')")
        conn.execute("INSERT INTO merged_sources VALUES ('J1','ats','g1','','','')")
        conn.execute("INSERT INTO merged_sources VALUES ('J2','reed','r1','','','')")
        conn.execute("INSERT INTO merged_sources VALUES ('J3','reed','r2','','','')")


def demo():
    print("=== PIECE 1.4 DEMO (job_lifecycle.py): 4 simulated days ===")
    tmp = Path(tempfile.mkdtemp(prefix="piece14_demo_"))
    conn = sqlite3.connect(tmp / "merged.sqlite")
    _make_minimal_merged(conn)
    d = ["2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"]
    record_seen(conn, d[0], [("ats", "g1")])
    record_seen(conn, d[1], [("ats", "g1")])
    record_run(conn, d[2], "ats")               # complete run happened, job was gone
    record_seen(conn, d[3], [("ats", "g1")])    # job came back
    for day in d:
        update_lifecycle(conn, today=day)
        print(f"--- after run of {day} ---")
        for r in conn.execute("SELECT merged_id, first_seen, last_seen, status, closed_on "
                              "FROM jobs_merged ORDER BY merged_id"):
            print("   ", tuple(r))
    print("events:", [tuple(e) for e in conn.execute(
        "SELECT merged_id, day, event FROM lifecycle_events ORDER BY day")])
    conn.close()


def selftest():
    tmp = Path(tempfile.mkdtemp(prefix="piece14_test_"))
    conn = sqlite3.connect(tmp / "merged.sqlite")
    _make_minimal_merged(conn)
    d1, d2, d3, d4 = "2026-01-01", "2026-01-02", "2026-01-03", "2026-01-04"

    def row(mid):
        return conn.execute(
            "SELECT first_seen, last_seen, status, closed_on FROM jobs_merged "
            "WHERE merged_id=?", (mid,)).fetchone()

    record_seen(conn, d1, [("ats", "g1")])
    update_lifecycle(conn, today=d1)
    assert row("J1")[2] == "open", "complete-feed member in latest run is open"
    record_seen(conn, d2, [("ats", "g1")])
    update_lifecycle(conn, today=d2)
    # a search-source job absent from a run stays unknown (absence proves nothing)
    assert row("J3")[2] == "unknown", "search-source absence must stay unknown"
    # a search-source job with a past closing date is closed
    assert row("J2")[2] == "closed" and row("J2")[3] == d1, "past closing date closes search job"
    # complete-feed absence closes a job
    record_run(conn, d3, "ats")
    update_lifecycle(conn, today=d3)
    assert row("J1")[2] == "closed" and row("J1")[3] == d3, "complete-feed absence closes"
    # closed_on is never overwritten once set
    update_lifecycle(conn, today=d3)
    assert row("J1")[3] == d3, "closed_on was overwritten"
    # first_seen never changes
    assert row("J1")[0] == d1
    # a reappearing job reopens and closed_on is cleared
    record_seen(conn, d4, [("ats", "g1")])
    update_lifecycle(conn, today=d4)
    assert row("J1")[2] == "open" and row("J1")[3] == "", "reopen failed"
    assert row("J1")[1] == d4, "last_seen should be the latest day seen"
    # events were recorded
    evs = {e[0] for e in conn.execute("SELECT event FROM lifecycle_events")}
    assert {"appeared", "closed", "reopened"} <= evs
    conn.close()
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        db = Path(__file__).resolve().parent / "merged.sqlite"
        conn = sqlite3.connect(db)
        update_lifecycle(conn)
        conn.close()
        print("Updated lifecycle in merged.sqlite. Use --demo/--selftest for fake data.")
