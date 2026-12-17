"""The AI side of the Test tab's fill: the model answers each box from the applicant's details.

The script side (apply.answer_for) answers from stored answers and rules. This side sends one box at a time:
its question, its choices, and the applicant's CV and non-identifying profile facts. Names, contact details,
addresses and sensitive questions are never sent (fill_page never asks about sensitive boxes anyway).
A reply is only used if it is one of the form's choices, or a short text. Otherwise the box stays blank.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "ai"))
import ai_client  # noqa: E402

SYSTEM = (
    "You answer one question on a job application form for the applicant. Use only the applicant facts given. "
    "If the question has choices, reply with exactly one of them, copied exactly as written. "
    "If the facts do not answer it, reply null. Never invent a fact, and never guess. "
    'Reply as {"answer": "<choice or short answer>" or null}.'
)
# Questions Alex has said to leave blank (14 Dec). The model is not asked; the rules have no stored answer for them.
LEAVE_BLANK = ("most recent employer", "current or most recent employer", "most recent job title")
_facts = None


def facts():
    """The applicant fact sheet (me/fact_sheet.txt), plain text in sections, read once per process. No CV."""
    global _facts
    if _facts is None:
        _facts = (HERE / "me" / "fact_sheet.txt").read_text(encoding="utf-8").strip()
    return _facts


def answer(label, kind, options=None):
    """(answer, source) for this box, or (None, None). Source 'guess: AI answered' so the Test tab asks you to check it."""
    if not label or len(label) > 400 or any(p in label.lower() for p in LEAVE_BLANK):
        return None, None
    choices = [str(o) for o in (options or []) if str(o).strip() not in ("", "1")]
    prompt = json.dumps({"question": label, "choices": choices[:60], "applicant": facts()}, ensure_ascii=False)

    def good(d):
        if not isinstance(d, dict) or "answer" not in d:
            return False
        a = d["answer"]
        if a is None:
            return True
        if choices:
            return str(a) in choices
        return isinstance(a, str) and len(a) <= 600

    try:
        reply = ai_client.ask_json(prompt, SYSTEM, feature="form_answer_ai", check=good)
    except (ai_client.AIOff, ai_client.AILimit, ai_client.AIError) as e:
        print(f"  !  AI could not answer this one: {e}")
        return None, None
    a = reply.get("answer")
    if a is None or str(a).strip() == "":
        return None, None
    return str(a), "guess: AI answered from your details"


PAGE_SYSTEM = (
    "You fill in the remaining boxes on one page of a job application form, for the applicant. "
    "The applicant fact sheet is plain text in sections. Use only facts on it. You may draw an obvious conclusion from "
    "them (for example, a mobile number means the phone type is Mobile). If the sheet does not give the answer, reply "
    "null. Never invent a fact and never guess. If a box has choices, reply with exactly one of them, copied exactly "
    "as written. "
    'Reply as {"answers": [{"id": "<id>", "answer": "<choice, text, or null>"}]}, with one entry per id.'
)


def page_prompt(questions):
    """(prompt, asked) for one page. Order: fact sheet, then the boxes (the instruction is PAGE_SYSTEM).
    questions: [{"id", "label", "options", optional "kind" and "required"}]. asked: id -> choices ([] for a text box)."""
    asked = {}
    boxes = []
    for q in questions:
        label = q.get("label") or ""
        if not label or len(label) > 400 or any(p in label.lower() for p in LEAVE_BLANK):
            continue
        choices = [str(o) for o in (q.get("options") or []) if str(o).strip() not in ("", "1")][:60]
        asked[str(q["id"])] = choices
        kind = q.get("kind") or ("choose one" if choices else "text")
        need = "required" if q.get("required") else "optional"
        lines = [f"id: {q['id']}", f"Question: {label}", f"Type: {kind} ({need})"]
        if choices:
            lines.append("Choices: " + " | ".join(choices))
        boxes.append("\n".join(lines))
    if not boxes:
        return None, asked
    return ("APPLICANT FACT SHEET\n\n" + facts() + "\n\nBOXES TO ANSWER\n\n" + "\n\n".join(boxes)), asked


def answer_page(questions):
    """One request for a whole page. Returns {id: (answer, source)} for the questions that got a usable answer.
    Each answer is checked on its own: a bad one is left out, not the whole page."""
    prompt, asked = page_prompt(questions)
    if prompt is None:
        return {}

    def well_formed(d):
        return isinstance(d, dict) and isinstance(d.get("answers"), list)

    try:
        reply = ai_client.ask_json(prompt, PAGE_SYSTEM, feature="form_page_ai", check=well_formed)
    except (ai_client.AIOff, ai_client.AILimit, ai_client.AIError) as e:
        print(f"  !  AI could not answer this page: {e}")
        return {}
    found = {}
    for entry in reply["answers"]:
        if not isinstance(entry, dict):
            continue
        qid, a = str(entry.get("id")), entry.get("answer")
        if qid not in asked or qid in found or a is None or str(a).strip() == "":
            continue
        a = str(a)
        if asked[qid] and a not in asked[qid]:
            continue
        if not asked[qid] and len(a) > 600:
            continue
        found[qid] = (a, "guess: AI answered from your details")
    return found
