"""
=====================================================================
PIECE 2.5  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Score every merged job in a batch; write job_scores
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python compute_scores.py --demo     |     python compute_scores.py --selftest
Depends on: nothing
=====================================================================

What this piece does: reads the merged job list and my profile, scores
each job, and writes job_scores into its own file, scores.sqlite.

What it deliberately does NOT do: it does not change merged.sqlite, it
does not show a page, and it does not fetch job adverts.

Copies of pieces 2.1, 2.3 and 2.4 live in this file on purpose.
They will be de-duplicated when the pieces are connected. This file
does not import them.
"""

import hashlib
import json
import random
import re
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Extra column content_hash is not in the brief's table drawing.
# It is how this piece tells that the job text changed. See Assumptions.
SCORE_COLUMNS = (
    "merged_id", "score", "excluded", "sectors", "level", "years_required",
    "breakdown", "computed_on", "profile_hash", "content_hash",
)

DAYS_PER_YEAR = 260
WEEKS_PER_YEAR = 52
MONTHS_PER_YEAR = 12
HOURS_PER_YEAR = 1950
ANNUAL_BARE_MINIMUM = 10000
FULL_SECTOR_POINTS = 6.0
MAX_PENALTY = 15
PENALTIES = {
    "no_apply_link": 5,
    "pay_to_apply": 10,
    "vague_description": 5,
    "possible_repost": 3,
    "no_company": 4,
    "snippet_only": 2,
}
WEIGHT_KEYS = ["sector", "level", "location", "salary", "company", "freshness"]
ENTRY_LEVELS = {
    "graduate scheme", "internship", "placement", "apprenticeship",
    "trainee", "junior", "analyst", "entry level",
}
SCORING_FIELDS = [
    "graduation_year", "target_sectors", "must_have_keywords", "avoid_keywords",
    "levels_wanted", "max_years_experience_required", "locations", "remote_ok",
    "min_annual_salary", "unknown_salary_policy", "use_estimated_salaries",
    "company_types_preferred", "company_types_avoid", "favourite_employers",
    "blocked_employers", "deal_breakers", "weights",
]

# Shorter copies of the 2.3 lists. Enough for the demo titles and the self-test.
SECTOR_TERMS = {
    "Investment banking": ["investment banking", "m&a", "capital markets", "corporate finance"],
    "Asset management": ["asset management", "portfolio management", "investment management"],
    "Trading and quant": ["quantitative", "trading", "trader", "derivatives"],
    "Risk and compliance": ["risk", "compliance", "financial crime"],
    "Audit, tax and accounting": ["audit", "tax", "accounting", "aca"],
    "Consulting and strategy": ["consulting", "strategy"],
    "Central banks and regulators": ["bank of england", "fca", "pra", "regulator"],
    "Fintech": ["fintech", "payments"],
    "Insurance": ["insurance", "underwriting", "actuarial"],
    "Public policy": ["public policy", "policy", "consultation"],
    "Think tanks and research": ["think tank", "policy research"],
    "Civil service and government": ["civil service", "fast stream"],
    "Parliament and political offices": ["parliament", "select committee", "mp"],
    "Public affairs and lobbying": ["public affairs", "lobbying"],
    "Charity and NGO": ["charity", "ngo"],
    "Economics research": ["economist", "economics research"],
}
LEVEL_TERMS = [
    ("graduate scheme", ["graduate scheme", "graduate programme", "graduate program", "grad scheme"]),
    ("internship", ["internship", "intern"]),
    ("placement", ["placement"]),
    ("apprenticeship", ["apprenticeship", "apprentice"]),
    ("trainee", ["trainee"]),
    ("junior", ["junior"]),
    ("analyst", ["analyst"]),
    ("entry level", ["entry level", "entry-level"]),
]
EXPERIENCED_TERMS = ["senior", "head of", "director", "vice president", "vp", "principal", "lead", "manager"]
LEVEL_EXCEPTIONS = [
    ("graduate manager scheme", "graduate scheme"),
    ("graduate management scheme", "graduate scheme"),
    ("graduate programme manager", "experienced"),
    ("graduate program manager", "experienced"),
    ("intern programme lead", "experienced"),
    ("intern program lead", "experienced"),
]
UK_PHRASES = ["united kingdom", "london", "edinburgh", "manchester", "birmingham", "glasgow", "uk", "england", "scotland", "wales"]
NON_UK_PHRASES = ["united states", "new york", "paris", "france", "singapore", "dubai", "hong kong"]
_NUMBER_RE = re.compile(r"(?:£\s*)?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s*([kK])?")
_YEAR_RANGE_RE = re.compile(r"(\d+)\s*-\s*(\d+)\s*\+?\s*years?", re.I)
_YEAR_AT_LEAST_RE = re.compile(r"(?:at least|minimum(?:\s+of)?)\s*(\d+)\s*\+?\s*years?", re.I)
_YEAR_PLUS_RE = re.compile(r"(\d+)\s*\+\s*years?", re.I)


def sample_profile():
    """Fake profile. Same shape as piece 2.2. Not a real person."""
    return {
        "version": 1,
        "graduation_year": 2027,
        "target_sectors": ["Investment banking", "Asset management", "Public policy"],
        "must_have_keywords": [],
        "avoid_keywords": ["unpaid", "commission only"],
        "levels_wanted": ["graduate scheme", "internship", "placement", "junior"],
        "max_years_experience_required": 1,
        "locations": [
            {"place": "London", "weight": 1.0},
            {"place": "Edinburgh", "weight": 0.6},
        ],
        "remote_ok": True,
        "min_annual_salary": 25000,
        "unknown_salary_policy": "include",
        "use_estimated_salaries": False,
        "company_types_preferred": ["bank", "asset manager", "regulator", "think tank"],
        "company_types_avoid": ["recruitment agency"],
        "favourite_employers": ["Example Bank"],
        "blocked_employers": ["Blocked Recruiters Ltd"],
        "deal_breakers": [],
        "weights": {"sector": 35, "level": 25, "location": 15, "salary": 10, "company": 10, "freshness": 5},
    }


def profile_hash(data):
    """Same idea as piece 2.2: version is not part of the hash."""
    scoring = {key: data.get(key) for key in SCORING_FIELDS}
    payload = json.dumps(scoring, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def content_hash(job):
    """Hash of the job text that can change a score. Stored so we can skip fresh rows."""
    parts = [
        job.get("title"), job.get("company"), job.get("location"), job.get("salary"),
        job.get("description"), job.get("status"), job.get("posted_date"),
        job.get("closing_date"), job.get("apply_url"), job.get("flags"),
    ]
    payload = "|".join("" if part is None else str(part) for part in parts)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _missing(value):
    if value is None:
        return True
    text = str(value).strip()
    return text == "" or text == "_unknown_"


def _has(text, phrase):
    return re.search(r"\b" + re.escape(phrase) + r"\b", text or "", re.I) is not None


def _norm(text):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(text or "").casefold()).split())


# --- copy of the salary reader (piece 2.1), shortened but same rules we need ---
def parse_salary(text):
    result = {
        "min": None, "max": None, "period": "unknown", "trust": "unknown",
        "annual_min": None, "annual_max": None,
        "estimate_annual_min": None, "estimate_annual_max": None,
    }
    original = "" if text is None else str(text).strip()
    if original == "" or original.casefold() == "_unknown_":
        return result
    if re.search(r"[€$]", original):
        result["notes_currency"] = "not GBP"
        return result
    cleaned = re.sub(r"\(estimated\)|\(unreliable\)", " ", original, flags=re.I)
    period_blocked = re.search(r"period not stated", original, re.I) is not None
    numbers = []
    for match in _NUMBER_RE.finditer(cleaned):
        value = float(match.group(1).replace(",", "") + (("." + match.group(2)) if match.group(2) else ""))
        if match.group(3):
            value *= 1000.0
        numbers.append(value)
    if not numbers:
        return result
    result["min"] = numbers[0]
    result["max"] = numbers[1] if len(numbers) > 1 else numbers[0]
    if result["min"] > result["max"]:
        result["min"], result["max"] = result["max"], result["min"]
    if period_blocked:
        result["trust"] = "unreliable"
        return result
    lower = cleaned.casefold()
    if "per hour" in lower or "hourly" in lower:
        result["period"] = "hour"
    elif "per day" in lower or "daily" in lower:
        result["period"] = "day"
    elif "per week" in lower:
        result["period"] = "week"
    elif "per month" in lower:
        result["period"] = "month"
    elif "per annum" in lower or "a year" in lower or "p.a" in lower:
        result["period"] = "year"
    else:
        representative = result["max"] if result["max"] is not None else result["min"]
        result["period"] = "year" if representative >= ANNUAL_BARE_MINIMUM else "unknown"
    result["trust"] = "estimated_by_source" if re.search(r"\(estimated\)", original, re.I) else "stated"
    if result["period"] == "year":
        result["annual_min"] = result["min"]
        result["annual_max"] = result["max"]
    elif result["period"] == "day":
        result["estimate_annual_min"] = None if result["min"] is None else result["min"] * DAYS_PER_YEAR
        result["estimate_annual_max"] = None if result["max"] is None else result["max"] * DAYS_PER_YEAR
    elif result["period"] == "hour":
        result["estimate_annual_min"] = None if result["min"] is None else result["min"] * HOURS_PER_YEAR
        result["estimate_annual_max"] = None if result["max"] is None else result["max"] * HOURS_PER_YEAR
    elif result["period"] == "week":
        result["estimate_annual_min"] = None if result["min"] is None else result["min"] * WEEKS_PER_YEAR
        result["estimate_annual_max"] = None if result["max"] is None else result["max"] * WEEKS_PER_YEAR
    elif result["period"] == "month":
        result["estimate_annual_min"] = None if result["min"] is None else result["min"] * MONTHS_PER_YEAR
        result["estimate_annual_max"] = None if result["max"] is None else result["max"] * MONTHS_PER_YEAR
    return result


def _years_required(text):
    if _missing(text):
        return None
    found = []
    masked = YEAR_RANGE_SUB(text, found)
    for match in _YEAR_AT_LEAST_RE.finditer(masked):
        found.append(int(match.group(1)))
    for match in _YEAR_PLUS_RE.finditer(masked):
        found.append(int(match.group(1)))
    if not found:
        return None
    return max(found)


def YEAR_RANGE_SUB(text, found):
    def replacer(match):
        found.append(int(match.group(1)))
        return " "
    return _YEAR_RANGE_RE.sub(replacer, text)


def classify_job(title, description, company, full_description):
    """Copy of piece 2.3, smaller keyword lists, same result shape."""
    notes = []
    if _missing(title):
        notes.append("no title")
    title_text = "" if _missing(title) else str(title)
    description_text = "" if _missing(description) else str(description)
    is_full = full_description not in (0, "0", False, None, "")
    sectors = []
    for name, terms in SECTOR_TERMS.items():
        title_hits = [term for term in terms if _has(title_text, term)]
        desc_hits = [term for term in terms if _has(description_text, term)]
        points = len(title_hits) * 2.0 * 3.0
        desc_points = len(desc_hits) * 2.0
        if not is_full:
            desc_points = min(desc_points, 1.0)
            if description_text:
                notes.append("snippet only")
        total = points + desc_points
        if total < 4:
            continue
        evidence = []
        for term in title_hits + desc_hits:
            if term not in evidence:
                evidence.append(term)
        sectors.append({
            "name": name,
            "points": total,
            "evidence": evidence,
            "where": "title" if title_hits else "description",
        })
    sectors.sort(key=lambda item: (-item["points"], item["name"]))
    sectors = sectors[:3]
    # notes may repeat "snippet only" once per sector. Keep one.
    if notes.count("snippet only") > 1:
        notes = [item for item in notes if item != "snippet only"]
        notes.append("snippet only")

    combined = (title_text + " " + description_text).strip()
    level = "unclear"
    level_evidence = []
    for phrase, forced in LEVEL_EXCEPTIONS:
        if _has(combined, phrase):
            level = forced
            level_evidence = [phrase]
            break
    else:
        experienced = [term for term in EXPERIENCED_TERMS if _has(combined, term)]
        if experienced:
            level = "experienced"
            level_evidence = experienced
        else:
            for level_name, phrases in LEVEL_TERMS:
                found = [phrase for phrase in phrases if _has(combined, phrase)]
                if found:
                    level = level_name
                    level_evidence = found
                    break
    company_type = "unknown"
    company_text = "" if _missing(company) else str(company)
    for phrase, guessed in (
        ("recruitment", "recruitment agency"),
        ("resourcing", "recruitment agency"),
        ("asset management", "asset manager"),
        ("bank", "bank"),
        ("consulting", "consultancy"),
    ):
        if _has(company_text, phrase):
            company_type = guessed
            break
    return {
        "sectors": sectors,
        "level": level,
        "level_evidence": level_evidence,
        "years_required": _years_required(combined),
        "company_type_guess": company_type,
        "company_type_is_guess": True,
        "notes": notes,
    }


def _judge_uk(location):
    if _missing(location):
        return "unsure"
    places = [part.strip() for part in str(location).split(";") if part.strip()]
    saw_uk = False
    saw_outside = False
    saw_unsure = False
    for place in places:
        is_uk = any(_has(place, phrase) for phrase in UK_PHRASES)
        if _has(place, "york") and not _has(place, "new york"):
            is_uk = True
        is_outside = any(_has(place, phrase) for phrase in NON_UK_PHRASES)
        if is_uk:
            saw_uk = True
        elif is_outside:
            saw_outside = True
        else:
            saw_unsure = True
    if saw_uk:
        return "uk"
    if saw_outside and not saw_unsure:
        return "outside"
    return "unsure"


def _weights(profile, notes):
    given = profile.get("weights") or {}
    raw = {}
    for key in WEIGHT_KEYS:
        try:
            raw[key] = max(0.0, float(given.get(key, 0) or 0))
        except (TypeError, ValueError):
            raw[key] = 0.0
    total = sum(raw.values())
    if total and abs(total - 100.0) > 0.001:
        notes.append("weights did not sum to 100; normalised to 100")
        return {key: value * 100.0 / total for key, value in raw.items()}
    return raw


def _best_annual(parsed, use_estimated):
    if parsed.get("trust") in ("unreliable", "unknown") and parsed.get("period") != "year":
        return None
    if parsed.get("trust") == "estimated_by_source" and not use_estimated:
        return None
    if parsed.get("period") == "year":
        values = [item for item in (parsed.get("annual_min"), parsed.get("annual_max")) if item is not None]
        return max(values) if values else None
    if use_estimated:
        values = [item for item in (parsed.get("estimate_annual_min"), parsed.get("estimate_annual_max")) if item is not None]
        return max(values) if values else None
    return None


def score_job(job, classification, profile, today):
    """Copy of piece 2.4. Same return shape. Missing fields do not crash."""
    job = job or {}
    classification = classification or {}
    profile = profile or {}
    notes = []
    reasons = []
    weights = _weights(profile, notes)
    text = "%s\n%s" % (job.get("title") or "", job.get("description") or "")

    if any(_norm(name) and _norm(name) in _norm(job.get("company")) for name in (profile.get("blocked_employers") or [])):
        reasons.append("blocked employer")
    for word in (profile.get("avoid_keywords") or []) + (profile.get("deal_breakers") or []):
        if word and _has(text, word):
            reasons.append("avoid or deal breaker: %s" % word)
    if str(job.get("status") or "").casefold() == "closed":
        reasons.append("job is closed")
    years_required = classification.get("years_required")
    try:
        limit = int(profile.get("max_years_experience_required"))
    except (TypeError, ValueError):
        limit = None
    if years_required is not None and limit is not None and int(years_required) > limit:
        reasons.append("years required (%s) is more than the maximum (%s)" % (years_required, limit))
    level = classification.get("level") or "unclear"
    wanted = profile.get("levels_wanted") or []
    if level == "experienced" and wanted and all(item in ENTRY_LEVELS for item in wanted):
        reasons.append("level is experienced and the profile only wants entry-level roles")
    if _judge_uk(job.get("location")) == "outside":
        reasons.append("location appears to be outside the UK")

    parts = []
    sector_max = weights["sector"]
    matched = [item for item in (classification.get("sectors") or []) if item.get("name") in set(profile.get("target_sectors") or [])]
    if sector_max == 0:
        sector_points = 0
        sector_reason = "sector weight is 0 so this part is off"
    elif not matched:
        sector_points = 0
        sector_reason = "no classified sector is in the target sectors"
    else:
        best = max(matched, key=lambda item: item.get("points") or 0)
        sector_points = sector_max * min(1.0, float(best["points"]) / FULL_SECTOR_POINTS)
        sector_reason = "matches %s" % best["name"]
    parts.append({"part": "sector", "points": round(sector_points, 2), "max": round(sector_max, 2), "reason": sector_reason})

    level_max = weights["level"]
    if level in wanted:
        level_points = level_max
        level_reason = "level %s is wanted" % level
    elif level in ("analyst", "entry level"):
        level_points = level_max * 0.5
        level_reason = "level %s gets half points" % level
    else:
        level_points = 0
        level_reason = "level %s gets no points" % level
    parts.append({"part": "level", "points": round(level_points, 2), "max": round(level_max, 2), "reason": level_reason})

    location_max = weights["location"]
    places = [] if _missing(job.get("location")) else [part.strip() for part in str(job.get("location")).split(";")]
    best_weight = None
    for place in places:
        for wanted_place in profile.get("locations") or []:
            name = wanted_place.get("place") or ""
            if name and _norm(name) in _norm(place):
                weight = float(wanted_place.get("weight") or 0)
                if best_weight is None or weight > best_weight:
                    best_weight = weight
    remote = bool(profile.get("remote_ok")) and _has(
        " ".join([str(job.get("location") or ""), str(job.get("title") or "")]), "remote"
    )
    if location_max == 0:
        location_points, location_reason = 0, "location weight is 0 so this part is off"
    elif remote:
        location_points, location_reason = location_max, "remote is allowed"
    elif best_weight is not None:
        location_points = location_max * best_weight
        location_reason = "place weight %s" % best_weight
    elif not places:
        location_points = location_max * 0.4
        location_reason = "place unknown"
    else:
        location_points, location_reason = 0, "no place match"
    parts.append({"part": "location", "points": round(location_points, 2), "max": round(location_max, 2), "reason": location_reason})

    salary_max = weights["salary"]
    annual = _best_annual(parse_salary(job.get("salary")), bool(profile.get("use_estimated_salaries")))
    try:
        minimum = float(profile.get("min_annual_salary") or 0)
    except (TypeError, ValueError):
        minimum = 0
    if annual is None:
        policy = profile.get("unknown_salary_policy") or "include"
        if policy == "exclude":
            reasons.append("salary unknown and policy is exclude")
            salary_points, salary_reason = 0, "salary unknown and policy is exclude"
        else:
            salary_points = salary_max * 0.5
            salary_reason = "salary unknown; policy %s" % policy
    elif minimum <= 0 or annual >= minimum:
        salary_points, salary_reason = salary_max, "salary meets the minimum"
    elif annual <= 0.7 * minimum:
        salary_points, salary_reason = 0, "salary is at or below 70% of the minimum"
    else:
        fraction = (annual - 0.7 * minimum) / (minimum - 0.7 * minimum)
        salary_points = salary_max * fraction
        salary_reason = "salary is between 70% and the minimum"
    parts.append({"part": "salary", "points": round(salary_points, 2), "max": round(salary_max, 2), "reason": salary_reason})

    company_max = weights["company"]
    if any(_norm(name) and _norm(name) in _norm(job.get("company")) for name in (profile.get("favourite_employers") or [])):
        company_points, company_reason = company_max, "favourite employer"
    elif (classification.get("company_type_guess") or "unknown") in (profile.get("company_types_preferred") or []):
        company_points, company_reason = company_max * 0.7, "preferred company type"
    else:
        company_points, company_reason = 0, "company not preferred"
    parts.append({"part": "company", "points": round(company_points, 2), "max": round(company_max, 2), "reason": company_reason})

    fresh_max = weights["freshness"]
    posted = str(job.get("posted_date") or "")
    fresh_points = fresh_max * 0.4
    fresh_reason = "posted date unknown"
    if posted and today:
        try:
            days = (
                datetime.strptime(str(today)[:10], "%Y-%m-%d").date()
                - datetime.strptime(posted[:10], "%Y-%m-%d").date()
            ).days
            if days <= 7:
                fresh_points, fresh_reason = fresh_max, "posted within 7 days"
            elif days <= 30:
                fresh_points, fresh_reason = fresh_max * 0.5, "posted within 30 days"
            else:
                fresh_points, fresh_reason = 0, "posted more than 30 days ago"
        except ValueError:
            pass
    parts.append({"part": "freshness", "points": round(fresh_points, 2), "max": round(fresh_max, 2), "reason": fresh_reason})

    penalty = 0
    flags = job.get("flags") or "[]"
    if isinstance(flags, str):
        try:
            flags = json.loads(flags)
        except json.JSONDecodeError:
            flags = []
    for flag in flags or []:
        penalty += PENALTIES.get(flag, 0)
    if penalty > MAX_PENALTY:
        penalty = MAX_PENALTY
    raw = sum(item["points"] for item in parts) - penalty
    raw = min(100, max(0, raw))
    excluded = len(reasons) > 0
    return {
        "score": 0 if excluded else int(round(raw)),
        "excluded": excluded,
        "exclusion_reasons": reasons,
        "breakdown": parts,
        "notes": notes,
    }


def connect_ro(path):
    """Open a real database read-only. Demo files are still opened this way for the read."""
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True)
    connection.row_factory = sqlite3.Row
    return connection


def ensure_scores_db(path):
    connection = sqlite3.connect(str(path))
    connection.row_factory = sqlite3.Row
    connection.execute("""
        CREATE TABLE IF NOT EXISTS job_scores (
            merged_id TEXT PRIMARY KEY,
            score INTEGER,
            excluded INTEGER,
            sectors TEXT,
            level TEXT,
            years_required INTEGER,
            breakdown TEXT,
            computed_on TEXT,
            profile_hash TEXT,
            content_hash TEXT
        )
    """)
    connection.execute("CREATE INDEX IF NOT EXISTS idx_job_scores_score ON job_scores(score)")
    connection.commit()
    return connection


def compute_scores(merged_path, profile_path, scores_path, force=False, today=None):
    """
    Score open, unknown and closed jobs. Closed jobs are written as excluded.
    Only stale rows are recomputed unless force is true.
    Returns a dict of counts. Also prints that dict when called from the command line.
    """
    started = time.perf_counter()
    today = today or datetime.now().strftime("%Y-%m-%d")
    profile = json.loads(Path(profile_path).read_text(encoding="utf-8-sig"))
    current_hash = profile_hash(profile)
    scores = ensure_scores_db(scores_path)
    existing = {}
    for row in scores.execute("SELECT merged_id, profile_hash, content_hash FROM job_scores"):
        existing[row["merged_id"]] = (row["profile_hash"], row["content_hash"])

    merged = connect_ro(merged_path)
    scored = 0
    skipped = 0
    batch = []
    reason_counts = {}

    def flush():
        if not batch:
            return
        # INSERT OR REPLACE avoids a clash with the column named "excluded".
        scores.executemany(
            """
            INSERT OR REPLACE INTO job_scores (
                merged_id, score, excluded, sectors, level, years_required,
                breakdown, computed_on, profile_hash, content_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            batch,
        )
        batch.clear()

    cursor = merged.execute("SELECT * FROM jobs_merged")
    while True:
        rows = cursor.fetchmany(200)
        if not rows:
            break
        for row in rows:
            job = dict(row)
            digest = content_hash(job)
            previous = existing.get(job["merged_id"])
            if not force and previous == (current_hash, digest):
                skipped += 1
                continue
            classification = classify_job(
                job.get("title"), job.get("description"), job.get("company"), job.get("full_description"),
            )
            result = score_job(job, classification, profile, today)
            for reason in result["exclusion_reasons"]:
                reason_counts[reason] = reason_counts.get(reason, 0) + 1
            sector_names = [item["name"] for item in classification.get("sectors") or []]
            years = classification.get("years_required")
            batch.append((
                job["merged_id"],
                int(result["score"]),
                1 if result["excluded"] else 0,
                json.dumps(sector_names, ensure_ascii=True),
                classification.get("level") or "unclear",
                years,
                json.dumps({
                    "parts": result["breakdown"],
                    "exclusion_reasons": result["exclusion_reasons"],
                    "notes": result["notes"],
                }, ensure_ascii=True),
                today,
                current_hash,
                digest,
            ))
            scored += 1
            if len(batch) >= 200:
                flush()
    flush()
    scores.commit()
    merged.close()

    excluded = scores.execute("SELECT COUNT(*) AS n FROM job_scores WHERE excluded = 1").fetchone()["n"]
    histogram = {("%s-%s" % (start, start + 9) if start < 100 else "100"): 0 for start in list(range(0, 100, 10)) + [100]}
    for row in scores.execute("SELECT score FROM job_scores"):
        score = int(row["score"] or 0)
        if score >= 100:
            histogram["100"] += 1
        else:
            start = (score // 10) * 10
            histogram["%s-%s" % (start, start + 9)] += 1
    top_reasons = sorted(reason_counts.items(), key=lambda item: (-item[1], item[0]))[:5]
    seconds = round(time.perf_counter() - started, 3)
    scores.close()
    return {
        "scored": scored,
        "skipped": skipped,
        "excluded": excluded,
        "top_reasons": top_reasons,
        "histogram": histogram,
        "seconds": seconds,
        "profile_hash": current_hash,
    }


def print_stats(stats):
    print("Rows scored this run: %s" % stats["scored"])
    print("Rows skipped (already up to date): %s" % stats["skipped"])
    print("Rows excluded in the table: %s" % stats["excluded"])
    print("Top exclusion reasons this run:")
    if not stats["top_reasons"]:
        print("  (none)")
    for reason, count in stats["top_reasons"]:
        print("  %s: %s" % (count, reason))
    print("Score histogram:")
    for label, count in stats["histogram"].items():
        bar = "#" * min(count, 40)
        print("  %-7s %4s %s" % (label, count, bar))
    print("Time taken: %s seconds" % stats["seconds"])


def _create_merged(path, jobs):
    if path.exists():
        path.unlink()
    connection = sqlite3.connect(str(path))
    connection.execute("""
        CREATE TABLE jobs_merged (
            merged_id TEXT PRIMARY KEY,
            title TEXT, company TEXT, location TEXT, salary TEXT, description TEXT,
            posted_date TEXT, closing_date TEXT, apply_url TEXT,
            first_seen TEXT, last_seen TEXT, status TEXT, closed_on TEXT,
            source_count INTEGER, full_description INTEGER, flags TEXT
        )
    """)
    connection.executemany(
        """
        INSERT INTO jobs_merged VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        jobs,
    )
    connection.commit()
    connection.close()


def _job_tuple(merged_id, title, company, location, salary, description, posted, status, flags="[]"):
    closed_on = posted if status == "closed" else ""
    return (
        merged_id, title, company, location, salary, description,
        posted, "", "https://example.invalid/" + merged_id,
        posted, posted, status, closed_on, 1, 1, flags,
    )


def build_demo_jobs(count, today):
    """Fake merged rows with the messy cases the brief asked for. Seeded, so the demo is stable."""
    rng = random.Random(25)
    titles = [
        ("Investment Banking Analyst", "Example Bank", "A graduate-friendly investment banking analyst seat."),
        ("Public Policy Intern", "Example Think Tank", "Public policy internship working on a consultation."),
        ("Asset Management Junior", "Harbour Asset Management", "Asset management junior supporting a portfolio."),
        ("Audit Trainee", "Ledger Partners", "ACA audit trainee programme."),
        ("Risk Analyst", "Example Bank", "Market risk reporting."),
        ("Fast Stream Generalist", "Cabinet Office", "Civil Service Fast Stream."),
        ("Quantitative Trader", "Example Trading", "Graduate quantitative trading role."),
        ("Consulting Analyst", "Example Consulting", "Consulting analyst on a graduate scheme."),
        ("Charity Campaigns Assistant", "River Trust", "Charity campaigns assistant."),
        ("Office Coordinator", "Random Widgets", "General office coordination. No sector words."),
    ]
    locations = [
        "London, United Kingdom",
        "Edinburgh, Scotland",
        "Manchester, United Kingdom",
        "London, United Kingdom; New York, NY, United States",
        "New York, NY, United States",
        "Remote",
        "_unknown_",
        "Bristol, United Kingdom",
    ]
    salaries = [
        "£32,000", "£28,000 - £34,000", "£45,000", "_unknown_",
        "Competitive", "£180.00 - £220.00 per day", "£12.50 per hour",
        "£15,000", "£23,000 (estimated)",
    ]
    jobs = []
    for index in range(count):
        title, company, description = titles[index % len(titles)]
        if index % 23 == 0:
            title = "Unpaid " + title
        status = "closed" if index % 17 == 0 else ("unknown" if index % 29 == 0 else "open")
        posted_offset = rng.choice([1, 3, 10, 20, 45, 80])
        posted = (datetime.strptime(today, "%Y-%m-%d").date() - timedelta(days=posted_offset)).isoformat()
        flags = "[]"
        if index % 31 == 0:
            flags = '["no_apply_link"]'
        if index % 11 == 0:
            description = description[:40]
            full = 0
        else:
            full = 1
        row = list(_job_tuple(
            "m%04d" % index,
            title,
            company,
            locations[index % len(locations)],
            salaries[index % len(salaries)],
            description,
            posted,
            status,
            flags,
        ))
        row[14] = full
        jobs.append(tuple(row))
    return jobs


def run_demo():
    folder = HERE / "demo_2_5"
    folder.mkdir(exist_ok=True)
    today = "2026-04-10"
    merged_path = folder / "merged.sqlite"
    profile_path = folder / "profile.json"
    scores_path = folder / "scores.sqlite"
    if scores_path.exists():
        scores_path.unlink()
    jobs = build_demo_jobs(300, today)
    _create_merged(merged_path, jobs)
    profile_path.write_text(json.dumps(sample_profile(), indent=2), encoding="utf-8")
    print("PIECE 2.5 demo - score a batch")
    print("Fake merged list: %s (300 rows)" % merged_path)
    print("Scores file: %s" % scores_path)
    print("Merged file is read with mode=ro inside compute_scores.")
    stats = compute_scores(merged_path, profile_path, scores_path, force=False, today=today)
    print_stats(stats)
    print("")
    print("Assumptions:")
    print("- scores.sqlite is separate from merged.sqlite. The merged file is opened read-only.")
    print("- content_hash is an extra column so unchanged rows can be skipped. The brief's drawing did not include it.")
    print("- Closed jobs are scored too, and written as excluded, so the table shows them.")
    print("- Copies of the salary reader, classifier and scorer are inside this file.")
    print("- Demo today is fixed at 2026-04-10 so freshness does not change by the clock.")


def run_selftest():
    folder = Path(tempfile.mkdtemp(prefix="piece_2_5_"))
    today = "2026-04-10"
    merged_path = folder / "merged.sqlite"
    profile_path = folder / "profile.json"
    scores_path = folder / "scores.sqlite"
    jobs = [
        _job_tuple("open-1", "Public Policy Intern", "Example Think Tank", "London, United Kingdom", "£28,000", "A policy internship.", "2026-04-08", "open"),
        _job_tuple("open-2", "Investment Banking Analyst", "Example Bank", "London, United Kingdom", "£40,000", "Investment banking analyst seat.", "2026-04-01", "open"),
        _job_tuple("closed-1", "Audit Trainee", "Ledger Partners", "Edinburgh, Scotland", "£27,000", "Trainee audit seat.", "2026-03-01", "closed"),
        _job_tuple("unpaid-1", "Unpaid Policy Intern", "Example Think Tank", "London, United Kingdom", "£28,000", "Unpaid internship.", "2026-04-08", "open"),
        _job_tuple("old-1", "Office Coordinator", "Random Widgets", "Manchester, United Kingdom", "_unknown_", "Makes tea.", "2025-01-01", "unknown"),
    ]
    try:
        _create_merged(merged_path, jobs)
        profile_path.write_text(json.dumps(sample_profile()), encoding="utf-8")
        first = compute_scores(merged_path, profile_path, scores_path, force=False, today=today)
        assert first["scored"] == 5, "first run scores every row"
        assert first["skipped"] == 0, "first run skips nothing"

        check = sqlite3.connect(str(scores_path))
        check.row_factory = sqlite3.Row
        closed = check.execute("SELECT score, excluded, breakdown FROM job_scores WHERE merged_id = 'closed-1'").fetchone()
        assert closed["excluded"] == 1 and closed["score"] == 0, "closed jobs are excluded"
        assert "job is closed" in closed["breakdown"], "closed reason is stored"
        unpaid = check.execute("SELECT excluded FROM job_scores WHERE merged_id = 'unpaid-1'").fetchone()
        assert unpaid["excluded"] == 1, "avoid keyword excludes"
        assert check.execute("SELECT COUNT(*) AS n FROM job_scores").fetchone()["n"] == 5, "one row per job"
        stored_hash = check.execute("SELECT profile_hash FROM job_scores LIMIT 1").fetchone()["profile_hash"]
        assert stored_hash == profile_hash(sample_profile()), "profile hash stored"
        check.close()

        second = compute_scores(merged_path, profile_path, scores_path, force=False, today=today)
        assert second["scored"] == 0 and second["skipped"] == 5, "idempotent: second run scores nothing"

        writer = sqlite3.connect(str(merged_path))
        writer.execute("UPDATE jobs_merged SET title = ? WHERE merged_id = ?", ("Changed Policy Intern", "open-1"))
        writer.commit()
        writer.close()
        third = compute_scores(merged_path, profile_path, scores_path, force=False, today=today)
        assert third["scored"] == 1 and third["skipped"] == 4, "only the changed job is recomputed"

        changed = sample_profile()
        changed["weights"]["sector"] = 40
        changed["weights"]["level"] = 20
        profile_path.write_text(json.dumps(changed), encoding="utf-8")
        fourth = compute_scores(merged_path, profile_path, scores_path, force=False, today=today)
        assert fourth["scored"] == 5 and fourth["skipped"] == 0, "changing a profile weight recomputes everything"
        check = sqlite3.connect(str(scores_path))
        assert check.execute("SELECT COUNT(*) FROM job_scores").fetchone()[0] == 5, "recompute does not duplicate rows"
        assert check.execute("SELECT profile_hash FROM job_scores LIMIT 1").fetchone()[0] == profile_hash(changed), "new hash stored"
        check.close()

        fifth = compute_scores(merged_path, profile_path, scores_path, force=True, today=today)
        assert fifth["scored"] == 5 and fifth["skipped"] == 0, "force recomputes all"
        assert "0-9" in fifth["histogram"], "histogram has the low bucket"
    except AssertionError as error:
        print("SELFTEST FAILED: " + str(error))
        sys.exit(1)
    print("SELFTEST PASSED")


def main():
    force = "--force" in sys.argv
    if "--selftest" in sys.argv:
        run_selftest()
    elif "--demo" in sys.argv:
        run_demo()
    else:
        merged = HERE / "merged.sqlite"
        profile = HERE / "profile.json"
        scores = HERE / "scores.sqlite"
        if not merged.exists() or not profile.exists():
            print("PIECE 2.5 batch scorer. This file is one stand-alone piece, not an app.")
            print("Demo:      python compute_scores.py --demo")
            print("Self-test: python compute_scores.py --selftest")
            print("Real run needs merged.sqlite and profile.json next to this script.")
            print("It writes scores.sqlite and does not modify the merged file.")
            return
        stats = compute_scores(merged, profile, scores, force=force)
        print_stats(stats)


if __name__ == "__main__":
    main()
