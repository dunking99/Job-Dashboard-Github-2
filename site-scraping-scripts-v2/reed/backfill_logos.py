"""One-off: add logo_id to raw_record for Reed rows saved before reed.py captured it."""
import json
import os
import sqlite3

from reed import DB_PATH, fetch_logo_id

conn = sqlite3.connect(DB_PATH)
rows = conn.execute("SELECT job_id, job_url, raw_record FROM jobs WHERE source = 'reed'").fetchall()

by_employer = {}
updated = 0
for job_id, job_url, raw in rows:
    record = json.loads(raw)
    if record.get("logo_id"):
        continue
    employer_id = record.get("detail", {}).get("employerId") or record.get("search", {}).get("employerId")
    if employer_id not in by_employer:
        by_employer[employer_id] = fetch_logo_id(job_url)
        print(f"employer {employer_id}: logo {by_employer[employer_id]}")
    record["logo_id"] = by_employer[employer_id]
    conn.execute("UPDATE jobs SET raw_record = ? WHERE source = 'reed' AND job_id = ?", (json.dumps(record), job_id))
    updated += 1

conn.commit()
conn.close()
print(f"Updated {updated} rows")
