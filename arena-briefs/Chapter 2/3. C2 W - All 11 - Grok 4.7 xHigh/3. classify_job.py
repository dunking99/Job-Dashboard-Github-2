"""
=====================================================================
PIECE 2.3  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Tag a job with sectors and entry level, with evidence
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python classify_job.py --demo     |     python classify_job.py --selftest
Depends on: nothing
=====================================================================

What this piece does: reads a title, a description and a company name,
and says which sectors and level they look like, quoting the words that
triggered the tag.

What it deliberately does NOT do: it does not score the job against a
profile, and it does not fetch a fuller description from the web.
"""

import re
import sys

# ---------------------------------------------------------------------------
# Points. Edit these if a tag feels too easy or too hard to earn.
# A strong word in the title is worth STRONG_POINTS x TITLE_MULTIPLIER.
# Threshold 4 means one weak title word (3 points) is not enough on its own.
# That stops every "analyst" title being tagged as investment banking.
# ---------------------------------------------------------------------------
STRONG_POINTS = 2.0
WEAK_POINTS = 1.0
TITLE_MULTIPLIER = 3.0
DESCRIPTION_MULTIPLIER = 1.0
SECTOR_THRESHOLD = 4.0
SNIPPET_CAP = 1.0
TOP_SECTORS = 3

# One place to edit the words. Strong words are worth more than weak words.
# Lists are UK graduate finance and policy terms, not a complete dictionary.
SECTOR_TERMS = {
    "Investment banking": {
        "strong": [
            "investment banking", "m&a", "mergers and acquisitions", "capital markets",
            "equity research", "debt capital markets", "corporate finance", "ibd",
            "leveraged finance", "coverage",
        ],
        "weak": ["financial modelling", "financial modeling", "valuation", "pitch book"],
    },
    "Asset management": {
        "strong": [
            "asset management", "asset manager", "portfolio management", "fund management",
            "investment management", "buy side", "buyside",
        ],
        "weak": ["equities", "fixed income", "portfolio"],
    },
    "Trading and quant": {
        "strong": [
            "quantitative", "quant", "trading", "trader", "algorithmic", "market making",
            "derivatives", "strats",
        ],
        "weak": ["python", "pricing", "volatility"],
    },
    "Risk and compliance": {
        "strong": [
            "risk management", "market risk", "credit risk", "operational risk",
            "compliance", "financial crime", "aml", "kyc",
        ],
        "weak": ["risk", "control", "conduct"],
    },
    "Audit, tax and accounting": {
        "strong": ["audit", "tax", "accounting", "accountancy", "aca", "acca", "external audit"],
        "weak": ["accounts", "bookkeeping", "ifrs"],
    },
    "Consulting and strategy": {
        "strong": ["consulting", "consultancy", "strategy", "management consulting", "due diligence"],
        "weak": ["advisory", "client", "transformation"],
    },
    "Central banks and regulators": {
        "strong": [
            "bank of england", "fca", "pra", "financial conduct authority",
            "prudential regulation authority", "central bank", "regulator", "supervision",
        ],
        "weak": ["prudential", "conduct authority"],
    },
    "Fintech": {
        "strong": ["fintech", "payments", "open banking", "digital bank", "neobank"],
        "weak": ["startup", "start-up", "platform"],
    },
    "Insurance": {
        "strong": ["insurance", "underwriting", "actuarial", "actuary", "reinsurance", "lloyd's"],
        "weak": ["claims", "broker"],
    },
    "Public policy": {
        "strong": ["public policy", "policy", "public affairs", "regulation", "consultation"],
        "weak": ["research", "stakeholder", "government"],
    },
    "Think tanks and research": {
        "strong": ["think tank", "policy research", "research institute", "research fellow"],
        "weak": ["briefing", "evidence review"],
    },
    "Civil service and government": {
        "strong": [
            "civil service", "fast stream", "government department", "civil servant",
            "ministry", "whitehall",
        ],
        "weak": ["public sector", "policy advisor"],
    },
    "Parliament and political offices": {
        "strong": [
            "parliament", "parliamentary", "select committee", "mp", "member of parliament",
            "house of commons", "house of lords", "constituency",
        ],
        "weak": ["casework", "westminster"],
    },
    "Public affairs and lobbying": {
        "strong": ["public affairs", "lobbying", "government relations", "political intelligence"],
        "weak": ["campaign", "advocacy"],
    },
    "Charity and NGO": {
        "strong": ["charity", "ngo", "non-profit", "nonprofit", "voluntary sector", "foundation"],
        "weak": ["fundraising", "campaigns"],
    },
    "Economics research": {
        "strong": ["economics research", "economist", "macroeconomics", "microeconomics", "econometrics"],
        "weak": ["forecast", "economic"],
    },
}

# Checked before the general "manager" / "lead" rules.
# The first matching phrase wins.
LEVEL_EXCEPTIONS = [
    ("graduate manager scheme", "graduate scheme", ["graduate manager scheme"]),
    ("graduate management scheme", "graduate scheme", ["graduate management scheme"]),
    ("graduate programme manager", "experienced", ["graduate programme manager"]),
    ("graduate program manager", "experienced", ["graduate program manager"]),
    ("graduate scheme manager", "experienced", ["graduate scheme manager"]),
    ("intern programme lead", "experienced", ["intern programme lead"]),
    ("intern program lead", "experienced", ["intern program lead"]),
    ("internship programme lead", "experienced", ["internship programme lead"]),
    ("internship program lead", "experienced", ["internship program lead"]),
]

# More specific entry levels are listed first. First match wins if nothing
# has already marked the job as experienced.
LEVEL_SIGNALS = [
    ("graduate scheme", ["graduate scheme", "graduate programme", "graduate program", "grad scheme", "vacation scheme"]),
    ("internship", ["internship", "intern", "summer analyst"]),
    ("placement", ["industrial placement", "placement year", "placement"]),
    ("apprenticeship", ["apprenticeship", "apprentice"]),
    ("trainee", ["trainee"]),
    ("junior", ["junior"]),
    ("analyst", ["analyst"]),
    ("entry level", ["entry level", "entry-level"]),
]

EXPERIENCED_SIGNALS = [
    "senior", "head of", "director", "vice president", "vp", "principal", "lead", "manager",
]

# Company-type guess, from the company name only. First match wins.
# Longer phrases are listed first so "asset management" beats "management".
COMPANY_RULES = [
    ("asset management", "asset manager"),
    ("recruitment", "recruitment agency"),
    ("resourcing", "recruitment agency"),
    ("consulting", "consultancy"),
    ("consultancy", "consultancy"),
    ("partners", "consultancy"),
    ("llp", "consultancy"),
    ("capital", "asset manager"),
    ("bank", "bank"),
    ("trust", "charity / NGO"),
    ("foundation", "charity / NGO"),
    ("council", "government department"),
    ("department", "government department"),
    ("ministry", "government department"),
]


def _missing(value):
    """True when the field is empty or the agreed unknown marker."""
    if value is None:
        return True
    text = str(value).strip()
    return text == "" or text == "_unknown_"


def _term_pattern(term):
    """Whole-word match. Spaces in a phrase may be one or more spaces."""
    parts = [re.escape(piece) for piece in term.split()]
    body = r"\s+".join(parts)
    return re.compile(r"\b" + body + r"\b", re.I)


# Compiled once so a batch of jobs does not rebuild the same patterns.
COMPILED_SECTORS = {}
for _sector_name, _groups in SECTOR_TERMS.items():
    COMPILED_SECTORS[_sector_name] = {
        "strong": [(term, _term_pattern(term)) for term in _groups["strong"]],
        "weak": [(term, _term_pattern(term)) for term in _groups["weak"]],
    }

COMPILED_EXCEPTIONS = [
    (phrase, level, evidence, _term_pattern(phrase))
    for phrase, level, evidence in LEVEL_EXCEPTIONS
]
COMPILED_LEVELS = [
    (level, [(phrase, _term_pattern(phrase)) for phrase in phrases])
    for level, phrases in LEVEL_SIGNALS
]
COMPILED_EXPERIENCED = [(phrase, _term_pattern(phrase)) for phrase in EXPERIENCED_SIGNALS]
COMPILED_COMPANY = [(phrase, company_type, _term_pattern(phrase)) for phrase, company_type in COMPANY_RULES]

YEAR_RANGE_RE = re.compile(r"(\d+)\s*-\s*(\d+)\s*\+?\s*years?", re.I)
YEAR_AT_LEAST_RE = re.compile(r"(?:at least|minimum(?:\s+of)?|min\.?)\s*(\d+)\s*\+?\s*years?", re.I)
YEAR_PLUS_RE = re.compile(r"(\d+)\s*\+\s*years?", re.I)
YEAR_EXPERIENCE_RE = re.compile(r"(\d+)\s*\+?\s*years?'?\s*(?:of\s+)?experience", re.I)


def _search_terms(text, compiled_pairs):
    """Return the terms that match, each term once."""
    if not text:
        return []
    found = []
    for term, pattern in compiled_pairs:
        if pattern.search(text):
            found.append(term)
    return found


def _sector_hits(text, sector_name):
    """Points and evidence from one field, before the title/description multiplier."""
    compiled = COMPILED_SECTORS[sector_name]
    strong = _search_terms(text, compiled["strong"])
    weak = _search_terms(text, compiled["weak"])
    # A strong phrase should not also be counted as a shorter weak word inside it
    # when the weak term is a separate list. The lists do not overlap on purpose.
    points = (len(strong) * STRONG_POINTS) + (len(weak) * WEAK_POINTS)
    return points, strong + weak


def _classify_sectors(title, description, full_description, notes):
    """Return up to three sectors that clear the threshold, with evidence."""
    title_text = "" if _missing(title) else str(title)
    description_text = "" if _missing(description) else str(description)
    snippet_only = (not full_description) and description_text != ""
    if snippet_only:
        notes.append("snippet only")

    scored = []
    for sector_name in SECTOR_TERMS:
        title_points, title_evidence = _sector_hits(title_text, sector_name)
        desc_points, desc_evidence = _sector_hits(description_text, sector_name)
        title_contribution = title_points * TITLE_MULTIPLIER
        desc_contribution = desc_points * DESCRIPTION_MULTIPLIER
        if snippet_only:
            # A short snippet must not pretend to be a full advert.
            desc_contribution = min(desc_contribution, SNIPPET_CAP)
        total = title_contribution + desc_contribution
        if total < SECTOR_THRESHOLD:
            continue
        if title_contribution > 0:
            where = "title"
        else:
            where = "description"
        evidence = []
        for term in title_evidence + desc_evidence:
            if term not in evidence:
                evidence.append(term)
        scored.append({
            "name": sector_name,
            "points": round(total, 2),
            "evidence": evidence,
            "where": where,
        })

    scored.sort(key=lambda item: (-item["points"], item["name"]))
    return scored[:TOP_SECTORS]


def extract_years_required(text):
    """
    The lowest number in a range, otherwise the number written.
    If several different requirements appear, keep the stricter (higher) one.
    Returns an int, or None when the text does not state a number of years.
    A range is removed from the text before the other patterns run, so
    "3-5 years" contributes 3 and not also 5.
    """
    if _missing(text):
        return None
    found = []
    masked = str(text)
    for match in list(YEAR_RANGE_RE.finditer(masked)):
        found.append(int(match.group(1)))
    masked = YEAR_RANGE_RE.sub(" ", masked)
    for match in YEAR_AT_LEAST_RE.finditer(masked):
        found.append(int(match.group(1)))
    for match in YEAR_PLUS_RE.finditer(masked):
        found.append(int(match.group(1)))
    for match in YEAR_EXPERIENCE_RE.finditer(masked):
        found.append(int(match.group(1)))
    if not found:
        return None
    return max(found)


def _classify_level(title, description):
    """Best level, plus the words that triggered it."""
    combined = " ".join(
        part for part in (str(title or ""), str(description or ""))
        if not _missing(part)
    )
    if combined.strip() == "":
        return "unclear", [], "could not tell the level"

    for _phrase, level, evidence, pattern in COMPILED_EXCEPTIONS:
        if pattern.search(combined):
            return level, list(evidence), ""

    experienced = _search_terms(combined, COMPILED_EXPERIENCED)
    if experienced:
        return "experienced", experienced, ""

    for level, phrases in COMPILED_LEVELS:
        found = _search_terms(combined, phrases)
        if found:
            return level, found, ""

    return "unclear", [], "could not tell the level"


def _guess_company_type(company):
    """A guess from the company name only. Always marked as a guess."""
    if _missing(company):
        return "unknown", [], True
    text = str(company)
    for phrase, company_type, pattern in COMPILED_COMPANY:
        if pattern.search(text):
            return company_type, [phrase], True
    return "unknown", [], True


def classify_job(title, description, company, full_description):
    """
    Tag one job. full_description is true only when description is the full
    advert, not a short snippet. Missing text does not raise an error.
    """
    notes = []
    if _missing(title):
        notes.append("no title")
    if _missing(description):
        notes.append("no description")
    if _missing(company):
        notes.append("no company")

    # Accept 1/0 as well as True/False, because SQLite stores 1 and 0.
    is_full = bool(full_description) and full_description != 0
    # bool(0) is already False. The extra check keeps the intent obvious.
    if full_description in (0, "0", False, None):
        is_full = False

    sectors = _classify_sectors(title, description, is_full, notes)
    level, level_evidence, level_note = _classify_level(title, description)
    if level_note:
        notes.append(level_note)

    years_text = " ".join(
        part for part in (str(title or ""), str(description or ""))
        if not _missing(part)
    )
    years_required = extract_years_required(years_text)
    company_type, company_evidence, is_guess = _guess_company_type(company)

    return {
        "sectors": sectors,
        "level": level,
        "level_evidence": level_evidence,
        "years_required": years_required,
        "company_type_guess": company_type,
        "company_type_evidence": company_evidence,
        "company_type_is_guess": is_guess,
        "notes": notes,
    }


def _sector_names(result):
    return [item["name"] for item in result["sectors"]]


def run_demo():
    """25 fake jobs, printed with the tags and the words that triggered them."""
    jobs = [
        ("Investment Banking Analyst", "Mergers and acquisitions coverage in London.", "Example Bank", True),
        ("M&A Summer Analyst", "Capital markets team.", "Northbridge Capital", True),
        ("Equity Research Intern", "Valuation and financial modelling.", "Harbour Asset Management", True),
        ("Quantitative Trader", "Derivatives market making.", "Example Trading LLP", True),
        ("Risk Analyst", "Credit risk reporting.", "Example Bank", True),
        ("Brisk Walk Coordinator", "Organises brisk walks. Not a risk job.", "Brisk Events", True),
        ("Audit Trainee", "ACA training contract.", "Ledger Partners LLP", True),
        ("Consulting Analyst", "Management consulting graduate scheme.", "Example Consulting", True),
        ("FCA Graduate Programme", "Supervision at the regulator.", "Financial Conduct Authority", True),
        ("Bank of England Economist", "Macroeconomics research.", "Bank of England", True),
        ("Public Policy Advisor", "Consultation response and stakeholder research.", "Example Think Tank", True),
        ("Parliamentary Assistant to an MP", "Select committee briefing and casework.", "Office of Alex Example MP", True),
        ("Simple Assistant", "Helps with simple tasks. The letters mp are not a word here.", "Simple Co", True),
        ("Fast Stream Policy", "Civil Service Fast Stream.", "Cabinet Office", True),
        ("Public Affairs Consultant", "Lobbying and government relations.", "Example Resourcing", False),
        ("Charity Campaigns Officer", "NGO fundraising.", "River Trust", True),
        ("Fintech Payments Intern", "Open banking platform.", "Pay Example", True),
        ("Insurance Underwriting Placement", "Lloyd's placement year.", "Example Insurance", True),
        ("Graduate Programme Manager", "Runs the graduate programme. This is not a graduate seat.", "Example Bank", True),
        ("Graduate Manager Scheme", "A graduate scheme for future managers.", "Example Bank", True),
        ("Intern Programme Lead", "Leads the intern programme.", "Example Consulting", True),
        ("Senior Analyst", "Minimum of 5 years experience in strategy.", "Random Widgets", True),
        ("Office Tea Maker", "Makes tea for the office.", "Random Widgets", True),
        ("Policy Intern", "Short snippet only: policy.", "Unknown Desk", False),
        ("_unknown_", "_unknown_", "_unknown_", False),
    ]
    print("PIECE 2.3 demo - classify a job")
    print("25 fake jobs. Evidence is the exact words that matched.")
    print("")
    for index, (title, description, company, full) in enumerate(jobs, start=1):
        result = classify_job(title, description, company, full)
        names = ", ".join(
            "%s (%s, %s)" % (item["name"], item["points"], item["where"])
            for item in result["sectors"]
        ) or "(no sector)"
        print("%s. %s | %s" % (index, title, company))
        print("   sectors: " + names)
        print("   level: %s | evidence: %s | years: %s" % (
            result["level"],
            ", ".join(result["level_evidence"]) or "-",
            result["years_required"] if result["years_required"] is not None else "-",
        ))
        print("   company type guess: %s | evidence: %s | notes: %s" % (
            result["company_type_guess"],
            ", ".join(result["company_type_evidence"]) or "-",
            ", ".join(result["notes"]) or "-",
        ))
    print("")
    print("Assumptions:")
    print("- Strong title match is 6 points. Threshold is 4, so one weak title word is not enough.")
    print("- 'analyst' is not a sector keyword. It is only a level signal.")
    print("- A snippet can add at most 1 point per sector, so a snippet alone does not tag a sector.")
    print("- If several year requirements appear, the higher lower-bound is kept.")
    print("- Company type is always a guess, even when the name contains 'bank'.")
    print("- 'where' is title if the title contributed any points, otherwise description.")


def run_selftest():
    try:
        # Word boundary: risk must not match brisk. MP must not match simple.
        brisk = classify_job("Brisk Walk Coordinator", "A brisk outdoor role.", "Brisk Events", True)
        assert "Risk and compliance" not in _sector_names(brisk), "risk does not match brisk"
        simple = classify_job("Simple Assistant", "A simple admin role with no parliament work.", "Simple Co", True)
        assert "Parliament and political offices" not in _sector_names(simple), "MP does not match simple"

        risk = classify_job("Risk Analyst", "Credit risk reporting for a bank.", "Example Bank", True)
        assert "Risk and compliance" in _sector_names(risk), "risk matches as its own word"

        mp_job = classify_job("Parliamentary Assistant", "Work for an MP on a select committee.", "Example Office", True)
        assert "Parliament and political offices" in _sector_names(mp_job), "MP matches as a whole word"

        # Graduate programme manager is experienced. Graduate manager scheme is not.
        manager = classify_job(
            "Graduate Programme Manager",
            "This person manages the programme and is not a graduate joiner.",
            "Example Bank",
            True,
        )
        assert manager["level"] == "experienced", "graduate programme manager is experienced"
        assert "graduate programme manager" in manager["level_evidence"], "exception evidence"

        scheme = classify_job(
            "Graduate Manager Scheme",
            "A graduate scheme. The word manager is part of the scheme name.",
            "Example Bank",
            True,
        )
        assert scheme["level"] == "graduate scheme", "graduate manager scheme exception"
        assert scheme["level"] != "experienced", "manager inside the scheme name is not experienced"

        lead = classify_job(
            "Intern Programme Lead",
            "Leads the intern programme. Not an internship seat.",
            "Example Consulting",
            True,
        )
        assert lead["level"] == "experienced", "intern programme lead is experienced"
        assert lead["level"] != "internship", "intern programme lead is not an internship"

        # Five year-requirement phrasings. The lower number of a range is used.
        assert extract_years_required("at least 3 years in audit") == 3, "at least 3 years"
        assert extract_years_required("We want 3-5 years of experience") == 3, "3-5 years uses the lower number"
        assert extract_years_required("minimum 2 years") == 2, "minimum 2 years"
        assert extract_years_required("5+ years in a bank") == 5, "5+ years"
        assert extract_years_required("minimum of 2 years' experience") == 2, "minimum of 2 years"
        assert extract_years_required("No experience figure here") is None, "no years"

        years_job = classify_job("Junior Analyst", "at least 3 years in a team", "Example Bank", True)
        assert years_job["years_required"] == 3, "years_required on the job result"

        # Snippet cap: many strong words in a snippet still cannot clear the threshold alone.
        snippet = classify_job(
            "Open role",
            "investment banking m&a capital markets equity research corporate finance",
            "Example Bank",
            False,
        )
        assert "Investment banking" not in _sector_names(snippet), "snippet only is capped below the threshold"
        assert "snippet only" in snippet["notes"], "snippet note"

        full = classify_job(
            "Open role",
            "investment banking and mergers and acquisitions",
            "Example Bank",
            True,
        )
        assert "Investment banking" in _sector_names(full), "full description can tag a sector"

        nothing = classify_job("Office Tea Maker", "makes tea", "Random Widgets", True)
        assert nothing["sectors"] == [], "job that matches nothing has no sectors"
        assert nothing["level"] == "unclear", "unmatched job level is unclear"

        missing = classify_job("_unknown_", "_unknown_", "_unknown_", False)
        assert missing["sectors"] == [], "missing input does not crash and has no sectors"
        assert "no title" in missing["notes"], "no title note"
        assert "no description" in missing["notes"], "no description note"
        assert "no company" in missing["notes"], "no company note"
        assert missing["company_type_guess"] == "unknown", "missing company type"
        assert missing["company_type_is_guess"] is True, "guess flag on unknown"

        bank = classify_job("Tea Maker", "makes tea", "Example Bank", True)
        assert bank["company_type_guess"] == "bank", "bank in the company name"
        assert bank["company_type_is_guess"] is True, "company type is always a guess"
        assert bank["company_type_evidence"] == ["bank"], "company evidence"

        agency = classify_job("Any Title", "Any text", "Hire Resourcing Ltd", True)
        assert agency["company_type_guess"] == "recruitment agency", "resourcing maps to recruitment agency"

        # Title is worth more than the same word in the description.
        title_hit = classify_job("Public policy advisor", "general duties", "Example Think Tank", True)
        assert title_hit["sectors"], "policy in the title tags public policy"
        assert title_hit["sectors"][0]["where"] == "title", "evidence where is title"
        assert "policy" in title_hit["sectors"][0]["evidence"], "evidence contains the matched word"

        # Experienced phrase still extracted alongside years.
        senior = classify_job("Senior Associate", "3+ years leading a team", "Random Widgets", True)
        assert senior["level"] == "experienced", "senior is experienced"
        assert senior["years_required"] == 3, "3+ years extracted"

        # Top 3 only, and a strong title match clears the threshold.
        ib = classify_job("Investment Banking Analyst", "mergers and acquisitions", "Northbridge Capital", True)
        assert len(ib["sectors"]) <= 3, "at most three sectors"
        assert ib["sectors"][0]["name"] == "Investment banking", "strong title sector ranks first"
        assert ib["level"] == "analyst", "analyst level"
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
        print("PIECE 2.3 classify a job. This file is one stand-alone piece, not an app.")
        print("Demo:      python classify_job.py --demo")
        print("Self-test: python classify_job.py --selftest")


if __name__ == "__main__":
    main()
