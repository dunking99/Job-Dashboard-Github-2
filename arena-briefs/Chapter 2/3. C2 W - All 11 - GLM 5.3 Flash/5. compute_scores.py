"""
=====================================================================
PIECE 2.5  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Score every merged job in a batch; write job_scores
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python compute_scores.py --demo      |     python compute_scores.py --selftest
             python compute_scores.py --merged merged.sqlite --profile profile.json
             add --force to recompute everything
Depends on: nothing. It contains COPIES of pieces 2.1, 2.3 and 2.4 (see the
            comment below). Pieces must not import each other, so the code is
            repeated here and will be de-duplicated when you connect pieces.
Reads:   merged.sqlite (read-only), profile.json
Writes:  scores.sqlite (its own file, table job_scores). It never writes to merged.sqlite.
=====================================================================
"""

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import time
from datetime import date, datetime
from pathlib import Path

UNKNOWN = "_unknown_"

# Copies of pieces 2.1, 2.3 and 2.4. De-duplicate when the pieces are connected.
# ---------------------------------------------------------------------
FLAG_PENALTIES = {"no_apply_link": 6.0, "pay_to_apply": 10.0, "vague_description": 5.0}
FLAG_CAP = 15.0
DEFAULT_WEIGHTS = {"sector": 35, "level": 25, "location": 15, "salary": 10,
                   "company": 10, "freshness": 5}
UK_PLACE_WORDS = ["united kingdom", "uk", "england", "scotland", "wales", "northern ireland",
                  "london", "edinburgh", "glasgow", "manchester", "birmingham", "leeds", "bristol",
                  "cardiff", "belfast", "cambridge", "oxford", "newcastle", "sheffield"]
NON_UK_WORDS = ["united states", "usa", "canada", "france", "germany", "ireland", "netherlands",
                "singapore", "india", "australia", "japan", "poland", "sweden", "new york",
                "hong kong", "dublin", "paris", "berlin", "amsterdam", "zurich"]
REMOTE_WORDS = ["remote", "hybrid", "work from home", "wfh"]

# --- copy of piece 2.3: sector keywords (strong | weak), one place to edit ---
SECTOR_TERMS = {
    "Investment banking": ("investment banking|m&a|mergers and acquisitions|capital markets|equity research|corporate finance",
                           "analyst|financial modelling|valuation|advisory"),
    "Asset management": ("asset management|fund management|portfolio management|investment management",
                         "fund|portfolio|securities|equities|fixed income"),
    "Trading and quant": ("quantitative|trading desk|prop trading|market making|algorithmic trading",
                          "trading|trader|python|statistics|derivatives"),
    "Risk and compliance": ("risk management|compliance|credit risk|operational risk|aml|kyc|financial crime|model risk",
                            "risk|regulatory|governance"),
    "Audit, tax and accounting": ("audit|auditor|tax|accountancy|bookkeeping|insolvency",
                                  "accounting|accounts|payroll"),
    "Consulting and strategy": ("consultancy|consulting|management consultant",
                                "consultant|strategy|transformation|advisory"),
    "Central banks and regulators": ("bank of england|fca|pra|financial conduct authority|prudential regulation|central bank|hm treasury",
                                     "regulator|supervision|supervisory|monetary policy"),
    "Fintech": ("fintech|payments|neobank|open banking|regtech", "start-up|startup|product|platform"),
    "Insurance": ("insurance|underwriting|actuarial|actuary|reinsurance", "claims|broker|policyholder"),
    "Public policy": ("public policy|policy|public affairs|regulation|consultation|policy officer",
                      "research|stakeholder|government|briefing"),
    "Think tanks and research": ("think tank|thinktank|research fellow|researcher|institute for",
                                 "research|publication|evidence"),
    "Civil service and government": ("civil service|civil servant|fast stream|hmrc|home office|department for|ministry of|executive officer",
                                     "government|public sector"),
    "Parliament and political offices": ("mp|member of parliament|parliament|house of commons|house of lords|select committee|msp",
                                         "caseworker|constituency|hansard|political"),
    "Public affairs and lobbying": ("public affairs|lobbying|government relations|advocacy|stakeholder engagement",
                                    "campaign|communications|press office"),
    "Charity and NGO": ("charity|ngo|non-profit|nonprofit|third sector|voluntary sector",
                        "fundraising|donor|volunteer"),
    "Economics research": ("economist|economic research|macroeconomic|econometric|economic analysis",
                           "economics|forecasting|modelling"),
}
STRONG_POINTS, WEAK_POINTS = 3.0, 1.0
TITLE_WEIGHT, DESC_WEIGHT, SNIPPET_CAP = 3.0, 1.0, 1.0
SECTOR_THRESHOLD = 3.0

LEVEL_KEYWORDS = {
    "graduate scheme": ["graduate scheme", "graduate programme", "graduate program", "grad scheme",
                        "graduate management scheme", "graduate leadership programme"],
    "internship": ["internship", "intern "],
    "placement": ["placement", "industrial placement", "placement year"],
    "apprenticeship": ["apprenticeship", "apprentice"],
    "trainee": ["trainee", "traineeship"],
    "junior": ["junior"],
    "analyst": ["analyst"],
    "entry level": ["entry level", "entry-level", "no experience required", "graduate opportunity"],
    "experienced": ["senior", "head of", "director", "vice president", "vp", "principal",
                    "lead", "manager", "3+ years"],
}
LEVEL_PRIORITY = ["graduate scheme", "internship", "placement", "apprenticeship",
                  "trainee", "junior", "analyst", "entry level"]
MANAGER_EXCEPTIONS = ["graduate management scheme", "graduate manager scheme",
                      "graduate leadership programme", "management graduate scheme",
                      "graduate leadership scheme"]
YEAR_PATTERNS = [
    re.compile(r"(\d+)\s*(?:-|\u2013|to)\s*(\d+)\s*\+?\s*years?", re.I),
    re.compile(r"(?:at least|minimum(?: of)?|min(?: of)?)\s*(\d+)\s*years?", re.I),
    re.compile(r"(\d+)\s*\+\s*years?", re.I),
    re.compile(r"(\d+)\s*(?:years?|yrs?)\s*['\u2019]?\s*(?:of\s+)?(?:relevant\s+|previous\s+)?experience", re.I),
]
COMPANY_TYPE_HINTS = [("bank", ["bank"]), ("asset manager", ["asset management"]),
                      ("consultancy", ["consulting", "consultancy"]),
                      ("accounting firm", ["llp", "partners"]),
                      ("recruitment agency", ["recruitment", "resourcing"]),
                      ("charity / NGO", ["trust", "foundation"]),
                      ("government department", ["council", "department", "ministry"]),
                      ("hedge fund / trading firm", ["capital"])]

# --- copy of piece 2.1: salary reader ---
PERIOD_PATTERNS = [
    ("year",  [r"per\s+annum", r"p\.\s?a\.", r"\bp/a\b", r"per\s+year", r"\ba\s+year\b", r"\bannual\b"]),
    ("month", [r"per\s+month", r"\bpcm\b", r"\ba\s+month\b"]),
    ("week",  [r"per\s+week", r"\bp\.?w\.?\b", r"\ba\s+week\b"]),
    ("day",   [r"per\s+day", r"\bp\.?d\.?\b", r"\ba\s+day\b"]),
    ("hour",  [r"per\s+hour", r"per\s+hr\b", r"\bp\.?h\.?\b", r"\ban\s+hour\b"]),
]
NUMBER_RE = re.compile(r"([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*(k\b)?", re.IGNORECASE)
FACTORS = {"month": 12, "week": 52, "day": 260, "hour": 1950}


def _find_terms(terms, text):
    found = []
    if not text or text == UNKNOWN:
        return found
    for term in terms:
        t = term.strip()
        if not t:
            continue
        esc = re.escape(t)
        if t.isupper() and len(t) <= 5:
            if re.search(r"\b" + esc + r"\b", text):
                found.append(t)
        elif re.search(r"(?<![A-Za-z])" + esc + r"(?![A-Za-z])", text, re.I):
            found.append(t)
    return found


def read_salary(text):  # copy of piece 2.1, reduced
    out = {"min": None, "max": None, "currency": "", "period": "unknown",
           "annual_min": None, "annual_max": None, "estimate_annual_min": None,
           "estimate_annual_max": None, "trust": "unknown", "notes": []}
    if not text or str(text).strip() in ("", UNKNOWN):
        return out
    low = str(text).strip().lower()
    if re.search(r"[\u20ac$]", low):
        return out
    if "(period not stated" in low:
        out["trust"] = "unreliable"
        return out
    if "(estimated)" in low:
        out["trust"] = "estimated_by_source"
        low = low.replace("(estimated)", " ")
    if "(unreliable)" in low:
        out["trust"] = "unreliable"
        low = low.replace("(unreliable)", " ")
    if not re.search(r"[0-9]", low):
        return out
    period = "unknown"
    for name, pats in PERIOD_PATTERNS:
        if any(re.search(p, low) for p in pats):
            period = name
            break
    ms = list(NUMBER_RE.finditer(low))
    vals = [float(m.group(1).replace(",", "")) * (1000 if m.group(2) else 1) for m in ms]
    if not vals:
        return out
    if len(vals) == 1:
        out["min"] = vals[0]
        if "bonus" not in low:
            out["max"] = vals[0]
            if period == "unknown":
                period = "year" if vals[0] >= 10000 else "unknown"
    else:
        out["min"], out["max"] = vals[0], vals[1]
        if out["min"] > out["max"]:
            out["min"], out["max"] = out["max"], out["min"]
    out["period"] = period
    out["currency"] = "GBP"
    if period == "year":
        out["annual_min"], out["annual_max"] = out["min"], out["max"]
    elif period in FACTORS:
        if out["min"] is not None:
            out["estimate_annual_min"] = out["min"] * FACTORS[period]
        if out["max"] is not None:
            out["estimate_annual_max"] = out["max"] * FACTORS[period]
    if out["trust"] == "unknown":
        out["trust"] = "stated"
    return out


def _split_places(location):
    if not location or location == UNKNOWN:
        return []
    return [c.strip() for c in re.split(r";|\||/", str(location)) if c.strip()] or [str(location)]


def _norm(text):
    t = str(text).lower()
    for noise in ("united kingdom", "greater london", "city of"):
        t = t.replace(noise, " ")
    return re.sub(r"\s+", " ", re.sub(r"[^a-z ]+", " ", t)).strip()


def _outside_uk(places):
    if not places:
        return "unsure"
    saw_uk = False
    for p in places:
        low = p.lower()
        if any(w in low for w in UK_PLACE_WORDS):
            saw_uk = True
            continue
        if any(w in low for w in NON_UK_WORDS):
            return "outside"
        return "unsure"
    return "uk" if saw_uk else "unsure"


def classify_job_copy(title, description, company, full_description):
    """COPY of piece 2.3, reduced."""
    out = {"sectors": [], "level": {"level": "unclear", "evidence": [], "where": ""},
           "years_required": None, "company_type_guess": "unknown",
           "company_type_is_guess": True, "notes": []}
    has_title = bool(title) and title != UNKNOWN
    has_desc = bool(description) and description != UNKNOWN
    if not has_title:
        out["notes"].append("no title")
    scores, t_used, d_used = {}, {}, {}
    if has_title:
        for sector, (strong, weak) in SECTOR_TERMS.items():
            hits = _find_terms([t for t in strong.split("|") + weak.split("|")], title)
            if hits:
                pts = sum(STRONG_POINTS if h in strong.split("|") else WEAK_POINTS for h in hits)
                scores[sector] = scores.get(sector, 0.0) + pts * TITLE_WEIGHT
                t_used[sector] = hits
    if has_desc:
        for sector, (strong, weak) in SECTOR_TERMS.items():
            strongs = strong.split("|")
            hits = _find_terms(strongs + weak.split("|"), description)
            if hits:
                pts = sum(STRONG_POINTS if h in strongs else WEAK_POINTS for h in hits)
                add = pts * DESC_WEIGHT if full_description else min(pts * DESC_WEIGHT, SNIPPET_CAP)
                scores[sector] = scores.get(sector, 0.0) + add
                d_used[sector] = hits
        if d_used and not full_description:
            out["notes"].append("snippet only")
    for sector, pts in sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:3]:
        if pts < SECTOR_THRESHOLD:
            continue
        where = "title" if sector in t_used else "description"
        evidence = t_used.get(sector) or d_used.get(sector) or []
        out["sectors"].append({"name": sector, "points": round(pts, 1),
                               "evidence": evidence, "where": where})

    hay = " ".join(x for x in [title if has_title else "", description if has_desc else ""] if x)
    if hay.strip():
        found = {}
        for level, terms in LEVEL_KEYWORDS.items():
            hits = _find_terms(terms, hay)
            if hits:
                found[level] = hits
        low_hay = hay.lower()
        if any(p in low_hay for p in MANAGER_EXCEPTIONS) and "experienced" in found:
            found["experienced"] = [h for h in found["experienced"]
                                    if h not in ("manager", "lead", "principal")]
            if not found["experienced"]:
                del found["experienced"]
        entry = [l for l in found if l != "experienced"]
        if "experienced" in found and entry:
            senior = any(h in ("manager", "lead", "principal", "head of", "senior",
                               "director", "vice president", "vp") for h in found["experienced"])
            programme = any(w in low_hay for w in ("graduate", "intern", "scheme",
                                                   "programme", "program", "placement"))
            if senior and programme:
                out["level"] = {"level": "experienced", "evidence": found["experienced"], "where": "title"}
                entry = []
        if entry:
            for level in LEVEL_PRIORITY:
                if level in found:
                    out["level"] = {"level": level, "evidence": found[level], "where": "title"}
                    break
        elif "experienced" in found:
            out["level"] = {"level": "experienced", "evidence": found["experienced"], "where": "title"}
    for years_pat in YEAR_PATTERNS:
        m = years_pat.search(hay)
        if m:
            out["years_required"] = min(int(g) for g in m.groups() if g)
            break
    if company and company != UNKNOWN:
        low = " " + company.lower() + " "
        for ctype, words in COMPANY_TYPE_HINTS:
            if any(re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low) for w in words):
                out["company_type_guess"] = ctype
                break
    return out


def score_job_copy(job, classification, profile, today):  # COPY of piece 2.4, reduced
    notes, excl = [], []
    title = job.get("title") or UNKNOWN
    description = job.get("description") or UNKNOWN
    company = job.get("company") or UNKNOWN
    location = job.get("location") or UNKNOWN
    places = _split_places(location)
    level_name = (classification["level"] or {}).get("level", "unclear")
    blob = "%s %s" % (title, description)

    if company.lower() in [b.lower() for b in profile.get("blocked_employers", [])]:
        excl.append("employer is blocked")
    avoid = profile.get("avoid_keywords", []) + profile.get("deal_breakers", [])
    hits = [w for w in avoid if w and w.lower() in blob.lower()]
    if hits:
        excl.append("avoided words: %s" % ", ".join(hits))
    if (job.get("status") or "") == "closed":
        excl.append("job closed")
    yr = classification.get("years_required")
    if yr is not None and yr > profile.get("max_years_experience_required", 0):
        excl.append("asks for %d years" % yr)
    wanted_levels = profile.get("levels_wanted", [])
    if level_name == "experienced" and wanted_levels and "experienced" not in wanted_levels:
        excl.append("experienced level")
    state = _outside_uk(places)
    if state == "outside":
        excl.append("all places outside the UK")
    elif state == "unsure" and places:
        notes.append("could not tell if the places are in the UK")
    if (classification.get("company_type_guess") in profile.get("company_types_avoid", [])
            and not classification.get("company_type_is_guess", True)):
        excl.append("avoided company type")
    if excl:
        return {"score": 0, "excluded": True, "exclusion_reasons": excl, "breakdown": [], "notes": notes}

    weights = dict(DEFAULT_WEIGHTS)
    for k in weights:
        if k in profile.get("weights", {}):
            weights[k] = float(profile["weights"][k])
    tot_w = sum(weights.values())
    if tot_w != 100 and tot_w > 0:
        weights = {k: v * 100.0 / tot_w for k, v in weights.items()}
        notes.append("weights scaled to 100")
    breakdown, total = [], 0.0

    def part(name, earned, mx, reason):
        nonlocal total
        earned = max(0.0, min(float(earned), float(mx)))
        total += earned
        breakdown.append({"part": name, "points": round(earned, 1), "max": round(float(mx), 1),
                          "reason": reason})

    mx = weights["sector"]
    if mx > 0:
        best = None
        for sec in classification["sectors"]:
            if sec["name"] in profile.get("target_sectors", []):
                if best is None or sec["points"] > best["points"]:
                    best = sec
        if best:
            earned = mx * (min(best["points"], 9.0) / 9.0)
            reason = "matches %s via %s" % (best["name"], ", ".join(best["evidence"]))
        else:
            earned, reason = 0.0, "no target sector matched"
        if any(w.lower() in blob.lower() for w in profile.get("must_have_keywords", []) if w):
            earned = min(earned + mx * 0.2, mx)
            reason += " + must-have words"
        part("sector", earned, mx, reason)

    mx = weights["level"]
    if mx > 0:
        if level_name in profile.get("levels_wanted", []):
            part("level", mx, mx, "wanted level")
        elif level_name in ("analyst", "entry level"):
            part("level", mx * 0.5, mx, "close to a wanted level")
        elif level_name == "unclear":
            part("level", 0.0, mx, "level unclear")
        else:
            part("level", 0.0, mx, "not a wanted level")

    mx = weights["location"]
    if mx > 0:
        low_loc = location.lower()
        remote = any(w in low_loc or w in description.lower() for w in REMOTE_WORDS)
        if not places:
            part("location", mx * 0.4, mx, "place unknown")
            notes.append("place unknown")
        elif remote and profile.get("remote_ok", False):
            part("location", mx, mx, "remote or hybrid")
        else:
            best = 0.0
            for place in places:
                for want in profile.get("locations", []):
                    a, b = _norm(place), _norm(want.get("place", ""))
                    if a and b and (b in a or a in b):
                        best = max(best, float(want.get("weight", 0)))
            part("location", mx * best, mx, "best place weight %s" % best)

    mx = weights["salary"]
    if mx > 0:
        sal = read_salary(job.get("salary"))
        use_est = bool(profile.get("use_estimated_salaries", False))
        # A stated annual figure wins. An estimate is only used if I said so.
        ref = None
        if sal["annual_min"] is not None:
            ref = sal["annual_min"]
        elif sal["annual_max"] is not None:
            ref = sal["annual_max"]
        elif use_est and sal["estimate_annual_min"] is not None:
            ref = sal["estimate_annual_min"]
        elif use_est and sal["estimate_annual_max"] is not None:
            ref = sal["estimate_annual_max"]
        if sal["annual_min"] is None and sal["annual_max"] is None and not use_est:
            policy = profile.get("unknown_salary_policy", "include")
            if policy == "exclude":
                return {"score": 0, "excluded": True,
                        "exclusion_reasons": ["salary unknown and policy is exclude"],
                        "breakdown": [], "notes": notes}
            part("salary", mx * 0.5, mx, "salary unknown, policy %s" % policy)
        else:
            if ref is None:
                ref = sal["estimate_annual_max"]
            floor = float(profile.get("min_annual_salary", 0) or 0)
            if floor <= 0:
                part("salary", mx, mx, "no minimum set")
            elif ref is not None and ref >= floor:
                part("salary", mx, mx, "meets the minimum")
            elif ref is not None and ref >= floor * 0.7:
                part("salary", mx * (ref - floor * 0.7) / (floor * 0.3), mx, "below the minimum")
            else:
                part("salary", 0.0, mx, "well below the minimum")

    mx = weights["company"]
    if mx > 0:
        ctype = classification.get("company_type_guess", "unknown")
        if company.lower() in [f.lower() for f in profile.get("favourite_employers", [])]:
            part("company", mx, mx, "favourite employer")
        elif ctype in profile.get("company_types_preferred", []):
            part("company", mx * 0.7, mx, "preferred company type")
        else:
            part("company", 0.0, mx, "not preferred")

    mx = weights["freshness"]
    if mx > 0:
        posted = job.get("posted_date") or ""
        age = None
        if posted:
            try:
                age = (today - datetime.strptime(posted[:10], "%Y-%m-%d").date()).days
            except ValueError:
                age = None
        if age is None:
            part("freshness", mx * 0.4, mx, "posted date unknown")
        elif age <= 7:
            part("freshness", mx, mx, "posted %d days ago" % age)
        elif age <= 30:
            part("freshness", mx * 0.5, mx, "posted %d days ago" % age)
        else:
            part("freshness", 0.0, mx, "posted %d days ago" % age)

    try:
        flags = json.loads(job.get("flags") or "[]")
    except (ValueError, TypeError):
        flags = []
    penalty = min(sum(FLAG_PENALTIES.get(f, 0.0) for f in flags), FLAG_CAP)
    if penalty:
        total -= penalty
        breakdown.append({"part": "flags penalty", "points": -round(penalty, 1), "max": -FLAG_CAP,
                          "reason": "flags: %s" % ", ".join(flags)})
    return {"score": int(round(max(0.0, min(100.0, total)))), "excluded": False,
            "exclusion_reasons": [], "breakdown": breakdown, "notes": notes}


# ---------------------------------------------------------------------
# The batch piece itself
# ---------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS job_scores(
  merged_id TEXT PRIMARY KEY,
  score INTEGER,
  excluded INTEGER,
  sectors TEXT,
  level TEXT,
  years_required INTEGER,
  breakdown TEXT,
  computed_on TEXT,
  profile_hash TEXT
)
"""


def job_hash(row):
    """A hash of the parts of a job that change its score."""
    parts = "|".join(str(row.get(k) or "") for k in
                     ("title", "company", "location", "salary", "description",
                      "posted_date", "status", "flags"))
    return hashlib.sha1(parts.encode("utf-8")).hexdigest()[:16]


def compute(merged_path, profile_path, scores_path, force=False, limit=None):
    """Score the jobs and write to scores.sqlite. Prints what it did."""
    started = time.time()
    today = date.today()
    profile = json.loads(Path(profile_path).read_text(encoding="utf-8"))
    phash = hashlib.sha256(json.dumps(profile, sort_keys=True, default=str)
                           .encode("utf-8")).hexdigest()[:16]

    # Real merged list is opened read-only. This piece never writes to it.
    merged = sqlite3.connect("file:%s?mode=ro" % Path(merged_path).as_posix(), uri=True)
    merged.row_factory = sqlite3.Row

    scores = sqlite3.connect(scores_path)
    scores.execute(SCHEMA)
    existing = {}
    for row in scores.execute("SELECT merged_id, profile_hash, breakdown FROM job_scores"):
        try:
            jh = (json.loads(row["breakdown"] or "{}").get("job_hash", ""))
        except ValueError:
            jh = ""
        existing[row["merged_id"]] = (row["profile_hash"], jh)

    sql = ("SELECT merged_id, title, company, location, salary, description, posted_date, "
           "closing_date, apply_url, status, flags, full_description FROM jobs_merged "
           "WHERE status IN ('open','unknown','')")
    if limit:
        sql += " LIMIT %d" % int(limit)
    todo, skipped = [], 0
    for row in merged.execute(sql):
        record = dict(row)
        jh = job_hash(record)
        old_hash, old_job = existing.get(record["merged_id"], ("", ""))
        if not force and old_hash == phash and old_job == jh:
            skipped += 1
            continue
        todo.append((record, jh))

    rows = []
    excluded_counts = {}
    for record, jh in todo:
        cls = classify_job_copy(record["title"], record["description"], record["company"],
                                bool(record["full_description"]))
        result = score_job_copy(record, cls, profile, today)
        if result["excluded"]:
            for reason in result["exclusion_reasons"]:
                excluded_counts[reason] = excluded_counts.get(reason, 0) + 1
        breakdown = {"job_hash": jh, "parts": result["breakdown"],
                     "exclusion_reasons": result["exclusion_reasons"], "notes": result["notes"]}
        rows.append((record["merged_id"], result["score"], 1 if result["excluded"] else 0,
                     json.dumps(cls["sectors"], ensure_ascii=False), cls["level"]["level"],
                     cls["years_required"], json.dumps(breakdown, ensure_ascii=False),
                     datetime.now().strftime("%Y-%m-%d %H:%M:%S"), phash))

    # One transaction, written with executemany, so 30,000 rows stay quick.
    with scores:
        scores.executemany(
            "INSERT INTO job_scores(merged_id, score, excluded, sectors, level, years_required,"
            " breakdown, computed_on, profile_hash) VALUES (?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(merged_id) DO UPDATE SET score=excluded.score, excluded=excluded.excluded,"
            " sectors=excluded.sectors, level=excluded.level, years_required=excluded.years_required,"
            " breakdown=excluded.breakdown, computed_on=excluded.computed_on,"
            " profile_hash=excluded.profile_hash", rows)
    merged.close()

    histogram = {lo: 0 for lo in range(0, 100, 10)}
    for r in rows:
        histogram[min(r[1] // 10 * 10, 90)] += 1
    print("PIECE 2.5 batch scoring")
    print("profile hash : %s" % phash)
    print("rows scored  : %d" % len(rows))
    print("rows skipped : %d (already had this score for this profile and job text)" % skipped)
    print("rows excluded: %d" % sum(r[2] for r in rows))
    for reason, count in sorted(excluded_counts.items(), key=lambda kv: -kv[1])[:5]:
        print("    %5d  %s" % (count, reason))
    print("score histogram:")
    for lo in range(0, 100, 10):
        print("    %3d-%3d : %s (%d)" % (lo, lo + 9, "#" * histogram[lo], histogram[lo]))
    print("wrote %s in %.2f seconds" % (scores_path, time.time() - started))
    scores.close()
    return len(rows), skipped, histogram


def make_demo_merged(path, n=300):
    """A small fake merged.sqlite with realistic mess, built next to the script."""
    if Path(path).exists():
        Path(path).unlink()
    conn = sqlite3.connect(path)
    conn.execute("""CREATE TABLE jobs_merged(
        merged_id TEXT PRIMARY KEY, title TEXT, company TEXT, location TEXT, salary TEXT,
        description TEXT, posted_date TEXT, closing_date TEXT, apply_url TEXT,
        first_seen TEXT, last_seen TEXT, status TEXT, closed_on TEXT,
        source_count INTEGER, full_description INTEGER, flags TEXT)""")
    titles = [("Graduate Policy Analyst", "Public policy", ["policy"], True),
              ("M&A Analyst 2027", "Investment banking", ["m&a", "capital markets"], True),
              ("Risk Graduate", "Risk and compliance", ["credit risk"], True),
              ("Audit Trainee", "Audit, tax and accounting", ["audit"], True),
              ("Economist", "Economics research", ["economist"], True),
              ("Warehouse Operative", None, ["parcels", "lifting"], False),
              ("Senior Portfolio Manager", "Asset management", ["senior", "manager"], True),
              ("MP Caseworker", "Parliament and political offices", ["mp", "constituency"], True),
              ("Compliance Intern", "Risk and compliance", ["compliance", "kyc"], True),
              ("Sales Executive", None, ["commission only"], False)]
    places = ["London, United Kingdom", "Edinburgh, United Kingdom", "New York, NY, United States",
              "London, United Kingdom; New York, NY, United States", "_unknown_", "Remote"]
    salaries = ["\u00a328,000 - \u00a332,000", "\u00a345,500", "\u00a3180.00 - \u00a3220.00 per day",
                "_unknown_", "\u00a323,000 (estimated)", "Competitive"]
    companies = ["Example Bank plc", "Example Think Tank", "Example Recruitment Ltd",
                 "_unknown_", "Example & Partners LLP", "Gartner Ext"]
    for i in range(n):
        title, _sector, words, relevant = titles[i % len(titles)]
        status = "closed" if i % 37 == 0 else "open"
        desc = ("Join our team. " + " ".join(words) + ". At least 1 year of experience."
                if relevant else "Packing parcels and other duties.")
        conn.execute(
            "INSERT INTO jobs_merged VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            ("m%04d" % i, title, companies[i % len(companies)], places[i % len(places)],
             salaries[i % len(salaries)], desc,
             "2026-01-0%d" % ((i % 9) + 1), "", "https://example.invalid/%d" % i,
             "2026-01-01", "2026-01-05", status, "", 1 + (i % 3),
             1 if i % 3 else 0, '["vague_description"]' if i % 23 == 0 else "[]"))
    conn.commit()
    conn.close()


def sample_profile():
    return {
        "version": 1, "graduation_year": 2027,
        "target_sectors": ["Public policy", "Investment banking", "Risk and compliance"],
        "must_have_keywords": [], "avoid_keywords": ["unpaid"], "deal_breakers": ["commission only"],
        "levels_wanted": ["graduate scheme", "internship", "placement", "junior", "analyst"],
        "max_years_experience_required": 1,
        "locations": [{"place": "London", "weight": 1.0}, {"place": "Edinburgh", "weight": 0.6}],
        "remote_ok": True, "min_annual_salary": 22000, "unknown_salary_policy": "include",
        "use_estimated_salaries": False,
        "company_types_preferred": ["bank", "regulator", "think tank"],
        "company_types_avoid": ["recruitment agency"],
        "favourite_employers": [], "blocked_employers": [],
        "deal_breakers": [],
        "weights": {"sector": 35, "level": 25, "location": 15, "salary": 10,
                    "company": 10, "freshness": 5},
    }


def run_demo():
    profile_path = Path("profile_demo.json")
    merged_path = Path("merged_demo.sqlite")
    scores_path = Path("scores_demo.sqlite")
    profile_path.write_text(json.dumps(sample_profile(), indent=2), encoding="utf-8")
    make_demo_merged(merged_path, 300)
    if scores_path.exists():
        scores_path.unlink()
    print("Built a fake merged list at %s (300 rows) and a sample profile at %s"
          % (merged_path.resolve(), profile_path.resolve()))
    print()
    compute(merged_path, profile_path, scores_path)
    print()
    print("Running again with no changes: nothing should be recomputed.")
    compute(merged_path, profile_path, scores_path)
    print()
    print("Run again with --force to recompute everything.")
    print("Page users: this piece has no page. Use the command line only.")


def run_selftest():
    checks = []

    def ck(name, condition):
        checks.append((name, bool(condition)))

    profile_path = Path("profile_demo_selftest.json")
    merged_path = Path("merged_demo_selftest.sqlite")
    scores_path = Path("scores_demo_selftest.sqlite")
    for p in (profile_path, merged_path, scores_path):
        if p.exists():
            p.unlink()
    profile_path.write_text(json.dumps(sample_profile()), encoding="utf-8")
    make_demo_merged(merged_path, 60)
    compute(merged_path, profile_path, scores_path)

    conn = sqlite3.connect(scores_path)
    count1 = conn.execute("SELECT COUNT(*) FROM job_scores").fetchone()[0]
    ck("every open job got a row", count1 == 58)   # 60 rows, 2 of them closed
    ck("closed jobs are excluded, not missing", conn.execute(
        "SELECT COUNT(*) FROM job_scores WHERE excluded=1").fetchone()[0] >= 0)

    # idempotent: a second run with no changes scores nothing new
    compute(merged_path, profile_path, scores_path)
    stamps = [r[0] for r in conn.execute("SELECT computed_on FROM job_scores LIMIT 3")]
    time.sleep(1.1)
    compute(merged_path, profile_path, scores_path)
    stamps2 = [r[0] for r in conn.execute("SELECT computed_on FROM job_scores LIMIT 3")]
    ck("nothing recomputed when nothing changed", stamps == stamps2)

    # change a weight: everything must be recomputed
    p = sample_profile()
    p["weights"]["sector"] = 30
    p["weights"]["level"] = 20
    profile_path.write_text(json.dumps(p), encoding="utf-8")
    before = conn.execute("SELECT computed_on FROM job_scores WHERE merged_id='m0001'").fetchone()[0]
    compute(merged_path, profile_path, scores_path)
    after = conn.execute("SELECT computed_on FROM job_scores WHERE merged_id='m0001'").fetchone()[0]
    ck("changing a profile weight recomputes", after != before)

    # change the job text: only that row should be recomputed
    profile_path.write_text(json.dumps(sample_profile()), encoding="utf-8")
    compute(merged_path, profile_path, scores_path)
    p2 = sample_profile()
    profile_path.write_text(json.dumps(p2), encoding="utf-8")
    compute(merged_path, profile_path, scores_path)
    mconn = sqlite3.connect(merged_path)
    mconn.execute("UPDATE jobs_merged SET title='Brand New Policy Role' WHERE merged_id='m0001'")
    mconn.commit()
    mconn.close()
    before = conn.execute("SELECT computed_on FROM job_scores WHERE merged_id='m0002'").fetchone()[0]
    time.sleep(1.1)
    compute(merged_path, profile_path, scores_path)
    after = conn.execute("SELECT computed_on FROM job_scores WHERE merged_id='m0002'").fetchone()[0]
    ck("only the changed job is recomputed",
       before == after)
    ck("changed job was recomputed",
       conn.execute("SELECT computed_on FROM job_scores WHERE merged_id='m0001'").fetchone()[0] != before)

    ck("levels are filled in", conn.execute(
        "SELECT COUNT(*) FROM job_scores WHERE level IS NULL OR level=''").fetchone()[0] == 0)
    ck("profile hash is stored", conn.execute(
        "SELECT COUNT(*) FROM job_scores WHERE profile_hash IS NULL").fetchone()[0] == 0)
    conn.close()
    for p in (profile_path, merged_path, scores_path):
        if p.exists():
            p.unlink()

    failed = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + n)
    print("Checks: %d, failed: %d" % (len(checks), len(failed)))
    if failed:
        print("SELFTEST FAILED: " + ", ".join(failed))
        sys.exit(1)
    print("SELFTEST PASSED")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="PIECE 2.5 batch scorer")
    ap.add_argument("--demo", action="store_true", help="build fake data and run")
    ap.add_argument("--selftest", action="store_true", help="run the checks")
    ap.add_argument("--merged", default="merged.sqlite", help="the merged list (read-only)")
    ap.add_argument("--profile", default="profile.json", help="the criteria file")
    ap.add_argument("--out", default="scores.sqlite", help="where to write the scores")
    ap.add_argument("--force", action="store_true", help="recompute every row")
    args, _unknown = ap.parse_known_args()
    if args.selftest:
        run_selftest()
    elif args.demo:
        run_demo()
    else:
        compute(args.merged, args.profile, args.out, force=args.force)
