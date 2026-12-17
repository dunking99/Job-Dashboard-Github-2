"""Workday (*.myworkdayjobs.com, *.myworkdaysite.com). Needs an account per employer ("tenant").

Reader: Workday's public job JSON (CXS) says whether the job still takes applications and its end date. The questions
are only shown after signing in, so they are recorded page by page during the first fill (then `todo` lists them).

Flow: job page -> Apply -> Apply Manually -> Create Account / Sign In -> My Information -> My Experience ->
Application Questions (1-2 pages) -> Voluntary Disclosures -> Self Identify (some) -> Review. The filler fills each page
and presses "Save and Continue"; it STOPS on Review (whose button is Submit) and on any page with a required question
it cannot answer.
"""
import re

from . import engine
from ._http import get_json

NAME, ACCOUNT = "Workday", True
A = "[data-automation-id='{}']"


def parts(url):
    """(host, tenant, site, job path after /job/) from a Workday link."""
    m = re.search(r"https://([^/]+\.myworkdayjobs\.com)/(?:[a-z]{2}-[A-Z]{2}/)?([^/]+)/job/([^?#]+)", url or "")
    if m:
        host = m.group(1)
        return host, host.split(".")[0], m.group(2), m.group(3).split("/apply")[0]
    m = re.search(r"https://(wd\d+\.myworkdaysite\.com)/(?:[a-z]{2}-[A-Z]{2}/)?recruiting/([^/]+)/([^/]+)/job/([^?#]+)", url or "")
    if m:
        return m.group(1), m.group(2), m.group(3), m.group(4).split("/apply")[0]
    return None


def form_url(url):
    return re.sub(r"\?.*$", "", url or "")


def read(job):
    pp = parts(job["url"])
    if not pp:
        return None
    host, tenant, site, path = pp
    import urllib.error
    try:
        d = get_json(f"https://{host}/wday/cxs/{tenant}/{site}/job/{path}")
    except urllib.error.HTTPError as e:
        if e.code != 403:
            raise
        # some Workday sites refuse the job JSON (403); the job may still be open: find out in the browser
        return {"state": "browser", "form_url": form_url(job["url"]), "deadline": job.get("deadline", ""), "questions": []}
    info = (d or {}).get("jobPostingInfo") or {}
    if not info or info.get("canApply") is False:
        return {"state": "gone", "form_url": form_url(job["url"]), "deadline": job.get("deadline", ""), "questions": []}
    return {"state": "browser", "form_url": form_url(job["url"]), "deadline": (info.get("endDate") or job.get("deadline") or "")[:10],
            "questions": []}


def start(page, ctx):
    """Job page -> Apply -> Apply Manually (or straight on when Workday already shows the form)."""
    page.wait_for_timeout(2000)
    if "/apply" not in page.url:
        b = page.locator(A.format("adventureButton")).first
        if b.count():
            b.click()
            page.wait_for_timeout(2500)
    for _ in range(12):                              # the 'Start Your Application' pop-up can take a few seconds
        for aid in ("applyManually", "useMyLastApplication"):
            m = page.locator(A.format(aid))
            if m.count() and m.first.is_visible():
                m.first.click()
                print(f"  started: {aid}")
                page.wait_for_timeout(4000)
                return
        if engine.password_boxes(page) or page.locator(A.format("progressBar")).count():
            return
        page.wait_for_timeout(700)


def step_name(page):
    try:
        return re.sub(r"current step \d+ of \d+\s*", "", page.locator(A.format("progressBarActiveStep")).first.inner_text(timeout=2000)).strip()
    except Exception:
        return ""


def is_review(page):
    s = step_name(page)
    return s.lower().startswith("review") or engine.looks_like_review(page)


def find_next(page):
    b = page.locator(A.format("bottom-navigation-next-button")).first
    if b.count() and b.is_visible():
        t = (b.inner_text() or "").strip()
        if engine.SUBMIT_RE.search(t):
            return None, None                       # on Review the same button says Submit: never
        return b, t
    return engine.find_next(page)


def _click(page, aid):
    """Workday buttons sit under an invisible 'click_filter' layer: click that layer (or force)."""
    b = page.locator(A.format(aid)).first
    if not b.count():
        return False
    flt = page.locator(f"{A.format(aid)} ~ {A.format('click_filter')}, {A.format('click_filter')}[aria-label='{(b.inner_text() or '').strip()}']").first
    try:
        (flt if flt.count() else b).click(force=True)
    except Exception:
        b.click(force=True)
    return True


def account(page, ctx):
    """Create Account / Sign In step. Passwords only from / to the macOS Keychain."""
    import keychain
    me, tenant = ctx["me"], ctx["tenant"]
    email = me.get("email", "")
    if ctx["test"]:
        print("  stop: Workday Create Account / Sign In page reached (test mode never signs in or creates accounts).")
        return "stop"
    pw = keychain.get("workday", tenant, email) if email else None
    creating = page.locator(A.format("verifyPassword")).count() > 0
    if not pw and not creating and email:                     # a plain sign-in page: try your one shared password
        pw = keychain.shared(email)
    if pw:
        if creating:
            page.locator(A.format("signInLink")).first.click()
            page.wait_for_timeout(2000)
        page.locator(A.format("email")).first.fill(email)
        page.locator(A.format("password")).first.fill(pw)
        print(f"  signing in to Workday '{tenant}' as {email} (password from Keychain)")
        _click(page, "signInSubmitButton")
        page.wait_for_timeout(6000)
    elif ctx["opts"].create_account and creating:
        pw = keychain.new_password(email=email)
        if not keychain.put("workday", tenant, email, pw):
            print("  !  the Keychain refused to save the new password: stopped (no account made)")
            return "stop"
        print(f"  creating a Workday account for '{tenant}' with {email}; password saved in Keychain as "
              f"{keychain.service('workday', tenant)} (not shown)")
        page.locator(A.format("email")).first.fill(email)
        page.locator(A.format("password")).first.fill(pw)
        page.locator(A.format("verifyPassword")).first.fill(pw)
        cb = page.locator(A.format("createAccountCheckbox"))
        if cb.count():
            cb.first.check(force=True)
        _click(page, "createAccountSubmitButton")
        page.wait_for_timeout(7000)
    else:
        print(f"  Workday '{tenant}' needs an account and there is no saved password.\n"
              f"     First time at this employer: run again with --create-account (password is made and kept in Keychain).\n"
              f"     Already have one: python keychain.py set workday {tenant}   (then run fill again), or sign in now by hand.")
    if engine.password_boxes(page):
        err = ""
        try:
            err = page.locator(A.format("errorMessage")).first.inner_text(timeout=1500)
        except Exception:
            pass
        if err:
            print(f"  !  Workday says: {err.strip()[:150]}")
        if engine.CODE_RE.search(engine.page_text(page, 3000)):
            print("  enter the code / click the link from your email (Workday sent one)")
        ok = engine.wait_until(page, lambda: engine.password_boxes(page) == 0, ctx["opts"].wait, "sign in / create the account in the apply Chrome")
        return "ok" if ok else "stop"
    return "ok"


def before_page(page, ctx):
    """My Experience: open one Education entry when none is open, so school / degree / subject get filled."""
    s = step_name(page).lower()
    if s:
        print(f"  Workday step: {step_name(page)}")
    if "sign in" in s and not engine.password_boxes(page):
        b = page.locator(A.format("SignInWithEmailButton")).first      # 'Sign in with email' (only shows the form)
        if not b.count():
            b = page.get_by_role("button", name=re.compile(r"sign in with email", re.I)).first
        if b.count():
            b.click()
            page.wait_for_timeout(2500)
            print("  pressed 'Sign in with email' (shows the email / password boxes)")
    if "experience" not in s or ctx.get("_edu_done"):
        return
    ctx["_edu_done"] = True
    sec = page.locator("[aria-labelledby='Education-section'], [role=group][aria-labelledby*=ducation]").first
    try:
        has_school = page.locator("input[id*=education][id*=school i], input[name=schoolName], "
                                  "[data-automation-id*=school]").count() > 0
        if not has_school and sec.count():
            add = sec.locator("button:has-text('Add')").first
            if add.count():
                add.click()
                page.wait_for_timeout(1500)
                print("  opened an Education entry (Add)")
    except Exception as e:
        print(f"  !  could not open Education: {type(e).__name__}")
    print("  note: work experience entries are left for you (Workday wants one per job).")


def fill_hook(page, f, ctx):
    """Workday 'prompt' boxes (How did you hear / Field of study / phone code): type, Enter, tick the match."""
    if f.get("field") == "phoneNumber" and f["kind"] == "text" and not f["value"]:
        import re
        local = re.sub(r"^\+44[\s(]*0?\)?\s*", "0", str(ctx["me"].get("phone", "")).strip())   # +44 7492 ... -> 07492 ... (the +44 is already in Country Phone Code)
        if local.startswith("0"):
            box = engine.el(f)
            box.click()
            box.fill(local)
            box.press("Tab")
            print(f"  ok {f['label'][:60]} <- {local!r} (UK number with 0, Workday already has +44)")
            return True
    if f["kind"] != "combo" and "searchBox" not in f.get("auto", "") and "multiselectInput" not in f.get("auto", ""):
        return None
    if f["value"]:
        return None
    ans, src = engine.answer(ctx["c"], ctx["me"], ctx["key"], ctx["comp"], f["field"], f["label"], "choice")
    if ans is None:
        return None
    box = engine.el(f)
    box.click()
    box.fill(str(ans))
    box.press("Enter")
    page.wait_for_timeout(1800)
    opt, exact = engine.pick_from_open_list(page, f, ans)
    if not opt:
        print(f"  !  {f['label'][:50]}: no option like {ans!r}: left for you")
        page.keyboard.press("Escape")
        return False
    if not exact:
        print(f"  ?  chose {opt!r} for your answer {ans!r}: check it")
    print(f"  ok {f['label'][:60]} <- {opt!r} ({src})")
    page.wait_for_timeout(500)
    return True
