"""Right to work depends on the country the question or the job is in."""
import apply
import places

ME = {"right_to_work_uk": "Yes", "right_to_work_eu": "Yes", "right_to_work_us": "No",
      "needs_sponsorship_uk": "No", "needs_sponsorship_eu": "No", "needs_sponsorship_us": "Yes"}
SPONSOR = "Will you now or in the future require visa sponsorship?"
ALLOWED = "Are you authorized to work in the country for which you applied?"


def test_regions_of_locations():
    for text, want in [("London, UK", "uk"), ("Cricklewood, London", "uk"), ("Belfast, Northern Ireland", "uk"),
                       ("Paris, France", "eu"), ("London, Paris, Berlin", "uk"), ("London; New York", "mixed"), ("Cambridge, MA", "mixed"), ("Austin, United States", "us"),
                       ("United States of America", "us"), ("Jersey City, New Jersey", "us"), ("Remote, U.S.", "us"),
                       ("Boston, MA", "us"), ("Toronto", "other"), ("Singapore", "other"), ("Remote", ""), ("", ""),
                       ("York, United States, United Kingdom", "mixed")]:
        assert places.region(text) == want, text


def test_no_country_named_follows_the_job():
    for job, sponsor, allowed in [("", "No", "Yes"), ("uk", "No", "Yes"), ("eu", "No", "Yes"),
                                  ("us", "Yes", "No"), ("other", None, None), ("mixed", None, None)]:
        assert apply.rtw_visa_fact_reply(SPONSOR, ME, job) == sponsor, job
        assert apply.rtw_visa_fact_reply(ALLOWED, ME, job) == allowed, job


def test_country_in_the_question_wins():
    assert apply.rtw_visa_fact_reply("Are you authorized to work in the UK?", ME, "us") == "Yes"
    assert apply.rtw_visa_fact_reply("Will you require sponsorship (e.g., H-1B)?", ME) == "Yes"
    for q in ["Are you legally entitled to work in Canada?",
              "Would you require sponsorship to work for our company in Canada?",
              "Will you now or in the future require U.S. or UK visa sponsorship?",
              "Are you currently based in and legally authorized to work in Lisbon, Portugal?"]:
        assert apply.rtw_visa_fact_reply(q, ME) is None, q


def test_able_to_work_is_not_right_to_work():
    for q in ["Are you able to work a flexible rota?", "Are you able to work in Germany?",
              "This role is on-site in NYC or SF. Are you able to work there?"]:
        assert apply.rtw_visa_fact_reply(q, ME) is None, q
    assert apply.rtw_visa_fact_reply("Are you legally able to work in the UK?", ME) == "Yes"


def test_own_country_ignores_the_job():
    assert apply.rtw_visa_fact_reply("Are you authorized to work in your country of residence?", ME, "us") == "Yes"


def test_a_second_nationality_stays_blank():
    c = apply.db()
    for q in ["List any nationalities previously held", "Do you hold dual citizenship?"]:
        assert apply.answer_for(c, {"nationality": "United Kingdom"}, "", "", "", q, "text") == (None, None), q


def test_an_example_visa_does_not_move_a_uk_job_to_the_us():
    q = "Will you require sponsorship for employment visa status (e.g., H-1B)?"
    assert apply.rtw_visa_fact_reply(q, ME, "uk") == "No"
    assert apply.rtw_visa_fact_reply(q, ME, "us") == "Yes"
    assert apply.rtw_visa_fact_reply(q, ME) == "Yes"


def test_office_location_does_not_cancel_a_legal_question():
    assert apply.rtw_visa_fact_reply("Are you legally authorized to work in your preferred office location(s)?", ME) == "Yes"
    assert apply.rtw_visa_fact_reply("Are you legally able to work from our office 3 days per week?", ME) is None
    assert apply.rtw_visa_fact_reply("Are you able to work lawfully in the United Kingdom?", ME) == "Yes"
