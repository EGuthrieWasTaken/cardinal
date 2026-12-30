"""The gap report: `get_gaps` (add-course-ingest, task 2.4)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from cardinal.server.db import Database
from ingestkit import COURSE, file, ingest, lecture, new_course, ok, put_map, topic
from mcpkit import text_of, tool

FIRST = date(2026, 8, 25)


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


def day(n):
    """The date of lecture `n` of a course that meets every Tuesday and Thursday from August 25; lecture 18 is October 22."""
    return (FIRST + timedelta(days=7 * ((n - 1) // 2) + 2 * ((n - 1) % 2))).isoformat()


def slides(*numbers, **fields):
    return [file(f"slides/{n}.pdf", lecture=n, **fields) for n in numbers]


def notes(*numbers):
    """Handwritten notes, which carry the day they were taken and not a lecture number."""
    return [file(f"notes/{day(n)}.pdf", "notes", date=day(n)) for n in numbers]


def through(first, last):
    return range(first, last + 1)


def record_all(db, last, dated=True):
    put_map(db, *(lecture(n, **({"date": day(n)} if dated else {})) for n in through(1, last)))


def report(db, course=COURSE):
    return ok(tool(db, "get_gaps", course=course))


def missing(db):
    return report(db)["missing"]


# -- the fixture of the task and the spec ----------------------------------------------------------------

@pytest.mark.parametrize("mapped", [18, 24, 0], ids=["map to 18", "whole map", "no map"])
@pytest.mark.parametrize("dated", [True, False], ids=["dated", "undated"])
def test_slides_stop_after_lecture_16_and_notes_after_october_22(db, mapped, dated):
    new_course(db, lecture_count=24)
    ingest(db, *slides(*through(1, 16)), *notes(*through(1, 18)))
    if mapped:
        record_all(db, mapped, dated)

    said = missing(db)

    assert day(18) == "2026-10-22"
    assert "slides after Lec 16" in said and "notes after 10/22" in said
    rest = {18: ["map records for Lec 19–24"], 24: [], 0: ["map records for Lec 1–24"]}[mapped]
    assert [s for s in said if "after" not in s] == rest and len(said) == 2 + len(rest)


# -- lecture numbers with no record ----------------------------------------------------------------------

def test_lectures_without_a_map_record_are_reported_up_to_the_lecture_count(db):
    new_course(db, lecture_count=6, expected_kinds=[])
    put_map(db, lecture(1), lecture(3))

    got = report(db)

    assert got["missing"] == ["map records for Lec 2, 4–6"]
    assert got["gaps"] == [{"gap": "no-record", "lectures": [2, 4, 5, 6]}]


def test_without_a_lecture_count_the_highest_lecture_seen_is_the_last(db):
    new_course(db, expected_kinds=[])
    put_map(db, lecture(1))
    ingest(db, file("hw.pdf", "code", lecture=4))

    assert missing(db) == ["map records for Lec 2–4"]


def test_a_lecture_beyond_the_count_is_still_checked(db):
    new_course(db, lecture_count=2, expected_kinds=["slides"])
    record_all(db, 3)
    ingest(db, *slides(1, 2))

    assert missing(db) == ["slides after Lec 2"]


# -- expected kinds --------------------------------------------------------------------------------------

def test_a_kind_missing_for_a_lecture_in_between_is_named_by_lecture(db):
    new_course(db, expected_kinds=["slides"])
    record_all(db, 9)
    ingest(db, *slides(1, 2, 4, 8, 9))

    got = report(db)

    assert got["missing"] == ["slides for Lec 3, 5–7"]
    assert got["gaps"] == [{"gap": "missing-kind", "kind": "slides", "lectures": [3, 5, 6, 7]}]


def test_a_kind_can_be_missing_in_between_and_stop(db):
    new_course(db, expected_kinds=["slides"])
    record_all(db, 6)
    ingest(db, *slides(1, 3))

    got = report(db)

    assert got["missing"] == ["slides for Lec 2", "slides after Lec 3"]
    assert got["gaps"][1] == {"gap": "kind-stops", "kind": "slides", "after": {"lecture": 3}, "lectures": [4, 5, 6]}


def test_a_kind_that_never_came_is_missing_for_every_lecture(db):
    new_course(db)
    record_all(db, 3)
    ingest(db, *slides(1, 2, 3))

    assert missing(db) == ["notes for every lecture"]


def test_a_kind_the_course_does_not_expect_is_never_reported(db):
    new_course(db, lecture_count=24, expected_kinds=["slides", "transcript"])
    record_all(db, 24)
    ingest(db, *slides(*through(1, 16)), *notes(*through(1, 18)), file("audio/1.txt", "transcript", lecture=1))

    assert missing(db) == ["slides after Lec 16", "transcript after Lec 1"]


def test_a_complete_course_has_no_gaps(db):
    new_course(db, lecture_count=5)
    record_all(db, 5)
    ingest(db, *slides(*through(1, 5)), *notes(*through(1, 5)))

    assert (report(db)["missing"], report(db)["gaps"]) == ([], [])


# -- files known by their date only ----------------------------------------------------------------------

def test_dated_notes_are_matched_to_lectures_by_the_dates_on_the_map(db):
    new_course(db, expected_kinds=["notes"])
    record_all(db, 5)
    ingest(db, *notes(1, 2, 4, 5))

    assert missing(db) == ["notes for Lec 3"]


def test_dated_notes_are_matched_by_the_dates_of_other_files_too(db):
    new_course(db, expected_kinds=["notes"])
    record_all(db, 4, dated=False)
    ingest(db, *(f for n in through(1, 4) for f in slides(n, date=day(n))), *notes(1, 3))

    assert missing(db) == ["notes for Lec 2", "notes after 9/1"]


def test_a_dated_file_goes_to_an_undated_lecture_between_its_neighbours(db):
    new_course(db, expected_kinds=["notes"])
    put_map(db, lecture(1, date=day(1)), lecture(2), lecture(3, date=day(3)), lecture(4, date=day(4)))
    ingest(db, *notes(1, 2, 3, 4))

    assert missing(db) == []


def test_lectures_known_only_by_date_are_reported_by_date(db):
    new_course(db, expected_kinds=["notes", "transcript"])
    ingest(db, *notes(1, 2, 3, 4), *(file(f"audio/{n}.txt", "transcript", date=day(n)) for n in (1, 3)))

    got = report(db)

    assert got["missing"] == ["map records for 8/25, 8/27, 9/1, 9/3", "transcript for 8/27", "transcript after 9/1"]
    assert got["gaps"][1] == {"gap": "missing-kind", "kind": "transcript", "dates": [day(2)]}
    assert got["gaps"][2] == {"gap": "kind-stops", "kind": "transcript", "after": {"date": day(3)}, "dates": [day(4)]}


def test_a_lecture_matched_only_by_order_is_named_the_way_the_missing_kind_names_its_files(db):
    """Nothing says that lecture 2 was on August 27: the slides know it as a number and the transcripts as a day."""
    new_course(db, expected_kinds=["slides", "notes", "transcript"])
    record_all(db, 3, dated=False)
    ingest(db, *slides(1, 3), *notes(1, 2, 3), *(file(f"audio/{n}.txt", "transcript", date=day(n)) for n in (1, 3)))

    assert missing(db) == ["slides for Lec 2", "transcript for 8/27"]


def test_notes_from_after_the_last_numbered_lecture_show_that_slides_stopped(db):
    new_course(db)
    record_all(db, 3)
    ingest(db, *slides(1, 2, 3), *notes(1, 2, 3, 4))

    assert missing(db) == ["map records for 9/3", "slides after Lec 3"]


def test_the_date_on_homework_is_not_taken_for_a_lecture(db):
    new_course(db, expected_kinds=["slides"])
    record_all(db, 1)
    ingest(db, *slides(1), file("hw1.pdf", "homework", date="2026-09-30"), file("hw1-key.pdf", "solutions"))

    assert missing(db) == []


@pytest.mark.parametrize("kind", ["homework", "solutions", "output"])
def test_the_due_date_of_homework_is_not_taken_for_the_date_of_its_lecture(db, kind):
    new_course(db, expected_kinds=["notes"])
    record_all(db, 3, dated=False)
    ingest(db, *notes(1, 2, 3), file("hw1.pdf", kind, lecture=1, date="2026-09-30"))

    assert [s for s in missing(db) if "solutions or output" not in s] == []


def test_the_first_date_known_for_a_lecture_stays_its_date(db):
    new_course(db, expected_kinds=["notes"])
    record_all(db, 2, dated=False)
    ingest(db, *slides(1, date=day(1)), *slides(2, date=day(2)), file("audio/1.txt", "transcript", lecture=1, date="2026-09-30"), *notes(1, 2))

    assert missing(db) == []


# -- one file for several lectures -----------------------------------------------------------------------

def shared_deck(db, *records):
    """Slides for lectures 1 to 5, where one deck, registered for lecture 3, is all there is for 3 and 4."""
    new_course(db, expected_kinds=["slides"])
    ingest(db, *slides(1, 2, 3, 5))
    put_map(db, *(lecture(n, topic(f"topic-{n}", (f"slides/{n}.pdf", 1))) for n in (1, 2, 5)), *records)


def test_a_deck_counts_for_a_second_lecture_whose_record_cites_other_pages_of_it(db):
    shared_deck(db, lecture(3, topic("anova", ("slides/3.pdf", 1))), lecture(4, topic("anova", ("slides/3.pdf", 20))))

    assert missing(db) == []


def test_a_deck_counts_for_a_second_lecture_when_its_own_has_no_record_yet(db):
    shared_deck(db, lecture(4, topic("ancova", ("slides/3.pdf", 1))))

    assert missing(db) == ["map records for Lec 3"]


def test_a_lecture_that_only_looks_back_at_an_earlier_deck_still_lacks_its_own(db):
    recap = topic("anova", ("slides/3.pdf", 1))
    shared_deck(db, lecture(3, recap, topic("contrasts", ("slides/3.pdf", 2))), lecture(4, recap))

    assert missing(db) == ["slides for Lec 4"]


def test_a_shared_deck_moves_the_lecture_that_slides_stop_after(db):
    new_course(db, lecture_count=5, expected_kinds=["slides"])
    ingest(db, *slides(1, 2, 3))
    put_map(db, *(lecture(n, topic(f"topic-{n}", (f"slides/{min(n, 3)}.pdf", n))) for n in through(1, 5) if n != 5), lecture(5))

    assert missing(db) == ["slides after Lec 4"]


def test_a_file_with_neither_lecture_nor_date_is_listed_because_it_cannot_be_matched(db):
    new_course(db, expected_kinds=["slides"])
    record_all(db, 2)
    ingest(db, *slides(1), file("slides/extra.pdf"), file("data.csv", "data"))

    got = report(db)

    assert got["missing"] == ["slides after Lec 1"]
    assert [u["location"] for u in got["unplaced"]] == ["slides/extra.pdf"]


# -- homework --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("homework, answer", [
    ({"title": "Homework 3"}, {"title": "Homework 3"}),
    ({"title": "Homework 3"}, {"title": "HW3 Solutions"}),
    ({"title": "HW 03"}, {"title": "homework 3 output"}),
    ({"lecture": 5}, {"lecture": 5}),
    ({"title": "Homework 3", "lecture": 5}, {"lecture": 5}),
    ({}, {}),
], ids=["same title", "short title", "leading zero", "lecture", "title on one side", "file names"])
@pytest.mark.parametrize("kind", ["solutions", "output"])
def test_homework_with_solutions_or_output_is_complete(db, homework, answer, kind):
    new_course(db, expected_kinds=[])
    ingest(db, file("hw/hw3.pdf", "homework", **homework), file(f"done/hw3-{kind}.pdf", kind, **answer))

    assert [s for s in missing(db) if "map records" not in s] == []


def unanswered(db, homework, answer, *others, kind="solutions"):
    """What the report says about homework 3 of lecture 6 when `answer` is registered, both given as (location, fields)."""
    new_course(db, code="ST 1", expected_kinds=[])
    ingest(db, file(homework[0], "homework", **homework[1]), file(answer[0], kind, **answer[1]), *others)
    return [s for s in missing(db) if "map records" not in s]


@pytest.mark.parametrize("answer", [
    {"title": "Solutions 3"}, {"title": "Solutions to Homework 3"}, {"title": "Solution for HW #3"}, {"title": "Homework 3 Answer Key"},
    {"title": "ST 1 Homework 3 Solutions"}, {"title": "Assignment 3 (worked solutions)"}, {"title": "Homework 3 and 4 solutions"},
    {"title": "HW3 Solutions, Fall 2026"}, {"title": "Output 3"},
], ids=lambda a: a["title"])
@pytest.mark.parametrize("lectures", [(6, 6), (6, 7), (None, None)], ids=["same lecture", "later lecture", "no lecture"])
def test_solutions_are_matched_by_the_number_in_their_title(db, answer, lectures):
    homework, solutions = ({"lecture": n} if n else {} for n in lectures)

    assert unanswered(db, ("a.pdf", {"title": "Homework 3", **homework}), ("b.pdf", {**answer, **solutions})) == []


@pytest.mark.parametrize("name", [
    "hw3_sol.pdf", "ST1_HW3_solutions.pdf", "sol3.pdf", "hw03-soln.pdf", "Homework 3 key.pdf", "3-solutions.pdf", "hw3ans.pdf",
    "2026-09-20 hw3 solutions.pdf", "ST 1 My Course Homework 3 Lec07 Solutions.pdf", "problem_set_3_answers.pdf"])
@pytest.mark.parametrize("homework", [("a.pdf", {"title": "Homework 3"}), ("hw3.pdf", {})], ids=["titled", "by file name"])
def test_solutions_are_matched_by_the_number_in_their_file_name(db, homework, name):
    assert unanswered(db, homework, (f"done/{name}", {})) == []


@pytest.mark.parametrize("answer", [
    ("hw2_solutions.pdf", {}), ("b.pdf", {"title": "Solutions 2"}), ("hw2_solutions.pdf", {"title": "Solutions"}),
    ("hw2_solutions.pdf", {"title": "Week 6 solutions"}), ("sol2.pdf", {}), ("2-solutions.pdf", {}), ("b.pdf", {"title": "Lab 3 Solutions"}), ("b.pdf", {"title": "Homework 13"}),
], ids=lambda a: a[1].get("title", a[0]))
@pytest.mark.parametrize("homework", [("a.pdf", {"title": "Homework 3"}), ("hw3.pdf", {})], ids=["titled", "by file name"])
def test_solutions_of_other_homework_of_the_same_lecture_do_not_hide_a_missing_one(db, homework, answer):
    said = unanswered(db, (homework[0], {**homework[1], "lecture": 6}), (answer[0], {**answer[1], "lecture": 6}))

    assert said == [f"solutions or output for {homework[1].get('title', homework[0])}"]


@pytest.mark.parametrize("homework, answer", [
    (("scan0012.pdf", {}), ("scan0013.pdf", {})),
    (("a.pdf", {"title": "Homework 3"}), ("b.pdf", {"title": "Solutions"})),
    (("a.pdf", {"title": "Homework 3"}), ("b.pdf", {"title": "Week 6 solutions"})),
    (("a.pdf", {"title": "Homework 3"}), ("ST 1 My Course Lec06 Solutions.pdf", {})),
    (("a.pdf", {"title": "Knots essay"}), ("b.pdf", {"title": "Knots essay, model answer"})),
    (("a.pdf", {"title": "Week 3 homework"}), ("b.pdf", {"title": "Lecture 6 solutions"})),
    (("a.pdf", {"title": "Homework 3"}), ("b.pdf", {"title": "Solutions 10/22"})),
    (("a.pdf", {"title": "Fitting x²"}), ("x²_½.pdf", {})),
], ids=["scans", "bare title", "week", "canonical name", "words", "week and lecture", "date", "superscript"])
def test_the_lecture_settles_it_when_the_names_do_not_name_different_homework(db, homework, answer):
    same = [(name, {**fields, "lecture": 6}) for name, fields in (homework, answer)]

    assert unanswered(db, *same) == []


def test_the_lecture_settles_it_for_the_second_output_file_of_one_homework(db):
    assert unanswered(db, ("a.pdf", {"title": "Homework 3", "lecture": 6}), ("output-2.txt", {"lecture": 6}), kind="output") == []


@pytest.mark.parametrize("one, other", [
    ("Homework 2.4", "Homework 2.5 Solutions"), ("Homework 3a", "Homework 3b Solutions"), ("Knots essay", "Sails essay solutions"),
    ("Week 3 homework", "Week 4 homework solutions"), ("Homework 1", "Homework 2, problems 1-5, solutions"),
    ("Homework 2, problems 1-5", "Homework 1 solutions"),
])
def test_names_that_differ_only_in_part_are_different_homework(db, one, other):
    assert unanswered(db, ("a.pdf", {"title": one, "lecture": 6}), ("b.pdf", {"title": other, "lecture": 6})) == [f"solutions or output for {one}"]


@pytest.mark.parametrize("one, other", [
    ("Homework", "Homework solutions"), ("Knots essay", "Solutions to the knots essay"), ("Week 3 homework", "Week 3 solutions"),
    ("Lab 3", "Lab 3 solutions"), ("Übung 3", "Übung 3 solutions"), ("Übung 3", "U\u0308bung 3 Solutions"),
    ("Homework 3", "Homework 3a solutions"), ("Exercises 3", "Homework 3 solutions"),
])
def test_names_that_agree_match_without_a_lecture(db, one, other):
    assert unanswered(db, ("a.pdf", {"title": one}), ("b.pdf", {"title": other})) == []


def test_two_files_with_the_same_bare_title_are_told_apart_by_their_file_names(db):
    assert unanswered(db, ("hw2.pdf", {"title": "Homework"}), ("hw3_solutions.pdf", {"title": "Homework"})) == ["solutions or output for Homework"]


def test_homework_without_solutions_or_output_is_named(db):
    new_course(db, expected_kinds=[])
    ingest(db, file("hw/1.pdf", "homework", title="Homework 1", lecture=2), file("hw/1s.pdf", "solutions", title="Homework 1"),
           file("hw/2.pdf", "homework", title="Homework 2", lecture=2), file("hw/hw3.pdf", "homework"))
    record_all(db, 2)

    got = report(db)

    assert got["missing"] == ["solutions or output for Homework 2, hw3.pdf"]
    assert got["gaps"][0]["gap"] == "homework-unanswered"
    assert [h["location"] for h in got["gaps"][0]["homework"]] == ["hw/2.pdf", "hw/hw3.pdf"]


def test_different_homework_of_the_same_lecture_does_not_match(db):
    new_course(db, expected_kinds=[])
    record_all(db, 5)
    ingest(db, file("a.pdf", "homework", title="Homework 3", lecture=5), file("b.pdf", "solutions", title="Homework 4", lecture=5))

    assert missing(db) == ["solutions or output for Homework 3"]


# -- when there is nothing to go on ----------------------------------------------------------------------

def test_a_course_with_nothing_registered_says_so_instead_of_looking_complete(db):
    new_course(db)

    got = report(db)

    assert got["missing"] == [] and "ingest_files" in got["note"] and "lecture_count" in got["note"]


def test_a_course_with_something_to_check_has_no_note(db):
    new_course(db, lecture_count=1)

    assert "note" not in report(db) and missing(db) == ["map records for Lec 1", "slides for every lecture", "notes for every lecture"]


def test_gaps_of_an_unknown_course_are_refused(db):
    result = tool(db, "get_gaps", course="nope")

    assert result.is_error and "no such course" in text_of(result)


@pytest.mark.parametrize("name, arguments, field", [
    ("ingest_files", {"files": [file("a.pdf", lecture=20261022)]}, "files[0].lecture"),
    ("put_course_map", {"lectures": [lecture(20261022)]}, "lectures[0].number"),
    ("put_course", {"lecture_count": 20261022}, "lecture_count"),
])
def test_a_number_no_lecture_can_have_is_refused_so_it_cannot_swell_the_report(db, name, arguments, field):
    new_course(db)

    result = tool(db, name, course=COURSE, **arguments)

    assert result.is_error and field in text_of(result) and "500" in text_of(result)
