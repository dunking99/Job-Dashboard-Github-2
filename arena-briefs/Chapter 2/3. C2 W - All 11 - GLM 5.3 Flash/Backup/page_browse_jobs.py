"""
=====================================================================
PIECE 2.7  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Browse, filter and act on the merged job list
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  streamlit run page_browse_jobs.py     |     python page_browse_jobs.py --selftest
Depends on: nothing. It writes to shortlist.sqlite with its own small COPY of
            piece 2.6 (pieces must not import each other).
Reads:   merged.sqlite (read-only), scores.sqlite, shortlist.sqlite
Writes:  shortlist.sqlite only
With no merged.sqlite next to this script it builds and uses demo files instead.
=====================================================================
"""

import argparse
import json
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

UNKNOWN = "_unknown_"
PAGE_SIZE = 25
SORTS = {"score": "s.score DESC, m.title ASC",
         "newest": "m.posted_date DESC, m.title ASC",
         "company": "m.company COLLATE NOCASE ASC, m.title ASC"}
FLAG_NOTES = {"no_apply_link": "no apply link saved",
              "pay_to_apply": "the site asks you to pay to apply",
              "vague_description": "the description is very short or vague"}


# ---------------------------------------------------------------------
# COPY of piece 2.6 (reduced): the only three functions this page needs.
# ---------------------------------------------------------------------
def sl_open(path):
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE IF NOT EXISTS shortlist(
        merged_id TEXT PRIMARY KEY, state TEXT NOT NULL, note TEXT DEFAULT '',
        updated TEXT, snapshot_title TEXT, snapshot_company TEXT, snapshot_location TEXT,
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
        "ON CONFLICT(merged_id) DO UPDATE SET state=excluded.state, updated=excluded.updated",
        (merged_id, state, (note or "")[:5000], now, s.get("title", UNKNOWN),
         s.get("company", UNKNOWN), s.get("location", UNKNOWN), s.get("apply_url", ""),
         s.get("description", UNKNOWN)))
    conn.execute("INSERT INTO shortlist_history(merged_id,state,note,changed_on) VALUES (?,?,?,?)",
                 (merged_id, state, (note or "")[:5000], now))
    conn.commit()


def sl_states(conn, ids):
    ids = [i for i in ids if i]
    if not ids:
        return {}
    marks = ",".join("?" * len(ids))
    return {r[0]: r[1] for r in conn.execute(
        "SELECT merged_id, state FROM shortlist WHERE merged_id IN (%s)" % marks, ids)}


# ---------------------------------------------------------------------
# The pure function: turn filter values into SQL.
# Every value goes in as a parameter, never glued into the SQL text.
# ---------------------------------------------------------------------
def build_query(filters):
    """Return (sql, params, count_sql, count_params) for the given filters."""
    where = ["1=1"]
    params = []
    if filters.get("q"):
        where.append("(m.title LIKE ? OR m.company LIKE ?)")
        like = "%" + str(filters["q"]) + "%"
        params += [like, like]
    if filters.get("min_score") is not None and str(filters["min_score"]) != "":
        where.append("COALESCE(s.score, 0) >= ?")
        params.append(int(filters["min_score"]))
    for sector in (filters.get("sectors") or []):
        where.append("COALESCE(s.sectors, '[]') LIKE ?")
        params.append("%" + str(sector) + "%")
    for level in (filters.get("levels") or []):
        where.append("COALESCE(s.level, '') = ?")
        params.append(str(level))
    if filters.get("location"):
        where.append("m.location LIKE ?")
        params.append("%" + str(filters["location"]) + "%")
    if filters.get("open_only", True):
        where.append("LOWER(COALESCE(m.status, '')) = 'open'")
    if filters.get("hide_excluded", True):
        where.append("COALESCE(s.excluded, 0) = 0")
    for flag in (filters.get("hide_flags") or []):
        where.append("COALESCE(m.flags, '[]') NOT LIKE ?")
        params.append("%" + str(flag) + "%")
    if filters.get("multi_source_only"):
        where.append("COALESCE(m.source_count, 1) >= 2")
    if filters.get("posted_within_days"):
        base = filters.get("today") or date.today().isoformat()
        cutoff = (datetime.strptime(str(base)[:10], "%Y-%m-%d").date()
                  - timedelta(days=int(filters["posted_within_days"]))).isoformat()
        where.append("m.posted_date >= ?")
        params.append(cutoff)
    if not filters.get("show_ignored", False):
        where.append("COALESCE(sl.state, '') <> 'ignored'")

    where_sql = " AND ".join(where)
    sort = SORTS.get(filters.get("sort", "score"), SORTS["score"])
    limit = int(filters.get("limit", PAGE_SIZE))
    offset = int(filters.get("offset", 0))
    sql = ("SELECT m.merged_id, m.title, m.company, m.location, m.salary, m.posted_date, "
           "m.closing_date, m.source_count, m.flags, m.description, m.apply_url, m.job_url, "
           "COALESCE(s.score, 0) AS score, COALESCE(s.excluded, 0) AS excluded, "
           "COALESCE(s.sectors, '[]') AS sectors, COALESCE(s.level, '') AS level, "
           "COALESCE(s.breakdown, '{}') AS breakdown, sl.state AS my_state, sl.note AS my_note "
           "FROM jobs_merged m "
           "LEFT JOIN job_scores s ON s.merged_id = m.merged_id "
           "LEFT JOIN shortlist sl ON sl.merged_id = m.merged_id "
           "WHERE " + where_sql + " ORDER BY " + sort + " LIMIT ? OFFSET ?")
    count_sql = ("SELECT COUNT(*) FROM jobs_merged m "
                 "LEFT JOIN job_scores s ON s.merged_id = m.merged_id "
                 "LEFT JOIN shortlist sl ON sl.merged_id = m.merged_id WHERE " + where_sql)
    return sql, params + [limit, offset], count_sql, params


def ensure_indexes(conn, writable):
    """Create indexes to make filtering quick. Only if we are allowed to write."""
    if not writable:
        return ["The merged list is opened read-only, so no indexes were created."]
    for sql in ("CREATE INDEX IF NOT EXISTS ix_merged_status ON jobs_merged(status)",
                "CREATE INDEX IF NOT EXISTS ix_merged_posted ON jobs_merged(posted_date)",
                "CREATE INDEX IF NOT EXISTS ix_scores_score ON job_scores(score)"):
        conn.execute(sql)
    conn.commit()
    return ["Indexes created (or already there)."]


# ---------------------------------------------------------------------
# Demo data
# ---------------------------------------------------------------------
def build_demo():
    merged_path, scores_path, shortlist_path = (Path("merged_demo.sqlite"),
                                                Path("scores_demo.sqlite"),
                                                Path("shortlist_demo.sqlite"))
    # If any of the three demo files is missing, build all three again.
    if merged_path.exists() and scores_path.exists() and shortlist_path.exists():
        return merged_path, scores_path, shortlist_path, True
    conn = sqlite3.connect(merged_path)
    conn.execute("""CREATE TABLE jobs_merged(merged_id TEXT PRIMARY KEY, title TEXT, company TEXT,
        location TEXT, salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT,
        apply_url TEXT, job_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT, closed_on TEXT,
        source_count INTEGER, full_description INTEGER, flags TEXT)""")
    titles = ["Graduate Policy Analyst", "M&A Analyst", "Risk Graduate", "Audit Trainee",
              "Economist", "Warehouse Operative", "Compliance Intern", "MP Caseworker",
              "Junior Quant", "Tax Associate"]
    places = ["London, United Kingdom", "Edinburgh, United Kingdom", "Remote",
              "London, United Kingdom; New York, NY, United States", "_unknown_"]
    salaries = ["\u00a328,000 - \u00a332,000", "\u00a345,500", "_unknown_", "Competitive",
                "\u00a3180.00 - \u00a3220.00 per day"]
    sectors = ["Public policy", "Investment banking", "Risk and compliance",
               "Audit, tax and accounting", "Economics research"]
    levels = ["graduate scheme", "analyst", "internship", "trainee", "junior"]
    today = date.today()
    for i in range(120):
        sector = sectors[i % len(sectors)]
        desc = ("Advert text for a %s role at a fake employer. Policy, risk and analysis work. "
                "Graduate and entry level applicants welcome." % sector if i % 3 else "Short snippet.")
        conn.execute("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                     ("m%04d" % i, titles[i % len(titles)],
                      "Example Employer %d" % (i % 9), places[i % len(places)],
                      salaries[i % len(salaries)], desc,
                      (today - timedelta(days=i % 40)).isoformat(),
                      (today + timedelta(days=(i % 30) + 1)).isoformat() if i % 4 else "",
                      "https://example.invalid/apply/%d" % i, "https://example.invalid/job/%d" % i,
                      "2026-01-01", today.isoformat(), "open" if i % 19 else "closed", "",
                      1 + (i % 3), 1 if i % 3 else 0,
                      json.dumps(["vague_description"] if i % 25 == 0 else [])))
    conn.commit()
    conn.close()

    scon = sqlite3.connect(scores_path)
    scon.execute("""CREATE TABLE job_scores(merged_id TEXT PRIMARY KEY, score INTEGER,
        excluded INTEGER, sectors TEXT, level TEXT, years_required INTEGER, breakdown TEXT,
        computed_on TEXT, profile_hash TEXT)""")
    for i in range(120):
        score = 100 - (i % 101)
        parts = [{"part": "sector", "points": 28.0, "max": 35, "reason": "matches a target sector"},
                 {"part": "level", "points": 25.0, "max": 25, "reason": "wanted level"},
                 {"part": "location", "points": 15.0, "max": 15, "reason": "London weight 1.0"}]
        scon.execute("INSERT INTO job_scores VALUES (?,?,?,?,?,?,?,?,?)",
                     ("m%04d" % i, score, 1 if i % 17 == 0 else 0,
                      json.dumps([{"name": sectors[i % len(sectors)], "points": 9.0,
                                   "evidence": ["policy"], "where": "title"}]),
                      levels[i % len(levels)], None,
                      json.dumps({"parts": parts}), "demo", "demohash"))
    conn2 = sl_open(shortlist_path)
    sl_set(conn2, "m0003", "ignored", "not for me")
    conn2.close()
    scon.commit()
    scon.close()
    return merged_path, scores_path, shortlist_path, False


# ---------------------------------------------------------------------
# The page
# ---------------------------------------------------------------------
def run_page():
    import streamlit as st

    st.set_page_config(page_title="PIECE 2.7 browse jobs", layout="wide")
    st.info("PIECE 2.7 | CHAPTER 2 | Browse, filter and act on jobs\n\n"
            "Stand-alone piece. It is not the app. It does only this one requirement.",
            icon="\u2139")
    with st.expander("What this piece does / does not do"):
        st.markdown("DOES: filters the merged list in SQL, shows 25 jobs at a time, and lets you "
                    "Save / Interested / Maybe / Ignore a job (written to shortlist.sqlite).\n\n"
                    "DOES NOT: score jobs, fetch anything from the web, or link to any other page. "
                    "There is no menu and no navigation.")

    merged_path, scores_path, shortlist_path, is_demo = build_demo()
    if is_demo:
        st.warning("No merged.sqlite found, so this page is using DEMO files it made itself: "
                   "%s, %s, %s." % (merged_path, scores_path, shortlist_path))

    merged = sqlite3.connect("file:%s?mode=ro" % merged_path.as_posix(), uri=True)
    merged.row_factory = sqlite3.Row
    scores = sqlite3.connect(scores_path)
    for note in ensure_indexes(scores, writable=True):
        st.caption(note)
    shortlist = sl_open(shortlist_path)

    # ---- filter values are remembered in session state ----
    defaults = {"q": "", "min_score": 0, "sectors": [], "levels": [], "location": "",
                "open_only": True, "hide_excluded": True, "hide_flags": [],
                "multi_source_only": False, "posted_within_days": 0,
                "show_ignored": False, "sort": "score", "page": 0}
    for key, value in defaults.items():
        st.session_state.setdefault("f_" + key, value)
    f = {key: st.session_state["f_" + key] for key in defaults}

    with st.form("filters"):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            f["q"] = st.text_input("Search in title or company", value=f["q"])
            f["location"] = st.text_input("Location contains", value=f["location"])
            f["min_score"] = st.slider("Minimum score", 0, 100, int(f["min_score"]))
        with c2:
            # The sector and level choices are read from what has actually been scored,
            # so the lists stay short even with 30,000 jobs.
            names = set()
            for (blob,) in scores.execute("SELECT sectors FROM job_scores"):
                try:
                    for item in (json.loads(blob) if blob else []):
                        name = item.get("name", "")
                        if name:
                            names.add(name)
                except ValueError:
                    pass
            f["sectors"] = st.multiselect("Sector", sorted(names), default=f["sectors"])
            level_names = sorted({r[0] for r in scores.execute(
                "SELECT DISTINCT level FROM job_scores WHERE level IS NOT NULL AND level != ''")})
            f["levels"] = st.multiselect("Level", level_names, default=f["levels"])
        with c3:
            f["open_only"] = st.checkbox("Open jobs only", value=f["open_only"])
            f["hide_excluded"] = st.checkbox("Hide excluded jobs", value=f["hide_excluded"])
            f["multi_source_only"] = st.checkbox("Only jobs on 2 or more sources",
                                                 value=f["multi_source_only"])
        with c4:
            flag_names = set()
            for (blob,) in merged.execute("SELECT DISTINCT flags FROM jobs_merged"):
                try:
                    for fl in (json.loads(blob) if blob and blob != "[]" else []):
                        flag_names.add(str(fl))
                except ValueError:
                    pass
            f["hide_flags"] = st.multiselect("Hide jobs flagged with", sorted(flag_names),
                                             default=f["hide_flags"])
            f["posted_within_days"] = st.number_input("Posted within N days (0 = any)",
                                                      min_value=0, max_value=365,
                                                      value=int(f["posted_within_days"]))
            f["show_ignored"] = st.checkbox("Show jobs I ignored", value=f["show_ignored"])
            f["sort"] = st.selectbox("Sort by", list(SORTS.keys()), index=list(SORTS).index(f["sort"]))
        submitted = st.form_submit_button("Apply filters")
        if submitted:
            f["page"] = 0
            for key in defaults:
                st.session_state["f_" + key] = f[key]

    sql, params, count_sql, count_params = build_query(f)
    total = merged.execute(count_sql, count_params).fetchone()[0]
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(int(f["page"]), pages - 1))
    sql, params, _, _ = build_query({**f, "offset": page * PAGE_SIZE, "limit": PAGE_SIZE})

    st.write("**%d job(s) match these filters.** Page %d of %d." % (total, page + 1, pages))
    nav1, nav2, nav3 = st.columns([1, 1, 6])
    if nav1.button("Previous") and page > 0:
        st.session_state["f_page"] = page - 1
        st.rerun()
    if nav2.button("Next") and page < pages - 1:
        st.session_state["f_page"] = page + 1
        st.rerun()
    nav3.caption("25 rows at a time. The database does the filtering and paging, "
                 "so tens of thousands of rows stay quick.")

    rows = [dict(r) for r in merged.execute(sql, params)]
    states = sl_states(shortlist, [r["merged_id"] for r in rows])
    for r in rows:
        r["my_state"] = states.get(r["merged_id"], "")
    table = [{"score": r["score"], "title": r["title"], "company": r["company"],
              "location": (r["location"][:48] + "...") if len(r["location"] or "") > 48 else r["location"],
              "salary": r["salary"], "posted": r["posted_date"],
              "sources": r["source_count"], "flags": ", ".join(json.loads(r["flags"] or "[]")),
              "my state": r["my_state"], "id": r["merged_id"]} for r in rows]
    st.caption("Click a row to see the full advert and the action buttons.")
    event = st.dataframe(table, hide_index=True, on_select="rerun",
                         selection_mode="single-row", width="stretch")

    if event.selection.rows:
        chosen = table[event.selection.rows[0]]
        row = next(r for r in rows if r["merged_id"] == chosen["id"])
        st.subheader("%s - %s" % (row["title"], row["company"]))
        st.write("Location: %s | Salary: %s | Posted: %s | Closing: %s | Sources: %s"
                 % (row["location"], row["salary"], row["posted_date"] or "(unknown)",
                    row["closing_date"] or "(unknown)", row["source_count"]))
        flags = json.loads(row["flags"] or "[]")
        if flags:
            st.warning("Flags: " + "; ".join("%s (%s)" % (fl, FLAG_NOTES.get(fl, "see the merged list"))
                                             for fl in flags))
        with st.expander("Full description"):
            if not row["description"] or row["description"] == UNKNOWN:
                st.warning("No description saved (_unknown_).")
            elif not row["full_description"]:
                st.warning("SNIPPET ONLY. This is a short summary from an aggregator, "
                           "not the full advert. Queue the full text with piece 2.10.")
                st.write(row["description"])
            else:
                st.write(row["description"])
        with st.expander("All the sources this job came from"):
            for src in merged.execute(
                    "SELECT source, job_id, job_url, apply_url FROM merged_sources "
                    "WHERE merged_id=?", (row["merged_id"],)):
                st.write("%s | id %s | listing: %s | apply: %s"
                         % (src["source"], src["job_id"], src["job_url"] or "-", src["apply_url"] or "-"))
            if row["apply_url"]:
                st.markdown("[Open the apply page](%s)" % row["apply_url"])
        with st.expander("Score breakdown"):
            st.write("Score %s. Level: %s. Excluded: %s." % (row["score"], row["level"] or "-",
                                                             bool(row["excluded"])))
            try:
                parts = json.loads(row["breakdown"] or "{}").get("parts", [])
            except ValueError:
                parts = []
            for p in parts:
                st.write("%6.1f / %-5s %-15s %s" % (p["points"], p["max"], p["part"], p["reason"]))
            try:
                tags = json.loads(row["sectors"] or "[]")
            except ValueError:
                tags = []
            st.caption("Sector tags with the words that caused them: " + "; ".join(
                "%s (%s) via %s" % (t["name"], t["points"], ", ".join(t["evidence"])) for t in tags))

        st.markdown("**What do you want to do with this job?**")
        b1, b2, b3, b4 = st.columns(4)
        snapshot = {"title": row["title"], "company": row["company"], "location": row["location"],
                    "apply_url": row["apply_url"], "description": row["description"]}
        note = st.text_area("Note (saved with your decision)", value=row["my_note"] or "", height=80)
        pressed = None
        if b1.button("Save", key="sv"):
            pressed = "saved"
        if b2.button("Interested", key="in"):
            pressed = "interested"
        if b3.button("Maybe", key="mb"):
            pressed = "maybe"
        if b4.button("Ignore", key="ig"):
            pressed = "ignored"
        if pressed:
            sl_set(shortlist, row["merged_id"], pressed, note, snapshot)
            st.success("Saved as '%s'." % pressed)
            st.rerun()
        if st.button("Save note only"):
            sl_set(shortlist, row["merged_id"], states.get(row["merged_id"], "maybe"), note, snapshot)
            st.success("Note saved.")

    merged.close()
    scores.close()
    shortlist.close()


# ---------------------------------------------------------------------
# Self-test for the pure SQL builder
# ---------------------------------------------------------------------
def run_selftest():
    checks = []

    def ck(name, condition):
        checks.append((name, bool(condition)))

    f = {"q": "policy", "min_score": 50, "sectors": ["Public policy"], "levels": ["graduate scheme"],
         "location": "London", "open_only": True, "hide_excluded": True, "hide_flags": ["pay_to_apply"],
         "multi_source_only": True, "posted_within_days": 7, "show_ignored": False,
         "sort": "score", "limit": 25, "offset": 0, "today": "2026-01-09"}
    sql, params, count_sql, count_params = build_query(f)
    ck("one WHERE per filter plus paging",
       sql.count(" AND ") >= 8 and "WHERE" in sql and "ORDER BY" in sql)
    ck("paging is in the parameters", params[-2:] == [25, 0])
    ck("count query returns one number", count_sql.upper().strip().startswith("SELECT COUNT(*)"))
    ck("count uses the same WHERE", "WHERE" in count_sql and len(count_params) == len(params) - 2)
    ck("score filter is a parameter", 50 in params)
    ck("no filter value is glued into the SQL", "policy" not in sql and "London" not in sql
       and "pay_to_apply" not in sql)
    ck("sort comes from a fixed whitelist", "ORDER BY s.score DESC" in sql)

    sql2, params2, _, _ = build_query({**f, "offset": 25, "sort": "company"})
    ck("page 2 offsets by 25", params2[-1] == 25)
    ck("sort by company", "ORDER BY m.company COLLATE NOCASE ASC" in sql2)

    sql3, _, _, _ = build_query({**f, "show_ignored": True})
    ck("show ignored removes that condition", "ignored" not in sql3)
    sql4, _, _, _ = build_query({**f, "open_only": False})
    ck("open_only off removes that condition", "'open'" not in sql4)

    # The SQL really runs, and a nasty search string cannot break it.
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE jobs_merged(merged_id TEXT, title TEXT, company TEXT, location TEXT,"
                 " salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT, apply_url TEXT,"
                 " job_url TEXT, source_count INTEGER, status TEXT, flags TEXT, full_description INTEGER)")
    conn.execute("CREATE TABLE job_scores(merged_id TEXT, score INTEGER, excluded INTEGER,"
                 " sectors TEXT, level TEXT, years_required INTEGER, breakdown TEXT)")
    conn.execute("CREATE TABLE shortlist(merged_id TEXT, state TEXT, note TEXT)")
    conn.execute("INSERT INTO jobs_merged VALUES ('a','Policy Graduate','Example Co','London',"
                 "'\u00a330,000','text','2026-01-05','','u','j',2,'open','[]',1)")
    conn.execute("INSERT INTO job_scores VALUES "
                 "('a',72,0,'[\"Public policy\"]','graduate scheme',NULL,'{}')")
    conn.execute("INSERT INTO jobs_merged VALUES ('b','Other','Example Co','Paris',"
                 "'_unknown_','text','2026-01-01','','u','j',1,'closed','[]',1)")
    evil = {**f, "q": "'; DROP TABLE jobs_merged;--"}
    sql5, params5, _, _ = build_query(evil)
    try:
        rows = conn.execute(sql5, params5).fetchall()
        ck("a quote in the search cannot break the query", rows == [])
    except sqlite3.Error:
        ck("a quote in the search cannot break the query", False)
    ck("the table survived the attempt",
       conn.execute("SELECT COUNT(*) FROM jobs_merged").fetchone()[0] == 2)
    rows = conn.execute(sql, params).fetchall()
    ck("the normal filter finds the matching job", len(rows) == 1 and rows[0][0] == "a")

    failed = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + n)
    print("Checks: %d, failed: %d" % (len(checks), len(failed)))
    if failed:
        print("SELFTEST FAILED: " + ", ".join(failed))
        sys.exit(1)
    print("SELFTEST PASSED")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="PIECE 2.7 browse jobs page")
    ap.add_argument("--selftest", action="store_true")
    args, _extra = ap.parse_known_args()
    if args.selftest:
        run_selftest()
    else:
        run_page()
