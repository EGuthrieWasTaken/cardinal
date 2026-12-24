"""The source register: `put_course` and `ingest_files` (add-course-ingest, tasks 1.1 to 1.4)."""

from __future__ import annotations

import pytest

import helpers
from authoringkit import lesson_doc, put, rows
from cardinal.server.db import Database
from ingestkit import COURSE, file, ingest, lecture, map_of, new_course, ok, put_map, register_of, sha, topic
from mcpkit import data_of, text_of, tool


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


@pytest.fixture
def course(db):
    new_course(db)
    return db


def settings(db, course=COURSE):
    got = ok(tool(db, "get_course", course=course))
    return {k: got[k] for k in ("naming_scheme", "expected_kinds", "lecture_count", "acronyms")}


# -- 1.1 put_course --------------------------------------------------------------------------------------

def test_a_course_can_be_set_up_before_it_has_any_lesson(db):
    made = new_course(db)

    assert made["created"] is True and made["id"] == COURSE
    got = ok(tool(db, "get_course", course=COURSE))
    assert (got["title"], got["code"], got["lessons"]) == ("Applied Regression", "STAT 512", [])


def test_a_new_course_has_the_default_settings(course):
    assert settings(course) == {
        "naming_scheme": "{COURSE} {Title} Lec{NN} {Kind}.{ext}",
        "expected_kinds": ["slides", "notes"],
        "lecture_count": None,
        "acronyms": [],
    }


def test_put_course_changes_only_the_settings_it_is_given(course):
    ok(tool(course, "put_course", course=COURSE, lecture_count=24, expected_kinds=["slides", "transcript"]))
    second = ok(tool(course, "put_course", course=COURSE, naming_scheme="{COURSE}_{Kind}_{NN}.{ext}", acronyms=["ANOVA"]))

    assert second["created"] is False
    assert settings(course) == {
        "naming_scheme": "{COURSE}_{Kind}_{NN}.{ext}",
        "expected_kinds": ["slides", "transcript"],
        "lecture_count": 24,
        "acronyms": ["ANOVA"],
    }


def test_a_lecture_count_of_zero_means_the_count_is_not_known(course):
    ok(tool(course, "put_course", course=COURSE, lecture_count=24))
    ok(tool(course, "put_course", course=COURSE, lecture_count=0))

    assert settings(course)["lecture_count"] is None


def test_the_first_lesson_of_a_course_set_up_earlier_takes_its_code_title_and_acronyms(db):
    new_course(db, acronyms=["ANOVA"])
    ok(tool(db, "put_lesson", course=COURSE, lesson="a-lesson", title="A lesson", chapters=[{"id": "ch-one", "title": "One"}]))
    got = ok(tool(db, "create_cards", course=COURSE, lesson="a-lesson", chapter="ch-one", cards=[
        {"id": "c-1", "type": "concept", "title": "T", "body": "We use ANOVA here.", "added": True}]))

    assert got["findings"] == []
    after = ok(tool(db, "get_course", course=COURSE))
    assert (after["title"], after["code"], after["acronyms"]) == ("Applied Regression", "STAT 512", ["ANOVA"])


def test_the_acronym_list_reaches_the_lessons_a_course_already_has(db):
    card = helpers.concept("c-1", body="We use ANOVA here.", added=True)
    del card["sources"]
    put(db, lesson_doc(("ch-one", [card])))
    put(db, lesson_doc(("ch-two", [{**card, "id": "c-2"}]), lesson_id="second-lesson"))
    assert ok(tool(db, "validate", course=COURSE, lesson="second-lesson"))["warnings"] == 1

    ok(tool(db, "put_course", course=COURSE, acronyms=["ANOVA"]))

    for lesson in ("a-lesson", "second-lesson"):
        assert ok(tool(db, "validate", course=COURSE, lesson=lesson))["findings"] == []


def test_the_acronym_list_shows_what_every_lesson_uses_so_adding_one_loses_none(db):
    for lesson, acronym in (("first-lesson", "PDF"), ("second-lesson", "ANOVA")):
        put(db, lesson_doc((f"ch-{lesson}", [helpers.concept(f"c-{lesson}")]), lesson_id=lesson, acronyms=(acronym,)))
    shown = settings(db)["acronyms"]

    done = ok(tool(db, "put_course", course=COURSE, acronyms=[*shown, "MSE"]))

    assert shown == ["PDF", "ANOVA"] and done["acronyms"] == ["PDF", "ANOVA", "MSE"]
    assert all('"ANOVA"' in r["course_json"] and '"PDF"' in r["course_json"] for r in rows(db, "SELECT course_json FROM lessons"))


def test_the_acronyms_of_a_course_hold_for_a_first_lesson_that_is_imported(db):
    new_course(db, acronyms=["ANOVA"])
    put(db, lesson_doc(("ch-one", [helpers.concept("c-1", body="We use ANOVA here.")])))

    assert settings(db)["acronyms"] == ["ANOVA"]
    assert ok(tool(db, "validate", course=COURSE, lesson="a-lesson"))["findings"] == []


def test_put_course_can_correct_a_courses_title_and_code_and_its_lessons_follow(db):
    put(db, lesson_doc(("ch-one", [helpers.concept("c-1")])))
    ok(tool(db, "put_course", course=COURSE, title="A better title", code="X 2"))

    [row] = rows(db, "SELECT course_json FROM lessons")
    assert '"A better title"' in row["course_json"] and '"X 2"' in row["course_json"]
    assert ok(tool(db, "get_course", course=COURSE))["title"] == "A better title"


def test_changing_a_courses_settings_makes_no_card_revision(db):
    put(db, lesson_doc(("ch-one", [helpers.concept("c-1")])))
    ok(tool(db, "put_course", course=COURSE, title="New", acronyms=["ANOVA"]))

    assert len(rows(db, "SELECT * FROM card_revisions")) == 1


@pytest.mark.parametrize("bad, field, says", [
    ({"expected_kinds": ["slides", "podcast"]}, "expected_kinds", "podcast"),
    ({"lecture_count": -1}, "lecture_count", "-1"),
    ({"acronyms": ["not an acronym"]}, "acronyms", "not an acronym"),
    ({"title": "  "}, "title", "empty"),
    ({"naming_scheme": ""}, "naming_scheme", "empty"),
    ({"naming_scheme": "{COURSE} {Week}.{ext}"}, "naming_scheme", "{Week}"),
    ({"naming_scheme": "{COURSE {Kind}.{ext}"}, "naming_scheme", "brace"),
    ({"naming_scheme": "{COURSE}/{Kind}.{ext}"}, "naming_scheme", "folder"),
])
def test_a_bad_setting_is_refused_by_name_with_a_fix_and_changes_nothing(course, bad, field, says):
    before = settings(course)
    result = tool(course, "put_course", course=COURSE, **{"lecture_count": 12, **bad})

    assert result.is_error
    [error] = data_of(result)["errors"]
    assert error["field"] == field and says in error["problem"] and error["fix"]
    assert settings(course) == before


def test_a_new_course_needs_a_title_and_a_usable_id(db):
    no_title = tool(db, "put_course", course="new-course", code="Z 9")
    bad_id = tool(db, "put_course", course="New Course", title="New")

    assert no_title.is_error and "title" in text_of(no_title)
    assert bad_id.is_error and "New Course" in text_of(bad_id)
    assert ok(tool(db, "list_courses")) == {"courses": []}


# -- 1.1 ingest_files ------------------------------------------------------------------------------------

def test_a_registered_file_is_in_the_courses_register_with_its_kind_lecture_and_date(course):
    [got] = ingest(course, file("inbox/lecture17.pdf", "slides", lecture=17, date="2026-10-29"))

    assert got["status"] == "registered"
    [entry] = register_of(course)
    assert (entry["location"], entry["kind"], entry["lecture"], entry["date"]) == ("inbox/lecture17.pdf", "slides", 17, "2026-10-29")
    assert entry["sha256"] == sha("inbox/lecture17.pdf") and entry == got["source"]


def test_the_lecture_and_the_date_may_be_unknown(course):
    ingest(course, file("inbox/syllabus.pdf", "syllabus"))

    [entry] = register_of(course)
    assert entry["lecture"] is None and entry["date"] is None


@pytest.mark.parametrize("kind", [
    "syllabus", "slides", "notes", "transcript", "homework", "solutions", "review-sheet", "code", "output", "data"])
def test_every_kind_of_material_can_be_registered(course, kind):
    ingest(course, file(f"inbox/{kind}.pdf", kind))

    assert [e["kind"] for e in register_of(course)] == [kind]


@pytest.mark.parametrize("location", [
    "/no/such/folder/lecture17.pdf", "https://files.invalid/lecture17.pdf", "vault://course/17", "a file with spaces.pdf"])
def test_a_location_only_the_agent_can_read_is_registered_without_being_opened(course, location, monkeypatch):
    import socket
    from pathlib import Path

    def touched(*args, **kwargs):
        raise AssertionError("cardinal tried to reach a source file")

    monkeypatch.setattr(socket, "getaddrinfo", touched)
    monkeypatch.setattr(Path, "read_bytes", touched)
    monkeypatch.setattr(Path, "exists", touched)
    monkeypatch.setattr("builtins.open", touched)

    result = tool(course, "ingest_files", course=COURSE, files=[file(location)])

    assert not result.is_error, text_of(result)


def test_many_files_are_registered_in_one_call_in_order(course):
    got = ingest(course, *[file(f"inbox/l{n}.pdf", lecture=n) for n in (1, 2, 3)])

    assert [g["location"] for g in got] == ["inbox/l1.pdf", "inbox/l2.pdf", "inbox/l3.pdf"]
    assert [e["lecture"] for e in register_of(course)] == [1, 2, 3]


def test_the_registers_of_two_courses_are_separate(course):
    new_course(course, "b-course", title="B", code="B 1")
    ingest(course, file("shared/syllabus.pdf", "syllabus"))
    [other] = ingest(course, file("shared/syllabus.pdf", "syllabus"), course="b-course")

    assert other["status"] == "registered"
    assert len(register_of(course)) == 1 and len(register_of(course, "b-course")) == 1


@pytest.mark.parametrize("bad, field, says", [
    ({"kind": "podcast"}, "files[1].kind", "podcast"),
    ({"sha256": "abc"}, "files[1].sha256", "SHA-256"),
    ({"location": "  "}, "files[1].location", "empty"),
    ({"lecture": 0}, "files[1].lecture", "0"),
    ({"date": "10/22"}, "files[1].date", "10/22"),
    ({"date": "2026-02-30"}, "files[1].date", "2026-02-30"),
    ({"title": " "}, "files[1].title", "empty"),
    ({"priority": -1}, "files[1].priority", "-1"),
    ({"priority": 101}, "files[1].priority", "101"),
])
def test_one_bad_file_refuses_the_call_names_the_field_and_registers_nothing(course, bad, field, says):
    result = tool(course, "ingest_files", course=COURSE, files=[file("inbox/good.pdf"), {**file("inbox/bad.pdf"), **bad}])

    assert result.is_error
    [error] = data_of(result)["errors"]
    assert error["field"] == field and says in error["problem"] and error["fix"]
    assert register_of(course) == []


def test_every_bad_file_is_reported_in_one_answer(course):
    result = tool(course, "ingest_files", course=COURSE, files=[
        file("inbox/a.pdf", "podcast"), file("inbox/b.pdf", lecture=-2)])

    assert [e["field"] for e in data_of(result)["errors"]] == ["files[0].kind", "files[1].lecture"]


def test_a_call_with_no_files_and_an_unknown_course_are_refused(course):
    empty = tool(course, "ingest_files", course=COURSE, files=[])
    unknown = tool(course, "ingest_files", course="nope", files=[file("a.pdf")])

    assert empty.is_error and "files" in text_of(empty)
    assert unknown.is_error and "nope" in text_of(unknown) and "put_course" in text_of(unknown)


# -- 1.2 duplicates, moves and changed files -------------------------------------------------------------

def facts(entry):
    """What an agent told the register about a file, without what cardinal works out from it."""
    return {k: entry[k] for k in ("id", "location", "sha256", "kind", "lecture", "date")}


def test_the_same_file_from_a_new_zip_is_a_duplicate_of_the_existing_entry_and_changes_nothing(course):
    ingest(course, file("stats/lecture17.pdf", content="deck", lecture=17, date="2026-10-29"))
    before = register_of(course)

    [got] = ingest(course, file("new-zip/Week 10 slides.pdf", "notes", content="deck", lecture=3))

    assert got["status"] == "duplicate" and got["location"] == "new-zip/Week 10 slides.pdf"
    assert got["source"] == before[0]
    assert register_of(course) == before


def test_a_duplicate_says_how_to_record_that_the_file_moved(course):
    ingest(course, file("a.pdf", content="deck"))
    [got] = ingest(course, file("b.pdf", content="deck"))

    assert "`moved`" in got["note"]


def test_the_hash_is_compared_whatever_its_letter_case(course):
    ingest(course, file("a.pdf", content="deck"))
    [got] = ingest(course, {**file("b.pdf", content="deck"), "sha256": sha("deck").upper()})

    assert got["status"] == "duplicate"


def test_the_same_file_twice_in_one_call_is_registered_once(course):
    got = ingest(course, file("a.pdf", content="deck"), file("copy of a.pdf", content="deck"))

    assert [g["status"] for g in got] == ["registered", "duplicate"]
    assert [e["location"] for e in register_of(course)] == ["a.pdf"]


def test_a_known_file_that_moved_keeps_its_entry_and_gets_the_new_location(course):
    [first] = ingest(course, file("inbox/lecture17.pdf", content="deck", lecture=17))

    [got] = ingest(course, file("stats/Lec17 Slides.pdf", content="deck", moved=True))

    assert got["status"] == "moved"
    [entry] = register_of(course)
    assert entry == got["source"]
    assert facts(entry) == {**facts(first["source"]), "location": "stats/Lec17 Slides.pdf"}


def test_a_file_cannot_move_onto_another_registered_file(course):
    ingest(course, file("a.pdf", content="deck a"), file("b.pdf", content="deck b"))
    before = register_of(course)

    result = tool(course, "ingest_files", course=COURSE, files=[file("b.pdf", content="deck a", moved=True)])

    assert result.is_error
    [error] = data_of(result)["errors"]
    assert error["field"] == "files[0].location" and "b.pdf" in error["problem"] and error["fix"]
    assert register_of(course) == before


def test_a_refused_move_says_how_to_record_that_the_file_was_saved_over_the_other(course):
    ingest(course, file("Lec05.pdf", content="old deck"), file("inbox/new.pdf", content="new deck"))

    result = tool(course, "ingest_files", course=COURSE, files=[file("Lec05.pdf", content="new deck", moved=True)])

    [error] = data_of(result)["errors"]
    assert "`replaces`" in error["fix"]


def test_a_file_saved_over_a_registered_one_takes_over_its_entry(course):
    old, new = ingest(course, file("Lec05.pdf", content="old deck", lecture=5, exam_marked=True),
                      file("inbox/new.pdf", content="new deck", title="Two-way ANOVA"))

    [got] = ingest(course, file("Lec05.pdf", content="new deck", replaces=True))

    assert got["status"] == "replaced" and "pages" in got["note"]
    [entry] = register_of(course)
    assert facts(entry) == {**facts(old["source"]), "sha256": sha("new deck")}
    assert (entry["title"], entry["exam_marked"]) == ("Two-way ANOVA", True)


def test_what_cited_the_file_that_took_over_an_entry_still_points_at_it(course):
    ingest(course, file("Lec05.pdf", content="old deck", lecture=5), file("inbox/new.pdf", content="new deck", lecture=5))
    page = {"location": "inbox/new.pdf", "page": 2}
    put_map(course, lecture(5, topic("anova", ("Lec05.pdf", 1), ("inbox/new.pdf", 2), remarks=[{**page, "text": "on the exam"}])))
    ok(tool(course, "put_notation", course=COURSE, concept="error", preferred="e_i", source=page))
    put(course, lesson_doc(("ch-one", [helpers.concept("c-1", sources=[page])])), registered=False)

    [got] = ingest(course, file("Lec05.pdf", content="new deck", replaces=True))

    kept = got["source"]["id"]
    [record] = map_of(course)["lectures"]
    assert {c["source"] for c in [*record["topics"][0]["sources"], *record["topics"][0]["remarks"]]} == {kept}
    entry = next(e for e in ok(tool(course, "get_course", course=COURSE))["notation"] if e["concept"] == "error")
    assert entry["source"] == {"source": kept, "location": "Lec05.pdf", "page": 2}
    assert ok(tool(course, "validate", course=COURSE, lesson="a-lesson"))["errors"] == 0


def test_what_is_sent_with_a_file_that_takes_over_an_entry_wins_over_what_either_file_was_known_by(course):
    ingest(course, file("Lec05.pdf", "slides", content="old deck", lecture=5, date="2026-09-08"),
           file("inbox/new.pdf", "notes", content="new deck", lecture=4))

    [got] = ingest(course, file("Lec05.pdf", "slides", content="new deck", lecture=5, replaces=True))

    assert (got["source"]["kind"], got["source"]["lecture"], got["source"]["date"]) == ("slides", 5, "2026-09-08")


def test_a_file_can_be_registered_and_take_over_an_entry_in_one_call(course):
    [old] = ingest(course, file("Lec05.pdf", content="old deck"))

    got = ingest(course, file("inbox/new.pdf", content="new deck"), file("Lec05.pdf", content="new deck", replaces=True))

    assert [g["status"] for g in got] == ["registered", "replaced"]
    assert [g["source"]["id"] for g in got] == [old["source"]["id"]] * 2 and len(register_of(course)) == 1


def test_a_file_said_to_replace_another_where_none_is_registered_has_just_moved(course):
    ingest(course, file("a.pdf", content="deck"))

    [got] = ingest(course, file("b.pdf", content="deck", moved=True, replaces=True))

    assert got["status"] == "moved" and [e["location"] for e in register_of(course)] == ["b.pdf"]


def cards_citing(db, location, *ids):
    put(db, lesson_doc(("ch-one", [helpers.concept(i, sources=[{"location": location, "page": 2}]) for i in ids])), registered=False)


@pytest.mark.parametrize("arrives", ["registered", "moved"])
def test_a_file_that_takes_another_ones_old_location_names_the_cards_that_now_cite_it(course, arrives):
    [first] = ingest(course, file("L5.pdf", content="deck 5"))
    cards_citing(course, "L5.pdf", "c-1", "c-2")
    ingest(course, file("L6.pdf", content="deck 5", moved=True))
    if arrives == "moved":
        ingest(course, file("inbox/x.pdf", content="another deck"))

    [got] = ingest(course, file("L5.pdf", content="another deck", moved=arrives == "moved"))

    assert got["status"] == arrives
    assert "`c-1`, `c-2`" in got["note"] and f"source {first['source']['id']}" in got["note"] and "`L6.pdf`" in got["note"]


def test_a_card_whose_published_version_cites_a_reused_location_is_named_too(course):
    ingest(course, file("L5.pdf", content="deck 5"), file("b.pdf"))
    cards_citing(course, "L5.pdf", "c-1")
    ok(tool(course, "publish", course=COURSE, cards=["c-1"]))
    ok(tool(course, "update_card", course=COURSE, card="c-1", set={"sources": [{"location": "nowhere.pdf", "page": 1}]}))
    ingest(course, file("L6.pdf", content="deck 5", moved=True))

    [got] = ingest(course, file("L5.pdf", content="another deck"))

    assert "`c-1`" in got["note"]


def test_reusing_a_location_that_no_card_cites_needs_no_note(course):
    ingest(course, file("L5.pdf", content="deck 5"))
    cards_citing(course, "elsewhere.pdf", "c-1")
    ingest(course, file("L6.pdf", content="deck 5", moved=True))

    [got] = ingest(course, file("L5.pdf", "notes", content="another deck"))

    assert "note" not in got


def test_a_file_that_goes_back_to_its_own_old_location_needs_no_note(course):
    ingest(course, file("L5.pdf", content="deck 5"))
    cards_citing(course, "L5.pdf", "c-1")
    ingest(course, file("L6.pdf", content="deck 5", moved=True))

    [got] = ingest(course, file("L5.pdf", content="deck 5", moved=True))

    assert got["status"] == "moved" and "note" not in got


def test_a_moved_file_nobody_registered_is_simply_registered(course):
    [got] = ingest(course, file("a.pdf", moved=True))

    assert got["status"] == "registered"


def test_sending_a_registered_file_again_from_its_own_location_updates_what_is_known_about_it(course):
    [first] = ingest(course, file("a.pdf", "notes"))

    [got] = ingest(course, file("a.pdf", "slides", lecture=4, date="2026-09-03"))

    assert got["status"] == "updated"
    assert [facts(e) for e in register_of(course)] == [{**facts(first["source"]), "kind": "slides", "lecture": 4, "date": "2026-09-03"}]


def test_what_an_update_leaves_out_is_kept(course):
    ingest(course, file("a.pdf", lecture=4, date="2026-09-03"))
    [got] = ingest(course, file("a.pdf"))

    assert got["status"] == "duplicate"
    assert [(e["lecture"], e["date"]) for e in register_of(course)] == [(4, "2026-09-03")]


def test_a_new_version_of_a_file_at_the_same_location_keeps_the_entry_and_says_to_check_citations(course):
    [first] = ingest(course, file("a.pdf", content="version 1", lecture=4))

    [got] = ingest(course, file("a.pdf", content="version 2"))

    assert got["status"] == "replaced" and "pages" in got["note"]
    assert [facts(e) for e in register_of(course)] == [{**facts(first["source"]), "sha256": sha("version 2")}]


# -- 1.3 the naming scheme -------------------------------------------------------------------------------

def name_of(db, entry, course=COURSE):
    [got] = ingest(db, entry, course=course)
    return got["source"]["canonical_name"]


@pytest.mark.parametrize("kind, shown", [
    ("syllabus", "Syllabus"), ("slides", "Slides"), ("notes", "Notes"), ("transcript", "Transcript"), ("homework", "Homework"),
    ("solutions", "Solutions"), ("review-sheet", "Review Sheet"), ("code", "Code"), ("output", "Output"), ("data", "Data")])
def test_each_kind_has_a_canonical_name_under_the_default_scheme(course, kind, shown):
    assert name_of(course, file("inbox/lecture17.pdf", kind, lecture=17)) == f"STAT 512 Applied Regression Lec17 {shown}.pdf"


def test_a_file_with_its_own_title_is_named_by_it(course):
    assert name_of(course, file("hw3.docx", "homework", title="Homework 3", lecture=5)) == "STAT 512 Homework 3 Lec05 Homework.docx"


def test_the_lecture_part_is_left_out_of_the_name_when_there_is_no_lecture(course):
    assert name_of(course, file("s.pdf", "syllabus")) == "STAT 512 Applied Regression Syllabus.pdf"


def test_a_course_with_no_code_is_named_by_its_id(db):
    ok(tool(db, "put_course", course="knots", title="Knots by hand"))

    assert name_of(db, file("a.pdf", lecture=1), course="knots") == "knots Knots by hand Lec01 Slides.pdf"


@pytest.mark.parametrize("scheme, with_lecture, without", [
    ("{COURSE}_{Kind}_L{NN}.{ext}", "STAT 512_Slides_L17.pdf", "STAT 512_Slides.pdf"),
    ("{NN}-{Kind}.{ext}", "17-Slides.pdf", "Slides.pdf"),
    ("{Kind} {NN}", "Slides 17", "Slides"),
    ("{NN}.{ext}", "17.pdf", "Slides.pdf"),
    ("{COURSE} {Title} Lec {NN} {Kind}.{ext}", "STAT 512 Applied Regression Lec 17 Slides.pdf", "STAT 512 Applied Regression Slides.pdf"),
    ("{COURSE}.{Title}.Lec{NN}.{Kind}.{ext}", "STAT 512.Applied Regression.Lec17.Slides.pdf", "STAT 512.Applied Regression.Slides.pdf"),
    ("{COURSE} - Lecture {NN} - {Kind}.{ext}", "STAT 512 - Lecture 17 - Slides.pdf", "STAT 512 - Slides.pdf"),
    ("Lec. {NN} {Kind}.{ext}", "Lec. 17 Slides.pdf", "Slides.pdf"),
    ("{COURSE} Lecture No. {NN} {Kind}.{ext}", "STAT 512 Lecture No. 17 Slides.pdf", "STAT 512 Slides.pdf"),
    ("{Kind} (Lec #{NN}).{ext}", "Slides (Lec #17).pdf", "Slides.pdf"),
    ("{COURSE}-L{NN}{Kind}.{ext}", "STAT 512-L17Slides.pdf", "STAT 512-Slides.pdf"),
    ("{Kind}_L{NN}.{ext}", "Slides_L17.pdf", "Slides.pdf"),
    ("{COURSE} Fall 2026 Lec{NN} {Kind}.{ext}", "STAT 512 Fall 2026 Lec17 Slides.pdf", "STAT 512 Fall 2026 Slides.pdf"),
    ("{COURSE} Fall 2026 Lec {NN} {Kind}.{ext}", "STAT 512 Fall 2026 Lec 17 Slides.pdf", "STAT 512 Fall 2026 Slides.pdf"),
])
def test_a_courses_own_scheme_is_used(course, scheme, with_lecture, without):
    ok(tool(course, "put_course", course=COURSE, naming_scheme=scheme))

    assert name_of(course, file("a.pdf", lecture=17)) == with_lecture
    assert name_of(course, file("b.pdf")) == without


@pytest.mark.parametrize("location, ext", [
    ("inbox/a.pdf", ".pdf"), ("C:\\files\\a.pdf", ".pdf"), ("https://files.invalid/x/a.pdf?download=1#page=2", ".pdf"),
    ("https://files.invalid/open?id=44", ""), ("https://files.invalid", ""), ("inbox/README", ""), ("inbox/Lec. 5", ""),
    ("inbox/notes v1.2", ""), ("inbox/.hidden", ""), ("inbox/rec.m4a", ".m4a")])
def test_the_extension_comes_from_the_file_name_in_the_location(course, location, ext):
    assert name_of(course, file(location, lecture=1)) == f"STAT 512 Applied Regression Lec01 Slides{ext}"


def test_characters_a_file_name_cannot_hold_are_replaced(course):
    assert name_of(course, file("a.pdf", title='Type I/II errors: "why?"', lecture=2)) == "STAT 512 Type I-II errors- -why-- Lec02 Slides.pdf"


def test_a_registered_name_that_does_not_follow_the_scheme_is_flagged_and_still_registered(course):
    odd, good = ingest(course, file("inbox/lecture17.pdf", lecture=17),
                       file("stats/STAT 512 Applied Regression Lec18 Slides.pdf", lecture=18))

    assert (odd["status"], odd["source"]["follows_scheme"]) == ("registered", False)
    assert (good["status"], good["source"]["follows_scheme"]) == ("registered", True)
    assert [e["follows_scheme"] for e in register_of(course)] == [False, True]


def test_filing_a_file_under_its_canonical_name_clears_the_flag(course):
    [first] = ingest(course, file("inbox/lecture17.pdf", content="deck", lecture=17))
    [moved] = ingest(course, file(f"stats/{first['source']['canonical_name']}", content="deck", moved=True))

    assert moved["source"]["follows_scheme"] is True


def test_a_scheme_joined_with_dots_tells_two_titles_apart_without_a_lecture(course):
    ok(tool(course, "put_course", course=COURSE, naming_scheme="{COURSE}.{Title}.Lec{NN}.{Kind}.{ext}"))
    one, two = ingest(course, file("a.pdf", "homework", title="Homework 1"), file("b.pdf", "homework", title="Homework 2"))

    assert [x["source"]["canonical_name"] for x in (one, two)] == ["STAT 512.Homework 1.Homework.pdf", "STAT 512.Homework 2.Homework.pdf"]


def test_two_files_that_would_get_the_same_name_are_pointed_out(course):
    a, b = ingest(course, file("a.pdf", lecture=17), file("b.pdf", lecture=17))
    [c] = ingest(course, file("c.pdf", lecture=17, title="Two-way ANOVA"))

    assert str(a["source"]["id"]) in b["note"] and "title" in b["note"]
    assert "note" not in c


# -- 1.4 priorities --------------------------------------------------------------------------------------

def priorities(db):
    return {e["location"]: e["priority"] for e in register_of(db)}


def test_a_review_sheet_outranks_the_slides_of_the_same_lecture(course):
    slides, review = ingest(course, file("slides.pdf", lecture=17), file("review.pdf", "review-sheet", lecture=17))

    assert review["source"]["priority"] > slides["source"]["priority"]


def test_the_default_order_is_review_sheet_homework_slides_notes_transcript_and_then_the_rest(course):
    kinds = ["data", "output", "code", "solutions", "syllabus", "transcript", "notes", "slides", "homework", "review-sheet"]
    ingest(course, *[file(k, k) for k in kinds])
    got = priorities(course)

    ranked = [got[k] for k in ("review-sheet", "homework", "slides", "notes", "transcript", "syllabus")]
    assert ranked == sorted(ranked, reverse=True) and len(set(ranked)) == len(ranked)
    assert {got[k] for k in ("syllabus", "solutions", "code", "output", "data")} == {ranked[-1]}


def test_material_the_instructor_marked_as_exam_material_ranks_with_the_review_sheets(course):
    marked, review = ingest(course, file("slides.pdf", exam_marked=True), file("review.pdf", "review-sheet"))

    assert marked["source"]["priority"] == review["source"]["priority"]
    assert marked["source"]["exam_marked"] is True and review["source"]["exam_marked"] is False


def test_a_registered_file_can_be_marked_as_exam_material_later_and_unmarked_again(course):
    [before] = ingest(course, file("slides.pdf"))
    [marked] = ingest(course, file("slides.pdf", exam_marked=True))
    [after] = ingest(course, file("slides.pdf", exam_marked=False))

    assert marked["status"] == after["status"] == "updated"
    assert marked["source"]["priority"] > before["source"]["priority"] == after["source"]["priority"]


def test_an_agent_can_change_a_files_priority_and_it_stays_changed(course):
    ingest(course, file("slides.pdf"))
    [got] = ingest(course, file("slides.pdf", priority=45))
    ingest(course, file("slides.pdf", "notes", lecture=3))

    assert got["status"] == "updated"
    assert priorities(course) == {"slides.pdf": 45}


def test_a_default_priority_follows_the_files_kind_when_the_kind_is_corrected(course):
    ingest(course, file("sheet.pdf", "slides"), file("review.pdf", "review-sheet"))
    ingest(course, file("sheet.pdf", "review-sheet"))

    assert len(set(priorities(course).values())) == 1
