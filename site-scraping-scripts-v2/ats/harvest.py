"""Find Workday employers from apply links already stored by other connectors, test them, keep UK jobs.

Workday has no public employer list, but job boards (TARGETjobs, Totaljobs, Unihub...) store apply links like
https://barclays.wd3.myworkdayjobs.com/External_Career_Site_Barclays/job/...  The host and first path part give
the slug  tenant/wdN/site.  Each slug is tested with the Workday fetcher in ats.py; UK employers are stored in
ats.sqlite and every outcome goes in `slug_status` (platform 'workday'), so re-runs skip tested slugs.

    python harvest.py            # test newly found slugs
    python harvest.py --list     # only print what was found
    python harvest.py --retest   # test every slug again
"""
import argparse
import glob
import os
import re
import sqlite3
from datetime import date

import requests

import ats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINK = re.compile(r"https?://([A-Za-z0-9-]+)[.](wd\d+)[.]myworkdayjobs[.]com/(?:[a-z]{2}-[A-Z]{2}/)?([A-Za-z0-9_-]+)")


NAMES = {  # tenant -> proper name, where the stored company field is a job board or a code
    "barclays": "Barclays", "lbg": "Lloyds Banking Group", "mmc": "Marsh McLennan", "pru": "Prudential",
    "ukgrantt": "Grant Thornton", "forvismazarsuk": "Forvis Mazars", "cc": "Chanel", "ig": "IG",
    "jj": "Johnson & Johnson", "globalhr": "RTX", "spgi": "S&P Global", "hpe": "HPE", "hp": "HP",
    "ngc": "Northrop Grumman", "awg": "Anglian Water", "td": "TD Bank", "cmegroup": "CME Group",
    "gevernova": "GE Vernova", "geaerospace": "GE Aerospace", "fca": "FCA", "lseg": "LSEG", "mufgub": "MUFG",
    "bailliegifford": "Baillie Gifford", "hyperiongrp": "Howden", "pg": "Procter & Gamble", "jll": "JLL",
    "mbda": "MBDA", "rollsroyce": "Rolls-Royce", "fticonsulting": "FTI Consulting", "ssctech": "SS&C",
    "relx": "RELX", "sonyglobal": "Sony", "frontiereconomics": "Frontier Economics", "knightfrank": "Knight Frank",
}


def nice(tenant, name):
    if tenant in NAMES:
        return NAMES[tenant]
    if name and tenant[:4].lower() in name.lower().replace(" ", ""):
        return name
    return tenant.title()


def harvest():
    """Return {slug: company name} from every other connector's database."""
    found = {}
    for f in glob.glob(os.path.join(ROOT, "**", "*.sqlite"), recursive=True):
        if os.path.abspath(f) == os.path.abspath(ats.DB_FILE):
            continue
        try:
            c = sqlite3.connect(f"file:{f}?mode=ro", uri=True)
            rows = c.execute("SELECT company, job_url, apply_url, raw_record FROM jobs "
                             "WHERE job_url LIKE '%myworkdayjobs%' OR apply_url LIKE '%myworkdayjobs%' "
                             "OR raw_record LIKE '%myworkdayjobs%'").fetchall()
            c.close()
        except sqlite3.Error:
            continue
        for company, *texts in rows:
            for t in texts:
                for tenant, cluster, site in LINK.findall(t or ""):
                    found.setdefault(f"{tenant}/{cluster}/{site}", nice(tenant, company if company != ats.UNK else ""))
    return found


def main():
    ap = argparse.ArgumentParser(description="Harvest and test Workday slugs.")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--retest", action="store_true")
    ap.add_argument("--delay", type=float, default=0.3)
    args = ap.parse_args()
    found = harvest()
    print(f"{len(found)} Workday slugs found in stored links.", flush=True)
    if args.list:
        for s, n in sorted(found.items()):
            print(f"  {s}  ({n})")
        return
    conn = ats.init()
    conn.execute("CREATE TABLE IF NOT EXISTS slug_status (platform TEXT, slug TEXT, name TEXT, status TEXT, "
                 "feed_total INTEGER, uk_total INTEGER, checked TEXT, PRIMARY KEY (platform, slug))")
    done = {s for (s,) in conn.execute("SELECT slug FROM slug_status WHERE platform='workday'")}
    todo = [(s, n) for s, n in sorted(found.items()) if args.retest or s not in done]
    for i, (slug, name) in enumerate(todo, 1):
        try:
            known = {j for (j,) in conn.execute("SELECT job_id FROM jobs WHERE job_id LIKE ?", (f"workday:{slug}:%",))}
            jobs, total = ats.workday(slug, known, args.delay)
            status = "uk" if jobs else "empty" if total == 0 else "no_uk"
        except requests.HTTPError as e:
            status, jobs, total = ("dead" if e.response is not None and e.response.status_code in (404, 422) else "error"), [], 0
        except Exception:
            status, jobs, total = "error", [], 0
        if status == "uk":
            ats.store_jobs(conn, name, "workday", slug, jobs, total, known)
        conn.execute("INSERT OR REPLACE INTO slug_status VALUES (?,?,?,?,?,?,?)",
                     ("workday", slug, name, status, total, len(jobs), date.today().isoformat()))
        conn.commit()
        print(f"[{i}/{len(todo)}] {name} ({slug}): feed {total}, UK {len(jobs)} -> {status}", flush=True)
    print(f"\nRows in ats.sqlite: {ats.export_csv(conn)} (CSV rewritten)")
    conn.close()


if __name__ == "__main__":
    main()
