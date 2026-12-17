"""Which sites Jobs In knows about, where their data lives and what each one needs.

Nothing about ports is written here: the list of finders (key, label, port, folder) is IMPORTED from
../finders/all_sites/server.py (SITES), and the list of sources with no finder comes from ../sources.py.
What those two cannot say (does this site need me? which options does its Update form take? is a stopped
run safe to continue?) is written below in META, each line checked against the finder's site file
(finders/sites/<site>.py, parse_options) and the scraper it runs.
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                       # site-scraping-scripts-v2
DEFAULT_EVERY_DAYS = 3.5                 # "about twice a week"


# ----------------------------------------------------------------- option fields (what the Update form offers)
def F(name, label, kind="number", default=0, **kw):
    return dict(name=name, label=label, type=kind, default=default, **kw)


def f_types(label):
    return F("types", label, "types", [], help="Leave all unticked for everything. Ticking some makes it a partial update.")


f_limit = F("limit", "Stop after this many jobs (0 = no limit; a small number is a test run)", "number", 0, min=0, max=100000)
f_keyword = F("keyword", "Only jobs matching this word", "text", "")
f_backup = F("backup", "Copy the database to backups/ first", "checkbox", True)


def f_delay(default, lo=None):
    return F("delay", "Pause between requests (seconds)", "number", default, min=lo if lo is not None else default, max=30, step=0.25)


f_mode = F("mode", "What to read", "select", "new",
           choices=[["new", "New jobs only (stored jobs are skipped)"], ["all", "Everything again (slow; cannot be resumed from where it stopped)"]])

STD = [f_types("Only these"), f_limit, f_delay(1.0), f_mode, f_backup]

RESUME_STD = ("yes", "In 'new jobs only' mode stored jobs are skipped and each job is saved as it is read, so starting again "
                     "carries on. Not true for 'everything again', which re-reads all.")

META = {
    "bright": dict(
        source="brightnetwork", needs="chrome",
        needs_why="Opens its own Chrome window, and the site may show a browser check that only you can tick.",
        needs_do="Leave the Chrome window it opens alone; if a check box appears in it, tick it.",
        resume=("partly", "The list is read again from the start; the details step only reads jobs that still have no description, "
                          "and every job is saved as it is read. So a resume repeats the list but not the finished details."),
        details_hint="Run it with 'How deep' = job pages only.", records_site_total=False,
        fields=[f_types("Only these job types"),
                F("depth", "How deep", "select", "both", choices=[["both", "List, then job pages"], ["list", "List only"], ["details", "Job pages only (jobs still missing a description)"]]),
                F("scope", "Which jobs", "select", "all", choices=[["all", "All of them"], ["newest", "Newest pages only"]]),
                F("pages", "Pages (newest only)", "number", 10, min=1, max=100), f_limit, f_keyword,
                F("delay", "Pause between requests (seconds)", "number", 2, min=2, max=30),
                f_backup,
                F("logos", "Fetch missing logos afterwards", "checkbox", False),
                F("plan", "Only plan: count, do not save", "checkbox", False),
                F("auto_click", "Try to tick the browser check for me", "checkbox", False)]),
    "unihub": dict(
        source="unihub", needs="script", script_path="/api/unihub/script",
        needs_why="Reads UniHub through your own logged-in browser tab: you paste a script into that tab's console.",
        needs_do="Open UniHub in your browser (logged in), press 'Get the script' here, paste it into the console and press Enter.",
        resume=("yes", "The script skips jobs already stored, and each job is saved as it arrives. After a pause you must paste the script again."),
        records_site_total=False,
        fields=[F("mode", "What to read", "select", "new", choices=[["new", "New jobs only"], ["all", "Everything again"]]),
                F("delay", "Pause between jobs (seconds)", "number", 0.5, min=0.4, max=10, step=0.1), f_backup]),
    "prospects": dict(
        source="prospects", needs="", resume=RESUME_STD,
        fields=[f_types("Only these kinds of job"), f_keyword, f_limit, f_delay(0.25), f_mode, f_backup]),
    "targetjobs": dict(
        source="targetjobs", needs="",
        resume=("yes", "Stored jobs are skipped and each job is saved as it is read. A full update only takes seconds anyway."),
        fields=[f_types("Only these"), f_keyword, f_limit, f_delay(1.2), f_backup]),
    "milkround": dict(
        source="milkround", needs="chrome",
        needs_why="Uses its own Chrome window (debug port 9223) and the site may show a browser check.",
        needs_do="Leave the Chrome window it opens alone; if a check box appears in it, tick it.",
        resume=("partly", "The list is read again from the start; job pages are only read for jobs that still lack a description. "
                          "Each job is saved as it is read."),
        details_hint="Run it with 'How deep' = job pages only.",
        fields=[F("depth", "How deep", "select", "both", choices=[["both", "List, then job pages"], ["list", "List only"], ["details", "Job pages only"]]),
                F("pages", "Stop after this many pages (0 = all)", "number", 0, min=0, max=1000), f_limit,
                F("delay", "Pause between list pages (seconds)", "number", 2, min=1, max=30),
                F("detail_delay", "Pause between job pages (seconds)", "number", 1, min=0.5, max=30, step=0.5), f_backup]),
    "efinancialcareers": dict(
        source="efinancialcareers", needs="",
        resume=("no", "It does not skip stored jobs: a second run walks the list from page 1 again and refreshes every job it meets. "
                      "Nothing is lost (it saves after each page) but the work is repeated. Use fewer levels or pages to keep it short."),
        fields=[F("types", "Only these levels", "types", [], help="Nothing ticked = all three graduate levels."),
                F("scope", "Which jobs", "select", "graduate", choices=[["graduate", "Graduate levels (a few minutes)"], ["all", "Every job on the site (very large)"]]),
                F("pages", "Stop after this many pages (0 = all)", "number", 0, min=0, max=100), f_limit,
                F("delay", "Pause between requests (seconds)", "number", 2, min=2, max=30),
                F("preview", "Preview only: save nothing", "checkbox", False),
                F("backup", "Copy the database to backups/ first (needs 2 GB spare)", "checkbox", False)]),
    "nhsjobs": dict(source="nhsjobs", needs="", resume=RESUME_STD, fields=STD,
                    details_hint="Full descriptions are only read for jobs opened with the scraper's --details option."),
    "nhsscotland": dict(source="nhsscotland", needs="", resume=RESUME_STD, fields=STD),
    "jobsgopublic": dict(source="jobsgopublic", needs="", resume=RESUME_STD, fields=STD),
    "public_bodies": dict(source="public_bodies", needs="", resume=RESUME_STD, fields=STD),
    "prosple": dict(source="prosple", needs="",
                    resume=("yes", "Stored jobs are skipped unless their list entry changed, and each job is saved as it is read."),
                    fields=STD),
    "giveagradago": dict(source="giveagradago", needs="", resume=RESUME_STD, fields=STD),
    "gradfind": dict(source="gradfind", needs="", resume=RESUME_STD, fields=STD),
    "w4mp": dict(
        source="w4mp", needs="",
        note_auto="Runs its own hidden Chrome (it must be installed). No options.",
        resume=("yes", "Only jobs not yet stored are added, each saved as it is read. It never refreshes stored jobs."),
        details_hint="This scraper does not read descriptions at all.",
        fields=[f_backup]),
    "civilservice": dict(
        source="civilservice", needs="check",
        needs_why="Opens a visible Chrome window and the site shows a 'Quick Check' page that you must complete in it (it waits up to 15 minutes).",
        needs_do="Watch for the Chrome window it opens; if it shows 'Quick Check', complete it there.",
        resume=("partly", "The listing is read again; job pages are only read for jobs without details, and each is saved as it is read."),
        details_hint="Run a normal update ('New jobs, then their pages'): it reads the pages of jobs that have no details yet.",
        fields=[f_limit, f_delay(1.5),
                F("mode", "What to read", "select", "new", choices=[["new", "New jobs, then their pages"], ["listing", "Listing only"]]), f_backup]),
    "policy_orgs": dict(
        source="policy_orgs", needs="",
        note_auto="A few organisations sit behind a browser check; those are skipped and reported as blocked, the rest carry on.",
        resume=("partly", "Every organisation is listed again from the first; stored jobs' pages are skipped, and each job is saved as it is read."),
        fields=[f_limit, f_delay(1.0), f_backup]),
}
GENERIC = dict(needs="", resume=("unknown", "Not checked for this site: look at its scraper before relying on a resume."),
               fields=[f_backup], note_auto="No description of this site's options yet: it runs with the finder's own defaults.")

NOT_A_SITE = {"all"}                              # the combined "All Jobs" page is not a site
SOURCE_FOR = {"bright": "brightnetwork"}          # the finder's key differs from sources.py's key

_cache = {}


def all_sites_module():
    """The finders/all_sites/server.py module (imported, not run: it only starts things from main())."""
    if "mod" not in _cache:
        path = ROOT / "finders" / "all_sites" / "server.py"
        spec = importlib.util.spec_from_file_location("jobs_in_all_sites", str(path))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _cache["mod"] = mod
    return _cache["mod"]


def _sources():
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import sources
    return sources


def _site(key, label, port, folder, db, meta, kind):
    m = dict(GENERIC if kind == "finder" and not meta.get("fields") else {})
    m.update(meta)
    resume = m.get("resume") or ("unknown", "Not checked.")
    return {
        "key": key, "label": label, "port": port, "kind": kind, "dir": Path(folder), "db": Path(db),
        "source": m.get("source", key), "needs": m.get("needs", ""), "needs_why": m.get("needs_why", ""),
        "needs_do": m.get("needs_do", ""), "script_path": m.get("script_path", ""), "note_auto": m.get("note_auto", ""),
        "resume": resume[0], "resume_note": resume[1], "details_hint": m.get("details_hint", ""),
        "records_site_total": m.get("records_site_total", True),
        "fields": m.get("fields", []) if kind == "finder" else [],
    }


def load_catalogue():
    """-> (sites, starter). sites: list of dicts, finders first then check-only sources. starter(site) tries to start
    a finder that is down (it is all_sites' own start_site); None when this catalogue cannot start anything."""
    hook = os.environ.get("JOBS_IN_CATALOGUE")
    if hook:                                   # test hook: a JSON file describing fake sites
        data = json.loads(Path(hook).read_text(encoding="utf-8"))
        sites = []
        for s in data["sites"]:
            meta = dict(META.get(s["key"], {}), **s.get("meta", {}))
            if isinstance(meta.get("resume"), list):
                meta["resume"] = tuple(meta["resume"])
            sites.append(_site(s["key"], s["label"], s.get("port"), s["dir"], s["db"], meta, s.get("kind", "finder")))
        return sites, None
    mod = all_sites_module()
    src = _sources()
    sites, used = [], set()
    for s in mod.SITES:
        if s["key"] in NOT_A_SITE:
            continue
        source = SOURCE_FOR.get(s["key"], s["key"])
        meta = dict(META.get(s["key"], {}))
        meta.setdefault("source", source)
        if source in src.SOURCES:
            folder, db = src.SOURCES[source]["dir"], src.db_path(source)
        else:
            folder = s["dir"]
            db = Path(folder) / (s["key"] + ".sqlite")
        used.add(source)
        sites.append(_site(s["key"], s["label"], s["port"], folder, db, meta, "finder"))
    for source, info in src.SOURCES.items():
        if source not in used:
            sites.append(_site(source, info["label"], None, info["dir"], src.db_path(source), {"source": source}, "check-only"))
    return sites, (lambda site: mod.start_site(mod.BY_KEY[site["key"]]))
