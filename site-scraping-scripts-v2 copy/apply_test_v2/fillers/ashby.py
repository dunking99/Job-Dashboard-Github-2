"""Ashby (jobs.ashbyhq.com). Public form: question list from Ashby's own page API (no login); one page; never submits."""
import re

from . import engine
from ._http import get_json, q

NAME, ACCOUNT = "Ashby", False
ONE_PAGE = True
GQL = "https://jobs.ashbyhq.com/api/non-user-graphql?op=ApiJobPosting"
QUERY = ("query ApiJobPosting($organizationHostedJobsPageName: String!, $jobPostingId: String!) { jobPosting("
         "organizationHostedJobsPageName: $organizationHostedJobsPageName, jobPostingId: $jobPostingId) { id title isListed "
         "applicationDeadline applicationForm { sections { title fieldEntries { ... on FormFieldEntry { id isRequired field } } } } } }")
KINDS = {"String": "text", "Email": "text", "Phone": "text", "Number": "text", "Date": "text", "LongText": "written",
         "File": "file", "ValueSelect": "choice", "MultiValueSelect": "multichoice", "Boolean": "choice", "Location": "text",
         "SocialLink": "text"}


def ids(url):
    m = re.search(r"ashbyhq\.com/([^/?#]+)/([0-9a-f-]{36})", url or "")
    return (m.group(1), m.group(2)) if m else None


def form_url(url):
    i = ids(url)
    return f"https://jobs.ashbyhq.com/{i[0]}/{i[1]}/application" if i else url


def read(job):
    i = ids(job["url"])
    if not i:
        return None
    d = get_json(GQL, {"operationName": "ApiJobPosting", "query": QUERY,
                       "variables": {"organizationHostedJobsPageName": i[0], "jobPostingId": i[1]}})
    jp = ((d or {}).get("data") or {}).get("jobPosting")
    if not jp:
        return {"state": "gone", "form_url": form_url(job["url"]), "deadline": job.get("deadline", ""), "questions": []}
    out, pos = [], 0
    for sec in (jp.get("applicationForm") or {}).get("sections") or []:
        for fe in sec.get("fieldEntries") or []:
            f = fe.get("field") or {}
            t = f.get("type", "")
            kind = KINDS.get(t, "text")
            opts = ["Yes", "No"] if t == "Boolean" else [v.get("label", "").strip() for v in f.get("selectableValues") or []]
            path = f.get("path", "")
            field = {"_systemfield_resume": "resume", "_systemfield_cover_letter": "cover_letter"}.get(path, path) if kind == "file" else path
            pos += 1
            out.append(q(pos, field, f.get("title"), kind, fe.get("isRequired"), opts))
    return {"state": "read", "form_url": form_url(job["url"]), "deadline": (jp.get("applicationDeadline") or job.get("deadline") or "")[:10],
            "questions": out}


def start(page, ctx):
    if "/application" not in page.url:
        engine.click_text(page, r"^apply for this job$|^application$", 3000)
        page.wait_for_timeout(1500)


def fill_hook(page, f, ctx):
    return None


YESNO_JS = r"""() => {
  const out = [];
  document.querySelectorAll('[class*=yesno i], [class*=YesNo]').forEach((box, i) => {
    const btns = [...box.querySelectorAll('button')].filter(b => /^(yes|no)$/i.test(b.innerText.trim()));
    if (btns.length !== 2) return;
    let p = box.parentElement, label = '';
    for (let k = 0; k < 4 && p && !label; k++, p = p.parentElement) { const l = p.querySelector('label, [class*=label i]'); if (l && !l.contains(box)) label = l.innerText.trim(); }
    btns.forEach(b => b.setAttribute('data-jf', 'yn' + i + '-' + b.innerText.trim().toLowerCase()));
    const chosen = btns.find(b => /active|selected|checked/i.test(b.className) || b.getAttribute('aria-pressed') === 'true');
    out.push({jf: 'yn' + i, label, req: /\*\s*$/.test(label), value: chosen ? chosen.innerText.trim() : ''});
  });
  return out; }"""


def before_page(page, ctx):
    """Ashby's Yes/No questions are two buttons, not radios: answer them here."""
    c, me, key, comp = ctx["c"], ctx["me"], ctx["key"], ctx["comp"]
    try:
        boxes = page.evaluate(YESNO_JS)
    except Exception:
        return
    for b in boxes:
        label = engine.clean_label(b["label"])
        if b["value"]:
            print(f"  =  already chosen: {label[:60]} = {b['value']!r}")
            continue
        ans, src = engine.answer(c, me, key, comp, engine.norm(label)[:60], label, "choice", ["Yes", "No"])
        yn = engine.norm(str(ans or ""))
        if yn not in ("yes", "no"):
            print(f"  -  left for you: {label[:80]} (Yes / No)")
            continue
        page.locator(f'[data-jf="{b["jf"]}-{yn}"]').first.click()
        print(f"  ok {label[:60]} <- {yn.title()!r} ({src})")
