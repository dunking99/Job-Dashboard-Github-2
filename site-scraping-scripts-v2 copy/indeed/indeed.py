"""Indeed UK connector (uses the JobSpy library, which calls Indeed's own app API).

Usage:  python indeed.py "graduate analyst" --location "London, UK" --limit 100
Prints one line per job, saves to indeed.sqlite + indeed_jobs.csv.
Exit codes: 0 ok, 1 error, 2 blocked / nothing returned.
"""
import argparse
import json
import math
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from common import UNK, export_csv, init_db, is_known, money, save_job  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SOURCE = "indeed"
DB_FILE = os.path.join(HERE, "indeed.sqlite")
CSV_FILE = os.path.join(HERE, "indeed_jobs.csv")


def val(v):
    """pandas gives NaN/None for blanks."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    s = str(v).strip()
    return None if s in ("", "nan", "NaT", "None") else s


def build(r):
    jid = val(r.get("id")) or ""
    jid = jid.removeprefix("in-")
    lo, hi = float(val(r.get("min_amount")) or 0) or None, float(val(r.get("max_amount")) or 0) or None
    salary = money(lo, hi) if val(r.get("currency")) in (None, "GBP") else ""
    if salary and val(r.get("interval")):
        salary += " per " + {"yearly": "year", "monthly": "month", "weekly": "week", "daily": "day", "hourly": "hour"}.get(
            val(r.get("interval")), val(r.get("interval")))
    date = val(r.get("date_posted"))
    return {
        "job_id": jid, "source": SOURCE,
        "title": val(r.get("title")) or UNK, "company": val(r.get("company")) or UNK,
        "location": val(r.get("location")) or UNK, "salary": salary or UNK,
        "description": val(r.get("description")) or UNK,
        "posted_date": date[:10] if date else UNK, "closing_date": UNK,
        "job_url": val(r.get("job_url")) or UNK, "apply_url": val(r.get("job_url_direct")) or val(r.get("job_url")) or UNK,
        "raw_record": json.dumps({k: val(v) for k, v in r.items()}, ensure_ascii=False, default=str),
    }


TYPES = {"1": ("fulltime", "Full-time"), "2": ("parttime", "Part-time"), "3": ("internship", "Internship"), "4": ("contract", "Contract")}
DAYS = {"1": 1, "2": 3, "3": 7, "4": 14}


def ask(prompt):
    return input("  " + prompt + " ").strip()


def pick(prompt, options, many):
    """Show a numbered list; return the chosen keys (blank = none)."""
    print(f"\n  {prompt}")
    for k, label in options.items():
        print(f"      {k}. {label}")
    while True:
        raw = ask("Pick One / Several (e.g. 1,3) / Blank (All):" if many else "Type 1-4 (Enter = Any Time):")
        keys = [x.strip() for x in raw.replace(" ", ",").split(",") if x.strip()]
        if all(k in options for k in keys) and (many or len(keys) <= 1):
            return keys
        print("  Not a valid choice, try again.")


def questions():
    a = argparse.Namespace(preview=False, sweep=0)
    print()
    a.keywords = ask("Search Terms – One / Several Separated By Commas / Blank:")
    print()
    a.location = ask("Location – Town / City / Postcode / Blank:")
    print()
    a.radius = int(ask("Search Radius in Miles (Only Used with a Location; Blank = Indeed's Default):") or 0) if a.location else 0
    a.job_type = [TYPES[k][0] for k in pick("Job Type:", {k: v[1] for k, v in TYPES.items()}, True)]
    d = pick("Posted Within:", {"1": "Last 24 Hours", "2": "Last 3 Days", "3": "Last 7 Days", "4": "Last 14 Days"}, False)
    a.days = DAYS[d[0]] if d else 0
    print()
    a.remote = ask("Remote Jobs Only? (y/N):").lower().startswith("y")
    print()
    a.limit = int(ask("How Many Jobs Per Search? (Number, Blank = As Many As Indeed Gives, Up To About 1000):") or 1000)
    return a


def plan(a):
    terms = [t.strip() for t in (a.keywords or "").split(",") if t.strip()] or [None]
    types = a.job_type or [None]
    return [(t, jt) for t in terms for jt in types]


def show_plan(a, searches):
    names = {v[0]: v[1] for v in TYPES.values()}
    terms = ", ".join(t for t in (x.strip() for x in (a.keywords or "").split(",")) if t) or "none (every job)"
    print("\n  You are about to run:")
    print(f"      Terms:     {terms}")
    print(f"      Location:  {a.location or 'whole UK'}" + (f", within {a.radius} miles" if a.location and a.radius else ""))
    print(f"      Job type:  {', '.join(names[j] for j in a.job_type) if a.job_type else 'any'}")
    print(f"      Posted:    {'last %d day(s)' % a.days if a.days else 'any time'}" + ("   |   Remote only" if a.remote else ""))
    print(f"      Per search: up to {a.limit} jobs  ({len(searches)} search{'es' if len(searches) != 1 else ''})")


CAP = 700  # one Indeed search stops at about 800 jobs; a window this full is split in half
WINDOW = {}


def install_window_patch():
    """JobSpy only sends "posted in the last Nh". Add an end time so we can read "between 24h and 23h ago".
    ponytail: patches a private JobSpy method (python-jobspy 1.4.1); re-check after upgrading."""
    import re
    from jobspy.indeed import Indeed
    orig = Indeed._build_filters

    def patched(self):
        f = orig(self)
        if WINDOW:
            f = re.sub(r'start: "(\d+)h"', f'start: "{WINDOW["a"]}h", end: "{WINDOW["b"]}h"', f)
        return f
    Indeed._build_filters = patched


def sweep(args, scrape_jobs):
    """Read everything posted in the last --sweep days, in time windows small enough to stay under the cap."""
    install_window_patch()
    conn = None if args.preview else init_db(DB_FILE)
    stats = {"new": 0, "refreshed": 0, "n": 0, "requests": 0, "capped": 0}
    seen = set()
    t = time.time()

    def fetch(a, b, jtype):
        WINDOW.update(a=a, b=b)
        kw = dict(site_name=["indeed"], search_term=(args.keywords or "").split(",")[0].strip() or None,
                  location=args.location or None, results_wanted=1500, country_indeed="UK", verbose=0,
                  is_remote=args.remote, job_type=jtype, hours_old=a)
        if args.location and args.radius:
            kw["distance"] = args.radius
        for attempt in range(3):
            stats["requests"] += 1
            try:
                df = scrape_jobs(**kw)
                return [] if df is None else list(df.to_dict("records"))
            except Exception as e:
                print(f"  error ({a}h-{b}h): {type(e).__name__} {str(e)[:120]}; retrying", flush=True)
                time.sleep(5 * (attempt + 1))
        raise RuntimeError("Indeed kept failing (possibly blocked)")

    def save(rows):
        for r in rows:
            job = build(r)
            if not job["job_id"] or job["job_id"] in seen:
                continue
            seen.add(job["job_id"])
            stats["n"] += 1
            if conn is not None:
                status = "refreshed" if is_known(conn, SOURCE, job["job_id"]) else "new"
                save_job(conn, job)
                stats[status] += 1
            else:
                status = "preview"
            print(f"[{stats['n']}] {status} | {job['title'][:60]} | {job['company'][:30]} | {job['location'][:25]} | {job['salary']}", flush=True)

    def go(a, b, jtype=None):
        rows = fetch(a, b, jtype)
        if len(rows) >= CAP and a - b > 1:
            m = (a + b) // 2
            go(a, m, jtype)
            go(m, b, jtype)
            return
        if len(rows) >= CAP and jtype is None:  # a single hour is still full: split by job type
            print(f"  window {a}h-{b}h is full ({len(rows)}); splitting by job type", flush=True)
            stats["capped"] += 1
            for _, (code, _) in TYPES.items():
                go(a, b, code)
            return
        if len(rows) >= CAP:
            stats["capped"] += 1
            print(f"  WARNING: {a}h-{b}h {jtype} still full ({len(rows)}); some jobs missed", flush=True)
        save(rows)
        time.sleep(0.2)

    try:
        for d in range(args.sweep):
            go((d + 1) * 24, d * 24)
            print(f"-- day {d + 1}/{args.sweep} done: {stats['n']} jobs, {stats['requests']} requests, {time.time() - t:.0f}s", flush=True)
    except RuntimeError as e:
        print("ERROR:", e)
        return 2
    finally:
        if conn is not None:
            export_csv(conn, SOURCE, CSV_FILE)
    print(f"Summary: {stats['new']} new, {stats['refreshed']} refreshed, {stats['n']} unique jobs, "
          f"{stats['requests']} requests, {stats['capped']} full windows, {time.time() - t:.0f}s.")
    return 0


def main():
    p = argparse.ArgumentParser(description="Fetch Indeed UK jobs via JobSpy into indeed.sqlite. Run with no options for questions.")
    p.add_argument("keywords", nargs="?", default="", help="search terms, several separated by commas; blank = every job")
    p.add_argument("--location", default="", help="town / city / postcode; blank = whole UK")
    p.add_argument("--radius", type=int, default=0, help="miles around the location; 0 = Indeed's default")
    p.add_argument("--job-type", action="append", choices=[v[0] for v in TYPES.values()], help="repeat to include several")
    p.add_argument("--limit", type=int, default=1000, help="jobs per search (Indeed gives at most ~1000)")
    p.add_argument("--days", type=int, default=0, help="only jobs posted in the last N days (0 = any)")
    p.add_argument("--sweep", type=int, default=0, help="read everything posted in the last N days, split into time windows to get past Indeed's cap")
    p.add_argument("--remote", action="store_true", help="remote jobs only")
    p.add_argument("--preview", action="store_true", help="show jobs only; do not write to the database")
    p.add_argument("--yes", action="store_true", help="skip the Start? question")
    args = p.parse_args()
    asked = len(sys.argv) == 1 and sys.stdin.isatty()
    if asked:
        args = questions()
    searches = plan(args)
    if asked:
        show_plan(args, searches)
        if ask("Start? (Y/n):").lower().startswith("n"):
            return 0
        print()

    try:
        from jobspy import scrape_jobs
    except ImportError:
        print("ERROR: python-jobspy is not installed in this Python (pip install python-jobspy)")
        return 1
    if args.sweep:
        return sweep(args, scrape_jobs)
    t = time.time()
    rows = []
    for n, (term, jtype) in enumerate(searches, 1):
        kw = dict(site_name=["indeed"], search_term=term, location=args.location or None, results_wanted=args.limit,
                  country_indeed="UK", verbose=0, is_remote=args.remote, job_type=jtype,
                  hours_old=args.days * 24 if args.days else None)
        if args.location and args.radius:
            kw["distance"] = args.radius
        try:
            df = scrape_jobs(**kw)
        except Exception as e:
            print(f"ERROR in search {n}/{len(searches)}:", type(e).__name__, str(e)[:300])
            return 2 if "403" in str(e) or "429" in str(e) else 1
        got = [] if df is None else list(df.to_dict("records"))
        print(f"Search {n}/{len(searches)} ({term or 'any term'}, {jtype or 'any type'}): {len(got)} jobs", flush=True)
        rows += got
    if not rows:
        print("Summary: nothing returned (possibly blocked)")
        return 2

    conn = None if args.preview else init_db(DB_FILE)
    new = refreshed = dupes = 0
    seen = set()
    for i, r in enumerate(rows, 1):
        job = build(r)
        if not job["job_id"] or job["job_id"] in seen:
            dupes += 1
            continue
        seen.add(job["job_id"])
        if conn is not None:
            status = "refreshed" if is_known(conn, SOURCE, job["job_id"]) else "new"
            save_job(conn, job)
            new += status == "new"
            refreshed += status == "refreshed"
        else:
            status = "preview"
        print(f"[{i}/{len(rows)}] {status} | {job['title'][:60]} | {job['company'][:30]} | {job['location'][:25]} | {job['salary']}", flush=True)
    if conn is not None:
        export_csv(conn, SOURCE, CSV_FILE)
        print(f"Summary: {new} new, {refreshed} refreshed, {dupes} duplicates, {len(rows)} read in {time.time() - t:.0f}s.")
    else:
        print(f"Summary: preview only, {len(seen)} unique jobs, {dupes} duplicates; nothing written.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
