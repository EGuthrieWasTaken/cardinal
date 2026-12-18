"""Changes to a card that need validation: rolling a card back, and what learners are shown after it.

`revisions` stores what it is given and never judges it. Here content is checked first, in the
context of its lesson (some rules look at the whole lesson), and a card is only published if it
passes. What fails is stored as a draft and the findings come back, so learners never see it.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Any

from ..validation.findings import Finding
from ..validation.gate import publish_card
from . import catalog, revisions
from .revisions import Place, RevisionError


@dataclass(frozen=True)
class Outcome:
    """What a change did to one card."""

    card: str
    rev: int
    published: bool
    findings: tuple[Finding, ...]


def judge(
    con: sqlite3.Connection, course_id: str, lesson_id: str, chapter_id: str, position: int | None, card: dict[str, Any]
) -> tuple[str, tuple[Finding, ...]]:
    """The status `card` may be stored with, and its findings, if it were put in the lesson as a draft.

    A card that asks to be published gets `published` only if validation finds no error; anything else
    is a draft. `position` is where it goes in the chapter, or None to replace the card of that id.
    """
    doc = catalog.export_lesson(con, course_id, lesson_id)
    assert doc is not None
    draft = {**card, "status": "draft"}
    for chapter in doc["chapters"]:
        if chapter["id"] != chapter_id:
            continue
        here = [i for i, c in enumerate(chapter["cards"]) if c["id"] == card["id"]]
        if here and position is None:
            chapter["cards"][here[0]] = draft
        else:
            chapter["cards"].insert(len(chapter["cards"]) if position is None else position, draft)
    result = publish_card(doc, card["id"])
    wants = card.get("status") == "published"
    return ("published" if wants and result.published else "draft"), tuple(result.findings)


def rollback(
    con: sqlite3.Connection, course_id: str, card_id: str, rev: int | None, *, client: str
) -> Outcome:
    """Write an earlier revision's content as the card's newest revision. History is never rewritten.

    A card still in its lesson keeps its place and gets back the content (`rollback`). A deleted card
    goes back into the chapter and position it left (`restore`), so its attempts count again. With no
    `rev`, a card goes back to its newest revision whose content differs from now, and a deleted card
    to what it was when deleted. The old content is published again only if it was published and
    passes validation today.
    """
    revs = revisions.history(con, course_id, card_id)  # newest first; raises for an unknown card
    newest = revs[0]
    deleted = newest["deleted"]
    row = None if deleted else con.execute(
        "SELECT * FROM cards WHERE course_id = ? AND id = ?", (course_id, card_id)
    ).fetchone()
    current = None if row is None else json.loads(row["data"])

    def content_of(n: int) -> dict[str, Any]:
        return json.loads(revisions.get(con, course_id, card_id, n)["content_json"])

    if rev is None:
        if deleted:
            rev = newest["rev"]
        else:
            rev = next((r["rev"] for r in revs if content_of(r["rev"]) != current), None)
            if rev is None:
                raise RevisionError(
                    "there is no earlier revision to roll back to; every revision says what the card says now",
                    fix="the card has only ever had this content",
                )
    target = revisions.get(con, course_id, card_id, rev)
    if target is None:
        raise RevisionError(
            f"there is no revision {rev}; the card has revisions 1 to {newest['rev']}",
            fix="call `get_card_history` to see them",
        )
    old = content_of(rev)
    if current is not None and old == current:
        raise RevisionError(
            f"revision {rev} says what the card says now, so there is nothing to roll back",
            fix="pick an earlier revision from `get_card_history`",
        )
    if deleted:
        place = Place(newest["lesson"], newest["chapter"], newest["position"])
        _check_place(con, course_id, card_id, place)
        op = "restore"
    else:
        place = Place(row["lesson_id"], row["chapter_id"], row["position"])
        op = "rollback"
    status, findings = judge(con, course_id, place.lesson, place.chapter, place.position if deleted else None, old)
    if deleted:
        place = _make_room(con, course_id, place)
    new = revisions.store_card(con, course_id, {**old, "status": status}, place, op=op, client=client)
    return Outcome(card_id, new, status == "published", findings)


def _check_place(con: sqlite3.Connection, course_id: str, card_id: str, place: Place) -> None:
    if con.execute("SELECT 1 FROM lessons WHERE course_id = ? AND id = ?", (course_id, place.lesson)).fetchone() is None:
        raise RevisionError(
            f"it was in lesson `{place.lesson}`, which does not exist now",
            fix=f"create lesson `{place.lesson}` with `put_lesson`, with chapter `{place.chapter}`, then restore the card",
        )
    if con.execute(
        "SELECT 1 FROM chapters WHERE course_id = ? AND lesson_id = ? AND id = ?", (course_id, place.lesson, place.chapter)
    ).fetchone() is None:
        raise RevisionError(
            f"it was in chapter `{place.chapter}` of lesson `{place.lesson}`, which does not exist now",
            fix=f"add chapter `{place.chapter}` to the lesson with `put_lesson`, then restore the card",
        )


def _make_room(con: sqlite3.Connection, course_id: str, place: Place) -> Place:
    """Open a slot at `place` (or at the end of the chapter if it has fewer cards) and return it."""
    count = con.execute(
        "SELECT COUNT(*) FROM cards WHERE course_id = ? AND lesson_id = ? AND chapter_id = ?",
        (course_id, place.lesson, place.chapter),
    ).fetchone()[0]
    position = min(place.position, count)
    con.execute(
        "UPDATE cards SET position = position + 1 WHERE course_id = ? AND lesson_id = ? AND chapter_id = ? AND position >= ?",
        (course_id, place.lesson, place.chapter, position),
    )
    return Place(place.lesson, place.chapter, position)
