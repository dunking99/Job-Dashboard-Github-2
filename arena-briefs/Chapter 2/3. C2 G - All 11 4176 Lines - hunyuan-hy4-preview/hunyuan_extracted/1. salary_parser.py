"""
=====================================================================
PIECE 2.1  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: understand salary text without guessing
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python salary_parser.py --demo     |     python salary_parser.py --selftest
Depends on: nothing
=====================================================================
"""
# On screen as well as in the header: which requirement this file is for.
BANNER = "PIECE 2.1 | CHAPTER 2: FILTERING AND SHORTLISTING | understand salary text without guessing"
UNKNOWN = "_unknown_"

# Editable constants. Conversions are ESTIMATES, never "real" annual pay.
DAYS_PER_YEAR = 260
WEEKS_PER_YEAR = 52
MONTHS_PER_YEAR = 12
HOURS_PER_YEAR = 1950  # 37.5 hours x 52 weeks
ANNUAL_FLOOR = 10000   # a bare number below this is not assumed to be a yearly salary

import json
import re
import sys
from pathlib import Path

NO_NUMBER_WORDS = {"competitive", "negotiable", "doe", "attractive package"}
FACTORS = {"month": MONTHS_PER_YEAR, "week": WEEKS_PER_YEAR,
           "day": DAYS_PER_YEAR, "hour": HOURS_PER_YEAR}


def _find_period(low):
    """Read the period from words only. Never guess one."""
    if re.search(r"per\s+(day|diem)|\ba day\b|\bdaily\b", low):
        return "day"
    if re.search(r"per\s+(hour|hr)|\ban hour\b|\bhourly\b", low):
        return "hour"
    if re.search(r"per\s+month|\ba month\b|\bpcm\b|\bmonthly\b", low):
        return "month"
    if re.search(r"per\s+week|\ba week\b|\bweekly\b", low):
        return "week"
    if re.search(r"per annum|p\.?a\.?|\ba year\b|per year|\bannual\b|yearly", low):
        return "year"
    return "unknown"


def _find_numbers(low):
    """Find numbers like 30000, 30,000, 45k or 12.50."""
    found = []
    for m in re.finditer(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*([kK])?(?!\w)", low):
        value = float(m.group(1).replace(",", ""))
        if m.group(2):
            value *= 1000
        found.append(value)
    return found


def parse_salary(text):
    """Pure function: free-text salary -> honest structured numbers."""
    out = {"min": None, "max": None, "currency": "", "period": "unknown",
           "annual_min": None, "annual_max": None,
           "estimate_annual_min": None, "estimate_annual_max": None,
           "trust": "unknown", "notes": []}
    notes = out["notes"]
    raw = "" if text is None else str(text).strip()
    low = raw.lower()

    # Words with no number at all, and unknown values, stay unknown.
    if low == "" or low == UNKNOWN or low in NO_NUMBER_WORDS:
        notes.append("no numbers stated")
        return out
    # A different currency is not converted: we do not know the exchange rate.
    if any(s in low for s in ("€", "$", "eur", "usd")):
        notes.append("not GBP")
        return out

    out["currency"] = "GBP"
    trust = "stated"
    unreliable = False
    no_conversion = False

    # Source flags. Everything after this happens on the cleaned text.
    if "period not stated" in low:
        unreliable = True
        no_conversion = True
        notes.append("period not stated; not an annual figure")
        low = re.sub(r"\([^)]*\)", " ", low)
    if "(estimated)" in low:
        trust = "estimated_by_source"
        notes.append("source marked estimate")
        low = low.replace("(estimated)", " ")
    if "(unreliable)" in low:
        trust = "unreliable"
        unreliable = True
        no_conversion = True
        notes.append("source marked unreliable; not trusted as annual")
        low = low.replace("(unreliable)", " ")
    if "plus bonus" in low:
        notes.append("bonus mentioned")

    period = _find_period(low)
    nums = _find_numbers(low)
    if not nums:
        out["currency"] = ""
        out["period"] = "unknown"
        notes.append("no numbers found")
        return out

    only_max = "up to" in low
    only_min = ("from " in low or low.rstrip().endswith("+")
                or "plus bonus" in low or low.rstrip().endswith("plus"))
    if len(nums) >= 2:
        mn, mx = nums[0], nums[1]
    elif only_max:
        mn, mx = None, nums[0]
    elif only_min:
        mn, mx = nums[0], None
    else:
        mn = mx = nums[0]  # one stated figure means min and max are the same
    out["min"], out["max"] = mn, mx

    if mn is not None and mx is not None and mn > mx:
        mn, mx = mx, mn
        out["min"], out["max"] = mn, mx
        notes.append("range was backwards; swapped")

    # A bare number: annual only when it is big enough. Otherwise "could not tell".
    if period == "unknown" and not no_conversion:
        if min(nums) >= ANNUAL_FLOOR:
            period = "year"
        else:
            notes.append("number too small to be an annual salary")
    out["period"] = period
    out["trust"] = "unreliable" if unreliable else trust

    # Real annual figures only for an explicitly yearly period.
    if period == "year" and not no_conversion:
        out["annual_min"], out["annual_max"] = mn, mx
    # Rough conversions only ever go into the estimate_* fields.
    elif period in FACTORS and not no_conversion:
        factor = FACTORS[period]
        out["estimate_annual_min"] = None if mn is None else round(mn * factor, 2)
        out["estimate_annual_max"] = None if mx is None else round(mx * factor, 2)
        notes.append("estimate only: converted using " + period + " constant")
    elif no_conversion:
        notes.append("could not tell annual figure; no conversion made")
    return out


# 30 realistic sample strings for the demo. Obviously fake data only.
SAMPLES = [
    "£30,000 - £35,000", "£30k-£35k", "£30,000 to £35,000", "30000-35000",
    "£45,500", "£45k", "£180.00 - £220.00 per day", "£12.50 per hour",
    "£2,500 per month", "£500 per week", "£23,000 per annum", "£23,000 p.a.",
    "£23,000 a year", "up to £40,000", "from £30,000", "£30,000+",
    "£30,000 plus bonus", "Competitive", "Negotiable", "DOE",
    "Attractive package", "_unknown_", "", "£23,000 (estimated)",
    "£40,000 (unreliable)", "£12 (period not stated; not an annual figure)",
    "9,999", "10,000", "€45,000", "$60,000",
]


def demo():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    # --demo makes its own small fake data file next to this script, then removes it.
    tmp = Path(__file__).resolve().with_name("_demo_salary_samples.json")
    tmp.write_text(json.dumps(SAMPLES, ensure_ascii=False, indent=2), encoding="utf-8")
    samples = json.loads(tmp.read_text(encoding="utf-8"))
    print("Sample data file:", tmp.name, "with", len(samples), "strings")
    print("-" * 104)
    print(f"{'salary text':<48} {'min':>9} {'max':>9} {'period':<9} {'trust':<20} notes")
    print("-" * 104)
    for s in samples:
        r = parse_salary(s)
        mn = "None" if r["min"] is None else f"{r['min']:.0f}"
        mx = "None" if r["max"] is None else f"{r['max']:.0f}"
        print(f"{s[:47]:<48} {mn:>9} {mx:>9} {r['period']:<9} {r['trust']:<20} {'; '.join(r['notes'])}")
    tmp.unlink()
    print("Removed temporary sample file. Nothing else was written.")


def selftest():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    checks = 0
    def check(ok, name):
        nonlocal checks
        assert ok, "FAILED: " + name
        checks += 1

    for word in ["Competitive", "Negotiable", "DOE", "Attractive package", "_unknown_", ""]:
        r = parse_salary(word)
        check(r["min"] is None and r["max"] is None and r["trust"] == "unknown", "no number: " + word)
    r = parse_salary("£30,000 - £35,000")
    check(r["min"] == 30000 and r["max"] == 35000, "pound range")
    check(r["period"] == "year" and r["annual_min"] == 30000, "pound range is annual")
    check(parse_salary("£30k-£35k")["annual_max"] == 35000, "k suffix")
    check(parse_salary("£30,000 to £35,000")["annual_min"] == 30000, "to range")
    check(parse_salary("30000-35000")["currency"] == "GBP", "bare range GBP")
    check(parse_salary("£45,500")["annual_min"] == 45500, "single figure")
    check(parse_salary("£45k")["annual_max"] == 45000, "single k figure")
    r = parse_salary("£180.00 - £220.00 per day")
    check(r["period"] == "day" and r["annual_min"] is None, "day is not annual")
    check(r["estimate_annual_min"] == 46800.0, "day estimate uses 260")
    check(parse_salary("£12.50 per hour")["estimate_annual_max"] == 24375.0, "hour estimate uses 1950")
    check(parse_salary("£2,500 per month")["estimate_annual_min"] == 30000.0, "month estimate")
    check(parse_salary("£500 per week")["estimate_annual_max"] == 26000.0, "week estimate")
    check(parse_salary("£23,000 per annum")["period"] == "year", "per annum")
    check(parse_salary("£23,000 p.a.")["annual_min"] == 23000, "p.a.")
    check(parse_salary("£23,000 a year")["period"] == "year", "a year")
    r = parse_salary("up to £40,000")
    check(r["min"] is None and r["max"] == 40000, "up to gives max only")
    r = parse_salary("from £30,000")
    check(r["min"] == 30000 and r["max"] is None, "from gives min only")
    r = parse_salary("£30,000+")
    check(r["min"] == 30000 and r["max"] is None, "plus gives min only")
    r = parse_salary("£30,000 plus bonus")
    check(r["max"] is None and "bonus mentioned" in r["notes"], "bonus note")
    r = parse_salary("£23,000 (estimated)")
    check(r["trust"] == "estimated_by_source" and r["annual_min"] == 23000, "estimated flag")
    r = parse_salary("£40,000 (unreliable)")
    check(r["trust"] == "unreliable" and r["annual_min"] is None, "unreliable flag")
    r = parse_salary("£12 (period not stated; not an annual figure)")
    check(r["period"] == "unknown" and r["trust"] == "unreliable", "period not stated trust")
    check(r["annual_min"] is None and r["estimate_annual_min"] is None, "no conversion when period not stated")
    r = parse_salary("€45,000")
    check(r["currency"] == "" and r["min"] is None and "not GBP" in r["notes"], "euro")
    r = parse_salary("$60,000")
    check(r["currency"] == "" and r["max"] is None, "dollar")
    r = parse_salary("9,999")
    check(r["period"] == "unknown" and "number too small to be an annual salary" in r["notes"], "9999 boundary")
    check(r["annual_min"] is None, "9999 not annualised")
    r = parse_salary("10,000")
    check(r["period"] == "year" and r["annual_min"] == 10000, "10000 boundary")
    r = parse_salary("£50,000 - £40,000")
    check(r["min"] == 40000 and r["max"] == 50000 and "range was backwards; swapped" in r["notes"], "swap")
    keys = {"min", "max", "currency", "period", "annual_min", "annual_max",
            "estimate_annual_min", "estimate_annual_max", "trust", "notes"}
    check(set(parse_salary(UNKNOWN).keys()) == keys, "all keys always present")
    check(parse_salary("£45,500")["estimate_annual_min"] is None, "annual is not in estimate fields")
    check(parse_salary(None)["trust"] == "unknown", "None input safe")
    check(parse_salary("£30,000 - £35,000") == parse_salary("£30,000 - £35,000"), "deterministic")
    print(f"SELFTEST PASSED ({checks} checks)")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--demo" in sys.argv:
        demo()
    else:
        print(BANNER)
        print("Use: python salary_parser.py --demo   or   python salary_parser.py --selftest")

# Assumptions
# - A bare number >= 10,000 is annual; below that the period stays unknown.
# - (unreliable) and (period not stated...) never produce annual or estimate figures.
# - Estimated-by-source figures keep their stated annual numbers but carry a trust label.
# - Non-GBP symbols are not converted; no exchange rates are guessed.
# - A single stated figure sets both min and max to the same number.
