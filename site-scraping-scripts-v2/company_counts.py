"""Count every different company name in jobs_all.sqlite and how many rows each has per site.

Two names count as the same company only if they differ in capital letters (and spaces at the very start/end).
Nothing else is cleaned: "Amazon Ltd" and "Amazon" stay separate.
Rows with company unknown ('', '_unknown_') are counted separately, not given a row.
READ-ONLY on jobs_all.sqlite. Writes Company_Names_By_Source.xlsx (one level up, in the project folder).
Run (needs openpyxl, which the system Python has):  python company_counts.py
"""
import collections
import os
import sqlite3

from openpyxl import Workbook

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "jobs_all.sqlite")
OUT = os.path.join(os.path.dirname(HERE), "Company_Names_By_Source.xlsx")


def main():
    db = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
    sites = [r[0] for r in db.execute("SELECT site FROM jobs_all GROUP BY site ORDER BY COUNT(*) DESC")]
    per_site = collections.defaultdict(collections.Counter)    # key -> {site: n}
    spellings = collections.defaultdict(collections.Counter)   # key -> {written form: n}
    unknown = collections.Counter()
    total = 0
    for site, company in db.execute("SELECT site, company FROM jobs_all"):
        total += 1
        name = (company or "").strip()
        if name in ("", "_unknown_"):
            unknown[site] += 1
            continue
        key = name.lower()
        per_site[key][site] += 1
        spellings[key][name] += 1

    rows = []
    for key, counts in per_site.items():
        shown = spellings[key].most_common(1)[0][0]   # the spelling used most often
        rows.append((shown, sum(counts.values()), [counts.get(s, 0) for s in sites]))
    rows.sort(key=lambda r: (-r[1], r[0].lower()))

    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Companies")
    ws.append(["Company", "Total Rows"] + sites)
    for name, n, by_site in rows:
        ws.append([name, n] + by_site)
    wb.save(OUT)

    known = sum(r[1] for r in rows)
    print(f"Rows in jobs_all: {total:,}")
    print(f"Rows with a known company: {known:,}   unknown: {sum(unknown.values()):,}")
    print(f"DIFFERENT COMPANY NAMES (case-insensitive): {len(rows):,}")
    print("Unknown company by site:", ", ".join(f"{s} {n:,}" for s, n in unknown.most_common()))
    print("Top 10:", "; ".join(f"{n} ({t:,})" for n, t, _ in rows[:10]))
    print("Saved:", OUT)


if __name__ == "__main__":
    main()
