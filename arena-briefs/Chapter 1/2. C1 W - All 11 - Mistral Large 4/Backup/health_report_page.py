"""
=====================================================================
PIECE 1.9  -  CHAPTER 1: FINDING
REQUIREMENT: One Streamlit page showing whether each source is healthy (stale / failed / sudden drop / zero / surge / never run), reading run_history.sqlite and source_daily_counts.
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  streamlit run health_report_page.py
            python health_report_page.py --demo     |     python health_report_page.py --selftest
Depends on: nothing (uses demo data when no real database exists)
=====================================================================
"""

import sqlite3
import sys
from datetime import date, timedelta
from pathlib import Path

# sources we expect to see (edit to match your STEPS in piece 1.8)
SOURCES = ["ats", "reed", "adzuna", "jooble", "prospects", "totaljobs"]

_WORST = {"red": 3, "amber": 2, "green": 1, "grey": 0}


def record_counts(conn, day, rows):
    """Helper for collectors: write source_daily_counts(day, source, jobs).
    rows = iterable of (source, jobs)."""
    conn.execute("""CREATE TABLE IF NOT EXISTS source_daily_counts(
        day TEXT, source TEXT, jobs INTEGER, PRIMARY KEY(day, source))""")
    with conn:
        conn.executemany("INSERT OR REPLACE INTO source_daily_counts VALUES (?,?,?)",
                         [(day, s, int(j)) for (s, j) in rows])


def _avg7(counts, source, today):
    """Average job count of the 7 days BEFORE today. counts: dict (day, source) -> jobs."""
    t = date.fromisoformat(today)
    vals = [counts.get(((t - timedelta(days=i)).isoformat(), source), 0) for i in range(1, 8)]
    return sum(vals) / len(vals)


def source_status(source, history, counts, today):
    """Pure status rule for one source.
    history: sorted list of (day, outcome) for this source's steps.
    counts: dict (day, source) -> jobs.
    Returns (colour, plain-English reason). colour in green/amber/red/grey."""
    if not history:
        return ("grey", "never run: no history for this source")
    today_d = date.fromisoformat(today)
    last_day, last_outcome = history[-1]
    ok_days = [d for (d, o) in history if o == "ok"]
    reasons = []
    colour = "green"

    def amber(msg):
        nonlocal colour
        if _WORST["amber"] > _WORST[colour]:
            colour = "amber"
        reasons.append(msg)

    # failed last run
    if last_outcome in ("failed", "timeout"):
        colour = "red"
        reasons.append(f"last run {last_outcome} on {last_day}")
    elif last_outcome == "quota":
        amber(f"last run stopped on quota on {last_day}")
    # stale: last OK run too long ago
    if ok_days:
        last_ok = ok_days[-1]
        days_since = (today_d - date.fromisoformat(last_ok)).days
        if days_since > 5:
            colour = "red"
            reasons.append(f"last ok run {last_ok} was {days_since} days ago (>5)")
        elif days_since > 2:
            amber(f"last ok run {last_ok} was {days_since} days ago (>2)")
    else:
        amber("no successful run yet")
    # count checks: today vs the average of the previous 7 days
    today_count = counts.get((today, source), 0)
    avg = _avg7(counts, source, today)
    if avg > 0:
        if today_count == 0:
            colour = "red"
            reasons.append(f"today 0 jobs but 7-day average is {avg:.0f}")
        else:
            drop = (avg - today_count) / avg
            if drop > 0.6:
                colour = "red"
                reasons.append(f"today {today_count} is {drop*100:.0f}% below the 7-day average {avg:.0f} (>60%)")
            elif drop > 0.3:
                amber(f"today {today_count} is {drop*100:.0f}% below the 7-day average {avg:.0f} (>30%)")
            if today_count > 3 * avg:
                amber(f"today {today_count} is more than 3x the 7-day average {avg:.0f} (possible duplicates)")
    if not reasons:
        reasons.append("healthy")
    return (colour, "; ".join(reasons))


# ---------------- demo data (used when no real db exists) ----------------
def _demo_data(today=None):
    today = today or date.today().isoformat()
    t = date.fromisoformat(today)

    def d(n):
        return (t - timedelta(days=n)).isoformat()

    history = {s: [] for s in SOURCES}
    counts = {}
    for i in range(30):
        day = d(i)
        counts[(day, "ats")] = 100 + (i % 5)          # healthy
        counts[(day, "totaljobs")] = 60               # healthy
        counts[(day, "reed")] = 50
        counts[(day, "adzuna")] = 80 if i > 0 else 24  # today 70% below average
        counts[(day, "jooble")] = 20
    for i in range(10):
        history["ats"].append((d(i), "ok"))
        history["totaljobs"].append((d(i), "ok"))
        history["adzuna"].append((d(i), "ok"))
    history["reed"] = [(d(1), "failed"), (d(0), "failed")]   # failed last run
    history["jooble"] = [(d(6), "ok")]                        # stale: 6 days
    # prospects never ran -> stays empty -> grey
    run_rows = [{"run_id": "demo", "step": s, "started": dd, "ended": dd,
                 "outcome": o, "seconds": 1.0, "last_lines": "demo log line"}
                for s in history for (dd, o) in history[s]]
    return history, counts, run_rows


def _load_real():
    base = Path(__file__).resolve().parent
    db = base / "run_history.sqlite"
    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    run_rows = [dict(zip(["run_id", "step", "started", "ended", "outcome", "seconds", "last_lines"],
                         r))
                for r in conn.execute("SELECT run_id, step, started, ended, outcome, seconds, "
                                      "last_lines FROM run_history ORDER BY started DESC")]
    history = {s: [] for s in SOURCES}
    for r in run_rows:
        parts = r["step"].split()
        src = parts[0] if parts and parts[0] in SOURCES else r["step"]
        history.setdefault(src, []).append((r["started"][:10], r["outcome"]))
    for s in history:
        history[s].sort()
    counts = {}
    try:
        for (day, source, jobs) in conn.execute("SELECT day, source, jobs FROM source_daily_counts"):
            counts[(day, source)] = jobs
    except sqlite3.Error:
        pass  # no counts table yet -> count checks just see zeros
    conn.close()
    return history, counts, run_rows


def demo():
    print("=== PIECE 1.9 DEMO (health_report_page.py) - fake history, text output ===")
    today = date.today().isoformat()
    history, counts, run_rows = _demo_data(today)
    for s in SOURCES:
        colour, reason = source_status(s, history.get(s, []), counts, today)
        print(f"{s:<12} {colour:<6} today={counts.get((today, s), 0):<4} "
              f"avg7={_avg7(counts, s, today):.1f}  {reason}")


def selftest():
    today = "2026-02-10"

    def counts_for(avg, today_count):
        t = date.fromisoformat(today)
        c = {((t - timedelta(days=i)).isoformat(), "ats"): avg for i in range(1, 8)}
        c[(today, "ats")] = today_count
        return c

    h_ok = [("2026-02-09", "ok"), ("2026-02-10", "ok")]
    c, r = source_status("ats", h_ok, counts_for(100, 100), today)
    assert c == "green", r
    # exactly 30% drop is NOT flagged (rule says MORE than 30%)
    c, _ = source_status("ats", h_ok, counts_for(100, 70), today)
    assert c == "green", "exactly 30% drop must stay green"
    # 31% drop -> amber
    c, _ = source_status("ats", h_ok, counts_for(100, 69), today)
    assert c == "amber"
    # 61% drop -> red
    c, _ = source_status("ats", h_ok, counts_for(100, 39), today)
    assert c == "red"
    # exactly 2 days since last ok -> green; 3 days -> amber; 6 days -> red
    c, _ = source_status("ats", [("2026-02-08", "ok")], counts_for(100, 100), today)
    assert c == "green", "exactly 2 days must not be stale"
    c, _ = source_status("ats", [("2026-02-07", "ok")], counts_for(100, 100), today)
    assert c == "amber"
    c, _ = source_status("ats", [("2026-02-04", "ok")], counts_for(100, 100), today)
    assert c == "red"
    # last run failed -> red; quota -> amber
    c, _ = source_status("ats", [("2026-02-09", "ok"), ("2026-02-10", "failed")],
                         counts_for(100, 100), today)
    assert c == "red"
    c, _ = source_status("ats", [("2026-02-10", "quota")], counts_for(100, 100), today)
    assert c == "amber"
    # zero today with a non-zero average -> red
    c, _ = source_status("ats", h_ok, counts_for(100, 0), today)
    assert c == "red"
    # surge: exactly 3x is NOT flagged; 3.01x -> amber
    c, _ = source_status("ats", h_ok, counts_for(100, 300), today)
    assert c == "green", "exactly 3x must stay green"
    c, _ = source_status("ats", h_ok, counts_for(100, 301), today)
    assert c == "amber"
    # never run -> grey
    c, r = source_status("prospects", [], {}, today)
    assert c == "grey"
    print("SELFTEST PASSED")


def page():
    import streamlit as st
    import pandas as pd

    st.info("PIECE 1.9 | CHAPTER 1: FINDING | Health report: warn me when a source silently breaks.\n\n"
            "Stand-alone piece. It is not the app. It does only this one requirement.")
    with st.expander("What this piece does / does not do"):
        st.write("DOES: read run_history.sqlite and source_daily_counts (or demo data if absent), "
                 "show a green/amber/red status per source with a plain-English reason, a 30-day "
                 "chart of job counts, and the last 20 run-history rows. "
                 "DOES NOT: run collectors, fix anything, write to source databases, or navigate anywhere.")
    db = Path(__file__).resolve().parent / "run_history.sqlite"
    if db.exists():
        history, counts, run_rows = _load_real()
    else:
        st.warning("No run_history.sqlite found next to this file - showing DEMO data.")
        history, counts, run_rows = _demo_data()
    today = date.today().isoformat()
    rows = []
    tally = {"green": 0, "amber": 0, "red": 0, "grey": 0}
    for s in SOURCES:
        colour, reason = source_status(s, history.get(s, []), counts, today)
        tally[colour] += 1
        last_ok = max([d for (d, o) in history.get(s, []) if o == "ok"], default="-")
        rows.append({"source": s, "status": colour, "reason": reason, "last ok run": last_ok,
                     "today": counts.get((today, s), 0), "7-day avg": round(_avg7(counts, s, today), 1)})
    st.write(f"**{tally['green']} healthy, {tally['amber']} amber, {tally['red']} red, {tally['grey']} grey**")
    st.table(pd.DataFrame(rows))
    days = [(date.today() - timedelta(days=i)).isoformat() for i in range(29, -1, -1)]
    chart = pd.DataFrame({s: [counts.get((d, s), 0) for d in days] for s in SOURCES}, index=days)
    st.line_chart(chart)
    with st.expander("Recent run history (last 20 rows) and failed-step output"):
        st.dataframe(pd.DataFrame(run_rows[-20:]))


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--demo" in sys.argv:
        demo()
    else:
        try:
            page()
        except ImportError:
            print("streamlit is not installed in this environment.")
            print("Run the page with:  streamlit run health_report_page.py")
            print("See demo data with: python health_report_page.py --demo")
