"""Task 6.2: every imported try-it card can be solved, through the player, by the controls its widget offers.

The prototype's `check` functions were translated by hand into readout targets (tools/import_prototype.py,
TARGETS). This drives each card's widget the way a learner would (sliders, buttons, arrow keys) and
expects the card's goal to be reached, so a target that no control can reach, or that is already met on
arrival, is caught.
"""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import quote

import pytest

ROOT = Path(__file__).resolve().parents[2]
LESSONS = ROOT / "web" / "lessons"

SET_RANGE = """([i, v]) => {
  const el = document.querySelectorAll('.widget input[type=range]')[i];
  el.value = String(v);
  el.dispatchEvent(new Event('input', { bubbles: true }));
  el.dispatchEvent(new Event('change', { bubbles: true }));
}"""
REVEALED = "document.querySelector('#reveal') && !document.querySelector('#reveal').hidden"
CURSOR = '.widget [aria-label^="Cursor position"]'
SLICE = '.widget [aria-label^="Slice height"]'
POINT = '.widget [aria-label^="Selected point"]'

# card id -> what a learner does. ("range", n, value): set the nth slider. ("click", text): press a button.
# ("keys", selector, key, presses): focus a control and press a key. ("seek", selector, key, most): press a
# key until the goal is reached. ("rows", n): click table rows. ("balance",): guess, read the true mean, guess again.
SOLUTIONS = {
    # Seeing distributions
    "reading-a-distribution-bars-are-probabilities": [("range", 0, 0.9)],
    "reading-a-distribution-match-a-bar-to-its-jump": [("keys", CURSOR, "ArrowRight", 2)],
    "reading-a-distribution-densities-can-go-above-1": [("range", 0, 2)],
    "mean-and-variance-balance-it": [("balance",)],
    "mean-and-variance-see-where-the-variance-comes-from": [("range", 0, 0.5)],
    "discrete-families-bernoulli-variance": [("range", 0, 0.2)],
    "discrete-families-aim-the-mean": [("range", 0, 15), ("range", 1, 0.4)],
    "discrete-families-a-quiet-week": [("range", 0, 3)],
    "discrete-families-average-wait": [("range", 0, 0.25)],
    "discrete-families-waiting-for-r-successes": [("range", 0, 3)],
    "discrete-families-sampling-without-replacement": [("range", 0, 20)],
    "continuous-families-spread-depends-on-length-only": [("range", 0, -1), ("range", 1, 5)],
    "continuous-families-the-97-5th-percentile": [("seek", CURSOR, "ArrowRight", 60)],
    "continuous-families-why-the-12": [("click", "Continuity correction"), ("click", "Continuity correction")],
    "continuous-families-mean-wait": [("range", 0, 0.5)],
    "continuous-families-sums-of-waits-look-normal": [("range", 0, 10)],
    "continuous-families-shape-a-proportion": [("range", 0, 6), ("range", 1, 2)],
    # Joint, sums and limits
    "two-variables-at-once-rows-tell-different-stories": [("rows", 0), ("rows", 1)],
    "two-variables-at-once-slice-the-density": [("keys", SLICE, "Shift+ArrowUp", 6), ("keys", SLICE, "Shift+ArrowDown", 12)],
    "two-variables-at-once-collapse-then-balance": [("click", "2 · Collapse"), ("click", "3 · Balance")],
    "two-variables-at-once-a-formula-that-factors-a-support-that": [("seek", SLICE, "ArrowUp", 100)],
    "two-variables-at-once-uncorrelated-yet-dependent": [("seek", SLICE, "ArrowUp", 100)],
    "conditional-read-off-e-x-y-y": [("seek", SLICE, "ArrowUp", 150)],
    "conditional-regression-line-of-a-bivariate-normal": [("range", 0, 0.8)],
    "sums-convolution-two-uniforms-make-a-triangle": [("range", 0, 1)],
    "sums-convolution-a-trapezoid": [("range", 0, -1)],
    "sums-convolution-exp-exp": [("range", 0, 1)],
    "covariance-and-signed-votes": [("click", "Y = X²")],
    "total-variance-the-train-example": [("range", 0, 6), ("range", 1, 2)],
    "moment-generating-watch-the-central-limit-theorem-work": [("click", "very skewed"), ("range", 0, 100)],
    # Conditioning, layer by layer
    "the-tower-property-weights-pull-the-average": [("range", 0, 0.8)],
    "the-tower-property-build-e-xy-step-by-step": [("click", "2 · Freeze"), ("range", 0, 0.5), ("click", "3 · Average")],
    "within-and-between-kill-the-between-part": [("range", 0, 10), ("range", 1, 10), ("range", 2, 10)],
    "within-and-between-kill-the-within-part": [("range", 0, 0), ("range", 1, 0), ("range", 2, 0)],
    # Regression you can push
    "leverage-and-influence-high-leverage-alone-isn-t-influence": [("seek", POINT, "ArrowDown", 150)],
    "leverage-and-influence-an-outlier-that-doesn-t-matter": [("seek", POINT, "ArrowUp", 150)],
    "extra-sums-of-squares-overlapping-predictors": [("range", 0, 0.97)],
    "anova-and-ancova-make-it-additive": [("seek", '.widget circle[aria-label^="A2 at B3"]', "ArrowDown", 200)],
    "anova-and-ancova-raw-means-point-the-wrong-way": [("range", 0, 0.5), ("range", 1, 1)],  # raw gap -2.25, adjusted +0.44
    "logistic-and-nonlinear-where-does-a-step-matter-most": [("range", 0, 7)],  # the logit is 0 here, so pi = 1/2
}


def lessons():
    for rel in json.loads((LESSONS / "index.json").read_text(encoding="utf-8"))["lessons"]:
        data = json.loads((LESSONS / rel).read_text(encoding="utf-8"))
        for ch in data["chapters"]:
            for card in ch["cards"]:
                if card["type"] == "try-it":
                    yield rel, card["id"]


ALL = list(lessons())


def test_every_try_it_card_has_a_solution():
    assert sorted(i for _r, i in ALL) == sorted(SOLUTIONS)


def open_lesson(page, site, rel):
    page.goto(f"{site}/web/index.html?test=1#/file/{quote('/web/lessons/' + rel, safe='')}")
    page.wait_for_function("window.__cardinal && window.__cardinal.player")


def press(page, selector, key, times):
    page.locator(selector).first.focus()
    for _ in range(times):
        page.keyboard.press(key)


def revealed(page):
    return page.evaluate(REVEALED)


def run(page, step):
    kind = step[0]
    if kind == "range":
        page.evaluate(SET_RANGE, [step[1], step[2]])
    elif kind == "click":
        page.locator(".widget button", has_text=step[1]).first.click()
    elif kind == "rows":
        page.locator(".widget tr[tabindex]").nth(step[1]).click()
    elif kind == "keys":
        press(page, step[1], step[2], step[3])
    elif kind == "seek":
        _k, selector, key, most = step
        page.locator(selector).first.focus()
        for _ in range(most):
            if revealed(page):
                return
            page.keyboard.press(key)
    elif kind == "balance":
        # A first, wrong guess shows where the true mean is; five "New shape" presses come back to the same
        # shape, and the second guess goes there.
        box = page.locator(".widget svg").first.bounding_box()
        page.mouse.click(box["x"] + box["width"] / 2, box["y"] + 60)
        page.locator("#gChk").click()
        mean_x = float(page.evaluate("document.querySelector('.widget svg line[style*=amber]').getAttribute('x1')"))
        for _ in range(5):
            page.locator("#gNew").click()
        page.mouse.click(box["x"] + mean_x, box["y"] + 60)
        page.locator("#gChk").click()
    else:  # pragma: no cover
        raise AssertionError(step)


@pytest.mark.parametrize("rel,card_id", ALL, ids=[i for _r, i in ALL])
def test_the_goal_is_not_met_on_arrival_and_can_be_reached(new_page, site, rel, card_id):
    page = new_page()
    open_lesson(page, site, rel)
    assert page.evaluate("(id) => window.__cardinal.player.goToCard(id)", card_id)
    page.wait_for_selector(".widget .read, .widget svg, .widget canvas, .widget table, .widget input, .widget button")
    page.wait_for_timeout(150)
    assert not revealed(page), "the goal must not be met before the learner does anything"
    for step in SOLUTIONS[card_id]:
        run(page, step)
    assert revealed(page), f"the goal was not reached by {SOLUTIONS[card_id]}"
    assert page.errors == []
