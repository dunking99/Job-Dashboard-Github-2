"""
=====================================================================
PIECE 2.9  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: what is new since I last looked
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python page_new_since_visit.py --demo     |     python page_new_since_visit.py --selftest
Depends on: nothing
=====================================================================
"""
BANNER = "PIECE 2.9 | CHAPTER 2: FILTERING AND SHORTLISTING | what is new since I last looked"
UNKNOWN = "_unknown_"
STATES = ("saved", "interested", "maybe", "ignored")

import datetime
import json
import os
import sqlite3
import sys
from pathlib import Path


def new_since(rows, last_visit):
    """Pure date logic: only rows first seen strictly after the last visit."""
    cutoff = (last_visit if isinstance(last_visit, datetime.date)
              else datetime.date.fromisoformat(str(last_visit)))
    kept = []
    for r in rows or []:
        r = dict(r)
        first = str(r.get("first_seen") or "")
        if not first:
            continue
        try:
            seen = datetime.date.fromisoformat(first)
        except ValueError:
            continue
        if seen <= cutoff:
            continue
        if r.get("excluded") or r.get("state") == "ignored":
            continue
        if first == UNKNOWN:
            continue
        kept.append(r)
    return sorted(kept, key=lambda r: (-int(r.get("score") or 0), str(r.get("merged_id") or "")))


def bucket(score):
    """Strong matches, good matches, or other."""
    try:
        value = int(score)
    except (ValueError, TypeError):
        return "other"
    if value >= 70:
        return "strong"
    if value >= 50:
        return "good"
    return "other"


def _paths():
    here = Path(__file__).resolve().parent
    real = {"merged": here / "merged.sqlite", "scores": here / "scores.sqlite",
            "shortlist": here / "shortlist.sqlite"}
    if all(p.exists() for p in real.values()):
        return real, True
    folder = here / "_demo_data_2_9"
    return {"merged": folder / "merged.sqlite", "scores": folder / "scores.sqlite",
            "shortlist": folder / "shortlist.sqlite"}, False


def ensure_demo_data():
    folder = Path(__file__).resolve().parent / "_demo_data_2_9"
    folder.mkdir(exist_ok=True)
    paths = _paths()[0]
    for p in paths.values():
        if p.exists():
            p.unlink()
    m = sqlite3.connect(str(paths["merged"]))
    m.execute("CREATE TABLE jobs_merged (merged_id TEXT PRIMARY KEY, title TEXT, company TEXT, "
              "location TEXT, salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT, "
              "apply_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT, closed_on TEXT, "
              "source_count INTEGER, full_description INTEGER, flags TEXT)")
    titles = ["Graduate Policy Analyst", "Investment Banking Intern", "Risk Graduate",
              "Economics Placement", "Public Affairs Intern"]
    for i in range(24):
        mid = f"new{i:03d}"
        m.execute("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            mid, titles[i % 5], "Example Trust", "London, United Kingdom", "£30,000",
            "Fake full description", "2026-06-1" + str(i % 9 + 1),
            "2026-06-17" if i % 4 == 0 else "", "https://example.invalid/apply",
            "2026-06-1" + str(i % 9 + 1), "2026-06-15",
            "closed" if i == 3 else "open", "2026-06-14" if i == 3 else "",
            1 + i % 2, 1, "[]"))
    m.commit(); m.close()
    s = sqlite3.connect(str(paths["scores"]))
    s.execute("CREATE TABLE job_scores (merged_id TEXT PRIMARY KEY, score INTEGER, excluded INTEGER, "
              "sectors TEXT, level TEXT, years_required INTEGER, breakdown TEXT, "
              "computed_on TEXT, profile_hash TEXT)")
    for i in range(24):
        s.execute("INSERT INTO job_scores VALUES (?,?,?,?,?,?,?,?,?)", (
            f"new{i:03d}", 35 + (i * 9) % 65, 1 if i % 11 == 0 else 0,
            "[]", "graduate scheme", None, "[]", "2026-06-15", "fakehash"))
    s.commit(); s.close()
    sh = sqlite3.connect(str(paths["shortlist"]))
    sh.execute("CREATE TABLE shortlist (merged_id TEXT PRIMARY KEY, state TEXT, note TEXT, "
               "updated TEXT, snapshot_title TEXT, snapshot_company TEXT, snapshot_location TEXT, "
               "snapshot_apply_url TEXT, snapshot_description TEXT)")
    sh.execute("CREATE TABLE shortlist_history (merged_id TEXT, state TEXT, note TEXT, changed_on TEXT)")
    sh.execute("INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?,?)", (
        "new003", "saved", "Watch the closing date", "2026-06-10", "Economics Placement",
        "Example Trust", "London, United Kingdom", "https://example.invalid/apply", "Fake text"))
    sh.execute("INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?,?)", (
        "new004", "ignored", "", "2026-06-11", "Public Affairs Intern",
        "Example Trust", "London, United Kingdom", "https://example.invalid/apply", "Fake text"))
    sh.commit(); sh.close()
    print("Built 24 fake merged jobs, scores and two shortlist entries in", folder.name)
    return paths


def _read_conn(paths):
    conn = sqlite3.connect(Path(paths["merged"]).resolve().as_uri() + "?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    conn.execute("ATTACH DATABASE ? AS scores", (str(paths["scores"]),))
    conn.execute("ATTACH DATABASE ? AS shortlist", (str(paths["shortlist"]),))
    return conn


def _set_state(paths, mid, state, note, snapshot):
    """Small copy of the shortlist writer from piece 2.6; to be de-duplicated later."""
    note = str(note or "")[:5000]
    conn = sqlite3.connect(str(paths["shortlist"]))
    conn.execute("CREATE TABLE IF NOT EXISTS shortlist (merged_id TEXT PRIMARY KEY, state TEXT, "
                 "note TEXT, updated TEXT, snapshot_title TEXT, snapshot_company TEXT, "
                 "snapshot_location TEXT, snapshot_apply_url TEXT, snapshot_description TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS shortlist_history (merged_id TEXT, state TEXT, "
                 "note TEXT, changed_on TEXT)")
    today = datetime.date.today().isoformat()
    exists = conn.execute("SELECT 1 FROM shortlist WHERE merged_id=?", (mid,)).fetchone()
    if exists:
        conn.execute("UPDATE shortlist SET state=?, note=?, updated=? WHERE merged_id=?",
                     (state, note, today, mid))
    else:
        conn.execute("INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?,?)", (
            mid, state, note, today, snapshot.get("title") or UNKNOWN,
            snapshot.get("company") or UNKNOWN, snapshot.get("location") or UNKNOWN,
            snapshot.get("apply_url") or UNKNOWN, snapshot.get("description") or UNKNOWN))
    conn.execute("INSERT INTO shortlist_history VALUES (?,?,?,?)", (mid, state, note, today))
    conn.commit(); conn.close()


def _save_visit(path, date_text):
    """Atomic write of the last-visit date: temporary file, then replace."""
    target = Path(path)
    tmp = target.with_name(".visits.tmp")
    tmp.write_text(json.dumps({"last_visit": date_text}, indent=2), encoding="utf-8")
    os.replace(tmp, target)


def run_page():
    import streamlit as st

    st.info("**PIECE 2.9 | CHAPTER 2 | what is new since I last looked**\n\n"
            "Stand-alone piece. It is not the app. It does only this one requirement.")
    with st.expander("What this piece does / does not do"):
        st.write("Shows jobs first seen since your last visit, grouped by score, plus shortlisted "
                 "jobs that closed or have a deadline soon. It does NOT mark anything as seen on "
                 "page load, does NOT navigate anywhere, and does NOT fetch from the web. "
                 "The last-visit date changes only when you confirm the button.")

    paths, is_real = _paths()
    if not is_real:
        if not paths["merged"].exists():
            ensure_demo_data()
        st.warning("No real databases found. Using this piece's own fake demo folder: _demo_data_2_9.")
    visit_file = Path(__file__).resolve().with_name("visits.json")
    today = datetime.date.today()
    first_visit = not visit_file.exists()
    if first_visit:
        last_visit = today - datetime.timedelta(days=7)
        st.info("First ever visit: showing the last 7 days. Nothing is written until you press the button.")
    else:
        try:
            last_visit = datetime.date.fromisoformat(
                json.loads(visit_file.read_text(encoding="utf-8"))["last_visit"])
        except (ValueError, KeyError, OSError):
            last_visit = today - datetime.timedelta(days=7)
            st.warning("visits.json could not be read; using the last 7 days instead.")

    min_score = st.slider("Minimum score", 0, 100, 40, key="min_score")
    conn = _read_conn(paths)
    sql = ("SELECT m.merged_id, m.title, m.company, m.location, m.first_seen, m.status, "
           "m.closing_date, m.closed_on, m.apply_url, m.description, "
           "COALESCE(s.score,0) AS score, COALESCE(s.excluded,0) AS excluded, "
           "sh.state AS state FROM jobs_merged m "
           "LEFT JOIN scores.job_scores s ON s.merged_id=m.merged_id "
           "LEFT JOIN shortlist.shortlist sh ON sh.merged_id=m.merged_id "
           "WHERE COALESCE(s.excluded,0)=0 AND (sh.state IS NULL OR sh.state <> 'ignored') "
           "AND COALESCE(s.score,0) >= ? "
           "ORDER BY COALESCE(s.score,0) DESC LIMIT 200 OFFSET 0")
    rows = [dict(r) for r in conn.execute(sql, (min_score,))]
    fresh = new_since(rows, last_visit)
    st.header(f"New since {last_visit.isoformat()} ({len(fresh)} jobs)")
    groups = {"strong": [], "good": [], "other": []}
    for row in fresh:
        groups[bucket(row["score"])].append(row)
    labels = {"strong": "Strong matches (score 70+)", "good": "Good (50-69)", "other": "Other"}
    for name in ("strong", "good", "other"):
        st.subheader(labels[name] + " - " + str(len(groups[name])))
        for row in groups[name]:
            mid = row["merged_id"]
            with st.container(border=True):
                st.write(f"**{row['title']}** - {row['company']} | score {row['score']}")
                st.caption(f"First seen {row['first_seen']} | {row['location']} | {row['status']}")
                cols = st.columns(3)
                snapshot = {"title": row["title"], "company": row["company"],
                            "location": row["location"], "apply_url": row["apply_url"],
                            "description": row["description"]}
                for col, state in zip(cols, ("saved", "maybe", "ignored")):
                    if col.button(state.title(), key="new_" + state + "_" + mid):
                        _set_state(paths, mid, state, "", snapshot)
                        st.success(mid + " -> " + state)
                        st.rerun()

    st.subheader("Jobs on my shortlist that have changed")
    deadline_end = (today + datetime.timedelta(days=7)).isoformat()
    changed = [dict(r) for r in conn.execute(
        "SELECT m.merged_id, m.title, m.company, m.status, m.closed_on, m.closing_date "
        "FROM jobs_merged m JOIN shortlist.shortlist sh ON sh.merged_id=m.merged_id "
        "WHERE (m.status='closed' AND m.closed_on > ?) "
        "OR (m.closing_date <> '' AND m.closing_date <= ?) "
        "ORDER BY m.closing_date LIMIT 200 OFFSET 0",
        (last_visit.isoformat(), deadline_end))]
    if not changed:
        st.caption("No shortlist changes to report.")
    for row in changed:
        why = "closed since the last visit" if row["status"] == "closed" else "deadline within 7 days"
        st.error(f"{row['title']} - {row['company']}: {why} (deadline {row['closing_date'] or '_unknown_'})")

    st.subheader("Mark everything as seen")
    st.caption("This is the only step that updates visits.json. Reloading the page does not.")
    confirm = st.checkbox("Yes, I have looked at this list", key="confirm_seen")
    if st.button("Mark everything as seen", disabled=not confirm):
        _save_visit(visit_file, today.isoformat())
        st.success("Last visit set to " + today.isoformat())
    conn.close()


def demo():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    paths = ensure_demo_data()
    conn = _read_conn(paths)
    rows = [dict(r) for r in conn.execute(
        "SELECT m.merged_id, m.first_seen, m.title, COALESCE(s.score,0) AS score, "
        "COALESCE(s.excluded,0) AS excluded, sh.state AS state FROM jobs_merged m "
        "LEFT JOIN scores.job_scores s ON s.merged_id=m.merged_id "
        "LEFT JOIN shortlist.shortlist sh ON sh.merged_id=m.merged_id LIMIT 200 OFFSET 0")]
    conn.close()
    fresh = new_since(rows, "2026-06-08")
    print("Last visit: 2026-06-08 | new jobs:", len(fresh))
    for row in fresh[:8]:
        print("  ", row["merged_id"], "|", row["first_seen"], "| score", row["score"],
              "|", bucket(row["score"]), "|", row["title"])
    print("visits.json was NOT written by the demo.")
    print("Demo files left in _demo_data_2_9 so the Streamlit page can use them.")


def selftest():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    checks = 0
    def check(ok, name):
        nonlocal checks
        assert ok, "FAILED: " + name
        checks += 1
    rows = [
        {"merged_id": "a", "first_seen": "2026-06-09", "score": 80},
        {"merged_id": "b", "first_seen": "2026-06-08", "score": 90},
        {"merged_id": "c", "first_seen": "", "score": 95},
        {"merged_id": "d", "first_seen": "2026-06-10", "score": 75, "excluded": 1},
        {"merged_id": "e", "first_seen": "2026-06-10", "score": 85, "state": "ignored"},
        {"merged_id": "f", "first_seen": "2026-06-11", "score": 55},
        {"merged_id": "g", "first_seen": "not-a-date", "score": 99},
        {"merged_id": "h", "first_seen": "2026-06-12", "score": 40},
    ]
    fresh = new_since(rows, "2026-06-08")
    ids = [r["merged_id"] for r in fresh]
    check("a" in ids and "b" not in ids, "strictly after the last visit")
    check("c" not in ids, "empty first_seen skipped")
    check("d" not in ids, "excluded skipped")
    check("e" not in ids, "ignored skipped")
    check("g" not in ids, "bad date skipped")
    check(ids == ["a", "f", "h"], "sorted by score descending")
    check(new_since([], "2026-06-08") == [], "empty input is safe")
    check(bucket(70) == "strong" and bucket(100) == "strong", "strong bucket boundary")
    check(bucket(69) == "good" and bucket(50) == "good", "good bucket boundary")
    check(bucket(49) == "other" and bucket(0) == "other", "other bucket boundary")
    check(bucket("not a number") == "other", "bad score is other")
    check(new_since(rows, datetime.date(2026, 6, 8)) == fresh, "date object works too")
    print(f"SELFTEST PASSED ({checks} checks)")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--demo" in sys.argv:
        demo()
    else:
        run_page()  # streamlit run page_new_since_visit.py

# Assumptions
# - "New" is first_seen strictly after last_visit; equal dates are not new.
# - First visit shows 7 days but writes nothing until confirmation.
# - Excluded and ignored jobs do not appear in the new list.
# - The page fetches at most 200 rows from SQL, never the whole table.
# - The shortlist writer here is a copy of piece 2.6, to be de-duplicated later.
