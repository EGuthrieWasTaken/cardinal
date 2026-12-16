"""Task 1.2: the fixed-order JSON writer and reader."""

import json

from cardinal import content
from helpers import concept, docs_examples, lesson, mc, numeric, try_it


def test_round_trip_is_byte_identical():
    doc = lesson(concept(), try_it(), mc(), numeric())
    first = content.dumps(doc)
    second = content.dumps(content.loads(first))
    assert first == second
    assert first.endswith("}\n") and not first.endswith("\n\n")


def test_key_order_is_fixed_whatever_the_input_order():
    a = concept()
    b = dict(reversed(list(a.items())))
    assert content.dumps(lesson(a)) == content.dumps(lesson(b))
    text = content.dumps(lesson(a))
    assert text.index('"id"') < text.index('"type"') < text.index('"status"') < text.index('"body"')


def test_widget_params_are_sorted_but_arrays_keep_order():
    c = concept(widget={"name": "w", "params": {"b": 1, "a": [3, 1, 2]}})
    text = content.dumps(lesson(c))
    assert text.index('"a"') < text.index('"b"')
    assert json.loads(text)["chapters"][0]["cards"][0]["widget"]["params"]["a"] == [3, 1, 2]


def test_card_order_is_content_order():
    doc = lesson(concept("z-last"), concept("a-first"))
    ids = [c["id"] for c in content.loads(content.dumps(doc))["chapters"][0]["cards"]]
    assert ids == ["z-last", "a-first"]


def test_tex_backslashes_survive_and_no_control_characters_appear():
    body = r"\(\tfrac{1}{2}\) and \(\big(x\big)\) and \(\beta\) and \(\vec{v}\)"
    doc = lesson(concept(body=body))
    text = content.dumps(doc)
    back = content.loads(text)["chapters"][0]["cards"][0]["body"]
    assert back == body
    for cmd in (r"\tfrac", r"\big", r"\beta", r"\vec"):
        assert cmd in back
    assert not [c for c in back if ord(c) < 32 and c != "\n"]
    assert "\\\\tfrac" in text  # stored with a doubled backslash


def test_unicode_is_kept_not_escaped():
    text = content.dumps(lesson(concept(body="σ² ≤ 3")))
    assert "σ² ≤ 3" in text


def test_docs_examples_round_trip_unchanged_by_second_pass():
    for block in docs_examples():
        once = content.dumps(block if "chapters" in block else lesson(block))
        assert content.dumps(content.loads(once)) == once


def test_read_and_write_files(tmp_path):
    p = tmp_path / "l.json"
    content.write_lesson(p, lesson(concept()))
    assert content.read_lesson(p) == content.canonical(lesson(concept()))
    assert content.dumps(content.read_lesson(p)) == p.read_text(encoding="utf-8")
