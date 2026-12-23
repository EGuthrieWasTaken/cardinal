"""Task 7.2: a card that names a course's custom widget runs it in the player, sandboxed, from the real server."""

from __future__ import annotations

import helpers
from conftest import LAPTOP, server_lesson_url
from cardinal.server import custom_widgets
from cardinal.validation.verification import Verification
from serverkit import make_lesson

COURSE, LESSON = "study-course", "study-lesson"
SLIDER = """
const input = document.createElement('input');
input.type = 'range'; input.min = '0'; input.max = '10'; input.id = 'slider'; input.setAttribute('aria-label', 'value');
root.append(input);
onParams((p) => { input.value = p.start; readout({ level: Number(input.value), words: 'at ' + input.value }); });
input.addEventListener('input', () => readout({ level: Number(input.value), words: 'at ' + input.value }));
"""


def add_widget(server, name="slider", code=SLIDER):
    """Store the widget as a revision that passed its check (learners are served nothing else)."""
    with server.db.write() as con:
        rev = custom_widgets.add(con, COURSE, name, dict(
            title="Slider", description="A slider that reports its level.", code=code, height=150,
            params={"type": "object", "properties": {"start": {"type": "integer", "default": 2}}},
            readouts=[{"name": "level", "note": "the slider's value"}, {"name": "words", "note": "the value in words"}],
        ), client="test")
        custom_widgets.record_check(con, COURSE, name, rev, Verification("passed"))


def lesson_with(widget_name):
    card = helpers.try_it("t-slide", widget={"name": widget_name}, target={"level": {"gte": 7}},
                          prompt="Move the slider to 7 or more.", reveal="That is it.")
    return make_lesson({"ch-one": [card, helpers.concept("c-after")]}, lesson_id=LESSON, course_id=COURSE)


def open_card(page, server):
    page.goto(server_lesson_url(server, COURSE, LESSON))
    page.wait_for_selector(".card-inner")
    return page


def test_the_learner_uses_a_custom_widget_and_meets_the_target_through_its_readout(new_page, live_server):
    server = live_server()
    server.load(lesson_with(f"custom:{COURSE}/slider"))
    add_widget(server)
    page = open_card(new_page(**LAPTOP), server)

    frame = page.frame_locator(".widget iframe")
    slider = frame.locator("#slider")
    slider.wait_for()
    assert slider.input_value() == "2"  # the schema's default reached the widget through the player
    assert page.locator(".widget iframe").get_attribute("sandbox") == "allow-scripts"
    assert page.locator("#reached").inner_text() == ""

    slider.fill("8")
    page.wait_for_function("document.querySelector('#reached').textContent.includes('got there')")
    assert "That is it." in page.locator("#reveal").inner_text()
    assert page.errors == []
    assert page.evaluate("window.__cardinal.player.widgetErrors") == []


def test_a_card_whose_widget_is_missing_still_works_and_says_the_widget_did_not_load(new_page, live_server):
    server = live_server()
    server.load(lesson_with(f"custom:{COURSE}/never-added"))
    page = open_card(new_page(**LAPTOP), server)
    page.wait_for_selector(".widget .widget-error")
    assert "could not load" in page.locator(".widget .widget-error").inner_text()
    errors = page.evaluate("window.__cardinal.player.widgetErrors")
    assert [e["card"] for e in errors] == ["t-slide"] and "no custom widget" in errors[0]["message"]
    page.locator("#next").click()  # the rest of the lesson is not held up
    page.wait_for_selector('.card-inner[data-card="c-after"]')


def test_what_the_sandbox_refuses_is_recorded_with_the_card(new_page, live_server):
    server = live_server()
    server.load(lesson_with(f"custom:{COURSE}/nosy"))
    add_widget(server, "nosy", code="fetch('/api/lessons').catch(() => {}); onParams(() => readout({ level: 1 }));")
    page = open_card(new_page(**LAPTOP), server)
    page.wait_for_function("window.__cardinal.player.widgetErrors.length > 0")
    problems = page.evaluate("window.__cardinal.player.widgetErrors")
    assert {p["card"] for p in problems} == {"t-slide"}
    assert any("connect-src" in p["message"] and "sandbox" in p["message"] for p in problems), problems
