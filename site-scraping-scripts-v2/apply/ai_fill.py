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

NEVER_SENT = {
    "first_name", "last_name", "preferred_name", "email", "phone", "address_line1", "address_line2", "postcode",
    "county", "date_of_birth", "cv_file", "cover_letter_file", "linkedin", "website",
    "ethnicity", "religion", "gender", "sexual_orientation", "pronouns", "transgender", "cisgender", "disability",
    "veteran", "marital_status", "parental_status", "diversity_groups", "ni_community", "hispanic", "lgbt",
    "neurodivergent", "free_school_meals", "caring_responsibilities", "criminal_record", "reasonable_adjustments",
}
SYSTEM = (
    "You answer one question on a job application form for the applicant. Use only the applicant facts given. "
    "If the question has choices, reply with exactly one of them, copied exactly as written. "
    "If the facts do not answer it, reply null. Never invent a fact, and never guess. "
    'Reply as {"answer": "<choice or short answer>" or null}.'
)
# Questions Hugo has said to leave blank (14 Dec). The model is not asked; the rules have no stored answer for them.
LEAVE_BLANK = ("most recent employer", "current or most recent employer", "most recent job title")
_facts = None


def facts():
    """The CV and the applicant's non-identifying details, read once per process."""
    global _facts
    if _facts is None:
        import apply
        cv = json.loads((HERE / "me" / "cv.json").read_text(encoding="utf-8"))
        me = apply.load_me()
        _facts = {
            "cv": {k: cv.get(k) for k in ("summaries", "sections", "skills") if cv.get(k)},
            "details": {k: v for k, v in me.items() if k not in NEVER_SENT and v not in (None, "")},
        }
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
