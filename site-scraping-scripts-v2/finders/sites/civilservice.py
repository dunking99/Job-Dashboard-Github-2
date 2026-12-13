# Job Finder for Civil Service Jobs, added 10 Dec 2026.
#
# Run:  python ../server.py civilservice        (then open http://127.0.0.1:8529)
# Reads civilservice/civilservice.sqlite read-only. The "Update jobs" button runs civilservice/civilservice.py,
# ALWAYS with --pages: it reads every list page but never counts as a full run (a full run DELETES closed jobs).
# Not --new-only: that stops at the first page with nothing new, so an interrupted update could never catch up.
# Run by ../server.py, which executes this file inside itself (so ROOT, UNK, clean, JOBS etc. are available).

# =============================================================== SITE: Civil Service Jobs
LABEL = "Civil Service Jobs"
SOURCE = "civilservice"
PORT = int(os.environ.get("FINDER_PORT", "8529"))
SITE_DIR = ROOT / "civilservice"
DB_PATH = Path(os.environ.get("FINDER_DB") or SITE_DIR / "civilservice.sqlite")
USER_DB = Path(os.environ.get("FINDER_USER_DB") or ROOT.parent / "user_data" / "user_civilservice.sqlite")
SCRAPER = SITE_DIR / "civilservice.py"
NEEDS_CHROME = False                                  # the scraper opens its own visible Chrome
DEFAULT_RATE_TYPES = []
TOTAL_RE = r"^Site reports (\d+) jobs"
COUNTS_RE = r"jobs read, (\d+) new()"


def site_extras(con):
    """Grade and type of role, from the job pages."""
    try:
        rows = con.execute("select job_id, type_of_role, job_grade from job_details").fetchall()
    except sqlite3.Error:
        rows = []
    return {"details": {r[0]: (r[1] or "", r[2] or "") for r in rows}}


def split_values(text):
    return list(dict.fromkeys(v for v in (clean(p) for p in re.split(r"[\n|]", text)) if v))


def row_to_job(r, ex):
    role, grade = ex["details"].get(r["job_id"], ("", ""))
    location = clean(r["location"])
    return {
        "location": location, "loc": location.split(",")[0].strip(),
        "types": split_values(role), "sectors": split_values(grade),
        "contract": "", "commences": "", "deadline_text": "",
        "gone": False, "gone_note": "",              # closed = closing date passed
    }


def update_form():
    return {"types": []}


def build_command(o):
    cmd = [sys.executable, "-X", "utf8", "-u", str(SCRAPER), "--pages", "9999", "--delay", str(o["delay"])]
    if o["limit"]:
        cmd += ["--limit", str(o["limit"])]
    if o["mode"] == "listing":
        cmd.append("--no-details")
    return cmd


def parse_options(body, num):
    return {"types": [], "keyword": "",
            "limit": num("limit", 0, 0, 100000),
            "delay": max(1.5, min(10.0, float(body.get("delay") or 1.5))),
            "mode": "listing" if body.get("mode") == "listing" else "new",
            "backup": bool(body.get("backup", True))}


def is_full(o):
    return False      # closed jobs are judged by closing date only
# =============================================================== end of SITE
