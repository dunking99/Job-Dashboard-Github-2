"""
=====================================================================
PIECE 4.7  -  CHAPTER 4: Applying and tracking
REQUIREMENT: page showing my applications by stage
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python page_pipeline.py --demo     |     python page_pipeline.py --selftest
             streamlit run page_pipeline.py
Depends on: nothing (it opens applications.sqlite itself; in --demo it makes a fake one)
=====================================================================
"""

import argparse
import datetime as dt
import json
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIVE_DB = HERE / "applications.sqlite"
DEMO_DB = HERE / "applications_demo.sqlite"

COLUMNS = ["Preparing", "Applied / Acknowledged", "Tests and interviews", "Offer",
           "Closed (rejected / withdrawn / accepted)"]

STATUS_LIST = ("preparing", "applied", "acknowledged", "online_test", "video_interview",
               "assessment_centre", "interview", "offer", "accepted", "rejected", "withdrawn")


def group_for(status):
    """Which column a status belongs to. Unknown -> the last column."""
    s = (status or "").lower()
    if s == "preparing":
        return COLUMNS[0]
    if s in ("applied", "acknowledged"):
        return COLUMNS[1]
    if s in ("online_test", "video_interview", "assessment_centre", "interview"):
        return COLUMNS[2]
    if s == "offer":
        return COLUMNS[3]
    return COLUMNS[4]


def days_left(date_text, today):
    """Whole days from today to the date. None when there is no usable date."""
    if not date_text:
        return None
    try:
        return (dt.date.fromisoformat(date_text) - today).days
    except ValueError:
        return None


def is_stale(updated_on, today, days=14):
    """True when nothing has changed for N days. Only ever a warning."""
    if not updated_on:
        return True
    try:
        return (today - dt.date.fromisoformat(updated_on)).days >= days
    except ValueError:
        return True


def load_rows(db_path):
    """Read the applications straight out of SQLite."""
    if not Path(db_path).exists():
        return []
    conn = sqlite3.connect("file:" + str(db_path) + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rows = [dict(r) for r in conn.execute("SELECT * FROM applications").fetchall()]
    conn.close()
    return rows


def make_demo_db(path):
    """A tiny fake applications file so the page has something to show."""
    if Path(path).exists():
        Path(path).unlink()
    conn = sqlite3.connect(str(path))
    conn.executescript("""
      CREATE TABLE applications(
        app_id INTEGER PRIMARY KEY, merged_id TEXT, company TEXT, title TEXT, location TEXT,
        apply_url TEXT, deadline TEXT, status TEXT, applied_on TEXT, cv_path TEXT,
        letter_path TEXT, next_step TEXT, next_step_date TEXT, recruiter_note TEXT,
        notes TEXT, created_on TEXT, updated_on TEXT);
    """)
    demo = [
        ("m-1", "Example Bank", "Graduate Analyst", "London", "2026-04-02", "preparing", "",
         "", "2026-03-20", "2026-03-18"),
        ("m-2", "Example Council", "Policy Graduate", "Leeds", "2026-03-12", "applied", "2026-03-01",
         "Online test", "2026-03-22", "2026-03-02"),
        ("m-3", "Example Institute", "Research Assistant", "_unknown_", "", "interview", "2026-02-20",
         "First round interview", "2026-03-19", "2026-02-25"),
        ("m-4", "Example Asset Management", "Investment Operations Graduate", "Bristol", "",
         "offer", "2026-02-10", "Reply to the offer", "2026-03-25", "2026-03-16"),
        ("m-5", "Example Ministry", "Fast Stream Analyst", "Manchester", "2026-01-30", "rejected",
         "2026-01-12", "", "", "2026-02-14"),
    ]
    for i, (m, company, title, loc, dl, status, applied, ns, nsd, upd) in enumerate(demo, start=1):
        conn.execute("INSERT INTO applications VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     (i, m, company, title, loc, "https://example.invalid/" + str(i), dl,
                      status, applied, "cv_" + str(i) + ".pdf", "letter_" + str(i) + ".pdf",
                      ns, nsd, "note " + str(i), "", "2026-02-01", upd))
    conn.commit()
    conn.close()
    return path


# ------------------------------------------------------------------
# Streamlit page
# ------------------------------------------------------------------
def run_page(db_path):
    import streamlit as st

    st.set_page_config(page_title="4.7 pipeline", page_icon=":card_index_dividers:")
    st.info("PIECE 4.7 | CHAPTER 4 | see my applications by stage. "
            "Stand-alone piece. It is not the app. It does only this one requirement.")
    with st.expander("What this piece does / does not do"):
        st.write("It shows your applications as cards in five columns, one column per stage.")
        st.write("It does NOT apply for anything, does NOT send anything, and does NOT change "
                 "a job's record. Changing a status here only adds to your own history.")

    if not Path(db_path).exists() and DEMO_DB.exists():
        db_path = DEMO_DB
        st.warning("No applications database found, so this page is showing the fake demo data.")
    if not Path(db_path).exists():
        st.warning("No applications database found. Run with --demo first to make a fake one.")
        return

    rows = load_rows(db_path)
    today = dt.date.today()
    hide_closed = st.toggle("Hide closed (rejected / withdrawn / accepted)", value=False)
    text_filter = st.text_input("Filter by company or title", "")

    def matches(row):
        if hide_closed and group_for(row["status"]) == COLUMNS[4]:
            return False
        if text_filter:
            hay = (row["company"] + " " + row["title"]).lower()
            return text_filter.lower() in hay
        return True

    shown = [r for r in rows if matches(r)]
    counts = {}
    for c in COLUMNS:
        counts[c] = sum(1 for r in shown if group_for(r["status"]) == c)
    st.write("  |  ".join(c + ": " + str(counts[c]) for c in COLUMNS))

    cols = st.columns(len(COLUMNS))
    for i, column in enumerate(COLUMNS):
        with cols[i]:
            st.markdown("##### " + column)
            for row in [r for r in shown if group_for(r["status"]) == column]:
                date_text = row["next_step_date"] or row["deadline"] or ""
                left = days_left(date_text, today)
                badge = "" if left is None else (" in " + str(left) + "d" if left >= 0 else " " + str(left) + "d")
                with st.container(border=True):
                    st.markdown("**" + row["company"] + "**  \n" + row["title"])
                    st.caption((date_text or "no date") + badge
                               + "  |  updated " + (row["updated_on"] or "_unknown_"))
                    if is_stale(row["updated_on"], today):
                        st.warning("stale: no update for 14+ days")
                    with st.expander("Update"):
                        new_status = st.selectbox("status", STATUS_LIST,
                                                  index=STATUS_LIST.index(row["status"]),
                                                  key="s" + str(row["app_id"]))
                        note = st.text_input("note", key="n" + str(row["app_id"]))
                        if st.button("Save", key="b" + str(row["app_id"])):
                            conn = sqlite3.connect(str(db_path))
                            conn.execute("UPDATE applications SET status=?, updated_on=? WHERE app_id=?",
                                         (new_status, today.isoformat(), row["app_id"]))
                            conn.execute("INSERT INTO status_history VALUES (?,?,?,?)",
                                         (row["app_id"], new_status, today.isoformat(), note))
                            conn.commit()
                            conn.close()
                            st.rerun()
                        if row["status"] != "applied":
                            mark_date = st.date_input("date you applied", today,
                                                      key="d" + str(row["app_id"]))
                            if st.checkbox("I confirm I applied", key="c" + str(row["app_id"])):
                                if st.button("Mark applied", key="m" + str(row["app_id"])):
                                    conn = sqlite3.connect(str(db_path))
                                    conn.execute("UPDATE applications SET status='applied',"
                                                 " applied_on=?, updated_on=? WHERE app_id=?",
                                                 (mark_date.isoformat(), mark_date.isoformat(),
                                                  row["app_id"]))
                                    conn.commit()
                                    conn.close()
                                    st.rerun()
                        st.write("history:")
                        conn = sqlite3.connect("file:" + str(db_path) + "?mode=ro", uri=True)
                        for h in conn.execute("SELECT * FROM status_history WHERE app_id=? "
                                              "ORDER BY changed_on", (row["app_id"],)):
                            st.write("  " + str(h[2]) + "  " + str(h[1]) + "  " + str(h[3]))
                        conn.close()
                        st.write("files: " + (row["cv_path"] or "-") + " , " + (row["letter_path"] or "-"))


def running_in_streamlit():
    """True when this file is being run by 'streamlit run'.
    Streamlit sets up a script-run context while it executes the page."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        return get_script_run_ctx() is not None
    except Exception:
        return False


def main():
    # 'streamlit run page_pipeline.py' runs this file too, so open the page at
    # once instead of trying to read command line flags.
    if running_in_streamlit():
        run_page(LIVE_DB)
        return
    parser = argparse.ArgumentParser(description="PIECE 4.7 - applications by stage.")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.demo:
        make_demo_db(DEMO_DB)
        print("PIECE 4.7 --demo")
        print("Wrote 5 fake applications to: " + str(DEMO_DB))
        print("Now run:  streamlit run page_pipeline.py")
        print("(the page reads applications.sqlite, so copy or rename the demo file if you want)")
        return

    if args.selftest:
        assert group_for("preparing") == "Preparing"
        assert group_for("applied") == "Applied / Acknowledged"
        assert group_for("acknowledged") == "Applied / Acknowledged"
        assert group_for("online_test") == "Tests and interviews"
        assert group_for("interview") == "Tests and interviews"
        assert group_for("offer") == "Offer"
        assert group_for("rejected") == COLUMNS[4]
        assert group_for("nonsense") == COLUMNS[4], "unknown status goes to the last column"
        assert group_for("") == COLUMNS[4]

        t = dt.date(2026, 3, 2)
        assert days_left("2026-03-02", t) == 0
        assert days_left("2026-03-03", t) == 1
        assert days_left("2026-02-28", t) == -2
        assert days_left("", t) is None
        assert days_left("not-a-date", t) is None

        assert is_stale("2026-02-15", t) is True
        assert is_stale("2026-03-01", t) is False
        assert is_stale("", t) is True
        assert is_stale("2026-02-16", t) is True, "exactly 14 days counts as stale"

        make_demo_db(DEMO_DB)
        rows = load_rows(DEMO_DB)
        assert len(rows) == 5
        assert any(r["status"] == "offer" for r in rows)
        print("SELFTEST PASSED")
        return

    parser.print_help()


if __name__ == "__main__":
    main()
