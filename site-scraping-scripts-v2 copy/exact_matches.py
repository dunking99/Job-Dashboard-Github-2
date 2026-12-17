"""Find jobs that are EXACTLY the same: identical company, title and closing date (raw text, no cleaning).

READ-ONLY: opens jobs_all.sqlite read-only, changes nothing. Writes only a log:
  exact_matches_log.csv   one line per job in a matching group (group number, kind, site, job id, company, title, closing date, link)
Rows are left out of matching if company, title or closing date is unknown ('', '_unknown_'):
two unknowns being "equal" would be a guess.
Run:  python exact_matches.py
"""
import collections
import csv
import os
import sqlite3

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "jobs_all.sqlite")
LOG = os.path.join(HERE, "exact_matches_log.csv")


def known(v):
    return v is not None and v.strip() not in ("", "_unknown_")


def main():
    db = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
    total = 0
    eligible = collections.Counter()
    buckets = collections.defaultdict(list)   # (company, title, closing) -> [(site, job_id, url)]
    # one pass over the table; only the small columns are read into memory
    for site, job_id, company, title, closing, url in db.execute(
            "SELECT site, job_id, company, title, closing_date, job_url FROM jobs_all"):
        total += 1
        if known(company) and known(title) and known(closing):
            eligible[site] += 1
            buckets[(company, title, closing)].append((site, job_id, url))
    print(f"Rows in jobs_all: {total:,}")
    print(f"Rows with company, title AND closing date all known (the only ones that can be matched): {sum(eligible.values()):,}")
    print("  by site:", ", ".join(f"{s} {n:,}" for s, n in eligible.most_common()))

    groups = {k: v for k, v in buckets.items() if len(v) > 1}
    rows_in = sum(len(v) for v in groups.values())
    print(f"\nGroups of 2 or more identical jobs: {len(groups):,}")
    print(f"Rows inside those groups: {rows_in:,}   (extra copies if each group became one job: {rows_in - len(groups):,})")
    sizes = collections.Counter(len(v) for v in groups.values())
    print("Group sizes (rows per group: number of groups):", dict(sorted(sizes.items())))

    cross = within = 0
    pairs = collections.Counter()
    same_site_rows = collections.Counter()
    with open(LOG, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["group", "kind", "site", "job_id", "company", "title", "closing_date", "job_url"])
        for n, ((company, title, closing), members) in enumerate(sorted(groups.items()), 1):
            sites = sorted({m[0] for m in members})
            if len(sites) > 1:
                kind = "different sources"
                cross += 1
                pairs[" + ".join(sites)] += 1
            else:
                kind = "same source"
                within += 1
                same_site_rows[sites[0]] += len(members)
            for site, job_id, url in sorted(members):
                w.writerow([n, kind, site, job_id, company, title, closing, url])

    print(f"\nGroups whose copies are on DIFFERENT sources: {cross:,}")
    print(f"Groups whose copies are all on the SAME source: {within:,}")
    print("\nMost common site combinations (different-source groups):")
    for k, v in pairs.most_common(10):
        print(f"  {v:>6,}  {k}")
    print("\nSame-source groups, rows by site:")
    for k, v in same_site_rows.most_common():
        print(f"  {v:>6,}  {k}")
    print(f"\nLog written: {LOG}")


if __name__ == "__main__":
    main()
