"""The other lab screens."""
import json
import urllib.parse

from . import adverts, answerbank, core, deadlines, dupes, facts, fields, gaps, letters, qgroups, sent, service, settings, statements
from .settings import FIELD_LABEL, FIELDS
from .web import P, e, msg_html, nav, post_btn

Q = urllib.parse.quote


# ------------------------------------------------------------------ About me
def about_page(msg="", errors=None, form=None):
    me = facts.load()
    errors = errors or {}
    out = [nav("about"), "<h1>About me</h1><p class='muted'>One set of facts. The CV header, the forms and the letters all read these. Each value is checked when saved.</p>", msg_html(msg)]
    for w in facts.warnings(me):
        out.append(f"<div class='flag'>{e(w)}</div>")
    h = facts.cv_header(me)
    out.append(f"<div class='card'><b>CV header, as it will print:</b> {e(h['name'] or '(no name yet)')} · {e(h['location'])} · {e(h['phone'])} · {e(h['email'])} · {e(h['linkedin'])}</div>")
    out.append("<form method='post' action='/lab/about/save'><div style='display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:12px'>")
    for sens in (False, True):
        if sens:
            out.append("</div><h2 style='margin-top:22px'>Sensitive facts</h2><p class='small muted'>Used only when you have chosen a value here, including “Prefer not to say”. Never guessed. Left blank, forms stay blank.</p><div style='display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:12px'>")
        for k, (label, typ, s, _) in facts.FACTS.items():
            if k == "_full_name" or s != sens:
                continue
            v = (form or {}).get(k, me.get(k, ""))
            if typ == "yes_no":
                inp = f"<select name='{k}'><option value=''>(not set)</option>" + "".join(f"<option {'selected' if v == o else ''}>{o}</option>" for o in ("Yes", "No")) + "</select>"
            else:
                itype = {"email": "email", "phone": "tel", "url": "text"}.get(typ, "text")
                inp = f"<input type='{itype}' name='{k}' value='{e(v)}' style='width:100%' list='dl-{k}'>" + ("<datalist id='dl-%s'><option>Prefer not to say</option></datalist>" % k if sens else "")
            err = f"<div class='bad small'>{e(errors[k])}</div>" if k in errors else ""
            out.append(f"<label class='small muted'>{e(label)} <i>({e(facts.TYPE_LABEL.get(typ, typ))})</i></label>{inp}{err}")
    out.append("</div><p><button>Save facts</button> <span class='small muted'>The old file is backed up first.</span></p></form>")
    out.append("<p class='small muted'>Questions linked to facts: <a href='/about-me'>manage links</a> (a link is refused when the types do not fit, and the reason is shown).</p>")
    return P("About me", "".join(out), "about")


# ------------------------------------------------------------------ questions
def questions_page(cat="", msg=""):
    groups = qgroups.build()
    me = facts.load()
    ready, total, impact = qgroups.readiness(groups, me)
    ans = qgroups.stored_answers()
    shown = [g for g in groups if (not cat or g["category"] == cat)][:80]
    tot_q = sum(g["n_questions"] for g in groups) or 1
    tabs = "".join(f"<a class='btn ghost' href='/lab/questions?cat={k}'>{e(v)} ({sum(1 for g in groups if g['category'] == k)})</a> " for k, v in qgroups.CATEGORY_LABEL.items())
    out = [nav("q"), f"<h1>Unanswered questions</h1>{msg_html(msg)}<p class='muted'>{len(groups)} different questions across {total} jobs. <b>{ready}</b> jobs are fully ready to fill now. "
           f"The biggest 50 groups cover {100 * sum(g['n_questions'] for g in groups[:50]) // tot_q}% of all questions.</p><div class='row' style='gap:6px;flex-wrap:wrap'><a class='btn ghost' href='/lab/questions'>All</a> {tabs}</div>"]
    if not groups:
        out.append("<div class='banner'>No questions have been read yet. Read a job's form in the Apply Desk first.</div>")
    for g in shown:
        a = ans.get(g["gid"])
        n_ok = impact.get(g["gid"], 0)
        words = "".join(f"<li>{e(w)} <span class='muted small'>×{n}</span> " + post_btn("/lab/q/split", {"label": w}, "Split out", "ghost", "title='This wording is a different question'") + "</li>" for w, n in g["wordings"][:12])
        out.append(f"<div class='card'><b>{e(g['label'])}</b> <span class='pill'>{e(qgroups.CATEGORY_LABEL[g['category']])}</span> <span class='small muted'>asked by {len(g['jobs'])} jobs · {g['kind']}"
                   f"{' · answering this makes ' + str(n_ok) + ' more jobs ready' if n_ok else ''}</span>"
                   f"<details class='d'><summary>{len(g['wordings'])} wording{'s' if len(g['wordings']) != 1 else ''} in this group</summary><ul class='small'>{words}</ul></details>")
        if g["category"] == "reusable":
            opts = [o for o, _ in g["options"].most_common(8)]
            out.append(f"<form method='post' action='/lab/q/answer'><input type='hidden' name='gid' value='{g['gid']}'><input type='text' name='answer' value='{e(a['answer']) if a else ''}' style='width:60%' placeholder='Your answer, once for the whole group'>"
                       f"<button>Save for all {len(g['wordings'])}</button></form>" + (f"<div class='small muted'>Options seen: {e(', '.join(opts))}</div>" if opts else ""))
        elif g["category"] == "fact":
            val = facts.resolve(me, g["fact"], g["label"], g["kind"])
            out.append(f"<div class='small'>This is a fact: <b>{e(facts.FACTS[g['fact']][0])}</b> — " + (f"set ({'hidden: sensitive' if g['fact'] in facts.SENSITIVE else e(str(val))[:40]})" if val else "<span class='bad'>not set</span> ") + " <a href='/lab/about'>About me</a></div>")
        elif g["category"] == "company_written":
            out.append("<div class='small muted'>Written for one company at a time: do it on that job's page (the answer is tied to the employer).</div>")
        elif g["category"] == "declaration":
            out.append("<div class='small muted'>You tick these yourself on the form. They are never ticked for you.</div>")
        else:
            out.append("<div class='small muted'>Files are attached from the job page (the CV is the tailored one).</div>")
        out.append("</div>")
    return P("Questions", "".join(out), "lab")


# ------------------------------------------------------------------ answer bank
def bank_page(msg=""):
    conf = [d for d in statements.confirmed() if d["kind"] == "bullet"]
    out = [nav("bank"), f"<h1>Answer bank</h1>{msg_html(msg)}<p class='muted'>Reusable answers built from your confirmed statements. When a new job asks a matching question, the answer is <b>offered</b>; it is never filled until you approve it for that job. "
           "An answer that names an employer is locked to that employer.</p>"]
    for a in answerbank.all_answers():
        ok = answerbank.is_usable(a)
        out.append(f"<div class='card'><b>{e(a['title'])}</b> <span class='pill'>{e(answerbank.KIND_LABEL.get(a['kind'], a['kind']))}</span> <span class='pill {'confirmed' if ok else 'unconfirmed'}'>{'approved' if ok else 'draft'}</span>"
                   + (f" <span class='pill rejected'>locked to {e(a['employer'])}</span>" if a["locked"] else "") +
                   f"<form method='post' action='/lab/bank/edit'><input type='hidden' name='id' value='{e(a['id'])}'><textarea name='text' rows='4'>{e(a['text'])}</textarea>"
                   f"<label class='small muted'>Shorter version (for small boxes)</label><textarea name='short' rows='2'>{e(a['short'])}</textarea>"
                   f"<label class='small muted'>Employer (needed if it names one)</label> <input type='text' name='employer' value='{e(a['employer'])}'> "
                   f"<span class='small muted'>{answerbank.words(a['text'])} words{(', short ' + str(answerbank.words(a['short']))) if a['short'] else ''}</span><br><button>Save (needs approval again)</button> "
                   f"<button formaction='/lab/bank/approve' class='ghost'>Approve</button></form></div>")
    if not answerbank.all_answers():
        out.append("<div class='banner'>No answers yet. Make the first one below: choose the confirmed statements it is about, then write it in your words.</div>")
    opts = "".join(f"<option value='{e(d['id'])}'>{e(d['text'][:90])}</option>" for d in conf)
    out.append("<div class='card'><h2>New answer</h2><form method='post' action='/lab/bank/create'><label class='small muted'>Name</label> <input type='text' name='title' required><br>"
               "<label class='small muted'>Kind</label> <select name='kind'>" + "".join(f"<option value='{k}'>{e(v)}</option>" for k, v in answerbank.KIND_LABEL.items()) + "</select><br>"
               f"<label class='small muted'>Built from these confirmed statements (hold Ctrl or Cmd to pick several)</label><select name='ids' multiple size='6' style='width:100%'>{opts}</select>"
               "<label class='small muted'>The answer, in your words (leave empty to start from the statements' own words)</label><textarea name='text' rows='5'></textarea>"
               "<label class='small muted'>Shorter version (optional)</label><textarea name='short' rows='2'></textarea><label class='small muted'>Employer (only if it names one)</label> <input type='text' name='employer'><br><button>Save as draft</button></form></div>")
    return P("Answer bank", "".join(out), "lab")


# ------------------------------------------------------------------ gaps
def gaps_page(msg=""):
    d = service.desk()
    rows = list(d.STATE["rows"])[:300]
    jobs = []
    for r in rows:
        try:
            site, jid = core.split_key(r["key"])
            src = d.source_row(site, jid)
            text, _ = adverts.best_text(r["key"], d.html_to_text(src.get("description")) if src.get("description") else "")
            jobs.append((r["key"], r.get("title", ""), text))
        except Exception:
            continue
    res = gaps.over_jobs(jobs)
    n_adv = sum(1 for j in jobs if len(j[2]) >= 300)
    out = [nav("gaps"), f"<h1>Skill gaps</h1>{msg_html(msg)}<p class='muted'>Read from {n_adv} adverts in your queue that have enough text (of {len(jobs)} queued). Only things no confirmed statement covers are listed. Nothing here is added to your CV by itself.</p>"]
    if not res:
        out.append("<div class='banner'>No gaps to show: either no queued job has a full advert yet, or everything asked for is covered.</div>")
    for f, lst in sorted(res.items(), key=lambda kv: -sum(x["count"] for x in kv[1])):
        out.append(f"<div class='card'><h2>{e(FIELD_LABEL.get(f, f))}</h2><table class='t'><tr><th>Asked for</th><th>Adverts</th><th>Example</th><th></th></tr>")
        for g in lst[:15]:
            ex = ", ".join(f"<a href='/lab/job?key={Q(k, safe='')}'>{e(t[:40])}</a>" for k, t in g["examples"][:2])
            dec = f"<span class='pill'>{e(g['decision'])}</span>" if g["decision"] else ""
            out.append(f"<tr><td><b>{e(g['term'])}</b><br><span class='small muted'>{e(g['kind'])}</span> {dec}</td><td>{g['count']} ({g['required']} required)</td><td class='small'>{ex}</td><td>"
                       f"<details class='d'><summary>I have this</summary><form method='post' action='/lab/gaps/have'><input type='hidden' name='term' value='{e(g['term'])}'><textarea name='sentence' rows='2' placeholder='One sentence, in your words, about when you used it'></textarea><button>Start a statement (unconfirmed)</button></form></details>"
                       + post_btn("/lab/gaps/decide", {"term": g["term"], "decision": "dont"}, "I don't", "ghost") + post_btn("/lab/gaps/decide", {"term": g["term"], "decision": "not_relevant"}, "Not relevant", "ghost") + "</td></tr>")
        out.append("</table></div>")
    return P("Skill gaps", "".join(out), "lab")


# ------------------------------------------------------------------ timeline
def timeline_page(msg=""):
    d = service.desk()

    def exists(k):
        try:
            site, jid = core.split_key(k)
            return bool(d.source_row(site, jid)) if jid else None
        except Exception:
            return None
    tl = deadlines.gather(exists=exists)
    out = [nav("time"), f"<h1>Dates and what is waiting</h1>{msg_html(msg)}<p class='muted'>Today is {e(core.today())}. <a class='btn ghost' href='/lab/dates.ics'>Download dates as a calendar file (.ics)</a></p>"]
    for w in tl["warnings"]:
        out.append(f"<div class='flag'>{e(w)}</div>")
    labels = [("closing_soon", "Closing soon"), ("saved_not_started", "Saved, not started"), ("started_not_sent", "Started, not sent"), ("waiting", "Applied, waiting"), ("interviews", "Interviews"),
              ("followups", "Follow-ups due"), ("unknown_closing", "Closing date unknown"), ("gone", "No longer on their site"), ("closed", "Closed")]
    for k, label in labels:
        rows = tl[k]
        out.append(f"<div class='card'><h2>{label} ({len(rows)})</h2>")
        if not rows:
            out.append("<span class='muted small'>Nothing here.</span>")
        else:
            out.append("<table class='t'>")
            for r in rows[:30]:
                when = r.get("closing_iso") or r.get("next_action_date") or ""
                extra = f"{r['days']} days left" if r.get("days") is not None else ""
                link = f"/lab/sent/view?id={r['id']}" if "id" in r and "sent_at" in r else f"/job?key={Q(r['key'], safe='')}"
                out.append(f"<tr><td><a href='{link}'>{e((r.get('title') or r['key'])[:70])}</a></td><td>{e(r.get('company', ''))}</td><td>{e(when)} <span class='muted small'>{e(extra)}</span></td></tr>")
            out.append("</table>")
        out.append("</div>")
    st = deadlines.stale_sources()
    if st:
        out.append("<div class='card'><h2>Sites overdue for a refresh</h2><ul>" + "".join(f"<li>{e(s['site'])}: newest job seen {s['last_seen']} ({s['age_days']} days ago; should be every {s['refresh_days']} days)</li>" for s in st[:12]) + "</ul></div>")
    return P("Dates", "".join(out), "lab")


# ------------------------------------------------------------------ what I sent
def sent_list_page(msg=""):
    rows = sent.all_sent()
    out = [nav("sent"), f"<h1>What I sent</h1>{msg_html(msg)}"]
    if not rows:
        out.append("<div class='banner'>Nothing yet. On a job's lab page, press “I have sent it” after you press Submit on the employer's site, and the app keeps exactly what you sent.</div>")
    else:
        out.append("<table class='t'><tr><th>Date</th><th>Job</th><th>Employer</th><th>Status</th><th>Next</th></tr>")
        for r in rows:
            out.append(f"<tr><td>{e(r['sent_at'][:10])}</td><td><a href='/lab/sent/view?id={r['id']}'>{e(r['title'][:70])}</a></td><td>{e(r['company'])}</td><td><span class='pill'>{e(r['status'])}</span></td>"
                       f"<td class='small'>{e(r['next_action'] or '')} {e(r['next_action_date'] or '')}</td></tr>")
        out.append("</table>")
    return P("What I sent", "".join(out), "lab")


def sent_view_page(sid, msg=""):
    d = sent.get(sid)
    if not d:
        return None
    problems = sent.verify(sid)
    out = [nav("sent"), f"<p><a href='/lab/sent'>← all applications</a></p><h1>{e(d['title'])}</h1><p class='muted'>{e(d['company'])} · sent {e(d['sent_at'][:16].replace('T', ' '))} · field: {e(d['field'])} · "
           f"<a href='{e(d['link'])}' rel='noopener noreferrer'>the advert or form</a></p>", msg_html(msg)]
    if problems:
        out.append("<div class='flag'>" + e("; ".join(problems)) + "</div>")
    out.append("<div class='card'><h2>Files exactly as sent</h2>" + (f"<a class='btn' href='/lab/sent/file?id={sid}&kind=cv'>CV (PDF)</a> " if d["cv_file"] else "<span class='muted'>No CV file was kept (none had been made).</span> ") +
               (f"<a class='btn ghost' href='/lab/sent/file?id={sid}&kind=docx'>CV (Word)</a>" if d["docx_file"] else "") + "</div>")
    out.append("<div class='card'><h2>Claims you made here <span class='small muted'>(for interview preparation)</span></h2>")
    for title, items in sent.claims(sid):
        out.append(f"<h3>{e(title)}</h3><ul>" + "".join(f"<li>{e(t)}</li>" for t in items) + "</ul>")
    out.append("</div>")
    if d["letter_text"]:
        out.append(f"<div class='card'><h2>Letter</h2><pre style='white-space:pre-wrap;font:inherit'>{e(d['letter_text'])}</pre></div>")
    if d["answers_json"]:
        out.append("<div class='card'><h2>Form answers</h2><table class='t'>" + "".join(f"<tr><td>{e(str(a.get('question', ''))[:90])}</td><td>{e(str(a.get('value', ''))[:200])}</td><td class='small muted'>{e(str(a.get('source', '')))}</td></tr>" for a in d["answers_json"]) + "</table></div>")
    out.append("<details class='card'><summary><b>The advert as it was</b></summary><pre style='white-space:pre-wrap;font:inherit'>" + e(d["advert_text"] or "(none kept)") + "</pre></details>")
    out.append(f"<details class='card'><summary><b>Facts used</b></summary><pre style='white-space:pre-wrap'>{e(json.dumps({k: v for k, v in (d['facts_json'] or {}).items() if k not in facts.SENSITIVE}, indent=1, ensure_ascii=False))}</pre></details>")
    sts = "".join(f"<option {'selected' if d['status'] == s else ''}>{s}</option>" for s in sent.STATUSES)
    out.append(f"<div class='card'><h2>Where it stands</h2><form method='post' action='/lab/sent/update'><input type='hidden' name='id' value='{sid}'><select name='status'>{sts}</select> "
               f"<label class='small muted'>Next step</label> <input type='text' name='next_action' value='{e(d['next_action'])}'> <label class='small muted'>on</label> <input type='text' name='next_action_date' value='{e(d['next_action_date'])}' placeholder='2026-12-31' size='11'>"
               f"<br><textarea name='notes' rows='3' placeholder='Notes'>{e(d['notes'])}</textarea><button>Save</button></form><ol class='small'>" + "".join(f"<li>{e(ev['at'][:16])} — {e(ev['status'])} {e(ev['note'])}</li>" for ev in d["events"]) + "</ol></div>")
    return P("Application", "".join(out), "lab")


# ------------------------------------------------------------------ settings
def settings_page(msg=""):
    s = settings.get()
    try:
        import sys
        sys.path.insert(0, str(core.ROOT / "ai"))
        import ai_client
        st = ai_client.status()
        ai = f"{st.get('used_today', '?')} of {st.get('daily_limit', '?')} used today" if isinstance(st, dict) else str(st)
    except Exception as ex:
        ai = f"not available ({type(ex).__name__})"
    out = [nav("set"), f"<h1>Settings</h1>{msg_html(msg)}<form method='post' action='/lab/settings/save'><div class='card'><h2>On the Jobs page</h2>"
           f"<label>My places (one per line)</label><br><textarea name='locations' rows='3'>{e(chr(10).join(s['locations']))}</textarea><p class='small muted'>The “My places” filter keeps jobs in these places.</p>"
           "<label>Job fields I care about</label><br>" + "".join(f"<label style='margin-right:12px'><input type='checkbox' name='fields' value='{f}' {'checked' if f in s['fields'] else ''}> {e(FIELD_LABEL[f])}</label>" for f in FIELDS) +
           f"<p><label><input type='checkbox' name='hide_outside_uk' {'checked' if s['hide_outside_uk'] else ''}> Hide jobs known to be outside the UK (always shown as a count)</label><br>"
           f"<label><input type='checkbox' name='hide_unpaid' {'checked' if s['hide_unpaid'] else ''}> Hide unpaid and voluntary roles (shown as a count you can open)</label><br>"
           f"<label><input type='checkbox' name='collapse_copies' {'checked' if s['collapse_copies'] else ''}> Show one row for the same job on several sites</label></p></div>"
           f"<div class='card'><h2>Dates and fetching</h2><label>Warn when a job closes within <input type='text' name='closing_soon_days' value='{s['closing_soon_days']}' size='3'> days</label><br>"
           f"<label>Refresh each site every <input type='text' name='refresh_default' value='{s['refresh_days'].get('default', 3.5)}' size='4'> days (3.5 is about twice a week)</label><br>"
           f"<label>Wait <input type='text' name='fetch_delay_seconds' value='{s['fetch_delay_seconds']}' size='3'> seconds between two requests to one site when fetching adverts</label></div>"
           f"<div class='card'><h2>AI helper</h2><p>{e(ai)}. The limit itself is set in ai/.env (AI_DAILY_LIMIT); letters and drafts still work by hand when it is off or full.</p></div><button>Save settings</button></form>"]
    return P("Settings", "".join(out), "lab")
