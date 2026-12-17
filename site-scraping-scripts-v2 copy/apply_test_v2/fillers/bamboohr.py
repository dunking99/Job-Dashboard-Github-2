"""BambooHR careers pages (<company>.bamboohr.com/careers/<id>). No account. The job page has an 'Apply for This Job'
button that shows the application form (name, email, phone, address, CV, a few questions). Never submits.
Open / closed comes from the public JSON at /careers/<id>/detail (404 or status other than Open = gone).
Written from the public pages (the form itself was not filled on a real employer site): never tried."""
import re

from . import _generic
from ._http import get_json

NAME, ACCOUNT = "BambooHR", False
ONE_PAGE = True


def form_url(url):
    m = re.search(r"(https://[a-z0-9-]+\.bamboohr\.com/careers/\d+)", url or "", re.I)
    return m.group(1) if m else url


def read(job):
    base = form_url(job["url"])
    try:
        d = get_json(base + "/detail")
    except Exception:
        d = {}
    if d is None or (d and d.get("result", {}).get("jobOpening", {}).get("jobOpeningStatus", "Open") != "Open"):
        return {"state": "gone", "form_url": base, "deadline": job.get("deadline", ""), "questions": []}
    return _generic.browser_read(job, base)


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^apply( for this job| now)?$")
