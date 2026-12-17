"""Oracle Recruiting Cloud (*.oraclecloud.com /hcmUI/CandidateExperience) and Taleo.
Oracle: Apply -> email page (+ 'I agree with the terms') -> Next -> a code is emailed (you type it; the filler waits)
-> the form (one long page or a few steps with Next) -> Submit (never pressed). Taleo: sign in / create account, then
pages with 'Save and Continue'."""
import re

from . import _generic, engine

NAME, ACCOUNT = "Oracle", True


def read(job):
    return _generic.browser_read(job, re.sub(r"\?.*$", "", job["url"]))


def start(page, ctx):
    _generic.start_apply(page, ctx, r"^(apply( now)?|apply for (this )?job)$")


def fill_hook(page, f, ctx):
    """The email page's 'I agree with the terms and conditions' box: needed to go on (like signing in)."""
    if f["kind"] == "checkbox" and re.search(r"agree with the terms", f["label"], re.I) and "/apply/email" in page.url:
        if ctx["test"]:
            print("  -  left for you: I agree with the terms and conditions (test mode)")
            return False
        engine.el(f, 0).check(force=True)
        print("  ok ticked 'I agree with the terms and conditions' (Oracle's email step; read them in the page if you want)")
        return True
    return None
