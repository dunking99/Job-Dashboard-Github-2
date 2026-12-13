"""Add each company's sector (from Company_Names_By_Source_Divided_v3.xlsx) to every job in jobs_unique.csv.
Writes jobs_unique_sectors.csv. Originals are not touched. Needs openpyxl: run with system `python`."""
import csv, os
from collections import Counter
from openpyxl import load_workbook

HERE = os.path.dirname(os.path.abspath(__file__))
V3 = os.path.join(HERE, "..", "Company_Names_By_Source_Divided_v3.xlsx")
IN = os.path.join(HERE, "jobs_unique.csv")
OUT = os.path.join(HERE, "jobs_unique_sectors.csv")

ws = load_workbook(V3, read_only=True)["Companies"]
rows = ws.iter_rows(values_only=True)
hdr = list(next(rows))
ci = {h: i for i, h in enumerate(hdr)}
lookup = {}
for r in rows:
    if r[0] is None:
        continue
    sec = r[ci["Sector"]]
    lookup[str(r[0]).strip().lower()] = (
        sec or "", r[ci["Sub-sector"]] or "", r[ci["How Sorted"]] or "", r[ci["Confidence"]] or "")
print("v3 companies:", len(lookup))

n = hit = 0
by_sector = Counter()
with open(IN, encoding="utf-8-sig", newline="") as f, open(OUT, "w", encoding="utf-8-sig", newline="") as g:
    rd = csv.DictReader(f)
    wr = csv.writer(g)
    wr.writerow(rd.fieldnames + ["sector", "sub_sector", "sector_how_sorted", "sector_confidence"])
    for row in rd:
        n += 1
        got = lookup.get((row["company"] or "").strip().lower())
        if got and got[0]:
            hit += 1
            by_sector[got[0]] += 1
            extra = list(got)
        else:
            by_sector["(no sector)"] += 1
            extra = ["", "", "", ""]
        wr.writerow([row[k] for k in rd.fieldnames] + extra)

print(f"jobs {n}, with sector {hit} ({hit/n:.1%}), without {n-hit}")
for k, v in by_sector.most_common():
    print(f"  {k}: {v}")
