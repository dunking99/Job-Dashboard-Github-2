"""
=====================================================================
PIECE 2.7  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Page to filter, sort and act on jobs
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python page_browse_jobs.py --demo     |     python page_browse_jobs.py --selftest
Depends on: nothing
=====================================================================

What this piece does: one page that filters the merged list in SQL,
shows 25 jobs at a time, and lets me save, mark interested, maybe, or ignore.

What it deliberately does NOT do: it is not a home page, it has no menu
to other pieces, and it does not score the jobs itself.
"""

import json
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
PAGE_SIZE = 25

# Sort values are an allow-list. A typed-in sort string is never pasted into SQL.
ORDER_BY = {
    "score": "COALESCE(s.score, -1) DESC, m.posted_date DESC, m.merged_id ASC",
    "newest": "m.posted_date DESC, m.merged_id ASC",
    "company": "m.company ASC, m.merged_id ASC",
}

SECTOR_CHOICES = [
    "Investment banking", "Asset management", "Trading and quant", "Risk and compliance",
    "Audit, tax and accounting", "Consulting and strategy", "Central banks and regulators",
    "Fintech", "Insurance", "Public policy", "Think tanks and research",
    "Civil service and government", "Parliament and political offices",
    "Public affairs and lobbying", "Charity and NGO", "Economics research",
]
LEVEL_CHOICES = [
    "graduate scheme", "internship", "placement", "apprenticeship",
    "trainee", "junior", "analyst", "entry level", "experienced", "unclear",
]
FLAG_CHOICES = [
    "no_apply_link", "pay_to_apply", "vague_description",
    "possible_repost", "no_company", "snippet_only",
]
STATES = ("saved", "interested", "maybe", "ignored")


def _clauses(filters):
    """
    Build the WHERE clause and its parameters.
    Every user value goes into params. Nothing user-typed is glued into the SQL text,
    except the sort, which must be one of the three allow-listed phrases.
    """
    filters = filters or {}
    where = ["1 = 1"]
    params = []

    text = (filters.get("text") or "").strip()
    if text:
        where.append("(m.title LIKE ? OR m.company LIKE ?)")
        like = "%" + text + "%"
        params.extend([like, like])

    if filters.get("min_score") not in (None, ""):
        where.append("COALESCE(s.score, 0) >= ?")
        params.append(int(filters["min_score"]))

    sectors = list(filters.get("sectors") or [])
    if sectors:
        parts = []
        for sector in sectors:
            parts.append("IFNULL(s.sectors, '') LIKE ?")
            params.append('%"' + str(sector) + '"%')
        where.append("(" + " OR ".join(parts) + ")")

    levels = list(filters.get("levels") or [])
    if levels:
        marks = ",".join("?" for _ in levels)
        where.append("s.level IN (%s)" % marks)
        params.extend([str(level) for level in levels])

    location = (filters.get("location") or "").strip()
    if location:
        where.append("m.location LIKE ?")
        params.append("%" + location + "%")

    if filters.get("open_only", True):
        where.append("m.status = ?")
        params.append("open")

    if filters.get("hide_excluded", True):
        where.append("(s.excluded IS NULL OR s.excluded = 0)")

    for flag in list(filters.get("hide_flags") or []):
        where.append("(m.flags IS NULL OR m.flags NOT LIKE ?)")
        params.append('%"' + str(flag) + '"%')

    if filters.get("multi_source"):
        where.append("m.source_count >= ?")
        params.append(2)

    posted_since = (filters.get("posted_since") or "").strip()
    if posted_since:
        where.append("m.posted_date >= ?")
        params.append(posted_since)

    if not filters.get("show_ignored", False):
        where.append("(sl.state IS NULL OR sl.state != ?)")
        params.append("ignored")

    sort = filters.get("sort") or "score"
    order = ORDER_BY.get(sort, ORDER_BY["score"])
    return " AND ".join(where), params, order


def build_query(filters):
    """The page query. Limit and offset are parameters too."""
    where, params, order = _clauses(filters)
    limit = int(filters.get("limit", PAGE_SIZE))
    offset = int(filters.get("offset", 0))
    if limit < 1:
        limit = PAGE_SIZE
    if offset < 0:
        offset = 0
    sql = (
        "SELECT m.merged_id, m.title, m.company, m.location, m.salary, m.posted_date, "
        "m.closing_date, m.status, m.source_count, m.flags, m.description, "
        "m.full_description, m.apply_url, s.score, s.excluded, s.sectors, s.level, "
        "s.breakdown, sl.state AS my_state, sl.note AS my_note "
        "FROM mergeddb.jobs_merged m "
        "LEFT JOIN scoresdb.job_scores s ON s.merged_id = m.merged_id "
        "LEFT JOIN shortlist sl ON sl.merged_id = m.merged_id "
        "WHERE " + where + " ORDER BY " + order + " LIMIT ? OFFSET ?"
    )
    return sql, params + [limit, offset]


def build_count_query(filters):
    """Same filters, no page limit. Used for 'page X of Y'."""
    where, params, _order = _clauses(filters)
    sql = (
        "SELECT COUNT(*) AS n "
        "FROM mergeddb.jobs_merged m "
        "LEFT JOIN scoresdb.job_scores s ON s.merged_id = m.merged_id "
        "LEFT JOIN shortlist sl ON sl.merged_id = m.merged_id "
        "WHERE " + where
    )
    return sql, params


def shorten_location(location, limit=42):
    text = location or ""
    if text == "_unknown_":
        return "_unknown_"
    if len(text) <= limit:
        return text
    return text[: limit - 3] + "..."


def _connect_app(shortlist_path, merged_path, scores_path, read_only_reference):
    """
    The shortlist is writable. The merged list and scores are attached.
    When read_only_reference is true, they are attached with mode=ro.
    """
    shortlist_path = Path(shortlist_path)
    shortlist_path.parent.mkdir(parents=True, exist_ok=True)
    uri = shortlist_path.resolve().as_uri() + "?mode=rwc"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    _ensure_shortlist(connection)
    _attach(connection, merged_path, "mergeddb", read_only_reference)
    _attach(connection, scores_path, "scoresdb", read_only_reference)
    return connection


def _attach(connection, path, schema, read_only):
    if schema not in ("mergeddb", "scoresdb"):
        raise ValueError("Unexpected database name.")
    file_path = Path(path).resolve()
    if read_only:
        filename = file_path.as_uri() + "?mode=ro"
    else:
        filename = str(file_path)
    # The schema name is fixed above. The filename is quoted by SQLite's parameter.
    connection.execute("ATTACH DATABASE ? AS %s" % schema, (filename,))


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
    """Copy of the shortlist write. Kept here so this page does not import piece 2.6."""
    if state not in STATES:
        raise ValueError("Invalid state.")
    note = (note or "")[:5000]
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    current = connection.execute(
        "SELECT snapshot_title FROM shortlist WHERE merged_id = ?", (merged_id,)
    ).fetchone()
    if current is None:
        connection.execute(
            """
            INSERT INTO shortlist (
                merged_id, state, note, updated, snapshot_title, snapshot_company,
                snapshot_location, snapshot_apply_url, snapshot_description
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                merged_id, state, note, now,
                snapshot.get("title") or "",
                snapshot.get("company") or "",
                snapshot.get("location") or "",
                snapshot.get("apply_url") or "",
                snapshot.get("description") or "",
            ),
        )
    else:
        connection.execute(
            "UPDATE shortlist SET state = ?, note = ?, updated = ? WHERE merged_id = ?",
            (state, note, now, merged_id),
        )
    connection.execute(
        "INSERT INTO shortlist_history (merged_id, state, note, changed_on) VALUES (?, ?, ?, ?)",
        (merged_id, state, note, now),
    )
    connection.commit()


def _demo_jobs(today):
    """About 60 messy fake jobs. Not loaded from a real source."""
    titles = [
        ("Investment Banking Analyst", "Example Bank", "Investment banking", "analyst", "£45,000"),
        ("Public Policy Intern", "Example Think Tank", "Public policy", "internship", "£24,000"),
        ("Asset Management Junior", "Harbour Asset Management", "Asset management", "junior", "£32,000"),
        ("Audit Trainee", "Ledger Partners", "Audit, tax and accounting", "trainee", "£28,000"),
        ("Risk Analyst", "Example Bank", "Risk and compliance", "analyst", "_unknown_"),
        ("Fast Stream Policy", "Cabinet Office", "Civil service and government", "graduate scheme", "£31,000"),
        ("Quantitative Trader", "Northbridge Capital", "Trading and quant", "graduate scheme", "£55,000"),
        ("Consulting Analyst", "Example Consulting", "Consulting and strategy", "analyst", "Competitive"),
        ("Charity Researcher", "River Trust", "Charity and NGO", "entry level", "£23,000"),
        ("Parliamentary Assistant", "Office of Alex Example MP", "Parliament and political offices", "junior", "_unknown_"),
        ("Unpaid Campaign Intern", "Blocked Recruiters Ltd", "Public affairs and lobbying", "internship", "unpaid"),
        ("Office Coordinator", "Random Widgets", "", "unclear", "£22,000"),
    ]
    locations = [
        "London, United Kingdom",
        "Edinburgh, Scotland",
        "Manchester, United Kingdom",
        "London, United Kingdom; New York, NY, United States",
        "New York, NY, United States",
        "Remote",
        "_unknown_",
        "Bristol, United Kingdom; Cardiff, United Kingdom",
    ]
    jobs = []
    sources = []
    scores = []
    for index in range(60):
        title, company, sector, level, salary = titles[index % len(titles)]
        merged_id = "b%03d" % (index + 1)
        status = "closed" if index % 13 == 0 else "open"
        location = locations[index % len(locations)]
        posted = (datetime.strptime(today, "%Y-%m-%d").date() - timedelta(days=index % 40)).isoformat()
        flags = []
        if index % 9 == 0:
            flags.append("no_apply_link")
        if index % 15 == 0:
            flags.append("vague_description")
        full = 0 if index % 4 == 0 else 1
        description = title + " at " + company + ". "
        if full:
            description += "Full fake advert text for the demo. Location note: " + location
        else:
            description += "Short snippet only."
            flags.append("snippet_only")
        source_count = 2 if index % 5 == 0 else 1
        jobs.append((
            merged_id, title + (" " + str(index) if index >= len(titles) else ""),
            company, location, salary, description, posted, "2026-06-01",
            "https://example.invalid/apply/" + merged_id, posted, posted, status,
            posted if status == "closed" else "", source_count, full, json.dumps(flags),
        ))
        sources.append((merged_id, "reed", "reed-" + merged_id, "https://example.invalid/reed/" + merged_id, "https://example.invalid/apply/" + merged_id, posted))
        if source_count > 1:
            sources.append((merged_id, "adzuna", "adzuna-" + merged_id, "https://example.invalid/adzuna/" + merged_id, "https://example.invalid/apply/" + merged_id, posted))
        excluded = 1 if status == "closed" or "Unpaid" in title or (location.startswith("New York") and "London" not in location) else 0
        score = 0 if excluded else 35 + ((index * 9) % 60)
        sector_json = json.dumps([sector] if sector else [])
        breakdown = json.dumps({
            "parts": [{"part": "sector", "points": 20, "max": 35, "reason": "demo score, not a live calculation"}],
            "exclusion_reasons": ["demo excluded"] if excluded else [],
            "notes": ["Demo scores are sample numbers so this page can be opened alone."],
        })
        scores.append((merged_id, score, excluded, sector_json, level, None, breakdown, today, "demo", "demo"))
    return jobs, sources, scores


def build_demo_files(folder, today="2026-04-10"):
    """Write a tiny merged list, scores and an empty shortlist. Indexes are created because this copy is ours."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    merged_path = folder / "merged.sqlite"
    scores_path = folder / "scores.sqlite"
    shortlist_path = folder / "shortlist.sqlite"
    for path in (merged_path, scores_path, shortlist_path):
        if path.exists():
            path.unlink()
    jobs, sources, score_rows = _demo_jobs(today)
    merged = sqlite3.connect(str(merged_path))
    merged.execute("""
        CREATE TABLE jobs_merged (
            merged_id TEXT PRIMARY KEY,
            title TEXT, company TEXT, location TEXT, salary TEXT, description TEXT,
            posted_date TEXT, closing_date TEXT, apply_url TEXT,
            first_seen TEXT, last_seen TEXT, status TEXT, closed_on TEXT,
            source_count INTEGER, full_description INTEGER, flags TEXT
        )
    """)
    merged.execute("""
        CREATE TABLE merged_sources (
            merged_id TEXT, source TEXT, job_id TEXT, job_url TEXT, apply_url TEXT, last_seen TEXT
        )
    """)
    merged.executemany("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", jobs)
    merged.executemany("INSERT INTO merged_sources VALUES (?,?,?,?,?,?)", sources)
    # Indexes belong on this demo copy only. The real merged file is read-only.
    merged.execute("CREATE INDEX idx_demo_status ON jobs_merged(status)")
    merged.execute("CREATE INDEX idx_demo_posted ON jobs_merged(posted_date)")
    merged.execute("CREATE INDEX idx_demo_company ON jobs_merged(company)")
    merged.commit()
    merged.close()
    scores = sqlite3.connect(str(scores_path))
    scores.execute("""
        CREATE TABLE job_scores (
            merged_id TEXT PRIMARY KEY, score INTEGER, excluded INTEGER, sectors TEXT,
            level TEXT, years_required INTEGER, breakdown TEXT, computed_on TEXT,
            profile_hash TEXT, content_hash TEXT
        )
    """)
    scores.executemany(
        "INSERT INTO job_scores VALUES (?,?,?,?,?,?,?,?,?,?)",
        score_rows,
    )
    scores.commit()
    scores.close()
    shortlist = sqlite3.connect(str(shortlist_path))
    shortlist.close()
    return merged_path, scores_path, shortlist_path


def data_paths():
    """Use a real merged.sqlite if it is next to the script. Otherwise the demo folder."""
    if (HERE / "merged.sqlite").exists():
        return {
            "merged": HERE / "merged.sqlite",
            "scores": HERE / "scores.sqlite",
            "shortlist": HERE / "shortlist.sqlite",
            "demo": False,
        }
    folder = HERE / "demo_2_7"
    return {
        "merged": folder / "merged.sqlite",
        "scores": folder / "scores.sqlite",
        "shortlist": folder / "shortlist.sqlite",
        "demo": True,
    }


def ensure_files(paths):
    if paths["demo"] and not paths["merged"].exists():
        build_demo_files(paths["merged"].parent)
    paths["shortlist"].parent.mkdir(parents=True, exist_ok=True)
    if not paths["scores"].exists():
        connection = sqlite3.connect(str(paths["scores"]))
        connection.execute("""
            CREATE TABLE IF NOT EXISTS job_scores (
                merged_id TEXT PRIMARY KEY, score INTEGER, excluded INTEGER, sectors TEXT,
                level TEXT, years_required INTEGER, breakdown TEXT, computed_on TEXT,
                profile_hash TEXT, content_hash TEXT
            )
        """)
        connection.commit()
        connection.close()
    starter = sqlite3.connect(str(paths["shortlist"]))
    _ensure_shortlist(starter)
    starter.close()


def run_demo():
    folder = HERE / "demo_2_7"
    merged_path, scores_path, shortlist_path = build_demo_files(folder)
    print("PIECE 2.7 demo - browse jobs")
    print("Wrote 60 fake jobs to " + str(merged_path))
    print("Scores: " + str(scores_path))
    print("Shortlist: " + str(shortlist_path))
    print("Open the page with: streamlit run page_browse_jobs.py")
    print("")
    print("Assumptions:")
    print("- Filters run in SQL. The page never loads the whole table into a grid.")
    print("- Demo scores are sample numbers. Piece 2.5 writes real scores.")
    print("- Indexes are created only on the demo copy. A real merged.sqlite is not altered.")
    print("- Sort text is allow-listed so it cannot be used for SQL injection.")


def run_selftest():
    try:
        nasty = "'; DROP TABLE jobs;--"
        sql, params = build_query({"text": nasty, "sort": "score; DROP TABLE jobs", "limit": 25, "offset": 0})
        assert nasty not in sql, "search text is not pasted into SQL"
        assert any(nasty in str(item) for item in params), "search text is a parameter"
        assert "DROP TABLE" not in sql, "sort allow-list blocks injection"
        assert "COALESCE(s.score, -1) DESC" in sql, "default sort is score"
        assert sql.count("?") == len(params), "placeholder count matches params"

        sql, params = build_query({})
        assert "m.status = ?" in sql and "open" in params, "open only is the default"
        assert "s.excluded IS NULL OR s.excluded = 0" in sql, "hide excluded is the default"
        assert "ignored" in params, "ignored jobs are hidden by default"

        sql, params = build_query({"show_ignored": True, "open_only": False, "hide_excluded": False})
        assert "ignored" not in params, "show ignored removes that filter"
        assert "m.status = ?" not in sql, "open only can be turned off"
        assert "s.excluded IS NULL OR s.excluded = 0" not in sql, "hide excluded can be turned off"

        sql, params = build_query({
            "min_score": 40,
            "sectors": ["Public policy", "Fintech"],
            "levels": ["internship"],
            "location": "London",
            "hide_flags": ["no_apply_link"],
            "multi_source": True,
            "posted_since": "2026-04-01",
            "offset": 50,
            "limit": 25,
        })
        assert 40 in params, "minimum score is a parameter"
        assert any("Public policy" in str(item) for item in params), "sector is a parameter"
        assert "internship" in params, "level is a parameter"
        assert any("London" in str(item) for item in params), "location is a parameter"
        assert any("no_apply_link" in str(item) for item in params), "flag is a parameter"
        assert 2 in params, "two or more sources uses a parameter"
        assert "2026-04-01" in params, "posted since is a parameter"
        assert params[-2:] == [25, 50], "page size and offset are the last parameters"
        assert "LIMIT ?" in sql and "OFFSET ?" in sql, "paging is in SQL"

        count_sql, count_params = build_count_query({"text": "bank", "min_score": 10})
        assert "COUNT(*)" in count_sql, "count query counts"
        assert "LIMIT" not in count_sql, "count query is not paged"
        assert "bank" not in count_sql, "count query also keeps values in parameters"
        assert any("bank" in str(item) for item in count_params), "count params hold the search"

        company_sql, _params = build_query({"sort": "company"})
        assert "m.company ASC" in company_sql, "company sort"
        newest_sql, _params = build_query({"sort": "newest"})
        assert "m.posted_date DESC" in newest_sql, "newest sort"
        assert shorten_location("London, United Kingdom; New York, NY, United States") .endswith("..."), "long location is shortened"
    except AssertionError as error:
        print("SELFTEST FAILED: " + str(error))
        sys.exit(1)
    print("SELFTEST PASSED")


def _render_page():
    import streamlit as st

    st.set_page_config(page_title="PIECE 2.7 browse jobs", layout="wide")
    st.info(
        "PIECE 2.7 | CHAPTER 2 | Page to filter, sort and act on jobs\n\n"
        "Stand-alone piece. It is not the app. It does only this one requirement."
    )
    with st.expander("What this piece does / does not do"):
        st.write(
            "This page filters the merged job list and lets you save, mark interested, "
            "maybe, or ignore a job. Filters run in SQL, 25 rows at a time. "
            "It does not score jobs, it does not open other pages, and it does not apply for you."
        )

    paths = data_paths()
    ensure_files(paths)
    if paths["demo"]:
        st.caption("Using demo data in demo_2_7 because merged.sqlite was not next to this script. Demo scores are sample numbers.")
        st.caption("Indexes were created on that demo copy only.")
    else:
        st.caption("Reading merged.sqlite read-only. This page did not create indexes on it.")
        if not paths["scores"].exists() or paths["scores"].stat().st_size == 0:
            st.warning("scores.sqlite has no rows yet. Scores will look blank until piece 2.5 has been run.")

    if "browse_page" not in st.session_state:
        st.session_state["browse_page"] = 0

    st.subheader("Filters")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        text = st.text_input("Title or company contains", key="browse_text")
        location = st.text_input("Location contains", key="browse_location")
    with c2:
        min_score = st.slider("Minimum score", 0, 100, 0, key="browse_min_score")
        sort = st.selectbox("Sort", ["score", "newest", "company"], key="browse_sort")
    with c3:
        sectors = st.multiselect("Sector", SECTOR_CHOICES, key="browse_sectors")
        levels = st.multiselect("Level", LEVEL_CHOICES, key="browse_levels")
    with c4:
        hide_flags = st.multiselect("Hide flags", FLAG_CHOICES, key="browse_flags")
        posted_days = st.number_input("Posted within N days (0 = any)", min_value=0, max_value=3650, value=0, step=1, key="browse_days")
    b1, b2, b3, b4 = st.columns(4)
    with b1:
        open_only = st.checkbox("Open only", value=True, key="browse_open")
    with b2:
        hide_excluded = st.checkbox("Hide excluded", value=True, key="browse_hide_ex")
    with b3:
        multi_source = st.checkbox("Only jobs on 2+ sources", value=False, key="browse_multi")
    with b4:
        show_ignored = st.checkbox("Show ignored", value=False, key="browse_ignored")

    posted_since = ""
    if posted_days:
        posted_since = (datetime.now().date() - timedelta(days=int(posted_days))).isoformat()

    filters = {
        "text": text,
        "location": location,
        "min_score": int(min_score),
        "sort": sort,
        "sectors": sectors,
        "levels": levels,
        "hide_flags": hide_flags,
        "posted_since": posted_since,
        "open_only": open_only,
        "hide_excluded": hide_excluded,
        "multi_source": multi_source,
        "show_ignored": show_ignored,
    }
    signature = json.dumps(filters, sort_keys=True)
    if st.session_state.get("browse_signature") != signature:
        st.session_state["browse_page"] = 0
        st.session_state["browse_signature"] = signature

    page = int(st.session_state["browse_page"])
    filters["limit"] = PAGE_SIZE
    filters["offset"] = page * PAGE_SIZE

    try:
        connection = _connect_app(
            paths["shortlist"], paths["merged"], paths["scores"], read_only_reference=not paths["demo"],
        )
    except sqlite3.Error as error:
        st.error("Could not open the databases: %s" % error)
        st.write("If this is a real merged.sqlite, this page attaches it read-only and does not create indexes.")
        return

    count_sql, count_params = build_count_query(filters)
    total = connection.execute(count_sql, count_params).fetchone()["n"]
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    if page > pages - 1:
        page = pages - 1
        st.session_state["browse_page"] = page
        filters["offset"] = page * PAGE_SIZE
    sql, params = build_query(filters)
    rows = [dict(row) for row in connection.execute(sql, params).fetchall()]

    st.write("Matches: %s. Page %s of %s." % (total, page + 1, pages))
    nav1, nav2 = st.columns(2)
    with nav1:
        if st.button("Previous", disabled=page <= 0):
            st.session_state["browse_page"] = page - 1
            st.rerun()
    with nav2:
        if st.button("Next", disabled=page >= pages - 1):
            st.session_state["browse_page"] = page + 1
            st.rerun()

    table = []
    for row in rows:
        table.append({
            "score": row.get("score") if row.get("score") is not None else "",
            "title": row.get("title") or "_unknown_",
            "company": row.get("company") or "_unknown_",
            "location": shorten_location(row.get("location")),
            "salary": row.get("salary") or "_unknown_",
            "posted": row.get("posted_date") or "",
            "sources": row.get("source_count") if row.get("source_count") is not None else "",
            "flags": row.get("flags") or "[]",
            "my state": row.get("my_state") or "",
        })
    event = None
    try:
        event = st.dataframe(
            table,
            on_select="rerun",
            selection_mode="single-row",
            width="stretch",
            hide_index=True,
        )
    except TypeError:
        st.dataframe(table, width="stretch", hide_index=True)

    picked = 0
    selected = []
    if event is not None and getattr(event, "selection", None) is not None:
        selected = list(event.selection.rows or [])
    if rows:
        picked = st.selectbox(
            "Selected row (use this if the table click does not stick)",
            list(range(len(rows))),
            index=selected[0] if selected else 0,
            format_func=lambda index: "%s | %s" % (rows[index].get("title"), rows[index].get("company")),
        )
        if selected:
            picked = selected[0]
    if not rows:
        st.write("No jobs match these filters.")
        connection.close()
        return

    job = rows[picked]
    st.subheader(job.get("title") or "_unknown_")
    st.write("%s | %s | %s" % (job.get("company") or "_unknown_", job.get("location") or "_unknown_", job.get("salary") or "_unknown_"))
    if job.get("full_description") in (0, "0", None) or "snippet_only" in str(job.get("flags") or ""):
        st.warning("Snippet only. The full advert text is not in this list.")
    with st.expander("Description"):
        st.write(job.get("description") or "_unknown_")

    source_rows = connection.execute(
        "SELECT source, job_id, job_url, apply_url, last_seen FROM mergeddb.merged_sources WHERE merged_id = ?",
        (job["merged_id"],),
    ).fetchall()
    st.write("Sources")
    if not source_rows:
        st.caption("No source rows for this job.")
    for source in source_rows:
        st.write("- %s: %s" % (source["source"], source["job_url"] or source["apply_url"] or "_unknown_"))
    if job.get("apply_url"):
        st.write("Apply link (this page does not submit anything): %s" % job["apply_url"])

    st.write("Flags: %s" % (job.get("flags") or "[]"))
    st.write("Score breakdown")
    st.code(job.get("breakdown") or "No score row for this job.")

    note = st.text_area("Note", value=job.get("my_note") or "", key="note_" + job["merged_id"])
    snapshot = {
        "title": job.get("title"),
        "company": job.get("company"),
        "location": job.get("location"),
        "apply_url": job.get("apply_url"),
        "description": job.get("description"),
    }
    actions = st.columns(4)
    labels = [("Save", "saved"), ("Interested", "interested"), ("Maybe", "maybe"), ("Ignore", "ignored")]
    for column, (label, state) in zip(actions, labels):
        with column:
            if st.button(label, key="act_%s_%s" % (state, job["merged_id"])):
                set_state(connection, job["merged_id"], state, note, snapshot)
                st.success("Set to %s." % state)
                st.rerun()
    connection.close()


def main():
    if "--selftest" in sys.argv:
        run_selftest()
    elif "--demo" in sys.argv:
        run_demo()
    else:
        _render_page()


if __name__ == "__main__":
    main()
