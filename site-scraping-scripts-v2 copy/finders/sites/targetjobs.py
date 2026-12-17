# Job Finder for TARGETjobs: the same local web app as ../finder (Bright Network) and ../finder_unihub, showing the
# TARGETjobs jobs.
#
# Run:  python ../server.py targetjobs        (then open http://127.0.0.1:7509)
# The page needs nothing installed (Python's standard library only) and reads targetjobs/targetjobs.sqlite read-only.
# The "Update jobs" button runs targetjobs/targetjobs.py (unchanged), which needs the `requests` package (in venv-mac / venv).
#
# Everything site-specific is in the SITE block below; the rest is the same in finder_prospects, finder_targetjobs and
# finder_milkround.
# Run by ../server.py, which executes this file inside itself (so ROOT, UNK, clean, JOBS etc. are available).

# =============================================================== SITE: TARGETjobs
LABEL = "TARGETjobs"
SOURCE = "targetjobs"
PORT = int(os.environ.get("FINDER_PORT", "7509"))
SITE_DIR = ROOT / "targetjobs"
DB_PATH = Path(os.environ.get("TARGETJOBS_DB") or SITE_DIR / "targetjobs.sqlite")
USER_DB = Path(os.environ.get("FINDER_USER_DB") or ROOT.parent / "user_data" / "user_targetjobs.sqlite")   # your ratings, kept apart from the other finders'
SCRAPER = SITE_DIR / "targetjobs.py"     # unchanged; one request per 1,000 jobs, so a full update takes seconds
NEEDS_CHROME = False
DEFAULT_RATE_TYPES = ["Graduate job", "Internship"]
TOTAL_RE = r"read of (\d+) reported by the site"           # targetjobs.py's Summary line: the site's own count
COUNTS_RE = None                                           # targetjobs.py prints [new] / [refreshed] on every job
# the 22 sectors of the site's own Sector menu (copied from targetjobs.py); the data also has ~130 sub-sectors, not used here
TOP_SECTORS = {
    "Accounting & finance", "Agriculture, animals & plants", "Banking, insurance & financial services",
    "Charity, public & civil service", "Consulting", "Creative arts & design", "Engineering",
    "Hospitality, sport, leisure & tourism", "HR & recruitment", "Investment banking & fund management",
    "Languages, libraries & culture", "Law", "Management & business", "Marketing, advertising & PR",
    "Media, journalism & publishing", "Medical, healthcare & dental", "Procurement & supply chain",
    "Property, construction & QS", "Retail, business & commercial services", "Science, R&D, food industry",
    "Teaching & education", "Technology",
}


def site_extras(con):
    """The day of the last completed full update (TARGETjobs lists every open job in one search, so a stored job that
    was not in it has been taken down)."""
    return {"full": full_run().get("date", "")}


def unix_date(v):
    try:
        return datetime.fromtimestamp(int(v), tz=timezone.utc).date().isoformat() if v not in (None, "") else ""
    except (TypeError, ValueError, OSError):
        return ""


def row_to_job(r, ex):
    """One database row -> what the page shows. TARGETjobs keeps its extras in raw_record (the search document)."""
    try:
        raw = json.loads(r["raw_record"] or "{}")
    except ValueError:
        raw = {}
    location = clean(r["location"])
    gone = bool(ex["full"]) and (r["last_seen"] or "")[:10] < ex["full"]
    closing = clean(r["closing_date"])
    deadline = ""
    if not closing:
        deadline = "Register your interest" if raw.get("preregister") else ("Rolling" if raw.get("applicationOpen") else "")
    return {
        "location": location,
        "loc": location,
        "types": [t for t in (raw.get("opportunityType") or []) if t],
        "sectors": sorted({x for x in (raw.get("sectors") or []) if x in TOP_SECTORS}),
        "contract": "",
        "commences": unix_date(raw.get("opportunityStartDate")),
        "deadline_text": deadline,
        "gone": gone,
        "gone_note": "Not in TARGETjobs' list at the last full update: probably taken down." if gone else "",
    }


def update_form():
    """The options the Update panel offers (sent to the page)."""
    have = {}
    for j in JOBS:
        for t in j["types"]:
            have[t] = have.get(t, 0) + 1
    return {"types": [{"name": t, "have": n} for t, n in sorted(have.items())]}


def build_command(o):
    """Page options -> the targetjobs.py command line (the site's 'Latest' order, which is stable across pages)."""
    cmd = [sys.executable, "-X", "utf8", "-u", str(SCRAPER)]
    if o["keyword"]:
        cmd.append(o["keyword"])
    cmd += ["--sort", "latest", "--delay", str(o["delay"])]
    for t in o["types"]:
        cmd += ["--role-type", t]
    if o["limit"]:
        cmd += ["--limit", str(o["limit"])]
    return cmd


def parse_options(body, num):
    valid = {t for j in JOBS for t in j["types"]}
    return {"types": [t for t in (body.get("types") or []) if t in valid],
            "keyword": str(body.get("keyword") or "").strip()[:100],
            "limit": num("limit", 0, 0, 100000),
            "delay": max(1.2, min(30.0, float(body.get("delay") or 1.2))),
            "backup": bool(body.get("backup", True))}


def is_full(o):
    return not o["types"] and not o["keyword"] and not o["limit"]
# =============================================================== end of SITE
