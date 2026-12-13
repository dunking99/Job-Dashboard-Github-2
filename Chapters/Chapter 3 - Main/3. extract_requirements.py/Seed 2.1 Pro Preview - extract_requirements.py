"""
=====================================================================
PIECE 3.3  -  CHAPTER 3: Tailoring
REQUIREMENT: Pull structured requirements out of a job description, with proof quotes.
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python extract_requirements.py --demo     |     python extract_requirements.py --selftest
Depends on: nothing (optionally calls a generate function; fake provided for demo/selftest)
=====================================================================
"""
from __future__ import annotations
import re, json, argparse
from typing import Optional, Callable

# ---------- Known skills/competencies/tools (whole-word matched, case-insensitive) ----------
SKILL_TERMS: list[str] = [
    "Excel", "Python", "SQL", "VBA", "R", "Stata", "Bloomberg", "financial modelling",
    "financial modeling", "modelling", "modeling", "PowerPoint", "Word", "Tableau",
    "research", "writing", "policy analysis", "analysis", "analytical",
    "stakeholder management", "stakeholders", "communication", "teamwork",
    "leadership", "project management", "econometrics", "quantitative",
    "statistics", "economics", "accounting", "budgeting", "forecasting",
    "valuation", "DCF", "M&A", "regression", "qualitative", "presentation",
]

QUALIFICATION_PATTERNS: list[tuple[str, re.Pattern]] = [
    # regex -> normalized text captured by group 1
    ("2:1", re.compile(r"\b2:1\b|\b2\.1\b", re.I)),
    ("first class", re.compile(r"\bfirst[-\s]?class\b", re.I)),
    ("2:2", re.compile(r"\b2:2\b|\b2\.2\b", re.I)),
    ("degree in any discipline", re.compile(r"degree\s+in\s+any\s+discipline|any\s+degree\s+subject", re.I)),
    ("degree", re.compile(r"\b(bachelor'?s?|b\.?a|b\.?sc|undergraduate\s+degree|university\s+degree|degree)\b", re.I)),
    ("A-levels", re.compile(r"\bA[\-\s]?levels?\b", re.I)),
    ("UCAS points", re.compile(r"\bUCAS\s+(points|tariff)\b", re.I)),
    ("GCSE", re.compile(r"\bGCSEs?\b", re.I)),
    ("master's", re.compile(r"\bmaster'?s?\b|\bm\.?sc\b|\bm\.?a\b|\bMBA\b", re.I)),
    ("PhD", re.compile(r"\bPhD\b|\bdoctorate\b", re.I)),
]

COMPETENCY_TERMS: list[str] = [
    "teamwork", "communication", "problem solving", "problem-solving", "analytical thinking",
    "attention to detail", "leadership", "initiative", "resilience", "commercial awareness",
    "stakeholder management", "time management", "organisation", "critical thinking",
]

STAGE_TERMS: list[str] = [
    "online test", "psychometric", "numerical test", "verbal reasoning",
    "video interview", "HireVue", "assessment centre", "case study",
    "group exercise", "telephone interview", "phone interview",
    "first-round interview", "final interview", "strengths interview",
]

DEADLINE_REGEXES = [
    # e.g. "closing date: 3 December 2026"
    re.compile(r"(?:closing date|apply by|deadline|applications? close|closing date for applications)\s*:?\s*"
               r"(\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]+\s+\d{4})", re.I),
    # e.g. "closing date: 03/12/2026"
    re.compile(r"(?:closing date|apply by|deadline|applications? close)\s*:?\s*(\d{1,2}/\d{1,2}/\d{4})", re.I),
    # e.g. "deadline 3rd Dec 2026"
    re.compile(r"(?:closing date|apply by|deadline|applications? close)\s*:?\s*"
               r"(\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\s+\d{4})", re.I),
    # e.g. "3 December 2026" near "close" within same sentence
    re.compile(r"(?:closing date|apply by|deadline|applications? close)[^.]{0,40}?(\d{1,2}(?:st|nd|rd|th)?\s+[A-Za-z]{3,9}\s+\d{4})", re.I),
]

MONTHS = {"january":1,"february":2,"march":3,"april":4,"may":5,"june":6,"july":7,"august":8,
          "september":9,"october":10,"november":11,"december":12,
          "jan":1,"feb":2,"mar":3,"apr":4,"jun":6,"jul":7,"aug":8,"sep":9,"sept":9,"oct":10,"nov":11,"dec":12}

UK_SKIP = ("essential", "desirable", "requirements", "requirement", "what we're looking for",
           "about you", "qualifications", "skills", "experience", "criteria", "you will have",
           "you'll have", "you should have", "we are looking for", "we're looking for",
           "person specification", "key responsibilities", "responsibilities")

BULLET_RE = re.compile(r"^\s*(?:[-*•·▪◦‣⁃]|\d+\.|\([a-z\d]\))\s*(.+?)\s*$", re.I)
WS = re.compile(r"\s+")


# ---------- Helpers ----------
def normalise_ws(s: str) -> str:
    return WS.sub(" ", (s or "").strip())


def find_quote(haystack: str, candidate: str) -> str:
    """Return the exact substring of haystack that matches candidate after WS collapse, else ''."""
    h_norm = normalise_ws(haystack)
    c_norm = normalise_ws(candidate)
    if not c_norm:
        return ""
    # Try straight find
    idx = h_norm.lower().find(c_norm.lower())
    if idx >= 0:
        return h_norm[idx:idx+len(c_norm)]
    # If candidate is a single line, try looking for it in raw haystack (ignoring bullet char)
    for line in haystack.splitlines():
        m = BULLET_RE.match(line)
        body = m.group(1) if m else line.strip()
        if normalise_ws(body).lower() == c_norm.lower():
            return normalise_ws(body)
    return ""


def whole_word_in(substr: str, text: str) -> bool:
    return re.search(r"\b" + re.escape(substr) + r"\b", text, flags=re.I) is not None


def parse_uk_date(s: str) -> str:
    """Return ISO date YYYY-MM-DD for '3 December 2026' / '3rd Dec 2026' / '03/12/2026', else ''."""
    s = s.strip()
    # 03/12/2026 (assumed DD/MM/YYYY UK format)
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        d, mo, y = m.groups()
        return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"
    # 3 December 2026 or 3rd Dec 2026
    m = re.fullmatch(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)\s+(\d{4})", s)
    if m:
        d, mon, y = m.groups()
        mon_n = MONTHS.get(mon.lower())
        if mon_n:
            return f"{int(y):04d}-{mon_n:02d}-{int(d):02d}"
    return ""


# ---------- Rule-based extraction ----------
def split_lines(text: str) -> list[str]:
    # Split on newlines; also split on sentences only if nothing else yields lines
    raw = [ln.strip() for ln in text.splitlines()]
    raw = [ln for ln in raw if ln]
    if not raw:
        # Fallback: split on sentences
        raw = [s.strip() for s in re.split(r"(?<=[\.!?])\s+", text) if s.strip()]
    return raw


def find_section_lines(lines: list[str]) -> list[tuple[str, int, int]]:
    """Return list of (section_name, start_idx, end_idx) - end exclusive."""
    head_re = re.compile(
        r"^\s*(?:[A-Z][A-Za-z /&'-]{2,25}|(?:essential|desirable|requirements?|qualifications?|skills?|about you|what we'?re looking for|criteria|person specification|key skills|we are looking for))\s*:?\s*$",
        re.I,
    )
    sections: list[tuple[str, int, int]] = []
    for i, ln in enumerate(lines):
        if head_re.match(ln):
            name = ln.strip().rstrip(":").lower()
            sections.append((name, i, None))  # type: ignore
    # Close sections
    for si, (name, start, _) in enumerate(sections):
        end = sections[si+1][1] if si+1 < len(sections) else len(lines)
        sections[si] = (name, start+1, end)
    return sections


def extract_rule_based(description: str) -> dict:
    out = {
        "must_have": [],
        "nice_to_have": [],
        "skills": [],
        "qualifications": [],
        "competencies": [],
        "deadline": "",
        "stages": [],
        "application_questions": [],
        "right_to_work_mentioned": False,
        "notes": [],
    }
    desc_norm = normalise_ws(description)
    lower = desc_norm.lower()

    # Right to work
    if re.search(r"right\s+to\s+work|uk\s+visa|sponsorship|eligible\s+to\s+work", lower):
        out["right_to_work_mentioned"] = True

    # Deadline
    for rx in DEADLINE_REGEXES:
        m = rx.search(description)
        if m:
            iso = parse_uk_date(m.group(1))
            if iso:
                out["deadline"] = iso
                out["notes"].append(f"Parsed deadline from: {m.group(0)[:80]}")
                break
            else:
                out["notes"].append(f"Could not parse deadline date: {m.group(1)}")

    # Stages
    seen_stages: set[str] = set()
    for st in STAGE_TERMS:
        if whole_word_in(st, lower):
            # Find the containing phrase for quote
            pat = re.compile(r"[^.]*\b" + re.escape(st) + r"\b[^.]*\.?", re.I)
            mm = pat.search(desc_norm)
            quote = normalise_ws(mm.group(0)) if mm else st
            key = st.lower()
            if key not in seen_stages:
                seen_stages.add(key)
                out["stages"].append(quote)

    # Skills: scan whole text
    seen_skills: set[str] = set()
    for sk in SKILL_TERMS:
        if whole_word_in(sk, lower):
            # find a short context quote
            pat = re.compile(r"[^.;]*\b" + re.escape(sk) + r"\b[^.;]*[.;]?", re.I)
            mm = pat.search(desc_norm)
            quote = normalise_ws(mm.group(0)) if mm else sk
            key = sk.lower()
            if key in seen_skills:
                continue
            seen_skills.add(key)
            out["skills"].append({"name": sk, "quote": quote})

    # Competencies
    seen_comp: set[str] = set()
    for cmp_term in COMPETENCY_TERMS:
        if whole_word_in(cmp_term, lower):
            pat = re.compile(r"[^.;]*\b" + re.escape(cmp_term) + r"\b[^.;]*[.;]?", re.I)
            mm = pat.search(desc_norm)
            quote = normalise_ws(mm.group(0)) if mm else cmp_term
            key = cmp_term.lower()
            if key in seen_comp:
                continue
            seen_comp.add(key)
            out["competencies"].append({"text": cmp_term, "quote": quote})

    # Qualifications
    seen_q: set[str] = set()
    for label, rx in QUALIFICATION_PATTERNS:
        m = rx.search(description)
        if m:
            # capture a short quote containing the match
            start = max(0, m.start() - 20)
            end = min(len(desc_norm), m.end() + 40)
            quote = desc_norm[start:end].strip(" ,.;")
            if label.lower() in seen_q:
                continue
            seen_q.add(label.lower())
            out["qualifications"].append({"text": label, "quote": quote})

    # Must / nice from bullet lines and sections
    lines = split_lines(description)
    sections = find_section_lines(lines)
    # Determine if description is split into essential/desirable sections
    essential_lines: list[str] = []
    desirable_lines: list[str] = []
    generic_req_lines: list[str] = []
    sec_map = {n: (s, e) for n, s, e in sections}
    for key, bucket in (("essential", essential_lines), ("desirable", desirable),
                        ("requirements", generic_req_lines), ("what we're looking for", generic_req_lines),
                        ("criteria", generic_req_lines), ("about you", generic_req_lines),
                        ("you will have", generic_req_lines), ("you'll have", generic_req_lines),
                        ("person specification", generic_req_lines)):
        if key in sec_map:
            s, e = sec_map[key]
            for ln in lines[s:e]:
                m = BULLET_RE.match(ln)
                body = m.group(1).strip() if m else ln.strip()
                if body and not any(body.lower().startswith(h) for h in UK_SKIP):
                    bucket.append(body)

    def add_lines_to(lst: list, bucket: list, label: str):
        for b in bucket:
            q = find_quote(description, b)
            if q:
                lst.append({"text": b, "quote": q})

    if essential_lines or desirable_lines:
        add_lines_to(out["must_have"], essential_lines, "must_have")
        add_lines_to(out["nice_to_have"], desirable_lines, "nice_to_have")
    else:
        # Fallback: pull bullets from Requirements/About you as must-have
        add_lines_to(out["must_have"], generic_req_lines, "must_have")
        # Also pull bullets from the whole text that look like requirements
        if not out["must_have"]:
            for ln in lines:
                m = BULLET_RE.match(ln)
                if m:
                    body = m.group(1).strip()
                    if len(body) > 15:
                        q = find_quote(description, body)
                        if q:
                            out["must_have"].append({"text": body, "quote": q})

    # Application questions: look for lines ending in "?" in requirements section, or explicit prompts
    seen_q_q: set[str] = set()
    for ln in lines:
        if ln.endswith("?") and len(ln) < 200:
            q = find_quote(description, ln)
            if q and q.lower() not in seen_q_q:
                seen_q_q.add(q.lower())
                out["application_questions"].append(q)

    return out


# ---------- Proof-rule filter ----------
def apply_proof_rule(reqs: dict, description: str) -> dict:
    """Remove any item whose quote is not in the description (after WS collapse); count removals."""
    removed = 0
    desc_norm = normalise_ws(description).lower()
    for key in ["must_have", "nice_to_have", "skills", "qualifications", "competencies"]:
        kept = []
        for item in reqs.get(key, []):
            q = item.get("quote", "")
            qn = normalise_ws(q).lower()
            if qn and qn in desc_norm:
                kept.append(item)
            else:
                removed += 1
        reqs[key] = kept
    # Stages and questions are simple strings
    kept_stages = []
    for s in reqs.get("stages", []):
        if normalise_ws(s).lower() in desc_norm:
            kept_stages.append(s)
        else:
            removed += 1
    reqs["stages"] = kept_stages
    kept_qs = []
    for q in reqs.get("application_questions", []):
        if normalise_ws(q).lower() in desc_norm:
            kept_qs.append(q)
        else:
            removed += 1
    reqs["application_questions"] = kept_qs
    if removed:
        reqs.setdefault("notes", []).append(f"Proof rule removed {removed} item(s) whose quote was not in the description.")
    return reqs


# ---------- Model merge ----------
def merge_model(reqs: dict, model_reqs: dict, description: str) -> dict:
    """Merge model output into rule-based output; all items must pass proof rule."""
    for key in ["must_have", "nice_to_have", "skills", "qualifications", "competencies"]:
        existing_texts = {normalise_ws(x.get("text", x.get("name", ""))).lower() for x in reqs.get(key, [])}
        for item in model_reqs.get(key, []) or []:
            # Accept either {"text":..., "quote":...} or {"name":..., "quote":...}
            text = item.get("text") or item.get("name", "")
            quote = item.get("quote", "")
            if not text or not quote:
                continue
            tkey = normalise_ws(text).lower()
            if tkey in existing_texts:
                continue
            reqs.setdefault(key, []).append({"text": text, "quote": quote})
            existing_texts.add(tkey)
    for s in model_reqs.get("stages", []) or []:
        if isinstance(s, str) and s not in reqs["stages"]:
            reqs["stages"].append(s)
    for q in model_reqs.get("application_questions", []) or []:
        if isinstance(q, str) and q not in reqs["application_questions"]:
            reqs["application_questions"].append(q)
    if model_reqs.get("deadline") and not reqs.get("deadline"):
        # Only accept if parseable
        iso = parse_uk_date(str(model_reqs["deadline"]))
        if iso:
            reqs["deadline"] = iso
    if model_reqs.get("right_to_work_mentioned"):
        reqs["right_to_work_mentioned"] = True
    return reqs


# ---------- Main entry point ----------
def extract_requirements(description: str, generate: Optional[Callable] = None) -> dict:
    base = extract_rule_based(description)
    if generate is not None:
        prompt = (
            "Extract structured requirements from this job description. "
            "For every requirement you list, you MUST quote an EXACT substring of the description as proof. "
            "Do NOT invent anything. Return a single JSON object with keys: "
            "must_have, nice_to_have, skills, qualifications, competencies, deadline, stages, application_questions, right_to_work_mentioned, notes. "
            "Each requirement item is an object {text, quote} for lists; skills use {name, quote}.\n\n"
            f"DESCRIPTION:\n{description}\n"
        )
        raw = generate(prompt, system="You extract requirements only from the provided text. Output only JSON.")
        try:
            import json as _json
            m = re.search(r"\{.*\}", raw, re.DOTALL)
            model_reqs = _json.loads(m.group(0)) if m else {}
        except Exception:
            model_reqs = {}
        base = merge_model(base, model_reqs, description)
    # Always apply proof rule last
    base = apply_proof_rule(base, description)
    return base


# ---------- Demos ----------
BANK_JOBDESC = """
Graduate Finance Scheme - Global Bank

About us: A leading global bank.

Requirements
- 2:1 degree in any discipline (or predicted)
- Strong analytical skills and attention to detail
- Proficient in Excel; familiarity with SQL a plus
- Excellent communication and teamwork
- Right to work in the UK required

Desirable
- Experience with financial modelling or Bloomberg
- A-levels in Maths at grade B or above

Stages: online test, video interview (HireVue), assessment centre.
Closing date: 15 March 2026.

Why do you want to work for Global Bank?
"""

POLICY_INTERNSHIP = """
Policy Intern - Example Think Tank

We're looking for a summer intern to support our housing research programme.

About you
- Interest in public policy and research methods
- Excellent writing skills
- Ability to analyse quantitative and qualitative data
- Currently studying for a degree in politics, economics or a related subject

Stages: telephone interview, written exercise.
Applications close: 03/06/2026.
"""

VAGUE_JOBDESC = """
We have an exciting opportunity.  Please send CV.

Must be able to start soon.
"""

BANK_JOBDESC_WITH_FAKE_MODEL_ITEM = BANK_JOBDESC + """
"""


def run_demo():
    for name, desc in [("BANK", BANK_JOBDESC), ("POLICY", POLICY_INTERNSHIP), ("VAGUE", VAGUE_JOBDESC)]:
        print(f"\n=== {name} ===")
        reqs = extract_requirements(desc)
        print(json.dumps(reqs, indent=2))


def run_selftest():
    # 1. Bank: must_have includes 2:1 (via essential bullets)
    r = extract_requirements(BANK_JOBDESC)
    must_texts = " ".join(x["text"].lower() for x in r["must_have"])
    assert "2:1" in must_texts, r["must_have"]
    # 2. Skill extraction picks up Excel, SQL
    skill_names = {s["name"].lower() for s in r["skills"]}
    assert "excel" in skill_names
    assert "sql" in skill_names
    # 3. Stages include online test, video interview, assessment centre
    stages_joined = " ".join(r["stages"]).lower()
    assert "online test" in stages_joined
    assert "hirevue" in stages_joined or "video interview" in stages_joined
    assert "assessment centre" in stages_joined
    # 4. Deadline parsed (15 March 2026 -> 2026-03-15)
    assert r["deadline"] == "2026-03-15", r["deadline"]
    # 5. Right to work flag
    assert r["right_to_work_mentioned"] is True
    # 6. Policy internship deadline in DD/MM/YYYY
    r2 = extract_requirements(POLICY_INTERNSHIP)
    assert r2["deadline"] == "2026-06-03", r2["deadline"]
    assert any("writing" in s["name"].lower() for s in r2["skills"])
    # 7. Vague description: empty lists, no crash
    r3 = extract_requirements(VAGUE_JOBDESC)
    assert r3["must_have"] == []
    assert r3["nice_to_have"] == []
    # 8. Proof rule removes fake model item
    fake_model = {"must_have": [{"text": "PhD in rocket science", "quote": "PhD in rocket science required"}]}
    # fake quote is NOT in bank description, so it gets stripped
    merged = merge_model(r, fake_model, BANK_JOBDESC)
    merged = apply_proof_rule(merged, BANK_JOBDESC)
    assert not any("rocket science" in x["text"].lower() for x in merged["must_have"])
    # 9. Proof rule keeps a real quote
    real_model = {"must_have": [{"text": "Strong Excel skills", "quote": "Proficient in Excel"}]}
    merged2 = merge_model(r, real_model, BANK_JOBDESC)
    merged2 = apply_proof_rule(merged2, BANK_JOBDESC)
    assert any("proficient in excel" in x["quote"].lower() for x in merged2["must_have"] + merged2["skills"])
    # 10. Whitespace and bullet handling
    messy = "Requirements\n\n* Strong communication\n• Teamwork\n\t- Analysis\n"
    r4 = extract_requirements(messy)
    texts = [x["text"].lower() for x in r4["must_have"]]
    assert any("communication" in t for t in texts)
    assert any("teamwork" in t for t in texts)
    # 11. Every returned item has quote that is in the description
    for item in r["must_have"] + r["nice_to_have"] + r["skills"] + r["qualifications"] + r["competencies"]:
        q = item.get("quote", "")
        assert q and normalise_ws(q).lower() in normalise_ws(BANK_JOBDESC).lower(), item
    # 12. Qualifications pattern for "degree in any discipline"
    assert any(q["text"].lower() == "degree in any discipline" for q in r["qualifications"]), r["qualifications"]
    # 13. Application questions extracted
    assert any("why do you want to work" in q.lower() for q in r["application_questions"]), r["application_questions"]
    # 14. Empty description doesn't crash
    r5 = extract_requirements("")
    assert r5["must_have"] == [] and r5["deadline"] == ""
    # 15. Call with a fake generator that adds junk -> proof rule cleans it
    def fake_gen(prompt, system="", max_tokens=0):
        return json.dumps({
            "must_have": [{"text": "Junk that is not real", "quote": "This does not appear anywhere in the ad."}],
            "nice_to_have": [], "skills": [], "qualifications": [], "competencies": [],
            "deadline": "", "stages": [], "application_questions": [], "right_to_work_mentioned": False
        })
    r6 = extract_requirements(BANK_JOBDESC, generate=fake_gen)
    assert not any("junk" in x["text"].lower() for x in r6["must_have"])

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
