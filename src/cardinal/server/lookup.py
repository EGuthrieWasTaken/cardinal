"""Finding a card, by id or by the number the player shows, and describing it for an author."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..validation.runner import validate_lesson
from . import catalog, revisions
from .cards import player_order
from .refusal import Refused


def own_card(con: sqlite3.Connection, course_id: str, card_id: str) -> sqlite3.Row:
    """The card's row, or a refusal that says whether it was deleted (and how to bring it back) or never existed."""
    row = con.execute("SELECT * FROM cards WHERE course_id = ? AND id = ?", (course_id, card_id)).fetchone()
    if row is not None:
        return row
    if revisions.is_reserved(con, course_id, card_id):
        raise Refused(
            "the card was deleted", card=card_id, fix=f"restore it with `rollback_card` (course `{course_id}`, card `{card_id}`)"
        )
    raise Refused(
        "no such card in this course", card=card_id,
        fix="check the id with `get_course`, or find the card by its number with `get_card`",
    )


def _learner_order(con: sqlite3.Connection, course_id: str, lesson_id: str) -> tuple[list[dict], list[dict]]:
    doc = catalog.export_lesson(con, course_id, lesson_id, published=True)
    if doc is None:
        raise Refused(
            "no such lesson", where=f"lesson `{course_id}/{lesson_id}`",
            fix="call `get_course` for the lesson ids, or create it with `put_lesson`",
        )
    return player_order(doc)


def number_of(con: sqlite3.Connection, course_id: str, lesson_id: str, card_id: str) -> dict[str, Any] | None:
    """The number the player shows for a card ("n of N", or the quiz's own), or None if learners do not see it."""
    flow, quiz = _learner_order(con, course_id, lesson_id)
    for ids, is_quiz in (([c["id"] for c in flow], False), ([c["id"] for c in quiz], True)):
        if card_id in ids:
            return {"n": ids.index(card_id) + 1, "of": len(ids), "quiz": is_quiz}
    return None


def card_at(con: sqlite3.Connection, course_id: str, lesson_id: str, number: int, quiz: bool) -> str:
    """The id of the card the player shows as `number` in the lesson, at this moment."""
    flow, quiz_cards = _learner_order(con, course_id, lesson_id)
    shown = quiz_cards if quiz else flow
    if not 1 <= number <= len(shown):
        kind = "quiz " if quiz else ""
        raise Refused(
            f"the lesson shows {len(shown)} numbered {kind}card{'s' if len(shown) != 1 else ''}, so there is no number {number}",
            where=f"lesson `{course_id}/{lesson_id}`", field="number",
            fix=f"numbers run 1 to {len(shown)}" if shown else "no card of this kind is published in the lesson yet",
        )
    return shown[number - 1]["id"]


def find(
    con: sqlite3.Connection, course_id: str, card: str | None, lesson: str | None, number: int | None, quiz: bool
) -> dict[str, Any]:
    """Describe a card for an author: where it is, its status and revisions, the content as last saved, what
    learners are shown if that differs, the number the player gives it, and its current validation findings."""
    if card is not None and (lesson is not None or number is not None):
        raise Refused("give either `card`, or `lesson` with `number`, not both", fix="drop the arguments you do not need")
    if card is None:
        if lesson is None or number is None:
            raise Refused(
                "say which card: its id, or the lesson and the number the player shows",
                fix="pass `card`, or both `lesson` and `number`",
            )
        if number < 1:
            raise Refused("card numbers start at 1", field="number", fix="pass the number the player shows, such as 21")
        card = card_at(con, course_id, lesson, number, quiz)
    row = own_card(con, course_id, card)
    working = json.loads(row["data"])
    seen = None
    if row["published_rev"] is not None and row["published_rev"] != row["latest_rev"]:
        published = json.loads(revisions.get(con, course_id, card, row["published_rev"])["content_json"])
        if published != working:
            seen = {"rev": row["published_rev"], "card": published}
    doc = catalog.export_lesson(con, course_id, row["lesson_id"])
    return {
        "id": card,
        "lesson": row["lesson_id"],
        "chapter": row["chapter_id"],
        "position": row["position"],
        "status": row["status"],
        "rev": row["latest_rev"],
        "published_rev": row["published_rev"],
        "number": number_of(con, course_id, row["lesson_id"], card) if row["published_rev"] is not None else None,
        "card": working,
        "learner_sees": seen,
        "findings": [f.to_dict() for f in validate_lesson(doc) if f.card_id == card],
    }
