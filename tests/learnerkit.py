"""Seeding what the learner did, for the tests of the tools that read it back."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from authoringkit import COURSE, LESSON
from cardinal.server import progress

STAMP = "%Y-%m-%dT%H:%M:%S.%fZ"


def stamp_of(when: datetime) -> str:
    return when.astimezone(timezone.utc).strftime(STAMP)


def days_ago(days: float) -> str:
    """A stored timestamp from `days` days before now."""
    return stamp_of(datetime.now(timezone.utc) - timedelta(days=days))


def answer(
    db,
    card: str,
    *,
    correct: bool,
    choice: int | None = 0,
    value: float | None = None,
    raw: str | None = None,
    misconception: str | None = None,
    mode: str = "lesson",
    at: str | None = None,
    course: str = COURSE,
) -> int:
    """Record one attempt the way the player does, optionally back-dated to `at`. Returns the attempt id."""
    given: dict[str, Any] = {"choice": choice} if value is None else {"value": value, "raw": raw}
    with db.write() as con:
        stored = progress.record_attempt(
            con, course, card, mode=mode, answer=given, correct=correct, misconception=misconception,
            device=progress.Device("device-1", "a phone"),
        )["attempt"]
        if at is not None:
            con.execute("UPDATE attempts SET at = ? WHERE id = ?", (at, stored["id"]))
    return stored["id"]


def view(db, card: str, *, at: str | None = None, course: str = COURSE) -> None:
    """The learner opens a card, optionally back-dated to `at`."""
    with db.write() as con:
        lesson = con.execute(
            "SELECT lesson_id FROM learner_cards WHERE course_id = ? AND id = ?", (course, card)
        ).fetchone()["lesson_id"]
        progress.mark_seen(con, course, lesson, card)
        if at is not None:
            con.execute("UPDATE seen SET at = ? WHERE course_id = ? AND card_id = ?", (at, course, card))


def reset_lesson(db, lesson: str = LESSON, course: str = COURSE) -> None:
    with db.write() as con:
        progress.reset(con, course, lesson, scope="lesson")
