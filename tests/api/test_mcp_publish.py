"""Task 3.4: `validate` and `publish`, including publishing part of a chapter."""

from __future__ import annotations

import pytest

import helpers
from authoringkit import COURSE, LESSON, card_of, lesson_doc, pub, put, rows, seen
from cardinal.server.db import Database
from mcpkit import data_of, text_of, tool


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


def broken(card_id="q-bad"):
    """A numeric draft whose stored answer disagrees with its own computation: a validation error."""
    return helpers.numeric(card_id, computation="2 + 2", answer=5.0)


@pytest.fixture
def ten_drafts_one_bad(db):
    cards = [helpers.concept(f"c-{i}", title=f"Concept {i}") for i in range(1, 10)] + [broken("q-bad")]
    put(db, lesson_doc(("ch-ten", cards), ("ch-other", [helpers.concept("o-1"), helpers.concept("o-2")])))


def publish(db, **kw):
    return tool(db, "publish", course=COURSE, **kw)


def validate(db, **kw):
    return tool(db, "validate", course=COURSE, **kw)


# -- publish ---------------------------------------------------------------------------------------------------------

def test_a_chapter_of_ten_drafts_with_one_error_publishes_nine_and_reports_the_tenth(db, ten_drafts_one_bad):
    result = publish(db, lesson=LESSON, chapter="ch-ten")
    assert not result.is_error, text_of(result)
    out = data_of(result)
    assert out["published"] == [f"c-{i}" for i in range(1, 10)]
    [held] = out["held_back"]
    assert held["card"] == "q-bad"
    assert any(f["severity"] == "error" and f["field"] == "answer" for f in held["errors"])
    assert seen(db)[0] == [f"c-{i}" for i in range(1, 10)]
    assert card_of(db, "q-bad")["status"] == "draft" and card_of(db, "c-1")["status"] == "published"
    assert card_of(db, "o-1")["status"] == "draft", "cards outside the chapter are left alone"


def test_publishing_a_lesson_publishes_every_draft_in_it(db, ten_drafts_one_bad):
    out = data_of(publish(db, lesson=LESSON))
    assert len(out["published"]) == 11 and [h["card"] for h in out["held_back"]] == ["q-bad"]
    assert seen(db)[1] == ["o-1", "o-2"]


def test_publishing_named_cards_publishes_those_alone(db, ten_drafts_one_bad):
    out = data_of(publish(db, cards=["c-2", "o-1"]))
    assert out["published"] == ["c-2", "o-1"]
    assert seen(db) == [["c-2"], ["o-1"]]


def test_a_publish_is_a_revision_that_changes_only_the_status(db, ten_drafts_one_bad):
    publish(db, cards=["c-1"])
    history = data_of(tool(db, "get_card_history", course=COURSE, card="c-1"))["revisions"]
    assert [(r["rev"], r["op"], r["client"]) for r in history] == [(2, "publish", "claude-code via http"), (1, "import", "import")]
    assert history[0]["diff"] == [{"op": "replace", "path": "/status", "value": "published"}]
    assert history[0]["published"] is True


def test_cards_already_published_are_reported_and_not_touched(db, ten_drafts_one_bad):
    publish(db, cards=["c-1"])
    out = data_of(publish(db, cards=["c-1", "c-2"]))
    assert out["published"] == ["c-2"] and out["unchanged"] == ["c-1"]
    assert len(rows(db, "SELECT * FROM card_revisions WHERE card_id = 'c-1'")) == 2


def test_warnings_do_not_hold_a_card_back_but_are_reported(db):
    put(db, lesson_doc(("ch", [helpers.concept("c-1", body="ANOVA compares means.")])))
    out = data_of(publish(db, cards=["c-1"]))
    assert out["published"] == ["c-1"] and out["held_back"] == []
    assert any(w["severity"] == "warning" and w["card_id"] == "c-1" for w in out["warnings"])


def test_a_held_back_edit_that_still_fails_keeps_learners_on_the_published_card(db):
    put(db, lesson_doc(("ch", [pub(helpers.concept("c-1", body="Fine."))])))
    tool(db, "update_card", course=COURSE, card="c-1", set={"body": "Broken \\(x"})
    out = data_of(publish(db, cards=["c-1"]))
    assert out["published"] == [] and [h["card"] for h in out["held_back"]] == ["c-1"]
    with db.connect() as con:
        from cardinal.server import catalog
        shown = catalog.export_lesson(con, COURSE, LESSON, published=True)
    assert shown["chapters"][0]["cards"][0]["body"] == "Fine."


def test_publishing_a_held_back_draft_that_now_validates_shows_learners_the_new_content(db):
    put(db, lesson_doc(("ch", [pub(helpers.concept("c-1", body="Old wording."))])))
    put(db, lesson_doc(("ch", [{**helpers.concept("c-1", body="New wording."), "status": "draft"}])))  # saved, not published
    with db.connect() as con:
        from cardinal.server import catalog
        assert catalog.export_lesson(con, COURSE, LESSON, published=True)["chapters"][0]["cards"][0]["body"] == "Old wording."
    out = data_of(publish(db, cards=["c-1"]))
    assert out["published"] == ["c-1"]
    with db.connect() as con:
        assert catalog.export_lesson(con, COURSE, LESSON, published=True)["chapters"][0]["cards"][0]["body"] == "New wording."


def test_nothing_to_publish_is_not_an_error(db):
    put(db, lesson_doc(("ch", [pub(helpers.concept("c-1"))])))
    out = data_of(publish(db, lesson=LESSON))
    assert out["published"] == [] and out["held_back"] == [] and out["unchanged"] == ["c-1"]


@pytest.mark.parametrize("arguments, mention", [
    ({}, "cards"),
    ({"cards": ["c-1"], "lesson": LESSON}, "not both"),
    ({"chapter": "ch"}, "lesson"),
    ({"cards": []}, "cards"),
])
def test_publish_needs_to_be_told_what_to_publish(db, ten_drafts_one_bad, arguments, mention):
    result = publish(db, **arguments)
    assert result.is_error and mention in text_of(result) and "fix:" in text_of(result)


def test_unknown_cards_lessons_and_chapters_are_refused_and_nothing_is_published(db, ten_drafts_one_bad):
    cards = publish(db, cards=["c-1", "q-nope", "also-nope"])
    lesson = publish(db, lesson="nope")
    chapter = publish(db, lesson=LESSON, chapter="ch-nope")
    assert cards.is_error and {e["card"] for e in data_of(cards)["errors"]} == {"q-nope", "also-nope"}
    assert lesson.is_error and "lesson `a-course/nope`" in text_of(lesson)
    assert chapter.is_error and "chapter `ch-nope`" in text_of(chapter) and "ch-ten" in text_of(chapter)
    assert seen(db) == [[], []]


def test_a_card_deleted_earlier_is_refused_with_the_way_back(db, ten_drafts_one_bad):
    tool(db, "delete_card", course=COURSE, card="c-1")
    result = publish(db, cards=["c-1"])
    assert result.is_error and "rollback_card" in text_of(result)


# -- validate ----------------------------------------------------------------------------------------------------------

def test_a_card_is_validated_alone(db, ten_drafts_one_bad):
    out = data_of(validate(db, card="q-bad"))
    assert out["ok"] is False and out["errors"] >= 1
    assert all(f["card_id"] == "q-bad" for f in out["findings"])
    assert any(f["field"] == "answer" for f in out["findings"])
    clean = data_of(validate(db, card="c-1"))
    assert clean["ok"] is True and clean["errors"] == 0


def test_a_chapter_is_validated_with_its_cards_findings_only(db, ten_drafts_one_bad):
    out = data_of(validate(db, lesson=LESSON, chapter="ch-ten"))
    assert {f["card_id"] for f in out["findings"]} == {"q-bad"}
    other = data_of(validate(db, lesson=LESSON, chapter="ch-other"))
    assert other["ok"] is True


def test_a_lesson_is_validated_whole_and_counts_its_errors_and_warnings(db):
    put(db, lesson_doc(("ch", [helpers.concept("c-1", body="ANOVA compares means."), broken("q-bad")])))
    out = data_of(validate(db, lesson=LESSON))
    assert out["ok"] is False and out["errors"] >= 1 and out["warnings"] >= 1
    assert out["errors"] == len([f for f in out["findings"] if f["severity"] == "error"])
    assert out["warnings"] == len([f for f in out["findings"] if f["severity"] == "warning"])


def test_published_cards_are_validated_too(db):
    put(db, lesson_doc(("ch", [pub(broken("q-live"))])))
    assert data_of(validate(db, lesson=LESSON))["ok"] is False


def test_validating_changes_nothing(db, ten_drafts_one_bad):
    before = rows(db, "SELECT * FROM card_revisions ORDER BY card_id, rev")
    validate(db, lesson=LESSON)
    validate(db, card="c-1")
    assert rows(db, "SELECT * FROM card_revisions ORDER BY card_id, rev") == before


@pytest.mark.parametrize("arguments", [{}, {"chapter": "ch-ten"}, {"card": "c-1", "lesson": LESSON}])
def test_validate_needs_a_card_or_a_lesson(db, ten_drafts_one_bad, arguments):
    result = validate(db, **arguments)
    assert result.is_error and "fix:" in text_of(result)


def test_validate_refuses_what_is_not_there(db, ten_drafts_one_bad):
    assert validate(db, card="q-nope").is_error
    assert "lesson `a-course/nope`" in text_of(validate(db, lesson="nope"))
    assert "chapter `ch-nope`" in text_of(validate(db, lesson=LESSON, chapter="ch-nope"))
    assert "course `nope`" in text_of(tool(db, "validate", course="nope", lesson=LESSON))


def test_a_problem_with_the_lesson_itself_shows_when_the_lesson_is_validated_and_not_for_one_card_or_chapter(db):
    doc = lesson_doc(("ch", [helpers.concept("c-1")]))
    doc["chapters"][0]["title"] = ""  # a chapter needs a title: a finding about the lesson, not about a card
    put(db, doc)
    whole = data_of(validate(db, lesson=LESSON))
    assert whole["ok"] is False and any(f["card_id"] is None and "title" in (f["field"] or "") for f in whole["findings"])
    assert data_of(validate(db, lesson=LESSON, chapter="ch"))["findings"] == []
    assert data_of(validate(db, card="c-1"))["findings"] == []
