"""Contract-compatible local copy of Alex's common.py (used by connector selftests)."""
import csv
import html
import json
import re
import sqlite3
from decimal import Decimal, InvalidOperation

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
        job_id TEXT NOT NULL, source TEXT NOT NULL, title TEXT NOT NULL,
        company TEXT NOT NULL, location TEXT NOT NULL, salary TEXT NOT NULL,
        description TEXT NOT NULL, posted_date TEXT NOT NULL,
        closing_date TEXT NOT NULL, job_url TEXT NOT NULL, apply_url TEXT NOT NULL,
        raw_record TEXT NOT NULL, PRIMARY KEY (source, job_id))"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS api_calls (
        id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT, called_at TEXT,
        status INTEGER)"""
    )
    conn.commit()
    return conn


def save_job(conn, job):
    values = [job[k] for k in CSV_COLUMNS]
    placeholders = ",".join("?" for _ in CSV_COLUMNS)
    updates = ",".join(f"{k}=excluded.{k}" for k in CSV_COLUMNS if k not in ("source", "job_id"))
    conn.execute(
        f"INSERT INTO jobs ({','.join(CSV_COLUMNS)}) VALUES ({placeholders}) "
        f"ON CONFLICT(source,job_id) DO UPDATE SET {updates}", values,
    )
    conn.commit()


def is_known(conn, source, job_id):
    row = conn.execute(
        "SELECT 1 FROM jobs WHERE source=? AND job_id=?", (source, job_id)
    ).fetchone()
    return row is not None


def clean(html_text):
    if html_text is None:
        return ""
    text = re.sub(r"(?is)<(script|style)\b[^>]*>.*?</\1>", "", str(html_text))
    text = re.sub(r"(?s)<[^>]+>", "", text)
    return html.unescape(text).strip()


def _money_number(value):
    if value is None or value == "":
        return None
    try:
        number = Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, AttributeError):
        return None
    if number == number.to_integral():
        return f"{int(number):,}"
    return f"{number:,.2f}"


def money(lo, hi, symbol="£"):
    low, high = _money_number(lo), _money_number(hi)
    if low is None and high is None:
        return ""
    if low is None:
        return symbol + high
    if high is None or low == high:
        return symbol + low
    return f"{symbol}{low} - {symbol}{high}"


def export_csv(conn, source, csv_path):
    rows = conn.execute(
        f"SELECT {','.join(CSV_COLUMNS)} FROM jobs WHERE source=? ORDER BY job_id",
        (source,),
    ).fetchall()
    with open(csv_path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(CSV_COLUMNS)
        writer.writerows(rows)
    return len(rows)
