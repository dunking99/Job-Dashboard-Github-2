"""
=====================================================================
PIECE 2.1  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Turn free-text salary into numbers, honestly
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python salary_parser.py --demo     |     python salary_parser.py --selftest
Depends on: nothing
=====================================================================
"""

# This is the whole piece. It does not import any other piece.
# Beginner note: the job is only "one salary string in, one honest dictionary out".

from __future__ import annotations

import re
import sys
import tempfile
from pathlib import Path

# Editable constants. Hourly and daily conversions are estimates only.
DAYS_PER_YEAR = 260
WEEKS_PER_YEAR = 52
MONTHS_PER_YEAR = 12
HOURS_PER_YEAR = 1950

UNKNOWN = "_unknown_"

RETURN_KEYS = (
    "min", "max", "currency", "period",
    "annual_min", "annual_max",
    "estimate_annual_min", "estimate_annual_max",
    "trust", "notes",
)

FACTORS = {
    "month": (MONTHS_PER_YEAR, "months"),
    "week": (WEEKS_PER_YEAR, "weeks"),
    "day": (DAYS_PER_YEAR, "days"),
    "hour": (HOURS_PER_YEAR, "hours"),
}

# Period words are checked in order. The first match wins.
PERIOD_PATTERNS = [
    ("year", [
        r"\bper\s+annum\b", r"\bp\.a\.(?=\W|$)", r"\bpa(?=\W|$)",
        r"\ba\s+year\b", r"\bper\s+year\b", r"\bannual(?:ly)?\b", r"\bannum\b",
    ]),
    ("month", [
        r"\bper\s+month\b", r"\bmonthly\b", r"\bpcm\b", r"\ba\s+month\b",
    ]),
    ("week", [
        r"\bper\s+week\b", r"\bweekly\b", r"\bpw\b", r"\ba\s+week\b",
    ]),
    ("day", [
        r"\bper\s+day\b", r"\bdaily\b", r"\bper\s+diem\b", r"\ba\s+day\b",
    ]),
    ("hour", [
        r"\bper\s+hour\b", r"\bhourly\b", r"\bph\b", r"\ba\s+hour\b",
    ]),
]

# 30 fake strings. There is no real job data and no personal data here.
DEMO_SALARIES = [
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
    "£45,000 (unreliable)",
    "£12 (period not stated; not an annual figure)",
    "9999",
    "10000",
    "€30,000 - €35,000",
    "$45,000",
]


def _blank():
    """Return every key, so callers never have to check if a key exists."""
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


def _add_note(result, note):
    """Keep short notes in a list, without repeating the same note."""
    if note not in result["notes"]:
        result["notes"].append(note)


def _period_from_text(text):
    """Find a stated period. Return an empty string when none is stated."""
    lowered = text.lower()
    for period, patterns in PERIOD_PATTERNS:
        for pattern in patterns:
            if re.search(pattern, lowered, re.IGNORECASE):
                return period
    return ""


def _extract_numbers(text):
    """Find numbers with optional pound sign, commas, decimals and k."""
    pattern = re.compile(r"£?\s*(\d[\d,]*(?:\.\d+)?)\s*([kK])?")
    found = []
    for match in pattern.finditer(text):
        value = float(match.group(1).replace(",", ""))
        if match.group(2):
            value *= 1000
        found.append({
            "value": value,
            "start": match.start(),
            "end": match.end(),
            "raw": match.group(0),
        })
    return found


def parse_salary(text) -> dict:
    """Pure function: one salary string in, one honest dictionary out."""
    result = _blank()
    source = "" if text is None else str(text).strip()

    # Empty text and the literal unknown token mean we could not tell.
    if source == "" or source == UNKNOWN:
        _add_note(result, "no salary number found")
        _add_note(result, "could not tell salary numbers")
        return result

    # Euro or dollar text is not treated as GBP, and no numbers are guessed.
    if re.search(r"[€$]|\b(?:EUR|USD|euro|dollar)\b", source, re.IGNORECASE):
        _add_note(result, "not GBP")
        _add_note(result, "could not tell salary numbers")
        return result

    # Source flags live at the end of the string in the sample data.
    flag_estimated = bool(re.search(r"\(\s*estimated\s*\)\s*$", source, re.IGNORECASE))
    flag_unreliable = bool(re.search(r"\(\s*unreliable\s*\)\s*$", source, re.IGNORECASE))
    flag_period_not_stated = bool(
        re.search(r"\(\s*period not stated[^)]*\)\s*$", source, re.IGNORECASE)
    )
    cleaned = re.sub(
        r"\((?:estimated|unreliable|period not stated[^)]*)\)\s*$",
        "", source, flags=re.IGNORECASE,
    ).strip()

    if cleaned == "" or cleaned == UNKNOWN:
        _add_note(result, "no salary number found")
        _add_note(result, "could not tell salary numbers")
        return result

    has_gbp = bool(re.search(r"£|\bGBP\b", cleaned, re.IGNORECASE))
    if has_gbp:
        result["currency"] = "GBP"

    numbers = _extract_numbers(cleaned)
    if not numbers:
        _add_note(result, "no salary number found")
        _add_note(result, "could not tell salary numbers")
        return result

    # A number was stated. Flags below can still lower the trust label.
    result["trust"] = "stated"
    if not has_gbp:
        _add_note(result, "currency not stated; numbers kept")
        _add_note(result, "could not tell currency")

    lowered = cleaned.lower()

    if len(numbers) >= 2:
        separator = cleaned[numbers[0]["end"]:numbers[1]["start"]]
        is_range = bool(re.search(r"[-–—]|\bto\b", separator, re.IGNORECASE)) or (
            bool(re.search(r"\bto\b", lowered, re.IGNORECASE))
            and not bool(re.search(r"\bup\s+to\b", lowered, re.IGNORECASE))
        )
        if is_range:
            result["min"] = numbers[0]["value"]
            result["max"] = numbers[1]["value"]
            if len(numbers) > 2:
                _add_note(result, "extra numbers ignored")
        else:
            values = [item["value"] for item in numbers]
            result["min"] = min(values)
            result["max"] = max(values)
            _add_note(result, "two numbers without a clear separator; used lowest and highest")
    else:
        value = numbers[0]["value"]
        if re.search(r"\bup\s+to\b", lowered, re.IGNORECASE):
            result["max"] = value
            _add_note(result, "maximum only")
        elif (
            re.search(r"\bfrom\b", lowered, re.IGNORECASE)
            or re.search(r"\+\s*$", cleaned)
            or re.search(r"\bplus\s+bonus\b", lowered, re.IGNORECASE)
        ):
            result["min"] = value
            if re.search(r"\bplus\s+bonus\b", lowered, re.IGNORECASE):
                _add_note(result, "bonus mentioned")
            else:
                _add_note(result, "minimum only")
        else:
            result["min"] = value
            result["max"] = value

    # A reversed range is flagged and swapped, never deleted.
    if result["min"] is not None and result["max"] is not None and result["min"] > result["max"]:
        result["min"], result["max"] = result["max"], result["min"]
        _add_note(result, "range endpoints swapped")

    if flag_estimated:
        result["trust"] = "estimated_by_source"
        _add_note(result, "source says estimated")
    if flag_unreliable:
        result["trust"] = "unreliable"
        _add_note(result, "source flagged unreliable")
    if flag_period_not_stated:
        result["trust"] = "unreliable"
        _add_note(result, "period not stated; no annual figure")

    if flag_period_not_stated:
        result["period"] = "unknown"
        _add_note(result, "could not tell period")
    else:
        stated_period = _period_from_text(cleaned)
        if stated_period:
            result["period"] = stated_period
        else:
            present = [value for value in (result["min"], result["max"]) if value is not None]
            low = min(present) if present else None
            if low is not None and low >= 10000:
                result["period"] = "year"
                _add_note(result, "no period stated; treated as annual by the 10,000 rule")
            else:
                result["period"] = "unknown"
                _add_note(result, "number too small to be an annual salary")
                _add_note(result, "could not tell period")

    # Only a true year goes into annual_*. Other periods go into estimate_annual_*.
    if result["period"] == "year":
        result["annual_min"] = result["min"]
        result["annual_max"] = result["max"]
        _add_note(result, "annual figure")
    elif result["period"] in FACTORS:
        factor, unit = FACTORS[result["period"]]
        if result["min"] is not None:
            result["estimate_annual_min"] = result["min"] * factor
        if result["max"] is not None:
            result["estimate_annual_max"] = result["max"] * factor
        _add_note(result, f"annual estimate uses {factor} {unit} per year")
        _add_note(result, "estimate only; not a stated annual salary")
    else:
        _add_note(result, "no annual or estimate numbers")

    return result


def _short(value):
    """Print None and whole-number floats in a boring, readable way."""
    if value is None:
        return "None"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def demo():
    """Create tiny fake sample data next to this script, then show the table."""
    print("PIECE 2.1 | CHAPTER 2 | Turn free-text salary into numbers, honestly")
    print("Demo mode: 30 fake salary strings. No real data.")
    script_folder = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="salary_parser_demo_", dir=str(script_folder)) as folder:
        sample_path = Path(folder) / "salary_samples.txt"
        sample_path.write_text("\n".join(DEMO_SALARIES) + "\n", encoding="utf-8")
        samples = sample_path.read_text(encoding="utf-8").splitlines()
        print(f"Temporary sample file: {sample_path}")
        print(f"Sample rows read: {len(samples)}")
        header = (
            f"{'#':>2} | {'sample':<44} | {'min':>10} | {'max':>10} | {'cur':>3} | "
            f"{'period':>7} | {'annual_min':>11} | {'annual_max':>11} | "
            f"{'est_min':>10} | {'est_max':>10} | {'trust':<20} | notes"
        )
        print(header)
        print("-" * len(header))
        for index, text in enumerate(samples, 1):
            item = parse_salary(text)
            row = (
                f"{index:>2} | {text!r:<44} | {_short(item['min']):>10} | "
                f"{_short(item['max']):>10} | {item['currency']:>3} | "
                f"{item['period']:>7} | {_short(item['annual_min']):>11} | "
                f"{_short(item['annual_max']):>11} | "
                f"{_short(item['estimate_annual_min']):>10} | "
                f"{_short(item['estimate_annual_max']):>10} | "
                f"{item['trust']:<20} | {'; '.join(item['notes'])}"
            )
            print(row)
        print("Temporary folder and sample file removed automatically.")


def run_selftest():
    """Run plain assert checks. Return how many checks ran."""
    checks = 0

    def check(name, condition):
        nonlocal checks
        checks += 1
        assert condition, name

    def near(first, second):
        if first is None or second is None:
            return first is second
        return abs(float(first) - float(second)) < 1e-6

    item = parse_salary("£30,000 - £35,000")
    check("all keys present", all(key in item for key in RETURN_KEYS))
    check(
        "£30,000 - £35,000",
        near(item["min"], 30000) and near(item["max"], 35000)
        and item["currency"] == "GBP" and item["period"] == "year"
        and near(item["annual_min"], 30000) and near(item["annual_max"], 35000)
        and item["trust"] == "stated",
    )

    item = parse_salary("£30k-£35k")
    check("£30k-£35k", near(item["min"], 30000) and near(item["max"], 35000) and item["period"] == "year")
    item = parse_salary("£30,000 to £35,000")
    check("£30,000 to £35,000", near(item["min"], 30000) and near(item["max"], 35000) and item["period"] == "year")
    item = parse_salary("30000-35000")
    check("30000-35000", near(item["min"], 30000) and near(item["max"], 35000) and item["period"] == "year" and item["currency"] == "")
    item = parse_salary("£45,500")
    check("£45,500", near(item["min"], 45500) and near(item["max"], 45500) and near(item["annual_min"], 45500) and near(item["annual_max"], 45500))
    item = parse_salary("£45k")
    check("£45k", near(item["min"], 45000) and near(item["max"], 45000) and item["period"] == "year")

    item = parse_salary("£180.00 - £220.00 per day")
    check("per day range", near(item["min"], 180) and near(item["max"], 220) and item["period"] == "day" and item["annual_min"] is None and near(item["estimate_annual_min"], 46800) and near(item["estimate_annual_max"], 57200))
    item = parse_salary("£12.50 per hour")
    check("per hour", item["period"] == "hour" and near(item["estimate_annual_min"], 24375) and near(item["estimate_annual_max"], 24375))
    item = parse_salary("£2,500 per month")
    check("per month", item["period"] == "month" and near(item["estimate_annual_min"], 30000) and near(item["estimate_annual_max"], 30000))
    item = parse_salary("£500 per week")
    check("per week", item["period"] == "week" and near(item["estimate_annual_min"], 26000) and near(item["estimate_annual_max"], 26000))
    item = parse_salary("£23,000 per annum")
    check("per annum", item["period"] == "year" and near(item["annual_min"], 23000) and near(item["annual_max"], 23000))
    item = parse_salary("£23,000 p.a.")
    check("p.a.", item["period"] == "year" and near(item["annual_min"], 23000))
    item = parse_salary("£23,000 a year")
    check("a year", item["period"] == "year" and near(item["annual_min"], 23000))

    item = parse_salary("up to £40,000")
    check("up to", item["min"] is None and near(item["max"], 40000) and item["annual_min"] is None and near(item["annual_max"], 40000))
    item = parse_salary("from £30,000")
    check("from", near(item["min"], 30000) and item["max"] is None and near(item["annual_min"], 30000) and item["annual_max"] is None)
    item = parse_salary("£30,000+")
    check("plus sign", near(item["min"], 30000) and item["max"] is None and item["period"] == "year")
    item = parse_salary("£30,000 plus bonus")
    check("plus bonus", near(item["min"], 30000) and item["max"] is None and "bonus mentioned" in item["notes"])

    for phrase in ("Competitive", "Negotiable", "DOE", "Attractive package"):
        item = parse_salary(phrase)
        check(phrase, item["min"] is None and item["max"] is None and item["trust"] == "unknown")

    item = parse_salary("_unknown_")
    check("_unknown_", item["min"] is None and item["max"] is None and item["trust"] == "unknown")
    item = parse_salary("")
    check("empty string", item["min"] is None and item["max"] is None and item["trust"] == "unknown")

    item = parse_salary("£23,000 (estimated)")
    check("estimated flag", item["trust"] == "estimated_by_source" and item["period"] == "year" and near(item["annual_min"], 23000))
    item = parse_salary("£45,000 (unreliable)")
    check("unreliable flag", item["trust"] == "unreliable" and item["period"] == "year" and near(item["annual_min"], 45000))
    item = parse_salary("£12 (period not stated; not an annual figure)")
    check("period not stated flag", item["period"] == "unknown" and item["trust"] == "unreliable" and item["annual_min"] is None and item["estimate_annual_min"] is None and "no annual or estimate numbers" in item["notes"])

    item = parse_salary("9999")
    check("9999 boundary", item["period"] == "unknown" and item["annual_min"] is None and "number too small to be an annual salary" in item["notes"])
    item = parse_salary("10000")
    check("10000 boundary", item["period"] == "year" and near(item["annual_min"], 10000))

    item = parse_salary("€30,000 - €35,000")
    check("euro range", item["currency"] == "" and item["min"] is None and item["max"] is None and item["trust"] == "unknown" and "not GBP" in item["notes"])
    item = parse_salary("$45,000")
    check("dollar", item["currency"] == "" and item["min"] is None and "not GBP" in item["notes"])

    item = parse_salary("£40,000 - £30,000")
    check("swapped range", near(item["min"], 30000) and near(item["max"], 40000) and "range endpoints swapped" in item["notes"])
    item = parse_salary("£12")
    check("bare 12", item["period"] == "unknown" and item["annual_min"] is None)
    item = parse_salary("£30,000 - £35,000 per month")
    check("range per month", item["period"] == "month" and near(item["estimate_annual_min"], 360000) and near(item["estimate_annual_max"], 420000))
    item = parse_salary("£23,000 pa")
    check("pa abbreviation", item["period"] == "year" and near(item["annual_min"], 23000))
    item = parse_salary("£500 pw")
    check("pw abbreviation", item["period"] == "week" and near(item["estimate_annual_min"], 26000))
    check("same input same result", parse_salary("£45,500") == parse_salary("£45,500"))
    item = parse_salary("")
    check("all keys present on empty string", all(key in item for key in RETURN_KEYS))

    return checks


def main():
    args = sys.argv[1:]
    if args == ["--demo"]:
        demo()
    elif args == ["--selftest"]:
        try:
            count = run_selftest()
        except AssertionError as exc:
            print(f"SELFTEST FAILED: {exc}")
            sys.exit(1)
        except Exception as exc:
            print(f"SELFTEST FAILED: unexpected error: {exc}")
            sys.exit(1)
        print(f"SELFTEST PASSED ({count} checks)")
    else:
        print("Usage:")
        print("  python salary_parser.py --demo")
        print("  python salary_parser.py --selftest")


if __name__ == "__main__":
    main()
  