"""Reaching a try-it goal must not move the widget the learner is working on.

The player confirms a reached goal with a line of text. When that line was added to the goal box at
the top of the card it could wrap, make the box taller and push the widget down in the middle of a
drag. The confirmation now lives in a status line under the widget, where appearing can only push
content below it.
"""

from __future__ import annotations

import pytest
from test_import_solutions import open_lesson

REL = "probability/joint-sums-and-limits.json"
CARD = "two-variables-at-once-uncorrelated-yet-dependent"  # the slice goes above 0.85 near the top of its canvas
# Wide to narrow, so the goal line wraps in some and not in others.
WIDTHS = [1280, 900, 700, 520, 420, 320]


def box(page, selector) -> dict:
    found = page.locator(selector).first.bounding_box()
    return {k: round(found[k], 2) for k in ("x", "y", "width", "height")}


def layout(page) -> dict:
    """Everything that must hold still: the goal box, where the widget starts, and its canvas.

    The widget's own height is left out on purpose. Its readout line changes with every pointer move
    (numbers one moment, a dash the next) and can wrap differently, so the widget grows or shrinks below
    its canvas whether or not the goal is reached. That moves nothing above the canvas.
    """
    host = box(page, ".widget")
    return {"goal": box(page, "#goal"), "widget_top": {k: host[k] for k in ("x", "y", "width")}, "canvas": box(page, ".widget canvas")}


def open_card(page, site):
    open_lesson(page, site, REL)
    assert page.evaluate("(id) => window.__cardinal.player.goToCard(id)", CARD)
    page.wait_for_selector(".widget canvas")
    page.wait_for_timeout(150)


@pytest.mark.parametrize("width", WIDTHS)
def test_reaching_the_goal_does_not_move_the_widget_or_the_goal_box(new_page, site, width):
    page = new_page(viewport={"width": width, "height": 2200})
    open_card(page, site)
    assert "hit" not in page.locator("#goal").get_attribute("class")
    before = layout(page)
    canvas = before["canvas"]
    page.mouse.click(canvas["x"] + canvas["width"] / 2, canvas["y"] + 8)  # the top of the slicer
    assert page.evaluate("window.__cardinal.player.targetReached") is True
    assert "hit" in page.locator("#goal").get_attribute("class")
    assert layout(page) == before, "the goal box and the widget stay exactly where they were"


@pytest.mark.parametrize("width", WIDTHS)
def test_the_confirmation_appears_under_the_widget_and_is_announced(new_page, site, width):
    page = new_page(viewport={"width": width, "height": 2200})
    open_card(page, site)
    status = page.locator("#reached")
    assert status.get_attribute("role") == "status", "an existing live region, so a screen reader announces the text"
    assert status.inner_text().strip() == "" and status.bounding_box()["height"] == 0, "no space is reserved before the goal"
    canvas = layout(page)["canvas"]
    page.mouse.click(canvas["x"] + canvas["width"] / 2, canvas["y"] + 8)
    assert status.is_visible() and "got there" in status.inner_text()
    host = box(page, ".widget")
    assert status.bounding_box()["y"] >= host["y"] + host["height"] - 1, "below the widget, not above or over it"


def test_the_confirmation_is_given_once_and_cleared_with_the_card(new_page, site):
    page = new_page(viewport={"width": 1280, "height": 1200})
    open_card(page, site)
    canvas = layout(page)["canvas"]
    for dy in (8, 12, 6):  # several readouts that all meet the target
        page.mouse.click(canvas["x"] + canvas["width"] / 2, canvas["y"] + dy)
    assert page.locator("#reached").inner_text().count("got there") == 1
    page.evaluate("(id) => window.__cardinal.player.goToCard(id)", "two-variables-at-once-slice-the-density")
    page.wait_for_selector(".widget canvas")
    assert page.locator("#reached").count() == 1 and page.locator("#reached").inner_text().strip() == ""
