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
from .cards import (  # noqa: F401  (some are re-exported)
    DEFAULT_SCOPE, QUESTION_TYPES, RESERVED_COURSE, fingerprint, is_question, is_quiz_only,
)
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
    if cid == DEFAULT_SCOPE and con.execute("SELECT 1 FROM courses WHERE id = ?", (cid,)).fetchone() is None:
        raise CatalogError(f"{RESERVED_COURSE}; give the course another id")
    for ch in lesson["chapters"]:
        for card in ch["cards"]:
            owner = con.execute("SELECT lesson_id FROM cards WHERE course_id = ? AND id = ?", (cid, card["id"])).fetchone()
            if owner and owner["lesson_id"] != lid and (cid, owner["lesson_id"]) not in batch:
                raise CatalogError(
                    f"card `{card['id']}` is in lesson `{owner['lesson_id']}` of course `{cid}`; "
                    f"import that lesson in the same command to move the card to `{lid}`"
                )
            if owner is None:
                try:
                    revisions.require_unreserved(con, cid, card["id"])
                except revisions.RevisionError as err:
                    raise CatalogError(f"card `{card['id']}`: {err.problem}; fix: {err.fix}") from err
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
    kept = set(keep)
    gone = [
        r["id"]
        for r in con.execute("SELECT id FROM cards WHERE course_id = ? AND lesson_id = ?", (cid, lid))
        if r["id"] not in kept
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


def tally(counts: dict[str, int], status: str, live: bool, n: int) -> None:
    counts[status] = counts.get(status, 0) + n
    if status != "published" and live:
        counts["held_back"] += n


def no_cards() -> dict[str, int]:
    return {"draft": 0, "published": 0, "held_back": 0}


def lesson_outline(con: sqlite3.Connection, course_id: str, lesson_id: str) -> dict | None:
    """A lesson's title and chapters with how many cards each holds.

    Counts are by the card as last saved: `draft` includes the `held_back` cards, whose newer edit has
    not been published and who learners still see as they were last published.
    """
    lesson = con.execute("SELECT title FROM lessons WHERE course_id = ? AND id = ?", (course_id, lesson_id)).fetchone()
    if lesson is None:
        return None
    chapters = [
        {"id": r["id"], "title": r["title"], "cards": no_cards()}
        for r in con.execute(
            "SELECT id, title FROM chapters WHERE course_id = ? AND lesson_id = ? ORDER BY position", (course_id, lesson_id)
        )
    ]
    by_id = {c["id"]: c for c in chapters}
    total = no_cards()
    for r in con.execute(
        "SELECT chapter_id, status, published_rev IS NOT NULL AS live, COUNT(*) AS n FROM cards "
        "WHERE course_id = ? AND lesson_id = ? GROUP BY chapter_id, status, live",
        (course_id, lesson_id),
    ):
        tally(by_id[r["chapter_id"]]["cards"], r["status"], bool(r["live"]), r["n"])
        tally(total, r["status"], bool(r["live"]), r["n"])
    return {"id": lesson_id, "title": lesson["title"], "cards": total, "chapters": chapters}


def acronyms(con: sqlite3.Connection, course_id: str) -> list[str]:
    """The acronyms that need no expansion in a course: the ones set for the course, then any that only a lesson lists.

    Each lesson carries a list of its own, and an imported one may hold more or fewer than the course's.
    """
    own = con.execute("SELECT acronyms_json FROM courses WHERE id = ?", (course_id,)).fetchone()
    found = json.loads(own["acronyms_json"]) if own is not None else []
    for r in con.execute("SELECT course_json FROM lessons WHERE course_id = ? ORDER BY position, id", (course_id,)):
        found += json.loads(r["course_json"]).get("acronyms", [])
    return list(dict.fromkeys(found))


def course_block(con: sqlite3.Connection, course_id: str) -> dict | None:
    """The course record for a new lesson of a course to carry, or None if there is no such course.

    Lessons hold it themselves, so it is the first lesson's; before there is a lesson, it is the course's own.
    Its acronyms are the whole course's.
    """
    course = con.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    if course is None:
        return None
    first = con.execute(
        "SELECT course_json FROM lessons WHERE course_id = ? ORDER BY position, id LIMIT 1", (course_id,)
    ).fetchone()
    if first is not None:
        block = json.loads(first["course_json"])
    else:
        block = {"id": course_id, "title": course["title"], **({"code": course["code"]} if course["code"] else {})}
    return {**block, "acronyms": acronyms(con, course_id)}


def course_outline(con: sqlite3.Connection, course_id: str) -> dict | None:
    """A course with its lessons, their chapters and card counts, and the acronyms that need no expansion."""
    course = con.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    if course is None:
        return None
    lessons = [
        lesson_outline(con, course_id, r["id"])
        for r in con.execute("SELECT id FROM lessons WHERE course_id = ? ORDER BY position, id", (course_id,))
    ]
    total = no_cards()
    for lesson in lessons:
        for key, n in lesson["cards"].items():
            total[key] += n
    return {
        "id": course_id,
        "code": course["code"],
        "title": course["title"],
        "acronyms": course_block(con, course_id)["acronyms"],
        "cards": total,
        "lessons": lessons,
    }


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
    lesson files follow, sorted by path. An export's `course.json` records are not lessons.
    """
    path = Path(path)
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise CatalogError(f"{path} is not a file or folder")
    found = sorted(p for p in path.rglob("*.json") if content.is_lesson_file(p))
    index = path / content.CATALOG_NAME
    if index.is_file():
        try:
            listed = [path / name for name in json.loads(index.read_text(encoding="utf-8")).get("lessons", [])]
        except (OSError, ValueError, AttributeError):
            listed = []
        first = [p for p in listed if p in set(found)]
        return first + [p for p in found if p not in set(first)]
    return found
