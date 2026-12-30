"""The course map: `put_course_map` and `get_course_map` (add-course-ingest, tasks 2.1 to 2.3 and 2.5)."""

from __future__ import annotations

import pytest

import helpers
from authoringkit import lesson_doc, put, rows
from cardinal.server import coursemap
from cardinal.server.db import Database
from ingestkit import COURSE, file, ingest, lecture, map_of, new_course, ok, put_map, topic
from mcpkit import text_of, tool


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    new_course(database)
    ingest(database, *(file(f"slides/{n}.pdf", lecture=n) for n in range(1, 19)), file("audio/18.txt", "transcript", lecture=18))
    return database


def slides(n):
    return f"slides/{n}.pdf"


def refused(db, *lectures, course=COURSE):
    result = tool(db, "put_course_map", course=course, lectures=list(lectures))
    assert result.is_error, "expected a refusal"
    return text_of(result)


# -- 2.1 lecture records ---------------------------------------------------------------------------------

def test_a_lecture_record_comes_back_as_it_was_put(db):
    put_map(db, lecture(
        1, topic("least-squares", (slides(1), 3), (slides(1), "4-6"), title="Least squares"), topic("residuals", (slides(1), 7)),
        date="2026-08-25", notation=[r"\hat{\beta}", r"\vec{e}"],
    ))

    [record] = map_of(db)["lectures"]
    [first, second] = record["topics"]
    assert (record["number"], record["date"], record["notation"]) == (1, "2026-08-25", [r"\hat{\beta}", r"\vec{e}"])
    assert (first["topic"], first["title"]) == ("least-squares", "Least squares")
    assert [(s["location"], s["page"]) for s in first["sources"]] == [(slides(1), 3), (slides(1), "4-6")]
    assert second["topic"] == "residuals" and "title" not in second


def test_adding_one_lecture_leaves_the_others_unchanged(db):
    put_map(db, *(lecture(n, topic(f"topic-{n}", (slides(n), 1)), date=f"2026-09-{n:02d}") for n in range(1, 18)))
    before = map_of(db)["lectures"]

    done = put_map(db, lecture(18, topic("topic-18", (slides(18), 1)), topic("topic-3", (slides(18), 2), title="Renamed")))

    after = map_of(db)["lectures"]
    assert [r["number"] for r in after] == list(range(1, 19))
    assert after[:17] == before
    assert [(r["number"], r["status"]) for r in done["lectures"]] == [(18, "added")]


def test_putting_a_lecture_again_replaces_its_whole_record(db):
    put_map(db, lecture(1, topic("a", (slides(1), 1)), topic("b", (slides(1), 2)), date="2026-08-25", notation=["x"]))

    done = put_map(db, lecture(1, topic("b", (slides(1), 5))))

    assert done["lectures"][0]["status"] == "replaced"
    [record] = map_of(db)["lectures"]
    assert [(t["topic"], t["sources"][0]["page"]) for t in record["topics"]] == [("b", 5)]
    assert record["notation"] == [] and "date" not in record


def test_replacing_a_lecture_says_which_topics_and_remarks_it_dropped(db):
    remark = {"text": "This will be on the exam", "location": "audio/18.txt", "page": "00:12:30"}
    put_map(db, lecture(18, topic("a", (slides(18), 1)), topic("b", (slides(18), 2), remarks=[remark])))

    dropped = put_map(db, lecture(18, topic("b", (slides(18), 2)), topic("c", (slides(18), 3))))["lectures"][0]
    quiet = put_map(db, lecture(18, topic("b", (slides(18), 2)), topic("c", (slides(18), 3))))["lectures"][0]

    assert dropped["removed_topics"] == ["a"]
    assert [(r["topic"], r["text"]) for r in dropped["removed_remarks"]] == [("b", "This will be on the exam")]
    assert "removed_topics" not in quiet and "removed_remarks" not in quiet


def test_lectures_come_back_in_order_of_number_and_topics_in_the_order_given(db):
    put_map(db, lecture(3, topic("z", (slides(3), 1)), topic("a", (slides(3), 2))), lecture(1))

    got = map_of(db)["lectures"]
    assert [r["number"] for r in got] == [1, 3]
    assert [t["topic"] for t in got[1]["topics"]] == ["z", "a"]


def test_the_map_follows_a_file_that_moved(db):
    put_map(db, lecture(1, topic("a", (slides(1), 1))))
    ingest(db, file("filed/Lec01.pdf", content=slides(1), moved=True))

    [source] = map_of(db)["lectures"][0]["topics"][0]["sources"]
    assert source["location"] == "filed/Lec01.pdf"
    put_map(db, lecture(2, topic("a", (slides(1), 1))))  # the earlier location still resolves
    assert map_of(db)["lectures"][1]["topics"][0]["sources"][0] == source


def test_a_map_belongs_to_its_course(db):
    new_course(db, "other")
    put_map(db, lecture(1, topic("a", (slides(1), 1))))

    assert map_of(db, "other")["lectures"] == []
    assert "ingest_files" in refused(db, lecture(1, topic("a", (slides(1), 1))), course="other")


def test_an_unregistered_source_is_refused_and_nothing_is_stored(db):
    text = refused(db, lecture(1, topic("a", (slides(1), 1))), lecture(2, topic("a", ("slides/99.pdf", 1))))

    assert "slides/99.pdf" in text and "ingest_files" in text and "lectures[1].topics[0].sources[0].location" in text
    assert map_of(db)["lectures"] == []


@pytest.mark.parametrize("bad, field, says", [
    (lecture(0), "lectures[0].number", "no lecture 0"),
    (lecture(1, date="8/25"), "lectures[0].date", "`8/25` is not a date"),
    (lecture(1, topic("Least Squares", ("slides/1.pdf", 1))), "lectures[0].topics[0].topic", "cannot be a topic"),
    (lecture(1, topic("a")), "lectures[0].topics[0].sources", "cites no source"),
    (lecture(1, topic("a", ("slides/1.pdf", 1), title=" ")), "lectures[0].topics[0].title", "title is empty"),
    (lecture(1, topic("a", ("slides/1.pdf", -1))), "lectures[0].topics[0].sources[0].page", "no page -1"),
    (lecture(1, topic("a", ("slides/1.pdf", " "))), "lectures[0].topics[0].sources[0].page", "page is empty"),
    (lecture(1, topic("a", ("slides/1.pdf", 1)), topic("a", ("slides/1.pdf", 2))), "lectures[0].topics[1].topic", "listed twice"),
    (lecture(1, topic("a", ("slides/1.pdf", 1), remarks=[{"text": "", "location": "slides/1.pdf", "page": 1}])),
     "lectures[0].topics[0].remarks[0].text", "remark is empty"),
    (lecture(1, topic("a", ("slides/1.pdf", 1), remarks=[{"text": "Exam!", "location": "nowhere.txt", "page": 1}])),
     "lectures[0].topics[0].remarks[0].location", "nowhere.txt"),
    (lecture(1, notation=["x", " "]), "lectures[0].notation[1]", "notation is empty"),
])
def test_a_bad_lecture_record_is_refused_where_it_is_wrong(db, bad, field, says):
    text = refused(db, bad)

    assert field in text and says in text
    assert map_of(db)["lectures"] == []


def test_every_problem_in_a_call_is_reported_at_once(db):
    text = refused(db, lecture(0), lecture(2, topic("Bad Slug", ("nowhere.pdf", 1))), lecture(2))

    for said in ("no lecture 0", "cannot be a topic", "nowhere.pdf", "lecture 2 is in this call twice"):
        assert said in text


def test_a_call_without_lectures_is_refused(db):
    assert "at least one lecture" in refused(db)


def test_a_map_of_an_unknown_course_is_refused(db):
    assert "no such course" in refused(db, lecture(1), course="nope")


# -- 2.2 topic priority ----------------------------------------------------------------------------------

EXAM = {"text": "This will be on the exam", "location": "audio/18.txt", "page": "00:12:30"}


def topic_of(db, name):
    [found] = [t for t in map_of(db)["topics"] if t["topic"] == name]
    return found


def test_a_topic_takes_the_priority_of_its_weightiest_source(db):
    ingest(db, file("review.pdf", "review-sheet"))
    put_map(db, lecture(1, topic("a", (slides(1), 1)), topic("b", (slides(1), 2), ("review.pdf", 1))))

    assert topic_of(db, "a")["priority"] == 30
    assert topic_of(db, "b")["priority"] == 50
    [reason] = topic_of(db, "b")["reasons"]
    assert (reason["points"], reason["kind"], reason["location"], reason["page"]) == (50, "review-sheet", "review.pdf", 1)


def test_a_remark_raises_the_priority_and_is_shown_with_its_source_as_the_reason(db):
    put_map(db, lecture(18, topic("a", (slides(18), 1))))
    before = topic_of(db, "a")["priority"]

    put_map(db, lecture(18, topic("a", (slides(18), 1), remarks=[EXAM])))

    raised = topic_of(db, "a")
    assert raised["priority"] == before + 10
    [remark] = [r for r in raised["reasons"] if "remark" in r]
    assert (remark["remark"], remark["points"], remark["location"], remark["page"], remark["lecture"]) == (
        "This will be on the exam", 10, "audio/18.txt", "00:12:30", 18)


def test_the_reasons_add_up_to_the_priority(db):
    other = {"text": "I always ask this", "location": "audio/18.txt", "page": "00:40:00"}
    put_map(db, lecture(17, topic("a", (slides(17), 1), (slides(17), 4))), lecture(18, topic("a", (slides(18), 1), remarks=[EXAM, other])))

    got = topic_of(db, "a")
    assert got["priority"] == 50 == sum(r["points"] for r in got["reasons"])


def test_a_remark_recorded_under_two_lectures_counts_once(db):
    put_map(db, *(lecture(n, topic("a", (slides(n), 1), remarks=[EXAM])) for n in (17, 18)))

    assert topic_of(db, "a")["priority"] == 40


def test_a_changed_source_priority_reaches_its_topics(db):
    put_map(db, lecture(1, topic("a", (slides(1), 1))))

    ingest(db, file(slides(1), priority=70))

    assert topic_of(db, "a")["priority"] == 70


def test_a_topic_of_several_lectures_is_listed_once_with_its_lectures_and_its_latest_title(db):
    put_map(db, lecture(1, topic("a", (slides(1), 1), title="First name"), topic("b", (slides(1), 2))),
            lecture(2, topic("a", (slides(2), 1), title="Later name")), lecture(3, topic("a", (slides(3), 1))))

    assert [(t["topic"], t["lectures"]) for t in map_of(db)["topics"]] == [("a", [1, 2, 3]), ("b", [1])]
    assert topic_of(db, "a")["title"] == "Later name" and "title" not in topic_of(db, "b")


# -- 2.3 coverage ----------------------------------------------------------------------------------------

def test_the_map_counts_the_cards_tagged_with_each_topic(db):
    put_map(db, lecture(1, topic("a", (slides(1), 1)), topic("b", (slides(1), 2)), topic("ab", (slides(1), 3))))
    tagged = {
        "c-one": ("published", ["topic:a", "formula"]), "c-two": ("published", ["topic:a", "topic:b"]), "c-three": ("draft", ["topic:a"]),
        "c-four": ("published", ["exam:a"]), "c-five": ("published", []),
    }
    put(db, lesson_doc(("ch-one", [helpers.concept(i, status=s, tags=tags) for i, (s, tags) in tagged.items()]), course_id=COURSE))

    assert topic_of(db, "a")["cards"] == {"draft": 1, "published": 2, "held_back": 0}
    assert topic_of(db, "b")["cards"] == {"draft": 0, "published": 1, "held_back": 0}


def test_a_topic_without_cards_is_shown_with_zero(db):
    put_map(db, lecture(1, topic("a", (slides(1), 1))))

    assert topic_of(db, "a")["cards"] == {"draft": 0, "published": 0, "held_back": 0}


def test_a_held_back_edit_counts_as_a_draft_that_is_held_back(db):
    put_map(db, lecture(1, topic("a", (slides(1), 1))))
    put(db, lesson_doc(("ch-one", [helpers.mc("q-one", status="published", tags=["topic:a"])]), course_id=COURSE))

    ok(tool(db, "update_card", course=COURSE, card="q-one", set={"correct": 9}))

    assert topic_of(db, "a")["cards"] == {"draft": 1, "published": 0, "held_back": 1}


def test_cards_of_another_course_do_not_count(db):
    new_course(db, "other")
    put(db, lesson_doc(("ch-one", [helpers.concept("c-one", status="published", tags=["topic:a"])]), course_id="other"))
    put_map(db, lecture(1, topic("a", (slides(1), 1))))

    assert topic_of(db, "a")["cards"]["published"] == 0


# -- 2.5 off-map topics ----------------------------------------------------------------------------------

def findings_of(db, *tags):
    """What `validate` finds in a draft with these tags, in the fixture's course."""
    put(db, lesson_doc(("ch-one", [helpers.concept("c-one", tags=list(tags))]), course_id=COURSE))
    return ok(tool(db, "validate", course=COURSE, card="c-one"))["findings"]


def test_a_topic_that_is_in_no_lecture_is_a_warning_that_names_it(db):
    put_map(db, lecture(1, topic("a", (slides(1), 1))))

    [finding] = findings_of(db, "topic:a", "topic:bootstrap", "formula", "exam:bootstrap")

    assert (finding["severity"], finding["card_id"], finding["field"]) == ("warning", "c-one", "tags[1]")
    assert "`bootstrap`" in finding["message"] and "put_course_map" in finding["fix"]


def test_topics_of_any_lecture_are_on_the_map(db):
    put_map(db, lecture(1, topic("a", (slides(1), 1))), lecture(2, topic("b", (slides(2), 1))))

    assert findings_of(db, "topic:a", "topic:b") == []


def test_every_topic_is_off_a_map_that_was_never_made(db):
    assert len(findings_of(db, "topic:a")) == 1


def test_a_card_without_a_topic_gets_no_topic_warning(db):
    assert findings_of(db, "formula") == []


def test_an_off_map_topic_does_not_hold_a_card_back(db):
    put(db, lesson_doc(("ch-one", [helpers.concept("c-one", tags=["topic:bootstrap"])]), course_id=COURSE))

    ok(tool(db, "publish", course=COURSE, cards=["c-one"]))

    assert rows(db, "SELECT status FROM cards WHERE id = 'c-one'") == [{"status": "published"}]


# -- reading while another agent writes ------------------------------------------------------------------

@pytest.mark.parametrize("before", ["course_lectures", "lecture_topics", "topic_sources", "topic_remarks", "FROM sources"])
def test_the_map_is_read_as_it_was_at_one_moment_when_another_agent_replaces_a_lecture_meanwhile(db, monkeypatch, before):
    put_map(db, lecture(1, topic("least-squares", (slides(1), 3))))
    as_it_was = map_of(db)
    open_connection, saved = db._open, []

    def replace_the_map():
        with monkeypatch.context() as m:
            m.setattr(db, "_open", open_connection)
            with db.write() as con:
                coursemap.put(con, COURSE, [
                    {"number": n, "date": None, "notation": [], "topics": [
                        {"topic": f"new-{n}", "title": None, "sources": [{"location": slides(n), "page": 1}], "remarks": []}]}
                    for n in (1, 2)
                ], client="another agent")

    def watched():
        con = open_connection()

        def about_to_run(statement):
            if before in statement and not saved:
                saved.append(statement)
                replace_the_map()

        con.set_trace_callback(about_to_run)
        return con

    monkeypatch.setattr(db, "_open", watched)
    read = tool(db, "get_course_map", course=COURSE)

    assert saved, "the other agent's save was to land in the middle of the read"
    assert not read.is_error, text_of(read)
    assert ok(read) == as_it_was
    monkeypatch.undo()
    assert [r["number"] for r in map_of(db)["lectures"]] == [1, 2]
