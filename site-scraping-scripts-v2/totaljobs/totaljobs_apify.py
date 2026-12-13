import json
import os
import sqlite3
from apify_client import ApifyClient

# --- Configuration ---
# Get a free API token at https://console.apify.com/account/integrations
APIFY_TOKEN = os.environ.get("APIFY_TOKEN", "YOUR_APIFY_TOKEN") 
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

def upsert_job(conn, item):
    # Map Apify output fields to our database schema
    job_id = str(item.get("id", ""))
    if not job_id:
        return
        
    conn.execute("""
        INSERT INTO jobs (job_id, source, title, company, location, salary, description, posted_date, closing_date, job_url, apply_url, raw_record)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source, job_id) DO UPDATE SET
            title=excluded.title, company=excluded.company, location=excluded.location,
            salary=excluded.salary, description=excluded.description, posted_date=excluded.posted_date,
            closing_date=excluded.closing_date, job_url=excluded.job_url, apply_url=excluded.apply_url,
            raw_record=excluded.raw_record
    """, (
        job_id,
        "totaljobs",
        item.get("title", ""),
        item.get("company_name", ""),
        item.get("location", ""),
        item.get("salary_text", ""),
        item.get("description", ""),
        item.get("posted_at_text", ""),
        item.get("expires_at", ""),
        item.get("job_url", ""),
        item.get("apply_url", ""),
        json.dumps(item) # Save the untouched JSON record
    ))
    conn.commit()

def main():
    if APIFY_TOKEN == "YOUR_APIFY_API_TOKEN_HERE":
        print("ERROR: Please set your Apify API token first.")
        print("You can get one for free at: https://console.apify.com/account/integrations")
        print("Then replace 'YOUR_APIFY_API_TOKEN_HERE' in this script, or set it as an environment variable.")
        return

    client = ApifyClient(APIFY_TOKEN)
    conn = init_db()

    print("Starting Apify Totaljobs Scraper...")
    print("This may take a minute or two as Apify fetches the data...")

    # Input for the ParseBird Totaljobs Scraper
    run_input = {
        "query": "graduate finance",
        "location": "london",
        "maxResults": 50  # Cap the results to keep costs low (adjust as needed)
    }

    # Run the actor and wait for it to finish
    run = client.actor("parsebird/totaljobs-scraper").call(run_input=run_input)
    
    if not run:
        print("Failed to start the actor. Check your Apify token.")
        return

    dataset_id = run.get("defaultDatasetId")
    if not dataset_id:
        print("No dataset found in the run.")
        return

    print(f"Scrape complete! Fetching results from dataset: {dataset_id}")

    total_jobs_found = 0
    for item in client.dataset(dataset_id).iterate_items():
        upsert_job(conn, item)
        total_jobs_found += 1
        if total_jobs_found % 10 == 0:
            print(f"  Saved {total_jobs_found} jobs to database...")

    print("\n--- Run summary ---")
    print(f"Job records written/updated: {total_jobs_found}")
    print(f"Database: {DB_PATH}")
    conn.close()

if __name__ == "__main__":
    main()
