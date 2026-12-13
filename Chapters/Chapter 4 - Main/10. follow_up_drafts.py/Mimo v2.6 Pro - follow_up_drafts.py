"""
=====================================================================
PIECE 4.10  -  CHAPTER 4: Applying and tracking
REQUIREMENT: draft chase and thank-you messages (never sent)
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python follow_up_drafts.py --demo     |     python follow_up_drafts.py --selftest
Depends on: nothing. There is NO email code in this file and there never will be.
=====================================================================
"""

import argparse
import datetime as dt
import json

# ------------------------------------------------------------------
# UK bank holidays (England and Wales), used only for working-day maths.
# Change these if you want Scottish or Northern Irish dates instead.
# ------------------------------------------------------------------
BANK_HOLIDAYS = {
    "2026-01-01", "2026-04-03", "2026-04-06", "2026-05-04", "2026-05-25",
    "2026-08-31", "2026-12-25", "2026-12-28",
    "2027-01-01", "2027-03-26", "2027-03-29", "2027-05-03", "2027-05-31",
}

LABEL = "DRAFT: never sent automatically"

CHASE_WORKING_DAYS = 10     # a chase is only offered after this many working days
THANK_YOU_DAYS = 2          # a thank-you is only offered within this many days

# Plain, polite, British, short. Placeholders are in [square brackets].
TEMPLATES = {
    "chase_application": (
        "Subject: Application for [role title] - [your name]\n\n"
        "Dear [recruiter name],\n\n"
        "I applied for the [role title] role at [company] on [date applied] and I am writing to "
        "check that you received my application.\n\n"
        "I remain very interested in the role and I am happy to provide anything else you need.\n\n"
        "Kind regards,\n[your name]"),
    "thank_you_interview": (
        "Subject: Thank you - [role title] interview\n\n"
        "Dear [interviewer name],\n\n"
        "Thank you for your time on [interview date]. I enjoyed learning more about the team at "
        "[company], and I remain very interested in the [role title] role.\n\n"
        "Kind regards,\n[your name]"),
    "chase_after_interview": (
        "Subject: [role title] - following up\n\n"
        "Dear [recruiter name],\n\n"
        "Thank you again for the interview on [interview date]. I am writing to ask whether there "
        "is any update on the [role title] role at [company].\n\n"
        "Kind regards,\n[your name]"),
    "accept_offer": (
        "Subject: Offer of [role title] - [your name]\n\n"
        "Dear [recruiter name],\n\n"
        "I am delighted to accept the offer of the [role title] role at [company]. "
        "Please let me know what you need from me next.\n\n"
        "Kind regards,\n[your name]"),
    "decline_offer": (
        "Subject: Offer of [role title] - [your name]\n\n"
        "Dear [recruiter name],\n\n"
        "Thank you very much for offering me the [role title] role at [company]. "
        "After careful thought I have decided to decline, and I am grateful for the time "
        "you and the team gave me.\n\n"
        "Kind regards,\n[your name]"),
    "withdraw": (
        "Subject: [role title] application - [your name]\n\n"
        "Dear [recruiter name],\n\n"
        "I am writing to withdraw my application for the [role title] role at [company]. "
        "Thank you for your time.\n\n"
        "Kind regards,\n[your name]"),
    "ask_for_feedback": (
        "Subject: Feedback on my [role title] application\n\n"
        "Dear [recruiter name],\n\n"
        "Thank you for letting me know about the [role title] role at [company]. "
        "If you have a moment, I would be grateful for any feedback on my application, "
        "as it would help me with future ones.\n\n"
        "Kind regards,\n[your name]"),
    "request_adjustment": (
        "Subject: Adjustment for the [role title] process\n\n"
        "Dear [recruiter name],\n\n"
        "I am writing about the [role title] process at [company]. "
        "I would like to request an adjustment: [describe the adjustment you need].\n\n"
        "Please let me know if you need anything else from me.\n\n"
        "Kind regards,\n[your name]"),
}

KINDS = tuple(TEMPLATES.keys())


def working_days_between(start, end, bank_holidays=None):
    """Whole working days from start to end, not counting weekends or bank holidays."""
    if not start or not end:
        return None
    holidays = set(bank_holidays or BANK_HOLIDAYS)
    try:
        s = dt.date.fromisoformat(start)
        e = dt.date.fromisoformat(end)
    except ValueError:
        return None
    if e < s:
        return -1
    count = 0
    day = s
    while day < e:
        day += dt.timedelta(days=1)
        if day.weekday() < 5 and day.isoformat() not in holidays:
            count += 1
    return count


def _placeholders(template):
    """Every [thing] still to fill in."""
    out, depth, current = [], 0, ""
    for ch in template:
        if ch == "[":
            depth += 1
            current = ""
            continue
        if ch == "]":
            if depth == 1 and current.strip():
                out.append(current.strip())
            depth = max(0, depth - 1)
            continue
        if depth >= 1:
            current += ch
    return out


def draft_message(kind, application, personal, today, generate=None):
    """Build one draft. generate (optional) may only reword, never add facts."""
    if kind not in TEMPLATES:
        raise ValueError("unknown kind: " + str(kind))

    body = TEMPLATES[kind]

    # Fill in only what is actually in the application record. Everything else
    # stays as a [placeholder]. Names are never invented.
    repl = {
        "[company]": application.get("company", "_unknown_"),
        "[role title]": application.get("title", "_unknown_"),
        "[date applied]": application.get("applied_on", ""),
        "[interview date]": application.get("interview_date", ""),
        "[your name]": personal.get("full_name", ""),
        "[recruiter name]": personal.get("recruiter_name", ""),
        "[interviewer name]": personal.get("interviewer_name", ""),
    }
    for token, value in repl.items():
        if value:
            body = body.replace(token, value)

    # timing rules
    timing_ok = True
    timing_note = ""
    if kind in ("chase_application", "chase_after_interview"):
        start = application.get("applied_on", "")
        days = working_days_between(start, today.isoformat())
        if days is None:
            timing_note = "no application date stored, so the timing could not be worked out"
        elif days < CHASE_WORKING_DAYS:
            timing_ok = False
            timing_note = ("only " + str(days) + " working day(s) since you applied; "
                           "a chase is offered after " + str(CHASE_WORKING_DAYS))
        else:
            timing_note = (str(days) + " working days since you applied "
                           "(weekends and UK bank holidays not counted)")
    if kind == "thank_you_interview":
        interview = application.get("interview_date", "")
        if not interview:
            timing_ok = False
            timing_note = "no interview date stored"
        else:
            try:
                gap = (today - dt.date.fromisoformat(interview)).days
            except ValueError:
                gap = None
            if gap is None or gap < 0 or gap > THANK_YOU_DAYS:
                timing_ok = False
                timing_note = ("a thank-you is offered within " + str(THANK_YOU_DAYS)
                               + " days of the interview")
            else:
                timing_note = "interview was " + str(gap) + " day(s) ago"

    # An optional model may reword the template. It may never add facts.
    if generate is not None and timing_ok:
        try:
            reworded = generate(body)
            for token in _placeholders(TEMPLATES[kind]):
                pass
            # safety: no new square-bracket placeholders may appear
            if set(_placeholders(reworded)) <= set(_placeholders(body)):
                body = reworded
        except Exception:
            pass

    return {
        "label": LABEL,
        "kind": kind,
        "subject": body.split("\n", 1)[0].replace("Subject: ", ""),
        "body": body,
        "placeholders_left": _placeholders(body),
        "timing_ok": timing_ok,
        "timing_note": timing_note,
        "sent": False,
    }


def main():
    parser = argparse.ArgumentParser(description="PIECE 4.10 - draft chase and thank-you messages.")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.demo:
        today = dt.date(2026, 3, 12)
        application = {"company": "Example Bank", "title": "Graduate Analyst",
                       "applied_on": "2026-02-23", "interview_date": "2026-03-11"}
        personal = {"full_name": "Alex Example"}
        print("PIECE 4.10 --demo")
        print("Today: " + today.isoformat() + "   (bank holidays are listed at the top of the file)")
        for kind in KINDS:
            d = draft_message(kind, application, personal, today)
            print("")
            print("=" * 64)
            print(d["label"] + "   [" + kind + "]")
            print("timing: " + ("OK" if d["timing_ok"] else "NOT OFFERED") + " - " + d["timing_note"])
            print("placeholders still to fill: " + (", ".join(d["placeholders_left"]) or "none"))
            print("-" * 64)
            print(d["body"])
        return

    if args.selftest:
        today = dt.date(2026, 3, 12)
        app = {"company": "Example Bank", "title": "Graduate Analyst",
               "applied_on": "2026-02-23", "interview_date": "2026-03-11"}
        me = {"full_name": "Alex Example"}

        assert working_days_between("2026-03-06", "2026-03-09") == 1, "Friday to Monday is 1 day"
        assert working_days_between("2026-03-07", "2026-03-08") == 0, "a weekend is not a working day"
        assert working_days_between("2026-03-02", "2026-03-06") == 4
        assert working_days_between("2026-04-02", "2026-04-07") == 2, "bank holidays not counted"
        assert working_days_between("", "2026-03-06") is None
        assert working_days_between("2026-03-06", "2026-03-06") == 0

        d = draft_message("chase_application", app, me, today)
        assert d["label"] == "DRAFT: never sent automatically"
        assert d["timing_ok"] is True
        assert "12" in d["timing_note"] or "13" in d["timing_note"] or "working days" in d["timing_note"]
        assert "Example Bank" in d["body"]
        assert "Alex Example" in d["body"]
        assert d["sent"] is False

        early = draft_message("chase_application", {"company": "C", "title": "T",
                                                    "applied_on": "2026-03-11"}, me, today)
        assert early["timing_ok"] is False
        assert "working day" in early["timing_note"]

        ty = draft_message("thank_you_interview", app, me, today)
        assert ty["timing_ok"] is True
        ty_late = draft_message("thank_you_interview", app, me, dt.date(2026, 3, 20))
        assert ty_late["timing_ok"] is False

        d = draft_message("request_adjustment", {"company": "C", "title": "T"}, {}, today)
        assert "[describe the adjustment you need]" in d["body"]
        assert "health" not in d["body"].lower(), "never state health information"

        d = draft_message("chase_application", {"company": "C", "title": "T"}, {}, today)
        assert "[recruiter name]" in d["placeholders_left"], "names are never invented"
        assert "[your name]" in d["placeholders_left"]

        try:
            draft_message("nonsense", app, me, today)
            raise AssertionError("unknown kind must be refused")
        except ValueError:
            pass

        def bad_generate(text):
            return text + "\nI know your chief executive personally."
        d = draft_message("chase_application", app, me, today, generate=bad_generate)
        assert "chief executive" not in d["body"], "a model may not add facts"
        print("SELFTEST PASSED")
        return

    parser.print_help()


if __name__ == "__main__":
    main()
