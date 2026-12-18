"""Task 5.1: `list_widgets` gives an agent every widget with what it needs to write valid parameters."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from cardinal.server.db import Database
from mcpkit import data_of, text_of, tool

WIDGETS = Path(__file__).resolve().parents[2] / "web" / "widgets"
MODULES = sorted(p.stem for p in WIDGETS.glob("*.js") if not p.name.startswith("_"))


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


@pytest.fixture
def library(monkeypatch):
    monkeypatch.setenv("CARDINAL_WIDGETS_DIR", str(WIDGETS))


def listed(db):
    result = tool(db, "list_widgets")
    assert not result.is_error, text_of(result)
    return data_of(result)


def by_name(db):
    return {w["name"]: w for w in listed(db)["widgets"]}


def on_disk(name):
    return json.loads((WIDGETS / f"{name}.schema.json").read_text(encoding="utf-8"))


# -- every library widget -----------------------------------------------------------------------------

def test_every_widget_module_in_the_library_is_listed_and_nothing_else(db, library):
    assert len(MODULES) == 18
    assert sorted(by_name(db)) == MODULES


def test_the_widgets_come_in_name_order(db, library):
    names = [w["name"] for w in listed(db)["widgets"]]

    assert names == sorted(names)


@pytest.mark.parametrize("name", MODULES)
def test_each_widget_has_a_title_and_a_one_line_description(db, library, name):
    entry = by_name(db)[name]

    assert entry["title"] == on_disk(name)["title"]
    assert entry["description"] and "\n" not in entry["description"]
    assert entry["description"] == " ".join(on_disk(name)["description"].split())


@pytest.mark.parametrize("name", MODULES)
def test_each_widgets_parameter_schema_is_a_valid_json_schema_for_an_object(db, library, name):
    params = by_name(db)[name]["params"]

    Draft202012Validator.check_schema(params)
    assert params["type"] == "object" and params["additionalProperties"] is False


@pytest.mark.parametrize("name", MODULES)
def test_every_parameter_is_described_so_an_agent_need_not_read_code(db, library, name):
    for key, spec in by_name(db)[name]["params"]["properties"].items():
        assert spec.get("description"), f"{name}.{key} has no description"


@pytest.mark.parametrize("name", MODULES)
def test_leaving_out_every_parameter_is_valid_where_the_library_allows_it(db, library, name):
    params = by_name(db)[name]["params"]

    assert list(Draft202012Validator(params).iter_errors({})) == []


@pytest.mark.parametrize("name", MODULES)
def test_each_widgets_readouts_are_the_ones_its_schema_declares_each_with_a_note_where_it_has_one(db, library, name):
    schema = on_disk(name)
    notes = {k.strip(): note for key, note in schema.get("x-readout-notes", {}).items() for k in key.split(",")}

    got = by_name(db)[name]["readouts"]

    assert [r["name"] for r in got] == schema["x-readouts"]
    assert {r["name"]: r["note"] for r in got} == {r: notes.get(r) for r in schema["x-readouts"]}


def test_the_schema_in_an_entry_is_the_one_that_checks_parameters_including_rules_between_them(db, library):
    schema = by_name(db)["distribution-explorer"]["params"]
    errors = Draft202012Validator(schema)

    assert errors.is_valid({"family": "poisson", "values": {"l": 4}, "panels": ["pmf", "cdf"]})
    assert not errors.is_valid({"family": "cauchy"})
    assert not errors.is_valid({"family": "normal", "panels": []})
    assert not errors.is_valid({"family": "normal", "unknown": 1})
    assert not errors.is_valid({"family": "bernoulli", "values": {"p": 3}})


def test_the_entry_leaves_the_metadata_out_of_the_parameter_schema_and_keeps_it_beside(db, library):
    entry = by_name(db)["distribution-explorer"]

    assert not any(k in entry["params"] for k in ("$schema", "title", "description", "x-readouts", "x-readout-notes"))
    assert set(entry) == {"name", "custom", "title", "description", "params", "readouts"}


def test_comma_separated_readout_notes_apply_to_each_readout_named(db, library):
    readouts = {r["name"]: r["note"] for r in by_name(db)["anova-means"]["readouts"]}

    assert readouts["gap_b1"] == readouts["gap_b2"] == readouts["gap_b3"] is not None


# -- other widgets directories ------------------------------------------------------------------------

def test_the_list_follows_the_widgets_directory_the_server_uses(db):
    entry = by_name(db)["test-widget"]

    assert entry["readouts"] == [{"name": "value", "note": None}, {"name": "leverage", "note": None}]
    assert entry["title"] == "test-widget" and entry["description"] is None
    assert set(entry["params"]["properties"]) == {"family", "n"}


def test_a_description_over_several_lines_comes_back_as_one(db, monkeypatch, tmp_path):
    (tmp_path / "w.schema.json").write_text(json.dumps({
        "type": "object", "additionalProperties": False, "properties": {},
        "title": "W", "description": "First line,\n  and the second.", "x-readouts": ["a"],
    }))
    monkeypatch.setenv("CARDINAL_WIDGETS_DIR", str(tmp_path))

    assert by_name(db)["w"]["description"] == "First line, and the second."


def test_an_empty_widgets_directory_gives_an_empty_list(db, monkeypatch, tmp_path):
    monkeypatch.setenv("CARDINAL_WIDGETS_DIR", str(tmp_path / "none"))

    assert listed(db) == {"widgets": []}


def test_listing_works_before_any_course_exists(db, library):
    with db.connect() as con:
        assert con.execute("SELECT COUNT(*) FROM courses").fetchone()[0] == 0

    assert listed(db)["widgets"]
