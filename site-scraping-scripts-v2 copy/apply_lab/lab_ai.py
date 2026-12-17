"""The AI side of the lab: one message per page, only the boxes the script could not fill.

Copied from apply/ai_fill.py and rewritten. The message has two sections:
  1. About the applicant: the text in about_me.md (no CV).
  2. The questions: one numbered line each, in page order, e.g.
       3. Phone Device Type (Dropdown): Landline (Personal) ; Mobile (Personal)
       4. Why do you want this role? (Text)
The reply is one JSON object keyed by those numbers: {"3": "Mobile (Personal)", "4": "..."}.
A dropdown answer is used only if it is, character for character, one of the options. Anything else, or UNKNOWN, is
left blank for Alex. The real ai_client is imported (same key, quota, and log); nothing is copied from it.
"""
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[0] / "ai"))
import ai_client  # noqa: E402

ABOUT_ME = HERE / "about_me.md"
UNKNOWN = "UNKNOWN"
MAX_TEXT = 600
KIND_WORD = {"choice": "Dropdown", "listbox": "Dropdown", "radio": "Radio", "multichoice": "Pick any",
             "checkbox": "Checkbox", "text": "Text", "written": "Text", "date": "Date", "combo": "Text"}

SYSTEM = (
    "You fill in one page of a job application form for the applicant. Section 1 gives facts about the applicant. "
    "Section 2 lists the questions, numbered, each with its type. "
    "For a (Dropdown) or (Radio) question, reply with exactly one of its options, copied exactly as written. "
    "For a (Pick any) question, reply with a list of options, each copied exactly. "
    "For a (Checkbox) question, reply Yes or No. "
    "For a (Text) or (Date) question, reply with a short answer in the form the question asks for. "
    f"If the facts do not answer a question, reply {UNKNOWN} for it. Never invent a fact, and never guess. "
    'Reply as one JSON object whose keys are the question numbers, for example {"3": "...", "4": "' + UNKNOWN + '"}.'
)


def about_me():
    """about_me.md without its comment lines."""
    lines = ABOUT_ME.read_text(encoding="utf-8").splitlines()
    return "\n".join(l for l in lines if not l.lstrip().startswith("#")).strip()


def clean_options(opts):
    return [str(o) for o in (opts or []) if str(o).strip() not in ("", "1")]


def question_line(n, label, kind, opts):
    word = KIND_WORD.get(kind, "Text")
    options = clean_options(opts)
    if word in ("Dropdown", "Radio", "Pick any") and options:
        return f"{n}. {label} ({word}): " + " ; ".join(options)
    return f"{n}. {label} ({word}):"


def build_message(items, job=""):
    """items: [{"n", "label", "kind", "opts"}] in page order. Returns the message text sent as the prompt."""
    questions = "\n".join(question_line(i["n"], i["label"], i["kind"], i.get("opts")) for i in items)
    out = ["SECTION 1: ABOUT THE APPLICANT", about_me(), ""]
    if job:
        out += ["THE JOB", job, ""]
    out += ["SECTION 2: QUESTIONS", questions]
    return "\n".join(out)


def check_reply(items, reply):
    """{n: (answer, why)} where answer is the usable value or None, and why says what happened to it."""
    by_n = {str(i["n"]): i for i in items}
    got = {str(k): v for k, v in reply.items()} if isinstance(reply, dict) else {}
    result = {}
    for n, item in by_n.items():
        if n not in got:
            result[n] = (None, "no answer in the reply")
            continue
        a = got[n]
        word = KIND_WORD.get(item["kind"], "Text")
        options = clean_options(item.get("opts"))
        if a is None or str(a).strip() in ("", UNKNOWN):
            result[n] = (None, "the AI did not know")
        elif word == "Pick any" and options:
            picks = a if isinstance(a, list) else [a]
            bad = [p for p in picks if str(p) not in options]
            result[n] = (None, f"not an exact option: {bad[0]!r}") if bad or not picks else ([str(p) for p in picks], "exact match")
        elif word == "Checkbox":
            result[n] = (str(a), "ok") if str(a) in ("Yes", "No") else (None, f"not Yes or No: {a!r}")
        elif options and word in ("Dropdown", "Radio"):
            result[n] = (str(a), "exact match") if str(a) in options else (None, f"not an exact option: {a!r}")
        elif len(str(a)) > MAX_TEXT:
            result[n] = (None, f"longer than {MAX_TEXT} characters")
        else:
            result[n] = (str(a), "ok")
    return result


def ask(items, job=""):
    """One request for the page. Returns {"message", "raw", "answers": {n: (answer, why)}}. Raises ai_client errors.
    The saved-answer cache is not used: the lab always makes a real request, so every one is logged as a request."""
    message = build_message(items, job)
    raw = ai_client.ask(message, SYSTEM + "\nReply with one JSON value only, with no other text.",
                        feature="lab_page_ai", cache=False,
                        check=lambda t: isinstance(ai_client.parse_json(t), dict))
    return {"message": message, "raw": raw, "answers": check_reply(items, ai_client.parse_json(raw))}
