"""Local implementation of the connector contract supplied with the project."""
import csv
import html
import json
import re
import sqlite3
from pathlib import Path

UNK = "_unknown_"
CSV_COLUMNS = [
    "job_id", "source", "title", "company", "location", "salary",
    "description", "posted_date", "closing_date", "job_url", "apply_url",
    "raw_record",
]


def init_db(path):
    conn = sqlite3.connect(str(path))
    conn.execute(
        """CREATE TABLE IF NOT EXISTS jobs (
        source TEXT NOT NULL, job_id TEXT NOT NULL, title TEXT NOT NULL,
        company TEXT NOT NULL, location TEXT NOT NULL, salary TEXT NOT NULL,
        description TEXT NOT NULL, posted_date TEXT NOT NULL,
        closing_date TEXT NOT NULL, job_url TEXT NOT NULL,
        apply_url TEXT NOT NULL, raw_record TEXT NOT NULL,
        first_seen TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        last_seen TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (source, job_id))"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS api_calls (
        id INTEGER PRIMARY KEY AUTOINCREMENT, source TEXT, url TEXT,
        called_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        status INTEGER, detail TEXT)"""
    )
    conn.commit()
    return conn


def save_job(conn, job):
    missing = [key for key in CSV_COLUMNS if key not in job]
    if missing:
        raise ValueError("job is missing keys: " + ", ".join(missing))
    old = conn.execute(
        "SELECT description FROM jobs WHERE source=? AND job_id=?",
        (job["source"], job["job_id"]),
    ).fetchone()
    values = dict(job)
    if old and values["description"] == UNK and old[0] != UNK:
        values["description"] = old[0]
    columns = ", ".join(CSV_COLUMNS)
    placeholders = ", ".join("?" for _ in CSV_COLUMNS)
    updates = ", ".join(
        f"{key}=excluded.{key}" for key in CSV_COLUMNS
        if key not in ("source", "job_id")
    )
    conn.execute(
        f"""INSERT INTO jobs ({columns}) VALUES ({placeholders})
        ON CONFLICT(source, job_id) DO UPDATE SET {updates},
        last_seen=CURRENT_TIMESTAMP""",
        [values[key] for key in CSV_COLUMNS],
    )
    conn.commit()


def is_known(conn, source, job_id):
    return conn.execute(
        "SELECT 1 FROM jobs WHERE source=? AND job_id=?", (source, job_id)
    ).fetchone() is not None


def clean(html_text):
    if html_text is None:
        return ""
    text = re.sub(r"<[^>]*>", "", str(html_text))
    return re.sub(r"[ \t\r\f\v]+", " ", html.unescape(text)).strip()


def _number(value):
    if value is None or value == "":
        return None
    try:
        number = float(str(value).replace(",", "").replace("£", "").strip())
    except (TypeError, ValueError):
        return None
    return int(number) if number.is_integer() else number


def money(lo, hi, symbol="£"):
    low, high = _number(lo), _number(hi)
    if low is None and high is None:
        return ""
    if low is None:
        low = high
    if high is None:
        high = low
    def fmt(value):
        return f"{value:,.0f}" if isinstance(value, int) else f"{value:,.2f}"
    if low == high:
        return symbol + fmt(low)
    return symbol + fmt(low) + " - " + symbol + fmt(high)


def export_csv(conn, source, csv_path):
    rows = conn.execute(
        "SELECT " + ", ".join(CSV_COLUMNS) +
        " FROM jobs WHERE source=? ORDER BY job_id", (source,),
    ).fetchall()
    path = Path(csv_path)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(CSV_COLUMNS)
        writer.writerows(rows)
    return len(rows)


__all__ = [
    "init_db", "save_job", "is_known", "clean", "money", "export_csv",
    "UNK", "CSV_COLUMNS",
]
