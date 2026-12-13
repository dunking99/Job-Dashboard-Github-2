"""Match Unsorted company names to Companies House (companies_house.sqlite) and give a sector.
Read-only on the Divided workbook; writes ../Companies_House_Match_Results.xlsx.
Run with system python (needs openpyxl):  python -X utf8 match_companies_house.py
Rules: Active only; key must be unique (or all candidates map to the same sector);
legal ending (llp/plc) used as tie-break; vague SIC codes ignored; majority vote over SIC 1-4,
tie -> sector of SIC 1 if it is one of the tied sectors, else ambiguous."""
import re, sqlite3, collections, openpyxl, os, random

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "companies_house.sqlite")
XL = os.path.join(HERE, "..", "Old Versions", "Company Names and Sectors", "Company_Names_By_Source_Divided.xlsx")
OUT = os.path.join(HERE, "..", "Companies_House_Match_Results.xlsx")
LEG = r"(limited|ltd|plc|llp|lp|inc|llc|gmbh|ag|uk|co)"

def key(n):
    n = n.lower().replace("&", " and ").replace("'", "").replace("’", "")
    n = re.sub(r"[^a-z0-9]+", " ", n).strip()
    n = re.sub(r"^the ", "", n)
    while True:
        m = re.sub(r"\s" + LEG + r"$", "", n)
        if m == n: return n
        n = m

# --- SIC (5-digit code or 2-digit division) -> sector -------------------------------------------
VAGUE = {"64209", "64205", "64203", "64202", "64201", "64204", "70100", "82990", "74990", "74909", "96090",
         "98000", "98100", "98200", "99999", "99000", "82110", "82190", "64303", "64304", "64305", "64306",
         "81100", "82200", "82911", "82912", "82920", "82301", "82302", "82911"}
CODE = {  # exact 5-digit overrides
    "69201": "Finance", "69202": "Finance", "69203": "Finance", "70221": "Finance", "94920": "Politics & Policy",
    "74100": "Media & Arts", "74201": "Media & Arts", "74202": "Media & Arts", "74203": "Media & Arts", "74209": "Media & Arts",
    "94110": "Charity", "94120": "Charity", "94910": "Charity", "94990": "Charity",
    "96020": "Beauty, Leisure & Sport", "96040": "Beauty, Leisure & Sport",
    "91011": "Public Sector", "91012": "Public Sector", "91020": "Public Sector", "91030": "Public Sector", "91040": "Public Sector",
    "81210": "Cleaning", "81221": "Cleaning", "81222": "Cleaning", "81229": "Cleaning", "81299": "Cleaning",
    "66300": "Finance",
}
DIV = {}
def setdiv(rng, s):
    for d in rng: DIV[f"{d:02d}"] = s
setdiv(range(5, 10), "Energy & Utilities"); setdiv(range(10, 34), "Manufacturing & Engineering")
setdiv(range(35, 40), "Energy & Utilities"); setdiv(range(41, 44), "Trades & Construction")
setdiv(range(45, 48), "Retail & Wholesale"); setdiv(range(49, 54), "Transport & Logistics")
setdiv(range(55, 57), "Food & Hospitality"); setdiv(range(58, 61), "Media & Arts")
setdiv(range(61, 64), "Tech"); setdiv(range(64, 67), "Finance"); setdiv([68], "Property")
setdiv([69], "Legal"); setdiv(range(70, 74), "Professional Services"); setdiv([74], "Professional Services")
setdiv([75], "Health"); setdiv([21], "Health"); setdiv([78], "Recruitment"); setdiv([79], "Food & Hospitality")
setdiv([81], "Cleaning"); setdiv([84], "Public Sector"); setdiv([85], "Education & Childcare")
setdiv([86], "Health"); setdiv([87, 88], "Social Care"); setdiv([90], "Media & Arts"); setdiv([91], "Media & Arts")
setdiv([93], "Beauty, Leisure & Sport"); setdiv([94], "Charity")
# 01-04 agriculture, 77 rental, 80 security, 82 business support, 95 repair, 97-99 households: no sector (left out)

def sic_sector(text):
    m = re.match(r"\s*(\d{5})", text or "")
    if not m: return None
    c = m.group(1)
    if c in VAGUE: return None
    return CODE.get(c) or DIV.get(c[:2])

def company_sector(sics):
    secs = [sic_sector(s) for s in sics]
    real = [s for s in secs if s]
    if not real: return None, "no usable SIC"
    cnt = collections.Counter(real).most_common()
    top = [s for s, c in cnt if c == cnt[0][1]]
    if len(top) == 1: return top[0], "ok"
    if secs and secs[0] in top: return secs[0], "tie -> SIC 1"
    return None, "SIC codes disagree"

def main():
    wb = openpyxl.load_workbook(XL, read_only=True)
    rows = [(r[0], r[1] or 0) for r in wb["Unsorted"].iter_rows(min_row=2, values_only=True) if r[0]]
    db = sqlite3.connect(DB)
    res = []
    for name, tot in rows:
        k = key(name)
        out = dict(name=name, rows=tot, result="", sector="", mtype="", chname="", sics="", n=0)
        if len(k) <= 2:
            out["result"] = "skipped (name too short)"; res.append(out); continue
        cands = db.execute("select name,category,sic1,sic2,sic3,sic4 from companies where key=? and status='Active'", (k,)).fetchall()
        out["n"] = len(cands)
        if not cands:
            out["result"] = "no match"; res.append(out); continue
        tl = name.lower()
        if len(cands) > 1:  # tie-break by legal form
            if re.search(r"\bllp\b", tl): f = [c for c in cands if "limited liability partnership" in c[1].lower()]
            elif re.search(r"\bplc\b", tl): f = [c for c in cands if "public limited" in c[1].lower()]
            else: f = []
            if f: cands = f
        secs = {}
        for c in cands:
            s, why = company_sector([x for x in c[2:6] if x])
            secs[c[0]] = (s, why, c)
        distinct = {v[0] for v in secs.values()}
        first = next(iter(secs.values()))[2]
        out["chname"] = first[0]; out["sics"] = " | ".join(x for x in first[2:6] if x)
        if len(cands) > 1 and len(distinct) > 1:
            out["result"] = "ambiguous (several companies, different sectors)"; res.append(out); continue
        s = next(iter(distinct))
        if not s:
            out["result"] = "matched, no usable sector (%s)" % next(iter(secs.values()))[1]; res.append(out); continue
        out["sector"] = s
        out["result"] = "sorted"
        exact = name.strip().upper() == first[0].upper()
        out["mtype"] = ("exact name" if exact else "after stripping") + (" (1 of %d)" % len(cands) if len(cands) > 1 else "")
        res.append(out)
    # report
    def rep(sub, label):
        c = collections.Counter(r["result"].split(" (")[0] for r in sub)
        t = sum(r["rows"] for r in sub); st = sum(r["rows"] for r in sub if r["result"] == "sorted")
        print(f"\n{label}: {len(sub)} names, {t:,} job rows")
        for k, v in c.most_common(): print(f"  {k}: {v}")
        print(f"  sorted names carry {st:,} job rows ({100*st/max(t,1):.0f}%)")
    rep(res[:1000], "TOP 1,000"); rep(res, "ALL")
    sc = collections.Counter(r["sector"] for r in res if r["sector"])
    print("\nSector split (all sorted names):")
    for s, n in sc.most_common(): print(f"  {s}: {n}")
    o = openpyxl.Workbook(); ws = o.active; ws.title = "All Results"
    ws.append(["Company", "Job Rows", "Result", "Sector", "Match Type", "Companies House Name", "SIC Codes", "Candidates"])
    for r in res: ws.append([r["name"], r["rows"], r["result"], r["sector"], r["mtype"], r["chname"], r["sics"], r["n"]])
    for col, w in zip("ABCDEFGH", [40, 10, 40, 26, 24, 40, 90, 10]): ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"
    sorted_ = [r for r in res if r["result"] == "sorted"]
    random.seed(7)
    w2 = o.create_sheet("30 Random Matches")
    w2.append(["Company", "Job Rows", "Sector", "Match Type", "Companies House Name", "SIC Codes", "Right? (fill in)"])
    for r in random.sample(sorted_, min(30, len(sorted_))): w2.append([r["name"], r["rows"], r["sector"], r["mtype"], r["chname"], r["sics"], ""])
    for col, w in zip("ABCDEFG", [40, 10, 26, 24, 40, 90, 16]): w2.column_dimensions[col].width = w
    o.save(OUT); print("\nsaved", os.path.abspath(OUT))

if __name__ == "__main__":
    main()
