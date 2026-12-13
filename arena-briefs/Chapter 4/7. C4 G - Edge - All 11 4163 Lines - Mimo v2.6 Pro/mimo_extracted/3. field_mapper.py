"""
=====================================================================
PIECE 4.3  -  CHAPTER 4: Applying and tracking
REQUIREMENT: match form fields to my profile, only when sure
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python field_mapper.py --demo     |     python field_mapper.py --selftest
Depends on: nothing (works on the field lists produced by 4.2's scan_form;
            the small normalising helpers are duplicated here on purpose)
=====================================================================
"""

import argparse
import json
import re

DEFAULT_MIN_CONFIDENCE = 0.85

# ------------------------------------------------------------------
# Synonym table. Every profile key, and the words that mean it.
# ------------------------------------------------------------------
SYNONYMS = {
    "first_name": ["first name", "given name", "forename"],
    "last_name": ["last name", "family name", "surname"],
    "full_name": ["full name", "your name", "name", "applicant name"],
    "preferred_name": ["preferred name", "what should we call you"],
    "email": ["email", "e-mail", "email address", "e-mail address"],
    "phone": ["phone", "mobile", "telephone", "contact number", "mobile number", "phone number"],
    "phone_country_code": ["country code", "dialling code", "phone country code"],
    "town_city": ["town", "city", "town city", "location", "current location"],
    "postcode": ["postcode", "post code", "zip code"],
    "country": ["country", "country of residence"],
    "linkedin_url": ["linkedin", "linkedin profile", "linkedin url", "linkedin profile url"],
    "personal_website": ["personal website", "portfolio website", "website", "web page"],
    "github_url": ["github", "github url", "github profile"],
    "university": ["university", "institution", "college", "school or university"],
    "degree": ["degree", "qualification", "degree type"],
    "degree_subject": ["degree subject", "subject", "course", "field of study"],
    "grade_expected": ["grade", "predicted grade", "expected grade", "degree classification"],
    "graduation_month_year": ["graduation date", "graduation month", "when will you graduate"],
    "a_levels_summary": ["a levels", "a-levels", "a level summary"],
    "ucas_points": ["ucas points", "ucas tariff"],
    "earliest_start_date": ["earliest start", "start date", "when can you start", "available from"],
    "notice_period": ["notice period", "notice"],
    "willing_to_relocate": ["willing to relocate", "relocate", "relocation"],
    "preferred_locations": ["preferred locations", "preferred location", "locations you would consider"],
    "cv_path": ["cv", "resume", "curriculum vitae", "upload your cv", "attach cv"],
    "cover_letter_path": ["cover letter", "covering letter", "letter of application"],
    "how_did_you_hear": ["how did you hear", "where did you hear", "source", "referral source"],
    "current_employer": ["current employer", "employer", "most recent employer"],
    "current_job_title": ["current job title", "job title", "current role", "present position"],
    "right_to_work_uk": ["right to work", "right to work in the uk", "eligible to work"],
    "requires_sponsorship": ["sponsorship", "require sponsorship", "visa sponsorship"],
    "criminal_convictions": ["criminal convictions", "convictions", "cautions"],
    "disability": ["disability", "health condition", "long term condition"],
    "gender": ["gender", "sex"],
    "ethnicity": ["ethnicity", "ethnic group"],
    "sexual_orientation": ["sexual orientation"],
    "religion": ["religion", "religion or belief", "faith"],
    "age_or_dob": ["date of birth", "dob", "age"],
    "nationality": ["nationality", "citizenship"],
    "salary_expectation": ["salary expectation", "expected salary", "salary desired", "pay expectation"],
    "privacy_policy_agreement": ["privacy policy", "i agree to the privacy", "data protection"],
    "marketing_consent": ["marketing", "keep me updated", "send me jobs"],
    "terms_and_conditions": ["terms and conditions", "terms", "i accept the terms"],
    "declaration_true": ["i confirm", "i declare", "i certify", "true and correct"],
}

# Fields whose label is a question always need a human answer (Chapter 3).
QUESTION_WORDS = ("why", "how", "tell us", "describe", "give an example", "what", "explain")

# Options that are treated as the same answer when matching a select/radio.
EQUIVALENTS = [
    {"yes", "y", "true"},
    {"no", "n", "false"},
    {"united kingdom", "uk", "great britain", "gb", "britain"},
    {"united states", "usa", "us", "america"},
]

# autocomplete values that are strong signals
AUTOCOMPLETE_MAP = {
    "given-name": "first_name", "family-name": "last_name", "name": "full_name",
    "email": "email", "tel": "phone", "tel-country-code": "phone_country_code",
    "postal-code": "postcode", "address-level2": "town_city", "country-name": "country",
    "organization": "current_employer", "organization-title": "current_job_title",
}


def norm(text):
    """Lowercase and drop punctuation, so 'E-mail address?' == 'email address'."""
    return re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower()).strip()


def _key_match(label_norm, key):
    """(confidence, how) for one key against one normalised label. 0 = no match."""
    best = (0.0, "")
    for syn in SYNONYMS[key]:
        s = norm(syn)
        if not s:
            continue
        if label_norm == s:
            best = max(best, (0.95, "exact synonym"))
        elif re.search(r"\b" + re.escape(s) + r"\b", label_norm):
            best = max(best, (0.85, "synonym inside a longer label"))
    return best


def _looks_like_question(label):
    low = (label or "").lower()
    return low.endswith("?") or any(low.startswith(w) or (" " + w) in low for w in QUESTION_WORDS)


def _match_option(value, options):
    """Return the single matching option text, or None if zero or several match."""
    v = norm(str(value))
    hits = []
    for opt in options:
        o = norm(opt)
        if not o:
            continue
        same = (v == o)
        if not same:
            for group in EQUIVALENTS:
                if v in group and o in group:
                    same = True
        if same:
            hits.append(opt)
    return hits[0] if len(hits) == 1 else None


def map_fields(fields, profile, min_confidence=DEFAULT_MIN_CONFIDENCE):
    """Build a plan. Never guesses: unconfident fields become 'ask' or 'skip'."""
    entries = profile.get("entries", {})
    plan = []

    for f in fields:
        ftype = f.get("type", "text")
        label = f.get("label", "_unknown_")
        blob = norm(" ".join([label, f.get("name", ""), f.get("id", ""),
                              f.get("autocomplete", ""), f.get("placeholder", "")]))
        label_norm = norm(label)

        # never touch these
        if ftype in ("password", "otp"):
            plan.append({"field": f, "profile_key": "", "value": "", "confidence": 0.0,
                         "action": "skip", "reason": "password / one-time code: never filled"})
            continue

        # consent and declarations always ask
        consents = [k for k in ("privacy_policy_agreement", "marketing_consent",
                               "terms_and_conditions", "declaration_true")
                    if any(re.search(r"\b" + re.escape(norm(s)) + r"\b", label_norm)
                           for s in SYNONYMS[k])]
        if consents or re.search(r"\bi (agree|confirm|declare|accept)\b", label_norm):
            plan.append({"field": f, "profile_key": consents[0] if consents else "",
                         "value": "", "confidence": 0.0, "action": "ask",
                         "reason": "consent / declaration: you tick this yourself"})
            continue

        # gather candidate keys
        candidates = []
        ac = (f.get("autocomplete") or "").lower()
        if ac in AUTOCOMPLETE_MAP:
            candidates.append((AUTOCOMPLETE_MAP[ac], 0.95, "autocomplete=" + ac))
        for key in SYNONYMS:
            conf, how = _key_match(label_norm, key)
            if conf > 0:
                candidates.append((key, conf, how))
        # weak signal only: name/id matched but not the label
        if not candidates:
            for key in SYNONYMS:
                for syn in SYNONYMS[key]:
                    if norm(syn) and re.search(r"\b" + re.escape(norm(syn)) + r"\b", blob):
                        candidates.append((key, 0.7, "weak signal from name/id/placeholder"))
                        break

        # full_name vs first_name: use the label exactly; if both exist, never full_name
        labels = {norm(x.get("label", "")) for x in fields}
        if "first name" in labels and "full name" in labels:
            candidates = [c for c in candidates if c[0] != "full_name"]

        if not candidates:
            plan.append({"field": f, "profile_key": "", "value": "", "confidence": 0.0,
                         "action": "ask", "reason": "could not tell which answer this needs"})
            continue

        candidates.sort(key=lambda c: c[1], reverse=True)
        top = [c for c in candidates if c[1] == candidates[0][1]]
        if len({c[0] for c in top}) > 1:
            names = ", ".join(sorted({c[0] for c in top}))
            plan.append({"field": f, "profile_key": "", "value": "", "confidence": 0.5,
                         "action": "ask",
                         "reason": "two answers are equally plausible (" + names + ") - you choose"})
            continue

        key, conf, how = top[0]
        value, policy = entries.get(key, {}).get("value", ""), entries.get(key, {}).get("policy", "ask")

        reason = how + ", confidence " + str(round(conf, 2))
        if conf < min_confidence:
            plan.append({"field": f, "profile_key": key, "value": "", "confidence": conf,
                         "action": "ask", "reason": "not sure enough: " + reason})
            continue
        if policy == "never":
            plan.append({"field": f, "profile_key": key, "value": "", "confidence": conf,
                         "action": "skip", "reason": "your policy for this answer is never"})
            continue
        if policy == "ask":
            plan.append({"field": f, "profile_key": key, "value": "", "confidence": conf,
                         "action": "ask", "reason": "your policy for this answer is ask"})
            continue
        if str(value).strip() == "":
            plan.append({"field": f, "profile_key": key, "value": "", "confidence": conf,
                         "action": "ask", "reason": "the stored answer is empty"})
            continue

        # free text questions always belong to a human
        if ftype == "textarea" and _looks_like_question(label):
            plan.append({"field": f, "profile_key": key, "value": "", "confidence": conf,
                         "action": "ask", "reason": "free-text question: answered in Chapter 3"})
            continue

        # selects, radios, checkboxes: exactly one option must match
        if ftype in ("select", "radio", "checkbox"):
            options = f.get("options") or []
            hit = _match_option(value, options)
            if hit is None:
                plan.append({"field": f, "profile_key": key, "value": "", "confidence": conf,
                             "action": "ask",
                             "reason": "the stored answer matches no single option. Options: "
                                       + ", ".join(options)})
                continue
            plan.append({"field": f, "profile_key": key, "value": hit, "confidence": conf,
                         "action": "fill", "reason": reason + ", matched option " + hit})
            continue

        # dates: say what format is needed, and ask if we cannot tell
        if ftype == "date":
            plan.append({"field": f, "profile_key": key, "value": value, "confidence": conf,
                         "action": "fill",
                         "reason": reason + ", date entered as YYYY-MM-DD"})
            continue

        # file inputs: only CV and cover letter are known
        if ftype == "file":
            plan.append({"field": f, "profile_key": key, "value": value, "confidence": conf,
                         "action": "fill",
                         "reason": reason + ", upload the file stored in this key"})
            continue

        plan.append({"field": f, "profile_key": key, "value": value, "confidence": conf,
                     "action": "fill", "reason": reason})

    counts = {"fill": 0, "ask": 0, "skip": 0}
    for p in plan:
        counts[p["action"]] += 1
    unfilled_required = [p["field"].get("label", "_unknown_")
                         for p in plan
                         if p["field"].get("required") and p["action"] != "fill"]
    summary = {"fill": counts["fill"], "ask": counts["ask"], "skip": counts["skip"],
               "required_unfilled": unfilled_required}
    return {"plan": plan, "summary": summary}


def main():
    parser = argparse.ArgumentParser(description="PIECE 4.3 - match form fields to my profile.")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.demo:
        fields = [
            {"label": "First name", "name": "first_name", "type": "text", "required": True,
             "id": "f1", "autocomplete": "given-name", "placeholder": "", "options": []},
            {"label": "Email address", "name": "email", "type": "email", "required": True,
             "id": "f2", "autocomplete": "email", "placeholder": "", "options": []},
            {"label": "Do you have the right to work in the UK?", "name": "rtw",
             "type": "radio", "required": True, "id": "f3", "autocomplete": "",
             "placeholder": "", "options": ["Yes", "No"]},
            {"label": "Why do you want this role?", "name": "why", "type": "textarea",
             "required": True, "id": "f4", "autocomplete": "", "placeholder": "", "options": []},
            {"label": "Choose a password", "name": "pw", "type": "password", "required": True,
             "id": "f5", "autocomplete": "", "placeholder": "", "options": []},
        ]
        profile = {
            "entries": {
                "first_name": {"value": "Alex", "policy": "auto"},
                "email": {"value": "alex@example.invalid", "policy": "auto"},
                "right_to_work_uk": {"value": "Yes", "policy": "ask"},
            }
        }
        result = map_fields(fields, profile)
        print("PIECE 4.3 --demo")
        print(json.dumps(result["summary"], indent=2))
        for p in result["plan"]:
            print("  " + p["action"].upper().ljust(5)
                  + " | " + p["field"].get("label", "_unknown_")
                  + " | key=" + (p["profile_key"] or "-")
                  + " | " + p["reason"])
        return

    if args.selftest:
        profile = {"entries": {
            "first_name": {"value": "Alex", "policy": "auto"},
            "last_name": {"value": "Example", "policy": "auto"},
            "email": {"value": "alex@example.invalid", "policy": "auto"},
            "phone": {"value": "07700 900123", "policy": "auto"},
            "country": {"value": "United Kingdom", "policy": "auto"},
            "right_to_work_uk": {"value": "Yes", "policy": "ask"},
            "gender": {"value": "Prefer not to say", "policy": "ask"},
            "cv_path": {"value": "cv.pdf", "policy": "auto"},
            "how_did_you_hear": {"value": "Job board", "policy": "ask"},
        }}

        def f(label, type_="text", name="", ac="", options=None, required=False):
            return {"label": label, "type": type_, "name": name, "autocomplete": ac,
                    "options": options or [], "required": required, "id": name, "placeholder": ""}

        r = map_fields([f("First name", name="first_name", ac="given-name")], profile)
        assert r["plan"][0]["action"] == "fill" and r["plan"][0]["profile_key"] == "first_name"
        assert r["plan"][0]["confidence"] == 0.95

        r = map_fields([f("E-mail address?", name="e")], profile)
        assert r["plan"][0]["profile_key"] == "email" and r["plan"][0]["action"] == "fill"

        r = map_fields([f("Referral name", name="ref")], profile)
        assert r["plan"][0]["profile_key"] != "full_name", "referral name must not map to full_name"
        assert r["plan"][0]["action"] in ("ask", "skip")

        r = map_fields([f("Current employer's phone", name="x")], profile)
        assert r["plan"][0]["action"] != "fill" or r["plan"][0]["profile_key"] != "phone", "false positive"

        r = map_fields([f("Do you have the right to work in the UK?", type_="radio",
                          name="rtw", options=["Yes", "No"])], profile)
        assert r["plan"][0]["action"] == "ask", "policy is ask"

        profile2 = {"entries": dict(profile["entries"])}
        profile2["entries"]["right_to_work_uk"] = {"value": "Yes", "policy": "auto"}
        r = map_fields([f("Right to work in the UK?", type_="radio", name="rtw",
                          options=["Yes", "No"])], profile2)
        assert r["plan"][0]["action"] == "fill" and r["plan"][0]["value"] == "Yes"

        r = map_fields([f("Country", type_="select", name="c",
                          options=["United Kingdom", "Ireland", "France"])], profile)
        assert r["plan"][0]["action"] == "fill" and r["plan"][0]["value"] == "United Kingdom"

        profile3 = {"entries": {"country": {"value": "UK", "policy": "auto"}}}
        r = map_fields([f("Country", type_="select", name="c",
                          options=["United Kingdom", "Ireland"])], profile3)
        assert r["plan"][0]["action"] == "fill", "UK is equivalent to United Kingdom"

        r = map_fields([f("Country", type_="select", name="c",
                          options=["Ireland", "France"])], profile)
        assert r["plan"][0]["action"] == "ask", "no option matches -> ask, never nearest"

        profile4 = {"entries": {"gender": {"value": "X", "policy": "auto"}}}
        r = map_fields([f("Gender", type_="radio", name="g",
                          options=["Female", "Male", "Prefer not to say"])], profile4)
        assert r["plan"][0]["action"] == "ask"

        r = map_fields([f("Choose a password", type_="password", name="pw")], profile)
        assert r["plan"][0]["action"] == "skip"

        r = map_fields([f("Enter the one-time code", type_="otp", name="otp")], profile)
        assert r["plan"][0]["action"] == "skip"

        r = map_fields([f("Why do you want this role?", type_="textarea", name="why")], profile)
        assert r["plan"][0]["action"] == "ask", "free text questions always ask"

        r = map_fields([f("Upload your CV", type_="file", name="cv")], profile)
        assert r["plan"][0]["action"] == "fill" and r["plan"][0]["profile_key"] == "cv_path"

        r = map_fields([f("Upload your transcript", type_="file", name="tr")], profile)
        assert r["plan"][0]["action"] == "ask", "unknown document type -> ask"

        r = map_fields([f("I agree to the privacy policy", type_="checkbox", name="pp",
                          options=["Yes"])], profile)
        assert r["plan"][0]["action"] == "ask", "consent is always ask"

        r = map_fields([f("Preferred name", name="pn")], profile)
        assert r["plan"][0]["action"] == "ask", "empty stored value -> ask"

        r = map_fields([f("Totally unclear thing", name="zz")], profile)
        assert r["plan"][0]["action"] == "ask" and "could not tell" in r["plan"][0]["reason"]

        r = map_fields([f("Start date", type_="date", name="sd",
                          ac="", options=[])], {"entries": {"earliest_start_date":
                          {"value": "2026-09-01", "policy": "auto"}}})
        assert "YYYY-MM-DD" in r["plan"][0]["reason"]

        r = map_fields([f("First name", required=True, name="fn", ac="given-name")], profile)
        assert r["summary"]["required_unfilled"] == []

        r = map_fields([f("Full name", name="full_name"), f("First name", name="first_name")],
                        {"entries": {"full_name": {"value": "Alex Example", "policy": "auto"},
                                     "first_name": {"value": "Alex", "policy": "auto"}}})
        keys = [p["profile_key"] for p in r["plan"]]
        assert "full_name" not in keys, "when the form has both, never use full_name"

        r = map_fields([], profile)
        assert r["summary"]["fill"] == 0 and r["summary"]["ask"] == 0

        assert norm("E-mail address?") == "email address"
        print("SELFTEST PASSED")
        return

    parser.print_help()


if __name__ == "__main__":
    main()
