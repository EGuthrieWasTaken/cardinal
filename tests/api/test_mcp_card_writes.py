"""Task 3.2: `create_cards`, `move_card` and `delete_card`."""

from __future__ import annotations

import pytest

import helpers
from authoringkit import COURSE, LESSON, card_of, lesson_doc, order, positions, pub, put, rows, seen, without_status
from cardinal.server import progress
from cardinal.server.db import Database
from mcpkit import data_of, text_of, tool


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


@pytest.fixture
def lesson(db):
    put(db, lesson_doc(
        ("ch-one", [pub(helpers.concept("c-1")), pub(helpers.mc("q-1")), pub(helpers.concept("c-2"))]),
        ("ch-two", [pub(helpers.concept("c-3"))]),
    ))


def new_cards(*ids):
    return [without_status(helpers.concept(i, title=f"Card {i}")) for i in ids]


def create(db, cards, *, chapter="ch-one", **kw):
    return tool(db, "create_cards", course=COURSE, lesson=LESSON, chapter=chapter, cards=cards, **kw)


def answer(db, card_id):
    with db.write() as con:
        progress.record_attempt(con, COURSE, card_id, mode="lesson", answer={"choice": 0}, correct=True,
                                misconception=None, device=progress.Device())


def answered(db):
    with db.connect() as con:
        return sorted(progress.lesson_state(con, COURSE, LESSON)["answers"])


# -- create_cards ----------------------------------------------------------------------------------

def test_five_cards_created_at_the_end_come_back_as_five_drafts_and_the_earlier_cards_keep_their_order(db, lesson):
    result = create(db, new_cards("n-1", "n-2", "n-3", "n-4", "n-5"))
    assert not result.is_error, text_of(result)
    assert data_of(result)["ids"] == ["n-1", "n-2", "n-3", "n-4", "n-5"]
    assert order(db)[0] == ["c-1", "q-1", "c-2", "n-1", "n-2", "n-3", "n-4", "n-5"]
    assert order(db)[1] == ["c-3"]
    assert [card_of(db, f"n-{i}")["status"] for i in range(1, 6)] == ["draft"] * 5
    assert positions(db, "ch-one") == list(range(8))


def test_new_cards_can_go_in_at_any_position_and_the_rest_make_room(db, lesson):
    create(db, new_cards("first"), position=0)
    create(db, new_cards("mid-a", "mid-b"), position=2)
    assert order(db)[0] == ["first", "c-1", "mid-a", "mid-b", "q-1", "c-2"]
    assert positions(db, "ch-one") == list(range(6))


def test_a_position_past_the_end_puts_the_cards_last(db, lesson):
    create(db, new_cards("late"), position=99)
    assert order(db)[0][-1] == "late" and positions(db, "ch-one") == [0, 1, 2, 3]


def test_a_negative_position_is_refused_and_nothing_is_created(db, lesson):
    result = create(db, new_cards("n-1"), position=-1)
    assert result.is_error and "position" in text_of(result) and "fix:" in text_of(result)
    assert "n-1" not in order(db)[0]


def test_new_cards_are_drafts_and_learners_do_not_see_them(db, lesson):
    before = seen(db)
    create(db, new_cards("n-1"))
    assert seen(db) == before


def test_a_new_card_may_say_it_is_a_draft_but_not_that_it_is_published(db, lesson):
    ok = create(db, [helpers.concept("n-1", status="draft")])
    assert not ok.is_error
    refused = create(db, [pub(helpers.concept("n-2"))])
    assert refused.is_error
    assert "card `n-2`" in text_of(refused) and "status" in text_of(refused) and "publish" in text_of(refused)
    assert "n-2" not in order(db)[0]


def test_creating_records_a_revision_with_the_client(db, lesson):
    create(db, new_cards("n-1"))
    [rev] = rows(db, "SELECT rev, op, client FROM card_revisions WHERE card_id = 'n-1'")
    assert rev["op"] == "create" and rev["client"] == "claude-code via http" and rev["rev"] == 1
    assert len(rows(db, "SELECT * FROM card_revisions WHERE card_id = 'c-1'")) == 1


def test_a_draft_with_errors_is_stored_and_the_findings_come_back_with_the_ids(db, lesson):
    one_option = helpers.mc("n-bad", options=[{"text": "only one"}])
    result = create(db, [without_status(one_option), *new_cards("n-ok")])
    assert not result.is_error
    out = data_of(result)
    assert out["ids"] == ["n-bad", "n-ok"]
    assert any(f["card_id"] == "n-bad" and f["field"] == "options" and f["severity"] == "error" for f in out["findings"])
    assert not any(f["card_id"] == "n-ok" and f["severity"] == "error" for f in out["findings"])
    assert card_of(db, "n-bad")["status"] == "draft"


# -- create_cards: refusals ----------------------------------------------------------------------------

def test_the_id_of_a_deleted_card_is_refused_with_a_hint_to_restore_it(db, lesson):
    tool(db, "delete_card", course=COURSE, card="q-1")
    result = create(db, new_cards("q-1"))
    assert result.is_error
    text = text_of(result)
    assert "card `q-1`" in text and "deleted" in text and "rollback_card" in text
    assert "q-1" not in order(db)[0]


def test_an_id_already_in_use_is_refused_and_names_where(db, lesson):
    put(db, lesson_doc(("ch-x", [pub(helpers.concept("elsewhere"))]), lesson_id="other-lesson"))
    same = create(db, new_cards("c-1"))
    other = create(db, new_cards("elsewhere"))
    assert same.is_error and "card `c-1`" in text_of(same) and "update_card" in text_of(same)
    assert other.is_error and "other-lesson" in text_of(other)


def test_the_same_id_twice_in_one_call_is_refused(db, lesson):
    result = create(db, new_cards("n-1", "n-1"))
    assert result.is_error and "card `n-1`" in text_of(result)
    assert "n-1" not in order(db)[0]


@pytest.mark.parametrize("card, mention", [
    ({"type": "concept", "title": "No id", "body": "b"}, "id"),
    ({"id": "Not A Slug", "type": "concept", "title": "t", "body": "b"}, "Not A Slug"),
    ({"id": "n-1", "title": "No type", "body": "b"}, "type"),
    ({"id": "n-1", "type": "essay", "title": "t", "body": "b"}, "essay"),
    ("just a string", "object"),
])
def test_a_card_without_a_usable_id_or_type_is_refused(db, lesson, card, mention):
    result = create(db, [card])
    assert result.is_error and mention in text_of(result) and "fix:" in text_of(result)
    assert order(db)[0] == ["c-1", "q-1", "c-2"]


def test_every_problem_is_reported_at_once_and_nothing_is_created(db, lesson):
    result = create(db, [*new_cards("n-1"), *new_cards("c-1"), {"id": "n-3", "type": "essay"}])
    assert result.is_error
    errors = data_of(result)["errors"]
    assert {e["card"] for e in errors} == {"c-1", "n-3"}
    assert order(db)[0] == ["c-1", "q-1", "c-2"]
    assert rows(db, "SELECT * FROM card_revisions WHERE card_id = 'n-1'") == []


def test_creating_in_a_chapter_that_is_not_there_lists_the_ones_that_are(db, lesson):
    result = create(db, new_cards("n-1"), chapter="ch-nope")
    assert result.is_error
    assert "chapter `ch-nope`" in text_of(result) and "ch-one" in text_of(result) and "put_lesson" in text_of(result)


def test_creating_in_a_lesson_or_course_that_is_not_there_is_refused(db, lesson):
    no_lesson = tool(db, "create_cards", course=COURSE, lesson="nope", chapter="ch-one", cards=new_cards("n-1"))
    no_course = tool(db, "create_cards", course="nope", lesson=LESSON, chapter="ch-one", cards=new_cards("n-1"))
    assert no_lesson.is_error and "lesson `a-course/nope`" in text_of(no_lesson)
    assert no_course.is_error and "course `nope`" in text_of(no_course)


def test_creating_no_cards_is_refused(db, lesson):
    result = create(db, [])
    assert result.is_error and "cards" in text_of(result)


def test_the_same_card_id_can_be_used_in_another_course(db, lesson):
    put(db, lesson_doc(("ch-a", [pub(helpers.concept("x-1"))]), lesson_id="other", course_id="b-course"))
    result = tool(db, "create_cards", course="b-course", lesson="other", chapter="ch-a", cards=new_cards("c-1"))
    assert not result.is_error, text_of(result)


# -- delete_card -------------------------------------------------------------------------------------------

def test_a_deleted_card_leaves_its_lesson_and_the_rest_close_up(db, lesson):
    result = tool(db, "delete_card", course=COURSE, card="q-1")
    assert not result.is_error, text_of(result)
    assert order(db)[0] == ["c-1", "c-2"] and positions(db, "ch-one") == [0, 1]
    assert seen(db)[0] == ["c-1", "c-2"]


def test_deleting_keeps_the_cards_revisions_and_attempts_and_says_how_to_undo_it(db, lesson):
    answer(db, "q-1")
    result = tool(db, "delete_card", course=COURSE, card="q-1")
    out = data_of(result)
    assert out["card"] == "q-1" and "rollback_card" in out["restore"]
    assert [(r["op"], r["deleted"]) for r in rows(db, "SELECT op, deleted FROM card_revisions WHERE card_id = 'q-1' ORDER BY rev")] == [
        ("import", 0), ("delete", 1)]
    assert len(rows(db, "SELECT * FROM attempts WHERE card_id = 'q-1'")) == 1
    assert answered(db) == []


def test_a_deleted_card_can_be_restored_and_its_attempt_counts_again(db, lesson):
    answer(db, "q-1")
    tool(db, "delete_card", course=COURSE, card="q-1")
    tool(db, "rollback_card", course=COURSE, card="q-1")
    assert order(db)[0] == ["c-1", "q-1", "c-2"]
    assert answered(db) == ["q-1"]


def test_deleting_a_card_that_is_not_there_is_refused(db, lesson):
    result = tool(db, "delete_card", course=COURSE, card="q-nope")
    assert result.is_error and "card `q-nope`" in text_of(result) and "fix:" in text_of(result)
    gone = tool(db, "delete_card", course=COURSE, card="q-1")
    twice = tool(db, "delete_card", course=COURSE, card="q-1")
    assert not gone.is_error and twice.is_error and "rollback_card" in text_of(twice)


# -- move_card ----------------------------------------------------------------------------------------------

def test_a_card_moves_to_another_position_in_its_chapter(db, lesson):
    result = tool(db, "move_card", course=COURSE, card="c-2", position=0)
    assert not result.is_error, text_of(result)
    assert order(db)[0] == ["c-2", "c-1", "q-1"] and positions(db, "ch-one") == [0, 1, 2]
    assert seen(db)[0] == ["c-2", "c-1", "q-1"]


def test_a_card_moves_to_another_chapter_at_the_end_or_at_a_position(db, lesson):
    tool(db, "move_card", course=COURSE, card="q-1", chapter="ch-two")
    assert order(db) == [["c-1", "c-2"], ["c-3", "q-1"]]
    tool(db, "move_card", course=COURSE, card="c-2", chapter="ch-two", position=0)
    assert order(db) == [["c-1"], ["c-2", "c-3", "q-1"]]
    assert positions(db, "ch-one") == [0] and positions(db, "ch-two") == [0, 1, 2]


def test_a_moved_card_keeps_its_id_and_still_shows_as_answered(db, lesson):
    answer(db, "q-1")
    assert answered(db) == ["q-1"]
    tool(db, "move_card", course=COURSE, card="q-1", chapter="ch-two")
    assert answered(db) == ["q-1"]
    assert card_of(db, "q-1")["id"] == "q-1"
    assert rows(db, "SELECT chapter_id FROM cards WHERE id = 'q-1'") == [{"chapter_id": "ch-two"}]


def test_a_move_is_a_revision_that_keeps_the_content(db, lesson):
    tool(db, "move_card", course=COURSE, card="q-1", chapter="ch-two")
    first, second = rows(db, "SELECT rev, op, client, chapter_id, content_json FROM card_revisions WHERE card_id = 'q-1' ORDER BY rev")
    assert (second["rev"], second["op"], second["client"], second["chapter_id"]) == (2, "move", "claude-code via http", "ch-two")
    assert second["content_json"] == first["content_json"]
    history = data_of(tool(db, "get_card_history", course=COURSE, card="q-1"))["revisions"]
    assert history[0]["op"] == "move" and history[0]["diff"] == []


def test_moving_a_card_to_where_it_already_is_changes_nothing(db, lesson):
    result = tool(db, "move_card", course=COURSE, card="q-1", position=1)
    assert not result.is_error and data_of(result)["moved"] is False
    assert len(rows(db, "SELECT * FROM card_revisions WHERE card_id = 'q-1'")) == 1


def test_a_position_past_the_end_moves_the_card_to_the_end(db, lesson):
    tool(db, "move_card", course=COURSE, card="c-1", position=50)
    assert order(db)[0] == ["q-1", "c-2", "c-1"]


def test_a_held_back_card_is_shown_to_learners_in_its_new_place_with_its_old_content(db, lesson):
    with db.connect() as conn:
        from cardinal.server import catalog

        doc = catalog.export_lesson(conn, COURSE, LESSON)
    doc["chapters"][0]["cards"][0].update(status="draft", body="Held back edit.")
    put(db, doc)
    tool(db, "move_card", course=COURSE, card="c-1", chapter="ch-two")
    with db.connect() as conn:
        shown = catalog.export_lesson(conn, COURSE, LESSON, published=True)
    moved = shown["chapters"][1]["cards"][-1]
    assert moved["id"] == "c-1" and moved["body"] == "Plain text."
    assert card_of(db, "c-1")["body"] == "Held back edit." and card_of(db, "c-1")["status"] == "draft"


def test_a_move_needs_a_destination_and_a_real_chapter(db, lesson):
    nothing = tool(db, "move_card", course=COURSE, card="c-1")
    nowhere = tool(db, "move_card", course=COURSE, card="c-1", chapter="ch-nope")
    negative = tool(db, "move_card", course=COURSE, card="c-1", position=-2)
    assert nothing.is_error and "chapter" in text_of(nothing) and "position" in text_of(nothing)
    assert nowhere.is_error and "chapter `ch-nope`" in text_of(nowhere) and "ch-one" in text_of(nowhere) and "ch-two" in text_of(nowhere)
    assert negative.is_error and "position" in text_of(negative)
    assert order(db) == [["c-1", "q-1", "c-2"], ["c-3"]]


def test_moving_a_card_that_is_not_there_is_refused(db, lesson):
    result = tool(db, "move_card", course=COURSE, card="q-nope", position=0)
    assert result.is_error and "card `q-nope`" in text_of(result)
