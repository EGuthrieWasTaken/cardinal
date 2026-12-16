"""Tasks 3.1-3.6: the player in headless Chromium."""

from __future__ import annotations

import json
from urllib.parse import urlparse

import pytest

from conftest import lesson_url, open_lesson

TOTAL = 7  # published cards in the main fixture (a draft card and a draft-only chapter are hidden)


def title(page) -> str:
    return page.locator(".card-inner h1").inner_text()


def count(page) -> str:
    return page.locator("#cnt").inner_text()


def goto(page, card_id: str):
    page.evaluate("id => window.__cardinal.player.goToCard(id)", card_id)
    page.wait_for_selector(f'.card-inner[data-card="{card_id}"]')


def answers(page) -> dict:
    return page.evaluate("""() => {
      const raw = localStorage.getItem('cardinal:v1:demo-course/player-demo');
      return raw ? JSON.parse(raw).answers : {};
    }""")


# ---- 3.1 renders from the app's origin only -------------------------------------------------

def test_lesson_renders_with_the_network_limited_to_the_apps_origin(new_page, site):
    page = new_page()
    origin = urlparse(site).netloc
    foreign = []

    def guard(route):
        if urlparse(route.request.url).netloc != origin:
            foreign.append(route.request.url)
            route.abort()
        else:
            route.continue_()

    page.route("**/*", guard)
    open_lesson(page, site)
    assert page.locator(".card-inner .katex").count() >= 1, "math rendered"
    assert page.evaluate("document.fonts.check('16px Figtree')")
    assert foreign == []
    assert page.errors == []


# ---- 3.2 card types, locking, explanations, seeded shuffle ---------------------------------------

def test_one_card_per_screen_with_only_the_minimal_controls(new_page, site):
    page = new_page()
    open_lesson(page, site)
    assert page.locator(".card-inner").count() == 1
    assert title(page) == "What is a mean?"
    assert count(page) == f"1 of {TOTAL}"
    assert page.locator("#chap").inner_text().startswith("Basics")
    visible = page.locator("button:visible").evaluate_all("els => els.map(e => e.id)")
    assert sorted(visible) == ["back", "menuBtn", "next"]
    assert page.locator("select:visible, input[type=checkbox]:visible, [role=menu]:visible").count() == 0


def test_next_and_back(new_page, site):
    page = new_page()
    open_lesson(page, site)
    assert page.locator("#back").is_disabled()
    page.click("#next")
    assert count(page) == f"2 of {TOTAL}"
    page.click("#back")
    assert count(page) == f"1 of {TOTAL}"


def test_only_published_cards_are_shown_and_counted(new_page, site):
    page = new_page()
    open_lesson(page, site)
    seen = []
    for _ in range(TOTAL):
        seen.append(title(page))
        goto_next = page.locator("#next")
        if goto_next.is_disabled():
            page.evaluate("window.__cardinal.player.answerCurrentCorrectly()")
        page.click("#next")
        page.wait_for_timeout(20)
    assert "Hidden draft" not in seen and "Draft only" not in seen
    assert len(seen) == TOTAL
    # Cards tagged `quiz` are asked in the quiz, not in the chapter flow.
    assert page.locator(".kind").inner_text() == "Quiz", "after the last flow card comes the quiz, not another chapter card"


def test_multiple_choice_answer_reveals_explanation_and_locks(new_page, site):
    page = new_page()
    open_lesson(page, site)
    goto(page, "basics-mean-of-three")
    assert page.locator("#next").is_disabled()
    wrong = page.locator('.opt[data-written="1"]')
    wrong.click()
    assert wrong.get_attribute("class").split() == ["opt", "wrong"]
    assert "right" in page.locator('.opt[data-written="0"]').get_attribute("class")
    assert page.locator(".fb.no").count() == 1
    assert "The sum is" in page.locator(".fb").inner_text()
    assert page.locator("#next").is_enabled()
    # a second answer is not accepted, and the first stays after leaving and returning
    page.locator('.opt[data-written="0"]').click(force=True)
    assert answers(page)["basics-mean-of-three"]["choice"] == 1
    page.click("#back")
    page.click("#next")
    assert "wrong" in page.locator('.opt[data-written="1"]').get_attribute("class")
    assert answers(page)["basics-mean-of-three"]["misconception"] == "median-for-mean"


def test_option_order_is_the_same_on_two_page_loads_and_grading_uses_written_indices(new_page, site):
    orders = []
    for _ in range(2):
        page = new_page()  # a fresh context: nothing saved
        open_lesson(page, site)
        goto(page, "basics-mean-of-three")
        orders.append(page.locator(".opt").evaluate_all("els => els.map(e => e.dataset.written)"))
    assert orders[0] == orders[1]
    assert sorted(orders[0]) == ["0", "1", "2", "3"]
    # click the option that is *shown* first, whatever its written index is
    page = new_page()
    open_lesson(page, site)
    goto(page, "basics-mean-of-three")
    shown_first = page.locator(".opt").first
    written = int(shown_first.get_attribute("data-written"))
    shown_first.click()
    rec = answers(page)["basics-mean-of-three"]
    assert rec["choice"] == written
    assert rec["correct"] == (written == 0)


def test_correct_answers_spread_across_positions(new_page, site):
    page = new_page()
    open_lesson(page, site, "spread")
    positions = page.evaluate("""() => {
      const p = window.__cardinal.player, out = [];
      for (const { card } of p.cards) {
        p.goToCard(card.id);
        const order = [...document.querySelectorAll('.opt')].map(e => Number(e.dataset.written));
        out.push(order.indexOf(0));
      }
      return out;
    }""")
    assert len(positions) == 24
    assert set(positions) == {0, 1, 2, 3}


def test_numeric_input_and_grading(new_page, site):
    page = new_page()
    open_lesson(page, site)
    goto(page, "numbers-tail")
    assert page.locator("#next").is_disabled()
    # unreadable input records nothing and asks for a number
    page.fill("#numIn", "abc")
    page.click("#numGo")
    assert "enter a number" in page.locator("#numMsg").inner_text().lower()
    assert answers(page) == {}
    assert page.locator("#next").is_disabled()
    # within tolerance
    page.fill("#numIn", "0.023")
    page.click("#numGo")
    assert page.locator(".fb.ok").count() == 1
    assert answers(page)["numbers-tail"]["correct"] is True
    assert page.locator("#numIn").is_disabled()
    # a listed wrong value is tagged
    goto(page, "numbers-fraction")
    page.fill("#numIn", "0.4")
    page.press("#numIn", "Enter")
    rec = answers(page)["numbers-fraction"]
    assert rec["correct"] is False and "0.375" in page.locator(".fb.no").inner_text()


def test_fraction_input_is_accepted_and_wrong_value_tag_is_recorded(new_page, site):
    page = new_page()
    open_lesson(page, site)
    goto(page, "numbers-fraction")
    page.fill("#numIn", "3/8")
    page.click("#numGo")
    assert answers(page)["numbers-fraction"]["correct"] is True
    goto(page, "numbers-tail")
    page.fill("#numIn", "0.0456")
    page.click("#numGo")
    rec = answers(page)["numbers-tail"]
    assert rec["correct"] is False and rec["misconception"] == "one-tail-for-two"


def test_drill_card_shows_printout_verbatim(new_page, site):
    page = new_page()
    open_lesson(page, site)
    goto(page, "names-which-test")
    text = page.locator("pre.printout").inner_text()
    assert "group A   12  4.10   0.82" in text and text.count("\n") == 2
    assert page.locator(".opt").count() == 3


def test_a_bad_expression_degrades_in_place_and_the_card_still_works(new_page, site):
    page = new_page()
    open_lesson(page, site, "bad-tex")
    err = page.locator(".tex-error")
    assert err.count() == 1 and "\\frac{1}{2\\)" in err.inner_text()
    assert page.locator(".card-inner .body .katex").count() == 1  # the good expression
    page.locator('.opt[data-written="0"]').click()
    assert page.locator(".fb.ok").count() == 1


def test_try_it_confirms_the_target_and_never_blocks_next(new_page, site):
    page = new_page()
    open_lesson(page, site)
    goto(page, "basics-poke")
    page.wait_for_selector("#tw-slider")
    assert "hit" not in page.locator("#goal").get_attribute("class")
    assert page.locator("#reveal").is_hidden(), "the reveal waits for the target"
    assert page.locator("#next").is_enabled()
    page.locator("#tw-slider").fill("8")
    assert "hit" in page.locator("#goal").get_attribute("class")
    assert "got there" in page.locator("#reached").inner_text()
    assert page.locator("#reveal").is_visible() and "Seven is the line" in page.locator("#reveal").inner_text()
    assert page.locator("#reveal .katex").count() == 1
    # skipping is allowed
    other = new_page()
    open_lesson(other, site)
    goto(other, "basics-poke")
    other.click("#next")
    assert title(other) == "Mean of three"


# ---- 3.4 drawer, resets, keyboard, resume, home ------------------------------------------------------

def test_contents_drawer_lists_chapters_and_jumps(new_page, site):
    page = new_page()
    open_lesson(page, site)
    assert page.locator("#drawer").is_hidden()
    page.click("#menuBtn")
    chapters = page.locator("#drawer button.jump").evaluate_all("els => els.map(e => e.dataset.chapter)")
    assert chapters == ["basics", "numbers", "names", "@quiz"]  # the draft-only chapter is absent
    assert "1 of 3 done" in page.locator('button[data-chapter="basics"]').inner_text()  # the first card is already seen
    page.click('button[data-chapter="numbers"]')
    assert page.locator("#drawer").is_hidden()
    assert title(page) == "A normal tail" and count(page) == f"4 of {TOTAL}"


def test_reset_one_chapter_keeps_the_others(new_page, site):
    page = new_page()
    open_lesson(page, site)
    for cid in ("basics-mean-of-three", "numbers-tail"):
        goto(page, cid)
        page.evaluate("window.__cardinal.player.answerCurrentCorrectly()")
    assert set(answers(page)) == {"basics-mean-of-three", "numbers-tail"}
    page.click("#menuBtn")
    assert "0 of 1 done" in page.locator('button[data-chapter="names"]').inner_text()
    page.click('button[data-reset="numbers"]')
    assert set(answers(page)) == {"basics-mean-of-three"}
    goto(page, "numbers-tail")
    assert page.locator("#numIn").is_enabled() and page.locator("#next").is_disabled()
    goto(page, "basics-mean-of-three")
    assert page.locator(".opt.right").count() == 1  # still answered


def test_reset_lesson_clears_everything(new_page, site):
    page = new_page()
    open_lesson(page, site)
    for cid in ("basics-mean-of-three", "numbers-tail", "names-which-test"):
        goto(page, cid)
        page.evaluate("window.__cardinal.player.answerCurrentCorrectly()")
    page.click("#menuBtn")
    page.click("#resetLesson")
    assert answers(page) == {}
    assert title(page) == "What is a mean?"


def test_keyboard_arrows(new_page, site):
    page = new_page()
    open_lesson(page, site)
    page.keyboard.press("ArrowRight")
    assert count(page) == f"2 of {TOTAL}"
    page.keyboard.press("ArrowLeft")
    assert count(page) == f"1 of {TOTAL}"
    goto(page, "basics-mean-of-three")
    page.keyboard.press("ArrowRight")  # unanswered question: Next is disabled
    assert title(page) == "Mean of three"
    page.locator('.opt[data-written="0"]').click()
    page.keyboard.press("ArrowRight")  # answered: advances
    assert title(page) == "A normal tail"


def test_arrow_keys_belong_to_a_focused_slider(new_page, site):
    page = new_page()
    open_lesson(page, site)
    goto(page, "basics-poke")
    page.wait_for_selector("#tw-slider")
    page.focus("#tw-slider")
    page.keyboard.press("ArrowRight")
    assert title(page) == "Push the slider"
    assert page.locator("#tw-out").inner_text() == "4"


def test_resume_position_after_a_reload(new_page, site):
    page = new_page()
    open_lesson(page, site)
    goto(page, "numbers-added")
    page.reload()
    page.wait_for_selector(".card-inner")
    assert title(page) == "An extra idea" and count(page) == f"6 of {TOTAL}"


def test_lesson_home_lists_courses_and_opens_at_the_resume_position(new_page, site):
    page = new_page()
    page.goto(f"{site}/web/index.html?test=1&widgets=/tests/browser/widgets/&index=/tests/fixtures/player/index.json")
    page.wait_for_selector(".lesson-link")
    assert page.locator("h2").inner_text().startswith("A demonstration course")
    assert page.locator(".lesson-link").count() == 2
    assert f"0 of {TOTAL} done" in page.locator('[data-lesson="player-demo"]').inner_text()
    page.click('[data-lesson="player-demo"]')
    page.wait_for_selector(".card-inner")
    goto(page, "numbers-tail")
    page.click("#menuBtn")
    page.click("#homeBtn")
    page.wait_for_selector(".lesson-link")
    page.click('[data-lesson="player-demo"]')
    page.wait_for_selector(".card-inner")
    assert title(page) == "A normal tail"


# ---- 3.5 the quiz ---------------------------------------------------------------------------------------------

def finish_cards(page):
    page.evaluate("""() => {
      const p = window.__cardinal.player;
      p.show(0);
      for (let i = 0; i < p.cards.length; i++) {
        p.answerCurrentCorrectly();
        if (i < p.cards.length - 1) p.next();
      }
    }""")


def test_quiz_holds_back_feedback_then_scores_and_reviews(new_page, site):
    page = new_page()
    open_lesson(page, site)
    finish_cards(page)
    assert page.locator("#next").inner_text() == "Start quiz"
    page.click("#next")
    assert page.locator("#chap").inner_text() == "Quiz" and count(page) == "1 of 4"
    for i in range(4):
        assert page.locator("#next").is_disabled()
        card_id = page.locator(".card-inner").get_attribute("data-card")
        if i == 1:  # miss one on purpose
            page.fill("#numIn", "0.9")
            page.click("#numGo")
        else:
            page.evaluate("window.__cardinal.player.answerCurrentCorrectly()")
        assert page.locator(".fb.ok, .fb.no").count() == 0, "no correctness or explanation yet"
        assert page.locator(".opt.right, .opt.wrong").count() == 0
        page.click("#next")
    assert page.locator("h1").inner_text() == "3 of 4 correct"
    rows = page.locator(".miss")
    assert rows.count() == 4
    review = page.locator("#card").inner_text()
    assert "Missed" in review and "Correct answer" in review and "The sum is" in review
    assert page.locator("#next").inner_text() == "Finish"


def test_quiz_state_is_resumed_and_cleared_with_the_lesson(new_page, site):
    page = new_page()
    open_lesson(page, site)
    finish_cards(page)
    page.click("#next")
    page.evaluate("window.__cardinal.player.answerCurrentCorrectly()")
    page.reload()
    page.wait_for_selector(".card-inner")
    assert page.locator("#chap").inner_text() == "Quiz" and count(page) == "2 of 4"  # first unanswered
    page.click("#menuBtn")
    page.click("#resetLesson")
    assert title(page) == "What is a mean?"
    assert page.evaluate("JSON.parse(localStorage.getItem('cardinal:v1:demo-course/player-demo')).quiz.answers") == {}


def test_a_lesson_with_no_quiz_cards_ends_without_a_quiz(new_page, site):
    page = new_page()
    open_lesson(page, site, "no-quiz")
    page.click("#next")
    page.locator('.opt[data-written="0"]').click()
    assert page.locator("#next").inner_text() == "Finish"
    page.click("#menuBtn")
    assert page.locator('button[data-chapter="@quiz"]').count() == 0


# ---- 3.6 dagger, themes, motion, touch targets ------------------------------------------------------------------

def test_dagger_marks_added_cards_only(new_page, site):
    page = new_page()
    open_lesson(page, site)
    assert page.locator("#chap .dagger").count() == 0
    goto(page, "numbers-added")
    assert page.locator("#chap .dagger").count() == 1
    assert page.locator(".card-inner").inner_text().lower().count("source") == 0


def test_dark_mode_follows_the_system(new_page, site):
    light = new_page(color_scheme="light")
    open_lesson(light, site)
    dark = new_page(color_scheme="dark")
    open_lesson(dark, site)
    bg = lambda p: p.evaluate("getComputedStyle(document.body).backgroundColor")
    assert bg(light) == "rgb(255, 255, 255)"
    assert bg(dark) == "rgb(14, 17, 22)"


def test_reduced_motion_removes_transitions(new_page, site):
    page = new_page(reduced_motion="reduce")
    open_lesson(page, site)
    assert page.evaluate("getComputedStyle(document.querySelector('.prog i')).transitionDuration") in ("0s", "0.001s")


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_320px_phone_has_no_horizontal_scroll_and_44px_touch_targets(new_page, site, scheme):
    page = new_page(viewport={"width": 320, "height": 640}, color_scheme=scheme, has_touch=True)
    open_lesson(page, site)
    ids = page.evaluate("window.__cardinal.player.cards.map(c => c.card.id)")
    for cid in ids:
        goto(page, cid)
        page.wait_for_timeout(30)
        overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert overflow <= 0, f"{cid} overflows by {overflow}px"
        small = page.evaluate("""() => [...document.querySelectorAll('button, input, a')]
          .filter(e => e.offsetParent !== null)
          .map(e => [e.id || e.className || e.tagName, e.getBoundingClientRect().height, e.getBoundingClientRect().width])
          .filter(([, h, w]) => h < 43.5 || w < 43.5)""")
        assert small == [], f"{cid}: {small}"
    page.click("#menuBtn")
    drawer_small = page.evaluate("""() => [...document.querySelectorAll('#drawer button')]
      .map(e => [e.id || e.dataset.chapter || e.dataset.reset, e.getBoundingClientRect().height])
      .filter(([, h]) => h < 43.5)""")
    assert drawer_small == []
