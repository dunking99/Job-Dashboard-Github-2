"""Build jobs_browse.sqlite (the table the browse dashboard reads) from jobs_unique_sectors.csv.
Run again after jobs_unique_sectors.csv changes.  Needs only the standard library."""
import csv
import os
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "jobs_unique_sectors.csv")
DB = os.path.join(HERE, "jobs_browse.sqlite")
MULTI, NONE = "Multiple sectors", "No sector"

if os.path.exists(DB):
    os.remove(DB)
con = sqlite3.connect(DB)
con.execute("""CREATE TABLE jobs(site TEXT, job_id TEXT, company TEXT, title TEXT, location TEXT, salary TEXT,
               posted_date TEXT, closing_date TEXT, job_url TEXT, sector TEXT, sub_sector TEXT, sector_block TEXT)""")
n = 0
with open(SRC, encoding="utf-8-sig", newline="") as f:
    batch = []
    for r in csv.DictReader(f):
        sec = r["sector"]
        block = NONE if not sec else (MULTI if " / " in sec else sec)
        batch.append((r["site"], r["job_id"], r["company"], r["title"], r["location"], r["salary"], r["posted_date"],
                      r["closing_date"], r["job_url"], sec, r["sub_sector"], block))
        n += 1
con.executemany("INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", batch)
con.execute("CREATE INDEX ix_site_block ON jobs(site, sector_block)")
con.execute("CREATE INDEX ix_block ON jobs(sector_block)")
con.commit()
con.close()
import uk_filter  # adds the `uk` column (UK / Not UK / Unclear) from the location text

uk_filter.apply(DB, verbose=False)
print(n, "jobs ->", DB, f"{os.path.getsize(DB) / 1e6:.0f} MB")
