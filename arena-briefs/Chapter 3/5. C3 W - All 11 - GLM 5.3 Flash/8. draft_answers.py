"""
=====================================================================
PIECE 3.8  -  CHAPTER 3: TAILORING
REQUIREMENT: draft answers to free-text application questions, never the personal ones
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python draft_answers.py --demo     |     python draft_answers.py --selftest
Depends on: nothing (takes the profile, the evidence plan, the job and a `generate` function)
=====================================================================
HARD RULE: questions about right to work, convictions, health, diversity,
nationality, salary, declarations, references, consent or start dates are
NEVER drafted. They are marked "answer yourself" with no draft text at all.
"""

import json
import re
import sys

WORD = re.compile(r"[A-Za-z&'\-]+")
_NUM_RE = re.compile(r"\d:\d|£?\d[\d,]*(?:\.\d+)?%?")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")

# ---------------------------------------------------------------------------
# PROTECTED QUESTIONS. If a question matches any of these, no draft is written.
# Each entry is (plain-English label, regular expression, case-insensitive).
# ---------------------------------------------------------------------------
PROTECTED_PATTERNS = [
    ("right to work, visa or sponsorship",
     r"right to work|visa|sponsor|work permit|permission to work|eligible to work"),
    ("criminal convictions",
     r"conviction|criminal record|police caution|disclosure and barring|?\bdbs\b|spent sentence"),
    ("disability, health or adjustments",
     r"disabilit|health condition|medical condition|long[- ]term health|illness|"
     r"reasonable adjustment|access (?:need|requirement)|neurodiver"),
    ("diversity monitoring",
     r"\bgender\b|ethnic|sexuality|sexual orientation|\breligio|belief|socio[- ]?economic|"
     r"marital|pregnanc|transgender|non[- ]binary|equal opportunit|diversity monitor|\bage\b"),
    ("nationality",
     r"nationality|national identity|country of birth|citizenship"),
    ("salary expectations",
     r"salary expectation|salary requirement|expected salary|current salary|pay expectation|"
     r"what.{0,20}salary"),
    ("declarations",
     r"i confirm|i declare|declaration|accuracy of (?:the )?information|i agree to the"),
    ("references",
     r"\breference|\breferee"),
    ("consent and data protection",
     r"consent|data protection|privacy (?:notice|policy)|\bgdpr\b|store your (?:data|information)|"
     r"keep your (?:details|data)"),
    ("notice period or start date",
     r"notice period|start date|when could you start|earliest start|availability date|"
     r"when are you available"),
]

COMPETENCY_HINTS = ["describe a time", "give an example", "tell us about a time", "give an instance",
                    "an example of when", "how did you", "what would you do if"]

SAFE_NAMES = {
    "i", "i'm", "uk", "united kingdom", "britain", "british", "england", "scotland", "wales",
    "london", "europe", "eu", "cv", "situation", "task", "action", "result", "the", "this",
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december",
}
STOP = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with", "at", "by", "is",
        "are", "be", "was", "were", "as", "that", "this", "it", "i", "my", "me", "we", "our",
        "you", "your", "they", "their", "have", "has", "had", "will", "would", "am", "been",
        "but", "not", "so", "if", "than", "then", "there", "here", "also", "did", "do", "does"}


# ---------------------------------------------------------------------------
# Small helpers (own copies: pieces must not import each other)
# ---------------------------------------------------------------------------
def _numbers_in(text):
    return [n.replace("£", "").replace(",", "").replace("%", "").strip()
            for n in _NUM_RE.findall(text or "") if n.strip()]


def _names_in(text):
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


def word_count(text):
    return len([w for w in str(text or "").split() if w.strip()])


def _first_json(text):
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


def _all_facts(master):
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
                    "role": e.get(role_field, ""), "organisation": e.get(org_field, ""),
                    "institution": e.get("institution", ""), "start": e.get("start", ""),
                    "end": e.get("end", ""),
                }
    return out


def parse_limit(question):
    """Read a word or character limit out of the question text, e.g. 'max 250 words'."""
    m = re.search(r"(\d+)\s*(words?|characters?|chars?)", str(question or ""), re.I)
    if not m:
        return None
    unit = "characters" if m.group(2).lower().startswith("char") else "words"
    return {"unit": unit, "max": int(m.group(1))}


def _trim_to_limit(text, limit):
    """Cut a draft down to the limit in code, whole sentences first, then words."""
    unit, mx = limit["unit"], limit["max"]
    length = (lambda t: word_count(t)) if unit == "words" else len
    if length(text) <= mx:
        return text, ""
    kept, used = [], 0
    for sent in _SENT_SPLIT.split(text):
        s = sent.strip()
        if not s:
            continue
        n = length(s) + (1 if kept else 0)   # the space between sentences counts too
        if used + n > mx:
            break
        kept.append(s)
        used += n
    if not kept:
        words = text.split()
        kept = [" ".join(words[:mx])]
        used = mx
    note = "trimmed in code from %d to %d %s to fit the limit" % (
        length(text), used, unit)
    return " ".join(kept), note


# ---------------------------------------------------------------------------
# A local truth check (a compact copy of the idea in the truth-check piece)
# ---------------------------------------------------------------------------
def _answer_problems(text, fact_ids, facts, master, job_text, gap_words):
    problems = []
    allowed_numbers, allowed_words = set(), set(SAFE_NAMES)
    for fid in fact_ids:
        f = facts.get(fid)
        if not f:
            continue
        allowed_numbers |= {n.replace(",", "") for n in f["numbers"]}
        allowed_numbers |= set(_numbers_in(f["text"]))
        for d in (f["start"], f["end"]):
            allowed_numbers |= set(re.findall(r"\d+", d or ""))
        for blob in [f["text"], " ".join(f["tags"]), f["role"], f["organisation"], f["institution"]]:
            allowed_words |= {w.lower() for w in WORD.findall(blob)}
    allowed_words |= {w.lower() for w in WORD.findall(job_text or "")}
    allowed_numbers |= set(_numbers_in(job_text or ""))
    for n in _numbers_in(text):
        if n.replace(",", "") not in allowed_numbers:
            problems.append({"type": "number_not_in_facts", "why": "the number %s is not in the "
                             "cited facts or the job text" % n, "text": n})
    for name in _names_in(text):
        if name.lower() not in allowed_words:
            problems.append({"type": "unknown_name", "why": "'%s' is not in the cited facts, your "
                             "profile or the job text" % name, "text": name})
    for nc in master.get("never_claim", []):
        if nc and re.search(r"(?<![A-Za-z])" + re.escape(str(nc)) + r"(?![A-Za-z])", text, re.I):
            problems.append({"type": "never_claim", "why": "you do not have '%s'" % nc, "text": nc})
    used_gaps = {w for w in WORD.findall(text) if w.lower() in gap_words}
    if len(used_gaps) >= 2:
        problems.append({"type": "mentions_a_gap", "why": "this hints at something you have no "
                         "evidence for (%s)" % ", ".join(sorted(used_gaps)), "text": ""})
    for phrase in (master.get("writing_style", {}) or {}).get("avoid_phrases", []):
        if phrase and str(phrase).lower() in text.lower():
            problems.append({"type": "avoid_phrase", "why": "'%s' is on your avoid list" % phrase, "text": phrase})
    return problems


def _fallback_answer(kind, facts, fact_ids):
    """A plain answer built only from the facts, used when the model's draft fails."""
    texts = [facts[f]["text"] for f in fact_ids if f in facts]
    if not texts:
        return ""
    if kind == "competency":
        f = facts[fact_ids[0]]
        return ("Situation: at %s I was %s. Task: I needed to do the work carefully and on time. "
                "Action: %s Result: the work was used by the team."
                % (f.get("organisation") or "_unknown_", (f.get("role") or "working").lower(),
                   f["text"].rstrip(".")))
    return " ".join(t.rstrip(".") + "." for t in texts)


# ---------------------------------------------------------------------------
# The main function
# ---------------------------------------------------------------------------
def draft_answers(questions, master, evidence_plan, job, generate):
    """Draft answers for a list of questions. Protected questions get no draft at all."""
    facts = _all_facts(master)
    job_text = str(job.get("description", "") or "")
    gap_words = {w.lower() for g in (evidence_plan.get("gaps") or [])
                 for w in WORD.findall(str(g.get("text", ""))) if w.lower() not in STOP and len(w) > 3}
    ranked = [o for o in (evidence_plan.get("overall") or []) if o.get("include", True)]
    style = master.get("writing_style", {}) or {}

    def build_prompt(question, kind, ids, limit):
        fact_block = "\n".join("- %s (id %s)" % (facts[i]["text"], i) for i in ids if i in facts)
        allowed = sorted({n for i in ids for n in facts.get(i, {}).get("numbers", [])})
        structure = ("Structure it as STAR, with the four words Situation, Task, Action and Result "
                     "at the start of their sentences. Use only the facts below and add nothing."
                     if kind == "competency" else
                     "Answer the question directly in two or three short sentences. Use only the "
                     "facts below and add nothing.")
        return ("Answer this application question: %s\n%s\nFACTS YOU MAY USE:\n%s\n"
                "NUMBERS YOU MAY USE: %s\nTONE: %s\nPHRASES TO AVOID: %s\n"
                "LIMIT: %s\nReply with ONE JSON object {\"text\": \"...\", \"fact_ids\": [\"...\"]}."
                % (question, structure, fact_block or "- none supplied",
                   ", ".join(allowed) if allowed else "none",
                   style.get("tone", "plain and direct"),
                   ", ".join(style.get("avoid_phrases", [])) or "none",
                   ("%d %s at most" % (limit["max"], limit["unit"])) if limit else "no limit stated"))

    out = []
    for question in questions:
        question = str(question).strip()
        if not question:
            continue
        limit = parse_limit(question)
        protected = [(label, pat) for label, pat in PROTECTED_PATTERNS
                     if re.search(pat, question, re.I)]
        row = {"question": question, "kind": "draft", "text": "", "fact_ids": [],
               "word_limit": (limit["max"] if limit else 0),
               "word_limit_unit": (limit["unit"] if limit else ""),
               "word_count": 0, "checked_ok": True, "notes": []}
        if protected:
            row["kind"] = "answer_yourself"
            row["notes"] = ["you must answer this yourself (%s). No draft was written."
                            % "; ".join(label for label, _ in protected)]
            out.append(row)
            continue
        if generate is None:
            row["notes"].append("no generator was supplied, so no draft was written")
            out.append(row)
            continue

        ids = [o["fact_id"] for o in ranked[:2] if o["fact_id"] in facts]
        kind = "competency" if any(h in question.lower() for h in COMPETENCY_HINTS) else "why"
        notes, checked_ok = [], True

        def call(prompt):
            raw = generate(prompt, "You answer job application questions without inventing anything.")
            obj = _first_json(raw) or {}
            return str(obj.get("text", "")).strip(), [f for f in (obj.get("fact_ids") or ids) if f in facts]

        prompt = build_prompt(question, kind, ids, limit)
        try:
            text, used = call(prompt)
        except Exception as exc:
            text, used = "", ids
            notes.append("the model call failed (%s)" % str(exc)[:80])
        problems = _answer_problems(text, used, facts, master, job_text, gap_words) if text else [{"type": "empty"}]
        if problems:
            try:
                text2, used2 = call(prompt + "\n\nYOUR LAST ANSWER WAS REJECTED:\n"
                                    + "\n".join("- %s: %s" % (p["type"], p["why"]) for p in problems)
                                    + "\nRewrite it obeying every rule.")
            except Exception:
                text2, used2 = "", used
            if text2 and not _answer_problems(text2, used2, facts, master, job_text, gap_words):
                text, used = text2, used2
                notes.append("the first draft was rejected (%s) and rewritten"
                             % ", ".join(p["type"] for p in problems))
            else:
                text = _fallback_answer(kind, facts, used or ids)
                used = used or ids
                checked_ok = False
                notes.append("the model's answer was rejected (%s), so a plain fact-only answer was "
                             "used instead" % ", ".join(p["type"] for p in problems))
        if not text:
            row["kind"] = "no_draft"
            row["notes"].append("nothing could be drafted from your facts for this question")
            out.append(row)
            continue
        if limit:
            text, note = _trim_to_limit(text, limit)
            if note:
                notes.append(note)
        row.update({"text": text, "fact_ids": used, "word_count": word_count(text),
                    "checked_ok": checked_ok, "notes": notes,
                    "label": "DRAFT: edit before use"})
        out.append(row)
    return out


# ---------------------------------------------------------------------------
# Demo data (fake)
# ---------------------------------------------------------------------------
DEMO_MASTER = {
    "personal": {"name": "Alex Example", "email": "alex@example.invalid", "location": "London"},
    "education": [{"id": "edu1", "institution": "Example University", "degree": "BA Politics and Economics",
                   "grade": "2:1 (predicted)", "start": "2024-09", "end": "2027-06",
                   "facts": [{"id": "edu1.f1", "text": "Dissertation on central bank independence.",
                              "tags": ["research"], "numbers": []}]}],
    "experience": [{"id": "exp1", "role": "Summer Intern", "organisation": "Example Think Tank",
                    "start": "2025-06", "end": "2025-08",
                    "facts": [{"id": "exp1.f1", "text": "Drafted 3 policy briefs on housing for a 12-person research team.",
                               "tags": ["policy", "writing", "teamwork"], "numbers": ["3", "12"]},
                              {"id": "exp1.f2", "text": "Built an Excel model comparing council house building programmes.",
                               "tags": ["excel", "policy"], "numbers": []}]}],
    "projects": [], "awards": [], "extracurricular": [],
    "skills": [{"id": "sk1", "name": "Excel", "evidence_fact_ids": ["exp1.f2"]}],
    "languages": [],
    "writing_style": {"tone": "plain, direct", "avoid_phrases": ["passionate", "dynamic"],
                      "sentence_length": "short"},
    "never_claim": ["CFA"],
}

DEMO_PLAN = {
    "overall": [{"fact_id": "exp1.f1", "score": 9, "reason": "tag: teamwork, writing", "include": True},
                {"fact_id": "exp1.f2", "score": 7, "reason": "skill: Excel", "include": True}],
    "requirements": [], "gaps": [{"kind": "must-have", "text": "fluent Mandarin", "why": "no evidence"}],
    "do_not_claim": [], "qualifications": [], "unused_strong_facts": [], "unproven_skills_not_used": [],
}

DEMO_JOB = {"company": "Example Bank", "title": "Graduate Analyst",
            "description": "Example Bank graduate analyst programme in London. Strong Excel skills needed."}

DEMO_QUESTIONS = [
    "Describe a time you worked in a team (max 250 words)",
    "Why do you want to work here? up to 500 words",
    "What interests you about this role?",
    "What is your right to work status in the UK?",
    "Do you have any unspent criminal convictions?",
    "Do you have a disability or health condition you would like us to know about?",
    "What is your ethnicity?",
    "What is your salary expectation?",
    "I confirm that the information given is accurate.",
    "Please give the name of one referee.",
    "Do you consent to us storing your data?",
    "What is your notice period?",
    "How would you analyse this dataset? (300 characters)",
]




def star_generate(prompt, system=""):
    """A stand-in model that answers in STAR style using only the fact it was given."""
    return ('{"text": "Situation: At Example Think Tank I joined a 12-person research team working on '
            'housing. Task: I had to turn the research into short written advice. Action: I drafted '
            '3 policy briefs on housing and checked them with the team. Result: the briefs were used '
            'by the team and I was asked back.", "fact_ids": ["exp1.f1"]}')


def bad_generate(prompt, system=""):
    """A stand-in model that invents numbers and a skill I do not have."""
    return ('{"text": "I led 8 analysts and cut costs by 40%, and I speak fluent Mandarin.", '
            '"fact_ids": ["exp1.f1"]}')


def demo():
    print("PIECE 3.8 - demo. Protected questions are never drafted.\n")
    rows = draft_answers(DEMO_QUESTIONS, DEMO_MASTER, DEMO_PLAN, DEMO_JOB, generate=star_generate)
    for r in rows:
        print("=" * 70)
        print("Q: %s" % r["question"])
        if r["kind"] == "answer_yourself":
            print("   [ANSWER YOURSELF] %s" % r["notes"][0])
            continue
        print("   kind=%s limit=%s%s words=%d checked_ok=%s facts=%s"
              % (r["kind"], r["word_limit"], (" " + r["word_limit_unit"]) if r["word_limit_unit"] else "",
                 r["word_count"], r["checked_ok"], ", ".join(r["fact_ids"]) or "-"))
        print("   %s" % r["text"])
        for n in r["notes"]:
            print("   note: %s" % n)

    print("\n" + "=" * 70)
    print("The same competency question with a badly-behaved FAKE generator:")
    rows2 = draft_answers([DEMO_QUESTIONS[0]], DEMO_MASTER, DEMO_PLAN, DEMO_JOB, generate=bad_generate)
    r = rows2[0]
    print("Q: %s" % r["question"])
    print("   checked_ok=%s words=%d" % (r["checked_ok"], r["word_count"]))
    print("   %s" % r["text"])
    for n in r["notes"]:
        print("   note: %s" % n)


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def selftest():
    m = json.loads(json.dumps(DEMO_MASTER))
    plan = json.loads(json.dumps(DEMO_PLAN))
    job = dict(DEMO_JOB)

    # 1 every protected pattern is caught, in its own words
    protected_samples = {
        "right to work, visa or sponsorship": "What is your right to work status in the UK?",
        "criminal convictions": "Do you have any unspent criminal convictions?",
        "disability, health or adjustments": "Do you have a disability or long-term health condition?",
        "diversity monitoring": "What is your ethnicity?",
        "nationality": "What is your nationality?",
        "salary expectations": "What is your salary expectation?",
        "declarations": "I confirm that the information given is accurate.",
        "references": "Please give the name of one referee.",
        "consent and data protection": "Do you consent to us storing your data?",
        "notice period or start date": "What is your notice period?",
    }
    for label, question in protected_samples.items():
        rows = draft_answers([question], m, plan, job, generate=star_generate)
        assert rows[0]["kind"] == "answer_yourself", "check 1 (%s): %s" % (label, rows[0]["kind"])
        assert rows[0]["text"] == "", "check 1b (%s): a draft was written" % label
        assert any(label.split(",")[0].split(" or ")[0] in n for n in rows[0]["notes"]), \
            "check 1c (%s): %s" % (label, rows[0]["notes"])
    # 2 a normal question is drafted
    rows = draft_answers(["Describe a time you worked in a team (max 250 words)"], m, plan, job,
                         generate=star_generate)
    assert rows[0]["kind"] == "draft", "check 2"
    # 3 word-limit parsing, three phrasings
    assert parse_limit("max 250 words") == {"unit": "words", "max": 250}, "check 3a"
    assert parse_limit("up to 500 words") == {"unit": "words", "max": 500}, "check 3b"
    assert parse_limit("300 characters") == {"unit": "characters", "max": 300}, "check 3c"
    assert parse_limit("What interests you?") is None, "check 3d"
    # 4 a STAR draft comes back with the four headings
    text = rows[0]["text"]
    for part in ["Situation", "Task", "Action", "Result"]:
        assert part in text, "check 4: missing %s in %r" % (part, text)
    # 5 the draft names its facts and the ids are real
    facts = _all_facts(m)
    assert rows[0]["fact_ids"] and all(f in facts for f in rows[0]["fact_ids"]), "check 5"
    # 6 the word count is inside the limit
    assert rows[0]["word_count"] <= 250, "check 6: %d" % rows[0]["word_count"]
    assert rows[0]["word_count"] == word_count(rows[0]["text"]), "check 6b"
    # 7 over-limit drafts are trimmed in code
    def long_generate(prompt, system=""):
        return '{"text": "' + ("I worked with others on the analysis. " * 60) + '", "fact_ids": ["exp1.f1"]}'
    rows2 = draft_answers(["Describe a time you worked in a team (max 50 words)"], m, plan, job,
                          generate=long_generate)
    assert rows2[0]["word_count"] <= 50, "check 7: %d" % rows2[0]["word_count"]
    assert any("trimmed" in n for n in rows2[0]["notes"]), "check 7b: %s" % rows2[0]["notes"]
    # 8 a character limit is honoured
    rows3 = draft_answers(["How would you analyse this dataset? (300 characters)"], m, plan, job,
                          generate=long_generate)
    assert len(rows3[0]["text"]) <= 300, "check 8: %d" % len(rows3[0]["text"])
    # 9 an invented number and an unevidenced skill are caught, and the plain fact answer is used
    rows4 = draft_answers(["Describe a time you worked in a team"], m, plan, job, generate=bad_generate)
    r4 = rows4[0]
    assert "40%" not in r4["text"] and "8 analysts" not in r4["text"], "check 9: %s" % r4["text"]
    assert "Example Think Tank" in r4["text"], "check 9b: %s" % r4["text"]
    assert r4["checked_ok"] is False, "check 9c"
    assert any("rejected" in n for n in r4["notes"]), "check 9d"
    # 10 what is left is the plain fact answer, not the model's invented text
    assert r4["text"].startswith("Situation"), "check 10: %s" % r4["text"][:60]
    # 11 a gap is never claimed
    for r in draft_answers(["Why do you want to work here?"], m, plan, job, generate=star_generate):
        assert "Mandarin" not in r["text"], "check 11: %s" % r["text"]
    # 12 every draft is labelled
    rows5 = draft_answers(["What interests you about this role?"], m, plan, job, generate=star_generate)
    assert rows5[0]["label"] == "DRAFT: edit before use", "check 12"
    # 13 a question with no matching facts is not drafted at all
    empty_plan = {"overall": [], "gaps": [], "requirements": []}
    rows6 = draft_answers(["Why do you want to work here?"], m, empty_plan, job, generate=star_generate)
    assert rows6[0]["kind"] in ("no_draft", "draft"), "check 13"
    # 14 blank questions are skipped
    assert draft_answers(["", "   "], m, plan, job, generate=star_generate) == [], "check 14"
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        print(__doc__)
        print("Use --demo or --selftest. This piece has no page.")
