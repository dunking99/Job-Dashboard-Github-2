"""Graduate jobs page: the same jobs as browse.py (jobs_browse.sqlite), but only those whose TITLE has a graduate word.
Rule (whole words, lower-case title):  grad, grads, graduat*  (= graduate, graduates, graduation, graduating ...), PLUS every job from INCLUDE_SITES (Bright Network, UniHub).
Not matched on purpose: postgraduate / undergraduate (shown as a count at the top).  Edit GRAD_TERMS to change the rule.
Run:  python -m streamlit run graduate.py --server.port 7503     (or run_graduate.bat)"""
import os
import re
import sqlite3

import pandas as pd
import streamlit as st

import level_rules as lr

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "jobs_browse.sqlite")
PAGE = 500
MULTI, NONE = "Multiple sectors", "No sector"
ALL_SITES = "All sites"
GRAD_TERMS = ["grad", "grads", "graduat*"]
GRAD_RE = lr.compile_terms(GRAD_TERMS)
OTHER_RE = re.compile(r"\b(post|under)[\s\-]?grad\w*")   # only used for the "not included" count


INCLUDE_SITES = {"Bright Network", "UniHub"}   # every job from these sites is a graduate job (Alex's decision, 9 Nov)


def is_grad(title, site=None):
    return site in INCLUDE_SITES or bool(GRAD_RE.search((title or "").lower()))


def is_other(title):
    return bool(OTHER_RE.search((title or "").lower()))


st.set_page_config(page_title="Graduate Jobs", layout="wide", page_icon="🎓")


@st.cache_resource
def conn():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, check_same_thread=False)
    c.create_function("gradmatch", 2, is_grad, deterministic=True)
    c.create_function("othermatch", 1, is_other, deterministic=True)
    return c


@st.cache_data(show_spinner="Finding graduate jobs...")
def site_counts():
    return conn().execute("SELECT site, COUNT(*) FROM jobs WHERE gradmatch(title, site) GROUP BY site ORDER BY 2 DESC").fetchall()


@st.cache_data
def sector_counts(site):
    q, a = "SELECT sector_block, COUNT(*) FROM jobs WHERE gradmatch(title, site)", ()
    if site != ALL_SITES:
        q, a = q + " AND site=?", (site,)
    rows = conn().execute(q + " GROUP BY sector_block", a).fetchall()
    named = sorted([r for r in rows if r[0] not in (MULTI, NONE)], key=lambda r: -r[1])
    tail = [r for r in rows if r[0] in (MULTI, NONE)]
    return named + sorted(tail, key=lambda r: r[0] != MULTI)


@st.cache_data
def not_included():
    return conn().execute("SELECT COUNT(*) FROM jobs WHERE NOT gradmatch(title, site) AND othermatch(title)").fetchone()[0]


if not os.path.exists(DB):
    st.error("jobs_browse.sqlite not found. Run:  python build_browse_db.py")
    st.stop()

sites = site_counts()
total = sum(c for _, c in sites)
with st.sidebar:
    st.title("🎓 Graduate Jobs")
    labels = {ALL_SITES: f"{ALL_SITES} ({total:,})"} | {s: f"{s} ({c:,})" for s, c in sites}
    site = st.radio("Site", list(labels), format_func=labels.get)

st.header(f"Graduate jobs: {site}")
st.caption("Jobs whose title has the whole word " + ", ".join(f"'{t}'" for t in GRAD_TERMS) +
           " (* = any ending: graduate, graduates, graduation), plus EVERY job from " + ", ".join(sorted(INCLUDE_SITES)) +
           ". From the same table as the Job Browser. "
           f"Not included: {not_included():,} titles with postgraduate / undergraduate.")
secs = sector_counts(site)
n_site = sum(c for _, c in secs)
sec_labels = {"": f"All sectors ({n_site:,})"} | {s: f"{s} ({c:,})" for s, c in secs}
c1, c2, c4, c3 = st.columns([2, 2, 1.5, 1])
sector = c1.selectbox("Sector", list(sec_labels), format_func=sec_labels.get)
text = c2.text_input("Search title or company", "")
UKOPT = {"All locations": None, "UK + unclear location": ("UK", "Unclear"), "UK only": ("UK",)}
uk_pick = c4.selectbox("Location", list(UKOPT), help="From the location text only (see uk_filter.py).")
sort = c3.selectbox("Sort by", ["Original order", "Company", "Title", "Posted (newest)"])

where, args = ["gradmatch(title, site)"], []
if site != ALL_SITES:
    where.append("site=?")
    args.append(site)
if sector:
    where.append("sector_block=?")
    args.append(sector)
if UKOPT[uk_pick]:
    where.append("uk IN (" + ",".join("?" * len(UKOPT[uk_pick])) + ")")
    args += list(UKOPT[uk_pick])
if text.strip():
    where.append("(title LIKE ? OR company LIKE ?)")
    args += [f"%{text.strip()}%"] * 2
W = " WHERE " + " AND ".join(where)
order = {"Original order": "rowid", "Company": "company COLLATE NOCASE, title COLLATE NOCASE",
         "Title": "title COLLATE NOCASE", "Posted (newest)": "posted_date DESC"}[sort]

n = conn().execute("SELECT COUNT(*) FROM jobs" + W, args).fetchone()[0]
pages = max(1, -(-n // PAGE))
st.caption(f"{n:,} jobs" + (f" · page size {PAGE}" if n > PAGE else ""))
page = 1
if pages > 1:
    page = st.number_input(f"Page (1-{pages})", 1, pages, 1, step=1, key=f"page|{site}|{sector}|{uk_pick}|{text}")
df = pd.read_sql_query(
    "SELECT company AS Company, title AS Title, location AS Location, salary AS Salary, posted_date AS Posted, "
    "closing_date AS Closing, sector AS Sector, site AS Site, job_url AS Link FROM jobs" + W +
    f" ORDER BY {order} LIMIT {PAGE} OFFSET {(page - 1) * PAGE}", conn(), params=args)
if site != ALL_SITES:
    df = df.drop(columns="Site")
st.dataframe(df, width="stretch", hide_index=True, height=700,
             column_config={"Link": st.column_config.LinkColumn("Apply / View Job", display_text="Open Link")})
