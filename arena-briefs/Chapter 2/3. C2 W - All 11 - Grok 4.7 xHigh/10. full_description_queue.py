"""
=====================================================================
PIECE 2.10  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Remember which shortlisted jobs need their full text fetched
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python full_description_queue.py --demo     |     python full_description_queue.py --selftest
Depends on: nothing
=====================================================================

What this piece does: keeps a queue of jobs whose advert text is only a
snippet, so another tool can fetch the full text later.

What it deliberately does NOT do: it does not visit any website, it does
not download a page, and it does not retry a blocked job by itself.
The queue lives in its own file, queue.sqlite, not in the merged list.
"""

import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent

STATUSES = ("waiting", "done", "blocked", "failed", "not_needed")


def _now():
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def _today():
    return datetime.now().strftime("%Y-%m-%d")


def connect(path):
    """Open this piece's own queue.sqlite and create the table if needed."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(file_path))
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS fetch_queue (
            merged_id TEXT PRIMARY KEY,
            url TEXT NOT NULL DEFAULT '',
            requested_on TEXT NOT NULL,
            status TEXT NOT NULL,
            attempts INTEGER NOT NULL DEFAULT 0,
            last_note TEXT NOT NULL DEFAULT '',
            text TEXT NOT NULL DEFAULT '',
            fetched_on TEXT NOT NULL DEFAULT ''
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_fetch_status ON fetch_queue(status)")
    conn.commit()
    return conn


def _usable_url(value):
    """A link we could hand to a human or another tool. Unknown is not a link."""
    if value is None:
        return ""
    text = str(value).strip()
    if text == "" or text == "_unknown_":
        return ""
    return text


def _best_url(merged_row):
    """Prefer the apply link. Fall back to the listing link."""
    apply_url = _usable_url(merged_row.get("apply_url"))
    if apply_url:
        return apply_url
    return _usable_url(merged_row.get("job_url"))


def _needs_full_text(merged_row):
    """Only an explicit 0 means the stored description is a snippet."""
    flag = merged_row.get("full_description")
    return flag in (0, "0", False)


def _row_dict(conn, merged_id):
    row = conn.execute("SELECT * FROM fetch_queue WHERE merged_id = ?", (str(merged_id),)).fetchone()
    if row is None:
        return None
    return dict(row)


def enqueue_if_needed(conn, merged_row):
    """
    Add the job if its description is only a snippet and a URL exists.
    Otherwise record not_needed. Calling this twice does not make a second row.
    A done or blocked row is left alone.
    """
    if not isinstance(merged_row, dict) or not merged_row.get("merged_id"):
        raise ValueError("merged_row needs a merged_id.")
    merged_id = str(merged_row["merged_id"])
    existing = _row_dict(conn, merged_id)
    if existing and existing["status"] in ("done", "blocked", "waiting", "failed"):
        # Do not create a duplicate, and do not quietly un-block a job.
        return existing

    url = _best_url(merged_row)
    if _needs_full_text(merged_row) and url:
        status = "waiting"
        note = ""
    else:
        status = "not_needed"
        if not _needs_full_text(merged_row):
            note = "full description already stored, or full_description was not 0"
        else:
            note = "no apply_url or job_url"

    if existing:
        conn.execute(
            """
            UPDATE fetch_queue
            SET url = ?, status = ?, last_note = ?
            WHERE merged_id = ?
            """,
            (url, status, note, merged_id),
        )
    else:
        conn.execute(
            """
            INSERT INTO fetch_queue (
                merged_id, url, requested_on, status, attempts, last_note, text, fetched_on
            ) VALUES (?, ?, ?, ?, 0, ?, '', '')
            """,
            (merged_id, url, _today(), status, note),
        )
    conn.commit()
    return _row_dict(conn, merged_id)


def next_batch(conn, n):
    """
    Hand out up to n waiting jobs. Blocked jobs are never included.
    Each job handed out has its attempt count increased by 1.
    Status stays 'waiting' until another tool calls mark_done or mark_blocked.
    """
    n = int(n)
    if n < 1:
        return []
    rows = conn.execute(
        """
        SELECT * FROM fetch_queue
        WHERE status = 'waiting'
        ORDER BY requested_on ASC, merged_id ASC
        LIMIT ?
        """,
        (n,),
    ).fetchall()
    handed = []
    for row in rows:
        conn.execute(
            "UPDATE fetch_queue SET attempts = attempts + 1, last_note = ? WHERE merged_id = ?",
            ("handed out", row["merged_id"]),
        )
        updated = _row_dict(conn, row["merged_id"])
        handed.append(updated)
    conn.commit()
    return handed


def mark_done(conn, merged_id, text):
    """Store the full text. This piece does not fetch it; another tool does."""
    if text is None:
        text = ""
    cursor = conn.execute(
        """
        UPDATE fetch_queue
        SET status = 'done', text = ?, fetched_on = ?, last_note = ''
        WHERE merged_id = ?
        """,
        (str(text), _today(), str(merged_id)),
    )
    # rowcount is this statement only. total_changes would count older inserts too.
    if cursor.rowcount == 0:
        raise ValueError("No queue row for %s." % merged_id)
    conn.commit()
    return _row_dict(conn, merged_id)


def mark_blocked(conn, merged_id, note):
    """
    A human must look at this one. next_batch will not return it again
    until reset() is called.
    """
    cursor = conn.execute(
        """
        UPDATE fetch_queue
        SET status = 'blocked', last_note = ?
        WHERE merged_id = ?
        """,
        (str(note or ""), str(merged_id)),
    )
    # rowcount is this statement only. total_changes would count older inserts too.
    if cursor.rowcount == 0:
        raise ValueError("No queue row for %s." % merged_id)
    conn.commit()
    return _row_dict(conn, merged_id)


def mark_failed(conn, merged_id, note):
    """Optional status for a fetch that failed but may be tried again later."""
    conn.execute(
        """
        UPDATE fetch_queue
        SET status = 'failed', last_note = ?
        WHERE merged_id = ?
        """,
        (str(note or ""), str(merged_id)),
    )
    conn.commit()
    return _row_dict(conn, merged_id)


def reset(conn, merged_id):
    """Put a blocked or failed job back to waiting. A human asked for this."""
    current = _row_dict(conn, merged_id)
    if current is None:
        raise ValueError("No queue row for %s." % merged_id)
    conn.execute(
        """
        UPDATE fetch_queue
        SET status = 'waiting', last_note = 'reset by human'
        WHERE merged_id = ?
        """,
        (str(merged_id),),
    )
    conn.commit()
    return _row_dict(conn, merged_id)


def stats(conn):
    """Counts by status. Every known status is present, even when the count is 0."""
    result = {status: 0 for status in STATUSES}
    rows = conn.execute("SELECT status, COUNT(*) AS n FROM fetch_queue GROUP BY status").fetchall()
    for row in rows:
        result[row["status"]] = row["n"]
    return result


def run_demo():
    folder = HERE / "demo_2_10"
    path = folder / "queue.sqlite"
    if path.exists():
        path.unlink()
    conn = connect(path)
    print("PIECE 2.10 demo - full description queue")
    print("Queue file (this piece's own file, not the merged list): " + str(path))
    samples = [
        {"merged_id": "m1", "full_description": 0, "apply_url": "https://example.invalid/m1", "job_url": ""},
        {"merged_id": "m2", "full_description": 1, "apply_url": "https://example.invalid/m2", "job_url": ""},
        {"merged_id": "m3", "full_description": 0, "apply_url": "_unknown_", "job_url": ""},
        {"merged_id": "m4", "full_description": 0, "apply_url": "", "job_url": "https://example.invalid/listing"},
    ]
    for sample in samples:
        row = enqueue_if_needed(conn, sample)
        print("enqueued %s -> %s | url %s" % (sample["merged_id"], row["status"], row["url"] or "-"))
    print("stats: " + str(stats(conn)))
    batch = next_batch(conn, 10)
    print("next batch (%s jobs). This piece did not visit any website:" % len(batch))
    for row in batch:
        print("  %s | attempts %s | %s" % (row["merged_id"], row["attempts"], row["url"]))
    print("")
    print("Assumptions:")
    print("- The queue is queue.sqlite, separate from shortlist.sqlite and merged.sqlite.")
    print("- full_description must be 0 to be queued. Anything else is not_needed.")
    print("- apply_url is used first. job_url is the fallback. _unknown_ is not a URL.")
    print("- next_batch increases attempts but leaves status as waiting.")
    print("- blocked jobs are not returned until a human calls reset.")
    print("- No web request is made by this file.")
    conn.close()


def run_selftest():
    folder = Path(tempfile.mkdtemp(prefix="piece_2_10_"))
    conn = connect(folder / "queue.sqlite")
    try:
        full = enqueue_if_needed(conn, {
            "merged_id": "full",
            "full_description": 1,
            "apply_url": "https://example.invalid/full",
        })
        assert full["status"] == "not_needed", "full description is not needed"

        no_url = enqueue_if_needed(conn, {
            "merged_id": "no-url",
            "full_description": 0,
            "apply_url": "_unknown_",
            "job_url": "",
        })
        assert no_url["status"] == "not_needed", "snippet with no url is not needed"

        needed = enqueue_if_needed(conn, {
            "merged_id": "need",
            "full_description": 0,
            "apply_url": "https://example.invalid/need",
        })
        assert needed["status"] == "waiting", "snippet with a url is waiting"
        assert needed["attempts"] == 0, "new row has no attempts yet"

        again = enqueue_if_needed(conn, {
            "merged_id": "need",
            "full_description": 0,
            "apply_url": "https://example.invalid/need",
        })
        assert again["merged_id"] == "need", "second enqueue returns the same row"
        count = conn.execute("SELECT COUNT(*) AS n FROM fetch_queue WHERE merged_id = 'need'").fetchone()["n"]
        assert count == 1, "no duplicate queue entries"

        listing_only = enqueue_if_needed(conn, {
            "merged_id": "listing",
            "full_description": 0,
            "apply_url": "",
            "job_url": "https://example.invalid/listing",
        })
        assert listing_only["status"] == "waiting", "job_url is enough"
        assert listing_only["url"] == "https://example.invalid/listing", "job_url stored"

        batch = next_batch(conn, 10)
        ids = [row["merged_id"] for row in batch]
        assert "need" in ids and "listing" in ids, "waiting jobs are returned"
        assert "full" not in ids and "no-url" not in ids, "not_needed is not returned"
        need_after = _row_dict(conn, "need")
        assert need_after["attempts"] == 1, "attempts counted"

        mark_blocked(conn, "need", "captcha, human must open it")
        blocked_batch = next_batch(conn, 10)
        assert all(row["merged_id"] != "need" for row in blocked_batch), "blocked is never returned by next_batch"
        assert _row_dict(conn, "need")["status"] == "blocked", "status stays blocked"

        reset(conn, "need")
        assert _row_dict(conn, "need")["status"] == "waiting", "reset works"
        after_reset = next_batch(conn, 10)
        assert any(row["merged_id"] == "need" for row in after_reset), "reset job is returned again"
        assert _row_dict(conn, "need")["attempts"] == 2, "attempts keep counting after reset"

        mark_done(conn, "listing", "This is the full fake advert text.")
        done = _row_dict(conn, "listing")
        assert done["status"] == "done", "mark_done sets done"
        assert done["text"].startswith("This is the full"), "mark_done stores the text"
        assert done["fetched_on"] != "", "fetched_on is set"
        assert all(row["merged_id"] != "listing" for row in next_batch(conn, 10)), "done is not returned"

        totals = stats(conn)
        assert totals["done"] == 1, "stats count done"
        assert totals["not_needed"] == 2, "stats count not_needed"
        assert set(totals) == set(STATUSES), "stats includes every status"
    except AssertionError as error:
        print("SELFTEST FAILED: " + str(error))
        sys.exit(1)
    finally:
        conn.close()
    print("SELFTEST PASSED")


def main():
    if "--selftest" in sys.argv:
        run_selftest()
    elif "--demo" in sys.argv:
        run_demo()
    else:
        print("PIECE 2.10 full-description queue. This file is one stand-alone piece, not an app.")
        print("Demo:      python full_description_queue.py --demo")
        print("Self-test: python full_description_queue.py --selftest")


if __name__ == "__main__":
    main()
