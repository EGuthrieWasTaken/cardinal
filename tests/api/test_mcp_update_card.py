"""Task 3.3: `update_card`: merge-patch `set`, unique-text `replace`, republish on pass, hold back on fail."""

from __future__ import annotations

import copy

import pytest

import helpers
from authoringkit import COURSE, LESSON, card_of, lesson_doc, pub, put, rows, seen
from cardinal.server import catalog
from cardinal.server.db import Database
from mcpkit import data_of, text_of, tool

BODY = "The mean is the sum divided by n.\nIt is pulled by outliers."


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


@pytest.fixture
def lesson(db):
    put(db, lesson_doc(
        ("ch-one", [pub(helpers.concept("c-1", title="The mean", body=BODY)),
                    pub(helpers.mc("q-1", explanation="Because the mean uses every value.")),
                    helpers.concept("c-draft", body="Never published.")]),
    ))


def update(db, card="c-1", **kw):
    return tool(db, "update_card", course=COURSE, card=card, **kw)


def shown(db, card):
    with db.connect() as con:
        doc = catalog.export_lesson(con, COURSE, LESSON, published=True)
    return next((c for ch in doc["chapters"] for c in ch["cards"] if c["id"] == card), None)


def revs(db, card):
    return rows(db, "SELECT rev, op, client FROM card_revisions WHERE card_id = ? ORDER BY rev", card)


# -- set: a merge patch ---------------------------------------------------------------------------------------

def test_set_changes_only_the_fields_it_names(db, lesson):
    before = card_of(db, "q-1")
    result = update(db, "q-1", set={"explanation": "A better reason."})
    assert not result.is_error, text_of(result)
    after = card_of(db, "q-1")
    assert after["explanation"] == "A better reason."
    assert {k: v for k, v in after.items() if k != "explanation"} == {k: v for k, v in before.items() if k != "explanation"}


def test_set_merges_objects_removes_with_null_and_replaces_lists_whole(db, lesson):
    put(db, lesson_doc(("ch-one", [pub(helpers.try_it("t-1", widget={"name": "test-widget", "params": {"a": 1, "b": 2}}, tags=["x"]))]),
                       lesson_id="widgets"))
    tool(db, "update_card", course=COURSE, card="t-1", set={"widget": {"params": {"b": 3, "c": 4}}, "tags": None})
    card = card_of(db, "t-1")
    assert card["widget"] == {"name": "test-widget", "params": {"a": 1, "b": 3, "c": 4}} and "tags" not in card
    tool(db, "update_card", course=COURSE, card="q-1", set={"options": [{"text": "x"}, {"text": "y"}, {"text": "z"}], "correct": 2})
    assert [o["text"] for o in card_of(db, "q-1")["options"]] == ["x", "y", "z"]


def test_an_update_is_a_revision_with_the_client_and_the_old_content_stays(db, lesson):
    update(db, "q-1", set={"explanation": "Changed."})
    assert revs(db, "q-1") == [{"rev": 1, "op": "import", "client": "import"},
                               {"rev": 2, "op": "update", "client": "claude-code via http"}]
    old = rows(db, "SELECT content_json FROM card_revisions WHERE card_id = 'q-1' AND rev = 1")[0]["content_json"]
    assert "Because the mean uses every value." in old


# -- replace: unique text ----------------------------------------------------------------------------------------

def test_a_line_replaced_by_itself_plus_a_worked_step_takes_one_call_and_nothing_else_changes(db, lesson):
    before = card_of(db, "c-1")
    step = "The mean is the sum divided by n.\nWorked step: (2 + 4 + 9) / 3 = 5."
    result = update(db, replace=[{"field": "body", "old": "The mean is the sum divided by n.", "new": step}])
    assert not result.is_error, text_of(result)
    after = card_of(db, "c-1")
    assert after["body"] == step + "\nIt is pulled by outliers."
    assert {k: v for k, v in after.items() if k != "body"} == {k: v for k, v in before.items() if k != "body"}
    assert data_of(result)["published"] is True and shown(db, "c-1")["body"] == after["body"]
    assert [r["op"] for r in revs(db, "c-1")] == ["import", "update"]


def test_text_that_appears_twice_is_refused_and_nothing_changes(db, lesson):
    update(db, set={"body": "It is big. It is small."})
    before = card_of(db, "c-1")
    result = update(db, replace=[{"field": "body", "old": "It is", "new": "It was"}])
    assert result.is_error
    text = text_of(result)
    assert "card `c-1`" in text and "field `body`" in text and "not unique" in text and "2 times" in text and "fix:" in text
    assert card_of(db, "c-1") == before and len(revs(db, "c-1")) == 2


def test_text_that_is_not_there_is_refused(db, lesson):
    result = update(db, replace=[{"field": "body", "old": "the median", "new": "x"}])
    assert result.is_error and "does not appear" in text_of(result) and "get_card" in text_of(result)


def test_a_field_that_is_not_a_text_field_of_the_card_is_refused_with_the_ones_that_are(db, lesson):
    result = update(db, replace=[{"field": "prompt", "old": "a", "new": "b"}])
    assert result.is_error
    assert "field `prompt`" in text_of(result) and "title" in text_of(result) and "body" in text_of(result)


def test_text_can_be_replaced_inside_an_option(db, lesson):
    update(db, "q-1", replace=[{"field": "options[1].text", "old": "no", "new": "never"}])
    assert card_of(db, "q-1")["options"][1]["text"] == "never"


def test_an_empty_old_text_is_refused(db, lesson):
    result = update(db, replace=[{"field": "body", "old": "", "new": "x"}])
    assert result.is_error and "old" in text_of(result)


def test_replacements_apply_in_order_and_after_set(db, lesson):
    update(db, set={"title": "Mean"}, replace=[{"field": "title", "old": "Mean", "new": "The mean"},
                                               {"field": "title", "old": "The mean", "new": "The sample mean"}])
    assert card_of(db, "c-1")["title"] == "The sample mean"


def test_one_bad_replacement_cancels_the_whole_call_and_every_problem_is_listed(db, lesson):
    result = update(db, set={"title": "Changed"}, replace=[
        {"field": "body", "old": "pulled by", "new": "dragged by"},
        {"field": "body", "old": "nonsense", "new": "x"},
        {"field": "prompt", "old": "a", "new": "b"},
    ])
    assert result.is_error and len(data_of(result)["errors"]) == 2
    assert card_of(db, "c-1")["title"] == "The mean" and "pulled by" in card_of(db, "c-1")["body"]
    assert len(revs(db, "c-1")) == 1


# -- republish on pass, hold back on fail ------------------------------------------------------------------------------

def test_a_valid_fix_to_a_published_card_is_published_in_the_same_call(db, lesson):
    result = update(db, "q-1", replace=[{"field": "explanation", "old": "every value", "new": "every single value"}])
    out = data_of(result)
    assert (out["published"], out["status"], out["held_back"], out["changed"]) == (True, "published", False, True)
    assert not any(f["severity"] == "error" for f in out["findings"])
    assert card_of(db, "q-1")["status"] == "published"
    assert shown(db, "q-1")["explanation"] == "Because the mean uses every single value."


def test_an_edit_that_leaves_a_tex_error_is_held_back_and_learners_keep_the_last_published_card(db, lesson):
    result = update(db, replace=[{"field": "body", "old": "The mean", "new": "The mean \\(\\bar{x}"}])
    assert not result.is_error
    out = data_of(result)
    assert (out["published"], out["status"], out["held_back"]) == (False, "draft", True)
    assert any(f["severity"] == "error" and f["card_id"] == "c-1" and f["field"] == "body" for f in out["findings"])
    assert "learners" in out["message"] and "update_card" in out["message"]
    assert card_of(db, "c-1")["status"] == "draft" and "\\(" in card_of(db, "c-1")["body"]
    assert shown(db, "c-1")["body"] == BODY


def test_fixing_the_held_back_edit_publishes_it(db, lesson):
    update(db, replace=[{"field": "body", "old": "The mean", "new": "The mean \\(\\bar{x}"}])
    result = update(db, replace=[{"field": "body", "old": "\\(\\bar{x}", "new": "\\(\\bar{x}\\)"}])
    assert data_of(result)["published"] is True
    assert shown(db, "c-1")["body"].startswith("The mean \\(\\bar{x}\\)")
    assert [r["op"] for r in revs(db, "c-1")] == ["import", "update", "update"]


def test_a_card_nobody_has_published_stays_a_draft_when_it_is_edited(db, lesson):
    result = update(db, "c-draft", set={"body": "Still a draft."})
    out = data_of(result)
    assert (out["published"], out["status"], out["held_back"]) == (False, "draft", False)
    assert shown(db, "c-draft") is None


def test_a_warning_does_not_hold_an_edit_back(db, lesson):
    result = update(db, set={"body": "ANOVA compares means."})
    out = data_of(result)
    assert out["published"] is True
    assert any(f["severity"] == "warning" for f in out["findings"])


def test_removing_a_required_field_from_a_published_card_is_held_back(db, lesson):
    result = update(db, set={"body": None})
    out = data_of(result)
    assert out["published"] is False and out["held_back"] is True
    assert any(f["severity"] == "error" and "body" in (f["field"] or f["message"]) for f in out["findings"])
    assert shown(db, "c-1")["body"] == BODY


# -- no change, and what may not change ------------------------------------------------------------------------------

def test_an_update_that_changes_nothing_records_nothing(db, lesson):
    result = update(db, set={"title": "The mean"})
    out = data_of(result)
    assert out["changed"] is False and out["published"] is True
    assert len(revs(db, "c-1")) == 1


def test_asking_for_no_change_at_all_is_refused(db, lesson):
    result = update(db)
    assert result.is_error and "set" in text_of(result) and "replace" in text_of(result)


@pytest.mark.parametrize("card, patch, mention", [
    ("c-1", {"id": "c-9"}, "id"),
    ("c-draft", {"status": "published"}, "status"),   # publishing is validation's call, or `publish`'s
    ("c-1", {"status": "draft"}, "status"),
])
def test_the_id_and_the_status_are_not_set_by_hand(db, lesson, card, patch, mention):
    result = update(db, card, set=patch)
    assert result.is_error and f"field `{mention}`" in text_of(result) and "fix:" in text_of(result)
    assert len(revs(db, card)) == 1


def test_sending_back_the_id_and_status_the_card_already_has_is_harmless(db, lesson):
    result = update(db, set={"id": "c-1", "status": "published", "title": "New title"})
    assert not result.is_error and card_of(db, "c-1")["title"] == "New title"


def test_a_card_that_is_not_there_or_was_deleted_is_refused(db, lesson):
    missing = update(db, "q-nope", set={"title": "x"})
    tool(db, "delete_card", course=COURSE, card="q-1")
    deleted = update(db, "q-1", set={"title": "x"})
    assert missing.is_error and "card `q-nope`" in text_of(missing)
    assert deleted.is_error and "rollback_card" in text_of(deleted)


def test_a_published_edit_can_be_undone_with_one_rollback(db, lesson):
    original = copy.deepcopy(card_of(db, "q-1"))
    update(db, "q-1", set={"explanation": "Changed."})
    tool(db, "rollback_card", course=COURSE, card="q-1")
    assert card_of(db, "q-1") == original
