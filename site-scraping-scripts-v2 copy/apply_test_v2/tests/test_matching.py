import os
import sqlite3
import sys
from pathlib import Path

import pytest

APPLY_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APPLY_DIR))
sys.path.insert(0, str(APPLY_DIR.parent))

# Ensure tests don't touch apply.sqlite
os.environ["APPLY_DB"] = ":memory:"

import apply


def test_female_does_not_pick_male():
    """'Female' must NEVER match option 'Male'."""
    opts = ["Male", "Prefer not to say"]
    opt, exact = apply.best_option("Female", opts)
    assert opt is None
    assert exact is False


def test_female_picks_woman_synonym():
    """'Female' should match synonym 'Woman'."""
    opts = ["Man", "Woman", "Non-binary", "Prefer not to say"]
    opt, exact = apply.best_option("Female", opts)
    assert opt == "Woman"
    assert exact is False


def test_male_picks_man_synonym():
    """'Male' should match synonym 'Man' and never 'Woman'."""
    opts = ["Woman", "Man", "Other"]
    opt, exact = apply.best_option("Male", opts)
    assert opt == "Man"

    opts2 = ["Female", "Non-binary", "Other"]
    opt2, _ = apply.best_option("Male", opts2)
    assert opt2 is None


def test_not_sure_does_not_pick_no():
    """'Not sure' must NEVER match option 'No'."""
    opts = ["Yes", "No"]
    opt, exact = apply.best_option("Not sure", opts)
    assert opt is None
    assert exact is False


def test_no_prefix_or_containment_matching():
    """No prefix or containment matching: 'Yes', 'White', 'No' must not loosely match longer options."""
    # 'Yes' picking 'Yes, but my right to work is time-limited' over 'Yes, without any employer sponsorship'
    yes_opts = ["Yes, but my right to work is time-limited", "Yes, without any employer sponsorship"]
    assert apply.best_option("Yes", yes_opts) == (None, False)

    # 'White' picking 'White - Irish'
    white_opts = ["White - Irish", "White - British"]
    assert apply.best_option("White", white_opts) == (None, False)

    # 'No' picking 'No religion or belief/Atheist'
    no_opts = ["No religion or belief/Atheist", "Christian"]
    assert apply.best_option("No", no_opts) == (None, False)


def test_explicit_synonyms_only():
    """Allow only exact matches and the explicit synonym list: Female/Woman, Male/Man, Yes/True, No/False, Yes/I agree."""
    assert apply.best_option("Yes", ["True", "False"]) == ("True", False)
    assert apply.best_option("No", ["True", "False"]) == ("False", False)
    assert apply.best_option("Yes", ["I agree", "Disagree"]) == ("I agree", False)
    assert apply.best_option("Yes", ["Yes", "No"]) == ("Yes", True)
    assert apply.best_option("No", ["Yes", "No"]) == ("No", True)


def test_phone_variations_match():
    """'Phone*', 'Phone *', 'Phone (required)', 'Mobile phone' and 'Contact number' must match."""
    assert apply.profile_key("Phone*") == "phone"
    assert apply.profile_key("Phone *") == "phone"
    assert apply.profile_key("Phone (required)") == "phone"
    assert apply.profile_key("Mobile phone") == "phone"
    assert apply.profile_key("Contact number") == "phone"


def test_mobile_app_development_does_not_match_phone():
    """'Describe your experience in mobile app development' must NOT match phone."""
    assert apply.profile_key("Describe your experience in mobile app development") is None
    assert apply.profile_key("Mobile Application Development") is None
    assert apply.profile_key("Experience with mobile apps") is None


def test_united_kingdom_great_britain_northern_ireland_counts_as_uk():
    """'United Kingdom of Great Britain and Northern Ireland' must count as UK, not EU."""
    q_uk = "Are you authorized to work in the United Kingdom of Great Britain and Northern Ireland?"
    assert apply.profile_key(q_uk) == "right_to_work_uk"

    q_ni = "Are you legally permitted to work in Northern Ireland?"
    assert apply.profile_key(q_ni) == "right_to_work_uk"

    # Ireland alone (Republic of Ireland) should count as EU
    q_ireland = "Are you legally permitted to work in Ireland?"
    assert apply.profile_key(q_ireland) == "right_to_work_eu"


def test_work_for_us_is_not_united_states():
    """The word 'us' in 'work for us' must not mean the United States."""
    q_work_for_us = "Do you require visa sponsorship to work for us?"
    # Should map to UK visa_sponsorship, NOT visa_sponsorship_us
    assert apply.profile_key(q_work_for_us) == "visa_sponsorship"

    q_why_us = "Why do you want to work for us?"
    assert apply.profile_key(q_why_us) is None

    # Real US mentions should still map to US
    q_us = "Are you authorized to work in the United States?"
    assert apply.profile_key(q_us) == "right_to_work_us"

    q_usa = "Will you require visa sponsorship in the USA?"
    assert apply.profile_key(q_usa) == "visa_sponsorship_us"


def test_visa_and_sponsorship_refinements():
    """Bare word 'visa' or 'sponsorship' must not match unless the question specifically asks about applicant's visa/sponsorship."""
    # Negative examples:
    assert apply.profile_key("Have you previously worked at Visa?") is None
    assert apply.profile_key("Why do you want to join Visa?") is None
    assert apply.profile_key("Do you have experience with sponsorship sales?") is None
    assert apply.profile_key("Do you require any reasonable adjustments? Do not include VISA or relocation expectations") is None

    # Positive examples:
    assert apply.profile_key("Do you require a visa to work for the EU?") == "visa_sponsorship_eu"
    assert apply.profile_key("Do you need a work Visa to work in the UK") == "visa_sponsorship"
    assert apply.profile_key("What is your visa status?") == "visa_sponsorship"
    assert apply.profile_key("Will you require sponsorship in the future?") == "visa_sponsorship"


def test_email_mapping_and_exclusions():
    """'Your email', 'Work email', 'Personal Email Address', 'University Email Address' map to email.
    Referrer or other employee email questions stay blank."""
    # Positive examples:
    assert apply.profile_key("Your email") == "email"
    assert apply.profile_key("Work email") == "email"
    assert apply.profile_key("Personal Email Address") == "email"
    assert apply.profile_key("University Email Address") == "email"
    assert apply.profile_key("Email") == "email"
    assert apply.profile_key("Email Address") == "email"
    assert apply.profile_key("Confirm Email Address") == "email"

    # Negative examples (referrers, colleagues, referees):
    assert apply.profile_key("Referrer email") is None
    assert apply.profile_key("Referrer's email address") is None
    assert apply.profile_key("Referring employee email") is None
    assert apply.profile_key("Current employee email") is None
    assert apply.profile_key("Colleague email") is None
    assert apply.profile_key("Referee email address") is None
    assert apply.profile_key("Manager email") is None
    assert apply.profile_key("Emergency contact email") is None


def test_notice_period_and_availability_restrictions_stay_blank():
    """'Do you have a notice period with your current employer or other restrictions on your availability?' must stay blank."""
    q = "Do you have a notice period with your current employer or other restrictions on your availability?"
    assert apply.profile_key(q) is None

    assert apply.profile_key("What is your notice period?") is None
    assert apply.profile_key("Current notice period") is None
    assert apply.profile_key("Non-compete or notice period restrictions") is None

    # But standard employer and start date questions still match
    assert apply.profile_key("Current employer") == "current_employer"
    assert apply.profile_key("Company") == "current_employer"
    assert apply.profile_key("Start Date") == "available_from"
    assert apply.profile_key("Available from") == "available_from"


    q_us_upper = "Do you require a US work visa?"
    assert apply.profile_key(q_us_upper) == "visa_sponsorship_us"
