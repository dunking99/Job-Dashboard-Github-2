"""
=====================================================================
PIECE 2.3  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: say what sector and level a job is, and why
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python classify_job.py --demo     |     python classify_job.py --selftest
Depends on: nothing
=====================================================================
"""
BANNER = "PIECE 2.3 | CHAPTER 2: FILTERING AND SHORTLISTING | say what sector and level a job is, and why"
UNKNOWN = "_unknown_"

import json
import re
import sys
from pathlib import Path

# One place to edit the keyword lists. Strong words count more than weak words.
SECTOR_KEYWORDS = {
    "Investment banking": {"strong": ["investment banking", "m&a", "mergers and acquisitions",
                                      "capital markets", "equity research", "debt capital markets",
                                      "corporate finance"],
                           "weak": ["analyst", "financial modelling", "valuation"]},
    "Asset management": {"strong": ["asset management", "fund management", "portfolio management",
                                    "investment management"], "weak": ["fund", "investments", "isa"]},
    "Trading and quant": {"strong": ["quantitative", "quant", "trading", "algorithmic trading",
                                     "market making"], "weak": ["python", "stochastic", "derivatives"]},
    "Risk and compliance": {"strong": ["risk management", "compliance", "aml", "financial crime",
                                       "operational risk"], "weak": ["risk", "controls", "audit"]},
    "Audit, tax and accounting": {"strong": ["audit", "tax", "accounting", "aca", "acca", "bookkeeping"],
                                  "weak": ["accounts", "financial statements", "ledger"]},
    "Consulting and strategy": {"strong": ["consulting", "consultancy", "strategy", "management consultant"],
                                "weak": ["client", "case study", "advisory"]},
    "Central banks and regulators": {"strong": ["Bank of England", "FCA", "PRA", "Financial Conduct Authority",
                                               "Prudential Regulation Authority", "central bank", "regulator"],
                                     "weak": ["supervision", "prudential", "monetary"]},
    "Fintech": {"strong": ["fintech", "payments", "digital banking", "blockchain", "open banking"],
                "weak": ["api", "start-up", "platform"]},
    "Insurance": {"strong": ["insurance", "underwriting", "actuarial", "reinsurance"],
                  "weak": ["claims", "premium", "broker"]},
    "Public policy": {"strong": ["public policy", "policy", "regulation", "consultation",
                                  "public affairs"],
                      "weak": ["research", "stakeholder", "government"]},
    "Think tanks and research": {"strong": ["think tank", "policy research", "research fellow",
                                            "institute for public policy"],
                                 "weak": ["publication", "briefing", "evidence"]},
    "Civil service and government": {"strong": ["Civil Service", "Fast Stream", "HM Treasury",
                                               "Treasury", "government department", "ministry",
                                               "Department for"],
                                    "weak": ["civil servant", "whitehall", "public sector"]},
    "Parliament and political offices": {"strong": ["Parliament", "MP", "select committee",
                                                     "constituency", "House of Commons"],
                                         "weak": ["westminster", "member of parliament", "casework"]},
    "Public affairs and lobbying": {"strong": ["public affairs", "lobbying", "government relations",
                                               "political engagement"],
                                    "weak": ["campaign", "advocacy", "media"]},
    "Charity and NGO": {"strong": ["charity", "NGO", "non-profit", "not-for-profit", "foundation"],
                        "weak": ["fundraising", "volunteers", "trustee"]},
    "Economics research": {"strong": ["economist", "economic research", "macroeconomics",
                                      "econometrics", "economic analysis"],
                           "weak": ["data", "forecast", "statistics"]},
}
SECTOR_THRESHOLD = 3

LEVEL_PATTERNS = {
    "graduate scheme": [r"graduate scheme", r"graduate programme", r"graduate program",
                        r"grad scheme", r"\bgraduate\b"],
    "internship": [r"internship", r"\bintern\b", r"intern programme", r"summer internship"],
    "placement": [r"\bplacement\b", r"industrial placement", r"year in industry"],
    "apprenticeship": [r"apprentice"],
    "trainee": [r"trainee"],
    "junior": [r"\bjunior\b"],
    "analyst": [r"\banalyst\b"],
    "entry level": [r"entry[- ]level"],
}
LEVEL_ORDER = ["graduate scheme", "internship", "placement", "apprenticeship",
               "trainee", "junior", "analyst", "entry level"]
EXPERIENCED_SIGNALS = [r"\bsenior\b", r"head of", r"\bdirector\b", r"vice president",
                       r"\bVP\b", r"\bprincipal\b", r"\blead\b", r"\bmanager\b"]
# Short list of exceptions: these are programme jobs, not experienced hires.
LEVEL_EXCEPTIONS = [
    (r"graduate (programme|program|scheme) manager|graduate manager scheme", "graduate scheme"),
    (r"intern (programme|program) lead", "internship"),
]
YEAR_PATTERNS = [
    r"at least (\d+)\s*years?",
    r"minimum(?: of)? (\d+)\s*years?",
    r"(\d+)\s*[-to]{1,2}\s*(\d+)\s*years?",
    r"(\d+)\+?\s*years?\s*(?:'|\u2019)?\s*experience",
    r"(\d+)\+\s*years?",
]
COMPANY_RULES = [
    (r"recruitment|resourcing|staffing", "recruitment agency"),
    (r"asset management|asset managers", "asset manager"),
    (r"bank|capital", "bank"),
    (r"consulting|consultancy", "consultancy"),
    (r"\bllp\b|partners|accountants", "accounting firm"),
    (r"trust|foundation", "charity / NGO"),
    (r"council|department|ministry", "government department"),
    (r"institute|research", "think tank"),
]


def _clean(value):
    """Unknown and missing text becomes an empty string, never a guessed value."""
    if value is None or str(value).strip().lower() == UNKNOWN:
        return ""
    return str(value)


def _whole_word(term):
    """Word-boundary match so 'risk' does not match 'brisk' and 'MP' not 'simple'."""
    return re.compile(r"(?<!\w)" + re.escape(term) + r"(?!\w)", re.IGNORECASE)


def _years_required(text):
    """Lower number from phrases such as 'at least 3 years' or '3-5 years'."""
    nums = []
    for pattern in YEAR_PATTERNS:
        for m in re.finditer(pattern, text, re.IGNORECASE):
            for group in m.groups():
                if group and group.isdigit():
                    nums.append(int(group))
    return min(nums) if nums else None


def _level(title, description):
    """Pick the best level, with the words that triggered it."""
    both = title + " " + description
    for phrase, level in LEVEL_EXCEPTIONS:
        m = re.search(phrase, both, re.IGNORECASE)
        if m:
            return level, [m.group(0)], "exception: programme job, not an experienced hire"
    for level in LEVEL_ORDER:
        for pattern in LEVEL_PATTERNS[level]:
            m = re.search(pattern, both, re.IGNORECASE)
            if m:
                return level, [m.group(0)], ""
    for pattern in EXPERIENCED_SIGNALS:
        m = re.search(pattern, both, re.IGNORECASE)
        if m:
            return "experienced", [m.group(0)], "experienced wording"
    return "unclear", [], "could not tell the level"


def _company_type(company):
    """Guess from the company name only. Always marked as a guess."""
    if not company:
        return "unknown", [], "no company"
    for pattern, guess in COMPANY_RULES:
        m = re.search(pattern, company, re.IGNORECASE)
        if m:
            return guess, [m.group(0)], "guess from company name"
    return "unknown", [], "could not tell company type"


def classify_job(title, description, company, full_description):
    """Pure function. Returns sectors, level and company type, each with evidence."""
    title = _clean(title)
    description = _clean(description)
    company = _clean(company)
    notes = []
    if not title:
        notes.append("no title")
    if not description:
        notes.append("no description")
    if not company:
        notes.append("no company")
    level, level_evidence, level_note = _level(title, description)
    if level_note:
        notes.append(level_note)
    guess, company_evidence, company_note = _company_type(company)
    years = _years_required(title + " " + description)
    result = {
        "sectors": [], "level": level, "level_evidence": level_evidence,
        "years_required": years, "company_type_guess": guess,
        "company_type_is_guess": True, "company_type_evidence": company_evidence,
        "notes": notes,
    }
    # With no title we cannot honestly tag a sector: return empty tags.
    if not title:
        result["level"] = "unclear"
        result["sectors"] = []
        return result

    found = []
    for sector, words in SECTOR_KEYWORDS.items():
        t_points, d_points, t_hits, d_hits = 0, 0, [], []
        for term in words["strong"]:
            if _whole_word(term).search(title):
                t_points += 3; t_hits.append(term)
            if description and _whole_word(term).search(description):
                d_points += 3; d_hits.append(term)
        for term in words["weak"]:
            if _whole_word(term).search(title):
                t_points += 1; t_hits.append(term)
            if description and _whole_word(term).search(description):
                d_points += 1; d_hits.append(term)
        t_points *= 3  # title words are worth three times as much
        if not full_description and d_points > 0:
            d_points = 1  # a snippet can add at most one point
            if "snippet only" not in notes:
                notes.append("snippet only")
        points = t_points + d_points
        if points >= SECTOR_THRESHOLD:
            hits = list(dict.fromkeys(t_hits + d_hits))
            found.append({"name": sector, "points": points, "evidence": hits,
                          "where": "title" if t_points >= d_points else "description"})
    found.sort(key=lambda x: (-x["points"], x["name"]))
    result["sectors"] = found[:3]
    if not result["sectors"]:
        notes.append("could not tell the sector")
    return result


# 25 obviously fake jobs for the demo.
DEMO_JOBS = [
    ("Graduate Investment Banking Analyst", "M&A and capital markets work.", "Example Capital Bank", 1),
    ("Asset Management Graduate Scheme", "Portfolio management and fund research.", "Example Asset Management", 1),
    ("Quantitative Trading Intern", "Python and derivatives.", "Example Partners LLP", 1),
    ("Compliance Analyst", "AML and financial crime controls.", "Example Bank", 1),
    ("Audit Trainee", "ACA study support and financial statements.", "Example & Co LLP", 1),
    ("Strategy Consultant", "Client case study work.", "Example Consulting", 1),
    ("Bank of England Graduate Scheme", "Monetary supervision and prudential policy.", "Bank of England", 1),
    ("FCA Policy Intern", "Regulation and consultation.", "FCA", 0),
    ("PRA Risk Graduate", "Supervision of insurers.", "PRA", 1),
    ("Fintech Payments Analyst", "Open banking and API platform.", "Example Fintech", 1),
    ("Insurance Underwriting Placement", "Claims and premium pricing.", "Example Insurance", 1),
    ("Public Policy Researcher", "Policy, regulation and consultation.", "Example Trust", 1),
    ("Think Tank Research Fellow", "Policy research and briefings.", "Example Institute", 1),
    ("Civil Service Fast Stream", "HM Treasury and government department.", "Ministry of Examples", 1),
    ("Parliamentary MP Office Assistant", "Select committee and constituency casework.", "House of Commons", 1),
    ("Public Affairs Intern", "Lobbying and government relations.", "Example Advocacy", 1),
    ("Charity Policy Officer", "Fundraising and volunteers.", "Example Foundation", 1),
    ("Economist Graduate", "Economic research and econometrics.", "Example Research", 1),
    ("Senior Portfolio Manager", "Minimum 5 years experience in asset management.", "Example Bank", 1),
    ("Graduate Programme Manager", "Runs the graduate scheme; 3+ years.", "Example Partners", 1),
    ("Intern Programme Lead", "Runs the internship, at least 2 years.", "Example Council", 1),
    ("Warehouse Operative", "Brisk packing work, simple tasks.", "Example Resourcing", 1),
    ("Policy Analyst", "_unknown_", "_unknown_", 0),
    ("_unknown_", "_unknown_", "_unknown_", 0),
    ("Junior Risk Analyst", "Risk, risk management and compliance; stakeholder research.",
     "Example Recruitment", 0),
]


def demo():
    print(BANNER)
    print("Stand-alone piece. It is not the app. It does only this one requirement.")
    tmp = Path(__file__).resolve().with_name("_demo_classify_jobs.json")
    tmp.write_text(json.dumps(DEMO_JOBS, ensure_ascii=False, indent=2), encoding="utf-8")
    jobs = json.loads(tmp.read_text(encoding="utf-8"))
    print("Sample data file:", tmp.name, "with", len(jobs), "fake jobs")
    print("-" * 118)
    print(f"{'title':<38} {'sectors (points)':<34} {'level':<17} {'yrs':<5} evidence")
    print("-" * 118)
    for title, description, company, full in jobs:
        r = classify_job(title, description, company, full)
        tags = ", ".join(f"{x['name']} ({x['points']})" for x in r["sectors"]) or "none"
        ev = ", ".join(r["level_evidence"] + [e for s in r["sectors"] for e in s["evidence"][:2]])
        yrs = "None" if r["years_required"] is None else str(r["years_required"])
        print(f"{str(title)[:37]:<38} {tags[:33]:<34} {r['level']:<17} {yrs:<5} {ev[:60]}")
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
    def names(r):
        return [x["name"] for x in r["sectors"]]

    r = classify_job("Investment Banking Graduate", "M&A work.", "Example Bank", 1)
    check("Investment banking" in names(r), "investment banking tag")
    check("m&a" in r["sectors"][0]["evidence"], "evidence includes matched words")
    check(r["level"] == "graduate scheme", "graduate scheme level")
    r = classify_job("Warehouse Operative", "Brisk and simple work.", "Example Ltd", 1)
    check("Risk and compliance" not in names(r), "risk does not match brisk")
    check("Parliament and political offices" not in names(r), "MP does not match simple")
    check(r["sectors"] == [] and r["level"] == "unclear", "no matches at all")
    r = classify_job("MP Office Assistant", "Casework in Westminster.", "House of Commons", 1)
    check("Parliament and political offices" in names(r), "MP whole word")
    r = classify_job("Civil Service Fast Stream", "HM Treasury role.", "Ministry of Examples", 1)
    check("Civil service and government" in names(r), "Fast Stream and Treasury")
    r = classify_job("Policy Fellow", "Think tank briefing.", "Example Institute", 1)
    check("Think tanks and research" in names(r), "think tank")
    r = classify_job("Public Affairs Officer", "Lobbying campaign.", "Example Trust", 1)
    check("Public affairs and lobbying" in names(r), "lobbying")
    r = classify_job("Committee Clerk", "Select committee work.", "House of Commons", 1)
    check("Parliament and political offices" in names(r), "select committee")
    r = classify_job("Graduate Economist", "Bank of England and FCA supervision, PRA rules.", "Example", 1)
    check("Central banks and regulators" in names(r), "Bank of England, FCA, PRA")
    r = classify_job("Policy Analyst", "Policy research, stakeholder government.", "Example", 0)
    check("snippet only" in r["notes"], "snippet cap note")
    snippet_points = [x["points"] for x in r["sectors"] if x["name"] == "Public policy"]
    check(snippet_points and snippet_points[0] <= 10, "snippet contribution is capped at 1")
    r = classify_job("Graduate Programme Manager", "Runs the graduate scheme; 3+ years.", "Example Partners", 1)
    check(r["level"] == "graduate scheme" and r["years_required"] == 3, "graduate manager exception")
    r = classify_job("Intern Programme Lead", "Runs the internship, at least 2 years.", "Example Council", 1)
    check(r["level"] == "internship", "intern programme lead exception")
    r = classify_job("Senior Portfolio Manager", "Head of investments.", "Example Bank", 1)
    check(r["level"] == "experienced", "experienced signals")
    check(classify_job("Role", "At least 3 years experience.", "X", 1)["years_required"] == 3, "at least 3 years")
    check(classify_job("Role", "3-5 years experience.", "X", 1)["years_required"] == 3, "3-5 years lower number")
    check(classify_job("Role", "Minimum 2 years experience.", "X", 1)["years_required"] == 2, "minimum 2 years")
    check(classify_job("Role", "5+ years experience.", "X", 1)["years_required"] == 5, "5+ years")
    check(classify_job("Role", "5 years' experience.", "X", 1)["years_required"] == 5, "5 years experience")
    check(classify_job("Role", "No experience needed.", "X", 1)["years_required"] is None, "no years found")
    r = classify_job("Junior Analyst", "Risk, risk management and compliance; stakeholder research.",
                     "Example Recruitment", 0)
    check(len(r["sectors"]) <= 3, "top three tags only")
    check(r["company_type_guess"] == "recruitment agency" and r["company_type_is_guess"] is True,
          "company type guess")
    r = classify_job("_unknown_", "_unknown_", "_unknown_", 0)
    check(r["sectors"] == [] and "no title" in r["notes"] and "no description" in r["notes"]
          and "no company" in r["notes"], "unknown inputs are safe")
    check(classify_job("Policy Analyst", "", "", 1)["company_type_guess"] == "unknown", "empty company")
    check(classify_job("Investment Banking Analyst", "", "X", 1)["sectors"][0]["where"] == "title",
          "title evidence location")
    check(classify_job("Investment Banking Analyst", "", "X", 1) ==
          classify_job("Investment Banking Analyst", "", "X", 1), "deterministic")
    print(f"SELFTEST PASSED ({checks} checks)")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    elif "--demo" in sys.argv:
        demo()
    else:
        print(BANNER)
        print("Use: python classify_job.py --demo   or   python classify_job.py --selftest")

# Assumptions
# - Strong word = 3 points, weak word = 1, title points are multiplied by 3, threshold = 3.
# - A snippet-only description contributes at most 1 point per sector.
# - experienced is chosen only when no entry-level phrase and no exception matches.
# - years_required is the lowest number found; None when we could not tell.
# - Company type is always a guess, based on the name alone.
