"""What can be told about a card from its JSON alone, however malformed it is: its answer key and its number."""

from __future__ import annotations

import pytest

import helpers
from cardinal.server.cards import fingerprint, player_order


@pytest.mark.parametrize("card", [
    {"type": "multiple-choice", "options": ["a", "b"], "correct": 0},
    {"type": "drill", "options": 5},
    {"type": "numeric", "tolerance": "loose", "wrong_values": 3},
    {"type": "numeric", "wrong_values": ["x", {"value": 1}]},
    {"type": "multiple-choice"},
    {},
])
def test_a_draft_with_malformed_content_still_has_a_fingerprint(card):
    assert len(fingerprint(card)) == 16


def test_the_fingerprint_of_a_well_formed_card_never_changes():
    # Answers already given are matched against stored fingerprints, so these values are fixed for good.
    assert fingerprint(helpers.mc("q")) == "597fe3d1c587fbaa"
    assert fingerprint(helpers.numeric("n")) == "40b06fa5d8f23248"
    assert fingerprint(helpers.drill("d")) == "4cd29c805e2e954b"
    a, b = helpers.mc("q"), helpers.mc("q", explanation="Different.")
    assert fingerprint(a) == fingerprint(b)
    assert fingerprint(a) != fingerprint(helpers.mc("q", correct=1))


def lesson_of(*chapters, status="published"):
    return {"chapters": [{"id": cid, "title": cid, "cards": [{**c, "status": status} for c in cards]} for cid, cards in chapters]}


def test_the_flow_numbers_cards_across_chapters_and_the_quiz_has_its_own_numbers():
    doc = lesson_of(
        ("one", [helpers.concept("c-1"), helpers.mc("q-quiz-1", tags=["quiz"]), helpers.mc("q-1")]),
        ("two", [helpers.concept("c-2"), helpers.numeric("q-quiz-2", tags=["quiz", "tag"]), helpers.drill("q-2")]),
    )
    flow, quiz = player_order(doc)
    assert [c["id"] for c in flow] == ["c-1", "q-1", "c-2", "q-2"]
    assert [c["id"] for c in quiz] == ["q-quiz-1", "q-quiz-2"]


def test_a_concept_tagged_quiz_is_still_part_of_the_flow():
    doc = lesson_of(("one", [helpers.concept("c-1", tags=["quiz"]), helpers.mc("q-1")]))
    flow, quiz = player_order(doc)
    assert [c["id"] for c in flow] == ["c-1", "q-1"] and quiz == []


def test_an_empty_chapter_adds_no_numbers():
    flow, quiz = player_order(lesson_of(("empty", []), ("one", [helpers.concept("c-1")])))
    assert [c["id"] for c in flow] == ["c-1"] and quiz == []


def test_cards_that_are_not_published_have_no_number():
    doc = lesson_of(("one", [helpers.concept("c-1"), helpers.mc("q-1", tags=["quiz"])]), status="draft")
    assert player_order(doc) == ([], [])
