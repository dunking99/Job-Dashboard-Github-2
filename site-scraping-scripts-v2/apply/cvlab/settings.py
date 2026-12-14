"""One settings file for every app (apply/cvlab_settings.json). Missing or broken -> the defaults below. Only settings that do something."""
import copy

from . import core

FIELDS = ["finance", "policy", "consulting", "research", "technology", "security", "other"]
FIELD_LABEL = {"finance": "Finance", "policy": "Policy and politics", "consulting": "Consulting", "research": "Research",
               "technology": "Technology and AI", "security": "Security and risk", "other": "Other", "unsure": "Unsure"}
DEFAULTS = {
    "locations": ["London"],                 # used by the "My places" filter on the Jobs page
    "fields": ["finance", "policy", "consulting", "research", "technology", "security"],   # fields shown by default on the Jobs page
    "hide_outside_uk": True,                 # Jobs page: hide jobs known to be outside the UK (shown as a count)
    "hide_unpaid": True,                     # Jobs page: hide unpaid / voluntary roles (shown as a count you can open)
    "collapse_copies": True,                 # Jobs page: one row for the same job on several sites
    "refresh_days": {"default": 3.5},        # how often each site should be refreshed; the Timeline warns when a site is overdue
    "closing_soon_days": 7,                  # the Timeline and the warning on a saved job
    "fetch_delay_seconds": 5,                # pause between two requests to the same site when fetching adverts
}
SENSE = {"locations": list, "fields": list, "hide_outside_uk": bool, "hide_unpaid": bool, "collapse_copies": bool,
         "refresh_days": dict, "closing_soon_days": int, "fetch_delay_seconds": (int, float)}


def get():
    out = copy.deepcopy(DEFAULTS)
    cur = core.read_json(core.settings_path(), {}) or {}
    if isinstance(cur, dict):
        for k, v in cur.items():
            if k in SENSE and isinstance(v, SENSE[k]) and not (isinstance(v, bool) and SENSE[k] is not bool):
                out[k] = v
    out["fields"] = [f for f in out["fields"] if f in FIELDS]
    return out


def save(changes):
    cur = core.read_json(core.settings_path(), {}) or {}
    if not isinstance(cur, dict):
        cur = {}
    for k, v in changes.items():
        if k in SENSE and isinstance(v, SENSE[k]):
            cur[k] = v
    core.backup_file(core.settings_path())
    core.atomic_write(core.settings_path(), __import__("json").dumps(cur, indent=2, ensure_ascii=False))
    return get()


def refresh_days_for(site):
    r = get()["refresh_days"]
    try:
        return float(r.get(site, r.get("default", 3.5)))
    except (TypeError, ValueError):
        return 3.5
