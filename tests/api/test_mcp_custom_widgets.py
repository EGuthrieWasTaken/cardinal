"""Task 7.1: custom widgets are stored as drafts, versioned like cards, and listed for their course."""

from __future__ import annotations

import json
import sqlite3

import pytest
from jsonschema import Draft202012Validator

import helpers
from authoringkit import COURSE, lesson_doc, pub, put
from cardinal.server.db import Database
from mcpkit import data_of, text_of, tool

CODE = """\
const el = document.createElement('div');
root.append(el);
onParams((p) => { el.textContent = 'n = ' + p.n; readout({ n: p.n, doubled: 2 * p.n }); });
"""
SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {"n": {"type": "integer", "minimum": 1, "default": 3}},
}
READOUTS = [{"name": "n", "note": "the parameter, as shown"}, {"name": "doubled", "note": "twice n"}]
ID = f"custom:{COURSE}/doubler"


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    put(database, lesson_doc(("ch-one", [pub(helpers.concept("c-one"))])))
    return database


def add(db, name="doubler", **over):
    args = dict(course=COURSE, name=name, title="Doubler", description="Shows n and twice n.", code=CODE,
                params=SCHEMA, readouts=READOUTS)
    return tool(db, "add_widget", **{**args, **over})


def update(db, name="doubler", **kw):
    return tool(db, "update_widget", course=COURSE, name=name, **kw)


def get(db, name="doubler", **kw):
    result = tool(db, "get_widget", course=COURSE, name=name, **kw)
    assert not result.is_error, text_of(result)
    return data_of(result)


def rows(db, sql, *args):
    with db.connect() as con:
        return [dict(r) for r in con.execute(sql, args)]


def refused(result, *needles):
    assert result.is_error, "expected a refusal"
    text = text_of(result)
    for needle in needles:
        assert needle in text, f"{needle!r} not in {text!r}"
    return text


# -- adding a widget ----------------------------------------------------------------------------------

def test_an_added_widget_is_stored_as_a_draft_and_named_the_way_a_card_will_refer_to_it(db):
    result = add(db)
    assert not result.is_error, text_of(result)
    data = data_of(result)
    assert (data["widget"], data["rev"], data["status"]) == (ID, 1, "draft")


def test_the_new_widget_is_listed_for_its_course_marked_custom(db):
    add(db)
    listed = {w["name"]: w for w in data_of(tool(db, "list_widgets", course=COURSE))["widgets"]}
    entry = listed[ID]
    assert entry["custom"] is True and entry["status"] == "draft" and entry["rev"] == 1
    assert (entry["title"], entry["description"]) == ("Doubler", "Shows n and twice n.")
    assert entry["params"] == SCHEMA
    assert entry["readouts"] == READOUTS
    assert "test-widget" in listed and listed["test-widget"]["custom"] is False


def test_a_course_lists_its_widgets_in_name_order(db):
    for name in ("tall", "doubler", "middle"):
        add(db, name=name)
    listed = [w["name"] for w in data_of(tool(db, "list_widgets", course=COURSE))["widgets"] if w["custom"]]
    assert listed == [f"custom:{COURSE}/{n}" for n in ("doubler", "middle", "tall")]


def test_the_library_alone_has_no_custom_widgets_and_says_so_on_every_entry(db):
    add(db)
    listed = data_of(tool(db, "list_widgets"))["widgets"]
    assert listed and all(w["custom"] is False for w in listed)
    assert ID not in {w["name"] for w in listed}


def test_a_widget_belongs_to_its_course_alone(db):
    put(db, lesson_doc(("ch-one", [pub(helpers.concept("c-b"))]), course_id="b-course", lesson_id="b-lesson"))
    add(db)
    assert ID not in {w["name"] for w in data_of(tool(db, "list_widgets", course="b-course"))["widgets"]}
    assert not add(db, course="b-course").is_error  # the same name in another course is another widget


def test_the_listed_parameter_schema_is_one_a_card_can_be_checked_against(db):
    add(db)
    entry = next(w for w in data_of(tool(db, "list_widgets", course=COURSE))["widgets"] if w["name"] == ID)
    Draft202012Validator.check_schema(entry["params"])
    assert Draft202012Validator(entry["params"]).is_valid({"n": 4})


def test_the_height_defaults_and_can_be_set(db):
    add(db)
    assert get(db)["height"] == 360
    add(db, name="tall", height=500)
    assert get(db, "tall")["height"] == 500


def test_the_revision_records_who_added_it(db):
    result = tool(db, "add_widget", client="claude-ai", transport="http", course=COURSE, name="doubler", title="Doubler",
                  description="d", code=CODE, params=SCHEMA, readouts=READOUTS)
    assert not result.is_error
    [row] = rows(db, "SELECT client, op, rev FROM custom_widget_revisions")
    assert row["client"].startswith("claude-ai") and (row["op"], row["rev"]) == ("create", 1)


@pytest.mark.parametrize("name", ["Doubler", "two words", "-lead", "trail-", "a--b", "a/b", "custom:x", "", "x" * 65])
def test_a_name_that_is_not_a_slug_is_refused(db, name):
    refused(add(db, name=name), "field `name`", "fix:")


def test_a_second_widget_with_the_same_name_is_refused_and_points_to_update_widget(db):
    add(db)
    refused(add(db), "already exists", "update_widget")
    assert len(rows(db, "SELECT * FROM custom_widget_revisions")) == 1


def test_an_unknown_course_is_refused(db):
    refused(add(db, course="no-such-course"), "no such course", "list_courses")


@pytest.mark.parametrize("field, value, needle", [
    ("title", "", "title"),
    ("title", "x" * 81, "title"),
    ("description", "", "description"),
    ("code", "", "code"),
    ("code", " \n ", "code"),
    ("code", "x" * 70_000, "code"),
    ("height", 50, "height"),
    ("height", 5000, "height"),
])
def test_a_field_that_does_not_fit_is_refused_by_name(db, field, value, needle):
    refused(add(db, **{field: value}), f"field `{needle}`", "fix:")
    assert rows(db, "SELECT * FROM custom_widget_revisions") == []


@pytest.mark.parametrize("field, value", [
    ("title", "t" * 80),
    ("description", "d" * 500),
    ("code", "x" * 65_536),                        # 64 KiB exactly
    ("height", 120),
    ("height", 800),
])
def test_the_limits_themselves_are_allowed(db, field, value):
    assert not add(db, **{field: value}).is_error


def test_a_name_of_the_longest_length_is_allowed(db):
    assert not add(db, name="n" * 64).is_error


@pytest.mark.parametrize("field, value", [
    ("title", "t" * 81),
    ("description", "d" * 501),
    ("code", "x" * 65_537),
    ("code", "\u00e9" * 40_000),                    # 40 000 characters, 80 000 bytes
    ("height", 119),
    ("height", 801),
])
def test_one_past_a_limit_is_refused(db, field, value):
    refused(add(db, **{field: value}), f"field `{field}`")


@pytest.mark.parametrize("params", [
    {"type": "banana"},
    {"type": "array"},
    {"properties": {"n": {"type": "integer"}}},  # no type: object
    {"type": "object", "properties": {"n": {"type": "integer", "minimum": "low"}}},
    {"type": "object", "properties": {"n": {"$ref": "http://example.invalid/n.json"}}},  # nothing outside the schema
    {"type": "object", "allOf": [{"$ref": "http://example.invalid/n.json"}]},
])
def test_a_parameter_schema_that_is_not_a_schema_for_an_object_is_refused(db, params):
    refused(add(db, params=params), "field `params`", "fix:")


@pytest.mark.parametrize("readouts, needle", [
    ([], "at least one readout"),
    ([{"name": "n", "note": "once"}, {"name": "n", "note": "again"}], "twice"),
    ([{"name": "N", "note": "x"}], "readouts[0].name"),
    ([{"name": "9lives", "note": "x"}], "readouts[0].name"),
    ([{"name": "_x", "note": "x"}], "readouts[0].name"),
    ([{"name": "has space", "note": "x"}], "readouts[0].name"),
    ([{"name": "n", "note": ""}], "readouts[0].note"),
])
def test_readouts_must_be_named_once_and_explained(db, readouts, needle):
    refused(add(db, readouts=readouts), needle, "fix:")


def test_several_problems_come_back_together(db):
    text = refused(add(db, title="", code="", height=1), "field `title`", "field `code`", "field `height`")
    assert text.count("fix:") >= 3


# -- changing a widget --------------------------------------------------------------------------------

def test_changing_the_code_makes_a_new_revision_and_says_so(db):
    add(db)
    data = data_of(update(db, set={"code": CODE + "// tweak\n"}))
    assert (data["widget"], data["rev"], data["changed"], data["status"]) == (ID, 2, True, "draft")
    assert get(db)["code"].endswith("// tweak\n")
    assert [r["op"] for r in rows(db, "SELECT op FROM custom_widget_revisions ORDER BY rev")] == ["create", "update"]


def test_setting_what_is_already_there_changes_nothing(db):
    add(db)
    data = data_of(update(db, set={"title": "Doubler", "code": CODE}))
    assert data["changed"] is False and data["rev"] == 1
    assert len(rows(db, "SELECT * FROM custom_widget_revisions")) == 1


def test_a_replace_edits_the_code_in_place(db):
    add(db)
    data = data_of(update(db, replace=[{"field": "code", "old": "2 * p.n", "new": "3 * p.n"}]))
    assert data["changed"] is True
    assert "3 * p.n" in get(db)["code"] and "2 * p.n" not in get(db)["code"]


def test_a_text_that_appears_twice_is_not_unique(db):
    add(db, code="let x = 1; let x = 2; readout({n: x});")
    refused(update(db, replace=[{"field": "code", "old": "let x", "new": "var x"}]), "not unique", "2 times")


def test_a_replace_with_nothing_to_find_is_refused(db):
    add(db)
    refused(update(db, replace=[{"field": "code", "old": "", "new": "x"}]), "`old` is empty", "fix:")


def test_a_replace_needs_a_text_that_appears_exactly_once(db):
    add(db)
    refused(update(db, replace=[{"field": "code", "old": "p.n", "new": "p.m"}]), "field `code`", "not unique", "fix:")
    refused(update(db, replace=[{"field": "code", "old": "nowhere", "new": "x"}]), "field `code`", "does not appear", "fix:")
    refused(update(db, replace=[{"field": "params", "old": "a", "new": "b"}]), "field `params`", "`code`", "fix:")
    assert len(rows(db, "SELECT * FROM custom_widget_revisions")) == 1


def test_set_merges_into_the_parameter_schema_and_replaces_the_readout_list(db):
    add(db)
    update(db, set={"params": {"properties": {"m": {"type": "integer", "default": 1}}}})
    properties = get(db)["params"]["properties"]
    assert set(properties) == {"n", "m"}
    update(db, set={"params": {"properties": {"m": None}}, "readouts": [{"name": "only", "note": "just this"}]})
    data = get(db)
    assert set(data["params"]["properties"]) == {"n"} and data["readouts"] == [{"name": "only", "note": "just this"}]


@pytest.mark.parametrize("field, value", [
    ("height", "tall"), ("height", 360.5), ("height", True), ("title", 7), ("code", ["x"]), ("params", "{}"),
    ("readouts", {"n": "x"}), ("readouts", ["n"]),
])
def test_a_value_of_the_wrong_kind_is_refused_not_a_crash(db, field, value):
    add(db)
    refused(update(db, set={field: value}), f"`{field}", "fix:")
    assert get(db)["rev"] == 1


def test_the_result_of_an_update_is_checked_like_an_add(db):
    add(db)
    refused(update(db, set={"readouts": []}), "at least one readout", "fix:")
    refused(update(db, set={"height": 9999}), "field `height`")
    refused(update(db, set={"params": {"type": "banana"}}), "field `params`")
    assert get(db)["rev"] == 1


@pytest.mark.parametrize("field", ["name", "rev", "status", "custom", "nonsense"])
def test_a_field_that_cannot_be_set_is_refused_with_the_ones_that_can(db, field):
    add(db)
    text = refused(update(db, set={field: "x"}), f"`{field}`", "fix:")
    for ok in ("title", "description", "code", "params", "readouts", "height"):
        assert f"`{ok}`" in text


def test_updating_a_widget_that_does_not_exist_names_the_ones_that_do(db):
    add(db)
    refused(update(db, name="missing", set={"title": "x"}), "no custom widget", "`doubler`", "fix:")
    refused(update(db, name="missing", set={"title": "x"}), "add_widget")


def test_an_update_with_nothing_to_do_is_refused(db):
    add(db)
    refused(update(db), "nothing to change", "fix:")


# -- history and rollback -----------------------------------------------------------------------------

def test_a_widget_shows_its_content_and_every_revision_newest_first(db):
    add(db)
    update(db, set={"title": "Doubler 2"})
    update(db, set={"description": "New words."})
    data = get(db)
    assert (data["widget"], data["rev"], data["status"]) == (ID, 3, "draft")
    assert (data["title"], data["description"], data["code"], data["params"], data["readouts"]) == (
        "Doubler 2", "New words.", CODE, SCHEMA, READOUTS)
    assert [(r["rev"], r["op"]) for r in data["revisions"]] == [(3, "update"), (2, "update"), (1, "create")]
    assert all(r["client"] and r["time"] for r in data["revisions"])


def test_each_revision_has_a_json_patch_from_the_one_before_it(db):
    add(db)
    update(db, set={"title": "Doubler 2"})
    revisions = get(db)["revisions"]
    assert revisions[1]["diff"] is None
    assert {"op": "replace", "path": "/title", "value": "Doubler 2"} in revisions[0]["diff"]


def test_an_old_revision_can_be_read(db):
    add(db)
    update(db, set={"title": "Doubler 2"})
    old = get(db, rev=1)
    assert old["rev"] == 1 and old["title"] == "Doubler" and old["current"] is False
    assert get(db)["current"] is True
    refused(tool(db, "get_widget", course=COURSE, name="doubler", rev=9), "revision 9", "fix:")


def test_getting_a_widget_that_does_not_exist_is_refused_with_the_ones_that_do(db):
    add(db)
    refused(tool(db, "get_widget", course=COURSE, name="missing"), "no custom widget", "`doubler`")


def test_rolling_back_writes_the_old_content_as_a_new_revision(db):
    add(db)
    update(db, set={"code": "root.textContent = 'x'; readout({n: 1});"})
    data = data_of(tool(db, "rollback_widget", course=COURSE, name="doubler", rev=1))
    assert (data["widget"], data["rev"], data["restored"]) == (ID, 3, 1)
    now = get(db)
    assert now["code"] == CODE and now["rev"] == 3
    assert [(r["rev"], r["op"]) for r in now["revisions"]] == [(3, "rollback"), (2, "update"), (1, "create")]


def test_a_rollback_without_a_revision_undoes_the_last_edit(db):
    add(db)
    update(db, set={"title": "Doubler 2"})
    update(db, set={"title": "Doubler 3"})
    data = data_of(tool(db, "rollback_widget", course=COURSE, name="doubler"))
    assert data["restored"] == 2 and get(db)["title"] == "Doubler 2"


def test_a_rollback_can_itself_be_rolled_back(db):
    add(db)
    update(db, set={"title": "Doubler 2"})
    tool(db, "rollback_widget", course=COURSE, name="doubler", rev=1)
    tool(db, "rollback_widget", course=COURSE, name="doubler", rev=2)
    assert get(db)["title"] == "Doubler 2" and get(db)["rev"] == 4


def test_a_rollback_to_what_is_already_current_or_to_nothing_is_refused(db):
    add(db)
    refused(tool(db, "rollback_widget", course=COURSE, name="doubler"), "nothing to go back to", "fix:")
    update(db, set={"title": "Doubler 2"})
    refused(tool(db, "rollback_widget", course=COURSE, name="doubler", rev=9), "revision 9", "fix:")
    refused(tool(db, "rollback_widget", course=COURSE, name="doubler", rev=2), "already", "fix:")
    refused(tool(db, "rollback_widget", course=COURSE, name="missing"), "no custom widget")


# -- revisions are history ----------------------------------------------------------------------------

def test_a_widget_revision_cannot_be_changed_or_removed(db):
    add(db)
    with db.write() as con:
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            con.execute("UPDATE custom_widget_revisions SET code = 'x'")
    with db.write() as con:
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            con.execute("DELETE FROM custom_widget_revisions")


def test_a_failed_call_leaves_nothing_behind(db):
    add(db)
    update(db, set={"title": "Doubler 2", "height": 1})
    assert len(rows(db, "SELECT * FROM custom_widget_revisions")) == 1
    assert rows(db, "SELECT latest_rev FROM custom_widgets") == [{"latest_rev": 1}]


def test_the_stored_text_is_what_was_sent_byte_for_byte(db):
    code = "const s = '\\u00e9 \\\\ \"quotes\" é';\nroot.textContent = s; readout({n: 1});\n\n"
    add(db, code=code)
    assert get(db)["code"] == code
    assert json.loads(rows(db, "SELECT params_json FROM custom_widget_revisions")[0]["params_json"]) == SCHEMA
