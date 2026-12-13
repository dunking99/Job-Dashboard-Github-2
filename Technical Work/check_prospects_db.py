import sqlite3

conn = sqlite3.connect("site-scraping-scripts/totaljobs/totaljobs_jobs.sqlite")
rows = conn.execute("SELECT job_id, title, company, rowid FROM jobs WHERE source = 'prospects' ORDER BY rowid ASC LIMIT 10").fetchall()
print(f"Total rows fetched: {len(rows)}")
for r in rows:
    print(r)
total = conn.execute("SELECT COUNT(*) FROM jobs WHERE source = 'prospects'").fetchone()[0]
print(f"Total in database: {total}")
conn.close()
