"""Card revisions: every change to a card is a new row in an append-only table.

The `cards` row is the working copy (the latest revision). Learners see the latest *published*
revision, through the `learner_cards` view, so an edit that is held back, or one nobody has published
yet, never reaches them. Nothing here validates: callers decide whether a card may be published and
set its `status` before storing it.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from .. import content
from ..jsonpatch import diff
from .cards import fingerprint, is_quiz_only
from .db import now

OPS = ("create", "import", "update", "move", "publish", "delete", "rollback", "restore")


class RevisionError(ValueError):
    """Something a caller asked of a card's revisions cannot be done. `fix` says what to do instead."""

    def __init__(self, problem: str, *, fix: str | None = None, field: str | None = None):
        super().__init__(problem)
        self.problem = problem
        self.fix = fix
        self.field = field


@dataclass(frozen=True)
class Place:
    """Where a card sits in its course."""

    lesson: str
    chapter: str
    position: int


def next_rev(con: sqlite3.Connection, course_id: str, card_id: str) -> int:
    row = con.execute(
        "SELECT MAX(rev) FROM card_revisions WHERE course_id = ? AND card_id = ?", (course_id, card_id)
    ).fetchone()
    return (row[0] or 0) + 1


def is_reserved(con: sqlite3.Connection, course_id: str, card_id: str) -> bool:
    """True for the id of a card that was deleted: it has a history and no card row."""
    row = con.execute(
        "SELECT 1 FROM card_revisions r WHERE r.course_id = ? AND r.card_id = ? "
        "AND NOT EXISTS (SELECT 1 FROM cards c WHERE c.course_id = r.course_id AND c.id = r.card_id) LIMIT 1",
        (course_id, card_id),
    ).fetchone()
    return row is not None


def require_unreserved(con: sqlite3.Connection, course_id: str, card_id: str) -> None:
    """Refuse the id of a deleted card for a new card: restoring the old one keeps its history and answers."""
    if is_reserved(con, course_id, card_id):
        raise RevisionError(
            "the id belonged to a card that was deleted from this course, and a deleted card's id stays reserved",
            fix=f"restore the deleted card with `rollback_card` (course `{course_id}`, card `{card_id}`), "
                "or give the new card another id",
        )


def get(con: sqlite3.Connection, course_id: str, card_id: str, rev: int) -> sqlite3.Row | None:
    return con.execute(
        "SELECT * FROM card_revisions WHERE course_id = ? AND card_id = ? AND rev = ?", (course_id, card_id, rev)
    ).fetchone()


def latest(con: sqlite3.Connection, course_id: str, card_id: str) -> sqlite3.Row | None:
    """The newest revision, a deletion included."""
    return con.execute(
        "SELECT * FROM card_revisions WHERE course_id = ? AND card_id = ? ORDER BY rev DESC LIMIT 1", (course_id, card_id)
    ).fetchone()


def history(con: sqlite3.Connection, course_id: str, card_id: str) -> list[dict[str, Any]]:
    """A card's revisions, newest first, each with a JSON Patch from the revision before it.

    The first revision has no diff. A deleted card's history ends with its deletion. `published` marks
    the one revision learners are shown.
    """
    found = con.execute(
        "SELECT * FROM card_revisions WHERE course_id = ? AND card_id = ? ORDER BY rev", (course_id, card_id)
    ).fetchall()
    if not found:
        raise RevisionError(
            "no card with this id exists, or ever existed, in the course",
            fix="check the id with `get_course`, or find the card by lesson and number with `get_card`",
        )
    shown = con.execute(
        "SELECT published_rev FROM cards WHERE course_id = ? AND id = ?", (course_id, card_id)
    ).fetchone()
    shown_rev = shown["published_rev"] if shown else None
    out, before = [], None
    for r in found:
        now_content = json.loads(r["content_json"])
        out.append({
            "rev": r["rev"],
            "time": r["time"],
            "client": r["client"],
            "op": r["op"],
            "lesson": r["lesson_id"],
            "chapter": r["chapter_id"],
            "position": r["position"],
            "status": r["status"],
            "deleted": bool(r["deleted"]),
            "published": r["rev"] == shown_rev,
            "diff": None if before is None else diff(before, now_content),
        })
        before = now_content
    return out[::-1]


def store_card(
    con: sqlite3.Connection,
    course_id: str,
    card: dict[str, Any],
    place: Place,
    *,
    op: str,
    client: str,
) -> int:
    """Write `card` as the card's next revision and make it the working copy. Returns the revision number.

    A card whose `status` is `published` becomes what learners see; any other status leaves them with
    the revision they already had (or none).
    """
    if op not in OPS or op == "delete":
        raise RevisionError(f"{op!r} is not a way to store a card")
    card = content.canonical_card(card)
    card_id = card["id"]
    rev = next_rev(con, course_id, card_id)
    text = json.dumps(card, ensure_ascii=False)
    fp, quiz = fingerprint(card), int(is_quiz_only(card))
    con.execute(
        "INSERT INTO card_revisions (course_id, card_id, rev, time, client, op, lesson_id, chapter_id, position, deleted, "
        "status, type, quiz_only, fingerprint, content_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)",
        (course_id, card_id, rev, now(), client, op, place.lesson, place.chapter, place.position,
         card.get("status", "draft"), card["type"], quiz, fp, text),
    )
    published = rev if card.get("status") == "published" else None
    con.execute(
        "INSERT INTO cards (course_id, id, lesson_id, chapter_id, position, type, status, quiz_only, fingerprint, data, "
        "latest_rev, published_rev) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(course_id, id) DO UPDATE SET lesson_id = excluded.lesson_id, chapter_id = excluded.chapter_id, "
        "position = excluded.position, type = excluded.type, status = excluded.status, quiz_only = excluded.quiz_only, "
        "fingerprint = excluded.fingerprint, data = excluded.data, latest_rev = excluded.latest_rev, "
        "published_rev = COALESCE(excluded.published_rev, cards.published_rev)",
        (course_id, card_id, place.lesson, place.chapter, place.position, card["type"], card.get("status", "draft"),
         quiz, fp, text, rev, published),
    )
    # A card put back as a draft (a rollback of a deleted card) keeps showing the last revision it published.
    con.execute(
        "UPDATE cards SET published_rev = (SELECT MAX(rev) FROM card_revisions "
        "WHERE course_id = ? AND card_id = ? AND deleted = 0 AND status = 'published') "
        "WHERE course_id = ? AND id = ? AND published_rev IS NULL",
        (course_id, card_id, course_id, card_id),
    )
    return rev


def drop_card(con: sqlite3.Connection, course_id: str, card_id: str, *, client: str) -> int:
    """Delete a card: a last revision that keeps its content and place, then the card row goes.

    Attempts, answers and the card's history stay, and the id stays reserved.
    """
    row = con.execute("SELECT * FROM cards WHERE course_id = ? AND id = ?", (course_id, card_id)).fetchone()
    if row is None:
        raise RevisionError(f"no card {card_id} in course {course_id}")
    rev = next_rev(con, course_id, card_id)
    con.execute(
        "INSERT INTO card_revisions (course_id, card_id, rev, time, client, op, lesson_id, chapter_id, position, deleted, "
        "status, type, quiz_only, fingerprint, content_json) VALUES (?, ?, ?, ?, ?, 'delete', ?, ?, ?, 1, ?, ?, ?, ?, ?)",
        (course_id, card_id, rev, now(), client, row["lesson_id"], row["chapter_id"], row["position"], row["status"],
         row["type"], row["quiz_only"], row["fingerprint"], row["data"]),
    )
    con.execute("DELETE FROM cards WHERE course_id = ? AND id = ?", (course_id, card_id))
    return rev
