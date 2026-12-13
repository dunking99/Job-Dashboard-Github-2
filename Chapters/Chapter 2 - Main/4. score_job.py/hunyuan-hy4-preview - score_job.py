"""
=====================================================================
PIECE 2.4  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: a relevance score with reasons
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python score_job.py --demo     |     python score_job.py --selftest
Depends on: nothing
=====================================================================
"""
BANNER = "PIECE 2.4 | CHAPTER 2: FILTERING AND SHORTLISTING | a relevance score with reasons"
UNKNOWN = "_unknown_"

import datetime
import json
import re
import sys
from pathlib import Path

# Fixed penalties, one place to edit.
PENALTIES = {"no_apply_link": 6, "pay_to_apply": 5, "vague_description": 4}
MAX_PENALTY = 15
DEFAULT_WEIGHTS = {"sector": 35, "level": 25, "location": 15,
                   "salary": 10, "company": 10, "freshness": 5}
UK_WORDS = ["united kingdom", "uk", "london", "edinburgh", "manchester", "birmingham",
            "bristol", "leeds", "glasgow", "cardiff", "belfast", "england", "scotland",
            "wales", "northern ireland", "remote"]
FOREIGN_WORDS = ["united states", "usa", "new york", "germany", "berlin", "france",
                 "paris", "canada", "australia", "singapore", "ireland", "dublin",
                 "netherlands", "amsterdam", "switzerland", "zurich", "india", "mumbai"]
LEVELS_WANTED_ALL = ["graduate scheme", "internship", "placement", "apprenticeship",
                     "trainee", "junior", "analyst", "entry level"]


# --- Small copy of the salary reader from piece 2.1. To be de-duplicated when connected.
def _read_salary(text):
    out = {"annual_min": None, "annual_max": None,
           "estimate_annual_min": None, "estimate_annual_max": None,
           "trust": "unknown", "period": "unknown"}
    raw = "" if text is None else str(text)
    low = raw.lower()
    if low.strip() in ("", UNKNOWN, "competitive", "negotiable", "doe", "attractive package"):
        return out
    if any(c in low for c in ("€", "$", "eur", "usd")):
        return out
    unreliable = "unreliable" in low or "period not stated" in low
    trust = "estimated_by_source" if "(estimated)" in low else "stated"
    low = re.sub(r"\([^)]*\)", " ", low)
    if re.search(r"per\s+(day|diem)|\ba day\b|\bdaily\b", low):
        period, factor = "day", 260
    elif re.search(r"per\s+(hour|hr)|\ban hour\b|\bhourly\b", low):
        period, factor = "hour", 1950
    elif re.search(r"per\s+month|\ba month\b|\bpcm\b", low):
        period, factor = "month", 12
    elif re.search(r"per\s+week|\ba week\b|\bweekly\b", low):
        period, factor = "week", 52
    elif re.search(r"per annum|p\.?a\.?|\ba year\b|per year|\bannual\b", low):
        period, factor = "year", None
    else:
        period, factor = "unknown", None
    nums = []
    for m in re.finditer(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*([kK])?(?!\w)", low):
        value = float(m.group(1).replace(",", "")) * (1000 if m.group(2) else 1)
        nums.append(value)
    if not nums:
        return out
    mn = nums[0]
    mx = nums[1] if len(nums) > 1 else nums[0]
    if "up to" in low:
        mn = None
    if "from " in low or low.rstrip().endswith("+") or "plus bonus" in low:
        mx = None
    if period == "unknown" and min(nums) >= 10000 and not unreliable:
        period, factor = "year", None
    out["period"] = period
    out["trust"] = "unreliable" if unreliable else trust
    if unreliable:
        return out  # no annual or estimate numbers when the source is not trusted
    if period == "year":
        out["annual_min"], out["annual_max"] = mn, mx
    elif factor:
        out["estimate_annual_min"] = None if mn is None else mn * factor
        out["estimate_annual_max"] = None if mx is None else mx * factor
    return out


def _clean(value):
    if value is None or str(value).strip().lower() == UNKNOWN:
        return ""
    return str(value)


def _contains(text, words):
    """Whole-word search for the short words, plain search for phrases."""
    low = text.lower()
    for word in words:
        if " " in word or len(word) > 12:
            if word in low:
                return True
        elif re.search(r"\b" + re.escape(word) + r"\b", low):
            return True
    return False


def _uk_check(location):
    """Return (verdict, note). Unsure never excludes a job."""
    text = _clean(location)
    if not text:
        return "unsure", "place unknown"
    parts = [p.strip() for p in text.split(";") if p.strip()]
    has_uk = any(_contains(p, UK_WORDS) for p in parts)
    all_foreign = all(_contains(p, FOREIGN_WORDS) for p in parts) and not has_uk
    if all_foreign:
        return "outside", "all listed places look outside the UK"
    if not has_uk:
        return "unsure", "could not tell whether the places are in the UK"
    return "uk", ""


def _age_days(posted, today):
    if not posted:
        return None
    try:
        return (today - datetime.date.fromisoformat(posted)).days
    except ValueError:
        return None


def _flags(job):
    try:
        value = json.loads(job.get("flags") or "[]")
        return value if isinstance(value, list) else []
    except (ValueError, TypeError):
        return []


def _excluded(reasons, notes):
    return {"score": 0, "excluded": True, "exclusion_reasons": reasons,
            "breakdown": [{"part": "exclusion", "points": 0.0, "max": 0,
                           "reason": "Excluded: " + "; ".join(reasons)}], "notes": notes}


def score_job(job, classification, profile, today):
    """Pure function: one job + its classification + a profile -> a score with reasons."""
    # Shapes (plain dicts, no imports of other pieces):
    # job = jobs_merged fields: title, company, location, salary, description, posted_date,
    #       closing_date, apply_url, status, source_count, full_description, flags (JSON list).
    # classification = 2.3 output: sectors[{name,points,evidence,where}], level,
    #       level_evidence, years_required, company_type_guess, company_type_is_guess, notes.
    # profile = 2.2 JSON.
    job = job or {}
    cls = classification or {}
    profile = profile or {}
    if isinstance(today, str):
        today = datetime.date.fromisoformat(today)
    notes = []
    text = (_clean(job.get("title")) + " " + _clean(job.get("description"))).lower()
    company = _clean(job.get("company"))
    reasons = []

    weights = dict(DEFAULT_WEIGHTS)
    given = profile.get("weights") or {}
    for key in weights:
        if isinstance(given.get(key), (int, float)):
            weights[key] = float(given[key])
    total = sum(weights.values())
    if total > 0 and abs(total - 100) > 0.001:
        weights = {k: v * 100.0 / total for k, v in weights.items()}
        notes.append("weights did not add up to 100; normalised them")
    elif total == 0:
        weights = {k: 0.0 for k in weights}

    # 1. Hard exclusions first.
    blocked = [str(x).lower() for x in profile.get("blocked_employers", [])]
    if company.lower() in blocked:
        reasons.append("employer is on my blocked list")
    banned = [str(x).lower() for x in (profile.get("avoid_keywords", [])
                                       + profile.get("deal_breakers", []))]
    for word in banned:
        if word and word in text:
            reasons.append("banned word '" + word + "' in the job text")
            break
    if job.get("status") == "closed":
        reasons.append("job is closed")
    years = cls.get("years_required")
    max_years = profile.get("max_years_experience_required", 1)
    if isinstance(years, int) and years > max_years:
        reasons.append("asks for " + str(years) + " years of experience")
    wanted = profile.get("levels_wanted", [])
    if cls.get("level") == "experienced" and wanted:
        reasons.append("experienced hire, but I only want entry levels")
    verdict, uk_note = _uk_check(job.get("location"))
    if verdict == "outside":
        reasons.append("all listed places look outside the UK")
    elif verdict == "unsure":
        notes.append(uk_note)
    ctype = cls.get("company_type_guess", "unknown")
    if (ctype in profile.get("company_types_avoid", [])
            and cls.get("company_type_is_guess", True) is False):
        reasons.append("company type '" + ctype + "' is on my avoid list")
    if reasons:
        return _excluded(reasons, notes)

    breakdown = []
    def add(part, points, maximum, reason):
        breakdown.append({"part": part, "points": round(float(points), 1),
                          "max": round(float(maximum), 1), "reason": reason})

    # 2. Sector: matching classified sectors earn up to the full weight.
    cap = weights["sector"]
    sectors = cls.get("sectors") or []
    targets = profile.get("target_sectors", [])
    hits = [s for s in sectors if s.get("name") in targets]
    if hits and cap > 0:
        best = max(hits, key=lambda s: s.get("points", 0))
        points = cap if best.get("points", 0) >= 9 else cap * 0.5
        words = ", ".join(best.get("evidence", [])[:3]) or "no words recorded"
        reason = "matches " + best["name"] + " via " + best.get("where", "title") + " words '" + words + "'"
        must = [w.lower() for w in profile.get("must_have_keywords", [])]
        found_must = [w for w in must if w and w in text]
        if found_must:
            points = min(cap, points + cap * 0.2)
            reason += "; must-have words " + ", ".join(found_must)
        add("sector", points, cap, reason)
    else:
        add("sector", 0, cap, "no classified sector is in my target sectors")

    # 3. Level.
    cap = weights["level"]
    level = cls.get("level", "unclear")
    if level in wanted and cap > 0:
        add("level", cap, cap, "level '" + level + "' is one I want")
    elif level in ("analyst", "entry level") and cap > 0:
        add("level", cap * 0.5, cap, "level '" + level + "' is half a match but not in my list")
    else:
        add("level", 0, cap, "level '" + str(level) + "' gives no points")

    # 4. Location: best matching place weight, remote counts as a full match.
    cap = weights["location"]
    location = _clean(job.get("location"))
    low_loc = location.lower()
    places = profile.get("locations", [])
    best_weight = 0.0
    best_place = ""
    for item in places:
        place = str(item.get("place", "")).lower()
        weight = float(item.get("weight", 0) or 0)
        if place and place in low_loc and weight > best_weight:
            best_weight, best_place = weight, place
    if profile.get("remote_ok", False) and ("remote" in low_loc or "hybrid" in low_loc):
        add("location", cap, cap, "remote or hybrid, and remote is OK with me")
    elif best_weight > 0:
        add("location", cap * best_weight, cap, "place '" + best_place + "' has weight " + str(best_weight))
    elif not location:
        add("location", cap * 0.4, cap, "place unknown")
    else:
        add("location", 0, cap, "no listed place matches my preferred places")

    # 5. Salary: true annual first; estimates only if the profile allows them.
    cap = weights["salary"]
    salary = _read_salary(job.get("salary"))
    annual = salary["annual_min"]
    if annual is None and profile.get("use_estimated_salaries", False):
        annual = salary["estimate_annual_min"]
        if annual is not None:
            notes.append("using an estimated annual salary, not a stated one")
    if annual is None:
        policy = profile.get("unknown_salary_policy", "include")
        if policy == "exclude":
            return _excluded(["salary is unknown and my policy says exclude"], notes)
        add("salary", cap * 0.5, cap, "salary unknown; policy '" + policy + "' gives half points")
    else:
        minimum = float(profile.get("min_annual_salary", 0) or 0)
        if minimum <= 0:
            add("salary", cap, cap, "annual salary " + str(int(annual)) + " and I set no minimum")
        elif annual >= minimum:
            add("salary", cap, cap, "annual salary " + str(int(annual)) + " meets my minimum")
        else:
            floor = minimum * 0.7
            ratio = max(0.0, (annual - floor) / (minimum - floor)) if minimum > floor else 0.0
            add("salary", cap * ratio, cap,
                "annual salary " + str(int(annual)) + " is below my minimum of " + str(int(minimum)))

    # 6. Company.
    cap = weights["company"]
    favourites = [str(x).lower() for x in profile.get("favourite_employers", [])]
    preferred = profile.get("company_types_preferred", [])
    if company.lower() in favourites:
        add("company", cap, cap, "employer is on my favourites list")
    elif ctype in preferred:
        add("company", cap * 0.7, cap, "company type '" + str(ctype) + "' is preferred (it is a guess)"
            if cls.get("company_type_is_guess", True) else "company type '" + str(ctype) + "' is preferred")
    else:
        add("company", 0, cap, "no favourite employer or preferred company type matched")

    # 7. Freshness.
    cap = weights["freshness"]
    days = _age_days(_clean(job.get("posted_date")), today)
    if days is None:
        add("freshness", cap * 0.4, cap, "posted date unknown")
        notes.append("could not tell how old the job is")
    elif days <= 7:
        add("freshness", cap, cap, "posted " + str(days) + " days ago")
    elif days <= 30:
        add("freshness", cap * 0.5, cap, "posted " + str(days) + " days ago")
    else:
        add("freshness", 0, cap, "posted " + str(days) + " days ago")

    # 8. Penalties from flags.
    flagged = [f for f in _flags(job) if f in PENALTIES]
    penalty = min(MAX_PENALTY, sum(PENALTIES[f] for f in flagged))
    if penalty:
        add("penalties", -penalty, 0, "flags: " + ", ".join(flagged))

    raw = sum(item["points"] for item in breakdown)
    final = max(0, min(100, int(round(raw))))
    return {"score": final, "excluded": False, "exclusion_reasons": [],
            "breakdown": breakdown, "notes": notes}


# Fake sample profile, derived from the shape in piece 2.2.
PROFILE = {
    "version": 1, "graduation_year": 2027,
    "target_sectors": ["Investment banking", "Public policy"],
    "must_have_keywords": [], "avoid_keywords": ["unpaid"],
    "levels_wanted": ["graduate scheme", "internship"],
    "max_years_experience_required": 1,
    "locations": [{"place": "London", "weight": 1.0}, {"place": "Edinburgh", "weight": 0.6}],
    "remote_ok": True, "min_annual_salary": 25000, "unknown_salary_policy": "include",
    "use_estimated_salaries": False, "company_types_preferred": ["bank"],
    "company_types_avoid": ["recruitment agency"], "favourite_employers": ["Example Bank"],
    "blocked_employers": ["Blocked Example"], "deal_breakers": ["commission only"],
    "weights": dict(DEFAULT_WEIGHTS),
}


def _sample_job(**changes):
    job = {"merged_id": "j1", "title": "Public Policy Graduate", "company": "Example Bank",
           "location": "London, United Kingdom", "salary": "£30,000 - £35,000",
           "description": "Policy and consultation work.", "posted_date": "2026-06-14",
           "closing_date": "", "apply_url": "https://example.invalid/apply", "status": "open",
           "source_count": 1, "full_description": 1, "flags": "[]"}
    job.update(changes)
    return job


def _sample_cls(**changes):
    cls = {"sectors": [{"name": "Public policy", "points": 9,
                        "evidence": ["policy", "consultation"], "where": "title"}],
           "level": "graduate scheme", "level_evidence": ["graduate"],
           "years_required": None, "company_type_guess": "bank",
           "company_type_is_guess": True, "company_type_evidence": ["bank"], "notes": []}
    cls.update(changes)
    return cls


def demo():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    today = "2026-06-15"
    cases = [
        ("Good all-round match", {}, {}),
        ("Edinburgh, lower weight", {"location": "Edinburgh, United Kingdom"}, {}),
        ("Remote role", {"location": "Remote; London, United Kingdom"}, {}),
        ("Unknown location", {"location": "_unknown_"}, {}),
        ("Unknown salary", {"salary": "_unknown_"}, {}),
        ("Salary below minimum", {"salary": "£20,000"}, {}),
        ("Estimated day rate", {"salary": "£180.00 - £220.00 per day"}, {}),
        ("Old posting", {"posted_date": "2026-01-10"}, {}),
        ("Flagged job", {"flags": json.dumps(["no_apply_link", "vague_description"])}, {}),
        ("Experienced hire", {"title": "Senior Policy Manager"}, {"level": "experienced"}),
        ("Blocked employer", {"company": "Blocked Example"}, {}),
        ("Closed job with unpaid wording", {"status": "closed", "description": "unpaid role"}, {}),
    ]
    tmp = Path(__file__).resolve().with_name("_demo_score_jobs.json")
    tmp.write_text(json.dumps([{"label": a, "job": _sample_job(**b), "cls": _sample_cls(**c)}
                               for a, b, c in cases], ensure_ascii=False, indent=2), encoding="utf-8")
    data = json.loads(tmp.read_text(encoding="utf-8"))
    print("Sample data file:", tmp.name, "with", len(data), "fake jobs. Today:", today)
    for item in data:
        r = score_job(item["job"], item["cls"], PROFILE, today)
        print("\n" + item["label"] + " -> score " + str(r["score"]))
        if r["excluded"]:
            print("  EXCLUDED: " + "; ".join(r["exclusion_reasons"]))
        for part in r["breakdown"]:
            print(f"  {part['part']:<10} {part['points']:>6} / {part['max']:<5} {part['reason']}")
        for note in r["notes"]:
            print("  note:", note)
    tmp.unlink()
    print("\nRemoved temporary sample file. Nothing else was written.")


def selftest():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    checks = 0
    def check(ok, name):
        nonlocal checks
        assert ok, "FAILED: " + name
        checks += 1
    def parts(r):
        return {x["part"]: x for x in r["breakdown"]}
    today = "2026-06-15"

    base = score_job(_sample_job(), _sample_cls(), PROFILE, today)
    check(base["score"] == 100, "perfect sample scores 100")
    check(parts(base)["sector"]["points"] == 35, "sector full points")
    check(parts(base)["level"]["points"] == 25, "level full points")
    check(parts(base)["location"]["points"] == 15, "location full points")
    check(parts(base)["salary"]["points"] == 10, "salary full points")
    check(parts(base)["company"]["points"] == 10, "company full points")
    check(parts(base)["freshness"]["points"] == 5, "freshness full points")
    check(all(isinstance(x["reason"], str) and x["reason"] for x in base["breakdown"]),
          "every part has a reason")
    r = score_job(_sample_job(company="Blocked Example"), _sample_cls(), PROFILE, today)
    check(r["excluded"] and r["score"] == 0 and "blocked" in " ".join(r["exclusion_reasons"]),
          "blocked employer excluded")
    r = score_job(_sample_job(description="Unpaid internship"), _sample_cls(), PROFILE, today)
    check(r["excluded"] and "banned word" in " ".join(r["exclusion_reasons"]), "avoid keyword excluded")
    r = score_job(_sample_job(description="Commission only role"), _sample_cls(), PROFILE, today)
    check(r["excluded"], "deal breaker excluded")
    r = score_job(_sample_job(status="closed"), _sample_cls(), PROFILE, today)
    check(r["excluded"] and "closed" in " ".join(r["exclusion_reasons"]), "closed excluded")
    r = score_job(_sample_job(), _sample_cls(years_required=3), PROFILE, today)
    check(r["excluded"] and "experience" in " ".join(r["exclusion_reasons"]), "years excluded")
    r = score_job(_sample_job(), _sample_cls(level="experienced"), PROFILE, today)
    check(r["excluded"], "experienced excluded")
    r = score_job(_sample_job(location="New York, NY, United States; Berlin, Germany"),
                  _sample_cls(), PROFILE, today)
    check(r["excluded"], "all-foreign places excluded")
    r = score_job(_sample_job(location="Somewhere Else"), _sample_cls(), PROFILE, today)
    check(not r["excluded"] and any("could not tell" in n for n in r["notes"]), "unsure place not excluded")
    r = score_job(_sample_job(), _sample_cls(company_type_guess="recruitment agency",
                                              company_type_is_guess=False), PROFILE, today)
    check(r["excluded"], "known avoided company type excluded")
    r = score_job(_sample_job(salary="_unknown_"), _sample_cls(), PROFILE, today)
    check(parts(r)["salary"]["points"] == 5, "unknown salary include gives half")
    p2 = dict(PROFILE); p2["unknown_salary_policy"] = "neutral"
    r = score_job(_sample_job(salary="_unknown_"), _sample_cls(), p2, today)
    check(parts(r)["salary"]["points"] == 5, "unknown salary neutral gives half")
    p3 = dict(PROFILE); p3["unknown_salary_policy"] = "exclude"
    r = score_job(_sample_job(salary="_unknown_"), _sample_cls(), p3, today)
    check(r["excluded"] and "salary is unknown" in " ".join(r["exclusion_reasons"]),
          "unknown salary exclude")
    r = score_job(_sample_job(salary="£20,000"), _sample_cls(), PROFILE, today)
    check(0 < parts(r)["salary"]["points"] < 10, "salary below minimum scaled")
    r = score_job(_sample_job(salary="£17,500"), _sample_cls(), PROFILE, today)
    check(parts(r)["salary"]["points"] == 0, "salary at 70 percent gives zero")
    p4 = dict(PROFILE); p4["min_annual_salary"] = 0
    r = score_job(_sample_job(salary="£17,500"), _sample_cls(), p4, today)
    check(parts(r)["salary"]["points"] == 10, "zero minimum means no minimum")
    r = score_job(_sample_job(salary="£180.00 per day"), _sample_cls(), PROFILE, today)
    check(parts(r)["salary"]["points"] == 5, "estimate ignored by default")
    p5 = dict(PROFILE); p5["use_estimated_salaries"] = True
    r = score_job(_sample_job(salary="£180.00 per day"), _sample_cls(), p5, today)
    check(parts(r)["salary"]["points"] == 10, "estimate used when allowed")
    r = score_job(_sample_job(location="Remote, UK"), _sample_cls(), PROFILE, today)
    check(parts(r)["location"]["points"] == 15, "remote full points")
    r = score_job(_sample_job(location="_unknown_"), _sample_cls(), PROFILE, today)
    check(parts(r)["location"]["points"] == 6, "unknown place gives 40 percent")
    r = score_job(_sample_job(), _sample_cls(level="analyst"), PROFILE, today)
    check(parts(r)["level"]["points"] == 12.5, "analyst gives half level points")
    r = score_job(_sample_job(), _sample_cls(level="unclear"), PROFILE, today)
    check(parts(r)["level"]["points"] == 0, "unclear level gives no points")
    p6 = dict(PROFILE); p6["weights"] = {k: v / 2 for k, v in DEFAULT_WEIGHTS.items()}
    r = score_job(_sample_job(), _sample_cls(), p6, today)
    check(r["score"] == 100 and any("normalised" in n for n in r["notes"]), "weights normalised")
    p7 = dict(PROFILE); w = dict(DEFAULT_WEIGHTS); w["freshness"] = 0; w["sector"] = 40
    p7["weights"] = w
    r = score_job(_sample_job(), _sample_cls(), p7, today)
    check(parts(r)["freshness"]["max"] == 0 and parts(r)["freshness"]["points"] == 0,
          "weight zero turns a part off")
    r = score_job(_sample_job(flags=json.dumps(["no_apply_link", "pay_to_apply"])),
                  _sample_cls(), PROFILE, today)
    check(r["score"] == 89 and parts(r)["penalties"]["points"] == -11, "penalties subtract points")
    r = score_job(_sample_job(posted_date="2026-01-10"), _sample_cls(), PROFILE, today)
    check(parts(r)["freshness"]["points"] == 0, "old posting gives no freshness")
    r = score_job(_sample_job(posted_date=""), _sample_cls(), PROFILE, today)
    check(parts(r)["freshness"]["points"] == 2, "unknown posted date gives 40 percent")
    check(score_job(_sample_job(), _sample_cls(), PROFILE, today) == base, "same input, same score")
    check(0 <= score_job({}, {}, {}, today)["score"] <= 100, "missing fields never crash")
    print(f"SELFTEST PASSED ({checks} checks)")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--demo" in sys.argv:
        demo()
    else:
        print(BANNER)
        print("Use: python score_job.py --demo   or   python score_job.py --selftest")

# Assumptions
# - This file has its own copy of the salary reader from 2.1; duplication is intentional.
# - job / classification / profile are plain dicts; no other piece is imported.
# - A sector with 9+ classification points earns full sector weight.
# - An unknown location is never a hard exclusion; it is only noted.
# - Company-type exclusions need a known (not guessed) type.
# - Weights that do not sum to 100 are normalised, with a note.
