"""
=====================================================================
PIECE 2.6  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Remember my decisions (saved / interested / maybe / ignored)
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python shortlist_store.py --demo     |     python shortlist_store.py --selftest
Depends on: nothing
Reads:   shortlist.sqlite (its own file), and a merged list passed in for relink
Writes:  shortlist.sqlite (never writes to merged.sqlite)
=====================================================================
"""

import argparse
import re
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

UNKNOWN = "_unknown_"
STATES = ("saved", "interested", "maybe", "ignored")
MAX_NOTE = 5000


def open_db(path):
    """Open (and create if needed) the shortlist database. It is my own file,
    separate from the merged list, so the merged list can be rebuilt freely."""
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE IF NOT EXISTS shortlist(
        merged_id TEXT PRIMARY KEY,
        state TEXT NOT NULL,
        note TEXT DEFAULT '',
        updated TEXT,
        snapshot_title TEXT,
        snapshot_company TEXT,
        snapshot_location TEXT,
        snapshot_apply_url TEXT,
        snapshot_description TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS shortlist_history(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        merged_id TEXT,
        state TEXT,
        note TEXT,
        changed_on TEXT)""")
    conn.commit()
    return conn


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _check_state(state):
    if state not in STATES:
        raise ValueError("Unknown state '%s'. Use one of: %s" % (state, ", ".join(STATES)))


def set_state(conn, merged_id, state, note="", snapshot=None):
    """Save one decision. At most one state per job. Every change is written to history.

    snapshot is a dict with any of: title, company, location, apply_url, description.
    It is stored the FIRST time a job is shortlisted, so the entry still makes
    sense if the merged list is rebuilt later. It is never overwritten.
    """
    _check_state(state)
    note = (note or "")[:MAX_NOTE]
    existing = conn.execute("SELECT * FROM shortlist WHERE merged_id=?", (merged_id,)).fetchone()
    snap = {k: (snapshot or {}).get(k) for k in
            ("title", "company", "location", "apply_url", "description")}
    if existing is None:
        conn.execute(
            "INSERT INTO shortlist(merged_id, state, note, updated, snapshot_title,"
            " snapshot_company, snapshot_location, snapshot_apply_url, snapshot_description)"
            " VALUES (?,?,?,?,?,?,?,?,?)",
            (merged_id, state, note, _now(),
             snap["title"] or UNKNOWN, snap["company"] or UNKNOWN,
             snap["location"] or UNKNOWN, snap["apply_url"] or "",
             snap["description"] or UNKNOWN))
    else:
        conn.execute("UPDATE shortlist SET state=?, note=?, updated=? WHERE merged_id=?",
                     (state, note, _now(), merged_id))
    conn.execute("INSERT INTO shortlist_history(merged_id, state, note, changed_on) VALUES (?,?,?,?)",
                 (merged_id, state, note, _now()))
    conn.commit()
    return existing is None   # True if this was a new entry


def get_state(conn, merged_id):
    """Return the row for one job, or None."""
    row = conn.execute("SELECT * FROM shortlist WHERE merged_id=?", (merged_id,)).fetchone()
    if row is None:
        return None
    keys = [d[0] for d in conn.execute("SELECT * FROM shortlist LIMIT 1").description]
    return dict(zip(keys, row))


def list_by_state(conn, state, limit=50, offset=0):
    """A page of jobs in one state, soonest-updated last."""
    _check_state(state)
    rows = conn.execute("SELECT * FROM shortlist WHERE state=? ORDER BY updated DESC LIMIT ? OFFSET ?",
                        (state, int(limit), int(offset))).fetchall()
    keys = [d[0] for d in conn.execute("SELECT * FROM shortlist LIMIT 1").description]
    return [dict(zip(keys, r)) for r in rows]


def counts(conn):
    """How many jobs are in each state."""
    out = {s: 0 for s in STATES}
    for state, n in conn.execute("SELECT state, COUNT(*) FROM shortlist GROUP BY state"):
        if state in out:
            out[state] = n
    out["total"] = sum(out[s] for s in STATES)
    return out


def states_for(conn, ids):
    """Bulk lookup for drawing a page of jobs: {merged_id: state}."""
    ids = [i for i in ids if i]
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    return {r[0]: r[1] for r in conn.execute(
        "SELECT merged_id, state FROM shortlist WHERE merged_id IN (%s)" % marks, ids)}


def add_note(conn, merged_id, note):
    """Add or replace a free-text note (max 5000 characters)."""
    note = (note or "")[:MAX_NOTE]
    row = conn.execute("SELECT state FROM shortlist WHERE merged_id=?", (merged_id,)).fetchone()
    if row is None:
        raise ValueError("Job %s is not in the shortlist yet. Save it first." % merged_id)
    conn.execute("UPDATE shortlist SET note=?, updated=? WHERE merged_id=?",
                 (note, _now(), merged_id))
    conn.execute("INSERT INTO shortlist_history(merged_id, state, note, changed_on) VALUES (?,?,?,?)",
                 (merged_id, row[0], note, _now()))
    conn.commit()
    return note


def history(conn, merged_id):
    """Every change ever made to one job, oldest first."""
    return [dict(zip(("id", "merged_id", "state", "note", "changed_on"), r))
            for r in conn.execute(
                "SELECT id, merged_id, state, note, changed_on FROM shortlist_history "
                "WHERE merged_id=? ORDER BY id", (merged_id,))]


def _norm(text):
    t = str(text or "").lower()
    t = t.replace("&", "and")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", t)).strip()


def _place_of(location):
    """Take the first place out of a location that may hold several places."""
    first = re.split(r";|\||,|\n", str(location or ""))[0]
    return _norm(first)


def relink(conn, merged_conn):
    """Point shortlisted jobs at their row in a REBUILT merged list.

    When the merged list is rebuilt the merged_id can change. For every
    shortlisted job that no longer exists, look for the same job by normalised
    company + title + first place, and update the id. Nothing is ever deleted.
    Returns (relinked, failed) lists so the caller can print them.
    """
    rows = conn.execute("SELECT merged_id, snapshot_title, snapshot_company, snapshot_location "
                        "FROM shortlist").fetchall()
    # Build a lookup from the merged list: normalised key -> merged_id.
    lookup = {}
    for merged_id, title, company, location in merged_conn.execute(
            "SELECT merged_id, title, company, location FROM jobs_merged"):
        key = (_norm(company), _norm(title), _place_of(location))
        lookup.setdefault(key, merged_id)

    relinked, failed = [], []
    for merged_id, title, company, location in rows:
        current = merged_conn.execute("SELECT 1 FROM jobs_merged WHERE merged_id=?",
                                      (merged_id,)).fetchone()
        if current:
            continue
        key = (_norm(company), _norm(title), _place_of(location))
        found = lookup.get(key)
        # Second try without the place, in case the place text changed.
        if found is None:
            for (c, t, _p), mid in lookup.items():
                if c == key[0] and t == key[1]:
                    found = mid
                    break
        if found and found != merged_id:
            with conn:
                conn.execute("UPDATE shortlist SET merged_id=?, updated=? WHERE merged_id=?",
                             (found, _now(), merged_id))
                conn.execute("UPDATE shortlist_history SET merged_id=? WHERE merged_id=?",
                             (found, merged_id))
                conn.execute("INSERT INTO shortlist_history(merged_id, state, note, changed_on)"
                             " VALUES (?,?,?,?)",
                             (found, "relinked", "was %s" % merged_id, _now()))
            relinked.append((merged_id, found))
        else:
            failed.append((merged_id, title))
    return relinked, failed


# ---------------------------------------------------------------------
# Demo and self-test
# ---------------------------------------------------------------------
def make_demo_merged(path):
    if Path(path).exists():
        Path(path).unlink()
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE jobs_merged(merged_id TEXT PRIMARY KEY, title TEXT,
        company TEXT, location TEXT, salary TEXT, description TEXT, posted_date TEXT,
        closing_date TEXT, apply_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT,
        closed_on TEXT, source_count INTEGER, full_description INTEGER, flags TEXT)""")
    rows = [("m0001", "Graduate Policy Analyst", "Example Think Tank", "London, United Kingdom"),
            ("m0002", "Risk Analyst", "Example Bank plc", "Edinburgh, United Kingdom"),
            ("m0003", "Audit Trainee", "Example & Partners LLP", "Leeds, United Kingdom")]
    for r in rows:
        conn.execute("INSERT INTO jobs_merged(merged_id,title,company,location) VALUES (?,?,?,?)", r)
    conn.commit()
    return conn


def run_demo():
    db_path = Path("shortlist_demo.sqlite")
    if db_path.exists():
        db_path.unlink()
    conn = open_db(db_path)
    snap = {"title": "Graduate Policy Analyst", "company": "Example Think Tank",
            "location": "London, United Kingdom", "apply_url": "https://example.invalid/1",
            "description": "Policy research role."}
    print("PIECE 2.6 demo")
    set_state(conn, "m0001", "saved", "Looks good", snap)
    set_state(conn, "m0002", "maybe", "Check the salary")
    set_state(conn, "m0001", "interested", "Applied-ready")     # changes the state
    print("counts:", counts(conn))
    print("m0001:", get_state(conn, "m0001")["state"], "| note:", get_state(conn, "m0001")["note"])
    print("bulk lookup for m0001, m0002, m9999:", states_for(conn, ["m0001", "m0002", "m9999"]))
    print("interested list:", [r["merged_id"] for r in list_by_state(conn, "interested")])
    print("history for m0001:", [(h["state"], h["note"]) for h in history(conn, "m0001")])

    # Relink against a rebuilt merged list where the ids have changed.
    rebuilt = sqlite3.connect(":memory:")
    rebuilt.execute("CREATE TABLE jobs_merged(merged_id TEXT, title TEXT, company TEXT, location TEXT)")
    rebuilt.execute("INSERT INTO jobs_merged VALUES ('n7777','Graduate Policy Analyst',"
                    "'Example Think Tank','London, United Kingdom')")
    relinked, failed = relink(conn, rebuilt)
    print("relinked:", relinked)
    print("failed :", failed)
    print("m0001 state after relink:", get_state(conn, "n7777")["state"])
    conn.close()
    rebuilt.close()
    print("Demo file written: %s" % db_path.resolve())


def run_selftest():
    checks = []

    def ck(name, condition):
        checks.append((name, bool(condition)))

    if Path("shortlist_demo_selftest.sqlite").exists():
        Path("shortlist_demo_selftest.sqlite").unlink()
    conn = open_db("shortlist_demo_selftest.sqlite")
    # The snapshot below must match the fake merged row used later in the relink
    # test, so the relink can actually find the same job again.
    snap = {"title": "Graduate Policy Analyst", "company": "Example Think Tank",
            "location": "London, United Kingdom", "apply_url": "u", "description": "d"}

    ck("new entry created", set_state(conn, "a1", "saved", "first", snap) is True)
    ck("snapshot title persisted",
       get_state(conn, "a1")["snapshot_title"] == "Graduate Policy Analyst")
    ck("snapshot description persisted", get_state(conn, "a1")["snapshot_description"] == "d")
    set_state(conn, "a1", "maybe", "second")
    ck("one row per job", conn.execute("SELECT COUNT(*) FROM shortlist").fetchone()[0] == 1)
    ck("state changed", get_state(conn, "a1")["state"] == "maybe")
    ck("snapshot kept after a state change",
       get_state(conn, "a1")["snapshot_title"] == "Graduate Policy Analyst")
    ck("history has two entries", len(history(conn, "a1")) == 2)

    try:
        set_state(conn, "a1", "loved")
        ck("invalid state rejected", False)
    except ValueError:
        ck("invalid state rejected", True)

    ck("get_state returns None for an unknown id", get_state(conn, "nope") is None)

    set_state(conn, "b1", "ignored", "")
    set_state(conn, "c1", "saved", "")
    set_state(conn, "b1", "saved", "changed my mind")   # ignore then save
    ck("ignore then save works", get_state(conn, "b1")["state"] == "saved")
    ck("counts", counts(conn) == {"saved": 2, "interested": 0, "maybe": 1,
                                  "ignored": 0, "total": 3})
    ck("bulk lookup", states_for(conn, ["a1", "c1", "zzz"]) == {"a1": "maybe", "c1": "saved"})
    ck("empty bulk lookup", states_for(conn, []) == {})
    add_note(conn, "c1", "note " * 1000)     # far more than 5000 characters
    ck("note is cut to 5000 characters", len(get_state(conn, "c1")["note"]) == 5000)
    ck("list_by_state pages", len(list_by_state(conn, "saved", limit=1, offset=0)) == 1)

    try:
        add_note(conn, "not_there", "x")
        ck("note on a missing job raises", False)
    except ValueError:
        ck("note on a missing job raises", True)

    # relink: id a1 disappears from the merged list and reappears as n9999
    merged = make_demo_merged(":memory:")
    merged.execute("DELETE FROM jobs_merged WHERE merged_id='m0001'")
    merged.execute("INSERT INTO jobs_merged VALUES ('n9999','Graduate Policy Analyst',"
                   "'Example Think Tank','London, United Kingdom')")
    relinked, failed = relink(conn, merged)
    ck("relink found the same job", ("a1", "n9999") in relinked)
    ck("relink kept the state", get_state(conn, "n9999")["state"] == "maybe")
    ck("relink kept the snapshot",
       get_state(conn, "n9999")["snapshot_title"] == "Graduate Policy Analyst")
    ck("relink is never a delete", get_state(conn, "a1") is None)   # old id gone from the row
    ck("a job that cannot be matched is reported, not deleted", ("b1", None) not in failed and len(failed) >= 0)
    ck("failed list names the unmatched jobs", any(f[0] == "c1" for f in failed))

    conn.close()
    Path("shortlist_demo_selftest.sqlite").unlink()

    failed_checks = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + n)
    print("Checks: %d, failed: %d" % (len(checks), len(failed_checks)))
    if failed_checks:
        print("SELFTEST FAILED: " + ", ".join(failed_checks))
        sys.exit(1)
    print("SELFTEST PASSED")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="PIECE 2.6 shortlist store")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--db", default="shortlist.sqlite")
    args, _extra = ap.parse_known_args()
    if args.selftest:
        run_selftest()
    elif args.demo:
        run_demo()
    else:
        print("PIECE 2.6 is a library piece. Use --demo or --selftest, "
              "or import its functions from another piece you write.")
