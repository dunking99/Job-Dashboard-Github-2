"""Pinpoint (*.pinpointhq.com and careers sites on it). Public one-page form at /postings/<id>/applications/new;
questions read in the apply Chrome. Never submits."""
import re

from . import engine

NAME, ACCOUNT = "Pinpoint", False
ONE_PAGE = True


def form_url(url):
    m = re.search(r"(https://[^/]+/(?:[a-z]{2}/)?postings/[0-9a-f-]{36})", url or "")
    return m.group(1) + "/applications/new" if m else url


def read(job):
    return {"state": "browser", "form_url": form_url(job["url"]), "deadline": job.get("deadline", ""), "questions": []}


def start(page, ctx):
    try:
        b = page.locator("button:has-text('Accept all'), button:has-text('Accept')").first
        if b.count() and b.is_visible():
            b.click()
    except Exception:
        pass
    if "/applications/new" not in page.url:
        engine.click_text(page, r"^apply( for this job| now)?$", 4000)
        page.wait_for_timeout(2000)


def fill_hook(page, f, ctx):
    """Date of birth is three drop-downs (day / month / year) with no labels of their own."""
    n = f.get("name", "")
    m = re.search(r"date_of_birth\((\d)i\)", n)
    if not m:
        return None
    dob = (ctx["me"].get("date_of_birth") or "").strip()     # YYYY-MM-DD or DD/MM/YYYY
    parts = re.findall(r"\d+", dob)
    if len(parts) != 3:
        print(f"  -  left for you: date of birth ({'day month year'.split()[3 - int(m.group(1))]})")
        return False
    y, mo, d = (parts if len(parts[0]) == 4 else parts[::-1])
    val = {"3": str(int(d)), "2": str(int(mo)), "1": y}[m.group(1)]
    engine.el(f).select_option(val)
    print(f"  ok date of birth part <- {val!r} (applicant.json)")
    return True
