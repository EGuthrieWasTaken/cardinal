"""Small lessons and views of the database for the authoring-tool tests."""

from __future__ import annotations

import json
from typing import Any

import helpers
from cardinal.server import catalog

COURSE, LESSON = "a-course", "a-lesson"


def lesson_doc(*chapters: tuple[str, list[dict[str, Any]]], lesson_id: str = LESSON, course_id: str = COURSE,
               acronyms: tuple[str, ...] = ()) -> dict[str, Any]:
    """Lesson JSON from (chapter id, cards) pairs. Cards keep the status they were built with (drafts by default)."""
    doc = helpers.lesson(chapters=[
        {"id": cid, "title": cid.replace("-", " ").title(), "cards": cards} for cid, cards in chapters
    ])
    doc["id"] = lesson_id
    doc["title"] = lesson_id.replace("-", " ").title()
    doc["course"] = {"id": course_id, "code": "X 1", "title": "A course", "acronyms": list(acronyms)}
    return doc


def pub(card: dict[str, Any]) -> dict[str, Any]:
    return {**card, "status": "published"}


def put(db, doc: dict[str, Any], client: str = "import") -> None:
    with db.write() as con:
        catalog.import_lesson(con, doc, client=client)


def rows(db, sql: str, *args: Any) -> list[dict[str, Any]]:
    with db.connect() as con:
        return [dict(r) for r in con.execute(sql, args)]


def order(db, lesson: str = LESSON, course: str = COURSE) -> list[list[str]]:
    """Card ids by chapter, as the author sees them (every card as last saved)."""
    with db.connect() as con:
        doc = catalog.export_lesson(con, course, lesson)
    return [[c["id"] for c in ch["cards"]] for ch in doc["chapters"]]


def seen(db, lesson: str = LESSON, course: str = COURSE) -> list[list[str]]:
    """Card ids by chapter, as learners see them (published cards only)."""
    with db.connect() as con:
        doc = catalog.export_lesson(con, course, lesson, published=True)
    return [[c["id"] for c in ch["cards"]] for ch in doc["chapters"]]


def card_of(db, card_id: str, course: str = COURSE) -> dict[str, Any]:
    [row] = rows(db, "SELECT data FROM cards WHERE course_id = ? AND id = ?", course, card_id)
    return json.loads(row["data"])


def positions(db, chapter: str, lesson: str = LESSON, course: str = COURSE) -> list[int]:
    return [r["position"] for r in rows(
        db, "SELECT position FROM cards WHERE course_id = ? AND lesson_id = ? AND chapter_id = ? ORDER BY position",
        course, lesson, chapter)]


def without_status(card: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in card.items() if k != "status"}
