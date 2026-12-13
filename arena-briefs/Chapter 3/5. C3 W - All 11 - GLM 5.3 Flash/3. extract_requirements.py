"""
=====================================================================
PIECE 3.3  -  CHAPTER 3: TAILORING
REQUIREMENT: what does the job actually ask for? (structured requirements, with proof quotes)
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python extract_requirements.py --demo     |     python extract_requirements.py --selftest
Depends on: nothing (takes a `generate` function as an argument, never imports one)
=====================================================================
"""

import json
import re
import sys

# ---------------------------------------------------------------------------
# Word lists used by the rule-based mode. Everything is matched as whole words.
# ---------------------------------------------------------------------------
SKILLS = [
    "Excel", "Python", "SQL", "VBA", "R", "Stata", "Power BI", "Tableau", "Bloomberg",
    "PowerPoint", "Word", "LaTeX", "SAS", "financial modelling", "financial modeling",
    "data analysis", "data analytics", "research", "writing", "report writing",
    "policy analysis", "stakeholder management", "teamwork", "communication",
    "presentation", "public speaking", "valuation", "accounting", "economics",
    "statistics", "econometrics", "forecasting", "modelling", "modeling",
    "time management", "attention to detail", "problem solving", "negotiation",
    "project management", "capital markets", "financial analysis",
]

COMPETENCIES = [
    "teamwork", "analytical thinking", "communication", "leadership", "problem solving",
    "attention to detail", "stakeholder management", "time management", "resilience",
    "commercial awareness", "curiosity", "integrity", "collaboration", "initiative",
]

# heading text (lower case, no punctuation) -> which kind of section it starts
SECTION_HEADINGS = {
    "requirements": "essential", "key requirements": "essential",
    "what we're looking for": "essential", "what we are looking for": "essential",
    "what you will bring": "essential", "what you'll bring": "essential",
    "who we are looking for": "essential", "about you": "essential",
    "essential": "essential", "essential criteria": "essential",
    "essential skills and experience": "essential",
    "person specification": "essential", "skills": "essential",
    "skills and experience": "essential", "qualifications": "essential",
    "desirable": "desirable", "desirable criteria": "desirable",
    "nice to have": "desirable", "desirable skills and experience": "desirable",
    "the role": "other", "about the role": "other", "about us": "other",
    "about the company": "other", "benefits": "other", "how to apply": "other",
    "what we offer": "other", "your responsibilities": "other",
}

QUAL_PATTERNS = [
    r"(?:2:1|2\.1|2i|ii\(i\)|upper second[- ]class(?: honours)?|2:2|2\.2|lower second[- ]class(?: honours)?)",
    r"(?:first[- ]class(?: honours)?|1st class|third[- ]class(?: honours)?)",
    r"(?:a\s+)?(?:bachelor|master|undergraduate|postgraduate|doctorate|phd)('?s)?\s+degree(?:\s+in\s+[a-z &]+)?",
    r"degree in [a-z &,]+",
    r"(?:achieved|predicted|expected|on track(?:\s+for)?)\s+(?:a\s+)?(?:2:1|2\.1|first|2:2|1st)",
    r"A[- ]levels?(?:\s+(?:at|of)\s+grade[s]?\s+[A-C*, ]+)?",
    r"\b\d{2,3}\s+UCAS\s+points\b",
    r"\b(?:ACA|ACCA|CIMA|CFA)\b(?:\s+(?:qualified|part[- ]qualified|level\s*\d))?",
]

DEADLINE_KEYWORDS = ["closing date", "apply by", "deadline", "applications close",
                     "application deadline", "apply by:"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july",
          "august", "september", "october", "november", "december"]

STAGES = [
    "online test", "online assessment", "psychometric", "situational judgement",
    "numerical reasoning", "verbal reasoning", "video interview", "recorded interview",
    "hirevue", "telephone interview", "phone interview", "assessment centre",
    "case study", "group exercise", "panel interview", "final interview",
    "presentation to", "technical interview",
]

RIGHT_TO_WORK_RE = re.compile(r"right to work|visa|sponsorship|work permit|eligible to work", re.I)

_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")
_BULLET_SPLIT = re.compile(r"(?:^|\s)(?:[•·▪‣]|[-–—]{1,2}|\d{1,2}[.)])\s+")
_LIST_KEYS = ["must_have", "nice_to_have", "skills", "qualifications", "competencies",
              "stages", "application_questions"]


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def norm_ws(text):
    """Collapse all whitespace to single spaces. Quotes are compared in this form."""
    return " ".join(str(text or "").split())


def _sentences(desc_norm):
    return [s.strip() for s in _SENT_SPLIT.split(desc_norm) if s.strip()]


def _units(desc_norm):
    """Bullet points or sentences. Every unit is a substring of desc_norm."""
    out = []
    for part in _BULLET_SPLIT.split(desc_norm):
        part = part.strip()
        if not part:
            continue
        out.extend([s.strip() for s in _SENT_SPLIT.split(part) if s.strip()])
    return out


def _heading_key(line):
    """Return 'essential' / 'desirable' / 'other' if the line is a heading, else None."""
    t = line.strip().strip("*_#").strip()
    t = re.sub(r"^(?:[•·▪‣]|\d{1,2}[.)]|[-–—])\s*", "", t)
    t = t.rstrip(":").strip().lower()
    return SECTION_HEADINGS.get(t)


def _contains_term(text, term):
    """Whole-word/whole-phrase match, case-insensitive."""
    pat = r"(?<![A-Za-z0-9])" + re.escape(term.strip()) + r"(?![A-Za-z0-9])"
    return re.search(pat, text, re.I)


def _sentence_of(desc_norm, pos):
    """The sentence in desc_norm that contains character position pos."""
    best = ""
    for s in _sentences(desc_norm):
        start = desc_norm.find(s)
        if start <= pos <= start + len(s):
            best = s
    return best or desc_norm[:200]


# ---------------------------------------------------------------------------
# Rule-based extraction (the default; always run, even in model mode)
# ---------------------------------------------------------------------------
def _rule_based(description):
    desc_norm = norm_ws(description)
    units = _units(desc_norm)

    # work out which section each unit sits in, using the original line breaks
    tagged = []
    current = "preamble"
    for line in description.splitlines():
        if not line.strip():
            continue
        key = _heading_key(line)
        if key:
            current = key
            continue
        for u in _units(norm_ws(line)):
            tagged.append((current, u))
    if not tagged:                      # a description with no line breaks at all
        tagged = [("preamble", u) for u in units]

    must, nice = [], []
    seen = set()
    for kind, unit in tagged:
        key = unit.lower()
        if key in seen:
            continue
        seen.add(key)
        if kind == "desirable" or _contains_term(unit, "desirable"):
            nice.append({"text": unit, "quote": unit})
        elif kind == "essential":
            must.append({"text": unit, "quote": unit})
        elif kind == "preamble" and re.search(r"\byou (?:will|have|should|need)\b|\bwe (?:are|'re) looking\b",
                                              unit, re.I):
            must.append({"text": unit, "quote": unit})

    skills, quals, comps = [], [], []
    for term in SKILLS:
        m = _contains_term(desc_norm, term)
        if m:
            skills.append({"name": term, "quote": _sentence_of(desc_norm, m.start())})
    for term in COMPETENCIES:
        m = _contains_term(desc_norm, term)
        if m:
            comps.append({"text": term, "quote": _sentence_of(desc_norm, m.start())})
    for pat in QUAL_PATTERNS:
        for m in re.finditer(pat, desc_norm, re.I):
            text = m.group(0).strip(" .,")
            if not any(q["text"].lower() == text.lower() for q in quals):
                quals.append({"text": text, "quote": _sentence_of(desc_norm, m.start())[:240]})

    deadline, dl_notes = _find_deadline(_sentences(desc_norm))
    stages = []
    for st in STAGES:
        m = _contains_term(desc_norm, st)
        if m:
            stages.append({"text": st, "quote": _sentence_of(desc_norm, m.start())})

    questions = []
    for s in _sentences(desc_norm):
        if s.rstrip().endswith("?"):
            questions.append({"text": s, "quote": s})

    return {
        "must_have": must, "nice_to_have": nice, "skills": skills,
        "qualifications": quals, "competencies": comps,
        "deadline": deadline, "stages": stages, "application_questions": questions,
        "right_to_work_mentioned": bool(RIGHT_TO_WORK_RE.search(desc_norm)),
        "notes": dl_notes,
    }


def _find_deadline(sentences):
    """UK date formats. A year is never guessed: if there is no year, return ''."""
    for s in sentences:
        if not any(k in s.lower() for k in DEADLINE_KEYWORDS):
            continue
        # 3 December 2026  /  3rd December 2026  /  December 3, 2026
        m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(MONTHS) + r")\.?,?\s+(\d{4})\b", s, re.I)
        if m:
            return "%04d-%02d-%02d" % (int(m.group(3)), MONTHS.index(m.group(2).lower()) + 1, int(m.group(1))), []
        m = re.search(r"\b(" + "|".join(MONTHS) + r")\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})\b", s, re.I)
        if m:
            return "%04d-%02d-%02d" % (int(m.group(3)), MONTHS.index(m.group(1).lower()) + 1, int(m.group(2))), []
        # 03/12/2026 -> day/month/year (UK order)
        m = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", s)
        if m and 1 <= int(m.group(2)) <= 12:
            return "%04d-%02d-%02d" % (int(m.group(3)), int(m.group(2)), int(m.group(1))), []
        # 2026-12-03 already ISO
        m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", s)
        if m:
            return m.group(0), []
        # a date with no year: never guess, say so instead
        m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(MONTHS) + r")\b", s, re.I)
        if m:
            return "", ["A closing date looks like '%s' but has no year, so no deadline was stored "
                        "(the year was not guessed)." % m.group(0)]
        return "", ["A closing date was mentioned but could not be read: %s" % s[:120]]
    return "", []


# ---------------------------------------------------------------------------
# The proof rule: every quote must really be in the description
# ---------------------------------------------------------------------------
def _apply_proof(result, description):
    """Remove any item whose quote is not an exact substring of the description
    (compared with whitespace collapsed). Count what was removed in notes."""
    desc_norm = norm_ws(description)
    removed = 0
    for key in _LIST_KEYS:
        items = result.get(key, [])
        if not isinstance(items, list):
            result[key] = []
            continue
        kept = []
        for it in items:
            quote = norm_ws(it.get("quote", "")) if isinstance(it, dict) else ""
            if quote and quote in desc_norm:
                kept.append(it)
            else:
                removed += 1
        result[key] = kept
    if removed:
        result.setdefault("notes", []).append(
            "%d item(s) were removed because their proof quote is not in the job description "
            "(they looked invented)." % removed)
    return result


# ---------------------------------------------------------------------------
# Model mode: the model is only ever an extra pair of eyes, never the authority
# ---------------------------------------------------------------------------
def build_prompt(description):
    return (
        "Read this job description and return ONE JSON object with these keys: "
        "must_have, nice_to_have, skills, qualifications, competencies, stages, "
        "application_questions, deadline, right_to_work_mentioned, notes.\n"
        "RULES: every item in the lists must be an object with the text and a 'quote' that is an "
        "EXACT copy of some words from the description below. Do not paraphrase the quote. "
        "Do not invent a requirement, a skill, a date or a stage that is not written there. "
        "If the description does not say something, use an empty list. "
        "deadline must be YYYY-MM-DD or an empty string.\n\n"
        "JOB DESCRIPTION:\n" + description)


def _first_json(text):
    """Own copy of the JSON finder, because pieces must not import each other."""
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except ValueError:
                        break
        start = text.find("{", start + 1)
    return None


def _merge(base, extra):
    """Union of the rule-based result and the model result, without duplicates."""
    for key in _LIST_KEYS:
        have = {norm_ws(i.get("text", "")).lower() for i in base.get(key, []) if isinstance(i, dict)}
        for it in extra.get(key, []) or []:
            if not isinstance(it, dict):
                continue
            text = norm_ws(it.get("text", "") or it.get("name", ""))
            if text and text.lower() not in have:
                item = {"quote": norm_ws(it.get("quote", ""))}
                if key == "skills":
                    item = {"name": text, "quote": norm_ws(it.get("quote", ""))}
                else:
                    item["text"] = text
                base[key].append(item)
                have.add(text.lower())
    if not base.get("deadline") and extra.get("deadline"):
        base["deadline"] = extra["deadline"]
    if extra.get("right_to_work_mentioned"):
        base["right_to_work_mentioned"] = True
    for note in extra.get("notes", []) or []:
        base["notes"].append("model said: " + str(note))
    return base


def extract_requirements(description, generate=None):
    """Return the structured requirements for one job description.
    generate=None  -> rule-based only (no model, no network).
    generate=fn    -> also ask the model, merge, then apply the proof rule."""
    if not description or norm_ws(description) in ("", "_unknown_"):
        empty = {k: [] for k in _LIST_KEYS}
        empty.update({"deadline": "", "right_to_work_mentioned": False,
                      "notes": ["No job description text was supplied, so nothing could be extracted."]})
        return empty

    result = _rule_based(description)
    result["notes"].append("Extracted with the rule-based pass (no model)."
                           if generate is None else
                           "Extracted with the rule-based pass, then merged with the model's suggestions.")

    if generate is not None:
        try:
            raw = generate(build_prompt(description), "You extract structured facts from job adverts.")
            model_result = _first_json(raw)
            if isinstance(model_result, dict):
                result = _merge(result, model_result)
            else:
                result["notes"].append("The model did not return JSON, so only the rule-based result was used.")
        except Exception as exc:
            result["notes"].append("The model call failed (%s), so only the rule-based result was used."
                                   % str(exc)[:120])

    return _apply_proof(result, description)


# ---------------------------------------------------------------------------
# Demo
# ---------------------------------------------------------------------------
DEMO_DESCRIPTIONS = {
    "bank graduate scheme": (
        "Graduate Analyst Programme - Example Bank\n"
        "About the role\n"
        "You will support the rates trading desk with pricing and analysis.\n"
        "Requirements\n"
        "• Expected 2:1 degree in any discipline\n"
        "• Strong Excel skills and an interest in financial markets\n"
        "• Desirable: SQL or Python experience\n"
        "Qualifications\n"
        "A-levels at grade B or above, plus 128 UCAS points\n"
        "The process\n"
        "Online test, then a video interview, then an assessment centre in London.\n"
        "Please note you must have the right to work in the UK. Closing date: 3 December 2026."),

    "policy internship": (
        "Research Intern - Example Policy Institute\n"
        "What we're looking for\n"
        "- Excellent writing and research skills\n"
        "- An interest in housing or welfare policy\n"
        "Desirable\n"
        "- Experience with Stata or R\n"
        "Essential\n"
        "- Teamwork and clear communication\n"
        "Applications close: 03/12/2026. Apply by email with a CV and covering letter."),

    "vague advert": (
        "Example Company is hiring! We are a great team. Send us your CV."),
}


def demo():
    print("PIECE 3.3 - demo. Rule-based mode (no model, no network).\n")
    for name, desc in DEMO_DESCRIPTIONS.items():
        res = extract_requirements(desc)
        print("=" * 70)
        print(name)
        print("=" * 70)
        print("must_have (%d):" % len(res["must_have"]))
        for it in res["must_have"]:
            print("   - %s\n     quote: %s" % (it["text"], it["quote"][:110]))
        print("nice_to_have (%d): %s" % (len(res["nice_to_have"]),
                                         ", ".join(i["text"][:60] for i in res["nice_to_have"])))
        print("skills: %s" % ", ".join(s["name"] for s in res["skills"]))
        print("qualifications: %s" % "; ".join(q["text"] for q in res["qualifications"]))
        print("competencies: %s" % ", ".join(c["text"] for c in res["competencies"]))
        print("stages: %s" % ", ".join(s["text"] for s in res["stages"]))
        print("questions: %s" % "; ".join(q["text"][:70] for q in res["application_questions"]))
        print("deadline: '%s'   right to work mentioned: %s" % (res["deadline"], res["right_to_work_mentioned"]))
        for n in res["notes"]:
            print("note: " + n)
        print()

    print("Model mode, using a FAKE generator that invents one requirement "
          "(the proof rule must delete it):")

    def fake_generate(prompt, system=""):
        return ('{"must_have": [{"text": "Must be a qualified actuary", '
                '"quote": "Must be a qualified actuary"}], '
                '"skills": [{"name": "Excel", "quote": "Strong Excel skills and an interest in financial markets"}]}')

    res = extract_requirements(DEMO_DESCRIPTIONS["bank graduate scheme"], generate=fake_generate)
    print("must_have after the proof rule: %s" % [i["text"] for i in res["must_have"]])
    for n in res["notes"]:
        print("note: " + n)


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def selftest():
    bank = DEMO_DESCRIPTIONS["bank graduate scheme"]

    # 1 must-have bullets are found
    r = extract_requirements(bank)
    assert len(r["must_have"]) >= 2, "check 1: expected at least 2 must-have bullets, got %s" % r["must_have"]
    # 2 the proof rule: every quote really is in the description
    flat = " ".join(bank.split())
    for key in _LIST_KEYS:
        for it in r[key]:
            assert norm_ws(it.get("quote", "")) in flat, "check 2: quote not in description in %s: %r" % (key, it)
    # 3 skills
    names = [s["name"] for s in r["skills"]]
    assert "Excel" in names, "check 3a: Excel not found (%s)" % names
    assert "SQL" in names and "Python" in names, "check 3b: desirable skills not found (%s)" % names
    # 4 qualifications
    qtext = " ".join(q["text"] for q in r["qualifications"]).lower()
    assert "2:1" in qtext or "2.1" in qtext, "check 4a: degree class not found (%s)" % qtext
    assert "ucas" in qtext, "check 4b: UCAS points not found"
    # 5 deadline in the form '3 December 2026'
    r2 = extract_requirements("Closing date: 3 December 2026. Send a CV.")
    assert r2["deadline"] == "2026-12-03", "check 5: got %r" % r2["deadline"]
    # 6 deadline in the form 03/12/2026 (UK day/month/year)
    r3 = extract_requirements("Applications close 03/12/2026.")
    assert r3["deadline"] == "2026-12-03", "check 6: got %r" % r3["deadline"]
    # 7 a date with no year is never guessed
    r4 = extract_requirements("The deadline is 15 March. Apply now.")
    assert r4["deadline"] == "", "check 7: a year must not be guessed, got %r" % r4["deadline"]
    assert any("no year" in n for n in r4["notes"]), "check 7b: the note should say why: %s" % r4["notes"]
    # 8 stages
    stages = [s["text"] for s in r["stages"]]
    assert "video interview" in stages and "assessment centre" in stages, "check 8: %s" % stages
    # 9 right to work
    assert r["right_to_work_mentioned"] is True, "check 9a"
    assert extract_requirements(DEMO_DESCRIPTIONS["policy internship"])["right_to_work_mentioned"] is False, "check 9b"
    # 10 a vague advert gives empty lists, not an error
    rv = extract_requirements(DEMO_DESCRIPTIONS["vague advert"])
    assert rv["must_have"] == [] and rv["skills"] == [] and rv["qualifications"] == [], "check 10: %s" % rv
    assert rv["deadline"] == "", "check 10b"
    # 11 the 'Desirable' heading feeds nice_to_have
    rp = extract_requirements(DEMO_DESCRIPTIONS["policy internship"])
    assert len(rp["nice_to_have"]) >= 1, "check 11: %s" % rp["nice_to_have"]
    assert any("writing" in m["text"].lower() for m in rp["must_have"]), "check 11b: %s" % rp["must_have"]
    # 12 bullet characters and dashes are both handled
    rd = extract_requirements("Requirements\n• Speak French\n- Drive\n1) type quickly")
    assert len(rd["must_have"]) == 3, "check 12: %s" % rd["must_have"]
    # 13 odd whitespace still produces quotes that match
    messy = "Requirements\n\n   •   Strong   Excel   skills\n\n-  Must be able to work in a team"
    rm = extract_requirements(messy)
    assert len(rm["must_have"]) == 2, "check 13a: %s" % rm["must_have"]
    for it in rm["must_have"]:
        assert norm_ws(it["quote"]) in norm_ws(messy), "check 13b"
    # 14 the proof rule deletes an invented model item and says so
    def bad_model(prompt, system=""):
        return '{"must_have": [{"text": "Must have a driving licence", "quote": "Must hold a full driving licence"}]}'
    rb = extract_requirements(bank, generate=bad_model)
    assert not any("driving licence" in i["text"].lower() for i in rb["must_have"]), \
        "check 14a: invented item survived: %s" % rb["must_have"]
    assert len(rb["must_have"]) >= 2, "check 14c: the real bullets must survive the proof rule"
    assert any("removed" in n for n in rb["notes"]), "check 14b: the removal was not reported"
    # 15 a good model item is merged in, not lost
    def good_model(prompt, system=""):
        return ('{"competencies": [{"text": "analytical thinking", "quote": "an interest in financial markets"}],'
                ' "deadline": "2026-12-03"}')
    rg = extract_requirements(bank, generate=good_model)
    assert any(c["text"] == "analytical thinking" for c in rg["competencies"]), "check 15a"
    assert rg["deadline"] == "2026-12-03", "check 15b: got %r" % rg["deadline"]
    # 16 no implied skills: a word that only looks similar is not a skill
    r16 = extract_requirements("You will help with excelsior spreadsheets of the past.")
    assert "Excel" not in [s["name"] for s in r16["skills"]], "check 16: partial word matched"
    # 17 competencies and questions
    r17 = extract_requirements("About you\n- Analytical thinking and teamwork are essential.\n"
                               "Why do you want this role? Tell us in the box below.")
    assert any(c["text"] == "teamwork" for c in r17["competencies"]), "check 17a: %s" % r17["competencies"]
    assert len(r17["application_questions"]) == 1, "check 17b: %s" % r17["application_questions"]
    # 18 empty / _unknown_ description is handled
    for empty in ["", "_unknown_", "   "]:
        re_ = extract_requirements(empty)
        assert re_["must_have"] == [], "check 18: empty description should give empty lists"
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        print(__doc__)
        print("Use --demo or --selftest. This piece has no page.")
