from fillers import engine
"""Step 5 and 6: the AI picks a type for unknown wordings; a type taught by hand beats the rules."""
import sqlite3

import pytest

import apply
import wording_ai

ME = {"email": "a@b.com", "right_to_work_uk": "Yes", "right_to_work_us": "No", "office_days": "Yes"}


@pytest.fixture
def db():
    c = sqlite3.connect(":memory:")
    c.execute("create table answers(scope text, qtext text, answer text, saved_at text)")
    c.execute("create table fact_links(qtext text primary key, fact_key text, label text, saved_at text)")
    c.execute("create table jobs(key text, location text)")
    return c


@pytest.fixture
def ai_says(monkeypatch):
    asked = []

    def set_reply(kind):
        def suggest(label, options=None):
            asked.append(label)
            return kind
        monkeypatch.setattr(wording_ai, "suggest", suggest)
        return asked
    return set_reply


def ask(db, label, kind="text", options=None, ai=True):
    return apply.answer_for(db, ME, "", "Acme", "f", label, kind, options, ai)


def test_ai_type_gives_the_stored_answer_marked_to_check(db, ai_says):
    ai_says("email")
    value, source = ask(db, "Where can we reach you electronically?")
    assert value == "a@b.com"
    assert apply.answer_tag(value, source) == "guess"


def test_ai_is_not_asked_unless_filling_or_for_written_boxes(db, ai_says):
    asked = ai_says("email")
    assert ask(db, "Where can we reach you electronically?", ai=False)[0] is None
    assert ask(db, "Tell us something electronically", kind="written")[0] is None
    assert asked == []


@pytest.mark.parametrize("label", ["Referee contact electronically", "Field: field_8"])
def test_never_sent_to_the_ai(label, monkeypatch):
    monkeypatch.setattr(wording_ai.ai_client, "ask_json", lambda *a, **k: pytest.fail("sent"))
    assert wording_ai.suggest(label) is None


def test_ai_cannot_choose_a_right_to_work_type():
    assert "right_to_work_uk: " not in wording_ai.SYSTEM and "email: " in wording_ai.SYSTEM


def test_taught_type_beats_the_rules_and_keeps_the_country_check(db):
    apply.set_fact_link(db, "Can you legally take this role in the US?", "right_to_work_uk")
    assert ask(db, "Can you legally take this role in the US?", ai=False)[0] == "No"
    apply.set_fact_link(db, "Can you legally take this role in Canada?", "right_to_work_uk")
    assert ask(db, "Can you legally take this role in Canada?", ai=False)[0] is None


def test_taught_type_still_refuses_an_office_out_of_reach(db):
    apply.set_fact_link(db, "Happy to be in our Leeds hub thrice weekly?", "office_days")
    assert ask(db, "Happy to be in our Leeds hub thrice weekly?", ai=False)[0] is None


@pytest.mark.parametrize("option", [
    "By checking this box, I consent to Graphcore collecting, storing, and processing my responses to the demographic data surveys above. *",
    "By checking this box, I consent to Graphcore collecting, storing, and processing my responses to the demographic data surveys above. ",
])
def test_lone_consent_box_is_ticked_whatever_its_stray_mark(db, option):
    label = "By checking this box, I consent to Graphcore collecting, storing, and processing my responses to the demographic data surveys above."
    ans = apply.answer_for(db, ME, "", "Acme", "f", label, "choice", [option], False)[0]
    assert engine.pick_option(ans, [option])[0]   # the box's own text is what the filler ticks


def test_lone_consent_box_whose_only_choice_is_a_sentence_gets_that_sentence(db):
    label = "I confirm, that I have read the Celonis Privacy Notice for the handling of my personal data in the application process."
    ans = apply.answer_for(db, ME, "", "Acme", "f", label, "checkbox", [label], False)[0]
    assert ans == label
    assert engine.pick_option(ans, [label])[0]


def test_country_matches_a_phone_code_option_by_its_name():
    codes = ["United States +1", "Afghanistan +93", "United Kingdom +44", "Ireland +353"]
    assert apply.best_option("United Kingdom", codes) == ("United Kingdom +44", True)
