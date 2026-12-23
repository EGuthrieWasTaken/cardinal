"""Task 4.1: `get_progress` shows an agent what the learner has seen and answered."""

from __future__ import annotations

import pytest

import helpers
from authoringkit import COURSE, LESSON, lesson_doc, pub, put
from cardinal.server import catalog
from cardinal.server.db import Database
from learnerkit import STAMP, answer, days_ago, reset_lesson, view
from mcpkit import data_of, text_of, tool

OTHER = "other-course"


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


@pytest.fixture
def lesson(db):
    """Two lessons of one course, so a lesson filter has something to leave out."""
    put(db, lesson_doc(
        ("ch-one", [
            pub(helpers.concept("c-1", title="Rates")),
            pub(helpers.mc("q-1", title="Rate or mean", options=[{"text": "a rate"}, {"text": "a mean"}], correct=0)),
            pub(helpers.mc("q-2", title="Which average", options=[{"text": "median"}, {"text": "mode"}], correct=1)),
            pub(helpers.numeric("n-1", title="Tail area")),
        ]),
    ))
    put(db, lesson_doc(("ch-a", [pub(helpers.mc("q-3", title="Second lesson"))]), lesson_id="second-lesson"))
    return db


def progress(db, **args):
    result = tool(db, "get_progress", **args)
    assert not result.is_error, text_of(result)
    return data_of(result)


def refused(db, **args):
    result = tool(db, "get_progress", **args)
    assert result.is_error, "expected a refusal"
    return text_of(result)


def cards(items):
    return [i["card"] for i in items]


# -- what comes back ---------------------------------------------------------------------------------

def test_cards_seen_answered_right_and_answered_wrong_come_back_in_separate_lists(lesson):
    view(lesson, "c-1")
    view(lesson, "q-1")
    answer(lesson, "q-1", choice=0, correct=True)
    answer(lesson, "q-2", choice=0, correct=False, misconception="median-for-skew")

    got = progress(lesson, course=COURSE)

    assert sorted(cards(got["seen"])) == ["c-1", "q-1"]
    assert cards(got["correct"]) == ["q-1"]
    assert cards(got["wrong"]) == ["q-2"]
    assert got["summary"] == {"seen": 2, "attempts": 2, "correct": 1, "wrong": 1}


def test_an_answer_comes_back_as_the_option_text_the_learner_chose(lesson):
    answer(lesson, "q-2", choice=0, correct=False)
    answer(lesson, "q-1", choice=0, correct=True)

    got = progress(lesson, course=COURSE)

    assert got["wrong"][0]["answer"] == {"choice": 0, "text": "median"}
    assert got["correct"][0]["answer"] == {"choice": 0, "text": "a rate"}


def test_a_numeric_answer_comes_back_as_the_value_and_what_was_typed(lesson):
    answer(lesson, "n-1", choice=None, value=0.03, raw="3%", correct=False)

    [wrong] = progress(lesson, course=COURSE)["wrong"]

    assert wrong["answer"] == {"value": 0.03, "raw": "3%"}


def test_an_attempt_shows_the_card_its_lesson_mode_time_and_misconception(lesson):
    answer(lesson, "q-2", choice=0, correct=False, misconception="median-for-skew", mode="quiz")

    [wrong] = progress(lesson, course=COURSE)["wrong"]

    assert wrong["course"] == COURSE and wrong["lesson"] == LESSON
    assert wrong["card"] == "q-2" and wrong["title"] == "Which average"
    assert wrong["mode"] == "quiz"
    assert wrong["misconception"] == "median-for-skew"
    assert wrong["at"].endswith("Z")


def test_the_newest_attempts_come_first(lesson):
    answer(lesson, "q-1", correct=True, at=days_ago(3))
    answer(lesson, "q-2", choice=1, correct=True, at=days_ago(1))

    assert cards(progress(lesson, course=COURSE)["correct"]) == ["q-2", "q-1"]


def test_with_nothing_done_every_list_is_empty(lesson):
    got = progress(lesson, course=COURSE)

    assert got["seen"] == got["correct"] == got["wrong"] == []
    assert got["summary"] == {"seen": 0, "attempts": 0, "correct": 0, "wrong": 0}
    assert got["truncated"] is False


# -- filters -----------------------------------------------------------------------------------------

def other_course(db):
    put(db, lesson_doc(("ch-x", [pub(helpers.mc("q-x", title="Elsewhere"))]), lesson_id="other-lesson", course_id=OTHER))


def test_progress_for_the_past_seven_days_holds_only_that_courses_attempts_from_those_days(lesson):
    other_course(lesson)
    answer(lesson, "q-1", correct=True, at=days_ago(2))
    answer(lesson, "q-2", correct=False, at=days_ago(6))
    answer(lesson, "q-1", correct=False, at=days_ago(20))
    answer(lesson, "q-x", correct=False, at=days_ago(2), course=OTHER)

    got = progress(lesson, course=COURSE, days=7)

    assert cards(got["correct"]) == ["q-1"]
    assert cards(got["wrong"]) == ["q-2"]
    assert got["summary"]["attempts"] == 2


def test_without_a_course_every_course_is_included_and_each_attempt_names_its_course(lesson):
    other_course(lesson)
    answer(lesson, "q-1", correct=True)
    answer(lesson, "q-x", correct=False, course=OTHER)

    got = progress(lesson)

    assert {(a["course"], a["card"]) for a in got["correct"] + got["wrong"]} == {(COURSE, "q-1"), (OTHER, "q-x")}


def test_a_lesson_filter_leaves_out_the_other_lessons(lesson):
    answer(lesson, "q-1", correct=True)
    answer(lesson, "q-3", correct=True)
    view(lesson, "c-1")
    view(lesson, "q-3")

    got = progress(lesson, course=COURSE, lesson="second-lesson")

    assert cards(got["correct"]) == ["q-3"]
    assert cards(got["seen"]) == ["q-3"]


def test_a_card_that_moved_to_another_lesson_counts_with_the_lesson_it_is_in_now(lesson):
    answer(lesson, "q-3", correct=True)
    first = catalog_doc(lesson, LESSON)
    first["chapters"][0]["cards"].append(card_of_lesson(lesson, "second-lesson", "q-3"))
    second = catalog_doc(lesson, "second-lesson")
    second["chapters"][0]["cards"] = [helpers.concept("c-filler", status="published")]
    both = frozenset({(COURSE, LESSON), (COURSE, "second-lesson")})
    with lesson.write() as con:
        catalog.import_lesson(con, first, batch=both)
        catalog.import_lesson(con, second, batch=both)

    [moved] = progress(lesson, course=COURSE, lesson=LESSON)["correct"]

    assert moved["card"] == "q-3" and moved["lesson"] == LESSON
    assert progress(lesson, course=COURSE, lesson="second-lesson")["correct"] == []


def catalog_doc(db, lesson):
    with db.connect() as con:
        return catalog.export_lesson(con, COURSE, lesson)


def card_of_lesson(db, lesson, card):
    [found] = [c for ch in catalog_doc(db, lesson)["chapters"] for c in ch["cards"] if c["id"] == card]
    return found


def test_since_and_until_dates_cover_whole_days_at_both_ends(lesson):
    answer(lesson, "q-1", correct=True, at="2026-12-09T23:59:59.999999Z")
    answer(lesson, "q-1", correct=True, at="2026-12-10T00:00:00.000000Z")
    answer(lesson, "q-2", choice=1, correct=True, at="2026-12-11T23:59:59.999999Z")
    answer(lesson, "q-2", choice=1, correct=True, at="2026-12-12T00:00:00.000000Z")

    got = progress(lesson, course=COURSE, since="2026-12-10", until="2026-12-11")

    assert [a["at"] for a in got["correct"]] == ["2026-12-11T23:59:59.999999Z", "2026-12-10T00:00:00.000000Z"]


def test_a_timestamp_bound_is_exact_and_an_offset_is_converted_to_utc(lesson):
    answer(lesson, "q-1", correct=True, at="2026-12-10T09:59:59.000000Z")
    answer(lesson, "q-2", choice=1, correct=True, at="2026-12-10T10:00:00.000000Z")
    answer(lesson, "q-2", choice=1, correct=False, at="2026-12-10T10:30:00.000000Z")

    got = progress(lesson, course=COURSE, since="2026-12-10T05:00:00-05:00", until="2026-12-10T10:00:00Z")

    assert [a["at"] for a in got["correct"]] == ["2026-12-10T10:00:00.000000Z"]
    assert got["wrong"] == []


def test_the_range_applies_to_when_a_card_was_last_seen_too(lesson):
    view(lesson, "c-1", at=days_ago(30))
    view(lesson, "q-1", at=days_ago(1))

    assert cards(progress(lesson, course=COURSE, days=7)["seen"]) == ["q-1"]


def test_the_response_states_the_range_it_used(lesson):
    got = progress(lesson, course=COURSE, since="2026-12-10", until="2026-12-11")

    assert got["range"] == {"since": "2026-12-10T00:00:00.000000Z", "until": "2026-12-11T23:59:59.999999Z"}
    assert progress(lesson, course=COURSE)["range"] == {"since": None, "until": None}


# -- what the history shows --------------------------------------------------------------------------

def test_an_answer_given_before_a_reset_stays_in_the_history_marked_as_before_it(lesson):
    answer(lesson, "q-1", correct=False)
    reset_lesson(lesson)
    answer(lesson, "q-2", choice=1, correct=True)

    got = progress(lesson, course=COURSE)

    assert [(a["card"], a["before_reset"]) for a in got["wrong"] + got["correct"]] == [("q-1", True), ("q-2", False)]


def test_a_card_not_opened_again_since_a_reset_is_marked_as_seen_before_it(lesson):
    view(lesson, "c-1")
    view(lesson, "q-1")
    reset_lesson(lesson)
    view(lesson, "q-1")

    got = progress(lesson, course=COURSE)

    assert {s["card"]: s["before_reset"] for s in got["seen"]} == {"c-1": True, "q-1": False}


def change_answer_key(db):
    doc = catalog_doc(db, LESSON)
    [q1] = [c for ch in doc["chapters"] for c in ch["cards"] if c["id"] == "q-1"]
    q1["correct"] = 1
    put(db, doc)


def test_an_answer_given_under_an_old_answer_key_stays_in_the_history_marked_stale(lesson):
    answer(lesson, "q-1", choice=0, correct=True)
    change_answer_key(lesson)

    [kept] = progress(lesson, course=COURSE)["correct"]

    assert kept["card"] == "q-1" and kept["stale"] is True and kept["before_reset"] is False


def test_a_current_answer_is_not_marked_stale(lesson):
    answer(lesson, "q-1", choice=0, correct=True)

    [kept] = progress(lesson, course=COURSE)["correct"]

    assert kept["stale"] is False


def test_the_answer_shows_the_option_text_the_learner_saw_even_after_the_options_were_reworded(lesson):
    answer(lesson, "q-1", choice=0, correct=True)
    doc = catalog_doc(lesson, LESSON)
    [q1] = [c for ch in doc["chapters"] for c in ch["cards"] if c["id"] == "q-1"]
    q1["options"] = [{"text": "something else entirely"}, {"text": "a mean"}]
    put(lesson, doc)

    [kept] = progress(lesson, course=COURSE)["correct"]

    assert kept["answer"] == {"choice": 0, "text": "a rate"}


def test_the_answers_to_a_deleted_card_stay_in_the_history_under_its_title(lesson):
    answer(lesson, "q-2", choice=0, correct=False)
    doc = catalog_doc(lesson, LESSON)
    doc["chapters"][0]["cards"] = [c for c in doc["chapters"][0]["cards"] if c["id"] != "q-2"]
    put(lesson, doc)

    [kept] = progress(lesson, course=COURSE, lesson=LESSON)["wrong"]

    assert kept["card"] == "q-2" and kept["title"] == "Which average"
    assert kept["answer"] == {"choice": 0, "text": "median"}


def test_an_attempt_no_revision_matches_still_shows_the_choice_and_the_current_title(lesson):
    attempt = answer(lesson, "q-1", choice=1, correct=False)
    with lesson.write() as con:
        con.execute("UPDATE attempts SET rev = NULL WHERE id = ?", (attempt,))

    [kept] = progress(lesson, course=COURSE)["wrong"]

    assert kept["answer"] == {"choice": 1} and kept["title"] == "Rate or mean"


# -- limits ------------------------------------------------------------------------------------------

def test_a_limit_keeps_the_newest_attempts_says_so_and_still_counts_them_all(lesson):
    for i in range(5):
        answer(lesson, "q-1", correct=True, at=f"2026-12-0{i + 1}T10:00:00.000000Z")

    got = progress(lesson, course=COURSE, limit=2)

    assert [a["at"][:10] for a in got["correct"]] == ["2026-12-05", "2026-12-04"]
    assert got["truncated"] is True
    assert got["summary"]["attempts"] == 5 and got["summary"]["correct"] == 5


def test_a_limit_that_holds_everything_is_not_truncated(lesson):
    answer(lesson, "q-1", correct=True)

    assert progress(lesson, course=COURSE, limit=1)["truncated"] is False


# -- refusals ----------------------------------------------------------------------------------------

def test_an_unknown_course_is_refused_and_the_fix_names_list_courses(lesson):
    text = refused(lesson, course="nope")

    assert "no such course" in text and "list_courses" in text


def test_a_lesson_needs_its_course(lesson):
    text = refused(lesson, lesson=LESSON)

    assert "`lesson`" in text and "`course`" in text


def test_an_unknown_lesson_is_refused(lesson):
    text = refused(lesson, course=COURSE, lesson="nope")

    assert "nope" in text and "no such lesson" in text


@pytest.mark.parametrize("field", ["since", "until"])
def test_a_date_that_is_not_a_date_is_refused_with_the_formats_that_work(lesson, field):
    text = refused(lesson, course=COURSE, **{field: "last tuesday"})

    assert f"field `{field}`" in text and "YYYY-MM-DD" in text


def test_a_range_that_ends_before_it_starts_is_refused(lesson):
    text = refused(lesson, course=COURSE, since="2026-12-11", until="2026-12-10")

    assert "before" in text


def test_days_and_since_together_are_refused(lesson):
    text = refused(lesson, course=COURSE, days=7, since="2026-12-01")

    assert "`days`" in text and "`since`" in text


@pytest.mark.parametrize("days", [0, -3])
def test_days_must_be_at_least_one(lesson, days):
    assert "`days`" in refused(lesson, course=COURSE, days=days)


def test_a_limit_below_one_is_refused(lesson):
    assert "`limit`" in refused(lesson, course=COURSE, limit=0)


def test_the_tool_reads_without_changing_anything(lesson):
    answer(lesson, "q-1", correct=True)
    before = _everything(lesson)

    progress(lesson, course=COURSE, days=7)

    assert _everything(lesson) == before


def _everything(db):
    with db.connect() as con:
        return {t: [tuple(r) for r in con.execute(f"SELECT * FROM {t}")] for t in ("attempts", "seen", "resets")}


def test_the_stamp_format_the_tests_use_matches_the_one_the_server_stores():
    from cardinal.server.db import now

    assert STAMP == "%Y-%m-%dT%H:%M:%S.%fZ"
    assert len(now()) == len("2026-12-10T10:00:00.000000Z")
