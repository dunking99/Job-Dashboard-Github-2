"""Choose which confirmed statements go on the CV for one job, fit them to ONE A4 page by a fixed list of steps, and make the files.

The same job always gives the same CV. Nothing is written by this code: every word on the page is a confirmed statement's own wording."""
import json
import re

from . import core, fields, render, statements, textutil
from .settings import FIELD_LABEL

FONT_STEPS = [10.5, 10.0, 9.5, 9.0]
MIN_FONT = 9.0
FIT_ORDER = [
    "1. Full wordings at 10.5 pt.",
    "2. Same wordings, smaller type: 10, then 9.5, then 9 pt (never smaller).",
    "3. Short wordings (where a statement has one) at 9 pt.",
    "4. Drop the weakest bullets one at a time. Every job or course keeps its strongest bullet; anything you forced in stays.",
    "5. Drop the weakest skills lines (one is always kept).",
    "6. Drop whole optional projects (only sections marked as reorderable), weakest first.",
    "If it still does not fit, no file is made and the screen says why.",
]
SECTION_ORDER = statements.SECTION_ORDER


def advert_state(text):
    t = textutil.to_text(text or "")
    n = len(t)
    return {"state": "none" if n < 40 else "stub" if n < 300 else "short" if n < 800 else "full", "chars": n}


def _score(d, field, adv_words, adv_text):
    s = 0.0
    why = []
    if field in d["tags"]:
        s += 10
        why.append(f"tagged {FIELD_LABEL.get(field, field)}")
    cw = textutil.content_words(d["text"] + " " + " ".join(d["tags"]))
    hit = sorted(cw & adv_words)
    if hit:
        s += min(len(hit), 6) * 2
        why.append("advert words: " + ", ".join(hit[:4]))
    sk = sorted((textutil.words(d["text"]) & textutil.SKILLS) & adv_words)
    if sk:
        s += 3 * len(sk)
        why.append("tool in advert: " + ", ".join(sk[:3]))
    return s, "; ".join(why) or "no particular match"


def _pick_state(key, c):
    out = {}
    for r in c.execute("SELECT statement_id, mode, pos FROM job_pick WHERE key=?", (key,)):
        out[r["statement_id"]] = (r["mode"], r["pos"])
    return out


def set_pick(key, sid, mode, pos=0):
    if mode not in ("in", "out", "pin", "clear"):
        raise ValueError("bad mode")
    c = core.connect()
    try:
        if mode == "clear":
            c.execute("DELETE FROM job_pick WHERE key=? AND statement_id=?", (key, sid))
        else:
            c.execute("INSERT OR REPLACE INTO job_pick VALUES(?,?,?,?)", (key, sid, mode, pos))
        c.commit()
    finally:
        c.close()


def make_plan(key, title, advert_text="", company=""):
    """What would go on the CV before fitting. Only confirmed statements are even looked at."""
    c = core.connect()
    try:
        all_rows = statements.all_rows(c)
        picks = _pick_state(key, c)
    finally:
        c.close()
    ok = [d for d in all_rows if statements.usable(d)]
    adv = advert_state(advert_text)
    fld = fields.decide(key, title, advert_text if adv["state"] != "none" else "")
    field = fld["field"]
    adv_words = textutil.content_words(advert_text) | {w for w in textutil.content_words(title) for _ in (0,)}
    notes, left = [], []
    if adv["state"] in ("none", "stub"):
        notes.append(("There is no advert text" if adv["state"] == "none" else "The advert text is only a stub") +
                      f", so this CV is the default for {FIELD_LABEL.get(field, field)} jobs, chosen from the title alone. Fetch or paste the advert to tailor it.")
    if field == "unsure":
        notes.append("The job field could not be told from the title, so the default summary and the first-ranked statements are used. Choose a field above to change that.")
    by_id = {d["id"]: d for d in ok}
    unconf = [d for d in all_rows if not statements.usable(d) and d["state"] != "rejected" and d["kind"] != "item"]

    def sc(d):
        s, why = _score(d, field, adv_words, advert_text)
        m = picks.get(d["id"])
        if m and m[0] in ("in", "pin"):
            s += 1000 - (m[1] if m[0] == "pin" else 0)
            why = "you forced it in; " + why
        return s, why

    # summary: the best confirmed summary (one per group); a tie goes to the earliest in your list
    sums = [d for d in ok if d["kind"] == "summary" and picks.get(d["id"], ("",))[0] != "out"]
    summary = None
    if sums:
        ranked = sorted(sums, key=lambda d: (-sc(d)[0], d["sort"], d["id"]))
        summary = ranked[0]
        sm_why = sc(summary)[1]
        if field in textutil.words(" ".join(summary["tags"])) or field in summary["tags"]:
            pass
        elif field not in ("unsure", "other"):
            notes.append(f"No confirmed summary is tagged {FIELD_LABEL.get(field, field)}; the first one in your list was used.")
        for d in ranked[1:]:
            left.append({"id": d["id"], "text": d["text"], "why": "another summary fits this job better"})
    sections = []
    cand_bullets = {}
    items = [d for d in ok if d["kind"] == "item"]
    for it in items:
        bl = [d for d in ok if d["kind"] == "bullet" and d["item_id"] == it["id"]]
        seen, keep = set(), []
        for d in sorted(bl, key=lambda d: (-sc(d)[0], d["sort"], d["id"])):
            mode = picks.get(d["id"], ("",))[0]
            if mode == "out":
                left.append({"id": d["id"], "text": d["text"], "why": "you chose to leave it out of this CV"})
                continue
            if d["group_id"] in seen:
                left.append({"id": d["id"], "text": d["text"], "why": "says the same as a statement already used (one per group)"})
                continue
            seen.add(d["group_id"])
            keep.append(d)
        pinned = sorted([d for d in keep if picks.get(d["id"], ("",))[0] == "pin"], key=lambda d: picks[d["id"]][1])
        rest = [d for d in keep if d not in pinned]
        cand_bullets[it["id"]] = pinned + rest
    # bullets whose parent item is not confirmed can never appear
    for d in all_rows:
        if d["kind"] == "bullet" and statements.usable(d) and d["item_id"] not in by_id:
            left.append({"id": d["id"], "text": d["text"], "why": "its job, course or project is not confirmed (or not chosen)" if d["item_id"] else "it is not placed under any job, course or project"})
    for title_ in sorted({it["section"] or "Other" for it in items}, key=lambda t: SECTION_ORDER.index(t) if t in SECTION_ORDER else 99):
        sec_items = []
        for pos, it in enumerate([i for i in items if (i["section"] or "Other") == title_]):
            bl = cand_bullets.get(it["id"], [])
            rel = sum(sc(b)[0] for b in bl[:3]) + (sc(it)[0] if field in it["tags"] else 0)
            sec_items.append({"item": it, "bullets": [{"stmt": b, "score": sc(b)[0], "why": sc(b)[1], "forced": picks.get(b["id"], ("",))[0] in ("in", "pin")} for b in bl],
                              "rel": rel, "pos": pos, "force_in": picks.get(it["id"], ("",))[0] in ("in", "pin")})
        reorder = any(i["item"]["meta"].get("reorder") for i in sec_items)
        if reorder:
            sec_items.sort(key=lambda x: (-x["rel"], x["pos"]))
        sections.append({"title": title_, "reorder": reorder, "items": sec_items})
    sk_all = [d for d in ok if d["kind"] == "skill" and picks.get(d["id"], ("",))[0] != "out"]
    seen, skills = set(), []
    for d in sorted(sk_all, key=lambda d: (-sc(d)[0], d["sort"], d["id"])):
        if d["group_id"] in seen:
            left.append({"id": d["id"], "text": d["text"], "why": "says the same as a skills line already used (one per group)"})
            continue
        seen.add(d["group_id"])
        skills.append({"stmt": d, "score": sc(d)[0]})
    skills.sort(key=lambda s: (-s["score"], s["stmt"]["sort"]))
    return {"key": key, "title": title, "company": company, "field": fld, "advert": adv, "summary": summary, "sections": sections, "skills": skills,
            "left_out": left, "notes": notes, "unconfirmed_count": len(unconf), "header": None}


def _wording(d, mode):
    if mode == "short" and d.get("short"):
        return d["short"]
    return d["text"]


def _layout(plan, font, mode, facts_header):
    secs = []
    for s in plan["sections"]:
        its = []
        for it in s["items"]:
            m = it["item"]["meta"]
            its.append({"org": m.get("org", ""), "role": m.get("role", ""), "place": m.get("place", ""), "dates": m.get("dates", ""),
                        "bullets": [_wording(b["stmt"], mode) for b in it["bullets"]], "ids": [it["item"]["id"]] + [b["stmt"]["id"] for b in it["bullets"]]})
        secs.append({"title": s["title"], "items": its})
    sm = plan["summary"]
    return {"header": facts_header, "summary": _wording(sm, mode) if sm else "", "summary_id": sm["id"] if sm else "", "sections": secs,
            "skills": [{"label": k["stmt"]["meta"].get("label", ""), "text": _wording(k["stmt"], mode), "id": k["stmt"]["id"]} for k in plan["skills"]],
            "font": font}


def estimate_pages(layout):
    """A quick guess of the page count (1.0 = exactly full), used to skip hopeless tries before asking Chrome."""
    fs = layout["font"]
    cpl = 182 / (0.5 * fs * 0.3528)                           # characters per line at ~0.5 em average width
    lh = fs * 1.28 * 0.3528                                   # one line, in mm
    h = lh * 2.05 * 1.15 + lh + 2.5
    if layout["summary"]:
        h += lh * (len(layout["summary"]) // cpl + 1) + 1.4
    for s in layout["sections"]:
        if s["items"]:
            h += lh * 1.02 + 4.2
        for it in s["items"]:
            h += lh * 2 + 1.4
            for b in it["bullets"]:
                h += lh * (len(b) // (cpl - 3) + 1) + 0.35
    if layout["skills"]:
        h += lh * 1.02 + 4.2
        for k in layout["skills"]:
            h += lh * ((len(k["label"]) + len(k["text"])) // cpl + 1) + 0.7
    return h / 275.0


class Fitter:
    def __init__(self, plan, header, use_chrome=True):
        self.plan, self.header, self.use_chrome = plan, header, use_chrome and bool(render.find_chrome())
        self.cache, self.chrome_calls = {}, 0

    def pages(self, layout):
        """(pages, verified_by_a_real_render, pdf_bytes_or_None)"""
        h = render.render_html(layout)
        k = core.sha(h)
        if k in self.cache:
            return self.cache[k]
        est = estimate_pages(layout)
        if not self.use_chrome:
            r = (1 if est <= 1.0 else 2, False, None)
        elif est > 1.25:
            r = (2, False, None)                                # far too long: no need to ask Chrome
        else:
            try:
                pdf = render.html_to_pdf(h)
                self.chrome_calls += 1
                r = (render.pdf_pages(pdf), True, pdf)
            except RuntimeError as ex:
                self.use_chrome = False
                self.chrome_error = str(ex)
                r = (1 if est <= 1.0 else 2, False, None)
        self.cache[k] = r
        return r


def _droppable_bullets(plan):
    out = []
    for si, s in enumerate(plan["sections"]):
        for ii, it in enumerate(s["items"]):
            for bi, b in enumerate(it["bullets"]):
                if bi == 0 or b["forced"]:
                    continue
                out.append((b["score"], -si, -ii, -bi))
    return sorted(out)


def fit(plan, header, use_chrome=True):
    """Runs the fixed steps. Mutates plan (drops), records every drop in plan['left_out']. -> result dict"""
    f = Fitter(plan, header, use_chrome)
    tries = [(fs, "default") for fs in FONT_STEPS] + [(MIN_FONT, "short")]
    log = []
    for fs, mode in tries:
        lay = _layout(plan, fs, mode, header)
        pg, ver, pdf = f.pages(lay)
        log.append(f"{fs} pt, {mode} wordings: {'fits' if pg == 1 else 'too long'}")
        if pg == 1:
            return {"fits": True, "layout": lay, "pdf": pdf, "verified": ver, "steps": log, "font": fs, "wording": mode, "chrome_calls": f.chrome_calls}
    dropped = 0
    while True:
        cands = _droppable_bullets(plan)
        if cands:
            _, si, ii, bi = cands[0]
            b = plan["sections"][-si]["items"][-ii]["bullets"].pop(-bi)
            plan["left_out"].append({"id": b["stmt"]["id"], "text": b["stmt"]["text"], "why": "no room on one page: it scored lowest among the bullets that could be dropped"})
        elif len(plan["skills"]) > 1:
            k = min(plan["skills"][1:], key=lambda s: s["score"]) if len(plan["skills"]) > 1 else None
            plan["skills"].remove(k)
            plan["left_out"].append({"id": k["stmt"]["id"], "text": k["stmt"]["text"], "why": "no room on one page: weakest skills line"})
        else:
            opt = [(it["rel"], si, ii) for si, s in enumerate(plan["sections"]) if s["reorder"] for ii, it in enumerate(s["items"]) if not it["force_in"]]
            if not opt:
                log.append("nothing left that may be dropped")
                lay = _layout(plan, MIN_FONT, "short", header)
                return {"fits": False, "layout": lay, "pdf": None, "verified": f.use_chrome, "steps": log, "font": MIN_FONT, "wording": "short",
                        "chrome_calls": f.chrome_calls, "dropped": dropped}
            _, si, ii = min(opt)
            it = plan["sections"][si]["items"].pop(ii)
            for b in it["bullets"]:
                plan["left_out"].append({"id": b["stmt"]["id"], "text": b["stmt"]["text"], "why": "no room on one page: its whole project was dropped (weakest)"})
            plan["left_out"].append({"id": it["item"]["id"], "text": it["item"]["text"], "why": "no room on one page: weakest project"})
        dropped += 1
        lay = _layout(plan, MIN_FONT, "short", header)
        pg, ver, pdf = f.pages(lay)
        if pg == 1:
            log.append(f"after dropping {dropped} item(s): fits")
            return {"fits": True, "layout": lay, "pdf": pdf, "verified": ver, "steps": log, "font": MIN_FONT, "wording": "short", "chrome_calls": f.chrome_calls, "dropped": dropped}


def build(key, title, advert_text="", company="", with_pdf=True, facts_header=None):
    """The one build path. -> dict with ok, reasons, plan, layout, html, pdf, docx, pages, font, hash, verified, readable, files.
    The preview page shows exactly these bytes; sending copies exactly these bytes."""
    from . import facts
    header = facts_header or facts.cv_header()
    plan = make_plan(key, title, advert_text, company)
    reasons = list(plan["notes"])
    res = {"ok": False, "key": key, "plan": plan, "reasons": reasons, "html": "", "pdf": None, "docx": None, "pages": None, "font": None,
           "hash": "", "verified": False, "readable": [], "steps": [], "layout": None, "left_out": plan["left_out"]}
    if not statements.can_build():
        reasons.insert(0, "Nothing is confirmed yet, so there is nothing to put on a CV. " + " ".join(statements.blockers()[:1]))
        return res
    if not header.get("name"):
        reasons.append("Your name is not set in About me, so the CV header is empty.")
    if not plan["sections"] and not plan["summary"]:
        reasons.insert(0, "No confirmed job, course or project, and no confirmed summary: there is nothing to put on a CV.")
        return res
    r = fit(plan, header, use_chrome=with_pdf)
    res["steps"], res["layout"], res["font"] = r["steps"], r["layout"], r["font"]
    res["html"] = render.render_html(r["layout"])
    res["left_out"] = plan["left_out"]
    res["hash"] = core.sha(r["layout"], res["html"], n=16)
    res["verified"] = r["verified"]
    if not r["fits"]:
        reasons.insert(0, "This does not fit on one page even at 9 pt with the shortest wordings and one statement per job. No file was made. "
                          "Confirm fewer statements, shorten them, or untick a job for this CV.")
        return res
    res["pages"] = 1
    res["docx"] = render.render_docx(r["layout"])
    res["wording"] = r["wording"]
    if with_pdf and r["pdf"]:
        res["pdf"] = r["pdf"]
    elif with_pdf and render.find_chrome() is None:
        reasons.append("Chrome was not found, so only the preview and the Word file could be made. The PDF, and uploading a CV, need Chrome (set CVLAB_CHROME).")
    if not r["verified"]:
        reasons.append("The one-page fit was estimated, not measured by a real render.")
    chk = []
    try:
        chk.append(render.readable_check(r["layout"], "\n".join(render.docx_text(res["docx"])), "Word file"))
    except ValueError as ex:
        chk.append({"label": "Word file", "ok": False, "problems": [str(ex)]})
    if res["pdf"]:
        txt, how = render.pdf_text_any(res["pdf"])
        chk.append(render.readable_check(r["layout"], txt, f"PDF ({how})") if txt.strip() else {"label": "PDF", "ok": None, "problems": ["could not be read back on this computer, so reading order is not checked"]})
    res["readable"] = chk
    res["ok"] = bool(res["pdf"] or not with_pdf) and all(x["ok"] is not False for x in chk)
    if any(x["ok"] is False for x in chk):
        reasons.append("A readability check failed: " + "; ".join(p for x in chk for p in x["problems"][:2]))
    # keep exactly these bytes under the content hash, so the preview, the download and the sent copy are the same file
    d = core.data_dir("cache")
    (d / f"{res['hash']}.html").write_text(res["html"], encoding="utf-8")
    if res["pdf"]:
        core.atomic_write(d / f"{res['hash']}.pdf", res["pdf"])
    if res["docx"]:
        core.atomic_write(d / f"{res['hash']}.docx", res["docx"])
    core.atomic_write(d / f"{res['hash']}.json", json.dumps({"layout": r["layout"], "key": key, "font": r["font"], "steps": r["steps"]}, ensure_ascii=False))
    return res


def used_statement_ids(layout):
    ids = [layout.get("summary_id")] if layout.get("summary_id") else []
    for s in layout["sections"]:
        for it in s["items"]:
            ids += it["ids"]
    ids += [k["id"] for k in layout["skills"]]
    return ids


def cached(hash_, ext):
    p = core.data_dir("cache") / f"{hash_}.{ext}"
    return p.read_bytes() if re.fullmatch(r"[0-9a-f]{16}", hash_ or "") and p.exists() else None
