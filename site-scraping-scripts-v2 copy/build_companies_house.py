"""Slim the Companies House bulk CSV into companies_house.sqlite (all rows kept).
Usage: python build_companies_house.py <path to BasicCompanyDataAsOneFile csv>
Columns kept: name, number, status, category, sic1-4, post_town, key (cleaned name, indexed)."""
import csv, re, sqlite3, sys, time, os
csv.field_size_limit(10**7)
SRC = sys.argv[1]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "companies_house.sqlite")
TMP = OUT + ".tmp"
LEG = r"(limited|ltd|plc|llp|lp|inc|llc|gmbh|ag|uk|co)"

def key(n):
    n = n.lower().replace("&", " and ").replace("'", "").replace("\u2019", "")
    n = re.sub(r"[^a-z0-9]+", " ", n).strip()
    n = re.sub(r"^the ", "", n)
    while True:
        m = re.sub(r"\s" + LEG + r"$", "", n)
        if m == n: return n
        n = m

if os.path.exists(TMP): os.remove(TMP)
db = sqlite3.connect(TMP)
db.execute("CREATE TABLE companies(name TEXT, number TEXT, status TEXT, category TEXT, sic1 TEXT, sic2 TEXT, sic3 TEXT, sic4 TEXT, post_town TEXT, key TEXT)")
t0 = time.time(); n = 0; buf = []
with open(SRC, encoding="utf-8", newline="") as f:
    rd = csv.reader(f)
    h = [c.strip() for c in next(rd)]
    i = {c: h.index(c) for c in ["CompanyName","CompanyNumber","CompanyStatus","CompanyCategory","SICCode.SicText_1","SICCode.SicText_2","SICCode.SicText_3","SICCode.SicText_4","RegAddress.PostTown"]}
    for r in rd:
        if len(r) < len(h) - 5: continue
        g = lambda c: r[i[c]].strip()
        buf.append((g("CompanyName"), g("CompanyNumber"), g("CompanyStatus"), g("CompanyCategory"),
                    g("SICCode.SicText_1"), g("SICCode.SicText_2"), g("SICCode.SicText_3"), g("SICCode.SicText_4"),
                    g("RegAddress.PostTown"), key(g("CompanyName"))))
        n += 1
        if len(buf) >= 50000:
            db.executemany("INSERT INTO companies VALUES (?,?,?,?,?,?,?,?,?,?)", buf); buf = []
            if n % 500000 == 0: print(f"{n:,} rows  {time.time()-t0:.0f}s", flush=True)
if buf: db.executemany("INSERT INTO companies VALUES (?,?,?,?,?,?,?,?,?,?)", buf)
db.commit()
print(f"loaded {n:,} rows in {time.time()-t0:.0f}s; indexing...", flush=True)
db.execute("CREATE INDEX ix_key ON companies(key)"); db.commit(); db.close()
os.replace(TMP, OUT)
print(f"done {n:,} rows, {os.path.getsize(OUT)/1e6:.0f} MB, {time.time()-t0:.0f}s total")
