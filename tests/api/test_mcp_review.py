"""Task 4.3: `start_review` picks a short set of published cards, weighted toward recent mistakes."""

from __future__ import annotations

import pytest

import helpers
from authoringkit import COURSE, LESSON, lesson_doc, pub, put
from cardinal.server import catalog
from cardinal.server.db import Database
from learnerkit import answer, days_ago, view
from mcpkit import data_of, text_of, tool

OTHER = "other-course"


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


def card(card_id, *, said=True, **kw):
    extra = {"spoken_summary": f"Say it plainly: {card_id}."} if said else {}
    return pub(helpers.mc(card_id, title=f"Title of {card_id}", options=[{"text": "right"}, {"text": "wrong"}],
                          correct=0, **extra, **kw))


def ids(n):
    return [f"q-{i:02d}" for i in range(1, n + 1)]


@pytest.fixture
def lesson(db):
    """Twelve question cards, all with spoken summaries but q-03, plus a concept card."""
    put(db, lesson_doc(("ch-one", [card(i, said=i != "q-03") for i in ids(12)] + [pub(helpers.concept("c-1", title="Rates"))])))
    return db


def review(db, **args):
    result = tool(db, "start_review", **args)
    assert not result.is_error, text_of(result)
    return data_of(result)


def refused(db, **args):
    result = tool(db, "start_review", **args)
    assert result.is_error, "expected a refusal"
    return text_of(result)


def picked(got):
    return [c["card"] for c in got["cards"]]


def miss(db, card_id, *, ago=1.0, times=1, misconception=None, **kw):
    for _ in range(times):
        answer(db, card_id, choice=1, correct=False, misconception=misconception, at=days_ago(ago), **kw)


def edit(db, card_id, **fields):
    with db.connect() as con:
        doc = catalog.export_lesson(con, COURSE, LESSON)
    [found] = [c for ch in doc["chapters"] for c in ch["cards"] if c["id"] == card_id]
    found.update(fields)
    put(db, doc)


# -- the set -----------------------------------------------------------------------------------------

def test_a_course_with_recent_mistakes_gets_up_to_ten_cards_drawn_from_them(lesson):
    for n, card_id in enumerate(ids(12), start=1):
        miss(lesson, card_id, ago=n / 4)

    got = review(lesson, course=COURSE)

    assert len(got["cards"]) == 10
    assert set(picked(got)) <= set(ids(12))


def test_cards_the_learner_never_got_wrong_are_not_picked_without_an_exam(lesson):
    miss(lesson, "q-01")
    answer(lesson, "q-02", choice=0, correct=True)

    assert picked(review(lesson, course=COURSE)) == ["q-01"]


def test_the_count_can_be_asked_for(lesson):
    for card_id in ids(12):
        miss(lesson, card_id)

    assert len(review(lesson, course=COURSE, count=4)["cards"]) == 4
    assert len(review(lesson, course=COURSE, count=12)["cards"]) == 12


def test_a_card_comes_back_with_its_title_type_and_lesson(lesson):
    miss(lesson, "q-01")

    [c] = review(lesson, course=COURSE)["cards"]

    assert (c["card"], c["title"], c["type"], c["lesson"]) == ("q-01", "Title of q-01", "multiple-choice", LESSON)


def test_each_card_has_its_spoken_summary_or_a_marker_that_it_has_none(lesson):
    miss(lesson, "q-01")
    miss(lesson, "q-03")

    got = review(lesson, course=COURSE)

    by = {c["card"]: c for c in got["cards"]}
    assert by["q-01"]["spoken_summary"] == "Say it plainly: q-01." and by["q-01"]["spoken_summary_missing"] is False
    assert by["q-03"]["spoken_summary"] is None and by["q-03"]["spoken_summary_missing"] is True
    assert got["missing_spoken_summary"] == 1


def test_a_blank_spoken_summary_counts_as_none(lesson):
    edit(lesson, "q-01", spoken_summary="   ")
    miss(lesson, "q-01")

    [c] = review(lesson, course=COURSE)["cards"]

    assert c["spoken_summary"] is None and c["spoken_summary_missing"] is True


def test_learners_review_the_published_version_of_a_card_not_a_newer_draft(lesson):
    miss(lesson, "q-01")
    edit(lesson, "q-01", status="draft", spoken_summary="A draft nobody has published.", title="A draft title")

    [c] = review(lesson, course=COURSE)["cards"]

    assert c["spoken_summary"] == "Say it plainly: q-01." and c["title"] == "Title of q-01"


# -- weighting ---------------------------------------------------------------------------------------

def test_a_card_missed_more_often_comes_before_one_missed_once(lesson):
    miss(lesson, "q-01", ago=2)
    miss(lesson, "q-02", ago=2, times=3)
    miss(lesson, "q-03", ago=2, times=2)

    assert picked(review(lesson, course=COURSE)) == ["q-02", "q-03", "q-01"]


def test_a_recent_mistake_outweighs_an_old_one(lesson):
    miss(lesson, "q-01", ago=12)
    miss(lesson, "q-02", ago=1)

    assert picked(review(lesson, course=COURSE)) == ["q-02", "q-01"]


def test_with_fewer_places_than_missed_cards_the_one_missed_most_is_kept(lesson):
    for card_id in ids(5):
        miss(lesson, card_id, ago=1)
    miss(lesson, "q-09", ago=1, times=4)

    got = review(lesson, course=COURSE, count=2)

    assert len(got["cards"]) == 2 and picked(got)[0] == "q-09"


def test_cards_with_the_same_weight_come_in_a_steady_order(lesson):
    for card_id in ("q-04", "q-02", "q-03"):
        answer(lesson, card_id, choice=1, correct=False, at="2026-12-10T10:00:00.000000Z")

    first = picked(review(lesson, course=COURSE, days=3650))
    assert first == ["q-02", "q-03", "q-04"] == picked(review(lesson, course=COURSE, days=3650))


def test_mistakes_older_than_the_window_are_not_recent_and_the_window_can_be_widened(lesson):
    miss(lesson, "q-01", ago=3)
    miss(lesson, "q-02", ago=20)

    assert picked(review(lesson, course=COURSE)) == ["q-01"]
    assert picked(review(lesson, course=COURSE, days=30)) == ["q-01", "q-02"]
    assert picked(review(lesson, course=COURSE, days=2)) == []


def test_a_card_shows_why_it_was_picked(lesson):
    older, newer = days_ago(3), days_ago(1)
    answer(lesson, "q-01", choice=1, correct=False, misconception="sum-for-mean", at=newer)
    answer(lesson, "q-01", choice=1, correct=False, misconception="rate-vs-mean", at=older)
    answer(lesson, "q-01", choice=1, correct=False, misconception="rate-vs-mean", at=older)

    [c] = review(lesson, course=COURSE)["cards"]

    assert c["reason"] == {"mistakes": {"count": 3, "latest": newer, "misconceptions": ["rate-vs-mean", "sum-for-mean"]}}


# -- what is left out --------------------------------------------------------------------------------

def test_a_mistake_under_an_old_answer_key_does_not_count_and_is_reported(lesson):
    miss(lesson, "q-01")
    miss(lesson, "q-02")
    edit(lesson, "q-01", correct=1)

    got = review(lesson, course=COURSE)

    assert picked(got) == ["q-02"]
    assert got["left_out"] == {"stale_answers": 1, "unpublished_cards": 0}


def test_a_card_that_is_no_longer_published_cannot_be_reviewed_and_is_reported(lesson):
    miss(lesson, "q-01")
    miss(lesson, "q-02")
    with lesson.connect() as con:
        doc = catalog.export_lesson(con, COURSE, LESSON)
    doc["chapters"][0]["cards"] = [c for c in doc["chapters"][0]["cards"] if c["id"] != "q-01"]
    put(lesson, doc)

    got = review(lesson, course=COURSE)

    assert picked(got) == ["q-02"]
    assert got["left_out"] == {"stale_answers": 0, "unpublished_cards": 1}


def test_another_courses_mistakes_are_not_mixed_in(lesson):
    put(lesson, lesson_doc(("ch-x", [card("q-x")]), lesson_id="other-lesson", course_id=OTHER))
    miss(lesson, "q-01")
    answer(lesson, "q-x", choice=1, correct=False, course=OTHER)

    assert picked(review(lesson, course=COURSE)) == ["q-01"]
    assert picked(review(lesson, course=OTHER)) == ["q-x"]


def test_with_nothing_to_review_the_set_is_empty_and_says_why(lesson):
    got = review(lesson, course=COURSE)

    assert got["cards"] == [] and got["missing_spoken_summary"] == 0
    assert "no mistakes" in got["note"] and "`exam`" in got["note"]


# -- an exam's topics --------------------------------------------------------------------------------

@pytest.fixture
def exam(db):
    """Sixteen question cards: `q-01` to `q-08` are on the midterm and `q-09` to `q-16` on the final."""
    cards = [card(i, tags=["exam:midterm"] if n <= 8 else ["exam:final"]) for n, i in enumerate(ids(16), start=1)]
    put(db, lesson_doc(("ch-one", cards)))
    return db


def test_an_exam_adds_cards_on_its_topics_after_the_ones_the_learner_missed(exam):
    miss(exam, "q-09", times=2)

    got = review(exam, course=COURSE, exam="midterm", count=4)

    assert picked(got) == ["q-09", "q-01", "q-02", "q-03"]
    assert "exam" not in got["cards"][0]["reason"]
    assert got["cards"][1]["reason"] == {"exam": "midterm"}


def test_about_seven_places_in_ten_go_to_mistakes_and_the_rest_to_the_exam_when_there_are_plenty_of_both(exam):
    for card_id in ids(16)[8:]:
        miss(exam, card_id)

    got = review(exam, course=COURSE, exam="midterm", count=10)

    assert len(got["cards"]) == 10
    assert all("mistakes" in c["reason"] for c in got["cards"][:7])
    assert [c["reason"] for c in got["cards"][7:]] == [{"exam": "midterm"}] * 3
    assert picked(got)[7:] == ["q-01", "q-02", "q-03"]


def test_exam_cards_fill_the_places_the_mistakes_leave(exam):
    miss(exam, "q-09")

    got = review(exam, course=COURSE, exam="exam:midterm", count=10)

    assert picked(got) == ["q-09", *ids(8)]


def test_mistakes_fill_the_places_the_exam_leaves(db):
    put(db, lesson_doc(("ch-one", [card(i, tags=["exam:short"] if n <= 2 else []) for n, i in enumerate(ids(14), start=1)])))
    for n, card_id in enumerate(ids(14)[2:], start=1):
        miss(db, card_id, ago=n / 2)

    got = review(db, course=COURSE, exam="short", count=10)

    assert len(got["cards"]) == 10
    assert picked(got)[-2:] == ["q-01", "q-02"]
    assert picked(got)[:8] == ids(14)[2:10]


def test_a_card_that_is_both_missed_and_on_the_exam_is_picked_once_with_both_reasons(exam):
    for card_id in ids(8)[1:]:
        view(exam, card_id, at=days_ago(1))
    miss(exam, "q-01", ago=5)

    got = review(exam, course=COURSE, exam="midterm", count=3)

    assert picked(got) == ["q-01", "q-02", "q-03"]
    assert got["cards"][0]["reason"]["exam"] == "midterm" and got["cards"][0]["reason"]["mistakes"]["count"] == 1


def test_a_missed_card_that_only_the_exam_reaches_still_shows_its_mistakes(exam):
    for n, card_id in enumerate(("q-09", "q-10", "q-11"), start=1):
        miss(exam, card_id, ago=n)
    miss(exam, "q-08", ago=20)
    for card_id in ids(7):
        view(exam, card_id, at=days_ago(1))

    got = review(exam, course=COURSE, exam="midterm", count=4, days=30)

    assert picked(got) == ["q-09", "q-10", "q-11", "q-08"]
    assert got["cards"][3]["reason"]["exam"] == "midterm" and got["cards"][3]["reason"]["mistakes"]["count"] == 1


def test_exam_cards_the_learner_practised_longest_ago_come_first(exam):
    view(exam, "q-01", at=days_ago(1))
    answer(exam, "q-02", choice=0, correct=True, at=days_ago(9))
    view(exam, "q-03", at=days_ago(5))

    got = review(exam, course=COURSE, exam="midterm", count=8)

    assert picked(got) == ["q-04", "q-05", "q-06", "q-07", "q-08", "q-02", "q-03", "q-01"]


def test_a_card_nobody_has_published_is_not_reviewed_even_on_the_exam(exam):
    put(exam, lesson_doc(("ch-z", [helpers.mc("q-new", tags=["exam:midterm"])]), lesson_id="other-lesson"))

    got = review(exam, course=COURSE, exam="midterm", count=20)

    assert "q-new" not in picked(got) and len(got["cards"]) == 8


def test_an_exam_no_card_is_tagged_with_is_refused_and_the_fix_lists_the_exams_that_exist(exam):
    text = refused(exam, course=COURSE, exam="finl")

    assert "field `exam`" in text and "exam:finl" in text and "exam:final" in text and "exam:midterm" in text


def test_an_exam_name_that_is_not_a_tag_is_refused(exam):
    assert "field `exam`" in refused(exam, course=COURSE, exam="Mid Term!")


def test_a_course_with_no_exam_tags_says_so_when_one_is_asked_for(lesson):
    text = refused(lesson, course=COURSE, exam="midterm")

    assert "exam:midterm" in text and "exam:<name>" in text


# -- refusals ----------------------------------------------------------------------------------------

def test_an_unknown_course_is_refused_and_the_fix_names_list_courses(lesson):
    text = refused(lesson, course="nope")

    assert "no such course" in text and "list_courses" in text


@pytest.mark.parametrize("count", [0, -1, 51])
def test_a_count_outside_one_to_fifty_is_refused(lesson, count):
    assert "field `count`" in refused(lesson, course=COURSE, count=count)


@pytest.mark.parametrize("days", [0, -2])
def test_days_must_be_at_least_one(lesson, days):
    assert "field `days`" in refused(lesson, course=COURSE, days=days)


def test_starting_a_review_changes_nothing(lesson):
    miss(lesson, "q-01")
    before = _everything(lesson)

    review(lesson, course=COURSE)

    assert _everything(lesson) == before


def _everything(db):
    with db.connect() as con:
        return {t: [tuple(r) for r in con.execute(f"SELECT * FROM {t}")] for t in ("attempts", "seen", "resets")}
