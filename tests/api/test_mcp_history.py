"""Task 2.2: `get_card_history` and `rollback_card`."""

from __future__ import annotations

import json

import pytest

import helpers
from authoringkit import cite
from cardinal.server import catalog, progress, revisions
from cardinal.server.db import Database
from mcpkit import data_of, text_of, tool

COURSE, LESSON = "a-course", "a-lesson"
EDITOR = "claude-code"


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


def lesson_with(*cards, extra=(), drafts=()):
    """One chapter of published cards (`extra` adds a second chapter), as lesson JSON; `drafts` names cards left as drafts."""

    def status(card):
        return "draft" if card["id"] in drafts else "published"

    chapters = [{"id": "ch-one", "title": "One", "cards": [{**c, "status": status(c)} for c in cards]}]
    if extra:
        chapters.append({"id": "ch-two", "title": "Two", "cards": [{**c, "status": status(c)} for c in extra]})
    return helpers.lesson(chapters=chapters)


def put(db, lesson, client="import"):
    with db.write() as con:
        catalog.import_lesson(con, lesson, client=client)
    cite(db, lesson["course"]["id"])


def edit(db, card_id, client="claude-ai via http", **fields):
    """Change a card's fields the way an import of the edited lesson does, as `client`."""
    with db.connect() as con:
        doc = catalog.export_lesson(con, COURSE, LESSON)
    for chapter in doc["chapters"]:
        for card in chapter["cards"]:
            if card["id"] == card_id:
                card.update(fields)
    put(db, doc, client=client)


def rows(db, sql, *args):
    with db.connect() as con:
        return [dict(r) for r in con.execute(sql, args)]


def card_now(db, card_id):
    [row] = rows(db, "SELECT data FROM cards WHERE course_id = ? AND id = ?", COURSE, card_id)
    return json.loads(row["data"])


def seen_by_learners(db, card_id):
    with db.connect() as con:
        doc = catalog.export_lesson(con, COURSE, LESSON, published=True)
    cards = {c["id"]: c for ch in doc["chapters"] for c in ch["cards"]}
    return cards.get(card_id)


def history(db, card_id="q-one"):
    result = tool(db, "get_card_history", course=COURSE, card=card_id)
    assert not result.is_error, text_of(result)
    return data_of(result)["revisions"]


# -- get_card_history ---------------------------------------------------------------------------

def by_path(ops):
    return sorted(ops, key=lambda op: op["path"])


def edited_three_times(db):
    put(db, lesson_with(helpers.mc("q-one", explanation="First.")), client="import")
    edit(db, "q-one", client="claude-ai via http", explanation="Second.")
    edit(db, "q-one", client="claude-code via stdio", explanation="Third.", hint="A hint.")
    edit(db, "q-one", client="claude-code via stdio", explanation="Fourth.")


def test_a_card_edited_three_times_has_four_revisions_and_three_diffs(db):
    edited_three_times(db)
    revisions = history(db)
    assert [r["rev"] for r in revisions] == [4, 3, 2, 1]
    assert [r["diff"] is not None for r in revisions] == [True, True, True, False]
    assert revisions[0]["diff"] == [{"op": "replace", "path": "/explanation", "value": "Fourth."}]
    assert by_path(revisions[1]["diff"]) == [
        {"op": "replace", "path": "/explanation", "value": "Third."},
        {"op": "add", "path": "/hint", "value": "A hint."},
    ]
    assert revisions[2]["diff"] == [{"op": "replace", "path": "/explanation", "value": "Second."}]


def test_each_revision_carries_its_time_client_and_kind_of_change(db):
    edited_three_times(db)
    revisions = history(db)
    assert [r["client"] for r in revisions] == [
        "claude-code via stdio", "claude-code via stdio", "claude-ai via http", "import"]
    assert all(r["time"].endswith("Z") for r in revisions)
    assert revisions[-1]["op"] == "import"
    assert revisions[-1]["diff"] is None


def test_history_says_which_revision_learners_see_and_where_the_card_sat(db):
    edited_three_times(db)
    revisions = history(db)
    assert [r["published"] for r in revisions] == [True, False, False, False]
    assert revisions[0]["lesson"] == LESSON and revisions[0]["chapter"] == "ch-one"
    assert revisions[0]["position"] == 0


def test_history_marks_a_held_back_edit_and_the_revision_still_shown(db):
    put(db, lesson_with(helpers.mc("q-one")))
    edit(db, "q-one", explanation="Held back.", status="draft")
    revisions = history(db)
    assert [(r["rev"], r["status"], r["published"]) for r in revisions] == [(2, "draft", False), (1, "published", True)]


def test_history_of_a_deleted_card_ends_with_its_deletion(db):
    put(db, lesson_with(helpers.mc("q-one"), helpers.mc("q-two")))
    put(db, lesson_with(helpers.mc("q-two")))
    revisions = history(db)
    assert [(r["rev"], r["op"], r["deleted"]) for r in revisions] == [(2, "delete", True), (1, "import", False)]
    assert revisions[0]["diff"] == []


def test_history_of_a_card_that_does_not_exist_names_the_card(db):
    put(db, lesson_with(helpers.mc("q-one")))
    result = tool(db, "get_card_history", course=COURSE, card="q-nope")
    assert result.is_error
    assert "card `q-nope`" in text_of(result) and "fix:" in text_of(result)
    assert data_of(result)["errors"][0]["card"] == "q-nope"


def test_history_of_a_course_that_does_not_exist_is_an_error_too(db):
    result = tool(db, "get_card_history", course="no-course", card="q-one")
    assert result.is_error and "no-course" in text_of(result)


def test_history_is_a_read_and_changes_nothing(db):
    edited_three_times(db)
    before = rows(db, "SELECT * FROM card_revisions ORDER BY card_id, rev")
    history(db)
    assert rows(db, "SELECT * FROM card_revisions ORDER BY card_id, rev") == before


# -- rollback_card: undoing an edit ----------------------------------------------------------------

def test_rolling_back_writes_the_old_content_as_a_new_revision(db):
    edited_three_times(db)
    original = card_now(db, "q-one")
    first = json.loads(rows(db, "SELECT content_json FROM card_revisions WHERE card_id = 'q-one' AND rev = 2")[0]["content_json"])
    result = tool(db, "rollback_card", client=EDITOR, course=COURSE, card="q-one", rev=2)
    assert not result.is_error, text_of(result)
    assert card_now(db, "q-one") == first != original
    revisions = history(db)
    assert [r["rev"] for r in revisions] == [5, 4, 3, 2, 1]
    assert revisions[0]["op"] == "rollback" and revisions[0]["client"] == f"{EDITOR} via http"
    assert by_path(revisions[0]["diff"]) == [
        {"op": "replace", "path": "/explanation", "value": "Second."},
        {"op": "remove", "path": "/hint"},
    ]


def test_rolling_back_never_changes_the_revisions_that_were_already_there(db):
    edited_three_times(db)
    before = rows(db, "SELECT * FROM card_revisions ORDER BY rev")
    tool(db, "rollback_card", course=COURSE, card="q-one", rev=1)
    assert rows(db, "SELECT * FROM card_revisions ORDER BY rev")[:4] == before


def test_a_rolled_back_card_shows_the_old_content_to_learners(db):
    edited_three_times(db)
    result = tool(db, "rollback_card", course=COURSE, card="q-one", rev=1)
    assert data_of(result)["published"] is True
    assert seen_by_learners(db, "q-one")["explanation"] == "First."


def test_without_a_revision_a_rollback_undoes_the_last_edit(db):
    edited_three_times(db)
    tool(db, "rollback_card", course=COURSE, card="q-one")
    assert card_now(db, "q-one")["explanation"] == "Third."


def test_a_rollback_keeps_the_card_where_it_is(db):
    put(db, lesson_with(helpers.mc("q-one"), helpers.mc("q-two"), extra=[helpers.concept("c-two")]))
    edit(db, "q-one", explanation="Changed.")
    tool(db, "rollback_card", course=COURSE, card="q-one", rev=1)
    [row] = rows(db, "SELECT chapter_id, position FROM cards WHERE id = 'q-one'")
    assert row == {"chapter_id": "ch-one", "position": 0}


def test_rolling_back_to_what_the_card_already_says_is_refused(db):
    edited_three_times(db)
    result = tool(db, "rollback_card", course=COURSE, card="q-one", rev=4)
    assert result.is_error
    assert "card `q-one`" in text_of(result) and "revision 4" in text_of(result) and "fix:" in text_of(result)
    assert len(history(db)) == 4


def test_a_revision_that_does_not_exist_is_refused_with_the_ones_that_do(db):
    edited_three_times(db)
    result = tool(db, "rollback_card", course=COURSE, card="q-one", rev=9)
    assert result.is_error
    assert "revision 9" in text_of(result) and "1 to 4" in text_of(result)


def test_a_card_with_one_revision_has_nothing_to_roll_back_to(db):
    put(db, lesson_with(helpers.mc("q-one")))
    result = tool(db, "rollback_card", course=COURSE, card="q-one")
    assert result.is_error and "no earlier revision" in text_of(result)


# -- rollback_card: what learners see ----------------------------------------------------------------

def test_a_rollback_to_a_draft_revision_leaves_learners_with_what_they_had(db):
    put(db, lesson_with(helpers.mc("q-one"), drafts={"q-one"}))
    edit(db, "q-one", status="published", explanation="Published.")
    result = tool(db, "rollback_card", course=COURSE, card="q-one", rev=1)
    assert data_of(result)["published"] is False
    assert card_now(db, "q-one")["status"] == "draft"
    assert seen_by_learners(db, "q-one")["explanation"] == "Published."


def test_a_rollback_to_content_that_no_longer_validates_is_held_back_with_findings(db):
    broken = helpers.numeric("q-num", computation="2 + 2", answer=5.0)  # 2 + 2 is not 5
    put(db, lesson_with(broken))
    edit(db, "q-num", answer=4.0)
    result = tool(db, "rollback_card", course=COURSE, card="q-num", rev=1)
    assert not result.is_error
    out = data_of(result)
    assert out["published"] is False
    assert any(f["field"] == "answer" and f["severity"] == "error" for f in out["findings"])
    assert card_now(db, "q-num")["answer"] == 5.0 and card_now(db, "q-num")["status"] == "draft"
    assert seen_by_learners(db, "q-num")["answer"] == 4.0


# -- rollback_card: restoring a deleted card ------------------------------------------------------------

def deleted_card(db):
    put(db, lesson_with(helpers.concept("c-one"), helpers.mc("q-one"), helpers.mc("q-two"), extra=[helpers.concept("c-two")]))
    with db.write() as con:
        progress.record_attempt(con, COURSE, "q-one", mode="lesson", answer={"choice": 0}, correct=True,
                                misconception=None, device=progress.Device())
    put(db, lesson_with(helpers.concept("c-one"), helpers.mc("q-two"), extra=[helpers.concept("c-two")]))


def answered(db):
    with db.connect() as con:
        return sorted(progress.lesson_state(con, COURSE, LESSON)["answers"])


def test_a_deleted_card_comes_back_where_it_was_with_its_id(db):
    deleted_card(db)
    assert answered(db) == []
    result = tool(db, "rollback_card", client=EDITOR, course=COURSE, card="q-one")
    assert not result.is_error, text_of(result)
    with db.connect() as con:
        doc = catalog.export_lesson(con, COURSE, LESSON)
    assert [[c["id"] for c in ch["cards"]] for ch in doc["chapters"]] == [["c-one", "q-one", "q-two"], ["c-two"]]


def test_a_restored_card_counts_its_attempts_again(db):
    deleted_card(db)
    tool(db, "rollback_card", course=COURSE, card="q-one")
    assert answered(db) == ["q-one"]


def test_a_restore_is_a_new_revision_and_the_deletion_stays_in_the_history(db):
    deleted_card(db)
    tool(db, "rollback_card", client=EDITOR, course=COURSE, card="q-one")
    revisions = history(db)
    assert [(r["rev"], r["op"], r["deleted"]) for r in revisions] == [
        (3, "restore", False), (2, "delete", True), (1, "import", False)]
    assert revisions[0]["client"] == f"{EDITOR} via http"


def test_a_restored_card_is_published_again_when_it_was_published_and_still_valid(db):
    deleted_card(db)
    result = tool(db, "rollback_card", course=COURSE, card="q-one", rev=1)
    assert data_of(result)["published"] is True
    assert seen_by_learners(db, "q-one") is not None


def test_a_restored_card_stops_reserving_its_id(db):
    deleted_card(db)
    tool(db, "rollback_card", course=COURSE, card="q-one")
    with db.connect() as con:
        assert not revisions.is_reserved(con, COURSE, "q-one")


def test_restoring_to_an_earlier_revision_of_a_deleted_card(db):
    put(db, lesson_with(helpers.mc("q-one", explanation="Old."), helpers.mc("q-two")))
    edit(db, "q-one", explanation="New.")
    put(db, lesson_with(helpers.mc("q-two")))
    tool(db, "rollback_card", course=COURSE, card="q-one", rev=1)
    assert card_now(db, "q-one")["explanation"] == "Old."


def test_a_deleted_card_whose_chapter_is_gone_cannot_be_restored_into_nothing(db):
    deleted_card(db)
    put(db, lesson_with(helpers.mc("q-two")))  # chapter ch-two is gone, and with it c-two
    result = tool(db, "rollback_card", course=COURSE, card="c-two")
    assert result.is_error
    text = text_of(result)
    assert "card `c-two`" in text and "chapter `ch-two`" in text and "fix:" in text
    assert [r["op"] for r in history(db, "c-two")] == ["delete", "import"]


def test_a_failed_restore_leaves_nothing_behind(db):
    deleted_card(db)
    put(db, lesson_with(helpers.mc("q-two")))
    before = rows(db, "SELECT * FROM card_revisions ORDER BY card_id, rev")
    result = tool(db, "rollback_card", course=COURSE, card="c-two")
    assert result.is_error
    assert rows(db, "SELECT * FROM card_revisions ORDER BY card_id, rev") == before
    assert rows(db, "SELECT id FROM cards WHERE id = 'c-two'") == []


def test_restoring_inserts_in_place_and_does_not_replace_the_card_that_took_its_position(db):
    put(db, lesson_with(helpers.concept("c-one"), helpers.concept("c-two"), helpers.concept("c-three")))
    put(db, lesson_with(helpers.concept("c-one"), helpers.concept("c-three")))
    tool(db, "rollback_card", course=COURSE, card="c-two")
    with db.connect() as con:
        doc = catalog.export_lesson(con, COURSE, LESSON)
    assert [c["id"] for c in doc["chapters"][0]["cards"]] == ["c-one", "c-two", "c-three"]
    assert [r["position"] for r in rows(db, "SELECT position FROM cards ORDER BY position")] == [0, 1, 2]


def test_a_card_of_another_course_is_not_reached(db):
    put(db, lesson_with(helpers.mc("q-one")))
    result = tool(db, "rollback_card", course="other-course", card="q-one")
    assert result.is_error
