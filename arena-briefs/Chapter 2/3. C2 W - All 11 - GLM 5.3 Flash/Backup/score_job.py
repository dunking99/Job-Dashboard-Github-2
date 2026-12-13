"""
=====================================================================
PIECE 2.4  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: A relevance score 0-100 against my criteria, with reasons
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python score_job.py --demo     |     python score_job.py --selftest
Depends on: nothing. (It uses plain dicts shaped like the outputs of pieces
            2.1, 2.2 and 2.3. It does NOT import them, because pieces must
            not import each other. The small salary reader below is a COPY
            of piece 2.1 and is to be de-duplicated when you connect pieces.)
=====================================================================
"""

import json
import re
import sys
from datetime import date, datetime

UNKNOWN = "_unknown_"

# Penalties for a job's flags (from the merged list). Capped at FLAG_CAP in total.
FLAG_PENALTIES = {"no_apply_link": 6.0, "pay_to_apply": 10.0, "vague_description": 5.0}
FLAG_CAP = 15.0

# Default maximum points per part. The profile's weights override these.
DEFAULT_WEIGHTS = {"sector": 35, "level": 25, "location": 15, "salary": 10,
                   "company": 10, "freshness": 5}

# Words that say a place is in the UK.
UK_PLACE_WORDS = [
    "united kingdom", "uk", "england", "scotland", "wales", "northern ireland",
    "london", "edinburgh", "glasgow", "manchester", "birmingham", "leeds", "bristol",
    "cardiff", "belfast", "cambridge", "oxford", "newcastle", "sheffield", "nottingham",
    "reading", "leicester", "southampton", "york", "aberdeen", "dundee", "swansea",
]
# Words that say a place is somewhere else.
NON_UK_WORDS = ["united states", "usa", "canada", "france", "germany", "ireland",
                "netherlands", "spain", "italy", "switzerland", "singapore", "india",
                "australia", "japan", "poland", "sweden", "new york", "hong kong",
                "dublin", "paris", "berlin", "amsterdam", "madrid", "milan", "zurich"]

REMOTE_WORDS = ["remote", "hybrid", "work from home", "wfh"]


# =====================================================================
# COPY of piece 2.1 (a reduced salary reader). Do not share code, so it
# is repeated here. De-duplicate when the pieces are connected.
# =====================================================================
PERIOD_PATTERNS = [
    ("year",  [r"per\s+annum", r"p\.\s?a\.", r"\bp/a\b", r"per\s+year", r"\ba\s+year\b", r"\bannual\b"]),
    ("month", [r"per\s+month", r"\bpcm\b", r"\ba\s+month\b"]),
    ("week",  [r"per\s+week", r"\bp\.?w\.?\b", r"\ba\s+week\b"]),
    ("day",   [r"per\s+day", r"\bp\.?d\.?\b", r"\ba\s+day\b"]),
    ("hour",  [r"per\s+hour", r"per\s+hr\b", r"\bp\.?h\.?\b", r"\ban\s+hour\b"]),
]
NUMBER_RE = re.compile(r"([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*(k\b)?", re.IGNORECASE)
FACTORS = {"month": 12, "week": 52, "day": 260, "hour": 1950}


def read_salary(text):
    """COPY of piece 2.1, reduced. Returns the same keys, all always present."""
    out = {"min": None, "max": None, "currency": "", "period": "unknown",
           "annual_min": None, "annual_max": None,
           "estimate_annual_min": None, "estimate_annual_max": None,
           "trust": "unknown", "notes": []}
    if not text or str(text).strip() in ("", UNKNOWN):
        out["notes"].append("no salary text")
        return out
    low = str(text).strip().lower()
    if re.search(r"[\u20ac$]", low):
        out["notes"].append("not GBP")
        return out
    if "(period not stated" in low:
        out["trust"] = "unreliable"
        out["notes"].append("period not stated; not an annual figure")
        return out
    if "(estimated)" in low:
        out["trust"] = "estimated_by_source"
        low = low.replace("(estimated)", " ")
    if "(unreliable)" in low:
        out["trust"] = "unreliable"
        low = low.replace("(unreliable)", " ")
    if not re.search(r"[0-9]", low):
        out["notes"].append("no number in the salary text")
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
        v = vals[0]
        out["min"] = v
        if "bonus" in low:
            out["notes"].append("bonus mentioned")
        else:
            out["max"] = v
            if period == "unknown":
                if v >= 10000:
                    period = "year"
                    out["notes"].append("no period stated; treated as a year")
                else:
                    out["notes"].append("number too small to be an annual salary")
    else:
        out["min"], out["max"] = vals[0], vals[1]
        if out["min"] > out["max"]:
            out["min"], out["max"] = out["max"], out["min"]
            out["notes"].append("min and max swapped")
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


# =====================================================================
# Helpers
# =====================================================================
def _split_places(location):
    """A location string can hold several places. Never assume only one."""
    if not location or location == UNKNOWN:
        return []
    places = []
    for chunk in re.split(r";|\||/", str(location)):
        chunk = chunk.strip()
        if chunk:
            places.append(chunk)
    return places or ([str(location).strip()] if str(location).strip() else [])


def _norm_place(text):
    t = str(text).lower()
    for noise in ("united kingdom", "greater london", "city of"):
        t = t.replace(noise, " ")
    t = re.sub(r"[^a-z ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _place_matches(place, wanted_place):
    a, b = _norm_place(place), _norm_place(wanted_place)
    if not a or not b:
        return False
    return b in a or a in b


def _is_outside_uk(places):
    """Return 'uk', 'outside' or 'unsure' from the list of place names."""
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
        return "unsure"      # one place we cannot judge: do not exclude
    return "uk" if saw_uk else "unsure"


def _contains_any(hay, words):
    low = (hay or "").lower()
    return [w for w in words if w and w.lower() in low]


def _days_ago(iso_date, today):
    if not iso_date or iso_date == UNKNOWN:
        return None
    try:
        d = datetime.strptime(str(iso_date)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None
    return (today - d).days


def _parse_flags(flags):
    if not flags or flags == UNKNOWN:
        return []
    try:
        value = json.loads(flags)
        return value if isinstance(value, list) else []
    except (ValueError, TypeError):
        return []


# =====================================================================
# The scorer
# =====================================================================
def score_job(job, classification, profile, today=None):
    """Score one job 0-100 and explain it.

    job:           a dict with the jobs_merged fields (title, company, location,
                   salary, description, posted_date, status, flags, apply_url...)
    classification:the dict returned by piece 2.3 (sectors, level, years_required,
                   company_type_guess, company_type_is_guess, notes)
    profile:       the dict saved by piece 2.2
    today:         a datetime.date, used for freshness. Defaults to today.
    """
    today = today or date.today()
    notes = []
    exclusion_reasons = []

    def s(key, default=UNKNOWN):
        value = job.get(key, default)
        return UNKNOWN if value is None else value

    title = s("title")
    description = s("description")
    company = s("company")
    location = s("location")
    status = s("status", "")
    text_blob = "%s %s" % (title, description)
    places = _split_places(location)
    level = (classification or {}).get("level", {})
    level_name = level.get("level", "unclear")
    ctype = (classification or {}).get("company_type_guess", "unknown")
    ctype_guess = bool((classification or {}).get("company_type_is_guess", True))
    years_required = (classification or {}).get("years_required")

    # ---------------- hard exclusions ----------------
    blocked = [b.lower() for b in profile.get("blocked_employers", [])]
    if company.lower() in blocked:
        exclusion_reasons.append("The employer '%s' is on your blocked list." % company)

    avoid = profile.get("avoid_keywords", []) + profile.get("deal_breakers", [])
    hits = _contains_any(text_blob, avoid)
    if hits:
        exclusion_reasons.append("Contains words you want to avoid: %s." % ", ".join(hits))

    if status == "closed":
        exclusion_reasons.append("The job is marked closed.")

    max_years = profile.get("max_years_experience_required", 0)
    if years_required is not None and years_required > max_years:
        exclusion_reasons.append("Asks for %d years of experience; you allow %d."
                                 % (years_required, max_years))

    wanted_levels = profile.get("levels_wanted", [])
    if level_name == "experienced" and wanted_levels and "experienced" not in wanted_levels:
        exclusion_reasons.append("The job looks experienced and you only asked for entry levels.")

    uk_state = _is_outside_uk(places)
    if uk_state == "outside":
        exclusion_reasons.append("Every place in the advert is outside the UK.")
    elif uk_state == "unsure" and places:
        notes.append("could not tell whether '%s' is in the UK, so it was not excluded"
                     % location)

    avoid_types = profile.get("company_types_avoid", [])
    if ctype in avoid_types and not ctype_guess:
        exclusion_reasons.append("Company type '%s' is on your avoid list." % ctype)

    if exclusion_reasons:
        return {"score": 0, "excluded": True, "exclusion_reasons": exclusion_reasons,
                "breakdown": [], "notes": notes}

    # ---------------- weights (normalised if they do not add to 100) ----
    weights = dict(DEFAULT_WEIGHTS)
    given = profile.get("weights", {})
    for part in weights:
        if part in given:
            weights[part] = float(given[part])
    total_weight = sum(weights.values())
    normalised = False
    if total_weight != 100 and total_weight > 0:
        factor = 100.0 / total_weight
        weights = {k: v * factor for k, v in weights.items()}
        normalised = True
        notes.append("Your weights add up to %s, not 100, so the parts were scaled to fit."
                     % total_weight)

    breakdown = []
    total = 0.0

    def add_part(part, earned, max_points, reason):
        nonlocal total
        earned = max(0.0, min(float(earned), float(max_points)))
        total += earned
        breakdown.append({"part": part, "points": round(earned, 1),
                          "max": round(float(max_points), 1), "reason": reason})

    # ---------------- sector ----------------
    max_sector = weights["sector"]
    if max_sector > 0:
        sectors = (classification or {}).get("sectors", []) or []
        targets = profile.get("target_sectors", [])
        best = None
        for sec in sectors:
            if sec.get("name") in targets:
                if best is None or sec.get("points", 0) > best.get("points", 0):
                    best = sec
        if best:
            points_cap = min(best.get("points", 0), 9.0) / 9.0
            earned = max_sector * points_cap
            reason = ("Matches %s (%s) via %s words: %s."
                      % (best["name"], best["points"], best["where"],
                         ", ".join(best.get("evidence", [])) or "no evidence"))
        else:
            earned = 0.0
            if sectors:
                reason = ("Top sector is %s, which is not one of your target sectors."
                          % sectors[0]["name"])
            else:
                reason = "No sector could be worked out for this job."
        extra = 0.0
        must = _contains_any(text_blob, profile.get("must_have_keywords", []))
        if must:
            extra = max_sector * 0.2
            reason += " Must-have words found: %s (small bonus)." % ", ".join(must)
        add_part("sector", min(earned + extra, max_sector), max_sector, reason)

    # ---------------- level ----------------
    max_level = weights["level"]
    if max_level > 0:
        if level_name in profile.get("levels_wanted", []):
            add_part("level", max_level, max_level,
                     "Level '%s' is on your wanted list." % level_name)
        elif level_name in ("analyst", "entry level"):
            add_part("level", max_level * 0.5, max_level,
                     "Level '%s' is not on your wanted list but is close to it, so half marks."
                     % level_name)
        elif level_name == "unclear":
            add_part("level", 0.0, max_level, "The level could not be worked out.")
        else:
            add_part("level", 0.0, max_level, "Level '%s' is not a level you asked for."
                     % level_name)

    # ---------------- location ----------------
    max_loc = weights["location"]
    if max_loc > 0:
        wanted = profile.get("locations", [])
        low_loc = location.lower()
        says_remote = any(w in low_loc for w in REMOTE_WORDS) or any(
            w in description.lower() for w in REMOTE_WORDS)
        if not places:
            add_part("location", max_loc * 0.4, max_loc, "Place unknown, so 40% of the points.")
            notes.append("place unknown")
        elif says_remote and profile.get("remote_ok", False):
            add_part("location", max_loc, max_loc,
                     "The job says remote or hybrid and you are happy with remote work.")
        else:
            best_w = None
            matched_place = None
            for place in places:
                for want in wanted:
                    if _place_matches(place, want.get("place", "")):
                        if best_w is None or want.get("weight", 0) > best_w:
                            best_w = want.get("weight", 0)
                            matched_place = place
            if best_w is None:
                add_part("location", 0.0, max_loc,
                         "None of the places (%s) are in your list of places." % location)
            else:
                add_part("location", max_loc * float(best_w), max_loc,
                         "Matched '%s' with weight %s." % (matched_place, best_w))

    # ---------------- salary ----------------
    max_sal = weights["salary"]
    if max_sal > 0:
        sal = read_salary(s("salary"))
        use_est = bool(profile.get("use_estimated_salaries", False))
        annual_low = sal["annual_min"] if sal["annual_min"] is not None else (
            sal["estimate_annual_min"] if use_est else None)
        annual_high = sal["annual_max"] if sal["annual_max"] is not None else (
            sal["estimate_annual_max"] if use_est else None)
        floor = float(profile.get("min_annual_salary", 0) or 0)
        if annual_low is None and annual_high is None:
            policy = profile.get("unknown_salary_policy", "include")
            if policy == "exclude":
                return {"score": 0, "excluded": True,
                        "exclusion_reasons": ["The salary is unknown and you chose to exclude "
                                              "jobs with unknown salaries."],
                        "breakdown": [], "notes": notes}
            add_part("salary", max_sal * 0.5, max_sal,
                     "Salary unknown; your policy is '%s', so half the points." % policy)
        else:
            reference = annual_low if annual_low is not None else annual_high
            if floor <= 0:
                add_part("salary", max_sal, max_sal,
                         "No minimum salary set, so full marks (salary %s)." % s("salary"))
            elif reference >= floor:
                add_part("salary", max_sal, max_sal,
                         "About %s a year, which meets your minimum of %s." % (reference, floor))
            elif reference >= floor * 0.7:
                share = (reference - floor * 0.7) / (floor * 0.3)
                add_part("salary", max_sal * share, max_sal,
                         "About %s a year, below your minimum of %s, so the points fall away."
                         % (reference, floor))
            else:
                add_part("salary", 0.0, max_sal,
                         "About %s a year, well below your minimum of %s." % (reference, floor))
            if sal["annual_min"] is None and use_est:
                notes.append("score used an estimated salary, not a stated one")

    # ---------------- company ----------------
    max_com = weights["company"]
    if max_com > 0:
        if company.lower() in [f.lower() for f in profile.get("favourite_employers", [])]:
            add_part("company", max_com, max_com, "'%s' is a favourite employer." % company)
        elif ctype in profile.get("company_types_preferred", []):
            add_part("company", max_com * 0.7, max_com,
                     "Company type '%s' is one you prefer (70%% of the points)." % ctype)
        else:
            add_part("company", 0.0, max_com,
                     "Not a favourite employer and type '%s' is not preferred." % ctype)

    # ---------------- freshness ----------------
    max_fresh = weights["freshness"]
    if max_fresh > 0:
        age = _days_ago(s("posted_date"), today)
        if age is None:
            add_part("freshness", max_fresh * 0.4, max_fresh, "Posted date unknown, so 40%.")
        elif age <= 7:
            add_part("freshness", max_fresh, max_fresh, "Posted %d day(s) ago." % age)
        elif age <= 30:
            add_part("freshness", max_fresh * 0.5, max_fresh, "Posted %d days ago." % age)
        else:
            add_part("freshness", 0.0, max_fresh, "Posted %d days ago, so no freshness points." % age)

    # ---------------- penalties ----------------
    flags = _parse_flags(s("flags", "[]"))
    penalty = sum(FLAG_PENALTIES.get(f, 0.0) for f in flags)
    if penalty:
        penalty = min(penalty, FLAG_CAP)
        total -= penalty
        breakdown.append({"part": "flags penalty", "points": -round(penalty, 1),
                          "max": -FLAG_CAP,
                          "reason": "Flags on this job: %s." % ", ".join(flags)})

    score = int(round(max(0.0, min(100.0, total))))
    return {"score": score, "excluded": False, "exclusion_reasons": [],
            "breakdown": breakdown, "notes": notes}


# ---------------------------------------------------------------------
# Demo data (fake)
# ---------------------------------------------------------------------
def sample_profile():
    return {
        "version": 1, "graduation_year": 2027,
        "target_sectors": ["Public policy", "Investment banking"],
        "must_have_keywords": ["graduate"],
        "avoid_keywords": ["unpaid"], "deal_breakers": ["commission only"],
        "levels_wanted": ["graduate scheme", "internship"],
        "max_years_experience_required": 1,
        "locations": [{"place": "London", "weight": 1.0}, {"place": "Edinburgh", "weight": 0.6}],
        "remote_ok": True, "min_annual_salary": 25000,
        "unknown_salary_policy": "include", "use_estimated_salaries": False,
        "company_types_preferred": ["bank", "regulator"],
        "company_types_avoid": ["recruitment agency"],
        "favourite_employers": ["Example Bank plc"], "blocked_employers": ["Blocked Ltd"],
        "weights": {"sector": 35, "level": 25, "location": 15, "salary": 10,
                    "company": 10, "freshness": 5},
    }


def sample_classification(sectors, level, years=None, ctype="unknown", guess=True):
    return {"sectors": sectors, "level": {"level": level, "evidence": [level], "where": "title"},
            "years_required": years, "company_type_guess": ctype,
            "company_type_is_guess": guess, "notes": []}


DEMO = [
    ("Good policy job", "Public policy (9) via title: policy", "London", "\u00a328,000 - \u00a330,000",
     "open", "2026-01-02", "[]", sample_classification(
         [{"name": "Public policy", "points": 9.0, "evidence": ["policy"], "where": "title"}],
         "graduate scheme", None, "government department", False), "public"),
    ("Blocked employer", "whatever", "London", "\u00a330,000", "open", "2026-01-02", "[]",
     sample_classification([], "graduate scheme", None, "bank", False), "blocked"),
    ("Unpaid internship", "internship", "London", "_unknown_", "open", "2026-01-02", "[]",
     sample_classification([], "internship", None, "charity / NGO", False), "avoid"),
    ("Closed job", "policy", "London", "\u00a330,000", "closed", "2025-12-01", "[]",
     sample_classification([], "graduate scheme", None, "bank", False), "closed"),
    ("Too many years", "policy", "London", "\u00a330,000", "open", "2026-01-02", "[]",
     sample_classification([], "experienced", 5, "bank", False), "years"),
    ("New York only", "policy", "New York, NY, United States", "\u00a330,000", "open",
     "2026-01-02", "[]", sample_classification([], "graduate scheme", None, "bank", False), "outside"),
    ("Recruitment agency job", "analyst", "London", "\u00a330,000", "open", "2026-01-02", "[]",
     sample_classification([], "analyst", None, "recruitment agency", False), "agency"),
    ("Unknown salary, include", "policy", "London", "_unknown_", "open", "2026-01-02", "[]",
     sample_classification(
         [{"name": "Public policy", "points": 9.0, "evidence": ["policy"], "where": "title"}],
         "graduate scheme", None, "bank", False), "unknown_salary"),
    ("Low salary", "policy", "London", "\u00a315,000", "open", "2026-01-02", "[]",
     sample_classification(
         [{"name": "Public policy", "points": 9.0, "evidence": ["policy"], "where": "title"}],
         "graduate scheme", None, "bank", False), "low_salary"),
    ("Remote job", "policy", "Remote", "\u00a330,000", "open", "2026-01-02", "[]",
     sample_classification(
         [{"name": "Public policy", "points": 9.0, "evidence": ["policy"], "where": "title"}],
         "graduate scheme", None, "bank", False), "remote"),
    ("Old job, flagged", "policy", "London", "\u00a330,000", "open", "2025-06-01",
     '["no_apply_link","vague_description"]', sample_classification(
         [{"name": "Public policy", "points": 9.0, "evidence": ["policy"], "where": "title"}],
         "graduate scheme", None, "bank", False), "penalty"),
    ("Edinburgh analyst", "analyst", "Edinburgh, United Kingdom", "\u00a340,000", "open",
     "2026-01-05", "[]", sample_classification([], "analyst", None, "bank", False), "edinburgh"),
]


def run_demo():
    today = date(2026, 1, 9)
    profile = sample_profile()
    print("PIECE 2.4 demo - scoring 12 fake jobs against the sample profile (today = %s)" % today)
    print("=" * 100)
    for label, title, loc, sal, status, posted, flags, cls, _tag in DEMO:
        job = {"merged_id": label, "title": title, "company": "Example Bank plc",
               "location": loc, "salary": sal, "description": "Some advert text.",
               "posted_date": posted, "closing_date": "", "apply_url": "https://example.invalid/apply",
               "status": status, "flags": flags, "source_count": 2}
        result = score_job(job, cls, profile, today)
        print("%-24s score=%s excluded=%s" % (label, result["score"], result["excluded"]))
        for reason in result["exclusion_reasons"]:
            print("    EXCLUDED: %s" % reason)
        for b in result["breakdown"]:
            print("    %-15s %6.1f / %-5s %s" % (b["part"], b["points"], b["max"], b["reason"]))
        for n in result["notes"]:
            print("    note: %s" % n)
        print("-" * 100)


def run_selftest():
    checks = []

    def ck(name, condition):
        checks.append((name, bool(condition)))

    today = date(2026, 1, 9)
    profile = sample_profile()

    def job_for(label, title, loc, sal, status="open", posted="2026-01-02", flags="[]", desc="Some advert text."):
        return {"merged_id": label, "title": title, "company": "Someone", "location": loc,
                "salary": sal, "description": desc, "posted_date": posted, "closing_date": "",
                "apply_url": "https://example.invalid/a", "status": status, "flags": flags,
                "source_count": 1}

    good_cls = sample_classification(
        [{"name": "Public policy", "points": 9.0, "evidence": ["policy"], "where": "title"}],
        "graduate scheme", None, "bank", False)

    base = score_job(job_for("a", "Policy Graduate", "London", "\u00a330,000"), good_cls, profile, today)
    ck("a good job is not excluded", not base["excluded"])
    ck("a good job scores over 70", base["score"] > 70)
    ck("score stays within 0-100", 0 <= base["score"] <= 100)
    ck("every part gives a reason", all(b["reason"] for b in base["breakdown"]))

    r = score_job(job_for("b", "x", "London", "\u00a330,000"), good_cls,
                  {**profile, "blocked_employers": ["someone"]}, today)
    ck("blocked employer excludes", r["excluded"] and "blocked" in r["exclusion_reasons"][0].lower())

    r = score_job(job_for("c", "Unpaid intern", "London", "\u00a330,000"), good_cls, profile, today)
    ck("avoid keyword excludes", r["excluded"] and "unpaid" in r["exclusion_reasons"][0])
    r = score_job(job_for("d", "Sales", "London", "\u00a330,000",
                          desc="commission only role"), good_cls, profile, today)
    ck("deal breaker excludes", r["excluded"] and "commission only" in r["exclusion_reasons"][0])

    r = score_job(job_for("e", "x", "London", "\u00a330,000", status="closed"), good_cls, profile, today)
    ck("closed excludes", r["excluded"] and "closed" in r["exclusion_reasons"][0].lower())

    r = score_job(job_for("f", "x", "London", "\u00a330,000"),
                  sample_classification([], "experienced", 5, "bank", False), profile, today)
    ck("too many years excludes", r["excluded"] and "years" in r["exclusion_reasons"][0])

    r = score_job(job_for("g", "x", "London", "\u00a330,000"),
                  sample_classification([], "experienced", None, "bank", False), profile, today)
    ck("experienced level excludes", r["excluded"])

    r = score_job(job_for("h", "x", "New York, NY, United States", "\u00a330,000"),
                  good_cls, profile, today)
    ck("outside UK excludes", r["excluded"] and "outside the UK" in r["exclusion_reasons"][0])
    r = score_job(job_for("i", "x", "Somewhere Odd", "\u00a330,000"), good_cls, profile, today)
    ck("unsure place does NOT exclude", not r["excluded"])
    ck("unsure place is noted", any("could not tell" in n for n in r["notes"]))

    r = score_job(job_for("j", "x", "London", "\u00a330,000"),
                  sample_classification([], "graduate scheme", None, "recruitment agency", False),
                  profile, today)
    ck("avoided company type excludes", r["excluded"] and "recruitment agency" in r["exclusion_reasons"][0])
    r = score_job(job_for("k", "x", "London", "\u00a330,000"),
                  sample_classification([], "graduate scheme", None, "recruitment agency", True),
                  profile, today)
    ck("guessed company type does NOT exclude", not r["excluded"])

    for policy, expect_excluded in (("include", False), ("exclude", True), ("neutral", False)):
        p = {**profile, "unknown_salary_policy": policy}
        r = score_job(job_for("l" + policy, "x", "London", "_unknown_"), good_cls, p, today)
        ck("unknown salary policy '%s'" % policy, r["excluded"] == expect_excluded)

    r = score_job(job_for("m", "x", "London", "\u00a340,000"), good_cls, profile, today)
    sal = [b for b in r["breakdown"] if b["part"] == "salary"][0]
    ck("salary at or above the minimum is full", sal["points"] == 10.0)
    r = score_job(job_for("n", "x", "London", "\u00a315,000"), good_cls, profile, today)
    sal = [b for b in r["breakdown"] if b["part"] == "salary"][0]
    ck("salary below 70% of the minimum is zero", sal["points"] == 0.0)

    r = score_job(job_for("o", "x", "London", "\u00a330,000", posted="2026-01-08"),
                  good_cls, profile, today)
    fr = [b for b in r["breakdown"] if b["part"] == "freshness"][0]
    ck("fresh job is full freshness", fr["points"] == 5.0)
    r = score_job(job_for("p", "x", "London", "\u00a330,000", posted="2025-12-15"),
                  good_cls, profile, today)
    fr = [b for b in r["breakdown"] if b["part"] == "freshness"][0]
    ck("one month old is half freshness", fr["points"] == 2.5)
    r = score_job(job_for("q", "x", "London", "\u00a330,000", posted=""), good_cls, profile, today)
    fr = [b for b in r["breakdown"] if b["part"] == "freshness"][0]
    ck("unknown posted date is 40%", fr["points"] == 2.0)

    r = score_job(job_for("r", "x", "London", "\u00a330,000", flags='["no_apply_link","vague_description"]'),
                  good_cls, profile, today)
    ck("flag penalty is applied and capped", any(b["part"] == "flags penalty" and b["points"] == -11.0
                                                 for b in r["breakdown"]))

    p = {**profile, "weights": {**profile["weights"], "sector": 0, "level": 50}}
    r = score_job(job_for("s", "x", "London", "\u00a330,000"), good_cls, p, today)
    ck("a weight of 0 switches a part off",
       not any(b["part"] == "sector" for b in r["breakdown"]))
    ck("weights that do not add to 100 are normalised",
       any("scaled to fit" in n for n in r["notes"]))

    again = score_job(job_for("t", "x", "London", "\u00a330,000"), good_cls, profile, today)
    ck("same input gives the same score", again["score"] == base["score"])

    r = score_job({}, None, {}, today)
    ck("empty inputs do not crash and are not excluded",
       r["excluded"] is False and 0 <= r["score"] <= 100 and isinstance(r["breakdown"], list))

    failed = [n for n, ok in checks if not ok]
    for n, ok in checks:
        print(("PASS  " if ok else "FAIL  ") + n)
    print("Checks: %d, failed: %d" % (len(checks), len(failed)))
    if failed:
        print("SELFTEST FAILED: " + ", ".join(failed))
        sys.exit(1)
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        run_selftest()
    else:
        run_demo()
