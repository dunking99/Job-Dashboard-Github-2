"""Same job on several sites, or posted again: grouped and MARKED, never merged or deleted. When unsure, not grouped."""
import re
import time
import unicodedata

from . import core

LONDON = re.compile(r"\b(london|greater london|city of london|(ec|wc)\d[a-z]?|(sw|se|nw)\d{1,2})\b", re.I)
NOISE_LOC = {"uk", "united", "kingdom", "england", "eng", "gb", "great", "britain", "scotland", "wales", "united kingdom", "area", "city", "of", "greater"}
OWN_SYSTEM = ("greenhouse", "lever.co", "myworkdayjobs", "workday", "smartrecruiters", "ashbyhq", "workable", "icims", "successfactors", "taleo", "oraclecloud",
              "teamtailor", "recruitee", "personio", "bamboohr", "pinpointhq", "jobvite", "eightfold", "avature", "brassring", "cornerstone", "applicationtrack",
              "dayforce", "peoplehr", "tribepad", "ats.", "careers.", "jobs.")
SOURCE_RANK = {"ats": 0, "smartrecruiters": 0, "workable": 0, "civilservice": 0, "nhsjobs": 0, "jobsgopublic": 1, "w4mp": 1,
               "targetjobs": 2, "prosple": 2, "milkround": 2, "brightnetwork": 2, "bright": 2, "gradcracker": 2, "unihub": 2, "prospects": 2, "efinancialcareers": 3,
               "reed": 4, "totaljobs": 4, "cvlibrary": 4, "adzuna": 5, "jooble": 5, "indeed": 5, "careerjet": 5, "linkedin": 5, "findajob": 4}


def title_key(t):
    t = unicodedata.normalize("NFKD", (t or "").lower()).encode("ascii", "ignore").decode().replace("&", " and ")
    t = re.sub(r"\((m/?f/?d|f/?m/?d|m/?f|permanent|full.?time|part.?time|temporary|temp|remote|hybrid)\)", " ", t)
    t = re.sub(r"[^a-z0-9+#]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def loc_key(loc):
    """A set of main place names as a sorted string; '' when unknown (and unknown never matches anything)."""
    s = unicodedata.normalize("NFKD", (loc or "").lower()).encode("ascii", "ignore").decode()
    if not s.strip() or s.strip() in ("_unknown_", "unknown", "uk", "united kingdom", "various", "multiple locations", "nationwide", "flexible", "remote"):
        return ""
    if LONDON.search(s):
        s = LONDON.sub("london", s)
    parts = [p.strip() for p in re.split(r"[;|/]|\band\b|,(?=\s*[a-z]+\s*,)", s)]
    toks = set()
    for p in parts:
        words = [w for w in re.findall(r"[a-z]+", p) if w not in NOISE_LOC]
        if words:
            toks.add(words[0] if len(words) == 1 else " ".join(words[:2]))
    if not toks:
        return ""
    first_city = set()
    for part in re.split(r"[;|]", s):
        w = [x for x in re.findall(r"[a-z]+", part.split(",")[0]) if x not in NOISE_LOC]
        if w:
            first_city.add(" ".join(w[:2]))
    return "|".join(sorted(first_city)) if first_city else ""


def _url_key(u):
    u = (u or "").strip().lower()
    if not u or u == core.UNK:
        return ""
    u = re.sub(r"^https?://(www\.)?", "", u).split("#")[0].rstrip("/")
    if re.search(r"(utm_|trk=|ref=|source=)", u):
        u = re.sub(r"[?&](utm_[a-z]+|trk|ref|source)=[^&]*", "", u)
    return u if re.search(r"\d{4,}|[0-9a-f]{8,}", u) and len(u) > 25 else ""        # a link with no job number is not evidence


def rank(row):
    """Lower is better to apply through: the employer's own system first."""
    url = (row.get("apply_url") or "").lower()
    comp = core.company_key(row.get("company"))
    ctok = comp.replace(" ", "")[:12]
    if url and url != core.UNK:
        if ctok and ctok in re.sub(r"[^a-z0-9]", "", re.sub(r"^https?://", "", url).split("/")[0]):
            return 0, "the employer's own website"
        if any(w in url for w in OWN_SYSTEM) and not any(a in url for a in ("indeed.", "adzuna.", "jooble.", "linkedin.", "reed.co.uk", "totaljobs.", "cvlibrary.")):
            return 1, "the employer's application system"
    return 2 + SOURCE_RANK.get(row.get("site") or row.get("source"), 3), "a job board"


def compute(rows, splits=None):
    """rows: dicts with key, company, title, location, job_url, apply_url, site. -> {gid: [members]} for groups of 2 or more.
    A group needs the same employer, the same title (exactly, once tidied) AND the same known place; or the same job-specific link."""
    splits = splits or set()
    by_sig, by_url = {}, {}
    for r in rows:
        k = r["key"]
        if k in splits:
            continue
        ck, tk, lk = core.company_key(r.get("company")), title_key(r.get("title")), loc_key(r.get("location"))
        if ck and tk and lk:
            by_sig.setdefault((ck, tk, lk), []).append(r)
        for u in (_url_key(r.get("apply_url")), _url_key(r.get("job_url"))):
            if u:
                by_url.setdefault(u, []).append(r)
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for grp in list(by_sig.values()) + list(by_url.values()):
        if len(grp) > 1:
            if len({core.company_key(g.get("company")) for g in grp}) > 1 and grp in by_url.values():
                continue                                     # one link shared by two different employers: not evidence
            a = find(grp[0]["key"])
            for g in grp[1:]:
                parent[find(g["key"])] = a
    groups = {}
    for r in rows:
        if r["key"] in parent:
            groups.setdefault(find(r["key"]), []).append(r)
    out = {}
    for root, mem in groups.items():
        if len(mem) < 2:
            continue
        gid = "d" + core.sha(sorted(m["key"] for m in mem)[0], n=10)
        out[gid] = sorted(mem, key=lambda m: (rank(m)[0], m["key"]))
    return out


def save_marks(groups):
    """Writes the marks (replacing earlier marks only, never any job row). Splits the user made are kept."""
    c = core.connect()
    try:
        c.execute("BEGIN IMMEDIATE")
        c.execute("DELETE FROM dup_member")
        for gid, mem in groups.items():
            for i, m in enumerate(mem):
                c.execute("INSERT OR REPLACE INTO dup_member VALUES(?,?,?,?)", (m["key"], gid, 1 if i == 0 else 0, rank(m)[1] if i == 0 else ""))
        core.log(c, f"duplicate marks saved: {len(groups)} groups")
        c.commit()
    finally:
        c.close()


def splits():
    c = core.connect()
    try:
        return {r[0] for r in c.execute("SELECT member FROM dup_split")}
    finally:
        c.close()


def split_off(member):
    """The user says this copy is a different job. Remembered; survives every later run."""
    c = core.connect()
    try:
        c.execute("INSERT OR REPLACE INTO dup_split VALUES(?,?,?)", (member, "split:" + core.sha(member, n=8), core.now()))
        c.execute("DELETE FROM dup_member WHERE member=?", (member,))
        c.commit()
    finally:
        c.close()


def unsplit(member):
    c = core.connect()
    try:
        c.execute("DELETE FROM dup_split WHERE member=?", (member,))
        c.commit()
    finally:
        c.close()


_CACHE = {"stamp": None, "m": {}, "g": {}}


def marks():
    """({member: gid}, {gid: [members, best first]}) - cached until the database file changes."""
    p = core.db_path()
    stamp = (p.stat().st_mtime_ns if p.exists() else 0, str(p))
    if _CACHE["stamp"] == stamp:
        return _CACHE["m"], _CACHE["g"]
    m, g = {}, {}
    if p.exists():
        c = core.connect()
        try:
            for r in c.execute("SELECT member, gid, best FROM dup_member ORDER BY best DESC, member"):
                m[r["member"]] = r["gid"]
                g.setdefault(r["gid"], []).append(r["member"])
        finally:
            c.close()
    _CACHE.update(stamp=stamp, m=m, g=g)
    return m, g


def copies_of(key):
    m, g = marks()
    return [k for k in g.get(m.get(key), [key])]


def effective(key, mapping):
    """The first value any copy of this job has in mapping (a rating, an application). Nothing is written anywhere."""
    for k in copies_of(key):
        if k in mapping:
            return mapping[k]
    return None


def run_on_csv(path, limit=None):
    """Measurement: groups over jobs_all.csv. -> (groups, rows, seconds)"""
    import csv
    t0 = time.time()
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for i, r in enumerate(csv.DictReader(f)):
            if limit and i >= limit:
                break
            rows.append({"key": f"{r['source']}:{r['job_id']}", "site": r["source"], "company": r["company"], "title": r["title"], "location": r["location"],
                         "job_url": r["job_url"], "apply_url": r["apply_url"]})
    g = compute(rows)
    return g, rows, time.time() - t0
