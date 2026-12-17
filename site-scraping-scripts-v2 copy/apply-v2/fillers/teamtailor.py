"""Teamtailor (*.teamtailor.com and careers sites on it). Public one-page form at /jobs/<id>/applications/new
(some jobs open it as a pop-up from the job page); questions read in the apply Chrome. Never submits."""
import re

from . import engine

NAME, ACCOUNT = "Teamtailor", False
ONE_PAGE = True


def form_url(url):
    m = re.search(r"(https://[^/]+/jobs/\d+[^/?#]*)", url or "")
    return m.group(1) + "/applications/new" if m else url


def read(job):
    return {"state": "browser", "form_url": form_url(job["url"]), "deadline": job.get("deadline", ""), "questions": []}


def start(page, ctx):
    for sel in ("button:has-text('Accept all')", "button:has-text('Accept')", "button:has-text('Allow all')"):
        try:
            b = page.locator(sel).first
            if b.count() and b.is_visible():
                b.click()
                page.wait_for_timeout(500)
                break
        except Exception:
            pass
    if engine.password_boxes(page) == 0 and len(engine.scan(page)) < 3:
        engine.click_text(page, r"^(apply|apply for this job|apply now)$", 4000)
        page.wait_for_timeout(2500)
