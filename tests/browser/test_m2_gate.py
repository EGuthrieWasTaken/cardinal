"""Task 8.2, the M2 gate: during a study session an agent fixes a card the learner points at, in one call, and the fix
is what the learner sees the next time the card is shown.

The agent is a real MCP client over HTTP, talking to the same running service the learner's browser uses.
"""

from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor

import helpers
from authoringkit import cite
from conftest import LAPTOP, server_lesson_url
from mcpkit import data_of, http_client, text_of
from serverkit import make_lesson

COURSE, LESSON = "study-course", "study-lesson"
WRONG = "The sum is 2 + 4 + 9 = 16, so the mean is 16/3."
RIGHT = "The sum is 2 + 4 + 9 = 15, so the mean is 15/3 = 5."


def lesson():
    question = helpers.mc(
        "q-mean", title="Mean of three", body="What is the mean of 2, 4 and 9?",
        options=[{"text": "5"}, {"text": "4", "misconception": "median-for-mean"}], correct=0, explanation=WRONG,
    )
    return make_lesson({"ch-one": [helpers.concept("c-intro", title="Intro"), question, helpers.concept("c-after", title="After")]},
                       lesson_id=LESSON, course_id=COURSE)


def agent(server, *steps):
    """Run the agent's calls, one tool call each, on one connection to the server's `/mcp`; returns each result's data
    and the names of the tools called, in order."""
    async def go():
        calls, out = [], []
        async with http_client(f"{server.url}/mcp") as client:
            for name, arguments in steps:
                calls.append(name)
                result = await client.call_tool(name, arguments)
                assert not result.is_error, text_of(result)
                out.append(data_of(result))
        return out, calls

    # The browser test's thread has Playwright's loop running, so the agent gets a thread of its own.
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, go()).result()


def open_lesson(page, server):
    page.goto(server_lesson_url(server))
    page.wait_for_selector(".card-inner")


def reopen(page):
    """The learner opens the lesson again (the page is loaded afresh, as when they come back to it)."""
    page.reload()
    page.wait_for_selector(".card-inner")


def to_card(page, card):
    page.evaluate("(id) => window.__cardinal.player.goToCard(id)", card)
    page.wait_for_selector(".card-inner")


def study_the_question(page, server):
    """The learner reaches the question, answers it wrong, and reads an explanation with a mistake in it."""
    open_lesson(page, server)
    to_card(page, "q-mean")
    page.locator('.opt[data-written="1"]').click()
    page.wait_for_selector(".fb")
    assert "16/3" in page.locator(".fb").inner_text()


def test_an_agent_fixes_the_card_the_learner_points_at_in_one_call_and_the_next_view_has_the_fix(new_page, live_server):
    server = live_server()
    server.load(lesson())
    cite(server.db, COURSE)
    page = new_page(**LAPTOP)
    study_the_question(page, server)

    # "The explanation on this card is wrong": the learner is looking at card 2, and the agent finds it by that number.
    [found], _ = agent(server, ("get_card", {"course": COURSE, "lesson": LESSON, "number": 2}))
    assert found["card"]["id"] == "q-mean" and "16/3" in found["card"]["explanation"]

    # The fix is the one call.
    [fixed], calls = agent(server, ("update_card", {
        "course": COURSE, "card": "q-mean", "replace": [{"field": "explanation", "old": "= 16, so the mean is 16/3.", "new": "= 15, so the mean is 15/3 = 5."}],
    }))
    assert calls == ["update_card"]
    assert (fixed["changed"], fixed["published"], fixed["held_back"], fixed["status"]) == (True, True, False, "published")

    # Mid-session the open page still holds what it fetched; the next time the lesson is opened, the card has the fix.
    reopen(page)
    to_card(page, "q-mean")
    explanation = page.locator(".fb").inner_text()
    assert RIGHT in explanation and "16/3" not in explanation

    # What the learner already did is untouched: the card is still answered, with the answer they gave.
    assert "wrong" in page.locator('.opt[data-written="1"]').get_attribute("class")
    assert page.locator('.opt[data-written="0"].right').count() == 1
    assert page.errors == []

    # The fix is one revision, by the agent, on the same card id.
    [history], _ = agent(server, ("get_card_history", {"course": COURSE, "card": "q-mean"}))
    assert [r["op"] for r in history["revisions"]][:1] == ["update"] and len(history["revisions"]) == 2


def test_a_fix_that_breaks_the_card_is_held_back_and_the_learner_keeps_the_last_published_version(new_page, live_server):
    server = live_server()
    server.load(lesson())
    cite(server.db, COURSE)
    page = new_page(**LAPTOP)
    study_the_question(page, server)

    [held], calls = agent(server, ("update_card", {
        "course": COURSE, "card": "q-mean", "replace": [{"field": "explanation", "old": "= 16, so the mean is 16/3.", "new": r"= 15, so the mean is \(\frac{15}{3}."}],
    }))
    assert calls == ["update_card"]
    assert (held["published"], held["held_back"]) == (False, True) and held["findings"]

    reopen(page)
    to_card(page, "q-mean")
    assert page.locator(".fb").inner_text().count("16/3") == 1  # still the version the learner was shown, not the broken draft
    assert page.errors == []

    # The agent fixes its fix, and now the card is published for the next view.
    [repaired], _ = agent(server, ("update_card", {
        "course": COURSE, "card": "q-mean", "replace": [{"field": "explanation", "old": r"= 15, so the mean is \(\frac{15}{3}.", "new": "= 15, so the mean is 15/3 = 5."}],
    }))
    assert repaired["published"] is True
    reopen(page)
    to_card(page, "q-mean")
    assert RIGHT in page.locator(".fb").inner_text()
