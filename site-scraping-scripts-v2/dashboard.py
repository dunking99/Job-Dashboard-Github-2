import streamlit as st
import sqlite3
import pandas as pd
import subprocess
import sys
import os
import json
import base64
import re
import signal
import requests
from datetime import date, datetime, timedelta

import sources

# --- Dynamic Path Configuration ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TOTALJOBS_DIR = os.path.join(BASE_DIR, "totaljobs")
REED_DIR = os.path.join(BASE_DIR, "reed")
ADZUNA_DIR = os.path.join(BASE_DIR, "adzuna")
JOOBLE_DIR = os.path.join(BASE_DIR, "jooble")
CAREERJET_DIR = os.path.join(BASE_DIR, "careerjet")
FINDWORK_DIR = os.path.join(BASE_DIR, "findwork")
SERPAPI_DIR = os.path.join(BASE_DIR, "serpapi")
PROSPECTS_DIR = os.path.join(BASE_DIR, "prospects")
DB_PATH = os.path.join(TOTALJOBS_DIR, "totaljobs_jobs.sqlite")

st.set_page_config(page_title="Job Finder Dashboard", layout="wide", page_icon="💼")

# --- Categorized Sources ---
CATEGORIES = {
    "🔵 APIs & Aggregators": [
        "Reed", "Adzuna", "Jooble", "Careerjet", "Findwork", 
        "SerpAPI", "TheirStack", "Fantastic.jobs"
    ],
    "🟡 Direct Boards (HTML)": [
        "Prospects", "Totaljobs", "CV-Library", "Monster UK", "Talent.com", 
        "Jobtensor", "Otta", "Welcome to the Jungle", "Hired", 
        "Dice", "eFinancialCareers"
    ],
    "🔴 High-Risk Platforms": [
        "Indeed", "LinkedIn Jobs", "Glassdoor", "Upwork", 
        "Fiverr", "PeoplePerHour"
    ],
    "🟣 ATS & Company Pages": [
        "Employer ATS", "Workable", "SmartRecruiters"
    ],
    "🟠 Public, Academic & Niche": [
        "Jobs.ac.uk", "Civil Service Jobs", "NHS Jobs", "Guardian Jobs", 
        "CharityJob", "myjobscotland", "Jobs Go Public", "Escape the City", "Stack Overflow", "GitHub Jobs", "Dribbble"
    ],
    "📡 Recruiters & Remote Feeds": [
        "Hays", "Robert Walters", "Michael Page", "Randstad", 
        "RemoteOK", "We Work Remotely", "Remotive", "Jobicy", "Arbeitnow", "Working Nomads"
    ]
}

ACTIVE_SOURCES = ["Civil Service Jobs", "Totaljobs", "Reed", "Adzuna", "Jooble", "Careerjet", "Findwork", "SerpAPI", "Prospects", "Employer ATS",
                  "Workable", "SmartRecruiters", "myjobscotland", "Jobs.ac.uk", "CharityJob", "Jobs Go Public", "TARGETjobs", "Bright Network", "CV-Library",
                  "eFinancialCareers", "Milkround", "UniHub", "StudentJob", "W4MP"]

# sidebar name -> key in sources.py (connectors built from the Arena recon packs, one script per site)
CONNECTOR_PAGES = {
    "Workable": "workable", "SmartRecruiters": "smartrecruiters", "myjobscotland": "myjobscotland",
    "Jobs.ac.uk": "jobsac", "CharityJob": "charityjob", "Jobs Go Public": "jobsgopublic",
    "TARGETjobs": "targetjobs", "Bright Network": "brightnetwork", "CV-Library": "cvlibrary",
    "eFinancialCareers": "efinancialcareers", "Milkround": "milkround", "UniHub": "unihub",
    "StudentJob": "studentjob", "W4MP": "w4mp",
}

@st.cache_data(ttl=86400, show_spinner=False)
def get_logo_b64(logo_id):
    try:
        res = requests.get(f"https://resources.reed.co.uk/profileimages/logos/thumbs/Logo_{logo_id}.png?w=384&q=75", timeout=5)
        if res.status_code == 200:
            return base64.b64encode(res.content).decode("ascii")
    except requests.RequestException:
        pass
    return None

# --- API usage counters (read live from the api_calls table every time the page draws) ---
USAGE_RULES = {
    "reed": {"limit": 1000, "period": "day", "unit": "calls", "note": ""},
    "adzuna": {"limit": None, "period": "day", "unit": "calls", "note": "Adzuna publishes no limit"},
    "jooble": {"limit": 500, "period": "lifetime", "unit": "calls", "note": "free key: 500 requests, ever"},
    "careerjet": {"limit": None, "period": "day", "unit": "calls", "note": "Careerjet publishes no limit"},
    "findwork": {"limit": None, "period": "day", "unit": "calls", "note": "limit is 60 requests per minute"},
    "serpapi": {"limit": 250, "period": "month", "unit": "searches", "note": "free plan; repeats within an hour are cached and free"},
    "prospects": {"limit": None, "period": "day", "unit": "runs", "note": "Public browse tree; no key required"},
}
PERIOD_LABEL = {"day": "today", "month": "this month", "lifetime": "in total"}


OWN_DB_SOURCES = ("reed", "adzuna", "jooble")


def api_used(source, period):
    path = sources.db_path(source) if source in OWN_DB_SOURCES else DB_PATH
    if not os.path.exists(path):
        return 0
    conn = sqlite3.connect(path)
    try:
        if period == "day":
            sql, args = "SELECT COALESCE(SUM(calls), 0) FROM api_calls WHERE source = ? AND day = date('now', 'localtime')", (source,)
        elif period == "month":
            sql, args = "SELECT COALESCE(SUM(calls), 0) FROM api_calls WHERE source = ? AND substr(day, 1, 7) = strftime('%Y-%m', 'now', 'localtime')", (source,)
        else:
            sql, args = "SELECT COALESCE(SUM(calls), 0) FROM api_calls WHERE source = ?", (source,)
        return conn.execute(sql, args).fetchone()[0]
    except sqlite3.OperationalError:   # api_calls does not exist until a connector has run
        return 0
    finally:
        conn.close()


def render_api_usage(source):
    rule = USAGE_RULES[source]
    used = api_used(source, rule["period"])
    when = PERIOD_LABEL[rule["period"]]
    if rule["limit"]:
        st.progress(min(used / rule["limit"], 1.0), text=f"API usage: {used} / {rule['limit']} {rule['unit']} {when}")
    else:
        st.progress(0.0, text=f"API usage: {used} {rule['unit']} {when} (no known limit)")
    if rule["note"]:
        st.caption(rule["note"])
    with st.expander("All API usage"):
        for name, r in USAGE_RULES.items():
            n = api_used(name, r["period"])
            limit = f"/ {r['limit']}" if r["limit"] else "(no known limit)"
            st.write(f"**{name.title()}**: {n} {limit} {r['unit']} {PERIOD_LABEL[r['period']]}")


def run_script(script_dir, script_name, search_term):
    script_path = os.path.join(script_dir, script_name)
    if not os.path.exists(script_path):
        st.error(f"Script not found: {script_path}")
        return
    
    with st.spinner(f"Scraping '{search_term}'... Check your terminal/taskbar for progress."):
        try:
            cmd = [sys.executable, script_name]
            if search_term and search_term.strip():
                cmd.append(search_term.strip())
            result = subprocess.run(
                cmd, 
                cwd=script_dir, 
                capture_output=True, 
                text=True, 
                check=True
            )
            st.success(f"Successfully finished scraping '{search_term}'!")
            st.code(result.stdout) 
            st.cache_data.clear()
        except subprocess.CalledProcessError as e:
            st.error(f"Error running {script_name}")
            st.code(e.stderr)

@st.cache_data(ttl=60)
def load_data(source_filter):
    if not os.path.exists(DB_PATH):
        return pd.DataFrame()
    conn = sqlite3.connect(DB_PATH)
    query = """
        SELECT title AS "Title", company AS "Company", location AS "Location", 
                salary AS "Salary", posted_date AS "Posted", closing_date AS "Closing",
                description AS "Snippet", job_url AS "Link"
        FROM jobs 
        WHERE source = ?
        ORDER BY rowid DESC
    """
    try:
        df = pd.read_sql_query(query, conn, params=(source_filter.lower(),))
    except Exception:
        df = pd.DataFrame()
    conn.close()
    return df

# --- Built-source helpers (registry in sources.py) ---
PROSPECTS_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json",
}


@st.cache_data(ttl=3600, show_spinner="Loading Prospects filters…")
def load_prospects_facets():
    empty = {"sector": [], "region": [], "type": [], "salary": [], "sector_groups": []}
    try:
        sectors = requests.get(
            "https://www.prospects.ac.uk/api/job_sectors_with_facet_count",
            headers=PROSPECTS_HEADERS, timeout=20,
        ).json().get("sectors", [])
        taxonomy = requests.get(
            "https://www.prospects.ac.uk/api/taxonomy/categories"
            "?subject_categories=ADVERT_TOP,REGION,SALARY_ANNUAL_SELECTION&subject_categories_groups=CAREERS",
            headers=PROSPECTS_HEADERS, timeout=20,
        ).json()
    except (requests.RequestException, ValueError):
        return empty
    return {
        "sector": [(str(item["tnr"]), item["text"]) for item in sectors],
        "sector_groups": [
            (group["title"], [(str(term["tnr"]), term["text"]) for term in group["terms"]])
            for group in (taxonomy.get("CAREERS") or {}).get("groups", [])
        ],
        "region": [(str(item["tnr"]), item["text"]) for item in taxonomy.get("REGION", [])],
        "type": [(str(item["tnr"]), item["text"]) for item in taxonomy.get("ADVERT_TOP", [])],
        "salary": [(str(item["tnr"]), item["text"]) for item in taxonomy.get("SALARY_ANNUAL_SELECTION", [])],
    }


def _log_tail(path, lines=80):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            return "".join(f.readlines()[-lines:])
    except OSError:
        return ""


def _pid_alive(pid):
    if os.name == "nt":
        # os.kill(pid, 0) on Windows sends CTRL_C_EVENT and kills Streamlit itself
        import ctypes
        k32 = ctypes.windll.kernel32
        handle = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        k32.GetExitCodeProcess(handle, ctypes.byref(code))
        k32.CloseHandle(handle)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def start_source_run(key, args, script=None):
    source = sources.SOURCES[key]
    log_path = os.path.join(source["dir"], "last_run.log")
    with open(log_path, "w") as log_file:
        process = subprocess.Popen(
            [sys.executable, "-u", script or source["script"], *args],  # -u: unbuffered, so the log updates live
            cwd=source["dir"],
            env={**os.environ, "PYTHONIOENCODING": "utf-8"},
            stdin=subprocess.DEVNULL,  # no keyboard: a script that asks questions must fall back to its defaults, not hang
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
    st.session_state[f"{key}_pid"] = process.pid
    st.session_state[f"{key}_log"] = log_path
    st.session_state[f"{key}_args"] = " ".join(args)
    st.session_state[f"{key}_started"] = datetime.now().strftime("%H:%M:%S")


@st.fragment(run_every=2)
def render_source_run(key):
    pid = st.session_state.get(f"{key}_pid")
    if not pid:
        return
    log_path = st.session_state.get(f"{key}_log")
    alive = _pid_alive(pid)
    started = st.session_state.get(f"{key}_started", "")
    heading = f"⏳ Running since {started}" if alive else "✅ Finished"
    st.caption(f"{heading} — arguments: `{st.session_state.get(f'{key}_args', '')}`")
    tail = _log_tail(log_path)
    done = re.findall(r"\[(\d+)/(\d+)\]", tail)
    if done:
        n, total = map(int, done[-1])
        st.progress(n / total, text=f"{n} of {total} done")
    st.code(tail or "(waiting for output…)", language="text")
    if alive:
        if st.button("⏹ Stop", key=f"stop_{key}"):
            try:
                os.kill(pid, signal.SIGTERM)
                st.warning("Stop requested.")
            except OSError:
                pass
    else:
        st.session_state.pop(f"{key}_pid", None)


def load_source_jobs(key):
    path = sources.db_path(key)
    if not os.path.exists(path):
        return pd.DataFrame()
    conn = sqlite3.connect(path)
    try:
        df = pd.read_sql_query(
            "SELECT job_id, title AS Title, company AS Company, location AS Location, salary AS Salary, "
            "posted_date AS Posted, closing_date AS Closing, description AS Snippet, job_url AS Link "
            "FROM jobs WHERE source = ? ORDER BY rowid ASC",  # scrape order = site order
            conn, params=(key,),
        )
    except Exception:
        df = pd.DataFrame()
    finally:
        conn.close()
    return df


SMALL_WORDS = {"and", "or", "of", "the", "in", "for", "to", "a"}


def titlecase(text):
    """'graduate scheme' -> 'Graduate Scheme'; keeps 'and' etc. lower and 'PR'/'FMCG' as they are."""
    words = []
    for index, word in enumerate(str(text).split(" ")):
        if any(ch.isupper() for ch in word) or (index and word.lower() in SMALL_WORDS):
            words.append(word)
        else:
            words.append(word[:1].upper() + word[1:])
    return " ".join(words)


def sector_picker(key, groups, label="Sector"):
    """Compact grouped checkbox panel that opens inline, directly below its button.

    Returns the chosen sector ids (as strings).
    """
    all_ids = [tnr for _, terms in groups for tnr, _ in terms]
    chosen = [tnr for tnr in all_ids if st.session_state.get(f"{key}_{tnr}")]
    is_open = st.session_state.get(f"{key}_open", False)
    summary = f"{len(chosen)} selected" if chosen else "All sectors"
    if st.button(f"{label}: {summary}  {'▴' if is_open else '▾'}", key=f"{key}_toggle", use_container_width=True):
        st.session_state[f"{key}_open"] = not is_open
        st.rerun()
    if is_open:
        with st.container(key=f"{key}_panel", border=True):
            st.markdown(
                f"<style>.st-key-{key}_panel [data-testid='stVerticalBlock']{{gap:0.1rem}}"
                f".st-key-{key}_panel label p{{font-size:0.85rem}}"
                f".st-key-{key}_panel [data-testid='stCheckbox']{{min-height:1.4rem}}</style>",
                unsafe_allow_html=True,
            )
            half, running, split = sum(len(t) for _, t in groups) / 2, 0, len(groups)
            for index, (_, terms) in enumerate(groups):
                running += len(terms)
                if running >= half:
                    split = index + 1
                    break
            for column, column_groups in zip(st.columns(2), (groups[:split], groups[split:])):
                with column:
                    for title, terms in column_groups:
                        st.markdown(f"<div style='font-weight:600;margin-top:0.4rem'>{title}</div>", unsafe_allow_html=True)
                        for tnr, text in terms:
                            _, box = st.columns([0.05, 0.95])
                            box.checkbox(titlecase(text), key=f"{key}_{tnr}")
            if chosen and st.button("Clear selection", key=f"{key}_clear"):
                for tnr in all_ids:
                    st.session_state[f"{key}_{tnr}"] = False
                st.rerun()
    return [tnr for tnr in all_ids if st.session_state.get(f"{key}_{tnr}")]


def load_job_order(key):
    path = sources.db_path(key)
    if not os.path.exists(path):
        return pd.DataFrame()
    conn = sqlite3.connect(path)
    try:
        return pd.read_sql_query("SELECT job_id, pos FROM job_order", conn)
    except Exception:
        return pd.DataFrame()
    finally:
        conn.close()


def load_job_tags(key):
    path = sources.db_path(key)
    if not os.path.exists(path):
        return pd.DataFrame()
    conn = sqlite3.connect(path)
    try:
        return pd.read_sql_query("SELECT job_id, facet, tnr, value FROM job_tags", conn)
    except Exception:
        return pd.DataFrame()
    finally:
        conn.close()


def render_totaljobs_page():
    source = sources.SOURCES["totaljobs"]
    st.title(f"{source['icon']} Totaljobs Dashboard")
    st.caption("Runs in a visible Chrome window. If Totaljobs shows a verification page, complete it by hand in that window.")

    col_kw, col_loc = st.columns(2)
    keyword = col_kw.text_input("Keyword", value="graduate", key="tj_keyword")
    location = col_loc.text_input("Location (optional)", placeholder="e.g. london", key="tj_location")
    mode = st.radio("What should be scraped?", ["Pages", "First N jobs", "Everything"], horizontal=True, key="tj_mode")
    args = ["--keyword", keyword.strip() or "graduate"]
    if location.strip():
        args += ["--location", location.strip()]
    if mode == "Pages":
        col_from, col_count = st.columns(2)
        first = col_from.number_input("Start at page", min_value=1, value=1, step=1, key="tj_first")
        count = col_count.number_input("Number of pages (about 25 jobs each)", min_value=1, value=1, step=1, key="tj_count")
        args += ["--start-page", str(int(first)), "--pages", str(int(count))]
    elif mode == "First N jobs":
        n = st.number_input("How many jobs?", min_value=1, value=25, step=25, key="tj_n")
        args += ["--all", "--max-jobs", str(int(n))]
    else:
        args += ["--all"]
    if st.checkbox("Open every job page for full description and dates (slower)", value=False, key="tj_details"):
        args.append("--details")
    if st.checkbox("Re-fetch jobs already saved", value=False, key="tj_force"):
        args.append("--force")
    args += ["--wait-human", "180"]

    col_run, col_refresh, col_clear = st.columns([1, 1, 1])
    if col_run.button(f"{source['icon']} Run scraper", type="primary", use_container_width=True, key="tj_run"):
        pid = st.session_state.get("totaljobs_pid")
        if pid and _pid_alive(pid):
            st.warning("A Totaljobs run is already in progress.")
        else:
            start_source_run("totaljobs", args)
            st.rerun()
    if col_refresh.button("🔄 Refresh data", use_container_width=True, key="tj_refresh"):
        st.cache_data.clear()
        st.rerun()
    confirm = col_clear.checkbox("Confirm", key="tj_confirm_clear", label_visibility="collapsed",
                                 help="Tick, then press Clear all")
    if col_clear.button("🗑 Clear all Totaljobs jobs", use_container_width=True, disabled=not confirm, key="tj_clear"):
        path = sources.db_path("totaljobs")
        if os.path.exists(path):
            conn = sqlite3.connect(path)
            conn.execute("DELETE FROM jobs WHERE source = ?", ("totaljobs",))
            conn.commit()
            conn.close()
        if os.path.exists(sources.csv_path("totaljobs")):
            os.remove(sources.csv_path("totaljobs"))
        st.rerun()

    render_source_run("totaljobs")
    st.markdown("---")
    df = load_source_jobs("totaljobs")
    if df.empty:
        st.info("No Totaljobs jobs stored yet. Choose options above and run the scraper.")
        return
    st.metric("Jobs stored", len(df))
    search = st.text_input("Filter the table by title or company", "", key="tj_search")
    if search.strip():
        mask = df["Title"].fillna("").str.contains(search, case=False) | df["Company"].fillna("").str.contains(search, case=False)
        df = df[mask]
    st.subheader(f"Totaljobs jobs ({len(df)} shown)")
    st.dataframe(df.drop(columns="job_id"), use_container_width=True, hide_index=True,
                 column_config={"Link": st.column_config.LinkColumn("Apply / View Job", display_text="Open Link")})
    csv_file = sources.csv_path("totaljobs")
    if os.path.exists(csv_file):
        st.download_button("📥 Download Totaljobs CSV", open(csv_file, "rb").read(), file_name="totaljobs_jobs.csv", mime="text/csv")


SECTOR_RE = {
    "Finance": r"financ|invest|bank|trading|trader|quant|risk|audit|tax|account|treasury|credit|equity|asset manage|portfolio|fund|econom|actuar|insurance|wealth|compliance|aml|fx\b",
    "Policy / politics": r"policy|politic|government|public affairs|public sector|regulat|parliament|campaign|research analyst|think tank|advocacy|communications",
    "Consulting / strategy": r"consult|strateg|advisory|transformation",
}
ENTRY_RE = r"graduate|intern|placement|trainee|entry|early career|junior|apprentice|analyst programme|scheme"


def render_ats_page():
    source = sources.SOURCES["ats"]
    path = sources.db_path("ats")
    companies_file = os.path.join(source["dir"], "companies.csv")
    st.title(f"{source['icon']} Employer ATS Dashboard")
    st.caption("Reads UK jobs straight from employers' own job systems (Greenhouse, Lever, Ashby, Workable, "
               "SmartRecruiters, Workday). Add employers below; a Workday slug is tenant/wdN/site.")

    with st.expander("Employers to read", expanded=False):
        edited = st.data_editor(pd.read_csv(companies_file, dtype=str).fillna(""), num_rows="dynamic",
                                use_container_width=True, hide_index=True, key="ats_companies")
        if st.button("💾 Save employer list", key="ats_save"):
            edited[edited["company"].str.strip() != ""].to_csv(companies_file, index=False, encoding="utf-8")
            st.success("Saved.")

    names = [n for n in edited["company"] if n.strip()]
    picked = st.multiselect("Employers to run (empty = all)", names, key="ats_pick")
    args = [x for n in picked for x in ("--company", n)]
    if st.checkbox("Re-fetch jobs already saved", key="ats_force"):
        args.append("--force")

    col_run, col_check, col_clear = st.columns(3)
    for col, label, extra, key in ((col_run, f"{source['icon']} Run", [], "ats_run"),
                                   (col_check, "🔍 Check totals only", ["--check"], "ats_check")):
        if col.button(label, type="primary" if extra == [] else "secondary", use_container_width=True, key=key):
            pid = st.session_state.get("ats_pid")
            if pid and _pid_alive(pid):
                st.warning("An ATS run is already in progress.")
            else:
                start_source_run("ats", args + extra)
                st.rerun()
    confirm = col_clear.checkbox("Confirm", key="ats_confirm_clear", label_visibility="collapsed",
                                 help="Tick, then press Clear all")
    if col_clear.button("🗑 Clear all ATS jobs", use_container_width=True, disabled=not confirm, key="ats_clear"):
        if os.path.exists(path):
            conn = sqlite3.connect(path)
            conn.execute("DELETE FROM jobs WHERE source = 'ats'")
            conn.execute("DELETE FROM employer_runs")
            conn.commit()
            conn.close()
        if os.path.exists(sources.csv_path("ats")):
            os.remove(sources.csv_path("ats"))
        st.rerun()

    with st.expander("Bulk scan: test thousands of employer slugs from companies.db"):
        slug_counts = {}
        if os.path.exists(path):
            conn = sqlite3.connect(path)
            try:
                slug_counts = dict(conn.execute("SELECT status, COUNT(*) FROM slug_status GROUP BY status").fetchall())
            except sqlite3.Error:
                pass
            conn.close()
        st.caption("Slugs tested so far: " + (", ".join(f"{k} {v}" for k, v in slug_counts.items()) or "none")
                   + ". Already-tested slugs are skipped, so you can stop and continue later.")
        b1, b2 = st.columns(2)
        limit = b1.number_input("Test at most N slugs (0 = all untested)", min_value=0, value=500, step=500, key="ats_bulk_n")
        platform = b2.selectbox("Platform", ["all", "greenhouse", "lever", "ashby"], key="ats_bulk_p")
        bulk_args = (["--limit", str(int(limit))] if limit else []) + (["--platform", platform] if platform != "all" else [])
        if st.button("🛰 Start bulk scan", key="ats_bulk_run"):
            pid = st.session_state.get("ats_pid")
            if pid and _pid_alive(pid):
                st.warning("An ATS run is already in progress.")
            else:
                start_source_run("ats", bulk_args, script="bulk.py")
                st.rerun()
        st.caption("Workday employers (banks, consultancies, big firms) have no public list. This finds their sites in the "
                   "apply links other sources have already stored (run TARGETjobs, Totaljobs or Reed first to find more), "
                   "tests each one and keeps the UK jobs.")
        if st.button("🏦 Harvest Workday employers", key="ats_harvest_run"):
            pid = st.session_state.get("ats_pid")
            if pid and _pid_alive(pid):
                st.warning("An ATS run is already in progress.")
            else:
                start_source_run("ats", [], script="harvest.py")
                st.rerun()

    render_source_run("ats")
    st.markdown("---")
    if os.path.exists(path):
        conn = sqlite3.connect(path)
        try:
            runs = pd.read_sql_query("SELECT company AS Employer, platform AS Platform, feed_total AS 'Feed total', "
                                     "uk_total AS 'UK jobs', stored AS Stored, last_run AS 'Last run', status AS Status "
                                     "FROM employer_runs", conn)
        except Exception:
            runs = pd.DataFrame()
        conn.close()
        if not runs.empty:
            with st.expander(f"Employers ({len(runs)})"):
                st.dataframe(runs, use_container_width=True, hide_index=True)

    df = load_source_jobs("ats")
    if df.empty:
        st.info("No ATS jobs stored yet. Press Run.")
        return
    c1, c2, c3 = st.columns([2, 2, 1])
    company = c1.multiselect("Company", sorted(df["Company"].unique()), key="ats_f_company")
    text = c2.text_input("Title contains", key="ats_f_text")
    entry = c3.checkbox("Graduate / entry only", key="ats_f_entry")
    sectors = st.multiselect("Sector (matches title)", list(SECTOR_RE), key="ats_f_sector")
    if company:
        df = df[df["Company"].isin(company)]
    if text.strip():
        df = df[df["Title"].str.contains(text, case=False, regex=False)]
    if sectors:
        df = df[df["Title"].str.contains("|".join(SECTOR_RE[x] for x in sectors), case=False, regex=True)]
    if entry:
        df = df[df["Title"].str.contains(ENTRY_RE, case=False, regex=True)]
    st.subheader(f"ATS jobs ({len(df)} shown)")
    st.dataframe(df.drop(columns=["job_id", "Snippet"]), use_container_width=True, hide_index=True,
                 column_config={"Link": st.column_config.LinkColumn("Apply / View Job", display_text="Open Link")})
    csv_file = sources.csv_path("ats")
    if os.path.exists(csv_file):
        st.download_button("📥 Download ATS CSV", open(csv_file, "rb").read(), file_name="ats_jobs.csv", mime="text/csv")


ADZUNA_CATEGORIES = [
    "graduate-jobs", "accounting-finance-jobs", "consultancy-jobs", "legal-jobs", "it-jobs", "engineering-jobs",
    "hr-jobs", "pr-advertising-marketing-jobs", "admin-jobs", "scientific-qa-jobs", "charity-voluntary-jobs",
    "property-jobs", "energy-oil-gas-jobs", "manufacturing-jobs", "creative-design-jobs", "sales-jobs",
    "customer-services-jobs", "healthcare-nursing-jobs", "teaching-jobs", "social-work-jobs", "retail-jobs",
    "hospitality-catering-jobs", "logistics-warehouse-jobs", "trade-construction-jobs", "travel-jobs",
    "maintenance-jobs", "part-time-jobs", "domestic-help-cleaning-jobs", "other-general-jobs", "unknown",
]


def render_api_page(key):
    """Shared page for the API sources rebuilt to the same standard: Reed, Adzuna, Jooble."""
    source = sources.SOURCES[key]
    p = f"{key}_"
    st.title(f"{source['icon']} {source['label']} Dashboard")
    render_api_usage(key)
    args = []

    if key == "reed":
        c1, c2, c3 = st.columns(3)
        keywords = c1.text_input("Keywords (blank = all jobs)", key=p + "kw")
        location = c2.text_input("Location (optional)", key=p + "loc")
        pages = c3.number_input("Search pages (100 jobs each, 0 = all)", min_value=0, value=0, step=1, key=p + "pages")
        o1, o2 = st.columns(2)
        graduate = o1.checkbox("Graduate-flagged jobs only", value=True, key=p + "grad")
        direct = o2.checkbox("Direct employers only (no agencies)", key=p + "direct")
        if keywords.strip():
            args += ["--keywords", keywords.strip()]
        if location.strip():
            args += ["--location", location.strip()]
        args += ["--pages", str(int(pages))] + (["--graduate"] if graduate else []) + (["--direct"] if direct else [])
        n_details = st.number_input("Also fetch full descriptions and employer apply links for this many jobs (1 API call each)",
                                    min_value=0, value=0, step=50, key=p + "details")
        if n_details:
            args += ["--details", str(int(n_details))]
        fill = st.number_input("...or skip the search and only fetch descriptions for this many stored jobs",
                               min_value=0, value=0, step=50, key=p + "fill")
        if fill:
            args = ["--details-only", str(int(fill))]
    elif key == "adzuna":
        c1, c2 = st.columns(2)
        keywords = c1.text_input("Keywords (blank = all jobs)", key=p + "kw")
        where = c2.text_input("Location (optional)", key=p + "loc")
        cats = st.multiselect("Categories (blank = all)", ADZUNA_CATEGORIES, default=["graduate-jobs"], key=p + "cats")
        d1, d2 = st.columns(2)
        days = d1.number_input("Only jobs posted in the last N days (0 = any)", min_value=0, value=0, step=1, key=p + "days")
        pages = d2.number_input("Pages per category (50 jobs each, 0 = all; Adzuna stops at ~5,000 per search)",
                                min_value=0, value=0, step=1, key=p + "pages")
        if keywords.strip():
            args += ["--keywords", keywords.strip()]
        if where.strip():
            args += ["--where", where.strip()]
        for c in cats:
            args += ["--category", c]
        if days:
            args += ["--max-days-old", str(int(days))]
        args += ["--pages", str(int(pages))]
    else:  # jooble
        left = max(0, 450 - api_used("jooble", "lifetime"))
        c1, c2, c3 = st.columns(3)
        keywords = c1.text_input("Keywords (required)", value="graduate", key=p + "kw")
        where = c2.text_input("Location", value="United Kingdom", key=p + "loc")
        pages = c3.number_input(f"Requests to spend (100 jobs each; {left} left, never refilled)", min_value=1,
                                max_value=max(left, 1), value=min(3, max(left, 1)), step=1, key=p + "pages")
        args = [keywords.strip() or "graduate", "--where", where.strip() or "United Kingdom", "--pages", str(int(pages))]

    r1, r2, r3 = st.columns(3)
    if r1.button(f"{source['icon']} Run", type="primary", use_container_width=True, key=p + "run"):
        pid = st.session_state.get(f"{key}_pid")
        if pid and _pid_alive(pid):
            st.warning(f"A {source['label']} run is already in progress.")
        else:
            start_source_run(key, args)
            st.rerun()
    if r2.button("🔄 Refresh data", use_container_width=True, key=p + "refresh"):
        st.cache_data.clear()
        st.rerun()
    confirm = r3.checkbox("Confirm", key=p + "confirm", label_visibility="collapsed", help="Tick, then press Clear all")
    if r3.button("🗑 Clear all jobs", use_container_width=True, disabled=not confirm, key=p + "clear"):
        path = sources.db_path(key)
        if os.path.exists(path):
            conn = sqlite3.connect(path)  # the API call counter is kept: quota history must survive
            conn.execute("DELETE FROM jobs WHERE source = ?", (key,))
            conn.commit()
            conn.close()
        if os.path.exists(sources.csv_path(key)):
            os.remove(sources.csv_path(key))
        st.rerun()

    render_source_run(key)
    st.markdown("---")
    df = load_source_jobs(key)
    if df.empty:
        st.info(f"No {source['label']} jobs stored yet. Press Run.")
        return
    st.metric("Jobs stored", len(df))
    f1, f2, f3 = st.columns([2, 2, 1])
    text = f1.text_input("Title or company contains", key=p + "f_text")
    sectors = f2.multiselect("Sector (matches title)", list(SECTOR_RE), key=p + "f_sector")
    entry = f3.checkbox("Graduate / entry only", key=p + "f_entry")
    if text.strip():
        df = df[df["Title"].str.contains(text, case=False, regex=False) | df["Company"].str.contains(text, case=False, regex=False)]
    if sectors:
        df = df[df["Title"].str.contains("|".join(SECTOR_RE[x] for x in sectors), case=False, regex=True)]
    if entry:
        df = df[df["Title"].str.contains(ENTRY_RE, case=False, regex=True)]
    st.subheader(f"{source['label']} jobs ({len(df)} shown)")
    st.dataframe(df.drop(columns=["job_id", "Snippet"]), use_container_width=True, hide_index=True,
                 column_config={"Link": st.column_config.LinkColumn("Apply / View Job", display_text="Open Link")})
    csv_file = sources.csv_path(key)
    if os.path.exists(csv_file):
        st.download_button(f"📥 Download {source['label']} CSV", open(csv_file, "rb").read(),
                           file_name=os.path.basename(csv_file), mime="text/csv", key=p + "dl")


def render_prospects_page():
    source = sources.SOURCES["prospects"]
    st.title(f"{source['icon']} Prospects Dashboard")

    facets = load_prospects_facets()
    if not facets["sector"]:
        st.warning("Could not load the Prospects filter lists. You can still scrape everything.")

    mode = st.radio(
        "What should be scraped?",
        ["Everything", "First N jobs", "A range of jobs", "One page", "Only jobs matching filters"],
        horizontal=True,
    )

    args = []
    if mode == "First N jobs":
        count = st.number_input("How many jobs, from the top of the list?", min_value=1, value=20, step=10)
        args += ["--limit", str(int(count))]
    elif mode == "A range of jobs":
        col_from, col_to = st.columns(2)
        first = col_from.number_input("From job number", min_value=1, value=1, step=10)
        last = col_to.number_input("To job number", min_value=1, value=20, step=10)
        if last < first:
            st.error("The end of the range must be at or after the start.")
            last = first
        args += ["--start", str(int(first)), "--limit", str(int(last - first + 1))]
    elif mode == "One page":
        col_page, col_size = st.columns(2)
        page_number = col_page.number_input("Page number (starts at 1)", min_value=1, value=1, step=1)
        page_size = col_size.number_input("Jobs per page", min_value=3, value=20, step=10)
        args += ["--page", str(int(page_number - 1)), "--page-size", str(int(page_size))]

    keyword = st.text_input("Keyword (optional)", placeholder="e.g. finance")

    with st.expander("Only jobs matching these filters", expanded=(mode == "Only jobs matching filters")):
        labels = {key: dict(facets[key]) for key in facets}
        sectors = sector_picker("scrape_sector", facets["sector_groups"])
        col_region, col_type, col_salary = st.columns(3)
        regions = col_region.multiselect(
            "Region", [tnr for tnr, _ in facets["region"]],
            format_func=lambda tnr: labels["region"].get(tnr, tnr),
        )
        types = col_type.multiselect(
            "Type of work", [tnr for tnr, _ in facets["type"]],
            format_func=lambda tnr: titlecase(labels["type"].get(tnr, tnr)),
        )
        salaries = col_salary.multiselect(
            "Salary band", [tnr for tnr, _ in facets["salary"]],
            format_func=lambda tnr: labels["salary"].get(tnr, tnr),
        )

    for tnr in sectors:
        args += ["--sector", tnr]
    for tnr in regions:
        args += ["--region", tnr]
    for tnr in types:
        args += ["--type", tnr]
    for tnr in salaries:
        args += ["--salary", tnr]
    if keyword.strip():
        args += ["--keyword", keyword.strip()]
    if mode in ("Everything", "Only jobs matching filters"):
        args = ["--all"] + args
    if st.checkbox("Re-fetch jobs already saved (refresh descriptions and dates)", value=False):
        args.append("--force")

    col_run, col_refresh, col_clear = st.columns([1, 1, 1])
    if col_run.button(f"{source['icon']} Run scraper", type="primary", use_container_width=True):
        running = st.session_state.get("prospects_pid") and _pid_alive(st.session_state["prospects_pid"])
        if mode == "Only jobs matching filters" and not (sectors or regions or types or salaries or keyword.strip()):
            st.warning("Choose at least one filter, or pick a different mode.")
        elif running:
            st.warning("A Prospects run is already in progress.")
        else:
            start_source_run("prospects", args)
            st.rerun()
    if col_refresh.button("🔄 Refresh data", use_container_width=True):
        st.cache_data.clear()
        st.rerun()

    confirm_clear = col_clear.checkbox("Confirm", key="prospects_confirm_clear", label_visibility="collapsed",
                                       help="Tick, then press Clear all")
    if col_clear.button("🗑 Clear all Prospects jobs", use_container_width=True, disabled=not confirm_clear):
        conn = sqlite3.connect(sources.db_path("prospects"))
        conn.execute("DELETE FROM jobs WHERE source = ?", ("prospects",))
        conn.execute("DROP TABLE IF EXISTS job_tags")
        conn.commit()
        conn.close()
        csv_file = sources.csv_path("prospects")
        if os.path.exists(csv_file):
            os.remove(csv_file)
        st.cache_data.clear()
        st.rerun()

    render_source_run("prospects")

    log_path = os.path.join(source["dir"], "last_run.log")
    if "prospects_pid" not in st.session_state and os.path.exists(log_path):
        with st.expander("Last run log"):
            st.code(_log_tail(log_path), language="text")

    st.markdown("---")
    df = load_source_jobs("prospects")
    if df.empty:
        st.info("No Prospects jobs stored yet. Choose options above and run the scraper.")
        return

    tags = load_job_tags("prospects")
    if tags.empty:
        st.info("Sector/region/type/salary tags are not loaded yet.")
        if st.button("🏷 Tag stored jobs now (about 40 quick requests)"):
            start_source_run("prospects", ["--tag-only"])
            st.rerun()
    else:
        names = {"sector": "Sector", "region": "Region", "type": "Type of work", "salary": "Salary band"}
        columns = [None, *st.columns(3)]
        for column, (facet, label) in zip(columns, names.items()):
            if facet == "sector":
                picked = sector_picker("view_sector", facets["sector_groups"], label)
                column_tag = "tnr"
            else:
                options = sorted(tags[tags["facet"] == facet]["value"].unique())
                shown_name = titlecase if facet == "type" else str
                picked = column.multiselect(label, options, key=f"view_{facet}", format_func=shown_name)
                column_tag = "value"
            if picked:  # OR within a facet, AND across facets
                ids = set(tags[(tags["facet"] == facet) & tags[column_tag].isin(picked)]["job_id"])
                df = df[df["job_id"].isin(ids)]

    # job_order is rewritten from the live site on every full run: in it = Live, shown in the site's order.
    order = load_job_order("prospects")
    live = None
    if not order.empty:
        df = df.merge(order, on="job_id", how="left").sort_values("pos", kind="stable", na_position="last")
        df.insert(0, "Status", df["pos"].notna().map({True: "Live", False: "Archived"}))
        df = df.drop(columns="pos")
        live = int((df["Status"] == "Live").sum())

    col_total, col_live, col_old, col_companies = st.columns(4)
    col_total.metric("Jobs stored", len(df))
    col_live.metric("Live on Prospects", "?" if live is None else live)
    col_old.metric("Archived (gone from site)", "?" if live is None else len(df) - live)
    col_companies.metric("Companies", df["Company"].nunique())

    if live is not None and st.checkbox("Hide archived jobs", key="prospects_hide_old"):
        df = df[df["Status"] == "Live"]

    search = st.text_input("Filter the table by title or company", "")
    shown = df
    if search.strip():
        mask = (
            df["Title"].fillna("").str.contains(search, case=False)
            | df["Company"].fillna("").str.contains(search, case=False)
        )
        shown = df[mask]

    st.subheader(f"Prospects jobs ({len(shown)} shown)")
    st.dataframe(
        shown.drop(columns="job_id"),
        use_container_width=True,
        hide_index=True,
        column_config={
            "Link": st.column_config.LinkColumn("Apply / View Job", display_text="Open Link"),
            "Snippet": st.column_config.TextColumn("Snippet", width="medium"),
        },
    )

    csv_file = sources.csv_path("prospects")
    data = open(csv_file, "rb").read() if os.path.exists(csv_file) else shown.to_csv(index=False).encode("utf-8")
    st.download_button(
        "📥 Download Prospects CSV", data, file_name="prospects_jobs.csv", mime="text/csv",
    )


def render_civilservice_page():
    source = sources.SOURCES["civilservice"]
    st.title(f"{source['icon']} Civil Service Jobs Dashboard")
    st.caption("Opens a visible Chrome window. If the site shows its Quick Check, complete it by hand there. "
               "Jobs that leave the site are removed after a full run; job pages are only read for new jobs.")

    mode = st.radio("What should be scraped?", ["Quick: new jobs only", "Full: everything + remove closed",
                                                "Listing only", "Job pages only"], horizontal=True, key="cs_mode")
    args = {"Quick: new jobs only": ["--new-only"], "Full: everything + remove closed": [],
            "Listing only": ["--no-details"], "Job pages only": ["--details-only"]}[mode]
    pages = st.number_input("Listing pages to read (0 = all, 25 jobs per page; a partial read never removes jobs)",
                            min_value=0, value=0, key="cs_pages")
    if pages:
        args = args + ["--pages", str(int(pages))]

    col_run, col_refresh = st.columns(2)
    if col_run.button(f"{source['icon']} Run scraper", type="primary", use_container_width=True):
        if st.session_state.get("civilservice_pid") and _pid_alive(st.session_state["civilservice_pid"]):
            st.warning("A Civil Service run is already in progress.")
        else:
            start_source_run("civilservice", args)
            st.rerun()
    if col_refresh.button("🔄 Refresh data", use_container_width=True, key="cs_refresh"):
        st.cache_data.clear()
        st.rerun()

    render_source_run("civilservice")
    log_path = os.path.join(source["dir"], "last_run.log")
    if "civilservice_pid" not in st.session_state and os.path.exists(log_path):
        with st.expander("Last run log"):
            st.code(_log_tail(log_path), language="text")

    st.markdown("---")
    df = load_source_jobs("civilservice")
    if df.empty:
        st.info("No Civil Service jobs stored yet. Press Run scraper.")
        return

    conn = sqlite3.connect(sources.db_path("civilservice"))
    try:
        extra = pd.read_sql_query("SELECT job_id, job_grade AS Grade, contract_type AS Contract, "
                                  "type_of_role AS Role FROM job_details", conn)
    except Exception:
        extra = pd.DataFrame(columns=["job_id", "Grade", "Contract", "Role"])
    try:
        order = pd.read_sql_query("SELECT job_id, pos FROM job_order", conn)
    except Exception:
        order = pd.DataFrame(columns=["job_id", "pos"])
    conn.close()

    df = df.merge(extra, on="job_id", how="left").merge(order, on="job_id", how="left")
    df = df.sort_values("pos", kind="stable", na_position="last").drop(columns="pos")  # site order after a full run
    df["Snippet"] = df["Snippet"].fillna("").str.slice(0, 200)

    cols = st.columns(3)
    for column, label in zip(cols, ["Grade", "Contract", "Role"]):
        picked = column.multiselect(label, sorted(df[label].dropna().unique()), key=f"cs_{label}")
        if picked:
            df = df[df[label].isin(picked)]
    hide_closed = st.checkbox("Hide jobs whose closing date has passed", value=True, key="cs_hide_closed")
    if hide_closed:
        df = df[~(df["Closing"] < date.today().isoformat())]

    m1, m2, m3 = st.columns(3)
    m1.metric("Jobs", len(df))
    m2.metric("Departments", df["Company"].nunique())
    m3.metric("Closing in next 7 days", int(df["Closing"].between(
        date.today().isoformat(), (date.today() + timedelta(days=7)).isoformat()).sum()))

    search = st.text_input("Filter the table by title or department", key="cs_search")
    shown = df
    if search.strip():
        shown = df[df["Title"].fillna("").str.contains(search, case=False)
                   | df["Company"].fillna("").str.contains(search, case=False)]

    st.subheader(f"Civil Service jobs ({len(shown)} shown)")
    st.dataframe(
        shown.drop(columns=["job_id", "Posted"]), use_container_width=True, hide_index=True,
        column_config={"Link": st.column_config.LinkColumn("Apply / View Job", display_text="Open Link")},
    )
    csv_file = sources.csv_path("civilservice")
    data = open(csv_file, "rb").read() if os.path.exists(csv_file) else shown.to_csv(index=False).encode("utf-8")
    st.download_button("📥 Download Civil Service CSV", data, file_name="civilservice_jobs.csv", mime="text/csv")


def render_connector_page(key):
    """Shared page for the six connectors built from the recon packs: Workable, SmartRecruiters, myjobscotland,
    Jobs.ac.uk, CharityJob and Jobs Go Public. Each is its own script; this page only builds the command line."""
    source = sources.SOURCES[key]
    p = f"{key}_"
    st.title(f"{source['icon']} {source['label']} Dashboard")
    st.caption(f"Status: {source['status']}")
    args = []
    notes = {
        "workable": "Reads one employer board at a time. Add employers below (one per line: `slug` or `slug,Display Name`).",
        "smartrecruiters": "Reads one employer at a time. Add case-sensitive company identifiers below (one per line).",
        "myjobscotland": "All Scottish council and public-body jobs, about 2,100. Each job needs a detail request, so a full run takes about 36 minutes.",
        "jobsac": "Runs nine policy, economics and research keyword searches. Each search is capped at 100 pages by the site.",
        "charityjob": "About 110 list pages of 15 jobs. The site's '3,000 jobs' figure is rounded, so no exact total is checked.",
        "targetjobs": "About 3,900 open jobs (3,883 on 5 Nov), fetched 1,000 per request, so a full run is 4 requests. Half are copies of jobs on other sites.",
        "brightnetwork": "About 4,000 jobs (Jobs only), 10 per list page. Open Chrome first with open_chrome.bat (Windows) or open_chrome.command (Mac) in the brightnetwork folder and leave it open: "
                         "the script connects to that window. The main button reads the list (title, employer, location, salary, deadline); "
                         "the details button below adds descriptions and exact dates, one page per job.",
        "cvlibrary": "Large UK general board. The site shows at most 10,000 results per search, so the main button reads the UK-wide list four ways (newest, relevance, salary high-low, salary low-high) and keeps the union; "
                     "a search term or towns narrow it so each search is read completely. Open Chrome first with open_chrome.bat in the cvlibrary folder and leave it open (a plain request gets blocked). "
                     "The main button reads the list; the details button below adds descriptions and exact dates, one page per job.",
        "jobsgopublic": "About 9,250 jobs. The site asks for 10 seconds between requests, so the list alone takes about 2.6 hours. It resumes where it stopped.",
        "efinancialcareers": "Finance jobs worldwide, not only the UK. 'Graduate levels' keeps the three graduate levels; 'All jobs' stores everything (about 70,000), at one request every 2 seconds.",
        "milkround": "Graduate and entry-level jobs from Milkround's results pages (search term 'permanent'). If results do not load, the site needs your own Chrome (see the project notes).",
        "unihub": "UniHub (Bath MyFuture) needs your student login, so jobs are fetched inside your own logged-in browser tab. This button only starts the local receiver that saves what that tab sends; "
                  "it keeps running until you press Stop.",
        "studentjob": "StudentJob UK roles. Pages left at 0 reads every page until the site runs out; 'Stop after this many jobs' also works.",
        "w4mp": "Jobs for staff of MPs (w4mpjobs.org), about 130 in total. The script takes no options: it reads the 'All' list in one go.",
    }
    st.info(notes[key])

    if key in ("workable", "smartrecruiters"):
        default = "starling-bank" if key == "workable" else "Wise"
        scan_file = os.path.join(source["dir"], f"{key}_employers.json")  # written by scan_employers.py (employers with UK jobs)
        scan_db = os.path.join(source["dir"], "employer_scan.sqlite")
        all_uk = "Workable's whole UK job board (all employers, about 10,300 jobs, ~8 minutes)"
        choices = ([all_uk] if key == "workable" else []) + [f"Type employers below (blank = {default})"]
        typed_label = choices[-1]
        n_emp = n_jobs = 0
        if os.path.exists(scan_file) and os.path.exists(scan_db):
            try:
                _c = sqlite3.connect(scan_db)
                n_emp, n_jobs = _c.execute("SELECT COUNT(*), COALESCE(SUM(uk_total), 0) FROM scan WHERE status = 'uk'").fetchone()
                _c.close()
            except sqlite3.Error:
                n_emp = n_jobs = 0
        if n_emp:
            choices.append(f"All UK employers from the scan ({n_emp:,} employers, about {n_jobs:,} UK jobs)")
        else:
            st.caption(f"No employer scan yet. In the site-scraping-scripts folder run `python scan_employers.py {key}` to build the list.")
        which = st.radio("Employers to scrape", choices, key=p + "which")
        if key == "workable" and which == all_uk:
            args += ["--all-uk"]
            st.caption("Reads jobs.workable.com for 'United Kingdom': 20 jobs per request, descriptions included, about 515 requests, "
                       "one every 2 seconds (about 17 minutes). If Workable says 'too many requests' it stops and the next Run carries on from that page. "
                       "The log shows the site's own total when it finishes.")
            if st.checkbox("Start again from page 1", key=p + "restart"):
                args += ["--restart"]
        elif which == typed_label:
            text = st.text_area("Employers (one per line)", key=p + "employers", height=110)
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            if lines:
                file_path = os.path.join(source["dir"], f"{key}_employers_typed.json")  # kept apart from the scan's file
                if key == "workable":
                    payload = {}
                    for ln in lines:
                        slug, _, name = ln.partition(",")
                        payload[slug.strip()] = name.strip() or slug.strip()
                else:
                    payload = lines
                with open(file_path, "w", encoding="utf-8") as f:
                    json.dump(payload, f, ensure_ascii=False)
                args += ["--companies-file", file_path]
        else:
            args += ["--companies-file", scan_file]
            hours = (n_jobs * 1.1) * 0.5 / 3600  # one detail request per job plus about one list request per 10 jobs, 0.5 s each
            st.warning(f"A full run is about {int(n_jobs * 1.1):,} requests, roughly {hours:.1f} hours. "
                       "Use 'Stop after this many jobs' to try a part first; re-running repeats the same requests.")
        if "--all-uk" not in args and st.checkbox("UK jobs only", value=True, key=p + "uk"):
            args += ["--uk-only"]
    elif key == "jobsac":
        kw = st.text_input("One keyword (blank = all nine default searches)", key=p + "kw")
        if kw.strip():
            args += ["--keyword", kw.strip()]
    elif key == "targetjobs":
        order = st.selectbox("List order (the site's Sort by menu)", ["latest", "ending", "relevant", "default"], key=p + "sort",
                             format_func={"latest": "Latest", "ending": "Ending soonest", "relevant": "Most relevant",
                                          "default": "Default (shuffled; can miss or repeat jobs on big pulls)"}.get)
        args += ["--sort", order]
    elif key == "brightnetwork":
        order = st.selectbox("List order (the site's Sort by menu)", ["recent", "relevant", "deadline"], key=p + "sort",
                             format_func={"recent": "Recently opened", "relevant": "Most relevant", "deadline": "Closing soon"}.get)
        args += ["--sort", order, "--no-details"]
    elif key == "cvlibrary":
        kw = st.text_input("Search term (blank = all jobs)", key=p + "kw")
        towns = st.text_input("Towns, comma separated (blank = all UK; 'default' = 30 big cities)", key=p + "towns")
        posted = st.selectbox("Posted within (days)", ["", "1", "2", "3", "7", "15", "30"], key=p + "posted",
                              format_func=lambda v: v or "Any time")
        orders = st.multiselect("Searches to read (the site caps each at 10,000; leave all four unless resuming)",
                                ["-posted", "-relevance", "-salary", "salary"], default=["-posted", "-relevance", "-salary", "salary"],
                                key=p + "orders", format_func={"-posted": "Newest first", "-relevance": "Most relevant",
                                                               "-salary": "Salary high-low", "salary": "Salary low-high"}.get)
        if orders and len(orders) < 4:
            args += ["--orders", ",".join(orders)]
        args += ["--all"]  # on Windows the "no keyboard" input still looks like a terminal, so say plainly: no questions
        if kw.strip():
            args += ["--keyword", kw.strip()]
        if towns.strip():
            args += ["--towns", towns.strip()]
        if posted:
            args += ["--posted", posted]
    elif key == "jobsgopublic":
        st.caption("The main button scrapes the list only (title, employer, location, salary): about 926 pages, one request each. "
                   "Job details are a separate button further down.")
        args += ["--list"]
    elif key == "efinancialcareers":
        scope = st.selectbox("Which jobs", ["graduate", "all"], key=p + "scope",
                             format_func={"graduate": "Graduate levels only", "all": "All jobs (about 70,000)"}.get)
        args += ["--scope", scope]

    if key in ("unihub", "w4mp"):  # no limit/pages options in these two scripts
        limit = pages = 0
    else:
        c1, c2 = st.columns(2)
        limit = c1.number_input("Stop after this many jobs (0 = no limit)", min_value=0, value=0, step=10, key=p + "limit")
        pages = c2.number_input("Stop after this many list pages (0 = no limit)", min_value=0, value=0, step=1, key=p + "pages")
    if limit:
        args += ["--max-jobs" if key == "studentjob" else "--limit", str(int(limit))]  # studentjob.py calls it --max-jobs
    if key == "studentjob":
        args += ["--pages", str(int(pages))] if pages else ["--all"]  # its default is 1 page, so 0 must mean all
    elif pages:
        args += ["--pages", str(int(pages))]

    r1, r2, r3 = st.columns(3)
    run_label = "📋 Scrape list only" if key == "jobsgopublic" else f"{source['icon']} Start receiver" if key == "unihub" else f"{source['icon']} Run"
    if r1.button(run_label, type="primary", use_container_width=True, key=p + "run"):
        pid = st.session_state.get(f"{key}_pid")
        if pid and _pid_alive(pid):
            st.warning(f"A {source['label']} run is already in progress.")
        else:
            start_source_run(key, args)
            st.rerun()
    if r2.button("🔄 Refresh data", use_container_width=True, key=p + "refresh"):
        st.cache_data.clear()
        st.rerun()
    confirm = r3.checkbox("Confirm", key=p + "confirm", label_visibility="collapsed", help="Tick, then press Clear all")
    if r3.button("🗑 Clear all jobs", use_container_width=True, disabled=not confirm, key=p + "clear"):
        pid = st.session_state.get(f"{key}_pid")
        if pid and _pid_alive(pid):
            st.warning("Stop the running scrape first.")
        else:
            try:
                for path in (sources.db_path(key), sources.csv_path(key)):  # whole file: it also holds the resume and closed-job tables
                    if os.path.exists(path):
                        os.remove(path)
                st.rerun()
            except OSError as exc:
                st.error(f"Could not clear: {exc}")

    if key == "jobsgopublic":  # details are one request per job (10 s each), so they need an explicit job count
        d_args = ["--details"] + (["--limit", str(int(limit))] if limit else [])
        if st.button("📄 Fetch full details for jobs already listed (set 'Stop after this many jobs' first)",
                     key=p + "details", disabled=not limit, use_container_width=True,
                     help="Detail pages cost 10 seconds each, so a job count is required."):
            pid = st.session_state.get(f"{key}_pid")
            if pid and _pid_alive(pid):
                st.warning(f"A {source['label']} run is already in progress.")
            else:
                start_source_run(key, d_args)
                st.rerun()

    if key in ("brightnetwork", "cvlibrary"):  # details are one page per job, so they are a separate button (limit optional)
        d_args = ["--details-only"] + (["--limit", str(int(limit))] if limit else [])
        if st.button("📄 Fetch descriptions and exact dates for jobs already listed (uses 'Stop after this many jobs')",
                     key=p + "details", use_container_width=True):
            pid = st.session_state.get(f"{key}_pid")
            if pid and _pid_alive(pid):
                st.warning(f"A {source['label']} run is already in progress.")
            else:
                start_source_run(key, d_args)
                st.rerun()

    render_source_run(key)
    st.markdown("---")
    df = load_source_jobs(key)
    if df.empty:
        st.info(f"No {source['label']} jobs stored yet. Press Run.")
        return
    m1, m2, m3 = st.columns(3)
    m1.metric("Jobs stored", len(df))
    m2.metric("With full description", int((df["Snippet"].fillna("_unknown_") != "_unknown_").sum()))
    m3.metric("Companies", df["Company"].nunique())
    f1, f2 = st.columns(2)
    text = f1.text_input("Title or company contains", key=p + "f_text")
    place = f2.text_input("Location contains", key=p + "f_loc")
    if text.strip():
        df = df[df["Title"].fillna("").str.contains(text, case=False, regex=False) | df["Company"].fillna("").str.contains(text, case=False, regex=False)]
    if place.strip():
        df = df[df["Location"].fillna("").str.contains(place, case=False, regex=False)]
    st.subheader(f"{source['label']} jobs ({len(df)} shown)")
    st.dataframe(df.drop(columns=["job_id", "Snippet"]), use_container_width=True, hide_index=True,
                 column_config={"Link": st.column_config.LinkColumn("Apply / View Job", display_text="Open Link")})
    csv_file = sources.csv_path(key)
    if os.path.exists(csv_file):
        st.download_button(f"📥 Download {source['label']} CSV", open(csv_file, "rb").read(),
                           file_name=os.path.basename(csv_file), mime="text/csv", key=p + "dl")


# --- TEMPORARY shortcuts to the six new connectors (delete this block when no longer needed) ---
st.sidebar.header("Shortcuts")
for _name in CONNECTOR_PAGES:
    _active = st.session_state.get("current_page") == _name
    if st.sidebar.button(f"{sources.SOURCES[CONNECTOR_PAGES[_name]]['icon']} {_name}", key=f"shortcut_{_name}",
                         use_container_width=True, type="primary" if _active else "secondary"):
        st.session_state.current_page = _name
        st.rerun()
st.sidebar.markdown("---")
# --- end of temporary shortcuts ---

# --- Sidebar Navigation ---
st.sidebar.header("Navigation")

category = st.sidebar.radio("Select Category:", list(CATEGORIES.keys()))

st.sidebar.markdown("---")
st.sidebar.subheader(f"Select {category.split(' ')[1]}")

if "current_page" not in st.session_state:
    st.session_state.current_page = CATEGORIES[list(CATEGORIES.keys())[0]][0]

for source in CATEGORIES[category]:
    is_active = (st.session_state.current_page == source)
    btn_type = "primary" if is_active else "secondary"
    
    if st.sidebar.button(source, key=f"btn_{source}", use_container_width=True, type=btn_type):
        st.session_state.current_page = source
        st.rerun()

page = st.session_state.current_page

if page in ACTIVE_SOURCES:
    st.sidebar.success("🟢 Scraper Active")
else:
    st.sidebar.warning("⚪ Planned / Not Built")

search_query = st.sidebar.text_input("Enter search term:", placeholder="e.g., graduate finance")

# --- Page Routing ---
if page == "Totaljobs":
    render_totaljobs_page()

elif page == "Prospects":
    render_prospects_page()

elif page == "Civil Service Jobs":
    render_civilservice_page()

elif page == "Employer ATS":
    render_ats_page()

elif page in CONNECTOR_PAGES:
    render_connector_page(CONNECTOR_PAGES[page])

elif page in ("Reed", "Adzuna", "Jooble"):
    render_api_page(page.lower())

elif page in ("Careerjet", "Findwork", "SerpAPI"):
    icon, src_dir, src_script = {
        "Reed": ("🌿", REED_DIR, "reed.py"),
        "Adzuna": ("🔎", ADZUNA_DIR, "adzuna.py"),
        "Jooble": ("🧭", JOOBLE_DIR, "jooble.py"),
        "Careerjet": ("🛰️", CAREERJET_DIR, "careerjet.py"),
        "Findwork": ("🧰", FINDWORK_DIR, "findwork.py"),
        "SerpAPI": ("🔍", SERPAPI_DIR, "serpapi.py"),
    }[page]
    st.title(f"{icon} {page} Dashboard (Testing Mode)")
    
    col_btn, col_space = st.columns([1, 3])
    with col_btn:
        if st.button(f"{icon} Run {page} Scraper", use_container_width=True, type="primary"):
            if search_query.strip():
                run_script(src_dir, src_script, search_query)
            elif page == "Prospects":
                run_script(src_dir, src_script, "")
            else:
                st.warning("Please enter a search term in the sidebar first.")

    if page.lower() in USAGE_RULES:
        render_api_usage(page.lower())

    if not os.path.exists(DB_PATH):
        st.error("Database not found! Has the scraper been run?")
        st.stop()
        
    conn = sqlite3.connect(DB_PATH)
    df = pd.read_sql_query("SELECT * FROM jobs WHERE source = ? ORDER BY rowid DESC", conn, params=(page.lower(),))
    conn.close()

    if df.empty:
        st.info(f"No {page} jobs found in the database. Run the scraper to test it.")
    else:
        st.subheader("Data Quality Checks")
        total = len(df)
        missing_salary = len(df[df['salary'] == ''])
        missing_desc = len(df[df['description'] == ''])
        missing_url = len(df[df['job_url'] == ''])
        
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Total Jobs", total)
        m2.metric("Missing Salary", missing_salary, delta=f"{(missing_salary/total)*100:.0f}%", delta_color="inverse")
        m3.metric("Missing Description", missing_desc, delta=f"{(missing_desc/total)*100:.0f}%", delta_color="inverse")
        m4.metric("Missing URL", missing_url, delta=f"{(missing_url/total)*100:.0f}%", delta_color="inverse")

        st.markdown("---")
        
        tab1, tab2, tab3 = st.tabs(["📊 Table View", "🔍 Inspect Single Job", "🗄️ Raw Database Row"])

        with tab1:
            st.markdown("### Scraped Jobs Feed")
            
            show_table = st.toggle("Show as raw data table", value=False)
            
            if show_table:
                st.dataframe(
                    df[['title', 'company', 'location', 'salary', 'posted_date', 'job_url']],
                    use_container_width=True,
                    hide_index=True,
                )
            else:
                st.markdown("""
                <style>
                .job-card {
                    border: 1px solid #3e414a;
                    border-radius: 8px;
                    padding: 16px;
                    margin-bottom: 12px;
                    background-color: rgba(255, 255, 255, 0.03);
                    transition: border-color 0.2s ease;
                    display: flex;
                    gap: 16px;
                    align-items: flex-start;
                }
                .job-card:hover {
                    border-color: #ff9747;
                }
                .company-logo {
                    width: 56px;
                    height: 56px;
                    border-radius: 8px;
                    object-fit: contain;
                    background-color: white;
                    padding: 4px;
                    border: 1px solid #444;
                }
                .logo-fallback {
                    width: 56px;
                    height: 56px;
                    border-radius: 8px;
                    background-color: #2d2d2d;
                    color: #ff9747;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    font-size: 24px;
                    font-weight: bold;
                    border: 1px solid #444;
                    text-transform: uppercase;
                }
                .job-content {
                    flex-grow: 1;
                }
                .job-title {
                    font-size: 18px;
                    font-weight: 600;
                    color: #f0f0f0;
                    margin: 0 0 4px 0;
                }
                .job-company {
                    font-size: 14px;
                    color: #a0a0a0;
                    margin: 0 0 12px 0;
                }
                .job-details {
                    display: flex;
                    gap: 12px;
                    font-size: 13px;
                    margin-bottom: 8px;
                    flex-wrap: wrap;
                }
                .detail-badge {
                    background: #2d2d2d;
                    padding: 4px 8px;
                    border-radius: 4px;
                    color: #ccc;
                }
                .btn-apply {
                    display: inline-block;
                    background-color: #ff9747;
                    color: #111 !important;
                    text-decoration: none;
                    padding: 6px 12px;
                    border-radius: 4px;
                    font-weight: bold;
                    font-size: 12px;
                    white-space: nowrap;
                }
                .btn-apply:hover {
                    background-color: #e58136;
                }
                </style>
                """, unsafe_allow_html=True)

                for _, row in df.iterrows():
                    title = row['title']
                    company = row['company']
                    location = row['location']
                    salary = row['salary']
                    posted = row['posted_date']
                    url = row['job_url']
                    source = row.get('source', '')
                    
                    if not salary or str(salary).strip() == "" or str(salary).lower() == "none":
                        salary_html = '<span class="detail-badge">💷 Competitive / Unspecified</span>'
                    else:
                        salary_html = f'<span class="detail-badge">💷 {salary}</span>'

                    initial = str(company)[0].upper() if company else "?"

                    # Logo: Reed's logo id (stored by reed.py) -> embedded image, else letter avatar
                    logo_html = f'<div class="logo-fallback">{initial}</div>'
                    try:
                        logo_id = json.loads(row.get('raw_record') or '{}').get('logo_id')
                    except ValueError:
                        logo_id = None
                    if logo_id:
                        b64 = get_logo_b64(logo_id)
                        if b64:
                            logo_html = f'<img src="data:image/png;base64,{b64}" class="company-logo" />'

                    card_html = f"""<div class="job-card">
{logo_html}
<div class="job-content">
<div style="display: flex; justify-content: space-between; align-items: flex-start; gap: 16px;">
<div>
<h4 class="job-title">{title}</h4>
<p class="job-company">🏢 {company}</p>
</div>
<div>
<a href="{url}" target="_blank" class="btn-apply">Apply ↗</a>
</div>
</div>
<div class="job-details">
<span class="detail-badge">📍 {location}</span>
{salary_html}
<span class="detail-badge">📅 Posted: {posted}</span>
</div>
</div>
</div>"""
                    st.markdown(card_html, unsafe_allow_html=True)

        with tab2:
            st.subheader("Inspect Full Details")
            df['display_name'] = df['title'] + " @ " + df['company']
            selected_job = st.selectbox("Select a job to inspect:", df['display_name'])
            
            if selected_job:
                job_row = df[df['display_name'] == selected_job].iloc[0]
                
                col1, col2 = st.columns(2)
                col1.write(f"**Title:** {job_row['title']}")
                col1.write(f"**Company:** {job_row['company']}")
                col1.write(f"**Location:** {job_row['location']}")
                col1.write(f"**Salary:** {job_row['salary']}")
                
                col2.write(f"**Posted:** {job_row['posted_date']}")
                col2.write(f"**Closing:** {job_row['closing_date']}")
                col2.write(f"**Job URL:** [{job_row['job_url']}]({job_row['job_url']})")
                
                st.write("**Description:**")
                st.components.v1.html(job_row['description'], height=300, scrolling=True)

        with tab3:
            st.subheader("Raw JSON (Raw Record)")
            st.write("This is exactly what was saved in the `raw_record` column.")
            
            raw_selected = st.selectbox("Select a job to view raw JSON:", df['display_name'], key="raw_select")
            if raw_selected:
                raw_row = df[df['display_name'] == raw_selected].iloc[0]
                try:
                    raw_json = json.loads(raw_row['raw_record'])
                    st.json(raw_json)
                except:
                    st.code(raw_row['raw_record'])

else:
    st.title(f"🚧 {page}")
    st.info(f"The integration for **{page}** is on the roadmap but has not been built yet.")
    
    st.markdown("""
    ### Next Steps for this source:
    1. Research the API or HTML structure.
    2. Write the `scraper.py` script.
    3. Map the output to the standard `jobs` database schema.
    4. Add the source to `ACTIVE_SOURCES` in `dashboard.py`.
    """)
