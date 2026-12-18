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
from . import revisions
from .cards import QUESTION_TYPES, fingerprint, is_question, is_quiz_only  # noqa: F401  (re-exported)
from .db import Database, now

@dataclass(frozen=True)
class ImportResult:
    course: str
    lesson: str
    chapters: int
    cards: int
    created: bool
    #: Cards this lesson no longer holds that were not deleted yet because other lessons are being
    #: imported with it (one of them may take the card over). `prune` deletes the ones nobody took.
    dropped: tuple[str, ...] = ()


class CatalogError(ValueError):
    pass


def import_lesson(
    con: sqlite3.Connection,
    lesson: dict,
    *,
    position: int | None = None,
    batch: frozenset[tuple[str, str]] = frozenset(),
    client: str = "import",
) -> ImportResult:
    """Insert or replace one lesson. Attempts and progress are untouched: they key on card ids.

    Each card whose content differs from what is stored, or that moved to another chapter or lesson,
    gets a new revision; the others are left alone, so importing the same lesson twice changes nothing.
    A card id that another lesson of the course still holds is refused unless that lesson is
    imported in the same `batch` (which is how cards move between lessons), and so is the id of a
    deleted card. Must run inside a write transaction (`Database.write`).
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
            if owner is None and revisions.is_reserved(con, cid, card["id"]):
                raise CatalogError(
                    f"card `{card['id']}` was deleted from course `{cid}` and its id stays reserved; "
                    "restore it with the `rollback_card` tool, or give the new card another id"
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
            _store_imported(con, cid, card, revisions.Place(lid, chapter["id"], pi), client)
    # Cards this lesson no longer holds go away, with a last revision. Attempts stay forever. When
    # other lessons are imported in the same batch, one of them may take a card over, so wait.
    marks = ",".join("?" for _ in keep)
    gone = [
        r["id"]
        for r in con.execute(
            f"SELECT id FROM cards WHERE course_id = ? AND lesson_id = ? AND id NOT IN ({marks or 'NULL'})", (cid, lid, *keep)
        )
    ]
    others = any(key != (cid, lid) for key in batch)
    if not others:
        for card_id in gone:
            revisions.drop_card(con, cid, card_id, client=client)
        gone = []
    return ImportResult(cid, lid, len(lesson["chapters"]), n_cards, existing is None, tuple(gone))


def _store_imported(con: sqlite3.Connection, course_id: str, card: dict, place: revisions.Place, client: str) -> None:
    """Store one imported card, recording a revision only when something worth recording changed."""
    row = con.execute(
        "SELECT lesson_id, chapter_id, data FROM cards WHERE course_id = ? AND id = ?", (course_id, card["id"])
    ).fetchone()
    if row is not None and json.loads(row["data"]) == card and (row["lesson_id"], row["chapter_id"]) == (place.lesson, place.chapter):
        # Unchanged. Its position may still shift because a card was inserted before it; that is not a change.
        con.execute("UPDATE cards SET position = ? WHERE course_id = ? AND id = ?", (place.position, course_id, card["id"]))
        return
    revisions.store_card(con, course_id, card, place, op="import", client=client)


def prune(con: sqlite3.Connection, results: list[ImportResult], *, client: str = "import") -> None:
    """Delete the cards that the lessons of one batch dropped and none of them took over."""
    for result in results:
        for card_id in result.dropped:
            row = con.execute("SELECT lesson_id FROM cards WHERE course_id = ? AND id = ?", (result.course, card_id)).fetchone()
            if row is not None and row["lesson_id"] == result.lesson:
                revisions.drop_card(con, result.course, card_id, client=client)


def import_files(db: Database, files: list[Path], *, client: str = "import") -> list[ImportResult]:
    """Import lesson files in one transaction: all of them, or none."""
    lessons = [content.read_lesson(f) for f in files]
    results: list[ImportResult] = []
    batch = frozenset((lesson["course"]["id"], lesson["id"]) for lesson in lessons)
    with db.write() as con:
        for lesson in lessons:
            results.append(import_lesson(con, lesson, batch=batch, client=client))
        prune(con, results, client=client)
    return results


def export_lesson(con: sqlite3.Connection, course_id: str, lesson_id: str, *, published: bool = False) -> dict | None:
    """A lesson as lesson JSON.

    By default every card as last saved, drafts and held-back edits included (what an export keeps).
    With `published`, only the cards that have been published, each as it was last published (what
    learners are shown).
    """
    row = con.execute(
        "SELECT * FROM lessons WHERE course_id = ? AND id = ?", (course_id, lesson_id)
    ).fetchone()
    if row is None:
        return None
    table = "learner_cards" if published else "cards"
    chapters = []
    for ch in con.execute(
        "SELECT * FROM chapters WHERE course_id = ? AND lesson_id = ? ORDER BY position", (course_id, lesson_id)
    ):
        cards = [
            json.loads(r["data"])
            for r in con.execute(
                f"SELECT data FROM {table} WHERE course_id = ? AND lesson_id = ? AND chapter_id = ? ORDER BY position",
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
