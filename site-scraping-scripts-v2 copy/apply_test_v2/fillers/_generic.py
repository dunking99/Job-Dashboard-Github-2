"""Shared start step for account-gated sites read in the browser: open the job page, press its 'Apply' button once
(that only opens the form or the sign-in page; it sends nothing), then the engine takes over."""
import re

from . import engine


def start_apply(page, ctx, pattern, exclude=None, wait=4000):
    page.wait_for_timeout(1500)
    engine.dismiss_cookies(page)
    real = [f for f in engine.scan(page) if f["kind"] != "file"
            and not engine.SKIP_RE.search(f["label"] + " " + f.get("name", "") + " " + f.get("ph", ""))
            and not re.search(r"keyword|location|search|distance|radius", f["label"] + " " + f.get("name", ""), re.I)]
    if engine.password_boxes(page) or len(real) >= 3:
        return                                     # already on a form / sign-in page
    t = engine.click_text(page, pattern, 5000, exclude)
    if t:
        print(f"  started: pressed {t!r} on the job page")
        page.wait_for_timeout(wait)
        if len(page.context.pages) > 1 and page.context.pages[-1] is not page and page.context.pages[-1].url != "about:blank":
            ctx["page"] = page.context.pages[-1]   # some sites open the form in a new tab
            ctx["page"].wait_for_timeout(2500)
    else:
        print("  no Apply button found on the page: carrying on with what is shown")


def browser_read(job, form_url=None):
    return {"state": "browser", "form_url": form_url or job["url"], "deadline": job.get("deadline", ""), "questions": []}
