"""Task 7.4: a card that named a custom widget keeps working, unedited, once the widget is promoted into the library.

The test library (`tests/browser/widgets/`) has a row in its `aliases.json` that maps
`custom:demo-course/promoted-slider` to its `test-widget`; the lesson's second card names a custom widget with no row.
"""

from __future__ import annotations

from conftest import LAPTOP, lesson_url


def open_card(page, site, card):
    page.goto(lesson_url(site, "promoted"))
    page.wait_for_selector(".card-inner")
    if card != "promoted-poke":
        page.evaluate("(id) => window.__cardinal.player.goToCard(id)", card)
    return page


def test_a_promoted_widget_renders_as_the_library_widget_and_the_card_still_reaches_its_target(new_page, site):
    page = new_page(**LAPTOP)
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    open_card(page, site, "promoted-poke")

    page.wait_for_selector("#tw-slider")  # the library widget's own control, in the page and not in a sandboxed frame
    assert page.locator(".widget iframe").count() == 0
    assert page.locator("[data-widget='custom:demo-course/promoted-slider']").count() == 1  # the card itself is unedited
    assert page.locator("#tw-slider").input_value() == "3"  # the card's own params reached the library widget
    page.locator("#tw-slider").fill("8")
    page.wait_for_function("document.querySelector('#reached').textContent.includes('got there')")
    assert not [url for url in asked if "/api/widgets/" in url]  # the server's copy of the custom widget is never asked for
    assert page.errors == [] and page.evaluate("window.__cardinal.player.widgetErrors") == []


def test_a_custom_widget_with_no_row_is_still_fetched_from_the_server(new_page, site):
    """The control: with no row the same kind of card goes to the server for the widget (which this static site lacks)."""
    page = new_page(**LAPTOP)
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    open_card(page, site, "unpromoted-poke")
    page.wait_for_selector(".widget-error")
    assert any(url.endswith("/api/widgets/demo-course/never-promoted") for url in asked)
    assert page.locator("#tw-slider").count() == 0


def test_a_missing_alias_file_leaves_custom_widgets_to_the_server(new_page, site):
    """The player is served from anywhere: a library folder with no `aliases.json` must not break it."""
    page = new_page(**LAPTOP)
    page.route("**/tests/browser/widgets/aliases.json", lambda route: route.fulfill(status=404, body="not found"))
    open_card(page, site, "promoted-poke")
    page.wait_for_selector(".widget-error")
    assert page.locator("#tw-slider").count() == 0


import json

import pytest


@pytest.mark.parametrize("body", [
    json.dumps({"custom:demo-course/promoted-slider": "../js/player"}),    # not a widget name
    json.dumps({"custom:demo-course/promoted-slider": 7}),
    json.dumps({"demo-course/promoted-slider": "test-widget"}),            # not a custom name
    json.dumps(["custom:demo-course/promoted-slider"]),
    "null",
    "this is not json",
], ids=["bad-target", "number", "not-custom", "list", "null", "garbage"])
def test_a_row_that_cannot_apply_promotes_nothing_and_the_card_goes_to_the_server(new_page, site, body):
    page = new_page(**LAPTOP)
    page.route("**/tests/browser/widgets/aliases.json", lambda route: route.fulfill(status=200, content_type="application/json", body=body))
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    open_card(page, site, "promoted-poke")
    page.wait_for_selector(".widget-error")
    assert any(url.endswith("/api/widgets/demo-course/promoted-slider") for url in asked)


def test_the_alias_file_is_asked_for_once_however_many_custom_widgets_a_session_meets(new_page, site):
    page = new_page(**LAPTOP)
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    open_card(page, site, "promoted-poke")
    page.wait_for_selector("#tw-slider")
    page.evaluate("(id) => window.__cardinal.player.goToCard(id)", "unpromoted-poke")
    page.wait_for_selector(".widget-error")
    assert len([url for url in asked if url.endswith("/aliases.json")]) == 1


def test_a_failed_fetch_of_the_alias_file_is_asked_again_for_the_next_widget(new_page, site):
    page = new_page(**LAPTOP)
    answers = iter(["abort", "serve"])

    def route(r):
        if next(answers, "serve") == "abort":
            r.abort()
        else:
            r.continue_()

    page.route("**/tests/browser/widgets/aliases.json", route)
    open_card(page, site, "promoted-poke")
    page.wait_for_selector(".widget-error")  # offline for that one: nothing promoted
    page.evaluate("(id) => window.__cardinal.player.goToCard(id)", "unpromoted-poke")
    page.evaluate("(id) => window.__cardinal.player.goToCard(id)", "promoted-poke")
    page.wait_for_selector("#tw-slider")  # the file came back, and now the row applies


def test_a_server_error_for_the_alias_file_is_asked_again_for_the_next_widget(new_page, site):
    page = new_page(**LAPTOP)
    answers = iter(["error", "serve"])

    def route(r):
        if next(answers, "serve") == "error":
            r.fulfill(status=500, body="oops")
        else:
            r.continue_()

    page.route("**/tests/browser/widgets/aliases.json", route)
    open_card(page, site, "promoted-poke")
    page.wait_for_selector(".widget-error")
    page.evaluate("(id) => window.__cardinal.player.goToCard(id)", "unpromoted-poke")
    page.evaluate("(id) => window.__cardinal.player.goToCard(id)", "promoted-poke")
    page.wait_for_selector("#tw-slider")


def test_a_library_with_no_alias_file_is_asked_once_not_for_every_widget(new_page, site):
    page = new_page(**LAPTOP)
    asked = []
    page.on("request", lambda r: asked.append(r.url))
    page.route("**/tests/browser/widgets/aliases.json", lambda route: route.fulfill(status=404, body="not found"))
    open_card(page, site, "promoted-poke")
    page.wait_for_selector(".widget-error")
    page.evaluate("(id) => window.__cardinal.player.goToCard(id)", "unpromoted-poke")
    page.wait_for_function("document.querySelector('.card-inner').textContent.includes('never-promoted')")
    assert len([url for url in asked if url.endswith("/aliases.json")]) == 1
