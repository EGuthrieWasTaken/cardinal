"""Attempts, resets, resume positions and progress summaries.

Progress is keyed by (course id, card id), never by a card's place in a lesson, so inserting,
moving or editing cards never changes which cards show as answered.

How a card's state is worked out, for each mode (`lesson` or `quiz`):

* an attempt only counts if it was made after the latest reset that named the card;
* it only counts if its answer-key fingerprint equals the card's current one, otherwise the
  card shows as unanswered ("stale") while the old attempt stays in the history;
* the first counting attempt is the answer shown (a second answer never replaces it).
"""

from __future__ import annotations

import json
import math
import sqlite3
from dataclasses import dataclass
from typing import Any, Iterable

from .catalog import is_question
from .db import now

MODES = ("lesson", "quiz")
QUIZ = "@quiz"
REVIEW = "@review"


class ProgressError(ValueError):
    """The request is well-formed JSON but does not fit the stored lesson."""


class NotFound(ProgressError):
    pass


@dataclass(frozen=True)
class Device:
    id: str | None = None
    label: str | None = None


# -- lookups --------------------------------------------------------------------------------

def _lesson_row(con: sqlite3.Connection, course: str, lesson: str) -> sqlite3.Row:
    row = con.execute("SELECT * FROM lessons WHERE course_id = ? AND id = ?", (course, lesson)).fetchone()
    if row is None:
        raise NotFound(f"no lesson {course}/{lesson}")
    return row


def _card_row(con: sqlite3.Connection, course: str, card_id: str) -> sqlite3.Row:
    """A card as learners see it: its last published revision. A card nobody has published is not found."""
    row = con.execute("SELECT * FROM learner_cards WHERE course_id = ? AND id = ?", (course, card_id)).fetchone()
    if row is None:
        raise NotFound(f"no card {card_id} in course {course}")
    return row


def _last_resets(con: sqlite3.Connection, course: str, card_ids: Iterable[str] | None = None) -> dict[str, str]:
    """card id → time of the latest reset that named it."""
    rows = con.execute(
        "SELECT card_id, MAX(at) AS at FROM reset_cards WHERE course_id = ? GROUP BY card_id", (course,)
    )
    wanted = None if card_ids is None else set(card_ids)
    return {r["card_id"]: r["at"] for r in rows if wanted is None or r["card_id"] in wanted}


# -- answers --------------------------------------------------------------------------------

def _record_of(card_type: str, a: sqlite3.Row) -> dict[str, Any]:
    """An attempt in the shape the player keeps for a shown answer."""
    if card_type == "numeric":
        return {
            "kind": "number",
            "raw": a["answer_raw"],
            "value": a["answer_number"],
            "correct": bool(a["correct"]),
            "misconception": a["misconception"],
        }
    return {
        "kind": "option",
        "choice": a["answer_index"],
        "correct": bool(a["correct"]),
        "misconception": a["misconception"],
    }


def _check_answer(card: sqlite3.Row, answer: dict[str, Any]) -> tuple[int | None, float | None, str | None]:
    data = json.loads(card["data"])
    if card["type"] == "numeric":
        value = answer.get("value")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ProgressError("a numeric answer needs a finite `value`")
        raw = answer.get("raw")
        if raw is not None and not isinstance(raw, str):
            raise ProgressError("`raw` must be the text the learner typed")
        return None, float(value), (raw[:200] if raw is not None else None)
    if card["type"] in ("multiple-choice", "drill"):
        choice = answer.get("choice")
        n = len(data.get("options") or [])
        if isinstance(choice, bool) or not isinstance(choice, int) or not 0 <= choice < n:
            raise ProgressError(f"`choice` must be a written option index from 0 to {n - 1}")
        return choice, None, None
    raise ProgressError(f"card {card['id']} is a {card['type']} card; it takes no answer")


def record_attempt(
    con: sqlite3.Connection,
    course: str,
    card_id: str,
    *,
    mode: str,
    answer: dict[str, Any],
    correct: bool,
    misconception: str | None,
    device: Device,
    source: str = "player",
) -> dict[str, Any]:
    """Store one attempt. Returns it, and the answer that now shows for the card in this mode.

    The player grades (its grading is what the learner sees); the server stores the result with
    the card's current answer-key fingerprint.
    """
    if mode not in MODES:
        raise ProgressError("`mode` must be `lesson` or `quiz`")
    card = _card_row(con, course, card_id)
    if not is_question(_card_dict(card)):
        raise ProgressError(f"card {card_id} is a {card['type']} card; it takes no answer")
    index, number, raw = _check_answer(card, answer)
    misconception = misconception[:200] if isinstance(misconception, str) and misconception else None
    at = now()
    cur = con.execute(
        "INSERT INTO attempts (course_id, lesson_id, card_id, fingerprint, rev, mode, answer_index, answer_number, "
        "answer_raw, correct, misconception, device_id, device_label, source, at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (course, card["lesson_id"], card_id, card["fingerprint"], card["rev"], mode, index, number, raw,
         int(bool(correct)), misconception, _clip(device.id, 64), _clip(device.label, 64), source, at),
    )
    stored = con.execute("SELECT * FROM attempts WHERE id = ?", (cur.lastrowid,)).fetchone()
    return {
        "attempt": attempt_json(stored, card["fingerprint"], None),
        "answer": effective_answer(con, course, card, mode),
    }


def _clip(value: str | None, n: int) -> str | None:
    return value[:n] if isinstance(value, str) and value else None


def _card_dict(card: sqlite3.Row) -> dict:
    return json.loads(card["data"])


def effective_answer(con: sqlite3.Connection, course: str, card: sqlite3.Row, mode: str) -> dict[str, Any] | None:
    reset_at = _last_resets(con, course, [card["id"]]).get(card["id"], "")
    row = con.execute(
        "SELECT * FROM attempts WHERE course_id = ? AND card_id = ? AND mode = ? AND fingerprint = ? AND at > ? "
        "ORDER BY at LIMIT 1",
        (course, card["id"], mode, card["fingerprint"], reset_at),
    ).fetchone()
    return None if row is None else _record_of(card["type"], row)


def attempt_json(a: sqlite3.Row, current_fp: str | None, reset_at: str | None) -> dict[str, Any]:
    out: dict[str, Any] = {
        "id": a["id"],
        "course": a["course_id"],
        "lesson": a["lesson_id"],
        "card": a["card_id"],
        "mode": a["mode"],
        "at": a["at"],
        "correct": bool(a["correct"]),
        "misconception": a["misconception"],
        "answer_key": a["fingerprint"],
        "device": {"id": a["device_id"], "label": a["device_label"]},
        "source": a["source"],
    }
    if a["answer_index"] is not None:
        out["answer"] = {"choice": a["answer_index"]}
    else:
        out["answer"] = {"value": a["answer_number"], "raw": a["answer_raw"]}
    out["before_reset"] = reset_at is not None and reset_at > a["at"]
    # The answer key has changed since this answer was given (the attempt itself is never edited).
    out["stale"] = current_fp is not None and current_fp != a["fingerprint"]
    return out


def attempts(
    con: sqlite3.Connection,
    course: str,
    *,
    lesson: str | None = None,
    card: str | None = None,
    mode: str | None = None,
    wrong_only: bool = False,
    since: str | None = None,
    limit: int = 200,
) -> list[dict[str, Any]]:
    """The attempt history, oldest first, each marked with whether a later reset hid it."""
    where, args = ["course_id = ?"], [course]
    for col, val in (("card_id", card), ("mode", mode)):
        if val:
            where.append(f"{col} = ?")
            args.append(val)
    if lesson:
        # Cards that have since moved to this lesson count, and so do cards since removed from it.
        where.append("(lesson_id = ? OR card_id IN (SELECT id FROM cards WHERE course_id = ? AND lesson_id = ?))")
        args.extend([lesson, course, lesson])
    if wrong_only:
        where.append("correct = 0")
    if since:
        where.append("at > ?")
        args.append(since)
    rows = con.execute(
        f"SELECT * FROM attempts WHERE {' AND '.join(where)} ORDER BY at LIMIT ?", (*args, max(1, min(limit, 5000)))
    ).fetchall()
    resets = _last_resets(con, course)
    fps = {r["id"]: r["fingerprint"] for r in con.execute("SELECT id, fingerprint FROM learner_cards WHERE course_id = ?", (course,))}
    return [attempt_json(a, fps.get(a["card_id"]), resets.get(a["card_id"])) for a in rows]


# -- seen, position, quiz -------------------------------------------------------------------

def mark_seen(con: sqlite3.Connection, course: str, lesson: str, card_id: str) -> None:
    card = _card_row(con, course, card_id)
    con.execute(
        "INSERT INTO seen (course_id, card_id, lesson_id, at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(course_id, card_id) DO UPDATE SET at = excluded.at, lesson_id = excluded.lesson_id",
        (course, card_id, card["lesson_id"], now()),
    )


def set_position(con: sqlite3.Connection, course: str, lesson: str, value: str | None) -> None:
    _lesson_row(con, course, lesson)
    if value is not None and value not in (QUIZ, REVIEW):
        card = _card_row(con, course, value)
        if card["lesson_id"] != lesson:
            raise ProgressError(f"card {value} is not in lesson {lesson}")
    con.execute(
        "INSERT INTO lesson_state (course_id, lesson_id, position, position_at) VALUES (?, ?, ?, ?) "
        "ON CONFLICT(course_id, lesson_id) DO UPDATE SET position = excluded.position, position_at = excluded.position_at",
        (course, lesson, value, now()),
    )


def set_quiz_done(con: sqlite3.Connection, course: str, lesson: str, done: bool) -> None:
    _lesson_row(con, course, lesson)
    con.execute(
        "INSERT INTO lesson_state (course_id, lesson_id, quiz_done_at) VALUES (?, ?, ?) "
        "ON CONFLICT(course_id, lesson_id) DO UPDATE SET quiz_done_at = excluded.quiz_done_at",
        (course, lesson, now() if done else None),
    )


# -- resets ---------------------------------------------------------------------------------

def reset(
    con: sqlite3.Connection, course: str, lesson: str, *, scope: str, chapter: str | None = None, device: Device = Device()
) -> dict[str, Any]:
    """Hide the shown answers of a chapter or a whole lesson. Attempts stay in the history."""
    _lesson_row(con, course, lesson)
    if scope == "chapter":
        if not chapter:
            raise ProgressError("a chapter reset needs `chapter`")
        ids = [
            r["id"]
            for r in con.execute(
                "SELECT id FROM learner_cards WHERE course_id = ? AND lesson_id = ? AND chapter_id = ? AND quiz_only = 0",
                (course, lesson, chapter),
            )
        ]
        if not con.execute(
            "SELECT 1 FROM chapters WHERE course_id = ? AND lesson_id = ? AND id = ?", (course, lesson, chapter)
        ).fetchone():
            raise NotFound(f"no chapter {chapter} in {course}/{lesson}")
    elif scope == "lesson":
        ids = [r["id"] for r in con.execute("SELECT id FROM learner_cards WHERE course_id = ? AND lesson_id = ?", (course, lesson))]
    else:
        raise ProgressError("`scope` must be `chapter` or `lesson`")
    at = now()
    cur = con.execute(
        "INSERT INTO resets (course_id, lesson_id, scope, chapter_id, device_id, at) VALUES (?, ?, ?, ?, ?, ?)",
        (course, lesson, scope, chapter if scope == "chapter" else None, _clip(device.id, 64), at),
    )
    con.executemany(
        "INSERT INTO reset_cards (reset_id, course_id, card_id, at) VALUES (?, ?, ?, ?)",
        [(cur.lastrowid, course, cid, at) for cid in ids],
    )
    if scope == "lesson":
        con.execute(
            "INSERT INTO lesson_state (course_id, lesson_id, position, position_at, quiz_done_at, reset_at) "
            "VALUES (?, ?, NULL, NULL, NULL, ?) ON CONFLICT(course_id, lesson_id) DO UPDATE SET "
            "position = NULL, position_at = NULL, quiz_done_at = NULL, reset_at = excluded.reset_at",
            (course, lesson, at),
        )
    return {"reset": cur.lastrowid, "at": at, "cards": len(ids)}


# -- state and summaries --------------------------------------------------------------------

def lesson_state(con: sqlite3.Connection, course: str, lesson: str) -> dict[str, Any]:
    """Everything a device needs to show one lesson's progress."""
    _lesson_row(con, course, lesson)
    cards = con.execute(
        "SELECT id, chapter_id, type, status, quiz_only, fingerprint FROM learner_cards "
        "WHERE course_id = ? AND lesson_id = ? ORDER BY position", (course, lesson)
    ).fetchall()
    by_id = {c["id"]: c for c in cards}
    resets = _last_resets(con, course, by_id)
    answers: dict[str, dict] = {}
    quiz_answers: dict[str, dict] = {}
    stale_lesson: set[str] = set()
    stale_quiz: set[str] = set()
    # Attempts belong to cards, not to the lesson a card was in when it was answered.
    for a in con.execute(
        "SELECT a.* FROM attempts a JOIN learner_cards c ON c.course_id = a.course_id AND c.id = a.card_id "
        "WHERE c.course_id = ? AND c.lesson_id = ? ORDER BY a.at", (course, lesson)
    ):
        card = by_id.get(a["card_id"])
        if card is None or a["at"] <= resets.get(a["card_id"], ""):
            continue
        quiz_mode = a["mode"] == "quiz"
        if a["fingerprint"] != card["fingerprint"]:
            (stale_quiz if quiz_mode else stale_lesson).add(a["card_id"])
            continue
        (quiz_answers if quiz_mode else answers).setdefault(a["card_id"], _record_of(card["type"], a))
    # Stale: answered under an older answer key and not answered again under the current one.
    stale = (stale_lesson - set(answers)) | (stale_quiz - set(quiz_answers))
    seen = {
        r["card_id"]: True
        for r in con.execute("SELECT card_id, at FROM seen WHERE course_id = ?", (course,))
        if r["card_id"] in by_id and r["at"] > resets.get(r["card_id"], "")
    }
    st = con.execute(
        "SELECT * FROM lesson_state WHERE course_id = ? AND lesson_id = ?", (course, lesson)
    ).fetchone()
    position = st["position"] if st else None
    quiz_done = bool(st and st["quiz_done_at"] and (not st["reset_at"] or st["quiz_done_at"] > st["reset_at"]))
    return {
        "position": position,
        "seen": seen,
        "answers": answers,
        "quiz": {"answers": quiz_answers, "done": quiz_done},
        "stale": sorted(stale),
        "summary": summarize(con, course, lesson, cards=cards, seen=seen, answers=answers, quiz_answers=quiz_answers,
                             quiz_done=quiz_done),
    }


def summarize(
    con: sqlite3.Connection,
    course: str,
    lesson: str,
    *,
    cards: list[sqlite3.Row],
    seen: dict[str, bool],
    answers: dict[str, dict],
    quiz_answers: dict[str, dict],
    quiz_done: bool,
) -> dict[str, Any]:
    """Counts of published cards, seen, correct and wrong since the last reset, per chapter."""

    def blank() -> dict[str, int]:
        return {"published": 0, "seen": 0, "done": 0, "correct": 0, "wrong": 0}

    chapters = {
        r["id"]: {"id": r["id"], "title": r["title"], **blank(), "quiz": {"published": 0, "correct": 0, "wrong": 0}}
        for r in con.execute(
            "SELECT id, title FROM chapters WHERE course_id = ? AND lesson_id = ? ORDER BY position", (course, lesson)
        )
    }
    total = blank()
    quiz = {"published": 0, "correct": 0, "wrong": 0, "done": quiz_done}
    for c in cards:
        if c["status"] != "published":
            continue
        ch = chapters[c["chapter_id"]]
        if c["quiz_only"]:
            rec = quiz_answers.get(c["id"])
            for bucket in (ch["quiz"], quiz):
                bucket["published"] += 1
                if rec:
                    bucket["correct" if rec["correct"] else "wrong"] += 1
            continue
        is_q = c["type"] in ("multiple-choice", "numeric", "drill")
        rec = answers.get(c["id"])
        for bucket in (ch, total):
            bucket["published"] += 1
            if c["id"] in seen:
                bucket["seen"] += 1
            if rec:
                bucket["correct" if rec["correct"] else "wrong"] += 1
            if (rec if is_q else c["id"] in seen):
                bucket["done"] += 1
    return {"lesson": total, "chapters": list(chapters.values()), "quiz": quiz}


def all_summaries(con: sqlite3.Connection) -> list[dict[str, Any]]:
    out = []
    for r in con.execute(
        "SELECT l.course_id, l.id, l.title FROM lessons l ORDER BY l.course_id, l.position, l.id"
    ).fetchall():
        st = lesson_state(con, r["course_id"], r["id"])
        out.append(
            {"course": r["course_id"], "lesson": r["id"], "title": r["title"], "position": st["position"],
             "stale": st["stale"], "summary": st["summary"]}
        )
    return out


# -- one-time upload of the progress M0 kept in the browser ---------------------------------

def upload_m0(
    con: sqlite3.Connection, course: str, lesson: str, data: dict[str, Any], device: Device
) -> dict[str, int]:
    """Turn a browser's M0 progress for a lesson into attempts labelled with that device.

    Cards the server already shows an answer for are left alone, so uploading twice, or after
    studying on the server, never duplicates or overrides anything.
    """
    _lesson_row(con, course, lesson)
    cards = {c["id"]: c for c in con.execute("SELECT * FROM learner_cards WHERE course_id = ? AND lesson_id = ?", (course, lesson))}
    counts = {"attempts": 0, "seen": 0, "skipped": 0}

    def upload(answers: dict[str, Any], mode: str) -> None:
        for card_id, rec in (answers or {}).items():
            card = cards.get(card_id)
            if card is None or not isinstance(rec, dict) or not is_question(_card_dict(card)):
                counts["skipped"] += 1
                continue
            if effective_answer(con, course, card, mode) is not None:
                counts["skipped"] += 1
                continue
            if card["type"] == "numeric":
                answer = {"value": rec.get("value"), "raw": rec.get("raw")}
            else:
                answer = {"choice": rec.get("choice")}
            try:
                record_attempt(
                    con, course, card_id, mode=mode, answer=answer, correct=bool(rec.get("correct")),
                    misconception=rec.get("misconception"), device=device, source="m0-upload",
                )
            except ProgressError:
                counts["skipped"] += 1
            else:
                counts["attempts"] += 1

    upload(data.get("answers"), "lesson")
    upload((data.get("quiz") or {}).get("answers"), "quiz")
    for card_id, flag in (data.get("seen") or {}).items():
        if flag and card_id in cards:
            mark_seen(con, course, lesson, card_id)
            counts["seen"] += 1
    pos = data.get("position")
    existing = con.execute(
        "SELECT position FROM lesson_state WHERE course_id = ? AND lesson_id = ?", (course, lesson)
    ).fetchone()
    if isinstance(pos, str) and not (existing and existing["position"]) and (pos in (QUIZ, REVIEW) or pos in cards):
        set_position(con, course, lesson, pos)
    if (data.get("quiz") or {}).get("done"):
        set_quiz_done(con, course, lesson, True)
    return counts
