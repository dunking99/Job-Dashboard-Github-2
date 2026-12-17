"""Row filters for the combined Jobs page. Each says how many jobs it removes; unknown values are never hidden silently."""
import re

from . import core, dupes, fields, settings

REMOTE = re.compile(r"\b(remote|work from home|home.?based|wfh|fully remote)\b", re.I)
UNPAID = re.compile(r"\b(unpaid|voluntary|volunteer(ing)?|no pay|expenses only|unsalaried|without pay|£0\b)\b", re.I)
_FIELD_CACHE = {}


def field_of(title):
    t = title or ""
    r = _FIELD_CACHE.get(t)
    if r is None:
        if len(_FIELD_CACHE) > 400000:
            _FIELD_CACHE.clear()
        c = fields.from_title(t)
        r = _FIELD_CACHE[t] = c[0] if c else "unsure"
    return r


def is_london(loc):
    return bool(dupes.LONDON.search(loc or ""))


def has_location(loc):
    return bool((loc or "").strip()) and (loc or "").strip() != core.UNK


def is_remote(loc, title=""):
    return bool(REMOTE.search(f"{loc or ''} {title or ''}"))


def is_unpaid(salary, title=""):
    return bool(UNPAID.search(f"{salary or ''} {title or ''}"))


def derived(r):
    """(field, is_london, has_location, is_remote, is_unpaid) worked out once and kept on the row."""
    d = r.get("_nd")
    if d is None:
        loc, t = r.get("location"), r.get("title") or ""
        d = r["_nd"] = (field_of(t), is_london(loc), has_location(loc), is_remote(loc, t), is_unpaid(r.get("salary"), t),
                        not (r.get("salary") or "").strip() or r.get("salary") == core.UNK)
    return d


def applied_keys():
    """Keys of jobs already applied to (kept by us); copies are matched through the duplicate marks."""
    c = core.connect()
    try:
        have = {r[0] for r in c.execute("SELECT key FROM sent")}
    finally:
        c.close()
    return have


def apply_filters(rows, params, key_of, advert_len_of=None, applied=None):
    """rows: dicts with title, location, salary. params: {name: [values]}. -> (kept rows, report) where report says what each filter removed.
    key_of(row) -> desk key. Unknown location or salary is kept and counted."""
    g = lambda k, d="": (params.get(k) or [d])[0]
    st = settings.get()
    rep = {"unpaid_removed": 0, "unknown_location_kept": 0, "unknown_salary": 0, "no_advert_removed": 0, "applied_removed": 0,
           "field_removed": 0, "london_removed": 0, "remote_removed": 0}
    want_fields = set(params.get("field", []))
    london, remote = g("london") == "1", g("remote") == "1"
    hide_unpaid = g("hide_unpaid", "1" if st["hide_unpaid"] else "0") == "1"
    has_adv, not_applied = g("has_advert") == "1", g("not_applied") == "1"
    applied = applied if applied is not None else (applied_keys() if not_applied else set())
    out = []
    for r in rows:
        fld, lon, hasloc, rem, unp, nosal = derived(r)
        if not hasloc:
            rep["unknown_location_kept"] += 1
        if nosal:
            rep["unknown_salary"] += 1
        if want_fields and fld not in want_fields:
            rep["field_removed"] += 1
            continue
        if london and hasloc and not lon:
            rep["london_removed"] += 1
            continue
        if remote and not rem:
            rep["remote_removed"] += 1
            continue
        if hide_unpaid and unp:
            rep["unpaid_removed"] += 1
            continue
        if has_adv and advert_len_of and (advert_len_of(r) or 0) < 300:
            rep["no_advert_removed"] += 1
            continue
        if not_applied and any(k in applied for k in dupes.copies_of(key_of(r))):
            rep["applied_removed"] += 1
            continue
        out.append(r)
    return out, rep


def collapse(rows, key_of):
    """One row per group of copies: the best copy to apply through, with the others listed. Rows are returned in their old order."""
    m, g = dupes.marks()
    seen, out = set(), []
    for r in rows:
        k = key_of(r)
        gid = m.get(k)
        if not gid:
            out.append(r)
            continue
        if gid in seen:
            continue
        seen.add(gid)
        out.append(r)
        r["copies"] = len(g[gid])
    return out
