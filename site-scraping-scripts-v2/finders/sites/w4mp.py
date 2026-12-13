# Job Finder for W4MP (Westminster and political jobs), added 10 Dec 2026.
#
# Run:  python ../server.py w4mp        (then open http://127.0.0.1:7528)
# Reads w4mp/w4mp.sqlite read-only. The "Update jobs" button runs w4mp/w4mp.py.
# Run by ../server.py, which executes this file inside itself (so ROOT, UNK, clean, JOBS etc. are available).

# =============================================================== SITE: W4MP
LABEL = "W4MP"
SOURCE = "w4mp"
PORT = int(os.environ.get("FINDER_PORT", "7528"))
SITE_DIR = ROOT / "w4mp"
DB_PATH = Path(os.environ.get("FINDER_DB") or SITE_DIR / "w4mp.sqlite")
USER_DB = Path(os.environ.get("FINDER_USER_DB") or ROOT.parent / "user_data" / "user_w4mp.sqlite")
SCRAPER = SITE_DIR / "w4mp.py"
NEEDS_CHROME = False                                  # the scraper runs its own hidden browser
DEFAULT_RATE_TYPES = []
TOTAL_RE = r"^Total jobs in CSV: (\d+)"
COUNTS_RE = r"New jobs saved to Database: (\d+)()"    # the scraper does not count refreshed jobs


def site_extras(con):
    return {}


def row_to_job(r, ex):
    """W4MP stores no job types, and the scraper keeps no list of live jobs: closed = closing date passed."""
    location = clean(r["location"])
    return {
        "location": location, "loc": location.split(",")[0].strip(),
        "types": [], "sectors": [], "contract": "", "commences": "", "deadline_text": "",
        "gone": False, "gone_note": "",
    }


def update_form():
    return {"types": []}


def build_command(o):
    return [sys.executable, "-X", "utf8", "-u", str(SCRAPER)]     # the scraper takes no options


def parse_options(body, num):
    return {"types": [], "keyword": "", "limit": 0, "delay": 1.0, "mode": "new",
            "backup": bool(body.get("backup", True))}


def is_full(o):
    return False      # the scraper cannot hide taken-down jobs, so no "full update" is claimed
# =============================================================== end of SITE
