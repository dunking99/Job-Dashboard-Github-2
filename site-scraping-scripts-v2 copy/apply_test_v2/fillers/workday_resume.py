"""Workday, resume route: a separate module beside workday.py (which is untouched).

Everything is reused from workday.py. Only the start differs: instead of "Apply Manually", press "Autofill with Resume",
upload the CV PDF the script built, wait for Workday to read it, and press Continue. Workday then fills My Information,
My Experience and more from the CV, and the normal page loop reads what is still empty, asks the AI and fills it.
If the job offers no "Autofill with Resume" (a draft already exists, or the site does not have it), the original start is used.
Not used unless a runner asks for it (run_resume.py).
"""
from pathlib import Path

from .workday import *                      # noqa: F401,F403  (everything else is Workday's own)
from . import workday as _w

NAME = "Workday"


def start(page, ctx):
    page.wait_for_timeout(2000)
    if "/apply" not in page.url:
        b = page.locator(_w.A.format("adventureButton")).first
        if b.count():
            b.click()
            page.wait_for_timeout(2500)
    cv = ctx.get("tailored_cv") or ""
    for n in range(16):
        a = page.locator(_w.A.format("autofillWithResume"))
        if a.count() and a.first.is_visible():
            if not cv or not Path(cv).exists():
                print(f"  !  no CV file to upload ({cv!r}): using Apply Manually instead", flush=True)
                break
            a.first.click()
            print("  started: autofillWithResume", flush=True)
            page.wait_for_timeout(3000)
            if _upload(page, cv):
                return
            print("  !  the resume upload did not finish: stopping here for you", flush=True)
            ctx["resume_failed"] = True
            return
        if n >= 10 and page.locator(_w.A.format("applyManually")).count() and page.locator(_w.A.format("applyManually")).first.is_visible():
            break                                  # the pop-up has been up a good while and offers no resume route
        if _w.engine.password_boxes(page) or page.locator(_w.A.format("progressBar")).count():
            return
        page.wait_for_timeout(700)
    _w.start(page, ctx)                      # no resume route here: the normal start


def _upload(page, cv):
    """On the 'Autofill with Resume' page: put the PDF in, wait until Workday shows it, press Continue. True when the page moved on."""
    try:                                                         # the file input is only added to the page when needed: set_input_files waits for it
        page.locator("input[type=file]").first.set_input_files(cv, timeout=15000)
    except Exception as ex:
        print(f"  !  could not give the CV to the page ({type(ex).__name__})", flush=True)
        return False
    print(f"  uploaded {Path(cv).name}; waiting for Workday to read it ...", flush=True)
    ok = False
    for _ in range(30):                                          # up to 30s
        page.wait_for_timeout(1000)
        if page.locator(_w.A.format("file-upload-successful")).count() or Path(cv).name in (page.locator("body").inner_text() or ""):
            ok = True
            break
    if not ok:
        return False
    before = _w.step_name(page)
    page.locator(_w.A.format("pageFooterNextButton")).first.click()
    for _ in range(40):                                          # Workday reads the CV: can take a while
        page.wait_for_timeout(1000)
        if _w.step_name(page) != before:
            print(f"  Workday finished reading the CV; now on: {_w.step_name(page)!r}", flush=True)
            return True
    return False


def known_first(page, ctx):
    """Country first (as normal), then undo what the CV reader does to the phone: it types '+44 7492 ...', which Workday rejects
    next to the Country Phone Code +44. The box must hold the number with its 0: 07492 ..."""
    import re
    _w.known_first(page, ctx)
    box = page.locator("[name=phoneNumber]").first
    if not box.count():
        return
    local = re.sub(r"^\+44[\s(]*0?\)?\s*", "0", str(ctx["me"].get("phone", "")).strip())
    if not local.startswith("0"):
        return
    now = (box.input_value() or "").strip()
    if now != local:
        box.click()
        box.fill(local)
        box.press("Tab")
        print(f"  ok Phone Number: Workday had {now!r}, set to {local!r}", flush=True)
