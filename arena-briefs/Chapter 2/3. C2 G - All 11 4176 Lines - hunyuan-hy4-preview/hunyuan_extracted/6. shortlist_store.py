"""
=====================================================================
PIECE 2.6  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: remember my decisions
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python shortlist_store.py --demo     |     python shortlist_store.py --selftest
Depends on: nothing
=====================================================================
"""
BANNER = "PIECE 2.6 | CHAPTER 2: FILTERING AND SHORTLISTING | remember my decisions"
UNKNOWN = "_unknown_"

import datetime
import re
import sqlite3
import sys
import tempfile
from pathlib import Path

STATES = ("saved", "interested", "maybe", "ignored")
NOTE_LIMIT = 5000


def open_store(path):
    """Open (or create) this piece's own file, never the merged list."""
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE IF NOT EXISTS shortlist ("
                 "merged_id TEXT PRIMARY KEY, state TEXT, note TEXT, updated TEXT, "
                 "snapshot_title TEXT, snapshot_company TEXT, snapshot_location TEXT, "
                 "snapshot_apply_url TEXT, snapshot_description TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS shortlist_history ("
                 "merged_id TEXT, state TEXT, note TEXT, changed_on TEXT)")
    conn.commit()
    return conn


def _norm(text):
    """Small local copy of a normaliser: lower case, letters and numbers only."""
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _first_place(location):
    return _norm(str(location or "").split(";")[0].split(",")[0])


def set_state(conn, merged_id, state, note="", snapshot=None):
    """Set one state. First time also saves a snapshot; every change appends history."""
    if state not in STATES:
        raise ValueError("state must be one of " + ", ".join(STATES))
    note = "" if note is None else str(note)
    if len(note) > NOTE_LIMIT:
        raise ValueError("note is longer than " + str(NOTE_LIMIT) + " characters")
    today = datetime.date.today().isoformat()
    existing = conn.execute("SELECT merged_id FROM shortlist WHERE merged_id=?", (merged_id,)).fetchone()
    if existing:
        conn.execute("UPDATE shortlist SET state=?, note=?, updated=? WHERE merged_id=?",
                     (state, note, today, merged_id))
    else:
        s = snapshot or {}
        conn.execute("INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?,?)", (
            merged_id, state, note, today,
            s.get("title") or UNKNOWN, s.get("company") or UNKNOWN,
            s.get("location") or UNKNOWN, s.get("apply_url") or UNKNOWN,
            s.get("description") or UNKNOWN))
    conn.execute("INSERT INTO shortlist_history VALUES (?,?,?,?)",
                 (merged_id, state, note, today))
    conn.commit()
    print("set_state:", merged_id, "->", state, "| note length", len(note))
    return state


def get_state(conn, merged_id):
    row = conn.execute("SELECT * FROM shortlist WHERE merged_id=?", (merged_id,)).fetchone()
    return dict(row) if row else None


def list_by_state(conn, state, limit=100, offset=0):
    if state not in STATES:
        raise ValueError("state must be one of " + ", ".join(STATES))
    rows = conn.execute("SELECT * FROM shortlist WHERE state=? ORDER BY updated DESC, merged_id "
                        "LIMIT ? OFFSET ?", (state, int(limit), int(offset))).fetchall()
    return [dict(r) for r in rows]


def counts(conn):
    out = {s: 0 for s in STATES}
    for row in conn.execute("SELECT state, COUNT(*) AS n FROM shortlist GROUP BY state"):
        out[row["state"]] = row["n"]
    out["total"] = sum(out[s] for s in STATES)
    return out


def states_for(conn, ids):
    """Fast bulk lookup for page rendering. Works with more than 999 ids."""
    result = {}
    id_list = list(dict.fromkeys(ids))
    for start in range(0, len(id_list), 900):
        chunk = id_list[start:start + 900]
        marks = ",".join("?" for _ in chunk)
        for row in conn.execute("SELECT merged_id, state FROM shortlist WHERE merged_id IN (" + marks + ")",
                                chunk):
            result[row["merged_id"]] = row["state"]
    return result


def add_note(conn, merged_id, note):
    """Change only the note. A state must already exist: no state is invented."""
    note = "" if note is None else str(note)
    if len(note) > NOTE_LIMIT:
        raise ValueError("note is longer than " + str(NOTE_LIMIT) + " characters")
    row = get_state(conn, merged_id)
    if not row:
        raise ValueError("No shortlist entry for " + str(merged_id) + "; set a state first")
    today = datetime.date.today().isoformat()
    conn.execute("UPDATE shortlist SET note=?, updated=? WHERE merged_id=?",
                 (note, today, merged_id))
    conn.execute("INSERT INTO shortlist_history VALUES (?,?,?,?)",
                 (merged_id, row["state"], note, today))
    conn.commit()
    print("add_note:", merged_id, "| note length", len(note))
    return note


def relink(conn, merged_conn):
    """Reattach shortlist ids missing after a merged rebuild. Never delete an entry."""
    report = {"relinked": [], "failed": []}
    current = {r[0] for r in merged_conn.execute("SELECT merged_id FROM jobs_merged")}
    candidates = list(merged_conn.execute(
        "SELECT merged_id, company, title, location FROM jobs_merged"))
    for row in conn.execute("SELECT * FROM shortlist").fetchall():
        old = row["merged_id"]
        if old in current:
            continue  # still fine
        want = (_norm(row["snapshot_company"]), _norm(row["snapshot_title"]),
                _first_place(row["snapshot_location"]))
        matches = [c for c in candidates
                   if (_norm(c[1]), _norm(c[2]), _first_place(c[3])) == want]
        if len(matches) == 1:
            new = matches[0][0]
            try:
                with conn:
                    conn.execute("UPDATE shortlist SET merged_id=? WHERE merged_id=?", (new, old))
                    conn.execute("UPDATE shortlist_history SET merged_id=? WHERE merged_id=?", (new, old))
                report["relinked"].append((old, new))
                print("RELINKED:", old, "->", new)
            except sqlite3.IntegrityError:
                report["failed"].append((old, "new id already in the shortlist"))
                print("RELINK FAILED:", old, "new id already in the shortlist")
        else:
            why = "no matching job" if not matches else "more than one matching job"
            report["failed"].append((old, why))
            print("RELINK FAILED:", old, why)
    print("relink report:", len(report["relinked"]), "relinked,",
          len(report["failed"]), "failed; no entry was deleted")
    return report


def _demo_merged(path):
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE jobs_merged (merged_id TEXT PRIMARY KEY, title TEXT, company TEXT, "
                 "location TEXT, salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT, "
                 "apply_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT, closed_on TEXT, "
                 "source_count INTEGER, full_description INTEGER, flags TEXT)")
    conn.execute("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
        "new-1", "Policy Graduate", "Example Trust", "London, United Kingdom", "£30,000",
        "Full description of a fake policy role.", "2026-06-01", "2026-07-01",
        "https://example.invalid/apply", "2026-06-01", "2026-06-15", "open", "", 2, 1, "[]"))
    conn.commit()
    conn.close()


def demo():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    folder = Path(tempfile.mkdtemp(prefix="_demo_2_6_", dir=Path(__file__).resolve().parent))
    sl_path, mg_path = folder / "shortlist.sqlite", folder / "merged.sqlite"
    _demo_merged(mg_path)
    conn = open_store(sl_path)
    snapshot = {"title": "Policy Graduate", "company": "Example Trust",
                "location": "London, United Kingdom", "apply_url": "https://example.invalid/apply",
                "description": "Full description of a fake policy role."}
    set_state(conn, "old-1", "saved", "Looks good", snapshot)
    set_state(conn, "old-1", "interested", "Check the deadline")
    set_state(conn, "ghost-1", "maybe", "", {"title": "Vanished Role", "company": "Nobody Ltd",
                                             "location": "Nowhere"})
    set_state(conn, "job-2", "ignored", "Not for me", {"title": "False Role", "company": "Example Bank"})
    add_note(conn, "job-2", "Actually maybe next year")
    print("counts:", counts(conn))
    print("bulk states:", states_for(conn, ["old-1", "ghost-1", "job-2", "missing"]))
    merged = sqlite3.connect(str(mg_path))
    relink(conn, merged)
    merged.close()
    print("Final rows:")
    for row in conn.execute("SELECT merged_id, state, note, snapshot_title FROM shortlist ORDER BY merged_id"):
        print("  ", tuple(row))
    print("History rows:", conn.execute("SELECT COUNT(*) FROM shortlist_history").fetchone()[0])
    conn.close()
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
    folder = Path(tempfile.mkdtemp(prefix="_selftest_2_6_", dir=Path(__file__).resolve().parent))
    try:
        sl, mg = folder / "shortlist.sqlite", folder / "merged.sqlite"
        conn = open_store(sl)
        _demo_merged(mg)
        try:
            set_state(conn, "a", "nonsense")
            check(False, "invalid state rejected")
        except ValueError:
            check(True, "invalid state rejected")
        snap = {"title": "Policy Graduate", "company": "Example Trust",
                "location": "London, United Kingdom", "apply_url": "https://example.invalid/apply"}
        set_state(conn, "old-1", "saved", "first", snap)
        check(get_state(conn, "old-1")["state"] == "saved", "state saved")
        check(get_state(conn, "old-1")["snapshot_title"] == "Policy Graduate", "snapshot persisted")
        check(get_state(conn, "old-1")["snapshot_description"] == UNKNOWN,
              "missing snapshot field stays unknown")
        set_state(conn, "b", "maybe", "")
        check(get_state(conn, "b")["snapshot_company"] == UNKNOWN, "no snapshot becomes _unknown_")
        set_state(conn, "old-1", "ignored", "second")
        check(get_state(conn, "old-1")["state"] == "ignored", "ignored then saving path starts")
        set_state(conn, "old-1", "saved", "third")
        hist = [tuple(r) for r in conn.execute(
            "SELECT state, note FROM shortlist_history WHERE merged_id='old-1'")]
        check(hist == [("saved", "first"), ("ignored", "second"), ("saved", "third")],
              "every state change is in history")
        check(get_state(conn, "old-1")["snapshot_title"] == "Policy Graduate",
              "snapshot kept after state changes")
        c = counts(conn)
        check(c["saved"] == 1 and c["maybe"] == 1 and c["total"] == 2, "counts")
        set_state(conn, "c", "interested")
        set_state(conn, "d", "interested")
        check(len(list_by_state(conn, "interested", limit=1, offset=0)) == 1, "paging limit")
        check(len(list_by_state(conn, "interested", limit=10, offset=1)) == 1, "paging offset")
        check(states_for(conn, ["a", "old-1", "c", "missing"]) ==
              {"old-1": "saved", "c": "interested"}, "bulk states lookup")
        add_note(conn, "c", "a short note")
        check(get_state(conn, "c")["note"] == "a short note", "add_note updates note")
        try:
            add_note(conn, "no-such-id", "x")
            check(False, "add_note refuses unknown id")
        except ValueError:
            check(True, "add_note refuses unknown id")
        try:
            set_state(conn, "e", "saved", "x" * 5001)
            check(False, "long note rejected")
        except ValueError:
            check(True, "long note rejected")
        merged = sqlite3.connect(str(mg))
        report = relink(conn, merged)
        merged.close()
        check(("old-1", "new-1") in report["relinked"], "relink success")
        check(any(x[0] == "ghost-1" for x in report["failed"]) or
              any(x[0] == "b" for x in report["failed"]), "relink failure reported")
        check(get_state(conn, "new-1") is not None and get_state(conn, "old-1") is None,
              "id was updated in the shortlist")
        check(conn.execute("SELECT COUNT(*) FROM shortlist").fetchone()[0] == 4,
              "no shortlist entry was deleted")
        check(conn.execute("SELECT COUNT(*) FROM shortlist_history WHERE merged_id='new-1'").fetchone()[0] == 3,
              "history follows the relink")
        conn.close()
    finally:
        import shutil
        shutil.rmtree(folder)
    print(f"SELFTEST PASSED ({checks} checks)")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--demo" in sys.argv:
        demo()
    else:
        print(BANNER)
        print("This is a library file. Use --demo or --selftest, or call its functions from your own script.")

# Assumptions
# - add_note does not create an entry; set a state first.
# - Notes over 5,000 characters are rejected rather than truncated.
# - Missing snapshot fields are stored as _unknown_.
# - Relink uses exact normalised company, title and first place; failures keep the old entry.
# - Applying statuses belong to Chapter 4 and are deliberately not here.
