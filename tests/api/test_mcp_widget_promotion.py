"""Task 7.4: once a custom widget is promoted into the library, its cards publish and render as the library widget."""

from __future__ import annotations

import json

import pytest

import helpers
from authoringkit import COURSE, LESSON, lesson_doc, pub, put
from cardinal.server.db import Database
from cardinal.validation.verification import Verification
from mcpkit import data_of, text_of, tool

ID = f"custom:{COURSE}/slider"
LIBRARY_SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"start": {"type": "integer", "minimum": 0, "default": 2}},
    "x-readouts": ["level"],
}
WIDGET = dict(
    course=COURSE, name="slider", title="Slider", description="A slider.", code="readout({ level: 1 });",
    params={"type": "object", "properties": {"start": {"type": "integer", "default": 2}}},
    readouts=[{"name": "level", "note": "the slider's value"}],
)


@pytest.fixture
def library(tmp_path, monkeypatch):
    """A widget library with a `slider` widget; the fixture is the function that promotes the custom widget to it."""
    folder = tmp_path / "widgets"
    folder.mkdir()
    (folder / "slider.schema.json").write_text(json.dumps(LIBRARY_SCHEMA), encoding="utf-8")
    monkeypatch.setenv("CARDINAL_WIDGETS_DIR", str(folder))

    def promote():
        (folder / "aliases.json").write_text(json.dumps({ID: "slider"}), encoding="utf-8")

    return promote


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    put(database, lesson_doc(("ch-one", [pub(helpers.concept("c-one"))])))
    return database


def failing(course, name, record):
    return Verification("failed", ("the widget threw on mount: boom",))


def card(**kw):
    return helpers.try_it("t-slide", widget={"name": ID, "params": {"start": 3}}, target={"level": {"gte": 1}}, **kw)


def create_and_publish(db, *cards):
    made = tool(db, "create_cards", course=COURSE, lesson=LESSON, chapter="ch-one", cards=list(cards))
    assert not made.is_error, text_of(made)
    return data_of(tool(db, "publish", course=COURSE, cards=[c["id"] for c in cards]))


def test_a_widget_that_has_not_been_promoted_says_so(db, library):
    tool(db, "add_widget", widget_verifier=failing, **WIDGET)
    shown = data_of(tool(db, "get_widget", course=COURSE, name="slider"))
    entry = [w for w in data_of(tool(db, "list_widgets", course=COURSE))["widgets"] if w["name"] == ID][0]
    assert shown["promoted_to"] is None and entry["promoted_to"] is None


def test_a_promoted_widget_says_which_library_widget_replaced_it(db, library):
    tool(db, "add_widget", widget_verifier=failing, **WIDGET)
    library()
    shown = data_of(tool(db, "get_widget", course=COURSE, name="slider"))
    entry = [w for w in data_of(tool(db, "list_widgets", course=COURSE))["widgets"] if w["name"] == ID][0]
    assert shown["promoted_to"] == "slider" and entry["promoted_to"] == "slider"


def test_the_library_widget_stands_in_so_a_card_publishes_whatever_became_of_the_custom_one(db, library):
    tool(db, "add_widget", widget_verifier=failing, **WIDGET)
    assert create_and_publish(db, card())["published"] == []  # held back while only the broken custom widget exists
    library()
    assert data_of(tool(db, "publish", course=COURSE, cards=["t-slide"]))["published"] == ["t-slide"]


def test_the_card_is_judged_by_the_library_widgets_parameters_once_promoted(db, library):
    tool(db, "add_widget", widget_verifier=failing, **WIDGET)
    library()
    bad = helpers.try_it("t-bad", widget={"name": ID, "params": {"colour": "red"}}, target={"level": {"gte": 1}})
    made = data_of(tool(db, "create_cards", course=COURSE, lesson=LESSON, chapter="ch-one", cards=[bad]))
    assert any(f["card_id"] == "t-bad" and f["field"] == "widget.params" for f in made["findings"])


def test_an_edit_to_a_promoted_widget_says_learners_get_the_library_version(db, library):
    tool(db, "add_widget", widget_verifier=failing, **WIDGET)
    library()
    data = data_of(tool(db, "update_widget", widget_verifier=failing, course=COURSE, name="slider", set={"title": "Slider 2"}))
    assert data["promoted_to"] == "slider" and "library" in data["message"] and "slider" in data["message"]


def test_an_edit_that_changes_nothing_still_says_the_widget_was_promoted(db, library):
    tool(db, "add_widget", widget_verifier=failing, **WIDGET)
    library()
    data = data_of(tool(db, "update_widget", widget_verifier=failing, course=COURSE, name="slider", set={"title": "Slider"}))
    assert data["changed"] is False and data["promoted_to"] == "slider" and "library" in data["message"]


def test_a_widget_nobody_promoted_has_no_promoted_to_in_the_edit_result(db, library):
    data = data_of(tool(db, "add_widget", widget_verifier=failing, **WIDGET))
    assert data["promoted_to"] is None
