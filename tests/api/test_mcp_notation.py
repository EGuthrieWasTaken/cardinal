"""A course's notation sheet and the learner's default notation (add-course-ingest, tasks 3.1 and 3.2)."""

from __future__ import annotations

import pytest

import helpers
from authoringkit import LESSON, lesson_doc, put, rows
from cardinal.server import catalog
from cardinal.server.db import Database
from ingestkit import COURSE, file, ingest, new_course, ok
from mcpkit import text_of, tool

SLIDES = "slides/21.pdf"
ANCOVA = {
    "concept": "ancova-model", "preferred": r"Y_{ij} = \nu + \alpha_i + \beta X_{ij}", "avoid": [r"\mu + \tau_i"],
    "note": "p counts the intercept", "source": {"location": SLIDES, "page": 4},
}


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    new_course(database)
    ingest(database, file(SLIDES, lecture=21))
    return database


def put_notation(db, course=COURSE, **entry):
    return ok(tool(db, "put_notation", course=course, **entry))


def refused(db, course=COURSE, **entry):
    result = tool(db, "put_notation", course=course, **entry)
    assert result.is_error, "expected a refusal"
    return text_of(result)


def sheet(db, course=COURSE):
    """The notation an agent gets with the course, by concept."""
    return {e["concept"]: e for e in ok(tool(db, "get_course", course=course))["notation"]}


# -- 3.1 entries -----------------------------------------------------------------------------------------

def test_an_entry_comes_back_with_the_course_and_its_source(db):
    done = put_notation(db, **ANCOVA)

    assert done["created"] is True
    entry = sheet(db)["ancova-model"]
    assert entry == {
        "concept": "ancova-model", "scope": COURSE, "preferred": ANCOVA["preferred"], "avoid": ANCOVA["avoid"],
        "note": "p counts the intercept", "source": {"source": 1, "location": SLIDES, "page": 4},
    }
    assert done["entry"] == entry


def test_entries_are_added_and_changed_one_at_a_time(db):
    put_notation(db, **ANCOVA)
    put_notation(db, concept="error-sd", preferred=r"\sigma_e", source={"location": SLIDES, "page": 9})

    done = put_notation(db, concept="ancova-model", avoid=[r"\mu + \tau_i", r"\mu_i + \beta X_{ij}"])

    assert done["created"] is False
    changed = sheet(db)["ancova-model"]
    assert changed["avoid"] == [r"\mu + \tau_i", r"\mu_i + \beta X_{ij}"]
    assert {k: changed[k] for k in ("preferred", "note")} == {k: ANCOVA[k] for k in ("preferred", "note")}
    assert changed["source"]["page"] == 4
    assert sheet(db)["error-sd"]["preferred"] == r"\sigma_e" and sheet(db)["error-sd"]["avoid"] == []


def test_a_note_can_be_taken_out(db):
    put_notation(db, **ANCOVA)
    put_notation(db, concept="ancova-model", note="")

    assert "note" not in sheet(db)["ancova-model"]


def test_the_learners_default_notation_starts_with_matrices_and_vectors(db):
    got = sheet(db)

    assert set(got) == {"matrix", "vector"} and {e["scope"] for e in got.values()} == {"default"}
    assert "capital" in got["matrix"]["note"].lower()
    assert r"\vec" in got["vector"]["preferred"]
    assert r"\vec{1}" in got["vector"]["note"] and r"\mathbf{1}" in got["vector"]["avoid"]


def test_a_course_entry_takes_the_place_of_the_default_for_the_same_concept(db):
    new_course(db, "other")
    put_notation(db, concept="vector", preferred=r"\mathbf{x}", avoid=[r"\vec"], source={"location": SLIDES, "page": 1})

    assert (sheet(db)["vector"]["scope"], sheet(db)["vector"]["preferred"]) == (COURSE, r"\mathbf{x}")
    assert sheet(db)["matrix"]["scope"] == "default"
    assert sheet(db, "other")["vector"]["scope"] == "default"


def test_the_default_does_not_ask_to_avoid_what_the_course_prefers_under_another_concept(db):
    put_notation(db, concept="ones-vector", preferred=r"\mathbf{1}_n", source={"location": SLIDES, "page": 1})

    assert r"\mathbf{1}" not in sheet(db)["vector"]["avoid"] and r"\mathbf{x}" in sheet(db)["vector"]["avoid"]


def test_the_default_notation_can_be_changed_for_every_course(db):
    new_course(db, "other")

    put_notation(db, course="default", concept="transpose", preferred=r"X^\top", avoid=["X'"])
    put_notation(db, course="default", concept="matrix", note="Bold capitals")

    for course in (COURSE, "other"):
        assert sheet(db, course)["transpose"]["scope"] == "default"
        assert sheet(db, course)["matrix"]["note"] == "Bold capitals"


def test_a_file_that_moved_is_still_the_source_of_an_entry(db):
    put_notation(db, **ANCOVA)
    ingest(db, file("filed/21.pdf", content=SLIDES, moved=True))

    assert sheet(db)["ancova-model"]["source"]["location"] == "filed/21.pdf"


HERE = {"location": SLIDES, "page": 1}


@pytest.mark.parametrize("entry, field, says", [
    ({"concept": "Error SD", "preferred": "s", "source": HERE}, "concept", "kebab-case"),
    ({"concept": "x", "source": HERE}, "preferred", "needs"),
    ({"concept": "x", "preferred": " ", "source": HERE}, "preferred", "empty"),
    ({"concept": "x", "preferred": r"\(s\)", "source": HERE}, "preferred", "delimiters"),
    ({"concept": "x", "preferred": "$s$", "source": HERE}, "preferred", "delimiters"),
    ({"concept": "x", "preferred": r"\frac{1", "source": HERE}, "preferred", "unclosed brace"),
    ({"concept": "x", "preferred": "s", "avoid": ["t", r"\,"], "source": HERE}, "avoid[1]", "empty"),
    ({"concept": "x", "preferred": r"\nu + \alpha_i", "avoid": [r"\alpha_{i}"], "source": HERE}, "avoid[0]", "part of the preferred form"),
    ({"concept": "x", "preferred": "s"}, "source", "needs"),
    ({"concept": "x", "preferred": "s", "source": {"location": "nowhere.pdf", "page": 1}}, "source.location", "ingest_files"),
])
def test_a_bad_entry_is_refused_where_it_is_wrong(db, entry, field, says):
    text = refused(db, **entry)

    assert field in text and says in text
    assert set(sheet(db)) == {"matrix", "vector"}


def test_a_change_that_makes_an_entry_contradict_itself_is_refused(db):
    put_notation(db, **ANCOVA)

    assert "part of the preferred form" in refused(db, concept="ancova-model", preferred=r"\mu + \tau_i + \beta X_{ij}")
    assert sheet(db)["ancova-model"]["preferred"] == ANCOVA["preferred"]


def test_the_default_notation_is_the_learners_and_takes_no_source(db):
    assert "source" in refused(db, course="default", concept="x", preferred="s", source=HERE)


def test_notation_of_an_unknown_course_is_refused(db):
    assert "no such course" in refused(db, course="nope", **ANCOVA)


def test_no_course_can_be_called_default(db):
    made = tool(db, "put_course", course="default", title="Default")
    lesson = tool(db, "put_lesson", course="default", lesson="l-one", title="L", course_title="Default",
                  chapters=[{"id": "ch-one", "title": "One"}])
    with pytest.raises(catalog.CatalogError, match="`default`"):
        put(db, lesson_doc(("ch-one", [helpers.concept("c-one")]), course_id="default"))

    for result in (made, lesson):
        assert result.is_error and "`default`" in text_of(result)
    assert rows(db, "SELECT id FROM courses") == [{"id": COURSE}]


# -- 3.2 the check on cards ------------------------------------------------------------------------------

TEXTBOOK = r"The model is \(Y_{ij} = \mu + \tau_{i} + \beta X_{ij}\)."


def findings(db, *cards):
    """What `validate` finds in a lesson of these cards, which cite the course's slides."""
    cited = [{**c, "sources": [HERE]} for c in cards or ()]
    put(db, lesson_doc(("ch-one", cited), course_id=COURSE), registered=False)
    return ok(tool(db, "validate", course=COURSE, lesson=LESSON))["findings"]


def test_the_textbooks_ancova_form_is_a_warning_that_shows_the_courses_form(db):
    put_notation(db, **ANCOVA)

    [finding] = findings(db, helpers.concept("c-textbook", body=TEXTBOOK),
                         helpers.concept("c-course", body=r"The model is \(Y_{ij} = \nu + \alpha_i + \beta X_{ij}\)."))

    assert (finding["severity"], finding["card_id"], finding["field"]) == ("warning", "c-textbook", "body")
    assert r"`\mu + \tau_i`" in finding["message"] and "ancova-model" in finding["message"]
    assert ANCOVA["preferred"] in finding["fix"] and "p counts the intercept" in finding["fix"]


def test_the_default_form_for_vectors_applies_where_the_course_says_nothing(db):
    [finding] = findings(db, helpers.concept("c-bold", body=r"Sum with \(\mathbf{1}^\top \vec{y}\)."),
                         helpers.concept("c-arrow", body=r"Sum with \(\vec{1}^\top \vec{y}\)."))

    assert (finding["severity"], finding["card_id"]) == ("warning", "c-bold")
    assert "default" in finding["message"] and r"\vec{x}" in finding["fix"]


def test_a_courses_rule_for_vectors_replaces_the_default(db):
    put_notation(db, concept="vector", preferred=r"\mathbf{x}", avoid=[r"\vec"], source=HERE)

    [finding] = findings(db, helpers.concept("c-bold", body=r"\(\mathbf{1}\) and \(\mathbf{x}\)"),
                         helpers.concept("c-arrow", body=r"\(\vec{1}\)"))

    assert finding["card_id"] == "c-arrow" and r"\mathbf{x}" in finding["fix"] and "default" not in finding["message"]


def test_a_course_form_under_another_concept_is_not_held_against_the_default(db):
    put_notation(db, concept="ones-vector", preferred=r"\mathbf{1}_n", source=HERE)

    assert findings(db, helpers.concept("c-ones", body=r"\(\mathbf{1}_n\)")) == []


def test_a_longer_subscript_is_another_symbol(db):
    put_notation(db, concept="group-effect", preferred=r"\tau_i", avoid=[r"\alpha_i"], source=HERE)

    got = findings(db, helpers.concept("c-ij", body=r"\(\alpha_{ij}\)"), helpers.concept("c-i", body=r"\(\alpha_{i}\)"))

    assert [f["card_id"] for f in got] == ["c-i"]


def test_every_field_the_learner_reads_is_checked(db):
    bold = r"\(\mathbf{x}\)"
    card = helpers.mc("q-one", title=bold, body=bold, explanation=bold, options=[{"text": bold}, {"text": "no"}],
                      flashcard={"term": bold, "definition": bold})

    assert {f["field"] for f in findings(db, card)} == {
        "title", "body", "options[0].text", "explanation", "flashcard.term", "flashcard.definition"}


def test_only_tex_is_checked(db):
    put_notation(db, concept="count", preferred="n", avoid=["N"], source=HERE)

    assert findings(db, helpers.concept("c-one", body=r"North by \(n\).", spoken_summary="N is the count.")) == []


def test_a_printout_keeps_the_software_s_own_notation(db):
    card = helpers.drill("q-print", stimulus=r"\(\mathbf{x}\)", stimulus_kind="printout")

    assert [f for f in findings(db, card) if "vector" in f["message"]] == []


def test_one_entry_gives_one_warning_per_field_however_often_it_is_broken(db):
    [finding] = findings(db, helpers.concept("c-one", body=r"\(\mathbf{x}\), \(\mathbf{x}\) and \(\mathbf{y}\)"))

    assert r"`\mathbf{x}`" in finding["message"] and r"`\mathbf{y}`" in finding["message"]


def test_notation_never_holds_a_card_back(db):
    findings(db, helpers.concept("c-bold", body=r"\(\mathbf{1}\)"))

    done = ok(tool(db, "publish", course=COURSE, cards=["c-bold"]))

    assert done["published"] == ["c-bold"] and done["held_back"] == [] and len(done["warnings"]) == 1


def test_changing_the_sheet_changes_what_validation_says_about_the_same_card(db):
    assert len(findings(db, helpers.concept("c-bold", body=r"\(\mathbf{1}\)"))) == 1

    put_notation(db, course="default", concept="vector", avoid=[])

    assert ok(tool(db, "validate", course=COURSE, lesson=LESSON))["findings"] == []
