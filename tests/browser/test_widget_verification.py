"""Task 7.3: a custom widget is run in the real player, in a headless browser, before cards that use it can be published."""

from __future__ import annotations

import json
import subprocess
import sys
import time

import pytest

import helpers
from authoringkit import COURSE, LESSON, lesson_doc
from cardinal.server.db import Database
from cardinal.validation import walkthrough
from cardinal.validation.walkthrough import verify_custom_widget
from mcpkit import data_of, text_of, tool

GOOD = """
const out = document.createElement('output');
root.append(out);
onParams((p) => { out.textContent = String(p.n); readout({ n: p.n, doubled: 2 * p.n }); });
"""
SCHEMA = {"type": "object", "additionalProperties": False, "properties": {"n": {"type": "integer", "default": 3}}}
READOUTS = [{"name": "n", "note": "the parameter"}, {"name": "doubled", "note": "twice n"}]
NAME = "doubler"
ID = f"custom:{COURSE}/{NAME}"


def record(code=GOOD, params=SCHEMA, readouts=READOUTS, rev=1):
    return {"widget": ID, "rev": rev, "title": "Doubler", "code": code, "params": params, "readouts": readouts, "height": 200}


def verify(**kw):
    return verify_custom_widget(COURSE, NAME, record(**kw))


def says(result, text):
    return any(text in f for f in result.findings)


# -- the check itself ----------------------------------------------------------------------------------------

def test_a_widget_that_mounts_and_reports_a_declared_readout_passes():
    result = verify()
    assert (result.state, result.findings) == ("passed", ())


def test_a_widget_that_throws_while_starting_fails_and_says_what_it_threw():
    result = verify(code="throw new Error('boom on mount');")
    assert result.state == "failed" and result.findings[0].startswith("widget failed to load or mount:") and says(result, "boom on mount")


def test_a_widget_with_a_syntax_error_fails():
    result = verify(code="const = ;")
    assert result.state == "failed" and result.findings


def test_a_widget_that_throws_after_it_started_fails():
    result = verify(code="onParams((p) => { readout({ n: 1 }); throw new Error('late boom'); });")
    assert result.state == "failed" and says(result, "late boom")


def test_a_widget_that_reports_nothing_fails_because_a_card_cannot_use_it():
    result = verify(code="root.append(document.createElement('p'));")
    assert result.state == "failed" and result.findings[0].startswith("the widget reported no readout")


def test_a_widget_that_never_finishes_starting_fails_instead_of_hanging_the_check():
    result = verify(code="readout({ n: 1 }); while (true) {}")
    assert result.state == "failed" and says(result, "no readout")


def test_a_check_that_outlives_its_time_limit_is_stopped_and_fails_the_widget(monkeypatch):
    # In a browser that runs a sandboxed frame in the page's own process (the headless shell), a looping widget
    # freezes the page, so no wait inside it can ever end the check: only a clock outside the page can.
    monkeypatch.setattr(walkthrough, "CHECK_DEADLINE", 3, raising=False)
    started = time.monotonic()
    result = verify(code="readout({ n: 1 }); while (true) {}")
    assert result.state == "failed" and says(result, "did not finish within 3 s")
    assert time.monotonic() - started < 20


def test_a_widget_that_reports_only_names_it_did_not_declare_fails():
    result = verify(code="readout({ surprise: 1 });")
    assert result.state == "failed" and says(result, "no readout")


def test_a_widget_that_reaches_for_the_network_fails_and_says_which_rule_stopped_it():
    result = verify(code="fetch('https://example.invalid/x').catch(() => {}); readout({ n: 1 });")
    assert result.state == "failed" and says(result, "connect-src")
    assert result.findings[0].startswith("the widget's sandbox refused something (")  # a refusal is not a failure to load


def test_a_widget_that_reports_first_and_reaches_for_the_network_a_moment_later_still_fails():
    code = "readout({ n: 1 }); setTimeout(() => fetch('https://example.invalid/late').catch(() => {}), 120);"
    result = verify(code=code)
    assert result.state == "failed" and says(result, "connect-src")


def test_a_widget_that_takes_a_moment_to_report_is_waited_for():
    result = verify(code="setTimeout(() => readout({ n: 1 }), 900);")
    assert (result.state, result.findings) == ("passed", ())


def test_a_widget_that_loads_an_image_fails():
    result = verify(code="const i = new Image(); i.src = 'https://example.invalid/i.png'; root.append(i); readout({ n: 1 });")
    assert result.state == "failed" and says(result, "sandbox")


def test_a_widget_that_navigates_its_own_frame_away_before_it_reports_fails():
    result = verify(code="location.href = 'https://example.invalid/away';")
    assert result.state == "failed" and result.findings


def test_the_card_the_check_runs_uses_the_schemas_defaults_for_the_params():
    """The synthetic card gives no params, so the widget sees the defaults; here n=3 is what makes the readout finite."""
    code = "onParams((p) => { if (p.n !== 3) throw new Error('got ' + p.n); readout({ n: p.n, doubled: 6 }); });"
    assert verify(code=code).state == "passed"


def test_a_check_runs_even_where_the_calling_thread_already_runs_a_playwright(playwright_instance):
    """Playwright's sync API refuses to start twice on one thread, so the check keeps to a thread of its own."""
    assert verify().state == "passed"


def test_without_a_usable_chromium_the_check_says_it_is_unavailable_not_failed(monkeypatch):
    monkeypatch.setenv("CARDINAL_CHROMIUM", "/nonexistent/chromium")
    result = verify()
    assert result.state == "unavailable" and "chromium" in result.message.lower()


# -- through the tools, with the real check ------------------------------------------------------------------------

@pytest.fixture
def db(tmp_path):
    from authoringkit import pub, put

    database = Database(tmp_path / "data")
    database.prepare()
    put(database, lesson_doc(("ch-one", [pub(helpers.concept("c-one"))])))
    return database


def widget_args(code):
    return dict(course=COURSE, name=NAME, title="Doubler", description="Shows n and twice n.", code=code,
                params=SCHEMA, readouts=READOUTS)


def card():
    return helpers.try_it("t-slide", widget={"name": ID, "params": {"n": 4}}, target={"doubled": {"gte": 2}})


def test_a_broken_widget_holds_its_cards_back_until_it_is_fixed_and_the_validation_names_the_widget(db):
    added = data_of(tool(db, "add_widget", widget_verifier=verify_custom_widget, **widget_args("throw new Error('boom on mount');")))
    assert (added["status"], added["verification"]["state"]) == ("draft", "failed")
    assert any("boom on mount" in f for f in added["verification"]["findings"])

    created = tool(db, "create_cards", course=COURSE, lesson=LESSON, chapter="ch-one", cards=[card()])
    assert not created.is_error, text_of(created)
    held = data_of(tool(db, "publish", course=COURSE, cards=["t-slide"]))
    assert held["published"] == []
    [entry] = held["held_back"]
    assert any(ID in e["message"] and "boom on mount" in e["message"] for e in entry["errors"]), entry

    fixed = data_of(tool(
        db, "update_widget", widget_verifier=verify_custom_widget, course=COURSE, name=NAME,
        replace=[{"field": "code", "old": "throw new Error('boom on mount');", "new": GOOD}],
    ))
    assert (fixed["status"], fixed["verification"]["state"]) == ("published", "passed")
    assert data_of(tool(db, "publish", course=COURSE, cards=["t-slide"]))["published"] == ["t-slide"]


# -- the command line, which has no server to hold the widget -----------------------------------------------------

def test_the_command_line_walk_leaves_a_custom_widget_to_the_server_and_says_so(tmp_path):
    doc = lesson_doc(("ch-one", [helpers.concept("c-one"), helpers.try_it("t-slide", widget={"name": ID, "params": {}},
                                                                          target={"doubled": {"gte": 2}})]))
    path = tmp_path / "lesson.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    run = subprocess.run([sys.executable, "-m", "cardinal.cli", "validate", str(path), "--walkthrough", "--format", "json"],
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    findings = json.loads(run.stdout)
    [note] = [f for f in findings if f["card_id"] == "t-slide" and ID in f["message"]]
    assert note["severity"] == "warning" and "server" in note["message"]
    assert not [f for f in findings if f["severity"] == "error"], findings


def test_the_command_line_walk_still_walks_every_other_card(tmp_path):
    bad = helpers.drill("q-bad", correct=0, options=[{"text": "A", "misconception": "slip"}, {"text": "B"}])
    doc = lesson_doc(("ch-one", [helpers.try_it("t-slide", widget={"name": ID, "params": {}}), bad]))
    path = tmp_path / "lesson.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    run = subprocess.run([sys.executable, "-m", "cardinal.cli", "validate", str(path), "--walkthrough", "--format", "json"],
                         capture_output=True, text=True, timeout=120)
    findings = json.loads(run.stdout)
    assert any(f["card_id"] == "q-bad" and f["severity"] == "error" for f in findings), findings
    assert not any(f["card_id"] == "t-slide" and f["severity"] == "error" for f in findings), findings


# -- a lesson with several custom widgets ------------------------------------------------------------------------

def test_each_card_is_judged_on_its_own_readout_not_on_the_one_before():
    from cardinal.validation.walkthrough import walk_in_browser

    def record_for(name, code):
        return {**record(code=code), "widget": f"custom:{COURSE}/{name}"}

    cards = [helpers.try_it(f"t-{n}", widget={"name": f"custom:{COURSE}/{n}", "params": {}}) for n in ("loud", "silent")]
    custom = {f"custom:{COURSE}/loud": record_for("loud", GOOD), f"custom:{COURSE}/silent": record_for("silent", "root.append(document.createElement('p'));")}
    findings = walk_in_browser(lesson_doc(("ch-one", cards)), custom)
    assert {f.card_id for f in findings if f.severity == "error"} == {"t-silent"}
    assert "no readout" in findings[0].message


def test_the_command_line_walk_walks_a_promoted_widget_as_the_library_widget_and_holds_back_only_the_rest(monkeypatch):
    """Card one names a custom widget the test library has promoted; card two names one it has not."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    monkeypatch.setenv("CARDINAL_WIDGETS_DIR", str(root / "tests" / "browser" / "widgets"))
    run = subprocess.run([sys.executable, "-m", "cardinal.cli", "validate", str(root / "tests" / "fixtures" / "player" / "promoted.json"),
                          "--walkthrough", "--format", "json"], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stdout + run.stderr
    findings = json.loads(run.stdout)
    assert [(f["card_id"], f["severity"]) for f in findings] == [("unpromoted-poke", "warning")], findings
