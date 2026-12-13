"""
=====================================================================
PIECE 4.11  -  CHAPTER 4: Applying and tracking
REQUIREMENT: page showing how my applications are going
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python page_stats.py --demo     |     python page_stats.py --selftest
             streamlit run page_stats.py
Depends on: nothing (reads applications.sqlite; --demo makes a fake one)
=====================================================================
"""

import argparse
import datetime as dt
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
LIVE_DB = HERE / "applications.sqlite"
DEMO_DB = HERE / "applications_demo.sqlite"

# How far an application has got, judged only by its current status.
# A rejected or withdrawn row only tells us the end of the story, so it is
# counted as rank 0 rather than pretending it reached every stage.
STAGE_RANK = {
    "preparing": 0, "applied": 1, "acknowledged": 2, "online_test": 3,
    "video_interview": 3, "assessment_centre": 4, "interview": 4,
    "offer": 5, "accepted": 5, "rejected": 0, "withdrawn": 0,
}

# The funnel stages, with the rank an application must have reached.
FUNNEL = (("applied", 1), ("acknowledged", 2), ("online_test", 3),
          ("interview", 4), ("offer", 5))

NO_RESPONSE_DAYS = 21


def _responded(row):
    """True when the employer got back to us at all.
    A rejection counts as a response: they did reply."""
    return row.get("status") not in ("", "preparing", "applied", "withdrawn")


def funnel(rows):
    """Counts and percentages for each stage. Percentages are of applications."""
    total = len(rows)
    out = []
    for stage, rank in FUNNEL:
        if rank == 1:
            count = sum(1 for r in rows if r.get("applied_on"))
        else:
            count = sum(1 for r in rows if STAGE_RANK.get(r.get("status"), 0) >= rank)
        out.append({"stage": stage, "count": count,
                    "percent": (round(100.0 * count / total, 1) if total else 0.0)})
    return out


def response_rate_by_month(rows):
    """{month: [applications, responses, percent]} for the month each was applied in."""
    by_month = defaultdict(lambda: [0, 0])
    for r in rows:
        month = (r.get("applied_on") or "")[:7] or "_unknown_"
        by_month[month][0] += 1
        if _responded(r):
            by_month[month][1] += 1
    out = {}
    for month in sorted(by_month):
        total, responses = by_month[month]
        out[month] = [total, responses,
                      (round(100.0 * responses / total, 1) if total else 0.0)]
    return out


def avg_days_to_first_response(rows):
    """Mean days from applying to the first response. None when there is nothing to measure."""
    gaps = []
    for r in rows:
        first = r.get("first_response_on") or ""
        applied = r.get("applied_on") or ""
        if first and applied:
            try:
                gaps.append((dt.date.fromisoformat(first) - dt.date.fromisoformat(applied)).days)
            except ValueError:
                pass
    return round(sum(gaps) / len(gaps), 1) if gaps else None


def by_source(rows):
    """How many applications came from each board. Unknown sources are counted as unknown."""
    return dict(Counter(r.get("source") or "_unknown_" for r in rows))


def by_sector(rows):
    return dict(Counter(r.get("sector") or "_unknown_" for r in rows))


def per_week(rows):
    """Applications per ISO week, oldest first."""
    weeks = Counter()
    for r in rows:
        date_text = r.get("applied_on") or r.get("created_on") or ""
        try:
            d = dt.date.fromisoformat(date_text)
            weeks[str(d.isocalendar()[0]) + "-W" + str(d.isocalendar()[1]).zfill(2)] += 1
        except ValueError:
            weeks["_unknown_"] += 1
    return dict(sorted(weeks.items()))


def no_response(rows, days=NO_RESPONSE_DAYS, today=None):
    """Applied long ago and nothing has happened since. Reported, never changed."""
    today = today or dt.date.today()
    out = []
    for r in rows:
        applied = r.get("applied_on") or ""
        if not applied or _responded(r):
            continue
        try:
            age = (today - dt.date.fromisoformat(applied)).days
        except ValueError:
            continue
        if age >= days:
            out.append({"company": r.get("company", "_unknown_"),
                        "title": r.get("title", "_unknown_"),
                        "applied_on": applied, "days": age})
    out.sort(key=lambda x: -x["days"])
    return out


def summary_text(rows):
    """Plain English. Only facts counted from the data. No advice, no predictions."""
    total = len(rows)
    if total == 0:
        return "No applications recorded yet."
    responded = sum(1 for r in rows if _responded(r))
    interviews = sum(1 for r in rows if STAGE_RANK.get(r.get("status"), 0) >= 4)
    offers = sum(1 for r in rows if STAGE_RANK.get(r.get("status"), 0) >= 5)
    text = (str(total) + " applications, " + str(responded) + " responses, "
            + str(interviews) + " interviews, " + str(offers) + " offers.")
    if total < 5:
        text += " With fewer than 5 applications these percentages are not meaningful."
    return text


def _demo_rows():
    """Five obviously fake applications. Used by --demo and by the page."""
    return [
        {"applied_on": "2026-01-05", "status": "interview", "first_response_on": "2026-01-09",
         "company": "Example Bank", "title": "Analyst", "source": "ats", "sector": "finance"},
        {"applied_on": "2026-01-12", "status": "applied", "first_response_on": "",
         "company": "Example Council", "title": "Policy", "source": "reed", "sector": "policy"},
        {"applied_on": "2026-02-02", "status": "offer", "first_response_on": "2026-02-05",
         "company": "Example Institute", "title": "Researcher", "source": "ats", "sector": "policy"},
        {"applied_on": "2026-02-14", "status": "rejected", "first_response_on": "2026-02-20",
         "company": "Example Asset", "title": "Ops", "source": "adzuna", "sector": "finance"},
        {"applied_on": "2026-03-01", "status": "online_test", "first_response_on": "2026-03-03",
         "company": "Example Bank", "title": "Risk", "source": "", "sector": "finance"},
    ]


def run_page(db_path):
    """The Streamlit page. It only shows numbers computed above."""
    import streamlit as st

    st.set_page_config(page_title="4.11 stats", page_icon=":bar_chart:")
    st.info("PIECE 4.11 | CHAPTER 4 | see how it is going. "
            "Stand-alone piece. It is not the app. It does only this one requirement.")
    with st.expander("What this piece does / does not do"):
        st.write("It counts what has actually happened in your applications and shows the numbers.")
        st.write("It does NOT predict anything, does NOT give advice, and does NOT change any record.")

    if not Path(db_path).exists():
        st.warning("No applications database found, so this page is showing the fake demo numbers.")
        rows = _demo_rows()
    else:
        conn = sqlite3.connect("file:" + str(db_path) + "?mode=ro", uri=True)
        conn.row_factory = sqlite3.Row
        rows = [dict(r) for r in conn.execute("SELECT * FROM applications")]
        conn.close()

    st.subheader("Summary")
    st.write(summary_text(rows))

    st.subheader("Funnel")
    f = funnel(rows)
    st.dataframe(f, width="stretch")

    st.subheader("Response rate by month")
    rr = response_rate_by_month(rows)
    st.dataframe([{"month": m, "applied": v[0], "responses": v[1], "percent": v[2]}
                  for m, v in rr.items()], width="stretch")

    avg = avg_days_to_first_response(rows)
    st.subheader("Average days to first response")
    st.write(str(avg) if avg is not None else "_unknown_ (no response dates stored)")

    st.subheader("Applications per week")
    st.write(per_week(rows))

    st.subheader("By source")
    st.dataframe([{"source": k, "applications": v} for k, v in by_source(rows).items()],
                 width="stretch")

    st.subheader("No response for " + str(NO_RESPONSE_DAYS) + "+ days")
    quiet = no_response(rows)
    if quiet:
        st.dataframe(quiet, width="stretch")
    else:
        st.write("None.")


def running_in_streamlit():
    """True when this file is being run by 'streamlit run'.
    Streamlit sets up a script-run context while it executes the page."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        return get_script_run_ctx() is not None
    except Exception:
        return False


def main():
    # 'streamlit run page_stats.py' runs this file too, so open the page at
    # once instead of trying to read command line flags.
    if running_in_streamlit():
        run_page(LIVE_DB)
        return
    parser = argparse.ArgumentParser(description="PIECE 4.11 - how my applications are going.")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.demo:
        rows = _demo_rows()
        print("PIECE 4.11 --demo")
        print("Summary: " + summary_text(rows))
        print("Funnel: " + json_line(funnel(rows)))
        print("Response rate by month: " + json_line(response_rate_by_month(rows)))
        print("Average days to first response: " + str(avg_days_to_first_response(rows)))
        print("By source: " + json_line(by_source(rows)))
        print("Per week: " + json_line(per_week(rows)))
        print("No response for 21+ days: " + json_line(no_response(rows, 21, dt.date(2026, 3, 20))))
        return
    # (json_line is defined further down, before main() is called)

    if args.selftest:
        assert funnel([]) == [{"stage": s, "count": 0, "percent": 0.0} for s, _r in FUNNEL]
        one = [{"applied_on": "2026-01-01", "status": "applied"}]
        assert funnel(one)[0]["count"] == 1 and funnel(one)[0]["percent"] == 100.0
        assert funnel(one)[1]["count"] == 0

        rows = [{"applied_on": "2026-01-01", "status": "offer"},
                {"applied_on": "2026-01-02", "status": "applied"}]
        f = funnel(rows)
        assert f[0]["count"] == 2 and f[4]["count"] == 1
        assert f[4]["percent"] == 50.0

        assert response_rate_by_month([]) == {}
        rr = response_rate_by_month(rows)
        assert rr["2026-01"] == [2, 1, 50.0]

        assert avg_days_to_first_response([]) is None
        assert avg_days_to_first_response([{"applied_on": "2026-01-01",
                                            "first_response_on": "2026-01-05"}]) == 4.0
        assert avg_days_to_first_response([{"applied_on": "", "first_response_on": ""}]) is None

        assert by_source([{"source": "ats"}, {"source": ""}, {"source": "ats"}]) == {"ats": 2, "_unknown_": 1}
        assert by_sector([{}]) == {"_unknown_": 1}

        assert per_week([]) == {}
        assert list(per_week([{"applied_on": "2026-01-05"}]).values()) == [1]

        nr = no_response([{"applied_on": "2026-01-01", "status": "applied",
                           "company": "C", "title": "T"}], 21, dt.date(2026, 1, 30))
        assert nr[0]["days"] == 29
        assert no_response([{"applied_on": "2026-01-01", "status": "interview"}], 21,
                           dt.date(2026, 1, 30)) == []
        assert no_response([], 21) == []

        assert summary_text([]) == "No applications recorded yet."
        assert "5 applications" not in summary_text([{"status": "applied"}])
        assert "not meaningful" in summary_text([{"status": "applied"}] * 2)
        assert "responses" in summary_text([{"status": "acknowledged", "applied_on": "2026-01-01"}] * 6)
        print("SELFTEST PASSED")
        return

    run_page(LIVE_DB)


def json_line(obj):
    return str(obj)


if __name__ == "__main__":
    main()
