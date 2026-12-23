"""Task 2.4: learners are shown each card as it was last published.

An edit that is held back (a draft revision, because it was not published or failed validation)
changes nothing for the learner: the card reads as before, the answer given to it still counts, and
a card nobody has published stays hidden. Publishing the edit shows the new content.
"""

from __future__ import annotations

import pytest

import helpers
from conftest import LAPTOP, server_lesson_url
from cardinal.server import catalog
from serverkit import server_lesson

COURSE, LESSON = "study-course", "study-lesson"


@pytest.fixture
def server(live_server):
    s = live_server()
    s.load(server_lesson())
    return s


def edit_card(server, card_id: str, **fields):
    """Save a new revision of a card the way the authoring tools do: its status is whatever `fields` say."""
    with server.db.write() as con:
        doc = catalog.export_lesson(con, COURSE, LESSON)
        for chapter in doc["chapters"]:
            for card in chapter["cards"]:
                if card["id"] == card_id:
                    card.update(fields)
        catalog.import_lesson(con, doc, client="claude-code via http")


def add_card(server, chapter: str, card: dict):
    with server.db.write() as con:
        doc = catalog.export_lesson(con, COURSE, LESSON)
        next(ch for ch in doc["chapters"] if ch["id"] == chapter)["cards"].append(card)
        catalog.import_lesson(con, doc, client="claude-code via http")


def open_lesson(page, server):
    page.goto(server_lesson_url(server))
    page.wait_for_selector(".card-inner")


def goto(page, card_id: str):
    page.evaluate("id => window.__cardinal.player.goToCard(id)", card_id)
    page.wait_for_selector(f'.card-inner[data-card="{card_id}"]')


def title(page) -> str:
    return page.locator(".card-inner h1").inner_text()


def count(page) -> str:
    return page.locator("#cnt").inner_text()


def answer_q_one_correctly(new_page, server):
    page = new_page(**LAPTOP)
    open_lesson(page, server)
    goto(page, "q-one")
    page.locator('.opt[data-written="0"]').click()  # the correct option
    page.wait_for_function("window.__cardinal.outbox.pending === 0")
    page.close()


REWORDED = dict(title="Question one, reworded", body="A new stem.", correct=2)


def test_a_card_with_a_held_back_edit_shows_as_it_was_last_published(new_page, server):
    answer_q_one_correctly(new_page, server)
    edit_card(server, "q-one", status="draft", **REWORDED)

    page = new_page(**LAPTOP)
    open_lesson(page, server)
    goto(page, "q-one")
    assert title(page) == "Question one"
    assert "A new stem." not in page.locator(".card-inner").inner_text()
    assert count(page) == "2 of 6"
    assert page.locator('.opt[data-written="0"].right').count() == 1, "the answer given still stands, and still reads as right"
    assert server.state(COURSE, LESSON)["stale"] == []
    assert page.errors == []


def lesson_home_progress(new_page, server) -> str:
    page = new_page(**LAPTOP)
    page.goto(f"{server.url}/?test=1")
    page.wait_for_selector(".lesson-link")
    text = page.locator(".lesson-link small").inner_text()
    page.close()
    return text


def test_a_held_back_edit_does_not_change_what_counts_toward_progress(new_page, server):
    answer_q_one_correctly(new_page, server)
    summary = server.state(COURSE, LESSON)["summary"]
    shown = lesson_home_progress(new_page, server)
    assert shown.endswith("of 6 done") and not shown.startswith("0 ")

    edit_card(server, "q-one", status="draft", **REWORDED)

    assert server.state(COURSE, LESSON)["summary"] == summary
    assert lesson_home_progress(new_page, server) == shown


def test_a_card_nobody_has_published_stays_hidden_and_does_not_count(new_page, server):
    add_card(server, "chapter-one", helpers.concept("c-unpublished", title="Not yet", status="draft"))

    page = new_page(**LAPTOP)
    open_lesson(page, server)
    assert count(page) == "1 of 6"
    ids = page.evaluate("window.__cardinal.player.cards.map(c => c.card.id)")
    assert "c-unpublished" not in ids
    assert lesson_home_progress(new_page, server).endswith("of 6 done")


def test_publishing_the_held_back_edit_shows_the_new_content(new_page, server):
    edit_card(server, "q-one", status="draft", **REWORDED)
    page = new_page(**LAPTOP)
    open_lesson(page, server)
    goto(page, "q-one")
    assert title(page) == "Question one"

    edit_card(server, "q-one", status="published")  # fixed and published

    page.reload()
    page.wait_for_selector(".card-inner")
    goto(page, "q-one")
    assert title(page) == "Question one, reworded"
    assert "A new stem." in page.locator(".card-inner").inner_text()
    assert count(page) == "2 of 6"
    assert page.errors == []
