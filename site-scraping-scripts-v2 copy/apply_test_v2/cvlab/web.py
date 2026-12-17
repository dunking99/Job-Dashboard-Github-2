"""Screens of the CV lab, drawn in the Apply Desk's own look. Every value shown is escaped."""
import json
import re
import urllib.parse

from . import adverts, compose, core, deadlines, facts, fields, gaps, letters, sent, service, settings, statements, textutil
from .settings import FIELD_LABEL, FIELDS

e = core.esc
Q = urllib.parse.quote

LABCSS = """
.lab-steps{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0 16px}.lab-steps a{padding:5px 11px;border-radius:99px;background:var(--surface);border:1px solid var(--line);text-decoration:none;font-weight:600;font-size:13px}
.lab-steps a.ok{border-color:var(--ok);color:var(--ok)}.lab-steps a.todo{border-color:var(--warn);color:var(--warn)}
.pill{display:inline-block;padding:2px 9px;border-radius:99px;font-size:12px;font-weight:700;background:#eee;color:#444}.pill.confirmed{background:#dff3e6;color:#176b3a}.pill.unconfirmed{background:#fdeccc;color:#8a5200}.pill.rejected{background:#f6d9d9;color:#8d1f1f}
.stmt{font-size:19px;line-height:1.45;margin:8px 0 12px;max-width:62ch}.flag{border-left:4px solid var(--warn);background:#fff7ed;padding:8px 12px;margin:8px 0;border-radius:6px;font-size:14px}
.sbs{display:grid;grid-template-columns:1fr 1fr;gap:10px}.sbs>div{background:var(--surface);border:1px solid var(--line);border-radius:8px;padding:8px 10px;font-size:14px}
.bar{height:10px;background:var(--line);border-radius:99px;overflow:hidden;max-width:420px}.bar i{display:block;height:100%;background:var(--ok)}
table.t{border-collapse:collapse;width:100%;font-size:14px}table.t td,table.t th{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
.cvframe{width:100%;max-width:860px;height:1120px;border:1px solid var(--line);border-radius:8px;background:#fff}
.kbd{font:600 12px monospace;background:#eee;border-radius:4px;padding:1px 6px}.good{color:var(--ok);font-weight:700}.bad{color:#b4231a;font-weight:700}
.cols{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:18px}@media(max-width:980px){.cols,.sbs{grid-template-columns:1fr}.cvframe{height:760px}}
details.d summary{cursor:pointer;font-weight:600;margin:6px 0}input[type=text],textarea,select{font:inherit;padding:6px 8px;border:1px solid var(--line);border-radius:8px;max-width:100%}textarea{width:100%}
.inline{display:inline}.inline button{margin:0}
"""
KEYS_JS = """
document.addEventListener('keydown',function(ev){var t=ev.target.tagName;if(t==='INPUT'||t==='TEXTAREA'||t==='SELECT'||ev.ctrlKey||ev.metaKey||ev.altKey)return;
var m={c:'confirm',r:'reject',s:'skip',e:'edit',u:'unconfirm'};var id=m[ev.key];if(id){var b=document.getElementById('k-'+id);if(b){ev.preventDefault();b.click();}}
if(ev.key==='ArrowRight'){var n=document.getElementById('k-next');if(n)location=n.href}if(ev.key==='ArrowLeft'){var p=document.getElementById('k-prev');if(p)location=p.href}});
"""


def P(title, body, on="lab"):
    d = service.desk()
    return d.page(title, f"<style>{LABCSS}</style>{body}", on)


def nav(active):
    items = [("/lab", "Start", "start"), ("/lab/review", "Confirm statements", "review"), ("/lab/statements", "All statements", "list"), ("/lab/questions", "Questions", "q"),
             ("/lab/bank", "Answer bank", "bank"), ("/lab/gaps", "Skill gaps", "gaps"), ("/lab/timeline", "Dates", "time"), ("/lab/sent", "What I sent", "sent"),
             ("/lab/about", "About me", "about"), ("/lab/settings", "Settings", "set")]
    return "<div class='lab-steps'>" + "".join(f"<a href='{h}' class='{'ok' if k == active else ''}'>{e(t)}</a>" for h, t, k in items) + "</div>"


def post_btn(action, fields_, label, cls="", extra="", confirm=""):
    hid = "".join(f"<input type='hidden' name='{e(k)}' value='{e(str(v))}'>" for k, v in fields_.items())
    oc = f" onsubmit=\"return confirm('{e(confirm)}')\"" if confirm else ""
    return f"<form method='post' action='{action}' class='inline'{oc}>{hid}<button type='submit' class='{cls}' {extra}>{e(label)}</button></form>"


def msg_html(m):
    return f"<div class='banner'>{e(m)}</div>" if m else ""


# ------------------------------------------------------------------ start
def start_page(msg=""):
    rows = statements.all_rows()
    cnt = statements.counts()
    total = sum(1 for d in rows if d["state"] != "rejected")
    done = sum(1 for d in rows if statements.usable(d))
    me = facts.load()
    hdr = facts.cv_header(me)
    steps = []
    steps.append(("1. Bring in your CV and profile", bool(rows), "/lab/statements#import",
                  f"{len(rows)} statements are in the lab." if rows else "Nothing here yet. Import your CV file (it only creates unconfirmed statements)."))
    steps.append(("2. Confirm what is true", done > 0, "/lab/review", f"{done} of {total} confirmed." if rows else "Nothing to confirm yet."))
    miss = [k for k, lab in (("name", "name"), ("email", "email"), ("phone", "phone")) if not hdr.get(k)]
    steps.append(("3. Check your details", not miss, "/lab/about", "Your name, email and phone are set." if not miss else "Missing in About me: " + ", ".join(miss) + "."))
    steps.append(("4. Open a job and see its CV", False, "/?tab=to_apply", "Pick any job in the Apply Desk, then press 'CV lab' on it."))
    out = [nav("start"), "<h1>CV lab</h1><p class='muted'>A one-page CV, a letter and answers, made only from statements you have confirmed are true.</p>", msg_html(msg)]
    out.append("<div class='card'><h2>First time? Four steps</h2><ol style='line-height:2'>")
    for t, ok, href, d in steps:
        out.append(f"<li><a href='{href}'><b>{e(t)}</b></a> {'<span class=good>done</span>' if ok else ''}<br><span class='small muted'>{e(d)}</span></li>")
    out.append("</ol></div>")
    bl = statements.blockers()
    if bl:
        out.append("<div class='card'><h2>Why a CV cannot be built yet</h2><ul>" + "".join(f"<li>{e(b)}</li>" for b in bl) + "</ul></div>")
    out.append("<div class='card'><h2>What is where</h2><table class='t'><tr><th>Part</th><th>Confirmed</th><th>Waiting</th><th>Rejected</th></tr>" +
               "".join(f"<tr><td>{e(k)}</td><td>{v['confirmed']}</td><td>{v['unconfirmed']}</td><td>{v['rejected']}</td></tr>" for k, v in cnt.items()) + "</table></div>")
    w = facts.warnings(me)
    if w:
        out.append("<div class='card'><h2>Check these in About me</h2><ul>" + "".join(f"<li>{e(x)}</li>" for x in w) + "</ul></div>")
    return P("CV lab", "".join(out), "lab")


# ------------------------------------------------------------------ statements
def ctx_line(d, by_id):
    if d["kind"] == "item":
        return "A job, course or project"
    it = by_id.get(d["item_id"])
    m = it["meta"] if it else {}
    place = " · ".join(x for x in (m.get("role"), m.get("org"), m.get("dates")) if x)
    return f"{d['section'] or 'Other'}" + (f" — {place}" if place else " — not placed under a job or course yet")


def stmt_state(d):
    return "confirmed" if statements.usable(d) else ("rejected" if d["state"] == "rejected" else "unconfirmed")


def flags_html(d):
    out = []
    for f in d["flags"]:
        v = f.get("versions") or {}
        inner = f"<b>{e(f.get('kind', ''))}</b> {e(f.get('reason', ''))}"
        if v:
            inner += "<div class='sbs'>" + "".join(f"<div><b>Version {e(k)}</b><br>{e(t)}<br>" + post_btn("/lab/s/addversion", {"id": d["id"], "text": t}, "Add this version as its own statement", "ghost") + "</div>" for k, t in v.items()) + "</div>"
        out.append(f"<div class='flag'>{inner}</div>")
    return "".join(out)


def review_page(sid="", msg="", state="unconfirmed"):
    rows = statements.all_rows()
    by_id = {d["id"]: d for d in rows}
    todo = [d for d in rows if stmt_state(d) == "unconfirmed"]
    order = {s: i for i, s in enumerate(statements.SECTION_ORDER)}
    todo.sort(key=lambda d: (order.get(d["section"] or "Other", 9), 0 if d["kind"] == "item" else 1 if d["kind"] == "summary" else 2, d["sort"]))
    total = sum(1 for d in rows if d["state"] != "rejected")
    done = sum(1 for d in rows if statements.usable(d))
    bar = f"<div class='bar'><i style='width:{(100 * done // total) if total else 0}%'></i></div><div class='small muted'>{done} of {total} confirmed</div>"
    if not rows:
        return P("Confirm statements", nav("review") + "<h1>Confirm statements</h1><div class='banner'>There is nothing to confirm yet. <a href='/lab/statements#import'>Import your CV file</a> or add a statement.</div>", "lab")
    d = by_id.get(sid) if sid else (todo[0] if todo else None)
    if not d:
        return P("Confirm statements", nav("review") + f"<h1>Confirm statements</h1>{msg_html(msg)}{bar}<div class='card'><b>Nothing is waiting for you.</b> <a href='/lab/statements'>See all statements</a> · <a href='/?tab=to_apply'>Open a job</a></div>", "lab")
    ids = [x["id"] for x in todo]
    idx = ids.index(d["id"]) if d["id"] in ids else -1
    nxt = ids[idx + 1] if idx >= 0 and idx + 1 < len(ids) else (ids[0] if ids and d["id"] not in ids[:1] else "")
    prv = ids[idx - 1] if idx > 0 else ""
    st = stmt_state(d)
    meta = d["meta"]
    head = ""
    if d["kind"] == "item":
        head = f"<div class='stmt'><b>{e(meta.get('org', ''))}</b> · <i>{e(meta.get('role', ''))}</i><br><span class='small muted'>{e(meta.get('place', ''))} · {e(meta.get('dates', ''))}</span></div>"
    else:
        head = f"<div class='stmt'>{e(d['text'])}</div>"
    same = [x for x in rows if x["group_id"] == d["group_id"] and x["id"] != d["id"] and x["state"] != "rejected"]
    same_html = "".join(f"<div class='small'>Says the same, or conflicts: “{e(x['text'][:150])}” <span class='pill {stmt_state(x)}'>{stmt_state(x)}</span> <a href='/lab/review?id={e(x['id'])}'>open</a></div>" for x in same)
    if same:
        same_html = "<div class='card' style='background:#fafafa'><b>Only one of these can go on a CV.</b>" + same_html + "</div>"
    extra = ""
    if d["kind"] != "item" and (d["short"] or d["long"]):
        extra = f"<div class='small muted'>Short wording: {e(d['short']) or '—'}<br>Long wording: {e(d['long']) or '—'}</div>"
    nums = f"<span class='small'>Numbers it claims: <b>{e(', '.join(d['numbers']) or 'none')}</b></span> · " if d["numbers"] else ""
    edit = (f"<details class='d' id='edit'><summary>Edit the words <span class='kbd'>e</span></summary><form method='post' action='/lab/s/edit'><input type='hidden' name='id' value='{e(d['id'])}'>")
    if d["kind"] == "item":
        edit += "".join(f"<label class='small muted'>{lab}</label><br><input type='text' name='{k}' value='{e(meta.get(k, ''))}' style='width:100%'><br>" for k, lab in (("org", "Employer or school"), ("role", "Role or degree"), ("place", "Place"), ("dates", "Dates")))
    else:
        edit += (f"<textarea name='text' rows='3'>{e(d['text'])}</textarea><label class='small muted'>Short wording of the SAME claim (optional)</label><textarea name='short' rows='2'>{e(d['short'])}</textarea>"
                 f"<label class='small muted'>Long wording of the SAME claim (optional)</label><textarea name='long' rows='2'>{e(d['long'])}</textarea>"
                 f"<label class='small muted'>Tags (job fields and skills, comma separated)</label><input type='text' name='tags' value='{e(', '.join(d['tags']))}' style='width:100%'>")
    edit += "<p class='small muted'>Saving changed words makes it unconfirmed again.</p><button type='submit'>Save changes</button></form></details>"
    btns = []
    if st != "confirmed":
        btns.append(f"<form method='post' action='/lab/s/confirm' class='inline'><input type='hidden' name='id' value='{e(d['id'])}'><input type='hidden' name='next' value='{e(nxt)}'><button id='k-confirm'>This is true — confirm <span class='kbd'>c</span></button></form>")
    else:
        btns.append(f"<form method='post' action='/lab/s/unconfirm' class='inline'><input type='hidden' name='id' value='{e(d['id'])}'><button id='k-unconfirm' class='ghost'>Take back confirmation <span class='kbd'>u</span></button></form>")
    if st != "rejected":
        btns.append(f"<form method='post' action='/lab/s/reject' class='inline'><input type='hidden' name='id' value='{e(d['id'])}'><input type='hidden' name='next' value='{e(nxt)}'><button id='k-reject' class='ghost'>Not true / not mine — reject <span class='kbd'>r</span></button></form>")
    btns.append(f"<a class='btn ghost' id='k-skip' href='/lab/review?id={e(nxt)}'>Skip <span class='kbd'>s</span></a>" if nxt else "")
    nav_links = (f"<a id='k-prev' href='/lab/review?id={e(prv)}'>← previous</a> " if prv else "") + (f"<a id='k-next' href='/lab/review?id={e(nxt)}'>next →</a>" if nxt else "")
    body = (nav("review") + f"<h1>Confirm statements</h1>{msg_html(msg)}{bar}<div class='card'><div class='small muted'>{e(ctx_line(d, by_id))} · <span class='pill {st}'>{st}</span> · from {e(d['source'])}</div>"
            f"{head}{extra}<div class='small muted'>{nums}Tags: {e(', '.join(d['tags']) or 'none')}</div>{flags_html(d)}{same_html}"
            f"<div class='row' style='margin:14px 0;gap:10px;flex-wrap:wrap'>{''.join(btns)}</div>{edit}<div class='small muted' style='margin-top:10px'>{nav_links} · Keys: c confirm, r reject, s skip, e edit, ← → move</div></div>"
            f"<p class='small muted'>Only a statement you confirm can appear on a CV, in a letter or in an answer. If you change its words later, it goes back to unconfirmed.</p><script>{KEYS_JS}</script>")
    return P("Confirm statements", body, "lab")


def statements_page(state="", section="", msg=""):
    rows = statements.all_rows()
    by_id = {d["id"]: d for d in rows}
    show = [d for d in rows if (not state or stmt_state(d) == state) and (not section or (d["section"] or "Other") == section)]
    secs = sorted({d["section"] or "Other" for d in rows})
    flt = "".join(f"<a class='btn ghost' href='/lab/statements?state={s}'>{l}</a> " for s, l in (("", "All"), ("unconfirmed", "Waiting"), ("confirmed", "Confirmed"), ("rejected", "Rejected")))
    out = [nav("list"), f"<h1>All statements</h1>{msg_html(msg)}<div class='row' style='gap:8px;flex-wrap:wrap'>{flt}</div>"]
    out.append("<form method='post' action='/lab/s/bulk'><table class='t'><tr><th></th><th>Statement</th><th>Where</th><th>State</th></tr>")
    for d in show:
        txt = d["text"] if d["kind"] != "item" else f"{d['meta'].get('role', '')} — {d['meta'].get('org', '')} ({d['meta'].get('dates', '')})"
        fl = " <span class='pill unconfirmed'>flagged</span>" if d["flags"] else ""
        out.append(f"<tr><td><input type='checkbox' name='ids' value='{e(d['id'])}'></td><td><a href='/lab/review?id={e(d['id'])}'>{e(txt[:200])}</a>{fl}</td>"
                   f"<td class='small'>{e(ctx_line(d, by_id)[:90])}</td><td><span class='pill {stmt_state(d)}'>{stmt_state(d)}</span></td></tr>")
    out.append("</table><div class='row' style='gap:8px;margin-top:10px'><button name='do' value='confirm'>Confirm ticked</button><button name='do' value='reject' class='ghost'>Reject ticked</button>"
               "<button name='do' value='group' class='ghost'>Treat ticked as the same claim</button></div></form>")
    items = [d for d in rows if d["kind"] == "item"]
    opts = "<option value=''>(not under a job or course)</option>" + "".join(f"<option value='{e(i['id'])}'>{e((i['meta'].get('role', '') + ' — ' + i['meta'].get('org', ''))[:70])}</option>" for i in items)
    out.append("<div class='cols' style='margin-top:20px'><div class='card'><h2>Add a statement</h2><form method='post' action='/lab/s/add'>"
               "<label class='small muted'>One claim, in your words</label><textarea name='text' rows='3' required></textarea>"
               f"<label class='small muted'>Kind</label> <select name='kind'><option value='bullet'>A bullet under a job or course</option><option value='summary'>A summary</option><option value='skill'>A skills line</option></select><br>"
               f"<label class='small muted'>Under</label> <select name='item_id'>{opts}</select><br><label class='small muted'>Tags (e.g. finance, python)</label> <input type='text' name='tags'><br>"
               "<button name='confirm' value=''>Add (unconfirmed)</button> <button name='confirm' value='1' class='ghost'>Add and confirm — I have checked it is true</button></form></div>")
    out.append("<div class='card'><h2>Help me write one</h2><form method='post' action='/lab/s/help'><p class='small muted'>Answer in plain words about ONE thing you did. Your words are kept as you write them; nothing is added.</p>" +
               "".join(f"<label class='small muted'>{e(q)}</label><br><input type='text' name='{k}' style='width:100%' {'required' if req else ''}><br>" for k, q, req in statements.HELP_QUESTIONS) +
               f"<label class='small muted'>Under</label> <select name='item_id'>{opts}</select><br><button>Make a statement</button></form></div></div>")
    out.append("<div class='card' id='import'><h2>Import your CV file and profile</h2><p class='small muted'>Reads apply/me/cv.json and master_profile.md. Everything imported starts <b>unconfirmed</b>. Safe to press twice: it never changes statements you have edited or confirmed.</p>"
               + post_btn("/lab/s/import", {}, "Import now") + "</div>")
    return P("All statements", "".join(out), "lab")


# ------------------------------------------------------------------ one job
def job_lab_page(key, msg=""):
    svc = service
    res = svc.build_job(key, True)
    info, plan = res["info"], res["plan"]
    if not info["known"]:
        return P("Not found", f"<h1>No job {e(key)}</h1><p><a href='/'>Back to the queue</a></p>")
    qk = Q(key, safe="")
    fld = plan["field"]
    adv = plan["advert"]
    a_row = adverts.get(key)
    asks = gaps.for_job(res["advert_text"]) if adv["state"] != "none" else []
    warn = sent.warn_before(key, info["company"], info["title"])
    letter_v, letter_msg = letters.needs_letter(res["advert_text"])
    out = [f"<p><a href='/job?key={qk}'>← Back to this job in the Apply Desk</a></p><h1>{e(info['title'] or key)}</h1><p class='muted'>{e(info['company'])} · {e(info['location'])} · "
           f"closes {e(info['deadline'] or info['deadline_raw'] or 'unknown')}</p>", msg_html(msg)]
    for w in warn:
        out.append(f"<div class='banner' style='border-color:#b4231a'>{e(w)}</div>")
    stepl = [("Advert", adv["state"] in ("full", "short")), ("Field", fld["field"] != "unsure"), ("Gaps", not any(not a["covered"] and a["level"] == "required" for a in asks) and bool(asks)),
             ("CV", bool(res.get("ok"))), ("Letter", letter_v not in ("asks",) or bool(letters.approved_text(key, info["company"])[0])), ("Questions", False), ("Sent", False)]
    out.append("<div class='lab-steps'>" + "".join(f"<a href='#s{i}' class='{'ok' if ok else 'todo'}'>{i + 1}. {n}</a>" for i, (n, ok) in enumerate(stepl)) + "</div>")
    # 1 advert
    state_txt = {"none": "No advert text at all.", "stub": "Only a short stub.", "short": "A short advert (may be cut off).", "full": "A full advert."}[adv["state"]]
    out.append(f"<div class='card' id='s0'><h2>1. The advert</h2><p>{e(state_txt)} <span class='muted small'>({adv['chars']} characters; from {e(res['advert_origin'])})</span></p>")
    if a_row and a_row["status"] in ("blocked", "error", "empty") and a_row["note"]:
        out.append(f"<div class='banner'>{e(a_row['note'])}</div>")
    out.append("<div class='row' style='gap:8px;flex-wrap:wrap'>" + post_btn("/lab/advert/fetch", {"key": key}, "Fetch the full advert from its public page", "ghost") + "</div>"
               f"<details class='d'><summary>Paste the advert text</summary><form method='post' action='/lab/advert/paste'><input type='hidden' name='key' value='{e(key)}'><textarea name='text' rows='6'></textarea><button>Save pasted advert</button></form></details></div>")
    # 2 field
    why = f"decided by the word “{e(fld['word'])}” in the {e(fld['from'])}" if fld["from"] in ("title", "advert") else ("your choice" if fld["from"] == "you" else "nothing in the title or advert says")
    sel = "".join(f"<option value='{f}' {'selected' if f == fld['field'] else ''}>{e(FIELD_LABEL[f])}</option>" for f in FIELDS + ["unsure"])
    out.append(f"<div class='card' id='s1'><h2>2. What kind of job</h2><p><b>{e(FIELD_LABEL.get(fld['field'], fld['field']))}</b> <span class='muted small'>({why})</span></p>"
               f"<form method='post' action='/lab/job/field' class='row' style='gap:8px'><input type='hidden' name='key' value='{e(key)}'><select name='field'>{sel}</select><button>Use this field for this job</button>"
               + ("" if fld["from"] != "you" else "<button name='clear' value='1' class='ghost'>Go back to automatic</button>") + "</form></div>")
    # 3 gaps
    out.append("<div class='card' id='s2'><h2>3. What the advert asks for, and what covers it</h2>")
    if not asks:
        out.append("<p class='muted'>" + ("No advert text to read." if adv["state"] == "none" else "Nothing specific found (skills, tools, qualifications or years).") + "</p>")
    else:
        out.append("<table class='t'><tr><th>Asked for</th><th></th><th>Covered by</th></tr>")
        by_id = {d["id"]: d for d in statements.confirmed()}
        for a in asks:
            cov = "; ".join(f"“{e(by_id[i]['text'][:70])}”" for i in a["covered"][:2] if i in by_id) or ("<span class='bad'>no confirmed statement</span>" if a["kind"] != "years" else "<span class='muted'>shown by your dates</span>")
            out.append(f"<tr><td>{e(a['term'])}</td><td class='small'>{e(a['kind'])} · {'required' if a['level'] == 'required' else 'nice to have'}</td><td>{cov}</td></tr>")
        out.append("</table><p class='small muted'>A gap is never filled in for you. <a href='/lab/gaps'>See gaps across all jobs</a>.</p>")
    out.append("</div>")
    # 4 CV
    out.append("<div class='card' id='s3'><h2>4. The CV</h2>")
    for r_ in res["reasons"]:
        out.append(f"<div class='banner'>{e(r_)}</div>")
    if res.get("pdf"):
        out.append(f"<div class='cols'><div><iframe class='cvframe' src='/lab/cv.pdf?key={qk}&h={res['hash']}#toolbar=0&navpanes=0' title='CV preview'></iframe><p class='small muted'>This is the PDF itself: "
                   f"{res['pages']} page, {res['font']} pt. <a class='btn' href='/lab/cv.pdf?key={qk}&h={res['hash']}&dl=1'>Download PDF</a> <a class='btn ghost' href='/lab/cv.docx?key={qk}&h={res['hash']}'>Download Word</a></p></div><div>")
    elif res.get("html"):
        out.append(f"<div class='cols'><div><iframe class='cvframe' src='/lab/cv.html?key={qk}&h={res['hash']}' title='CV preview'></iframe><p class='small muted'>No PDF could be made, so this is the page it would be made from. "
                   f"<a class='btn ghost' href='/lab/cv.docx?key={qk}&h={res['hash']}'>Download Word</a></p></div><div>")
    else:
        out.append("<div><div>")
    out.append(f"<h3>Choices made</h3><div class='small'>Summary: {e((plan['summary'] or {}).get('text', 'none')[:140])}</div>")
    if res.get("steps"):
        out.append("<details class='d'><summary>How it was fitted to one page</summary><ol class='small'>" + "".join(f"<li>{e(s)}</li>" for s in res["steps"]) + "</ol><ol class='small muted'>" + "".join(f"<li>{e(s)}</li>" for s in compose.FIT_ORDER) + "</ol></details>")
    for c_ in res.get("readable", []):
        out.append(f"<div class='small'>{e(c_['label'])}: " + ("<span class='good'>reads back in order</span>" if c_["ok"] else ("<span class='muted'>" + e(' '.join(c_['problems'])) + "</span>" if c_["ok"] is None else "<span class='bad'>" + e('; '.join(c_['problems'])) + "</span>")) + "</div>")
    lay = res.get("layout")
    if lay:
        out.append("<h3>On the CV</h3><table class='t'>")
        for sec, ps in zip(lay["sections"], plan["sections"]):
            for it, pit in zip(sec["items"], ps["items"]):
                out.append(f"<tr><td colspan='2'><b>{e(it['org'])}</b> <span class='muted small'>{e(it['role'])}</span></td></tr>")
                for b, pb in zip(it["bullets"], pit["bullets"]):
                    sid = pb["stmt"]["id"]
                    out.append(f"<tr><td class='small'>{e(b)}<br><span class='muted'>{e(pb['why'])}{' · forced in' if pb['forced'] else ''}</span></td><td style='white-space:nowrap'>" +
                               post_btn("/lab/job/pick", {"key": key, "sid": sid, "mode": "pin", "pos": 0}, "↑", "ghost", "title='put first'") + post_btn("/lab/job/pick", {"key": key, "sid": sid, "mode": "out"}, "Leave out", "ghost") + "</td></tr>")
        out.append("</table>")
    if res["left_out"]:
        out.append(f"<h3>Left out ({len(res['left_out'])}) and why</h3><table class='t'>")
        for l in res["left_out"][:40]:
            out.append(f"<tr><td class='small'>{e(l['text'][:110])}</td><td class='small muted'>{e(l['why'])}</td><td>" + post_btn("/lab/job/pick", {"key": key, "sid": l["id"], "mode": "in"}, "Force in", "ghost") +
                       (post_btn("/lab/job/pick", {"key": key, "sid": l["id"], "mode": "clear"}, "Undo my choice", "ghost") if "you chose" in l["why"] else "") + "</td></tr>")
        out.append("</table>")
    if plan["unconfirmed_count"]:
        out.append(f"<p class='small muted'>{plan['unconfirmed_count']} statements are not confirmed, so they cannot appear. <a href='/lab/review'>Confirm them</a>.</p>")
    out.append("</div></div></div>")
    # 5 letter
    out.append(f"<div class='card' id='s4'><h2>5. Cover letter</h2><p>{e(letter_msg)}</p>")
    dr = letters.draft_of(key)
    ap_text, ap_why = letters.approved_text(key, info["company"])
    cur = (dr or {}).get("text", "")
    if dr and ap_text is None and dr["approved_at"] and ap_why:
        out.append(f"<div class='banner'>{e(ap_why)}</div>")
    iss = letters.check(cur, info["title"], info["company"], res["advert_text"], facts.cv_header().get("name", "")) if cur else []
    out.append("<div class='row' style='gap:8px'>" + post_btn("/lab/letter/write", {"key": key}, "Write a draft with the AI (from confirmed statements only)", "ghost") + "</div>")
    out.append(f"<form method='post' action='/lab/letter/save'><input type='hidden' name='key' value='{e(key)}'><textarea name='text' rows='9' placeholder='Write or paste your letter here'>{e(cur)}</textarea>"
               "<button>Save and check</button> <button formaction='/lab/letter/approve'>Approve</button></form>")
    if iss:
        out.append("<div class='flag'><b>These sentences are not backed by anything you confirmed, so the letter cannot be approved:</b><ul>" + "".join(f"<li>{e(i['sentence'][:140])} <i>{e(i['reason'])}</i></li>" for i in iss) + "</ul></div>")
    if ap_text:
        out.append("<p class='good'>Approved for this employer.</p>")
    out.append("</div>")
    # 6 questions
    out.append(f"<div class='card' id='s5'><h2>6. Questions and the form</h2><p class='muted'>Answers, files and the fill happen in the Apply Desk page for this job.</p><a class='btn' href='/job?key={qk}'>Open the answers and the form</a></div>")
    # 7 sent
    out.append(f"<div class='card' id='s6'><h2>7. After you press Submit yourself</h2><p class='muted'>This app never presses Submit. When you have sent it on the employer's site, tell the app and it keeps exactly what you sent.</p>"
               + post_btn("/lab/sent/mark", {"key": key}, "I have sent it — keep a copy", "", "", "Keep a copy of exactly what you sent for this job?") + "</div>")
    return P(info["title"] or "Job", "".join(out), "lab")


def desk_banner(key):
    """A short panel injected into the Apply Desk job page."""
    qk = Q(key, safe="")
    return (f"<div class='card' style='border-color:var(--rail)'><b>CV lab</b> · <a class='btn' href='/lab/job?key={qk}'>Open this job's CV, letter and gaps</a> "
            f"<span class='small muted'>The CV preview below is the same file as the lab's.</span></div>")


def not_found():
    return P("Not found", "<h1>Not found</h1><p><a href='/lab'>CV lab</a></p>")
