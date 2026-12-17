# Job Finder for Milkround: the same local web app as ../finder (Bright Network) and ../finder_unihub, showing the
# Milkround jobs.
#
# Run:  python ../server.py milkround        (then open http://127.0.0.1:7510)
# The page needs nothing installed (Python's standard library only) and reads milkround/milkround.sqlite read-only.
# The "Update jobs" button runs milkround/milkround_full.py (a copy of milkround.py, which is unchanged) in Milkround's own
# Chrome (port 9223), which this server opens by itself if it is not open. It needs playwright (in venv-mac / venv).
# Milkround refuses addresses outside the UK ("Access Denied"): a VPN must be set to the UK.
#
# Everything site-specific is in the SITE block below; the rest is the same in finder_prospects, finder_targetjobs and
# finder_milkround.
# Run by ../server.py, which executes this file inside itself (so ROOT, UNK, clean, JOBS etc. are available).

# =============================================================== SITE: Milkround
LABEL = "Milkround"
SOURCE = "milkround"
PORT = int(os.environ.get("FINDER_PORT", "7510"))
SITE_DIR = ROOT / "milkround"
DB_PATH = Path(os.environ.get("MILKROUND_DB") or SITE_DIR / "milkround.sqlite")
USER_DB = Path(os.environ.get("FINDER_USER_DB") or ROOT.parent / "user_data" / "user_milkround.sqlite")   # your ratings, kept apart from the other finders'
SCRAPER = SITE_DIR / "milkround_full.py"   # copy of milkround.py that also reads each job's page (full description)
NEEDS_CHROME = True                        # Milkround's own Chrome, port 9223 (Bright Network's is 9222)
DEFAULT_RATE_TYPES = ["Full-time", "Apprenticeship", "Internship"]
TOTAL_RE = r"site reports (\d+)\)"          # milkround_full.py's list Summary line: the site's own count
COUNTS_RE = None                           # milkround_full.py prints [new] / [refreshed] on every job
TYPES = {"FULL_TIME": "Full-time", "PART_TIME": "Part-time", "CONTRACTOR": "Contract", "TEMPORARY": "Temporary",
         "APPRENTICE": "Apprenticeship", "INTERN": "Internship", "VOLUNTEER": "Volunteering", "PER_DIEM": "Per day", "OTHER": "Other"}


def site_extras(con):
    """The day of the last completed full list run (a stored job that was not in that list has been taken down)."""
    return {"full": full_run().get("date", "")}


def row_to_job(r, ex):
    """One database row -> what the page shows. raw_record = the results card; raw_record.detail = what the job's own
    page gave (full description, contract type, industry), or {"gone": true} if the page said 410 Gone."""
    try:
        raw = json.loads(r["raw_record"] or "{}")
    except ValueError:
        raw = {}
    det = raw.get("detail") or {}
    location = clean(r["location"])
    types = [TYPES.get(str(t).upper(), str(t).replace("_", " ").title()) for t in (det.get("employmentType") or []) if t]
    industry = (det.get("industry") or "").split(",")[0].strip()
    gone = bool(det.get("gone")) or (bool(ex["full"]) and (r["last_seen"] or "")[:10] < ex["full"])
    note = ""
    if det.get("gone"):
        note = "Milkround says this job has been taken down (checked " + det.get("checked", "") + ")."
    elif gone:
        note = "Not in Milkround's list at the last full update: probably taken down."
    elif not det:
        note = "Only the short preview from the results list is stored. The next update reads the full description."
    return {
        "location": location,
        "loc": re.split(r"[,(]", location)[0].strip(),
        "types": types,
        "sectors": [industry] if industry and industry.lower() != "no discipline" else [],
        "contract": ", ".join(types),
        "commences": "",
        "deadline_text": "",
        "gone": gone,
        "gone_note": note,
    }


def update_form():
    """The options the Update panel offers (sent to the page)."""
    todo = sum(1 for j in JOBS if is_open(j) and "Only the short preview" in j["gone_note"])
    return {"types": [], "need_details": todo}


def build_command(o):
    cmd = [sys.executable, "-X", "utf8", "-u", str(SCRAPER), "--delay", str(o["delay"]), "--detail-delay", str(o["detail_delay"])]
    if o["depth"] == "list":
        cmd.append("--no-details")
    elif o["depth"] == "details":
        cmd.append("--details-only")
    if o["pages"]:
        cmd += ["--pages", str(o["pages"])]
    if o["limit"]:
        cmd += ["--limit", str(o["limit"])]
    return cmd


def parse_options(body, num):
    return {"depth": body.get("depth") if body.get("depth") in ("list", "details", "both") else "both",
            "pages": num("pages", 0, 0, 1000), "limit": num("limit", 0, 0, 100000),
            "delay": max(1.0, min(30.0, float(body.get("delay") or 2))),
            "detail_delay": max(0.5, min(30.0, float(body.get("detail_delay") or 1))),
            "backup": bool(body.get("backup", True))}


def is_full(o):
    return o["depth"] != "details" and not o["pages"] and not o["limit"]
# =============================================================== end of SITE
