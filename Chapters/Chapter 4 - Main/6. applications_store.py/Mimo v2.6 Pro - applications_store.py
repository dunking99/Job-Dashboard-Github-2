"""
=====================================================================
PIECE 4.6  -  CHAPTER 4: Applying and tracking
REQUIREMENT: log applications and their status history
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python applications_store.py --demo     |     python applications_store.py --selftest
Depends on: nothing
=====================================================================
"""

import argparse
import datetime as dt
import sqlite3
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIVE_DB = HERE / "applications.sqlite"
DEMO_DB = HERE / "applications_demo.sqlite"

STATUSES = ("preparing", "applied", "acknowledged", "online_test", "video_interview",
            "assessment_centre", "interview", "offer", "accepted", "rejected", "withdrawn")

# Which statuses are allowed next from each one. 'force=True' overrides this.
ALLOWED_NEXT = {
    "preparing": {"applied", "withdrawn", "rejected"},
    "applied": {"acknowledged", "online_test", "video_interview", "assessment_centre",
                "interview", "rejected", "withdrawn"},
    "acknowledged": {"online_test", "video_interview", "assessment_centre", "interview",
                     "rejected", "withdrawn"},
    "online_test": {"video_interview", "assessment_centre", "interview", "rejected", "withdrawn"},
    "video_interview": {"interview", "assessment_centre", "offer", "rejected", "withdrawn"},
    "assessment_centre": {"interview", "offer", "rejected", "withdrawn"},
    "interview": {"offer", "rejected", "withdrawn"},
    "offer": {"accepted", "rejected", "withdrawn"},
    "accepted": set(),
    "rejected": set(),
    "withdrawn": set(),
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS applications(
  app_id INTEGER PRIMARY KEY,
  merged_id TEXT, company TEXT, title TEXT, location TEXT, apply_url TEXT, deadline TEXT,
  status TEXT, applied_on TEXT, cv_path TEXT, letter_path TEXT,
  next_step TEXT, next_step_date TEXT, recruiter_note TEXT, notes TEXT,
  created_on TEXT, updated_on TEXT
);
CREATE TABLE IF NOT EXISTS status_history(
  app_id INTEGER, status TEXT, changed_on TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS prefill_events(
  app_id INTEGER, ran_on TEXT, url TEXT, report_path TEXT,
  filled_count INTEGER, ask_count INTEGER
);
"""


def connect(path=None):
    """Open (and create if missing) this piece's own database."""
    path = Path(path) if path else LIVE_DB
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def create_from_job(conn, job, today=None):
    """Snapshot the job so the record survives a rebuild of the merged list."""
    today = today or dt.date.today().isoformat()
    cur = conn.execute(
        "INSERT INTO applications(merged_id, company, title, location, apply_url, deadline,"
        " status, applied_on, cv_path, letter_path, next_step, next_step_date,"
        " recruiter_note, notes, created_on, updated_on)"
        " VALUES (?,?,?,?,?,?, 'preparing', '', '', '', '', '', '', ?, ?, ?)",
        (job.get("merged_id", ""), job.get("company", "_unknown_"), job.get("title", "_unknown_"),
         job.get("location", "_unknown_"), job.get("apply_url", ""), job.get("closing_date", ""),
         job.get("snapshot_note", ""), today, today))
    app_id = cur.lastrowid
    conn.execute("INSERT INTO status_history(app_id, status, changed_on, note) VALUES (?,?,?,?)",
                 (app_id, "preparing", today, "record created"))
    conn.commit()
    return app_id


def set_status(conn, app_id, status, note="", date=None):
    """Change the status and append to the history. Refuses odd jumps unless force."""
    if status not in STATUSES:
        raise ValueError("unknown status: " + str(status))
    row = conn.execute("SELECT status FROM applications WHERE app_id=?", (app_id,)).fetchone()
    if row is None:
        raise ValueError("no such application: " + str(app_id))
    current = row["status"]
    if status != current and status not in ALLOWED_NEXT.get(current, set()):
        raise ValueError("cannot go from " + current + " to " + status + " (use force=True)")
    date = date or dt.date.today().isoformat()
    conn.execute("UPDATE applications SET status=?, updated_on=? WHERE app_id=?",
                 (status, date, app_id))
    conn.execute("INSERT INTO status_history(app_id, status, changed_on, note) VALUES (?,?,?,?)",
                 (app_id, status, date, note))
    conn.commit()


def mark_applied(conn, app_id, applied_on):
    """'applied' can ONLY be set by a human, and only with a date you give.
    Nothing in this file sets 'applied' on its own. Not even after a prefill."""
    if not applied_on:
        raise ValueError("mark_applied needs the date you applied (YYYY-MM-DD)")
    dt.date.fromisoformat(applied_on)     # raises if the date is not ISO
    conn.execute("UPDATE applications SET status='applied', applied_on=?, updated_on=? "
                 "WHERE app_id=?", (applied_on, applied_on, app_id))
    conn.execute("INSERT INTO status_history(app_id, status, changed_on, note) VALUES (?,?,?,?)",
                 (app_id, "applied", applied_on, "marked applied by hand"))
    conn.commit()


def set_next_step(conn, app_id, text, date):
    conn.execute("UPDATE applications SET next_step=?, next_step_date=?, updated_on=? "
                 "WHERE app_id=?", (text, date, dt.date.today().isoformat(), app_id))
    conn.commit()


def log_prefill(conn, app_id, url, report_path, filled_count, ask_count):
    """Record that a form was pre-filled. This does NOT change the status."""
    conn.execute("INSERT INTO prefill_events(app_id, ran_on, url, report_path,"
                 " filled_count, ask_count) VALUES (?,?,?,?,?,?)",
                 (app_id, dt.date.today().isoformat(), url, report_path,
                  filled_count, ask_count))
    conn.commit()


def by_status(conn):
    """{status: [rows]} with the newest update first."""
    out = {}
    for status in STATUSES:
        rows = conn.execute("SELECT * FROM applications WHERE status=? "
                            "ORDER BY updated_on DESC", (status,)).fetchall()
        if rows:
            out[status] = rows
    return out


def list_active(conn):
    """Everything not closed."""
    return conn.execute(
        "SELECT * FROM applications WHERE status NOT IN ('accepted','rejected','withdrawn')"
        " ORDER BY updated_on DESC").fetchall()


def stale(conn, days=14, today=None):
    """Applied or acknowledged with no update for N days. Suggests only."""
    today = today or dt.date.today()
    cut = (today - dt.timedelta(days=days)).isoformat()
    return conn.execute(
        "SELECT * FROM applications WHERE status IN ('applied','acknowledged') "
        "AND updated_on <= ? ORDER BY updated_on", (cut,)).fetchall()


def already_applied(conn, merged_id):
    """The application row for this merged job, or None."""
    return conn.execute("SELECT * FROM applications WHERE merged_id=?",
                        (merged_id,)).fetchone()


def history(conn, app_id):
    return conn.execute("SELECT * FROM status_history WHERE app_id=? ORDER BY changed_on, history.rowid",
                        (app_id,)).fetchall()


def main():
    parser = argparse.ArgumentParser(description="PIECE 4.6 - log applications and statuses.")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.demo:
        if DEMO_DB.exists():
            DEMO_DB.unlink()
        conn = connect(DEMO_DB)
        demo_jobs = [
            {"merged_id": "m-001", "company": "Example Bank", "title": "Graduate Analyst",
             "location": "London", "apply_url": "https://example.invalid/1", "closing_date": "2026-04-01"},
            {"merged_id": "m-002", "company": "Example Council", "title": "Policy Graduate",
             "location": "Leeds", "apply_url": "https://example.invalid/2", "closing_date": "2026-03-10"},
            {"merged_id": "m-003", "company": "Example Institute", "title": "Research Assistant",
             "location": "_unknown_", "apply_url": "https://example.invalid/3", "closing_date": ""},
        ]
        print("PIECE 4.6 --demo")
        print("Wrote fake applications to: " + str(DEMO_DB))
        for job in demo_jobs:
            app_id = create_from_job(conn, job, today="2026-03-01")
            print("  created app " + str(app_id) + " " + job["company"] + " - " + job["title"])
        set_status(conn, 1, "applied", note="marked by hand", date="2026-03-02")
        set_status(conn, 1, "interview", note="first round", date="2026-03-12")
        mark_applied(conn, 2, "2026-03-03")
        set_next_step(conn, 2, "Online test", "2026-03-20")
        log_prefill(conn, 1, "https://example.invalid/1", "prefill_reports/x.json", 6, 3)
        print("")
        for status, rows in by_status(conn).items():
            print("  " + status + ": " + str(len(rows)))
        print("  stale (14 days): " + str([r["app_id"] for r in stale(conn, 14, dt.date(2026, 3, 20))]))
        conn.close()
        return

    if args.selftest:
        if DEMO_DB.exists():
            DEMO_DB.unlink()
        conn = connect(DEMO_DB)
        a = create_from_job(conn, {"merged_id": "m1", "company": "Example Bank",
                                   "title": "Analyst", "location": "London",
                                   "apply_url": "u", "closing_date": "2026-04-01"}, today="2026-03-01")
        b = create_from_job(conn, {"merged_id": "m2", "company": "Example Council",
                                   "title": "Policy", "location": "Leeds",
                                   "apply_url": "u", "closing_date": ""}, today="2026-03-01")
        assert a == 1 and b == 2

        assert conn.execute("SELECT status FROM applications WHERE app_id=1").fetchone()["status"] == "preparing"
        assert len(history(conn, a)) == 1

        set_status(conn, a, "applied", note="by hand", date="2026-03-02")
        assert conn.execute("SELECT status FROM applications WHERE app_id=1").fetchone()["status"] == "applied"
        assert len(history(conn, a)) == 2
        assert history(conn, a)[-1]["changed_on"] == "2026-03-02"

        try:
            set_status(conn, a, "offer", date="2026-03-05")
            raise AssertionError("preparing/applied straight to offer must be refused")
        except ValueError:
            pass

        set_status(conn, a, "offer", date="2026-03-06", note="forced")
        assert conn.execute("SELECT status FROM applications WHERE app_id=1").fetchone()["status"] == "offer"

        try:
            mark_applied(conn, b, "")
            raise AssertionError("mark_applied must need a date")
        except ValueError:
            pass
        assert conn.execute("SELECT status FROM applications WHERE app_id=2").fetchone()["status"] == "preparing"

        mark_applied(conn, b, "2026-03-03")
        row = conn.execute("SELECT * FROM applications WHERE app_id=2").fetchone()
        assert row["status"] == "applied" and row["applied_on"] == "2026-03-03"

        set_next_step(conn, b, "Online test", "2026-03-20")
        assert conn.execute("SELECT next_step FROM applications WHERE app_id=2").fetchone()["next_step"] == "Online test"

        log_prefill(conn, a, "u", "r.json", 3, 2)
        assert conn.execute("SELECT COUNT(*) c FROM prefill_events").fetchone()["c"] == 1
        assert conn.execute("SELECT status FROM applications WHERE app_id=1").fetchone()["status"] == "offer"

        assert already_applied(conn, "m2")["app_id"] == 2
        assert already_applied(conn, "nope") is None

        assert set(by_status(conn).keys()) == {"offer", "applied"}

        s = stale(conn, 14, dt.date(2026, 3, 20))
        assert [r["app_id"] for r in s] == [2]
        assert stale(conn, 14, dt.date(2026, 3, 4)) == []

        assert "accepted" in str(ALLOWED_NEXT["offer"])
        try:
            set_status(conn, b, "banana")
            raise AssertionError("unknown status must be refused")
        except ValueError:
            pass

        conn.execute("UPDATE applications SET company='Example Bank' WHERE app_id=1")
        conn.commit()
        assert already_applied(conn, "m1")["company"] == "Example Bank"
        conn.close()
        print("SELFTEST PASSED")
        return

    parser.print_help()


if __name__ == "__main__":
    main()
