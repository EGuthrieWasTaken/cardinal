"""Task 1.1: the lesson schema over valid and invalid fixtures."""

import json

import pytest
from jsonschema import Draft202012Validator

from cardinal.paths import schema_path
from helpers import clone, concept, docs_examples, drill, lesson, mc, numeric, try_it

SCHEMA = json.loads(schema_path().read_text(encoding="utf-8"))
V = Draft202012Validator(SCHEMA)


def errors(doc):
    return list(V.iter_errors(doc))


def test_schema_is_valid_draft_2020_12():
    Draft202012Validator.check_schema(SCHEMA)


def test_valid_lesson_with_all_five_card_types():
    doc = lesson(concept(), try_it(), mc(), numeric(), drill())
    assert errors(doc) == []


def test_course_code_is_optional():
    doc = lesson(concept())
    del doc["course"]["code"]
    assert errors(doc) == []


@pytest.mark.parametrize("mutate, why", [
    (lambda d: d["chapters"][0]["cards"][0].update(type="essay"), "unknown card type"),
    (lambda d: d["chapters"][0]["cards"][0].update(id="Not A Slug"), "bad id"),
    (lambda d: d["chapters"][0]["cards"][0].update(id="a" * 65), "id too long"),
    (lambda d: d["chapters"][0]["cards"][0].update(status="live"), "bad status"),
    (lambda d: d.update(schema_version=2), "wrong schema version"),
    (lambda d: d["chapters"][0]["cards"][0].update(surprise=1), "unknown key on concept"),
    (lambda d: d["chapters"][0]["cards"][0].update(tags=["Has Space"]), "bad tag"),
    (lambda d: d["chapters"][0]["cards"][0].update(sources=[]), "empty sources"),
    (lambda d: d["chapters"][0]["cards"][0].update(flashcard={"term": "x"}), "flashcard missing definition"),
])
def test_invalid_concept_fixtures(mutate, why):
    doc = lesson(concept())
    mutate(doc)
    assert errors(doc), why


def test_question_card_without_explanation_is_rejected():
    c = numeric()
    del c["explanation"]
    assert errors(lesson(c))


def test_multiple_choice_option_counts():
    assert errors(lesson(mc(options=[{"text": "only"}])))
    assert errors(lesson(mc(options=[{"text": str(i)} for i in range(6)])))
    assert errors(lesson(mc(options=[{"text": str(i)} for i in range(5)]))) == []


def test_numeric_needs_answer_and_tolerance():
    for key in ("answer", "tolerance"):
        c = numeric()
        del c[key]
        assert errors(lesson(c)), key
    assert errors(lesson(numeric(tolerance={"value": 0.1, "kind": "fuzzy"})))
    assert errors(lesson(numeric(tolerance={"value": 0.1})))


def test_numeric_wrong_values_carry_tolerance_and_tag():
    wv = [{"value": 2.5, "tolerance": {"value": 0.01, "kind": "absolute"}, "misconception": "rate-vs-mean"}]
    assert errors(lesson(numeric(wrong_values=wv))) == []
    assert errors(lesson(numeric(wrong_values=[{"value": 2.5}])))


def test_try_it_requires_widget_and_prompt():
    for key in ("widget", "prompt"):
        c = try_it()
        del c[key]
        assert errors(lesson(c)), key


def test_reveal_belongs_to_try_it_cards_only():
    assert errors(lesson(try_it(reveal="Why it works."))) == []
    assert errors(lesson(concept(reveal="Why it works.")))
    assert errors(lesson(try_it(reveal="")))


def test_widget_allowed_on_concept_card():
    c = concept(widget={"name": "test-widget", "params": {"n": 3}})
    assert errors(lesson(c)) == []


@pytest.mark.parametrize("name", ["custom:a-course/doubler", "custom:c1/x-y-2", "custom:" + "c" * 64 + "/" + "w" * 64])
def test_a_card_can_name_a_custom_widget_of_a_course(name):
    assert errors(lesson(try_it(widget={"name": name, "params": {"n": 3}}))) == []
    assert errors(lesson(concept(widget={"name": name}))) == []


@pytest.mark.parametrize("name", [
    "custom:", "custom:a-course", "custom:/x", "custom:a-course/", "custom:A/b", "custom:a/b/c", "Custom:a/b",
    "custom:a--b/x", "custom:a/b-", "custom: a/b", "custom:a/b c", "other:a/b", "a/b", "custom:a/" + "w" * 65,
    "custom:" + "c" * 65 + "/w",
])
def test_a_malformed_custom_widget_name_is_rejected(name):
    assert errors(lesson(try_it(widget={"name": name})))


def test_wrong_type_fields_are_rejected_per_type():
    assert errors(lesson(concept(options=[{"text": "a"}, {"text": "b"}])))  # options on a concept
    assert errors(lesson(mc(answer=3)))  # numeric field on multiple choice


def test_drill_stimulus_required_and_kind_enum():
    c = drill()
    del c["stimulus"]
    assert errors(lesson(c))
    assert errors(lesson(drill(stimulus_kind="poem")))
    assert errors(lesson(drill(stimulus_kind="printout"))) == []


def test_target_predicates():
    ok = try_it(target={"leverage": {"gte": 0.5}})
    assert errors(lesson(ok)) == []
    assert errors(lesson(try_it(target={"leverage": {"roughly": 0.5}})))
    assert errors(lesson(try_it(target={})))


def test_chapters_required_and_non_empty():
    assert errors(lesson(chapters=[]))
    doc = lesson(concept())
    del doc["course"]
    assert errors(doc)


def test_every_docs_example_passes_the_schema():
    blocks = docs_examples()
    assert len(blocks) >= 6
    for block in blocks:
        doc = block if "chapters" in block else lesson(block)
        assert errors(doc) == [], block.get("id")
    assert {b["type"] for b in blocks if "type" in b} == {"concept", "try-it", "multiple-choice", "numeric", "drill"}
