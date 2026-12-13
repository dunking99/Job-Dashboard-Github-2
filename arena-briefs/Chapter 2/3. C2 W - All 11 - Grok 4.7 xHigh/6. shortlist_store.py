"""
=====================================================================
PIECE 2.6  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Save / maybe / ignore states and notes, in my own file
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python shortlist_store.py --demo     |     python shortlist_store.py --selftest
Depends on: nothing
=====================================================================

What this piece does: remembers whether I saved, might want, or ignored
a job, plus a note, in shortlist.sqlite. It keeps a snapshot so the
entry still makes sense if the merged list is rebuilt.

What it deliberately does NOT do: it does not score jobs, show a page,
or delete a shortlist entry when a relink fails.
"""

import re
import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent

# The only states this piece knows. Applying belongs to a later chapter.
STATES = ("saved", "interested", "maybe", "ignored")
NOTE_LIMIT = 5000


def _now():
    """ISO datetime so two changes on the same day still have an order."""
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def _norm(text):
    """Lower case, punctuation removed, spaces collapsed. Used only for matching."""
    cleaned = re.sub(r"[^a-z0-9]+", " ", str(text or "").casefold())
    return " ".join(cleaned.split())


def _match_key(company, title, location):
    return "%s|%s|%s" % (_norm(company), _norm(title), _norm(location))


def _check_state(state):
    if state not in STATES:
        raise ValueError("Invalid state: %s. Use one of: %s." % (state, ", ".join(STATES)))


def _check_note(note):
    if note is None:
        return ""
    note = str(note)
    if len(note) > NOTE_LIMIT:
        raise ValueError("Note is longer than %s characters." % NOTE_LIMIT)
    return note


def connect(path):
    """Open (or create) the shortlist database and make sure the tables exist."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(file_path))
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS shortlist (
            merged_id TEXT PRIMARY KEY,
            state TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            updated TEXT NOT NULL,
            snapshot_title TEXT NOT NULL DEFAULT '',
            snapshot_company TEXT NOT NULL DEFAULT '',
            snapshot_location TEXT NOT NULL DEFAULT '',
            snapshot_apply_url TEXT NOT NULL DEFAULT '',
            snapshot_description TEXT NOT NULL DEFAULT ''
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS shortlist_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            merged_id TEXT NOT NULL,
            state TEXT NOT NULL,
            note TEXT NOT NULL,
            changed_on TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_shortlist_state ON shortlist(state)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_shortlist_history_id ON shortlist_history(merged_id)")
    conn.commit()
    return conn


def _snapshot_fields(snapshot):
    snapshot = snapshot or {}
    return {
        "snapshot_title": str(snapshot.get("title") or snapshot.get("snapshot_title") or ""),
        "snapshot_company": str(snapshot.get("company") or snapshot.get("snapshot_company") or ""),
        "snapshot_location": str(snapshot.get("location") or snapshot.get("snapshot_location") or ""),
        "snapshot_apply_url": str(snapshot.get("apply_url") or snapshot.get("snapshot_apply_url") or ""),
        "snapshot_description": str(snapshot.get("description") or snapshot.get("snapshot_description") or ""),
    }


def set_state(conn, merged_id, state, note="", snapshot=None):
    """
    Set the one state for this job. The first snapshot is kept forever.
    Every call appends one history row. Invalid states are rejected.
    """
    if not merged_id or str(merged_id).strip() == "":
        raise ValueError("merged_id is required.")
    _check_state(state)
    note = _check_note(note)
    merged_id = str(merged_id)
    current = get_state(conn, merged_id)
    updated = _now()
    if current is None:
        fields = _snapshot_fields(snapshot)
        conn.execute(
            """
            INSERT INTO shortlist (
                merged_id, state, note, updated,
                snapshot_title, snapshot_company, snapshot_location,
                snapshot_apply_url, snapshot_description
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                merged_id, state, note, updated,
                fields["snapshot_title"], fields["snapshot_company"], fields["snapshot_location"],
                fields["snapshot_apply_url"], fields["snapshot_description"],
            ),
        )
    else:
        # Keep the first snapshot. A later call must not overwrite it.
        conn.execute(
            "UPDATE shortlist SET state = ?, note = ?, updated = ? WHERE merged_id = ?",
            (state, note, updated, merged_id),
        )
    conn.execute(
        "INSERT INTO shortlist_history (merged_id, state, note, changed_on) VALUES (?, ?, ?, ?)",
        (merged_id, state, note, updated),
    )
    conn.commit()
    return get_state(conn, merged_id)


def get_state(conn, merged_id):
    """The current row as a dict, or None if this job has no decision."""
    row = conn.execute("SELECT * FROM shortlist WHERE merged_id = ?", (str(merged_id),)).fetchone()
    if row is None:
        return None
    return dict(row)


def list_by_state(conn, state, limit, offset):
    """One page of jobs in a state, newest update first."""
    _check_state(state)
    limit = int(limit)
    offset = int(offset)
    if limit < 0 or offset < 0:
        raise ValueError("limit and offset must be 0 or more.")
    rows = conn.execute(
        """
        SELECT * FROM shortlist
        WHERE state = ?
        ORDER BY updated DESC, merged_id ASC
        LIMIT ? OFFSET ?
        """,
        (state, limit, offset),
    ).fetchall()
    return [dict(row) for row in rows]


def counts(conn):
    """How many jobs are in each state. Missing states are 0, never omitted."""
    result = {state: 0 for state in STATES}
    rows = conn.execute("SELECT state, COUNT(*) AS n FROM shortlist GROUP BY state").fetchall()
    for row in rows:
        if row["state"] in result:
            result[row["state"]] = row["n"]
    return result


def states_for(conn, ids):
    """
    Fast lookup for a page of jobs. Returns {merged_id: state}.
    Ids with no decision are left out, not set to a guessed state.
    """
    if not ids:
        return {}
    found = {}
    clean_ids = [str(item) for item in ids if item]
    # SQLite has a limit on how many ? placeholders one statement may use.
    step = 400
    for start in range(0, len(clean_ids), step):
        chunk = clean_ids[start:start + step]
        marks = ",".join("?" for _ in chunk)
        rows = conn.execute(
            "SELECT merged_id, state FROM shortlist WHERE merged_id IN (%s)" % marks,
            chunk,
        ).fetchall()
        for row in rows:
            found[row["merged_id"]] = row["state"]
    return found


def add_note(conn, merged_id, note):
    """Replace the note on a job that is already on the shortlist, and record history."""
    note = _check_note(note)
    current = get_state(conn, merged_id)
    if current is None:
        raise ValueError("Cannot add a note before the job has a state.")
    return set_state(conn, merged_id, current["state"], note=note, snapshot=None)


def history_for(conn, merged_id):
    """Every change for one job, oldest first. Used by the demo and the self-test."""
    rows = conn.execute(
        """
        SELECT merged_id, state, note, changed_on
        FROM shortlist_history
        WHERE merged_id = ?
        ORDER BY id ASC
        """,
        (str(merged_id),),
    ).fetchall()
    return [dict(row) for row in rows]


def relink(conn, merged_conn):
    """
    After the merged list is rebuilt, ids can change. Try to find the same
    job by normalised company + title + place. Report every success and
    every failure. Never delete a shortlist entry.
    """
    merged_ids = set()
    by_key = {}
    rows = merged_conn.execute(
        "SELECT merged_id, title, company, location FROM jobs_merged"
    ).fetchall()
    for row in rows:
        merged_ids.add(row["merged_id"])
        key = _match_key(row["company"], row["title"], row["location"])
        by_key.setdefault(key, []).append(row["merged_id"])

    reports = []
    shortlist_rows = conn.execute("SELECT * FROM shortlist").fetchall()
    for row in shortlist_rows:
        old_id = row["merged_id"]
        if old_id in merged_ids:
            continue
        key = _match_key(row["snapshot_company"], row["snapshot_title"], row["snapshot_location"])
        matches = [item for item in by_key.get(key, []) if item != old_id]
        if len(matches) == 1:
            new_id = matches[0]
            if new_id in merged_ids and get_state(conn, new_id) is not None:
                reports.append({
                    "merged_id": old_id,
                    "ok": False,
                    "new_id": "",
                    "reason": "target id already on the shortlist",
                })
                continue
            conn.execute("UPDATE shortlist SET merged_id = ? WHERE merged_id = ?", (new_id, old_id))
            conn.execute(
                "UPDATE shortlist_history SET merged_id = ? WHERE merged_id = ?",
                (new_id, old_id),
            )
            reports.append({
                "merged_id": old_id,
                "ok": True,
                "new_id": new_id,
                "reason": "relinked by company, title and place",
            })
        elif len(matches) == 0:
            reports.append({
                "merged_id": old_id,
                "ok": False,
                "new_id": "",
                "reason": "no match",
            })
        else:
            reports.append({
                "merged_id": old_id,
                "ok": False,
                "new_id": "",
                "reason": "ambiguous, %s matches" % len(matches),
            })
    conn.commit()
    return reports


def _print_assumptions():
    print("")
    print("Assumptions:")
    print("- updated and changed_on are ISO datetimes, not just dates, so same-day edits keep order.")
    print("- set_state replaces the note. Pass the old note if you only want to change the state.")
    print("- The first snapshot is kept. Later snapshots are ignored.")
    print("- relink matches normalised company + title + location. Ambiguous matches are not changed.")
    print("- A failed relink is reported and the entry is left in place.")
    print("- This file commits each change itself.")


def run_demo():
    folder = HERE / "demo_2_6"
    folder.mkdir(exist_ok=True)
    shortlist_path = folder / "shortlist.sqlite"
    merged_path = folder / "merged.sqlite"
    if shortlist_path.exists():
        shortlist_path.unlink()
    if merged_path.exists():
        merged_path.unlink()

    conn = connect(shortlist_path)
    set_state(conn, "old-1", "saved", note="Looks like a fit.", snapshot={
        "title": "Policy Intern",
        "company": "Example Think Tank",
        "location": "London, United Kingdom",
        "apply_url": "https://example.invalid/policy",
        "description": "Fake description.",
    })
    set_state(conn, "old-2", "maybe", note="Check the deadline.", snapshot={
        "title": "Audit Trainee",
        "company": "Example LLP",
        "location": "Edinburgh",
        "apply_url": "https://example.invalid/audit",
        "description": "Fake description.",
    })
    set_state(conn, "keep-3", "ignored", note="Wrong sector.", snapshot={
        "title": "Chef",
        "company": "Example Kitchen",
        "location": "Leeds",
        "apply_url": "https://example.invalid/chef",
        "description": "Fake description.",
    })

    merged = sqlite3.connect(str(merged_path))
    merged.row_factory = sqlite3.Row
    merged.execute("""
        CREATE TABLE jobs_merged (
            merged_id TEXT PRIMARY KEY,
            title TEXT, company TEXT, location TEXT
        )
    """)
    # old-1 has gone. The same job now has a new id. old-2 has no match. keep-3 remains.
    merged.execute(
        "INSERT INTO jobs_merged VALUES (?, ?, ?, ?)",
        ("new-1", "Policy Intern", "Example Think Tank", "London, United Kingdom"),
    )
    merged.execute(
        "INSERT INTO jobs_merged VALUES (?, ?, ?, ?)",
        ("keep-3", "Chef", "Example Kitchen", "Leeds"),
    )
    merged.commit()

    reports = relink(conn, merged)
    print("PIECE 2.6 demo - shortlist store")
    print("Shortlist file: " + str(shortlist_path))
    print("Counts: " + str(counts(conn)))
    print("Relink reports:")
    for report in reports:
        print("  %s -> %s | ok=%s | %s" % (
            report["merged_id"], report["new_id"] or "-", report["ok"], report["reason"],
        ))
    print("Saved page:")
    for row in list_by_state(conn, "saved", limit=10, offset=0):
        print("  %s | %s | %s" % (row["merged_id"], row["snapshot_company"], row["snapshot_title"]))
    conn.close()
    merged.close()
    _print_assumptions()


def run_selftest():
    folder = Path(tempfile.mkdtemp(prefix="piece_2_6_"))
    conn = connect(folder / "shortlist.sqlite")
    try:
        snapshot = {
            "title": "Policy Intern",
            "company": "Example Think Tank",
            "location": "London, United Kingdom",
            "apply_url": "https://example.invalid/a",
            "description": "First snapshot text.",
        }
        set_state(conn, "job-1", "maybe", note="first", snapshot=snapshot)
        set_state(conn, "job-1", "saved", note="second", snapshot={
            "title": "CHANGED",
            "company": "CHANGED",
            "location": "CHANGED",
            "apply_url": "https://example.invalid/changed",
            "description": "should not replace",
        })
        history = history_for(conn, "job-1")
        assert [row["state"] for row in history] == ["maybe", "saved"], "state change history"
        current = get_state(conn, "job-1")
        assert current["snapshot_title"] == "Policy Intern", "snapshot persisted"
        assert current["snapshot_description"] == "First snapshot text.", "snapshot description persisted"
        assert current["state"] == "saved", "current state is saved"
        assert current["note"] == "second", "note updated"

        set_state(conn, "job-2", "ignored", note="", snapshot={"title": "Other", "company": "Other Co", "location": "York"})
        set_state(conn, "job-2", "saved", note="changed my mind", snapshot=None)
        assert get_state(conn, "job-2")["state"] == "saved", "ignoring then saving"
        assert [row["state"] for row in history_for(conn, "job-2")] == ["ignored", "saved"], "ignore then save history"

        looked_up = states_for(conn, ["job-1", "job-2", "missing"])
        assert looked_up == {"job-1": "saved", "job-2": "saved"}, "bulk lookup omits missing ids"
        assert states_for(conn, []) == {}, "empty bulk lookup"

        totals = counts(conn)
        assert totals["saved"] == 2, "counts saved"
        assert totals["maybe"] == 0, "counts maybe is zero after the move"
        assert totals["ignored"] == 0, "counts ignored"
        assert set(totals) == set(STATES), "counts has every state"

        page = list_by_state(conn, "saved", limit=1, offset=0)
        assert len(page) == 1, "limit works"
        page2 = list_by_state(conn, "saved", limit=1, offset=1)
        assert len(page2) == 1 and page2[0]["merged_id"] != page[0]["merged_id"], "offset works"

        try:
            set_state(conn, "job-3", "applied", note="")
            raise AssertionError("invalid state should have been rejected")
        except ValueError:
            pass
        assert get_state(conn, "job-3") is None, "invalid state rejected and not stored"

        try:
            set_state(conn, "job-4", "saved", note="x" * 5001)
            raise AssertionError("long note should have been rejected")
        except ValueError:
            pass

        add_note(conn, "job-1", "a better note")
        assert get_state(conn, "job-1")["note"] == "a better note", "add_note writes the note"
        assert history_for(conn, "job-1")[-1]["note"] == "a better note", "add_note appends history"

        merged = sqlite3.connect(str(folder / "merged.sqlite"))
        merged.row_factory = sqlite3.Row
        merged.execute("""
            CREATE TABLE jobs_merged (
                merged_id TEXT PRIMARY KEY,
                title TEXT, company TEXT, location TEXT
            )
        """)
        merged.execute(
            "INSERT INTO jobs_merged VALUES ('new-1', 'Policy Intern', 'Example Think Tank', 'London, United Kingdom')"
        )
        merged.commit()
        # job-1's id is gone from the merged list. job-2 has no match.
        reports = relink(conn, merged)
        by_old = {item["merged_id"]: item for item in reports}
        assert by_old["job-1"]["ok"] is True and by_old["job-1"]["new_id"] == "new-1", "relink success"
        assert by_old["job-2"]["ok"] is False and by_old["job-2"]["reason"] == "no match", "relink failure"
        assert get_state(conn, "new-1") is not None, "relinked id can be read"
        assert get_state(conn, "job-1") is None, "old id was updated, not duplicated"
        assert get_state(conn, "job-2") is not None, "failed relink does not delete"
        assert history_for(conn, "new-1"), "history follows the new id"

        # Ambiguous: two merged rows, one shortlist id that matches both.
        set_state(conn, "old-amb", "interested", snapshot={
            "title": "Same", "company": "Same Co", "location": "Leeds",
        })
        merged.execute("INSERT INTO jobs_merged VALUES ('a', 'Same', 'Same Co', 'Leeds')")
        merged.execute("INSERT INTO jobs_merged VALUES ('b', 'Same', 'Same Co', 'Leeds')")
        merged.commit()
        reports = relink(conn, merged)
        ambiguous = [item for item in reports if item["merged_id"] == "old-amb"]
        assert len(ambiguous) == 1 and ambiguous[0]["ok"] is False, "ambiguous relink fails"
        assert get_state(conn, "old-amb") is not None, "ambiguous relink does not delete"
        merged.close()
    except AssertionError as error:
        print("SELFTEST FAILED: " + str(error))
        sys.exit(1)
    finally:
        conn.close()
    print("SELFTEST PASSED")


def main():
    if "--selftest" in sys.argv:
        run_selftest()
    elif "--demo" in sys.argv:
        run_demo()
    else:
        print("PIECE 2.6 shortlist store. This file is one stand-alone piece, not an app.")
        print("Demo:      python shortlist_store.py --demo")
        print("Self-test: python shortlist_store.py --selftest")


if __name__ == "__main__":
    main()
