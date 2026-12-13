"""
=====================================================================
PIECE 2.4  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Score a job 0-100 against my criteria, with a breakdown
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python score_job.py --demo     |     python score_job.py --selftest
Depends on: nothing
=====================================================================

What this piece does: takes one job, one classification and one profile,
and returns a score from 0 to 100 plus a plain-English reason for each part.

What it deliberately does NOT do: it does not read the database, it does
not classify from scratch, and it does not save a shortlist.

The job dict uses the jobs_merged fields (title, company, location, salary,
description, posted_date, closing_date, apply_url, status, flags, ...).
The classification dict uses the piece 2.3 shape (sectors, level,
years_required, company_type_guess, company_type_is_guess).
The profile dict uses the piece 2.2 JSON shape.
This file does not import those pieces. The demo hard-codes samples.
"""

import json
import re
from datetime import datetime

# ---------------------------------------------------------------------------
# COPY of piece 2.1 salary reader. Kept in this file on purpose.
# It will be de-duplicated when the pieces are connected. Do not import 2.1.
# ---------------------------------------------------------------------------
DAYS_PER_YEAR = 260
WEEKS_PER_YEAR = 52
MONTHS_PER_YEAR = 12
HOURS_PER_YEAR = 1950
ANNUAL_BARE_MINIMUM = 10000

_NUMBER_RE = re.compile(r"(?:£\s*)?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s*([kK])?")
_PERIODS = (
    ("hour", re.compile(r"per\s*hour|\ban\s+hour\b|\bhourly\b|/hour|\bp\.?\s*h\.?\b", re.I)),
    ("day", re.compile(r"per\s*day|\ba\s+day\b|\bdaily\b|/day|\bp\.?\s*d\.?\b", re.I)),
    ("week", re.compile(r"per\s*week|\ba\s+week\b|\bweekly\b|/week|\bp\.?\s*w\.?\b", re.I)),
    ("month", re.compile(r"per\s*month|\ba\s+month\b|\bmonthly\b|/month|\bp\.?\s*m\.?\b", re.I)),
    ("year", re.compile(r"per\s*annum|\bp\.?\s*a\.?\b|\bannually\b|\bannual\b|\ba\s+year\b|\bper\s+year\b|\bpa\b", re.I)),
)
_NON_GBP_RE = re.compile(r"[€$]|\bUSD\b|\bEUR\b|\beuros?\b|\bdollars?\b", re.I)
_GBP_RE = re.compile(r"£|\bGBP\b|\bpounds?\b", re.I)
_UNKNOWN_PHRASES = ("competitive", "negotiable", "doe", "dependent on experience", "attractive package")
_PERIOD_MULTIPLIER = {
    "month": MONTHS_PER_YEAR,
    "week": WEEKS_PER_YEAR,
    "day": DAYS_PER_YEAR,
    "hour": HOURS_PER_YEAR,
}

# Fixed penalty points. The total subtracted is capped at MAX_PENALTY.
PENALTIES = {
    "no_apply_link": 5,
    "pay_to_apply": 10,
    "vague_description": 5,
    "possible_repost": 3,
    "no_company": 4,
    "snippet_only": 2,
}
MAX_PENALTY = 15

WEIGHT_KEYS = ["sector", "level", "location", "salary", "company", "freshness"]
ENTRY_LEVELS = {
    "graduate scheme", "internship", "placement", "apprenticeship",
    "trainee", "junior", "analyst", "entry level",
}
# A strong title match in piece 2.3 is 6 points. That is "full" for sector score.
FULL_SECTOR_POINTS = 6.0

UK_PHRASES = [
    "united kingdom", "great britain", "northern ireland", "england", "scotland",
    "wales", "london", "edinburgh", "manchester", "birmingham", "glasgow",
    "cardiff", "belfast", "leeds", "bristol", "liverpool", "cambridge", "oxford",
    "sheffield", "nottingham", "newcastle", "aberdeen", "dundee", "southampton",
    "brighton", "reading", "milton keynes", "coventry", "leicester", "bath",
    "exeter", "norwich", "plymouth", "swansea", "inverness", "stirling",
    "canary wharf", "westminster", "uk",
]
NON_UK_PHRASES = [
    "united states", "u.s.a", "usa", "new york", "washington", "chicago",
    "boston", "san francisco", "los angeles", "france", "paris", "germany",
    "berlin", "frankfurt", "singapore", "hong kong", "india", "mumbai",
    "dubai", "australia", "sydney", "canada", "toronto", "ireland", "dublin",
    "netherlands", "amsterdam", "switzerland", "zurich", "luxembourg",
    "china", "beijing", "shanghai", "japan", "tokyo", "spain", "madrid",
]


def _blank_salary():
    return {
        "min": None, "max": None, "currency": "", "period": "unknown",
        "annual_min": None, "annual_max": None,
        "estimate_annual_min": None, "estimate_annual_max": None,
        "trust": "unknown", "notes": [],
    }


def _note(notes, message):
    if message not in notes:
        notes.append(message)


def parse_salary(text):
    """Copy of the piece 2.1 reader. See the comment at the top of this file."""
    result = _blank_salary()
    notes = result["notes"]
    original = "" if text is None else str(text).strip()
    if original == "" or original.casefold() == "_unknown_":
        _note(notes, "empty or unknown salary text")
        return result

    trust_flag = None
    period_blocked = False
    cleaned = original
    if re.search(r"\(period not stated; not an annual figure\)", cleaned, re.I):
        period_blocked = True
        trust_flag = "unreliable"
        cleaned = re.sub(r"\(period not stated; not an annual figure\)", " ", cleaned, flags=re.I)
    if re.search(r"\(unreliable\)", cleaned, re.I):
        trust_flag = "unreliable"
        cleaned = re.sub(r"\(unreliable\)", " ", cleaned, flags=re.I)
    if re.search(r"\(estimated\)", cleaned, re.I):
        if trust_flag != "unreliable":
            trust_flag = "estimated_by_source"
        cleaned = re.sub(r"\(estimated\)", " ", cleaned, flags=re.I)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" \t-;,")

    has_gbp = _GBP_RE.search(cleaned) is not None
    has_other = _NON_GBP_RE.search(cleaned) is not None
    if has_other:
        result["trust"] = "unknown"
        _note(notes, "not GBP")
        return result

    if not re.search(r"\d", cleaned):
        return result

    result["currency"] = "GBP" if has_gbp else ""
    numbers = []
    for match in _NUMBER_RE.finditer(cleaned):
        value = float(match.group(1).replace(",", "") + (("." + match.group(2)) if match.group(2) else ""))
        if match.group(3):
            value *= 1000.0
        numbers.append(value)
    if not numbers:
        return result

    up_to = re.search(r"\bup to\b", cleaned, re.I) is not None
    from_min = re.search(r"\bfrom\b", cleaned, re.I) is not None
    trailing_plus = re.search(r"\d\s*[kK]?\s*\+", cleaned) is not None
    if len(numbers) >= 2:
        low, high = numbers[0], numbers[1]
        if low > high:
            low, high = high, low
            _note(notes, "range swapped because min was greater than max")
        result["min"], result["max"] = low, high
    elif up_to:
        result["max"] = numbers[0]
    elif from_min or trailing_plus:
        result["min"] = numbers[0]
    else:
        result["min"] = result["max"] = numbers[0]

    if period_blocked:
        result["period"] = "unknown"
        result["trust"] = "unreliable"
        return result

    stated = None
    for name, pattern in _PERIODS:
        if pattern.search(cleaned):
            stated = name
            break
    if stated:
        result["period"] = stated
    else:
        representative = result["max"] if result["max"] is not None else result["min"]
        if representative is not None and representative >= ANNUAL_BARE_MINIMUM:
            result["period"] = "year"
        else:
            result["period"] = "unknown"
            _note(notes, "number too small to be an annual salary")

    result["trust"] = trust_flag or "stated"
    if result["period"] == "year":
        result["annual_min"] = result["min"]
        result["annual_max"] = result["max"]
    elif result["period"] in _PERIOD_MULTIPLIER:
        multiplier = _PERIOD_MULTIPLIER[result["period"]]
        if result["min"] is not None:
            result["estimate_annual_min"] = round(result["min"] * multiplier, 2)
        if result["max"] is not None:
            result["estimate_annual_max"] = round(result["max"] * multiplier, 2)
        _note(notes, "annual figure is an estimate from %s" % result["period"])
    return result


def _norm(text):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", str(text or "").casefold()).split())


def _has_phrase(text, phrase):
    return re.search(r"\b" + re.escape(phrase) + r"\b", text, re.I) is not None


def _term_in_text(text, term):
    """Word match for a single word. A phrase matches as a substring."""
    if not text or not term:
        return False
    if " " in term.strip():
        return term.casefold() in text.casefold()
    return _has_phrase(text, term.strip())


def _job_text(job):
    return "%s\n%s" % (job.get("title") or "", job.get("description") or "")


def _flags(job):
    raw = job.get("flags", [])
    if raw is None or raw == "":
        return []
    if isinstance(raw, list):
        return [str(item) for item in raw]
    if isinstance(raw, str):
        try:
            loaded = json.loads(raw)
        except json.JSONDecodeError:
            return []
        if isinstance(loaded, list):
            return [str(item) for item in loaded]
    return []


def _split_places(location):
    if location is None:
        return []
    text = str(location).strip()
    if text == "" or text == "_unknown_":
        return []
    return [part.strip() for part in text.split(";") if part.strip()]


def judge_uk(location):
    """
    'uk' if any place looks like the UK.
    'outside' only if every place looks clearly outside the UK.
    'unsure' otherwise. Unsure must not exclude the job.
    """
    places = _split_places(location)
    if not places:
        return "unsure"
    saw_uk = False
    saw_outside = False
    saw_unsure = False
    for place in places:
        folded = place.casefold().replace("u.k.", "uk")
        is_uk = False
        is_outside = False
        for phrase in UK_PHRASES:
            if _has_phrase(folded, phrase):
                is_uk = True
                break
        # York is a UK city, but it is also the last word of New York.
        if _has_phrase(folded, "york") and not _has_phrase(folded, "new york"):
            is_uk = True
        for phrase in NON_UK_PHRASES:
            if _has_phrase(folded, phrase):
                is_outside = True
                break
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
    """Return the six weights. If they do not sum to 100, scale them and say so."""
    raw = {}
    given = profile.get("weights") or {}
    for key in WEIGHT_KEYS:
        try:
            value = float(given.get(key, 0) or 0)
        except (TypeError, ValueError):
            value = 0.0
        if value < 0:
            value = 0.0
        raw[key] = value
    total = sum(raw.values())
    if total == 0:
        return raw
    if abs(total - 100.0) > 0.001:
        notes.append("weights did not sum to 100; normalised to 100")
        return {key: value * 100.0 / total for key, value in raw.items()}
    return raw


def _days_since(posted, today):
    if not posted or str(posted).strip() in ("", "_unknown_"):
        return None
    if not today:
        return None
    try:
        posted_date = datetime.strptime(str(posted)[:10], "%Y-%m-%d").date()
        today_date = datetime.strptime(str(today)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return (today_date - posted_date).days


def _best_annual(parsed, use_estimated):
    """
    A figure we may compare with the minimum.
    True yearly figures are used. Estimates are used only when the profile allows them.
    Unreliable figures are not used. Returns (number or None, short label).
    """
    if parsed.get("trust") == "unreliable":
        return None, "unreliable"
    if parsed.get("trust") == "estimated_by_source" and not use_estimated:
        return None, "estimated by source"
    if parsed.get("period") == "year":
        candidates = [value for value in (parsed.get("annual_min"), parsed.get("annual_max")) if value is not None]
        if candidates:
            return max(candidates), "stated yearly"
    if use_estimated and parsed.get("period") in _PERIOD_MULTIPLIER:
        candidates = [
            value for value in (parsed.get("estimate_annual_min"), parsed.get("estimate_annual_max"))
            if value is not None
        ]
        if candidates:
            return max(candidates), "estimated yearly"
    return None, "unknown"


def _employer_hit(company, names):
    company_key = _norm(company)
    if company_key in ("", "unknown"):
        return False
    for name in names or []:
        name_key = _norm(name)
        if name_key and (company_key == name_key or name_key in company_key):
            return True
    return False


def _says_remote(job):
    blob = " ".join([
        str(job.get("location") or ""),
        str(job.get("title") or ""),
        str(job.get("description") or ""),
    ])
    return re.search(r"\b(remote|hybrid|work from home)\b", blob, re.I) is not None


def _part(parts, name, points, maximum, reason):
    parts.append({
        "part": name,
        "points": round(float(points), 2),
        "max": round(float(maximum), 2),
        "reason": reason,
    })


def _hard_exclusions(job, classification, profile):
    """Exclusions that do not need the salary maths. Salary policy is separate."""
    reasons = []
    if _employer_hit(job.get("company"), profile.get("blocked_employers")):
        reasons.append("blocked employer")

    text = _job_text(job)
    for word in profile.get("avoid_keywords") or []:
        if _term_in_text(text, word):
            reasons.append("avoid keyword: %s" % word)
    for word in profile.get("deal_breakers") or []:
        if _term_in_text(text, word):
            reasons.append("deal breaker: %s" % word)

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
    # Empty wanted list means "no level preference yet", so it does not exclude.
    if level == "experienced" and wanted and all(item in ENTRY_LEVELS for item in wanted):
        reasons.append("level is experienced and the profile only wants entry-level roles")

    judgement = judge_uk(job.get("location"))
    if judgement == "outside":
        reasons.append("location appears to be outside the UK")

    company_type = classification.get("company_type_guess") or "unknown"
    is_guess = classification.get("company_type_is_guess", True)
    avoid_types = profile.get("company_types_avoid") or []
    if company_type in avoid_types and company_type != "unknown" and not is_guess:
        reasons.append("company type is in the avoid list")
    return reasons


def _score_parts(job, classification, profile, today, weights):
    """Return (breakdown, salary_exclusion or None)."""
    parts = []

    # --- sector ---
    maximum = weights["sector"]
    if maximum == 0:
        _part(parts, "sector", 0, 0, "sector weight is 0 so this part is off")
    else:
        targets = set(profile.get("target_sectors") or [])
        matched = [
            item for item in (classification.get("sectors") or [])
            if item.get("name") in targets
        ]
        if not matched:
            points = 0.0
            reason = "no classified sector is in the target sectors"
        else:
            best = max(matched, key=lambda item: float(item.get("points") or 0))
            scale = min(1.0, float(best.get("points") or 0) / FULL_SECTOR_POINTS)
            points = maximum * scale
            evidence = ",".join("'%s'" % term for term in (best.get("evidence") or []))
            reason = "matches %s via %s words %s" % (
                best.get("name"), best.get("where") or "title", evidence or "'(none)'",
            )
        must = [item for item in (profile.get("must_have_keywords") or []) if item]
        if must:
            text = _job_text(job)
            found = [item for item in must if _term_in_text(text, item)]
            if found:
                points = min(maximum, points + (0.2 * maximum))
                reason += "; must-have keywords found: %s" % ", ".join(found)
            else:
                reason += "; must-have keywords not found"
        _part(parts, "sector", points, maximum, reason)

    # --- level ---
    maximum = weights["level"]
    level = classification.get("level") or "unclear"
    wanted = profile.get("levels_wanted") or []
    if maximum == 0:
        _part(parts, "level", 0, 0, "level weight is 0 so this part is off")
    elif level in wanted:
        _part(parts, "level", maximum, maximum, "level %s is one you want" % level)
    elif level in ("analyst", "entry level") and level not in wanted:
        _part(parts, "level", maximum * 0.5, maximum, "level %s is close to entry level, but it is not in the wanted list, so half points" % level)
    elif level == "unclear":
        _part(parts, "level", 0, maximum, "level is unclear, so no level points")
    elif level == "experienced":
        _part(parts, "level", 0, maximum, "level is experienced, so no level points")
    else:
        _part(parts, "level", 0, maximum, "level %s is not in the wanted list" % level)

    # --- location ---
    maximum = weights["location"]
    if maximum == 0:
        _part(parts, "location", 0, 0, "location weight is 0 so this part is off")
    else:
        places = _split_places(job.get("location"))
        best_weight = None
        best_place = ""
        for place in places:
            for wanted_place in profile.get("locations") or []:
                name = wanted_place.get("place") if isinstance(wanted_place, dict) else ""
                try:
                    place_weight = float(wanted_place.get("weight", 0))
                except (TypeError, ValueError):
                    place_weight = 0.0
                if name and _norm(name) and _norm(name) in _norm(place):
                    if best_weight is None or place_weight > best_weight:
                        best_weight = place_weight
                        best_place = name
        remote = bool(profile.get("remote_ok")) and _says_remote(job)
        if remote and (best_weight is None or best_weight < 1):
            _part(parts, "location", maximum, maximum, "remote or hybrid is allowed, so full location points")
        elif best_weight is not None:
            _part(
                parts, "location", maximum * best_weight, maximum,
                "best place match is %s with weight %s" % (best_place, best_weight),
            )
        elif not places:
            _part(parts, "location", maximum * 0.4, maximum, "place unknown, so 40% of the location points")
        else:
            _part(parts, "location", 0, maximum, "no listed place matches the profile locations")

    # --- salary ---
    maximum = weights["salary"]
    salary_exclusion = None
    if maximum == 0:
        _part(parts, "salary", 0, 0, "salary weight is 0 so this part is off")
    else:
        parsed = parse_salary(job.get("salary"))
        annual, label = _best_annual(parsed, bool(profile.get("use_estimated_salaries")))
        try:
            minimum = float(profile.get("min_annual_salary") or 0)
        except (TypeError, ValueError):
            minimum = 0.0
        if annual is None:
            policy = profile.get("unknown_salary_policy") or "include"
            if policy not in ("include", "exclude", "neutral"):
                policy = "include"
            if policy == "exclude":
                salary_exclusion = "salary unknown and policy is exclude"
                _part(parts, "salary", 0, maximum, salary_exclusion)
            else:
                # include and neutral both award half. The reason says which policy it was.
                _part(parts, "salary", maximum * 0.5, maximum, "salary unknown; policy %s gives half the salary points" % policy)
        elif minimum <= 0 or annual >= minimum:
            _part(parts, "salary", maximum, maximum, "yearly figure %s meets the minimum of %s (%s)" % (int(annual), int(minimum), label))
        else:
            floor = 0.7 * minimum
            if annual <= floor:
                _part(parts, "salary", 0, maximum, "yearly figure %s is at or below 70%% of the minimum (%s)" % (int(annual), int(floor)))
            else:
                fraction = (annual - floor) / (minimum - floor)
                _part(parts, "salary", maximum * fraction, maximum, "yearly figure %s is between 70%% and the minimum" % int(annual))

    # --- company ---
    maximum = weights["company"]
    if maximum == 0:
        _part(parts, "company", 0, 0, "company weight is 0 so this part is off")
    elif _employer_hit(job.get("company"), profile.get("favourite_employers")):
        _part(parts, "company", maximum, maximum, "company is on the favourite employers list")
    else:
        company_type = classification.get("company_type_guess") or "unknown"
        preferred = profile.get("company_types_preferred") or []
        if company_type in preferred and company_type != "unknown":
            guess = " (this type is a guess)" if classification.get("company_type_is_guess", True) else ""
            _part(parts, "company", maximum * 0.7, maximum, "company type %s is preferred%s" % (company_type, guess))
        else:
            _part(parts, "company", 0, maximum, "company is not a favourite and the type is not preferred")

    # --- freshness ---
    maximum = weights["freshness"]
    if maximum == 0:
        _part(parts, "freshness", 0, 0, "freshness weight is 0 so this part is off")
    else:
        days = _days_since(job.get("posted_date"), today)
        if days is None:
            _part(parts, "freshness", maximum * 0.4, maximum, "posted date unknown, so 40% of the freshness points")
        elif days <= 7:
            _part(parts, "freshness", maximum, maximum, "posted %s days ago, within 7 days" % days)
        elif days <= 30:
            _part(parts, "freshness", maximum * 0.5, maximum, "posted %s days ago, within 30 days, so half points" % days)
        else:
            _part(parts, "freshness", 0, maximum, "posted %s days ago, older than 30 days" % days)

    return parts, salary_exclusion


def _penalty_points(job):
    total = 0
    reasons = []
    for flag in _flags(job):
        if flag in PENALTIES:
            total += PENALTIES[flag]
            reasons.append("%s (-%s)" % (flag, PENALTIES[flag]))
    if total > MAX_PENALTY:
        total = MAX_PENALTY
        reasons.append("penalty capped at %s" % MAX_PENALTY)
    return total, reasons


def score_job(job, classification, profile, today):
    """
    Score one job from 0 to 100. Hard exclusions score 0.
    The same inputs always return the same result. Missing fields do not crash.
    """
    job = job or {}
    classification = classification or {}
    profile = profile or {}
    today = "" if today is None else str(today)

    notes = []
    weights = _weights(profile, notes)
    reasons = _hard_exclusions(job, classification, profile)
    parts, salary_exclusion = _score_parts(job, classification, profile, today, weights)
    if salary_exclusion:
        reasons.append(salary_exclusion)

    penalty, penalty_reasons = _penalty_points(job)
    if penalty_reasons:
        notes.append("penalties: " + ", ".join(penalty_reasons))

    raw = sum(item["points"] for item in parts) - penalty
    if raw < 0:
        raw = 0
    if raw > 100:
        raw = 100
    # int(round()) is deterministic. Exclusions override the number.
    score = int(round(raw))
    excluded = len(reasons) > 0
    if excluded:
        score = 0

    return {
        "score": score,
        "excluded": excluded,
        "exclusion_reasons": reasons,
        "breakdown": parts,
        "notes": notes,
    }


def _points(result, part_name):
    for item in result["breakdown"]:
        if item["part"] == part_name:
            return item["points"]
    return None


def sample_profile():
    """Fake profile in the piece 2.2 shape. Not a real person."""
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
        "deal_breakers": ["night shifts"],
        "weights": {"sector": 35, "level": 25, "location": 15, "salary": 10, "company": 10, "freshness": 5},
    }


def _job(**kwargs):
    base = {
        "merged_id": "m-demo",
        "title": "Public policy intern",
        "company": "Example Think Desk",
        "location": "London, United Kingdom",
        "salary": "£28,000",
        "description": "A public policy internship working on a consultation.",
        "posted_date": "2026-04-08",
        "closing_date": "2026-05-01",
        "apply_url": "https://example.invalid/apply",
        "status": "open",
        "flags": "[]",
    }
    base.update(kwargs)
    return base


def _classification(**kwargs):
    base = {
        "sectors": [{
            "name": "Public policy",
            "points": 6,
            "evidence": ["policy", "consultation"],
            "where": "title",
        }],
        "level": "internship",
        "level_evidence": ["intern"],
        "years_required": None,
        "company_type_guess": "think tank",
        "company_type_evidence": [],
        "company_type_is_guess": True,
        "notes": [],
    }
    base.update(kwargs)
    return base


def run_demo():
    profile = sample_profile()
    today = "2026-04-10"
    samples = [
        ("Policy intern, London", _job(), _classification()),
        ("Banking graduate, favourite employer", _job(
            title="Investment Banking Graduate Scheme",
            company="Example Bank",
            salary="£50,000",
            description="Investment banking graduate scheme in London.",
        ), _classification(
            sectors=[{"name": "Investment banking", "points": 6, "evidence": ["investment banking"], "where": "title"}],
            level="graduate scheme",
            company_type_guess="bank",
        )),
        ("Asset management, Edinburgh", _job(
            title="Asset management junior",
            company="Harbour Asset Management",
            location="Edinburgh, Scotland",
            salary="£27,000",
        ), _classification(
            sectors=[{"name": "Asset management", "points": 6, "evidence": ["asset management"], "where": "title"}],
            level="junior",
            company_type_guess="asset manager",
        )),
        ("Unknown salary", _job(salary="_unknown_"), _classification()),
        ("Low salary", _job(salary="£15,000"), _classification()),
        ("Remote policy role", _job(location="Remote", salary="£30,000"), _classification()),
        ("Old posting", _job(posted_date="2026-01-01"), _classification()),
        ("No apply link flag", _job(flags='["no_apply_link"]'), _classification()),
        ("Blocked employer", _job(company="Blocked Recruiters Ltd"), _classification()),
        ("Closed job", _job(status="closed"), _classification()),
        ("Outside the UK", _job(location="New York, NY, United States"), _classification()),
        ("Experienced role", _job(title="Senior Policy Manager"), _classification(level="experienced", years_required=5)),
    ]
    print("PIECE 2.4 demo - score one job")
    print("Today is fixed at %s so the demo does not change by the clock." % today)
    print("")
    for name, job, classification in samples:
        result = score_job(job, classification, profile, today)
        print("%s -> score %s | excluded %s" % (name, result["score"], result["excluded"]))
        if result["exclusion_reasons"]:
            print("   excluded because: " + "; ".join(result["exclusion_reasons"]))
        for part in result["breakdown"]:
            print("   - %s: %s / %s | %s" % (part["part"], part["points"], part["max"], part["reason"]))
        if result["notes"]:
            print("   notes: " + "; ".join(result["notes"]))
        print("")
    print("Assumptions:")
    print("- A source-estimated or unreliable salary is treated as unknown unless use_estimated_salaries is on.")
    print("- The top of a salary range is compared with the minimum.")
    print("- include and neutral both give half the salary points when the figure is unknown.")
    print("- An empty levels_wanted list does not exclude experienced jobs.")
    print("- A guessed company type is never a hard exclusion.")
    print("- York counts as the UK. New York does not.")
    print("- Remote or hybrid, if allowed, gets full location points.")


def run_selftest():
    import sys
    today = "2026-04-10"
    try:
        profile = sample_profile()
        good = score_job(_job(company="Example Bank"), _classification(company_type_guess="bank"), profile, today)
        assert good["excluded"] is False, "a fitting job is not excluded"
        assert good["score"] == 100, "favourite, fresh, matching job scores 100, got %s" % good["score"]
        assert _points(good, "sector") == 35, "sector full points"
        assert _points(good, "level") == 25, "level full points"
        assert _points(good, "location") == 15, "London full location points"
        assert _points(good, "salary") == 10, "salary meets minimum"
        assert _points(good, "company") == 10, "favourite employer full company points"
        assert _points(good, "freshness") == 5, "posted within 7 days"

        again = score_job(_job(company="Example Bank"), _classification(company_type_guess="bank"), profile, today)
        assert again == good, "same input always gives the same score"

        blocked = score_job(_job(company="Blocked Recruiters Ltd"), _classification(), profile, today)
        assert blocked["excluded"] and blocked["score"] == 0, "blocked employer"
        assert "blocked employer" in blocked["exclusion_reasons"], "blocked reason"

        avoid = score_job(_job(title="Unpaid policy intern"), _classification(), profile, today)
        assert avoid["excluded"] and any(item.startswith("avoid keyword:") for item in avoid["exclusion_reasons"]), "avoid keyword"

        deal = score_job(_job(description="This role requires night shifts."), _classification(), profile, today)
        assert deal["excluded"] and any(item.startswith("deal breaker:") for item in deal["exclusion_reasons"]), "deal breaker"

        closed = score_job(_job(status="closed"), _classification(), profile, today)
        assert closed["excluded"] and "job is closed" in closed["exclusion_reasons"], "closed job"

        years = score_job(_job(), _classification(years_required=3), profile, today)
        assert years["excluded"] and any("years required" in item for item in years["exclusion_reasons"]), "years required"

        experienced = score_job(_job(), _classification(level="experienced"), profile, today)
        assert experienced["excluded"] and any("experienced" in item for item in experienced["exclusion_reasons"]), "experienced excluded"
        empty_levels = sample_profile()
        empty_levels["levels_wanted"] = []
        not_blocked = score_job(_job(), _classification(level="experienced"), empty_levels, today)
        assert not_blocked["excluded"] is False, "empty level list does not exclude experienced"

        outside = score_job(_job(location="New York, NY, United States"), _classification(), profile, today)
        assert outside["excluded"] and "location appears to be outside the UK" in outside["exclusion_reasons"], "outside UK"
        mixed = score_job(_job(location="London, United Kingdom; New York, NY, United States"), _classification(), profile, today)
        assert mixed["excluded"] is False, "a UK place among other places is not excluded"
        unsure = score_job(_job(location="_unknown_"), _classification(), profile, today)
        assert "location appears to be outside the UK" not in unsure["exclusion_reasons"], "unknown place is not excluded"
        assert _points(unsure, "location") == 6, "unknown place gets 40% of 15"

        known_agency = score_job(
            _job(company="Hire Resourcing Ltd"),
            _classification(company_type_guess="recruitment agency", company_type_is_guess=False),
            profile,
            today,
        )
        assert known_agency["excluded"] and "company type is in the avoid list" in known_agency["exclusion_reasons"], "known avoid type"
        guessed_agency = score_job(
            _job(company="Hire Resourcing Ltd"),
            _classification(company_type_guess="recruitment agency", company_type_is_guess=True),
            profile,
            today,
        )
        assert "company type is in the avoid list" not in guessed_agency["exclusion_reasons"], "a guess is not excluded"

        no_sector = score_job(_job(), _classification(sectors=[]), profile, today)
        assert _points(no_sector, "sector") == 0, "no sector match is 0"

        half_sector = score_job(
            _job(),
            _classification(sectors=[{"name": "Public policy", "points": 3, "evidence": ["policy"], "where": "title"}]),
            profile,
            today,
        )
        assert _points(half_sector, "sector") == 17.5, "sector points scale by classification points"

        analyst = score_job(_job(), _classification(level="analyst"), profile, today)
        assert _points(analyst, "level") == 12.5, "analyst not in the list gets half"
        unclear = score_job(_job(), _classification(level="unclear"), profile, today)
        assert _points(unclear, "level") == 0, "unclear level gets 0"

        edinburgh = score_job(_job(location="Edinburgh, Scotland"), _classification(), profile, today)
        assert _points(edinburgh, "location") == 9, "Edinburgh weight 0.6 of 15"
        remote = score_job(_job(location="Remote"), _classification(), profile, today)
        assert _points(remote, "location") == 15, "remote allowed gets full location points"

        low = score_job(_job(salary="£17,500"), _classification(), profile, today)
        assert _points(low, "salary") == 0, "70% of minimum gets 0 salary points"
        mid = score_job(_job(salary="£21,250"), _classification(), profile, today)
        assert _points(mid, "salary") == 5, "midway between 70% and the minimum gets half"
        meets = score_job(_job(salary="£25,000"), _classification(), profile, today)
        assert _points(meets, "salary") == 10, "exactly the minimum gets full salary points"

        unknown = score_job(_job(salary="_unknown_"), _classification(), profile, today)
        assert _points(unknown, "salary") == 5, "include policy gives half"
        exclude_profile = sample_profile()
        exclude_profile["unknown_salary_policy"] = "exclude"
        excluded_pay = score_job(_job(salary="Competitive"), _classification(), exclude_profile, today)
        assert excluded_pay["excluded"] and "salary unknown and policy is exclude" in excluded_pay["exclusion_reasons"], "exclude policy"
        neutral = sample_profile()
        neutral["unknown_salary_policy"] = "neutral"
        neutral_result = score_job(_job(salary=""), _classification(), neutral, today)
        assert _points(neutral_result, "salary") == 5, "neutral policy gives half"
        assert neutral_result["excluded"] is False, "neutral does not exclude"

        day_rate = score_job(_job(salary="£180.00 - £220.00 per day"), _classification(), profile, today)
        assert _points(day_rate, "salary") == 5, "day rate is unknown when estimates are off"
        use_est = sample_profile()
        use_est["use_estimated_salaries"] = True
        day_used = score_job(_job(salary="£180.00 - £220.00 per day"), _classification(), use_est, today)
        assert _points(day_used, "salary") == 10, "day-rate estimate can meet the minimum when allowed"

        preferred = score_job(_job(company="Harbour Asset Management"), _classification(company_type_guess="asset manager"), profile, today)
        assert _points(preferred, "company") == 7, "preferred type gets 70%"
        other = score_job(_job(company="Random Widgets"), _classification(company_type_guess="unknown"), profile, today)
        assert _points(other, "company") == 0, "unknown company type gets 0"

        month_old = score_job(_job(posted_date="2026-03-20"), _classification(), profile, today)
        assert _points(month_old, "freshness") == 2.5, "within 30 days gets half freshness"
        old = score_job(_job(posted_date="2026-01-01"), _classification(), profile, today)
        assert _points(old, "freshness") == 0, "older than 30 days gets 0"
        no_date = score_job(_job(posted_date=""), _classification(), profile, today)
        assert _points(no_date, "freshness") == 2, "unknown posted date gets 40%"

        flagged = score_job(
            _job(company="Example Bank", flags='["no_apply_link"]'),
            _classification(company_type_guess="bank"),
            profile,
            today,
        )
        assert flagged["score"] == 95, "no_apply_link subtracts 5 from a 100-point job, got %s" % flagged["score"]

        off = sample_profile()
        off["weights"] = {"sector": 0, "level": 25, "location": 15, "salary": 10, "company": 10, "freshness": 5}
        # Sum is 65, so weights are normalised. Sector stays 0 because 0 scaled is 0.
        off_result = score_job(_job(company="Example Bank"), _classification(company_type_guess="bank"), off, today)
        assert _points(off_result, "sector") == 0, "weight 0 turns sector off"
        assert any("off" in item["reason"] for item in off_result["breakdown"] if item["part"] == "sector"), "off reason"
        assert any("normalised" in item for item in off_result["notes"]), "normalised weights are reported"

        messy = sample_profile()
        messy["weights"] = {"sector": 10, "level": 10, "location": 10, "salary": 10, "company": 10, "freshness": 10}
        messy_result = score_job(_job(company="Example Bank"), _classification(company_type_guess="bank"), messy, today)
        assert any("normalised" in item for item in messy_result["notes"]), "weights that sum to 60 are normalised"
        assert messy_result["score"] == 100, "after normalisation a perfect job is still 100, got %s" % messy_result["score"]

        missing = score_job({}, {}, {}, "")
        assert missing["score"] == 0 or missing["score"] >= 0, "missing fields do not crash"
        assert "breakdown" in missing and len(missing["breakdown"]) == 6, "every part is present"

        must = sample_profile()
        must["must_have_keywords"] = ["consultation"]
        must_result = score_job(_job(), _classification(), must, today)
        assert _points(must_result, "sector") == 35, "must-have bonus stays inside the cap"
        assert "consultation" in _points_reason(must_result, "sector"), "must-have reason"
    except AssertionError as error:
        print("SELFTEST FAILED: " + str(error))
        sys.exit(1)
    print("SELFTEST PASSED")


def _points_reason(result, part_name):
    for item in result["breakdown"]:
        if item["part"] == part_name:
            return item["reason"]
    return ""


def main():
    import sys
    if "--selftest" in sys.argv:
        run_selftest()
    elif "--demo" in sys.argv:
        run_demo()
    else:
        print("PIECE 2.4 score one job. This file is one stand-alone piece, not an app.")
        print("Demo:      python score_job.py --demo")
        print("Self-test: python score_job.py --selftest")


if __name__ == "__main__":
    main()
