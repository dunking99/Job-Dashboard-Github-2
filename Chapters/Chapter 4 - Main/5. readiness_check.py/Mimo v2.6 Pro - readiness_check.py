"""
=====================================================================
PIECE 4.5  -  CHAPTER 4: Applying and tracking
REQUIREMENT: check that I am ready to apply to a job
THIS FILE IS ONE STAND-ALONE PIECE. IT IS NOT AN APP.
Runs alone:  python readiness_check.py --demo     |     python readiness_check.py --selftest
Depends on: nothing
=====================================================================
"""

import argparse
import datetime as dt
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _days_between(today, date_text):
    """Whole days from today to the date. None when the date is empty or unusable."""
    if not date_text:
        return None
    try:
        return (dt.date.fromisoformat(date_text) - today).days
    except ValueError:
        return None


def check_ready(job, shortlist_row, documents, answers, today):
    """Return a list of {item, status, detail}. status is ok, warn or block."""
    out = []

    def add(item, status, detail):
        out.append({"item": item, "status": status, "detail": detail})

    # 1. deadline
    closing = job.get("closing_date", "")
    left = _days_between(today, closing)
    if not closing:
        add("Deadline", "warn", "no closing date: it may close early")
    elif left is None:
        add("Deadline", "warn", "the closing date could not be read: " + closing)
    elif left < 0:
        add("Deadline", "block", "the deadline passed on " + closing)
    elif left <= 2:
        add("Deadline", "warn", "only " + str(left) + " day(s) left (closes " + closing + ")")
    else:
        add("Deadline", "ok", str(left) + " days left (closes " + closing + ")")

    # 2. is the job still open
    status = job.get("status", "unknown")
    if status == "closed":
        add("Job open", "block", "this job is marked closed on " + (job.get("closed_on") or "_unknown_"))
    elif status == "unknown":
        add("Job open", "warn", "we do not know whether this job is still open")
    else:
        add("Job open", "ok", "the job is open")

    # 3. approved CV, and is it fresh
    cv = documents.get("cv")
    if not cv or not cv.get("approved"):
        add("CV", "block", "no approved CV for this job")
    else:
        age = _days_between(today, cv.get("approved_on", ""))
        if age is not None and abs(age) > 30:
            add("CV", "warn", "the approved CV is " + str(abs(age)) + " days old; it may be stale")
        else:
            add("CV", "ok", "approved CV ready")

    # 4. cover letter, only if the job asks for one
    if job.get("cover_letter_required"):
        letter = documents.get("cover_letter")
        if not letter or not letter.get("approved"):
            add("Cover letter", "warn", "this job asks for a cover letter and none is approved")
        else:
            add("Cover letter", "ok", "approved cover letter ready")
    else:
        add("Cover letter", "ok", "the job does not ask for one")

    # 5. questions you said you would answer yourself
    open_questions = [a for a in answers if a.get("policy") == "answer_yourself"
                      and not str(a.get("answer", "")).strip()]
    if open_questions:
        add("Questions", "warn", str(len(open_questions)) + " question(s) still to answer: "
            + "; ".join(q.get("question", "_unknown_") for q in open_questions))
    else:
        add("Questions", "ok", "no questions left to answer")

    # 6. is this the full description or only a snippet
    if job.get("full_description"):
        add("Description", "ok", "the full job description is stored")
    else:
        add("Description", "warn", "only a short snippet is stored; tailoring would be guesswork")

    # 7. is the apply link the employer's own page
    apply_url = job.get("apply_url", "")
    if any(host in apply_url for host in ("adzuna.", "reed.", "totaljobs.", "jooble.", "indeed.")):
        add("Apply link", "warn", "this is an aggregator link, not the employer's own page")
    elif not apply_url:
        add("Apply link", "block", "there is no apply link")
    else:
        add("Apply link", "ok", "direct employer link")

    # 8. have I already applied, here or through another source
    applied_on = job.get("already_applied_on", "")
    if applied_on:
        add("Already applied", "block", "you applied to this job on " + applied_on)
    elif job.get("duplicate_applied"):
        add("Already applied", "warn",
            "you applied to what looks like the same job through "
            + job.get("duplicate_source", "_unknown_"))
    else:
        add("Already applied", "ok", "no application recorded yet")

    # 9. right to work: you will be asked, so it is worth knowing
    if str(job.get("right_to_work_answered", "")).strip():
        add("Right to work", "ok", "your answer is stored in your profile")
    else:
        add("Right to work", "warn", "you will be asked about your right to work in the UK")

    # 10. do the files actually exist on disk
    for name, key in (("CV file", "cv"), ("Cover letter file", "cover_letter")):
        d = documents.get(key)
        if d and d.get("path"):
            if Path(d["path"]).exists():
                add(name, "ok", "found " + str(d["path"]))
            else:
                add(name, "block", "the file does not exist: " + str(d["path"]))

    return out


def overall(items):
    """(ready, one-line summary) from a check list."""
    blocks = [i for i in items if i["status"] == "block"]
    warns = [i for i in items if i["status"] == "warn"]
    if blocks:
        return False, "Not ready: " + blocks[0]["detail"] + (
            " (and " + str(len(blocks) - 1) + " more)" if len(blocks) > 1 else "")
    if warns:
        return True, "Ready, with " + str(len(warns)) + " thing(s) to check first: " + warns[0]["detail"]
    return True, "Ready: nothing outstanding."


def main():
    parser = argparse.ArgumentParser(description="PIECE 4.5 - am I ready to apply?")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()

    if args.demo:
        today = dt.date(2026, 3, 2)
        job = {"closing_date": "2026-03-20", "status": "open", "full_description": True,
               "apply_url": "https://careers.example.invalid/apply/1",
               "cover_letter_required": True, "already_applied_on": "",
               "duplicate_applied": True, "duplicate_source": "reed",
               "right_to_work_answered": ""}
        documents = {"cv": {"approved": True, "approved_on": "2026-02-25",
                            "path": str(HERE / "demo_cv.txt")},
                     "cover_letter": {"approved": False, "path": ""}}
        (HERE / "demo_cv.txt").write_text("fake CV for the demo", encoding="utf-8")
        answers = [{"question": "Why this role?", "policy": "answer_yourself", "answer": ""}]
        items = check_ready(job, {}, documents, answers, today)
        print("PIECE 4.5 --demo")
        for i in items:
            print("  " + i["status"].upper().ljust(5) + " | " + i["item"].ljust(16) + " | " + i["detail"])
        ready, summary = overall(items)
        print("")
        print("ready=" + str(ready) + "  " + summary)
        return

    if args.selftest:
        t = dt.date(2026, 3, 2)
        base_job = {"closing_date": "2026-03-20", "status": "open", "full_description": True,
                    "apply_url": "https://careers.example.invalid/apply/1",
                    "cover_letter_required": False, "already_applied_on": "",
                    "duplicate_applied": False, "right_to_work_answered": "Yes"}
        base_docs = {"cv": {"approved": True, "approved_on": "2026-02-25",
                            "path": str(HERE / "demo_cv.txt")}}
        (HERE / "demo_cv.txt").write_text("fake", encoding="utf-8")

        def find(items, name):
            return [i for i in items if i["item"] == name][0]

        items = check_ready(base_job, {}, base_docs, [], t)
        assert find(items, "Deadline")["status"] == "ok"
        assert find(items, "Job open")["status"] == "ok"
        assert overall(items)[0] is True

        j = dict(base_job, closing_date="2026-03-01")
        assert find(check_ready(j, {}, base_docs, [], t), "Deadline")["status"] == "block"

        j = dict(base_job, closing_date="2026-03-03")
        assert find(check_ready(j, {}, base_docs, [], t), "Deadline")["status"] == "warn"

        j = dict(base_job, closing_date="2026-03-04")
        assert find(check_ready(j, {}, base_docs, [], t), "Deadline")["status"] == "ok"

        j = dict(base_job, closing_date="")
        assert find(check_ready(j, {}, base_docs, [], t), "Deadline")["status"] == "warn"

        j = dict(base_job, closing_date="not-a-date")
        assert find(check_ready(j, {}, base_docs, [], t), "Deadline")["status"] == "warn"

        j = dict(base_job, status="closed", closed_on="2026-02-20")
        assert find(check_ready(j, {}, base_docs, [], t), "Job open")["status"] == "block"

        items = check_ready(base_job, {}, {}, [], t)
        assert find(items, "CV")["status"] == "block"
        assert overall(items)[0] is False

        old = {"cv": {"approved": True, "approved_on": "2025-01-01", "path": str(HERE / "demo_cv.txt")}}
        assert find(check_ready(base_job, {}, old, [], t), "CV")["status"] == "warn"

        j = dict(base_job, cover_letter_required=True)
        assert find(check_ready(j, {}, base_docs, [], t), "Cover letter")["status"] == "warn"

        answers = [{"question": "Why?", "policy": "answer_yourself", "answer": ""}]
        assert find(check_ready(base_job, {}, base_docs, answers, t), "Questions")["status"] == "warn"

        j = dict(base_job, full_description=0)
        assert find(check_ready(j, {}, base_docs, [], t), "Description")["status"] == "warn"

        j = dict(base_job, apply_url="https://www.adzuna.co.uk/jobs/1")
        assert find(check_ready(j, {}, base_docs, [], t), "Apply link")["status"] == "warn"

        j = dict(base_job, apply_url="")
        assert find(check_ready(j, {}, base_docs, [], t), "Apply link")["status"] == "block"

        j = dict(base_job, already_applied_on="2026-02-01")
        assert find(check_ready(j, {}, base_docs, [], t), "Already applied")["status"] == "block"

        j = dict(base_job, duplicate_applied=True, duplicate_source="reed")
        assert find(check_ready(j, {}, base_docs, [], t), "Already applied")["status"] == "warn"

        j = dict(base_job, right_to_work_answered="")
        assert find(check_ready(j, {}, base_docs, [], t), "Right to work")["status"] == "warn"

        bad = {"cv": {"approved": True, "approved_on": "2026-02-25", "path": "no_such_file.pdf"}}
        assert find(check_ready(base_job, {}, bad, [], t), "CV file")["status"] == "block"

        ready, summary = overall([{"item": "x", "status": "warn", "detail": "w"}])
        assert ready is True and "Ready" in summary
        print("SELFTEST PASSED")
        return

    parser.print_help()


if __name__ == "__main__":
    main()
