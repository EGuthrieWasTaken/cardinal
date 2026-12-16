"""Lessons in the database: import from lesson JSON, export back, list and look up.

A lesson is stored as rows (lesson, chapters, cards) with each card kept as its canonical JSON,
so `export_lesson` reproduces an imported file byte for byte.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .. import content
from .db import Database, now

QUESTION_TYPES = ("multiple-choice", "numeric", "drill")


def is_question(card: dict) -> bool:
    return card.get("type") in QUESTION_TYPES


def is_quiz_only(card: dict) -> bool:
    """Question cards tagged `quiz` are asked in the lesson-end quiz, not in the chapter flow."""
    return is_question(card) and "quiz" in (card.get("tags") or [])


def fingerprint(card: dict) -> str:
    """A short hash of what makes an answer right or wrong, so an edit to it can be detected.

    Only the type-specific answer key counts: option text, option misconception tags and the
    correct index for option cards; the answer, tolerance and wrong values for numeric cards.
    Titles, explanations, widgets and other edits never change it.
    """
    kind = card.get("type")
    if kind in ("multiple-choice", "drill"):
        key: Any = {
            "t": kind,
            "options": [
                {"text": o.get("text"), "misconception": o.get("misconception")}
                for o in card.get("options") or []
            ],
            "correct": card.get("correct"),
        }
    elif kind == "numeric":
        key = {
            "t": kind,
            "answer": card.get("answer"),
            "tolerance": card.get("tolerance"),
            "wrong_values": card.get("wrong_values") or [],
        }
    else:
        key = {"t": kind}
    blob = json.dumps(key, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class ImportResult:
    course: str
    lesson: str
    chapters: int
    cards: int
    created: bool


class CatalogError(ValueError):
    pass


def import_lesson(
    con: sqlite3.Connection,
    lesson: dict,
    *,
    position: int | None = None,
    batch: frozenset[tuple[str, str]] = frozenset(),
) -> ImportResult:
    """Insert or replace one lesson. Attempts and progress are untouched: they key on card ids.

    A card id that another lesson of the course still holds is refused unless that lesson is
    imported in the same `batch` (which is how cards move between lessons).
    Must run inside a write transaction (`Database.write`).
    """
    lesson = content.canonical(lesson)
    course = lesson["course"]
    cid, lid = course["id"], lesson["id"]
    for ch in lesson["chapters"]:
        for card in ch["cards"]:
            owner = con.execute("SELECT lesson_id FROM cards WHERE course_id = ? AND id = ?", (cid, card["id"])).fetchone()
            if owner and owner["lesson_id"] != lid and (cid, owner["lesson_id"]) not in batch:
                raise CatalogError(
                    f"card `{card['id']}` is in lesson `{owner['lesson_id']}` of course `{cid}`; "
                    f"import that lesson in the same command to move the card to `{lid}`"
                )
    existing = con.execute("SELECT position FROM lessons WHERE course_id = ? AND id = ?", (cid, lid)).fetchone()
    if position is None:
        if existing:
            position = existing["position"]
        else:
            row = con.execute("SELECT COALESCE(MAX(position), -1) + 1 FROM lessons WHERE course_id = ?", (cid,)).fetchone()
            position = row[0]
    con.execute(
        "INSERT INTO courses (id, code, title) VALUES (?, ?, ?) "
        "ON CONFLICT(id) DO UPDATE SET code = excluded.code, title = excluded.title",
        (cid, course.get("code"), course["title"]),
    )
    con.execute(
        "INSERT INTO lessons (course_id, id, title, position, schema_version, course_json, imported_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(course_id, id) DO UPDATE SET title = excluded.title, position = excluded.position, "
        "schema_version = excluded.schema_version, course_json = excluded.course_json, imported_at = excluded.imported_at",
        (cid, lid, lesson["title"], position, lesson["schema_version"], json.dumps(course, ensure_ascii=False), now()),
    )
    con.execute("DELETE FROM chapters WHERE course_id = ? AND lesson_id = ?", (cid, lid))
    keep: list[str] = []
    n_cards = 0
    for ci, chapter in enumerate(lesson["chapters"]):
        con.execute(
            "INSERT INTO chapters (course_id, lesson_id, id, title, position) VALUES (?, ?, ?, ?, ?)",
            (cid, lid, chapter["id"], chapter["title"], ci),
        )
        for pi, card in enumerate(chapter["cards"]):
            keep.append(card["id"])
            n_cards += 1
            con.execute(
                "INSERT INTO cards (course_id, id, lesson_id, chapter_id, position, type, status, quiz_only, fingerprint, data) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(course_id, id) DO UPDATE SET lesson_id = excluded.lesson_id, chapter_id = excluded.chapter_id, "
                "position = excluded.position, type = excluded.type, status = excluded.status, quiz_only = excluded.quiz_only, "
                "fingerprint = excluded.fingerprint, data = excluded.data",
                (
                    cid, card["id"], lid, chapter["id"], pi, card["type"], card["status"],
                    int(is_quiz_only(card)), fingerprint(card), json.dumps(card, ensure_ascii=False),
                ),
            )
    # Cards this lesson no longer holds go away (a card moved to another lesson was already
    # re-pointed above, or will be when that lesson is imported). Attempts stay forever.
    marks = ",".join("?" for _ in keep)
    con.execute(
        f"DELETE FROM cards WHERE course_id = ? AND lesson_id = ? AND id NOT IN ({marks or 'NULL'})",
        (cid, lid, *keep),
    )
    return ImportResult(cid, lid, len(lesson["chapters"]), n_cards, existing is None)


def import_files(db: Database, files: list[Path]) -> list[ImportResult]:
    """Import lesson files in one transaction: all of them, or none."""
    lessons = [content.read_lesson(f) for f in files]
    results: list[ImportResult] = []
    batch = frozenset((lesson["course"]["id"], lesson["id"]) for lesson in lessons)
    with db.write() as con:
        for lesson in lessons:
            results.append(import_lesson(con, lesson, batch=batch))
    return results


def export_lesson(con: sqlite3.Connection, course_id: str, lesson_id: str) -> dict | None:
    row = con.execute(
        "SELECT * FROM lessons WHERE course_id = ? AND id = ?", (course_id, lesson_id)
    ).fetchone()
    if row is None:
        return None
    chapters = []
    for ch in con.execute(
        "SELECT * FROM chapters WHERE course_id = ? AND lesson_id = ? ORDER BY position", (course_id, lesson_id)
    ):
        cards = [
            json.loads(r["data"])
            for r in con.execute(
                "SELECT data FROM cards WHERE course_id = ? AND lesson_id = ? AND chapter_id = ? ORDER BY position",
                (course_id, lesson_id, ch["id"]),
            )
        ]
        chapters.append({"id": ch["id"], "title": ch["title"], "cards": cards})
    return content.canonical(
        {
            "schema_version": row["schema_version"],
            "id": lesson_id,
            "title": row["title"],
            "course": json.loads(row["course_json"]),
            "chapters": chapters,
        }
    )


def export_text(con: sqlite3.Connection, course_id: str, lesson_id: str) -> str | None:
    lesson = export_lesson(con, course_id, lesson_id)
    return None if lesson is None else content.dumps(lesson)


def list_lessons(con: sqlite3.Connection) -> list[dict]:
    rows = con.execute(
        "SELECT l.course_id, l.id, l.title, c.code AS course_code, c.title AS course_title "
        "FROM lessons l JOIN courses c ON c.id = l.course_id ORDER BY c.id, l.position, l.id"
    ).fetchall()
    return [
        {
            "course": r["course_id"],
            "lesson": r["id"],
            "title": r["title"],
            "course_code": r["course_code"],
            "course_title": r["course_title"],
        }
        for r in rows
    ]


def lesson_files(path: Path) -> list[Path]:
    """The lesson JSON files under a file or folder, in the order they should be listed.

    A folder's `index.json` (the M0 catalog) sets the order of the lessons it names; any other
    lesson files follow, sorted by path.
    """
    path = Path(path)
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise CatalogError(f"{path} is not a file or folder")
    found = sorted(p for p in path.rglob("*.json") if p.name != "index.json")
    index = path / "index.json"
    if index.is_file():
        try:
            listed = [path / name for name in json.loads(index.read_text(encoding="utf-8")).get("lessons", [])]
        except (OSError, ValueError, AttributeError):
            listed = []
        first = [p for p in listed if p in set(found)]
        return first + [p for p in found if p not in set(first)]
    return found
