"""
=====================================================================
PIECE 2.8  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: review and manage my shortlist
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python page_shortlist.py --demo     |     python page_shortlist.py --selftest
Depends on: nothing
=====================================================================
"""
BANNER = "PIECE 2.8 | CHAPTER 2: FILTERING AND SHORTLISTING | review and manage my shortlist"
UNKNOWN = "_unknown_"
STATES = ("saved", "interested", "maybe", "ignored")

import datetime
import re
import sqlite3
import sys
from pathlib import Path


def days_left(deadline, today):
    """Whole days until the deadline. None means we could not tell."""
    if deadline is None or str(deadline).strip() in ("", UNKNOWN):
        return None
    if not isinstance(today, datetime.date):
        today = datetime.date.fromisoformat(str(today))
    try:
        return (datetime.date.fromisoformat(str(deadline)) - today).days
    except ValueError:
        return None


def sort_entries(entries, by="deadline", today="2026-06-15"):
    """Pure function: order shortlist cards. Unknown deadlines always go last."""
    items = list(entries or [])
    items.sort(key=lambda e: str(e.get("merged_id") or ""))
    if by == "added":
        items.sort(key=lambda e: str(e.get("updated") or ""), reverse=True)
        return items
    items.sort(key=lambda e: (
        days_left(e.get("closing_date"), today) is None,
        days_left(e.get("closing_date"), today)
        if days_left(e.get("closing_date"), today) is not None else 999999,
        str(e.get("title") or ""),
        str(e.get("merged_id") or ""),
    ))
    return items


def _norm(text):
    return re.sub(r"[^a-z0-9]+", " ", str(text or "").lower()).strip()


def _paths():
    here = Path(__file__).resolve().parent
    real = {"shortlist": here / "shortlist.sqlite", "merged": here / "merged.sqlite"}
    if all(p.exists() for p in real.values()):
        return real, True
    folder = here / "_demo_data_2_8"
    return {"shortlist": folder / "shortlist.sqlite", "merged": folder / "merged.sqlite"}, False


def ensure_demo_data():
    """Build this piece's own fake data. Obviously fake details only."""
    folder = Path(__file__).resolve().parent / "_demo_data_2_8"
    folder.mkdir(exist_ok=True)
    paths = _paths()[0]
    for p in paths.values():
        if p.exists():
            p.unlink()
    sh = sqlite3.connect(str(paths["shortlist"]))
    sh.execute("CREATE TABLE shortlist (merged_id TEXT PRIMARY KEY, state TEXT, note TEXT, "
               "updated TEXT, snapshot_title TEXT, snapshot_company TEXT, snapshot_location TEXT, "
               "snapshot_apply_url TEXT, snapshot_description TEXT)")
    sh.execute("CREATE TABLE shortlist_history (merged_id TEXT, state TEXT, note TEXT, changed_on TEXT)")
    rows = [
        ("s1", "saved", "Apply this week", "2026-06-10", "Policy Graduate", "Example Trust",
         "London, United Kingdom", "https://example.invalid/apply", "Fake full description"),
        ("s2", "saved", "", "2026-06-11", "Risk Intern", "Example Bank",
         "Edinburgh, United Kingdom", "https://example.invalid/apply", "Fake description"),
        ("s3", "interested", "Ask about salary", "2026-06-12", "Economics Placement",
         "Example Institute", "_unknown_", "https://example.invalid/apply", "Fake description"),
        ("s4", "maybe", "", "2026-06-13", "Consulting Analyst", "Example Consulting",
         "London, United Kingdom", "https://example.invalid/apply", "Fake description"),
        ("s5", "ignored", "Not for me", "2026-06-14", "Warehouse Role", "Example Resourcing",
         "_unknown_", "https://example.invalid/apply", "Fake description"),
        ("old-id", "saved", "Was in an older merged list", "2026-06-09", "Policy Graduate",
         "Example Trust", "London, United Kingdom", "https://example.invalid/apply",
         "Fake snapshot description"),
    ]
    sh.executemany("INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?,?)", rows)
    sh.executemany("INSERT INTO shortlist_history VALUES (?,?,?,?)",
                   [(r[0], r[1], r[2], r[3]) for r in rows])
    sh.commit(); sh.close()
    m = sqlite3.connect(str(paths["merged"]))
    m.execute("CREATE TABLE jobs_merged (merged_id TEXT PRIMARY KEY, title TEXT, company TEXT, "
              "location TEXT, salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT, "
              "apply_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT, closed_on TEXT, "
              "source_count INTEGER, full_description INTEGER, flags TEXT)")
    merged_rows = [
        ("s1", "Policy Graduate", "Example Trust", "London, United Kingdom", "£30,000 - £35,000",
         "Full fake description", "2026-06-01", "2026-06-18", "https://example.invalid/apply",
         "2026-06-01", "2026-06-15", "open", "", 2, 1, "[]"),
        ("s2", "Risk Intern", "Example Bank", "Edinburgh, United Kingdom", "_unknown_",
         "Full fake description", "2026-06-02", "2026-06-16", "https://example.invalid/apply",
         "2026-06-02", "2026-06-15", "closed", "2026-06-14", 1, 1, "[]"),
        ("s3", "Economics Placement", "Example Institute", "_unknown_", "£23,000 (estimated)",
         "Full fake description", "2026-06-03", "", "https://example.invalid/apply",
         "2026-06-03", "2026-06-15", "open", "", 1, 0, "[]"),
        ("s4", "Consulting Analyst", "Example Consulting", "London, United Kingdom", "£45,500",
         "Full fake description", "2026-06-04", "2026-07-30", "https://example.invalid/apply",
         "2026-06-04", "2026-06-15", "open", "", 1, 1, "[]"),
        ("s5", "Warehouse Role", "Example Resourcing", "_unknown_", "_unknown_",
         "Full fake description", "2026-06-05", "", "https://example.invalid/apply",
         "2026-06-05", "2026-06-15", "open", "", 1, 1, "[]"),
        ("new-id", "Policy Graduate", "Example Trust", "London, United Kingdom", "£30,000",
         "Full fake description", "2026-06-01", "2026-06-18", "https://example.invalid/apply",
         "2026-06-01", "2026-06-15", "open", "", 2, 1, "[]"),
    ]
    m.executemany("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", merged_rows)
    m.commit(); m.close()
    print("Built fake shortlist (6 entries) and merged list (6 rows) in", folder.name)
    return paths


def _current_rows(merged_path, ids):
    """Only the ids on screen are fetched, in SQL with parameters."""
    out = {}
    if not ids:
        return out
    conn = sqlite3.connect(Path(merged_path).resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    for start in range(0, len(ids), 900):
        chunk = ids[start:start + 900]
        marks = ",".join("?" for _ in chunk)
        sql = ("SELECT merged_id, title, company, location, salary, description, closing_date, "
               "apply_url, status FROM jobs_merged WHERE merged_id IN (" + marks + ")")
        for r in conn.execute(sql, chunk):
            out[r["merged_id"]] = dict(r)
    conn.close()
    return out


def _write_state(conn, merged_id, state, note):
    """Small copy of the shortlist writer from piece 2.6; to be de-duplicated later."""
    note = str(note or "")[:5000]
    today = datetime.date.today().isoformat()
    conn.execute("UPDATE shortlist SET state=?, note=?, updated=? WHERE merged_id=?",
                 (state, note, today, merged_id))
    conn.execute("INSERT INTO shortlist_history VALUES (?,?,?,?)",
                 (merged_id, state, note, today))
    conn.commit()


def _write_note(conn, merged_id, note):
    note = str(note or "")[:5000]
    today = datetime.date.today().isoformat()
    row = conn.execute("SELECT state FROM shortlist WHERE merged_id=?", (merged_id,)).fetchone()
    conn.execute("UPDATE shortlist SET note=?, updated=? WHERE merged_id=?",
                 (note, today, merged_id))
    conn.execute("INSERT INTO shortlist_history VALUES (?,?,?,?)",
                 (merged_id, row[0] if row else UNKNOWN, note, today))
    conn.commit()


def _relink_one(conn, merged_path, merged_id):
    """Try once to reattach a missing id using the saved snapshot. Never deletes anything."""
    row = conn.execute("SELECT * FROM shortlist WHERE merged_id=?", (merged_id,)).fetchone()
    if not row:
        return "no shortlist entry"
    want = (_norm(row[5]), _norm(row[4]), _norm(str(row[6]).split(";")[0].split(",")[0]))
    ro = sqlite3.connect(Path(merged_path).resolve().as_uri() + "?mode=ro", uri=True)
    matches = [r for r in ro.execute("SELECT merged_id, company, title, location FROM jobs_merged")
               if (_norm(r[1]), _norm(r[2]), _norm(str(r[3]).split(";")[0].split(",")[0])) == want]
    ro.close()
    if len(matches) != 1:
        return "could not find exactly one matching job"
    new = matches[0][0]
    with conn:
        conn.execute("UPDATE shortlist SET merged_id=? WHERE merged_id=?", (new, merged_id))
        conn.execute("UPDATE shortlist_history SET merged_id=? WHERE merged_id=?", (new, merged_id))
    return "relinked to " + new


def run_page():
    import streamlit as st

    st.info("**PIECE 2.8 | CHAPTER 2 | review and manage my shortlist**\n\n"
            "Stand-alone piece. It is not the app. It does only this one requirement.")
    with st.expander("What this piece does / does not do"):
        st.write("Shows and manages my saved, interested, maybe and ignored jobs with notes, "
                 "deadlines, state buttons and history. It does NOT navigate anywhere, does NOT "
                 "apply for jobs, does NOT delete an entry, and does NOT fetch from the web. "
                 "Jobs that closed, or disappeared from a rebuilt merged list, are still shown.")

    paths, is_real = _paths()
    if not is_real:
        if not paths["shortlist"].exists():
            ensure_demo_data()
        st.warning("No real databases found. Using this piece's own fake demo folder: _demo_data_2_8.")
    conn = sqlite3.connect(str(paths["shortlist"]))
    conn.row_factory = sqlite3.Row
    counts = {s: conn.execute("SELECT COUNT(*) FROM shortlist WHERE state=?", (s,)).fetchone()[0]
              for s in STATES}
    text_filter = st.text_input("Filter my shortlist by word", key="filter_text")
    like = "%" + text_filter + "%"
    sort_by = st.selectbox("Sort within each tab", ["deadline", "added"], key="sort_by")
    today = datetime.date.today().isoformat()
    tabs = st.tabs([f"{s.title()} ({counts[s]})" for s in STATES])
    all_lines = []
    for state, tab in zip(STATES, tabs):
        with tab:
            # Text filtering and paging both happen in SQL, not by loading everything.
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM shortlist WHERE state=? "
                "AND (snapshot_title LIKE ? OR snapshot_company LIKE ? OR note LIKE ?) "
                "ORDER BY updated DESC LIMIT 200 OFFSET 0", (state, like, like, like))]
            current = _current_rows(paths["merged"], [r["merged_id"] for r in rows])
            entries = []
            for r in rows:
                live = current.get(r["merged_id"])
                entries.append({
                    "merged_id": r["merged_id"],
                    "title": live["title"] if live else r["snapshot_title"],
                    "company": live["company"] if live else r["snapshot_company"],
                    "location": live["location"] if live else r["snapshot_location"],
                    "salary": live["salary"] if live else UNKNOWN,
                    "closing_date": live["closing_date"] if live else "",
                    "apply_url": live["apply_url"] if live else r["snapshot_apply_url"],
                    "description": live["description"] if live else r["snapshot_description"],
                    "status": live["status"] if live else "missing",
                    "updated": r["updated"], "note": r["note"], "state": state,
                })
            entries = sort_entries(entries, by=sort_by, today=today)
            st.write(f"{len(entries)} entries shown (up to 200)")
            for e in entries:
                mid = e["merged_id"]
                all_lines.append(" | ".join([str(e["company"]), str(e["title"]),
                                             str(e["location"]), str(e["closing_date"] or "_unknown_"),
                                             str(e["apply_url"])]))
                with st.container(border=True):
                    st.write("**" + str(e["title"]) + "** - " + str(e["company"]))
                    st.caption(str(e["location"]) + " | Salary: " + str(e["salary"]))
                    left = days_left(e["closing_date"], today)
                    if left is None:
                        st.caption("Deadline: unknown (grey: could not tell)")
                    elif left < 0:
                        st.error(f"Deadline passed {abs(left)} days ago")
                    elif left < 7:
                        st.error(f":red[{left} days left] - deadline is close")
                    else:
                        st.write(f"{left} days left")
                    st.write("Apply link:", str(e["apply_url"]))
                    if e["status"] == "closed":
                        st.error("This job appears to have closed")
                    if e["status"] == "missing":
                        st.warning("no longer in the current list - showing the saved snapshot")
                        if st.button("Relink", key="relink_" + mid):
                            st.write(_relink_one(conn, paths["merged"], mid))
                            st.rerun()
                    note = st.text_input("My note", value=e["note"] or "", key="note_" + mid)
                    cols = st.columns(5)
                    if cols[0].button("Save note", key="save_note_" + mid):
                        _write_note(conn, mid, note)
                        st.rerun()
                    for i, target in enumerate(STATES):
                        if cols[i + 1].button(target.title(), key="state_" + target + "_" + mid):
                            _write_state(conn, mid, target, note)
                            st.rerun()
                    with st.expander("History"):
                        for h in conn.execute(
                                "SELECT state, note, changed_on FROM shortlist_history "
                                "WHERE merged_id=? ORDER BY changed_on", (mid,)):
                            st.caption(f"{h[2]} | {h[0]} | {h[1]}")
    if st.button("Copy list as text"):
        st.session_state["show_copy"] = True
    if st.session_state.get("show_copy"):
        st.text_area("One line per job: Company | Title | Location | Deadline | Link",
                     value="\n".join(all_lines), height=180, width="stretch")
    conn.close()


def demo():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    paths = ensure_demo_data()
    conn = sqlite3.connect(str(paths["shortlist"]))
    for state in STATES:
        n = conn.execute("SELECT COUNT(*) FROM shortlist WHERE state=?", (state,)).fetchone()[0]
        print(state, "count:", n)
    rows = [dict(zip(["merged_id", "closing_date", "updated", "title"], r)) for r in conn.execute(
        "SELECT merged_id, '', updated, snapshot_title FROM shortlist")]
    conn.close()
    live = _current_rows(paths["merged"], [r["merged_id"] for r in rows])
    for r in rows:
        if r["merged_id"] in live:
            r["closing_date"] = live[r["merged_id"]]["closing_date"]
    print("Sorted by deadline (today 2026-06-15):")
    for r in sort_entries(rows, "deadline", "2026-06-15"):
        print("  ", r["merged_id"], "| deadline", r["closing_date"] or "_unknown_",
              "| days left", days_left(r["closing_date"], "2026-06-15"))
    print("Demo files left in _demo_data_2_8 so the Streamlit page can use them.")


def selftest():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    checks = 0
    def check(ok, name):
        nonlocal checks
        assert ok, "FAILED: " + name
        checks += 1
    today = "2026-06-15"
    check(days_left("2026-06-15", today) == 0, "deadline today is 0")
    check(days_left("2026-06-18", today) == 3, "deadline in three days")
    check(days_left("2026-06-13", today) == -2, "past deadline is negative")
    check(days_left("", today) is None, "empty deadline is unknown")
    check(days_left("_unknown_", today) is None, "unknown deadline is None")
    check(days_left(None, today) is None, "None deadline is unknown")
    check(days_left("not-a-date", today) is None, "bad date is unknown")
    check(sort_entries([], "deadline", today) == [], "empty list is safe")
    entries = [
        {"merged_id": "b", "title": "Beta", "closing_date": "", "updated": "2026-06-01"},
        {"merged_id": "a", "title": "Alpha", "closing_date": "2026-06-18", "updated": "2026-06-02"},
        {"merged_id": "c", "title": "Charlie", "closing_date": "2026-06-16", "updated": "2026-06-03"},
        {"merged_id": "d", "title": "Delta", "closing_date": "2026-06-18", "updated": "2026-06-04"},
    ]
    ids = [e["merged_id"] for e in sort_entries(entries, "deadline", today)]
    check(ids == ["c", "a", "d", "b"], "deadline sort, unknown last")
    check(ids[-1] == "b", "unknown deadline goes last")
    check(ids[1] == "a" and ids[2] == "d", "equal deadlines tie-break by title")
    added = [e["merged_id"] for e in sort_entries(entries, "added", today)]
    check(added == ["d", "c", "a", "b"], "added sort is newest first")
    check(sort_entries(entries, "deadline", today) == sort_entries(entries, "deadline", today),
          "sort is deterministic")
    print(f"SELFTEST PASSED ({checks} checks)")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--demo" in sys.argv:
        demo()
    else:
        run_page()  # streamlit run page_shortlist.py

# Assumptions
# - days_left is 0 today, negative in the past, None for unknown or invalid dates.
# - Unknown deadlines sort last; equal deadlines tie-break by title then id.
# - "added" sort means newest change first.
# - Relink needs exactly one matching job; failures are reported, never deleted.
# - The shortlist writer here is a copy of piece 2.6, to be de-duplicated later.
