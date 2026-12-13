"""
=====================================================================
PIECE 4.2  -  CHAPTER 4: Applying and tracking
REQUIREMENT: read an application form's HTML and list its fields
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python scan_form_html.py --demo     |     python scan_form_html.py --selftest
Depends on: nothing (needs: pip install beautifulsoup4)
=====================================================================
"""

import argparse
import json
import re
from pathlib import Path

from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
DEMO_DIR = HERE / "demo_forms"

# Words that suggest a field is a trap for bots rather than a real question.
HONEYPOT_NAMES = {"website_url2", "bot_field", "honeypot", "url2", "email2", "spam_check"}

# Text that suggests something on the page will stop an automated fill.
BLOCKER_MARKERS = ("g-recaptcha", "h-captcha", "cf-turnstile", "captcha",
                   "human verification", "verify you are human")

FILLABLE_TYPES = {"text", "email", "tel", "textarea", "select", "radio", "checkbox",
                  "file", "date", "number", "password", "otp"}


def _clean(text):
    """Collapse whitespace. Returns '' for missing text."""
    return re.sub(r"\s+", " ", text or "").strip()


def _is_honeypot(el):
    """A field hidden from real people. We never report these as fillable."""
    name_id = ((el.get("name") or "") + " " + (el.get("id") or "")).lower()
    if any(h in name_id for h in HONEYPOT_NAMES):
        return True
    if (el.get("aria-hidden") or "").lower() == "true":
        return True
    style = (el.get("style") or "").lower().replace(" ", "")
    if "display:none" in style or "visibility:hidden" in style:
        return True
    if "position:absolute" in style and ("-999" in style or "left:-" in style or "top:-" in style):
        return True
    return False


def _label_for(el):
    """Find the label, in the order the brief asks for."""
    soup = el._parent_soup if hasattr(el, "_parent_soup") else None  # not used, kept simple
    # 1. label with for="id"
    field_id = el.get("id")
    if field_id and el._soup:
        lab = el._soup.find("label", attrs={"for": field_id})
        if lab and _clean(lab.get_text()):
            return _clean(lab.get_text())
    # 2. a label wrapping the element
    parent_label = el.find_parent("label")
    if parent_label and _clean(parent_label.get_text()):
        return _clean(parent_label.get_text())
    # 3. aria-labelledby
    ids = (el.get("aria-labelledby") or "").split()
    if el._soup and ids:
        texts = []
        for i in ids:
            holder = el._soup.find(id=i)
            if holder:
                texts.append(_clean(holder.get_text()))
        if any(texts):
            return _clean(" ".join(t for t in texts if t))
    # 4. aria-label
    if el.get("aria-label"):
        return _clean(el.get("aria-label"))
    # 5. placeholder
    if el.get("placeholder"):
        return _clean(el.get("placeholder"))
    # 6. nearest preceding text element in the same container (max 120 chars)
    container = el.find_parent(["div", "li", "fieldset", "p", "td"]) or el.parent
    if container:
        for tag in container.find_all(["span", "div", "p", "strong", "legend", "h1", "h2", "h3", "h4"], limit=8):
            if tag is el or tag.find_parent("label") is not None:
                continue
            text = _clean(tag.get_text())
            if 0 < len(text) <= 120 and not tag.find(["input", "select", "textarea"]):
                return text
    return "_unknown_"


def _attach_soup(soup, el):
    """BeautifulSoup elements do not carry their soup; we hang it on for label lookup."""
    el._soup = soup
    return el


def _group_label(el):
    """For a radio/checkbox group: the question text from its fieldset/legend."""
    fs = el.find_parent("fieldset")
    if fs:
        legend = fs.find("legend")
        if legend and _clean(legend.get_text()):
            return _clean(legend.get_text())
    return _label_for(el)


def scan_form(html):
    """Pure parsing. No browser, no network. Returns one dict."""
    soup = BeautifulSoup(html, "html.parser")
    for el in soup.find_all(["input", "select", "textarea"]):
        _attach_soup(soup, el)

    fields = []
    honeypots = 0
    ignored = 0
    blockers = []
    grouped = {}

    for el in soup.find_all(["input", "select", "textarea"]):
        tag = el.name
        itype = (el.get("type") or "text").lower() if tag == "input" else tag

        if itype in ("submit", "button", "reset", "image"):
            ignored += 1
            continue
        if itype == "hidden":
            ignored += 1
            continue
        if _is_honeypot(el):
            honeypots += 1
            continue

        # password and one-time-code fields are never fillable
        if itype == "password":
            ftype = "password"
        elif re.search(r"one[-\s]?time|otp|verification code|security code",
                       (el.get("name") or "") + " " + (el.get("id") or "") + " " + (el.get("placeholder") or ""), re.I):
            ftype = "otp"
        elif itype in FILLABLE_TYPES or itype in ("text", "email", "tel", "number", "date", "file"):
            ftype = itype if itype in FILLABLE_TYPES else "text"
        else:
            ftype = "text"

        required = (el.has_attr("required")
                    or (el.get("aria-required") or "").lower() == "true")
        label = _label_for(el)
        if not required and re.search(r"\*\s*$|\(\s*required\s*\)", label, re.I):
            required = True

        name = el.get("name") or ""
        # radio and checkbox groups collapse into one descriptor per name
        if itype in ("radio", "checkbox") and name:
            key = (itype, name)
            if key not in grouped:
                grouped[key] = {
                    "id": el.get("id") or "", "name": name, "type": itype,
                    "label": label, "placeholder": "",
                    "aria_label": el.get("aria-label") or "",
                    "required": required, "options": [], "group_label": _group_label(el),
                    "section": "", "autocomplete": el.get("autocomplete") or "",
                    "position": len(fields),
                }
                fields.append(grouped[key])
            opt = el.get("value") or label
            if opt not in grouped[key]["options"]:
                grouped[key]["options"].append(opt)
            grouped[key]["required"] = grouped[key]["required"] or required
            continue

        options = []
        if tag == "select":
            for opt in el.find_all("option"):
                options.append(_clean(opt.get_text()) or (opt.get("value") or ""))

        fields.append({
            "id": el.get("id") or "", "name": name, "type": ftype,
            "label": label,
            "placeholder": el.get("placeholder") or "",
            "aria_label": el.get("aria-label") or "",
            "required": required,
            "options": options,
            "group_label": _group_label(el) if itype in ("radio", "checkbox") else "",
            "section": "",
            "autocomplete": el.get("autocomplete") or "",
            "position": len(fields),
        })

    # blockers: captcha, login, verification
    blob = html.lower()
    for marker in BLOCKER_MARKERS:
        if marker in blob:
            blockers.append("possible CAPTCHA / human check found: " + marker)
    if soup.find("input", attrs={"type": "password"}):
        blockers.append("a password field is on this page: log in yourself, this tool will not touch it")
    if re.search(r"sign in|log in|one[-\s]?time code|verify your (identity|email)", blob):
        blockers.append("text suggesting a login or verification step")

    hint = "unknown"
    if "greenhouse" in blob or (soup.find(id="application_form") is not None):
        hint = "greenhouse"
    if "lever-application" in blob or ("lever" in blob and "postings" in blob):
        hint = "lever"
    if "ashby" in blob:
        hint = "ashby"

    # keep field order stable and drop empty group labels on plain fields
    for f in fields:
        if f["type"] not in ("radio", "checkbox"):
            f["group_label"] = ""

    return {"fields": fields, "blockers": blockers,
            "honeypots": honeypots, "ignored": ignored,
            "platform_hint": hint}


def main():
    parser = argparse.ArgumentParser(description="PIECE 4.2 - list the fields of a form.")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.demo:
        DEMO_DIR.mkdir(exist_ok=True)
        for name, html in DEMO_FORMS.items():
            (DEMO_DIR / name).write_text(html, encoding="utf-8")
        print("PIECE 4.2 --demo")
        print("Wrote 4 fake local forms to: " + str(DEMO_DIR))
        for name, html in DEMO_FORMS.items():
            r = scan_form(html)
            print("  " + name + ": fields=" + str(len(r["fields"]))
                  + " honeypots=" + str(r["honeypots"])
                  + " ignored=" + str(r["ignored"])
                  + " blockers=" + str(len(r["blockers"]))
                  + " platform=" + r["platform_hint"])
            for f in r["fields"]:
                print("     - " + f["type"] + " | " + f["label"]
                      + (" | required" if f["required"] else "")
                      + (" | options=" + ",".join(f["options"]) if f["options"] else ""))
        return

    if args.selftest:
        r = scan_form(DEMO_FORMS["form_greenhouse.html"])
        labels = [f["label"] for f in r["fields"]]
        assert "First name" in labels, labels
        assert "Email address" in labels
        assert r["platform_hint"] == "greenhouse"
        assert all(f["label"] != "_unknown_" for f in r["fields"] if f["id"] in ("first_name", "last_name"))

        r2 = scan_form(DEMO_FORMS["form_lever.html"])
        assert r2["platform_hint"] == "lever"
        radios = [f for f in r2["fields"] if f["type"] == "radio"]
        assert len(radios) == 1, "one descriptor per radio group"
        assert radios[0]["options"] == ["Yes", "No"], radios[0]["options"]
        assert radios[0]["group_label"] != ""
        sel = [f for f in r2["fields"] if f["type"] == "select"][0]
        assert "2026" in sel["options"]
        assert [f for f in r2["fields"] if f["label"] == "Full name"][0]["required"] is True

        r3 = scan_form(DEMO_FORMS["form_ashby.html"])
        assert r3["platform_hint"] == "ashby"
        pw = [f for f in r3["fields"] if f["type"] == "password"]
        assert pw and pw[0]["label"] == "Choose a password"
        otp = [f for f in r3["fields"] if f["type"] == "otp"]
        assert otp, "one-time code must be marked otp"

        r4 = scan_form(DEMO_FORMS["form_messy.html"])
        assert r4["honeypots"] >= 1, "honeypot must be counted, not offered as fillable"
        names = [f["name"] for f in r4["fields"]]
        assert "website_url2" not in names
        assert any("CAPTCHA" in b or "captcha" in b for b in r4["blockers"]), r4["blockers"]
        assert r4["ignored"] >= 2, "hidden and button inputs are ignored"
        assert "_unknown_" in [f["label"] for f in r4["fields"]], "unknown label is _unknown_"

        placeholder_label = [f for f in r4["fields"] if f["name"] == "town"][0]["label"]
        assert placeholder_label == "Town or city", placeholder_label
        print("SELFTEST PASSED")
        return

    parser.print_help()


# Four fake local forms. No live websites are used anywhere.
DEMO_FORMS = {
    "form_greenhouse.html": """
    <html><body>
    <form id="application_form" action="https://boards.greenhouse.io/example/jobs/1">
      <label for="first_name">First name *</label>
      <input id="first_name" name="first_name" type="text" required>
      <label for="last_name">Last name</label>
      <input id="last_name" name="last_name" type="text">
      <label for="email">Email address</label>
      <input id="email" name="email" type="email" autocomplete="email">
      <label for="phone">Mobile number</label>
      <input id="phone" name="phone" type="tel">
      <label for="uni">University</label>
      <input id="uni" name="university" type="text">
      <input type="hidden" name="source" value="board">
    </form></body></html>
    """,
    "form_lever.html": """
    <html><body>
    <form class="lever-application" action="https://jobs.lever.co/example/postings/1">
      <label for="fullname">Full name</label>
      <input id="fullname" name="name" type="text" aria-required="true">
      <label for="email2">Email</label>
      <input id="email2" name="email" type="email">
      <fieldset>
        <legend>Do you have the right to work in the UK?</legend>
        <label><input type="radio" name="rtw" value="Yes"> Yes</label>
        <label><input type="radio" name="rtw" value="No"> No</label>
      </fieldset>
      <label for="start">When could you start?</label>
      <select id="start" name="start">
        <option value="2026-09">September 2026</option>
        <option value="2027-01">January 2027</option>
      </select>
    </form></body></html>
    """,
    "form_ashby.html": """
    <html><body>
    <form data-ashby-form="1" action="https://jobs.ashbyhq.com/example/1">
      <label for="fname">First name</label>
      <input id="fname" name="firstName" type="text">
      <label for="pw">Choose a password</label>
      <input id="pw" name="password" type="password">
      <label for="code">Enter the one-time code we emailed you</label>
      <input id="code" name="otp" type="text">
      <label for="linked">LinkedIn profile</label>
      <input id="linked" name="linkedin" type="text">
    </form></body></html>
    """,
    "form_messy.html": """
    <html><body>
    <form action="/apply">
      <input name="website_url2" type="text" style="position:absolute;left:-9999px">
      <input name="bot_field" type="text" style="display:none">
      <input name="csrf" type="hidden" value="abc">
      <button type="submit">Apply</button>
      <input name="ref" type="hidden" value="x">
      <span>Your contact details</span>
      <input name="contact_email" type="email" placeholder="Email">
      <input name="town" type="text" placeholder="Town or city">
      <input name="mystery" type="text">
      <div class="g-recaptcha" data-sitekey="none"></div>
      <label for="note">Why do you want this role? (max 500 words) *</label>
      <textarea id="note" name="why" required></textarea>
    </form></body></html>
    """,
}


if __name__ == "__main__":
    main()
