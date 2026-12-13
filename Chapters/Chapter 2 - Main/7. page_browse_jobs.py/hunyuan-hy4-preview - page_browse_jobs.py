"""
=====================================================================
PIECE 2.7  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: browse, filter and act
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python page_browse_jobs.py --demo     |     python page_browse_jobs.py --selftest
Depends on: nothing
=====================================================================
"""
BANNER = "PIECE 2.7 | CHAPTER 2: FILTERING AND SHORTLISTING | browse, filter and act"
UNKNOWN = "_unknown_"

# Own copies of the fixed choice lists (from 2.2) and the shortlist writer (from 2.6).
# Duplication is intentional: this piece imports no other piece.
SECTORS = ["Investment banking", "Asset management", "Trading and quant", "Risk and compliance",
           "Audit, tax and accounting", "Consulting and strategy", "Central banks and regulators",
           "Fintech", "Insurance", "Public policy", "Think tanks and research",
           "Civil service and government", "Parliament and political offices",
           "Public affairs and lobbying", "Charity and NGO", "Economics research"]
LEVELS = ["graduate scheme", "internship", "placement", "apprenticeship", "trainee",
          "junior", "analyst", "entry level", "experienced", "unclear"]
FLAG_CHOICES = ["no_company", "possible_repost", "no_apply_link", "pay_to_apply",
                "vague_description", "estimated_salary"]
STATES = ("saved", "interested", "maybe", "ignored")

import datetime
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

DEFAULT_FILTERS = {
    "search": "", "min_score": 0, "sectors": [], "levels": [], "location": "",
    "open_only": True, "hide_excluded": True, "hide_flags": [], "min_sources": 1,
    "posted_days": 0, "hide_ignored": True, "sort": "score", "limit": 25, "offset": 0,
    "today": None,
}
SORTS = {
    "score": "COALESCE(s.score,0) DESC, m.posted_date DESC, m.merged_id",
    "newest": "m.posted_date DESC, COALESCE(s.score,0) DESC, m.merged_id",
    "company": "m.company COLLATE NOCASE ASC, m.merged_id",
}
SELECT = ("SELECT m.merged_id, m.title, m.company, m.location, m.salary, m.posted_date, "
          "m.closing_date, m.status, m.description, m.apply_url, m.full_description, "
          "m.source_count, m.flags, COALESCE(s.score,0) AS score, "
          "COALESCE(s.excluded,0) AS excluded, s.sectors AS sectors, s.level AS level, "
          "s.breakdown AS breakdown, sh.state AS my_state "
          "FROM jobs_merged m "
          "LEFT JOIN scores.job_scores s ON s.merged_id = m.merged_id "
          "LEFT JOIN shortlist.shortlist sh ON sh.merged_id = m.merged_id ")


def build_query(filters):
    """Pure function: filter values -> (SQL, parameters). All values are parameters."""
    f = dict(DEFAULT_FILTERS)
    f.update(filters or {})
    where, params = ["1=1"], []
    if str(f.get("search") or ""):
        where.append("(m.title LIKE ? OR m.company LIKE ?)")
        params.extend(["%" + str(f["search"]) + "%"] * 2)
    if int(f.get("min_score") or 0) > 0:
        where.append("COALESCE(s.score,0) >= ?")
        params.append(int(f["min_score"]))
    for sector in f.get("sectors") or []:
        where.append("instr(COALESCE(s.sectors,'[]'), ?) > 0")
        params.append('"' + str(sector) + '"')
    levels = f.get("levels") or []
    if levels:
        where.append("s.level IN (" + ",".join("?" for _ in levels) + ")")
        params.extend(str(x) for x in levels)
    if str(f.get("location") or ""):
        where.append("m.location LIKE ?")
        params.append("%" + str(f["location"]) + "%")
    if f.get("open_only"):
        where.append("m.status = 'open'")
    if f.get("hide_excluded"):
        where.append("COALESCE(s.excluded,0) = 0")
    for flag in f.get("hide_flags") or []:
        where.append("instr(COALESCE(m.flags,'[]'), ?) = 0")
        params.append('"' + str(flag) + '"')
    if int(f.get("min_sources") or 1) > 1:
        where.append("COALESCE(m.source_count,0) >= ?")
        params.append(int(f["min_sources"]))
    days = int(f.get("posted_days") or 0)
    if days > 0:
        today = f.get("today") or datetime.date.today().isoformat()
        cutoff = (datetime.date.fromisoformat(str(today)) - datetime.timedelta(days=days)).isoformat()
        where.append("m.posted_date >= ?")
        params.append(cutoff)
    if f.get("hide_ignored"):
        where.append("(sh.state IS NULL OR sh.state <> 'ignored')")
    sql = SELECT + " WHERE " + " AND ".join(where)
    sql += " ORDER BY " + SORTS.get(str(f.get("sort")), SORTS["score"])
    sql += " LIMIT ? OFFSET ?"
    params.extend([int(f.get("limit", 25)), int(f.get("offset", 0))])
    return sql, params


def build_count_query(filters):
    """Same WHERE clause, without order/paging, wrapped in COUNT(*)."""
    sql, params = build_query(filters)
    sql = sql.rsplit(" ORDER BY ", 1)[0]
    return "SELECT COUNT(*) FROM (" + sql.rsplit(" LIMIT ? OFFSET ?", 1)[0] + ")", params[:-2]


def _open_read_only(path):
    return sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)


def _read_conn(paths):
    """Attach the other two files to a read-only merged connection."""
    conn = _open_read_only(paths["merged"])
    conn.row_factory = sqlite3.Row
    conn.execute("ATTACH DATABASE ? AS scores", (str(paths["scores"]),))
    conn.execute("ATTACH DATABASE ? AS shortlist", (str(paths["shortlist"]),))
    return conn


def _paths():
    here = Path(__file__).resolve().parent
    real = {"merged": here / "merged.sqlite", "scores": here / "scores.sqlite",
            "shortlist": here / "shortlist.sqlite"}
    if all(p.exists() for p in real.values()):
        return real, True
    demo = here / "_demo_data_2_7"
    return {"merged": demo / "merged.sqlite", "scores": demo / "scores.sqlite",
            "shortlist": demo / "shortlist.sqlite"}, False


def ensure_demo_data():
    """Build 60 rows of fake data in this piece's own folder. Never touches real files."""
    folder = Path(__file__).resolve().parent / "_demo_data_2_7"
    folder.mkdir(exist_ok=True)
    paths = {"merged": folder / "merged.sqlite", "scores": folder / "scores.sqlite",
             "shortlist": folder / "shortlist.sqlite"}
    for p in paths.values():
        if p.exists():
            p.unlink()
    m = sqlite3.connect(str(paths["merged"]))
    m.execute("CREATE TABLE jobs_merged (merged_id TEXT PRIMARY KEY, title TEXT, company TEXT, "
              "location TEXT, salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT, "
              "apply_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT, closed_on TEXT, "
              "source_count INTEGER, full_description INTEGER, flags TEXT)")
    m.execute("CREATE TABLE merged_sources (merged_id TEXT, source TEXT, job_id TEXT, "
              "job_url TEXT, apply_url TEXT, last_seen TEXT)")
    titles = ["Graduate Policy Analyst", "Investment Banking Intern", "Risk Graduate",
              "Asset Management Placement", "Economist Graduate", "Public Affairs Intern"]
    companies = ["Example Bank", "Example Trust", "Example Capital", "Example Resourcing", "_unknown_"]
    locs = ["London, United Kingdom", "London, United Kingdom; New York, NY, United States",
            "Edinburgh, United Kingdom", "_unknown_"]
    salaries = ["£30,000 - £35,000", "_unknown_", "£180.00 - £220.00 per day",
                "£23,000 (estimated)", "£12 (period not stated; not an annual figure)"]
    for i in range(60):
        mid = f"demo{i:04d}"
        flags = ["no_apply_link"] if i % 11 == 0 else (["possible_repost"] if i % 13 == 0 else [])
        m.execute("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            mid, titles[i % len(titles)], companies[i % len(companies)], locs[i % len(locs)],
            salaries[i % len(salaries)],
            "Policy, regulation and consultation. Full text of a fake graduate role." if i % 2
            else "Short snippet only.",
            "2026-06-0" + str(i % 9 + 1), "", "https://example.invalid/apply",
            "2026-06-01", "2026-06-15", "closed" if i % 20 == 0 else "open", "",
            1 + (i % 3), i % 2, json.dumps(flags)))
        m.execute("INSERT INTO merged_sources VALUES (?,?,?,?,?,?)", (
            mid, "reed", "r" + str(i), "https://example.invalid/job/" + mid,
            "https://example.invalid/apply", "2026-06-15"))
        if i % 3 == 0:
            m.execute("INSERT INTO merged_sources VALUES (?,?,?,?,?,?)", (
                mid, "adzuna", "a" + str(i), "https://example.invalid/job/" + mid,
                "https://example.invalid/apply", "2026-06-15"))
    # Indexes only on this demo copy; a real read-only merged file is never changed.
    m.execute("CREATE INDEX IF NOT EXISTS ix_demo_status ON jobs_merged(status)")
    m.execute("CREATE INDEX IF NOT EXISTS ix_demo_posted ON jobs_merged(posted_date)")
    m.execute("CREATE INDEX IF NOT EXISTS ix_demo_company ON jobs_merged(company)")
    m.commit(); m.close()
    s = sqlite3.connect(str(paths["scores"]))
    s.execute("CREATE TABLE job_scores (merged_id TEXT PRIMARY KEY, score INTEGER, excluded INTEGER, "
              "sectors TEXT, level TEXT, years_required INTEGER, breakdown TEXT, "
              "computed_on TEXT, profile_hash TEXT)")
    for i in range(60):
        s.execute("INSERT INTO job_scores VALUES (?,?,?,?,?,?,?,?,?)", (
            f"demo{i:04d}", 30 + (i * 7) % 70, 1 if i % 17 == 0 else 0,
            json.dumps([{"name": SECTORS[i % len(SECTORS)], "points": 9,
                         "evidence": ["policy"], "where": "title"}]),
            LEVELS[i % len(LEVELS)], None,
            json.dumps([{"part": "sector", "points": 28.0, "max": 35,
                         "reason": "matches via title word 'policy'"}]),
            "2026-06-15", "fakehash"))
    s.commit(); s.close()
    sh = sqlite3.connect(str(paths["shortlist"]))
    sh.execute("CREATE TABLE shortlist (merged_id TEXT PRIMARY KEY, state TEXT, note TEXT, "
               "updated TEXT, snapshot_title TEXT, snapshot_company TEXT, snapshot_location TEXT, "
               "snapshot_apply_url TEXT, snapshot_description TEXT)")
    sh.execute("CREATE TABLE shortlist_history (merged_id TEXT, state TEXT, note TEXT, changed_on TEXT)")
    sh.execute("INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?,?)", (
        "demo0003", "ignored", "Not for me", "2026-06-15", "Asset Management Placement",
        "Example Resourcing", "_unknown_", "_unknown_", "_unknown_"))
    sh.commit(); sh.close()
    print("Built 60 fake merged jobs, scores, sources and one shortlist entry in", folder.name)
    print("Created indexes on this demo copy only.")
    return paths


def _set_state(shortlist_path, merged_id, state, note, snapshot):
    """Small copy of the shortlist writer from piece 2.6, to be de-duplicated later."""
    if state not in STATES:
        raise ValueError("bad state")
    note = str(note or "")[:5000]
    conn = sqlite3.connect(str(shortlist_path))
    conn.execute("CREATE TABLE IF NOT EXISTS shortlist (merged_id TEXT PRIMARY KEY, state TEXT, "
                 "note TEXT, updated TEXT, snapshot_title TEXT, snapshot_company TEXT, "
                 "snapshot_location TEXT, snapshot_apply_url TEXT, snapshot_description TEXT)")
    conn.execute("CREATE TABLE IF NOT EXISTS shortlist_history (merged_id TEXT, state TEXT, "
                 "note TEXT, changed_on TEXT)")
    today = datetime.date.today().isoformat()
    exists = conn.execute("SELECT 1 FROM shortlist WHERE merged_id=?", (merged_id,)).fetchone()
    if exists:
        conn.execute("UPDATE shortlist SET state=?, note=?, updated=? WHERE merged_id=?",
                     (state, note, today, merged_id))
    else:
        conn.execute("INSERT INTO shortlist VALUES (?,?,?,?,?,?,?,?,?)", (
            merged_id, state, note, today, snapshot.get("title") or UNKNOWN,
            snapshot.get("company") or UNKNOWN, snapshot.get("location") or UNKNOWN,
            snapshot.get("apply_url") or UNKNOWN, snapshot.get("description") or UNKNOWN))
    conn.execute("INSERT INTO shortlist_history VALUES (?,?,?,?)", (merged_id, state, note, today))
    conn.commit(); conn.close()


def run_page():
    import pandas as pd
    import streamlit as st

    st.info("**PIECE 2.7 | CHAPTER 2 | browse, filter and act**\n\n"
            "Stand-alone piece. It is not the app. It does only this one requirement.")
    with st.expander("What this piece does / does not do"):
        st.write("Filters jobs in SQL, shows 25 rows per page, lets you read one job's detail "
                 "and save / mark interested / maybe / ignore it with a note. It does NOT have "
                 "navigation, does NOT load tens of thousands of rows into a table, does NOT "
                 "fetch anything from the web, and does NOT change the merged list. "
                 "On a real read-only merged.sqlite it never creates indexes; only its own demo "
                 "copy has indexes.")

    paths, is_real = _paths()
    if not is_real:
        if not paths["merged"].exists():
            ensure_demo_data()
        st.warning("No real databases found. Using this piece's own fake demo folder: _demo_data_2_7.")
    st.session_state.setdefault("page_no", 0)
    for key, value in DEFAULT_FILTERS.items():
        st.session_state.setdefault("f_" + key, value if key != "today" else "2026-06-15")

    c1, c2, c3 = st.columns(3)
    with c1:
        st.text_input("Text in title or company", key="f_search")
        st.slider("Minimum score", 0, 100, key="f_min_score")
        st.multiselect("Sector", SECTORS, key="f_sectors")
    with c2:
        st.multiselect("Level", LEVELS, key="f_levels")
        st.text_input("Location contains", key="f_location")
        st.checkbox("Open jobs only", key="f_open_only")
    with c3:
        st.checkbox("Hide excluded", key="f_hide_excluded")
        st.multiselect("Hide jobs flagged", FLAG_CHOICES, key="f_hide_flags")
        st.checkbox("Only jobs on 2+ sources", key="f_min_sources_bool")
        st.checkbox("Hide jobs I ignored", key="f_hide_ignored")
    c4, c5 = st.columns(2)
    with c4:
        st.number_input("Posted within N days (0 = any time)", 0, 365, key="f_posted_days")
    with c5:
        st.selectbox("Sort by", ["score", "newest", "company"], key="f_sort")

    filters = {
        "search": st.session_state.f_search,
        "min_score": st.session_state.f_min_score,
        "sectors": st.session_state.f_sectors,
        "levels": st.session_state.f_levels,
        "location": st.session_state.f_location,
        "open_only": st.session_state.f_open_only,
        "hide_excluded": st.session_state.f_hide_excluded,
        "hide_flags": st.session_state.f_hide_flags,
        "min_sources": 2 if st.session_state.f_min_sources_bool else 1,
        "posted_days": st.session_state.f_posted_days,
        "hide_ignored": st.session_state.f_hide_ignored,
        "sort": st.session_state.f_sort,
        "today": datetime.date.today().isoformat(),
        "limit": 25,
        "offset": st.session_state.page_no * 25,
    }
    conn = _read_conn(paths)
    count_sql, count_params = build_count_query(filters)
    total = conn.execute(count_sql, count_params).fetchone()[0]
    st.write(f"**{total} matching jobs**")
    pages = max(1, (total + 24) // 25)
    st.write(f"page {st.session_state.page_no + 1} of {pages}")
    sql, params = build_query(filters)
    rows = [dict(r) for r in conn.execute(sql, params).fetchall()]

    table = pd.DataFrame([{
        "merged_id": r["merged_id"], "score": r["score"], "title": r["title"],
        "company": r["company"], "location": str(r["location"])[:38],
        "salary": r["salary"], "posted": r["posted_date"] or "",
        "sources": r["source_count"], "flags": r["flags"],
        "my state": r["my_state"] or "",
    } for r in rows])
    event = st.dataframe(table, hide_index=True, width="stretch",
                         on_select="rerun", selection_mode="single-row")
    prev, next_ = st.columns(2)
    with prev:
        if st.button("Previous") and st.session_state.page_no > 0:
            st.session_state.page_no -= 1
            st.rerun()
    with next_:
        if st.button("Next") and st.session_state.page_no + 1 < pages:
            st.session_state.page_no += 1
            st.rerun()

    selected = event.selection.rows if event and event.selection else []
    if selected and rows:
        row = rows[selected[0]]
        mid = row["merged_id"]
        st.subheader("Detail: " + str(row["title"]))
        st.write("Company:", row["company"], "| Location:", row["location"],
                 "| Salary:", row["salary"])
        with st.expander("Description"):
            if not row["full_description"]:
                st.warning("snippet only - the full description has not been fetched")
            st.write(row["description"] or "_unknown_")
        with st.expander("Sources and links"):
            for src in conn.execute("SELECT * FROM merged_sources WHERE merged_id=?", (mid,)):
                st.write(dict(src))
            st.write("Apply link:", row["apply_url"])
        with st.expander("Flags and why"):
            st.write("Flags:", row["flags"])
            st.caption("Flags are marks from the merge step. They are never deleted here.")
        with st.expander("Score breakdown"):
            try:
                for part in json.loads(row["breakdown"] or "[]"):
                    st.write(part.get("part"), part.get("points"), "-", part.get("reason"))
            except ValueError:
                st.write("could not tell - breakdown is not readable")
        note = st.text_area("My note", key="note_" + mid)
        buttons = st.columns(4)
        snapshot = {"title": row["title"], "company": row["company"],
                    "location": row["location"], "apply_url": row["apply_url"],
                    "description": row["description"]}
        for col, state in zip(buttons, STATES):
            with col:
                if st.button(state.title(), key="btn_" + state + "_" + mid):
                    _set_state(paths["shortlist"], mid, state, note, snapshot)
                    st.success("Saved as " + state)
                    st.rerun()
    conn.close()


def demo():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    paths = ensure_demo_data()
    filters = {"search": "Policy", "min_score": 40, "sectors": [],
               "levels": [], "location": "London", "open_only": True,
               "hide_excluded": True, "hide_flags": ["no_apply_link"], "min_sources": 1,
               "posted_days": 0, "hide_ignored": True, "sort": "score",
               "today": "2026-06-15", "limit": 25, "offset": 0}
    sql, params = build_query(filters)
    count_sql, count_params = build_count_query(filters)
    print("Example SQL:", " ".join(sql.split())[:400], "...")
    print("Parameters:", params)
    conn = _read_conn(paths)
    print("Matching jobs:", conn.execute(count_sql, count_params).fetchone()[0])
    print("First page (up to 5 shown here):")
    for row in conn.execute(sql, params).fetchall()[:5]:
        print("  ", row["merged_id"], "|", row["title"], "| score", row["score"],
              "| state", row["my_state"])
    conn.close()
    print("Demo files left in _demo_data_2_7 so the Streamlit page can use them.")


def selftest():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    checks = 0
    def check(ok, name):
        nonlocal checks
        assert ok, "FAILED: " + name
        checks += 1

    sql, params = build_query({})
    check(isinstance(sql, str) and isinstance(params, list), "returns sql and params")
    check(params[-2:] == [25, 0], "default limit 25 and offset 0")
    check("ORDER BY COALESCE(s.score,0) DESC" in sql, "default sort by score")
    sql, params = build_query({"search": "Policy"})
    check("m.title LIKE ? OR m.company LIKE ?" in sql and params[:2] == ["%Policy%", "%Policy%"],
          "text search is parameterised")
    injection = "' OR 1=1 --"
    sql, params = build_query({"search": injection})
    check(injection not in sql and "%" + injection + "%" in params, "SQL injection stays in parameters")
    sql, params = build_query({"min_score": 60})
    check("COALESCE(s.score,0) >= ?" in sql and 60 in params, "minimum score filter")
    sql, params = build_query({"sectors": ["Public policy"]})
    check("instr(COALESCE(s.sectors,'[]'), ?) > 0" in sql and '"Public policy"' in params,
          "sector filter")
    sql, params = build_query({"levels": ["graduate scheme", "internship"]})
    check("s.level IN (?,?)" in sql and "graduate scheme" in params, "level filter")
    sql, params = build_query({"location": "Leeds"})
    check("m.location LIKE ?" in sql and "%Leeds%" in params, "location filter")
    sql, _ = build_query({"open_only": True})
    check("m.status = 'open'" in sql, "open only filter")
    sql, _ = build_query({"open_only": False})
    check("m.status = 'open'" not in sql, "open only can be switched off")
    sql, _ = build_query({"hide_excluded": True})
    check("COALESCE(s.excluded,0) = 0" in sql, "hide excluded filter")
    sql, params = build_query({"hide_flags": ["pay_to_apply", "no_company"]})
    check(sql.count("instr(COALESCE(m.flags,'[]'), ?) = 0") == 2 and '"pay_to_apply"' in params,
          "hide flagged filter")
    sql, params = build_query({"min_sources": 2})
    check("COALESCE(m.source_count,0) >= ?" in sql and 2 in params, "two or more sources filter")
    sql, params = build_query({"posted_days": 7, "today": "2026-06-15"})
    check("m.posted_date >= ?" in sql and "2026-06-08" in params, "posted within N days")
    sql, _ = build_query({"hide_ignored": True})
    check("sh.state <> 'ignored'" in sql, "hide ignored filter")
    sql, _ = build_query({"sort": "company"})
    check("ORDER BY m.company COLLATE NOCASE ASC" in sql, "company sort")
    sql, _ = build_query({"sort": "newest"})
    check("ORDER BY m.posted_date DESC" in sql, "newest sort")
    sql, params = build_query({"offset": 50, "limit": 25})
    check(params[-2:] == [25, 50] and "LIMIT ? OFFSET ?" in sql, "paging offsets")
    csql, cparams = build_count_query({"search": "Policy", "min_score": 40, "offset": 50})
    check(csql.startswith("SELECT COUNT(*)") and "LIMIT" not in csql, "count query has no paging")
    check("%Policy%" in cparams and 40 in cparams and 50 not in cparams, "count params drop paging")
    check(build_query({"sort": "not-a-real-sort"})[0].count("ORDER BY") == 1,
          "unknown sort falls back safely")
    print(f"SELFTEST PASSED ({checks} checks)")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--demo" in sys.argv:
        demo()
    else:
        run_page()  # streamlit run page_browse_jobs.py

# Assumptions
# - All three SQLite files are attached to one read-only merged connection.
# - Only 25 rows reach the screen; the match count is a separate COUNT(*) query.
# - Sector and flag matching uses instr() on JSON text, with parameterised values.
# - Indexes are created only on this piece's own demo copy, never on real data.
# - The shortlist writer here is a copy of piece 2.6, to be de-duplicated later.
