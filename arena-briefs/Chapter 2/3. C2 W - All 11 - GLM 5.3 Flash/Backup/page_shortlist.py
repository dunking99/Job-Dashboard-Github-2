"""
=====================================================================
PIECE 2.8  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Review and manage my shortlist
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  streamlit run page_shortlist.py     |     python page_shortlist.py --selftest
Depends on: nothing. It holds its own COPY of piece 2.6 (pieces must not import
            each other) so it can read and write shortlist.sqlite alone.
Reads:   shortlist.sqlite (read and write), merged.sqlite (read-only)
Writes:  shortlist.sqlite only
With no shortlist.sqlite next to this script it builds and uses a demo file.
=====================================================================
"""

import argparse
import json
import re
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

UNKNOWN = "_unknown_"
STATES = ("saved", "interested", "maybe", "ignored")

# ---------------------------------------------------------------------
# COPY of piece 2.6 (reduced) so this page can work alone.
# ---------------------------------------------------------------------
def sl_open(path):
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE IF NOT EXISTS shortlist(
        merged_id TEXT PRIMARY KEY, state TEXT NOT NULL, note TEXT DEFAULT '', updated TEXT,
        snapshot_title TEXT, snapshot_company TEXT, snapshot_location TEXT,
        snapshot_apply_url TEXT, snapshot_description TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS shortlist_history(
        id INTEGER PRIMARY KEY AUTOINCREMENT, merged_id TEXT, state TEXT, note TEXT,
        changed_on TEXT)""")
    conn.commit()
    return conn


def sl_set(conn, merged_id, state, note="", snapshot=None):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    s = snapshot or {}
    conn.execute(
        "INSERT INTO shortlist(merged_id,state,note,updated,snapshot_title,snapshot_company,"
        "snapshot_location,snapshot_apply_url,snapshot_description) VALUES (?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(merged_id) DO UPDATE SET state=excluded.state, note=excluded.note,"
        " updated=excluded.updated",
        (merged_id, state, (note or "")[:5000], now, s.get("title", UNKNOWN),
         s.get("company", UNKNOWN), s.get("location", UNKNOWN), s.get("apply_url", ""),
         s.get("description", UNKNOWN)))
    conn.execute("INSERT INTO shortlist_history(merged_id,state,note,changed_on) VALUES (?,?,?,?)",
                 (merged_id, state, (note or "")[:5000], now))
    conn.commit()


def sl_counts(conn):
    out = {s: 0 for s in STATES}
    for state, n in conn.execute("SELECT state, COUNT(*) FROM shortlist GROUP BY state"):
        if state in out:
            out[state] = n
    out["total"] = sum(out[s] for s in STATES)
    return out


def sl_history(conn, merged_id):
    return [dict(zip(("id", "merged_id", "state", "note", "changed_on"), r)) for r in conn.execute(
        "SELECT id, merged_id, state, note, changed_on FROM shortlist_history "
        "WHERE merged_id=? ORDER BY id", (merged_id,))]


def sl_relink(conn, merged_conn):
    """COPY of the relink idea from piece 2.6, kept small. Never deletes."""
    rows = conn.execute("SELECT merged_id, snapshot_title, snapshot_company, snapshot_location "
                        "FROM shortlist").fetchall()
    lookup = {}
    for merged_id, title, company, location in merged_conn.execute(
            "SELECT merged_id, title, company, location FROM jobs_merged"):
        lookup.setdefault((_norm(company), _norm(title), _place(location)), merged_id)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    relinked = []
    for merged_id, title, company, location in rows:
        if merged_conn.execute("SELECT 1 FROM jobs_merged WHERE merged_id=?", (merged_id,)).fetchone():
            continue
        found = None
        for (c, t, _p), mid in lookup.items():
            if c == _norm(company) and t == _norm(title):
                found = mid
                break
        if found and found != merged_id:
            with conn:
                conn.execute("UPDATE shortlist SET merged_id=?, updated=? WHERE merged_id=?",
                             (found, now, merged_id))
                conn.execute("UPDATE shortlist_history SET merged_id=? WHERE merged_id=?",
                             (found, merged_id))
                conn.execute("INSERT INTO shortlist_history(merged_id,state,note,changed_on)"
                             " VALUES (?,?,?,?)", (found, "relinked", "was %s" % merged_id, now))
            relinked.append((merged_id, found))
    return relinked


def _norm(text):
    t = str(text or "").lower().replace("&", "and")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", t)).strip()


def _place(location):
    return _norm(re.split(r";|\||,|\n", str(location or ""))[0])


# ---------------------------------------------------------------------
# The pure functions under test
# ---------------------------------------------------------------------
def days_left(closing_date, today):
    """How many days until the deadline. None when we do not know (never guess)."""
    if not closing_date or closing_date == UNKNOWN:
        return None
    try:
        closes = datetime.strptime(str(closing_date)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return (closes - today).days


def sort_entries(entries, key="deadline"):
    """Sort the cards in one tab.

    key="deadline": soonest first, unknown deadlines last, ties broken by title.
    key="added":    most recently added first.
    """
    if key == "added":
        return sorted(entries, key=lambda e: (e.get("updated") or ""), reverse=True)
    known = [e for e in entries if e.get("_days_left") is not None]
    unknown = [e for e in entries if e.get("_days_left") is None]
    known.sort(key=lambda e: (e["_days_left"], str(e.get("title") or "").lower()))
    unknown.sort(key=lambda e: str(e.get("title") or "").lower())
    return known + unknown


def copy_as_text(entries):
    """One line per job: Company | Title | Location | Deadline | Link"""
    lines = ["Company | Title | Location | Deadline | Link"]
    for e in entries:
        lines.append("%s | %s | %s | %s | %s" % (
            e.get("company") or UNKNOWN, e.get("title") or UNKNOWN,
            e.get("location") or UNKNOWN,
            e.get("closing_date") or "unknown",
            e.get("apply_url") or "no link"))
    return "\n".join(lines)


# ---------------------------------------------------------------------
# Demo data
# ---------------------------------------------------------------------
def build_demo(shortlist_path, merged_path):
    if not Path(merged_path).exists():
        conn = sqlite3.connect(merged_path)
        conn.execute("""CREATE TABLE jobs_merged(merged_id TEXT PRIMARY KEY, title TEXT, company TEXT,
            location TEXT, salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT,
            apply_url TEXT, job_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT,
            closed_on TEXT, source_count INTEGER, full_description INTEGER, flags TEXT)""")
        today = date.today()
        rows = [("m0001", "Graduate Policy Analyst", "Example Think Tank", "London, United Kingdom",
                 "\u00a328,000", "Policy research and consultation work.", 3, 2, "open"),
                ("m0002", "Risk Graduate", "Example Bank plc", "Edinburgh, United Kingdom",
                 "\u00a330,000", "Credit risk rotations.", 20, 25, "open"),
                ("m0003", "Audit Trainee", "Example & Partners LLP", "Leeds, United Kingdom",
                 "_unknown_", "ACA training.", 40, "", "closed")]
        for i, (mid, title, company, loc, sal, desc, age, closes_in, status) in enumerate(rows):
            closing = (today + timedelta(days=closes_in)).isoformat() if closes_in else ""
            conn.execute("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                         (mid, title, company, loc, sal, desc,
                          (today - timedelta(days=age)).isoformat(),
                          closing, "https://example.invalid/%s" % mid, "", "2026-01-01",
                          today.isoformat(), status, "", 2, 1, "[]"))
        conn.commit()
        conn.close()
    if not Path(shortlist_path).exists():
        conn = sl_open(shortlist_path)
        sl_set(conn, "m0001", "saved", "Strong policy fit, apply this week",
               {"title": "Graduate Policy Analyst", "company": "Example Think Tank",
                "location": "London, United Kingdom", "apply_url": "https://example.invalid/m0001",
                "description": "Policy research and consultation work."})
        sl_set(conn, "m0002", "maybe", "Check the salary",
               {"title": "Risk Graduate", "company": "Example Bank plc",
                "location": "Edinburgh, United Kingdom", "apply_url": "https://example.invalid/m0002",
                "description": "Credit risk rotations."})
        sl_set(conn, "m0004", "saved", "Snapshot only: no longer in the current list",
               {"title": "Old Policy Role", "company": "Example Charity",
                "location": "Cardiff, United Kingdom", "apply_url": "https://example.invalid/m0004",
                "description": "Old advert kept as a snapshot."})
        conn.close()


# ---------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------
def run_page():
    import streamlit as st

    st.set_page_config(page_title="PIECE 2.8 shortlist", layout="wide")
    st.info("PIECE 2.8 | CHAPTER 2 | Review and manage my shortlist\n\n"
            "Stand-alone piece. It is not the app. It does only this one requirement.",
            icon="\u2139")
    with st.expander("What this piece does / does not do"):
        st.markdown("DOES: shows everything you saved, interested, maybe or ignored; lets you move "
                    "jobs between states, edit notes, and relink jobs that have lost their id.\n\n"
                    "DOES NOT: score jobs, apply for anything, or link to other pages.")

    shortlist_path = Path("shortlist.sqlite")
    merged_path = Path("merged.sqlite")
    if not shortlist_path.exists():
        shortlist_path = Path("shortlist_demo.sqlite")
        merged_path = Path("merged_demo.sqlite")
        st.warning("No shortlist.sqlite found, so this page is using DEMO files: %s and %s."
                   % (shortlist_path, merged_path))
        build_demo(shortlist_path, merged_path)
    if not merged_path.exists():
        merged_path = None

    shortlist = sl_open(shortlist_path)
    merged = None
    if merged_path:
        merged = sqlite3.connect("file:%s?mode=ro" % Path(merged_path).as_posix(), uri=True)
        merged.row_factory = sqlite3.Row

    counts = sl_counts(shortlist)
    st.write("Saved %(saved)d | Interested %(interested)d | Maybe %(maybe)d | Ignored %(ignored)d "
             "| Total %(total)d" % counts)

    tabs = st.tabs([s.title() for s in STATES])
    today = date.today()
    text_filter = st.text_input("Filter by any text (title, company, note)",
                                value=st.session_state.get("sl_filter", ""))
    st.session_state["sl_filter"] = text_filter

    for tab, state in zip(tabs, STATES):
        with tab:
            rows = [dict(zip([d[0] for d in c.description], r)) for r in shortlist.execute(
                "SELECT * FROM shortlist WHERE state=? ORDER BY updated DESC", (state,))]
            if text_filter:
                needle = text_filter.lower()
                rows = [r for r in rows if needle in json.dumps(r, default=str).lower()]

            order = st.radio("Sort by", ("deadline", "when added"),
                             key="sort_" + state, horizontal=True)
            cards = []
            for r in rows:
                live = None
                if merged:
                    live = merged.execute("SELECT title, company, location, salary, closing_date,"
                                          " apply_url, status FROM jobs_merged WHERE merged_id=?",
                                          (r["merged_id"],)).fetchone()
                live = dict(live) if live else None
                closing = (live or {}).get("closing_date") or ""
                cards.append({**r, "live": live, "closing_date": closing,
                              "_days_left": days_left(closing, today),
                              "title": (live or {}).get("title") or r["snapshot_title"],
                              "company": (live or {}).get("company") or r["snapshot_company"],
                              "location": (live or {}).get("location") or r["snapshot_location"],
                              "salary": (live or {}).get("salary") or UNKNOWN,
                              "apply_url": (live or {}).get("apply_url") or r["snapshot_apply_url"]})
            cards = sort_entries(cards, order)

            if not cards:
                st.caption("Nothing here yet.")
            for card in cards:
                left = card["_days_left"]
                with st.container(border=True):
                    head1, head2 = st.columns([4, 1])
                    with head1:
                        st.markdown("**%s** - %s" % (card["title"], card["company"]))
                        st.caption("%s | salary %s | added %s"
                                   % (card["location"], card["salary"], card["updated"]))
                    with head2:
                        if left is None:
                            st.markdown(":grayBadge[deadline unknown]")
                        elif left < 0:
                            st.markdown(":red[deadline passed %d days ago]" % abs(left))
                        elif left < 7:
                            st.markdown(":red-badge[%d days left]" % left)
                        else:
                            st.markdown(":green-badge[%d days left]" % left)

                    if not card["live"]:
                        st.warning("No longer in the current list. Showing the saved snapshot.")
                    if (card["live"] or {}).get("status") == "closed":
                        st.error("This job appears to have closed.")
                    if card["apply_url"]:
                        st.markdown("[Apply page](%s)" % card["apply_url"])

                    new_note = st.text_area("My note", value=card["note"] or "", height=70,
                                            key="note_" + state + card["merged_id"])
                    btns = st.columns(len(STATES) + 1)
                    for i, target in enumerate(STATES):
                        if btns[i].button(target.title(), key="mv_%s_%s" % (state, card["merged_id"])):
                            sl_set(shortlist, card["merged_id"], target, new_note,
                                   {"title": card["snapshot_title"], "company": card["snapshot_company"],
                                    "location": card["snapshot_location"],
                                    "apply_url": card["snapshot_apply_url"],
                                    "description": card["snapshot_description"]})
                            st.rerun()
                    if btns[-1].button("Save note", key="nt_%s_%s" % (state, card["merged_id"])):
                        sl_set(shortlist, card["merged_id"], card["state"], new_note,
                               {"title": card["snapshot_title"], "company": card["snapshot_company"],
                                "location": card["snapshot_location"],
                                "apply_url": card["snapshot_apply_url"],
                                "description": card["snapshot_description"]})
                        st.rerun()
                    if not card["live"] and merged and btns[-1].button(
                            "Relink", key="rl_%s_%s" % (state, card["merged_id"])):
                        found = sl_relink(shortlist, merged)
                        st.success("Relinked: %s" % (found or "nothing matched"))
                        st.rerun()
                    with st.expander("History"):
                        for h in sl_history(shortlist, card["merged_id"]):
                            st.write("%s | %s | %s" % (h["changed_on"], h["state"], h["note"] or "-"))

    st.subheader("Copy list as text")
    all_rows = [dict(zip([d[0] for d in c.description], r)) for r in shortlist.execute(
        "SELECT * FROM shortlist ORDER BY updated DESC")]
    if merged:
        live_map = {r["merged_id"]: dict(r) for r in merged.execute(
            "SELECT merged_id, title, company, location, closing_date, apply_url FROM jobs_merged")}
    else:
        live_map = {}
    lines = []
    for r in all_rows:
        live = live_map.get(r["merged_id"], {})
        lines.append({"company": live.get("company") or r["snapshot_company"],
                      "title": live.get("title") or r["snapshot_title"],
                      "location": live.get("location") or r["snapshot_location"],
                      "closing_date": live.get("closing_date") or "",
                      "apply_url": live.get("apply_url") or r["snapshot_apply_url"],
                      "updated": r["updated"]})
    st.text_area("One line per job", value=copy_as_text(lines), height=200)

    if shortlist:
        shortlist.close()
    if merged:
        merged.close()


# ---------------------------------------------------------------------
# Self-test for the pure functions
# ---------------------------------------------------------------------
def run_selftest():
    checks = []

    def ck(name, condition):
        checks.append((name, bool(condition)))

    today = date(2026, 1, 9)
    ck("deadline today is 0", days_left("2026-01-09", today) == 0)
    ck("deadline tomorrow is 1", days_left("2026-01-10", today) == 1)
    ck("deadline passed is negative", days_left("2026-01-01", today) == -8)
    ck("empty deadline is unknown", days_left("", today) is None)
    ck("_unknown_ deadline is unknown", days_left(UNKNOWN, today) is None)
    ck("bad deadline is unknown", days_left("next Tuesday", today) is None)

    e = [{"title": "B", "_days_left": 3, "updated": "2026-01-02"},
         {"title": "A", "_days_left": 1, "updated": "2026-01-05"},
         {"title": "C", "_days_left": None, "updated": "2026-01-03"},
         {"title": "a2", "_days_left": 1, "updated": "2026-01-01"}]
    ordered = [x["title"] for x in sort_entries(e, "deadline")]
    ck("soonest deadline first", ordered[:2] == ["A", "a2"])
    ck("unknown deadline goes last", ordered[-1] == "C")
    ck("ties are broken by title", ordered[0] == "A" and ordered[1] == "a2")
    ordered = [x["title"] for x in sort_entries(e, "added")]
    ck("sort by when added is newest first", ordered[0] == "A" and ordered[-1] == "a2")

    lines = copy_as_text([{"company": "Example, Co", "title": 'Job with "quotes"',
                           "location": "London; Paris", "closing_date": "",
                           "apply_url": "https://example.invalid/x"}])
    ck("copy_as_text has a header line", lines.splitlines()[0].startswith("Company | Title"))
    ck("unknown deadline is shown as unknown", lines.endswith("unknown | https://example.invalid/x"))
    ck("pipes and text survive", "Example, Co | Job with \"quotes\" | London; Paris" in lines)

    failed = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + n)
    print("Checks: %d, failed: %d" % (len(checks), len(failed)))
    if failed:
        print("SELFTEST FAILED: " + ", ".join(failed))
        sys.exit(1)
    print("SELFTEST PASSED")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="PIECE 2.8 shortlist page")
    ap.add_argument("--selftest", action="store_true")
    args, _extra = ap.parse_known_args()
    if args.selftest:
        run_selftest()
    else:
        run_page()
