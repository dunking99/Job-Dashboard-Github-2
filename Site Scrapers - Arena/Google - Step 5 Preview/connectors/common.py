"""common.py - shared helpers for the personal job-finder connectors.

Every connector (workable.py, smartrecruiters.py, ...) does:

    import sys, os
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    import common

Provided here:
    UNK                      "_unknown_"
    CSV_COLUMNS              the 12 contract columns, in order
    init_db(path)            sqlite3 connection, creates jobs + api_calls
    save_job(conn, job)      upsert on (source, job_id); commits; True if new
    is_known(conn, s, id)    bool
    clean(html_text)         HTML -> plain text (paragraph/list breaks kept)
    money(lo, hi, symbol)    "GBP 30,000 - 35,000" style text, "" when unknown
    export_csv(conn, s, p)   writes the CSV, returns the row count
    log_api_call(...)        optional audit row in api_calls

Safety rule built into save_job: a stored value is never replaced by
"_unknown_" or by "" (an empty date).  A re-run that only reads a list page
therefore cannot wipe a description or a salary that an earlier run fetched.
"""

import csv
import html as _html
import re
import sqlite3
from datetime import datetime, timezone

UNK = "_unknown_"

CSV_COLUMNS = [
    "job_id", "source", "title", "company", "location", "salary",
    "description", "posted_date", "closing_date", "job_url", "apply_url",
    "raw_record",
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    job_id        TEXT NOT NULL,
    source        TEXT NOT NULL,
    title         TEXT,
    company       TEXT,
    location      TEXT,
    salary        TEXT,
    description   TEXT,
    posted_date   TEXT,
    closing_date  TEXT,
    job_url       TEXT,
    apply_url     TEXT,
    raw_record    TEXT,
    first_seen    TEXT,
    last_seen     TEXT,
    closed        INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (source, job_id)
);
CREATE INDEX IF NOT EXISTS jobs_source_idx ON jobs(source);
CREATE TABLE IF NOT EXISTS api_calls (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    ts      TEXT,
    source  TEXT,
    method  TEXT,
    url     TEXT,
    status  INTEGER,
    note    TEXT
);
"""


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def init_db(path):
    """Open (creating if needed) the sqlite database at `path`."""
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    conn.commit()
    return conn


def is_known(conn, source, job_id):
    row = conn.execute(
        "SELECT 1 FROM jobs WHERE source=? AND job_id=?", (source, job_id)
    ).fetchone()
    return row is not None


def _known(value):
    return value is not None and str(value).strip() not in ("", UNK)


def save_job(conn, job):
    """Insert or update one job.  Returns True when the row was new.

    Raises ValueError when a contract key is missing.
    """
    missing = [c for c in CSV_COLUMNS if c not in job]
    if missing:
        raise ValueError("job dict is missing contract keys: %s" % ", ".join(missing))
    source = job["source"]
    job_id = job["job_id"]
    if not source or not job_id:
        raise ValueError("job dict needs a non-empty source and job_id")
    stamp = now_iso()
    row = conn.execute(
        "SELECT * FROM jobs WHERE source=? AND job_id=?", (source, job_id)
    ).fetchone()
    if row is None:
        values = {}
        for col in CSV_COLUMNS:
            val = job[col]
            values[col] = "" if val is None else val
        conn.execute(
            "INSERT INTO jobs (%s, first_seen, last_seen, closed) VALUES (%s,?,?,0)"
            % (", ".join(CSV_COLUMNS), ", ".join(["?"] * len(CSV_COLUMNS))),
            [values[c] for c in CSV_COLUMNS] + [stamp, stamp],
        )
        conn.commit()
        return True
    sets = []
    params = []
    for col in CSV_COLUMNS:
        if col in ("job_id", "source"):
            continue
        new = job[col]
        if new is None:
            new = ""
        old = row[col]
        if col == "raw_record":
            final = new if str(new).strip() else (old or "")
        elif _known(new):
            final = new
        elif _known(old):
            final = old          # never downgrade a known value to unknown
        else:
            final = new
        sets.append("%s=?" % col)
        params.append(final)
    sets.append("last_seen=?")
    params.append(stamp)
    sets.append("closed=0")
    params.extend([source, job_id])
    conn.execute(
        "UPDATE jobs SET %s WHERE source=? AND job_id=?" % ", ".join(sets), params
    )
    conn.commit()
    return False


def log_api_call(conn, source, method, url, status, note=""):
    conn.execute(
        "INSERT INTO api_calls (ts, source, method, url, status, note) VALUES (?,?,?,?,?,?)",
        (now_iso(), source, method, url, status, note),
    )
    conn.commit()


# --------------------------------------------------------------------------- #
# text helpers
# --------------------------------------------------------------------------- #

_BLOCK_END = re.compile(
    r"(?is)</\s*(p|div|li|ul|ol|tr|h[1-6]|br|section|article|blockquote|table|"
    r"thead|tbody|tfoot|dl|dt|dd|figcaption)\s*>"
)
_TAG = re.compile(r"(?s)<[^>]*>")
_SPACES = re.compile(r"[ \t\r\f\v\u00a0]+")


def clean(html_text):
    """Strip HTML to plain text.  Paragraph and list ends become newlines."""
    if html_text is None:
        return ""
    text = str(html_text)
    text = _BLOCK_END.sub("\n", text)
    text = _TAG.sub(" ", text)
    text = _html.unescape(text)
    text = _TAG.sub(" ", text)          # tags revealed by unescaping
    text = text.replace("\u00a0", " ")
    lines = [_SPACES.sub(" ", line).strip() for line in text.split("\n")]
    out = []
    for line in lines:
        if line == "":
            if out and out[-1] != "":
                out.append("")
            continue
        out.append(line)
    while out and out[0] == "":
        out.pop(0)
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out)


def money(lo, hi, symbol="\u00a3"):
    """'GBP 30,000 - 35,000', 'GBP 30,000' or '' when both are unknown."""
    def fmt(value):
        if value is None:
            return ""
        raw = str(value).strip().replace(",", "")
        if raw == "":
            return ""
        try:
            num = float(raw)
        except ValueError:
            return ""
        if num == int(num):
            return "{:,}".format(int(num))
        return "{:,.2f}".format(num)

    low = fmt(lo)
    high = fmt(hi)
    if not low and not high:
        return ""
    if low and high:
        if low == high:
            return "%s%s" % (symbol, low)
        return "%s%s - %s%s" % (symbol, low, symbol, high)
    return "%s%s" % (symbol, low or high)


def export_csv(conn, source, csv_path):
    """Write all stored jobs for `source` to `csv_path`; returns the row count."""
    cols = ", ".join(CSV_COLUMNS)
    rows = conn.execute(
        "SELECT %s FROM jobs WHERE source=? ORDER BY job_id" % cols, (source,)
    ).fetchall()
    with open(csv_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(CSV_COLUMNS)
        for row in rows:
            writer.writerow(["" if row[c] is None else row[c] for c in CSV_COLUMNS])
    return len(rows)


def row_to_job(row):
    """Turn a sqlite row into a contract job dict."""
    return {c: ("" if row[c] is None else row[c]) for c in CSV_COLUMNS}
