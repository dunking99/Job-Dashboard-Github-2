"""About me: one set of typed facts. applicant.json stays the file (the filler reads it); everything else reads and writes it through here.

Rules: values are checked when saved; a question can only be linked to a fact of a fitting kind; suggestions are made only when a
question's wording is plainly asking for one fact; sensitive facts are answered only from a value that was chosen; never "closest"."""
import json
import re
from datetime import date

from . import core

# key: (label, type, sensitive, evidence regex used when a question is linked by hand)
FACTS = {
    "first_name": ("First name", "text", False, r"\bname\b|forename|given"),
    "last_name": ("Last name", "text", False, r"\bname\b|surname"),
    "preferred_name": ("Preferred name", "text", False, r"\bname\b"),
    "_full_name": ("Full name", "text", False, r"\bname\b"),
    "email": ("Email", "email", False, r"mail"),
    "phone": ("Phone", "phone", False, r"phone|mobile|tel\b|telephone|contact number"),
    "linkedin": ("LinkedIn", "url", False, r"linkedin|profile|network|social|handle"),
    "website": ("Website / portfolio", "url", False, r"website|portfolio|github|\burl\b|\blink\b|web"),
    "pronouns": ("Pronouns", "text", False, r"pronoun"),
    "address_line1": ("Address line 1", "text", False, r"address|street"),
    "address_line2": ("Address line 2", "text", False, r"address"),
    "city": ("City / town", "text", False, r"\bcity\b|\btown\b"),
    "postcode": ("Postcode", "text", False, r"post ?code|postal|zip"),
    "county": ("County", "text", False, r"county"),
    "country": ("Country of residence", "text", False, r"country"),
    "nationality": ("Nationality", "text", False, r"nationality|citizen"),
    "date_of_birth": ("Date of birth", "date", False, r"birth|\bdob\b"),
    "gender": ("Gender", "text", True, r"gender|\bsex\b"),
    "ethnicity": ("Ethnicity", "text", True, r"ethnic|\brace\b"),
    "disability": ("Disability", "text", True, r"disab|long.?term (condition|health)"),
    "sexual_orientation": ("Sexual orientation", "text", True, r"sexual orientation"),
    "current_employer": ("Current employer", "text", False, r"employer|company|organi[sz]ation"),
    "current_title": ("Current job title", "text", False, r"title|position|role"),
    "school": ("University", "text", False, r"universit|college|institution"),
    "secondary_school": ("Secondary school", "text", False, r"secondary|high school|sixth form|school"),
    "degree": ("Degree", "text", False, r"degree|qualification|education"),
    "field_of_study": ("Subject studied", "text", False, r"subject|study|major|discipline|degree"),
    "grade": ("Degree grade", "text", False, r"grade|classification|result"),
    "graduation_month_year": ("Graduation (month and year)", "month_year", False, r"graduat"),
    "available_from": ("Available from", "date", False, r"start|available|availab|join"),
    "right_to_work_uk": ("Right to work in the UK", "yes_no", False, r"work|right|entitle|eligible|authori"),
    "needs_sponsorship_uk": ("Needs visa sponsorship in the UK", "yes_no", False, r"sponsor|visa|permit"),
    "right_to_work_eu": ("Right to work in the EU", "yes_no", False, r"work|right|entitle|eligible|authori"),
    "needs_sponsorship_eu": ("Needs visa sponsorship in the EU", "yes_no", False, r"sponsor|visa|permit"),
    "right_to_work_us": ("Right to work in the US", "yes_no", False, r"work|right|entitle|eligible|authori"),
    "needs_sponsorship_us": ("Needs visa sponsorship in the US", "yes_no", False, r"sponsor|visa|permit"),
    "work_authorized_countries": ("Countries with right to work", "text", False, r"countr"),
    "heard_about": ("How I heard about the job", "text", False, r"hear|find out|source|how did you"),
}
TYPE_LABEL = {"text": "free text", "email": "email address", "phone": "phone number", "url": "web address", "date": "date",
              "month_year": "month and year", "yes_no": "yes or no"}
SENSITIVE = {k for k, v in FACTS.items() if v[2]}
SENSITIVE_WORDS = re.compile(r"\b(ethnic\w*|race|gender|sex|sexual orientation|disabilit\w*|disabled|religio\w*|belief|transgender|"
                             r"marital|pregnan\w*|veteran|criminal|conviction\w*|caring responsibilit\w*|socio.?economic|free school meals)\b", re.I)
DECLARATION = re.compile(r"\b(declar\w+|i (confirm|certify|agree|consent|accept|acknowledge|understand|hereby)|consent|signature|"
                         r"sign (here|below)|terms and conditions|privacy (policy|notice)|data protection|"
                         r"i have read|e-?sign|electronic signature|true and (accurate|correct)|not been (generated|edited) by ai)\b", re.I)
EU = {"austrian", "belgian", "bulgarian", "croatian", "cypriot", "czech", "danish", "dutch", "estonian", "finnish", "french", "german",
      "greek", "hungarian", "irish", "italian", "latvian", "lithuanian", "luxembourgish", "maltese", "polish", "portuguese", "romanian",
      "slovak", "slovenian", "spanish", "swedish", "icelandic", "norwegian", "liechtenstein"}


# ------------------------------------------------------------------ checking values
def _date_ok(v):
    v = v.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        try:
            date.fromisoformat(v)
            return v
        except ValueError:
            return None
    m = re.fullmatch(r"(\d{1,2})[/.](\d{1,2})[/.](\d{4})", v)
    if m:
        try:
            return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
        except ValueError:
            return None
    if re.fullmatch(r"\d{1,2}(st|nd|rd|th)? [A-Za-z]{3,9},? \d{4}", v):
        return v
    return None


def validate(key, value):
    """(ok, cleaned value, why not). Empty is allowed: it means 'not set'."""
    if key not in FACTS:
        return True, value, ""
    t = FACTS[key][1]
    v = "" if value is None else str(value).strip()
    if not v:
        return True, "", ""
    if len(v) > 500:
        return False, v, "That is too long for a fact (500 letters at most)."
    if t == "yes_no":
        m = {"yes": "Yes", "y": "Yes", "true": "Yes", "no": "No", "n": "No", "false": "No"}.get(v.lower())
        return (True, m, "") if m else (False, v, "Choose Yes or No.")
    if t == "email":
        return (True, v, "") if re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[A-Za-z]{2,}", v) else (False, v, "That does not look like an email address (name@example.com).")
    if t == "phone":
        digits = re.sub(r"[\s().-]", "", v)
        return (True, v, "") if re.fullmatch(r"\+?\d{7,15}", digits) else (False, v, "A phone number has 7 to 15 digits, with an optional + at the start.")
    if t == "url":
        if re.search(r"\s", v) or "." not in v or v.startswith(("javascript:", "data:")):
            return False, v, "That does not look like a web address."
        return True, v, ""
    if t == "date":
        if v.lower() in ("immediately", "now", "asap") and key == "available_from":
            return True, "Immediately", ""
        d = _date_ok(v)
        return (True, d, "") if d else (False, v, "Write a date like 2026-09-01 or 01/09/2026.")
    if t == "month_year":
        if re.fullmatch(r"[A-Za-z]{3,9}\.? \d{4}", v) or re.fullmatch(r"\d{1,2}/\d{4}", v) or re.fullmatch(r"\d{4}-\d{2}", v):
            return True, v, ""
        return False, v, "Write a month and year like July 2026."
    return True, v, ""


# ------------------------------------------------------------------ reading and writing applicant.json
def load():
    """The facts as a dict. Sponsorship is one fact (needs_sponsorship_uk); an old visa_sponsorship fills it only when it is missing."""
    raw = core.read_json(core.applicant_path(), {}) or {}
    raw = raw if isinstance(raw, dict) else {}
    me = {k: v for k, v in raw.items() if not k.startswith("_")}
    if not me.get("needs_sponsorship_uk") and me.get("visa_sponsorship"):
        me["needs_sponsorship_uk"] = me["visa_sponsorship"]
    me.pop("visa_sponsorship", None)
    return me


def legacy_conflict():
    raw = core.read_json(core.applicant_path(), {}) or {}
    a, b = raw.get("needs_sponsorship_uk"), raw.get("visa_sponsorship")
    return (a, b) if a and b and a != b else None


def save(changes):
    """Check every value, back the file up, write it atomically. Returns (saved dict, {key: why refused}). Nothing is written if all refused."""
    errors, good = {}, {}
    for k, v in changes.items():
        if k.startswith("_") and k != "_full_name":
            continue
        ok, cleaned, why = validate(k, v)
        if ok:
            good[k] = cleaned
        else:
            errors[k] = why
    if good:
        path = core.applicant_path()
        cur = core.read_json(path, {}) or {}
        cur = cur if isinstance(cur, dict) else {}
        core.backup_file(path)
        for k, v in good.items():
            if k == "_full_name":
                continue
            cur[k] = v
        if "needs_sponsorship_uk" in good:               # the old key is kept equal so older readers agree
            cur["visa_sponsorship"] = good["needs_sponsorship_uk"]
        core.atomic_write(path, json.dumps(cur, indent=2, ensure_ascii=False))
    return good, errors


def cv_header(me=None):
    me = me if me is not None else load()
    name = " ".join(x for x in (me.get("first_name"), me.get("last_name")) if x)
    place = ", ".join(x for x in (me.get("city"), me.get("country")) if x)
    return {"name": name, "location": place, "phone": me.get("phone", ""), "email": me.get("email", ""), "linkedin": me.get("linkedin", "")}


def warnings(me=None):
    """Things in the facts that look wrong. Shown to the user; never changed."""
    me = me if me is not None else load()
    out = []
    for k, v in me.items():
        if k in FACTS and v not in ("", None):
            ok, _, why = validate(k, v)
            if not ok:
                out.append(f"{FACTS[k][0]}: the saved value {v!r} is not valid. {why}")
    lc = legacy_conflict()
    if lc:
        out.append(f"Sponsorship: the file holds two different answers ({lc[0]} and {lc[1]}). Save the sponsorship fact once to make them one.")
    nat = (me.get("nationality") or "").lower()
    nat_eu = any(w in nat for w in EU)
    if me.get("right_to_work_eu") == "Yes" and me.get("needs_sponsorship_eu") == "No" and nat and not nat_eu:
        out.append(f"You say you can work in the EU without sponsorship, but the only nationality listed ({me.get('nationality')}) is not an EU or EEA one. Check both.")
    if me.get("right_to_work_uk") == "Yes" and me.get("needs_sponsorship_uk") == "Yes":
        out.append("You say you have the right to work in the UK and also that you need UK sponsorship. Check both.")
    if me.get("right_to_work_uk") == "No" and me.get("needs_sponsorship_uk") == "No":
        out.append("You say you have no right to work in the UK and also that you need no UK sponsorship. Check both.")
    if me.get("right_to_work_us") == "Yes" and me.get("needs_sponsorship_us") == "Yes":
        out.append("You say you have the right to work in the US and also that you need US sponsorship. Check both.")
    if me.get("right_to_work_uk") == "Yes" and me.get("work_authorized_countries") and "united kingdom" not in me["work_authorized_countries"].lower() \
            and "uk" not in re.findall(r"[a-z]+", me["work_authorized_countries"].lower()):
        out.append("Countries with right to work does not list the United Kingdom, but right to work in the UK is Yes.")
    dob = _date_ok(me.get("date_of_birth", "") or "")
    if dob and re.fullmatch(r"\d{4}-\d{2}-\d{2}", dob) and dob > date.today().replace(year=date.today().year - 14).isoformat():
        out.append("Date of birth makes you younger than 14. Check it.")
    return out


# ------------------------------------------------------------------ what a question is asking
def clean_label(label):
    s = re.sub(r"\bU\.?S\.?A?\b", " united states ", label or "")              # an upper-case US is the country
    s = s.lower().replace("’", "'")
    s = re.sub(r"\((required|optional|mandatory)\)|\*", " ", s)
    s = re.sub(r"[^a-z0-9?']+", " ", s).strip()
    s = re.sub(r"^(please )?(what is|what's|what are|enter|provide|select|state|give|type|tell us|confirm)( us)?( in)?( your| the)? ", "", s)
    s = re.sub(r"^(please )?(your|the) ", "", s)
    return re.sub(r"\s+", " ", s.replace("?", " ?")).replace(" ?", "?").strip()


YESNO_START = re.compile(r"^(do|does|did|are|is|am|have|has|had|can|could|will|would|should|were|was)\b")
YESNO_WORDS = {"yes", "no", "y", "n", "true", "false"}


def qtype(label, kind="", options=None):
    """'yesno' | 'free'. A yes/no question is one worded like one, or whose options are only yes/no."""
    opts = [core.norm(o) for o in (options or []) if str(o).strip()]
    if opts and all(o in YESNO_WORDS or (o.split(" ")[0] in YESNO_WORDS and len(o.split()) <= 3) for o in opts) and len(opts) <= 4:
        return "yesno"
    if kind in ("choice", "multichoice") and opts:
        return "choice"
    cl = clean_label(label)
    if YESNO_START.match(cl) and "?" in cl:
        return "yesno"
    return "free"


NEGATED = re.compile(r"\b(not|no longer|never|unable|cannot|can't|don't|doesn't|isn't|aren't|without|neither|nor)\b")
UK = re.compile(r"\b(uk|u k|united kingdom|great britain|britain|british)\b")
US = re.compile(r"\b(u s|usa|u s a|united states|america|american)\b")          # the pronoun "us" is not the country
EUW = re.compile(r"\b(eu|e u|eea|european union|european economic area)\b")


def countries_in(cl):
    return {n for n, rx in (("uk", UK), ("us", US), ("eu", EUW)) if rx.search(cl)}


_NAME_RULES = [
    ("first_name", r"(legal first|first|given|christian) name|forenames?|first names?"),
    ("last_name", r"(legal last|last|family|second) name|surname|last names?"),
    ("preferred_name", r"(preferred|chosen|nick) name|preferred first name|nickname|preferred name first name"),
    ("_full_name", r"(full|legal|full legal|your full) name|candidate name|applicant name"),
    ("email", r"e ?-?mail( address)?|(personal|contact|preferred) e ?-?mail( address)?|email id"),
    ("phone", r"((mobile|cell|contact|daytime|primary|home|work) )?(phone|telephone|mobile|cell)( phone| telephone)?( number| no)?|(contact|mobile|phone|telephone) (number|no)"),
    ("linkedin", r"linkedin( profile)?( url| link)?|linkedin profile url|linkedin url"),
    ("website", r"(personal )?(website|portfolio|web site)( url| link| address)?|(github|portfolio|website) (url|link|profile)|github|github profile"),
    ("pronouns", r"(preferred |your )?pronouns"),
    ("address_line1", r"address line 1|address line one|street address|address 1|address line1"),
    ("address_line2", r"address line 2|address line two|address 2|address line2"),
    ("city", r"city|town|city town|town city|town or city|city or town|city of residence|current city|city town of residence"),
    ("postcode", r"post ?code|postal code|zip|zip code|zip postal code|zip or postal code|postcode zip code"),
    ("county", r"county"),
    ("country", r"country|country of residence|country region|country you (currently )?(live|reside) in"),
    ("nationality", r"nationality|citizenship|country of citizenship|nationality citizenship"),
    ("date_of_birth", r"(date of birth|dob|birth date|birthdate|d o b|date of birth dd mm yyyy|date of birth \(dd/mm/yyyy\))"),
    ("school", r"university|college|university college|university or college|institution|name of (your )?(university|institution|college)|university name|university attended|higher education institution"),
    ("field_of_study", r"field of study|major|degree subject|degree discipline|discipline|subject studied|area of study|degree course"),
    ("grade", r"grade|degree classification|classification|degree grade|expected grade|predicted grade|degree result|expected degree classification|expected classification|predicted degree classification"),
    ("graduation_month_year", r"graduation date|expected graduation date|date of graduation|graduation month and year|expected date of graduation"),
    ("available_from", r"when can you start( working)?\??|when are you available( to start)?\??|start date|earliest start date|available from|available start date|availability date|date available|earliest available start date|when can you start|available to start"),
    ("heard_about", r"how did you (first )?(hear|find out) about (us|this (role|job|position|vacancy|opportunity)|the (role|job|position)|[a-z0-9 &.'-]{2,40})\??|where did you (first )?hear about (us|this (role|job|position|vacancy|opportunity))\??|how did you hear about us"),
    ("current_employer", r"(current|most recent|present|latest) (employer|company|organi[sz]ation)( or (employer|company|organi[sz]ation))?|employer"),
    ("current_title", r"(current|most recent|present|latest) (job )?(title|position|role)"),
    ("gender", r"gender|gender identity|what is your gender|how would you describe your gender|what gender do you identify as"),
    ("ethnicity", r"ethnicity|ethnic (group|origin|background)|race|race ethnicity|what is your ethnic (group|origin|background)|ethnicity race"),
    ("disability", r"disability|disability status|do you have a disability\??"),
    ("sexual_orientation", r"sexual orientation|what is your sexual orientation|how would you describe your sexual orientation"),
]
_NAME_RX = [(k, re.compile(r"^(?:%s)$" % p)) for k, p in _NAME_RULES]
_RTW = re.compile(r"\b(right to work|legally (entitled|permitted|allowed|authori[sz]ed|able|eligible) to work|(eligible|authori[sz]ed|permitted|entitled|allowed) to work|work (legally|lawfully)|have the legal right)\b")
_SPONSOR = re.compile(r"\b(sponsor\w*|(require|need)\w* (a )?(work )?(visa|permit|permission)|work (visa|permit))\b")


# questions that LOOK like right-to-work but ask something else or something narrower: proof, a visa, two conditions, a time limit, another country
_RTW_EXCL = re.compile(r"\b(resident|reside|live|living|based|located|location|time zone|timezone|relocat\w+|proof|document\w*|evidence|verify|visa|ireland|"
                       r"non|your country|permanent\w*|after|during|future|until|full time basis|part time|graduat\w+)\b")


def family_of_question(label, kind="", options=None):
    """The one fact this question plainly asks for, or None. Anything doubtful is None."""
    cl = clean_label(label)
    if not cl or len(cl.split()) > 22 or DECLARATION.search(cl):
        return None
    qt = qtype(label, kind, options)
    if qt == "yesno":
        if cl.count("?") > 1 or NEGATED.search(cl) or " or " in cl.replace("right or", ""):
            return None
        cs = countries_in(cl)
        if len(cs) != 1:
            return None
        c = next(iter(cs))
        if _SPONSOR.search(cl) and re.search(r"\b(require|need|requires|needs|will you)\b", cl):
            return f"needs_sponsorship_{c}"
        if _RTW.search(cl) and not _SPONSOR.search(cl) and not _RTW_EXCL.search(cl):
            return f"right_to_work_{c}"
        return None
    if SENSITIVE_WORDS.search(cl) and not any(r.fullmatch(cl.rstrip("? ")) for k, r in _NAME_RX if k in SENSITIVE):
        return None
    if qt == "choice" or qt == "free":
        bare = cl.rstrip("? ")
        for k, rx in _NAME_RX:
            if rx.fullmatch(bare):
                return k
    return None


# ------------------------------------------------------------------ linking
def link_check(label, fact_key, kind="", options=None):
    """(allowed, reason). The reason is plain English and is shown when a link is refused."""
    if fact_key not in FACTS:
        return False, f"There is no fact called {fact_key!r}."
    name, ftype, sens, ev = FACTS[fact_key]
    cl = clean_label(label)
    if not cl:
        return False, "The question has no wording to check."
    if DECLARATION.search(cl):
        return False, "This looks like a declaration, consent or signature. Those are never filled in for you."
    qt = qtype(label, kind, options)
    if qt == "yesno" and ftype != "yes_no":
        return False, f"This is a yes/no question. '{name}' is {TYPE_LABEL.get(ftype, ftype)}, not yes or no, so it cannot answer it."
    if qt != "yesno" and ftype == "yes_no" and qt != "choice":
        return False, f"'{name}' is a yes/no fact, but this question is not asking yes or no."
    if qt == "choice" and ftype == "yes_no":
        return False, f"'{name}' is a yes/no fact, but this question's choices are not yes and no."
    if ftype == "yes_no":
        if NEGATED.search(cl):
            return False, "The question is worded the other way round ('not', 'unable' ...). Answering it from a yes/no fact could reverse the meaning."
        cs, fc = countries_in(cl), fact_key.rsplit("_", 1)[-1]
        if fc not in cs:
            return False, f"This fact is about the {fc.upper()}, but the question does not name the {fc.upper()}."
        if cs - {fc}:
            return False, "The question names more than one country."
    fam = family_of_question(label, kind, options)
    if fam and fam != fact_key and not (fam == "_full_name" and fact_key == "_full_name"):
        return False, f"This question is plainly asking for '{FACTS[fam][0]}', not '{name}'."
    if not fam and not re.search(ev, cl):
        return False, f"Nothing in the question mentions what '{name}' holds. Link only questions that plainly ask for it."
    if sens and SENSITIVE_WORDS.search(cl) is None and not re.search(ev, cl):
        return False, "A sensitive fact can only be linked to a question that plainly asks for it."
    return True, ""


def suggest(label, kind="", options=None):
    """A fact key, only when the wording is plainly asking for it and the link would be allowed. Else None. (Fewer is fine; wrong is not.)"""
    fam = family_of_question(label, kind, options)
    if fam and link_check(label, fam, kind, options)[0]:
        return fam
    return None


def resolve(me, fact_key, label="", kind="", options=None):
    """The value to put in a form for this fact and question, or None. Re-checks the link every time, so a link made before these
    rules existed cannot put a name in a yes/no box. A sensitive fact answers only from a value that was set."""
    if not fact_key:
        return None
    ok, _ = link_check(label, fact_key, kind, options) if label else (True, "")
    if not ok:
        return None
    if fact_key == "_full_name":
        return " ".join(x for x in (me.get("first_name"), me.get("last_name")) if x) or None
    v = me.get(fact_key)
    if fact_key == "needs_sponsorship_uk":
        v = v or me.get("visa_sponsorship")
    v = v.strip() if isinstance(v, str) else v
    return v or None


def pick_option(value, options, fact_key=""):
    """The form option that means this value, or None. Exact match, then yes/no by first word, then the collected wordings in
    dropdowns.py (one meaning only). Never the closest."""
    if not value or not options:
        return None
    v = core.norm(value)
    exact = [o for o in options if core.norm(o) == v]
    if len(exact) == 1:
        return exact[0]
    if v in ("yes", "no"):
        starts = [o for o in options if core.norm(o).split(" ")[:1] == [v]]
        if len(starts) == 1 and not (v == "no" and any(core.norm(o).startswith("no ") and "yes" in core.norm(o) for o in options)):
            return starts[0]
        return None
    try:
        import dropdowns
        hit = dropdowns.same_meaning(value, options)
        return hit if hit in options else None
    except Exception:
        return None
