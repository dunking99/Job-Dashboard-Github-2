"""
=====================================================================
PIECE 2.5  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: score every job in a batch
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python compute_scores.py --demo     |     python compute_scores.py --selftest
Depends on: nothing
=====================================================================
"""
BANNER = "PIECE 2.5 | CHAPTER 2: FILTERING AND SHORTLISTING | score every job in a batch"
UNKNOWN = "_unknown_"

# Copies of pieces 2.1, 2.2, 2.3 and 2.4 live below. They are intentionally duplicated
# in this stand-alone file; they will be de-duplicated when the pieces are connected later.

import datetime
import hashlib
import json
import re
import shutil
import sqlite3
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

SAMPLE_PROFILE = {
    "version": 1, "graduation_year": 2027,
    "target_sectors": ["Investment banking", "Asset management", "Public policy"],
    "must_have_keywords": [], "avoid_keywords": ["unpaid", "commission only"],
    "levels_wanted": ["graduate scheme", "internship", "placement", "junior"],
    "max_years_experience_required": 1,
    "locations": [{"place": "London", "weight": 1.0}, {"place": "Edinburgh", "weight": 0.6}],
    "remote_ok": True, "min_annual_salary": 25000, "unknown_salary_policy": "include",
    "use_estimated_salaries": False,
    "company_types_preferred": ["bank", "asset manager", "regulator", "think tank"],
    "company_types_avoid": ["recruitment agency"], "favourite_employers": [],
    "blocked_employers": [], "deal_breakers": [],
    "weights": {"sector": 35, "level": 25, "location": 15, "salary": 10,
                "company": 10, "freshness": 5},
}
SCORE_KEYS = [k for k in SAMPLE_PROFILE if k != "version"]


def profile_hash(p):
    """Copy of the hash helper from piece 2.2, to be de-duplicated later."""
    text = json.dumps({k: p.get(k) for k in SCORE_KEYS}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def read_salary(text):
    """Copy of the salary reader from piece 2.1, to be de-duplicated later."""
    low = ("" if text is None else str(text)).lower()
    if low.strip() in ("", UNKNOWN, "competitive", "negotiable", "doe", "attractive package"):
        return None, "unknown"
    if any(c in low for c in ("€", "$", "eur", "usd")):
        return None, "unknown"
    if "unreliable" in low or "period not stated" in low:
        return None, "unreliable"
    low = re.sub(r"\([^)]*\)", " ", low)
    yearly = bool(re.search(r"per annum|p\.?a\.?|\ba year\b|per year|\bannual\b", low))
    daily = bool(re.search(r"per\s+(day|diem|hour|hr|week|month)", low))
    nums = [float(m.group(1).replace(",", "")) * (1000 if m.group(2) else 1)
            for m in re.finditer(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*([kK])?(?!\w)", low)]
    if not nums:
        return None, "unknown"
    if yearly or (not daily and min(nums) >= 10000):
        return min(nums), "stated"
    if daily:
        return None, "estimate"
    return None, "unknown"


# Copy of the classifier from piece 2.3, shortened to a keyword map; to be de-duplicated later.
SECTOR_WORDS = {
    "Investment banking": ["investment banking", "m&a", "capital markets", "corporate finance", "analyst"],
    "Asset management": ["asset management", "portfolio", "fund management"],
    "Public policy": ["policy", "regulation", "consultation", "government"],
    "Central banks and regulators": ["Bank of England", "FCA", "PRA", "regulator"],
    "Risk and compliance": ["compliance", "risk", "aml"],
    "Economics research": ["economist", "economic research", "econometrics"],
    "Civil service and government": ["Civil Service", "Fast Stream", "Treasury", "ministry"],
    "Think tanks and research": ["think tank", "policy research"],
    "Fintech": ["fintech", "payments"],
}
LEVEL_WORDS = [
    ("graduate scheme", r"graduate|grad scheme"), ("internship", r"intern"),
    ("placement", r"placement"), ("apprenticeship", r"apprentice"),
    ("trainee", r"trainee"), ("junior", r"junior"), ("analyst", r"analyst"),
    ("entry level", r"entry[- ]level"),
]
EXPERIENCED = r"senior|head of|director|vice president|\bVP\b|principal|manager"


def classify(title, description, company, full_description):
    """Copy of 2.3: sectors, level, years_required, company-type guess (always a guess)."""
    title = "" if title is None or str(title).lower() == UNKNOWN else str(title)
    desc = "" if description is None or str(description).lower() == UNKNOWN else str(description)
    company = "" if company is None or str(company).lower() == UNKNOWN else str(company)
    body = (title + " " + desc).lower()
    sectors = []
    for name, words in SECTOR_WORDS.items():
        hits = [w for w in words if re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", title, re.I)]
        points = len(hits) * 9
        desc_hits = [w for w in words if re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", desc, re.I)]
        points += min(1 if not full_description else len(desc_hits) * 3, len(desc_hits) * 3)
        if points >= 3:
            sectors.append({"name": name, "points": points,
                            "evidence": list(dict.fromkeys(hits + desc_hits)),
                            "where": "title" if hits else "description"})
    sectors.sort(key=lambda x: -x["points"])
    level, evidence = "unclear", []
    for name, pattern in LEVEL_WORDS:
        m = re.search(pattern, body, re.I)
        if m:
            level, evidence = name, [m.group(0)]
            break
    if level == "unclear" and re.search(EXPERIENCED, body, re.I):
        level, evidence = "experienced", ["manager or senior wording"]
    nums = [int(g) for m in re.finditer(r"(\d+)\+?\s*(?:-|to)?\s*(\d+)?\s*years?", body, re.I)
            for g in m.groups() if g and g.isdigit()]
    ctype = "bank" if re.search(r"bank|capital", company, re.I) else (
        "recruitment agency" if re.search(r"recruitment|resourcing", company, re.I) else "unknown")
    return {"sectors": sectors[:3], "level": level, "level_evidence": evidence,
            "years_required": min(nums) if nums else None,
            "company_type_guess": ctype, "company_type_is_guess": True,
            "company_type_evidence": [], "notes": []}


def score(job, cls, p, today):
    """Copy of the scorer from 2.4, to be de-duplicated later."""
    text = (str(job.get("title") or "") + " " + str(job.get("description") or "")).lower()
    reasons = []
    if str(job.get("company", "")).lower() in [x.lower() for x in p.get("blocked_employers", [])]:
        reasons.append("blocked employer")
    for word in p.get("avoid_keywords", []) + p.get("deal_breakers", []):
        if word.lower() in text:
            reasons.append("banned word: " + word)
            break
    if job.get("status") == "closed":
        reasons.append("closed")
    years = cls.get("years_required")
    if isinstance(years, int) and years > p.get("max_years_experience_required", 1):
        reasons.append("too many years required")
    if cls.get("level") == "experienced" and p.get("levels_wanted"):
        reasons.append("experienced hire")
    if reasons:
        return {"score": 0, "excluded": True, "exclusion_reasons": reasons,
                "breakdown": [{"part": "exclusion", "points": 0, "max": 0,
                               "reason": "; ".join(reasons)}]}
    w = p.get("weights", SAMPLE_PROFILE["weights"])
    total = sum(w.values()) or 1
    w = {k: v * 100.0 / total for k, v in w.items()}
    breakdown = []
    def add(part, frac, reason):
        points = round(w.get(part, 0) * frac, 1)
        breakdown.append({"part": part, "points": points, "max": round(w.get(part, 0), 1),
                          "reason": reason})
    targets = p.get("target_sectors", [])
    hit = next((s for s in cls.get("sectors", []) if s.get("name") in targets), None)
    add("sector", 1.0 if hit and hit.get("points", 0) >= 9 else (0.5 if hit else 0),
        "matches " + hit["name"] if hit else "no target sector matched")
    level = cls.get("level", "unclear")
    add("level", 1.0 if level in p.get("levels_wanted", []) else
        (0.5 if level in ("analyst", "entry level") else 0), "level: " + str(level))
    loc = str(job.get("location") or "").lower()
    best = max([float(x.get("weight", 0)) for x in p.get("locations", [])
                if str(x.get("place", "")).lower() in loc] or [0])
    if p.get("remote_ok") and ("remote" in loc or "hybrid" in loc):
        best = 1.0
    if not loc or loc == UNKNOWN:
        best = 0.4
    add("location", best, "best place weight " + str(best))
    annual, trust = read_salary(job.get("salary"))
    if annual is None:
        if p.get("unknown_salary_policy") == "exclude":
            return {"score": 0, "excluded": True,
                    "exclusion_reasons": ["salary is unknown and policy says exclude"],
                    "breakdown": [{"part": "exclusion", "points": 0, "max": 0,
                                   "reason": "salary is unknown"}]}
        add("salary", 0.5, "salary unknown, half points")
    else:
        minimum = float(p.get("min_annual_salary", 0) or 0)
        frac = 1.0 if minimum <= 0 or annual >= minimum else max(
            0.0, (annual - minimum * 0.7) / (minimum * 0.3))
        add("salary", frac, "annual salary " + str(int(annual)))
    company = str(job.get("company") or "").lower()
    add("company", 1.0 if company in [x.lower() for x in p.get("favourite_employers", [])]
        else (0.7 if cls.get("company_type_guess") in p.get("company_types_preferred", []) else 0),
        "employer or company type")
    posted = str(job.get("posted_date") or "")
    try:
        days = (today - datetime.date.fromisoformat(posted)).days
        fresh = 1.0 if days <= 7 else (0.5 if days <= 30 else 0.0)
    except ValueError:
        fresh = 0.4
    add("freshness", fresh, "posted date: " + (posted or "unknown"))
    flags = []
    try:
        flags = json.loads(job.get("flags") or "[]")
    except ValueError:
        pass
    penalty = min(15, sum({"no_apply_link": 6, "pay_to_apply": 5,
                           "vague_description": 4}.get(f, 0) for f in flags))
    if penalty:
        breakdown.append({"part": "penalties", "points": -penalty, "max": 0,
                          "reason": "flags: " + ", ".join(str(f) for f in flags)})
    total_points = max(0, min(100, int(round(sum(x["points"] for x in breakdown)))))
    return {"score": total_points, "excluded": False, "exclusion_reasons": [],
            "breakdown": breakdown}


def job_hash(row):
    """Hash of the job text that affects a score, so unchanged rows can be skipped."""
    keys = ["title", "company", "location", "salary", "description", "posted_date",
            "status", "source_count", "full_description", "flags"]
    text = json.dumps({k: row.get(k) for k in keys}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _open_read_only(path):
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


def run_batch(merged_path, scores_path, profile, force=False, today=None):
    """Score open/unknown jobs. Returns counts and prints what happened."""
    started = time.time()
    today = today or datetime.date.today().isoformat()
    if isinstance(today, str):
        today = datetime.date.fromisoformat(today)
    phash = profile_hash(profile)
    ro = _open_read_only(merged_path)
    out = sqlite3.connect(str(scores_path))
    out.execute("CREATE TABLE IF NOT EXISTS job_scores (merged_id TEXT PRIMARY KEY, score INTEGER, "
                "excluded INTEGER, sectors TEXT, level TEXT, years_required INTEGER, "
                "breakdown TEXT, computed_on TEXT, profile_hash TEXT)")
    out.execute("CREATE TABLE IF NOT EXISTS score_state (merged_id TEXT PRIMARY KEY, job_hash TEXT)")
    old_scores = {r[0]: r[1] for r in out.execute("SELECT merged_id, profile_hash FROM job_scores")}
    old_hashes = {r[0]: r[1] for r in out.execute("SELECT merged_id, job_hash FROM score_state")}
    closed = ro.execute("SELECT COUNT(*) FROM jobs_merged WHERE status = 'closed'").fetchone()[0]

    rows, states, stats = [], [], {"scored": 0, "skipped": 0, "excluded": 0,
                                   "closed": closed, "reasons": Counter(), "histogram": Counter()}
    cur = ro.execute(
        "SELECT merged_id, title, company, location, salary, description, posted_date, "
        "closing_date, apply_url, first_seen, last_seen, status, source_count, "
        "full_description, flags FROM jobs_merged WHERE status IN ('open','unknown')")
    columns = [d[0] for d in cur.description]
    for values in cur:  # streamed, not loaded into one DataFrame
        row = dict(zip(columns, values))
        jhash = job_hash(row)
        mid = row["merged_id"]
        if (not force and old_scores.get(mid) == phash and old_hashes.get(mid) == jhash):
            stats["skipped"] += 1
            continue
        cls = classify(row["title"], row["description"], row["company"], row["full_description"])
        result = score(row, cls, profile, today)
        if result["excluded"]:
            stats["excluded"] += 1
            for reason in result["exclusion_reasons"]:
                stats["reasons"][reason] += 1
        stats["histogram"][min(9, result["score"] // 10) * 10] += 1
        rows.append((mid, result["score"], int(result["excluded"]),
                     json.dumps(cls["sectors"], ensure_ascii=False), cls["level"],
                     cls["years_required"], json.dumps(result["breakdown"], ensure_ascii=False),
                     today.isoformat(), phash))
        states.append((mid, jhash))
        stats["scored"] += 1
    with out:  # one transaction for all writes
        out.executemany("INSERT OR REPLACE INTO job_scores VALUES (?,?,?,?,?,?,?,?,?)", rows)
        out.executemany("INSERT OR REPLACE INTO score_state VALUES (?,?)", states)
    out.close()
    ro.close()

    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    print("rows scored:", stats["scored"])
    print("rows skipped (unchanged text and same profile):", stats["skipped"])
    print("rows excluded:", stats["excluded"])
    print("closed rows left in the merged list (not scored):", stats["closed"])
    print("top 5 exclusion reasons:")
    for reason, count in stats["reasons"].most_common(5):
        print("  ", count, "x", reason)
    if not stats["reasons"]:
        print("   none")
    print("score histogram (10-point buckets):")
    for bucket in range(0, 100, 10):
        count = stats["histogram"].get(bucket, 0)
        print(f"  {bucket:>2}-{bucket+9:<2} {'#' * min(40, count)} ({count})")
    print("time taken: %.2f seconds" % (time.time() - started))
    stats["seconds"] = round(time.time() - started, 2)
    stats["top_reasons"] = stats["reasons"].most_common(5)
    stats["profile_hash"] = phash
    return stats


def _make_demo_merged(path, count):
    conn = sqlite3.connect(str(path))
    conn.execute("CREATE TABLE jobs_merged (merged_id TEXT PRIMARY KEY, title TEXT, company TEXT, "
                 "location TEXT, salary TEXT, description TEXT, posted_date TEXT, closing_date TEXT, "
                 "apply_url TEXT, first_seen TEXT, last_seen TEXT, status TEXT, closed_on TEXT, "
                 "source_count INTEGER, full_description INTEGER, flags TEXT)")
    titles = ["Graduate Policy Analyst", "Investment Banking Intern", "Risk Graduate",
              "Asset Management Placement", "Economist, Civil Service Fast Stream"]
    companies = ["Example Bank", "Example Trust", "Example Capital", "Example Resourcing"]
    locs = ["London, United Kingdom", "London, United Kingdom; New York, NY, United States",
            "_unknown_", "Edinburgh, United Kingdom"]
    salaries = ["£30,000 - £35,000", "_unknown_", "£180.00 - £220.00 per day", "£23,000 (estimated)"]
    for i in range(count):
        status = "closed" if i % 25 == 0 else "open"
        conn.execute("INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            f"demo{i:04d}", titles[i % len(titles)], companies[i % len(companies)],
            locs[i % len(locs)], salaries[i % len(salaries)],
            "Policy, regulation and consultation. Graduate scheme." if i % 3 else "_unknown_",
            "2026-06-1" + str(i % 9 + 1), "", "https://example.invalid/apply",
            "2026-06-01", "2026-06-15", status, "", 1 + (i % 3), i % 2,
            json.dumps(["no_apply_link"] if i % 17 == 0 else [])))
    conn.commit()
    conn.close()


def demo():
    print(BANNER)
    folder = Path(tempfile.mkdtemp(prefix="_demo_2_5_", dir=Path(__file__).resolve().parent))
    print("Temporary demo folder:", folder.name)
    merged = folder / "merged.sqlite"
    scores = folder / "scores.sqlite"
    profile_file = folder / "profile.json"
    _make_demo_merged(merged, 300)
    profile_file.write_text(json.dumps(SAMPLE_PROFILE, indent=2), encoding="utf-8")
    print("Built fake merged list with 300 rows and a fake profile.")
    run_batch(merged, scores, json.loads(profile_file.read_text(encoding="utf-8")), today="2026-06-15")
    print("Wrote", scores.name, "in the temporary folder.")
    shutil.rmtree(folder)
    print("Removed the temporary demo folder. No real data was touched.")


def selftest():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    checks = 0
    def check(ok, name):
        nonlocal checks
        assert ok, "FAILED: " + name
        checks += 1
    folder = Path(tempfile.mkdtemp(prefix="_selftest_2_5_", dir=Path(__file__).resolve().parent))
    try:
        merged, scores = folder / "merged.sqlite", folder / "scores.sqlite"
        _make_demo_merged(merged, 6)
        p = json.loads(json.dumps(SAMPLE_PROFILE))
        first = run_batch(merged, scores, p, today="2026-06-15")
        check(first["scored"] == 5, "open and unknown rows scored, closed skipped")
        check(first["closed"] == 1, "one closed row counted but not scored")
        second = run_batch(merged, scores, p, today="2026-06-15")
        check(second["scored"] == 0 and second["skipped"] == 5, "only stale rows recompute")
        conn = sqlite3.connect(str(scores))
        before = conn.execute("SELECT merged_id, score FROM job_scores ORDER BY merged_id").fetchall()
        check(len(before) == 5 and all(0 <= r[1] <= 100 for r in before),
              "scores are readable and within 0-100")
        check(len(conn.execute("SELECT * FROM job_scores").fetchall()) == 5, "five score rows")
        check(not conn.execute("SELECT * FROM job_scores WHERE merged_id='demo0000'").fetchall(),
              "closed job has no score row")
        conn.close()
        p2 = json.loads(json.dumps(SAMPLE_PROFILE))
        p2["weights"]["sector"] = 34; p2["weights"]["level"] = 26
        third = run_batch(merged, scores, p2, today="2026-06-15")
        check(third["scored"] == 5, "changing a weight recomputes everything")
        conn = sqlite3.connect(str(scores))
        hashes = {r[0] for r in conn.execute("SELECT DISTINCT profile_hash FROM job_scores")}
        check(hashes == {profile_hash(p2)}, "new profile hash stored")
        conn.close()
        m = sqlite3.connect(str(merged))
        m.execute("UPDATE jobs_merged SET title='Changed Policy Graduate' WHERE merged_id='demo0001'")
        m.commit(); m.close()
        fourth = run_batch(merged, scores, p2, today="2026-06-15")
        check(fourth["scored"] == 1 and fourth["skipped"] == 4, "changed job text recomputed alone")
        conn = sqlite3.connect(str(scores))
        after = conn.execute("SELECT merged_id, score FROM job_scores ORDER BY merged_id").fetchall()
        conn.close()
        fifth = run_batch(merged, scores, p2, today="2026-06-15")
        conn = sqlite3.connect(str(scores))
        again = conn.execute("SELECT merged_id, score FROM job_scores ORDER BY merged_id").fetchall()
        conn.close()
        check(after == again, "idempotent: scores unchanged after another run")
        check(fifth["scored"] == 0, "idempotent second run")
        check(sum(first["histogram"].values()) == first["scored"], "histogram totals match scored rows")
        force = run_batch(merged, scores, p2, force=True, today="2026-06-15")
        check(force["scored"] == 5, "--force recomputes all")
    finally:
        shutil.rmtree(folder)
    print(f"SELFTEST PASSED ({checks} checks)")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--demo" in sys.argv:
        demo()
    else:
        here = Path(__file__).resolve().parent
        merged, scores, prof = here / "merged.sqlite", here / "scores.sqlite", here / "profile.json"
        if not merged.exists() or not prof.exists():
            print(BANNER)
            print("No merged.sqlite or profile.json next to this file. Run --demo to see fake data.")
            sys.exit(1)
        run_batch(merged, scores, json.loads(prof.read_text(encoding="utf-8")),
                  force="--force" in sys.argv)

# Assumptions
# - Closed jobs are never scored; they remain as history in the merged list.
# - score_state is an extra helper table in this piece's own scores.sqlite.
# - Copies of pieces 2.1-2.4 are intentional; de-duplicate when connecting later.
# - Real merged.sqlite is always opened read-only through a file: URI.
# - Demo data is built in a temporary folder next to the script and removed afterwards.
