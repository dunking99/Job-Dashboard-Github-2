# Job Finder for Public bodies: a copy of ../finder_prospects (same page and code; only the SITE block differs), made 25 Nov 2026.
#
# Run:  python ../server.py public_bodies        (then open http://127.0.0.1:8523)
# Reads public_bodies/public_bodies.sqlite read-only. The "Update jobs" button runs public_bodies/public_bodies.py.
# Run by ../server.py, which executes this file inside itself (so ROOT, UNK, clean, JOBS etc. are available).

# =============================================================== SITE: Public bodies
LABEL = "Public bodies"
SOURCE = "public_bodies"
PORT = int(os.environ.get("FINDER_PORT", "8523"))
SITE_DIR = ROOT / "public_bodies"
DB_PATH = Path(os.environ.get("FINDER_DB") or SITE_DIR / "public_bodies.sqlite")
USER_DB = Path(os.environ.get("FINDER_USER_DB") or ROOT.parent / "user_data" / "user_public_bodies.sqlite")   # your ratings, kept apart from the other finders'
SCRAPER = SITE_DIR / "public_bodies.py"
NEEDS_CHROME = False
DEFAULT_RATE_TYPES = []
TOTAL_RE = r"^(\d+) matching jobs on "                   # the site's own count, printed by the scraper
COUNTS_RE = r"New jobs saved: (\d+)\s+Refreshed: (\d+)"
EMPLOYERS = {'Bank of England': 'boe', 'Financial Conduct Authority': 'fca', 'Ofcom': 'ofcom', "Information Commissioner's Office": 'ico', 'The National Archives': 'nationalarchives', 'British Council': 'britishcouncil', 'BBC': 'bbc', 'Scottish Government': 'scotgov', 'Northern Ireland Assembly': 'niassembly'}


def cap(s):
    return s[:1].upper() + s[1:] if s else s


def site_extras(con):
    """The jobs the site listed at the last complete run (job_order, written by the scraper)."""
    try:
        live = {r[0] for r in con.execute("select job_id from job_order")}
    except sqlite3.Error:
        live = set()
    return {"live": live}


def row_to_job(r, ex):
    try:
        raw = json.loads(r["raw_record"] or "{}")
    except ValueError:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    api = raw.get("api") or {}
    card = raw.get("card") or {}
    lst = raw.get("list") or {}
    j_company = clean(r["company"])
    jid = str(r["job_id"])
    gone = bool(ex["live"]) and jid not in ex["live"]
    types = [cap(str(t)) for t in ([j_company] if j_company else []) if t]
    sectors = [cap(str(t)) for t in ([raw.get("platform")] if raw.get("platform") else []) if t]
    return {
        "location": clean(r["location"]),
        "loc": clean(r["location"]).split(";")[0].split(",")[-1].strip() if clean(r["location"]) else "",
        "types": types, "sectors": sectors, "contract": "", "commences": "", "deadline_text": "",
        "gone": gone,
        "gone_note": "Not in Public bodies' list at the last full update: probably taken down." if gone else "",
    }


def update_form():
    have = {}
    for j in JOBS:
        for t in j["types"]:
            have[t] = have.get(t, 0) + 1
    if EMPLOYERS:
        return {"types": [{"name": n, "have": have.get(n, 0)} for n in sorted(EMPLOYERS)]}
    return {"types": []}


def build_command(o):
    """Page options -> the scraper's command line. A run with no limit (and, for public bodies, no employer ticked) is
    a full run: the scraper then saves the list of live jobs, and stored jobs it no longer lists are hidden as closed."""
    cmd = [sys.executable, "-X", "utf8", "-u", str(SCRAPER), "--delay", str(o["delay"])]
    if EMPLOYERS and o["types"]:
        cmd += ["--only", ",".join(EMPLOYERS[t] for t in o["types"] if t in EMPLOYERS)]
    if o["limit"]:
        cmd += ["--limit", str(o["limit"])]
    if o["mode"] == "all":
        cmd.append("--force") if SOURCE == "public_bodies" else None
    cmd += []
    return cmd


def parse_options(body, num):
    valid = set(EMPLOYERS)
    return {"types": [t for t in (body.get("types") or []) if t in valid],
            "keyword": "",
            "limit": num("limit", 0, 0, 100000),
            "delay": max(1.0, min(10.0, float(body.get("delay") or 1.0))),
            "mode": "all" if body.get("mode") == "all" else "new",
            "backup": bool(body.get("backup", True))}


def is_full(o):
    return not o["types"] and not o["limit"]
# =============================================================== end of SITE
