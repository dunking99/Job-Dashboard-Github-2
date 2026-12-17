"""Step 1 of the Bright Network apply-link chain.

Builds the Bright Network "interstitial" apply link for every job in
brightnetwork.sqlite. Makes NO requests to any website. Reads the database
read-only and writes a new CSV; the database is not changed.

The link pattern was observed on 22 Nov 2026 on the RSM Tax Graduate job:
  https://www.brightnetwork.co.uk/interstitial?type=job_apply&job_id=<id>&client=<company>&user_id=<..>&user_d_id=<..>
user_id and user_d_id belong to the logged-in user, so they are NOT stored
here. They are added when the links are used (step 2).

Run:  python -X utf8 build_apply_links.py
"""
import csv
import sqlite3
import urllib.parse as up
from pathlib import Path

HERE = Path(__file__).parent
DB = HERE / "brightnetwork.sqlite"
OUT = HERE / "brightnetwork_apply_links.csv"
BASE = "https://www.brightnetwork.co.uk/interstitial?"

con = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
rows = con.execute("SELECT job_id, company, title, job_url FROM jobs ORDER BY job_id").fetchall()

n_ok = n_nocompany = 0
with open(OUT, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.writer(f)
    w.writerow(["job_id", "company", "title", "job_url", "apply_link_without_user_ids", "note"])
    for job_id, company, title, job_url in rows:
        if not company or company == "_unknown_":
            w.writerow([job_id, company, title, job_url, "", "no company name stored: link not built"])
            n_nocompany += 1
            continue
        q = up.urlencode({"type": "job_apply", "job_id": job_id, "client": company})
        w.writerow([job_id, company, title, job_url, BASE + q, ""])
        n_ok += 1

print(f"jobs in database: {len(rows)}")
print(f"links built:      {n_ok}")
print(f"no company name:  {n_nocompany}")
print(f"written to:       {OUT}")
