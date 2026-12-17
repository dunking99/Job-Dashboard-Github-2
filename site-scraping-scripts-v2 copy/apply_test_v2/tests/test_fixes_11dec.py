"""Regression tests for the review fixes of 11 Dec: sponsorship wording, visa/graduation blanks,
file links as apply pages, unread forms in cover_need, 'Remember this?' skipping guesses."""
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

import apply  # noqa: E402
import cover_letter as cl  # noqa: E402
import resolve_portals as rp  # noqa: E402

ME = {"right_to_work_uk": "Yes", "visa_sponsorship": "No", "work_authorized_countries": "United Kingdom",
      "graduation_month_year": "Jun 2027"}


def _ans(q):
    c = sqlite3.connect(":memory:")
    return apply.answer_for(c, ME, "k", "Acme", "f1", q, "text")[0]


def test_sponsor_verb_wordings_answer_no():
    for q in ["Will you require our company to sponsor you to obtain, maintain or extend current or future employment/work authorization?",
              "Will you require the company to sponsor you for work authorization?",
              "Do you require the company to sponsor you?",
              "Would you require us to sponsor your visa?"]:
        assert _ans(q) == "No", q


def test_work_in_uk_without_sponsorship_answers_yes():
    assert _ans("Can you confirm you can work in the UK without requiring us to sponsor you?") == "Yes"


def test_visa_status_expiry_and_high_school_stay_blank():
    assert _ans("What is your visa status for the country the role is based in?") is None
    assert _ans("Please provide visa status and expiration if applicable.") is None
    assert _ans("What year did you graduate high school?") is None
    assert _ans("What year did you graduate from university?") == "Jun 2027"


def test_right_to_work_countries_uses_stored_countries():
    assert _ans("For which countries do you have the right to work?") == "United Kingdom"


def test_logo_and_image_links_never_an_apply_page():
    logo = "https://workablehr.s3.amazonaws.com/uploads/account/logo/12345/logo"
    view = "https://jobs.workable.com/view/AbC123/acme-analyst"
    for raw, au in [({"linkoutUrl": logo}, "_unknown_"), ({"raw_links": {"linkoutUrl": logo}}, "_unknown_"),
                    ({}, logo), ({"linkoutUrl": "https://acme.com/media/banner.png"}, "_unknown_")]:
        url = rp.offline("workable", {"job_url": view, "apply_url": au, "raw": raw, "desc": ""})[0]
        assert url == view, (raw, au, url)
    real = rp.offline("workable", {"job_url": view, "apply_url": "_unknown_", "desc": "",
                                   "raw": {"linkoutUrl": "https://boards.greenhouse.io/acme/jobs/42"}})
    assert real[0] == "https://boards.greenhouse.io/acme/jobs/42" and real[1] == "Greenhouse"


def test_cover_need_unread_form_is_not_none():
    c = sqlite3.connect(":memory:")
    c.execute("create table jobs(key text, state text)")
    c.execute("create table questions(key text, field text, label text, kind text, required int)")
    c.executemany("insert into jobs values(?,?)", [("b", "browser"), ("r", "read")])
    assert cl.cover_need("b", c, "Graduate analyst role.")[0] == "check_at_form"
    assert cl.cover_need("b", c, "Please send your CV and a one-page cover letter.")[0] == "needed"
    assert cl.cover_need("r", c, "Graduate analyst role.")[0] == "none"


def test_remember_skips_guesses_past_answers_and_declarations(tmp_path=None):
    import tempfile
    import desk
    old_db = apply.DB
    # other tests can leave apply.DB pointing at a throwaway database, so use a file of our own
    apply.DB = str(Path(tempfile.mkdtemp()) / "remember_test.sqlite")
    try:
        _remember_body(desk)
    finally:
        apply.DB = old_db


def _remember_body(desk):
    desk.ddb().close()
    desk.init_auto_fill_queue()
    A = apply.db()
    A.execute("delete from answers where qtext like 'what is your favourite%'")
    A.execute("delete from fills where key='fx:1'")
    A.execute("delete from fill_runs where key='fx:1'")
    k, run = "fx:1", "2026-12-11 10:00:00"
    A.execute("insert into fill_runs(key,run_at,status) values(?,?,?)", (k, run, "ready_to_submit"))
    rows = [("Have you worked at Acme before?", "Yes", "guess"), ("Do you require sponsorship?", "No", "past"),
            ("Salary expectation", "30000", "guess"), ("What is your favourite colour?", "Blue", "stored"),
            ("Password", "hunter2", "stored"), ("I confirm the above is true", "Yes", "stored"),
            ("I agree to the terms and conditions", "Yes", "stored")]
    for i, (q, v, s) in enumerate(rows):
        A.execute("insert into fills(key,run_at,page,field,question,value,source,required,why_blank) values(?,?,?,?,?,?,?,?,?)",
                  (k, run, 1, f"f{i}", q, v, s, 0, ""))
    A.commit()
    saved = [x["question"] for x in desk.remember_fields(k)]
    assert saved == ["What is your favourite colour?"], saved
