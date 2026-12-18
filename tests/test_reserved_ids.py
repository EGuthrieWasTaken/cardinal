"""Task 2.3: the id of a deleted card stays reserved in its course, and creating a card with it says how to restore it."""

from __future__ import annotations

import pytest

import helpers
from cardinal.server import authoring, catalog, revisions
from cardinal.server.db import Database

COURSE, LESSON = "a-course", "a-lesson"


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


def lesson_of(*cards, lesson_id=LESSON, course_id=COURSE):
    doc = helpers.lesson(*[{**c, "status": "published"} for c in cards])
    doc["id"] = lesson_id
    doc["course"]["id"] = course_id
    return doc


def put(db, doc):
    with db.write() as con:
        catalog.import_lesson(con, doc)


@pytest.fixture
def with_a_deleted_card(db):
    put(db, lesson_of(helpers.concept("c-one"), helpers.mc("q-gone")))
    put(db, lesson_of(helpers.concept("c-one")))  # q-gone is deleted


def test_a_deleted_cards_id_is_refused_for_a_new_card_with_a_hint_to_restore_it(db, with_a_deleted_card):
    with pytest.raises(revisions.RevisionError) as refused:
        with db.connect() as con:
            revisions.require_unreserved(con, COURSE, "q-gone")
    assert "deleted" in refused.value.problem
    assert "rollback_card" in refused.value.fix and "q-gone" in refused.value.fix and COURSE in refused.value.fix
    assert "another id" in refused.value.fix


def test_an_id_in_use_or_never_used_is_free(db, with_a_deleted_card):
    with db.connect() as con:
        revisions.require_unreserved(con, COURSE, "c-one")      # in use: that is a clash, not a reservation
        revisions.require_unreserved(con, COURSE, "q-brand-new")


def test_importing_a_lesson_with_a_deleted_cards_id_fails_and_suggests_restoring_it(db, with_a_deleted_card):
    with pytest.raises(catalog.CatalogError) as refused:
        put(db, lesson_of(helpers.concept("c-one"), helpers.mc("q-gone", body="A different question.")))
    message = str(refused.value)
    assert "q-gone" in message and "deleted" in message and "rollback_card" in message


def test_a_refused_import_changes_nothing(db, with_a_deleted_card):
    with db.connect() as con:
        before = catalog.export_text(con, COURSE, LESSON)
        revs = con.execute("SELECT COUNT(*) FROM card_revisions").fetchone()[0]
    with pytest.raises(catalog.CatalogError):
        put(db, lesson_of(helpers.concept("c-one", body="Edited."), helpers.mc("q-gone")))
    with db.connect() as con:
        assert catalog.export_text(con, COURSE, LESSON) == before
        assert con.execute("SELECT COUNT(*) FROM card_revisions").fetchone()[0] == revs


def test_the_id_is_reserved_for_every_lesson_of_the_course(db, with_a_deleted_card):
    with pytest.raises(catalog.CatalogError, match="q-gone"):
        put(db, lesson_of(helpers.mc("q-gone"), lesson_id="another-lesson"))


def test_the_same_id_is_free_in_another_course(db, with_a_deleted_card):
    put(db, lesson_of(helpers.mc("q-gone"), course_id="other-course"))
    with db.connect() as con:
        assert con.execute("SELECT 1 FROM cards WHERE course_id = 'other-course' AND id = 'q-gone'").fetchone()


def test_the_id_is_free_again_once_the_card_is_restored(db, with_a_deleted_card):
    with db.write() as con:
        authoring.rollback(con, COURSE, "q-gone", None, client="test")
    put(db, lesson_of(helpers.concept("c-one"), helpers.mc("q-gone", body="Edited after the restore.")))
    with db.connect() as con:
        revisions.require_unreserved(con, COURSE, "q-gone")
