"""
=====================================================================
PIECE 2.8  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Page to review and manage my shortlist
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python page_shortlist.py --demo     |     python page_shortlist.py --selftest
Depends on: nothing
=====================================================================

What this piece does: shows the jobs I have already decided on, lets me
move them between states, edit notes, and see deadlines.

What it deliberately does NOT do: it does not browse the whole merged
list, it does not score jobs, and it does not delete a shortlist entry.
"""

import json
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATES = ("saved", "interested", "maybe", "ignored")


def days_left(closing_date, today):
    """
    Whole days from today until the deadline.
    0 means the deadline is today. Negative means it has passed.
    None means the date is missing or not a real ISO date. This function does not guess.
    """
    if closing_date is None:
        return None
    text = str(closing_date).strip()
    if text == "" or text == "_unknown_":
        return None
    try:
        closing = datetime.strptime(text[:10], "%Y-%m-%d").date()
        current = datetime.strptime(str(today)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return (closing - current).days


def sort_entries(entries, mode, today):
    """
    mode 'deadline': soonest first, unknown dates last. Same day is ordered by company, then title.
    mode 'added': newest added date first.
    The input list is not changed.
    """
    items = [dict(item) for item in entries]
    if mode == "added":
        items.sort(key=lambda entry: (entry.get("added") or "", entry.get("title") or ""), reverse=True)
        return items

    def deadline_key(entry):
        left = days_left(entry.get("deadline") or entry.get("closing_date") or "", today)
        company = entry.get("company") or ""
        title = entry.get("title") or ""
        if left is None:
            return (1, 0, company, title)
        return (0, left, company, title)

    items.sort(key=deadline_key)
    return items


def group_entries(entries):
    """Put each entry under its state. Unknown states are left out, not guessed."""
    groups = {state: [] for state in STATES}
    for entry in entries:
        state = entry.get("state")
        if state in groups:
            groups[state].append(entry)
    return groups


def text_list(entries):
    """One line per job, for the copy box."""
    lines = []
    for entry in entries:
        deadline = entry.get("deadline") or ""
        if deadline == "":
            deadline = "_unknown_"
        lines.append("%s | %s | %s | %s | %s" % (
            entry.get("company") or "_unknown_",
            entry.get("title") or "_unknown_",
            entry.get("location") or "_unknown_",
            deadline,
            entry.get("apply_url") or "_unknown_",
        ))
    return "\n".join(lines)


def _norm(text):
    import re
    cleaned = re.sub(r"[^a-z0-9]+", " ", str(text or "").casefold())
    return " ".join(cleaned.split())


def _ensure(connection):
    connection.execute("""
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
    connection.execute("""
        CREATE TABLE IF NOT EXISTS shortlist_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            merged_id TEXT NOT NULL,
            state TEXT NOT NULL,
            note TEXT NOT NULL,
            changed_on TEXT NOT NULL
        )
    """)
    connection.commit()


def connect_shortlist(path):
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(file_path))
    connection.row_factory = sqlite3.Row
    _ensure(connection)
    return connection


def connect_ro(path):
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def set_state(connection, merged_id, state, note=""):
    """Move a job that is already on the shortlist. Does not delete it."""
    if state not in STATES:
        raise ValueError("Invalid state.")
    note = (note or "")[:5000]
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    current = connection.execute("SELECT merged_id FROM shortlist WHERE merged_id = ?", (merged_id,)).fetchone()
    if current is None:
        raise ValueError("That job is not on the shortlist.")
    connection.execute(
        "UPDATE shortlist SET state = ?, note = ?, updated = ? WHERE merged_id = ?",
        (state, note, now, merged_id),
    )
    connection.execute(
        "INSERT INTO shortlist_history (merged_id, state, note, changed_on) VALUES (?, ?, ?, ?)",
        (merged_id, state, note, now),
    )
    connection.commit()


def relink_one(connection, merged_connection, merged_id):
    """
    Try to point one missing shortlist id at the rebuilt merged id.
    Reports success or failure. Never deletes the entry.
    """
    row = connection.execute("SELECT * FROM shortlist WHERE merged_id = ?", (merged_id,)).fetchone()
    if row is None:
        return {"ok": False, "reason": "not on the shortlist", "new_id": ""}
    found = merged_connection.execute(
        "SELECT merged_id FROM jobs_merged WHERE merged_id = ?", (merged_id,)
    ).fetchone()
    if found is not None:
        return {"ok": True, "reason": "already in the current list", "new_id": merged_id}
    key = (_norm(row["snapshot_company"]), _norm(row["snapshot_title"]), _norm(row["snapshot_location"]))
    matches = []
    for job in merged_connection.execute("SELECT merged_id, company, title, location FROM jobs_merged"):
        other = (_norm(job["company"]), _norm(job["title"]), _norm(job["location"]))
        if other == key:
            matches.append(job["merged_id"])
    if len(matches) != 1:
        reason = "no match" if not matches else "ambiguous, %s matches" % len(matches)
        return {"ok": False, "reason": reason, "new_id": ""}
    new_id = matches[0]
    taken = connection.execute("SELECT merged_id FROM shortlist WHERE merged_id = ?", (new_id,)).fetchone()
    if taken is not None:
        return {"ok": False, "reason": "target id already on the shortlist", "new_id": ""}
    connection.execute("UPDATE shortlist SET merged_id = ? WHERE merged_id = ?", (new_id, merged_id))
    connection.execute("UPDATE shortlist_history SET merged_id = ? WHERE merged_id = ?", (new_id, merged_id))
    connection.commit()
    return {"ok": True, "reason": "relinked by company, title and place", "new_id": new_id}


def load_entries(shortlist_connection, merged_connection):
    """Join each shortlist row to the current merged row when it still exists."""
    merged = {}
    if merged_connection is not None:
        ids = [row["merged_id"] for row in shortlist_connection.execute("SELECT merged_id FROM shortlist")]
        for start in range(0, len(ids), 400):
            chunk = ids[start:start + 400]
            if not chunk:
                continue
            marks = ",".join("?" for _ in chunk)
            try:
                rows = merged_connection.execute(
                    "SELECT * FROM jobs_merged WHERE merged_id IN (%s)" % marks, chunk
                ).fetchall()
            except sqlite3.Error:
                rows = []
            for row in rows:
                merged[row["merged_id"]] = dict(row)
    entries = []
    for row in shortlist_connection.execute("SELECT * FROM shortlist"):
        live = merged.get(row["merged_id"])
        history = shortlist_connection.execute(
            "SELECT state, note, changed_on FROM shortlist_history WHERE merged_id = ? ORDER BY id ASC",
            (row["merged_id"],),
        ).fetchall()
        added = history[0]["changed_on"] if history else row["updated"]
        if live:
            title = live.get("title") or row["snapshot_title"]
            company = live.get("company") or row["snapshot_company"]
            location = live.get("location") or row["snapshot_location"]
            salary = live.get("salary") or "_unknown_"
            deadline = live.get("closing_date") or ""
            apply_url = live.get("apply_url") or row["snapshot_apply_url"]
            status = live.get("status") or ""
            present = True
        else:
            title = row["snapshot_title"]
            company = row["snapshot_company"]
            location = row["snapshot_location"]
            salary = "_unknown_"
            deadline = ""
            apply_url = row["snapshot_apply_url"]
            status = ""
            present = False
        entries.append({
            "merged_id": row["merged_id"],
            "state": row["state"],
            "note": row["note"],
            "added": added,
            "title": title or "_unknown_",
            "company": company or "_unknown_",
            "location": location or "_unknown_",
            "salary": salary or "_unknown_",
            "deadline": deadline,
            "apply_url": apply_url or "_unknown_",
            "status": status,
            "present": present,
            "history": [dict(item) for item in history],
        })
    return entries


def build_demo(folder):
    """A few fake shortlist cards, including a closed job and a missing id."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    today = datetime.now().date()
    soon = (today + timedelta(days=3)).isoformat()
    later = (today + timedelta(days=20)).isoformat()
    past = (today - timedelta(days=2)).isoformat()
    shortlist_path = folder / "shortlist.sqlite"
    merged_path = folder / "merged.sqlite"
    for path in (shortlist_path, merged_path):
        if path.exists():
            path.unlink()
    merged = sqlite3.connect(str(merged_path))
    merged.execute("""
        CREATE TABLE jobs_merged (
            merged_id TEXT PRIMARY KEY, title TEXT, company TEXT, location TEXT,
            salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT,
            apply_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT,
            closed_on TEXT, source_count INTEGER, full_description INTEGER, flags TEXT
        )
    """)
    merged.executemany(
        "INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            ("s1", "Policy Intern", "Example Think Tank", "London, United Kingdom", "£24,000", "Fake full text.", "2026-04-01", soon, "https://example.invalid/s1", "2026-04-01", "2026-04-01", "open", "", 1, 1, "[]"),
            ("s2", "Audit Trainee", "Ledger Partners", "Edinburgh", "£28,000", "Fake full text.", "2026-03-01", later, "https://example.invalid/s2", "2026-03-01", "2026-04-09", "closed", today.isoformat(), 2, 1, "[]"),
            ("s4", "Ignored Analyst", "Example Bank", "Manchester", "£30,000", "Fake.", "2026-02-01", "", "https://example.invalid/s4", "2026-02-01", "2026-02-01", "open", "", 1, 0, "[]"),
            ("s5", "Graduate Scheme", "Example Bank", "Bristol", "£32,000", "Fake.", "2026-01-15", past, "https://example.invalid/s5", "2026-01-15", "2026-01-15", "open", "", 1, 1, "[]"),
        ],
    )
    merged.commit()
    merged.close()
    connection = connect_shortlist(shortlist_path)
    rows = [
        ("s1", "saved", "Looks close to what I want.", "Policy Intern", "Example Think Tank", "London, United Kingdom", "https://example.invalid/s1"),
        ("s2", "interested", "Check whether it really closed.", "Audit Trainee", "Ledger Partners", "Edinburgh", "https://example.invalid/s2"),
        ("s3", "maybe", "This id will not be in the merged demo.", "Old Listing", "Gone Co", "York", "https://example.invalid/s3"),
        ("s4", "ignored", "Wrong team.", "Ignored Analyst", "Example Bank", "Manchester", "https://example.invalid/s4"),
        ("s5", "saved", "Deadline already passed in the demo.", "Graduate Scheme", "Example Bank", "Bristol", "https://example.invalid/s5"),
    ]
    for merged_id, state, note, title, company, location, url in rows:
        now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        connection.execute(
            """
            INSERT INTO shortlist VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (merged_id, state, note, now, title, company, location, url, "Fake snapshot."),
        )
        connection.execute(
            "INSERT INTO shortlist_history (merged_id, state, note, changed_on) VALUES (?, ?, ?, ?)",
            (merged_id, state, note, now),
        )
    connection.commit()
    connection.close()
    return shortlist_path, merged_path


def data_paths():
    if (HERE / "shortlist.sqlite").exists():
        return {
            "shortlist": HERE / "shortlist.sqlite",
            "merged": HERE / "merged.sqlite",
            "demo": False,
        }
    folder = HERE / "demo_2_8"
    return {
        "shortlist": folder / "shortlist.sqlite",
        "merged": folder / "merged.sqlite",
        "demo": True,
    }


def run_demo():
    shortlist_path, merged_path = build_demo(HERE / "demo_2_8")
    print("PIECE 2.8 demo - shortlist page")
    print("Shortlist: " + str(shortlist_path))
    print("Merged demo: " + str(merged_path))
    print("Open the page with: streamlit run page_shortlist.py")
    print("One card is closed, one id is missing, one deadline is soon, one has passed.")
    print("")
    print("Assumptions:")
    print("- Deadline sorting puts unknown dates last and breaks ties by company then title.")
    print("- A closed job stays visible with a red label. It is not removed.")
    print("- Relink never deletes an entry.")
    print("- An empty deadline stays empty in the data and is shown as unknown, not a made-up date.")


def run_selftest():
    today = "2026-04-10"
    try:
        assert days_left("2026-04-10", today) == 0, "deadline today is 0"
        assert days_left("2026-04-09", today) == -1, "past deadline is negative"
        assert days_left("2026-04-17", today) == 7, "seven days ahead"
        assert days_left("", today) is None, "empty deadline is unknown"
        assert days_left("_unknown_", today) is None, "unknown marker is unknown"
        assert days_left("not-a-date", today) is None, "bad date is unknown"
        assert days_left(None, today) is None, "missing date is unknown"

        entries = [
            {"title": "B role", "company": "Beta", "deadline": "2026-04-20", "added": "2026-04-02", "state": "saved"},
            {"title": "A role", "company": "Alpha", "deadline": "2026-04-12", "added": "2026-04-03", "state": "saved"},
            {"title": "C role", "company": "Alpha", "deadline": "2026-04-12", "added": "2026-04-01", "state": "maybe"},
            {"title": "Unknown role", "company": "Zed", "deadline": "", "added": "2026-04-04", "state": "interested"},
            {"title": "Past role", "company": "Alpha", "deadline": "2026-04-01", "added": "2026-03-01", "state": "ignored"},
        ]
        by_deadline = sort_entries(entries, "deadline", today)
        assert [item["title"] for item in by_deadline] == [
            "Past role", "A role", "C role", "B role", "Unknown role",
        ], "deadline sort: past, soonest, tie by company then title, unknown last"
        # A role and C role share a deadline and a company. Title A comes before C.
        assert by_deadline[1]["title"] == "A role" and by_deadline[2]["title"] == "C role", "tie break by title"
        by_added = sort_entries(entries, "added", today)
        assert by_added[0]["title"] == "Unknown role", "added sort is newest first"
        assert by_added[-1]["title"] == "Past role", "oldest added is last"
        groups = group_entries(entries)
        assert len(groups["saved"]) == 2, "group saved"
        assert len(groups["maybe"]) == 1, "group maybe"
        assert "applied" not in groups, "only the four shortlist states"
        copied = text_list([{"company": "Example Bank", "title": "Intern", "location": "London", "deadline": "", "apply_url": "https://example.invalid"}])
        assert copied.startswith("Example Bank | Intern | London | _unknown_ |"), "copy line uses _unknown_ for an empty deadline"
        # Sorting must not change the caller's list.
        original_first = entries[0]["title"]
        sort_entries(entries, "deadline", today)
        assert entries[0]["title"] == original_first, "sort does not change the original list"
    except AssertionError as error:
        print("SELFTEST FAILED: " + str(error))
        sys.exit(1)
    print("SELFTEST PASSED")


def _render_page():
    import streamlit as st

    st.set_page_config(page_title="PIECE 2.8 shortlist", layout="wide")
    st.info(
        "PIECE 2.8 | CHAPTER 2 | Page to review and manage my shortlist\n\n"
        "Stand-alone piece. It is not the app. It does only this one requirement."
    )
    with st.expander("What this piece does / does not do"):
        st.write(
            "This page reviews jobs you have already marked. You can move them between "
            "saved, interested, maybe and ignored, edit the note, and copy the list as text. "
            "It does not search the whole job market and it does not apply for you. "
            "A closed job stays on the list with a red label."
        )

    paths = data_paths()
    if paths["demo"] and not paths["shortlist"].exists():
        build_demo(paths["shortlist"].parent)
        st.caption("Using demo shortlist data because shortlist.sqlite was not next to this script.")
    elif paths["demo"]:
        st.caption("Using demo shortlist data in demo_2_8.")
    else:
        st.caption("Reading your shortlist.sqlite. The merged list, if present, is opened read-only.")

    connection = connect_shortlist(paths["shortlist"])
    merged = None
    if paths["merged"].exists():
        try:
            merged = connect_ro(paths["merged"])
        except sqlite3.Error as error:
            st.warning("Could not open the merged list read-only: %s" % error)
    entries = load_entries(connection, merged)
    query = st.text_input("Filter by company, title or location", key="short_filter")
    mode = st.radio("Sort", ["deadline", "added"], horizontal=True, key="short_sort")
    today = datetime.now().date().isoformat()
    if query:
        needle = query.casefold()
        entries = [
            entry for entry in entries
            if needle in (entry["title"] + " " + entry["company"] + " " + entry["location"]).casefold()
        ]
    groups = group_entries(entries)
    labels = ["%s (%s)" % (state, len(groups[state])) for state in STATES]
    tabs = st.tabs(labels)
    for tab, state in zip(tabs, STATES):
        with tab:
            ordered = sort_entries(groups[state], mode, today)
            if st.button("Copy list as text", key="copy_" + state):
                st.session_state["copy_" + state] = text_list(ordered)
            if st.session_state.get("copy_" + state):
                st.text_area("One line per job", st.session_state["copy_" + state], height=140, key="box_" + state)
            if not ordered:
                st.write("Nothing in %s." % state)
            for entry in ordered:
                st.markdown("---")
                st.markdown("**%s**" % entry["title"])
                st.write("%s | %s | %s" % (entry["company"], entry["location"], entry["salary"]))
                left = days_left(entry["deadline"], today)
                if entry["status"] == "closed":
                    st.markdown(":red[**This job appears to have closed**]")
                if not entry["present"]:
                    st.markdown(":red[**no longer in the current list**]")
                    if merged is not None and st.button("Relink", key="relink_" + entry["merged_id"]):
                        report = relink_one(connection, merged, entry["merged_id"])
                        st.write(report["reason"])
                        if report["ok"]:
                            st.rerun()
                if left is None:
                    st.caption("Deadline unknown")
                elif left < 7:
                    st.markdown(":red[**%s days left**]" % left)
                else:
                    st.write("%s days left" % left)
                if entry["apply_url"] and entry["apply_url"] != "_unknown_":
                    st.write("Apply link: %s" % entry["apply_url"])
                note = st.text_area("Note", value=entry["note"], key="note_" + entry["merged_id"])
                cols = st.columns(4)
                for column, new_state in zip(cols, STATES):
                    with column:
                        if st.button(new_state, key="move_%s_%s" % (entry["merged_id"], new_state)):
                            set_state(connection, entry["merged_id"], new_state, note)
                            st.rerun()
                with st.expander("History"):
                    if not entry["history"]:
                        st.write("No history rows.")
                    for item in entry["history"]:
                        st.write("%s | %s | %s" % (item["changed_on"], item["state"], item["note"]))
    if merged is not None:
        merged.close()
    connection.close()


def main():
    if "--selftest" in sys.argv:
        run_selftest()
    elif "--demo" in sys.argv:
        run_demo()
    else:
        _render_page()


if __name__ == "__main__":
    main()
