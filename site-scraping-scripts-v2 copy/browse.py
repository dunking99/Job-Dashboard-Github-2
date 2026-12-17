"""Browse dashboard: every site, every unique job, filter by our own sector list.
Reads jobs_browse.sqlite (made by build_browse_db.py).  Run:  python -m streamlit run browse.py"""
import os
import sqlite3

import pandas as pd
import streamlit as st

import browse_terms as bt
import level_rules as lr
import shortlist as sl
from key_terms import FIELD_TERMS, LEVEL_TERMS

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "jobs_browse.sqlite")
PAGE = 500
MULTI, NONE = "Multiple sectors", "No sector"
ALL_SITES = "All sites"

st.set_page_config(page_title="Job Browser", layout="wide", page_icon="🔎")


@st.cache_resource
def conn():
    c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, check_same_thread=False)
    c.create_function("kmatch", 2, bt.key_match, deterministic=True)
    c.create_function("lmatch", 2, bt.learned_match, deterministic=True)
    c.create_function("xmatch", 2, bt.any_match, deterministic=True)
    c.create_function("lvmatch", 2, lr.has_label)   # not deterministic: the rules can change while the app runs
    return c


@st.cache_resource
def init_terms():
    """Learn plurals and place names from the whole table (once per start)."""
    c = conn()
    bt.setup([r[0] for r in c.execute("SELECT title FROM jobs")], [r[0] for r in c.execute("SELECT location FROM jobs")])
    return True


@st.cache_data(show_spinner="Counting terms...")
def term_counts(W, args):
    """Returns (learned, key, pairs). Changed 9 Nov: pairs added; old cached 2-list results made the page crash."""
    titles = [r[0] for r in conn().execute("SELECT title FROM jobs" + W, args)]
    return bt.count_titles(titles)


@st.cache_data(show_spinner="Counting level labels...")
def level_counts(W, args, rules_sig):
    """({label: jobs}, jobs with no label) for the jobs in view; rules_sig changes when the labels are edited."""
    return lr.count_labels([r[0] for r in conn().execute("SELECT title FROM jobs" + W, args)])


@st.cache_data
def site_counts():
    return conn().execute("SELECT site, COUNT(*) FROM jobs GROUP BY site ORDER BY 2 DESC").fetchall()


@st.cache_data
def sector_counts(site):
    q, a = "SELECT sector_block, COUNT(*) FROM jobs", ()
    if site != ALL_SITES:
        q, a = q + " WHERE site=?", (site,)
    rows = conn().execute(q + " GROUP BY sector_block", a).fetchall()
    named = sorted([r for r in rows if r[0] not in (MULTI, NONE)], key=lambda r: -r[1])
    tail = [r for r in rows if r[0] in (MULTI, NONE)]
    return named + sorted(tail, key=lambda r: r[0] != MULTI)


if not os.path.exists(DB):
    st.error("jobs_browse.sqlite not found. Run:  python build_browse_db.py")
    st.stop()

sites = site_counts()
total = sum(c for _, c in sites)

with st.sidebar:
    st.title("🔎 Job Browser")
    n_saved = len(sl.saved_keys())
    view = st.radio("View", ["Browse jobs", "Shortlist"], horizontal=True, key="view",
                    format_func=lambda v: f"Shortlist ({n_saved:,})" if v == "Shortlist" else v)
    labels = {ALL_SITES: f"{ALL_SITES} ({total:,})"} | {s: f"{s} ({c:,})" for s, c in sites}
    site = st.radio("Site", list(labels), format_func=labels.get)



def shortlist_view():
    """Saved jobs: edit notes, untick to remove, export. Status comes from lifecycle.sqlite (python lifecycle.py update)."""
    st.header("Shortlist")
    rows = sl.list_jobs()
    if not rows:
        st.info("Nothing saved yet. In 'Browse jobs', tick the Save box on any job.")
        return
    if not os.path.exists(sl.LIFECYCLE):
        st.caption("Open/closed status: not available (run  python lifecycle.py update  to make lifecycle.sqlite).")
    closed = [r for r in rows if r["status"] == "closed"]
    if closed:
        st.warning(f"{len(closed)} saved job(s) look closed: " + "; ".join(f"{r['title']} ({r['status_reason']})" for r in closed[:5])
                   + (" ..." if len(closed) > 5 else ""))
    d = pd.DataFrame([{"Keep": True, "Status": r["status"].upper() if r["status"] == "closed" else r["status"],
                       "Company": r["company"], "Title": r["title"], "Location": r["location"], "Closing": r["closing_date"],
                       "Site": r["site"], "Note": r["note"] or "", "Saved": r["saved_at"], "Link": r["job_url"],
                       "Why status": r["status_reason"], "_site": r["site"], "_jid": r["job_id"]} for r in rows])
    st.caption(f"{len(rows):,} saved. Type in Note to keep a note (saved at once). Untick Keep to remove a job.")
    sig = "|".join(f"{r['site']}:{r['job_id']}" for r in rows)
    ed = st.data_editor(d, key=f"shortlist|{hash(sig)}", hide_index=True, width="stretch", height=min(700, 40 + 36 * len(rows)),
                        disabled=[c for c in d.columns if c not in ("Keep", "Note")],
                        column_order=["Keep", "Status", "Company", "Title", "Location", "Closing", "Site", "Note", "Saved", "Link", "Why status"],
                        column_config={"Keep": st.column_config.CheckboxColumn("Keep", help="Untick to remove from the shortlist"),
                                       "Note": st.column_config.TextColumn("Note", width="large"),
                                       "Link": st.column_config.LinkColumn("Apply / View Job", display_text="Open Link")})
    removed = False
    for i in range(len(d)):
        if ed.iloc[i]["Note"] != d.iloc[i]["Note"]:
            sl.set_note(d.iloc[i]["_site"], d.iloc[i]["_jid"], ed.iloc[i]["Note"])
        if not ed.iloc[i]["Keep"]:
            sl.remove(d.iloc[i]["_site"], d.iloc[i]["_jid"])
            removed = True
    if removed:
        st.rerun()
    data, fname, mime = sl.to_bytes()
    st.download_button("Export to Excel" + (" (CSV: openpyxl is not installed here)" if fname.endswith(".csv") else ""),
                       data, file_name=fname, mime=mime)


if view == "Shortlist":
    shortlist_view()
    st.stop()

st.header(site)
secs = sector_counts(site)
n_site = sum(c for _, c in secs)
sec_labels = {"": f"All sectors ({n_site:,})"} | {s: f"{s} ({c:,})" for s, c in secs}
c1, c2, c4, c3 = st.columns([2, 2, 1.5, 1])
sector = c1.selectbox("Sector", list(sec_labels), format_func=sec_labels.get)
text = c2.text_input("Search title or company", "")
UKOPT = {"All locations": None, "UK + unclear location": ("UK", "Unclear"), "UK only": ("UK",)}
uk_pick = c4.selectbox("Location", list(UKOPT), help="From the location text only (see uk_filter.py). 'Unclear' = bare place names it can't place, 'Remote', blank.")
sort = c3.selectbox("Sort by", ["Original order", "Company", "Title", "Posted (newest)"])
inc_multi = False
if sector and sector not in (MULTI, NONE):
    inc_multi = st.checkbox("Also include companies with several sectors that include this one "
                            "(e.g. 'Recruitment / Finance')", value=False)

where, args = [], []
if site != ALL_SITES:
    where.append("site=?")
    args.append(site)
if sector:
    if inc_multi:
        where.append("(sector_block=? OR (sector_block=? AND (sector LIKE ? OR sector LIKE ? OR sector LIKE ? OR sector=?)))")
        args += [sector, MULTI, f"{sector} / %", f"% / {sector} / %", f"% / {sector}", sector]
    else:
        where.append("sector_block=?")
        args.append(sector)
if UKOPT[uk_pick]:
    where.append("uk IN (" + ",".join("?" * len(UKOPT[uk_pick])) + ")")
    args += list(UKOPT[uk_pick])
if text.strip():
    where.append("(title LIKE ? OR company LIKE ?)")
    args += [f"%{text.strip()}%"] * 2

# ---- level labels (rules in level_rules.json; see level_rules.py) ----
# Two kinds: "early" labels (what you look for; Level box) and "exclude" labels (hidden with the Hide box, e.g. Experienced).
NOLAB = "(no label)"
early_names, hide_names = lr.names(lr.EARLY), lr.names(lr.EXCLUDE)
st.session_state["lvhide"] = [x for x in st.session_state.get("lvhide", []) if x in hide_names]
hide_sel = list(st.session_state["lvhide"])
where_view, args_view = list(where), list(args)       # the view = filters so far, minus hidden labels
if hide_sel:
    where_view.append("NOT (" + " OR ".join("lvmatch(title, ?)" for _ in hide_sel) + ")")
    args_view += hide_sel
W_pre = (" WHERE " + " AND ".join(where_view)) if where_view else ""
args_pre = tuple(args_view)
lv_counts, lv_none = level_counts(W_pre, args_pre, lr.signature())
lv_fmt = {n: f"{n} ({lv_counts.get(n, 0):,})" for n in early_names} | {NOLAB: f"{NOLAB} ({lv_none:,})"}
st.session_state["lvpick"] = [x for x in st.session_state.get("lvpick", []) if x in lv_fmt]
l1, l2 = st.columns([3, 2])
if early_names:
    lv_pick = l1.multiselect("Level label: show jobs with ANY ticked label (labels are made in the editor below)",
                             list(lv_fmt), format_func=lv_fmt.get, key="lvpick")
else:
    lv_pick = []
    l1.caption("No level labels yet. Open 'Level labels: create and edit' below to make the first one.")
if hide_names:
    l2.multiselect("Hide jobs with label (exclusion labels, e.g. Experienced)", hide_names, key="lvhide")
KIND_TXT = {lr.EARLY: "Early-career label (what you are looking for; goes in the Level box)",
            lr.EXCLUDE: "Exclusion label (jobs with it can be hidden with the Hide box)"}
with st.expander("Level labels: create and edit"):
    NEW = "+ New label"
    pick = st.selectbox("Label", [NEW] + lr.names(), key="lv_edit",
                        format_func=lambda n: n if n == NEW or lr.get(n)["kind"] == lr.EARLY else f"{n}  (hide-type)")
    name = st.text_input("New label name", key="lv_newname").strip() if pick == NEW else pick
    cur = lr.get(pick) if pick != NEW else {"terms": [], "never": [], "kind": lr.EARLY}
    ek = f"{pick}|{lr.signature()}"
    kind = st.radio("Kind", list(KIND_TXT), index=list(KIND_TXT).index(cur["kind"]), format_func=KIND_TXT.get,
                    horizontal=True, key=f"lv_kind|{ek}")
    t1, t2 = st.columns(2)
    terms_txt = t1.text_area("Terms (one per line). 'graduat*' = any ending, 'entry level' = a phrase", "\n".join(cur["terms"]),
                             key=f"lv_terms|{ek}", height=150)
    never_txt = t2.text_area("Never label a title that also has any of these (e.g. 'head hunter')", "\n".join(cur["never"]),
                             key=f"lv_never|{ek}", height=150)
    terms_l, never_l = lr.split_terms(terms_txt), lr.split_terms(never_txt)
    b1, b2, b3, b4 = st.columns(4)
    if b1.button("Save label", disabled=not (name and terms_l)):
        lr.save_label(name, terms_l, never_l, kind)
        st.rerun()
    if b2.button("Delete label", disabled=pick == NEW):
        lr.delete_label(pick)
        st.rerun()
    view_titles = None
    if b3.button("Preview matches (unsaved terms, jobs in view)"):
        import random
        inc_re, nev_re = lr.compile_terms(terms_l), lr.compile_terms(never_l)
        view_titles = [r[0] for r in conn().execute("SELECT title FROM jobs" + W_pre, args_pre)]
        hit = [t for t in view_titles if inc_re and inc_re.search(t.lower()) and not (nev_re and nev_re.search(t.lower()))]
        st.write(f"{len(hit):,} of {len(view_titles):,} jobs in view match ({100 * len(hit) / max(len(view_titles), 1):.1f}%). Random sample:")
        st.dataframe(pd.DataFrame({"Matching titles": random.sample(sorted(set(hit)), min(30, len(set(hit))))}), hide_index=True, width="stretch")
    if b4.button("Show random titles with no early-career label (in view, hidden labels removed)"):
        import random
        view_titles = view_titles or [r[0] for r in conn().execute("SELECT title FROM jobs" + W_pre, args_pre)]
        none = sorted({t for t in view_titles if not lr.labels_for(t)})
        st.write(f"{len(none):,} distinct titles in view have no early-career label. Random sample:")
        st.dataframe(pd.DataFrame({"Unlabelled titles": random.sample(none, min(40, len(none)))}), hide_index=True, width="stretch")
where, args = where_view, args_view
if lv_pick:
    conds = []
    for n in lv_pick:
        if n == NOLAB:
            if early_names:
                conds.append("NOT (" + " OR ".join("lvmatch(title, ?)" for _ in early_names) + ")")
                args += early_names
            else:
                conds.append("1=1")
        else:
            conds.append("lvmatch(title, ?)")
            args.append(n)
    where.append("(" + " OR ".join(conds) + ")")
W = (" WHERE " + " AND ".join(where)) if where else ""
order = {"Original order": "rowid", "Company": "company COLLATE NOCASE, title COLLATE NOCASE",
         "Title": "title COLLATE NOCASE", "Posted (newest)": "posted_date DESC"}[sort]

init_terms()
base_where, base_args = list(where), list(args)
W0 = (" WHERE " + " AND ".join(base_where)) if base_where else ""

# ---- exclude box (options come from the lists for the jobs shown BEFORE excluding) ----
learned0, key0, _pairs0 = term_counts(W0, tuple(base_args))
excl_prev = list(st.session_state.get("excl", [])) + list(st.session_state.get("keep", []))
field_labels = [l for l, _ in FIELD_TERMS]
opts = list(dict.fromkeys(field_labels + [t for t, _ in key0 if t not in field_labels] + [t for t, _ in learned0] + excl_prev))
e1, e2 = st.columns(2)
excl = e1.multiselect("Exclude: remove jobs whose title has any of these (type to add your own)", opts, key="excl",
                      accept_new_options=True, placeholder="e.g. engineer, engineering")
keep = e2.multiselect("Keep anyway: a job with any of these stays even if it has an excluded term", opts, key="keep",
                      accept_new_options=True, placeholder="e.g. finance, software")
if excl:
    ex = " OR ".join("xmatch(title, ?)" for _ in excl)
    base_args += list(excl)
    if keep:
        base_where.append(f"NOT (({ex}) AND NOT ({' OR '.join('xmatch(title, ?)' for _ in keep)}))")
        base_args += list(keep)
    else:
        base_where.append(f"NOT ({ex})")
W = (" WHERE " + " AND ".join(base_where)) if base_where else ""
sig = f"{site}|{sector}|{inc_multi}|{uk_pick}|{text}|{'/'.join(lv_pick)}|{'/'.join(hide_sel)}|{lr.signature()}|{'/'.join(excl)}|{'/'.join(keep)}"
learned, key, pairs = term_counts(W, tuple(base_args)) if excl else (learned0, key0, _pairs0)  # keep-anyway only matters when something is excluded
n_base = conn().execute("SELECT COUNT(*) FROM jobs" + W, base_args).fetchone()[0]

st.caption("Tick one or more terms to show only jobs whose title has ANY of them (graduate + analyst = either). Counts are jobs; a job counts once per term; "
           "titles only; whole words ('internal' is not 'intern'). The lists recount after you exclude, but not after you include.")
lc, kc = st.columns(2)
inc = []  # list of conditions, each a list of (function, term): a condition matches when all its parts match
nl = len(LEVEL_TERMS)
for col, name, rows, kind in ((lc, "Most common terms here (auto-learned)", learned, "L"),
                              (kc, "Level / type terms (fixed list, edit key_terms.py)", key[:nl], "K1"),
                              (kc, "Field / industry terms (fixed list)", key[nl:], "K2")):
    col.markdown(f"**{name}**")
    d = pd.DataFrame([(t, c, round(100 * c / max(n_base, 1), 1)) for t, c in rows], columns=["Term", "Jobs", "% of jobs"])
    ev = col.dataframe(d, hide_index=True, width="stretch", height=300 if kind == "L" else 250, on_select="rerun",
                       selection_mode="multi-row", key=f"{kind}|{sig}")
    for i in ev.selection.rows:
        if i < len(d):
            inc.append([("lmatch" if kind == "L" else "kmatch", d.iloc[i]["Term"])])

pair_df = pd.DataFrame([(t, c, round(100 * c / max(n_base, 1), 1)) for t, c in pairs], columns=["Combination", "Jobs", "% of jobs"])
pkey = f"P|{sig}"
for i in ((st.session_state.get(pkey) or {}).get("selection", {}).get("rows") or []) if pkey in st.session_state else []:
    if i < len(pair_df):
        inc.append([("kmatch", lab) for lab in pair_df.iloc[i]["Combination"].split(" + ")])

if inc:
    conds = []
    for cond in inc:
        conds.append("(" + " AND ".join(f"{fn}(title, ?)" for fn, _ in cond) + ")")
        base_args += [t for _, t in cond]
    base_where.append("(" + " OR ".join(conds) + ")")
    W = " WHERE " + " AND ".join(base_where)
args = base_args
if inc or excl or lv_pick or hide_sel:
    msg = []
    if hide_sel:
        msg.append("hiding label: " + ", ".join(hide_sel))
    if lv_pick:
        msg.append("level label: " + ", ".join(lv_pick))
    if inc:
        msg.append("showing jobs with ANY of: " + ", ".join(" + ".join(t for _, t in c) for c in inc))
    if excl:
        msg.append("excluding any with: " + ", ".join(excl) + (f" (unless it also has: {', '.join(keep)})" if keep else ""))
    st.info("  |  ".join(msg))

n = conn().execute("SELECT COUNT(*) FROM jobs" + W, args).fetchone()[0]
pages = max(1, -(-n // PAGE))
st.caption(f"{n:,} jobs" + (f" · page size {PAGE}" if n > PAGE else ""))
page = 1
if pages > 1:
    page = st.number_input(f"Page (1-{pages})", 1, pages, 1, step=1, key=f"page|{sig}|{inc}")
df = pd.read_sql_query(
    "SELECT company AS Company, title AS Title, location AS Location, salary AS Salary, posted_date AS Posted, "
    "closing_date AS Closing, sector AS Sector, site AS Site, job_url AS Link, site AS _site, job_id AS _jid FROM jobs" + W +
    f" ORDER BY {order} LIMIT {PAGE} OFFSET {(page - 1) * PAGE}", conn(), params=args)
saved = sl.saved_keys()
saved_sig = hash(frozenset(saved))   # in the editor key: a fresh editor after every save/remove, so old ticks never re-apply
df.insert(0, "Save", [(a, str(b)) in saved for a, b in zip(df["_site"], df["_jid"])])
if early_names:
    df.insert(2, "Level", df["Title"].map(lambda t: ", ".join(lr.labels_for(t))))
if hide_names:
    df.insert(3, "Flag", df["Title"].map(lambda t: ", ".join(lr.labels_for(t, lr.EXCLUDE))))
if site != ALL_SITES:
    df = df.drop(columns="Site")
st.caption("Tick Save to add a job to your shortlist (see 'Shortlist' at the top of the sidebar); untick to take it off.")
ed = st.data_editor(df, width="stretch", hide_index=True, height=700, key=f"jobs|{sig}|{inc}|{page}|{sort}|{saved_sig}",
                    disabled=[c for c in df.columns if c != "Save"],
                    column_order=[c for c in df.columns if not c.startswith("_")],
                    column_config={"Save": st.column_config.CheckboxColumn("Save", help="Add to / remove from the shortlist"),
                                   "Link": st.column_config.LinkColumn("Apply / View Job", display_text="Open Link")})
changed = False
for i in (ed.index[ed["Save"] != df["Save"]] if len(df) else []):
    r = df.loc[i]
    if ed.loc[i, "Save"]:
        sl.add(r["_site"], str(r["_jid"]), title=r["Title"], company=r["Company"], location=r["Location"],
               salary=r["Salary"], closing_date=r["Closing"], job_url=r["Link"], sector=r["Sector"])
    else:
        sl.remove(r["_site"], str(r["_jid"]))
    changed = True
if changed:
    st.rerun()   # so the sidebar count is right

st.markdown("**Most common combinations of key terms** (a job counts once per pair; tick pairs to show jobs with both terms)")
st.dataframe(pair_df, hide_index=True, width="stretch", height=300, on_select="rerun", selection_mode="multi-row", key=pkey)
