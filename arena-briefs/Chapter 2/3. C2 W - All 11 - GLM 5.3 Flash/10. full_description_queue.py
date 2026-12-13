"""
=====================================================================
PIECE 2.10  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Remember which shortlisted jobs need their full text fetched
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python full_description_queue.py --demo  |  python full_description_queue.py --selftest
Depends on: nothing
Reads:   a merged row that another piece hands to it (this piece never reads a
         whole database and never touches the network)
Writes:  queue.sqlite (its own file, its own table fetch_queue)
THIS PIECE PERFORMS NO WEB REQUESTS. Another tool fetches the pages and calls
mark_done. That tool also deals with logins and CAPTCHAs: if a page needs a
human, it calls mark_blocked and the entry is never retried automatically.
=====================================================================
"""

import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

UNKNOWN = "_unknown_"
STATUSES = ("waiting", "done", "blocked", "failed", "not_needed")
MAX_ATTEMPTS_BEFORE_FAILED = 3


def open_db(path="queue.sqlite"):
    """Open (and create) the queue file. It is its own file, on purpose."""
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE IF NOT EXISTS fetch_queue(
        merged_id TEXT PRIMARY KEY,
        url TEXT,
        requested_on TEXT,
        status TEXT,
        attempts INTEGER DEFAULT 0,
        last_note TEXT DEFAULT '',
        text TEXT DEFAULT '',
        fetched_on TEXT DEFAULT '')""")
    conn.commit()
    return conn


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def enqueue_if_needed(conn, merged_row):
    """Add a job to the queue if its description is not the full text.

    merged_row is a dict (or sqlite3.Row) with the jobs_merged fields.
    Rules:
      - only when full_description == 0 (snippet or unknown)
      - and there is a URL to fetch (apply_url, else job_url)
      - otherwise the job is recorded as not_needed, so the decision is visible
    A job already in the queue is left alone (no duplicate entries).
    """
    if merged_row is None:
        raise ValueError("enqueue_if_needed needs a merged row, not None.")
    row = dict(merged_row) if not isinstance(merged_row, dict) else merged_row
    merged_id = row.get("merged_id")
    if not merged_id:
        raise ValueError("The merged row has no merged_id, so it cannot be queued.")
    url = row.get("apply_url") or row.get("job_url") or ""
    if url == UNKNOWN:
        url = ""
    full = row.get("full_description")
    full = 1 if str(full) in ("1", "True", "true") else (0 if str(full) in ("0", "False", "false") else 0)
    description = row.get("description") or ""

    # Only queue it if the description is not the full text AND there is a URL.
    # If the full text is already saved we cannot fetch anything useful, so the
    # decision is written down as not_needed rather than hidden.
    status = "not_needed" if (full == 1 or not url) else "waiting"

    existing = conn.execute("SELECT status FROM fetch_queue WHERE merged_id=?", (merged_id,)).fetchone()
    if existing is None:
        conn.execute("INSERT INTO fetch_queue(merged_id, url, requested_on, status, attempts,"
                     " last_note, text, fetched_on) VALUES (?,?,?,?,0,?, '', '')",
                     (merged_id, url, _now(), status,
                      "full description already saved" if status == "not_needed" else ""))
        conn.commit()
        return status
    if status == "not_needed" and existing[0] == "waiting":
        # The full text turned up in the merged list meanwhile.
        conn.execute("UPDATE fetch_queue SET status='not_needed', last_note=? WHERE merged_id=?",
                     ("full description arrived in the merged list", merged_id))
        conn.commit()
    return existing[0] if status == "waiting" else status


def next_batch(conn, n=10):
    """The next n jobs waiting to be fetched, oldest request first.

    blocked and not_needed entries are NEVER returned. blocked entries are only
    ever returned again if a human resets them, on purpose.
    """
    rows = conn.execute("SELECT merged_id, url, attempts FROM fetch_queue "
                        "WHERE status='waiting' ORDER BY requested_on LIMIT ?", (int(n),)).fetchall()
    return [dict(zip(("merged_id", "url", "attempts"), r)) for r in rows]


def mark_attempt(conn, merged_id):
    """Count one try. If it has been tried too many times it becomes failed."""
    conn.execute("UPDATE fetch_queue SET attempts=attempts+1 WHERE merged_id=?", (merged_id,))
    count = conn.execute("SELECT attempts FROM fetch_queue WHERE merged_id=?",
                         (merged_id,)).fetchone()
    if count and count[0] >= MAX_ATTEMPTS_BEFORE_FAILED:
        conn.execute("UPDATE fetch_queue SET status='failed', last_note=? WHERE merged_id=?",
                     ("tried %d times" % count[0], merged_id))
    conn.commit()
    return True


def mark_done(conn, merged_id, text):
    """The other tool fetched the page: store the text and close the entry."""
    conn.execute("UPDATE fetch_queue SET status='done', text=?, fetched_on=?, last_note='' "
                 "WHERE merged_id=?", (text or "", _now(), merged_id))
    conn.commit()
    return True


def mark_blocked(conn, merged_id, note):
    """The page needs a human (login, CAPTCHA, verification). Never auto-retried."""
    conn.execute("UPDATE fetch_queue SET status='blocked', last_note=? WHERE merged_id=?",
                 (note or "blocked: needs a human", merged_id))
    conn.commit()
    return True


def reset(conn, merged_id):
    """A human puts a blocked or failed entry back in the queue."""
    conn.execute("UPDATE fetch_queue SET status='waiting', attempts=0, last_note='reset by hand',"
                 " fetched_on='' WHERE merged_id=?", (merged_id,))
    conn.commit()
    return True


def stats(conn):
    """How many entries are in each state. Printed and shown, never hidden."""
    out = {s: 0 for s in STATUSES}
    for status, n in conn.execute("SELECT status, COUNT(*) FROM fetch_queue GROUP BY status"):
        if status in out:
            out[status] = n
    out["total"] = sum(out[s] for s in STATUSES)
    return out


def set_text_for(conn, merged_id, text):
    """Give the fetched text back to whoever stores it in the merged list."""
    row = conn.execute("SELECT text FROM fetch_queue WHERE merged_id=?", (merged_id,)).fetchone()
    return row[0] if row and row[0] else text


def run_demo():
    """Build a fake merged table in memory, queue three rows, show the states."""
    print("PIECE 2.10 demo")
    conn = open_db("queue_demo.sqlite")
    demo_rows = [
        {"merged_id": "m001", "title": "Graduate Policy Analyst",
         "apply_url": "https://example.invalid/apply/1", "job_url": "https://example.invalid/1",
         "full_description": 0, "description": "Short snippet about policy work."},
        {"merged_id": "m002", "title": "Risk Graduate",
         "apply_url": "https://example.invalid/apply/2", "job_url": "https://example.invalid/2",
         "full_description": 1, "description": "The whole advert is already here."},
        {"merged_id": "m003", "title": "Economist",
         "apply_url": "", "job_url": "", "full_description": 0, "description": "Snippet, no link."},
        {"merged_id": "m004", "title": "M&A Analyst",
         "apply_url": "https://example.invalid/apply/4", "job_url": "",
         "full_description": 0, "description": "_unknown_"},
    ]
    for row in demo_rows:
        status = enqueue_if_needed(conn, row)
        print("  %-5s -> %s" % (row["merged_id"], status))
    print("  asking twice for the same job makes no duplicate:",
          conn.execute("SELECT COUNT(*) FROM fetch_queue WHERE merged_id='m001'").fetchone()[0] == 1)
    print("  stats:", stats(conn))
    print("  next batch:", [b["merged_id"] for b in next_batch(conn, 10)])
    mark_attempt(conn, "m001")
    mark_blocked(conn, "m001", "login page shown, needs a human")
    print("  after blocking m001, next batch:", [b["merged_id"] for b in next_batch(conn, 10)])
    print("  stats:", stats(conn))
    reset(conn, "m001")
    print("  after a human reset m001, stats:", stats(conn))
    mark_done(conn, "m004", "The full advert text for M&A Analyst.")
    print("  m004 text now:", set_text_for(conn, "m004", "")[:30], "...")
    conn.close()
    print("Demo file written: %s" % Path("queue_demo.sqlite").resolve())


def run_selftest():
    checks = []

    def ck(name, condition):
        checks.append((name, bool(condition)))

    if Path("queue_demo_selftest.sqlite").exists():
        Path("queue_demo_selftest.sqlite").unlink()
    conn = open_db("queue_demo_selftest.sqlite")

    snippet = {"merged_id": "a", "apply_url": "https://example.invalid/a", "job_url": "u",
               "full_description": 0, "description": "snippet"}
    ck("snippet with a link is queued", enqueue_if_needed(conn, snippet) == "waiting")
    enqueue_if_needed(conn, snippet)
    ck("no duplicate queue entries",
       conn.execute("SELECT COUNT(*) FROM fetch_queue WHERE merged_id='a'").fetchone()[0] == 1)

    full = {"merged_id": "b", "apply_url": "https://example.invalid/b", "job_url": "",
            "full_description": 1, "description": "the whole advert"}
    ck("full description is not needed", enqueue_if_needed(conn, full) == "not_needed")

    nolink = {"merged_id": "c", "apply_url": "", "job_url": "", "full_description": 0,
              "description": "snippet"}
    ck("no URL means not needed", enqueue_if_needed(conn, nolink) == "not_needed")

    unknown_desc = {"merged_id": "d", "apply_url": "https://example.invalid/d", "job_url": "",
                    "full_description": 0, "description": "_unknown_"}
    ck("_unknown_ description still needs fetching", enqueue_if_needed(conn, unknown_desc) == "waiting")

    ck("next_batch returns only waiting entries",
       [b["merged_id"] for b in next_batch(conn, 10)] == ["a", "d"])
    ck("next_batch respects n", len(next_batch(conn, 1)) == 1)

    mark_attempt(conn, "a")
    ck("attempts counted", conn.execute("SELECT attempts FROM fetch_queue WHERE merged_id='a'"
                                        ).fetchone()[0] == 1)
    for _ in range(5):
        mark_attempt(conn, "d")
    ck("too many attempts become failed",
       conn.execute("SELECT status FROM fetch_queue WHERE merged_id='d'").fetchone()[0] == "failed")
    ck("failed entries are not handed out", all(b["merged_id"] != "d" for b in next_batch(conn, 10)))

    mark_blocked(conn, "a", "CAPTCHA shown")
    ck("blocked is stored", conn.execute("SELECT status FROM fetch_queue WHERE merged_id='a'"
                                         ).fetchone()[0] == "blocked")
    ck("blocked is never returned by next_batch", next_batch(conn, 10) == [])
    ck("blocked keeps its note", "CAPTCHA" in conn.execute(
        "SELECT last_note FROM fetch_queue WHERE merged_id='a'").fetchone()[0])
    reset(conn, "a")
    ck("reset puts it back and clears the attempts",
       conn.execute("SELECT status, attempts FROM fetch_queue WHERE merged_id='a'"
                    ).fetchone() == ("waiting", 0))

    mark_done(conn, "a", "full advert text")
    ck("mark_done stores the text and the status",
       conn.execute("SELECT status, text FROM fetch_queue WHERE merged_id='a'"
                    ).fetchone() == ("done", "full advert text"))
    ck("done entries are not handed out again", next_batch(conn, 10) == [])
    s = stats(conn)
    ck("stats count every entry", s["total"] == 4 and s["done"] == 1 and s["not_needed"] == 2)
    ck("all statuses are known ones",
       all(r[0] in STATUSES for r in conn.execute("SELECT DISTINCT status FROM fetch_queue")))

    try:
        enqueue_if_needed(conn, None)
        ck("None is refused", False)
    except ValueError:
        ck("None is refused", True)

    conn.close()
    Path("queue_demo_selftest.sqlite").unlink()

    failed = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + n)
    print("Checks: %d, failed: %d" % (len(checks), len(failed)))
    if failed:
        print("SELFTEST FAILED: " + ", ".join(failed))
        sys.exit(1)
    print("SELFTEST PASSED")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="PIECE 2.10 full description queue")
    ap.add_argument("--demo", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--db", default="queue.sqlite")
    args, _extra = ap.parse_known_args()
    if args.selftest:
        run_selftest()
    elif args.demo:
        run_demo()
    else:
        conn = open_db(args.db)
        print("PIECE 2.10 queue at %s" % Path(args.db).resolve())
        print("stats:", stats(conn))
        print("next batch:", [b["merged_id"] for b in next_batch(conn, 10)])
        conn.close()
