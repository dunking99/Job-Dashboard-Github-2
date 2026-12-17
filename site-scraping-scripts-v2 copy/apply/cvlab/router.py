"""Routes of the CV lab. get() and post() return None for paths that are not ours."""
import io
import json
import re
import urllib.parse

from . import adverts, answerbank, compose, core, deadlines, dupes, facts, fields, gaps, letters, pages, qgroups, sent, service, settings, statements, web
from .settings import FIELDS

Q = urllib.parse.quote
HTML = "text/html; charset=utf-8"


def _name(res, ext):
    h = res["layout"]["header"] if res.get("layout") else {}
    return re.sub(r"[^A-Za-z0-9]+", "_", f"CV {h.get('name', '')} {res['info']['company']}").strip("_")[:80] + "." + ext


def get(path, q):
    g = lambda k, d="": (q.get(k) or [d])[0]
    msg = g("msg")
    if path == "/lab":
        return 200, web.start_page(msg), HTML
    if path == "/lab/review":
        return 200, web.review_page(g("id"), msg), HTML
    if path == "/lab/statements":
        return 200, web.statements_page(g("state"), g("section"), msg), HTML
    if path == "/lab/job":
        return 200, web.job_lab_page(g("key"), msg), HTML
    if path in ("/lab/cv.pdf", "/lab/cv.html", "/lab/cv.docx"):
        ext = path.rsplit(".", 1)[1]
        key, h = g("key"), g("h")
        res = service.build_job(key, True)
        data = compose.cached(res["hash"], ext) if res.get("hash") else None
        if data is None or (h and h != res["hash"]):                 # an old preview address: always serve what the CV is NOW
            data = compose.cached(res.get("hash", ""), ext)
        if data is None:
            return 404, "<p style='font-family:sans-serif'>No file for this job: " + core.esc(" ".join(res["reasons"][:2]) or "nothing is confirmed yet") + "</p>", HTML
        ctype = {"pdf": "application/pdf", "html": HTML, "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}[ext]
        extra = {"Content-Disposition": f'{"attachment" if (g("dl") or ext == "docx") else "inline"}; filename="{_name(res, ext)}"'} if ext != "html" else {}
        if ext == "html":
            extra["Content-Security-Policy"] = "default-src 'none'; style-src 'unsafe-inline'"
        return 200, data, ctype, extra
    if path == "/lab/questions":
        return 200, pages.questions_page(g("cat"), msg), HTML
    if path == "/lab/bank":
        return 200, pages.bank_page(msg), HTML
    if path == "/lab/gaps":
        return 200, pages.gaps_page(msg), HTML
    if path == "/lab/timeline":
        return 200, pages.timeline_page(msg), HTML
    if path == "/lab/dates.ics":
        d = service.desk()
        tl = deadlines.gather()
        return 200, deadlines.ics(deadlines.events_from(tl)), "text/calendar; charset=utf-8", {"Content-Disposition": 'attachment; filename="job-dates.ics"'}
    if path == "/lab/sent":
        return 200, pages.sent_list_page(msg), HTML
    if path == "/lab/sent/view":
        p = pages.sent_view_page(int(g("id", "0") or 0), msg)
        return (200, p, HTML) if p else (404, web.not_found(), HTML)
    if path == "/lab/sent/file":
        d = sent.get(int(g("id", "0") or 0))
        f = (d or {}).get("cv_file" if g("kind") == "cv" else "docx_file")
        if not f:
            return 404, web.not_found(), HTML
        from pathlib import Path
        p = Path(f)
        if not p.exists() or p.parent != core.data_dir("sent"):
            return 404, web.not_found(), HTML
        ext = p.suffix.lstrip(".")
        return 200, p.read_bytes(), "application/pdf" if ext == "pdf" else "application/vnd.openxmlformats-officedocument.wordprocessingml.document", {"Content-Disposition": f'attachment; filename="{p.name}"'}
    if path == "/lab/about":
        return 200, pages.about_page(msg), HTML
    if path == "/lab/settings":
        return 200, pages.settings_page(msg), HTML
    if path == "/lab/employer":
        from . import employer
        return 200, web.P("Employer", employer.panel(g("name"))), HTML
    if path.startswith("/lab"):
        return 404, web.not_found(), HTML
    return None


def _to(path, msg, **kw):
    extra = "".join(f"&{k}={Q(str(v), safe='')}" for k, v in kw.items())
    return f"{path}{'&' if '?' in path else '?'}msg={Q(msg)}{extra}"


def post(path, f):
    """-> redirect address, or None if not ours. Any refusal comes back as a message on the page, never a crash."""
    try:
        return _post(path, f)
    except (ValueError, KeyError) as ex:
        back = f.get("key")
        target = f"/lab/job?key={Q(back, safe='')}" if back else (f.get("_back") or "/lab")
        return _to(target, str(ex.args[0] if ex.args else ex))


def _post(path, f):
    key = f.get("key", "")
    jb = f"/lab/job?key={Q(key, safe='')}"
    if path == "/lab/s/import":
        r = statements.import_all()
        return _to("/lab/statements", f"Imported {r['new_from_cv']} from the CV file and {r['new_from_profile']} from the profile; {r['flagged']} marked for checking. Nothing is confirmed yet.")
    if path in ("/lab/s/confirm", "/lab/s/reject", "/lab/s/unconfirm"):
        statements.set_state(f["id"], {"confirm": "confirmed", "reject": "rejected", "unconfirm": "unconfirmed"}[path.rsplit("/", 1)[1]])
        service.forget_builds()
        nxt = f.get("next", "")
        return "/lab/review" + (f"?id={Q(nxt)}" if nxt else "")
    if path == "/lab/s/edit":
        d = statements.get(f["id"])
        ch = {}
        if d["kind"] == "item":
            ch["meta"] = {k: f.get(k, "") for k in ("org", "role", "place", "dates")}
            ch["text"] = ", ".join(x for x in (f.get("role"), f.get("org")) if x) or d["text"]
        else:
            ch.update(text=f.get("text", d["text"]), short=f.get("short", ""), long=f.get("long", ""))
            if "tags" in f:
                ch["tags"] = [t for t in f["tags"].split(",")]
        st = statements.edit(f["id"], **ch)
        service.forget_builds()
        return _to(f"/lab/review?id={Q(f['id'])}", "Saved." + (" It is unconfirmed until you confirm the new words." if st != "confirmed" else ""))
    if path == "/lab/s/add":
        it = f.get("item_id", "")
        sec = (statements.get(it) or {}).get("section", "") if it else {"summary": "Summary", "skill": "Skills"}.get(f.get("kind"), "")
        sid = statements.add(f.get("kind", "bullet"), f.get("text", ""), section=sec, item_id=it, tags=[t.strip().lower() for t in f.get("tags", "").split(",") if t.strip()] or None,
                             meta={"label": ""} if f.get("kind") == "skill" else None, confirm=bool(f.get("confirm")))
        service.forget_builds()
        return _to("/lab/statements", "Added" + (" and confirmed." if f.get("confirm") else ". It is unconfirmed until you confirm it."))
    if path == "/lab/s/help":
        it = f.get("item_id", "")
        statements.from_answers(f, item_id=it, section=(statements.get(it) or {}).get("section", "") if it else "")
        return _to("/lab/review", "Made from your own words. Confirm it when you have checked it.")
    if path == "/lab/s/addversion":
        d = statements.get(f["id"])
        statements.add(d["kind"], f["text"], section=d["section"], item_id=d["item_id"], group_id=d["group_id"], source="import:master_profile.md", flags=[{"kind": "NOTE", "reason": "A version from master_profile.md. Only one version of a claim can go on a CV."}])
        return _to(f"/lab/review?id={Q(f['id'])}", "Added as its own statement, in the same group. Confirm the true one and reject the other.")
    if path == "/lab/s/bulk":
        ids = f.get("_ids") or ([f["ids"]] if f.get("ids") else [])
        do = f.get("do")
        if do in ("confirm", "reject"):
            statements.set_states(ids, "confirmed" if do == "confirm" else "rejected")
        elif do == "group":
            statements.set_group(ids)
        service.forget_builds()
        return _to("/lab/statements", f"Done for {len(ids)} statements.")
    if path == "/lab/advert/fetch":
        info = service.job_info(key)
        r = adverts.fetch_for(key, [info["apply_url"], info["job_url"]])
        service.forget_builds()
        return _to(jb, "Fetched the advert." if r["status"] == "ok" else (r["note"] or "Could not fetch it. Paste the text instead."))
    if path == "/lab/advert/paste":
        adverts.save_pasted(key, f.get("text", ""))
        service.forget_builds()
        return _to(jb, "Advert saved.")
    if path == "/lab/job/field":
        if f.get("clear"):
            fields.clear_user_field(key)
        else:
            fields.set_user_field(key, f["field"])
        service.forget_builds()
        return _to(jb, "Field saved. Your choice is remembered.")
    if path == "/lab/job/pick":
        compose.set_pick(key, f["sid"], f["mode"], int(f.get("pos") or 0))
        service.forget_builds()
        return _to(jb, "Saved for this job only.")
    if path in ("/lab/letter/write", "/lab/letter/save", "/lab/letter/approve"):
        info = service.job_info(key)
        text, _, _ = service.advert_for(key, info)
        if path.endswith("write"):
            r = letters.write(key, info["title"], info["company"], text)
            if r["error"]:
                return _to(jb, r["error"])
            letters.save_draft(key, info["company"], r["text"], r["statement_ids"], [i["reason"] for i in r["issues"]])
            return _to(jb, "Draft written from your confirmed statements." + (f" {len(r['issues'])} sentences need fixing before you can approve it." if r["issues"] else "") + (" Lines aimed at an AI were removed from the advert." if r["removed_from_advert"] else ""))
        body = (f.get("text") or "").replace("\r\n", "\n")
        if path.endswith("save"):
            letters.save_draft(key, info["company"], body)
            return _to(jb, "Saved and checked.")
        letters.save_draft(key, info["company"], body)
        letters.approve(key, info["company"], body, info["title"], text)
        return _to(jb, "Letter approved for this employer.")
    if path == "/lab/sent/mark":
        res_fields = service.desk_fields_for(key)
        sid = service.mark_sent(key, res_fields)
        try:
            d = service.desk()
            d.record_submission(key)                          # the Apply Desk's own record keeps working
        except Exception:
            pass
        return _to(f"/lab/sent/view?id={sid}", "Kept exactly what you sent.")
    if path == "/lab/sent/update":
        sent.update(int(f["id"]), f.get("status"), f.get("notes"), f.get("next_action"), f.get("next_action_date") or "")
        return _to(f"/lab/sent/view?id={f['id']}", "Saved.")
    if path == "/lab/about/save":
        cur = facts.load()
        ch = {k: v for k, v in f.items() if k in facts.FACTS and k != "_full_name" and (v or "").strip() != (cur.get(k) or "")}
        good, errors = facts.save(ch)
        service.forget_builds()
        if errors:
            return _to("/lab/about", "Some values were not saved: " + "; ".join(f"{facts.FACTS[k][0]}: {v}" for k, v in errors.items()))
        return _to("/lab/about", f"Saved {len(good)} change{'s' if len(good) != 1 else ''}.")
    if path == "/lab/settings/save":
        ch = {"locations": [x.strip() for x in f.get("locations", "").splitlines() if x.strip()], "fields": [x for x in f.get("fields", "").split(",") if x in FIELDS] if f.get("fields") else [],
              "hide_outside_uk": "hide_outside_uk" in f, "hide_unpaid": "hide_unpaid" in f, "collapse_copies": "collapse_copies" in f}
        if "_fields" in f:
            ch["fields"] = [x for x in f["_fields"] if x in FIELDS]
        for k in ("closing_soon_days", "fetch_delay_seconds"):
            try:
                ch[k] = int(float(f.get(k, ""))) if k == "closing_soon_days" else float(f.get(k, ""))
            except ValueError:
                pass
        try:
            ch["refresh_days"] = {**settings.get()["refresh_days"], "default": float(f.get("refresh_default"))}
        except (TypeError, ValueError):
            pass
        settings.save(ch)
        return _to("/lab/settings", "Settings saved.")
    if path == "/lab/q/answer":
        n = qgroups.answer_group(f["gid"], f.get("answer", ""))
        return _to("/lab/questions", f"Saved for {n} wording{'s' if n != 1 else ''}.")
    if path == "/lab/q/split":
        qgroups.split_out(f["label"])
        return _to("/lab/questions", "That wording is now its own group.")
    if path == "/lab/bank/create":
        ids = f.get("_ids") or [x for x in f.get("ids", "").split(",") if x]
        text = f.get("text", "").strip() or answerbank.draft_from_statements(ids)
        answerbank.create(f.get("title", ""), f.get("kind", "other"), text, f.get("short", ""), ids, f.get("employer", ""))
        return _to("/lab/bank", "Saved as a draft. Approve it when you are happy.")
    if path == "/lab/bank/edit":
        answerbank.edit(f["id"], f.get("text"), f.get("short"), f.get("employer"))
        return _to("/lab/bank", "Saved. It needs approving again.")
    if path == "/lab/bank/approve":
        answerbank.edit(f["id"], f.get("text"), f.get("short"), f.get("employer"))
        answerbank.approve(f["id"])
        return _to("/lab/bank", "Approved.")
    if path == "/lab/gaps/decide":
        gaps.decide(f["term"], f["decision"])
        return _to("/lab/gaps", "Noted.")
    if path == "/lab/gaps/have":
        gaps.have_this(f["term"], f.get("sentence", ""))
        return _to("/lab/review", "Started an unconfirmed statement from your sentence. Confirm it when you have checked it.")
    if path == "/lab/dup/split":
        dupes.split_off(f["member"])
        return _to("/", "Split. That copy is now treated as a different job.")
    return None
