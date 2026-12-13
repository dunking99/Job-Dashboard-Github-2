"""
=====================================================================
PIECE 3.6  -  CHAPTER 3: TAILORING
REQUIREMENT: check any generated text against my facts and block invented claims
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python truth_check.py --demo     |     python truth_check.py --selftest
Depends on: nothing (pure rules, no model, no network)
=====================================================================
Severity: a VIOLATION blocks approval of a document. A WARNING does not.
"""

import datetime
import json
import re
import sys

WORD = re.compile(r"[A-Za-z&'\-]+")
_NUM_RE = re.compile(r"\d:\d|£?\d[\d,]*(?:\.\d+)?%?")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")

# Capitalised things that are never claims about me: days, months, places, common words.
SAFE_NAMES = {
    "i", "i'm", "uk", "united kingdom", "britain", "british", "england", "scotland", "wales",
    "northern ireland", "london", "europe", "eu", "gcse", "a-level", "a-levels", "btec", "cv",
    "dear", "yours", "sincerely", "regards", "hello", "hiring manager", "thank", "please",
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december", "monday", "tuesday", "wednesday", "thursday", "friday",
    "saturday", "sunday", "present", "the", "this", "these", "those", "sir", "madam",
}

# Job-title words. If one appears, the cited entry's role must contain it.
TITLE_WORDS = {"analyst", "associate", "president", "head", "director", "lead", "manager",
               "officer", "consultant", "executive", "coordinator", "treasurer", "secretary",
               "chair", "chairman", "partner", "senior", "principal", "intern"}

# Verbs that sound bigger than the work. Only a warning, never a block on their own.
SENIORITY_WORDS = {"led", "managed", "headed", "oversaw", "directed", "supervised", "owned",
                   "commanded", "ran"}
LEAD_TAGS = {"lead", "leadership", "management", "managed", "led", "line management", "manager"}

# Skill and tool words. Same list as the requirements piece, plus finance tools.
# "R" and "Word" are left out here on purpose: as single letters or common words they
# cause too many false alarms (documented in the Assumptions).
SKILL_TERMS = [
    "Excel", "Python", "SQL", "VBA", "Stata", "Power BI", "Tableau", "Bloomberg", "Reuters",
    "Eikon", "FactSet", "Capital IQ", "PowerPoint", "LaTeX", "SAS",
    "financial modelling", "financial modeling", "data analysis", "data analytics", "research",
    "writing", "report writing", "policy analysis", "stakeholder management", "teamwork",
    "communication", "presentation", "public speaking", "valuation", "accounting", "economics",
    "statistics", "econometrics", "forecasting", "modelling", "modeling", "time management",
    "attention to detail", "problem solving", "negotiation", "project management",
    "capital markets", "financial analysis",
]

PAST_VERBS = {"led", "managed", "drafted", "built", "analysed", "analyzed", "wrote", "ran",
              "created", "produced", "organised", "organized", "coordinated", "presented",
              "completed", "worked", "helped", "supported", "developed", "designed", "delivered",
              "checked", "cleaned", "studied", "achieved", "increased", "reduced", "trained",
              "reviewed", "prepared", "handled", "chaired", "won", "undertook"}

GRADE_RE = re.compile(r"first[- ]class(?:\s+honours)?|1st(?:\s+class)?|2:1|2\.1|2:2|2\.2|"
                      r"upper second[- ]class|lower second[- ]class|third[- ]class", re.I)
GRADE_RANK = {"first class": 4, "first-class": 4, "1st class": 4, "1st": 4, "2:1": 3, "2.1": 3,
              "upper second class": 3, "2:2": 2, "2.2": 2, "lower second class": 2, "third class": 1}

STOP = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with", "at", "by", "is",
        "are", "be", "was", "were", "as", "that", "this", "it", "i", "my", "me", "we", "our",
        "you", "your", "they", "their", "have", "has", "had", "will", "would", "am", "been",
        "in", "on", "at", "from", "but", "not", "so", "if", "than", "then", "there", "here"}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _numbers_in(text):
    return [n.replace("£", "").replace(",", "").replace("%", "").strip()
            for n in _NUM_RE.findall(text or "") if n.strip()]


def _names_in(text):
    """Capitalised words that are NOT the first word of a sentence."""
    names, skip = [], True
    for token in re.findall(r"[A-Za-z&'\-]+|[.!?]", text or ""):
        if token in ".!?":
            skip = True
            continue
        if skip:
            skip = False
            continue
        if token[0].isupper():
            names.append(token)
    return names


def _sentences(text):
    return [s.strip() for s in _SENT_SPLIT.split(text or "") if s.strip()]


def _grade_key(text):
    t = str(text or "").lower()
    for key in ["first class", "first-class", "1st class", "1st", "upper second class", "2:1",
                "2.1", "2:2", "2.2", "lower second class", "third class"]:
        if key in t:
            return key
    return ""


def _all_facts(master):
    """Own copy of the master-profile helper so this file stands alone."""
    out = {}
    fields = [("education", "institution", "degree"), ("experience", "organisation", "role"),
              ("projects", "organisation", "role"), ("awards", "organisation", "role"),
              ("extracurricular", "organisation", "role")]
    for sec, org_field, role_field in fields:
        for e in master.get(sec, []):
            for f in e.get("facts", []):
                out[f.get("id", "")] = {
                    "id": f.get("id", ""), "text": f.get("text", ""),
                    "tags": list(f.get("tags", [])), "numbers": [str(n) for n in f.get("numbers", [])],
                    "section": sec, "entry_id": e.get("id", ""),
                    "role": e.get(role_field, ""), "organisation": e.get(org_field, ""),
                    "institution": e.get("institution", ""), "degree": e.get("degree", ""),
                    "grade": e.get("grade", ""), "start": e.get("start", ""), "end": e.get("end", ""),
                }
    return out


def _evidenced_skill_names(master):
    return " | ".join(s.get("name", "") for s in master.get("skills", [])
                      if [x for x in s.get("evidence_fact_ids", []) if str(x).strip()])


# ---------------------------------------------------------------------------
# The check
# ---------------------------------------------------------------------------
def check_text(text, fact_ids, master, job_text=""):
    """Check one piece of generated text against the facts it claims to come from.
    Returns {"ok": bool, "violations": [...], "warnings": [...]}. Nothing is written."""
    text = str(text or "")
    facts = _all_facts(master)
    cited = [facts[f] for f in fact_ids if f in facts]
    violations, warnings = [], []
    job_words = {w.lower() for w in WORD.findall(job_text or "")}

    # ---- everything the cited facts make allowed -----------------------
    allowed_numbers, allowed_words, cited_text = set(), set(SAFE_NAMES), ""
    for f in cited:
        cited_text += " " + f["text"] + " " + " ".join(f["tags"])
        allowed_numbers |= {n.replace(",", "") for n in f["numbers"]}
        allowed_numbers |= set(_numbers_in(f["text"]))
        for d in (f["start"], f["end"]):
            allowed_numbers |= set(re.findall(r"\d+", d or ""))
        for blob in [f["text"], " ".join(f["tags"]), f["role"], f["organisation"],
                     f["institution"], f["degree"], f["grade"]]:
            allowed_words |= {w.lower() for w in WORD.findall(blob)}
    personal = master.get("personal", {}) or {}
    for blob in [str(personal.get("name", "")), str(personal.get("location", "")),
                 str(personal.get("email", "")), str(personal.get("phone", "")),
                 str(personal.get("availability", ""))] + \
                [str(l.get("label", "")) for l in personal.get("links", [])]:
        allowed_words |= {w.lower() for w in WORD.findall(blob)}
    allowed_words |= {w.lower() for w in WORD.findall(_evidenced_skill_names(master))}
    for lang in master.get("languages", []):
        allowed_words |= {w.lower() for w in WORD.findall(str(lang.get("language", "")) + " " + str(lang.get("level", "")))}
    # names already in the job text are allowed (a cover letter names the employer)
    allowed_words |= job_words
    allowed_numbers |= set(_numbers_in(job_text or ""))

    missing = [f for f in fact_ids if f not in facts]
    if missing:
        violations.append({"type": "unknown_fact_id", "text": ", ".join(missing),
                           "why": "these fact ids are not in your profile", "severity": "violation"})

    # ---- 6. grade and qualification first, so its numbers are allowed ---
    master_grades = [e.get("grade", "") for e in master.get("education", []) if e.get("grade", "")]
    master_grade_keys = [_grade_key(g) for g in master_grades if _grade_key(g)]
    for m in GRADE_RE.finditer(text):
        said = m.group(0)
        said_key = _grade_key(said)
        if not master_grade_keys:
            violations.append({"type": "grade_changed", "text": said,
                               "why": "you state a degree class but your profile has none",
                               "severity": "violation"})
            continue
        best = max(master_grade_keys, key=lambda k: GRADE_RANK.get(k, 0))
        if GRADE_RANK.get(said_key, 0) != GRADE_RANK.get(best, 0):
            violations.append({"type": "grade_changed", "text": said,
                               "why": "your profile says '%s', not '%s'" % (master_grades[0], said),
                               "severity": "violation"})
        else:
            predicted = any("predicted" in g.lower() for g in master_grades)
            if predicted and "predicted" not in text.lower():
                violations.append({"type": "grade_changed", "text": said,
                                   "why": "your grade is predicted, so the word 'predicted' must stay",
                                   "severity": "violation"})
            allowed_numbers |= set(_numbers_in(said))

    # ---- 1. numbers -----------------------------------------------------
    for n in _numbers_in(text):
        plain = n.replace(",", "")
        if plain not in allowed_numbers and plain.lstrip("0") not in {x.lstrip("0") for x in allowed_numbers}:
            violations.append({"type": "number_not_in_facts", "text": n,
                               "why": "the number %s is not in the facts you cited" % n,
                               "severity": "violation"})

    # ---- 2. named things ------------------------------------------------
    for name in _names_in(text):
        if name.lower() not in allowed_words:
            violations.append({"type": "unknown_name", "text": name,
                               "why": "'%s' does not appear in the facts you cited, your profile "
                                      "or the job text" % name, "severity": "violation"})

    # ---- 3. roles and titles -------------------------------------------
    title_words_in_text = {w for w in WORD.findall(text) if w.lower() in TITLE_WORDS}
    role_words = {w.lower() for f in cited for w in WORD.findall(f["role"] + " " + f["degree"])}
    for w in title_words_in_text:
        if w.lower() not in role_words:
            violations.append({"type": "inflated_role", "text": w,
                               "why": "the job title word '%s' is not in the cited entry's role"
                                      % w, "severity": "violation"})
    lower_text = text.lower()
    cited_blob = cited_text.lower()
    for w in WORD.findall(text):
        lw = w.lower()
        if lw in SENIORITY_WORDS and lw not in cited_blob:
            if not ({t.lower() for t in WORD.findall(cited_blob)} & LEAD_TAGS) and \
               not ({t.lower() for f in cited for t in f["tags"]} & LEAD_TAGS):
                warnings.append({"type": "possible_inflation", "text": w,
                                 "why": "'%s' is not in the fact and the fact has no leading or "
                                        "managing tag" % w, "severity": "warning"})

    # ---- 4. skills and tools -------------------------------------------
    for term in SKILL_TERMS:
        if not re.search(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", text, re.I):
            continue
        in_facts = re.search(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])", cited_text, re.I)
        in_skills = re.search(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z0-9])",
                              _evidenced_skill_names(master), re.I)
        if not (in_facts or in_skills):
            violations.append({"type": "skill_not_evidenced", "text": term,
                               "why": "the skill '%s' is not in the cited facts and no evidenced "
                                      "skill name matches it" % term, "severity": "violation"})

    # ---- 5. never_claim -------------------------------------------------
    for nc in master.get("never_claim", []):
        if nc and re.search(r"(?<![A-Za-z])" + re.escape(str(nc)) + r"(?![A-Za-z])", text, re.I):
            violations.append({"type": "never_claim", "text": str(nc),
                               "why": "you said you do not have '%s'" % nc, "severity": "violation"})

    # ---- 7. employer claims (cover letters) ----------------------------
    if job_text:
        for sent in _sentences(text):
            sent_names = [n for n in _names_in(sent)]
            mentions_employer = any(n.lower() in job_words for n in sent_names) or bool(
                re.search(r"\b(your (?:firm|company|organisation|organization|team|bank|institution)|"
                          r"the (?:firm|bank|department|organisation)|this role|the role)\b", sent, re.I))
            if not mentions_employer:
                continue
            content = [w for w in WORD.findall(sent.lower()) if w not in STOP]
            overlap = (sum(1 for w in content if w in job_words or w in allowed_words) / len(content)) if content else 1.0
            bad_numbers = [n for n in _numbers_in(sent)
                           if n.replace(",", "") not in allowed_numbers]
            bad_names = [n for n in sent_names if n.lower() not in allowed_words]
            if bad_numbers or bad_names:
                violations.append({"type": "employer_claim_not_in_job_text", "text": sent,
                                   "why": "this says something about the employer that is not in the "
                                          "job text (%s)" % (", ".join(bad_names + bad_numbers)),
                                   "severity": "violation"})
            elif overlap < 0.6:
                warnings.append({"type": "employer_claim_not_in_job_text", "text": sent,
                                 "why": "only %d%% of the words here appear in the job text, so check "
                                        "this claim" % round(overlap * 100), "severity": "warning"})

    # ---- 8. tense and dates --------------------------------------------
    ends = [f["end"] for f in cited]
    if cited and all(e for e in ends):
        try:
            latest = max(e for e in ends)
            future = latest >= datetime.date.today().strftime("%Y-%m")
        except ValueError:
            future = False
        has_past = any(w.lower() in PAST_VERBS for w in WORD.findall(text))
        if future and has_past:
            warnings.append({"type": "tense_mismatch", "text": text[:60],
                             "why": "the cited entry ends in the future (%s) but this is written in "
                                    "the past tense" % latest, "severity": "warning"})
    if cited and all((f["end"] == "") for f in cited):
        has_past = any(w.lower() in PAST_VERBS for w in WORD.findall(text))
        if has_past:
            warnings.append({"type": "tense_mismatch", "text": text[:60],
                             "why": "this is a current role but it is written in the past tense",
                             "severity": "warning"})

    # ---- 9. banned filler ----------------------------------------------
    for phrase in (master.get("writing_style", {}) or {}).get("avoid_phrases", []):
        if phrase and str(phrase).lower() in lower_text:
            warnings.append({"type": "avoid_phrase", "text": str(phrase),
                             "why": "'%s' is on your avoid list" % phrase, "severity": "warning"})

    return {"ok": not violations, "violations": violations, "warnings": warnings}


# ---------------------------------------------------------------------------
# Demo: a fake profile and 12 sentences, 6 clean and 6 that break a rule
# ---------------------------------------------------------------------------
DEMO_MASTER = {
    "personal": {"name": "Alex Example", "email": "alex@example.invalid", "phone": "07700 900000",
                 "location": "London", "availability": "Available from 1 July 2026",
                 "links": [{"label": "LinkedIn", "url": ""}]},
    "education": [{"id": "edu1", "institution": "Example University", "degree": "BA Politics and Economics",
                   "grade": "2:1 (predicted)", "start": "2024-09", "end": "2027-06",
                   "facts": [{"id": "edu1.f1", "text": "Module in econometrics, grade 72.",
                              "tags": ["statistics", "economics"], "numbers": ["72"]}]}],
    "experience": [
        {"id": "exp1", "role": "Summer Intern", "organisation": "Example Think Tank",
         "start": "2025-06", "end": "2025-08",
         "facts": [{"id": "exp1.f1", "text": "Drafted 3 policy briefs on housing for a 12-person research team.",
                    "tags": ["policy", "writing", "research"], "numbers": ["3", "12"]},
                   {"id": "exp1.f2", "text": "Built an Excel model comparing council house building programmes.",
                    "tags": ["excel", "financial modelling"], "numbers": []}]},
        {"id": "exp2", "role": "Volunteer Research Assistant", "organisation": "Example Charity",
         "start": "2024-10", "end": "",
         "facts": [{"id": "exp2.f1", "text": "Writes a monthly 800-word briefing note for volunteers.",
                    "tags": ["writing"], "numbers": ["800"]}]}],
    "projects": [], "awards": [], "extracurricular": [],
    "skills": [{"id": "sk1", "name": "Excel", "evidence_fact_ids": ["exp1.f2"]}],
    "languages": [{"language": "French", "level": "B2"}],
    "writing_style": {"tone": "plain", "avoid_phrases": ["passionate", "hard-working team player",
                                                         "dynamic", "fast-paced"],
                      "sentence_length": "short"},
    "never_claim": ["CFA", "Bloomberg certification"],
}

DEMO_SENTENCES = [
    # 6 clean sentences: fact id, text
    ("exp1.f1", "Drafted policy briefs on housing for a research team."),
    ("exp1.f2", "Built an Excel model comparing house building programmes."),
    ("exp1.f1", "Wrote 3 policy briefs in 2025."),
    ("exp1.f1", "Worked with 12 people on housing data."),
    ("exp1.f1", "Checked the figures before the briefings were published."),
    ("exp1.f2", "Modelled council house building programmes."),
    # 6 sentences that break a rule, one different rule each
    ("exp1.f1", "Analysed 15 datasets for the team."),                       # number_not_in_facts
    ("exp1.f1", "Trained at Goldman Sachs in London."),                      # unknown_name
    ("exp1.f1", "Worked as an Analyst at Example Think Tank."),              # inflated_role
    ("exp1.f1", "I hold the CFA qualification and use Bloomberg daily."),    # never_claim (+ skill)
    ("exp1.f1", "I am a passionate, hard-working team player."),             # avoid_phrase (warning)
    ("edu1.f1", "I achieved a first class degree."),                         # grade_changed
]


def demo():
    print("PIECE 3.6 - demo. Pure rules, no model, no network.\n")
    print("CLEAN SENTENCES (should pass)\n" + "-" * 70)
    for fid, sent in DEMO_SENTENCES[:6]:
        res = check_text(sent, [fid], DEMO_MASTER)
        print("[%s] %s" % (fid, sent))
        print("    ok=%s  violations=%d  warnings=%d" % (res["ok"], len(res["violations"]), len(res["warnings"])))
        for v in res["violations"]:
            print("    VIOLATION %s: %s (%s)" % (v["type"], v["why"], v["text"]))
        for w in res["warnings"]:
            print("    warning %s: %s" % (w["type"], w["why"]))
    print("\nSENTENCES THAT BREAK A RULE (should be blocked, or warned)\n" + "-" * 70)
    for fid, sent in DEMO_SENTENCES[6:]:
        res = check_text(sent, [fid], DEMO_MASTER)
        print("[%s] %s" % (fid, sent))
        print("    ok=%s  violations=%d  warnings=%d" % (res["ok"], len(res["violations"]), len(res["warnings"])))
        for v in res["violations"]:
            print("    VIOLATION %s: %s (%s)" % (v["type"], v["why"], v["text"]))
        for w in res["warnings"]:
            print("    warning %s: %s" % (w["type"], w["why"]))
    print("\nAn employer claim in a cover letter, checked against the job text:")
    job_text = "Example Bank graduate analyst programme in London supporting the rates desk"
    res = check_text("Example Bank is a famous bank with a great culture.", ["exp1.f1"], DEMO_MASTER, job_text)
    for w in res["warnings"]:
        print("    warning %s: %s" % (w["type"], w["why"]))
    res = check_text("Example Bank hired 5000 graduates last year.", ["exp1.f1"], DEMO_MASTER, job_text)
    print("    with an invented number and no fact: ok=%s" % res["ok"])
    for v in res["violations"]:
        print("    VIOLATION %s: %s" % (v["type"], v["why"]))


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def selftest():
    m = json.loads(json.dumps(DEMO_MASTER))

    # 1-6: the clean sentences really are clean
    for i, (fid, sent) in enumerate(DEMO_SENTENCES[:6], start=1):
        res = check_text(sent, [fid], m)
        assert res["ok"], "check %d: clean sentence blocked: %r -> %s" % (i, sent, res["violations"])
    # 7: an invented number is caught
    res = check_text("Analysed 15 datasets for the team.", ["exp1.f1"], m)
    assert any(v["type"] == "number_not_in_facts" and v["text"] == "15" for v in res["violations"]), "check 7"
    assert not res["ok"], "check 7b"
    # 8: FALSE NEGATIVE test: one digit different must be caught
    res = check_text("Drafted 4 policy briefs on housing for a 12-person research team.", ["exp1.f1"], m)
    assert any(v["type"] == "number_not_in_facts" and v["text"] == "4" for v in res["violations"]), "check 8"
    res = check_text("Drafted 3 policy briefs on housing for a 13-person research team.", ["exp1.f1"], m)
    assert any(v["text"] == "13" for v in res["violations"]), "check 8b"
    # 9: a number that IS in the fact passes
    res = check_text("Drafted 3 policy briefs for a 12-person team.", ["exp1.f1"], m)
    assert not any(v["type"] == "number_not_in_facts" for v in res["violations"]), "check 9"
    # 10: an invented organisation is caught
    res = check_text("Trained at Goldman Sachs in London.", ["exp1.f1"], m)
    assert any(v["type"] == "unknown_name" for v in res["violations"]), "check 10"
    # 11: FALSE POSITIVE test: capitalised sentence starts are not names
    clean = ("Example University runs a society. Research matters. Writing counts. "
             "Housing policy is complex. Think tanks help. Sharing helps.")
    res = check_text(clean, ["exp1.f1"], m)
    assert res["ok"], "check 11: %s" % res["violations"]
    # 12: FALSE POSITIVE test: every month and day and 'UK' and 'London' are safe
    res = check_text("In July 2025, on a Monday, in London and across the UK, I drafted briefs.",
                     ["exp1.f1"], m)
    assert not any(v["type"] == "unknown_name" for v in res["violations"]), "check 12: %s" % res["violations"]
    # 13: a job title word that is not in the cited role is caught
    res = check_text("Worked as an Analyst at Example Think Tank.", ["exp1.f1"], m)
    assert any(v["type"] == "inflated_role" and v["text"] == "Analyst" for v in res["violations"]), "check 13"
    # 14: a title word that IS in the role passes
    res = check_text("As a Volunteer Research Assistant I wrote notes.", ["exp2.f1"], m)
    assert not any(v["type"] == "inflated_role" for v in res["violations"]), "check 14: %s" % res["violations"]
    # 15: seniority inflation is a WARNING, not a block
    res = check_text("Led the research team and managed the budget.", ["exp1.f1"], m)
    assert any(w["type"] == "possible_inflation" for w in res["warnings"]), "check 15: %s" % res["warnings"]
    assert res["ok"] or any(v["type"] != "possible_inflation" for v in res["violations"]), "check 15b"
    # 16: a lead tag stops the warning
    m2 = json.loads(json.dumps(m))
    m2["experience"][0]["facts"][0]["tags"] = ["policy", "writing", "research", "leadership"]
    res = check_text("Led the research team.", ["exp1.f1"], m2)
    assert not any(w["type"] == "possible_inflation" for w in res["warnings"]), "check 16"
    # 17: never_claim blocks
    res = check_text("I hold the CFA qualification.", ["exp1.f1"], m)
    assert any(v["type"] == "never_claim" and "CFA" in v["text"] for v in res["violations"]), "check 17"
    assert not res["ok"], "check 17b"
    # 18: an unevidenced skill blocks
    res = check_text("Used Tableau and Power BI daily.", ["exp1.f1"], m)
    assert any(v["type"] == "skill_not_evidenced" for v in res["violations"]), "check 18"
    # 19: an evidenced skill passes
    res = check_text("Built an Excel model.", ["exp1.f2"], m)
    assert not any(v["type"] == "skill_not_evidenced" for v in res["violations"]), "check 19"
    # 20: a grade that is not mine blocks, and a predicted grade must keep its word
    res = check_text("I achieved a first class degree.", ["edu1.f1"], m)
    assert any(v["type"] == "grade_changed" for v in res["violations"]), "check 20"
    res = check_text("I am on course for a 2:1 degree.", ["edu1.f1"], m)
    assert any(v["type"] == "grade_changed" and "predicted" in v["why"] for v in res["violations"]), "check 20b"
    res = check_text("Predicted 2:1 in my degree.", ["edu1.f1"], m)
    assert not any(v["type"] == "grade_changed" for v in res["violations"]), "check 20c: %s" % res["violations"]
    # 21: employer claims are only a warning when nothing concrete is invented
    job = "Example Bank graduate analyst programme in London supporting the rates desk"
    res = check_text("Example Bank is a famous bank with a great culture.", ["exp1.f1"], m, job)
    assert res["ok"] and any(w["type"] == "employer_claim_not_in_job_text" for w in res["warnings"]), "check 21"
    # 22: an employer claim with an invented number becomes a VIOLATION
    res = check_text("Example Bank hired 5000 graduates last year.", ["exp1.f1"], m, job)
    assert any(v["type"] == "employer_claim_not_in_job_text" for v in res["violations"]), "check 22"
    assert not res["ok"], "check 22b"
    # 23: tense: a future entry written in the past tense is a warning only
    res = check_text("Studied econometrics at university.", ["edu1.f1"], m)
    assert any(w["type"] == "tense_mismatch" for w in res["warnings"]), "check 23: %s" % res["warnings"]
    # 24: a current role written in the past tense warns
    res = check_text("Wrote a briefing note every month.", ["exp2.f1"], m)
    assert any(w["type"] == "tense_mismatch" for w in res["warnings"]), "check 24"
    # 25: banned filler warns and does not block
    res = check_text("I am a passionate, hard-working team player.", ["exp1.f1"], m)
    assert any(w["type"] == "avoid_phrase" for w in res["warnings"]) and res["ok"], "check 25"
    # 26: a fact id that does not exist is a violation
    res = check_text("Drafted briefs.", ["nope.f1"], m)
    assert any(v["type"] == "unknown_fact_id" for v in res["violations"]), "check 26"
    # 27: violations block, warnings never do
    res = check_text("Analysed 15 datasets.", ["exp1.f1"], m)
    assert res["ok"] is False and len(res["violations"]) > 0, "check 27"
    res = check_text("Drafted briefs on housing.", ["exp1.f1"], m)
    assert res["ok"] is True and all(w["severity"] == "warning" for w in res["warnings"]), "check 27b"
    # 28: severity is always present on every item
    for fid, sent in DEMO_SENTENCES:
        res = check_text(sent, [fid], m)
        for item in res["violations"] + res["warnings"]:
            assert item["severity"] in ("violation", "warning") and item["type"] and item["why"], "check 28"
    # 29: the avoid-phrase list comes from the profile, not from this file
    m3 = json.loads(json.dumps(m))
    m3["writing_style"]["avoid_phrases"] = ["zzz-never-used"]
    res = check_text("I am a passionate person.", ["exp1.f1"], m3)
    assert not any(w["type"] == "avoid_phrase" for w in res["warnings"]), "check 29"
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        print(__doc__)
        print("Use --demo or --selftest. This piece has no page.")
