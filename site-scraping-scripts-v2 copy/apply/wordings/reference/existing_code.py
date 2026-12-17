# Copied from the project's apply/apply.py (extracts only).
import json, re, urllib.request, urllib.error

UA = {"User-Agent": "PersonalJobFinder/1.0"}

def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", (s or "").lower()).strip()

def clean_txt(s):
    return re.sub(r"\s+", " ", (s or "").replace("\xa0", " ")).lower().strip()

def word_limit(label):
    m = re.search(r"(\d{2,4})\s*(?:words|word limit|-word)", label or "", re.I) or re.search(r"(?:max(?:imum)?|limit|up to)\D{0,15}(\d{2,4})\s*words", label or "", re.I)
    return int(m.group(1)) if m else None

def gh_fetch(slug, num):
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs/{num}?questions=true"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=25) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None          # job taken down
        raise

def gh_questions(d):
    out, pos = [], 0
    for q in d.get("questions", []) + (d.get("location_questions") or []):
        label = (q.get("label") or "").strip()
        fields = q.get("fields") or []
        types = [f.get("type") for f in fields]
        for f in fields:
            t, name = f.get("type"), f.get("name")
            if t == "textarea" and "input_file" in types:
                continue                                  # CV / cover letter: the file box is enough
            if name in ("latitude", "longitude"):
                continue                                  # filled by the page itself when a city is picked
            if name == "location":
                kind = "location"
            elif t == "input_file":
                kind = "file"
            elif t == "textarea":
                kind = "written"
            elif t in ("multi_value_single_select", "multi_value_multi_select"):
                kind = "choice" if t.endswith("single_select") else "multichoice"
            else:
                kind = "text"
            opts = [v.get("label") for v in f.get("values") or []]
            pos += 1
            out.append((pos, name, label, kind, int(bool(q.get("required"))), json.dumps(opts), word_limit(label)))
    return out

FACT_DEFINITIONS = {
    "first_name": "First / Given Name",
    "last_name": "Last / Family Name / Surname",
    "_full_name": "Full Legal Name",
    "preferred_name": "Preferred Name",
    "email": "Email Address",
    "phone": "Phone / Mobile Number",
    "linkedin": "LinkedIn Profile URL",
    "website": "Personal Website / Portfolio / GitHub",
    "pronouns": "Pronouns",
    "address_line1": "Address Line 1 / Street",
    "address_line2": "Address Line 2",
    "city": "Current City / Town",
    "postcode": "Postal Code / Zip Code",
    "county": "County / State / Region",
    "country": "Country of Residence",
    "nationality": "Nationality / Citizenship",
    "date_of_birth": "Date of Birth",
    "gender": "Gender Identity",
    "ethnicity": "Ethnicity / Race",
    "disability": "Disability Status",
    "sexual_orientation": "Sexual Orientation",
    "current_employer": "Current Employer / Company",
    "current_title": "Current Job Title",
    "school": "University / College",
    "secondary_school": "High School / Secondary School",
    "degree": "Degree / Education Level",
    "field_of_study": "Field of Study / Major / Subject",
    "grade": "Grade / GPA / Classification",
    "graduation_month_year": "Graduation Date (Month / Year)",
    "available_from": "Earliest Start Date / Available From",
    "right_to_work_uk": "Right to Work in UK",
    "needs_sponsorship_uk": "Needs Visa Sponsorship in UK",
    "right_to_work_us": "Right to Work in US",
    "needs_sponsorship_us": "Needs Visa Sponsorship in US",
    "right_to_work_eu": "Right to Work in EU",
    "needs_sponsorship_eu": "Needs Visa Sponsorship in EU",
    "work_authorized_countries": "Countries with Right to Work",
    "heard_about": "How Did You Hear About Us / Source",
}

def visa_or_rtw_key(label):
    low = (label or "").lower()

    # Reject company name "Visa" (e.g. worked at Visa, join Visa)
    if re.search(r"\b(?:worked\s+(?:at|for)|work\s+(?:at|for)|join|joining|employed\s+by|career\s+at|position\s+at)\s+visa\b", low):
        return False
    if re.search(r"\b(?:at|for|join|joining)\s+visa\b(?!\s+(?:sponsorship|status|holder|type|category))", low):
        return False

    # Reject commercial, sales, brand or event sponsorship
    if re.search(r"\b(?:sponsorship\s+sales|sales|commercial|event|brand|corporate|sports?)\s+sponsorship\b|\bsponsorship\s+(?:sales|marketing|revenue|deals?|packages?)\b|\bexperience\s+with\s+sponsorship\b", low):
        return False

    # Reject reasonable adjustments queries with negative mentions
    if re.search(r"\b(?:reasonable\s+adjustments?|adjustments?|accommodations?)\b", low):
        return False
    if re.search(r"\bdo\s+not\s+include\s+(?:visa|relocation)\b", low):
        return False

    # Questions asking for details, visa type, expiry, or immigration status must return None (blank)
    if re.search(r"\b(?:please\s+provide|specify|indicate|state|give|enter)\s+(?:further\s+details|details|more\s+details|documentation|expiration|expiry|what\s+visa|visa\s+type|type\s+and\s+duration)\b", low):
        return None
    if re.search(r"\b(?:visa\s+type|type\s+of\s+visa|visa\s+expiry|expiry\s+date|expiration\s+date|immigration\s+status)\b", low):
        return None
    if re.search(r"\bdetails\s+of\s+(?:your\s+)?(?:work\s+permit|visa|immigration)\b", low):
        return None

    is_visa = bool(
        re.search(r"\b(?:require|need|seeking|seek|holds?|held|have|having|possess|eligible\s+for|transfer)\b[^\.\?\!]{0,60}\b(?:visa|sponsorship|work\s+permit|work\s+authori[sz]ation)\b", low) or
        re.search(r"\b(?:visa|sponsorship|work\s+permit)\b[^\.\?\!]{0,40}\b(?:required|needed|status|sponsorship|category|type|support)\b", low) or
        re.search(r"\bwhat\s+is\s+your\s+(?:current\s+)?visa\s+status\b", low) or
        re.search(r"\b(?:work\s+visa|visa\s+status|visa\s+sponsorship|visa\s+type|visa\s+category|visa\s+holder|tier\s*2|skilled\s+worker)\b", low) or
        re.search(r"\b(?:require|need)\s+[^\.\?\!]{0,20}\s*sponsorship\b", low) or
        re.search(r"\b(?:visa|immigration)\s+sponsorship\b", low)
    )

    is_rtw = bool(re.search(r"right to work|(authori[sz]ed|entitled|eligible|permitted) to work|legally (authori[sz]ed|entitled|eligible)|work authori[sz]ation|work permit", low))
    if not (is_visa or is_rtw):
        return None

    is_uk = bool(re.search(r"\b(?:united kingdom|great britain|britain|british|england|scotland|wales|northern ireland)\b|\bu\.?k\.?\b", low))

    # US check: Must NOT match pronoun 'us' ('work for us', 'tell us', 'join us', etc.)
    is_us = bool(re.search(r"\b(?:united states|usa)\b|\bu\.s\.(?:a\.)?", low) or
                 (re.search(r"(?<![A-Za-z])US(?![A-Za-z])", label or "") and
                  not re.search(r"\b(?:for|with|join|tell|contact|about|email)\s+US\b", label or "", re.I)))

    # EU check: Must NOT treat Northern Ireland as EU Ireland
    is_eu = bool(re.search(r"\b(?:european union|eu\b|schengen|germany|france|netherlands|spain|italy)\b|(?<!northern\s)\b(?:republic of ireland|ireland)\b", low))

    if is_us and not is_uk:
        return "visa_sponsorship_us" if is_visa else "right_to_work_us"
    if is_eu and not is_uk:
        return "visa_sponsorship_eu" if is_visa else "right_to_work_eu"

    is_other = bool(re.search(r"\b(?:canada|australia|singapore|hong kong|apac|emea)\b", low))
    if is_other:
        return None

    return "visa_sponsorship" if is_visa else "right_to_work_uk"

def rtw_visa_fact_reply(label, me):
    if not label:
        return None
    low = clean_txt(label)

    # Exclusions: adjustments, relocation, Visa Inc, sales sponsorship, etc.
    if re.search(r"\b(?:reasonable\s+adjustments?|adjustments?|accommodations?)\b", low):
        return None
    if re.search(r"\bdo\s+not\s+include\s+(?:visa|relocation)\b", low):
        return None
    if re.search(r"\b(?:worked\s+(?:at|for)|work\s+(?:at|for)|join|joining|employed\s+by|career\s+at|position\s+at)\s+visa\b", low):
        return None
    if re.search(r"\b(?:at|for|join|joining)\s+visa\b(?!\s+(?:sponsorship|status|holder|type|category))", low):
        return None
    if re.search(r"\b(?:sponsorship\s+sales|sales|commercial|event|brand|corporate|sports?)\s+sponsorship\b|\bsponsorship\s+(?:sales|marketing|revenue|deals?|packages?)\b|\bexperience\s+with\s+sponsorship\b", low):
        return None

    # Attendance / hybrid office exclusions
    if re.search(r"\b(?:office|days?\s+per\s+week|hybrid|commute|in\s+person|tied\s+to\s+the\s+office)\b", low):
        return None

    # Open-ended details / multi-part explanation questions
    if re.search(r"\b(?:please\s+provide|specify|indicate|state|give|enter)\s+(?:further\s+details|details|more\s+details|documentation|expiration|expiry|what\s+visa|visa\s+type|type\s+and\s+duration)\b", low):
        return None
    if re.search(r"\b(?:visa\s+type|type\s+of\s+visa|visa\s+expiry|expiry\s+date|expiration\s+date|immigration\s+status)\b", low):
        return None
    if re.search(r"\bdetails\s+of\s+(?:your\s+)?(?:work\s+permit|visa|immigration)\b", low):
        return None
    if len(re.findall(r"\?", label)) > 1:
        return None

    # 1. Which countries question:
    if re.search(r"\b(?:which|what)\s+countr(?:y|ies)\b[^\.\?\!]{0,60}\b(?:right to work|authorized|authorisation|permit|eligib|possess\s+the\s+right)\b", low) or \
       re.search(r"\bfor\s+which\s+countr(?:y|ies)\b", low):
        return resolve_fact_value(me, "work_authorized_countries")

    # Region detection
    is_uk = bool(re.search(r"\b(?:united kingdom|great britain|britain|british|england|scotland|wales|northern ireland|london)\b|\bu\.?k\.?\b", low))
    is_us = bool(re.search(r"\b(?:united states|usa)\b|\bu\.s\.(?:a\.)?", low) or
                 (re.search(r"(?<![A-Za-z])US(?![A-Za-z])", label or "") and
                  not re.search(r"\b(?:for|with|join|tell|contact|about|email)\s+US\b", label or "", re.I)))
    is_eu = bool(re.search(r"\b(?:european union|eu\b|schengen|germany|france|netherlands|spain|italy)\b|(?<!northern\s)\b(?:republic of ireland|ireland)\b", low))

    if is_us and not is_uk:
        region = "us"
    elif is_eu and not is_uk:
        region = "eu"
    else:
        region = "uk"

    # 2. Specific work permit check: "do you have / hold a current UK work permit?"
    if re.search(r"\b(?:have|hold|possess)\s+(?:a\s+)?(?:current\s+)?(?:uk\s+)?work\s+permit\b", low) and not re.search(r"\bwithout\b", low):
        return me.get("has_work_permit") or None

    # 3. Right to work WITHOUT sponsorship / able to work without permit
    is_without_sponsorship = bool(
        re.search(r"\b(?:without\s+(?:requiring\s+)?|not\s+requir(?:ing|e)\s+|no\s+need\s+for\s+|without\s+the\s+need\s+for\s+)(?:any\s+|a\s+|an\s+)?(?:current\s+or\s+future\s+)?(?:visa\s+|company\s+|employer\s+)?(?:sponsorship|work\s+permit|sponsor)\b", low) or
        re.search(r"\bwithout\s+(?:requiring|needing)\b[^\.\?\!]{0,40}\bto\s+sponsor\b", low) or
        re.search(r"\bwithout\s+(?:a\s+)?(?:work\s+)?permit\b", low) or
        re.search(r"\bnot\s+require\s+(?:visa\s+)?sponsorship\b", low)
    )

    # 4. Requires sponsorship
    is_requires_sponsorship = bool(
        re.search(r"\b(?:require|need|seeking)\b[^\.\?\!]{0,50}\b(?:visa|sponsorship|work\s+permit|visa\s+sponsor)\b", low) or
        re.search(r"\b(?:visa|sponsorship)\b[^\.\?\!]{0,30}\b(?:required|needed)\b", low) or
        re.search(r"\b(?:need|require)\s+a\s+work\s+visa\b", low) or
        re.search(r"\b(?:will\s+you\s+require\s+sponsorship|require\s+sponsorship\s+in\s+the\s+future)\b", low) or
        re.search(r"\b(?:require|need)\b[^\.\?\!]{0,50}\bto\s+sponsor\b", low)
    ) and not is_without_sponsorship

    # 5. Right to work / legally authorized
    is_rtw = bool(
        re.search(r"\b(?:right to work|(?:authori[sz]ed|entitled|eligible|permitted|able)\s+to\s+work|(?:can|could)\s+(?:you\s+)?(?:confirm\s+)?(?:you\s+)?(?:can\s+)?work\s+in\s+the\s+(?:uk|united\s+kingdom)|legally\s+(?:authori[sz]ed|entitled|eligible)|work\s+authori[sz]ation|hold\s+(?:the\s+)?right\s+to\s+work)\b", low)
    )

    rtw_val = resolve_fact_value(me, f"right_to_work_{region}")
    sponsor_val = resolve_fact_value(me, f"needs_sponsorship_{region}")

    if is_without_sponsorship and is_rtw:
        if rtw_val is None or sponsor_val is None:
            return None
        ans = "Yes" if (rtw_val.lower() == "yes" and sponsor_val.lower() == "no") else "No"
        return ans

    if is_requires_sponsorship:
        return sponsor_val

    if is_rtw:
        return rtw_val

    return None

SYNONYM_GROUPS = [
    {"female", "woman"},
    {"male", "man"},
    {"yes", "true", "i agree"},
    {"no", "false"},
]

def best_option(ans, opts):
    """(option, exact?) - allow only exact matches and an explicit synonym list
    (Female/Woman, Male/Man, Yes/True, No/False, Yes/I agree).
    Everything else is blank. No prefix matching, no containment matching.
    """
    if not ans or not opts:
        return None, False
    a = norm(ans)
    if not a:
        return None, False

    # 1. Exact match (case-insensitive, normalized)
    for o in opts:
        if norm(o) == a:
            return o, True

    # 2. Explicit synonym list
    for group in SYNONYM_GROUPS:
        if a in group:
            for o in opts:
                if norm(o) in group:
                    return o, False
            return None, False

    # Everything else is blank
    return None, False
