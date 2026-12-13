"""Workable (apply.workable.com). Public form: question list from Workable's form API (no login); one page; never submits."""
import re

from . import engine
from ._http import get_json, q

NAME, ACCOUNT = "Workable", False
ONE_PAGE = True
KINDS = {"text": "text", "email": "text", "phone": "text", "number": "text", "date": "text", "paragraph": "written",
         "textarea": "written", "file": "file", "boolean": "choice", "dropdown": "choice", "multiple": "choice",
         "select": "choice", "checkbox": "multichoice", "multiselect": "multichoice"}


def shortcode(url):
    m = re.search(r"apply\.workable\.com/(?:[^/]+/)?j/([0-9A-F]{8,12})", url or "", re.I)
    return m.group(1).upper() if m else None


def form_url(url):
    s = shortcode(url)
    if s:
        m = re.search(r"apply\.workable\.com/([^/]+)/j/", url)
        acct = m.group(1) + "/" if m and m.group(1) != "j" else ""
        return f"https://apply.workable.com/{acct}j/{s}/apply/"
    return url                                    # jobs.workable.com/view/...: the filler clicks "Apply now"


def read(job):
    s = shortcode(job["url"])
    if not s:
        return None                               # jobs.workable.com links: questions are learned while filling
    import time
    import urllib.error
    for wait in (2, 30, 90):                      # Workable allows about one request every 2 s (429 otherwise)
        time.sleep(wait)
        try:
            d = get_json(f"https://apply.workable.com/api/v1/jobs/{s}/form")
            break
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait == 90:
                raise
            print(f"   Workable says too many requests: waiting {wait * 3} s")
    if d is None:
        return {"state": "gone", "form_url": form_url(job["url"]), "deadline": job.get("deadline", ""), "questions": []}
    out, pos = [], 0
    for sec in d:
        for f in sec.get("fields") or []:
            t = f.get("type", "text")
            kind = KINDS.get(t, "text")
            opts = ["Yes", "No"] if t == "boolean" else [o.get("body") or o.get("name") or o.get("label") or ""
                                                         for o in f.get("choices") or f.get("options") or []]
            fid = f.get("id", "")
            field = ("cover_letter" if "cover" in fid else "resume") if kind == "file" else fid
            pos += 1
            out.append(q(pos, field, f.get("label"), kind, f.get("required"), opts))
    return {"state": "read", "form_url": form_url(job["url"]), "deadline": job.get("deadline", ""), "questions": out}


def start(page, ctx):
    if "jobs.workable.com/view" in page.url:     # aggregator page: its Apply button goes to the real form
        n = len(page.context.pages)
        engine.click_text(page, r"^apply now$", 5000)
        page.wait_for_timeout(5000)
        if len(page.context.pages) > n:
            page = ctx["page"] = page.context.pages[-1]
            page.wait_for_load_state("domcontentloaded")
            page.wait_for_timeout(2500)
        elif "jobs.workable.com/view" in page.url:
            print("  !  this jobs.workable.com listing did not open a Workable form (many are copies of jobs on other "
                  "sites, shown as 'via ...'): open the employer's own link instead")
    if "/apply" not in page.url:
        engine.click_text(page, r"^apply for this job$|^application$", 4000)
        page.wait_for_timeout(2000)
    for fr in page.frames:                         # cookie banner
        try:
            b = fr.locator("button:has-text('Accept all'), button[data-ui=cookie-consent-accept]").first
            if b.count() and b.is_visible():
                b.click()
        except Exception:
            pass
