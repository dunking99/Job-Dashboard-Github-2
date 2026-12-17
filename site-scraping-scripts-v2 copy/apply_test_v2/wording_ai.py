"""For a wording the rules don't know, ask the AI which type it is (answer_types.py).

The AI only picks a type: the answer is always the applicant's own stored one, and nothing about
the applicant is sent, only the question and its choices. Used while filling a form, never by a page
that is only being looked at. Replies are saved by ai_client, so a wording is asked once.
"""
import json
import re
import sys
import time
from pathlib import Path

import answer_types

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ai"))
import ai_client  # noqa: E402

# Right to work and sponsorship depend on the country and on which way round the question is asked,
# so only the rules (or your own link) answer them.
NOT_OFFERED = {"right_to_work_uk", "needs_sponsorship_uk", "right_to_work_us", "needs_sponsorship_us",
               "right_to_work_eu", "needs_sponsorship_eu", "work_authorized_countries"}
# A question about somebody else: "Referee email" is not the applicant's email.
OTHER_PERSON = re.compile(r"\b(referee|reference|emergency|next of kin|manager|supervisor|friend|relative|colleague|"
                          r"parents?|guardian|partner|spouse)\b", re.I)
NO_QUESTION = re.compile(r"^\W*field[\s:_]", re.I)  # the box's internal name: its choices alone say too little

SYSTEM = """You match one question from a job application form to a type of stored answer.
Reply {"type": "<key>"} using a key from the list, or {"type": "none"}.
Pick a type only if the applicant's stored answer of that type, used as it stands, answers this exact question
about the applicant themself. Reply none if it asks for something narrower, broader or different; if a "yes"
would mean the opposite of the type's meaning; if it asks about skills, experience, motivation, salary or a
specific job; if it asks about another person; or if you are unsure. A wrong match is far worse than none.
Types (key: meaning, example wordings):
""" + "\n".join(f"{key}: {name} ({'; '.join(examples[:4])})" for key, name, _, examples in answer_types.TYPES
                if key not in NOT_OFFERED)

_off_until = 0.0


def suggest(label, options=None):
    """The type key for this wording, or None."""
    global _off_until
    if len(label) > 400 or OTHER_PERSON.search(label) or NO_QUESTION.search(label) or time.monotonic() < _off_until:
        return None
    keys = set(answer_types.NAMES) - NOT_OFFERED
    prompt = json.dumps({"question": label, "choices": list(options or [])[:40]}, ensure_ascii=False)
    try:
        reply = ai_client.ask_json(prompt, SYSTEM, feature="wording_type",
                                   check=lambda d: isinstance(d, dict) and d.get("type") in keys | {"none"})
    except (ai_client.AIOff, ai_client.AILimit) as e:
        print(f"  !  AI matching is off for 5 minutes: {e}")
        _off_until = time.monotonic() + 300
        return None
    except ai_client.AIError as e:
        print(f"  !  AI could not read a question: {e}")
        return None
    return None if reply["type"] == "none" else reply["type"]
