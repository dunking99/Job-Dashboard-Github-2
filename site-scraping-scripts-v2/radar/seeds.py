"""Seed list of well-known UK graduate / early-careers routes.

IMPORTANT: no dates are included.  Dates change every year and were not looked up
from a verified source, so every seed starts with blank dates for you to fill in.
Scheme names marked "(check name)" are generic - confirm them on the employer's site.
You can edit this file freely: add a line using S(...) to add your own.
"""

POLICY = "Politics & public policy"
FINANCE = "Finance"
FIRMS = "Accountancy & consulting"
THINK = "Think tanks"
NO_SCHEME = "Entry-level / research assistant roles (no fixed scheme - check name)"
GENERIC = "Graduate programme (check name)"


def S(id, name, aliases, sector, scheme, note="", url=""):
    return {"id": id, "name": name, "aliases": list(aliases), "sector": sector,
            "scheme": scheme, "note": note, "url": url}


SEEDS = [
    # --- Government, Parliament, regulators ---------------------------------------------
    S("civil-service", "Civil Service", ["Civil Service Fast Stream", "Fast Stream", "UK Civil Service"], POLICY,
      "Civil Service Fast Stream",
      "Departments often advertise under their own names - add the ones you care about as other spellings.",
      "https://www.faststream.gov.uk/"),
    S("parliament", "UK Parliament", ["Houses of Parliament", "House of Commons", "House of Lords", "Parliament"],
      POLICY, "Early-careers opportunities (check name)", "Check Parliament's careers page for what is running."),
    S("hmt", "HM Treasury", ["Her Majesty's Treasury", "The Treasury"], POLICY,
      "Treasury graduate entry (often via Fast Stream - check)"),
    S("boe", "Bank of England", [], FINANCE, "Graduate Programme (check name)"),
    S("fca", "Financial Conduct Authority", ["FCA"], FINANCE, GENERIC),
    S("cma", "Competition and Markets Authority", ["CMA"], POLICY, GENERIC),
    S("ofgem", "Ofgem", ["Office of Gas and Electricity Markets"], POLICY, GENERIC),
    S("ofcom", "Ofcom", ["Office of Communications"], POLICY, GENERIC),
    S("nao", "National Audit Office", ["NAO"], POLICY, "Graduate training scheme, financial audit (check name)"),
    S("gad", "Government Actuary's Department", ["GAD"], POLICY, "Actuarial graduate roles (check name)"),
    S("ons", "Office for National Statistics", ["ONS"], POLICY, "Graduate / early-careers roles (check name)"),
    S("fcdo", "Foreign, Commonwealth and Development Office",
      ["FCDO", "Foreign Office", "Foreign and Commonwealth Office", "FCO"], POLICY,
      "Fast Stream / entry-level routes (check name)"),
    S("ges", "Government Economic Service", ["GES"], POLICY, "Economist entry routes (check name)"),
    S("lga", "Local Government Association", ["LGA"], POLICY, "National Graduate Development Programme (NGDP)",
      "Run on behalf of councils; adverts may name the council instead."),
    S("nhs-gmts", "NHS England", ["NHS", "NHS Leadership Academy"], POLICY, "NHS Graduate Management Training Scheme",
      "Adverts may name the NHS trust or NHS England."),
    # --- Think tanks ----------------------------------------------------------------------
    S("ifs", "Institute for Fiscal Studies", ["IFS"], THINK, NO_SCHEME),
    S("resolution", "Resolution Foundation", [], THINK, NO_SCHEME),
    S("ifg", "Institute for Government", ["IfG"], THINK, NO_SCHEME),
    S("chatham", "Chatham House", ["Royal Institute of International Affairs"], THINK, NO_SCHEME),
    S("ippr", "Institute for Public Policy Research", ["IPPR"], THINK, NO_SCHEME),
    S("cps", "Centre for Policy Studies", ["CPS"], THINK, NO_SCHEME),
    S("policy-exchange", "Policy Exchange", [], THINK, NO_SCHEME),
    S("demos", "Demos", [], THINK, NO_SCHEME),
    S("niesr", "National Institute of Economic and Social Research", ["NIESR"], THINK, NO_SCHEME),
    S("cer", "Centre for European Reform", ["CER"], THINK, NO_SCHEME),
    S("kings-fund", "The King's Fund", ["Kings Fund"], THINK, NO_SCHEME),
    S("nuffield-trust", "Nuffield Trust", [], THINK, NO_SCHEME),
    S("health-foundation", "The Health Foundation", ["Health Foundation"], THINK, NO_SCHEME),
    S("onward", "Onward", [], THINK, NO_SCHEME),
    S("tbi", "Tony Blair Institute for Global Change", ["Tony Blair Institute", "TBI"], THINK, NO_SCHEME),
    S("centre-cities", "Centre for Cities", [], THINK, NO_SCHEME),
    S("odi", "Overseas Development Institute", ["ODI"], THINK, NO_SCHEME),
    # --- Banks, insurers, asset managers ----------------------------------------------------
    S("hsbc", "HSBC", ["HSBC Bank"], FINANCE, GENERIC),
    S("barclays", "Barclays", ["Barclays Bank"], FINANCE, GENERIC),
    S("lloyds", "Lloyds Banking Group", ["Lloyds Bank", "Bank of Scotland"], FINANCE, GENERIC),
    S("natwest", "NatWest Group", ["NatWest", "Royal Bank of Scotland"], FINANCE, GENERIC),
    S("santander", "Santander", ["Santander UK"], FINANCE, GENERIC),
    S("stanchart", "Standard Chartered", ["Standard Chartered Bank"], FINANCE, GENERIC),
    S("goldman", "Goldman Sachs", ["Goldman Sachs International"], FINANCE, GENERIC),
    S("jpm", "JPMorgan Chase", ["J.P. Morgan", "JPMorgan", "JP Morgan", "JPMorganChase"], FINANCE, GENERIC),
    S("morgan-stanley", "Morgan Stanley", [], FINANCE, GENERIC),
    S("citi", "Citi", ["Citigroup", "Citibank"], FINANCE, GENERIC),
    S("deutsche", "Deutsche Bank", [], FINANCE, GENERIC),
    S("ubs", "UBS", [], FINANCE, GENERIC),
    S("blackrock", "BlackRock", [], FINANCE, GENERIC),
    S("rothschild", "Rothschild & Co", ["N M Rothschild & Sons"], FINANCE, GENERIC),
    S("lazard", "Lazard", [], FINANCE, GENERIC),
    S("schroders", "Schroders", [], FINANCE, GENERIC),
    S("aviva", "Aviva", [], FINANCE, GENERIC),
    S("lgim", "Legal & General", ["Legal and General"], FINANCE, GENERIC),
    S("mandg", "M&G", ["M and G"], FINANCE, GENERIC),
    S("lseg", "London Stock Exchange Group", ["LSEG"], FINANCE, GENERIC),
    S("lloyds-london", "Lloyd's of London", ["Lloyds of London"], FINANCE, GENERIC),
    # --- Accountancy and consulting -------------------------------------------------------
    S("deloitte", "Deloitte", [], FIRMS, "Graduate programme (audit, tax, consulting - check routes)",
      "Routes differ; add one row per scheme if you want separate deadlines."),
    S("pwc", "PwC", ["PricewaterhouseCoopers"], FIRMS, "Graduate programme (check routes)"),
    S("ey", "EY", ["Ernst & Young", "Ernst and Young"], FIRMS, "Graduate programme (check routes)"),
    S("kpmg", "KPMG", [], FIRMS, "Graduate programme (check routes)"),
    S("bdo", "BDO", [], FIRMS, GENERIC),
    S("grant-thornton", "Grant Thornton", [], FIRMS, GENERIC),
    S("mazars", "Forvis Mazars", ["Mazars"], FIRMS, GENERIC),
    S("mckinsey", "McKinsey & Company", ["McKinsey"], FIRMS, GENERIC),
    S("bcg", "Boston Consulting Group", ["BCG"], FIRMS, GENERIC),
    S("bain", "Bain & Company", ["Bain"], FIRMS, GENERIC),
    S("oliver-wyman", "Oliver Wyman", [], FIRMS, GENERIC),
    S("accenture", "Accenture", [], FIRMS, GENERIC),
]
