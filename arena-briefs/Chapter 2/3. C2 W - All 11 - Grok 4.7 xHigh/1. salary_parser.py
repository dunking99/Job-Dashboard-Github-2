"""
=====================================================================
PIECE 2.1  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Turn free-text salary into numbers, honestly
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python salary_parser.py --demo     |     python salary_parser.py --selftest
Depends on: nothing
=====================================================================

What this piece does: reads one salary string and turns it into numbers,
plus a plain note about how much to trust those numbers.

What it deliberately does NOT do: it does not look at jobs, websites,
profiles, or databases. It does not guess a pay period. It does not
invent a salary for words like "Competitive".
"""

# Standard library only. No extra install.
import re
import sys

# ---------------------------------------------------------------------------
# Editable constants. Hourly and daily conversions are ESTIMATES only.
# They are never written into the true annual fields.
# ---------------------------------------------------------------------------
DAYS_PER_YEAR = 260
WEEKS_PER_YEAR = 52
MONTHS_PER_YEAR = 12
HOURS_PER_YEAR = 1950  # 37.5 hours x 52 weeks

# A bare number with no period is treated as a yearly salary only at or
# above this line. Below it, we refuse to guess.
ANNUAL_BARE_MINIMUM = 10000

# Words that mean "no number was given". Never turn these into a figure.
UNKNOWN_PHRASES = (
    "competitive",
    "negotiable",
    "doe",
    "dependent on experience",
    "attractive package",
    "salary negotiable",
)

# How many times to multiply a non-yearly figure to ESTIMATE a year.
# Used only for estimate_annual_* fields.
PERIOD_MULTIPLIER = {
    "year": 1,
    "month": MONTHS_PER_YEAR,
    "week": WEEKS_PER_YEAR,
    "day": DAYS_PER_YEAR,
    "hour": HOURS_PER_YEAR,
}

# Pulls numbers like 30000, 30,000, 180.00, 45k, optionally with a pound sign.
NUMBER_RE = re.compile(
    r"(?:£\s*)?(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s*([kK])?"
)

PERIOD_PATTERNS = (
    ("hour", re.compile(r"per\s*hour|\ban\s+hour\b|\bhourly\b|/hour|\bp\.?\s*h\.?\b", re.I)),
    ("day", re.compile(r"per\s*day|\ba\s+day\b|\bdaily\b|/day|\bp\.?\s*d\.?\b", re.I)),
    ("week", re.compile(r"per\s*week|\ba\s+week\b|\bweekly\b|/week|\bp\.?\s*w\.?\b", re.I)),
    ("month", re.compile(r"per\s*month|\ba\s+month\b|\bmonthly\b|/month|\bp\.?\s*m\.?\b", re.I)),
    ("year", re.compile(
        r"per\s*annum|\bp\.?\s*a\.?\b|\bannually\b|\bannual\b|\ba\s+year\b|\bper\s+year\b|\bpa\b",
        re.I,
    )),
)

NON_GBP_RE = re.compile(r"[€$]|\bUSD\b|\bEUR\b|\beuros?\b|\bdollars?\b", re.I)
GBP_RE = re.compile(r"£|\bGBP\b|\bpounds?\b", re.I)


def _empty_result():
    """Every call returns the same keys, even when we learn nothing."""
    return {
        "min": None,
        "max": None,
        "currency": "",
        "period": "unknown",
        "annual_min": None,
        "annual_max": None,
        "estimate_annual_min": None,
        "estimate_annual_max": None,
        "trust": "unknown",
        "notes": [],
    }


def _add(notes, message):
    """Add a short note once, keeping the order we discovered things."""
    if message not in notes:
        notes.append(message)


def _strip_flags(text, notes):
    """
    Source feeds sometimes glue a trust flag onto the end of the salary.
    We record the flag and remove it so the rest can be read normally.
    Unreliable wins over estimated if both are present.
    Returns (cleaned_text, trust_flag or None, period_blocked).
    """
    trust_flag = None
    period_blocked = False
    cleaned = text

    # The period flag is specific: do not invent a yearly figure from it.
    if re.search(r"\(period not stated; not an annual figure\)", cleaned, re.I):
        period_blocked = True
        trust_flag = "unreliable"
        _add(notes, "flag: period not stated; not an annual figure")
        cleaned = re.sub(
            r"\(period not stated; not an annual figure\)",
            " ",
            cleaned,
            flags=re.I,
        )

    if re.search(r"\(unreliable\)", cleaned, re.I):
        trust_flag = "unreliable"
        _add(notes, "flag: unreliable")
        cleaned = re.sub(r"\(unreliable\)", " ", cleaned, flags=re.I)

    if re.search(r"\(estimated\)", cleaned, re.I):
        # Do not downgrade a stronger unreliable flag.
        if trust_flag != "unreliable":
            trust_flag = "estimated_by_source"
        _add(notes, "flag: estimated")
        cleaned = re.sub(r"\(estimated\)", " ", cleaned, flags=re.I)

    cleaned = re.sub(r"\s+", " ", cleaned).strip(" \t-;,")
    return cleaned, trust_flag, period_blocked


def _detect_period(text):
    """Return a period name, or None if the text never states one."""
    for name, pattern in PERIOD_PATTERNS:
        if pattern.search(text):
            return name
    return None


def _extract_numbers(text):
    """Return the numbers written in the text, in order. 'k' means thousands."""
    found = []
    for match in NUMBER_RE.finditer(text):
        whole = match.group(1).replace(",", "")
        decimals = match.group(2)
        kilo = match.group(3)
        value = float(whole + (("." + decimals) if decimals else ""))
        if kilo:
            value = value * 1000.0
        found.append(value)
    return found


def _apply_annual_fields(result):
    """
    Fill annual_* only for a true yearly period.
    Fill estimate_annual_* only for month/week/day/hour.
    Never convert period 'unknown'.
    """
    period = result["period"]
    if period == "year":
        result["annual_min"] = result["min"]
        result["annual_max"] = result["max"]
        return
    if period in ("month", "week", "day", "hour"):
        multiplier = PERIOD_MULTIPLIER[period]
        if result["min"] is not None:
            result["estimate_annual_min"] = round(result["min"] * multiplier, 2)
        if result["max"] is not None:
            result["estimate_annual_max"] = round(result["max"] * multiplier, 2)
        _add(
            result["notes"],
            "annual figure is an estimate from %s using %s" % (period, int(multiplier)),
        )


def parse_salary(text):
    """
    Turn one free-text salary into a dict of numbers and trust.

    Unknown stays unknown. This function never guesses a period, and it
    never turns 'Competitive' (or similar words) into a number.
    """
    result = _empty_result()
    notes = result["notes"]

    if text is None:
        text = ""
    original = str(text).strip()

    if original == "" or original.casefold() == "_unknown_":
        _add(notes, "empty or unknown salary text")
        return result

    cleaned, trust_flag, period_blocked = _strip_flags(original, notes)

    # Foreign currency: do not pretend it is pounds, and do not keep the numbers.
    has_gbp = GBP_RE.search(cleaned) is not None
    has_other = NON_GBP_RE.search(cleaned) is not None
    if has_other and not has_gbp:
        result["currency"] = ""
        result["trust"] = "unknown"
        _add(notes, "not GBP")
        return result
    if has_other and has_gbp:
        result["currency"] = ""
        result["trust"] = "unknown"
        _add(notes, "not GBP")
        _add(notes, "mixed currency symbols")
        return result

    # A phrase with no digits means the employer did not state a figure.
    lowered = cleaned.casefold()
    has_digit = re.search(r"\d", cleaned) is not None
    if not has_digit:
        for phrase in UNKNOWN_PHRASES:
            if re.search(r"\b" + re.escape(phrase) + r"\b", lowered, re.I):
                _add(notes, "no figure stated (%s)" % phrase)
                return result
        _add(notes, "no figure found")
        return result

    if has_gbp:
        result["currency"] = "GBP"
    else:
        result["currency"] = ""
        _add(notes, "no currency symbol")

    if re.search(r"\b(plus\s+bonus|bonus|ote)\b", cleaned, re.I):
        _add(notes, "bonus mentioned")

    numbers = _extract_numbers(cleaned)
    if not numbers:
        _add(notes, "no figure found")
        return result

    up_to = re.search(r"\bup to\b", cleaned, re.I) is not None
    from_min = re.search(r"\bfrom\b", cleaned, re.I) is not None
    trailing_plus = re.search(r"\d\s*[kK]?\s*\+", cleaned) is not None

    if len(numbers) >= 2:
        low = numbers[0]
        high = numbers[1]
        if low > high:
            low, high = high, low
            _add(notes, "range swapped because min was greater than max")
        result["min"] = low
        result["max"] = high
    elif up_to:
        result["min"] = None
        result["max"] = numbers[0]
        _add(notes, "upper bound only")
    elif from_min or trailing_plus:
        result["min"] = numbers[0]
        result["max"] = None
        _add(notes, "lower bound only")
    else:
        # One stated figure, including "£30,000 plus bonus".
        result["min"] = numbers[0]
        result["max"] = numbers[0]

    if period_blocked:
        # The source told us not to treat this as a yearly figure.
        result["period"] = "unknown"
        result["trust"] = "unreliable"
        result["annual_min"] = None
        result["annual_max"] = None
        result["estimate_annual_min"] = None
        result["estimate_annual_max"] = None
        return result

    stated_period = _detect_period(cleaned)
    if stated_period:
        result["period"] = stated_period
    else:
        # No period word. Only a large bare number may be treated as yearly.
        representative = result["max"] if result["max"] is not None else result["min"]
        if representative is not None and representative >= ANNUAL_BARE_MINIMUM:
            result["period"] = "year"
            _add(notes, "no period stated; treated as annual because number is 10,000 or more")
        else:
            result["period"] = "unknown"
            _add(notes, "number too small to be an annual salary")

    if trust_flag:
        result["trust"] = trust_flag
    else:
        result["trust"] = "stated"

    # The period-not-stated flag already returned. Do not convert 'unknown'.
    if result["period"] != "unknown":
        _apply_annual_fields(result)
    return result


def _fmt(value):
    """Short text for the demo table. None stays visible as a blank dash."""
    if value is None:
        return "-"
    if isinstance(value, float) and value == int(value):
        return str(int(value))
    return str(value)


def _print_assumptions():
    print("")
    print("Assumptions:")
    print("- No pound sign means currency is left blank. Numbers are still read.")
    print("- A single figure such as 45500 sets both min and max to that figure.")
    print("- 'plus bonus' keeps the base figure and adds a note. It is not an open range.")
    print("- 'from' and a trailing + are lower bound only. 'up to' is upper bound only.")
    print("- If both unreliable and estimated flags appear, unreliable wins.")
    print("- A bare number of 10000 or more, with no period, is treated as yearly.")
    print("- A bare number under 10000 is kept as min/max but not converted.")
    print("- estimate_annual_* is rounded to 2 decimal places.")


def run_demo():
    """Print 30 sample strings and what the parser made of each one."""
    samples = [
        "£30,000 - £35,000",
        "£30k-£35k",
        "£30,000 to £35,000",
        "30000-35000",
        "£45,500",
        "£45k",
        "£180.00 - £220.00 per day",
        "£12.50 per hour",
        "£2,500 per month",
        "£500 per week",
        "£23,000 per annum",
        "£23,000 p.a.",
        "£23,000 a year",
        "up to £40,000",
        "from £30,000",
        "£30,000+",
        "£30,000 plus bonus",
        "Competitive",
        "Negotiable",
        "DOE",
        "Attractive package",
        "_unknown_",
        "",
        "£23,000 (estimated)",
        "£23,000 (unreliable)",
        "£12 (period not stated; not an annual figure)",
        "£9,999",
        "£10,000",
        "$80,000",
        "£35,000 - £30,000",
    ]
    print("PIECE 2.1 demo - salary parser")
    print("30 sample strings. Dash means no number.")
    print("")
    header = "%-42s %8s %8s %-8s %-22s %s" % (
        "TEXT", "MIN", "MAX", "PERIOD", "TRUST", "ANNUAL OR ESTIMATE",
    )
    print(header)
    print("-" * len(header))
    for sample in samples:
        parsed = parse_salary(sample)
        shown = sample if sample else "(empty)"
        if len(shown) > 42:
            shown = shown[:39] + "..."
        if parsed["period"] == "year":
            extra = "%s-%s" % (_fmt(parsed["annual_min"]), _fmt(parsed["annual_max"]))
        elif parsed["estimate_annual_min"] is not None or parsed["estimate_annual_max"] is not None:
            extra = "est %s-%s" % (
                _fmt(parsed["estimate_annual_min"]),
                _fmt(parsed["estimate_annual_max"]),
            )
        else:
            extra = "-"
        print("%-42s %8s %8s %-8s %-22s %s" % (
            shown,
            _fmt(parsed["min"]),
            _fmt(parsed["max"]),
            parsed["period"],
            parsed["trust"],
            extra,
        ))
    _print_assumptions()


def run_selftest():
    """Plain asserts. Prints SELFTEST PASSED or the first check that failed."""
    try:
        parsed = parse_salary("£30,000 - £35,000")
        assert parsed["min"] == 30000 and parsed["max"] == 35000, "range with commas"
        assert parsed["currency"] == "GBP" and parsed["period"] == "year", "range currency and period"
        assert parsed["annual_min"] == 30000 and parsed["annual_max"] == 35000, "range annual"
        assert parsed["trust"] == "stated", "range trust"
        assert parsed["estimate_annual_min"] is None, "true annual is not an estimate"

        parsed = parse_salary("£30k-£35k")
        assert parsed["min"] == 30000 and parsed["max"] == 35000, "k range"

        parsed = parse_salary("£30,000 to £35,000")
        assert parsed["min"] == 30000 and parsed["max"] == 35000, "to range"

        parsed = parse_salary("30000-35000")
        assert parsed["min"] == 30000 and parsed["max"] == 35000, "bare range numbers"
        assert parsed["currency"] == "", "bare range has no currency symbol"
        assert "no currency symbol" in parsed["notes"], "bare range note"

        parsed = parse_salary("£45,500")
        assert parsed["min"] == 45500 and parsed["max"] == 45500, "single figure"
        assert parsed["annual_min"] == 45500, "single figure annual"

        parsed = parse_salary("£45k")
        assert parsed["min"] == 45000 and parsed["period"] == "year", "45k"

        parsed = parse_salary("£180.00 - £220.00 per day")
        assert parsed["min"] == 180 and parsed["max"] == 220, "day rate numbers"
        assert parsed["period"] == "day", "day period"
        assert parsed["annual_min"] is None and parsed["annual_max"] is None, "day is not true annual"
        assert parsed["estimate_annual_min"] == 180 * DAYS_PER_YEAR, "day estimate min"
        assert parsed["estimate_annual_max"] == 220 * DAYS_PER_YEAR, "day estimate max"

        parsed = parse_salary("£12.50 per hour")
        assert parsed["period"] == "hour", "hour period"
        assert parsed["min"] == 12.5, "hour number"
        assert parsed["annual_min"] is None, "hour is not true annual"
        assert parsed["estimate_annual_min"] == round(12.5 * HOURS_PER_YEAR, 2), "hour estimate"

        parsed = parse_salary("£2,500 per month")
        assert parsed["period"] == "month", "month period"
        assert parsed["estimate_annual_min"] == 2500 * MONTHS_PER_YEAR, "month estimate"
        assert parsed["annual_min"] is None, "month is not true annual"

        parsed = parse_salary("£500 per week")
        assert parsed["period"] == "week", "week period"
        assert parsed["estimate_annual_min"] == 500 * WEEKS_PER_YEAR, "week estimate"

        parsed = parse_salary("£23,000 per annum")
        assert parsed["period"] == "year" and parsed["annual_min"] == 23000, "per annum"

        parsed = parse_salary("£23,000 p.a.")
        assert parsed["period"] == "year" and parsed["annual_min"] == 23000, "p.a."

        parsed = parse_salary("£23,000 a year")
        assert parsed["period"] == "year" and parsed["annual_min"] == 23000, "a year"

        parsed = parse_salary("up to £40,000")
        assert parsed["min"] is None and parsed["max"] == 40000, "up to is max only"
        assert parsed["annual_min"] is None and parsed["annual_max"] == 40000, "up to annual"

        parsed = parse_salary("from £30,000")
        assert parsed["min"] == 30000 and parsed["max"] is None, "from is min only"
        assert parsed["annual_min"] == 30000 and parsed["annual_max"] is None, "from annual"

        parsed = parse_salary("£30,000+")
        assert parsed["min"] == 30000 and parsed["max"] is None, "plus is min only"

        parsed = parse_salary("£30,000 plus bonus")
        assert parsed["min"] == 30000, "plus bonus min"
        assert "bonus mentioned" in parsed["notes"], "bonus note"

        for phrase in ("Competitive", "Negotiable", "DOE", "Attractive package", "_unknown_", ""):
            parsed = parse_salary(phrase)
            assert parsed["min"] is None and parsed["max"] is None, "no number for %r" % phrase
            assert parsed["trust"] == "unknown", "unknown trust for %r" % phrase
            assert parsed["annual_min"] is None and parsed["estimate_annual_min"] is None, "no annual for %r" % phrase

        parsed = parse_salary("£23,000 (estimated)")
        assert parsed["trust"] == "estimated_by_source", "estimated flag"
        assert parsed["annual_min"] == 23000, "estimated still has a stated annual figure"

        parsed = parse_salary("£23,000 (unreliable)")
        assert parsed["trust"] == "unreliable", "unreliable flag"
        assert parsed["min"] == 23000, "unreliable still records the written number"

        parsed = parse_salary("£12 (period not stated; not an annual figure)")
        assert parsed["period"] == "unknown", "period flag forces unknown period"
        assert parsed["trust"] == "unreliable", "period flag trust"
        assert parsed["annual_min"] is None and parsed["annual_max"] is None, "period flag blocks annual"
        assert parsed["estimate_annual_min"] is None and parsed["estimate_annual_max"] is None, "period flag blocks estimate"

        parsed = parse_salary("£9,999")
        assert parsed["period"] == "unknown", "9999 is not annual"
        assert parsed["annual_min"] is None and parsed["estimate_annual_min"] is None, "9999 not converted"
        assert "number too small to be an annual salary" in parsed["notes"], "9999 note"

        parsed = parse_salary("9999")
        assert parsed["period"] == "unknown", "bare 9999 period"
        assert parsed["annual_min"] is None, "bare 9999 not converted"

        parsed = parse_salary("£10,000")
        assert parsed["period"] == "year" and parsed["annual_min"] == 10000, "10000 is annual"

        parsed = parse_salary("10000")
        assert parsed["period"] == "year" and parsed["min"] == 10000, "bare 10000 is annual"

        parsed = parse_salary("$80,000")
        assert parsed["currency"] == "" and parsed["min"] is None and parsed["max"] is None, "dollar drops numbers"
        assert "not GBP" in parsed["notes"], "dollar note"

        parsed = parse_salary("€40,000")
        assert parsed["min"] is None and "not GBP" in parsed["notes"], "euro drops numbers"

        parsed = parse_salary("£35,000 - £30,000")
        assert parsed["min"] == 30000 and parsed["max"] == 35000, "swapped range"
        assert "range swapped because min was greater than max" in parsed["notes"], "swap note"

        # Same input, same output. Keys always present.
        again = parse_salary("£35,000 - £30,000")
        assert again == parsed, "same input gives the same result"
        for key in (
            "min", "max", "currency", "period", "annual_min", "annual_max",
            "estimate_annual_min", "estimate_annual_max", "trust", "notes",
        ):
            assert key in parsed, "missing key %s" % key

        assert parse_salary("Competitive")["min"] is None, "competitive is not a number"
    except AssertionError as error:
        print("SELFTEST FAILED: " + str(error))
        sys.exit(1)
    print("SELFTEST PASSED")


def main():
    if "--selftest" in sys.argv:
        run_selftest()
    elif "--demo" in sys.argv:
        run_demo()
    else:
        print("PIECE 2.1 salary parser. This file is one stand-alone piece, not an app.")
        print("Demo:      python salary_parser.py --demo")
        print("Self-test: python salary_parser.py --selftest")


if __name__ == "__main__":
    main()
