"""Tasks 3.1–3.4: attempts, one progress state, resets, summaries and changed answer keys."""

from __future__ import annotations

import copy
import re

import pytest

import helpers
from serverkit import make_lesson

COURSE, LESSON = "a-course", "a-lesson"
PHONE = {"id": "dev-phone", "label": "Android phone"}
LAPTOP = {"id": "dev-laptop", "label": "Mac desktop"}


def options(*misconceptions, n=3):
    return [{"text": f"option {i}", **({"misconception": misconceptions[i]} if i < len(misconceptions) and misconceptions[i] else {})}
            for i in range(n)]


def quiz_card(cid="q-quiz"):
    return helpers.mc(cid, tags=["quiz"], options=options(), correct=2)


@pytest.fixture
def lesson_doc():
    return make_lesson({
        "ch-one": [
            helpers.concept("c-intro"),
            helpers.mc("q-one", options=options(None, "plug-in-mean-nonlinear", "ignores-the-prior"), correct=0),
            helpers.numeric("q-num", answer=0.25, tolerance={"value": 0.01, "kind": "absolute"},
                            wrong_values=[{"value": 0.5, "tolerance": {"value": 0.01, "kind": "absolute"}, "misconception": "forgot-to-halve"}]),
        ],
        "ch-two": [
            helpers.drill("q-drill", options=options(None, "mixes-up-the-models", n=2), correct=0),
            helpers.mc("q-two", options=options(), correct=1),
            helpers.concept("c-outro"),
            quiz_card(),
        ],
    })


@pytest.fixture
def study(client, load, lesson_doc):
    load(lesson_doc)
    return client


def pick(client, card, choice, correct, *, misconception=None, mode="lesson", device=PHONE, course=COURSE):
    return client.post("/api/attempts", json={"course": course, "card": card, "mode": mode, "device": device,
                                              "answer": {"choice": choice}, "correct": correct, "misconception": misconception})


def enter(client, card, value, correct, *, raw=None, misconception=None, mode="lesson", device=PHONE):
    return client.post("/api/attempts", json={"course": COURSE, "card": card, "mode": mode, "device": device,
                                              "answer": {"value": value, "raw": raw if raw is not None else str(value)},
                                              "correct": correct, "misconception": misconception})


def state(client, device=None):
    r = client.get(f"/api/progress/{COURSE}/{LESSON}")
    assert r.status_code == 200
    return r.json()


def history(client, **params):
    r = client.get("/api/attempts", params={"course": COURSE, **params})
    assert r.status_code == 200
    return r.json()["attempts"]


# -- 3.1 routes -----------------------------------------------------------------------------

def test_the_lesson_list_and_a_lesson_come_from_the_database(study, lesson_doc):
    assert [(x["course"], x["lesson"]) for x in study.get("/api/lessons").json()["lessons"]] == [(COURSE, LESSON)]
    got = study.get(f"/api/lessons/{COURSE}/{LESSON}").json()
    assert got["id"] == LESSON and [c["id"] for ch in got["chapters"] for c in ch["cards"]][:3] == ["c-intro", "q-one", "q-num"]


def test_unknown_lessons_cards_and_chapters_are_404(study):
    assert study.get("/api/lessons/nope/nope").status_code == 404
    assert study.get("/api/progress/nope/nope").status_code == 404
    assert pick(study, "no-such-card", 0, True).status_code == 404
    assert study.post(f"/api/progress/{COURSE}/{LESSON}/seen", json={"card": "no-such-card"}).status_code == 404
    assert study.post(f"/api/progress/{COURSE}/{LESSON}/reset", json={"scope": "chapter", "chapter": "nope"}).status_code == 404


def test_a_fresh_lesson_shows_nothing_answered_and_no_position(study):
    s = state(study)
    assert s["position"] is None and s["answers"] == {} and s["seen"] == {} and s["quiz"] == {"answers": {}, "done": False}


def test_resume_position_is_stored_per_lesson(study):
    r = study.put(f"/api/progress/{COURSE}/{LESSON}/position", json={"value": "q-two"})
    assert r.status_code == 204
    assert state(study)["position"] == "q-two"
    for sentinel in ("@quiz", "@review"):
        study.put(f"/api/progress/{COURSE}/{LESSON}/position", json={"value": sentinel})
        assert state(study)["position"] == sentinel
    assert study.put(f"/api/progress/{COURSE}/{LESSON}/position", json={"value": "no-such-card"}).status_code == 404


def test_the_lesson_resumes_on_another_device_where_it_stopped(study):
    """Stopped on a card on the laptop; the phone opens the lesson there."""
    study.put(f"/api/progress/{COURSE}/{LESSON}/position", json={"value": "q-two"})
    assert state(study)["position"] == "q-two"  # the phone fetches the same server state


def test_bad_requests_are_422_and_change_nothing(study):
    assert study.post("/api/attempts", json={"course": COURSE}).status_code == 422
    assert pick(study, "q-one", 3, True).status_code == 422          # no such option
    assert pick(study, "q-one", -1, True).status_code == 422
    assert pick(study, "q-one", True, True).status_code == 422       # a bool is not an index
    assert pick(study, "q-one", 0, True, mode="exam").status_code == 422
    raw = '{"course": "a-course", "card": "q-num", "answer": {"value": NaN}, "correct": true}'
    assert study.post("/api/attempts", content=raw, headers={"content-type": "application/json"}).status_code == 422
    assert study.post("/api/attempts", json={"course": COURSE, "card": "q-num", "answer": {"value": "0.25"}, "correct": True}).status_code == 422
    assert pick(study, "c-intro", 0, True).status_code == 422        # a concept card takes no answer
    assert history(study) == []


# -- 3.2 attempts ---------------------------------------------------------------------------

def test_a_wrong_option_is_stored_with_its_misconception_card_and_time(study, lesson_doc):
    r = pick(study, "q-one", 1, False, misconception="plug-in-mean-nonlinear")
    assert r.status_code == 200
    (a,) = history(study)
    assert (a["card"], a["answer"], a["correct"], a["misconception"], a["mode"]) == (
        "q-one", {"choice": 1}, False, "plug-in-mean-nonlinear", "lesson")
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}Z", a["at"])
    assert a["device"] == PHONE and a["source"] == "player"
    # the shown answer is the same record the player keeps
    assert state(study)["answers"]["q-one"] == {"kind": "option", "choice": 1, "correct": False,
                                                "misconception": "plug-in-mean-nonlinear"}


def test_a_correct_option_has_no_misconception(study):
    pick(study, "q-one", 0, True)
    (a,) = history(study)
    assert a["correct"] is True and a["misconception"] is None


def test_numeric_answers_store_the_number_and_what_was_typed(study):
    enter(study, "q-num", 0.5, False, raw="1/2", misconception="forgot-to-halve")
    enter(study, "q-num", 0.25, True, raw="0.25")
    first, second = history(study)
    assert first["answer"] == {"value": 0.5, "raw": "1/2"} and first["misconception"] == "forgot-to-halve" and first["correct"] is False
    assert second["answer"] == {"value": 0.25, "raw": "0.25"} and second["correct"] is True
    assert state(study)["answers"]["q-num"] == {"kind": "number", "raw": "1/2", "value": 0.5, "correct": False,
                                                "misconception": "forgot-to-halve"}


def test_drill_cards_store_a_written_option_index(study):
    pick(study, "q-drill", 1, False, misconception="mixes-up-the-models")
    (a,) = history(study)
    assert a["card"] == "q-drill" and a["answer"] == {"choice": 1} and a["misconception"] == "mixes-up-the-models"


def test_each_attempt_records_the_answer_key_it_was_answered_under(study):
    from cardinal.server.catalog import fingerprint

    pick(study, "q-one", 0, True)
    enter(study, "q-num", 0.25, True)
    keys = {a["card"]: a["answer_key"] for a in history(study)}
    cards = {c["id"]: c for c in study.get(f"/api/lessons/{COURSE}/{LESSON}").json()["chapters"][0]["cards"]}
    assert keys == {"q-one": fingerprint(cards["q-one"]), "q-num": fingerprint(cards["q-num"])}
    assert keys["q-one"] != keys["q-num"]


def test_quiz_attempts_are_kept_apart_from_lesson_attempts(study):
    pick(study, "q-quiz", 0, False, mode="quiz")
    pick(study, "q-quiz", 2, True, mode="quiz")
    s = state(study)
    assert s["answers"] == {}
    assert s["quiz"]["answers"]["q-quiz"]["choice"] == 0, "the first answer counts"
    assert [a["mode"] for a in history(study)] == ["quiz", "quiz"]
    assert [a["mode"] for a in history(study, mode="lesson")] == []


def test_the_first_answer_counts_and_the_second_stays_in_the_history(study):
    first = pick(study, "q-one", 1, False, misconception="plug-in-mean-nonlinear").json()
    second = pick(study, "q-one", 0, True, device=LAPTOP).json()
    assert first["answer"]["choice"] == second["answer"]["choice"] == 1
    assert state(study)["answers"]["q-one"]["choice"] == 1
    assert [(a["answer"]["choice"], a["device"]["label"]) for a in history(study)] == [(1, "Android phone"), (0, "Mac desktop")]


def test_the_history_can_be_filtered_to_wrong_answers_of_a_card(study):
    pick(study, "q-one", 1, False, misconception="plug-in-mean-nonlinear")
    pick(study, "q-two", 1, True)
    enter(study, "q-num", 0.1, False)
    assert [a["card"] for a in history(study, wrong=True)] == ["q-one", "q-num"]
    assert [a["card"] for a in history(study, card="q-two")] == ["q-two"]
    assert len(history(study, lesson=LESSON)) == 3 and history(study, lesson="elsewhere") == []
    cutoff = history(study)[0]["at"]
    assert [a["card"] for a in history(study, since=cutoff)] == ["q-two", "q-num"]


# -- one progress state across devices ------------------------------------------------------

def test_answers_given_on_the_phone_show_on_the_laptop(study):
    for cid, choice in (("q-one", 0), ("q-two", 1)):
        pick(study, cid, choice, True, device=PHONE)
    study.post(f"/api/progress/{COURSE}/{LESSON}/seen", json={"card": "c-intro"})
    laptop = state(study)  # a different device fetches the same server state
    assert set(laptop["answers"]) == {"q-one", "q-two"} and laptop["seen"] == {"c-intro": True}
    assert laptop["answers"]["q-one"]["choice"] == 0


def test_the_quiz_finishing_is_shared_too(study):
    study.put(f"/api/progress/{COURSE}/{LESSON}/quiz-done", json={"done": True})
    assert state(study)["quiz"]["done"] is True


# -- progress keyed by card id --------------------------------------------------------------

def reimport(load, lesson_doc, edit):
    doc = copy.deepcopy(lesson_doc)
    edit(doc)
    load(doc)
    return doc


def answered_ids(client):
    return set(state(client)["answers"])


def test_a_card_inserted_before_answered_cards_leaves_them_answered(study, load, lesson_doc):
    for cid in ("q-drill", "q-two"):
        pick(study, cid, 0 if cid == "q-drill" else 1, True)
    new = {**helpers.mc("q-new", options=options()), "status": "published"}
    reimport(load, lesson_doc, lambda d: d["chapters"][1]["cards"].insert(0, new))
    s = state(study)
    assert set(s["answers"]) == {"q-drill", "q-two"} and "q-new" not in s["answers"]
    assert s["summary"]["chapters"][1]["published"] == 4  # the quiz card is counted apart


def test_an_answered_card_moved_to_another_chapter_still_shows_answered(study, load, lesson_doc):
    pick(study, "q-one", 0, True)

    def move(d):
        card = d["chapters"][0]["cards"].pop(1)
        d["chapters"][1]["cards"].append(card)

    reimport(load, lesson_doc, move)
    s = state(study)
    assert "q-one" in s["answers"]
    by_chapter = {c["id"]: c for c in s["summary"]["chapters"]}
    assert by_chapter["ch-two"]["correct"] == 1 and by_chapter["ch-one"]["correct"] == 0


def test_an_answered_card_moved_to_another_lesson_keeps_its_answer(study, load, lesson_doc):
    pick(study, "q-one", 0, True)
    other = make_lesson({"ch-x": [helpers.concept("c-x")]}, lesson_id="second-lesson")
    first = copy.deepcopy(lesson_doc)
    moved = first["chapters"][0]["cards"].pop(1)
    other["chapters"][0]["cards"].append(moved)
    from cardinal.server.catalog import import_lesson
    from cardinal.server.db import Database

    db = Database(study.app.state.db.data_dir)
    with db.write() as con:
        import_lesson(con, first, batch=frozenset({(COURSE, LESSON), (COURSE, "second-lesson")}))
        import_lesson(con, other, batch=frozenset({(COURSE, LESSON), (COURSE, "second-lesson")}))
    assert "q-one" not in state(study)["answers"]
    assert study.get(f"/api/progress/{COURSE}/second-lesson").json()["answers"]["q-one"]["choice"] == 0
    assert [a["card"] for a in history(study, lesson="second-lesson")] == ["q-one"]


def test_editing_a_card_without_touching_its_answer_key_keeps_it_answered(study, load, lesson_doc):
    pick(study, "q-one", 0, True)
    reimport(load, lesson_doc, lambda d: d["chapters"][0]["cards"][1].update(
        title="A better title", body="Reworded.", explanation="A clearer explanation."))
    assert "q-one" in state(study)["answers"] and state(study)["stale"] == []
    assert study.get(f"/api/lessons/{COURSE}/{LESSON}").json()["chapters"][0]["cards"][1]["title"] == "A better title"


def test_a_removed_card_keeps_its_attempts_in_the_history(study, load, lesson_doc):
    pick(study, "q-one", 1, False, misconception="plug-in-mean-nonlinear")
    reimport(load, lesson_doc, lambda d: d["chapters"][0]["cards"].pop(1))
    assert "q-one" not in state(study)["answers"]
    assert [a["card"] for a in history(study)] == ["q-one"]


# -- 3.3 resets keep the history ------------------------------------------------------------

def reset(client, **body):
    r = client.post(f"/api/progress/{COURSE}/{LESSON}/reset", json={"device": PHONE, **body})
    assert r.status_code == 200, r.text
    return r.json()


def test_resetting_a_chapter_clears_its_answers_but_keeps_the_three_wrong_attempts(study):
    pick(study, "q-one", 1, False, misconception="plug-in-mean-nonlinear")
    pick(study, "q-one", 2, False, misconception="ignores-the-prior")  # a second try, still in the history
    enter(study, "q-num", 0.5, False, misconception="forgot-to-halve")
    pick(study, "q-two", 1, True)
    for cid in ("c-intro", "q-one"):
        study.post(f"/api/progress/{COURSE}/{LESSON}/seen", json={"card": cid})
    assert reset(study, scope="chapter", chapter="ch-one")["cards"] == 3

    s = state(study)
    assert set(s["answers"]) == {"q-two"}, "chapter one shows as unanswered, chapter two is untouched"
    assert s["seen"] == {}
    wrong = history(study, wrong=True)
    assert len(wrong) == 3
    assert [a["before_reset"] for a in wrong] == [True, True, True]
    assert history(study, card="q-two")[0]["before_reset"] is False


def test_answers_after_a_reset_count_and_the_old_ones_stay_marked(study):
    pick(study, "q-one", 1, False, misconception="plug-in-mean-nonlinear")
    reset(study, scope="chapter", chapter="ch-one")
    pick(study, "q-one", 0, True)
    assert state(study)["answers"]["q-one"]["choice"] == 0
    assert [(a["answer"]["choice"], a["before_reset"]) for a in history(study)] == [(1, True), (0, False)]


def test_a_lesson_reset_clears_answers_quiz_seen_and_position(study):
    pick(study, "q-one", 0, True)
    pick(study, "q-quiz", 2, True, mode="quiz")
    study.post(f"/api/progress/{COURSE}/{LESSON}/seen", json={"card": "c-intro"})
    study.put(f"/api/progress/{COURSE}/{LESSON}/position", json={"value": "@review"})
    study.put(f"/api/progress/{COURSE}/{LESSON}/quiz-done", json={"done": True})
    reset(study, scope="lesson")
    s = state(study)
    assert s["answers"] == {} and s["quiz"] == {"answers": {}, "done": False} and s["seen"] == {} and s["position"] is None
    assert all(a["before_reset"] for a in history(study)) and len(history(study)) == 2
    # finishing the quiz again after the reset counts
    study.put(f"/api/progress/{COURSE}/{LESSON}/quiz-done", json={"done": True})
    assert state(study)["quiz"]["done"] is True


def test_a_chapter_reset_does_not_clear_the_quiz(study):
    pick(study, "q-quiz", 2, True, mode="quiz")
    study.put(f"/api/progress/{COURSE}/{LESSON}/quiz-done", json={"done": True})
    reset(study, scope="chapter", chapter="ch-two")
    assert state(study)["quiz"]["done"] is True and "q-quiz" in state(study)["quiz"]["answers"]


def test_a_reset_only_names_the_cards_the_chapter_held_at_that_time(study, load, lesson_doc):
    pick(study, "q-two", 1, True)
    reset(study, scope="chapter", chapter="ch-one")
    assert "q-two" in state(study)["answers"]


# -- 3.4 summaries --------------------------------------------------------------------------

def twelve_card_lesson():
    cards = [helpers.concept(f"c-{i}") if i % 3 == 0 else helpers.mc(f"q-{i}", options=options(), correct=0) for i in range(12)]
    return make_lesson({"ch-one": cards, "ch-two": [helpers.concept("c-last")]})


def test_a_chapter_summary_reports_published_seen_correct_and_wrong(client, load):
    load(twelve_card_lesson())
    ids = [f"c-{i}" if i % 3 == 0 else f"q-{i}" for i in range(12)]
    for cid in ids[:9]:
        client.post(f"/api/progress/{COURSE}/{LESSON}/seen", json={"card": cid})
    questions = [cid for cid in ids if cid.startswith("q-")]
    for cid in questions[:5]:
        pick(client, cid, 0, True)
    for cid in questions[5:7]:
        pick(client, cid, 1, False)
    chapter = {c["id"]: c for c in state(client)["summary"]["chapters"]}["ch-one"]
    assert (chapter["published"], chapter["seen"], chapter["correct"], chapter["wrong"]) == (12, 9, 5, 2)
    lesson = state(client)["summary"]["lesson"]
    assert (lesson["published"], lesson["seen"], lesson["correct"], lesson["wrong"]) == (13, 9, 5, 2)


def test_summaries_count_only_published_cards_and_keep_quiz_cards_apart(study, load, lesson_doc):
    def add_draft(d):
        d["chapters"][0]["cards"].append({**helpers.mc("q-draft", options=options()), "status": "draft"})

    reimport(load, lesson_doc, add_draft)
    pick(study, "q-quiz", 2, True, mode="quiz")
    summary = state(study)["summary"]
    assert summary["lesson"]["published"] == 6  # 2 chapters: 3 + 3, quiz card and draft excluded
    assert summary["quiz"] == {"published": 1, "correct": 1, "wrong": 0, "done": False}
    ch_two = {c["id"]: c for c in summary["chapters"]}["ch-two"]
    assert ch_two["quiz"] == {"published": 1, "correct": 1, "wrong": 0}


def test_every_lessons_summary_is_available_in_one_call(study):
    pick(study, "q-one", 0, True)
    (row,) = study.get("/api/progress").json()["lessons"]
    assert (row["course"], row["lesson"]) == (COURSE, LESSON) and row["position"] is None
    assert row["summary"]["lesson"]["correct"] == 1 and row["summary"]["quiz"]["published"] == 1


def test_the_summary_follows_resets(client, load):
    load(twelve_card_lesson())
    pick(client, "q-1", 0, True)
    assert state(client)["summary"]["lesson"]["correct"] == 1
    reset(client, scope="lesson")
    assert state(client)["summary"]["lesson"]["correct"] == 0


# -- 3.4 stale answers ----------------------------------------------------------------------

def test_a_corrected_answer_key_makes_the_card_show_as_unanswered(study, load, lesson_doc):
    pick(study, "q-one", 0, True)
    enter(study, "q-num", 0.25, True)
    before = history(study, card="q-one")[0]
    reimport(load, lesson_doc, lambda d: d["chapters"][0]["cards"][1].update(correct=1))
    s = state(study)
    assert "q-one" not in s["answers"] and "q-num" in s["answers"]
    assert s["stale"] == ["q-one"]
    after = history(study, card="q-one")[0]
    assert after["answer_key"] == before["answer_key"], "the old attempt keeps the key version it was answered under"
    assert (after["answer"], after["correct"]) == (before["answer"], before["correct"]) == ({"choice": 0}, True)
    assert after["stale"] is True and before["stale"] is False
    chapter = {c["id"]: c for c in s["summary"]["chapters"]}["ch-one"]
    assert chapter["correct"] == 1 and chapter["wrong"] == 0


def test_answering_a_card_again_under_the_new_key_counts(study, load, lesson_doc):
    pick(study, "q-one", 0, True)
    reimport(load, lesson_doc, lambda d: d["chapters"][0]["cards"][1].update(correct=1))
    pick(study, "q-one", 0, False)  # under the corrected key, option 0 is wrong
    s = state(study)
    assert s["answers"]["q-one"]["correct"] is False and s["stale"] == []
    assert [(a["correct"], a["stale"]) for a in history(study, card="q-one")] == [(True, True), (False, False)]


@pytest.mark.parametrize(
    "edit",
    [
        lambda c: c.update(answer=0.3),
        lambda c: c.update(tolerance={"value": 0.5, "kind": "absolute"}),
        lambda c: c.update(wrong_values=[]),
    ],
)
def test_numeric_answer_key_changes_make_the_card_stale(study, load, lesson_doc, edit):
    enter(study, "q-num", 0.25, True)
    reimport(load, lesson_doc, lambda d: edit(d["chapters"][0]["cards"][2]))
    assert "q-num" not in state(study)["answers"] and state(study)["stale"] == ["q-num"]


@pytest.mark.parametrize(
    "edit",
    [
        lambda c: c["options"][1].update(text="changed text"),
        lambda c: c["options"][1].update(misconception="another-tag"),
        lambda c: c["options"].reverse(),
        lambda c: c.update(correct=2),
    ],
)
def test_option_answer_key_changes_make_the_card_stale(study, load, lesson_doc, edit):
    pick(study, "q-one", 0, True)
    reimport(load, lesson_doc, lambda d: edit(d["chapters"][0]["cards"][1]))
    assert "q-one" not in state(study)["answers"] and state(study)["stale"] == ["q-one"]


def test_reverting_the_key_makes_the_old_answer_count_again(study, load, lesson_doc):
    pick(study, "q-one", 0, True)
    reimport(load, lesson_doc, lambda d: d["chapters"][0]["cards"][1].update(correct=1))
    assert "q-one" not in state(study)["answers"]
    load(lesson_doc)
    assert state(study)["answers"]["q-one"]["choice"] == 0 and state(study)["stale"] == []


def test_stale_cards_do_not_hide_a_reset(study, load, lesson_doc):
    pick(study, "q-one", 0, True)
    reimport(load, lesson_doc, lambda d: d["chapters"][0]["cards"][1].update(correct=1))
    reset(study, scope="chapter", chapter="ch-one")
    assert state(study)["stale"] == []


# -- the one-time upload of M0 browser progress ---------------------------------------------

M0 = {
    "v": 1, "position": "q-two",
    "seen": {"c-intro": True, "q-one": True, "gone-card": True},
    "answers": {
        "q-one": {"kind": "option", "choice": 1, "correct": False, "misconception": "plug-in-mean-nonlinear"},
        "q-num": {"kind": "number", "raw": "1/4", "value": 0.25, "correct": True, "misconception": None},
        "gone-card": {"kind": "option", "choice": 0, "correct": True},
    },
    "quiz": {"answers": {"q-quiz": {"kind": "option", "choice": 2, "correct": True}}, "done": True},
}


def upload(client, data=M0, device=PHONE):
    r = client.post(f"/api/progress/{COURSE}/{LESSON}/upload", json={"data": data, "device": device})
    assert r.status_code == 200, r.text
    return r.json()


def test_m0_progress_uploads_as_attempts_labelled_with_the_device(study):
    counts = upload(study)
    assert counts == {"attempts": 3, "seen": 2, "skipped": 1}
    s = state(study)
    assert s["answers"]["q-one"]["choice"] == 1 and s["answers"]["q-num"]["value"] == 0.25
    assert s["quiz"]["answers"]["q-quiz"]["correct"] is True and s["quiz"]["done"] is True
    assert s["seen"] == {"c-intro": True, "q-one": True} and s["position"] == "q-two"
    assert {(a["source"], a["device"]["label"]) for a in history(study)} == {("m0-upload", "Android phone")}
    wrong = history(study, wrong=True)[0]
    assert wrong["misconception"] == "plug-in-mean-nonlinear"


def test_uploading_twice_adds_nothing(study):
    upload(study)
    again = upload(study)
    assert again["attempts"] == 0 and len(history(study)) == 3


def test_an_upload_never_overrides_what_the_server_already_shows(study):
    pick(study, "q-one", 0, True, device=LAPTOP)
    study.put(f"/api/progress/{COURSE}/{LESSON}/position", json={"value": "c-outro"})
    upload(study)
    s = state(study)
    assert s["answers"]["q-one"]["choice"] == 0 and s["position"] == "c-outro"
    assert len(history(study, card="q-one")) == 1
