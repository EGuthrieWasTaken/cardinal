"""Task 7.4: a custom widget promoted into the library keeps its cards working without edits.

Promotion is a change to the repository: the widget's module and schema join `web/widgets/`, and a row in
`web/widgets/aliases.json` maps `custom:<course>/<name>` to its library name. The player and the validator both
read that row first, so a card that named the custom widget renders and validates as the library widget.
"""

from __future__ import annotations

import json
import re

import pytest

from cardinal.paths import repo_root
from cardinal.validation.runner import validate_lesson
from cardinal.validation.schema_check import CustomWidget, widget_aliases
from helpers import lesson, try_it

SHIPPED = repo_root() / "web" / "widgets"
CUSTOM = "custom:a-course/slider"
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "properties": {"start": {"type": "integer", "minimum": 0, "default": 2}},
    "x-readouts": ["level"],
}


@pytest.fixture
def library(tmp_path, monkeypatch):
    """A widget library of one widget, `slider`. The fixture is the function that writes its alias file."""
    folder = tmp_path / "widgets"
    folder.mkdir()
    (folder / "slider.schema.json").write_text(json.dumps(SCHEMA), encoding="utf-8")
    monkeypatch.setenv("CARDINAL_WIDGETS_DIR", str(folder))

    def aliases(content):
        (folder / "aliases.json").write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")

    return aliases


def problems(card, custom=None):
    return [f for f in validate_lesson(lesson(card), custom=custom) if f.card_id == card["id"] and f.severity == "error"]


def card(**kw):
    return try_it("t-slide", widget={"name": CUSTOM, "params": {"start": 3}}, target={"level": {"gte": 1}}, **kw)


# -- the shipped file ----------------------------------------------------------------------------------------------

def shipped():
    return json.loads((SHIPPED / "aliases.json").read_text(encoding="utf-8"))


def test_the_shipped_alias_file_maps_custom_names_to_widgets_the_library_has():
    rows = shipped()
    assert isinstance(rows, dict)
    for custom, target in rows.items():
        assert re.fullmatch(r"custom:[a-z0-9]+(-[a-z0-9]+)*/[a-z0-9]+(-[a-z0-9]+)*", custom), custom
        assert (SHIPPED / f"{target}.js").is_file() and (SHIPPED / f"{target}.schema.json").is_file(), (custom, target)


def test_every_shipped_alias_applies():
    assert widget_aliases() == shipped()


# -- reading the file ----------------------------------------------------------------------------------------------

def test_an_alias_maps_the_custom_name_to_the_library_widget(library):
    library({CUSTOM: "slider"})
    assert widget_aliases() == {CUSTOM: "slider"}


@pytest.mark.parametrize("content", [
    "{not json", "[]", '"slider"', "null",
    {CUSTOM: "nothing-here"},       # points at no library widget
    {CUSTOM: 7},                    # not a name
    {CUSTOM: ["slider"]},           # not even hashable
    {CUSTOM: {"to": "slider"}},
    {"slider": "slider"},           # not a custom name
    {"custom:a-course/Bad Name": "slider"},
    {CUSTOM: "custom:a-course/other"},  # an alias never points at another custom widget
], ids=["bad-json", "list", "string", "null", "dangling", "not-a-name", "list-target", "object-target", "not-custom", "bad-custom", "chain"])
def test_a_row_that_cannot_apply_is_ignored_and_never_breaks_validation(library, content):
    library(content)
    assert widget_aliases() == {}
    assert problems(card()) == []  # a custom name is still accepted unjudged when no course is in view


def test_no_alias_file_means_no_aliases(library):
    assert widget_aliases() == {}


def test_a_good_row_is_kept_beside_a_bad_one(library):
    library({CUSTOM: "slider", "custom:a-course/other": "nothing-here"})
    assert widget_aliases() == {CUSTOM: "slider"}


# -- what the validator does with it -------------------------------------------------------------------------------

def test_a_card_that_named_the_custom_widget_is_judged_as_the_library_widget(library):
    library({CUSTOM: "slider"})
    held = {CUSTOM: CustomWidget({"type": "object"}, 1, "failed", ("it throws",))}
    assert problems(card(), custom=held) == []  # the custom widget's own check no longer matters


def test_the_cards_params_are_checked_against_the_library_widgets_schema(library):
    library({CUSTOM: "slider"})
    bad = try_it("t-slide", widget={"name": CUSTOM, "params": {"start": -1, "colour": "red"}}, target={"level": {"gte": 1}})
    fields = {f.field for f in problems(bad, custom={})}
    assert {"widget.params.start", "widget.params"} <= fields


def test_the_cards_target_is_checked_against_the_library_widgets_readouts(library):
    library({CUSTOM: "slider"})
    bad = try_it("t-slide", widget={"name": CUSTOM, "params": {}}, target={"nonsense": {"gte": 1}})
    [finding] = problems(bad, custom={})
    assert finding.field == "target.nonsense" and "level" in finding.message


def test_without_the_row_the_same_card_is_still_a_custom_widget_the_course_must_hold(library):
    [finding] = problems(card(), custom={})
    assert "unknown custom widget" in finding.message


def test_a_row_for_one_course_does_not_promote_another_courses_widget(library):
    library({CUSTOM: "slider"})
    other = try_it("t-slide", widget={"name": "custom:b-course/slider", "params": {}}, target={"level": {"gte": 1}})
    [finding] = problems(other, custom={})
    assert "unknown custom widget" in finding.message
