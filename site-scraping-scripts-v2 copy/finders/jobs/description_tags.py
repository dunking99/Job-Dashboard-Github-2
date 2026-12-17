"""Tags worked out from a job's description, when its card is opened (Rate 25 and the job panel). Rules only, no AI.

Two kinds, both shown as they are written so you can judge them:
  "Final/penultimate year"   the description asks for students in that year
  "Currently studying"       the description asks for someone still on a course
  "Asks for N yrs experience" the first "N years ... experience" phrase found

A copy of the study rules in requirements/extract_requirements.py (kept separate so this server does not
import that script, which loads the whole finder). Edit both if the wording changes.
"""
import re

YEAR_RX = re.compile(r"penultimate|final[- ]year|in (the )?(final|penultimate|second|third) year", re.I)
STUDYING_RX = re.compile(r"currently (enrolled|studying|pursuing|undertaking)|must be (a |an )?(current )?(student|enrolled)|"
                         r"enrolled (at|in|on) (a )?(university|degree|an? )|undergraduate student|returning to (university|your studies)", re.I)
EXPERIENCE_RX = re.compile(r"(\d+)\s*\+?\s*(?:years?|yrs?)(?:['’]s?)?\s+(?:of\s+)?(?:[\w-]+\s+){0,3}experience", re.I)
# "more than 85 years of experience" is the company's history, not a requirement
HISTORY_RX = re.compile(r"(more than|in excess of|established|since)\s*$", re.I)


def experience_tag(t):
    """First 'N years experience' that reads as a requirement (1-30 years, not company history)."""
    for m in EXPERIENCE_RX.finditer(t):
        if not 1 <= int(m.group(1)) <= 30 or HISTORY_RX.search(t[:m.start()]):
            continue
        return f"Asks for {m.group(1)} yrs experience"
    return None


def description_tags(text):
    """Description text -> list of short tags (empty if nothing found or no text)."""
    t = text or ""
    out = []
    if YEAR_RX.search(t):
        out.append("Final/penultimate year")
    elif STUDYING_RX.search(t):
        out.append("Currently studying")
    tag = experience_tag(t)
    if tag:
        out.append(tag)
    return out
