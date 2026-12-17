"""SmartRecruiters (jobs.smartrecruiters.com). Public posting API says whether the job is open and gives the form link;
the form itself is behind a bot check, so its questions are read in the apply Chrome (extract --browser, or while
filling). Form: page 1 personal details + CV, then screening questions; the last button is Submit (never pressed)."""
import re

from . import engine
from ._http import get_json

NAME, ACCOUNT = "SmartRecruiters", False


def ids(url):
    m = re.search(r"smartrecruiters\.com/(?:ni/)?([^/?#]+)/(\d{12,16}|[0-9a-f-]{36})", url or "")
    if m:
        return m.group(1), m.group(2)
    m = re.search(r"oneclick-ui/company/([^/]+)/publication/([0-9a-f-]{36})", url or "")
    return (m.group(1), m.group(2)) if m else None


def read(job):
    i = ids(job["url"])
    if not i:
        return None
    if "oneclick-ui" in job["url"]:
        return {"state": "browser", "form_url": job["url"], "deadline": job.get("deadline", ""), "questions": []}
    d = get_json(f"https://api.smartrecruiters.com/v1/companies/{i[0]}/postings/{i[1]}")
    if not d or d.get("active") is False:
        return {"state": "gone", "form_url": job["url"], "deadline": job.get("deadline", ""), "questions": []}
    form = f"https://jobs.smartrecruiters.com/oneclick-ui/company/{i[0]}/publication/{d.get('uuid')}"
    return {"state": "browser", "form_url": form, "deadline": job.get("deadline", ""), "questions": []}


def form_url(url):
    return url


def start(page, ctx):
    page.wait_for_timeout(2500)
    if "/expired" in page.url:
        print("  !  SmartRecruiters says this job has expired.")
    try:
        b = page.locator("#onetrust-accept-btn-handler").first
        if b.count() and b.is_visible():
            b.click()
    except Exception:
        pass
    if "oneclick-ui" not in page.url:
        engine.click_text(page, r"^(i'm interested|apply now|apply)$", 4000)
        page.wait_for_timeout(3000)


def is_review(page):
    return engine.looks_like_review(page)


def fill_hook(page, f, ctx):
    """The phone country picker already shows the right code (from your phone number): leave it alone."""
    if re.search(r"country/region or code", f["label"] + " " + f.get("name", "") + " " + f.get("ph", ""), re.I):
        return True
    return None
