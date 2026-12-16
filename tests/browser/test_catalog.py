"""Task 4.2/4.3: the widget catalog. Every widget mounts with its defaults, reports a readout
that its schema declares, makes no request outside the app's origin, and moves from the keyboard."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import open_lesson

ROOT = Path(__file__).resolve().parents[2]
WIDGETS = ROOT / "web" / "widgets"
NAMES = sorted(p.stem for p in WIDGETS.glob("*.js") if not p.name.startswith("_"))
HOST = "/web/js/widget-host.js"
BASE = "/web/widgets/"

MOUNT = """async ([host, base, name, params]) => {
  const { mountWidget } = await import(host);
  document.querySelectorAll('#catalog').forEach((e) => e.remove());
  const el = document.createElement('div');
  el.id = 'catalog';
  el.className = 'widget';
  el.style.cssText = 'position:fixed;top:0;left:0;width:380px;z-index:20;background:var(--bg);overflow:auto;max-height:90vh';
  document.body.append(el);
  window.__r = [];
  window.__e = [];
  await mountWidget(el, { name, params }, { base, onReadout: (r) => window.__r.push(r), onError: (e) => window.__e.push(String(e)) });
  return { errors: window.__e, readouts: window.__r.length, html: el.innerHTML.length };
}"""


def mount(page, name, params=None):
    return page.evaluate(MOUNT, [HOST, BASE, name, params or {}])


def readout(page):
    return page.evaluate("window.__r.at(-1)")


@pytest.fixture
def stage(new_page, site):
    page = new_page()
    page.requests = []
    page.on("request", lambda r: page.requests.append(r.url))
    open_lesson(page, site)
    return page


def test_catalog_is_not_empty():
    assert len(NAMES) >= 18


@pytest.mark.parametrize("name", NAMES)
def test_widget_mounts_with_defaults_and_reports_a_declared_readout(stage, name):
    schema = json.loads((WIDGETS / f"{name}.schema.json").read_text())
    result = mount(stage, name)
    assert result["errors"] == [], result
    assert result["readouts"] >= 1, "a widget reports its readout on mount"
    assert stage.errors == []
    got = readout(stage)
    assert got, f"{name} reported an empty readout"
    assert set(got) <= set(schema["x-readouts"]), sorted(set(got) - set(schema["x-readouts"]))
    drawn = stage.evaluate("document.querySelectorAll('#catalog svg, #catalog canvas, #catalog table, #catalog .read').length")
    assert drawn >= 1, "something is drawn"


def test_widgets_make_no_request_outside_the_app_origin(stage, site):
    for name in NAMES:
        mount(stage, name)
    outside = [u for u in stage.requests if not u.startswith(site) and not u.startswith("data:")]
    assert outside == []


# ---- keyboard ------------------------------------------------------------------------------------


def test_distribution_cursor_moves_with_arrow_keys(stage):
    mount(stage, "distribution-explorer", {"family": "binomial", "values": {"n": 6, "p": 0.5}, "panels": ["pmf", "cdf"], "cursor": 1})
    assert readout(stage)["cursor"] == 1
    stage.focus("#catalog svg")
    stage.keyboard.press("ArrowRight")
    assert readout(stage)["cursor"] == 2
    stage.keyboard.press("ArrowLeft")
    stage.keyboard.press("ArrowLeft")
    assert readout(stage)["cursor"] == 0
    assert stage.evaluate("location.hash").startswith("#/file"), "the card did not change"


def test_slider_readout_follows_the_keyboard(stage):
    mount(stage, "distribution-explorer", {"family": "binomial", "values": {"n": 6, "p": 0.5}, "sliders": ["p"]})
    before = readout(stage)["p"]
    stage.focus("#catalog input[type=range]")
    stage.keyboard.press("ArrowRight")
    assert readout(stage)["p"] == pytest.approx(before + 0.01)


def test_balance_fulcrum_moves_with_arrow_keys(stage):
    mount(stage, "balance-game")
    assert "guess" not in readout(stage)
    stage.focus("#catalog svg")
    stage.keyboard.press("ArrowRight")
    first = readout(stage)["guess"]
    stage.keyboard.press("ArrowRight")
    assert readout(stage)["guess"] > first
    stage.click("#gChk")
    assert readout(stage)["checked"] == 1


def test_joint_slice_moves_with_arrow_keys(stage):
    mount(stage, "joint-slicer", {"shape": "x-plus-y", "slice": 0.5})
    y0 = readout(stage)["y"]
    stage.focus("#catalog canvas")
    stage.keyboard.press("ArrowUp")
    assert readout(stage)["y"] > y0
    stage.keyboard.press("Shift+ArrowDown")
    assert readout(stage)["y"] < y0


def test_regression_point_moves_with_arrow_keys(stage):
    mount(stage, "leverage-influence", {"point": 11, "start": [16, 18.68]})
    before = readout(stage)
    assert before["x"] == pytest.approx(16) and before["y"] == pytest.approx(18.68)
    assert before["cooks_vs_cutoff"] < 1
    stage.focus("#ds")
    stage.keyboard.press("ArrowDown")
    stage.keyboard.press("ArrowLeft")
    after = readout(stage)
    assert after["y"] == pytest.approx(18.68 - 0.5)
    assert after["x"] == pytest.approx(16 - 0.2)
    assert after["slope"] != before["slope"], "the fitted slope follows the point"
    for _ in range(14):
        stage.keyboard.press("ArrowDown")
    assert readout(stage)["cooks_vs_cutoff"] > 1


def test_anova_dot_moves_with_arrow_keys(stage):
    mount(stage, "anova-means")
    before = readout(stage)
    stage.focus('circle[data-i="1"][data-j="2"]')
    stage.keyboard.press("ArrowDown")
    stage.keyboard.press("ArrowDown")
    after = readout(stage)
    assert after["gap_b3"] == pytest.approx(before["gap_b3"] - 1)
    assert stage.evaluate("document.activeElement.dataset.j") == "2", "focus stays on the dot"


def test_table_rows_are_keyboard_operable(stage):
    mount(stage, "joint-table")
    assert readout(stage)["selected"] == -1
    stage.focus('tr[data-r="0"]')
    stage.keyboard.press("Enter")
    got = readout(stage)
    assert got["selected"] == 0 and got["seen_row_0"] == 1
    assert stage.evaluate("document.activeElement.dataset.r") == "0"


def test_step_buttons_and_sliders_work_without_a_pointer(stage):
    mount(stage, "tower-pull-out")
    stage.focus('[data-s="2"]')
    stage.keyboard.press("Enter")
    assert readout(stage)["stage"] == 2
    stage.focus("#py")
    stage.keyboard.press("ArrowRight")
    got = readout(stage)
    assert got["moved"] == 1 and got["seen_2"] == 1


# Every widget that has a control answers the keyboard: the first control is focused and operated with the
# keys that belong to it, and the widget reports a new readout.
KEYBOARD_PARAMS = {
    "distribution-explorer": {"family": "binomial", "sliders": ["p"]},
    "conditioning-groups": {"controls": ["means"]},
}
NO_CONTROLS = {"mixed-cdf"}
FIRST_CONTROL = "#catalog input[type=range], #catalog [tabindex='0'], #catalog button"


@pytest.mark.parametrize("name", [n for n in NAMES if n not in NO_CONTROLS])
def test_every_widget_answers_the_keyboard(stage, name):
    mount(stage, name, KEYBOARD_PARAMS.get(name))
    count = stage.evaluate("window.__r.length")
    tag = stage.evaluate(
        """(sel) => { const c = document.querySelector(sel); c.focus();
                      return c.matches('input') ? 'range' : c.matches('button, tr') ? 'press' : 'drag'; }""",
        FIRST_CONTROL,
    )
    assert stage.evaluate("document.activeElement !== document.body"), "the control takes focus"
    for key in ("Enter",) if tag == "press" else ("ArrowRight", "ArrowUp"):   # a dot or point answers one axis
        stage.keyboard.press(key)
    assert stage.evaluate("window.__r.length") > count, f"{name}: no new readout after a key"
    assert stage.errors == []
