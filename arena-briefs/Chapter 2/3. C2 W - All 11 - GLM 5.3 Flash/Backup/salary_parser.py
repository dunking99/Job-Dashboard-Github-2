"""
=====================================================================
PIECE 2.1  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Turn free-text salary into numbers, honestly
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python salary_parser.py --demo     |     python salary_parser.py --selftest
Depends on: nothing
=====================================================================
"""

import re
import sys

# ---------------------------------------------------------------------
# Constants. Edit these in one place only.
# These are used ONLY for the "estimate" fields, never for a real annual
# salary that the advert actually stated.
# ---------------------------------------------------------------------
DAYS_PER_YEAR = 260
WEEKS_PER_YEAR = 52
MONTHS_PER_YEAR = 12
HOURS_PER_YEAR = 1950   # 37.5 hours x 52 weeks

UNKNOWN = "_unknown_"

# Flags my sources put at the end of the salary text.
FLAG_PERIOD_NOT_STATED = "(period not stated; not an annual figure)"

# Period words. Order matters: check year first, then month, week, day, hour.
PERIOD_PATTERNS = [
    ("year",  [r"per\s+annum", r"p\.\s?a\.", r"\bp/a\b", r"per\s+year", r"\ba\s+year\b",
               r"\bannum\b", r"\bannual\b"]),
    ("month", [r"per\s+month", r"\bpcm\b", r"\bper\s+calendar\s+month\b", r"\ba\s+month\b"]),
    ("week",  [r"per\s+week", r"\bp\.?w\.?\b", r"\ba\s+week\b"]),
    ("day",   [r"per\s+day", r"\bp\.?d\.?\b", r"\ba\s+day\b", r"per\s+diem"]),
    ("hour",  [r"per\s+hour", r"per\s+hr\b", r"\bp\.?h\.?\b", r"\ban\s+hour\b"]),
]

# A number, optionally with commas and pence, optionally followed by "k".
NUMBER_RE = re.compile(r"([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*(k\b)?", re.IGNORECASE)


def _clean_number(text, has_k):
    """Turn '30,000' or '180.00' or '30' (+ k flag) into a float."""
    value = float(text.replace(",", ""))
    if has_k:
        value = value * 1000
    return value


def parse_salary(text):
    """Turn free-text salary into numbers.

    Returns a dict which ALWAYS has all of these keys:
      min, max                floats or None
      currency                "GBP" or ""
      period                  "year"/"month"/"week"/"day"/"hour"/"unknown"
      annual_min, annual_max  floats or None, only set when period == "year"
      estimate_annual_min/max floats or None, only set for other periods
      trust                   "stated"/"estimated_by_source"/"unreliable"/"unknown"
      notes                   list of short strings explaining what happened
    It never guesses. If it cannot tell, it says so.
    """
    out = {
        "min": None, "max": None,
        "currency": "",
        "period": "unknown",
        "annual_min": None, "annual_max": None,
        "estimate_annual_min": None, "estimate_annual_max": None,
        "trust": "unknown",
        "notes": [],
    }

    if text is None:
        out["notes"].append("no salary text")
        return out
    raw = str(text).strip()
    if raw == "" or raw == UNKNOWN:
        out["notes"].append("no salary text")
        return out

    low = raw.lower()

    # ---- Rule: not pounds, do not convert. ----
    if re.search(r"[\u20ac$]", raw) or "euro" in low or "dollar" in low:
        out["notes"].append("not GBP")
        return out

    # ---- Rule: flags the source added. ----
    if FLAG_PERIOD_NOT_STATED in low:
        out["trust"] = "unreliable"
        out["notes"].append("period not stated; not an annual figure")
        return out
    if "(estimated)" in low:
        out["trust"] = "estimated_by_source"
        out["notes"].append("source says the figure is an estimate")
        low = low.replace("(estimated)", " ")
    if "(unreliable)" in low:
        out["trust"] = "unreliable"
        out["notes"].append("source flags the figure as unreliable")
        low = low.replace("(unreliable)", " ")

    # ---- Rule: words with no number at all. ----
    if not re.search(r"[0-9]", low):
        out["notes"].append("no number in the salary text")
        return out

    # ---- Which period is stated? ----
    period = "unknown"
    for name, patterns in PERIOD_PATTERNS:
        for pat in patterns:
            if re.search(pat, low):
                period = name
                break
        if period != "unknown":
            break
    out["period"] = period

    # ---- Find the numbers. ----
    matches = list(NUMBER_RE.finditer(low))
    values = []
    for m in matches:
        has_k = bool(m.group(2))
        values.append(_clean_number(m.group(1), has_k))
    if not values:
        out["notes"].append("could not read any number")
        return out

    # ---- One number or a range? ----
    if len(values) == 1:
        v = values[0]
        before = low[:matches[0].start()].lower()
        after = low[matches[0].end():].lower()
        if "up to" in before or "maximum" in before:
            out["max"] = v
            out["notes"].append("upper figure only")
        elif before.strip().endswith("from") or re.search(r"\+\s*$", after) or "or more" in after:
            out["min"] = v
            out["notes"].append("lower figure only")
        elif "bonus" in low:
            out["min"] = v
            out["notes"].append("bonus mentioned")
        else:
            out["min"] = v
            out["max"] = v
            # A bare number with no period: only annual if it is big enough.
            if period == "unknown":
                if v >= 10000:
                    out["period"] = "year"
                    out["notes"].append("no period stated; treated as a year")
                else:
                    out["notes"].append("number too small to be an annual salary")
    else:
        # Two or more numbers: take the first two as a range.
        gap = low[matches[0].end():matches[1].start()]
        if not re.search(r"[-\u2013\u2014]|\bto\b|/", gap):
            out["notes"].append("range separator not recognised; read as a range anyway")
        out["min"] = values[0]
        out["max"] = values[1]

    # ---- Swap a backwards range, and say so. ----
    if out["min"] is not None and out["max"] is not None and out["min"] > out["max"]:
        out["min"], out["max"] = out["max"], out["min"]
        out["notes"].append("min and max were the wrong way round; swapped")

    # ---- Currency: pounds, or assumed pounds when no symbol is given. ----
    if "\u00a3" in raw:
        out["currency"] = "GBP"
    else:
        out["currency"] = "GBP"
        out["notes"].append("no currency symbol; assumed GBP")

    # ---- Annual figures. Real annual only when the advert said a year. ----
    if out["period"] == "year":
        out["annual_min"] = out["min"]
        out["annual_max"] = out["max"]
    elif out["period"] in ("month", "week", "day", "hour"):
        # These are ESTIMATES and are only ever put in the estimate fields.
        factor = {"month": MONTHS_PER_YEAR, "week": WEEKS_PER_YEAR,
                  "day": DAYS_PER_YEAR, "hour": HOURS_PER_YEAR}[out["period"]]
        if out["min"] is not None:
            out["estimate_annual_min"] = out["min"] * factor
        if out["max"] is not None:
            out["estimate_annual_max"] = out["max"] * factor
        out["notes"].append("annual figure is an estimate from a " + out["period"] + " rate")
    else:
        out["notes"].append("period unknown; no annual figure worked out")

    # ---- Trust: a number we read ourselves is "stated" unless flagged. ----
    if out["trust"] == "unknown":
        out["trust"] = "stated"
    return out


SAMPLES = [
    "\u00a330,000 - \u00a335,000",
    "\u00a330k-\u00a335k",
    "\u00a330,000 to \u00a335,000",
    "30000-35000",
    "\u00a345,500",
    "\u00a345k",
    "\u00a3180.00 - \u00a3220.00 per day",
    "\u00a312.50 per hour",
    "\u00a32,500 per month",
    "\u00a3500 per week",
    "\u00a323,000 per annum",
    "\u00a323,000 p.a.",
    "\u00a323,000 a year",
    "up to \u00a340,000",
    "from \u00a330,000",
    "\u00a330,000+",
    "\u00a330,000 plus bonus",
    "Competitive",
    "Negotiable",
    "DOE",
    "Attractive package",
    UNKNOWN,
    "",
    "\u00a323,000 (estimated)",
    "\u00a330,000 (unreliable)",
    "\u00a312 (period not stated; not an annual figure)",
    "9999",
    "10000",
    "\u20ac35,000",
    "$60,000",
]


def run_demo():
    print("PIECE 2.1 demo - salary parser on sample text")
    print("-" * 100)
    for s in SAMPLES:
        r = parse_salary(s)
        shown = s if s != "" else "(empty string)"
        print("IN : %-45s" % shown)
        print("     min=%s max=%s currency=%s period=%s trust=%s" % (
            r["min"], r["max"], r["currency"] or "(none)", r["period"], r["trust"]))
        print("     annual=%s..%s  estimate=%s..%s  notes=%s" % (
            r["annual_min"], r["annual_max"],
            r["estimate_annual_min"], r["estimate_annual_max"],
            "; ".join(r["notes"]) if r["notes"] else "none"))
        print("-" * 100)
    print("Done. %d samples." % len(SAMPLES))


def run_selftest():
    checks = []

    def ck(name, condition):
        checks.append((name, bool(condition)))

    r = parse_salary("\u00a330,000 - \u00a335,000")
    ck("range with dash: min", r["min"] == 30000.0)
    ck("range with dash: max", r["max"] == 35000.0)
    ck("range with dash: annual", r["annual_min"] == 30000.0 and r["annual_max"] == 35000.0)
    ck("range with dash: period", r["period"] == "year")

    r = parse_salary("\u00a330k-\u00a335k")
    ck("30k-35k", r["min"] == 30000.0 and r["max"] == 35000.0 and r["period"] == "year")

    r = parse_salary("\u00a330,000 to \u00a335,000")
    ck("'to' range", r["min"] == 30000.0 and r["max"] == 35000.0)

    r = parse_salary("30000-35000")
    ck("bare range, GBP assumed", r["min"] == 30000.0 and r["currency"] == "GBP")

    r = parse_salary("\u00a345,500")
    ck("single figure min=max", r["min"] == 45500.0 and r["max"] == 45500.0)
    ck("single figure annual", r["annual_max"] == 45500.0)

    r = parse_salary("\u00a345k")
    ck("45k", r["annual_max"] == 45000.0)

    r = parse_salary("\u00a3180.00 - \u00a3220.00 per day")
    ck("daily: period", r["period"] == "day")
    ck("daily: min kept", r["min"] == 180.0)
    ck("daily: annual NOT set", r["annual_min"] is None and r["annual_max"] is None)
    ck("daily: estimate", r["estimate_annual_min"] == 180.0 * DAYS_PER_YEAR
       and r["estimate_annual_max"] == 220.0 * DAYS_PER_YEAR)

    r = parse_salary("\u00a312.50 per hour")
    ck("hourly estimate", r["estimate_annual_min"] == 12.5 * HOURS_PER_YEAR and r["period"] == "hour")

    r = parse_salary("\u00a32,500 per month")
    ck("monthly estimate", r["estimate_annual_max"] == 2500.0 * MONTHS_PER_YEAR and r["period"] == "month")

    r = parse_salary("\u00a3500 per week")
    ck("weekly estimate", r["estimate_annual_min"] == 500.0 * WEEKS_PER_YEAR and r["period"] == "week")

    r = parse_salary("\u00a323,000 per annum")
    ck("per annum", r["period"] == "year" and r["annual_min"] == 23000.0)
    r = parse_salary("\u00a323,000 p.a.")
    ck("p.a.", r["period"] == "year" and r["annual_min"] == 23000.0)
    r = parse_salary("\u00a323,000 a year")
    ck("a year", r["period"] == "year" and r["annual_min"] == 23000.0)

    r = parse_salary("up to \u00a340,000")
    ck("up to: max only", r["max"] == 40000.0 and r["min"] is None)

    r = parse_salary("from \u00a330,000")
    ck("from: min only", r["min"] == 30000.0 and r["max"] is None)
    r = parse_salary("\u00a330,000+")
    ck("plus sign: min only", r["min"] == 30000.0 and r["max"] is None)

    r = parse_salary("\u00a330,000 plus bonus")
    ck("plus bonus: min", r["min"] == 30000.0)
    ck("plus bonus: note", "bonus mentioned" in r["notes"])

    for word in ("Competitive", "Negotiable", "DOE", "Attractive package", UNKNOWN, ""):
        r = parse_salary(word)
        ck("no number '%s'" % word, r["min"] is None and r["max"] is None and r["trust"] == "unknown")

    r = parse_salary("\u00a323,000 (estimated)")
    ck("(estimated) trust", r["trust"] == "estimated_by_source" and r["annual_min"] == 23000.0)

    r = parse_salary("\u00a330,000 (unreliable)")
    ck("(unreliable) trust", r["trust"] == "unreliable" and r["annual_min"] == 30000.0)

    r = parse_salary("\u00a312 (period not stated; not an annual figure)")
    ck("period not stated: no numbers", r["min"] is None and r["max"] is None)
    ck("period not stated: period", r["period"] == "unknown")
    ck("period not stated: trust", r["trust"] == "unreliable")
    ck("period not stated: no estimates", r["estimate_annual_max"] is None)

    r = parse_salary("9999")
    ck("9999 too small", r["period"] == "unknown" and r["annual_min"] is None
       and "number too small to be an annual salary" in r["notes"])
    r = parse_salary("10000")
    ck("10000 is annual", r["period"] == "year" and r["annual_min"] == 10000.0)

    r = parse_salary("\u20ac35,000")
    ck("euro: no numbers", r["min"] is None and r["currency"] == "" and "not GBP" in r["notes"])
    r = parse_salary("$60,000")
    ck("dollar: no numbers", r["min"] is None and r["currency"] == "")

    r = parse_salary("\u00a335,000 - \u00a330,000")
    ck("backwards range swapped", r["min"] == 30000.0 and r["max"] == 35000.0
       and "min and max were the wrong way round; swapped" in r["notes"])

    ck("all keys always present", set(parse_salary("x").keys()) == {
        "min", "max", "currency", "period", "annual_min", "annual_max",
        "estimate_annual_min", "estimate_annual_max", "trust", "notes"})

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
