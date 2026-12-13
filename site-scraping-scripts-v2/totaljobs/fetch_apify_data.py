import json
import sqlite3
from apify_client import ApifyClient

# --- Configuration ---
# ⚠️ PASTE YOUR NEW APIFY TOKEN HERE (after rotating it!)
APIFY_TOKEN = "YOUR_APIFY_TOKEN" 
DATASET_ID = "qJ0JQ0lAqc33J1eiR"
DB_PATH = "totaljobs_jobs.sqlite"

def init_db(path=DB_PATH):
    conn = sqlite3.connect(path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS jobs (
            job_id        TEXT NOT NULL,
            source        TEXT NOT NULL DEFAULT 'totaljobs',
            title         TEXT,
            company       TEXT,
            location      TEXT,
            salary        TEXT,
            description   TEXT,
            posted_date   TEXT,
            closing_date  TEXT,
            job_url       TEXT,
            apply_url     TEXT,
            raw_record    TEXT NOT NULL,
            PRIMARY KEY (source, job_id)
        )
    """)
    conn.commit()
    return conn

def main():
    if APIFY_TOKEN == "YOUR_NEW_TOKEN_HERE":
        print("WARNING: You must replace 'YOUR_NEW_TOKEN_HERE' with your actual (new) Apify API token.")
        return

    print(f"Connecting to Apify dataset: {DATASET_ID}...")
    client = ApifyClient(APIFY_TOKEN)
    conn = init_db()

    count = 0
    for item in client.dataset(DATASET_ID).iterate_items():
        # Extract the correct fields based on the JSON you provided
        job_id = str(item.get("jobKey", ""))
        if not job_id:
            continue
            
        title = item.get("title", "")
        company = item.get("company", "")
        location = item.get("location", "")
        salary = item.get("salaryText", "")
        description = item.get("textSnippet", "") # textSnippet is the short description
        posted_date = item.get("datePosted", "")
        closing_date = item.get("validThrough", "")
        job_url = item.get("url", "")
        apply_url = item.get("url", "") # Totaljobs handles the redirect
        
        conn.execute("""
            INSERT INTO jobs (job_id, source, title, company, location, salary, description, posted_date, closing_date, job_url, apply_url, raw_record)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(source, job_id) DO UPDATE SET
                title=excluded.title, company=excluded.company, location=excluded.location,
                salary=excluded.salary, description=excluded.description, posted_date=excluded.posted_date,
                closing_date=excluded.closing_date, job_url=excluded.job_url, apply_url=excluded.apply_url,
                raw_record=excluded.raw_record
        """, (
            job_id, "totaljobs", title, company, location, salary, description,
            posted_date, closing_date, job_url, apply_url, json.dumps(item)
        ))
        count += 1
        
    conn.commit()
    conn.close()
    print(f"\n--- Run summary ---")
    print(f"Successfully downloaded and saved {count} jobs to {DB_PATH}")

if __name__ == "__main__":
    main()
