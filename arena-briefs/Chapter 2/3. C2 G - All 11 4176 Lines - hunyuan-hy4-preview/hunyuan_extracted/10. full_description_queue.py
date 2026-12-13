"""
=====================================================================
PIECE 2.10  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: remember which jobs need their full text
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python full_description_queue.py --demo     |     python full_description_queue.py --selftest
Depends on: nothing
=====================================================================
"""
BANNER = "PIECE 2.10 | CHAPTER 2: FILTERING AND SHORTLISTING | remember which jobs need their full text"
UNKNOWN = "_unknown_"
STATUSES = ("waiting", "done", "blocked", "failed", "not_needed")

import datetime
import sqlite3
import sys
import tempfile
from pathlib import Path


def open_queue(path):
    """Open this piece's own queue file. No web requests are made, ever."""
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("CREATE TABLE IF NOT EXISTS fetch_queue ("
                 "merged_id TEXT PRIMARY KEY, url TEXT, requested_on TEXT, status TEXT, "
                 "attempts INTEGER, last_note TEXT, text TEXT, fetched_on TEXT)")
    conn.commit()
    return conn


def _url(row):
    for key in ("apply_url", "job_url"):
        value = str(row.get(key) or "").strip()
        if value and value != UNKNOWN:
            return value
    return ""


def enqueue_if_needed(conn, merged_row):
    """Queue only snippet-only jobs with a URL. Everything else is 'not_needed'."""
    row = dict(merged_row or {})
    mid = str(row.get("merged_id") or UNKNOWN)
    today = datetime.date.today().isoformat()
    full = int(row.get("full_description") or 0)
    url = _url(row)
    needed = full == 0 and bool(url)
    status = "waiting" if needed else "not_needed"
    note = "snippet only; full text requested" if needed else (
        "already has a full description" if full else "no URL to fetch")
    cur = conn.execute("INSERT OR IGNORE INTO fetch_queue VALUES (?,?,?,?,?,?,?,?)",
                       (mid, url, today, status, 0, note, "", ""))
    conn.commit()
    existing = conn.execute("SELECT status FROM fetch_queue WHERE merged_id=?", (mid,)).fetchone()
    outcome = status if cur.rowcount else "already queued as " + existing["status"]
    print("enqueue", mid, "->", outcome, "|", note)
    return outcome


def next_batch(conn, n):
    """Return up to n waiting jobs and count one attempt each. Blocked is never returned."""
    rows = conn.execute("SELECT * FROM fetch_queue WHERE status='waiting' "
                        "ORDER BY requested_on, merged_id LIMIT ?", (int(n),)).fetchall()
    for row in rows:
        conn.execute("UPDATE fetch_queue SET attempts = attempts + 1 WHERE merged_id=?",
                     (row["merged_id"],))
    conn.commit()
    print("next_batch:", len(rows), "jobs handed out; each gained one attempt")
    result = []
    for r in rows:
        item = dict(r)
        item["attempts"] = r["attempts"] + 1
        result.append(item)
    return result


def mark_done(conn, merged_id, text):
    """The other tool calls this after it has fetched the page and checked it."""
    today = datetime.date.today().isoformat()
    conn.execute("UPDATE fetch_queue SET status='done', text=?, fetched_on=?, last_note=? "
                 "WHERE merged_id=?", (str(text or ""), today, "fetched and stored", merged_id))
    conn.commit()
    print("mark_done:", merged_id, "| text length", len(str(text or "")))


def mark_blocked(conn, merged_id, note):
    """A human verification page stopped us. Never retried automatically."""
    conn.execute("UPDATE fetch_queue SET status='blocked', last_note=? WHERE merged_id=?",
                 (str(note or "human check needed"), merged_id))
    conn.commit()
    print("mark_blocked:", merged_id, "| a human must reset it")


def reset(conn, merged_id):
    """Only a human call puts a blocked job back in the queue."""
    conn.execute("UPDATE fetch_queue SET status='waiting', attempts=0, last_note=? "
                 "WHERE merged_id=?", ("human reset", merged_id))
    conn.commit()
    print("reset:", merged_id, "-> waiting, attempts back to 0")


def stats(conn):
    out = {s: 0 for s in STATUSES}
    for row in conn.execute("SELECT status, COUNT(*) AS n FROM fetch_queue GROUP BY status"):
        out[row["status"]] = row["n"]
    out["total"] = sum(out[s] for s in STATUSES)
    return out


def demo():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    folder = Path(tempfile.mkdtemp(prefix="_demo_2_10_", dir=Path(__file__).resolve().parent))
    path = folder / "queue.sqlite"
    conn = open_queue(path)
    print("Queue file:", path.name, "(this piece's own file, not shortlist.sqlite)")
    enqueue_if_needed(conn, {"merged_id": "snip1", "full_description": 0,
                             "apply_url": "https://example.invalid/apply"})
    enqueue_if_needed(conn, {"merged_id": "snip2", "full_description": 0,
                             "job_url": "https://example.invalid/job/2"})
    enqueue_if_needed(conn, {"merged_id": "full1", "full_description": 1,
                             "apply_url": "https://example.invalid/apply"})
    enqueue_if_needed(conn, {"merged_id": "nourl", "full_description": 0})
    enqueue_if_needed(conn, {"merged_id": "snip1", "full_description": 0,
                             "apply_url": "https://example.invalid/apply"})
    print("stats:", stats(conn))
    first = next_batch(conn, 1)
    print("batch one:", [(r["merged_id"], r["attempts"]) for r in first])
    mark_blocked(conn, first[0]["merged_id"], "CAPTCHA shown; a human must look")
    print("blocked job is not returned:", [r["merged_id"] for r in next_batch(conn, 5)])
    reset(conn, first[0]["merged_id"])
    second = next_batch(conn, 5)
    print("batch two:", [(r["merged_id"], r["attempts"]) for r in second])
    mark_done(conn, "snip2", "Full fake description supplied by the other tool.")
    print("final stats:", stats(conn))
    conn.close()
    import shutil
    shutil.rmtree(folder)
    print("Removed the temporary demo folder. No web requests were made.")


def selftest():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    checks = 0
    def check(ok, name):
        nonlocal checks
        assert ok, "FAILED: " + name
        checks += 1
    folder = Path(tempfile.mkdtemp(prefix="_selftest_2_10_", dir=Path(__file__).resolve().parent))
    try:
        conn = open_queue(folder / "queue.sqlite")
        check(enqueue_if_needed(conn, {"merged_id": "full", "full_description": 1,
                                       "apply_url": "https://example.invalid/a"}) == "not_needed",
              "full description is not needed")
        check(enqueue_if_needed(conn, {"merged_id": "nourl", "full_description": 0}) == "not_needed",
              "no URL is not needed")
        check(enqueue_if_needed(conn, {"merged_id": "s1", "full_description": 0,
                                       "apply_url": "https://example.invalid/a"}) == "waiting",
              "snippet with URL is queued")
        check(enqueue_if_needed(conn, {"merged_id": "s1", "full_description": 0,
                                       "job_url": "https://example.invalid/b"}).startswith("already"),
              "no duplicate queue entries")
        check(conn.execute("SELECT COUNT(*) FROM fetch_queue WHERE merged_id='s1'").fetchone()[0] == 1,
              "one row per job")
        enqueue_if_needed(conn, {"merged_id": "s2", "full_description": 0,
                                 "job_url": "https://example.invalid/b"})
        batch = next_batch(conn, 1)
        check(len(batch) == 1 and batch[0]["merged_id"] == "s1", "next_batch returns waiting only")
        check(batch[0]["attempts"] == 1, "attempt counted")
        again = next_batch(conn, 5)
        check(any(r["merged_id"] == "s1" and r["attempts"] == 2 for r in again),
              "second attempt counted")
        mark_blocked(conn, "s1", "login needed; human must check")
        check(conn.execute("SELECT status FROM fetch_queue WHERE merged_id='s1'").fetchone()[0]
              == "blocked", "blocked status stored")
        check(all(r["merged_id"] != "s1" for r in next_batch(conn, 10)),
              "blocked is never returned automatically")
        reset(conn, "s1")
        check(conn.execute("SELECT status, attempts FROM fetch_queue WHERE merged_id='s1'").fetchone()
              == ("waiting", 0), "reset works")
        check(any(r["merged_id"] == "s1" for r in next_batch(conn, 10)), "reset job returns")
        mark_done(conn, "s2", "A full, fake description.")
        row = conn.execute("SELECT status, text, fetched_on FROM fetch_queue WHERE merged_id='s2'").fetchone()
        check(row[0] == "done" and row[1] == "A full, fake description." and len(row[2]) == 10,
              "mark_done stores text and ISO date")
        s = stats(conn)
        check(s["total"] == 4 and s["not_needed"] == 2, "stats count every row")
        check(s["blocked"] == 0 and s["done"] == 1, "stats by status")
        check(conn.execute("SELECT COUNT(*) FROM fetch_queue").fetchone()[0] == 4,
              "queue remains readable and no row was deleted")
        conn.close()
    finally:
        import shutil
        shutil.rmtree(folder)
    print(f"SELFTEST PASSED ({checks} checks)")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--demo" in sys.argv:
        demo()
    else:
        print(BANNER)
        print("This is a library file. Use --demo or --selftest, or call its functions.")
        print("It never makes a web request: another tool fetches and calls mark_done.")

# Assumptions
# - This piece owns queue.sqlite, separate from shortlist.sqlite.
# - "not_needed" is a stored status, not a deleted row.
# - next_batch counts one attempt per hand-out; reset sets attempts back to 0.
# - A blocked job is never retried automatically; a human must call reset.
# - No web requests, no CAPTCHA handling and no credential handling live here.
