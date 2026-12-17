"""answer_page: one request per page, each answer checked on its own. The AI is faked (conftest); nothing is sent."""
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "ai"))

import ai_client  # noqa: E402
import ai_fill  # noqa: E402

FACTS = {"cv": {}, "details": {"degree": "BSc", "right_to_work_uk": "Yes"}}


@pytest.fixture(autouse=True)
def fixed_facts(monkeypatch):
    monkeypatch.setattr(ai_fill, "facts", lambda: FACTS)


@pytest.fixture
def fake(request):
    """Scripted replies, one per call. Each test uses its own labels so the saved-reply cache is never hit."""
    calls, replies = [], []

    def fn(prompt, system):
        calls.append((prompt, system))
        return replies.pop(0)

    ai_client.set_fake(fn)
    yield calls, replies
    ai_client.set_fake(lambda prompt, system: '{"type": "none"}')


def page(tag):
    return [
        {"id": "q1", "label": f"{tag} Highest level of education", "options": ["GCSE", "Undergraduate degree", "Postgraduate degree"]},
        {"id": "q2", "label": f"{tag} Why do you want to join us?", "options": []},
        {"id": "q3", "label": f"{tag} Right to work in the UK?", "options": ["Yes", "No"]},
    ]


def test_one_request_for_the_whole_page(fake):
    calls, replies = fake
    replies.append('{"answers": [{"id": "q1", "answer": "Undergraduate degree"}, '
                   '{"id": "q2", "answer": "Short text"}, {"id": "q3", "answer": "Yes"}]}')
    out = ai_fill.answer_page(page("A1"))
    assert len(calls) == 1
    assert out["q1"] == ("Undergraduate degree", "guess: AI answered from your details")
    assert out["q2"][0] == "Short text"
    assert out["q3"][0] == "Yes"


def test_questions_sent_in_page_order_with_ids_and_choices(fake):
    calls, replies = fake
    replies.append('{"answers": []}')
    ai_fill.answer_page(page("A2"))
    sent = json.loads(calls[0][0])
    assert [q["id"] for q in sent["questions"]] == ["q1", "q2", "q3"]
    assert sent["questions"][0]["choices"] == ["GCSE", "Undergraduate degree", "Postgraduate degree"]
    assert sent["questions"][1]["choices"] == []
    assert sent["applicant"] == FACTS


def test_answer_not_in_choices_is_left_out_others_kept(fake):
    calls, replies = fake
    replies.append('{"answers": [{"id": "q1", "answer": "Undergrad degree"}, {"id": "q3", "answer": "Yes"}]}')
    out = ai_fill.answer_page(page("A3"))
    assert "q1" not in out                      # not an exact match: dropped
    assert out["q3"][0] == "Yes"                # the rest of the page still filled


def test_null_unknown_and_duplicate_ids(fake):
    calls, replies = fake
    replies.append('{"answers": [{"id": "q1", "answer": null}, {"id": "zz", "answer": "Yes"}, '
                   '{"id": "q3", "answer": "Yes"}, {"id": "q3", "answer": "No"}]}')
    out = ai_fill.answer_page(page("A4"))
    assert set(out) == {"q3"}
    assert out["q3"][0] == "Yes"                # first entry for an id wins


def test_leave_blank_questions_are_never_sent(fake):
    calls, replies = fake
    replies.append('{"answers": [{"id": "q3", "answer": "Yes"}]}')
    qs = page("A5") + [{"id": "q9", "label": "A5 Current or most recent employer", "options": []}]
    ai_fill.answer_page(qs)
    sent = json.loads(calls[0][0])
    assert "q9" not in [q["id"] for q in sent["questions"]]


def test_unreadable_reply_is_asked_once_more(fake):
    calls, replies = fake
    replies.extend(["not json at all", '{"answers": [{"id": "q3", "answer": "No"}]}'])
    out = ai_fill.answer_page(page("A6"))
    assert len(calls) == 2
    assert out["q3"][0] == "No"


def test_ai_failure_returns_nothing_and_does_not_crash(fake, monkeypatch):
    def refuse(prompt, system, feature="other", check=None, **options):
        raise ai_client.AIOff("not set up")
    monkeypatch.setattr(ai_client, "ask_json", refuse)
    assert ai_fill.answer_page(page("A7")) == {}


def test_empty_page_sends_nothing(fake):
    calls, replies = fake
    assert ai_fill.answer_page([]) == {}
    assert calls == []
