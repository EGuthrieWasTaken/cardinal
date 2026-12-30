"""Card sources point at the course's register (add-course-ingest, task 1.5)."""

from __future__ import annotations

import pytest

import helpers
from authoringkit import COURSE, LESSON, card_of, lesson_doc, pub, put, rows, without_status
from cardinal.server.db import Database
from cardinal.validation import validate_lesson
from ingestkit import file, ingest, new_course, ok
from mcpkit import tool

HERE, GONE = "notes/week-1.pdf", "notes/nowhere.pdf"


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    new_course(database)
    ingest(database, file(HERE, "notes", content="week 1"))
    return database


def citing(card_id, *locations, **kw):
    return helpers.concept(card_id, **{"sources": [{"location": x, "page": 1} for x in locations], **kw})


def findings(db, card):
    return ok(tool(db, "validate", course=COURSE, card=card))["findings"]


def test_a_card_that_cites_an_unregistered_location_gets_an_error_naming_the_card_and_the_location(db):
    put(db, lesson_doc(("ch-one", [citing("c-good", HERE), citing("c-bad", GONE)])))

    [error] = ok(tool(db, "validate", course=COURSE, lesson=LESSON))["findings"]

    assert (error["severity"], error["card_id"], error["field"]) == ("error", "c-bad", "sources[0].location")
    assert GONE in error["message"] and "ingest_files" in error["fix"]


def test_every_source_of_a_card_must_resolve(db):
    put(db, lesson_doc(("ch-one", [citing("c-1", HERE, GONE)])))

    assert [f["field"] for f in findings(db, "c-1")] == ["sources[1].location"]


def test_a_source_counts_only_in_the_register_of_the_cards_own_course(db):
    new_course(db, "b-course", title="B")
    put(db, lesson_doc(("ch-one", [citing("c-1", HERE)]), course_id="b-course"), registered=False)

    got = ok(tool(db, "validate", course="b-course", card="c-1"))

    assert got["errors"] == 1 and HERE in got["findings"][0]["message"]


def test_flagging_a_card_added_does_not_excuse_a_source_that_is_not_there(db):
    put(db, lesson_doc(("ch-one", [citing("c-1", GONE, added=True)])))

    assert [f["severity"] for f in findings(db, "c-1")] == ["error"]


def test_the_error_comes_back_when_the_card_is_created_and_when_it_is_read(db):
    put(db, lesson_doc(("ch-one", [])))
    made = ok(tool(db, "create_cards", course=COURSE, lesson=LESSON, chapter="ch-one", cards=[without_status(citing("c-1", GONE))]))
    read = ok(tool(db, "get_card", course=COURSE, card="c-1"))

    assert [f["field"] for f in made["findings"]] == [f["field"] for f in read["findings"]] == ["sources[0].location"]


def test_a_card_waits_for_its_source_to_be_registered_and_is_then_published(db):
    put(db, lesson_doc(("ch-one", [citing("c-1", GONE)])))
    held = ok(tool(db, "publish", course=COURSE, lesson=LESSON))
    ingest(db, file(GONE, "notes"))
    done = ok(tool(db, "publish", course=COURSE, lesson=LESSON))

    assert (held["published"], [h["card"] for h in held["held_back"]]) == ([], ["c-1"])
    assert done["published"] == ["c-1"]


def test_an_edit_that_cites_an_unregistered_file_is_held_back_from_learners(db):
    put(db, lesson_doc(("ch-one", [pub(citing("c-1", HERE))])))
    got = ok(tool(db, "update_card", course=COURSE, card="c-1", set={"sources": [{"location": GONE, "page": 2}]}))

    assert got["held_back"] is True and rows(db, "SELECT published_rev FROM cards")[0]["published_rev"] == 1


def test_a_card_still_resolves_after_its_file_moved_and_moved_again(db):
    put(db, lesson_doc(("ch-one", [citing("c-1", HERE)])))
    ingest(db, file("stats/notes.pdf", "notes", content="week 1", moved=True))
    ingest(db, file("stats/final notes.pdf", "notes", content="week 1", moved=True))

    assert findings(db, "c-1") == []
    assert card_of(db, "c-1")["sources"] == [{"location": HERE, "page": 1}]


def test_a_lesson_file_on_its_own_cannot_be_judged_against_a_register():
    assert validate_lesson(helpers.lesson(citing("c-1", GONE))) == []
