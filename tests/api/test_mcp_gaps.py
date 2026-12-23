"""The gap report: `get_gaps` (add-course-ingest, task 2.4)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from cardinal.server.db import Database
from ingestkit import COURSE, file, ingest, lecture, new_course, ok, put_map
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
