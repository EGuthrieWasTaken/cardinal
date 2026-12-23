"""Task 7.3: a custom widget is checked before a card that uses it can be published (with a stand-in browser)."""

from __future__ import annotations

import pytest

import helpers
from authoringkit import COURSE, LESSON, lesson_doc, pub, put, rows
from cardinal.server import custom_widgets
from cardinal.server.custom_widgets import Verification
from cardinal.server.db import Database
from mcpkit import data_of, text_of, tool

CODE = "onParams((p) => readout({ n: p.n, doubled: 2 * p.n }));"
SCHEMA = {"type": "object", "additionalProperties": False, "properties": {"n": {"type": "integer", "minimum": 1, "default": 3}}}
READOUTS = [{"name": "n", "note": "the parameter"}, {"name": "doubled", "note": "twice n"}]
ID = f"custom:{COURSE}/doubler"
PASSED = Verification("passed")


def failed(*problems):
    return Verification("failed", tuple(problems or ("the widget threw on mount: boom",)))


class Browser:
    """A stand-in for the browser check: answers from a script and remembers what it was asked."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.asked = []

    def __call__(self, course, name, record):
        self.asked.append((course, name, record["rev"], record["code"]))
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        return answer(record) if callable(answer) else answer


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    put(database, lesson_doc(("ch-one", [pub(helpers.concept("c-one"))])))
    return database


def add(db, verifier, name="doubler", **over):
    args = dict(course=COURSE, name=name, title="Doubler", description="Shows n and twice n.", code=CODE,
                params=SCHEMA, readouts=READOUTS)
    return tool(db, "add_widget", widget_verifier=verifier, **{**args, **over})


def update(db, verifier, name="doubler", **kw):
    return tool(db, "update_widget", widget_verifier=verifier, course=COURSE, name=name, **kw)


def live(db, name="doubler"):
    """The revision learners get of a widget, or None when they get none."""
    with db.connect() as con:
        served = custom_widgets.served(con, COURSE, name)
    return None if served is None else served["rev"]


def get(db, name="doubler", **kw):
    result = tool(db, "get_widget", course=COURSE, name=name, **kw)
    assert not result.is_error, text_of(result)
    return data_of(result)


def card(cid="t-slide", name=ID, params=None, **kw):
    return helpers.try_it(cid, widget={"name": name, "params": params if params is not None else {"n": 4}},
                          target={"doubled": {"gte": 2}}, **kw)


def create(db, *cards):
    result = tool(db, "create_cards", course=COURSE, lesson=LESSON, chapter="ch-one", cards=list(cards))
    assert not result.is_error, text_of(result)
    return data_of(result)


def publish(db, *ids):
    return data_of(tool(db, "publish", course=COURSE, cards=list(ids)))


def errors_of(held, cid):
    [entry] = [h for h in held["held_back"] if h["card"] == cid]
    return [e["message"] for e in entry["errors"]]


# -- checking a widget ---------------------------------------------------------------------------------

def test_a_widget_that_passes_its_check_is_published_and_the_learner_can_have_it(db):
    browser = Browser(PASSED)
    data = data_of(add(db, browser))
    assert (data["status"], data["verification"]["state"]) == ("published", "passed")
    assert browser.asked == [(COURSE, "doubler", 1, CODE)]
    assert live(db) == 1


def test_a_widget_that_fails_its_check_stays_a_draft_and_says_what_failed(db):
    data = data_of(add(db, Browser(failed("the widget threw on mount: boom", "the widget reported no readout"))))
    assert data["status"] == "draft" and data["verification"]["state"] == "failed"
    assert data["verification"]["findings"] == ["the widget threw on mount: boom", "the widget reported no readout"]
    assert "update_widget" in data["message"]
    assert live(db) is None


def test_without_a_browser_the_widget_cannot_be_checked_so_it_stays_a_draft(db):
    data = data_of(add(db, None))
    assert data["status"] == "draft" and data["verification"]["state"] == "unavailable"
    assert "browser" in data["verification"]["message"] and "walkthrough" in data["verification"]["message"]
    assert live(db) is None


def test_a_check_that_says_unavailable_without_a_reason_is_given_the_usual_one(db):
    data = data_of(add(db, Browser(Verification("unavailable"))))
    assert data["status"] == "draft" and data["verification"]["state"] == "unavailable"
    assert data["verification"]["message"] == custom_widgets.NO_BROWSER


def test_a_check_that_could_not_run_leaves_no_verdict_behind(db):
    add(db, Browser(Verification("unavailable", message="no chromium here")))
    assert rows(db, "SELECT COUNT(*) AS n FROM custom_widget_checks") == [{"n": 0}]
    assert data_of(add(db, Browser(Verification("unavailable", message="no chromium here")), name="other"))["verification"]["message"] == "no chromium here"


def test_the_check_runs_outside_the_database_transaction(db):
    """A browser check takes seconds: other writers (the learner's answers) must not wait for it."""

    def verifier(course, name, record):
        with db.write() as con:  # would block if the tool's own write transaction were still open
            con.execute("SELECT 1")
        return PASSED

    assert data_of(add(db, verifier))["status"] == "published"


def test_a_check_that_crashes_is_a_failure_not_a_crash(db):
    def verifier(course, name, record):
        raise RuntimeError("browser exploded")

    data = data_of(add(db, verifier))
    assert data["verification"]["state"] == "failed" and "browser exploded" in data["verification"]["findings"][0]


def test_an_edit_is_checked_and_learners_keep_the_last_passing_revision_until_it_passes(db):
    browser = Browser(PASSED, failed(), PASSED)
    add(db, browser)
    broken = data_of(update(db, browser, set={"code": "throw new Error('boom');"}))
    assert (broken["rev"], broken["status"], broken["verification"]["state"]) == (2, "draft", "failed")
    assert live(db) == 1  # the older passing revision is still what learners get
    fixed = data_of(update(db, browser, set={"code": CODE + "// fixed"}))
    assert (fixed["rev"], fixed["status"]) == (3, "published")
    assert live(db) == 3


def test_an_edit_that_changes_nothing_is_not_checked_again(db):
    browser = Browser(PASSED)
    add(db, browser)
    data = data_of(update(db, browser, set={"title": "Doubler"}))
    assert data["changed"] is False and data["status"] == "published" and len(browser.asked) == 1


def test_an_edit_that_changes_nothing_still_reports_where_the_widget_stands(db):
    add(db, None)  # could not be checked
    data = data_of(update(db, None, set={"title": "Doubler"}))
    assert data["changed"] is False and data["status"] == "draft" and data["verification"]["state"] == "unverified"


def test_a_rollback_checks_the_content_it_brings_back(db):
    browser = Browser(PASSED, failed(), PASSED)
    add(db, browser)
    update(db, browser, set={"code": "throw new Error('boom');"})
    data = data_of(tool(db, "rollback_widget", widget_verifier=browser, course=COURSE, name="doubler", rev=1))
    assert (data["rev"], data["status"], data["verification"]["state"]) == (3, "published", "passed")
    assert browser.asked[-1][3] == CODE
    assert live(db) == 3  # the check belongs to the revision the rollback wrote, not the one it copied


def test_verify_widget_checks_the_newest_revision_again(db):
    add(db, None)
    browser = Browser(PASSED)
    data = data_of(tool(db, "verify_widget", widget_verifier=browser, course=COURSE, name="doubler"))
    assert (data["rev"], data["status"], data["verification"]["state"]) == (1, "published", "passed")
    assert live(db) == 1


def test_checking_a_revision_again_replaces_what_the_earlier_check_found(db):
    browser = Browser(failed(), PASSED, failed())
    add(db, browser)
    assert live(db) is None
    assert data_of(tool(db, "verify_widget", widget_verifier=browser, course=COURSE, name="doubler"))["status"] == "published"
    assert live(db) == 1 and get(db)["verification"]["findings"] == []
    again = data_of(tool(db, "verify_widget", widget_verifier=browser, course=COURSE, name="doubler"))
    assert again["status"] == "draft" and live(db) is None


def test_verify_widget_without_a_browser_says_so(db):
    add(db, None)
    data = data_of(tool(db, "verify_widget", course=COURSE, name="doubler"))
    assert data["verification"]["state"] == "unavailable" and data["status"] == "draft"


def test_verify_widget_refuses_a_widget_that_does_not_exist(db):
    result = tool(db, "verify_widget", widget_verifier=Browser(PASSED), course=COURSE, name="missing")
    assert result.is_error and "no custom widget" in text_of(result)


def test_what_the_check_found_is_shown_with_the_widget(db):
    add(db, Browser(failed("the widget threw on mount: boom")))
    shown = get(db)
    assert shown["verification"]["state"] == "failed" and shown["verification"]["findings"] == ["the widget threw on mount: boom"]
    assert shown["live_rev"] is None and shown["status"] == "draft"
    assert [(r["rev"], r["verification"]) for r in shown["revisions"]] == [(1, "failed")]


def test_the_list_says_which_widgets_are_live_and_which_revision_learners_get(db):
    browser = Browser(PASSED, PASSED, failed())
    add(db, browser)
    add(db, browser, name="other")
    update(db, browser, name="other", set={"title": "Other 2"})
    entries = {w["name"]: w for w in data_of(tool(db, "list_widgets", course=COURSE))["widgets"] if w["custom"]}
    assert (entries[ID]["status"], entries[ID]["rev"], entries[ID]["live_rev"]) == ("published", 1, 1)
    other = entries[f"custom:{COURSE}/other"]
    assert (other["status"], other["rev"], other["live_rev"]) == ("draft", 2, 1)


def test_a_revision_that_was_never_checked_has_no_verdict_in_the_history(db):
    add(db, None)
    assert [(r["rev"], r["verification"]) for r in get(db)["revisions"]] == [(1, None)]


def test_a_passing_revision_is_what_learners_get_while_a_newer_one_is_shown_as_the_current_one(db):
    browser = Browser(PASSED, failed("nope"))
    add(db, browser)
    update(db, browser, set={"title": "Doubler 2"})
    shown = get(db)
    assert (shown["rev"], shown["live_rev"], shown["status"], shown["verification"]["findings"]) == (2, 1, "draft", ["nope"])
    assert get(db, rev=1)["status"] == "published" and get(db, rev=1)["live_rev"] == 1


def test_verification_of_older_revisions_is_kept_in_the_history(db):
    browser = Browser(PASSED, failed())
    add(db, browser)
    update(db, browser, set={"title": "Doubler 2"})
    assert [(r["rev"], r["verification"]) for r in get(db)["revisions"]] == [(2, "failed"), (1, "passed")]


# -- what a card that uses a custom widget has to satisfy ---------------------------------------------------

def test_a_card_using_a_widget_that_has_not_passed_cannot_be_published_and_the_widget_is_named(db):
    add(db, Browser(failed()))
    create(db, card())
    held = publish(db, "t-slide")
    assert held["published"] == []
    [message] = errors_of(held, "t-slide")
    assert ID in message and "has not passed" in message and "failed" in message


def test_what_failed_is_in_the_message_the_card_is_held_back_with(db):
    add(db, Browser(failed("the widget threw on mount: boom", "the widget reported no readout")))
    create(db, card())
    [message] = errors_of(publish(db, "t-slide"), "t-slide")
    assert "the widget threw on mount: boom; the widget reported no readout" in message


def test_the_same_card_is_published_once_the_widget_passes(db):
    browser = Browser(failed(), PASSED)
    add(db, browser)
    create(db, card())
    assert publish(db, "t-slide")["published"] == []
    update(db, browser, set={"code": CODE + "// fixed"})
    assert publish(db, "t-slide")["published"] == ["t-slide"]


def test_a_widget_that_was_never_checked_holds_its_cards_back_too(db):
    add(db, None)
    create(db, card())
    [message] = errors_of(publish(db, "t-slide"), "t-slide")
    assert ID in message and "not been checked" in message


def test_the_fix_the_finding_offers_says_what_to_do(db):
    add(db, Browser(failed()))
    create(db, card())
    [entry] = publish(db, "t-slide")["held_back"]
    assert any("get_widget" in (e["fix"] or "") and "update_widget" in (e["fix"] or "") for e in entry["errors"])


def test_a_card_that_names_a_widget_the_course_does_not_have_is_held_back_and_told_which_exist(db):
    add(db, Browser(PASSED))
    create(db, card(name=f"custom:{COURSE}/nothing"))
    [message] = errors_of(publish(db, "t-slide"), "t-slide")
    assert "unknown custom widget" in message and f"custom:{COURSE}/nothing" in message and ID in message


def test_a_widgets_name_in_another_course_is_not_the_one_here(db):
    add(db, Browser(PASSED))
    create(db, card(name="custom:b-course/doubler"))
    assert "unknown custom widget" in errors_of(publish(db, "t-slide"), "t-slide")[0]


def test_the_cards_parameters_are_checked_against_the_widgets_schema(db):
    add(db, Browser(PASSED))
    data = create(db, card(params={"n": 0}), card("t-extra", params={"colour": "red"}))
    problems = {(f["card_id"], f["field"]) for f in data["findings"] if f["message"]}
    assert ("t-slide", "widget.params.n") in problems and ("t-extra", "widget.params") in problems


def test_a_try_it_target_must_name_a_readout_the_widget_reports(db):
    add(db, Browser(PASSED))
    data = create(db, helpers.try_it("t-slide", widget={"name": ID, "params": {"n": 2}}, target={"nonsense": {"gte": 1}}))
    [finding] = [f for f in data["findings"] if f["field"] == "target.nonsense"]
    assert "doubler" in finding["message"] and "doubled" in finding["message"]


def test_a_widget_that_passes_and_fits_lets_the_card_through(db):
    add(db, Browser(PASSED))
    data = create(db, card())
    assert data["findings"] == [] and publish(db, "t-slide")["published"] == ["t-slide"]


def test_an_edit_to_a_published_card_is_held_back_while_the_widgets_newest_revision_has_not_passed(db):
    browser = Browser(PASSED, failed())
    add(db, browser)
    create(db, card())
    publish(db, "t-slide")
    update(db, browser, set={"code": "throw new Error('boom');"})
    result = data_of(tool(db, "update_card", course=COURSE, card="t-slide", set={"title": "A new title"}))
    assert result["held_back"] is True and any(ID in f["message"] for f in result["findings"])
    shown = data_of(tool(db, "get_card", course=COURSE, card="t-slide"))
    assert shown["learner_sees"]["card"]["title"] != "A new title" and shown["card"]["title"] == "A new title"


def test_a_published_card_keeps_working_for_learners_while_the_widget_is_being_fixed(db):
    browser = Browser(PASSED, failed())
    add(db, browser)
    create(db, card())
    publish(db, "t-slide")
    update(db, browser, set={"code": "throw new Error('boom');"})
    assert live(db) == 1
    assert rows(db, "SELECT status FROM cards WHERE id = 't-slide'") == [{"status": "published"}]


def test_validate_reports_the_card_and_the_widget_together(db):
    add(db, Browser(failed()))
    create(db, card())
    result = data_of(tool(db, "validate", course=COURSE, card="t-slide"))
    assert result["ok"] is False
    assert any(f["card_id"] == "t-slide" and ID in f["message"] for f in result["findings"]), result


# -- who runs the check ------------------------------------------------------------------------------------------

def test_the_server_checks_widgets_in_a_real_browser_unless_it_is_given_another_check(tmp_path):
    from cardinal.server.app import create_app
    from cardinal.server.settings import Settings
    from cardinal.validation.walkthrough import verify_custom_widget

    assert create_app(Settings(data_dir=tmp_path / "a")).state.mcp.widget_verifier is verify_custom_widget
    other = Browser(PASSED)
    assert create_app(Settings(data_dir=tmp_path / "b"), widget_verifier=other).state.mcp.widget_verifier is other
    assert create_app(Settings(data_dir=tmp_path / "c"), widget_verifier=None).state.mcp.widget_verifier is None


def test_the_stdio_command_checks_widgets_in_a_real_browser(monkeypatch, tmp_path):
    from cardinal import cli
    from cardinal.validation.walkthrough import verify_custom_widget

    seen = {}
    monkeypatch.setattr("cardinal.mcp_server.run_stdio", lambda db, **kw: seen.update(kw))
    assert cli.main(["mcp", "--data-dir", str(tmp_path)]) == 0
    assert seen["widget_verifier"] is verify_custom_widget
