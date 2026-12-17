"""Item 7 (11 Dec): the letter fact checker must catch invented claims and must not take the
employer's advert as proof about the applicant. Applicant and adverts are made up."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

import cover_letter as cl  # noqa: E402

CV = {
    "header": {"name": "Sam Okoye", "location": "Leeds, UK"},
    "sections": [
        {"title": "Education", "items": [{
            "org": "University of Leeds", "role": "BA Economics, 2:1", "dates": "2020 - 2023",
            "bullets": ["Dissertation on housing markets, scored 68/100"]}]},
        {"title": "Experience", "items": [{
            "org": "Northway Retail", "role": "Sales Assistant", "dates": "2023 - 2024",
            "bullets": ["Handled 40 customers a day", "Built a stock spreadsheet in Excel"]}]},
    ],
    "skills": [{"label": "Tools", "variants": ["Excel, Word"]}],
}
PROFILE = "Sam Okoye. Economics graduate. Interested in public policy."
ADVERT = ("Brightmoor Capital is hiring an analyst. You will use SQL, Python and Tableau. "
          "We have 250 staff, 12 offices and won the Best Employer Award 2025. MBA preferred. Start in September.")


def check(text, advert=ADVERT, reasons=""):
    return " | ".join(cl.verify_letter_facts(text, CV, PROFILE, advert, reasons))


def test_clean_letter_raises_nothing():
    text = ("Dear Hiring Team,\n"
            "I am applying for the analyst role at Brightmoor Capital. "
            "At Northway Retail I built a stock spreadsheet in Excel and served 40 customers a day. "
            "I graduated from University of Leeds with a 2:1 in Economics. "
            "I am excited to join your 12 offices and available to start in September.\n"
            "Yours sincerely,\nSam Okoye")
    assert check(text) == ""


def test_invented_employer_with_plain_preposition():
    assert "Barclays" in check("I interned at Barclays last summer.")
    assert "Barclays" in check("I led the migration at Barclays.")


def test_invented_number_of_people_and_percent():
    assert "12" not in check("I handled 40 customers a day.")
    assert "15" in check("I managed a team of 15 people.")
    assert "30%" in check("I raised sales by 30%.") or "30" in check("I raised sales by 30%.")


def test_invented_years_of_experience():
    assert "5" in check("I have 5 years of experience in finance.")


def test_invented_grade_and_award():
    assert "first class" in check("I graduated with a First Class degree.").lower()
    assert "Dean" in check("I won the Dean's Award for leadership.")


def test_invented_qualification_and_language():
    assert "MBA" in check("I hold an MBA from my time abroad.")
    assert "French" in check("I am fluent in French.")


def test_invented_tools_after_using():
    out = check("I analysed data using Tableau and SQL.")
    assert "Tableau" in out and "SQL" in out


def test_advert_words_do_not_prove_applicant_skills():
    # SQL, Python, Tableau, the award and the MBA all come from the advert only
    assert "SQL" in check("I have experience with SQL and Python.")
    assert "Award" in check("I won the Best Employer Award 2025.")
    assert "MBA" in check("I hold an MBA.")


def test_advert_can_support_names_in_non_claim_sentences():
    assert check("I am excited to apply to Brightmoor Capital.") == ""
    assert check("I would be glad to join one of your 12 offices.") == ""


def test_numbers_are_whole_numbers_not_substrings():
    # CV has 2020, 2023, 2024, 40, 68 and 100, but not 4, 20, 202 or 6
    assert "20" in check("I managed 20 clients.")
    assert "4" in check("I managed 4 clients.")
    assert "202" in check("I managed 202 clients.")


def test_placeholders_are_not_checked():
    assert check("I want to work here because [ALEX: say why, e.g. the 2030 plan at Initech].") == ""


def test_curly_apostrophes_and_json_text_in_cv():
    cv = {"sections": [{"items": [{"org": "Café Rouge", "role": "Barista"}]}]}
    assert cl.verify_letter_facts("I worked at Café Rouge as a barista.", cv, "", "") == []
