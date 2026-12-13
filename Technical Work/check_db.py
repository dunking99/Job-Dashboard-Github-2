import sqlite3

conn = sqlite3.connect("site-scraping-scripts/totaljobs/totaljobs_jobs.sqlite")
rows = conn.execute("SELECT job_id, title, company, location, salary, posted_date, closing_date, apply_url FROM jobs WHERE source = 'prospects'").fetchall()
print(f"Total rows: {len(rows)}")
for r in rows:
    print(r)
conn.close()
