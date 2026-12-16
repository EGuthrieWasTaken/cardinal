"""Task 4.2: the catalog widgets' parameter schemas, checked through the validator."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from helpers import lesson, try_it
from jsonschema import Draft202012Validator

from cardinal.validation.runner import validate_lesson

WIDGETS = Path(__file__).resolve().parents[1] / "web" / "widgets"
NAMES = sorted(p.name[: -len(".schema.json")] for p in WIDGETS.glob("*.schema.json"))


@pytest.fixture(autouse=True)
def real_widgets(monkeypatch):
    monkeypatch.setenv("CARDINAL_WIDGETS_DIR", str(WIDGETS))


def card_with(name, params=None, **kw):
    return try_it(widget={"name": name, "params": params or {}}, **kw)


def findings(card):
    return [f for f in validate_lesson(lesson(card)) if f.severity == "error" and f.card_id == card["id"]]


def test_every_widget_module_has_a_schema_and_the_other_way_round():
    modules = sorted(p.stem for p in WIDGETS.glob("*.js") if not p.name.startswith("_"))
    assert modules == NAMES
    assert len(NAMES) == 18


@pytest.mark.parametrize("name", NAMES)
def test_schema_is_valid_and_declares_readouts(name):
    schema = json.loads((WIDGETS / f"{name}.schema.json").read_text())
    Draft202012Validator.check_schema(schema)
    assert schema["type"] == "object" and schema["additionalProperties"] is False
    readouts = schema["x-readouts"]
    assert readouts and len(readouts) == len(set(readouts))
    listed = {k.strip() for key in schema.get("x-readout-notes", {}) for k in key.split(",")}
    assert listed <= set(readouts), listed - set(readouts)


@pytest.mark.parametrize("name", NAMES)
def test_defaults_are_accepted(name):
    # A target that a widget's own readout always satisfies in shape: only the widget name is checked.
    assert findings(card_with(name)) == []


def test_unknown_family_is_rejected_naming_the_parameter_and_the_choices():
    found = findings(card_with("distribution-explorer", {"family": "cauchy"}))
    assert [f.field for f in found] == ["widget.params.family"]
    assert "cauchy" in found[0].message and "'normal'" in found[0].message and "'binomial'" in found[0].message


def test_slider_and_value_names_must_belong_to_the_family():
    bad_slider = findings(card_with("distribution-explorer", {"family": "poisson", "sliders": ["p"]}))
    assert any(f.field.startswith("widget.params.sliders") and "'l'" in f.message for f in bad_slider)
    bad_value = findings(card_with("distribution-explorer", {"family": "normal", "values": {"lambda": 2}}))
    assert any("lambda" in f.message for f in bad_value)
    out_of_range = findings(card_with("distribution-explorer", {"family": "bernoulli", "values": {"p": 3}}))
    assert any(f.field == "widget.params.values.p" for f in out_of_range)


def test_target_must_use_the_widgets_readouts():
    good = card_with("distribution-explorer", {"family": "binomial", "cursor": 2},
                     target={"cdf_at_cursor": {"gte": 0.5}})
    assert findings(good) == []
    bad = card_with("distribution-explorer", {"family": "binomial"}, target={"cdf": {"gte": 0.5}})
    assert any(f.field == "target.cdf" for f in findings(bad))
