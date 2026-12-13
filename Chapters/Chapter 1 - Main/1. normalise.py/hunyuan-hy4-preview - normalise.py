"""
=====================================================================
PIECE 1.1  -  CHAPTER 1: FINDING
REQUIREMENT: Clean company / title / location text so two copies of the same job look the same
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python normalise.py --demo     |     python normalise.py --selftest
Depends on: nothing
=====================================================================
"""
# Beginner note: this file has NO database, NO website calls and NO other pieces.
# It is six small text-cleaning functions, plus a demo and a self-test.
# It never fills in a missing value: unknown text becomes "" or stays "_unknown_".

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import tempfile
from pathlib import Path

UNKNOWN = "_unknown_"
MAX_CHARS = 500  # Cut very long strings here, so bad data cannot slow us down.

# About 40 UK cities / regions. Only these words may be removed after a trailing
# dash in a job title. "New York" is deliberately NOT in this list.
UK_PLACES = (
    "london", "manchester", "birmingham", "edinburgh", "glasgow", "cardiff",
    "belfast", "bristol", "leeds", "liverpool", "sheffield", "nottingham",
    "newcastle", "oxford", "cambridge", "reading", "brighton", "bath", "york",
    "exeter", "plymouth", "southampton", "portsmouth", "coventry", "derby",
    "leicester", "hull", "norwich", "swansea", "aberdeen", "dundee", "guildford",
    "canary wharf", "milton keynes", "croydon", "watford", "scotland", "wales",
    "northern ireland", "yorkshire", "west midlands", "uk wide", "essex",
    "kent", "surrey", "remote", "hybrid", "nationwide",
)
UK_PLACE_WORDS = {word for place in UK_PLACES for word in place.split()}
PLACE_FILLER_WORDS = {
    "and", "or", "the", "of", "north", "south", "east", "west",
    "central", "office", "based", "flexible",
}
COUNTRY_WORDS = {"uk", "united kingdom", "england", "scotland", "wales", "northern ireland"}

# Endings that carry no meaning when comparing two company names.
# "bank" is NOT here: for "Barclays Bank" it might matter.
LEGAL_ENDINGS = frozenset({
    "ltd", "limited", "plc", "llp", "llc", "inc", "incorporated", "corp",
    "corporation", "co", "uk", "group", "holdings",
})


def _base(value) -> str:
    """Turn None, empty text and the literal _unknown_ into an empty string."""
    if value is None:
        return ""
    text = value if isinstance(value, str) else str(value)
    if text.strip() == UNKNOWN:
        return ""
    return text[:MAX_CHARS]


def _clean_words(text: str) -> str:
    """Lowercase, turn punctuation into spaces, collapse spaces. Keeps accents."""
    text = html.unescape(text).lower()
    text = text.replace("&", " and ")
    text = re.sub(r"[^\w\s]", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip()


def norm_place(text) -> str:
    """'London, United Kingdom' -> 'london'. No guessing: unknown -> ''."""
    base = _base(text)
    if not base:
        return ""
    s = html.unescape(base).lower()
    for phrase in ("united kingdom", "city of", "greater", "uk", "england"):
        s = re.sub(r"\b" + re.escape(phrase) + r"\b", " ", s)
    s = re.sub(r"[^\w\s]", " ", s, flags=re.UNICODE)
    return re.sub(r"\s+", " ", s).strip()


def _is_uk_place_phrase(candidate: str) -> bool:
    """True only when the whole dash-part is made of known UK place words."""
    raw = html.unescape(candidate).strip().lower()
    if raw in COUNTRY_WORDS:
        return True
    cleaned = norm_place(candidate)
    if not cleaned:
        return False
    words = cleaned.split()
    if not any(word in UK_PLACE_WORDS for word in words):
        return False
    return all(word in UK_PLACE_WORDS or word in PLACE_FILLER_WORDS for word in words)


def norm_company(text) -> str:
    """Lowercase, & -> and, drop punctuation and legal endings. Unknown -> ''."""
    base = _base(text)
    if not base:
        return ""
    words = _clean_words(base).split()
    while words and words[-1] in LEGAL_ENDINGS:
        words.pop()
    return " ".join(words)


def norm_title(text) -> str:
    """Drop bracketed noise and a trailing dash ONLY when it is a known UK place."""
    base = _base(text)
    if not base:
        return ""
    s = html.unescape(base).lower()
    s = re.sub(r"[\(\[\{][^\)\]\}]*[\)\]\}]", " ", s)  # (2027 intake), [Remote]
    s = re.sub(r"[\(\[\{\)\]\}]", " ", s)              # leftover loose brackets
    match = re.search(r"\s[-–—]\s*([^-–—]+)$", s)
    if match and _is_uk_place_phrase(match.group(1)):
        s = s[:match.start()]
    return _clean_words(s)


def split_locations(text) -> list[str]:
    """Split on ';' and '|' only. Never split 'London, United Kingdom'."""
    base = _base(text)
    if not base.strip():
        return []
    return [part.strip() for part in re.split(r"[;|]", base) if part.strip()]


def primary_place(text) -> str:
    """First place in the list, normalised; '' when there is none."""
    parts = split_locations(text)
    return norm_place(parts[0]) if parts else ""


def strip_html_noise(text) -> str:
    """Remove stray tags and &nbsp;-style entities from a description."""
    if text is None:
        return ""
    if str(text).strip() == UNKNOWN:
        return UNKNOWN
    base = str(text)[:MAX_CHARS]
    base = re.sub(r"<[^>]*>", " ", base)
    base = html.unescape(base).replace("\xa0", " ")
    return re.sub(r"\s+", " ", base).strip()


# ---------------------------------------------------------------------------
# DEMO: makes its own tiny fake data in a temp folder next to this script.
# ---------------------------------------------------------------------------
def demo() -> int:
    sample = [
        {"company": "Barclays Bank PLC", "title": "Graduate Analyst (m/f/d) - London",
         "location": "London, United Kingdom; New York, NY, United States"},
        {"company": "Barclays", "title": "Graduate Analyst - London", "location": "London, UK"},
        {"company": "Wise Payments Ltd", "title": "Policy Analyst (2027 intake) - Manchester",
         "location": "Greater Manchester, England"},
        {"company": "The Co-operative Group", "title": "Public Affairs Assistant [Remote] 2027",
         "location": "Remote"},
        {"company": "HM Treasury", "title": "Economist - New York",
         "location": "New York, NY, United States"},
        {"company": "_unknown_", "title": "Research Officer - Edinburgh", "location": "_unknown_"},
        {"company": "Zürich Office GmbH", "title": "GRADUATE ANALYST (m/f/d)",
         "location": "Zürich; São Paulo"},
        {"company": "Example University", "title": "Intern - London, United Kingdom",
         "location": "City of London, England | Leeds"},
    ]
    folder = Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory(prefix="normalise_demo_", dir=folder) as tmp:
        path = Path(tmp) / "sample_jobs.json"
        path.write_text(json.dumps(sample, ensure_ascii=False, indent=2), encoding="utf-8")
        rows = json.loads(path.read_text(encoding="utf-8"))
        print("PIECE 1.1 | CHAPTER 1 | make equal jobs look equal -- DEMO")
        print("Stand-alone piece. It is not the app. It does only this one requirement.")
        print("Fake sample file: " + str(path) + " (auto-deleted after this run)")
        print("Fake rows read: " + str(len(rows)))
        for number, row in enumerate(rows, 1):
            print("")
            print("[" + str(number) + "] company  : " + str(row["company"]))
            print("    -> " + repr(norm_company(row["company"])))
            print("    title    : " + str(row["title"]))
            print("    -> " + repr(norm_title(row["title"])))
            print("    location : " + str(row["location"]))
            print("    -> places " + repr(split_locations(row["location"])))
            print("    -> primary " + repr(primary_place(row["location"])))
        print("")
        print("Extra: strip_html_noise('<p>Hello&nbsp;  world</p>') -> " +
              repr(strip_html_noise("<p>Hello&nbsp;  world</p>")))
        print("Rows skipped: 0. No real database was opened. No file was left behind.")
    return 0


# ---------------------------------------------------------------------------
# SELF-TEST: plain asserts, one line printed per check.
# ---------------------------------------------------------------------------
def selftest() -> int:
    results = []

    def check(name, got, expected):
        try:
            assert got == expected, name + ": got " + repr(got) + ", expected " + repr(expected)
            results.append((name, True))
            print("PASS  " + name)
        except AssertionError as error:
            results.append((name, False))
            print("FAIL  " + str(error))

    check("Barclays Bank PLC", norm_company("Barclays Bank PLC"), "barclays bank")
    check("Wise Payments Ltd", norm_company("Wise Payments Ltd"), "wise payments")
    check("legal endings chain", norm_company("Example Holdings Group Ltd"), "example")
    check("The Co-operative Group", norm_company("The Co-operative Group"), "the co operative")
    check("unknown company", norm_company(UNKNOWN), "")
    check("None company", norm_company(None), "")
    check("empty company", norm_company(""), "")
    check("unicode company", norm_company("Zürich São Paulo"), "zürich são paulo")
    check("500 char cut", len(norm_company("a" * 600)) <= 500, True)
    check("bracket + UK dash", norm_title("Graduate Analyst (m/f/d) - London"), "graduate analyst")
    check("keep year outside brackets", norm_title("Policy Analyst 2027 (2028 intake)"),
          "policy analyst 2027")
    check("all caps title", norm_title("GRADUATE ANALYST (M/F/D)"), "graduate analyst")
    check("title only a bracket", norm_title("(m/f/d)"), "")
    check("non-UK dash kept", "new york" in norm_title("Economist - New York"), True)
    check("ampersand", norm_company("Smith & Sons Ltd"), "smith and sons")
    check("london place", norm_place("London, United Kingdom"), "london")
    check("city of london", norm_place("City of London, England"), "london")
    check("greater manchester", norm_place("Greater Manchester, England"), "manchester")
    check("split locations", split_locations("London, United Kingdom; New York, NY, United States"),
          ["London, United Kingdom", "New York, NY, United States"])
    check("pipe split", split_locations("London|Leeds"), ["London", "Leeds"])
    check("unknown locations", split_locations(UNKNOWN), [])
    check("primary place", primary_place("London, United Kingdom; Manchester, UK"), "london")
    check("primary place unknown", primary_place(UNKNOWN), "")
    check("html noise", strip_html_noise("<p>Hello&nbsp;  world</p>"), "Hello world")
    check("unknown description stays unknown", strip_html_noise(UNKNOWN), UNKNOWN)

    failed = [name for name, ok in results if not ok]
    print("")
    if failed:
        print("SELFTEST FAILED: " + ", ".join(failed))
        return 1
    print("SELFTEST PASSED (" + str(len(results)) + " checks)")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="PIECE 1.1 normalise.py -- standalone")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--demo", action="store_true", help="run the small fake-data demo")
    group.add_argument("--selftest", action="store_true", help="run the plain assert checks")
    args = parser.parse_args()
    return demo() if args.demo else selftest()


if __name__ == "__main__":
    sys.exit(main())
