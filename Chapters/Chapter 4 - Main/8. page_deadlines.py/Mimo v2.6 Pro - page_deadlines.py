"""
=====================================================================
PIECE 4.8  -  CHAPTER 4: Applying and tracking
REQUIREMENT: page showing deadlines and next steps
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python page_deadlines.py --demo     |     python page_deadlines.py --selftest
             streamlit run page_deadlines.py
Depends on: nothing (reads shortlist.sqlite and applications.sqlite; --demo makes fakes)
=====================================================================
"""

import argparse
import datetime as dt
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHORTLIST_DB = HERE / "shortlist.sqlite"
APPS_DB = HERE / "applications.sqlite"
DEMO_DIR = HERE / "demo_data"

BUCKETS = ["Overdue", "Today", "This week", "This month", "Later", "No date"]
DEFAULT_LEAD_DAYS = 3
ROLLING_DAYS = 14   # seen this long ago with no closing date -> apply soon


def bucket(date_text, today):
    """Which section a date belongs in. Empty date -> 'No date'."""
    if not date_text:
        return "No date"
    try:
        d = dt.date.fromisoformat(date_text)
    except ValueError:
        return "No date"
    diff = (d - today).days
    if diff < 0:
        return "Overdue"
    if diff == 0:
        return "Today"
    if diff <= 7:
        return "This week"
    if diff <= 31:
        return "This month"
    return "Later"


def apply_by(deadline, lead_days=DEFAULT_LEAD_DAYS):
    """The day you should aim to start: the deadline minus the lead time."""
    if not deadline:
        return ""
    try:
        d = dt.date.fromisoformat(deadline)
    except ValueError:
        return ""
    return (d - dt.timedelta(days=lead_days)).isoformat()


def make_demo_data():
    """Two tiny fake SQLite files next to this script."""
    DEMO_DIR.mkdir(exist_ok=True)
    sl = DEMO_DIR / "shortlist.sqlite"
    ap = DEMO_DIR / "applications.sqlite"
    for p in (sl, ap):
        if p.exists():
            p.unlink()
    c = sqlite3.connect(str(sl))
    c.executescript("""
      CREATE TABLE shortlist(merged_id TEXT PRIMARY KEY, company TEXT, title TEXT,
        closing_date TEXT, apply_url TEXT, first_seen TEXT, readiness TEXT);
    """)
    today = dt.date.today()
    rows = [
        ("m-1", "Example Bank", "Graduate Analyst", (today + dt.timedelta(days=2)).isoformat(),
         "https://example.invalid/1", (today - dt.timedelta(days=30)).isoformat(), "2 things to fix"),
        ("m-2", "Example Council", "Policy Graduate", (today - dt.timedelta(days=1)).isoformat(),
         "https://example.invalid/2", (today - dt.timedelta(days=9)).isoformat(), "ready"),
        ("m-3", "Example Institute", "Research Assistant", "",
         "https://example.invalid/3", (today - dt.timedelta(days=20)).isoformat(), "ready"),
        ("m-4", "Example Asset Management", "Operations Graduate", (today + dt.timedelta(days=40)).isoformat(),
         "https://example.invalid/4", (today - dt.timedelta(days=2)).isoformat(), "ready"),
    ]
    c.executemany("INSERT INTO shortlist VALUES (?,?,?,?,?,?,?)", rows)
    c.commit()
    c.close()

    c = sqlite3.connect(str(ap))
    c.executescript("""
      CREATE TABLE applications(app_id INTEGER PRIMARY KEY, merged_id TEXT, company TEXT,
        title TEXT, status TEXT, applied_on TEXT, next_step TEXT, next_step_date TEXT,
        updated_on TEXT, readiness TEXT);
    """)
    apps = [
        (1, "m-9", "Example Bank", "Graduate Analyst", "interview", "2026-01-05",
         "First round interview", (today + dt.timedelta(days=1)).isoformat(), today.isoformat(), ""),
        (2, "m-8", "Example Council", "Policy Graduate", "online_test", "2026-01-10",
         "Online test", (today + dt.timedelta(days=9)).isoformat(), today.isoformat(), ""),
        (3, "m-7", "Example Institute", "Research Assistant", "applied", "2026-01-12",
         "Chase if no reply", "", today.isoformat(), ""),
    ]
    c.executemany("INSERT INTO applications VALUES (?,?,?,?,?,?,?,?,?,?)", apps)
    c.commit()
    c.close()
    return sl, ap


def collect_rows(shortlist_rows, app_rows, today, lead_days=DEFAULT_LEAD_DAYS):
    """One list of dated rows, ready to be sorted and bucketed."""
    out = []
    for r in shortlist_rows:
        closing = r["closing_date"]
        first_seen = dt.date.fromisoformat(r["first_seen"]) if r["first_seen"] else today
        note = r.get("readiness") or ""
        if not closing and (today - first_seen).days > ROLLING_DAYS:
            note = (note + " | may close early; apply soon").strip(" |")
        out.append({"type": "deadline", "icon": "D", "company": r["company"], "title": r["title"],
                    "date": closing, "days_left": None if not closing else
                    (dt.date.fromisoformat(closing) - today).days,
                    "next": "send the application", "apply_by": apply_by(closing, lead_days),
                    "note": note})
    for a in app_rows:
        out.append({"type": "next_step", "icon": "N", "company": a["company"], "title": a["title"],
                    "date": a["next_step_date"], "days_left": None if not a["next_step_date"] else
                    (dt.date.fromisoformat(a["next_step_date"]) - today).days,
                    "next": a["next_step"] or "_unknown_", "apply_by": "", "note": ""})
    out.sort(key=lambda x: (x["date"] == "", x["date"]))
    for row in out:
        row["bucket"] = bucket(row["date"], today)
    return out


def run_page(shortlist_path, apps_path):
    import streamlit as st

    st.set_page_config(page_title="4.8 deadlines", page_icon=":alarm_clock:")
    st.info("PIECE 4.8 | CHAPTER 4 | never miss a deadline or next step. "
            "Stand-alone piece. It is not the app. It does only this one requirement.")
    with st.expander("What this piece does / does not do"):
        st.write("It puts every deadline and every next step into one list, sorted by date.")
        st.write("It does NOT apply for you, does NOT move any date, and does NOT send reminders.")

    if (not Path(shortlist_path).exists() or not Path(apps_path).exists()) \
            and (DEMO_DIR / "shortlist.sqlite").exists():
        shortlist_path = DEMO_DIR / "shortlist.sqlite"
        apps_path = DEMO_DIR / "applications.sqlite"
        st.warning("No real data found, so this page is showing the fake demo data.")
    if not Path(shortlist_path).exists() or not Path(apps_path).exists():
        st.warning("No data found. Run with --demo first to make fake files.")
        return

    today = dt.date.today()
    lead = st.number_input("Apply-by lead time (days before the deadline)", value=DEFAULT_LEAD_DAYS)

    def read(path, sql):
        conn = sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        rows = [dict(r) for r in conn.execute(sql)]
        conn.close()
        return rows

    shortlist = read(shortlist_path, "SELECT * FROM shortlist")
    apps = read(apps_path, "SELECT * FROM applications")
    applied_ids = {a["merged_id"] for a in apps}
    shortlist = [r for r in shortlist if r["merged_id"] not in applied_ids]
    rows = collect_rows(shortlist, apps, today, lead)

    soon = [r for r in rows if r["days_left"] is not None and r["days_left"] <= 2]
    if soon:
        st.error(str(len(soon)) + " thing(s) are due within 48 hours: "
                 + "; ".join(r["company"] + " " + r["title"] for r in soon))

    kinds = ["Deadlines", "Next steps"]
    chosen = st.pills("Show", kinds, selection_mode="multi", default=kinds)
    for b in BUCKETS:
        rows_in = [r for r in rows if r["bucket"] == b
                   and (("Deadlines" in chosen and r["type"] == "deadline")
                        or ("Next steps" in chosen and r["type"] == "next_step"))]
        if not rows_in:
            continue
        st.markdown("#### " + b)
        for r in rows_in:
            st.write((":calendar: " if r["type"] == "deadline" else ":footprints: ")
                     + "**" + r["company"] + "** — " + r["title"]
                     + "  |  " + (r["date"] or "no date")
                     + ("  |  " + str(r["days_left"]) + "d" if r["days_left"] is not None else "")
                     + "  |  do next: " + r["next"]
                     + ("  |  apply by " + r["apply_by"] if r["apply_by"] else "")
                     + ("  |  " + r["note"] if r["note"] else ""))


def running_in_streamlit():
    """True when this file is being run by 'streamlit run'.
    Streamlit sets up a script-run context while it executes the page."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        return get_script_run_ctx() is not None
    except Exception:
        return False


def main():
    # 'streamlit run page_deadlines.py' runs this file too, so open the page at
    # once instead of trying to read command line flags.
    if running_in_streamlit():
        run_page(SHORTLIST_DB, APPS_DB)
        return
    parser = argparse.ArgumentParser(description="PIECE 4.8 - deadlines and next steps.")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.demo:
        sl, ap = make_demo_data()
        print("PIECE 4.8 --demo")
        print("Wrote fake shortlist to: " + str(sl))
        print("Wrote fake applications to: " + str(ap))
        print("Now run:  streamlit run page_deadlines.py")
        return

    if args.selftest:
        t = dt.date(2024, 3, 1)
        assert bucket("2024-03-01", t) == "Today"
        assert bucket("2024-03-02", t) == "This week"
        assert bucket("2024-02-29", t) == "This week", "leap day is tomorrow-ish, not overdue"
        assert bucket("2024-02-28", t) == "Overdue"
        assert bucket("2024-02-29", dt.date(2024, 3, 2)) == "Overdue"
        assert bucket("2024-03-08", t) == "This week"
        assert bucket("2024-03-09", t) == "This month"
        assert bucket("2024-04-01", t) == "This month"
        assert bucket("2024-04-02", t) == "Later"
        assert bucket("", t) == "No date"
        assert bucket("not-a-date", t) == "No date"
        assert bucket("2024-03-01", dt.date(2024, 3, 1)) == "Today"

        assert apply_by("2024-03-10", 3) == "2024-03-07"
        assert apply_by("2024-03-10", 0) == "2024-03-10"
        assert apply_by("2024-03-01", 3) == "2024-02-27", "crosses the month boundary"
        assert apply_by("2024-03-01", 30) == "2024-01-31"
        assert apply_by("", 3) == ""
        assert apply_by("bad", 3) == ""

        sl, ap = make_demo_data()
        assert sl.exists() and ap.exists()
        rows = collect_rows([{"closing_date": "", "first_seen": "2020-01-01", "company": "C",
                              "title": "T", "readiness": ""}], [], t)
        assert "may close early" in rows[0]["note"]
        print("SELFTEST PASSED")
        return

    parser.print_help()


if __name__ == "__main__":
    main()
