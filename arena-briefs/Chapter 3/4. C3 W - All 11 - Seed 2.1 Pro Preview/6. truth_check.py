"""
=====================================================================
PIECE 3.6  -  CHAPTER 3: Tailoring
REQUIREMENT: Check generated text against my facts; block invented claims.
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python truth_check.py --demo     |     python truth_check.py --selftest
Depends on: nothing (pure rules; takes text, fact_ids, master, optional job_text)
=====================================================================
"""
from __future__ import annotations
import re, json, argparse, copy
from typing import Optional

# ---------- Safe list (capitalised terms that are always OK) ----------
SAFE_NAMES_LOWER = {
    # days/months
    "monday","tuesday","wednesday","thursday","friday","saturday","sunday",
    "january","february","march","april","may","june","july","august",
    "september","october","november","december",
    "jan","feb","mar","apr","jun","jul","aug","sep","sept","oct","nov","dec",
    # geography / common
    "uk","united kingdom","london","england","scotland","wales","northern ireland",
    "europe","eu","us","usa","united states","america",
    # job-title words that are generic (but role/title check handles inflation separately)
    "graduate","intern","internship","scheme","programme","program","role","team",
    # generic academic
    "university","college","school","bachelor","master","phd","degree","dissertation",
    # very common words that can be capitalised mid-sentence
    "i","me","my","we","our","you","your","they","them","their","it","its",
    "section","chapter","figure","table","appendix",
    # common document words
    "cv","cover letter","application","interview","assessment centre",
    # languages
    "english","french","german","spanish","mandarin","chinese","japanese",
}

# Known skills and tools (same list idea as 3.3; kept here standalone)
KNOWN_SKILLS = [
    "Excel", "Python", "SQL", "VBA", "R", "Stata", "Bloomberg", "financial modelling",
    "PowerPoint", "Word", "Tableau", "econometrics", "regression", "DCF",
    "valuation", "M&A", "accounting", "budgeting", "forecasting",
    "stakeholder management", "policy analysis", "leadership", "teamwork",
    "communication", "presentation", "research", "analysis", "project management",
]
SKILLS_LOWER = {s.lower() for s in KNOWN_SKILLS}

SENIORITY_WORDS = {"led","managed","headed","oversaw","founded","set up","launched","directed","led to"}
INFLATED_TITLES = {"analyst","associate","president","head","director","lead","chief","vp","vice president",
                   "manager","principal","officer"}

GRADE_PATTERNS = [
    ("first class", re.compile(r"\bfirst[\-\s]?class\b", re.I)),
    ("2:1", re.compile(r"\b2:?1\b")),
    ("2:2", re.compile(r"\b2:?2\b")),
    ("masters", re.compile(r"\bmaster'?s?\b|\bm\.?sc\b|\bm\.?a\b", re.I)),
    ("phd", re.compile(r"\bphd\b|\bdoctorate\b", re.I)),
]

BANNED_FILLER_DEFAULTS = ["passionate", "hard-working", "hard working", "dynamic",
                          "fast-paced environment", "fast paced environment",
                          "team player", "results-driven", "results driven",
                          "proactive", "self-motivated", "self motivated"]

# Regexes
NUMBER_RE = re.compile(r"(\d[\d,]*(?:\.\d+)?%?|\d+:\d+|\b\d{4}\b)")
CURRENCY_RE = re.compile(r"[£$€]\s?\d[\d,]*", re.I)
PERCENT_RE = re.compile(r"\d+(?:\.\d+)?%")
# A capitalised word/phrase: start of sentence, or CamelCase within
CAPSEQ_RE = re.compile(r"[A-Z][a-zA-Z]+(?:\s+[A-Z][a-zA-Z]+)*")
# But ignore sentence-start capitalised words that are followed by lowercase common ones
SENTENCE_START_SKIP = re.compile(r"^(?:I|We|You|He|She|They|It|This|That|These|Those|The|A|An|My|Our|Your|Their|His|Her|Its|There|Here|When|Where|While|Whilst|Although|However|Moreover|Furthermore|Additionally|In|On|At|By|For|With|From|To|As|But|Or|And|Not|No|If|Then|So|Because|Since|After|Before|During|Between|Over|Under|Within|Across|Through|About|Into|Onto|Upon|Per|Up|Down|Out|Off)$")


def _get_facts_index(master: dict) -> dict:
    """Build an id -> fact dict for easy lookup."""
    out = {}
    for sec in ("education","experience","projects","awards","extracurricular"):
        for e in master.get(sec, []) or []:
            if not isinstance(e, dict): continue
            org = e.get("organisation") or e.get("institution") or ""
            title = e.get("role") or e.get("degree") or ""
            grade = e.get("grade", "") or ""
            start = e.get("start","") or ""
            end = e.get("end","") or ""
            for f in e.get("facts", []) or []:
                if not isinstance(f, dict): continue
                out[f.get("id","")] = {
                    "id": f.get("id",""),
                    "text": f.get("text","") or "",
                    "tags": [t.lower() for t in (f.get("tags", []) or [])],
                    "numbers": [str(n) for n in (f.get("numbers", []) or [])],
                    "section": sec,
                    "entry_id": e.get("id",""),
                    "entry_title": title,
                    "entry_org": org,
                    "grade": grade,
                    "start": start,
                    "end": end,
                }
    return out


def _fact_allowed_nums(fact: dict) -> set[str]:
    nums = set()
    for n in fact.get("numbers", []):
        nums.add(str(n).replace(",","").rstrip("%"))
    # numbers present in the fact text are also allowed
    for m in NUMBER_RE.findall(fact.get("text","")):
        nums.add(m.replace(",","").rstrip("%"))
    # years from entry dates
    for key in ("start","end"):
        d = fact.get(key, "")
        ym = re.match(r"(\d{4})", d)
        if ym:
            nums.add(ym.group(1))
    # grade patterns are *not* numbers (they have colons) but let 2:1 through as string already
    return nums


def _collect_cited_evidence(fact_ids: list[str], findex: dict, master: dict) -> dict:
    """Collect all text + names + numbers from cited facts, their entries, and personal block."""
    texts = []
    names: set[str] = set()
    nums: set[str] = set()
    roles: set[str] = set()
    orgs: set[str] = set()
    grades: set[str] = set()
    skill_names: set[str] = set()
    for fid in fact_ids:
        f = findex.get(fid)
        if not f: continue
        texts.append(f["text"].lower())
        nums |= _fact_allowed_nums(f)
        # names from entry title/org
        for s in (f["entry_title"], f["entry_org"]):
            if s: names.add(s.lower())
        # individual capitalised tokens from title/org
        for w in re.findall(r"[A-Za-z]+", f["entry_title"] + " " + f["entry_org"]):
            if len(w) >= 2:
                names.add(w.lower())
        roles.add(f["entry_title"].lower())
        orgs.add(f["entry_org"].lower())
        if f.get("grade"):
            grades.add(f["grade"].lower())
        # tags -> skills
        for t in f["tags"]:
            skill_names.add(t.lower())
    # Proven skill names
    for sk in master.get("skills", []) or []:
        ev = sk.get("evidence_fact_ids", []) or []
        if ev and any(e in fact_ids for e in ev):
            skill_names.add((sk.get("name") or "").lower())
    # Personal block (safe)
    pers = master.get("personal", {}) or {}
    for key in ("name", "email", "location"):
        v = pers.get(key, "")
        if v:
            names.add(v.lower())
            for w in re.findall(r"[A-Za-z]+", v):
                if len(w) >= 2: names.add(w.lower())
    # Links labels + urls allowed (we skip, they rarely appear in body)
    return {
        "texts": texts, "names": names, "nums": nums, "roles": roles,
        "orgs": orgs, "grades": grades, "skill_names": skill_names,
    }


def check_text(text: str, fact_ids: list[str], master: dict, job_text: str = "") -> dict:
    result = {"ok": True, "violations": [], "warnings": []}
    findex = _get_facts_index(master)
    cited = _collect_cited_evidence(fact_ids, findex, master)

    # Missing fact ids
    missing = [fid for fid in fact_ids if fid not in findex]
    if missing:
        result["violations"].append({
            "type": "unknown_fact_id",
            "text": ", ".join(missing),
            "why": f"These fact ids are not in the master profile.",
            "severity": "violation",
        })
        result["ok"] = False

    low = text.lower()

    # 1. Numbers
    def norm_num(s: str) -> str:
        return s.replace(",", "").rstrip("%").strip()
    nums_in_text = [m.group(0) for m in NUMBER_RE.finditer(text)]
    for n in nums_in_text:
        nn = norm_num(n)
        # Allow 1st/2nd/3rd person 'I' which matches \d? no - skip single-letter
        if nn in cited["nums"]:
            continue
        # If this is a number inside a capitalised name that is otherwise allowed, OK? We still flag unknown numbers.
        result["violations"].append({
            "type": "number_not_in_facts",
            "text": n,
            "why": f"Number '{n}' does not appear in the cited facts, their numbers lists, or their dates.",
            "severity": "violation",
        })
        result["ok"] = False

    # 2. Named things (capitalised phrases)
    # Find capitalised runs that are not at the start of the whole text
    # We'll scan sentences
    sentences = re.split(r"(?<=[\.!?])\s+", text)
    for s in sentences:
        s_stripped = s.strip()
        if not s_stripped: continue
        # Split into tokens
        toks = re.findall(r"[A-Z][a-zA-Z]*", s_stripped)
        # Filter sentence-starter
        if toks:
            first = toks[0]
            # skip the first word of the sentence if it's a common starter (like "The", "We", "I", or the person's name, etc.)
            if len(first) >= 1:
                # Only check the first word if it is part of a longer phrase or if it matches known bad
                if SENTENCE_START_SKIP.match(first) or first.lower() in SAFE_NAMES_LOWER:
                    toks = toks[1:]
        for t in toks:
            tl = t.lower()
            if len(t) < 2:
                continue
            if tl in SAFE_NAMES_LOWER:
                continue
            if tl in cited["names"]:
                continue
            # Allowed as a known generic term?
            if tl in {"graduate", "intern", "scheme", "role", "team", "company", "firm", "bank",
                      "organisation", "organization", "employer", "department", "division",
                      "policy", "economics", "finance", "politics", "business", "market", "markets"}:
                continue
            # Two-letter initials like "UK"
            if len(t) == 2 and t.isupper():
                # "UK" is in safe list; others: flag
                pass
            # months/days already safe-listed
            # If it looks like a first-name-only at start of sentence we already skipped
            result["violations"].append({
                "type": "unknown_name",
                "text": t,
                "why": f"Capitalised name/term '{t}' does not appear in the cited facts, their entries, your personal block, or the safe list.",
                "severity": "violation",
            })
            result["ok"] = False

    # 3. Inflated roles: job-title words
    for title_word in INFLATED_TITLES:
        if re.search(r"\b" + re.escape(title_word) + r"\b", low):
            # must match one of cited roles
            if not any(re.search(r"\b" + re.escape(title_word) + r"\b", r) for r in cited["roles"]):
                result["violations"].append({
                    "type": "inflated_role",
                    "text": title_word,
                    "why": f"Job title word '{title_word}' used but not present in cited role/degree titles.",
                    "severity": "violation",
                })
                result["ok"] = False
    # Seniority verbs not in fact -> warning
    for w in SENIORITY_WORDS:
        if re.search(r"\b" + w + r"\b", low):
            in_cited = any(
                re.search(r"\b" + w + r"\b", txt) or
                w in ftext.lower()
                for txt in cited["texts"]
                for ftext in cited["texts"]
            )
            # simpler: check if the word appears in any cited fact text or in tags
            in_text = any(w in t for t in cited["texts"])
            in_tags = any(w in sn for sn in cited["skill_names"])
            if not (in_text or in_tags):
                result["warnings"].append({
                    "type": "possible_inflation",
                    "text": w,
                    "why": f"Seniority verb '{w}' not found in cited facts; please verify.",
                    "severity": "warning",
                })

    # 4. Skills / tools
    for sk in KNOWN_SKILLS:
        skl = sk.lower()
        if re.search(r"\b" + re.escape(skl) + r"\b", low):
            if skl in cited["skill_names"] or skl in cited["names"]:
                continue
            # Also allow if the word appears in cited fact text
            if any(skl in t for t in cited["texts"]):
                continue
            result["violations"].append({
                "type": "skill_not_evidenced",
                "text": sk,
                "why": f"Skill/tool '{sk}' appears in the text but no cited fact proves it.",
                "severity": "violation",
            })
            result["ok"] = False

    # 5. never_claim
    for nc in master.get("never_claim", []) or []:
        if not nc: continue
        if re.search(r"\b" + re.escape(nc.lower()) + r"\b", low):
            result["violations"].append({
                "type": "never_claim",
                "text": nc,
                "why": f"'{nc}' is on your never_claim list.",
                "severity": "violation",
            })
            result["ok"] = False

    # 6. Grade / qualification
    for label, rx in GRADE_PATTERNS:
        m = rx.search(text)
        if not m: continue
        # Must appear in cited grades, or in cited fact text
        in_grade = any(rx.search(g) for g in cited["grades"])
        in_text = any(rx.search(t) for t in cited["texts"])
        if not (in_grade or in_text):
            result["violations"].append({
                "type": "grade_changed",
                "text": m.group(0),
                "why": f"Grade/qualification '{m.group(0)}' not found in cited facts or their grades.",
                "severity": "violation",
            })
            result["ok"] = False
        else:
            # If predicted, word "predicted" should appear nearby
            if in_grade and any("predict" in g for g in cited["grades"]):
                if not re.search(r"predict", low):
                    result["violations"].append({
                        "type": "grade_changed",
                        "text": m.group(0),
                        "why": "Grade is listed as 'predicted' in your profile but you did not say 'predicted' in the text.",
                        "severity": "violation",
                    })
                    result["ok"] = False

    # 7. Employer claims (only when job_text provided)
    if job_text:
        # Simple heuristic: sentences that start "you" / "your" are not claims; any sentence
        # containing "you are" / "you were" / "the company" / "the firm" / "[employer]" is a claim.
        job_low = job_text.lower()
        # Look for capitalised words that are not in job_text
        for s in sentences:
            if re.search(r"\b(your|you|we|our|at\s+\w+|the (company|firm|bank|employer|organisation|organization|department))\b", s.lower()):
                # Look at numbers/proper nouns in that sentence
                sentence_cap = re.findall(r"[A-Z][a-zA-Z]+", s)
                for t in sentence_cap:
                    if t.lower() in SAFE_NAMES_LOWER: continue
                    if SENTENCE_START_SKIP.match(t): continue
                    if t.lower() not in job_low and t.lower() not in cited["names"]:
                        # If it's a number-bearing proper noun treat as violation
                        sentence_nums = NUMBER_RE.findall(s)
                        if sentence_nums or len(t) >= 4:
                            result["violations"].append({
                                "type": "employer_claim_not_in_job_text",
                                "text": t,
                                "why": f"Name '{t}' used in an employer-facing claim but not found in the job description.",
                                "severity": "violation",
                            })
                            result["ok"] = False
                        else:
                            result["warnings"].append({
                                "type": "employer_claim_not_in_job_text",
                                "text": t,
                                "why": f"Term '{t}' not in job description text.",
                                "severity": "warning",
                            })

    # 8. Tense / dates - warnings only
    # current role (end date == "") described as past
    for fid in fact_ids:
        f = findex.get(fid)
        if not f: continue
        if f["section"] == "experience" and f.get("end","") == "":
            # Current role: past-tense verbs are OK for completed tasks; but "I was [role]" when role is current
            if re.search(r"\b(was a|held the role|previously|formerly)\b", low):
                # check the specific role
                role_w = f["entry_title"].lower()
                if role_w and role_w in low and re.search(r"\b(was|held)\b", low):
                    result["warnings"].append({
                        "type": "tense_date",
                        "text": f["entry_title"],
                        "why": "Current role written in past tense; check.",
                        "severity": "warning",
                    })
        # Future end date described in past
        if f.get("end",""):
            try:
                y, m = f["end"].split("-")
                import datetime
                end_dt = datetime.date(int(y), int(m), 1)
                if end_dt > datetime.date.today().replace(day=1):
                    if re.search(r"\b(graduated|completed|finished|worked at)\b", low):
                        result["warnings"].append({
                            "type": "tense_date",
                            "text": f["entry_title"],
                            "why": "Future end-date but written as completed.",
                            "severity": "warning",
                        })
            except Exception:
                pass

    # 9. Banned filler from writing_style
    ws = master.get("writing_style", {}) or {}
    banned = list(BANNED_FILLER_DEFAULTS) + [p.lower() for p in ws.get("avoid_phrases", []) or []]
    for b in banned:
        if b and re.search(r"\b" + re.escape(b) + r"\b", low):
            result["warnings"].append({
                "type": "banned_filler",
                "text": b,
                "why": f"Phrase '{b}' is on your avoid list.",
                "severity": "warning",
            })

    return result


# ---------- Demo sentences ----------
SAMPLE_MASTER = {
    "personal": {"name": "Alex Example", "email": "alex@example.invalid",
                 "phone": "", "location": "London", "links": []},
    "education": [
        {"id": "edu1", "institution": "Example University", "degree": "BA Politics and Economics",
         "grade": "2:1 (predicted)", "start": "2024-09", "end": "2027-06",
         "facts": [
             {"id": "edu1.f1", "text": "Dissertation on central bank independence.",
              "tags": ["research", "monetary policy"], "numbers": []},
         ]},
    ],
    "experience": [
        {"id": "exp1", "role": "Summer Intern", "organisation": "Example Think Tank",
         "start": "2025-06", "end": "2025-08",
         "facts": [
             {"id": "exp1.f1", "text": "Drafted 3 policy briefs on housing for a 12-person team.",
              "tags": ["policy", "writing"], "numbers": ["3", "12"]},
             {"id": "exp1.f2", "text": "Analysed survey data in Excel.",
              "tags": ["excel", "analysis"], "numbers": []},
         ]},
    ],
    "projects": [], "awards": [], "extracurricular": [],
    "skills": [{"id": "sk1", "name": "Excel", "evidence_fact_ids": ["exp1.f2"], "level_note": ""}],
    "languages": [],
    "writing_style": {"avoid_phrases": ["passionate", "team player"]},
    "never_claim": ["CFA"],
    "protected_fields": ["personal"],
}

CLEAN_SENTENCES = [
    ("Drafted 3 policy briefs on housing for a 12-person team.", ["exp1.f1"]),
    ("Analysed survey data in Excel.", ["exp1.f2"]),
    ("Dissertation on central bank independence.", ["edu1.f1"]),
    ("Worked with a team on policy research.", ["exp1.f1"]),
    ("On track for a 2:1 (predicted) in BA Politics and Economics at Example University.", ["edu1.f1"]),
    ("Based in London.", []),  # personal field allows London
]
BAD_SENTENCES = [
    ("Drafted 50 policy briefs on housing for a 12-person team.", ["exp1.f1"], "number_not_in_facts"),
    ("Drafted 3 policy briefs on housing for a Goldman Sachs team.", ["exp1.f1"], "unknown_name"),
    ("Led the entire department of 12 analysts.", ["exp1.f1"], "possible_inflation"),
    ("Proficient in Bloomberg Terminal.", ["exp1.f2"], "skill_not_evidenced"),
    ("Hold a CFA qualification.", ["exp1.f1"], "never_claim"),
    ("Graduated with a first class degree.", ["edu1.f1"], "grade_changed"),
]


def run_demo():
    print("=== CLEAN sentences ===")
    for text, fids in CLEAN_SENTENCES:
        r = check_text(text, fids, SAMPLE_MASTER)
        print(f"  {'OK  ' if r['ok'] else 'FAIL'} | {text}")
        for v in r["violations"]:
            print(f"       violation: {v['type']}: {v['text']} - {v['why']}")
        for w in r["warnings"]:
            print(f"       warning: {w['type']}: {w['text']}")
    print("\n=== BAD sentences (each should fail for a different reason) ===")
    for text, fids, expected in BAD_SENTENCES:
        r = check_text(text, fids, SAMPLE_MASTER)
        types = {v["type"] for v in r["violations"]} | {w["type"] for w in r["warnings"]}
        print(f"  {'OK  ' if r['ok'] else 'FAIL'} | {text}")
        print(f"       expected one of: {expected}  got: {types}")


def run_selftest():
    # 1-6: Each bad sentence triggers its expected violation
    for text, fids, expected in BAD_SENTENCES:
        r = check_text(text, fids, SAMPLE_MASTER)
        types = {v["type"] for v in r["violations"]}
        assert expected in types, (text, types, r)

    # 7-12: Clean sentences pass (no violations; warnings allowed)
    for text, fids in CLEAN_SENTENCES:
        r = check_text(text, fids, SAMPLE_MASTER)
        assert r["ok"], (text, r["violations"])

    # False positive: sentence starting with ordinary capitalised word must pass
    r = check_text("Drafted briefs on housing policy for the team.", ["exp1.f1"], SAMPLE_MASTER)
    assert r["ok"], r["violations"]

    # False negative: one-digit change in a number caught
    r = check_text("Drafted 4 policy briefs for a 12-person team.", ["exp1.f1"], SAMPLE_MASTER)
    assert not r["ok"] and any(v["type"] == "number_not_in_facts" for v in r["violations"])

    # Predicted grade kept:
    r = check_text("On track for a 2:1 (predicted).", ["edu1.f1"], SAMPLE_MASTER)
    assert r["ok"], r["violations"]

    # Predicted grade DROPPED word "predicted" -> violation
    r = check_text("Achieved a 2:1.", ["edu1.f1"], SAMPLE_MASTER)
    assert any(v["type"] == "grade_changed" for v in r["violations"])

    # Banned filler warning
    r = check_text("I am a passionate hard worker.", ["exp1.f1"], SAMPLE_MASTER)
    assert any(w["type"] == "banned_filler" for w in r["warnings"])

    # Skill not evidenced
    r = check_text("Built financial models in Python for a bank.", ["exp1.f1"], SAMPLE_MASTER)
    assert any(v["type"] == "skill_not_evidenced" and v["text"].lower() == "python" for v in r["violations"])

    # Unknown fact id
    r = check_text("Drafted 3 briefs.", ["exp1.f99"], SAMPLE_MASTER)
    assert any(v["type"] == "unknown_fact_id" for v in r["violations"])

    # never_claim appears as violation even if it's also text
    r = check_text("Studying for a CFA.", ["exp1.f1"], SAMPLE_MASTER)
    assert any(v["type"] == "never_claim" for v in r["violations"])

    # A sentence full of capitalised sentence starts only (The policy team, We analysed) passes
    r = check_text("The policy team prepared three briefs. We analysed the data.", ["exp1.f1","exp1.f2"], SAMPLE_MASTER)
    assert r["ok"], r["violations"]

    # Percentages
    r = check_text("Accuracy improved by 15%.", ["exp1.f1"], SAMPLE_MASTER)
    assert any(v["type"] == "number_not_in_facts" for v in r["violations"])

    # Currency
    r = check_text("Managed a budget of £50,000.", ["exp1.f1"], SAMPLE_MASTER)
    assert any(v["type"] == "number_not_in_facts" for v in r["violations"])

    # London (safe) allowed with no facts cited (personal)
    r = check_text("Based in London, available immediately.", [], SAMPLE_MASTER)
    # will flag numbers? there are none. It may flag available/immediately? they are lowercase.
    assert not any(v["type"] == "unknown_name" for v in r["violations"]), r["violations"]

    # Future end date described as past -> warning
    r = check_text("Graduated from Example University in 2027.", ["edu1.f1"], SAMPLE_MASTER)
    assert any(w["type"] == "tense_date" for w in r["warnings"]), r["warnings"]

    # Seniority verb 'led' without fact evidence -> possible_inflation
    r = check_text("Led the housing research project.", ["exp1.f1"], SAMPLE_MASTER)
    assert any(w["type"] == "possible_inflation" for w in r["warnings"]), r["warnings"]

    # Seniority verb 'led' with fact evidence (exp2.f1 not in sample; but a fact containing 'led' would pass)
    # Add a temp fact
    m2 = copy.deepcopy(SAMPLE_MASTER)
    m2["experience"][0]["facts"].append({"id": "exp1.f5", "text": "Led a small research workstream.", "tags": ["leadership"], "numbers": []})
    r = check_text("Led a small research workstream.", ["exp1.f5"], m2)
    assert not any(w["type"] == "possible_inflation" and w["text"] == "led" for w in r["warnings"]), r["warnings"]

    # Year 2025 is allowed if it's in the fact dates
    r = check_text("In 2025, interned at a think tank.", ["exp1.f1"], SAMPLE_MASTER)
    assert r["ok"], r["violations"]

    # Employer claim not in job text (number+proper noun) -> violation
    job_text = "Our graduate programme is based in London."
    r = check_text("Your recent acquisition of TechCorp shows growth.", ["exp1.f1"], SAMPLE_MASTER, job_text=job_text)
    assert any(v["type"] == "employer_claim_not_in_job_text" for v in r["violations"]), r

    print("SELFTEST PASSED")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--demo", action="store_true")
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args()
    if a.demo:
        run_demo()
    elif a.selftest:
        run_selftest()
    else:
        print("Use --demo or --selftest.")


if __name__ == "__main__":
    main()
