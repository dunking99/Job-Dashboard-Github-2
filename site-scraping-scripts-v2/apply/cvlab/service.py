"""Glue between the lab and the Apply Desk: one place that knows how to get a job's title, company and advert, build its CV, and keep what was sent."""
import re
import sys
import urllib.parse

from . import adverts, compose, core, dupes, facts, fields, letters, sent, statements

DESK = None
_MEMO = {}


def bind(desk_module):
    global DESK
    DESK = desk_module


def desk():
    global DESK
    if DESK is None:
        for n in ("desk", "__main__"):
            m = sys.modules.get(n)
            if m is not None and hasattr(m, "row_by_key") and hasattr(m, "source_row"):
                DESK = m
                break
        else:
            sys.path.insert(0, str(core.APPLY))
            import desk as m
            DESK = m
    return DESK


def job_info(key):
    d = desk()
    r = d.row_by_key(key) or {}
    site, jid = core.split_key(key)
    try:
        src = d.source_row(site, jid) if jid else {}
    except Exception:
        src = {}
    clean = core.clean
    text = d.html_to_text(src.get("description")) if src.get("description") else ""
    return {"key": key, "known": bool(r or src), "title": r.get("title") or clean(src.get("title")), "company": r.get("company") or clean(src.get("company")),
            "location": r.get("location") or clean(src.get("location")), "salary": clean(src.get("salary")), "deadline": r.get("deadline") or "",
            "deadline_raw": r.get("deadline_raw") or clean(src.get("closing_date")), "job_url": r.get("job_url") or clean(src.get("job_url")),
            "apply_url": r.get("apply_url") or clean(src.get("apply_url")), "form_url": r.get("form_url") or "", "source_text": text, "site": site,
            "score": r.get("score"), "band": r.get("band") or ""}


def advert_for(key, info=None):
    info = info or job_info(key)
    text, origin = adverts.best_text(key, info["source_text"])
    return text, origin, info


def build_job(key, pdf=True):
    text, origin, info = advert_for(key)
    me = facts.load()
    memo_key = core.sha(key, info["title"], info["company"], text, me, pdf, [(d["id"], d["confirmed_hash"]) for d in statements.confirmed()], n=24)
    # picks and user field choices change the result too
    c = core.connect()
    try:
        extra = [tuple(r) for r in c.execute("SELECT statement_id, mode, pos FROM job_pick WHERE key=?", (key,))] + [tuple(r) for r in c.execute("SELECT field,by FROM job_field WHERE key=?", (key,))]
    finally:
        c.close()
    memo_key = core.sha(memo_key, extra, n=24)
    if memo_key in _MEMO:
        return _MEMO[memo_key]
    res = compose.build(key, info["title"], text, info["company"], with_pdf=pdf)
    res.update(info=info, advert_origin=origin, advert_text=text)
    if res.get("hash") and res.get("pages") == 1:
        sent.register_build(key, res["hash"], info["title"], info["company"])
    if len(_MEMO) > 48:
        _MEMO.clear()
    _MEMO[memo_key] = res
    return res


def forget_builds():
    _MEMO.clear()


def upload_cv(key):
    """-> (path or None, reason). The file the filler may upload: exactly one page, fresh, made from confirmed statements. Otherwise the box stays blank."""
    res = build_job(key, True)
    if not res.get("pdf"):
        return None, " ".join(res["reasons"][:2]) or "No CV could be made."
    if res.get("pages") != 1 or not res.get("ok"):
        return None, " ".join(res["reasons"][:2]) or "The CV is not one page."
    name = re.sub(r"[^A-Za-z0-9]+", "_", f"CV {res['layout']['header'].get('name', '')} {res['info']['company']}").strip("_")[:80]
    p = core.data_dir("upload") / f"{name}_{res['hash'][:8]}.pdf"
    core.atomic_write(p, res["pdf"])
    sent.register_build(key, res["hash"], res["info"]["title"], res["info"]["company"], uploaded=True)
    return str(p), ""


def desk_cv_build(key, pdf):
    """Same shape as the old desk.cv_build. Raises RuntimeError with the reason when no good CV can be made, so nothing is uploaded."""
    res = build_job(key, True)
    if pdf:
        path, why = upload_cv(key)
        if not path:
            raise RuntimeError(why)
        return {"html": res["html"], "html_path": "", "pdf_path": path, "pages": 1, "font": res["font"], "tailored": {"header": res["layout"]["header"]}}
    if not res.get("html"):
        raise FileNotFoundError(" ".join(res["reasons"][:2]) or "No CV could be made.")
    return {"html": res["html"], "pdf_path": None, "pages": res.get("pages"), "font": res["font"], "tailored": {"header": res["layout"]["header"]}}


def mark_sent(key, answers=None):
    """Called when the person says they pressed Submit (or the filler records it). Keeps everything."""
    res = build_job(key, True)
    info = res["info"]
    text, why = letters.approved_text(key, info["company"])
    return sent.snapshot(key, title=info["title"], company=info["company"], link=info["apply_url"] or info["form_url"] or info["job_url"],
                         advert_text=res["advert_text"], answers=answers or [], letter_text=text or "", field=res["plan"]["field"]["field"], cv_hash=res.get("hash") if res.get("pdf") else None)


def desk_fields_for(key):
    """The answers the filler recorded for this job's last run, as plain dicts (for the snapshot)."""
    try:
        import apply as ap
        A = ap.db()
        try:
            r = A.execute("SELECT run_at FROM fill_runs WHERE key=? ORDER BY id DESC LIMIT 1", (key,)).fetchone()
            run_at = r[0] if r else (A.execute("SELECT max(run_at) FROM fills WHERE key=?", (key,)).fetchone() or [None])[0]
            boxes = ap.get_fill_boxes(A, key, run_at) if run_at else []
        finally:
            A.close()
        return [{"page": b[0], "field": b[1], "question": b[2], "value": b[3], "source": b[4], "required": b[5], "why_blank": b[6]} for b in boxes]
    except Exception:
        return []


def q(key):
    return urllib.parse.quote(key, safe="")
