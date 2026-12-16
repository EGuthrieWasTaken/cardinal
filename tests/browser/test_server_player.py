"""Task 3.5: the player on the server-backed store, and the one-time upload of M0 progress."""

from __future__ import annotations

import json

import pytest

from conftest import LAPTOP, PHONE, server_lesson_url
from serverkit import server_lesson

COURSE, LESSON = "study-course", "study-lesson"
FLOW = ["c-one", "q-one", "q-num", "c-two", "q-drill", "q-two"]


def open_server_lesson(page, server, query="?test=1"):
    page.goto(server_lesson_url(server, query=query))
    page.wait_for_selector(".card-inner")
    return page


def goto(page, card_id: str):
    page.evaluate("id => window.__cardinal.player.goToCard(id)", card_id)
    page.wait_for_selector(f'.card-inner[data-card="{card_id}"]')


def current(page) -> str:
    return page.locator(".card-inner").get_attribute("data-card")


def synced(page):
    """Wait until every write the page made has reached the server."""
    page.wait_for_function("window.__cardinal.outbox.pending === 0")


def pick_option(page, written: int):
    page.locator(f'.opt[data-written="{written}"]').click()


def next_card(page):
    page.locator("#next").click()


@pytest.fixture
def server(live_server):
    s = live_server()
    s.load(server_lesson())
    return s


def study_ten_cards_worth(page):
    """Answer what the phone studies: two questions and a number, then stop on a later card."""
    goto(page, "q-one")
    pick_option(page, 1)  # wrong, tagged picks-the-second
    next_card(page)
    page.fill("#numIn", "0.0228")
    page.click("#numGo")
    goto(page, "q-two")
    pick_option(page, 2)
    synced(page)


def test_the_player_runs_on_the_server_and_says_where_progress_is_kept(new_page, server):
    page = new_page(**LAPTOP)
    open_server_lesson(page, server)
    assert page.evaluate("window.__cardinal.mode") == "server"
    page.click("#menuBtn")
    assert "saved on the server" in page.locator(".drawer .tagline").inner_text()
    assert page.errors == []


def test_answers_on_the_phone_show_on_the_laptop_and_the_lesson_resumes_there(new_page, server):
    phone = new_page(**PHONE)
    open_server_lesson(phone, server)
    study_ten_cards_worth(phone)
    phone.close()

    laptop = new_page(**LAPTOP)
    open_server_lesson(laptop, server)
    assert current(laptop) == "q-two", "the lesson resumes on the card the phone stopped at"
    assert laptop.locator('.opt[data-written="2"].right').count() == 1, "q-two shows answered and correct"
    assert laptop.locator('[data-result="correct"]').count() == 1
    goto(laptop, "q-one")
    assert laptop.locator(".opt[disabled]").count() == 3, "q-one shows locked with the phone's answer"
    assert laptop.locator('.opt[data-written="1"].wrong').count() == 1, "the phone's wrong pick is marked"
    assert laptop.locator('[data-result="wrong"]').count() == 1
    goto(laptop, "q-num")
    assert laptop.input_value("#numIn") == "0.0228" and laptop.locator("#numIn").is_disabled()
    assert laptop.errors == []


def test_attempts_carry_the_card_the_misconception_the_mode_and_the_device(new_page, server):
    phone = new_page(**PHONE)
    open_server_lesson(phone, server)
    study_ten_cards_worth(phone)
    attempts = {a["card"]: a for a in server.attempts(COURSE)}
    assert set(attempts) == {"q-one", "q-num", "q-two"}
    one = attempts["q-one"]
    assert (one["answer"], one["correct"], one["misconception"], one["mode"]) == ({"choice": 1}, False, "picks-the-second", "lesson")
    assert one["device"]["label"] == "Android phone" and one["device"]["id"]
    assert attempts["q-num"]["answer"] == {"value": 0.0228, "raw": "0.0228"} and attempts["q-num"]["correct"] is True
    laptop = new_page(**LAPTOP)
    open_server_lesson(laptop, server)
    goto(laptop, "q-drill")
    pick_option(laptop, 1)
    synced(laptop)
    drill = [a for a in server.attempts(COURSE) if a["card"] == "q-drill"][0]
    assert drill["device"]["label"] == "Mac desktop" and drill["device"]["id"] != one["device"]["id"]


def test_the_quiz_is_recorded_in_quiz_mode(new_page, server):
    page = new_page(**LAPTOP)
    open_server_lesson(page, server)
    goto(page, "q-two")
    pick_option(page, 2)
    next_card(page)  # "Start quiz"
    page.wait_for_selector(".kind.quiz")
    pick_option(page, 1)
    synced(page)
    quiz = server.attempts(COURSE, mode="quiz")
    assert [(a["card"], a["mode"], a["correct"]) for a in quiz] == [("q-quiz", "quiz", True)]


def test_resetting_a_chapter_keeps_the_history_and_every_device_sees_the_reset(new_page, server):
    page = new_page(**LAPTOP)
    open_server_lesson(page, server)
    goto(page, "q-one")
    pick_option(page, 1)
    synced(page)
    page.click("#menuBtn")
    page.click('[data-reset="chapter-one"]')
    synced(page)
    assert server.state(COURSE, LESSON)["answers"] == {}
    (a,) = server.attempts(COURSE)
    assert a["before_reset"] is True
    other = new_page(**PHONE)
    open_server_lesson(other, server)
    goto(other, "q-one")
    assert other.locator(".opt[disabled]").count() == 0


def test_the_lesson_home_shows_progress_from_the_server(new_page, server):
    phone = new_page(**PHONE)
    open_server_lesson(phone, server)
    study_ten_cards_worth(phone)
    laptop = new_page(**LAPTOP)
    laptop.goto(f"{server.url}/?test=1")
    laptop.wait_for_selector(".lesson-link")
    assert "of 6 done" in laptop.locator(".lesson-link small").inner_text()
    assert not laptop.locator(".lesson-link small").inner_text().startswith("0 of")


def test_answers_are_kept_and_sent_when_the_server_comes_back(new_page, server):
    page = new_page(**LAPTOP)
    open_server_lesson(page, server)
    goto(page, "q-one")
    page.route("**/api/**", lambda route: route.abort())
    pick_option(page, 0)
    assert page.locator(".opt[disabled]").count() >= 3, "the study screen never waits for the network"
    page.wait_for_function("window.__cardinal.outbox.problem === 'offline'")
    page.click("#menuBtn")
    assert "Cannot reach the cardinal server" in page.locator('[data-notice="offline"]').inner_text()
    assert server.attempts(COURSE) == []
    page.unroute("**/api/**")
    page.evaluate("window.__cardinal.outbox.retryNow()")
    synced(page)
    assert [a["card"] for a in server.attempts(COURSE)] == ["q-one"]


def test_unsent_answers_survive_a_reload(new_page, server):
    page = new_page(**LAPTOP)
    open_server_lesson(page, server)
    goto(page, "q-one")
    page.route("**/api/attempts", lambda route: route.abort())
    pick_option(page, 0)
    page.wait_for_function("window.__cardinal.outbox.problem === 'offline'")
    page.unroute("**/api/attempts")
    page.reload()
    page.wait_for_selector(".card-inner")
    page.evaluate("window.__cardinal.outbox.retryNow()")
    synced(page)
    assert [a["card"] for a in server.attempts(COURSE)] == ["q-one"]


# -- the one-time upload of M0 progress -----------------------------------------------------

M0_KEY = f"cardinal:v1:{COURSE}/{LESSON}"
M0 = {
    "v": 1, "position": "q-two",
    "seen": {"c-one": True, "q-one": True},
    "answers": {
        "q-one": {"kind": "option", "choice": 1, "correct": False, "misconception": "picks-the-second"},
        "q-num": {"kind": "number", "raw": "0.0228", "value": 0.0228, "correct": True, "misconception": None},
    },
    "quiz": {"answers": {}, "done": False},
}


def with_m0_progress(page, data=M0):
    page.add_init_script(f"if (!localStorage.getItem({json.dumps(M0_KEY)})) localStorage.setItem({json.dumps(M0_KEY)}, {json.dumps(json.dumps(data))});")


def test_m0_progress_is_offered_once_and_uploaded_labelled_with_the_device(new_page, server):
    page = new_page(**PHONE)
    with_m0_progress(page)
    page.goto(f"{server.url}/?test=1")
    page.wait_for_selector("#m0-offer")
    assert "1 lesson" in page.locator("#m0-offer").inner_text()
    assert "0 of 6 done" in page.locator(".lesson-link small").inner_text()
    page.click("#m0-upload")
    page.wait_for_selector("#m0-offer", state="detached")
    page.wait_for_function("document.querySelector('.lesson-link small')?.textContent.startsWith('3 of 6')")
    attempts = server.attempts(COURSE)
    assert {a["card"] for a in attempts} == {"q-one", "q-num"}
    assert {(a["source"], a["device"]["label"]) for a in attempts} == {("m0-upload", "Android phone")}
    assert server.state(COURSE, LESSON)["position"] == "q-two"
    page.reload()
    page.wait_for_selector(".lesson-link")
    assert page.locator("#m0-offer").count() == 0, "offered once"
    assert page.errors == []


def test_declining_the_offer_is_remembered(new_page, server):
    page = new_page(**LAPTOP)
    with_m0_progress(page)
    page.goto(f"{server.url}/?test=1")
    page.click("#m0-decline")
    assert page.locator("#m0-offer").count() == 0
    page.reload()
    page.wait_for_selector(".lesson-link")
    assert page.locator("#m0-offer").count() == 0
    assert server.attempts(COURSE) == []


def test_nothing_is_offered_when_the_browser_holds_no_m0_progress(new_page, server):
    page = new_page(**LAPTOP)
    page.goto(f"{server.url}/?test=1")
    page.wait_for_selector(".lesson-link")
    assert page.locator("#m0-offer").count() == 0


def test_a_failed_upload_keeps_the_offer(new_page, server):
    page = new_page(**LAPTOP)
    with_m0_progress(page)
    page.goto(f"{server.url}/?test=1")
    page.wait_for_selector("#m0-offer")
    page.route("**/upload", lambda route: route.abort())
    page.click("#m0-upload")
    page.wait_for_function("(document.querySelector('#m0-offer [role=status]')?.textContent.length ?? 0) > 0")
    assert page.locator("#m0-offer").count() == 1
    page.unroute("**/upload")
    page.click("#m0-upload")
    page.wait_for_selector("#m0-offer", state="detached")
    assert len(server.attempts(COURSE)) == 2


# -- the static page still works with no server ---------------------------------------------

def test_without_a_server_behind_the_page_progress_stays_in_the_browser(new_page, site):
    page = new_page(**LAPTOP)
    page.goto(f"{site}/web/index.html?test=1#/lesson/demo-course/player-demo")
    page.wait_for_selector(".home h1")  # the catalog (lessons/index.json) has no such lesson
    assert page.evaluate("window.__cardinal.mode") == "static"
