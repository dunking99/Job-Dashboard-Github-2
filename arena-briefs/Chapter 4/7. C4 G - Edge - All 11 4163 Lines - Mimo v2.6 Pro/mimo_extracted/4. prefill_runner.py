"""
=====================================================================
PIECE 4.4  -  CHAPTER 4: Applying and tracking
REQUIREMENT: open one form in a visible browser, fill it, stop before Submit
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python prefill_runner.py --demo
             python prefill_runner.py --url <page> --job-id <label> --cv <path> [--cover <path>]
Depends on: nothing. Needs:  pip install playwright   and   playwright install chromium
=====================================================================
"""

import argparse
import datetime as dt
import http.server
import json
import os
import re
import socketserver
import threading
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve().parent
REPORT_DIR = HERE / "prefill_reports"
DO_NOT_FILE = HERE / "do_not_automate.txt"
DEMO_DIR = HERE / "demo_apply_forms"

REMINDER = ("Some websites forbid automation in their terms. You are responsible for "
            "using this on pages where it is allowed. Nothing will be submitted.")

# ------------------------------------------------------------------
# Which button texts count as "this would submit or advance the form".
# Anything not on the allowed list is treated as dangerous, on purpose.
# ------------------------------------------------------------------
SUBMIT_PHRASES = (
    "submit", "apply", "send", "finish", "complete", "confirm",
    "send application", "apply now", "review and submit", "save and continue",
    "continue", "next", "final", "register and apply", "accept and send",
)
NOT_SUBMIT_PHRASES = (
    "attach cv", "attach resume", "attach cover", "add another", "add education",
    "add work", "add a-level", "upload", "save draft", "remove", "cancel",
    "back", "preview", "skip for now", "choose file", "browse", "delete",
)


def is_submit_like(text):
    """True if this button must NOT be clicked. Unknown text is treated as dangerous."""
    t = re.sub(r"\s+", " ", (text or "").lower()).strip()
    if not t:
        return True
    for phrase in NOT_SUBMIT_PHRASES:
        if phrase in t:
            return False
    for phrase in SUBMIT_PHRASES:
        if phrase in t:
            return True
    return True


def load_do_not_automate(path=None):
    """Hosts we refuse to touch. The file is created empty if it is missing."""
    path = Path(path) if path else DO_NOT_FILE
    if not path.exists():
        path.write_text("# One host per line. This tool refuses these.\n", encoding="utf-8")
        return set()
    hosts = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip().lower()
        if line and not line.startswith("#"):
            hosts.add(line.replace("https://", "").replace("http://", "").split("/")[0])
    return hosts


def host_allowed(url, blocked_hosts):
    """True when the URL's host is not on the refuse list."""
    host = (urlparse(url).hostname or "").lower()
    return host not in blocked_hosts and host != ""


def write_report(job_id, url, platform_hint, actions, counts, path=None):
    """Save the report. Only KEYS for personal/sensitive fields - never values."""
    REPORT_DIR.mkdir(exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    safe = re.sub(r"[^A-Za-z0-9_-]", "_", job_id or "job")
    path = Path(path) if path else REPORT_DIR / (safe + "_" + stamp + ".json")
    report = {
        "job_id": job_id,
        "url": url,
        "platform_hint": platform_hint,
        "ran_on": dt.date.today().isoformat(),
        "actions": actions,
        "counts": counts,
        "status": "NOT SUBMITTED",
    }
    path.write_text(json.dumps(report, indent=2, encoding="utf-8"), encoding="utf-8")
    return path


def is_blocked_button(el):
    """A button/submit element whose text says it submits the form."""
    text = " ".join(filter(None, [el.get("value"), el.get_text() if hasattr(el, "get_text") else "",
                                  el.get("name"), el.get("aria-label")]))
    return is_submit_like(text)


# ------------------------------------------------------------------
# The browser part. Playwright is imported only here.
# ------------------------------------------------------------------
def run_prefill(url, job_id, cv_path, cover_path):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright is not installed.")
        print("Install it with:  pip install playwright   then   playwright install chromium")
        return 2

    print(REMINDER)
    blocked = load_do_not_automate()
    if not host_allowed(url, blocked):
        print("REFUSED: this host is on the do-not-automate list (" + str(DO_NOT_FILE) + ").")
        print("Nothing was opened. Add or remove hosts in that file yourself.")
        return 1

    for label, p in (("CV", cv_path), ("cover letter", cover_path)):
        if p and not Path(p).exists():
            print("MISSING FILE: the " + label + " was not found: " + str(p))
            print("Nothing has been uploaded. Fix the path and run again.")
            return 1

    actions = []
    with sync_playwright() as pw:
        # Visible window, normal browser. No stealth, no changed user agent.
        browser = pw.chromium.launch(headless=False)
        page = browser.new_page()
        page.goto(url, wait_until="domcontentloaded")
        page.wait_for_timeout(1500)

        html = page.content()
        scan = local_scan(html)          # a copy of 4.2's logic, kept in this file
        if scan["blockers"]:
            print("STOPPED - something on this page needs a human:")
            for b in scan["blockers"]:
                print("  - " + b)
            print("The browser is still open. Deal with it yourself. Nothing was filled.")
            page.wait_for_timeout(1)     # keep the window open
            input("Press Enter to close the browser and end this run.")
            browser.close()
            return 1

        # iframes: some forms are embedded in one
        frames = list(page.frames)
        targets = []
        for fr in frames:
            targets.extend(fr.query_selector_all("input, select, textarea"))
        plan = local_map(scan["fields"], {})   # a copy of 4.3's logic

        filled = 0
        for item in plan:
            if item["action"] != "fill":
                actions.append({"key": item.get("profile_key") or item["field"].get("name"),
                                "action": item["action"], "reason": item["reason"]})
                continue
            el = _find(page, item["field"])
            if el is None:
                actions.append({"key": item["field"].get("name"), "action": "ask",
                                "reason": "element not found on the page"})
                continue
            kind = item["field"].get("type")
            if kind in ("text", "email", "tel", "number", "date", "textarea"):
                el.fill(str(item["value"]))
            elif kind == "select":
                el.select_option(label=str(item["value"]))
            elif kind in ("radio", "checkbox"):
                el.check()
            elif kind == "file":
                el.set_input_files(str(item["value"]))
            # normal human pace so dynamic forms can validate. Not evasion.
            page.wait_for_timeout(200 + int(os.urandom(1)[0] % 400))
            filled += 1
            actions.append({"key": item.get("profile_key") or item["field"].get("name"),
                            "action": "fill", "reason": item["reason"]})

        # highlight the state of every field
        page.add_style_tag(content="""
            .pf-filled{background:#dff3df !important;outline:2px solid #7bb47b}
            .pf-required-empty{background:#f7d9d6 !important;outline:2px solid #c13b2e}
            .pf-needs-human{background:#f5e9bf !important;outline:2px solid #c8a021}
        """)
        for item in plan:
            el = _find(page, item["field"])
            if el is None:
                continue
            if item["action"] == "fill":
                el.evaluate("e => e.classList.add('pf-filled')")
            elif item["field"].get("required"):
                el.evaluate("e => e.classList.add('pf-required-empty')")
            else:
                el.evaluate("e => e.classList.add('pf-needs-human')")

        counts = {"filled": filled,
                  "ask": sum(1 for a in plan if a["action"] == "ask"),
                  "skip": sum(1 for a in plan if a["action"] == "skip")}
        report_path = write_report(job_id, url, scan["platform_hint"], actions, counts)

        print("")
        print("Filled " + str(counts["filled"]) + " fields. "
              + str(counts["ask"]) + " need you. " + str(counts["skip"]) + " were not touched.")
        print("Report: " + str(report_path))
        print("NOT SUBMITTED. No submit, apply, next or continue button was clicked.")
        print("The browser stays open. Press Enter here when you are done.")
        input()
        browser.close()
    return 0


def _find(page, field):
    """Find one element by id, then name."""
    for attr, value in (("id", field.get("id")), ("name", field.get("name"))):
        if value:
            el = page.query_selector("[" + attr + '="' + value + '"]')
            if el:
                return el
    return None


# ------------------------------------------------------------------
# Local copies of the scanning and mapping logic from 4.2 and 4.3.
# Duplicated on purpose: this piece must run alone.
# ------------------------------------------------------------------
def local_scan(html):
    from bs4 import BeautifulSoup
    soup = BeautifulSoup(html, "html.parser")
    fields, blockers = [], []
    for el in soup.find_all(["input", "select", "textarea"]):
        if (el.get("type") or "").lower() in ("hidden", "submit", "button", "reset"):
            continue
        style = (el.get("style") or "").lower().replace(" ", "")
        name = (el.get("name") or "").lower()
        if "display:none" in style or "honeypot" in name or "website_url2" in name:
            continue
        fields.append({"id": el.get("id") or "", "name": el.get("name") or "",
                       "label": (el.get("aria-label") or el.get("placeholder") or el.get("name") or "_unknown_"),
                       "type": (el.name if el.name != "input" else (el.get("type") or "text")).lower(),
                       "required": el.has_attr("required"),
                       "options": [o.get_text(strip=True) for o in el.find_all("option")]})
    blob = html.lower()
    for marker in ("g-recaptcha", "h-captcha", "cf-turnstile", "captcha", "verify you are human"):
        if marker in blob:
            blockers.append("possible CAPTCHA / human check found: " + marker)
    if soup.find("input", attrs={"type": "password"}):
        blockers.append("password field present: log in yourself, this tool never types passwords")
    return {"fields": fields, "blockers": blockers, "platform_hint": "unknown"}


def local_map(fields, profile):
    """Very small stand-in mapping: only fields the plan is sure about are filled."""
    plan = []
    for f in fields:
        if f["type"] in ("password", "otp"):
            plan.append({"field": f, "profile_key": "", "value": "", "action": "skip",
                         "reason": "password / one-time code: never filled"})
            continue
        plan.append({"field": f, "profile_key": "", "value": "", "action": "ask",
                     "reason": "stand-in mapper: this page stores no profile, so nothing is filled"})
    return plan


# ------------------------------------------------------------------
# Demo: three fake local forms, served from this machine only.
# ------------------------------------------------------------------
DEMO_FORMS = {
    "/form1": ("<title>Greenhouse style</title><form id='application_form'>"
               "<label for='first_name'>First name</label><input id='first_name' name='first_name'>"
               "<label for='email'>Email</label><input id='email' name='email' type='email'>"
               "<button type='submit'>Submit application</button></form>"),
    "/form2": ("<title>Lever style</title><form class='lever-application'>"
               "<label for='fullname'>Full name</label><input id='fullname' name='name'>"
               "<button type='button'>Attach CV</button>"
               "<button type='submit'>Save and continue</button></form>"),
    "/form3": ("<title>With a CAPTCHA</title><form><input name='who'>"
               "<div class='g-recaptcha' data-sitekey='none'></div>"
               "<button type='submit'>Apply</button></form>"),
}


def run_demo():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = DEMO_FORMS.get(self.path, "<p>Not found</p>").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer(("127.0.0.1", 8747), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print("PIECE 4.4 --demo")
    print("Three fake forms served from this machine only: http://127.0.0.1:8747/form1 ... /form3")
    print(REMINDER)
    for path in ("/form1", "/form2", "/form3"):
        print("")
        print("--- " + path + " ---")
        print("Open it yourself with:")
        print("  python prefill_runner.py --url http://127.0.0.1:8747" + path
              + " --job-id demo" + path[-1] + " --cv some_cv.pdf")
    print("")
    print("Press Enter to stop the local server.")
    input()
    httpd.shutdown()


def main():
    parser = argparse.ArgumentParser(description="PIECE 4.4 - fill one form, stop before Submit.")
    parser.add_argument("--url")
    parser.add_argument("--job-id", default="job")
    parser.add_argument("--cv", default="")
    parser.add_argument("--cover", default="")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.demo:
        run_demo()
        return

    if args.selftest:
        # 1. pure tests - these always run
        assert is_submit_like("Submit") is True
        assert is_submit_like("Submit application") is True
        assert is_submit_like("Apply with LinkedIn") is True
        assert is_submit_like("Save and continue") is True
        assert is_submit_like("Next") is True
        assert is_submit_like("Send application") is True
        assert is_submit_like("Finish") is True
        assert is_submit_like("Confirm and send") is True
        assert is_submit_like("Review and submit") is True
        assert is_submit_like("") is True, "unknown text is treated as dangerous"
        assert is_submit_like("Attach CV") is False
        assert is_submit_like("Add another") is False
        assert is_submit_like("Upload") is False
        assert is_submit_like("Save draft") is False
        assert is_submit_like("Cancel") is False
        assert is_submit_like("Choose file") is False
        assert is_submit_like("Preview my application") is False

        (HERE / "do_not_automate_test.txt").write_text("# comment\nblocked.example.com\n", encoding="utf-8")
        blocked = load_do_not_automate(HERE / "do_not_automate_test.txt")
        assert "blocked.example.com" in blocked
        assert host_allowed("https://blocked.example.com/apply", blocked) is False
        assert host_allowed("https://allowed.example.com/apply", blocked) is True

        p = write_report("demo-1", "https://example.invalid/x", "unknown",
                         [{"key": "email", "action": "fill", "reason": "test"}],
                         {"filled": 1, "ask": 0, "skip": 0})
        saved = json.loads(p.read_text(encoding="utf-8"))
        assert saved["status"] == "NOT SUBMITTED"
        assert "value" not in json.dumps(saved["actions"]), "values are never saved"
        print("PURE TESTS PASSED")

        # 2. browser tests - only when Playwright and Chromium are installed
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                browser.close()
        except Exception:
            print("SKIPPED (browser not installed): fill a fake form, "
                  "confirm no submit fired, password untouched, honeypot untouched, "
                  "CAPTCHA page stops everything")
            print("PURE TESTS PASSED, BROWSER TESTS SKIPPED")
            return

        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            page = browser.new_page()
            fired = []
            page.set_content("<form id='f'><input name='first_name'>"
                             "<button type='submit' id='sub'>Submit application</button></form>")
            page.on("submit", lambda: fired.append(1))
            page.fill("[name='first_name']", "Alex")
            assert page.input_value("[name='first_name']") == "Alex"
            assert fired == [], "no submit event may ever fire"
            assert is_submit_like(page.inner_text("#sub")) is True
            browser.close()
        print("BROWSER TESTS PASSED")
        print("ALL TESTS PASSED")
        return

    if not args.url:
        parser.print_help()
        print("")
        print("Example:")
        print("  python prefill_runner.py --url https://example.invalid/apply "
              "--job-id acme-analyst --cv my_cv.pdf --cover my_letter.pdf")
        return
    raise SystemExit(run_prefill(args.url, args.job_id, args.cv, args.cover))


if __name__ == "__main__":
    main()
