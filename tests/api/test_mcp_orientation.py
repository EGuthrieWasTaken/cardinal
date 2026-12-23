"""Task 3.1: `list_courses`, `get_course` and `put_lesson`."""

from __future__ import annotations

import pytest

import helpers
from cardinal.server import catalog
from cardinal.server.db import Database
from mcpkit import data_of, text_of, tool

COURSE, LESSON = "a-course", "a-lesson"


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


def lesson_doc(lesson_id, chapters, *, course_id=COURSE, course_title="A course", code="X 1", acronyms=()):
    """Lesson JSON; each chapter is (id, [cards]) and a card named in no `draft` list is published."""
    doc = helpers.lesson(chapters=[
        {"id": cid, "title": cid.replace("-", " ").title(), "cards": cards} for cid, cards in chapters
    ])
    doc["id"] = lesson_id
    doc["title"] = lesson_id.replace("-", " ").title()
    doc["course"] = {"id": course_id, "code": code, "title": course_title, "acronyms": list(acronyms)}
    return doc


def pub(card):
    return {**card, "status": "published"}


def put(db, doc):
    with db.write() as con:
        catalog.import_lesson(con, doc)


def rows(db, sql, *args):
    with db.connect() as con:
        return [dict(r) for r in con.execute(sql, args)]


REVISIONS = 6  # one per card in `two_lessons`


@pytest.fixture
def two_lessons(db):
    put(db, lesson_doc("lesson-one", [
        ("basics", [pub(helpers.concept("c-1")), pub(helpers.mc("q-1")), helpers.mc("q-2")]),
        ("more", [helpers.concept("c-2"), helpers.concept("c-3")]),
    ], acronyms=("ANOVA",)))
    put(db, lesson_doc("lesson-two", [("only", [pub(helpers.concept("c-4"))])]))


# -- list_courses ---------------------------------------------------------------------------------

def test_a_server_with_no_courses_lists_none(db):
    assert data_of(tool(db, "list_courses")) == {"courses": []}


def test_every_course_is_listed_with_its_lessons_in_order(db, two_lessons):
    put(db, lesson_doc("other-lesson", [("one", [pub(helpers.concept("o-1"))])], course_id="b-course",
                       course_title="B course", code="Y 2"))
    out = data_of(tool(db, "list_courses"))["courses"]
    assert [c["id"] for c in out] == ["a-course", "b-course"]
    first = out[0]
    assert (first["code"], first["title"]) == ("X 1", "A course")
    assert [(l["id"], l["title"]) for l in first["lessons"]] == [("lesson-one", "Lesson One"), ("lesson-two", "Lesson Two")]
    assert first["lessons"][0]["cards"] == {"draft": 3, "published": 2, "held_back": 0}


# -- get_course -----------------------------------------------------------------------------------

def test_get_course_gives_both_lessons_with_their_chapters_and_card_counts(db, two_lessons):
    course = data_of(tool(db, "get_course", course=COURSE))
    assert course["id"] == COURSE and course["title"] == "A course" and course["code"] == "X 1"
    assert [l["id"] for l in course["lessons"]] == ["lesson-one", "lesson-two"]
    one = course["lessons"][0]
    assert [(c["id"], c["title"]) for c in one["chapters"]] == [("basics", "Basics"), ("more", "More")]
    assert [c["cards"] for c in one["chapters"]] == [
        {"draft": 1, "published": 2, "held_back": 0},
        {"draft": 2, "published": 0, "held_back": 0},
    ]
    assert one["cards"] == {"draft": 3, "published": 2, "held_back": 0}
    assert course["lessons"][1]["cards"] == {"draft": 0, "published": 1, "held_back": 0}
    assert course["cards"] == {"draft": 3, "published": 3, "held_back": 0}


def test_get_course_gives_the_acronyms_that_need_no_expansion(db, two_lessons):
    assert data_of(tool(db, "get_course", course=COURSE))["acronyms"] == ["ANOVA"]


def test_a_published_card_with_a_held_back_edit_is_counted_apart(db, two_lessons):
    with db.connect() as con:
        doc = catalog.export_lesson(con, COURSE, "lesson-one")
    doc["chapters"][0]["cards"][1]["status"] = "draft"  # q-1: an edit that is not live
    doc["chapters"][0]["cards"][1]["explanation"] = "Edited."
    put(db, doc)
    counts = data_of(tool(db, "get_course", course=COURSE))["lessons"][0]["chapters"][0]["cards"]
    assert counts == {"draft": 2, "published": 1, "held_back": 1}


def test_a_course_with_no_notation_of_its_own_comes_with_the_default_and_without_exam_rules(db, two_lessons):
    course = data_of(tool(db, "get_course", course=COURSE))
    assert {e["scope"] for e in course["notation"]} == {"default"} and "exam_rules" not in course


def test_an_unknown_course_is_an_error_that_says_where_to_look(db, two_lessons):
    result = tool(db, "get_course", course="no-such-course")
    assert result.is_error
    assert "no-such-course" in text_of(result) and "list_courses" in text_of(result)


# -- put_lesson: adding a chapter ----------------------------------------------------------------

def test_a_chapter_added_at_the_end_leaves_the_chapters_and_cards_unchanged(db, two_lessons):
    before = rows(db, "SELECT * FROM card_revisions ORDER BY course_id, card_id, rev")
    cards_before = rows(db, "SELECT id, lesson_id, chapter_id, position, data FROM cards ORDER BY id")
    result = tool(db, "put_lesson", course=COURSE, lesson="lesson-one", chapters=[
        {"id": "basics", "title": "Basics"}, {"id": "more", "title": "More"}, {"id": "extra", "title": "Extra"}])
    assert not result.is_error, text_of(result)
    assert [c["id"] for c in data_of(result)["chapters"]] == ["basics", "more", "extra"]
    assert rows(db, "SELECT * FROM card_revisions ORDER BY course_id, card_id, rev") == before
    assert rows(db, "SELECT id, lesson_id, chapter_id, position, data FROM cards ORDER BY id") == cards_before
    course = data_of(tool(db, "get_course", course=COURSE))
    assert [c["id"] for c in course["lessons"][0]["chapters"]] == ["basics", "more", "extra"]
    assert course["lessons"][0]["chapters"][2]["cards"] == {"draft": 0, "published": 0, "held_back": 0}


def test_put_lesson_renames_the_lesson_and_its_chapters_without_touching_cards(db, two_lessons):
    tool(db, "put_lesson", course=COURSE, lesson="lesson-one", title="First lesson", chapters=[
        {"id": "basics", "title": "The basics"}, {"id": "more", "title": "More"}])
    course = data_of(tool(db, "get_course", course=COURSE))
    assert course["lessons"][0]["title"] == "First lesson"
    assert course["lessons"][0]["chapters"][0]["title"] == "The basics"
    assert len(rows(db, "SELECT * FROM card_revisions")) == REVISIONS


def test_leaving_out_the_chapters_keeps_them_and_only_changes_the_title(db, two_lessons):
    tool(db, "put_lesson", course=COURSE, lesson="lesson-one", title="Retitled")
    lesson = data_of(tool(db, "get_course", course=COURSE))["lessons"][0]
    assert lesson["title"] == "Retitled" and [c["id"] for c in lesson["chapters"]] == ["basics", "more"]


def test_reordering_chapters_reorders_the_lesson_and_keeps_every_card(db, two_lessons):
    tool(db, "put_lesson", course=COURSE, lesson="lesson-one", chapters=[
        {"id": "more", "title": "More"}, {"id": "basics", "title": "Basics"}])
    with db.connect() as con:
        doc = catalog.export_lesson(con, COURSE, "lesson-one")
    assert [[c["id"] for c in ch["cards"]] for ch in doc["chapters"]] == [["c-2", "c-3"], ["c-1", "q-1", "q-2"]]
    assert len(rows(db, "SELECT * FROM card_revisions")) == REVISIONS


def test_an_empty_chapter_can_be_dropped(db, two_lessons):
    tool(db, "put_lesson", course=COURSE, lesson="lesson-one", chapters=[
        {"id": "basics", "title": "Basics"}, {"id": "more", "title": "More"}, {"id": "empty", "title": "Empty"}])
    result = tool(db, "put_lesson", course=COURSE, lesson="lesson-one", chapters=[
        {"id": "basics", "title": "Basics"}, {"id": "more", "title": "More"}])
    assert not result.is_error
    assert [c["id"] for c in data_of(result)["chapters"]] == ["basics", "more"]


def test_a_chapter_that_holds_cards_cannot_be_dropped(db, two_lessons):
    result = tool(db, "put_lesson", course=COURSE, lesson="lesson-one", chapters=[{"id": "basics", "title": "Basics"}])
    assert result.is_error
    text = text_of(result)
    assert "chapter `more`" in text and "c-2" in text and "c-3" in text and "fix:" in text
    assert "move_card" in text and "delete_card" in text
    assert [c["id"] for c in data_of(tool(db, "get_course", course=COURSE))["lessons"][0]["chapters"]] == ["basics", "more"]


# -- put_lesson: creating -------------------------------------------------------------------------

def test_a_lesson_is_created_in_an_existing_course_in_one_call(db, two_lessons):
    result = tool(db, "put_lesson", course=COURSE, lesson="lesson-three", title="Lesson three",
                  chapters=[{"id": "intro", "title": "Intro"}, {"id": "body", "title": "Body"}])
    assert not result.is_error, text_of(result)
    course = data_of(tool(db, "get_course", course=COURSE))
    assert [l["id"] for l in course["lessons"]] == ["lesson-one", "lesson-two", "lesson-three"]
    assert course["acronyms"] == ["ANOVA"]
    assert [c["id"] for c in course["lessons"][2]["chapters"]] == ["intro", "body"]


def test_a_new_course_needs_a_title_and_gets_it_with_its_first_lesson(db):
    refused = tool(db, "put_lesson", course="new-course", lesson="first", title="First", chapters=[{"id": "ch", "title": "Ch"}])
    assert refused.is_error and "new-course" in text_of(refused) and "course_title" in text_of(refused)
    assert data_of(tool(db, "list_courses")) == {"courses": []}

    made = tool(db, "put_lesson", course="new-course", lesson="first", title="First", chapters=[{"id": "ch", "title": "Ch"}],
                course_title="A new course", course_code="Z 9")
    assert not made.is_error, text_of(made)
    [course] = data_of(tool(db, "list_courses"))["courses"]
    assert (course["id"], course["title"], course["code"]) == ("new-course", "A new course", "Z 9")


def test_a_new_lesson_needs_a_title_and_at_least_one_chapter(db, two_lessons):
    no_title = tool(db, "put_lesson", course=COURSE, lesson="lesson-three", chapters=[{"id": "ch", "title": "Ch"}])
    assert no_title.is_error and "title" in text_of(no_title) and "lesson `a-course/lesson-three`" in text_of(no_title)
    no_chapters = tool(db, "put_lesson", course=COURSE, lesson="lesson-three", title="Three", chapters=[])
    assert no_chapters.is_error and "chapter" in text_of(no_chapters)
    assert "lesson-three" not in [l["id"] for l in data_of(tool(db, "get_course", course=COURSE))["lessons"]]


def test_the_course_title_cannot_be_changed_through_a_lesson(db, two_lessons):
    result = tool(db, "put_lesson", course=COURSE, lesson="lesson-one", course_title="Another title")
    assert result.is_error and "course_title" in text_of(result) and "fix:" in text_of(result)


# -- put_lesson: refusals ------------------------------------------------------------------------

KEPT = [{"id": "basics", "title": "Basics"}, {"id": "more", "title": "More"}]


@pytest.mark.parametrize("extra, mention", [
    ({"id": "Not Kebab", "title": "Bad id"}, "Not Kebab"),
    ({"id": "ok", "title": ""}, "chapters.2.title"),
    ({"id": "basics", "title": "Again"}, "basics"),
])
def test_bad_chapters_are_refused_and_change_nothing(db, two_lessons, extra, mention):
    before = rows(db, "SELECT * FROM chapters ORDER BY lesson_id, position")
    result = tool(db, "put_lesson", course=COURSE, lesson="lesson-one", chapters=[*KEPT, extra])
    assert result.is_error and mention in text_of(result)
    assert "lesson `a-course/lesson-one`" in text_of(result)
    assert rows(db, "SELECT * FROM chapters ORDER BY lesson_id, position") == before


def test_every_problem_with_the_chapters_is_reported_in_one_answer(db, two_lessons):
    result = tool(db, "put_lesson", course=COURSE, lesson="lesson-one", chapters=[
        {"id": "basics", "title": "Basics"}, {"id": "Not Kebab", "title": "Bad id"}])
    assert result.is_error
    errors = data_of(result)["errors"]
    assert len(errors) == 2
    assert any("`more`" in e["problem"] for e in errors) and any("Not Kebab" in e["problem"] for e in errors)


def test_a_lesson_id_that_is_not_kebab_case_is_refused(db, two_lessons):
    result = tool(db, "put_lesson", course=COURSE, lesson="Lesson 3", title="Three", chapters=[{"id": "ch", "title": "Ch"}])
    assert result.is_error and "Lesson 3" in text_of(result)


def test_put_lesson_in_an_unknown_course_without_a_title_is_refused_before_anything_is_written(db):
    result = tool(db, "put_lesson", course="nope", lesson="first", title="First", chapters=[{"id": "ch", "title": "Ch"}])
    assert result.is_error and "course_title" in text_of(result)
    assert rows(db, "SELECT * FROM courses") == [] and rows(db, "SELECT * FROM lessons") == []
