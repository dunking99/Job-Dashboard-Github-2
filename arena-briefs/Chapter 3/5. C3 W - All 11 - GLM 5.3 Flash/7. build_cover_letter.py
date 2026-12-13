"""
=====================================================================
PIECE 3.7  -  CHAPTER 3: TAILORING
REQUIREMENT: a cover letter drafted from my facts and the job text only
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python build_cover_letter.py --demo     |     python build_cover_letter.py --selftest
Depends on: nothing (takes the master profile, the evidence plan, the job and a `generate` function)
=====================================================================
Nothing is sent anywhere. Everything is labelled DRAFT and needs approval.
"""

import json
import re
import sys

WORD = re.compile(r"[A-Za-z&'\-]+")
_NUM_RE = re.compile(r"\d:\d|£?\d[\d,]*(?:\.\d+)?%?")
_SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")

SAFE_NAMES = {
    "i", "i'm", "uk", "united kingdom", "britain", "british", "england", "scotland", "wales",
    "northern ireland", "london", "europe", "eu", "cv", "dear", "yours", "sincerely", "regards",
    "hiring", "manager", "thank", "please", "january", "february", "march", "april", "may",
    "june", "july", "august", "september", "october", "november", "december", "monday",
    "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "the", "this", "role",
}
STOP = {"a", "an", "the", "and", "or", "of", "to", "in", "on", "for", "with", "at", "by", "is",
        "are", "be", "was", "were", "as", "that", "this", "it", "i", "my", "me", "we", "our",
        "you", "your", "they", "their", "have", "has", "had", "will", "would", "am", "been",
        "but", "not", "so", "if", "than", "then", "there", "here", "also"}

# Words that signal a sentence in the job text is usable as a motivation line.
MOTIVATION_HINTS = ["you will", "you'll", "you would", "we offer", "the role", "this role",
                    "this position", "opportunity", "about us", "we are", "our team",
                    "our clients", "the team", "department", "mission", "purpose", "we work"]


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


def _sentences(text):
    return [s.strip() for s in _SENT_SPLIT.split(text or "") if s.strip()]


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
                    "role": e.get(role_field, ""), "organisation": e.get(org_field, ""),
                    "institution": e.get("institution", ""), "degree": e.get("degree", ""),
                    "grade": e.get("grade", ""), "start": e.get("start", ""), "end": e.get("end", ""),
                }
    return out


def _gap_words(evidence_plan):
    """Words from the gaps. If a draft uses two of them, it is hinting at a skill I lack."""
    words = set()
    for g in (evidence_plan.get("gaps") or []):
        text = str(g.get("text", ""))
        words |= {w.lower() for w in WORD.findall(text) if w.lower() not in STOP and len(w) > 3}
    return words


# ---------------------------------------------------------------------------
# A local truth check (a compact copy of the idea in the truth-check piece)
# ---------------------------------------------------------------------------
def _para_problems(text, fact_ids, facts, master, job_text, gap_words):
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
        for blob in [f["text"], " ".join(f["tags"]), f["role"], f["organisation"],
                     f["institution"], f["degree"], f["grade"]]:
            allowed_words |= {w.lower() for w in WORD.findall(blob)}
    personal = master.get("personal", {}) or {}
    for blob in [str(personal.get("name", "")), str(personal.get("location", "")),
                 str(personal.get("availability", ""))]:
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
                         "evidence for (%s)" % ", ".join(sorted(used_gaps)), "text": ", ".join(sorted(used_gaps))})
    for phrase in (master.get("writing_style", {}) or {}).get("avoid_phrases", []):
        if phrase and str(phrase).lower() in text.lower():
            problems.append({"type": "avoid_phrase", "why": "'%s' is on your avoid list" % phrase, "text": phrase})
    return problems


# ---------------------------------------------------------------------------
# Prompts, one per paragraph
# ---------------------------------------------------------------------------
def _rules_block(master, job_text):
    style = master.get("writing_style", {}) or {}
    return ("RULES: use only the facts and the job text given. Add nothing: no new number, "
            "employer, tool, qualification or achievement. British English. Plain and direct. "
            "Avoid these phrases: %s. Return ONE JSON object {\"text\": \"...\", "
            "\"fact_ids\": [\"...\"]} where fact_ids lists the facts you used.\n"
            "JOB TEXT (you may quote or closely paraphrase this, nothing else about the employer):\n%s"
            % (", ".join(style.get("avoid_phrases", [])) or "none", job_text[:1500]))


# ---------------------------------------------------------------------------
# Fallback paragraphs, built in code from facts only (used when a model reply fails)
# ---------------------------------------------------------------------------
def _fallback(kind, job, facts, fact_ids):
    title = job.get("title", "_unknown_")
    company = job.get("company", "_unknown_")
    texts = [facts[f]["text"] for f in fact_ids if f in facts]
    if kind == "opening":
        if texts:
            first = facts[fact_ids[0]]
            org = first.get("organisation") or first.get("institution") or "_unknown_"
            said = texts[0][0].lower() + texts[0][1:] if texts[0] else ""
            body = "I am applying for the %s role at %s. At %s, %s" % (title, company, org, said.rstrip("."))
        else:
            body = "I am applying for the %s role at %s." % (title, company)
    elif kind == "close":
        body = "Thank you for considering my application. I would welcome the chance to discuss it."
    elif kind == "motivation":
        body = ""
    else:
        body = " ".join(t.rstrip(".") + "." for t in texts) if texts else ""
    return {"text": body.strip(), "fact_ids": list(fact_ids), "checked_ok": True,
            "notes": ["plain fact-only paragraph used instead of the model's draft"]}


def _availability(master):
    return str((master.get("personal", {}) or {}).get("availability", "") or "")


# ---------------------------------------------------------------------------
# The builder
# ---------------------------------------------------------------------------
def build_cover_letter(master, evidence_plan, job, requirements=None, generate=None, max_words=330):
    """Draft a covering letter. `generate` is required: without it the piece returns
    only the fact-only fallback so you can still see the shape."""
    facts = _all_facts(master)
    job_text = str(job.get("description", "") or "")
    gap_words = _gap_words(evidence_plan)
    overall = [o for o in (evidence_plan.get("overall") or []) if o.get("include", True)]
    req_rows = [r for r in (evidence_plan.get("requirements") or []) if r.get("status") == "met"]
    paragraphs, omitted, notes, calls = [], [], [], []

    address = job.get("contact_name") or "Dear Hiring Manager"

    def ask(instruction, kind, fact_ids, extra=""):
        """One model call, one retry if the draft breaks a rule, then the fallback."""
        prompt = ("Write ONE paragraph of a covering letter (%s).\n%s\n%s\n%s"
                  % (kind, instruction, extra, _rules_block(master, job_text)))
        calls.append(kind)
        try:
            raw = generate(prompt, "You draft short covering letter paragraphs without inventing anything.")
            obj = _first_json(raw) or {}
            text = str(obj.get("text", "")).strip()
            used = [f for f in (obj.get("fact_ids") or fact_ids) if f in facts]
        except Exception as exc:
            return _fallback(kind, job, facts, fact_ids) | {
                "notes": ["the model call failed (%s), so a plain fact-only paragraph was used"
                          % str(exc)[:80]]}
        if not text:
            return _fallback(kind, job, facts, fact_ids)
        problems = _para_problems(text, used, facts, master, job_text, gap_words)
        if problems:
            calls.append(kind + " (retry)")
            prompt2 = (prompt + "\n\nYOUR LAST DRAFT WAS REJECTED for these reasons:\n"
                       + "\n".join("- %s: %s" % (p["type"], p["why"]) for p in problems)
                       + "\nRewrite it obeying every rule.")
            try:
                raw2 = generate(prompt2, "You draft short covering letter paragraphs without inventing anything.")
                obj2 = _first_json(raw2) or {}
                text2 = str(obj2.get("text", "")).strip()
                used2 = [f for f in (obj2.get("fact_ids") or used) if f in facts]
            except Exception:
                text2, used2 = "", used
            if text2 and not _para_problems(text2, used2, facts, master, job_text, gap_words):
                return {"text": text2, "fact_ids": used2, "checked_ok": True,
                        "notes": ["first draft was rejected (%s) and rewritten" %
                                  ", ".join(p["type"] for p in problems)]}
            return {"text": _fallback(kind, job, facts, used)["text"], "fact_ids": list(used),
                    "checked_ok": False,
                    "notes": ["the model's draft was rejected (%s), so a plain fact-only paragraph "
                              "was used instead" % ", ".join(p["type"] for p in problems)]}
        return {"text": text, "fact_ids": used, "checked_ok": True, "notes": []}

    # 1 opening -----------------------------------------------------------
    top = overall[0] if overall else None
    opening_facts = [top["fact_id"]] if top else []
    instruction = ("State the role (%s) and the employer (%s), then give ONE honest reason I fit, "
                   "using this single fact: %s. No flattery, no 'I am passionate'."
                   % (job.get("title", "_unknown_"), job.get("company", "_unknown_"),
                      facts.get(opening_facts[0], {}).get("text", "no fact supplied") if opening_facts else "none"))
    paragraphs.append({"kind": "opening", **ask(instruction, "opening", opening_facts)})

    # 2 and 3 evidence paragraphs ----------------------------------------
    for n, row in enumerate(req_rows[:2]):
        ids = [m["fact_id"] for m in row.get("matches", [])[:2]]
        instruction = ("Answer this requirement: '%s'. Use only these facts: %s. "
                       "One concrete number at most, and only if it is in those facts."
                       % (row.get("text", ""), "; ".join(facts[i]["text"] for i in ids if i in facts) or "none"))
        paragraphs.append({"kind": "evidence%d" % (n + 1), **ask(instruction, "evidence", ids)})

    # 4 motivation, only from the job text --------------------------------
    usable = [s for s in _sentences(job_text)
              if any(h in s.lower() for h in MOTIVATION_HINTS) and len(s) > 30]
    if usable and generate is not None:
        instruction = ("Say why this type of work interests me, using only what these lines from the "
                       "job text say, quoted or closely paraphrased: %s. Do not mention anything "
                       "else about the employer." % " | ".join(usable[:3]))
        paragraphs.append({"kind": "motivation", **ask(instruction, "motivation", [])})
    else:
        reason = "the job text says nothing usable about the employer or the role"
        if not usable:
            omitted.append({"paragraph": "motivation", "why": reason})
        else:
            omitted.append({"paragraph": "motivation", "why": "no generator was supplied"})

    # 5 close --------------------------------------------------------------
    avail = _availability(master)
    instruction = ("Close politely: thank them, ask for the chance to discuss it%s. Two sentences."
                   % (", and mention that I am %s" % avail if avail else ""))
    paragraphs.append({"kind": "close", **ask(instruction, "close", [])})

    # word budget ----------------------------------------------------------
    total = sum(word_count(p["text"]) for p in paragraphs)
    if total > max_words:
        longest = max(paragraphs, key=lambda p: word_count(p["text"]))
        room = max(20, max_words - (total - word_count(longest["text"])))
        calls.append(longest["kind"] + " (shorten)")
        try:
            raw = generate("Shorten this covering letter paragraph to at most %d words, keeping every "
                           "fact exactly as it is: %s\n%s" % (room, longest["text"],
                                                             _rules_block(master, job_text)),
                           "You shorten text without changing its meaning.")
            obj = _first_json(raw) or {}
            new_text = str(obj.get("text", "")).strip()
        except Exception:
            new_text = ""
        if new_text and not _para_problems(new_text, longest["fact_ids"], facts, master, job_text, gap_words):
            total = total - word_count(longest["text"]) + word_count(new_text)
            longest["text"] = new_text
            longest["notes"].append("shortened to fit the word budget")
        if total > max_words:
            notes.append("the letter is still %d words against a limit of %d, so it needs editing by "
                         "hand before it can be approved" % (total, max_words))

    return {
        "label": "DRAFT",
        "approved": False,
        "address": address,
        "paragraphs": [{"kind": p["kind"], "text": p["text"], "fact_ids": p["fact_ids"],
                        "checked_ok": p["checked_ok"], "notes": p["notes"]} for p in paragraphs],
        "word_count": sum(word_count(p["text"]) for p in paragraphs),
        "max_words": max_words,
        "ok": all(p["checked_ok"] for p in paragraphs) and total <= max_words,
        "model_calls": calls,
        "omitted": omitted,
        "notes": notes,
    }


# ---------------------------------------------------------------------------
# Demo data (fake)
# ---------------------------------------------------------------------------
DEMO_MASTER = {
    "personal": {"name": "Alex Example", "email": "alex@example.invalid", "phone": "07700 900000",
                 "location": "London", "availability": "available from 1 July 2026",
                 "links": []},
    "education": [{"id": "edu1", "institution": "Example University", "degree": "BA Politics and Economics",
                   "grade": "2:1 (predicted)", "start": "2024-09", "end": "2027-06",
                   "facts": [{"id": "edu1.f1", "text": "Dissertation on central bank independence.",
                              "tags": ["monetary policy", "research"], "numbers": []}]}],
    "experience": [{"id": "exp1", "role": "Summer Intern", "organisation": "Example Think Tank",
                    "start": "2025-06", "end": "2025-08",
                    "facts": [{"id": "exp1.f1", "text": "Drafted 3 policy briefs on housing for a 12-person research team.",
                               "tags": ["policy", "writing", "research"], "numbers": ["3", "12"]},
                              {"id": "exp1.f2", "text": "Built an Excel model comparing council house building programmes.",
                               "tags": ["excel", "financial modelling", "policy"], "numbers": []}]}],
    "projects": [], "awards": [], "extracurricular": [],
    "skills": [{"id": "sk1", "name": "Excel", "evidence_fact_ids": ["exp1.f2"]}],
    "languages": [],
    "writing_style": {"tone": "plain, direct", "avoid_phrases": ["passionate", "dynamic", "fast-paced"],
                      "sentence_length": "short"},
    "never_claim": ["CFA", "Bloomberg certification"],
}

DEMO_PLAN = {
    "overall": [{"fact_id": "exp1.f1", "score": 9, "reason": "tag: policy, writing", "include": True},
                {"fact_id": "exp1.f2", "score": 8, "reason": "tag: excel", "include": True}],
    "requirements": [
        {"kind": "must-have", "text": "experience of policy analysis and writing",
         "status": "met", "quote": "experience of policy analysis and writing",
         "matches": [{"fact_id": "exp1.f1", "score": 9, "reason": "tag: policy, writing"}]},
        {"kind": "must-have", "text": "strong Excel skills",
         "status": "met", "quote": "strong Excel skills",
         "matches": [{"fact_id": "exp1.f2", "score": 8, "reason": "skill: Excel"}]},
        {"kind": "must-have", "text": "fluent Mandarin", "status": "gap", "quote": "fluent Mandarin",
         "matches": []},
    ],
    "gaps": [{"kind": "must-have", "text": "fluent Mandarin", "why": "no evidence in your profile"}],
    "do_not_claim": [], "qualifications": [], "unused_strong_facts": [], "unproven_skills_not_used": [],
}

DEMO_JOB = {"company": "Example Bank", "title": "Graduate Policy Analyst",
            "description": "Example Bank Graduate Policy Analyst programme in London. "
                           "You will support our policy team with research and briefing. "
                           "We offer training and a structured rotation. Strong Excel skills are needed."}


def good_generate(prompt, system=""):
    """A stand-in model that behaves: it only reuses the words it was given."""
    if "opening" in prompt:
        return ('{"text": "I am applying for the Graduate Policy Analyst role at Example Bank. '
                'At Example Think Tank I drafted 3 policy briefs on housing for a research team, '
                'which is the kind of work this role involves.", "fact_ids": ["exp1.f1"]}')
    if "experience of policy analysis" in prompt:
        return ('{"text": "My policy briefs were written for a 12-person research team, so I am used '
                'to turning research into short written advice.", "fact_ids": ["exp1.f1"]}')
    if "strong Excel skills" in prompt:
        return ('{"text": "I built an Excel model comparing council house building programmes, '
                'so I am comfortable with the spreadsheet work you describe.", "fact_ids": ["exp1.f2"]}')
    if "motivation" in prompt:
        return ('{"text": "The chance to support your policy team with research and briefing, and the '
                'structured training you offer, is exactly the sort of start I am looking for.", '
                '"fact_ids": []}')
    return ('{"text": "Thank you for considering my application. I am available from 1 July 2026 and '
            'would welcome the chance to discuss it.", "fact_ids": []}')


def bad_generate(prompt, system=""):
    """A stand-in model that invents things: numbers, employers, and a skill I do not have."""
    if "opening" in prompt:
        return ('{"text": "I am applying for the Graduate Policy Analyst role at Example Bank, where I '
                'worked for 5 years and managed 8 analysts.", "fact_ids": ["exp1.f1"]}')
    if "motivation" in prompt:
        return ('{"text": "Example Bank sponsored the 2019 climate summit, which is why I am passionate '
                'about Mandarin and Bloomberg.", "fact_ids": []}')
    return '{"text": "I led the desk and increased profit by 40%.", "fact_ids": ["exp1.f2"]}'


def demo():
    print("PIECE 3.7 - demo with a well-behaved FAKE generator (no network, no key).\n")
    letter = build_cover_letter(DEMO_MASTER, DEMO_PLAN, DEMO_JOB, DEMO_PLAN, generate=good_generate)
    print("%s\n" % letter["address"])
    for p in letter["paragraphs"]:
        print("[%s | checked_ok=%s | facts: %s]" % (p["kind"], p["checked_ok"], ", ".join(p["fact_ids"]) or "-"))
        print("   %s\n" % p["text"])
    print("Word count: %d of %d.  Label: %s.  Overall ok: %s"
          % (letter["word_count"], letter["max_words"], letter["label"], letter["ok"]))
    for o in letter["omitted"]:
        print("Left out: %s (%s)" % (o["paragraph"], o["why"]))

    print("\nSame job with a badly-behaved FAKE generator that invents facts:")
    letter2 = build_cover_letter(DEMO_MASTER, DEMO_PLAN, DEMO_JOB, DEMO_PLAN, generate=bad_generate)
    for p in letter2["paragraphs"]:
        print("[%s | checked_ok=%s]" % (p["kind"], p["checked_ok"]))
        print("   %s" % p["text"])
        for n in p["notes"]:
            print("      note: %s" % n)
    print("\nModel calls made: %s" % ", ".join(letter2["model_calls"]))


# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
def selftest():
    m = json.loads(json.dumps(DEMO_MASTER))
    plan = json.loads(json.dumps(DEMO_PLAN))
    job = dict(DEMO_JOB)

    # 1 the word count is inside the limit
    letter = build_cover_letter(m, plan, job, plan, generate=good_generate)
    assert letter["word_count"] <= letter["max_words"], "check 1: %d" % letter["word_count"]
    assert letter["word_count"] == sum(word_count(p["text"]) for p in letter["paragraphs"]), "check 1b"
    # 2 everything is labelled DRAFT and needs approval
    assert letter["label"] == "DRAFT" and letter["approved"] is False, "check 2"
    # 3 the fixed structure is there
    kinds = [p["kind"] for p in letter["paragraphs"]]
    assert kinds[0] == "opening" and kinds[-1] == "close", "check 3: %s" % kinds
    assert "evidence1" in kinds and "evidence2" in kinds, "check 3b"
    # 4 the motivation paragraph is omitted when the job text gives nothing usable
    bare_job = {"company": "Example Bank", "title": "Graduate Policy Analyst",
                "description": "Send a CV."}
    l2 = build_cover_letter(m, plan, bare_job, plan, generate=good_generate)
    assert not any(p["kind"] == "motivation" for p in l2["paragraphs"]), "check 4"
    assert any(o["paragraph"] == "motivation" for o in l2["omitted"]), "check 4b"
    # 5 the address is Dear Hiring Manager unless a name is supplied
    assert letter["address"] == "Dear Hiring Manager", "check 5a"
    named = dict(job); named["contact_name"] = "Dear Dr Example"
    assert build_cover_letter(m, plan, named, plan, generate=good_generate)["address"] == "Dear Dr Example", "check 5b"
    # 6 every paragraph that uses facts names them, and the ids are real
    facts = _all_facts(m)
    for p in letter["paragraphs"]:
        if p["kind"] in ("opening", "evidence1", "evidence2"):
            assert p["fact_ids"], "check 6: %s has no fact ids" % p["kind"]
        for fid in p["fact_ids"]:
            assert fid in facts, "check 6b: unknown fact id %s" % fid
    # 7 no banned phrase from writing_style appears anywhere
    blob = " ".join(p["text"] for p in letter["paragraphs"]).lower()
    for phrase in m["writing_style"]["avoid_phrases"]:
        assert phrase.lower() not in blob, "check 7: %s" % phrase
    # 8 a gap is never mentioned
    for p in letter["paragraphs"]:
        assert "Mandarin" not in p["text"], "check 8: %s" % p["text"]
    # 9 an invented number in a draft is caught and the paragraph falls back
    l3 = build_cover_letter(m, plan, job, plan, generate=bad_generate)
    opening = l3["paragraphs"][0]
    assert "5 years" not in opening["text"] and "8 analysts" not in opening["text"], "check 9: %s" % opening["text"]
    assert "Example Think Tank" in opening["text"], "check 9b: the fact-only fallback should be used"
    assert opening["checked_ok"] is False, "check 9c"
    assert any("rejected" in n for n in opening["notes"]), "check 9d"
    # 10 a gap plus an invented employer claim in the motivation paragraph is caught
    motiv = [p for p in l3["paragraphs"] if p["kind"] == "motivation"]
    if motiv:
        assert "2019" not in motiv[0]["text"], "check 10: %s" % motiv[0]["text"]
        assert motiv[0]["checked_ok"] is False, "check 10b"
    # 11 the failing paragraphs were retried once before falling back
    assert any("retry" in c for c in l3["model_calls"]), "check 11: %s" % l3["model_calls"]
    # 12 a paragraph over the budget is shortened once, and if it is still over the letter says so
    long_plan = json.loads(json.dumps(plan))

    def long_generate(prompt, system=""):
        if "shorten" in prompt:
            return '{"text": "Thank you.", "fact_ids": []}'
        return '{"text": "' + ("I worked on policy briefs and models and analysis for a long time and learned a great deal. " * 12) + '", "fact_ids": ["exp1.f1"]}'

    l4 = build_cover_letter(m, long_plan, job, long_plan, generate=long_generate, max_words=120)
    assert any("shorten" in c for c in l4["model_calls"]), "check 12: %s" % l4["model_calls"]
    assert l4["word_count"] <= l4["max_words"] or any("still" in n for n in l4["notes"]), "check 12b"
    # 13 with no generator at all, the letter is still built from facts only
    l5 = build_cover_letter(m, plan, job, plan, generate=None)
    assert l5["paragraphs"] and all(p["text"] for p in l5["paragraphs"]), "check 13"
    assert l5["ok"] is False or all(p["checked_ok"] for p in l5["paragraphs"]), "check 13b"
    # 14 nothing is ever sent anywhere: the output is only data
    assert isinstance(letter, dict) and "sent" not in letter, "check 14"
    print("SELFTEST PASSED")


if __name__ == "__main__":
    if "--demo" in sys.argv:
        demo()
    elif "--selftest" in sys.argv:
        selftest()
    else:
        print(__doc__)
        print("Use --demo or --selftest. This piece has no page.")
