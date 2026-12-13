# Job Finder for Give a Grad a Go: a copy of ../finder_nhsjobs (same page and code; only the SITE block differs).
#
# Run:  python ../server.py giveagradago        (then open http://127.0.0.1:7526)
# Reads giveagradago/giveagradago.sqlite read-only. The "Update jobs" button runs giveagradago/giveagradago.py.
# Give a Grad a Go: graduate jobs from its public jobs feed
# Run by ../server.py, which executes this file inside itself (so ROOT, UNK, clean, JOBS etc. are available).

# =============================================================== SITE: Give a Grad a Go
LABEL = "Give a Grad a Go"
SOURCE = "giveagradago"
PORT = int(os.environ.get("FINDER_PORT", "7526"))
SITE_DIR = ROOT / "giveagradago"
DB_PATH = Path(os.environ.get("FINDER_DB") or SITE_DIR / "giveagradago.sqlite")
USER_DB = Path(os.environ.get("FINDER_USER_DB") or ROOT.parent / "user_data" / "user_giveagradago.sqlite")   # your ratings, kept apart from the other finders'
SCRAPER = SITE_DIR / "giveagradago.py"
NEEDS_CHROME = False
DEFAULT_RATE_TYPES = []
TOTAL_RE = r"^(\d+) matching jobs on "
COUNTS_RE = r"New jobs saved: (\d+)\s+Refreshed: (\d+)"
EMPLOYERS = {}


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
    """One database row -> what the page shows. These scrapers keep job_types, sectors, contract and deadline_text in
    raw_record (see the scraper's NOTES.md)."""
    try:
        raw = json.loads(r["raw_record"] or "{}")
    except ValueError:
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    loc = clean(r["location"])
    jid = str(r["job_id"])
    gone = bool(ex["live"]) and jid not in ex["live"]
    types = [cap(str(t)) for t in (raw.get("job_types") or []) if t and str(t) != UNK]
    sectors = [cap(str(t)) for t in (raw.get("sectors") or []) if t and str(t) != UNK]
    return {
        "location": loc,
        "loc": loc.split(";")[0].split(",")[-1].strip() if loc else "",
        "types": types, "sectors": sectors, "contract": clean(raw.get("contract")) if raw.get("contract") else "",
        "commences": clean(raw.get("start_date")) if raw.get("start_date") else "",
        "deadline_text": clean(raw.get("deadline_text")) if raw.get("deadline_text") else "",
        "gone": gone,
        "gone_note": "Not in the site's list at the last full update: probably taken down." if gone else "",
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
    cmd += ["--details"] if o["mode"] == "all" else []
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
