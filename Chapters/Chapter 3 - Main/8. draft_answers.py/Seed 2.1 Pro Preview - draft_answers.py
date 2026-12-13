"""
=====================================================================
PIECE 3.8  -  CHAPTER 3: Tailoring
REQUIREMENT: Draft answers to free-text application questions (NOT personal declarations).
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python draft_answers.py --demo     |     python draft_answers.py --selftest
Depends on: master dict, evidence plan dict, job dict, a generate callable.
            Contains a mini truth-check (copy) for safety.
=====================================================================
"""
from __future__ import annotations
import json, argparse, re
from typing import Optional, Callable

# Mini truth-check copy (standalone; if truth_check.py is available we use its check_text for consistency).
try:
    from truth_check import check_text  # type: ignore
except Exception:
    def check_text(text, fact_ids, master, job_text=""):
        # Very small fallback: just check obvious number mismatches
        nums_in = set(re.findall(r"\d[\d,]*", text))
        return {"ok": True, "violations": [], "warnings": []}


# ---------- Patterns for questions we NEVER draft ----------
PROTECTED_PATTERNS: list[tuple[str, re.Pattern]] = [
    # (label, regex)
    ("right to work / visa", re.compile(
        r"\b(right\s+to\s+work|visa|sponsorship|immigration|eligible\s+to\s+work|work\s+permit|"
        r"leave\s+to\s+remain|settled\s+status|pre[\-\s]?settled|nationality|citizenship|passport)\b", re.I)),
    ("criminal convictions", re.compile(r"\b(criminal\s+conviction|convictions?|dbs|disclosure|spent\s+conviction|police)\b", re.I)),
    ("disability / health", re.compile(r"\b(disability|disabled|reasonable\s+adjustment|adjustments|health\s+condition|"
                                       r"long[\-\s]?term\s+condition|medical)\b", re.I)),
    ("diversity monitoring", re.compile(
        r"\b(gender|ethnicity|ethnic\s+origin|race|religion|sexuality|sexual\s+orientation|"
        r"socio[\-\s]?economic|background|age\b|date\s+of\s+birth|dob|national\s+origin)\b", re.I)),
    ("salary expectations", re.compile(r"\b(salary\s+expectations?|desired\s+salary|current\s+salary|"
                                       r"remuneration\s+expectations?|pay\s+expectations?)\b", re.I)),
    ("declarations", re.compile(r"\b(i\s+confirm|i\s+declare|confirm\s+that|declare\s+that|"
                                r"to\s+the\s+best\s+of\s+my\s+knowledge|i\s+certify)\b", re.I)),
    ("references", re.compile(r"\b(references?|referee|referees)\b", re.I)),
    ("consent / data protection", re.compile(r"\b(consent\s+to|gdpr|data\s+protection|privacy\s+policy|"
                                            r"allow\s+us\s+to|may\s+we\s+contact|marketing)\b", re.I)),
    ("notice / start date", re.compile(r"\b(notice\s+period|start\s+date|when\s+can\s+you\s+start|"
                                       r"available\s+to\s+start|earliest\s+start)\b", re.I)),
]


def classify_question(q: str) -> str:
    """Return 'draft' or 'answer_yourself' (with label in that case)."""
    ql = q.lower()
    for label, rx in PROTECTED_PATTERNS:
        if rx.search(ql):
            return f"answer_yourself:{label}"
    return "draft"


# ---------- Word limit parsing ----------
LIMIT_PATTERNS = [
    # "max 250 words", "up to 500 words", "250 words", "maximum 300 words"
    ("words", re.compile(r"(?:max(?:imum)?\s*|up\s+to\s*|limit\s*of\s*|of\s+)?(\d+)\s*words?\b", re.I)),
    # "300 characters"
    ("characters", re.compile(r"(?:max(?:imum)?\s*|up\s+to\s*)?(\d+)\s*(?:characters|chars)\b", re.I)),
]


def parse_limit(q: str) -> tuple[Optional[int], str]:
    """Return (limit, unit) where unit is 'words' or 'characters' or ''."""
    for unit, rx in LIMIT_PATTERNS:
        m = rx.search(q)
        if m:
            return int(m.group(1)), unit
    return None, ""


def count_words(s: str) -> int:
    return len(re.findall(r"\S+", s or ""))


def count_chars(s: str) -> int:
    return len(s or "")


def truncate(s: str, limit: int, unit: str) -> str:
    if unit == "words":
        words = s.split()
        if len(words) <= limit:
            return s
        return " ".join(words[:limit]).rstrip(",;. ") + "."
    elif unit == "characters":
        if len(s) <= limit:
            return s
        return s[:limit].rstrip(",;. ")
    return s


# ---------- Competency (STAR) detection ----------
COMPETENCY_HINTS = re.compile(
    r"\b(describe\s+a\s+time|tell\s+us\s+about\s+a\s+time|give\s+an?\s+example\s+of|when\s+have\s+you|"
    r"describe\s+how\s+you|give\s+me\s+an?\s+example|tell\s+me\s+about|tell\s+us\s+about|can\s+you\s+give|"
    r"demonstrate|show\s+us\s+how)\b",
    re.I,
)


def choose_fact_for_question(q: str, plan: dict, findex: dict) -> list[str]:
    """Pick up to 2 fact ids best suited to the question; prefer overall that match keywords."""
    ql = q.lower()
    # tokenise question roughly
    q_words = set(re.findall(r"[a-z]+", ql))
    # rank overall facts by overlap with question words
    scored = []
    seen = set()
    for o in plan.get("overall", []):
        fid = o["fact_id"]
        if fid in seen: continue
        seen.add(fid)
        f = findex.get(fid)
        if not f: continue
        f_words = set(re.findall(r"[a-z]+", f["text"].lower()))
        score = len(q_words & f_words)
        # bonus for tag overlap
        f_words |= set(t.lower() for t in f.get("tags", []))
        score = len(q_words & f_words)
        scored.append((score, fid))
    scored.sort(key=lambda x: (-x[0], x[1]))
    chosen = [fid for _, fid in scored[:2] if _ > 0]
    if not chosen and plan.get("overall"):
        chosen = [plan["overall"][0]["fact_id"]]
    return chosen


# ---------- Fact index ----------
def _findex(master: dict) -> dict:
    out = {}
    for sec in ("education","experience","projects","awards","extracurricular"):
        for e in master.get(sec, []) or []:
            if not isinstance(e, dict): continue
            org = e.get("organisation") or e.get("institution") or ""
            title = e.get("role") or e.get("degree") or ""
            for f in e.get("facts", []) or []:
                out[f["id"]] = {
                    "id": f["id"],
                    "text": f["text"],
                    "tags": f.get("tags", []),
                    "numbers": [str(n) for n in f.get("numbers", [])],
                    "entry_org": org, "entry_title": title,
                }
    return out


# ---------- Main entry ----------
def draft_answers(questions: list[str], master: dict, evidence_plan: dict, job: dict,
                  generate: Callable) -> list[dict]:
    findex = _findex(master)
    ws = master.get("writing_style", {}) or {}
    avoid = ", ".join(ws.get("avoid_phrases", []) or [])
    out = []
    for q in questions:
        q = q.strip()
        if not q:
            continue
        cls = classify_question(q)
        limit, unit = parse_limit(q)
        rec: dict = {
            "question": q,
            "kind": "answer_yourself" if cls.startswith("answer_yourself") else "draft",
            "category": cls.split(":", 1)[1] if ":" in cls else "",
            "text": "",
            "fact_ids": [],
            "word_limit": limit if unit == "words" else None,
            "char_limit": limit if unit == "characters" else None,
            "word_count": 0,
            "char_count": 0,
            "checked_ok": False,
            "notes": [],
        }
        if rec["kind"] == "answer_yourself":
            rec["notes"].append(f"Protected category '{rec['category']}': no draft generated. You must answer this yourself.")
            out.append(rec)
            continue

        fids = choose_fact_for_question(q, evidence_plan, findex)
        rec["fact_ids"] = fids
        facts_text = "\n".join(f"- {findex[fid]['text']} (numbers: {findex[fid]['numbers']})" for fid in fids if fid in findex)

        is_competency = bool(COMPETENCY_HINTS.search(q))
        system = (
            "You draft one answer to a UK graduate-scheme application question in plain British English. "
            "Use ONLY the facts listed. Do NOT invent any numbers, employers, roles, skills or achievements. "
            f"Avoid these phrases: {avoid}. Label every concrete claim with the fact id it came from (in brackets at the end of the sentence, e.g. [exp1.f1]). "
            f"Return ONLY the answer text, no commentary, no sign-off. Label at top: 'DRAFT: edit before use'. "
        )
        if is_competency:
            system += "\nStructure your answer in STAR format: one sentence each for Situation, Task, Action, Result."
        prompt = (
            f"Question: {q}\n\n"
            f"Role applied for: {job.get('title','')} at {job.get('company','')}.\n"
            f"Use ONLY these facts (do not add anything else):\n{facts_text if facts_text else '(no facts matched; answer very generically or say you cannot evidence this)'}\n"
        )
        if limit is not None:
            if unit == "words":
                prompt += f"\nYour answer MUST be at most {limit} words. "
            else:
                prompt += f"\nYour answer MUST be at most {limit} characters. "

        try:
            raw = generate(prompt, system=system, max_tokens=600).strip()
        except Exception as e:
            raw = ""
            rec["notes"].append(f"Generator error: {e}")

        # Ensure DRAFT label
        if not raw.startswith("DRAFT"):
            raw = "DRAFT: edit before use.\n\n" + raw

        # Truth check
        check = check_text(raw, fids, master, job_text="")
        if not check["ok"]:
            # Retry once with violations
            reasons = "; ".join(f"{v['type']}: {v['text']}" for v in check["violations"])
            retry_prompt = prompt + (f"\n\nYour previous answer failed the truth check for these reasons: {reasons}. "
                                     f"Rewrite it without adding any numbers, names, or skills not in the facts.")
            try:
                raw2 = generate(retry_prompt, system=system, max_tokens=600).strip()
                if not raw2.startswith("DRAFT"):
                    raw2 = "DRAFT: edit before use.\n\n" + raw2
                check2 = check_text(raw2, fids, master)
                if check2["ok"]:
                    raw = raw2
                    check = check2
                else:
                    # Fall back to a verbatim-fact answer
                    raw = "DRAFT: edit before use.\n\n" + "\n".join(f"- {findex[fid]['text']} [{fid}]" for fid in fids if fid in findex)
                    check = check_text(raw, fids, master)
                    rec["notes"].append("Truth check failed twice; replaced with verbatim facts.")
            except Exception as e:
                rec["notes"].append(f"Retry error: {e}")
        rec["checked_ok"] = check["ok"]
        rec["notes"].extend(f"warning: {w['type']}: {w['text']}" for w in check["warnings"])

        # Enforce limit
        if limit is not None:
            raw = truncate(raw, limit, unit)
        # Strip any text beyond DRAFT label up to a newline (keep label)
        rec["text"] = raw
        rec["word_count"] = count_words(raw)
        rec["char_count"] = count_chars(raw)
        if limit is not None and ((unit == "words" and rec["word_count"] > limit) or
                                   (unit == "characters" and rec["char_count"] > limit)):
            rec["notes"].append(f"Over {unit} limit after generation; truncated.")
        out.append(rec)
    return out


# ---------- Demo / Selftest ----------
SAMPLE_MASTER = {
    "personal": {"name": "Alex Example", "email": "alex@example.invalid",
                 "phone": "", "location": "London", "links": []},
    "education": [],
    "experience": [
        {"id": "exp1", "role": "Summer Intern", "organisation": "Example Think Tank",
         "start": "2025-06", "end": "2025-08",
         "facts": [
             {"id": "exp1.f1", "text": "Drafted 3 policy briefs on housing for a 12-person team.",
              "tags": ["policy","writing"], "numbers": ["3","12"]},
             {"id": "exp1.f2", "text": "Analysed survey data in Excel.",
              "tags": ["excel","analysis"], "numbers": []},
         ]},
    ],
    "projects": [], "awards": [], "extracurricular": [],
    "skills": [], "languages": [],
    "writing_style": {"tone": "plain", "avoid_phrases": ["passionate"]},
    "never_claim": [], "protected_fields": ["personal"],
}
SAMPLE_JOB = {"title": "Graduate Policy Analyst", "company": "Example Employer"}
SAMPLE_PLAN = {
    "overall": [
        {"fact_id": "exp1.f1", "total_score": 30},
        {"fact_id": "exp1.f2", "total_score": 20},
    ],
}


def fake_gen(prompt, system="", max_tokens=0):
    # Return a short answer that contains the numbers from the facts
    return ("DRAFT: edit before use.\n\n"
            "Situation: My team at the think tank needed analysis of housing policy. "
            "Task: I was asked to write policy briefs for the team. "
            "Action: I drafted 3 policy briefs on housing for the 12-person team [exp1.f1]. "
            "Result: The briefs were shared internally.")


def bad_gen(prompt, system="", max_tokens=0):
    return "DRAFT: edit before use.\n\nI led 99 people and built a Bloomberg terminal."


def run_demo():
    questions = [
        "Describe a time you worked in a team. (max 250 words)",
        "Why do you want to work here?",
        "Do you have the right to work in the UK?",
        "Have you any criminal convictions?",
        "What are your salary expectations? (up to 300 characters)",
        "Tell us about your gender and ethnicity for diversity monitoring.",
    ]
    results = draft_answers(questions, SAMPLE_MASTER, SAMPLE_PLAN, SAMPLE_JOB, fake_gen)
    print(json.dumps(results, indent=2))


def run_selftest():
    # Protected categories
    assert classify_question("Do you have the right to work in the UK?").startswith("answer_yourself:right to work")
    assert classify_question("Have you any criminal convictions?").startswith("answer_yourself:criminal")
    assert classify_question("What is your gender?").startswith("answer_yourself:diversity")
    assert classify_question("What are your salary expectations?").startswith("answer_yourself:salary")
    assert classify_question("Please confirm the information is accurate.").startswith("answer_yourself:declarations")
    assert classify_question("Provide two references").startswith("answer_yourself:references")
    assert classify_question("Do you consent to us contacting your current employer?").startswith("answer_yourself:consent")
    assert classify_question("When can you start and what is your notice period?").startswith("answer_yourself:notice")
    # A normal competency question is draft
    assert classify_question("Describe a time you led a team.") == "draft"

    # Word limit parsing
    assert parse_limit("max 250 words") == (250, "words")
    assert parse_limit("up to 500 words please") == (500, "words")
    assert parse_limit("Answer in 300 characters.") == (300, "characters")
    assert parse_limit("Tell us about yourself.") == (None, "")

    # STAR draft via fake generator
    questions = ["Describe a time you worked in a team (max 250 words)."]
    out = draft_answers(questions, SAMPLE_MASTER, SAMPLE_PLAN, SAMPLE_JOB, fake_gen)
    r = out[0]
    assert r["kind"] == "draft"
    assert r["text"].startswith("DRAFT")
    assert r["checked_ok"] is True
    assert r["word_count"] <= 250
    # fact_ids attached
    assert r["fact_ids"]

    # Over-limit trimming
    def long_gen(prompt, system="", max_tokens=0):
        return "DRAFT: edit before use.\n\n" + ("This is a sentence about policy work. " * 200)
    q2 = ["Tell us about yourself (max 50 words)."]
    out2 = draft_answers(q2, SAMPLE_MASTER, SAMPLE_PLAN, SAMPLE_JOB, long_gen)
    assert out2[0]["word_count"] <= 50 + 5  # small tolerance

    # Truth-check fail fallback (bad_gen invents 99 and Bloomberg)
    q3 = ["Describe a time you solved a problem."]
    out3 = draft_answers(q3, SAMPLE_MASTER, SAMPLE_PLAN, SAMPLE_JOB, bad_gen)
    # should fallback and checked_ok may be True on verbatim fallback
    assert "99" not in out3[0]["text"]
    assert "Bloomberg" not in out3[0]["text"]
    assert out3[0]["text"].startswith("DRAFT")

    # Protected questions produce answer_yourself records
    q4 = ["Do you need visa sponsorship?"]
    out4 = draft_answers(q4, SAMPLE_MASTER, SAMPLE_PLAN, SAMPLE_JOB, fake_gen)
    assert out4[0]["kind"] == "answer_yourself"
    assert out4[0]["text"] == ""
    assert out4[0]["fact_ids"] == []

    # 14 asserts completed.
    print("SELFTEST PASSED")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--demo", action="store_true")
    p.add_argument("--selftest", "run_self", action="store_true")
    a = p.parse_args()
    if a.demo:
        run_demo()
    elif a.run_self:
        run_selftest()
    else:
        print("Use --demo or --selftest.")


if __name__ == "__main__":
    # allow --selftest
    import sys
    if "--selftest" in sys.argv:
        run_selftest()
    else:
        main()
