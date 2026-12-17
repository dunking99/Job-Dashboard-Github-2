"""Make jobs_unique_by_site.xlsx from jobs_unique_sectors.csv (the CSV is not touched; a CSV cannot hold sheets).

Sheet 1 "All Jobs": the full list, unchanged.
One sheet per site (named after the site): at the left a table of jobs per sector for that site, then (after 2 empty
columns) one block of columns per sector, side by side, 2 empty columns between blocks.
Blocks: the 20 sectors, "Multiple sectors" (companies with 2+ sectors from name keywords; the sector column shows which),
and "No sector".  Run with system `python` (needs openpyxl)."""
import csv
import os
import re
from collections import defaultdict

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "jobs_unique_sectors.csv")
OUT = os.path.join(HERE, "..", "jobs_unique_by_site.xlsx")
GAP = 2
MULTI, NONE = "Multiple sectors", "No sector"


def clean(v):
    return ILLEGAL_CHARACTERS_RE.sub("", v) if isinstance(v, str) else v


def block_of(sector):
    if not sector:
        return NONE
    return MULTI if " / " in sector else sector


with open(SRC, encoding="utf-8-sig", newline="") as f:
    rd = csv.reader(f)
    header = next(rd)
    rows = [[clean(c) for c in r] for r in rd]
si, seci = header.index("site"), header.index("sector")
print("rows", len(rows), "columns", len(header))

by_site = defaultdict(list)
for r in rows:
    by_site[r[si]].append(r)
sites = sorted(by_site, key=lambda s: -len(by_site[s]))
print("sites:", [(s, len(by_site[s])) for s in sites])

all_sectors = sorted({block_of(r[seci]) for r in rows} - {MULTI, NONE},
                     key=lambda s: -sum(1 for r in rows if r[seci] == s))
order = all_sectors + [MULTI, NONE]  # same block order on every sheet

wb = Workbook(write_only=True)
ws = wb.create_sheet("All Jobs")
ws.freeze_panes = "A2"
ws.append(header)
for r in rows:
    ws.append(r)

used = {"All Jobs"}
for s in sites:
    name = re.sub(r"[\[\]:*?/\\]", "-", s)[:31]
    assert name not in used, name
    used.add(name)
    jobs = by_site[s]
    blocks = defaultdict(list)
    for r in jobs:
        blocks[block_of(r[seci])].append(r)
    # summary table (left)
    summ = [["Sector", "Jobs", "% of site"]]
    for b in order:
        if blocks.get(b):
            summ.append([b, len(blocks[b]), round(100 * len(blocks[b]) / len(jobs), 1)])
    summ.append(["Total", len(jobs), 100.0])
    sw = len(summ[0])
    ncol = len(header)
    sheet = wb.create_sheet(name)
    sheet.freeze_panes = "A3"
    shown = [b for b in order if blocks.get(b)]
    # layout: table (3 cols) + gap, then each block (ncol cols) + gap
    r1 = [clean(summ[0][0]), summ[0][1], summ[0][2]] + [None] * GAP
    r2 = [None] * (sw + GAP)
    for b in shown:
        r1 += [f"{b} ({len(blocks[b]):,} jobs)"] + [None] * (ncol - 1) + [None] * GAP
        r2 += header + [None] * GAP
    sheet.append(r1)
    sheet.append(r2)
    longest = max(len(blocks[b]) for b in shown)
    for i in range(max(longest, len(summ) - 1)):
        row = (summ[i + 1] if i + 1 < len(summ) else [None] * sw) + [None] * GAP
        for b in shown:
            row += (blocks[b][i] if i < len(blocks[b]) else [None] * ncol) + [None] * GAP
        sheet.append(row)
    print(f"  {name}: {len(jobs)} jobs, {len(shown)} blocks, {sw + GAP + len(shown) * (ncol + GAP)} columns")

wb.save(OUT)
print("saved", os.path.abspath(OUT), f"{os.path.getsize(OUT) / 1e6:.0f} MB")
