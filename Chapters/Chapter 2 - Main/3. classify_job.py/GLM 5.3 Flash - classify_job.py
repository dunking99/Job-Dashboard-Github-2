"""
=====================================================================
PIECE 2.3  -  CHAPTER 2: FILTERING AND SHORTLISTING
REQUIREMENT: Say what sector and level a job is, and why (with evidence)
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python classify_job.py --demo     |     python classify_job.py --selftest
Depends on: nothing
=====================================================================
"""

import re
import sys

UNKNOWN = "_unknown_"

# ---------------------------------------------------------------------
# Sector keywords. STRONG terms are worth 3 points, WEAK terms 1 point.
# The title counts 3 times as much as the description.
# Edit the lists here, in one place. Same sector names as piece 2.2.
# ---------------------------------------------------------------------
SECTOR_KEYWORDS = {
    "Investment banking": {
        "strong": ["investment banking", "m&a", "mergers and acquisitions", "capital markets",
                   "equity research", "debt capital markets", "corporate finance", "ecm", "dcm"],
        "weak": ["analyst", "financial modelling", "valuation", "advisory", "deal"],
    },
    "Asset management": {
        "strong": ["asset management", "fund management", "portfolio management", "investment management"],
        "weak": ["fund", "portfolio", "securities", "equities", "fixed income"],
    },
    "Trading and quant": {
        "strong": ["quantitative", "quant analyst", "trading desk", "prop trading", "market making",
                   "quantitative researcher", "algorithmic trading"],
        "weak": ["trading", "trader", "python", "statistics", "derivatives"],
    },
    "Risk and compliance": {
        "strong": ["risk management", "compliance", "credit risk", "operational risk", "aml",
                   "kyc", "financial crime", "model risk", "market risk"],
        "weak": ["risk", "regulatory", "governance", "audit trail"],
    },
    "Audit, tax and accounting": {
        "strong": ["audit", "auditor", "tax", "accountancy", " ACA", " ACCA", "bookkeeping",
                   "insolvency", "corporation tax"],
        "weak": ["accounting", "accounts", "bookkeeper", "payroll"],
    },
    "Consulting and strategy": {
        "strong": ["consultancy", "consulting", "management consultant", "strategy consulting"],
        "weak": ["consultant", "strategy", "transformation", "advisory"],
    },
    "Central banks and regulators": {
        "strong": ["bank of england", "fca", "pra", "financial conduct authority",
                   "prudential regulation", "central bank", "fscs", "the treasury", "hm treasury"],
        "weak": ["regulator", "supervision", "supervisory", "monetary policy"],
    },
    "Fintech": {
        "strong": ["fintech", "payments", "neobank", "open banking", "regtech", "insurtech"],
        "weak": ["start-up", "startup", "product", "platform"],
    },
    "Insurance": {
        "strong": ["insurance", "underwriting", "actuarial", "actuary", "reinsurance", "lloyd's"],
        "weak": ["claims", "broker", "policyholder"],
    },
    "Public policy": {
        "strong": ["public policy", "policy", "public affairs", "regulation", "consultation",
                   "policy officer", "policy adviser"],
        "weak": ["research", "stakeholder", "government", "briefing"],
    },
    "Think tanks and research": {
        "strong": ["think tank", "thinktank", "research fellow", "researcher", "institute for"],
        "weak": ["research", "publication", "evidence"],
    },
    "Civil service and government": {
        "strong": ["civil service", "civil servant", "fast stream", "hmrc", "home office",
                   "department for", "ministry of", "executive officer", "eo ", "heo"],
        "weak": ["government", "public sector", "grade 7", "grade 6"],
    },
    "Parliament and political offices": {
        "strong": ["mp", "member of parliament", "parliament", "house of commons",
                   "house of lords", "select committee", "msp", "senator"],
        "weak": ["caseworker", "constituency", "hansard", "political"],
    },
    "Public affairs and lobbying": {
        "strong": ["public affairs", "lobbying", "government relations", "campaigns officer",
                   "advocacy", "stakeholder engagement"],
        "weak": ["campaign", "communications", "press office"],
    },
    "Charity and NGO": {
        "strong": ["charity", "ngo", "non-profit", "nonprofit", "third sector", "voluntary sector"],
        "weak": ["fundraising", "donor", "volunteer", "beneficiaries"],
    },
    "Economics research": {
        "strong": ["economist", "economic research", "macroeconomic", "econometric", "economic analysis"],
        "weak": ["economics", "forecasting", "modelling"],
    },
}

SECTOR_THRESHOLD = 3.0   # a sector needs at least this many points to be returned
STRONG_POINTS = 3.0
WEAK_POINTS = 1.0
TITLE_WEIGHT = 3.0
DESC_WEIGHT = 1.0
SNIPPET_CAP = 1.0        # a snippet-only description may add at most this much

# ---------------------------------------------------------------------
# Level keywords. Priority order: the first match in this list wins.
# ---------------------------------------------------------------------
LEVEL_KEYWORDS = {
    "graduate scheme": ["graduate scheme", "graduate programme", "graduate program", "grad scheme",
                        "graduate management scheme", "graduate leadership programme"],
    "internship": ["internship", "intern "],
    "placement": ["placement", "industrial placement", "placement year"],
    "apprenticeship": ["apprenticeship", "apprentice"],
    "trainee": ["trainee", "traineeship"],
    "junior": ["junior"],
    "analyst": ["analyst"],
    "entry level": ["entry level", "entry-level", "no experience required", "graduate opportunity"],
    "experienced": ["senior", "head of", "director", "vice president", "vp", "principal",
                    "lead", "manager", "3+ years", "5 years' experience"],
}

# Phrases where a "manager"-type word does NOT mean the job is senior:
# they are names of graduate schemes, not jobs managing people.
MANAGER_EXCEPTIONS = [
    "graduate management scheme", "graduate manager scheme",
    "graduate leadership programme", "management graduate scheme",
    "graduate leadership scheme",
]

LEVEL_PRIORITY = ["graduate scheme", "internship", "placement", "apprenticeship",
                  "trainee", "junior", "analyst", "entry level"]

# Patterns for "how many years of experience". The LOWER number is taken.
YEAR_PATTERNS = [
    re.compile(r"(\d+)\s*(?:-|\u2013|to)\s*(\d+)\s*\+?\s*years?", re.I),
    re.compile(r"(?:at least|minimum(?: of)?|min(?: of)?)\s*(\d+)\s*years?", re.I),
    re.compile(r"(\d+)\s*\+\s*years?", re.I),
    re.compile(r"(\d+)\s*(?:years?|yrs?)\s*['\u2019]?\s*(?:of\s+)?(?:relevant\s+|previous\s+|professional\s+)?experience", re.I),
]

# Company type, guessed from the employer name only. It is always a guess.
COMPANY_TYPE_HINTS = [
    ("bank", ["bank"]),
    ("asset manager", ["asset management"]),
    ("consultancy", ["consulting", "consultancy"]),
    ("accounting firm", ["llp", "partners"]),
    ("recruitment agency", ["recruitment", "resourcing"]),
    ("charity / NGO", ["trust", "foundation"]),
    ("government department", ["council", "department", "ministry"]),
    ("hedge fund / trading firm", ["capital"]),
]


def _find_terms(terms, text):
    """Return the terms that appear in text as whole words. Case-insensitive.

    Word boundaries stop 'risk' matching 'brisk' and 'MP' matching 'simple'.
    All-caps abbreviations such as MP, FCA, ACA are matched as whole words only.
    """
    found = []
    if not text or text == UNKNOWN:
        return found
    for term in terms:
        escaped = re.escape(term.strip())
        if term.strip().isupper() and len(term.strip()) <= 5:
            pattern = r"\b" + escaped + r"\b"          # whole word, case sensitive
            if re.search(pattern, text):
                found.append(term.strip())
        else:
            pattern = r"(?<![A-Za-z])" + escaped + r"(?![A-Za-z])"
            if re.search(pattern, text, re.IGNORECASE):
                found.append(term.strip())
    return found


def _years_required(text):
    """Pull the minimum number of years of experience out of the text, or None."""
    if not text or text == UNKNOWN:
        return None
    for pat in YEAR_PATTERNS:
        m = pat.search(text)
        if m:
            numbers = [int(g) for g in m.groups() if g]
            return min(numbers)
    return None


def _company_type(company):
    """Guess the company type from the employer name only. Always a guess."""
    if not company or company == UNKNOWN:
        return "unknown", []
    low = " " + company.lower() + " "
    hints = []
    for ctype, words in COMPANY_TYPE_HINTS:
        for w in words:
            if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low):
                hints.append(w)
                return ctype, hints
    return "unknown", []


def classify_job(title, description, company, full_description):
    """Tag a job with sectors and a level, and show the words that caused it.

    Returns a dict:
      sectors:            up to 3 of {name, points, evidence, where}
      level:              {level, evidence, where}
      years_required:     int or None
      company_type_guess: text or "unknown"
      company_type_is_guess: True (it is always a guess from the name)
      notes:              list of short strings
    """
    out = {"sectors": [], "level": {"level": "unclear", "evidence": [], "where": ""},
           "years_required": None, "company_type_guess": "unknown",
           "company_type_is_guess": True, "notes": []}
    notes = out["notes"]

    has_title = bool(title) and title != UNKNOWN
    has_desc = bool(description) and description != UNKNOWN
    if not has_title:
        notes.append("no title")
    if not has_desc:
        notes.append("no description")

    # ---- Sectors -----------------------------------------------------
    scores = {}
    title_terms_used = {}
    desc_terms_used = {}

    if has_title:
        for sector, groups in SECTOR_KEYWORDS.items():
            hits = _find_terms(groups["strong"] + groups["weak"], title)
            if hits:
                pts = sum(STRONG_POINTS if h in groups["strong"] else WEAK_POINTS for h in hits)
                scores[sector] = scores.get(sector, 0.0) + pts * TITLE_WEIGHT
                title_terms_used[sector] = hits

    if has_desc:
        raw_desc = {}
        for sector, groups in SECTOR_KEYWORDS.items():
            hits = _find_terms(groups["strong"] + groups["weak"], description)
            if hits:
                pts = sum(STRONG_POINTS if h in groups["strong"] else WEAK_POINTS for h in hits)
                raw_desc[sector] = (pts, hits)
        if full_description:
            for sector, (pts, hits) in raw_desc.items():
                scores[sector] = scores.get(sector, 0.0) + pts * DESC_WEIGHT
                desc_terms_used[sector] = hits
        else:
            # A snippet is only a taste of the advert, so cap what it can add.
            for sector, (pts, hits) in raw_desc.items():
                scores[sector] = scores.get(sector, 0.0) + min(pts * DESC_WEIGHT, SNIPPET_CAP)
                desc_terms_used[sector] = hits
            if raw_desc:
                notes.append("snippet only")

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    for sector, pts in ranked[:3]:
        if pts < SECTOR_THRESHOLD:
            continue
        where = "title"
        evidence = list(title_terms_used.get(sector, []))
        if not evidence:
            where = "description"
            evidence = list(desc_terms_used.get(sector, []))
        elif sector in desc_terms_used:
            evidence = evidence + [t for t in desc_terms_used[sector] if t not in evidence]
        out["sectors"].append({"name": sector, "points": round(pts, 1),
                               "evidence": evidence, "where": where})

    # ---- Level -------------------------------------------------------
    hay = " ".join(x for x in [title if has_title else "", description if has_desc else ""] if x)
    if not hay.strip():
        notes.append("no text to judge the level")
        return out

    where = "title" if has_title else "description"
    found = {}
    for level, terms in LEVEL_KEYWORDS.items():
        hits = _find_terms(terms, hay)
        if hits:
            found[level] = hits

    # Remove manager-type signals when the phrase is a scheme name.
    low_hay = hay.lower()
    hit_manager_exception = any(p in low_hay for p in MANAGER_EXCEPTIONS)
    if hit_manager_exception and "experienced" in found:
        found["experienced"] = [h for h in found["experienced"] if h not in ("manager", "lead", "principal")]
        if not found["experienced"]:
            del found["experienced"]

    senior_words = ("manager", "lead", "principal", "head of", "senior", "director",
                    "vice president", "vp")
    programme_words = ("graduate", "intern", "scheme", "programme", "program", "placement")
    entry_found = [l for l in found if l != "experienced"]

    if "experienced" in found and entry_found:
        senior_hit = any(h in senior_words for h in found["experienced"])
        programme_hit = any(w in low_hay for w in programme_words)
        if senior_hit and programme_hit:
            # e.g. "Graduate Programme Manager": this person runs the programme.
            out["level"] = {"level": "experienced", "evidence": found["experienced"], "where": where}
            notes.append("manager-type words look like managing a programme, not a place on it")
            entry_found = []

    if entry_found:
        for level in LEVEL_PRIORITY:
            if level in found:
                out["level"] = {"level": level, "evidence": found[level], "where": where}
                break
    elif "experienced" in found:
        out["level"] = {"level": "experienced", "evidence": found["experienced"], "where": where}
    else:
        out["level"] = {"level": "unclear", "evidence": [], "where": ""}
        notes.append("no level signals found")

    out["years_required"] = _years_required(hay)

    # ---- Company type ------------------------------------------------
    ctype, hints = _company_type(company)
    out["company_type_guess"] = ctype
    out["company_type_evidence"] = hints
    if ctype == "unknown":
        notes.append("company type unknown")
    return out


DEMO_JOBS = [
    ("Graduate Analyst, M&A", "Greenhouse Bank plc", True,
     "Join our investment banking team. You will support mergers and acquisitions and "
     "capital markets deals, building financial models and valuations for clients."),
    ("Policy Officer", "Example Think Tank", True,
     "You will lead on public policy work, respond to consultations and brief "
     "stakeholders and government on regulation."),
    ("Senior Risk Manager", "Example Bank", True,
     "We are looking for a senior risk manager. At least 5 years' experience in credit risk."),
    ("Caseworker to the MP for Exampletown", "Office of Alex Example MP", True,
     "Supporting a Member of Parliament with constituency casework and select committee prep."),
    ("Fast Stream: Economics", "HM Treasury", True,
     "The Civil Service Fast Stream. Three-year programme across government departments."),
    ("Quantitative Researcher", "Example Capital LLP", True,
     "Algorithmic trading research. Python and statistics. Junior candidates welcome."),
    ("Audit Trainee 2027", "Example & Partners LLP", True,
     "ACA training contract. Audit and corporation tax work for a range of clients."),
    ("Summer Internship - Asset Management", "Example Asset Management", True,
     "Eight-week internship in portfolio management. Fixed income and equities."),
    ("Data Scientist", "Example Fintech Ltd", True,
     "Payments start-up. Work on our open banking platform."),
    ("Actuarial Associate", "Example Insurance Group", True,
     "Underwriting and actuarial support. Reserving and pricing."),
    ("Campaigns Officer", "Example Charity", True,
     "Third sector campaigning and advocacy. Donor and volunteer engagement."),
    ("Economist", "Example Institute for Economic Research", True,
     "Economic research and econometric modelling. Macroeconomic forecasting."),
    ("Public Affairs Executive", "Example Consulting", True,
     "Government relations and stakeholder engagement for consultancy clients."),
    ("Compliance Analyst", "Example Markets", False,
     "Compliance monitoring, KYC and AML checks. Financial crime."),
    ("Investment 2027 Graduate Programme", "Example Investments", True,
     "Rotational graduate programme across fund management and securities."),
    ("Unknown role", "_unknown_", False, "_unknown_"),
    ("Sales Executive", "Example Recruitment", True,
     "Commission only role. Recruitment resourcing for city clients."),
    ("Equity Research Associate", "Example Securities", True,
     "Equity research coverage of UK banks. Financial modelling and valuation."),
    ("Manager, Graduate Programme", "Example Bank", True,
     "Run our graduate scheme: recruitment, training and programme management."),
    ("Intern Programme Lead", "Example Charity", True,
     "Lead our internship programme, supervising interns and planning the summer."),
    ("Brisk Movers Ltd - Warehouse", "Brisk Movers", True,
     "Lifting and moving parcels. No experience required."),
    ("Corporate Finance Executive", "Example Advisory", True,
     "Corporate finance advisory, due diligence and valuation work."),
    ("Junior Consultant", "Example Consulting Group", True,
     "Consulting work on transformation programmes."),
    ("Head of Policy", "Example NGO", True,
     "Lead a policy team. Minimum 3 years of experience in public policy."),
    ("Graduate Management Scheme", "Example Bank", True,
     "A two-year graduate management scheme with rotations across the bank."),
]


def run_demo():
    print("PIECE 2.3 demo - classify 25 fake jobs")
    print("=" * 100)
    for title, company, full_desc, description in DEMO_JOBS:
        r = classify_job(title, description, company, full_desc)
        sectors = ", ".join("%s (%s) via %s: %s" % (s["name"], s["points"], s["where"],
                                                    ", ".join(s["evidence"]))
                            for s in r["sectors"]) or "none"
        print("TITLE: %s   |   COMPANY: %s   |   full description: %s" % (title, company, full_desc))
        print("  sectors: %s" % sectors)
        print("  level:   %s  evidence=%s  (%s)   years_required=%s"
              % (r["level"]["level"], r["level"]["evidence"], r["level"]["where"], r["years_required"]))
        print("  company type guess: %s (%s)  notes: %s"
              % (r["company_type_guess"], r["company_type_evidence"], "; ".join(r["notes"]) or "none"))
        print("-" * 100)


def run_selftest():
    checks = []

    def ck(name, condition):
        checks.append((name, bool(condition)))

    # --- word boundaries ---
    r = classify_job("Risk Analyst", "full", "Example Bank", True)
    ck("'risk' does not match 'brisk'", r["sectors"] != [])
    r2 = classify_job("Brisk Movers", "no risk here", "Brisk Ltd", True)
    ck("'brisk' does not count as 'risk'", not any(s["name"] == "Risk and compliance" for s in r2["sectors"]))
    r3 = classify_job("Simple tasks", "not an mp job", "Example Ltd", True)
    ck("'MP' does not match inside 'simple'",
       not any(s["name"] == "Parliament and political offices" for s in r3["sectors"]))
    r4 = classify_job("MP Caseworker", "select committee work", "Office of A Example MP", True)
    ck("all-caps MP matches as a whole word",
       any(s["name"] == "Parliament and political offices" for s in r4["sectors"]))

    # --- title counts more than the description ---
    r = classify_job("Policy Officer", "Banking", "Example Ltd", True)
    first = r["sectors"][0]
    ck("title beats description", first["name"] == "Public policy")

    # --- snippet-only cap ---
    r = classify_job("_unknown_", "Compliance KYC AML financial crime risk", "Example Ltd", False)
    snip = [s for s in r["sectors"] if s["name"] == "Risk and compliance"]
    ck("snippet only note", "snippet only" in r["notes"])
    ck("snippet contribution is capped", snip and snip[0]["points"] <= SNIPPET_CAP + 0.01)

    # --- level ---
    r = classify_job("Graduate Programme - Analyst", "Rotations across the bank", "Example Bank", True)
    ck("graduate programme beats analyst", r["level"]["level"] == "graduate scheme")
    r = classify_job("Analyst", "Commercial analysis work", "Example Bank", True)
    ck("a plain analyst job stays analyst", r["level"]["level"] == "analyst")
    r = classify_job("Senior Risk Manager", "At least 5 years' experience in credit risk",
                     "Example Bank", True)
    ck("senior job is experienced", r["level"]["level"] == "experienced")
    ck("years extracted from '5 years' experience'", r["years_required"] == 5)
    r = classify_job("Consultant", "3-5 years of experience required", "Example Ltd", True)
    ck("years from a range uses the lower number", r["years_required"] == 3)
    r = classify_job("Analyst", "minimum 2 years experience", "Example Ltd", True)
    ck("years from 'minimum 2 years'", r["years_required"] == 2)
    r = classify_job("Analyst", "at least 4 years experience", "Example Ltd", True)
    ck("years from 'at least'", r["years_required"] == 4)
    r = classify_job("Quant Researcher", "5+ years experience", "Example Ltd", True)
    ck("years from '5+'", r["years_required"] == 5)
    r = classify_job("Analyst", "no years mentioned at all here", "Example Ltd", True)
    ck("no years mentioned gives None", r["years_required"] is None)

    # --- the manager exceptions ---
    r = classify_job("Manager, Graduate Programme", "Run the graduate scheme.", "Example Bank", True)
    ck("Graduate Programme Manager is experienced", r["level"]["level"] == "experienced")
    r = classify_job("Intern Programme Lead", "Supervise interns.", "Example Charity", True)
    ck("Intern Programme Lead is experienced", r["level"]["level"] == "experienced")
    r = classify_job("Graduate Management Scheme", "Two-year rotations.", "Example Bank", True)
    ck("Graduate Management Scheme is a graduate scheme", r["level"]["level"] == "graduate scheme")

    # --- nothing matches ---
    r = classify_job("Warehouse Assistant", "Lifting boxes all day.", "Brisk Ltd", True)
    ck("job that matches nothing has no sectors", r["sectors"] == [])
    ck("job that matches nothing has unclear level", r["level"]["level"] == "unclear")

    # --- missing input must not crash ---
    r = classify_job(UNKNOWN, UNKNOWN, UNKNOWN, True)
    ck("_unknown_ title gives no title note", "no title" in r["notes"])
    ck("_unknown_ gives no sectors", r["sectors"] == [])
    ck("_unknown_ gives no crash and unclear level", r["level"]["level"] == "unclear")

    # --- company type guess ---
    r = classify_job("Analyst", "Banking", "Example Recruitment Ltd", True)
    ck("company type guess recruitment", r["company_type_guess"] == "recruitment agency")
    ck("company type is always marked a guess", r["company_type_is_guess"] is True)
    r = classify_job("Analyst", "Banking", "_unknown_", True)
    ck("unknown company gives unknown type", r["company_type_guess"] == "unknown")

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
