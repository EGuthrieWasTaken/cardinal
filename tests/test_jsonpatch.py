"""Task 2.2: the diff that card history shows is a JSON Patch (RFC 6902) between two revisions."""

from __future__ import annotations

import copy

import pytest

from cardinal.jsonpatch import diff, merge


def apply_patch(doc, ops):
    """A reference implementation of the three operations `diff` may produce, to prove a diff is correct."""
    doc = copy.deepcopy(doc)
    for op in ops:
        parts = [p.replace("~1", "/").replace("~0", "~") for p in op["path"].split("/")[1:]]
        if not parts:
            assert op["op"] == "replace"
            doc = op["value"]
            continue
        parent = doc
        for part in parts[:-1]:
            parent = parent[int(part)] if isinstance(parent, list) else parent[part]
        last = parts[-1]
        if isinstance(parent, list):
            index = len(parent) if last == "-" else int(last)
            if op["op"] == "add":
                parent.insert(index, op["value"])
            elif op["op"] == "remove":
                del parent[index]
            else:
                parent[index] = op["value"]
        elif op["op"] == "remove":
            del parent[last]
        else:
            parent[last] = op["value"]
    return doc


def test_equal_documents_have_no_diff():
    assert diff({"a": [1, {"b": 2}]}, {"a": [1, {"b": 2}]}) == []


def test_a_changed_field_is_a_replace():
    assert diff({"explanation": "Old."}, {"explanation": "New."}) == [
        {"op": "replace", "path": "/explanation", "value": "New."}
    ]


def test_a_new_field_is_an_add_and_a_dropped_field_is_a_remove():
    assert diff({"a": 1}, {"a": 1, "hint": "h"}) == [{"op": "add", "path": "/hint", "value": "h"}]
    assert diff({"a": 1, "hint": "h"}, {"a": 1}) == [{"op": "remove", "path": "/hint"}]


def test_nested_changes_are_reported_at_their_own_path():
    old = {"options": [{"text": "yes"}, {"text": "no"}], "correct": 0}
    new = {"options": [{"text": "yes"}, {"text": "never"}], "correct": 0}
    assert diff(old, new) == [{"op": "replace", "path": "/options/1/text", "value": "never"}]


def test_keys_with_slashes_and_tildes_are_escaped_in_paths():
    assert diff({"a/b": 1, "c~d": 1}, {"a/b": 2, "c~d": 2}) == [
        {"op": "replace", "path": "/a~1b", "value": 2},
        {"op": "replace", "path": "/c~0d", "value": 2},
    ]


def test_a_value_that_changes_type_is_replaced_whole():
    assert diff({"a": {"x": 1}}, {"a": [1]}) == [{"op": "replace", "path": "/a", "value": [1]}]
    assert diff({"a": 1}, {"a": True}) == [{"op": "replace", "path": "/a", "value": True}]


def test_true_and_one_are_different_values():
    assert diff({"a": 1}, {"a": True}) != []
    assert diff({"a": 0}, {"a": False}) != []


@pytest.mark.parametrize(
    "old, new",
    [
        ({"o": [1, 2, 3]}, {"o": [1, 2, 3, 4, 5]}),
        ({"o": [1, 2, 3, 4, 5]}, {"o": [1, 2]}),
        ({"o": [1, 2, 3]}, {"o": []}),
        ({"o": [{"t": "a"}, {"t": "b"}, {"t": "c"}]}, {"o": [{"t": "a"}, {"t": "z"}]}),
        ({"o": [1, 2, 3]}, {"o": [3, 2, 1]}),
        ({"a": {"b": {"c": [1, {"d": 1}]}}}, {"a": {"b": {"c": [1, {"d": 2, "e": 3}]}}}),
        ({"a": None}, {"a": {"x": 1}}),
        ({}, {"a": 1}),
        ({"a": 1, "b": 2, "c": 3}, {"c": 3}),
    ],
)
def test_applying_the_diff_to_the_old_document_gives_the_new_one(old, new):
    ops = diff(old, new)
    assert apply_patch(old, ops) == new


def test_removals_from_the_end_of_a_list_go_from_the_highest_index_down():
    ops = diff({"o": [1, 2, 3, 4]}, {"o": [1, 2]})
    assert [op["path"] for op in ops] == ["/o/3", "/o/2"]
    assert all(op["op"] == "remove" for op in ops)


def test_the_inputs_are_not_changed():
    old, new = {"o": [1, {"a": 1}]}, {"o": [1, {"a": 2}, 3]}
    before = copy.deepcopy((old, new))
    diff(old, new)
    assert (old, new) == before


# -- merge patch (RFC 7386): what `update_card` applies for `set` ---------------------------------------

@pytest.mark.parametrize(
    "target, patch, expected",
    [
        ({"a": "b"}, {"a": "c"}, {"a": "c"}),
        ({"a": "b"}, {"b": "c"}, {"a": "b", "b": "c"}),
        ({"a": "b"}, {"a": None}, {}),
        ({"a": "b", "b": "c"}, {"a": None}, {"b": "c"}),
        ({"a": ["b"]}, {"a": "c"}, {"a": "c"}),
        ({"a": "c"}, {"a": ["b"]}, {"a": ["b"]}),
        ({"a": {"b": "c"}}, {"a": {"b": "d", "c": None}}, {"a": {"b": "d"}}),
        ({"a": [{"b": "c"}]}, {"a": [1]}, {"a": [1]}),
        (["a", "b"], ["c", "d"], ["c", "d"]),
        ({"a": "b"}, ["c"], ["c"]),
        ({"a": "foo"}, None, None),
        ({"a": "foo"}, "bar", "bar"),
        ({"e": None}, {"a": 1}, {"e": None, "a": 1}),
        ({}, {"a": {"bb": {"ccc": None}}}, {"a": {"bb": {}}}),
        ({"a": 1}, {}, {"a": 1}),
    ],
)
def test_merge_follows_rfc_7386(target, patch, expected):
    assert merge(target, patch) == expected


def test_merge_leaves_its_inputs_alone():
    target, patch = {"a": {"b": [1, 2]}, "c": 1}, {"a": {"b": [3]}, "c": None}
    before = copy.deepcopy((target, patch))
    out = merge(target, patch)
    out["a"]["b"].append(99)
    assert (target, patch) == before
