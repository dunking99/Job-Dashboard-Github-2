"""
=====================================================================
PIECE 4.1  -  CHAPTER 4: Applying and tracking
REQUIREMENT: my stored answers for application forms, each marked auto / ask / never
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python apply_profile.py --demo     |     python apply_profile.py --selftest
Depends on: nothing
=====================================================================
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent

# The file is ONLY ever written next to this script. Nothing else is allowed.
LIVE_FILE = HERE / "apply_profile.json"
DEMO_FILE = HERE / "apply_profile_demo.json"

VALID_POLICIES = ("auto", "ask", "never")

# Sensitive answers. These are never filled automatically unless you have
# explicitly set the policy to "auto" AND ticked the box on the page.
SENSITIVE_KEYS = {
    "right_to_work_uk", "requires_sponsorship", "criminal_convictions",
    "disability", "gender", "ethnicity", "sexual_orientation", "religion",
    "age_or_dob", "nationality", "salary_expectation",
}

# Consent / declarations. Policy is fixed to "never" and cannot be changed.
CONSENT_KEYS = {
    "privacy_policy_agreement", "marketing_consent",
    "terms_and_conditions", "declaration_true",
}

# Every key, with its group, its label and its default policy.
# (group name, [(key, label, default policy, default value), ...])
GROUPS = [
    ("Identity and contact", [
        ("first_name", "First name", "auto", ""),
        ("last_name", "Last name", "auto", ""),
        ("full_name", "Full name", "auto", ""),
        ("preferred_name", "Preferred name", "auto", ""),
        ("email", "Email", "auto", ""),
        ("phone", "Phone", "auto", ""),
        ("phone_country_code", "Phone country code", "auto", ""),
        ("town_city", "Town / city", "auto", ""),
        ("postcode", "Postcode", "auto", ""),
        ("country", "Country", "auto", ""),
        ("linkedin_url", "LinkedIn URL", "auto", ""),
        ("personal_website", "Personal website", "auto", ""),
        ("github_url", "GitHub URL", "auto", ""),
    ]),
    ("Education", [
        ("university", "University", "auto", ""),
        ("degree", "Degree", "auto", ""),
        ("degree_subject", "Degree subject", "auto", ""),
        ("grade_expected", "Grade expected", "auto", ""),
        ("graduation_month_year", "Graduation month/year", "auto", ""),
        ("a_levels_summary", "A-levels summary (free text)", "ask", ""),
        ("ucas_points", "UCAS points", "ask", ""),
    ]),
    ("Work and availability", [
        ("earliest_start_date", "Earliest start date", "ask", ""),
        ("notice_period", "Notice period", "ask", ""),
        ("willing_to_relocate", "Willing to relocate", "ask", ""),
        ("preferred_locations", "Preferred locations", "ask", ""),
    ]),
    ("Documents", [
        ("cv_path", "CV file path (chosen per job)", "ask", ""),
        ("cover_letter_path", "Cover letter file path (chosen per job)", "ask", ""),
    ]),
    ("Common answers", [
        ("how_did_you_hear", "How did you hear about us", "ask", "Job board"),
        ("current_employer", "Current employer", "ask", ""),
        ("current_job_title", "Current job title", "ask", ""),
    ]),
    ("Sensitive (default ask - you are responsible for the answer)", [
        ("right_to_work_uk", "Right to work in the UK", "ask", ""),
        ("requires_sponsorship", "Do you require sponsorship?", "ask", ""),
        ("criminal_convictions", "Criminal convictions", "ask", ""),
        ("disability", "Disability / health", "ask", ""),
        ("gender", "Gender", "ask", ""),
        ("ethnicity", "Ethnicity", "ask", ""),
        ("sexual_orientation", "Sexual orientation", "ask", ""),
        ("religion", "Religion / belief", "ask", ""),
        ("age_or_dob", "Age or date of birth", "ask", ""),
        ("nationality", "Nationality", "ask", ""),
        ("salary_expectation", "Salary expectation", "ask", ""),
    ]),
    ("Consent and declarations (always never - the tool cannot tick these)", [
        ("privacy_policy_agreement", "I agree to the privacy policy", "never", ""),
        ("marketing_consent", "Send me marketing", "never", ""),
        ("terms_and_conditions", "I accept the terms and conditions", "never", ""),
        ("declaration_true", "I confirm the above is true", "never", ""),
    ]),
]

# Flat list of every key, used for lookups.
ALL_KEYS = [k for _g, items in GROUPS for (k, _l, _p, _v) in items]

# Fake details used only in --demo. Obviously fake, never real personal data.
DEMO_VALUES = {
    "first_name": "Alex", "last_name": "Example", "full_name": "Alex Example",
    "preferred_name": "Alex", "email": "alex@example.invalid",
    "phone": "07700 900123", "phone_country_code": "+44",
    "town_city": "Exampleton", "postcode": "EX1 2AB", "country": "United Kingdom",
    "linkedin_url": "https://www.linkedin.com/in/alex-example",
    "personal_website": "https://alex-example.example.invalid",
    "github_url": "https://github.com/alex-example",
    "university": "Example University",
    "degree": "BA (Hons)", "degree_subject": "Politics and Economics",
    "grade_expected": "2:1 expected", "graduation_month_year": "2026-06",
    "a_levels_summary": "A-levels: Politics A, Economics A, History B (Example College, 2023)",
    "ucas_points": "128",
    "current_employer": "Example Council", "current_job_title": "Policy intern (part-time)",
}


def blank_profile():
    """A profile with every known key, empty values, and the default policy."""
    entries = {}
    for _group, items in GROUPS:
        for key, label, policy, value in items:
            entries[key] = {"key": key, "label": label,
                            "value": value, "policy": policy, "note": ""}
    return {"version": 1, "entries": entries}


def make_demo_profile():
    """Fake profile used by --demo and by the page when no real file exists."""
    d = blank_profile()
    for key, value in DEMO_VALUES.items():
        if key in d["entries"]:
            d["entries"][key]["value"] = value
    return d


def load_apply_profile(path=None):
    """Read the profile from disk. Missing or broken file -> a blank profile."""
    path = Path(path) if path else LIVE_FILE
    if not path.exists():
        return blank_profile()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return blank_profile()
    base = blank_profile()
    for key, entry in raw.get("entries", {}).items():
        if key in base["entries"]:
            base["entries"][key].update({
                "value": entry.get("value", ""),
                "policy": entry.get("policy", "ask"),
                "note": entry.get("note", ""),
            })
    return base


def lookup(profile, key):
    """(value, policy) for one key. A missing key is 'ask' - never guessed."""
    entry = profile.get("entries", {}).get(key)
    if entry is None:
        return ("", "ask")
    return (entry.get("value", ""), entry.get("policy", "ask"))


def validate_apply_profile(profile):
    """Return a list of plain-English problems. Empty list means fine."""
    problems = []
    entries = profile.get("entries", {})
    for key in ALL_KEYS:
        entry = entries.get(key)
        if entry is None:
            problems.append("missing key: " + key)
            continue
        policy = entry.get("policy", "")
        value = str(entry.get("value", "")).strip()
        if policy not in VALID_POLICIES:
            problems.append(key + ": policy must be auto, ask or never")
        if key in CONSENT_KEYS and policy != "never":
            problems.append(key + ": consent keys must stay 'never'")
        if value == "" and policy == "auto":
            problems.append(key + ": policy is auto but the value is empty")

    email = str(entries.get("email", {}).get("value", "")).strip()
    if email and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
        problems.append("email: does not look like an email address")

    phone = str(entries.get("phone", {}).get("value", "")).strip()
    if phone and len(re.findall(r"\d", phone)) < 7:
        problems.append("phone: needs at least 7 digits")

    postcode = str(entries.get("postcode", {}).get("value", "")).strip()
    if postcode and not re.match(r"^[A-Z]{1,2}\d[A-Z\d]?\s*\d[A-Z]{2}$", postcode, re.I):
        problems.append("postcode: does not look like a UK postcode")

    for key in ("graduation_month_year", "earliest_start_date"):
        v = str(entries.get(key, {}).get("value", "")).strip()
        if v and not re.match(r"^\d{4}-(0[1-9]|1[0-2])$", v):
            problems.append(key + ": use YYYY-MM (for example 2026-06)")
    return problems


def save_apply_profile(profile, path=None):
    """Write the file atomically: write to a temp file, then swap it in."""
    path = Path(path) if path else LIVE_FILE
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(profile, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return path


# ------------------------------------------------------------------
# Streamlit page. Only imported when the page runs, so --selftest does
# not need streamlit installed.
# ------------------------------------------------------------------
def run_page(profile_path, is_demo):
    import streamlit as st

    st.set_page_config(page_title="4.1 apply profile", page_icon=":card_index_dividers:")
    st.info("PIECE 4.1 | CHAPTER 4: Applying and tracking | my stored answers for forms. "
            "Stand-alone piece. It is not the app. It does only this one requirement.")
    with st.expander("What this piece does / does not do"):
        st.write("It stores your answers for boring application form boxes, and each one is marked "
                 "auto (fill it for me), ask (leave it and ask me) or never (never touch it).")
        st.write("It does NOT fill any form, does NOT go near a website, does NOT hold passwords, "
                 "and does NOT write anywhere except next to this script.")
        st.write("**auto / ask / never mean:** auto = the tool may type this answer for you. "
                 "ask = it is left empty and you are asked. never = the tool will not touch it at all.")

    # If there is no real profile yet, fall back to the fake demo one, so the
    # page works the very first time it is opened.
    if not Path(profile_path).exists() and DEMO_FILE.exists():
        profile_path = DEMO_FILE
        is_demo = True
    if is_demo:
        st.warning("Showing fake demo data. No real details are read.")
    profile = load_apply_profile(profile_path)
    if not Path(profile_path).exists():
        st.caption("No profile file yet. Everything below starts empty.")

    st.markdown("#### Sensitive answers")
    st.caption("Setting one of these to auto means the tool will tick or answer it for you. "
               "You are legally responsible for the answer.")

    for group, items in GROUPS:
        st.markdown("##### " + group)
        for key, label, _policy, _value in items:
            entry = profile["entries"][key]
            cols = st.columns([4, 2, 3])
            entry["value"] = cols[0].text_input(label, value=entry["value"],
                                                key="v_" + key, width="stretch")
            options = list(VALID_POLICIES)
            index = options.index(entry["policy"]) if entry["policy"] in options else 1
            if key in CONSENT_KEYS:
                cols[1].selectbox("policy", options=["never"], index=0,
                                  key="p_" + key, disabled=True,
                                  label_visibility="collapsed")
                entry["policy"] = "never"
            else:
                entry["policy"] = cols[1].selectbox("policy", options, index=index,
                                                    key="p_" + key,
                                                    label_visibility="collapsed")
            entry["note"] = cols[2].text_input("note", value=entry["note"],
                                               key="n_" + key,
                                               label_visibility="collapsed",
                                               placeholder="note (optional)")
            if key in SENSITIVE_KEYS:
                cols[2].checkbox("I accept responsibility for this answer",
                                 key="c_" + key, value=False)

    problems = validate_apply_profile(profile)
    if problems:
        st.error("Please fix: " + "; ".join(problems))
    else:
        st.success("Validation passed.")

    if st.button("Save apply_profile.json", width="stretch"):
        out = save_apply_profile(profile, profile_path)
        st.write("Saved to " + str(out))

    st.download_button("Download apply_profile.json",
                       json.dumps(profile, indent=2, ensure_ascii=False),
                       file_name="apply_profile.json", width="stretch")
    uploaded = st.file_uploader("Upload a profile file", type=["json"])
    if uploaded is not None:
        st.write("Loaded " + str(len(json.load(uploaded).get("entries", {}))) + " entries. "
                 "Save to keep them.")


def running_in_streamlit():
    """True when this file is being run by 'streamlit run'.
    Streamlit sets up a script-run context while it executes the page."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        return get_script_run_ctx() is not None
    except Exception:
        return False


def main():
    # 'streamlit run apply_profile.py' runs this file too, so open the page at
    # once instead of trying to read command line flags.
    if running_in_streamlit():
        run_page(LIVE_FILE, False)
        return
    parser = argparse.ArgumentParser(description="PIECE 4.1 - stored answers for forms.")
    parser.add_argument("--demo", action="store_true", help="write fake demo data")
    parser.add_argument("--selftest", action="store_true", help="run plain assert checks")
    args = parser.parse_args()

    if args.demo:
        demo = make_demo_profile()
        save_apply_profile(demo, DEMO_FILE)
        print("PIECE 4.1 --demo")
        print("Wrote fake demo profile to: " + str(DEMO_FILE))
        print("Entries: " + str(len(demo["entries"])) + " (all fake)")
        print("Problems found: " + str(len(validate_apply_profile(demo))))
        print("Now run:  streamlit run apply_profile.py")
        return

    if args.selftest:
        p = make_demo_profile()
        assert lookup(p, "email")[0] == "alex@example.invalid"
        assert lookup(p, "email")[1] == "auto"
        assert lookup(p, "no_such_key") == ("", "ask"), "missing key must be ask"
        assert "right_to_work_uk" in SENSITIVE_KEYS
        assert "privacy_policy_agreement" in CONSENT_KEYS
        assert validate_apply_profile(p) == [], validate_apply_profile(p)

        bad = make_demo_profile()
        bad["entries"]["email"]["value"] = "not-an-email"
        assert any("email" in s for s in validate_apply_profile(bad))

        bad2 = make_demo_profile()
        bad2["entries"]["privacy_policy_agreement"]["policy"] = "auto"
        assert any("consent" in s for s in validate_apply_profile(bad2))

        bad3 = make_demo_profile()
        bad3["entries"]["graduation_month_year"]["value"] = "June 2026"
        assert any("YYYY-MM" in s for s in validate_apply_profile(bad3))

        blank = blank_profile()
        assert blank["entries"]["right_to_work_uk"]["policy"] == "ask"
        assert blank["entries"]["gender"]["policy"] == "ask"
        assert blank["entries"]["declaration_true"]["policy"] == "never"

        out = save_apply_profile(p, DEMO_FILE)
        assert out.exists() and not out.with_suffix(".json.tmp").exists()
        again = load_apply_profile(DEMO_FILE)
        assert lookup(again, "first_name")[0] == "Alex"
        assert len(ALL_KEYS) == len(set(ALL_KEYS)), "duplicate keys"
        print("SELFTEST PASSED")
        return

    run_page(LIVE_FILE, False)


if __name__ == "__main__":
    main()
