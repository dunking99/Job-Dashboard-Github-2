# Job Finder for Policy organisations (think tanks and policy institutes), added 10 Dec 2026.
#
# Run:  python ../server.py policy_orgs        (then open http://127.0.0.1:7530)
# Reads policy_orgs/policy_orgs.sqlite read-only. The "Update jobs" button runs policy_orgs/policy_orgs.py.
# Run by ../server.py, which executes this file inside itself (so ROOT, UNK, clean, JOBS etc. are available).

# =============================================================== SITE: Policy organisations
LABEL = "Policy organisations"
SOURCE = "policy_orgs"
PORT = int(os.environ.get("FINDER_PORT", "7530"))
SITE_DIR = ROOT / "policy_orgs"
DB_PATH = Path(os.environ.get("FINDER_DB") or SITE_DIR / "policy_orgs.sqlite")
USER_DB = Path(os.environ.get("FINDER_USER_DB") or ROOT.parent / "user_data" / "user_policy_orgs.sqlite")
SCRAPER = SITE_DIR / "policy_orgs.py"
NEEDS_CHROME = False
DEFAULT_RATE_TYPES = []
TOTAL_RE = r"^(\d+) jobs listed across "
COUNTS_RE = r"New jobs saved: (\d+)\s+Refreshed: (\d+)"


def site_extras(con):
    """The jobs listed at the last complete run (job_order, written by the scraper)."""
    try:
        live = {r[0] for r in con.execute("select job_id from job_order")}
    except sqlite3.Error:
        live = set()
    return {"live": live}


def row_to_job(r, ex):
    location = clean(r["location"])
    company = clean(r["company"])
    gone = bool(ex["live"]) and r["job_id"] not in ex["live"]
    return {
        "location": location, "loc": location.split(";")[0].split(",")[0].strip(),
        "types": [company] if company else [], "sectors": [],
        "contract": "", "commences": "", "deadline_text": "",
        "gone": gone,
        "gone_note": "Not listed at the last full update: probably taken down." if gone else "",
    }


def update_form():
    return {"types": []}


def build_command(o):
    cmd = [sys.executable, "-X", "utf8", "-u", str(SCRAPER), "--delay", str(o["delay"])]
    if o["limit"]:
        cmd += ["--limit", str(o["limit"])]
    return cmd


def parse_options(body, num):
    return {"types": [], "keyword": "",
            "limit": num("limit", 0, 0, 100000),
            "delay": max(1.0, min(10.0, float(body.get("delay") or 1.0))),
            "mode": "new",
            "backup": bool(body.get("backup", True))}


def is_full(o):
    return not o["limit"]
# =============================================================== end of SITE
