"""Task 3.2: `get_card`, by id and by the number the player shows."""

from __future__ import annotations

import pytest

import helpers
from authoringkit import COURSE, LESSON, lesson_doc, pub, put, without_status
from cardinal.server import catalog
from cardinal.server.db import Database
from mcpkit import data_of, text_of, tool


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


@pytest.fixture
def lesson(db):
    """The player shows c-1, q-1, c-2, q-2 as 1 to 4 of 4, and qz-1, qz-2 as the quiz's 1 and 2 of 2."""
    put(db, lesson_doc(
        ("ch-one", [pub(helpers.concept("c-1")), helpers.concept("d-1"), pub(helpers.mc("q-1"))]),
        ("ch-two", [pub(helpers.mc("qz-1", tags=["quiz"])), pub(helpers.concept("c-2")), pub(helpers.numeric("q-2")),
                    pub(helpers.numeric("qz-2", tags=["quiz"]))]),
    ))


def by_id(db, card, **kw):
    return tool(db, "get_card", course=COURSE, card=card, **kw)


def by_number(db, number, **kw):
    return tool(db, "get_card", course=COURSE, lesson=LESSON, number=number, **kw)


# -- by id -------------------------------------------------------------------------------------------------

def test_a_card_by_id_comes_with_its_place_status_revision_and_content(db, lesson):
    out = data_of(by_id(db, "q-1"))
    assert (out["id"], out["lesson"], out["chapter"], out["position"]) == ("q-1", LESSON, "ch-one", 2)
    assert (out["status"], out["rev"], out["published_rev"]) == ("published", 1, 1)
    assert out["card"]["id"] == "q-1" and out["card"]["type"] == "multiple-choice" and out["card"]["options"]
    assert out["learner_sees"] is None
    assert out["findings"] == [] or all(f["severity"] != "error" for f in out["findings"])


def test_a_card_by_id_says_the_number_the_player_gives_it(db, lesson):
    assert data_of(by_id(db, "c-2"))["number"] == {"n": 3, "of": 4, "quiz": False}
    assert data_of(by_id(db, "qz-2"))["number"] == {"n": 2, "of": 2, "quiz": True}


def test_a_card_nobody_has_published_has_no_number_and_no_published_revision(db, lesson):
    out = data_of(by_id(db, "d-1"))
    assert (out["status"], out["number"], out["published_rev"], out["learner_sees"]) == ("draft", None, None, None)


def test_a_held_back_edit_shows_both_what_the_author_wrote_and_what_learners_see(db, lesson):
    with db.connect() as con:
        doc = catalog.export_lesson(con, COURSE, LESSON)
    doc["chapters"][0]["cards"][2].update(status="draft", body="The held-back wording.")
    put(db, doc)
    out = data_of(by_id(db, "q-1"))
    assert out["status"] == "draft" and out["card"]["body"] == "The held-back wording."
    assert (out["rev"], out["published_rev"]) == (2, 1)
    assert out["learner_sees"]["rev"] == 1 and out["learner_sees"]["card"]["body"] == "Pick one."
    assert out["number"] == {"n": 2, "of": 4, "quiz": False}


def test_the_current_validation_findings_of_the_card_come_with_it(db, lesson):
    put(db, lesson_doc(("ch-bad", [pub(helpers.numeric("q-bad", computation="2 + 2", answer=5.0))]), lesson_id="bad-lesson"))
    result = tool(db, "get_card", course=COURSE, card="q-bad")
    findings = data_of(result)["findings"]
    assert any(f["severity"] == "error" and f["field"] == "answer" and f["card_id"] == "q-bad" for f in findings)


def test_findings_belong_to_the_card_asked_for_only(db, lesson):
    put(db, lesson_doc(("ch-bad", [pub(helpers.numeric("q-bad", computation="2 + 2", answer=5.0)), pub(helpers.concept("c-ok"))]),
                       lesson_id="bad-lesson"))
    assert all(f["card_id"] == "c-ok" for f in data_of(by_id(db, "c-ok"))["findings"])


# -- by number ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("number, card", [(1, "c-1"), (2, "q-1"), (3, "c-2"), (4, "q-2")])
def test_the_card_the_player_shows_as_number_n_is_found_by_that_number(db, lesson, number, card):
    out = data_of(by_number(db, number))
    assert out["id"] == card and out["number"] == {"n": number, "of": 4, "quiz": False}


def test_draft_cards_take_no_number(db, lesson):
    assert data_of(by_number(db, 2))["id"] == "q-1"  # d-1 sits between c-1 and q-1 but is not numbered


def test_the_quiz_has_its_own_numbers(db, lesson):
    first, second = data_of(by_number(db, 1, quiz=True)), data_of(by_number(db, 2, quiz=True))
    assert (first["id"], second["id"]) == ("qz-1", "qz-2")
    assert second["number"] == {"n": 2, "of": 2, "quiz": True}


def test_a_number_is_resolved_when_asked_so_later_changes_are_seen(db, lesson):
    tool(db, "move_card", course=COURSE, card="c-2", chapter="ch-one", position=0)
    assert data_of(by_number(db, 1))["id"] == "c-2" and data_of(by_number(db, 2))["id"] == "c-1"
    tool(db, "delete_card", course=COURSE, card="c-1")
    assert [data_of(by_number(db, n))["id"] for n in (1, 2, 3)] == ["c-2", "q-1", "q-2"]


def test_a_number_beyond_the_lesson_says_how_many_there_are(db, lesson):
    result = by_number(db, 21)
    assert result.is_error
    text = text_of(result)
    assert "21" in text and "4" in text and "1 to 4" in text and "fix:" in text


@pytest.mark.parametrize("arguments", [
    {"card": "q-1", "lesson": LESSON, "number": 2},
    {},
    {"lesson": LESSON},
    {"number": 2},
    {"lesson": LESSON, "number": 0},
    {"lesson": LESSON, "number": -3},
])
def test_a_lookup_needs_an_id_or_a_lesson_and_a_number_and_not_both(db, lesson, arguments):
    result = tool(db, "get_card", course=COURSE, **arguments)
    assert result.is_error and "fix:" in text_of(result)


# -- not found ----------------------------------------------------------------------------------------------------

def test_a_card_a_lesson_or_a_course_that_is_not_there_is_refused(db, lesson):
    no_card = by_id(db, "q-nope")
    no_lesson = tool(db, "get_card", course=COURSE, lesson="nope", number=1)
    no_course = tool(db, "get_card", course="nope", card="q-1")
    assert no_card.is_error and "card `q-nope`" in text_of(no_card)
    assert no_lesson.is_error and "lesson `a-course/nope`" in text_of(no_lesson)
    assert no_course.is_error and "course `nope`" in text_of(no_course)


def test_a_deleted_card_is_reported_as_deleted_with_the_way_back(db, lesson):
    tool(db, "delete_card", course=COURSE, card="q-1")
    result = by_id(db, "q-1")
    assert result.is_error and "deleted" in text_of(result) and "rollback_card" in text_of(result)


def test_looking_a_card_up_changes_nothing(db, lesson):
    from authoringkit import rows

    before = rows(db, "SELECT * FROM card_revisions ORDER BY card_id, rev")
    by_id(db, "q-1")
    by_number(db, 3)
    assert rows(db, "SELECT * FROM card_revisions ORDER BY card_id, rev") == before
