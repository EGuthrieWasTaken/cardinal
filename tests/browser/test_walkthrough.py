"""Task 5.1: the render walk-through (`cardinal validate --walkthrough`)."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from cardinal import content
from cardinal.validation import Finding
from helpers import ROOT, concept, lesson, mc, numeric, try_it, where

WIDGETS = ROOT / "tests" / "browser" / "widgets"


@pytest.fixture(autouse=True)
def _real_widgets(monkeypatch):
    monkeypatch.setenv("CARDINAL_WIDGETS_DIR", str(WIDGETS))


_RUN = """
import json, sys
from cardinal.validation.walkthrough import walk_path
print(json.dumps([f.to_dict() for f in walk_path(sys.argv[1])]))
"""


def walk_file(path):
    """Run the walk-through in its own process (Playwright's sync API cannot nest)."""
    r = subprocess.run([sys.executable, "-c", _RUN, str(path)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return [Finding(**{k: v for k, v in d.items()}) for d in json.loads(r.stdout)]


def walk(tmp_path, *cards):
    p = tmp_path / "lesson.json"
    content.write_lesson(p, lesson(*cards))
    return walk_file(p)


def test_a_clean_lesson_has_no_findings():
    assert walk_file(ROOT / "tests" / "fixtures" / "player" / "main.json") == []


def test_a_card_whose_stored_answer_grades_wrong_is_reported(tmp_path):
    # Options were reordered by hand: `correct` now points at an option tagged as a misconception.
    bad = mc("q-reordered", options=[{"text": "wrong", "misconception": "plug-in-mean"}, {"text": "right"}], correct=0)
    f = where(walk(tmp_path, bad), card_id="q-reordered")
    assert f and f[0].severity == "error" and f[0].field == "correct"
    assert "does not grade its own answer as correct" in f[0].message and "plug-in-mean" in f[0].message


def test_quiz_cards_are_walked_in_the_quiz(tmp_path):
    ok = mc("q-quiz-ok", tags=["quiz"])
    bad = mc("q-quiz-bad", tags=["quiz"], options=[{"text": "wrong", "misconception": "plug-in-mean"}, {"text": "right"}], correct=0)
    found = walk(tmp_path, ok, bad)
    assert where(found, card_id="q-quiz-ok") == []
    f = where(found, card_id="q-quiz-bad")
    assert f and f[0].field == "correct" and "plug-in-mean" in f[0].message


def test_a_stored_index_that_matches_no_option_is_reported(tmp_path):
    f = where(walk(tmp_path, mc("q-oob", correct=4)), card_id="q-oob")
    assert f and "matches none" in f[0].message


def test_tex_that_fails_to_render_names_the_card_and_field(tmp_path):
    # `\foo` is balanced, so the static check passes; only the real renderer knows it is undefined.
    f = where(walk(tmp_path, concept("c-foo", body=r"An unknown command \(\foo{x}\) here.")), card_id="c-foo")
    assert f and f[0].field == "body" and "failed to render" in f[0].message and r"\foo" in f[0].message


def test_tex_in_options_and_explanations_is_rendered_too(tmp_path):
    q = mc("q-tex", options=[{"text": r"\(\nope\)"}, {"text": "fine"}], explanation=r"Because \(\alsonope\).")
    f = where(walk(tmp_path, q), card_id="q-tex")
    fields = {x.field for x in f}
    assert "options[0].text" in fields and "explanation" in fields


def test_drafts_are_walked_too(tmp_path):
    c = concept("c-draft", status="draft", body=r"\(\foo\)")
    assert where(walk(tmp_path, c), card_id="c-draft")


def test_a_widget_that_fails_to_load_is_reported(tmp_path):
    t = try_it("t-missing", widget={"name": "no-such-widget", "params": {}})
    f = where(walk(tmp_path, t), card_id="t-missing", field="widget")
    assert f and f[0].severity == "error"


def test_numeric_and_widget_cards_pass(tmp_path):
    assert walk(tmp_path, numeric("q-n"), try_it("t-ok", widget={"name": "test-widget", "params": {"n": 4}})) == []


def test_catalog_widgets_that_import_the_players_modules_mount_in_the_walkthrough(tmp_path, monkeypatch):
    # The shipped widgets share `_lib.js`, which imports `../js/text.js` from the player.
    monkeypatch.setenv("CARDINAL_WIDGETS_DIR", str(ROOT / "web" / "widgets"))
    cards = [try_it(f"t-{n}", widget={"name": n, "params": {}}) for n in ("distribution-explorer", "leverage-influence")]
    assert walk(tmp_path, *cards) == []


def test_cli_walkthrough_adds_findings_and_sets_the_exit_code(tmp_path):
    p = tmp_path / "l.json"
    content.write_lesson(p, lesson(concept("c-foo", body=r"\(\foo\)")))
    r = subprocess.run([sys.executable, "-m", "cardinal.cli", "validate", str(p), "--walkthrough", "--format", "json"],
                       capture_output=True, text=True, env={**__import__("os").environ, "CARDINAL_WIDGETS_DIR": str(WIDGETS)})
    findings = json.loads(r.stdout)
    assert r.returncode == 1
    assert any("failed to render" in f["message"] for f in findings)


def test_the_catalog_file_is_not_treated_as_a_lesson(tmp_path):
    from cardinal.validation import validate_path
    content.write_lesson(tmp_path / "a.json", lesson(concept()))
    (tmp_path / "index.json").write_text(json.dumps({"lessons": ["a.json"]}), encoding="utf-8")
    assert validate_path(tmp_path).findings == []
