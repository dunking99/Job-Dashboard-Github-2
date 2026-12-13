"""
=====================================================================
PIECE 2.9  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Show what is new since I last looked
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  streamlit run page_new_since_visit.py  |  python page_new_since_visit.py --selftest
Depends on: nothing. It holds its own COPY of piece 2.6 (only set_state /
            states_for) so it can write shortlist.sqlite alone.
Reads:   merged.sqlite (read-only), scores.sqlite, shortlist.sqlite
Writes:  shortlist.sqlite and visits.json (its own file)
With no merged.sqlite next to this script it builds and uses demo files.
=====================================================================
"""

import argparse
import json
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

UNKNOWN = "_unknown_"
FIRST_VISIT_DAYS_BACK = 7     # first ever visit: pretend I looked a week ago

# ---------------------------------------------------------------------
# COPY of piece 2.6 (reduced): just enough to record a decision.
# ---------------------------------------------------------------------
def sl_open(path):
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE IF NOT EXISTS shortlist(
        merged_id TEXT PRIMARY KEY, state TEXT NOT NULL, note TEXT DEFAULT '', updated TEXT,
        snapshot_title TEXT, snapshot_company TEXT, snapshot_location TEXT,
        snapshot_apply_url TEXT, snapshot_description TEXT)""")
    conn.commit()
    return conn


def sl_set(conn, merged_id, state, note="", snapshot=None):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    s = snapshot or {}
    conn.execute(
        "INSERT INTO shortlist(merged_id,state,note,updated,snapshot_title,snapshot_company,"
        "snapshot_location,snapshot_apply_url,snapshot_description) VALUES (?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(merged_id) DO UPDATE SET state=excluded.state, updated=excluded.updated",
        (merged_id, state, (note or "")[:5000], now, s.get("title", UNKNOWN),
         s.get("company", UNKNOWN), s.get("location", UNKNOWN), s.get("apply_url", ""),
         s.get("description", UNKNOWN)))
    conn.commit()


def sl_states(conn, ids):
    ids = [i for i in ids if i]
    if not ids:
        return {}
    return {r[0]: r[1] for r in conn.execute(
        "SELECT merged_id, state FROM shortlist WHERE merged_id IN (%s)" % ",".join("?" * len(ids)),
        ids)}


# ---------------------------------------------------------------------
# The pure functions under test
# ---------------------------------------------------------------------
def new_since(rows, last_visit):
    """Keep only the rows first seen after last_visit.

    last_visit is an ISO date string or None. A row with no first_seen can never
    be shown as new (we cannot tell), so it is left out and that is honest.
    """
    if not last_visit:
        return []
    if isinstance(last_visit, datetime):
        last_visit = last_visit.strftime("%Y-%m-%d")
    last_visit = str(last_visit)[:10]
    out = []
    for row in rows:
        first = (row.get("first_seen") or "")[:10]
        if first and first > last_visit:
            out.append(row)
    return out


def bucket(score):
    """Put a score into one of three plain-English groups."""
    try:
        score = int(score)
    except (TypeError, ValueError):
        return "Other"
    if score >= 70:
        return "Strong matches (score 70+)"
    if score >= 50:
        return "Good (50-69)"
    return "Other"


# ---------------------------------------------------------------------
# Demo data
# ---------------------------------------------------------------------
def build_demo(merged_path, scores_path, shortlist_path):
    if not Path(merged_path).exists():
        conn = sqlite3.connect(merged_path)
        conn.execute("""CREATE TABLE jobs_merged(merged_id TEXT PRIMARY KEY, title TEXT, company TEXT,
            location TEXT, salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT,
            apply_url TEXT, job_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT,
            closed_on TEXT, source_count INTEGER, full_description INTEGER, flags TEXT)""")
        conn.commit()
        conn.close()
    if not Path(scores_path).exists():
        conn = sqlite3.connect(scores_path)
        conn.execute("""CREATE TABLE job_scores(merged_id TEXT PRIMARY KEY, score INTEGER,
            excluded INTEGER, sectors TEXT, level TEXT, years_required INTEGER, breakdown TEXT,
            computed_on TEXT, profile_hash TEXT)""")
        conn.commit()
        conn.close()
    if not Path(shortlist_path).exists():
        conn = sl_open(shortlist_path)
        conn.commit()
        conn.close()

    today = date.today()
    merged = sqlite3.connect(merged_path)
    scores = sqlite3.connect(scores_path)
    titles = ["Graduate Policy Analyst", "Risk Graduate", "Economist", "M&A Analyst",
              "Audit Trainee", "MP Caseworker"]
    for i in range(14):
        mid = "m%03d" % i
        new = i < 6                      # six jobs are new since the demo visit date
        first_seen = (today - timedelta(days=1 if new else 20)).isoformat()
        closing = (today + timedelta(days=(i % 5))).isoformat() if i % 2 else ""
        if merged.execute("SELECT 1 FROM jobs_merged WHERE merged_id=?", (mid,)).fetchone():
            continue
        merged.execute("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (mid, titles[i % len(titles)], "Example Employer %d" % i,
                        "London, United Kingdom", "\u00a330,000", "Advert text.", first_seen,
                        closing, "https://example.invalid/%s" % mid, "", first_seen, first_seen,
                        "open", "", 1 + (i % 3), 1, "[]"))
        scores.execute("INSERT INTO job_scores VALUES (?,?,?,?,?,?,?,?,?)",
                       (mid, 80 - (i * 5) % 60, 1 if i == 13 else 0, '[]', 'graduate scheme',
                        None, '{}', 'demo', 'demohash'))
    merged.commit()
    scores.commit()
    merged.close()
    scores.close()


# ---------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------
def run_page():
    import streamlit as st

    st.set_page_config(page_title="PIECE 2.9 new since last visit", layout="wide")
    st.info("PIECE 2.9 | CHAPTER 2 | What is new since I last looked\n\n"
            "Stand-alone piece. It is not the app. It does only this one requirement.",
            icon="\u2139")
    with st.expander("What this piece does / does not do"):
        st.markdown("DOES: lists jobs first seen after your last visit, in three score groups, and "
                    "warns you about shortlisted jobs that closed or close within 7 days.\n\n"
                    "DOES NOT: change your last-visit time unless you press the button, so "
                    "reloading the page never loses the list. It does not fetch anything.")

    demo = not Path("merged.sqlite").exists()
    if demo:
        merged_path, scores_path, shortlist_path = ("merged_demo.sqlite", "scores_demo.sqlite",
                                                    "shortlist_demo.sqlite")
        build_demo(merged_path, scores_path, shortlist_path)
        st.warning("No merged.sqlite found, so this page is using DEMO files it made itself.")
    else:
        merged_path, scores_path, shortlist_path = "merged.sqlite", "scores.sqlite", "shortlist.sqlite"

    visits_path = Path("visits.json")
    visits = {}
    if visits_path.exists():
        try:
            visits = json.loads(visits_path.read_text(encoding="utf-8"))
        except ValueError:
            visits = {}
    last_visit = visits.get("last_visit", "")
    first_ever = not last_visit
    shown_last_visit = last_visit or (date.today() - timedelta(days=FIRST_VISIT_DAYS_BACK)).isoformat()
    if first_ever:
        st.info("This is your first visit, so \"last visit\" has been treated as %s "
                "(%d days ago). Nothing is saved until you press the button below."
                % (shown_last_visit, FIRST_VISIT_DAYS_BACK))

    merged = sqlite3.connect("file:%s?mode=ro" % Path(merged_path).as_posix(), uri=True)
    merged.row_factory = sqlite3.Row
    scores = sqlite3.connect(scores_path)
    shortlist = sl_open(shortlist_path)

    min_score = st.slider("Minimum score", 0, 100, st.session_state.get("nsv_min_score", 40))
    st.session_state["nsv_min_score"] = min_score

    sql = ("SELECT m.merged_id, m.title, m.company, m.location, m.salary, m.first_seen, "
           "m.closing_date, m.apply_url, m.description, m.full_description, "
           "COALESCE(s.score,0) AS score, COALESCE(s.excluded,0) AS excluded "
           "FROM jobs_merged m LEFT JOIN job_scores s ON s.merged_id = m.merged_id "
           "WHERE COALESCE(s.excluded,0) = 0 AND COALESCE(s.score,0) >= ? "
           "ORDER BY s.score DESC")
    rows = [dict(r) for r in merged.execute(sql, (min_score,))]
    new_rows = new_since(rows, shown_last_visit)
    states = sl_states(shortlist, [r["merged_id"] for r in new_rows])
    new_rows = [r for r in new_rows if states.get(r["merged_id"]) != "ignored"]

    st.header("New since %s (%d jobs)" % (shown_last_visit, len(new_rows)))
    if first_ever:
        st.caption("(First ever visit: the last visit was assumed to be %d days ago.)"
                   % FIRST_VISIT_DAYS_BACK)

    groups = {"Strong matches (score 70+)": [], "Good (50-69)": [], "Other": []}
    for r in new_rows:
        groups[bucket(r["score"])].append(r)

    for name, items in groups.items():
        st.subheader("%s (%d)" % (name, len(items)))
        if not items:
            st.caption("Nothing here.")
        for r in items:
            with st.container(border=True):
                st.markdown("**%s** - %s  |  score %s  |  %s  |  %s  |  first seen %s"
                            % (r["title"], r["company"], r["score"], r["location"], r["salary"],
                               r["first_seen"]))
                if r["apply_url"]:
                    st.markdown("[Apply page](%s)" % r["apply_url"])
                b1, b2, b3 = st.columns(3)
                snap = {"title": r["title"], "company": r["company"], "location": r["location"],
                        "apply_url": r["apply_url"], "description": r["description"]}
                if b1.button("Save", key="s_" + r["merged_id"]):
                    sl_set(shortlist, r["merged_id"], "saved", "", snap)
                    st.rerun()
                if b2.button("Maybe", key="m_" + r["merged_id"]):
                    sl_set(shortlist, r["merged_id"], "maybe", "", snap)
                    st.rerun()
                if b3.button("Ignore", key="i_" + r["merged_id"]):
                    sl_set(shortlist, r["merged_id"], "ignored", "", snap)
                    st.rerun()

    st.divider()
    st.subheader("Jobs on my shortlist that have changed")
    flagged = 0
    for row in shortlist.execute("SELECT merged_id, snapshot_title, snapshot_company FROM shortlist"):
        merged_id, snap_title, snap_company = row
        live = merged.execute("SELECT status, closing_date, title, company FROM jobs_merged "
                              "WHERE merged_id=?", (merged_id,)).fetchone()
        if not live:
            continue
        left = None
        if live["closing_date"]:
            try:
                left = (datetime.strptime(live["closing_date"][:10], "%Y-%m-%d").date() - today).days
            except ValueError:
                left = None
        closed_now = live["status"] == "closed"
        if closed_now or (left is not None and 0 <= left <= 7):
            flagged += 1
            if closed_now:
                st.error("%s - %s has CLOSED." % (live["title"] or snap_title,
                                                  live["company"] or snap_company))
            else:
                st.warning("%s - %s closes in %d day(s)." % (live["title"] or snap_title,
                                                             live["company"] or snap_company, left))
    if flagged == 0:
        st.caption("Nothing on your shortlist has closed or closes within 7 days.")

    st.divider()
    if st.button("Mark everything as seen"):
        st.session_state["confirm_seen"] = True
    if st.session_state.get("confirm_seen"):
        st.write("This sets your last visit to now, so today's new jobs will not show as new "
                 "next time. Are you sure?")
        yes, no = st.columns(2)
        if yes.button("Yes, mark everything as seen"):
            visits_path.write_text(json.dumps({"last_visit": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
                                              indent=2), encoding="utf-8")
            st.session_state["confirm_seen"] = False
            st.success("Last visit saved to %s." % visits_path)
            st.rerun()
        if no.button("No, go back"):
            st.session_state["confirm_seen"] = False
            st.rerun()

    merged.close()
    scores.close()
    shortlist.close()


# ---------------------------------------------------------------------
# Self-test for the date logic
# ---------------------------------------------------------------------
def run_selftest():
    checks = []

    def ck(name, condition):
        checks.append((name, bool(condition)))

    rows = [{"merged_id": "a", "first_seen": "2026-01-08", "score": 80},
            {"merged_id": "b", "first_seen": "2026-01-02", "score": 60},
            {"merged_id": "c", "first_seen": "", "score": 90},
            {"merged_id": "d", "first_seen": "2026-01-09", "score": 30}]
    new = new_since(rows, "2026-01-05")
    ck("rows after the last visit are new", [r["merged_id"] for r in new] == ["a", "d"])
    ck("a row with no first_seen is never new",
       all(r["merged_id"] != "c" for r in new_since(rows, "2020-01-01")))
    ck("no last visit means nothing is new", new_since(rows, "") == [])
    ck("last visit in the future shows nothing", new_since(rows, "2030-01-01") == [])
    ck("a datetime is accepted", len(new_since(rows, datetime(2026, 1, 5))) == 2)
    ck("same day as the last visit is not new",
       [r["merged_id"] for r in new_since(rows, "2026-01-09")] == [])

    ck("bucket strong", bucket(70) == "Strong matches (score 70+)")
    ck("bucket strong top", bucket(100) == "Strong matches (score 70+)")
    ck("bucket good", bucket(50) == "Good (50-69)" and bucket(69) == "Good (50-69)")
    ck("bucket other", bucket(49) == "Other" and bucket(0) == "Other")
    ck("bucket with a non-number is Other", bucket(None) == "Other")

    failed = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + n)
    print("Checks: %d, failed: %d" % (len(checks), len(failed)))
    if failed:
        print("SELFTEST FAILED: " + ", ".join(failed))
        sys.exit(1)
    print("SELFTEST PASSED")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="PIECE 2.9 new since last visit page")
    ap.add_argument("--selftest", action="store_true")
    args, _extra = ap.parse_known_args()
    if args.selftest:
        run_selftest()
    else:
        run_page()
