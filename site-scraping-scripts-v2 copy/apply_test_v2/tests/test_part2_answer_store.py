import os
import sqlite3
import sys
from pathlib import Path

import pytest

APPLY_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APPLY_DIR))
sys.path.insert(0, str(APPLY_DIR.parent))

os.environ["APPLY_DB"] = ":memory:"

import apply
import desk
import fillers.engine as engine


@pytest.fixture
def mem_db():
    c = sqlite3.connect(":memory:")
    c.executescript("""
    CREATE TABLE IF NOT EXISTS jobs(key TEXT PRIMARY KEY, site TEXT, job_id TEXT, platform TEXT, form_url TEXT, title TEXT,
        company TEXT, score INTEGER, band TEXT, deadline TEXT, state TEXT, read_at TEXT);
    CREATE TABLE IF NOT EXISTS questions(key TEXT, pos INTEGER, field TEXT, label TEXT, kind TEXT, required INTEGER,
        options TEXT, word_limit INTEGER, PRIMARY KEY(key, field));
    CREATE TABLE IF NOT EXISTS answers(scope TEXT, qtext TEXT, answer TEXT, saved_at TEXT, PRIMARY KEY(scope, qtext));
    CREATE TABLE IF NOT EXISTS fact_links(qtext TEXT PRIMARY KEY, fact_key TEXT, label TEXT, saved_at TEXT);
    """)
    return c


@pytest.fixture
def applicant_facts():
    return {
        "first_name": "Alex",
        "last_name": "Taylor",
        "email": "alex@example.com",
        "phone": "+44 7700 900123",
        "current_employer": "Acme Corp",
        "current_title": "Software Engineer",
        "available_from": "09/2027",
        "right_to_work_uk": "Yes",
        "needs_sponsorship_uk": "No",
        "visa_sponsorship": "No",
        "right_to_work_us": "No",
        "needs_sponsorship_us": "Yes",
        "right_to_work_eu": "No",
        "needs_sponsorship_eu": "Yes",
        "work_authorized_countries": "United Kingdom",
        "school": "University of Bath",
        "degree": "Bachelor's Degree",
        "field_of_study": "Politics with Economics",
        "grade": "First Class Honours",
    }


def test_reverted_employer_title_available_rules(mem_db, applicant_facts):
    """When are you available to start?, What is your earliest possible start date?, Who is your current employer? are filled.
    Notice period questions remain blank."""
    # Positive:
    ans, _ = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", "When are you available to start?", "text")
    assert ans == "09/2027"

    ans, _ = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", "What is your earliest possible start date?", "text")
    assert ans == "09/2027"

    ans, _ = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", "Who is your current employer?", "text")
    assert ans == "Acme Corp"

    # Negative: notice period question stays blank
    q_notice = "Do you have a notice period with your current employer or other restrictions on your availability?"
    ans_notice, _ = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", q_notice, "text")
    assert ans_notice is None


def test_facts_not_yes_no_replies(mem_db, applicant_facts):
    """Opposite questions derive opposite replies from the same facts.
    'Do you require sponsorship?' -> No
    'Do you have the right to work in the UK without sponsorship?' -> Yes (never No!)
    'For which countries do you possess the right to work...?' -> 'United Kingdom' (never Yes/No!)
    """
    # 1. Require sponsorship -> No
    q_req = "Do you require visa sponsorship to work in the UK?"
    ans, src = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", q_req, "choice")
    assert ans == "No"
    assert apply.answer_tag(ans, src) == "stored"

    # 2. Right to work without sponsorship -> Yes (CRITICAL: used to get No)
    q_without = "Do you have the right to work in the UK without sponsorship?"
    ans, src = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", q_without, "choice")
    assert ans == "Yes"
    assert apply.answer_tag(ans, src) == "stored"

    q_without_2 = "Do you currently have the Right to Work in the UK without requiring visa sponsorship?"
    ans, src = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", q_without_2, "choice")
    assert ans == "Yes"

    # 3. For which countries -> United Kingdom (not Yes/No!)
    q_which = "3. For which country/countries do you possess the right to work, without requiring company sponsorship?"
    ans, src = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", q_which, "written")
    assert ans == "United Kingdom"
    assert ans not in ("Yes", "No")


def test_geographic_scoping_separate_facts(mem_db, applicant_facts):
    """UK, EU, and US have separate facts and are never conflated."""
    # US visa question -> Yes (needs sponsorship in US)
    ans_us, _ = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", "Do you require a visa to work for the US?", "choice")
    assert ans_us == "Yes"

    # US right to work -> No (does not have right to work in US)
    ans_us_rtw, _ = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", "Are you legally authorized to work in the United States?", "choice")
    assert ans_us_rtw == "No"

    # EU visa question -> Yes (needs sponsorship in EU)
    ans_eu, _ = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", "Do you require a visa to work for the EU?", "choice")
    assert ans_eu == "Yes"

    # UK right to work -> Yes
    ans_uk, _ = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", "Are you legally authorized to work in the United Kingdom?", "choice")
    assert ans_uk == "Yes"


def test_agreements_ticked_signatures_never(mem_db, applicant_facts):
    """Agree / certify / consent boxes are ticked (decided 14 Dec); typed signatures never."""
    for q in [
        "I certify that all information I have supplied on this form is correct to the best of my knowledge",
        "As part of the recruitment process, candidates are advised that pre employment checks (PECs) shall be undertaken...",
        "(Required) Allow us to process your personal information.",
    ]:
        assert apply.answer_for(mem_db, applicant_facts, "k", "c", "f", q, "choice") == ("Yes", "agreement: read it"), q

    q_sig = "E-Signature (Type your full legal name to sign)"
    assert apply.answer_for(mem_db, applicant_facts, "k", "c", "f", q_sig, "text") == (None, None)


@pytest.mark.parametrize("question, options, want", [
    ("Do you live with a disability?", ["Yes", "No"], "No"),
    ("Are you willing and able to commute 2-3 days a week to our Stockport office?", ["Yes", "No"], None),
    ("Are you able to commute in to our London office 3 days per week?", ["Yes", "No"], "Yes"),
    ("Do you have a university degree, or are you studying for one?", ["Yes", "No"], None),
    ("Education (Highest level achieved by your parents/guardians)", ["Degree", "GCSE"], None),
    ("Have you worked with modules such as subsidiary / multi-entity setups?", ["Yes", "No"], None),
    ("Do you have at least 5+ years of proven experience? Please confirm.", ["Yes", "No"], None),
    ("How did you hear about us?", ["University job board", "LinkedIn", "Other"], "Other"),
    ("Why do you want to work for us?", ["Yes", "No"], None),
    ("Have you previously worked for us?", ["Yes", "No"], "No"),
])
def test_step4_choices(mem_db, question, options, want):
    """Wrong is worse than blank: cases found by reading the collected questions."""
    facts = {"disability": "No", "office_days": "Yes", "degree": "Bachelor's Degree", "heard_about": "Online job board"}
    assert apply.answer_for(mem_db, facts, "", "Acme", "f", question, "choice", options)[0] == want


def test_employer_specific_answers_never_reused(mem_db, applicant_facts):
    """Answers specific to one employer ('Why us?', 'Why Acme?') are never reused for another."""
    q_why = "Why do you want to work for Acme?"
    # Save answer for Acme
    mem_db.execute("INSERT INTO answers VALUES(?, ?, ?, ?)", (apply.norm("Acme"), apply.norm(q_why), "I love Acme's product", "2026-12-10"))
    mem_db.commit()

    # Looked up for Acme -> found
    ans_acme, src_acme = apply.answer_for(mem_db, applicant_facts, "acme:1", "Acme", "f1", q_why, "text")
    assert ans_acme == "I love Acme's product"
    assert "company" in src_acme

    # Looked up for Beta -> NEVER returned, stays blank
    ans_beta, src_beta = apply.answer_for(mem_db, applicant_facts, "beta:1", "Beta", "f1", q_why, "text")
    assert ans_beta is None
    assert src_beta is None


def test_manual_fact_linking_and_unlinking(mem_db, applicant_facts):
    """A new wording can be linked to a known fact, remembered, and unlinked by hand."""
    q_custom = "What is the handle for your professional network profile?"

    # Initially unknown
    ans, _ = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", q_custom, "text")
    assert ans is None

    # Link by hand to linkedin
    apply.set_fact_link(mem_db, q_custom, "linkedin")

    applicant_facts["linkedin"] = "https://www.linkedin.com/in/alextaylor"
    ans, src = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", q_custom, "text")
    assert ans == "https://www.linkedin.com/in/alextaylor"
    assert "linkedin" in src

    # Unlink by hand
    apply.delete_fact_link(mem_db, q_custom)
    ans2, _ = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", q_custom, "text")
    assert ans2 is None


def test_suggest_closest_known_fact():
    """suggest_fact suggests the closest known fact without AI."""
    assert apply.suggest_fact("What is your mobile telephone number?") == "phone"
    assert apply.suggest_fact("Current company or employer") == "current_employer"
    assert apply.suggest_fact("When can you start working?") == "available_from"
    assert apply.suggest_fact("Degree classification or GPA") == "grade"
    assert apply.suggest_fact("Completely unrelated gibberish xyz123") is None


def test_answer_tags(mem_db, applicant_facts):
    """Every answer carries a short tag: stored / past / guess / blank."""
    # Stored from applicant.json
    ans, src = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", "First name", "text")
    assert apply.answer_tag(ans, src) == "stored"

    # Past answer
    mem_db.execute("INSERT INTO answers VALUES(?, ?, ?, ?)", ("*", apply.norm("Favorite programming language"), "Python", "2026-12-10"))
    mem_db.commit()
    ans, src = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", "Favorite programming language", "text")
    assert apply.answer_tag(ans, src) == "past"

    # Blank
    ans, src = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", "Tell us about a time you resolved a conflict", "text")
    assert apply.answer_tag(ans, src) == "blank"


def test_one_matcher_only_engine_and_apply(mem_db, applicant_facts):
    """apply.py and fillers/engine.py share the exact same matching logic."""
    q_list = [
        ("When are you available to start?", "text"),
        ("Do you have the right to work in the UK without sponsorship?", "choice"),
        ("University / College Subject", "text"),
        ("Who is your current employer?", "text"),
        ("I certify that this information is correct", "choice"),
    ]
    for q, knd in q_list:
        ans_apply, src_apply = apply.answer_for(mem_db, applicant_facts, "k", "c", "f", q, knd)
        ans_engine, src_engine = engine.answer(mem_db, applicant_facts, "k", "c", "f", q, knd)
        assert ans_apply == ans_engine
        assert src_apply == src_engine


def test_desk_about_me_page_renders():
    """Desk 'About me' page renders successfully with light theme styling."""
    html = desk.about_me_page(msg="Test message banner")
    assert "About me" in html
    assert "Test message banner" in html
    assert "Custom wording links" in html
    assert "Unanswered questions" in html
    assert "action='/save-profile'" in html
    assert "action='/link-fact'" in html


def test_part2_edge_cases_and_empty_applicant(mem_db):
    """Empty applicant must yield blank for legal/work-auth checks, and specific edge cases match correctly."""
    empty_facts = {}
    for q in [
        "Do you have the right to work in the United States?",
        "Do you have the right to work in the EU?",
        "Do you require a work permit?",
        "Do you have the right to work in the UK?",
        "For which countries do you have the right to work?",
    ]:
        ans, _ = apply.answer_for(mem_db, empty_facts, "k", "c", "f", q, "choice")
        assert ans is None, f"Expected None for '{q}' with empty facts, got {ans}"

    facts = {
        "right_to_work_uk": "Yes",
        "require_sponsorship": "No",
        "visa_status": "Citizen",
        "countries_right_to_work": "United Kingdom",
        "field_of_study": "Computer Science",
        "school": "University of Bristol",
        "graduation_month_year": "2024",
    }

    # 'without the need for a work permit'
    ans, _ = apply.answer_for(mem_db, facts, "k", "c", "f", "Are you able to work in the UK without the need for a work permit?", "choice")
    assert ans == "Yes"

    # 'For which countries do you have the right to work?' returns countries or blank, never 'Yes'
    ans, _ = apply.answer_for(mem_db, facts, "k", "c", "f", "For which countries do you have the right to work?", "text")
    assert ans == "United Kingdom"

    # Questions asking for visa type, details, expiry, or immigration status must return blank
    for q in [
        "Please provide details of your work permit or visa",
        "What is your current visa type?",
        "What is your visa expiry date?",
        "Please provide your immigration status details",
    ]:
        ans, _ = apply.answer_for(mem_db, facts, "k", "c", "f", q, "text")
        assert ans is None, f"Expected None for '{q}', got {ans}"

    # Priority checks
    ans, _ = apply.answer_for(mem_db, facts, "k", "c", "f", "University / College Subject", "text")
    assert ans == "Computer Science"

    ans, _ = apply.answer_for(mem_db, facts, "k", "c", "f", "What year did or will you graduate from university or last formal school?", "text")
    assert ans == "2024"

