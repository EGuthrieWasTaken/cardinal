"""Task 3.2: `get_card` finds the card the player shows as "n of N", for every n, and the quiz's own numbers."""

from __future__ import annotations

import pytest

import helpers
from authoringkit import without_status
from cardinal.server import catalog
from conftest import LAPTOP, server_lesson_url
from mcpkit import data_of, tool
from serverkit import make_lesson

COURSE, LESSON = "study-course", "study-lesson"


def numbered_lesson() -> dict:
    """Thirty-odd cards across chapters, with drafts in between, an empty chapter and quiz-only questions."""
    chapters = {
        "ch-a": [helpers.concept("c-a1", title="A1"), helpers.concept("c-a2", title="A2"),
                 helpers.mc("qz-1", title="Quiz one", tags=["quiz"]), helpers.mc("q-a", title="QA")],
        "ch-empty": [],
        "ch-b": [helpers.concept(f"c-b{i}", title=f"B{i}") for i in range(1, 13)],
        "ch-c": [helpers.numeric("qz-2", title="Quiz two", tags=["quiz"])]
                + [helpers.concept(f"c-c{i}", title=f"C{i}") for i in range(1, 10)]
                + [helpers.drill("q-c", title="QC"), helpers.mc("qz-3", title="Quiz three", tags=["quiz"])],
    }
    lesson = make_lesson(chapters, lesson_id=LESSON, course_id=COURSE)
    # Drafts in the middle of chapters take no number.
    lesson["chapters"][2]["cards"].insert(3, without_status(helpers.concept("d-b", title="Draft B")) | {"status": "draft"})
    lesson["chapters"][3]["cards"].insert(0, without_status(helpers.concept("d-c", title="Draft C")) | {"status": "draft"})
    return lesson


@pytest.fixture
def server(live_server):
    s = live_server()
    s.load(numbered_lesson())
    return s


def open_lesson(page, server):
    page.goto(server_lesson_url(server))
    page.wait_for_selector(".card-inner")


def player_ids(page, kind: str) -> list[str]:
    expr = "window.__cardinal.player.cards.map(c => c.card.id)" if kind == "flow" else "window.__cardinal.player.quizCards.map(c => c.id)"
    return page.evaluate(expr)


def get_card(server, **arguments):
    result = tool(server.db, "get_card", course=COURSE, lesson=LESSON, **arguments)
    assert not result.is_error, result
    return data_of(result)


def test_every_number_the_player_shows_finds_the_card_on_the_screen(new_page, server):
    page = new_page(**LAPTOP)
    open_lesson(page, server)
    ids = player_ids(page, "flow")
    assert len(ids) >= 25, "the lesson must be long enough to have a card 21"
    assert "d-b" not in ids and "d-c" not in ids and not {"qz-1", "qz-2", "qz-3"} & set(ids)
    for n, card_id in enumerate(ids, 1):
        page.evaluate("id => window.__cardinal.player.goToCard(id)", card_id)
        page.wait_for_selector(f'.card-inner[data-card="{card_id}"]')
        assert page.locator("#cnt").inner_text() == f"{n} of {len(ids)}"
        found = get_card(server, number=n)
        assert found["id"] == card_id, f"card {n}"
        assert found["card"]["title"] == page.locator(".card-inner h1").inner_text()
        assert found["number"] == {"n": n, "of": len(ids), "quiz": False}
    assert page.errors == []


def test_every_quiz_number_the_player_shows_finds_the_question_on_the_screen(new_page, server):
    page = new_page(**LAPTOP)
    open_lesson(page, server)
    quiz = player_ids(page, "quiz")
    assert quiz == ["qz-1", "qz-2", "qz-3"]
    for k, card_id in enumerate(quiz, 1):
        page.evaluate("i => window.__cardinal.player.showQuiz(i)", k - 1)
        page.wait_for_selector(f'.card-inner[data-card="{card_id}"]')
        assert page.locator("#cnt").inner_text() == f"{k} of {len(quiz)}"
        found = get_card(server, number=k, quiz=True)
        assert found["id"] == card_id
        assert found["number"] == {"n": k, "of": len(quiz), "quiz": True}
    assert page.errors == []


def test_numbers_follow_the_player_after_a_card_is_edited_held_back_and_moved(new_page, server):
    with server.db.write() as con:
        doc = catalog.export_lesson(con, COURSE, LESSON)
        card = next(c for ch in doc["chapters"] for c in ch["cards"] if c["id"] == "c-b2")
        card.update(status="draft", body="Held back.")
        catalog.import_lesson(con, doc, client="test")
    tool(server.db, "move_card", course=COURSE, card="c-a2", chapter="ch-b", position=0)

    page = new_page(**LAPTOP)
    open_lesson(page, server)
    ids = player_ids(page, "flow")
    assert ids[:4] == ["c-a1", "q-a", "c-a2", "c-b1"], "the moved card takes its new place in the numbering"
    assert "c-b2" in ids, "a card with a held-back edit is still shown, and so still numbered"
    for n in (1, 2, 3, 15, len(ids)):
        assert get_card(server, number=n)["id"] == ids[n - 1]
