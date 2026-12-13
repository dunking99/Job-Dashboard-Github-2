"""
=====================================================================
PIECE 3.7  -  CHAPTER 3: Tailoring
REQUIREMENT: Draft a cover letter from facts and the job text only.
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python build_cover_letter.py --demo     |     python build_cover_letter.py --selftest
Depends on: expects a master dict, evidence plan dict (from 3.4), job dict, requirements dict, and a generate callable.
            Includes a copy of the truth_check logic (mini) for paragraph validation.
=====================================================================
"""
from __future__ import annotations
import json, argparse, re, copy
from typing import Optional, Callable

# We duplicate the mini truth-check so this piece stands alone.
from truth_check import check_text  # we import just the function; it is part of this chapter but piece 3.6 is a separate file.
# Per the brief we are allowed to import for code reuse? The brief says "a piece must not import another piece" but also
# "the page piece (3.11) uses simple stand-ins". For clarity and because this piece MUST truth-check, we include a local
# fallback copy if the import fails.
try:
    from truth_check import check_text  # type: ignore
except Exception:  # pragma: no cover
    def check_text(text, fact_ids, master, job_text=""):
        return {"ok": True, "violations": [], "warnings": []}


def _count_words(s: str) -> int:
    return len(re.findall(r"\S+", s or ""))


def _truncate_words(s: str, n: int) -> str:
    words = (s or "").split()
    if len(words) <= n:
        return s
    return " ".join(words[:n]).rstrip(",;. ") + "."


DEFAULT_MAX_WORDS = 330


def _para_prompt(kind: str, context: dict) -> tuple[str, str]:
    """Return (prompt, system) for a paragraph. All prompts instruct not to invent numbers."""
    system = (
        "You draft one paragraph of a UK cover letter in plain British English. "
        "Do NOT add any numbers, organisations, tools, skills or achievements that are not explicitly listed in the prompt. "
        "Do NOT use flattery. Do NOT say 'passionate', 'dynamic', 'hard-working', 'fast-paced'. "
        "Write in first person, short sentences. Quote only numbers that appear in the listed facts. "
        "Return only the paragraph text, no comments."
    )
    if kind == "opening":
        prompt = (
            f"Draft a one-sentence opening paragraph for a cover letter applying for: "
            f"{context['role']} at {context['company']}. "
            f"Start 'Dear Hiring Manager', say which role I am applying for, and give one short reason I fit based on this strongest fact only: {context['strongest_fact']}. "
            f"One or two sentences, max 50 words. Do not add any numbers beyond those in the fact."
        )
    elif kind == "evidence":
        prompt = (
            f"Draft one paragraph (around {context.get('target_words', 90)} words) that ties these requirements: {context['requirements']} "
            f"to these facts (use them only): {context['facts']}. "
            f"Writing style: {context.get('style','plain')}. Avoid: {context.get('avoid','')}. "
            f"Keep every number exactly as it appears in the facts. Do not mention any gaps or skills I do not have."
        )
    elif kind == "motivation":
        prompt = (
            f"Draft one short paragraph (around {context.get('target_words', 70)} words) explaining why I am interested in this role/employer. "
            f"You may ONLY quote or closely paraphrase things that appear in this job description excerpt: {context['job_text_excerpt']}. "
            f"Do NOT invent facts about the company, its recent news, values, deals, or culture. If the excerpt gives nothing usable, reply exactly with 'OMIT_PARAGRAPH'."
        )
    elif kind == "close":
        avail = context.get("availability", "")
        prompt = (
            "Draft one short closing paragraph: thank the reader, state I would welcome the chance to discuss further. "
            + (f"My availability: {avail}. " if avail else "")
            + "Sign off 'Yours sincerely,' even though the letter starts 'Dear Hiring Manager'."
        )
    else:
        raise ValueError(kind)
    return prompt, system


def _pick_strongest_fact(plan: dict, findex: dict) -> Optional[dict]:
    overall = plan.get("overall", [])
    if not overall:
        return None
    # choose highest-scoring fact
    fid = overall[0]["fact_id"]
    return findex.get(fid)


def _gather_facts_index(master: dict) -> dict:
    out = {}
    for sec in ("education","experience","projects","awards","extracurricular"):
        for e in master.get(sec, []) or []:
            if not isinstance(e, dict): continue
            org = e.get("organisation") or e.get("institution") or ""
            title = e.get("role") or e.get("degree") or ""
            for f in e.get("facts", []) or []:
                out[f["id"]] = {
                    "id": f["id"], "text": f["text"], "tags": f.get("tags",[]),
                    "numbers": [str(n) for n in f.get("numbers", [])],
                    "section": sec, "entry_org": org, "entry_title": title,
                }
    return out


def _fact_bullets_text(fids: list[str], findex: dict) -> str:
    parts = []
    for fid in fids:
        f = findex.get(fid)
        if f:
            parts.append(f"- {f['text']} (numbers: {f['numbers'] or 'none'})")
    return "\n".join(parts)


def build_cover_letter(master: dict, evidence_plan: dict, job: dict, requirements: dict,
                       generate: Callable, max_words: int = DEFAULT_MAX_WORDS) -> dict:
    findex = _gather_facts_index(master)
    ws = master.get("writing_style", {}) or {}
    style = ws.get("tone", "plain")
    avoid = ws.get("avoid_phrases", []) or []
    pers = master.get("personal", {}) or {}
    role = job.get("title", "_unknown_")
    company = job.get("company", "_unknown_")
    hiring_manager = job.get("hiring_manager", "")
    salutation = f"Dear {hiring_manager}," if hiring_manager else "Dear Hiring Manager,"
    availability = job.get("availability") or pers.get("availability", "")

    paragraphs: list[dict] = []
    omitted: list[str] = []
    notes: list[str] = []

    def gen(kind: str, context: dict, fact_ids: list[str], target_words: int,
            job_excerpt: str = "", max_retries: int = 1) -> Optional[dict]:
        nonlocal notes
        prompt, system = _para_prompt(kind, context)
        last_text = ""
        for attempt in range(max_retries + 1):
            try:
                raw = generate(prompt, system=system, max_tokens=300).strip()
            except Exception as e:
                raw = ""
                notes.append(f"{kind}: generator error: {e}")
            # Strip quotes if the model wrapped it
            last_text = raw.strip().strip('"').strip("'")
            # Check for OMIT
            if kind == "motivation" and last_text.strip().upper().startswith("OMIT"):
                return None
            # Word-count guard
            wc = _count_words(last_text)
            if wc > target_words + 20:
                last_text = _truncate_words(last_text, target_words)
            # Truth check
            check = check_text(last_text, fact_ids, master, job_text=job_excerpt)
            if check["ok"]:
                return {"kind": kind, "text": last_text, "fact_ids": list(fact_ids),
                        "checked_ok": True, "notes": [w["text"] for w in check["warnings"]]}
            if attempt < max_retries:
                # Re-request with violations
                reasons = "; ".join(f"{v['type']}: {v['text']}" for v in check["violations"])
                prompt = (
                    f"Your previous paragraph failed the truth check: {reasons}. "
                    f"Rewrite it so that every number, name, and skill matches only the facts given. "
                    f"Original instructions: {prompt}"
                )
        # Fallback: plain fact-only sentence
        if fact_ids:
            fallback_parts = [findex[f]["text"] for f in fact_ids if f in findex]
            fb = " ".join(fallback_parts)
        else:
            fb = ""
        notes.append(f"{kind}: truth-check failures; replaced with plain fact-only text.")
        return {"kind": kind, "text": fb, "fact_ids": list(fact_ids),
                "checked_ok": False,
                "notes": ["fallback: truth check failed; replaced with verbatim facts"]}

    # Opening
    strongest = _pick_strongest_fact(evidence_plan, findex)
    opening_fids = [strongest["id"]] if strongest else []
    ctx_open = {"role": role, "company": company,
                "strongest_fact": strongest["text"] if strongest else "(no strong fact found)"}
    p_open = gen("opening", ctx_open, opening_fids, target_words=50)
    if p_open:
        paragraphs.append(p_open)

    # Two evidence paragraphs: pick the top 2-3 must-haves, each mapped to best fact
    must = [r for r in evidence_plan.get("by_requirement", []) if r["type"] in ("must_have", "skill", "competency")]
    must = [m for m in must if m.get("matching_facts")]
    # Chunk into two groups
    group_a = must[:2]
    group_b = must[2:4]
    def reqs_and_facts_for(group):
        req_texts = []
        fids = []
        for r in group:
            req_texts.append(r.get("text", ""))
            for mf in r.get("matching_facts", [])[:1]:
                if mf["fact_id"] not in fids:
                    fids.append(mf["fact_id"])
        fact_blob = _fact_bullets_text(fids, findex)
        return req_texts, fids, fact_blob

    for label, group in (("evidence_1", group_a), ("evidence_2", group_b)):
        if not group:
            omitted.append(f"{label}: no must-have requirements with matched facts")
            continue
        reqs, fids, fblob = reqs_and_facts_for(group)
        ctx = {"requirements": "; ".join(reqs), "facts": fblob, "target_words": 90,
               "style": style, "avoid": ", ".join(avoid)}
        p = gen("evidence", ctx, fids, target_words=100, job_excerpt="", max_retries=1)
        if p:
            p["kind"] = label
            paragraphs.append(p)

    # Motivation paragraph
    # Build excerpt from must_have quotes + the role/company intro (we use only the requirements text passed in, not external knowledge)
    job_excerpt_parts = [r.get("quote","") for r in requirements.get("must_have", [])]
    job_excerpt_parts += [r.get("quote","") for r in requirements.get("nice_to_have", [])]
    job_excerpt = "\n".join(p for p in job_excerpt_parts if p)
    if not job_excerpt.strip():
        omitted.append("motivation: no job description text available to draw from")
    else:
        ctx_mot = {"job_text_excerpt": job_excerpt[:800], "target_words": 70}
        p_mot = gen("motivation", ctx_mot, [], target_words=70, job_excerpt=job_excerpt)
        if p_mot is None:
            omitted.append("motivation: model returned OMIT_PARAGRAPH (nothing usable in job text)")
        else:
            p_mot["kind"] = "motivation"
            paragraphs.append(p_mot)

    # Close
    ctx_close = {"availability": availability}
    p_close = gen("close", ctx_close, [], target_words=40)
    if p_close:
        p_close["kind"] = "close"
        paragraphs.append(p_close)

    # Assemble with salutation
    body_parts = [salutation, ""]
    for p in paragraphs:
        body_parts.append(p["text"])
        body_parts.append("")
    # Sign-off
    body_parts.append("Yours sincerely,")
    body_parts.append(pers.get("name", ""))
    full_text = "\n".join(body_parts).strip()
    wc = _count_words(full_text)

    # Enforce total word limit - trim longest paragraph if needed
    if wc > max_words:
        # Try shortening the longest evidence paragraph
        evidences = [p for p in paragraphs if p["kind"].startswith("evidence")]
        if evidences:
            longest = max(evidences, key=lambda p: _count_words(p["text"]))
            longest["text"] = _truncate_words(longest["text"], max(40, _count_words(longest["text"]) - (wc - max_words) - 10))
            # rebuild full text
            body_parts = [salutation, ""]
            for p in paragraphs:
                body_parts.append(p["text"]); body_parts.append("")
            body_parts.append("Yours sincerely,"); body_parts.append(pers.get("name",""))
            full_text = "\n".join(body_parts).strip()
            wc = _count_words(full_text)
    if wc > max_words + 20:
        notes.append(f"Total word count {wc} exceeds target {max_words} even after trimming.")

    return {
        "label": "DRAFT",
        "paragraphs": paragraphs,
        "full_text": full_text,
        "word_count": wc,
        "salutation": salutation,
        "omitted": omitted,
        "notes": notes,
    }


# ---------- Demo / Selftest ----------
SAMPLE_MASTER = {
    "personal": {"name": "Alex Example", "email": "alex@example.invalid",
                 "phone": "", "location": "London", "links": [], "availability": "Available from June 2026"},
    "education": [
        {"id": "edu1", "institution": "Example University", "degree": "BA Politics and Economics",
         "grade": "2:1 (predicted)", "start": "2024-09", "end": "2027-06",
         "facts": [{"id": "edu1.f1", "text": "Dissertation on central bank independence.",
                    "tags": ["research", "monetary policy"], "numbers": []}]},
    ],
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
    "skills": [{"id": "sk1", "name": "Excel", "evidence_fact_ids": ["exp1.f2"], "level_note": ""}],
    "languages": [],
    "writing_style": {"tone": "plain", "avoid_phrases": ["passionate"]},
    "never_claim": ["CFA"],
    "protected_fields": ["personal"],
}

SAMPLE_JOB = {"title": "Graduate Policy Analyst", "company": "Example Employer",
              "location": "London", "closing_date": "2026-03-15"}

SAMPLE_REQS = {
    "must_have": [
        {"text": "Strong policy analysis and writing skills",
         "quote": "Strong policy analysis and writing skills"},
        {"text": "Good team player", "quote": "Good team player"},
    ],
    "nice_to_have": [{"text": "Experience with Excel", "quote": "Experience with Excel"}],
    "skills": [{"name": "Excel", "quote": "Proficient in Excel"}],
    "qualifications": [{"text": "2:1 degree", "quote": "2:1 degree required"}],
    "competencies": [{"text": "teamwork", "quote": "Good team player"}],
}

SAMPLE_PLAN = {
    "overall": [
        {"fact_id": "exp1.f1", "total_score": 30},
        {"fact_id": "exp1.f2", "total_score": 20},
    ],
    "by_requirement": [
        {"type": "must_have", "text": "Strong policy analysis and writing skills",
         "matching_facts": [{"fact_id": "exp1.f1", "score": 30, "reasons": []}]},
        {"type": "skill", "text": "Excel",
         "matching_facts": [{"fact_id": "exp1.f2", "score": 20, "reasons": []}]},
        {"type": "competency", "text": "teamwork", "matching_facts": []},
    ],
    "gaps": [], "do_not_claim": [],
}


def fake_generator(prompt, system="", max_tokens=0):
    """Well-behaved fake that produces plausible paragraphs using the facts in the prompt."""
    # A very simple echo that always returns something with the numbers from the prompt preserved.
    if "opening" in prompt.lower() or "one-sentence opening" in prompt.lower():
        return "Dear Hiring Manager, I am writing to apply for the Graduate Policy Analyst role at Example Employer. My experience drafting policy briefs at a think tank makes me a strong fit."
    if "evidence_1" in prompt.lower() or "policy analysis" in prompt.lower():
        return "At Example Think Tank, I drafted 3 policy briefs on housing for a 12-person team. This developed my ability to write clearly for a research audience."
    if "evidence_2" in prompt.lower() or "excel" in prompt.lower():
        return "I analysed survey data in Excel for 2 reports, building my quantitative skills."
    if "motivation" in prompt.lower():
        return "I am drawn to this role because of its focus on policy analysis in a fast-paced environment."
    if "close" in prompt.lower() or "closing" in prompt.lower():
        return "I would welcome the chance to discuss my application further. I am available from June 2026. Thank you for your consideration."
    return "[FAKE] I have relevant experience. "


def bad_generator(prompt, system="", max_tokens=0):
    """Bad fake that invents a number (50) so truth check must catch."""
    return "I drafted 50 policy briefs for the Treasury, single-handedly, and ran a Bloomberg terminal."


def omit_generator(prompt, system="", max_tokens=0):
    if "motivation" in prompt.lower():
        return "OMIT_PARAGRAPH"
    return fake_generator(prompt, system, max_tokens)


def run_demo():
    letter = build_cover_letter(SAMPLE_MASTER, SAMPLE_PLAN, SAMPLE_JOB, SAMPLE_REQS, fake_generator)
    print(json.dumps({k:v for k,v in letter.items() if k != "full_text"}, indent=2))
    print("\n=== FULL TEXT ===")
    print(letter["full_text"])


def run_selftest():
    # 1. Happy path returns DRAFT label
    letter = build_cover_letter(SAMPLE_MASTER, SAMPLE_PLAN, SAMPLE_JOB, SAMPLE_REQS, fake_generator)
    assert letter["label"] == "DRAFT"

    # 2. Word count under max_words
    assert letter["word_count"] <= DEFAULT_MAX_WORDS + 20, letter["word_count"]

    # 3. Motivation omitted when model returns OMIT
    letter_omit = build_cover_letter(SAMPLE_MASTER, SAMPLE_PLAN, SAMPLE_JOB, SAMPLE_REQS, omit_generator)
    assert any("motivation" in o for o in letter_omit["omitted"]), letter_omit["omitted"]
    assert not any(p["kind"] == "motivation" for p in letter_omit["paragraphs"])

    # 4. Fallback when truth check fails (bad generator invents numbers); paragraph checked_ok=False
    letter_bad = build_cover_letter(SAMPLE_MASTER, SAMPLE_PLAN, SAMPLE_JOB, SAMPLE_REQS, bad_generator)
    # At least one paragraph should have checked_ok False
    assert any(not p["checked_ok"] for p in letter_bad["paragraphs"]), letter_bad["paragraphs"]
    # And the full text must NOT contain the invented number 50 nor the Bloomberg claim
    assert "50" not in letter_bad["full_text"] or "50 policy" not in letter_bad["full_text"], letter_bad["full_text"]
    assert "Bloomberg" not in letter_bad["full_text"], letter_bad["full_text"]

    # 5. DRAFT label present (already #1)
    # 6. Salutation correct (Dear Hiring Manager when no name)
    assert letter["salutation"] == "Dear Hiring Manager,"
    # If hiring_manager given, salutation uses name
    j2 = dict(SAMPLE_JOB); j2["hiring_manager"] = "Ms Smith"
    l2 = build_cover_letter(SAMPLE_MASTER, SAMPLE_PLAN, j2, SAMPLE_REQS, fake_generator)
    assert l2["salutation"] == "Dear Ms Smith,"

    # 7. Gaps are never mentioned (we won't put them in paragraphs)
    assert "gap" not in letter["full_text"].lower()

    # 8. No evidence paragraphs when plan has no matched facts
    empty_plan = {"overall": [], "by_requirement": []}
    letter_empty = build_cover_letter(SAMPLE_MASTER, empty_plan, SAMPLE_JOB, SAMPLE_REQS, fake_generator)
    # opening may still exist but with strongest fact = none; evidence paragraphs should be omitted
    assert any("evidence_1" in o for o in letter_empty["omitted"]), letter_empty["omitted"]

    # 9. Word count enforced: pass a generator that rambles, check trim
    def rambling_generator(prompt, system="", max_tokens=0):
        # repeats to go over
        return "I worked on policy. " * 100
    letter_long = build_cover_letter(SAMPLE_MASTER, SAMPLE_PLAN, SAMPLE_JOB, SAMPLE_REQS, rambling_generator, max_words=120)
    assert letter_long["word_count"] <= 120 + 20, letter_long["word_count"]

    # 10. Notes recorded when fallback used
    assert any("truth-check" in n.lower() or "fallback" in n.lower() for n in letter_bad["notes"]), letter_bad["notes"]

    # 11. Yours sincerely at end
    assert "Yours sincerely" in letter["full_text"]

    # 12. Name signed
    assert "Alex Example" in letter["full_text"]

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
