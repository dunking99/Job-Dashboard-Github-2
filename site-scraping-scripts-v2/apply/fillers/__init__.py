"""One module per application platform. apply.py picks the module by the job's platform name.

A module may define:
  NAME            platform name as apply.platform_of / portals.sqlite spell it
  ACCOUNT         True when the site needs an account (sign-in / create-account step)
  read(job)       public question list -> dict(state, form_url, deadline, questions) or None (no public route)
                  job = dict(key, site, job_id, url, title, company, deadline); questions rows as apply.gh_questions
  form_url(url)   the URL to open for filling (default: the job's link)
  start(page, ctx)        from the job page to the first form page (click Apply, Apply manually, ...)
  before_page / fill_hook / is_review / find_next   optional overrides of fillers/engine.py
Greenhouse is still done inside apply.py itself (unchanged).
"""
import importlib

MODULES = {
    "Workday": "workday", "Oleeo": "oleeo", "Oracle": "oracle", "Taleo": "oracle", "SmartRecruiters": "smartrecruiters",
    "iCIMS": "icims", "SuccessFactors": "successfactors", "Ashby": "ashby", "Workable": "workable", "Lever": "lever",
    "Pinpoint": "pinpoint", "Teamtailor": "teamtailor", "Milkround": "milkround",
    "On the board: Milkround (easy apply)": "milkround", "Civil Service Jobs": "civilservice",
    "NHS Jobs": "nhsjobs", "Trac": "trac", "Eploy": "eploy", "iTrent": "itrent", "EPSO": "epso", "UN Inspira": "inspira",
    "JobTrain": "jobtrain", "Jobs Go Public": "jobsgopublic", "Eightfold": "eightfold",
    "Greenhouse": "greenhouse",
    "Jobvite": "jobvite",
    "Tribepad": "tribepad",
    "JazzHR": "jazzhr",
    "Breezy": "breezy",
    "Personio": "personio",
    "Dayforce": "dayforce",
    "UKG": "ukg",
    "BrassRing": "brassring",
    "Cornerstone": "cornerstone",
    "HiBob": "hibob",
    "TalentLink": "talentlink",
    "PageUp": "pageup",
    "Zoho Recruit": "zoho",
    "Phenom": "phenom",
    "HireHive": "hirehive",
    "Rippling": "rippling",
    "Cezanne": "cezanne",
    "Webrecruit": "webrecruit",
    "Kallidus": "kallidus",
    "TARGETconnect": "targetconnect",
    "HireRoad": "hireroad",
    "People HR": "peoplehr",
    "ContactHR": "contacthr",
    "JOIN": "join",
    "Avature": "avature",
    "BambooHR": "bamboohr", "Recruitee": "recruitee", "Employer link": "employer", "Taleo": "oracle",
}

# Platform names from portals.sqlite that are NOT an application system but a board / unknown link: the employer module
# presses Apply, follows the link and hands over to the right filler (or fills a plain form).
BOARD_PREFIXES = ("Unknown (", "Employer site", "Board link", "On the board:")


def name_for(platform):
    platform = platform or ""
    if platform in MODULES:
        return MODULES[platform]
    if platform == "" or platform.startswith(BOARD_PREFIXES):
        return "employer"
    return None


def get(platform):
    m = name_for(platform)
    return importlib.import_module(f"fillers.{m}") if m else None


def supported():
    return sorted(set(MODULES))


def modules():
    """{module file name: [platform names that use it]} (Oracle and Taleo share a module, so do the Milkround names)."""
    out = {}
    for plat, m in MODULES.items():
        out.setdefault(m, []).append(plat)
    return out
