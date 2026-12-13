"""Mark duplicate jobs in jobs_all.sqlite. NEVER changes jobs_all.sqlite (opened read-only).

Writes:
  jobs_dedup.sqlite      table job_groups: one row per job (site, source, job_id, group_id, tier, keep, winner...)
  jobs_unique.csv        the jobs that are kept (8 columns, utf-8-sig)
  dedupe_check.xlsx      samples of each tier so a person can check them by eye
Run:  python dedupe.py        (system python: needs openpyxl for the check sheet)

A group is made by union of these rules (strongest first):
  link      same job link / apply link after removing tracking parameters
  cross     same company + same title + same place, in DIFFERENT sources
  repeat    same company + same title + same place, same source, AND the descriptions are the
            same (first 300 chars, both 100+ chars). If descriptions differ or are short, they are
            NOT grouped (could be separate vacancies, e.g. the same pub job at 5 branches).
Winner of a group: Employer feed > Reed > graduate board > general board > aggregator, then longest description.
Closing date is NOT used as a key (136k of 224k are unknown and eFinancialCareers uses 2050-01-01).
"""
import collections, csv, hashlib, os, re, sqlite3, sys, unicodedata
from urllib.parse import urlsplit, parse_qsl

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "jobs_all.sqlite")
OUT = os.path.join(HERE, "jobs_dedup.sqlite")
CSV = os.path.join(HERE, "jobs_unique.csv")
XLS = os.path.join(HERE, "dedupe_check.xlsx")
MERGED = os.path.join(HERE, "companies_merged.xlsx")

RANK = {"Employer ATS": 1, "SmartRecruiters": 1, "Workable": 1, "Reed": 2,
        "TARGETjobs": 3, "Bright Network": 3, "Milkround": 3, "Prospects": 3, "UniHub": 3, "StudentJob": 3,
        "CharityJob": 3, "Civil Service Jobs": 3, "W4MP": 3, "Totaljobs": 3,
        "Indeed": 4, "eFinancialCareers": 4, "CV-Library": 4, "LinkedIn": 4, "Jooble (website)": 5,
        "Jooble (API)": 6, "Adzuna": 7}
DROP_PARAMS = {"source", "ref", "gh_src", "lever-source", "se", "adref", "fbclid", "gclid", "src", "trk", "refid",
               "trackingid", "campaign", "medium", "from", "tracking", "sid", "s", "v", "vjk", "tk", "referrer", "midtoken"}
MAX_LINK_SHARE = 8   # a link shared by more than this many rows is a landing page, not a job
SUFFIX = {"ltd", "limited", "plc", "llp", "lp", "inc", "incorporated", "corp", "corporation", "co", "company",
          "gmbh", "ag", "sa", "sas", "llc", "pte", "uk", "bv", "nv", "se", "kgaa", "mbh"}
CODES = re.compile(r"\b(m\s*/\s*[wf]\s*/\s*[dx]|[wmf]\s*/\s*[wmf]\s*/\s*[dx]|h\s*/\s*f|f\s*/\s*h|gn)\b")
GENERIC_PLACE = {"", "uk", "united kingdom", "england", "remote", "eng", "gb", "unknown", "_unknown_"}


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def words(s):
    s = strip_accents(s or "").casefold().replace("&", " and ")
    return re.sub(r"[^a-z0-9]+", " ", s).split()


def norm_company(c):
    w = words(c)
    if w and w[0] == "the":
        w = w[1:]
    while len(w) > 1 and w[-1] in SUFFIX:
        w = w[:-1]
    return " ".join(w)


def norm_title(t):
    t = CODES.sub(" ", strip_accents(t or "").casefold())
    return " ".join(words(t))


def norm_place(p):
    p = strip_accents(p or "").casefold().strip()
    if p in ("_unknown_",):
        return ""
    first = re.split(r"[,(;/]", p)[0].strip()
    first = re.sub(r"^(greater|central|city of)\s+", "", first)
    first = re.sub(r"[^a-z ]+", "", first).strip()
    return "" if first in GENERIC_PLACE else first


def url_key(u):
    if not u or u == "_unknown_" or not u.startswith("http"):
        return ""
    p = urlsplit(u)
    host = p.netloc.casefold().removeprefix("www.")
    q = "&".join(f"{k.lower()}={v}" for k, v in sorted(parse_qsl(p.query)) if not k.lower().startswith("utm_") and k.lower() not in DROP_PARAMS)
    return f"{host}{p.path.rstrip('/')}?{q}" if (p.path.strip("/") or q) else ""


def desc_key(d):
    d = " ".join(words(d))
    return hashlib.sha1(d[:300].encode()).hexdigest() if len(d) >= 100 else ""


class UF:
    def __init__(self, n):
        self.p = list(range(n))

    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        a, b = self.find(a), self.find(b)
        if a != b:
            self.p[b] = a


def company_map():
    """norm company key -> canonical norm key, from the AI-reviewed company merge of 6 Nov."""
    m = {}
    try:
        import openpyxl
        wb = openpyxl.load_workbook(MERGED, read_only=True)
        for r in wb["Merged - After AI review"].iter_rows(min_row=2, values_only=True):
            if r[0] and r[2]:
                canon = norm_company(r[0])
                for name in str(r[2]).split(" || "):
                    m[norm_company(name)] = canon
    except Exception as e:  # keep going without it
        print("company merge list not used:", e)
    return m


def main():
    db = sqlite3.connect("file:" + DB.replace("\\", "/") + "?mode=ro", uri=True)
    cmap = company_map()
    print("AI-merged company spellings:", len(cmap))
    jobs = []   # (site, source, job_id, ncomp, ntitle, nplace, ukey1, ukey2, dkey, dlen, rank)
    for site, source, jid, title, comp, loc, ju, au, desc in db.execute(
            "SELECT site, source, job_id, title, company, location, job_url, apply_url, description FROM jobs_all"):
        nc = norm_company(comp) if comp and comp != "_unknown_" else ""
        nc = cmap.get(nc, nc)
        jobs.append((site, source, jid, nc, norm_title(title), norm_place(loc), url_key(ju), url_key(au),
                     desc_key(desc), len(desc or ""), RANK.get(site, 5)))
    n = len(jobs)
    print(f"read {n:,} jobs")
    uf = UF(n)
    reason = [set() for _ in range(n)]
    # rule 1: same link (job_url or apply_url), different rows
    byurl = collections.defaultdict(list)
    for i, j in enumerate(jobs):
        for k in {j[6], j[7]}:
            if k:
                byurl[k].append(i)
    for k, ids in byurl.items():
        if 1 < len(ids) <= MAX_LINK_SHARE:
            for i in ids[1:]:
                uf.union(ids[0], i)
            for i in ids:
                reason[i].add("link")
    # rules 2-3: company + title + place buckets
    bykey = collections.defaultdict(list)
    for i, j in enumerate(jobs):
        if j[3] and j[4] and j[5]:
            bykey[(j[3], j[4], j[5])].append(i)
    for ids in bykey.values():
        if len(ids) < 2:
            continue
        sites = {jobs[i][0] for i in ids}
        if len(sites) > 1:
            # cross-source: join every row to the first row of a different source
            first = ids[0]
            for i in ids:
                uf.union(first, i)
                reason[i].add("cross")
        # same-source repeats: only join when the descriptions are identical
        bydesc = collections.defaultdict(list)
        for i in ids:
            if jobs[i][8]:
                bydesc[(jobs[i][0], jobs[i][8])].append(i)
        for g in bydesc.values():
            if len(g) > 1:
                for i in g[1:]:
                    uf.union(g[0], i)
                for i in g:
                    reason[i].add("repeat")
    groups = collections.defaultdict(list)
    for i in range(n):
        groups[uf.find(i)].append(i)
    # winner per group
    win = {}
    for root, ids in groups.items():
        win[root] = min(ids, key=lambda i: (jobs[i][10], -jobs[i][9], i))
    if os.path.exists(OUT):
        os.remove(OUT)
    o = sqlite3.connect(OUT)
    o.execute("""CREATE TABLE job_groups (site TEXT, source TEXT, job_id TEXT, group_id TEXT, group_size INT,
                 keep INT, reasons TEXT, winner_site TEXT, winner_job_id TEXT, PRIMARY KEY (source, job_id))""")
    rows = []
    kept = set()
    for root, ids in groups.items():
        w = win[root]
        gid = "G" + hashlib.sha1(f"{jobs[w][1]}|{jobs[w][2]}".encode()).hexdigest()[:10]
        rs = ",".join(sorted(set().union(*(reason[i] for i in ids)))) if len(ids) > 1 else ""
        for i in ids:
            j = jobs[i]
            rows.append((j[0], j[1], j[2], gid, len(ids), 1 if i == w else 0, rs, jobs[w][0], jobs[w][2]))
        kept.add(w)
    o.executemany("INSERT INTO job_groups VALUES (?,?,?,?,?,?,?,?,?)", rows)
    o.commit()
    multi = [ids for ids in groups.values() if len(ids) > 1]
    extra = sum(len(g) - 1 for g in multi)
    print(f"\nGroups with 2+ jobs: {len(multi):,}   extra copies (rows that would be dropped): {extra:,}")
    print(f"Unique jobs kept: {len(kept):,} of {n:,}  ({extra / n:.1%} removed)")
    by_reason = collections.Counter()
    for ids in multi:
        rs = frozenset().union(*(reason[i] for i in ids))
        by_reason["+".join(sorted(rs))] += len(ids) - 1
    print("extra copies by rule:", dict(by_reason.most_common()))
    per_site = collections.Counter(jobs[i][0] for ids in multi for i in ids if i != win[uf.find(ids[0])])
    tot_site = collections.Counter(j[0] for j in jobs)
    print("dropped per site:", ", ".join(f"{s} {c:,} of {tot_site[s]:,}" for s, c in per_site.most_common()))
    sizes = collections.Counter(min(len(g), 10) for g in multi)
    print("group sizes (10 = 10 or more):", dict(sorted(sizes.items())))
    # unique CSV
    keepset = {(jobs[i][1], jobs[i][2]) for i in kept}
    with open(CSV, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["site", "job_id", "company", "title", "location", "salary", "posted_date", "closing_date", "job_url"])
        for r in db.execute("SELECT site, source, job_id, company, title, location, salary, posted_date, closing_date, job_url FROM jobs_all"):
            if (r[1], r[2]) in keepset:
                w.writerow([r[0], r[2]] + list(r[3:]))
    print("wrote", CSV)
    # check workbook
    try:
        import openpyxl, random
        random.seed(7)
        wb = openpyxl.Workbook(); wb.remove(wb.active)
        info = {(j[1], j[2]): None for j in jobs}
        raw = {}
        for r in db.execute("SELECT source, job_id, title, company, location, job_url FROM jobs_all"):
            raw[(r[0], r[1])] = r[2:]
        for rule in ["link", "cross", "repeat"]:
            cand = [ids for ids in multi if rule in frozenset().union(*(reason[i] for i in ids))]
            ws = wb.create_sheet(f"{rule} ({len(cand):,} groups)"[:31])
            ws.append(["Group", "Kept?", "Site", "Company", "Title", "Location", "Link"])
            for k, ids in enumerate(random.sample(cand, min(60, len(cand))), 1):
                w_ = win[uf.find(ids[0])]
                for i in ids:
                    t, c, l, u = raw[(jobs[i][1], jobs[i][2])]
                    ws.append([k, "KEEP" if i == w_ else "drop", jobs[i][0], c, t, l, u])
                ws.append([])
            for col, wd in zip("ABCDEFG", [7, 7, 18, 30, 45, 28, 60]):
                ws.column_dimensions[col].width = wd
        wb.save(XLS)
        print("wrote", XLS)
    except Exception as e:
        print("check sheet not written:", e)


if __name__ == "__main__":
    main()
