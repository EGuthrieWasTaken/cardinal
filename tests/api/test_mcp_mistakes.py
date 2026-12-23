"""Task 4.2: `get_mistakes` groups the learner's wrong answers by misconception and by tag."""

from __future__ import annotations

import pytest

import helpers
from authoringkit import COURSE, LESSON, lesson_doc, pub, put
from cardinal.server import catalog
from cardinal.server.db import Database
from learnerkit import answer, days_ago, reset_lesson
from mcpkit import data_of, text_of, tool

OTHER = "other-course"
RATES, MEANS = "topic:rates", "topic:averages"


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


def question(card_id, *, tags=(), title=None):
    return pub(helpers.mc(card_id, title=title or f"Title of {card_id}", tags=list(tags),
                          options=[{"text": "right"}, {"text": "wrong one"}, {"text": "wrong two"}], correct=0))


@pytest.fixture
def lesson(db):
    put(db, lesson_doc(
        ("ch-one", [
            question("q-1", tags=[RATES]),
            question("q-2", tags=[RATES]),
            question("q-3", tags=[RATES, MEANS]),
            question("q-4", tags=[MEANS]),
            question("q-5"),
            question("q-quiz", tags=["quiz", MEANS]),
            pub(helpers.numeric("n-1", title="Tail area", tags=[RATES])),
        ]),
    ))
    put(db, lesson_doc(("ch-a", [question("q-s", tags=[RATES])]), lesson_id="second-lesson"))
    return db


def mistakes(db, **args):
    result = tool(db, "get_mistakes", **args)
    assert not result.is_error, text_of(result)
    return data_of(result)


def refused(db, **args):
    result = tool(db, "get_mistakes", **args)
    assert result.is_error, "expected a refusal"
    return text_of(result)


def group(groups, name, key="misconception"):
    [found] = [g for g in groups if g[key] == name]
    return found


def cards_of(g):
    return sorted(c["card"] for c in g["cards"])


def edit_card(db, card_id, **fields):
    with db.connect() as con:
        doc = catalog.export_lesson(con, COURSE, LESSON)
    [card] = [c for ch in doc["chapters"] for c in ch["cards"] if c["id"] == card_id]
    card.update(fields)
    put(db, doc)


def wrong(db, card, *, misconception=None, choice=1, **kw):
    return answer(db, card, choice=choice, correct=False, misconception=misconception, **kw)


# -- by misconception --------------------------------------------------------------------------------

def test_four_cards_answered_wrong_with_one_misconception_make_one_group_of_four_with_those_cards(lesson):
    for card in ("q-1", "q-2", "q-3", "q-4"):
        wrong(lesson, card, misconception="rate-vs-mean")
    wrong(lesson, "q-5", misconception="sum-for-mean")

    got = mistakes(lesson, course=COURSE)

    g = group(got["by_misconception"], "rate-vs-mean")
    assert g["count"] == 4
    assert cards_of(g) == ["q-1", "q-2", "q-3", "q-4"]
    assert group(got["by_misconception"], "sum-for-mean")["count"] == 1


def test_a_card_answered_wrong_three_times_counts_three_and_lists_each_answer_newest_first(lesson):
    wrong(lesson, "q-1", misconception="rate-vs-mean", choice=1, at=days_ago(3))
    wrong(lesson, "q-1", misconception="rate-vs-mean", choice=1, at=days_ago(2))
    wrong(lesson, "q-1", misconception="rate-vs-mean", choice=2, at=days_ago(1))

    g = group(mistakes(lesson, course=COURSE)["by_misconception"], "rate-vs-mean")

    [card] = g["cards"]
    assert g["count"] == 3 and card["count"] == 3
    assert [a["answer"]["text"] for a in card["answers"]] == ["wrong two", "wrong one", "wrong one"]


def test_a_card_lists_its_title_lesson_and_course_and_each_answer_its_text_mode_and_time(lesson):
    wrong(lesson, "q-1", misconception="rate-vs-mean", choice=2, mode="quiz")

    [card] = group(mistakes(lesson, course=COURSE)["by_misconception"], "rate-vs-mean")["cards"]

    assert (card["course"], card["lesson"], card["card"], card["title"]) == (COURSE, LESSON, "q-1", "Title of q-1")
    [a] = card["answers"]
    assert a["answer"] == {"choice": 2, "text": "wrong two"} and a["mode"] == "quiz" and a["at"].endswith("Z")


def test_a_wrong_number_shows_the_value_and_what_was_typed(lesson):
    answer(lesson, "n-1", choice=None, value=0.05, raw="5%", correct=False, misconception="one-tail-for-two")

    [card] = group(mistakes(lesson, course=COURSE)["by_misconception"], "one-tail-for-two")["cards"]

    assert card["answers"][0]["answer"] == {"value": 0.05, "raw": "5%"}


def test_wrong_answers_with_no_misconception_are_a_group_of_their_own_named_null(lesson):
    wrong(lesson, "q-1", misconception="rate-vs-mean")
    wrong(lesson, "q-2")
    wrong(lesson, "q-3")

    got = mistakes(lesson, course=COURSE)

    assert group(got["by_misconception"], None)["count"] == 2
    assert sum(g["count"] for g in got["by_misconception"]) == got["summary"]["wrong"] == 3


def test_the_biggest_group_comes_first(lesson):
    wrong(lesson, "q-1", misconception="small")
    for card in ("q-2", "q-3", "q-4"):
        wrong(lesson, card, misconception="big")
    wrong(lesson, "q-5", misconception="middle")
    wrong(lesson, "q-1", misconception="middle")

    got = mistakes(lesson, course=COURSE)

    assert [g["misconception"] for g in got["by_misconception"]] == ["big", "middle", "small"]


def test_the_card_with_the_most_wrong_answers_comes_first_in_its_group(lesson):
    wrong(lesson, "q-1", misconception="m")
    wrong(lesson, "q-2", misconception="m")
    wrong(lesson, "q-2", misconception="m")

    g = group(mistakes(lesson, course=COURSE)["by_misconception"], "m")

    assert [c["card"] for c in g["cards"]] == ["q-2", "q-1"]


def test_cards_missed_equally_often_come_with_the_most_recently_missed_first(lesson):
    wrong(lesson, "q-1", misconception="m", at=days_ago(5))
    wrong(lesson, "q-2", misconception="m", at=days_ago(1))
    wrong(lesson, "q-3", misconception="m", at=days_ago(3))

    g = group(mistakes(lesson, course=COURSE)["by_misconception"], "m")

    assert [c["card"] for c in g["cards"]] == ["q-2", "q-3", "q-1"]


def test_the_summary_counts_wrong_answers_and_the_cards_they_were_on_separately(lesson):
    for _ in range(3):
        wrong(lesson, "q-1", misconception="m")
    wrong(lesson, "q-2")

    assert mistakes(lesson, course=COURSE)["summary"] == {"wrong": 4, "cards": 2, "left_out_stale": 0}


def test_right_answers_are_not_mistakes(lesson):
    answer(lesson, "q-1", choice=0, correct=True)
    wrong(lesson, "q-2", misconception="m")

    got = mistakes(lesson, course=COURSE)

    assert got["summary"]["wrong"] == 1
    assert cards_of(group(got["by_misconception"], "m")) == ["q-2"]


# -- by tag ------------------------------------------------------------------------------------------

def test_wrong_answers_are_grouped_by_the_tags_of_their_cards_and_a_card_counts_under_each_of_its_tags(lesson):
    wrong(lesson, "q-1")
    wrong(lesson, "q-2")
    wrong(lesson, "q-3")
    wrong(lesson, "q-4")

    got = mistakes(lesson, course=COURSE)

    rates, means = group(got["by_tag"], RATES, "tag"), group(got["by_tag"], MEANS, "tag")
    assert (rates["count"], cards_of(rates)) == (3, ["q-1", "q-2", "q-3"])
    assert (means["count"], cards_of(means)) == (2, ["q-3", "q-4"])
    assert got["summary"]["wrong"] == 4


def test_a_tag_group_shows_each_answers_misconception(lesson):
    wrong(lesson, "q-1", misconception="rate-vs-mean")
    wrong(lesson, "q-1")

    [card] = group(mistakes(lesson, course=COURSE)["by_tag"], RATES, "tag")["cards"]

    assert sorted(a.get("misconception") or "" for a in card["answers"]) == ["", "rate-vs-mean"]


def test_the_quiz_flag_is_a_layout_marker_and_not_a_group(lesson):
    wrong(lesson, "q-quiz", mode="quiz")

    got = mistakes(lesson, course=COURSE)

    assert [g["tag"] for g in got["by_tag"]] == [MEANS]
    assert cards_of(got["by_tag"][0]) == ["q-quiz"]


def test_a_wrong_answer_on_a_card_with_no_tags_is_a_group_named_null(lesson):
    wrong(lesson, "q-5")

    got = mistakes(lesson, course=COURSE)

    assert group(got["by_tag"], None, "tag")["count"] == 1


def test_a_card_whose_only_tag_is_quiz_counts_as_having_none(lesson):
    edit_card(lesson, "q-quiz", tags=["quiz"])
    wrong(lesson, "q-quiz", mode="quiz")

    assert group(mistakes(lesson, course=COURSE)["by_tag"], None, "tag")["count"] == 1


# -- the history -------------------------------------------------------------------------------------

def test_an_answer_graded_under_an_old_answer_key_is_left_out_and_counted(lesson):
    wrong(lesson, "q-1", misconception="m", choice=1)
    wrong(lesson, "q-2", misconception="m", choice=1)
    edit_card(lesson, "q-1", correct=1)

    got = mistakes(lesson, course=COURSE)

    assert cards_of(group(got["by_misconception"], "m")) == ["q-2"]
    assert got["summary"] == {"wrong": 1, "cards": 1, "left_out_stale": 1}


def test_an_answer_given_before_a_reset_still_counts_and_says_so(lesson):
    wrong(lesson, "q-1", misconception="m")
    reset_lesson(lesson)
    wrong(lesson, "q-1", misconception="m")

    [card] = group(mistakes(lesson, course=COURSE)["by_misconception"], "m")["cards"]

    assert sorted(a["before_reset"] for a in card["answers"]) == [False, True]


def test_the_mistakes_of_a_deleted_card_stay_with_its_title_and_tags(lesson):
    wrong(lesson, "q-1", misconception="m")
    with lesson.connect() as con:
        doc = catalog.export_lesson(con, COURSE, LESSON)
    doc["chapters"][0]["cards"] = [c for c in doc["chapters"][0]["cards"] if c["id"] != "q-1"]
    put(lesson, doc)

    got = mistakes(lesson, course=COURSE)

    [card] = group(got["by_misconception"], "m")["cards"]
    assert card["card"] == "q-1" and card["title"] == "Title of q-1"
    assert cards_of(group(got["by_tag"], RATES, "tag")) == ["q-1"]


def test_rewording_an_option_changes_the_answer_key_so_answers_to_it_are_left_out(lesson):
    wrong(lesson, "q-1", misconception="m", choice=1)
    edit_card(lesson, "q-1", options=[{"text": "right"}, {"text": "reworded"}, {"text": "wrong two"}])

    got = mistakes(lesson, course=COURSE)

    assert got["by_misconception"] == [] and got["summary"]["left_out_stale"] == 1


# -- filters -----------------------------------------------------------------------------------------

def other_course(db):
    put(db, lesson_doc(("ch-x", [question("q-x", tags=[RATES])]), lesson_id="other-lesson", course_id=OTHER))


def test_only_the_asked_for_course_is_counted(lesson):
    other_course(lesson)
    wrong(lesson, "q-1", misconception="m")
    answer(lesson, "q-x", choice=1, correct=False, misconception="m", course=OTHER)

    assert group(mistakes(lesson, course=COURSE)["by_misconception"], "m")["count"] == 1
    both = group(mistakes(lesson)["by_misconception"], "m")
    assert both["count"] == 2 and {c["course"] for c in both["cards"]} == {COURSE, OTHER}


def test_a_lesson_filter_leaves_out_the_other_lessons(lesson):
    wrong(lesson, "q-1", misconception="m")
    wrong(lesson, "q-s", misconception="m")

    got = mistakes(lesson, course=COURSE, lesson="second-lesson")

    assert cards_of(group(got["by_misconception"], "m")) == ["q-s"]


def test_the_past_days_leave_out_older_mistakes(lesson):
    wrong(lesson, "q-1", misconception="m", at=days_ago(2))
    wrong(lesson, "q-2", misconception="m", at=days_ago(20))

    got = mistakes(lesson, course=COURSE, days=7)

    assert cards_of(group(got["by_misconception"], "m")) == ["q-1"]


def test_a_date_range_is_inclusive_of_both_whole_days(lesson):
    wrong(lesson, "q-1", misconception="m", at="2026-12-09T23:59:59.999999Z")
    wrong(lesson, "q-2", misconception="m", at="2026-12-10T00:00:00.000000Z")
    wrong(lesson, "q-3", misconception="m", at="2026-12-11T23:59:59.999999Z")
    wrong(lesson, "q-4", misconception="m", at="2026-12-12T00:00:00.000000Z")

    got = mistakes(lesson, course=COURSE, since="2026-12-10", until="2026-12-11")

    assert cards_of(group(got["by_misconception"], "m")) == ["q-2", "q-3"]
    assert got["range"] == {"since": "2026-12-10T00:00:00.000000Z", "until": "2026-12-11T23:59:59.999999Z"}


def test_with_no_mistakes_every_list_is_empty(lesson):
    got = mistakes(lesson, course=COURSE)

    assert got["by_misconception"] == got["by_tag"] == []
    assert got["summary"] == {"wrong": 0, "cards": 0, "left_out_stale": 0}


# -- limits ------------------------------------------------------------------------------------------

def test_a_limit_cuts_the_cards_listed_in_each_group_and_counts_the_rest_but_not_the_mistakes(lesson):
    for card in ("q-1", "q-2", "q-3", "q-4"):
        wrong(lesson, card, misconception="m")

    g = group(mistakes(lesson, course=COURSE, limit=3)["by_misconception"], "m")

    assert g["count"] == 4 and len(g["cards"]) == 3 and g["more_cards"] == 1


def test_a_group_that_fits_the_limit_has_no_more_cards(lesson):
    wrong(lesson, "q-1", misconception="m")

    assert group(mistakes(lesson, course=COURSE, limit=3)["by_misconception"], "m")["more_cards"] == 0


# -- refusals ----------------------------------------------------------------------------------------

def test_an_unknown_course_is_refused_and_the_fix_names_list_courses(lesson):
    text = refused(lesson, course="nope")

    assert "no such course" in text and "list_courses" in text


def test_a_lesson_needs_its_course(lesson):
    text = refused(lesson, lesson=LESSON)

    assert "`lesson`" in text and "`course`" in text


def test_a_date_that_is_not_a_date_is_refused_with_the_formats_that_work(lesson):
    text = refused(lesson, course=COURSE, since="last tuesday")

    assert "field `since`" in text and "YYYY-MM-DD" in text


def test_days_and_since_together_are_refused(lesson):
    assert "`days`" in refused(lesson, course=COURSE, days=7, since="2026-12-01")


def test_a_limit_below_one_is_refused(lesson):
    assert "`limit`" in refused(lesson, course=COURSE, limit=0)


def test_the_tool_reads_without_changing_anything(lesson):
    wrong(lesson, "q-1", misconception="m")
    before = _everything(lesson)

    mistakes(lesson, course=COURSE)

    assert _everything(lesson) == before


def _everything(db):
    with db.connect() as con:
        return {t: [tuple(r) for r in con.execute(f"SELECT * FROM {t}")] for t in ("attempts", "seen", "resets")}
