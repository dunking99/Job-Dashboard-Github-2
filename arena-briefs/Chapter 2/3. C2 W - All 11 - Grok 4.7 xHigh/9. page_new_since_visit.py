"""
=====================================================================
PIECE 2.9  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Page showing what is new since I last looked
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python page_new_since_visit.py --demo     |     python page_new_since_visit.py --selftest
Depends on: nothing
=====================================================================

What this piece does: shows jobs first seen after my last visit, and
warns me if a shortlisted job closed or has a deadline within 7 days.

What it deliberately does NOT do: it does not mark jobs as seen when the
page loads. Only the button does that. It has no menu to other pieces.
"""

import json
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATES = ("saved", "interested", "maybe", "ignored")


def _date_only(value):
    return str(value or "")[:10]


def new_since(rows, last_visit):
    """
    Jobs whose first_seen date is after the last visit date.
    Excluded jobs and ignored jobs are left out.
    Rows are returned highest score first. The input list is not changed.
    """
    cut = _date_only(last_visit)
    chosen = []
    for row in rows:
        first_seen = _date_only(row.get("first_seen"))
        if not first_seen or first_seen <= cut:
            continue
        if row.get("excluded") in (1, True, "1"):
            continue
        if row.get("state") == "ignored":
            continue
        chosen.append(dict(row))
    chosen.sort(key=lambda item: (-int(item.get("score") or 0), item.get("title") or ""))
    return chosen


def bucket(score):
    """strong is 70+, good is 50-69, everything else is other."""
    try:
        number = int(score)
    except (TypeError, ValueError):
        number = 0
    if number >= 70:
        return "strong"
    if number >= 50:
        return "good"
    return "other"


def days_left(closing_date, today):
    """Copy of the deadline helper. None means unknown. This file does not import piece 2.8."""
    text = str(closing_date or "").strip()
    if text == "" or text == "_unknown_":
        return None
    try:
        closing = datetime.strptime(text[:10], "%Y-%m-%d").date()
        current = datetime.strptime(str(today)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return (closing - current).days


def shortlist_alerts(rows, last_visit, today):
    """
    Shortlisted jobs that closed after the last visit, or whose deadline is within 7 days.
    A past deadline is not called 'within 7 days'. Unknown deadlines are not guessed.
    """
    cut = _date_only(last_visit)
    alerts = []
    for row in rows:
        reasons = []
        closed_on = _date_only(row.get("closed_on"))
        if row.get("status") == "closed" and closed_on and closed_on > cut:
            reasons.append("closed since last visit")
        left = days_left(row.get("closing_date"), today)
        if left is not None and 0 <= left <= 7:
            reasons.append("deadline within 7 days")
        if reasons:
            item = dict(row)
            item["alert_reasons"] = reasons
            alerts.append(item)
    return alerts


def assumed_last_visit(today):
    """First visit: pretend the last look was 7 days before today. Do not write that guess to disk."""
    current = datetime.strptime(str(today)[:10], "%Y-%m-%d").date()
    return (current - timedelta(days=7)).isoformat()


def load_visit(path):
    """Return (last_visit_iso, assumed). Missing file means assumed, and the file is not created."""
    file_path = Path(path)
    if not file_path.exists():
        return "", True
    try:
        data = json.loads(file_path.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return "", True
    last_visit = str(data.get("last_visit") or "")
    if not last_visit:
        return "", True
    return last_visit, False


def save_visit(path, when):
    """Write the last-visit time only when the person presses the button."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"last_visit": when, "assumed": False}
    file_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _ensure_shortlist(connection):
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


def set_state(connection, merged_id, state, note, snapshot):
    """Small copy of the shortlist write, so this page does not import piece 2.6."""
    if state not in STATES:
        raise ValueError("Invalid state.")
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    current = connection.execute("SELECT merged_id FROM shortlist WHERE merged_id = ?", (merged_id,)).fetchone()
    if current is None:
        connection.execute(
            """
            INSERT INTO shortlist (
                merged_id, state, note, updated, snapshot_title, snapshot_company,
                snapshot_location, snapshot_apply_url, snapshot_description
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                merged_id, state, note or "", now,
                snapshot.get("title") or "", snapshot.get("company") or "",
                snapshot.get("location") or "", snapshot.get("apply_url") or "",
                snapshot.get("description") or "",
            ),
        )
    else:
        connection.execute(
            "UPDATE shortlist SET state = ?, note = ?, updated = ? WHERE merged_id = ?",
            (state, note or "", now, merged_id),
        )
    connection.execute(
        "INSERT INTO shortlist_history (merged_id, state, note, changed_on) VALUES (?, ?, ?, ?)",
        (merged_id, state, note or "", now),
    )
    connection.commit()


def build_demo(folder, today):
    """Fake jobs, some first seen recently, plus one shortlisted job that closed."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    current = datetime.strptime(today, "%Y-%m-%d").date()
    merged_path = folder / "merged.sqlite"
    scores_path = folder / "scores.sqlite"
    shortlist_path = folder / "shortlist.sqlite"
    for path in (merged_path, scores_path, shortlist_path):
        if path.exists():
            path.unlink()
    visit_path = folder / "visits.json"
    if visit_path.exists():
        visit_path.unlink()
    jobs = []
    scores = []
    samples = [
        ("n1", "Policy Intern", "Example Think Tank", "London, United Kingdom", 82, "internship", "Public policy", 1, "open", ""),
        ("n2", "Banking Graduate Scheme", "Example Bank", "London, United Kingdom", 74, "graduate scheme", "Investment banking", 2, "open", ""),
        ("n3", "Asset Management Junior", "Harbour Asset Management", "Edinburgh", 61, "junior", "Asset management", 3, "open", ""),
        ("n4", "Office Coordinator", "Random Widgets", "Manchester", 33, "unclear", "", 10, "open", ""),
        ("n5", "Old Policy Role", "Example Think Tank", "London, United Kingdom", 80, "internship", "Public policy", 20, "open", ""),
        ("n6", "Ignored New Role", "Example Bank", "Remote", 90, "analyst", "Investment banking", 1, "open", ""),
        ("n7", "Excluded New Role", "Blocked Recruiters Ltd", "New York, NY, United States", 10, "internship", "Public policy", 1, "open", ""),
        ("n8", "Closed Shortlist Role", "Ledger Partners", "Edinburgh", 55, "trainee", "Audit, tax and accounting", 12, "closed", today),
    ]
    for merged_id, title, company, location, score, level, sector, age, status, closed_on in samples:
        first = (current - timedelta(days=age)).isoformat()
        deadline = (current + timedelta(days=5)).isoformat() if merged_id == "n8" else (current + timedelta(days=30)).isoformat()
        excluded = 1 if merged_id == "n7" else 0
        jobs.append((
            merged_id, title, company, location, "£28,000", "Fake description for " + title,
            first, deadline, "https://example.invalid/" + merged_id, first, today,
            status, closed_on, 1, 1, "[]",
        ))
        scores.append((
            merged_id, 0 if excluded else score, excluded,
            json.dumps([sector] if sector else []), level, None,
            json.dumps({"parts": [], "exclusion_reasons": ["demo excluded"] if excluded else [], "notes": []}),
            today, "demo", "demo",
        ))
    merged = sqlite3.connect(str(merged_path))
    merged.execute("""
        CREATE TABLE jobs_merged (
            merged_id TEXT PRIMARY KEY, title TEXT, company TEXT, location TEXT, salary TEXT,
            description TEXT, posted_date TEXT, closing_date TEXT, apply_url TEXT,
            first_seen TEXT, last_seen TEXT, status TEXT, closed_on TEXT,
            source_count INTEGER, full_description INTEGER, flags TEXT
        )
    """)
    merged.executemany("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", jobs)
    merged.commit()
    merged.close()
    scores_db = sqlite3.connect(str(scores_path))
    scores_db.execute("""
        CREATE TABLE job_scores (
            merged_id TEXT PRIMARY KEY, score INTEGER, excluded INTEGER, sectors TEXT,
            level TEXT, years_required INTEGER, breakdown TEXT, computed_on TEXT,
            profile_hash TEXT, content_hash TEXT
        )
    """)
    scores_db.executemany("INSERT INTO job_scores VALUES (?,?,?,?,?,?,?,?,?,?)", scores)
    scores_db.commit()
    scores_db.close()
    shortlist = sqlite3.connect(str(shortlist_path))
    _ensure_shortlist(shortlist)
    now = today + "T09:00:00"
    shortlist.execute(
        "INSERT INTO shortlist VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("n8", "saved", "Watch this one.", "Closed Shortlist Role", "Ledger Partners", "Edinburgh", "https://example.invalid/n8", "Fake."),
    )
    shortlist.execute(
        "INSERT INTO shortlist_history (merged_id, state, note, changed_on) VALUES (?, ?, ?, ?)",
        ("n8", "saved", "Watch this one.", now),
    )
    shortlist.execute(
        "INSERT INTO shortlist VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        ("n6", "ignored", "Not for me.", "Ignored New Role", "Example Bank", "Remote", "https://example.invalid/n6", "Fake."),
    )
    shortlist.commit()
    shortlist.close()
    return merged_path, scores_path, shortlist_path, visit_path


def data_paths():
    if (HERE / "merged.sqlite").exists():
        return {
            "merged": HERE / "merged.sqlite",
            "scores": HERE / "scores.sqlite",
            "shortlist": HERE / "shortlist.sqlite",
            "visits": HERE / "visits.json",
            "demo": False,
        }
    folder = HERE / "demo_2_9"
    return {
        "merged": folder / "merged.sqlite",
        "scores": folder / "scores.sqlite",
        "shortlist": folder / "shortlist.sqlite",
        "visits": folder / "visits.json",
        "demo": True,
    }


def load_rows(paths):
    """Read-only merged and scores. Shortlist is opened separately when a button writes."""
    merged_uri = Path(paths["merged"]).resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(merged_uri, uri=True)
    connection.row_factory = sqlite3.Row
    scores_path = Path(paths["scores"])
    if scores_path.exists():
        connection.execute("ATTACH DATABASE ? AS scoresdb", (str(scores_path.resolve()),))
    else:
        connection.execute("ATTACH DATABASE ':memory:' AS scoresdb")
        connection.execute("""
            CREATE TABLE scoresdb.job_scores (
                merged_id TEXT PRIMARY KEY, score INTEGER, excluded INTEGER, sectors TEXT,
                level TEXT, years_required INTEGER, breakdown TEXT, computed_on TEXT,
                profile_hash TEXT, content_hash TEXT
            )
        """)
    states = {}
    if Path(paths["shortlist"]).exists():
        shortlist = sqlite3.connect(str(paths["shortlist"]))
        shortlist.row_factory = sqlite3.Row
        try:
            for row in shortlist.execute("SELECT merged_id, state, note FROM shortlist"):
                states[row["merged_id"]] = {"state": row["state"], "note": row["note"]}
        except sqlite3.Error:
            pass
        shortlist.close()
    rows = []
    try:
        fetched = connection.execute("""
            SELECT m.merged_id, m.title, m.company, m.location, m.salary, m.description,
                   m.apply_url, m.first_seen, m.status, m.closed_on, m.closing_date,
                   s.score, s.excluded
            FROM jobs_merged m
            LEFT JOIN scoresdb.job_scores s ON s.merged_id = m.merged_id
        """).fetchall()
    except sqlite3.Error:
        fetched = connection.execute("SELECT * FROM jobs_merged").fetchall()
    for row in fetched:
        item = dict(row)
        extra = states.get(item["merged_id"], {})
        item["state"] = extra.get("state")
        item["note"] = extra.get("note") or ""
        item["score"] = item.get("score") or 0
        rows.append(item)
    connection.close()
    return rows


def run_demo():
    today = datetime.now().date().isoformat()
    paths = build_demo(HERE / "demo_2_9", today)
    print("PIECE 2.9 demo - new since last visit")
    print("Demo folder: " + str(HERE / "demo_2_9"))
    print("No visits.json was written. The page will treat this as a first visit (7 days ago).")
    print("Open the page with: streamlit run page_new_since_visit.py")
    print("Files: " + ", ".join(str(path) for path in paths))
    print("")
    print("Assumptions:")
    print("- Comparison uses the date part only. A job first seen on the visit date is not new.")
    print("- The last-visit file is written only by the button, never by opening the page.")
    print("- First visit assumes 7 days ago and says so. That guess is not saved.")
    print("- Ignored and excluded jobs are not listed as new.")


def run_selftest():
    try:
        rows = [
            {"merged_id": "a", "first_seen": "2026-04-12", "score": 80, "excluded": 0, "state": None, "title": "New strong"},
            {"merged_id": "b", "first_seen": "2026-04-10", "score": 90, "excluded": 0, "state": None, "title": "On the visit day"},
            {"merged_id": "c", "first_seen": "2026-04-11", "score": 40, "excluded": 1, "state": None, "title": "Excluded"},
            {"merged_id": "d", "first_seen": "2026-04-13", "score": 88, "excluded": 0, "state": "ignored", "title": "Ignored"},
            {"merged_id": "e", "first_seen": "2026-04-13", "score": 55, "excluded": 0, "state": "saved", "title": "Good"},
            {"merged_id": "f", "first_seen": "", "score": 99, "excluded": 0, "state": None, "title": "No date"},
        ]
        found = new_since(rows, "2026-04-10")
        ids = [item["merged_id"] for item in found]
        assert ids == ["a", "e"], "new jobs only, excluded and ignored dropped, highest score first"
        assert all(item["merged_id"] != "b" for item in found), "same day as the visit is not new"
        assert new_since(rows, "2026-04-10T18:30:00")[0]["merged_id"] == "a", "datetime visit uses the date part"
        assert bucket(70) == "strong", "70 is strong"
        assert bucket(69) == "good", "69 is good"
        assert bucket(50) == "good", "50 is good"
        assert bucket(49) == "other", "49 is other"
        assert bucket("nope") == "other", "bad score is other"
        alerts = shortlist_alerts(
            [
                {"merged_id": "x", "status": "closed", "closed_on": "2026-04-12", "closing_date": "2026-05-01"},
                {"merged_id": "y", "status": "open", "closed_on": "", "closing_date": "2026-04-15"},
                {"merged_id": "z", "status": "open", "closed_on": "", "closing_date": ""},
            ],
            "2026-04-10",
            "2026-04-10",
        )
        by_id = {item["merged_id"]: item["alert_reasons"] for item in alerts}
        assert "closed since last visit" in by_id["x"], "closed after the visit is an alert"
        assert "deadline within 7 days" in by_id["y"], "deadline inside 7 days is an alert"
        assert "z" not in by_id, "unknown deadline is not guessed into an alert"
        assert assumed_last_visit("2026-04-10") == "2026-04-03", "first visit is 7 days earlier"
        # new_since must not mutate the caller's row list order in a way that drops data.
        assert len(rows) == 6, "input rows are still all there"
    except AssertionError as error:
        print("SELFTEST FAILED: " + str(error))
        sys.exit(1)
    print("SELFTEST PASSED")


def _render_page():
    import streamlit as st

    st.set_page_config(page_title="PIECE 2.9 new since visit", layout="wide")
    st.info(
        "PIECE 2.9 | CHAPTER 2 | Page showing what is new since I last looked\n\n"
        "Stand-alone piece. It is not the app. It does only this one requirement."
    )
    with st.expander("What this piece does / does not do"):
        st.write(
            "This page lists jobs first seen after your last visit, plus shortlisted jobs "
            "that closed or have a deadline within 7 days. Opening the page does not mark "
            "them as seen. Only the button does that, and it asks you to confirm. "
            "It does not browse every old job and it does not apply for you."
        )

    paths = data_paths()
    today = datetime.now().date().isoformat()
    if paths["demo"] and not paths["merged"].exists():
        build_demo(paths["merged"].parent, today)
    if paths["demo"]:
        st.caption("Using demo data in demo_2_9 because merged.sqlite was not next to this script.")

    if not paths["merged"].exists():
        st.warning("No merged.sqlite and no demo file could be built.")
        return

    stored_visit, assumed = load_visit(paths["visits"])
    if assumed:
        last_visit = assumed_last_visit(today)
        st.warning("First visit: treating last visit as %s (7 days ago). This guess is not saved until you press the button." % last_visit)
    else:
        last_visit = stored_visit

    rows = load_rows(paths)
    min_score = st.slider("Minimum score", 0, 100, 40, key="new_min_score")
    fresh = [
        row for row in new_since(rows, last_visit)
        if int(row.get("score") or 0) >= int(min_score)
    ]
    st.subheader("New since %s (%s jobs)" % (last_visit[:10], len(fresh)))
    groups = {"strong": [], "good": [], "other": []}
    for row in fresh:
        groups[bucket(row.get("score"))].append(row)
    titles = {
        "strong": "Strong matches (score 70+)",
        "good": "Good (50-69)",
        "other": "Other",
    }
    shortlist_path = paths["shortlist"]
    shortlist_path.parent.mkdir(parents=True, exist_ok=True)
    writer = sqlite3.connect(str(shortlist_path))
    writer.row_factory = sqlite3.Row
    _ensure_shortlist(writer)
    for key in ("strong", "good", "other"):
        st.markdown("**%s**" % titles[key])
        if not groups[key]:
            st.caption("None.")
            continue
        for row in groups[key]:
            st.write("%s | %s | %s | score %s | %s" % (
                row.get("score"), row.get("title") or "_unknown_", row.get("company") or "_unknown_",
                row.get("location") or "_unknown_", row.get("first_seen") or "",
            ))
            note = st.text_input("Note", value=row.get("note") or "", key="note_" + row["merged_id"])
            cols = st.columns(3)
            snapshot = {
                "title": row.get("title"), "company": row.get("company"),
                "location": row.get("location"), "apply_url": row.get("apply_url"),
                "description": row.get("description"),
            }
            for column, (label, state) in zip(cols, (("Save", "saved"), ("Maybe", "maybe"), ("Ignore", "ignored"))):
                with column:
                    if st.button(label, key="new_%s_%s" % (state, row["merged_id"])):
                        set_state(writer, row["merged_id"], state, note, snapshot)
                        st.rerun()
    st.subheader("Shortlist changes")
    alerts = shortlist_alerts(
        [row for row in rows if row.get("state") in STATES],
        last_visit,
        today,
    )
    if not alerts:
        st.write("No shortlisted job closed since the last visit, and none has a deadline within 7 days.")
    for row in alerts:
        st.markdown(":red[**%s**]" % (row.get("title") or "_unknown_"))
        st.write("%s | %s" % (row.get("company") or "_unknown_", ", ".join(row["alert_reasons"])))

    st.subheader("Mark everything as seen")
    st.caption("This is the only action that updates the last-visit time. Reloading the page does not.")
    if st.button("Mark everything as seen"):
        st.session_state["confirm_seen"] = True
    if st.session_state.get("confirm_seen"):
        st.warning("This sets the last visit to now. The new list will clear next time. Continue?")
        yes, no = st.columns(2)
        with yes:
            if st.button("Yes, mark seen"):
                save_visit(paths["visits"], datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))
                st.session_state["confirm_seen"] = False
                st.rerun()
        with no:
            if st.button("No, keep the list"):
                st.session_state["confirm_seen"] = False
                st.rerun()
    writer.close()


def main():
    if "--selftest" in sys.argv:
        run_selftest()
    elif "--demo" in sys.argv:
        run_demo()
    else:
        _render_page()


if __name__ == "__main__":
    main()
