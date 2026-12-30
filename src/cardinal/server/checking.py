"""Content validation of a lesson in its course: with the custom widgets and the course record the server holds."""

from __future__ import annotations

import sqlite3
from typing import Any

from ..validation.course_check import CourseRecord, NotationRule
from ..validation.findings import Finding
from ..validation.gate import PublishResult, publish_card
from ..validation.runner import validate_lesson
from . import catalog, coursemap, custom_widgets, notation, sources
from .cards import DEFAULT_SCOPE


def _context(con: sqlite3.Connection, course_id: str) -> dict[str, Any]:
    return {
        "custom": custom_widgets.checks(con, course_id),
        "course": CourseRecord(
            locations=frozenset(sources.locations(con, course_id)), topics=coursemap.topic_names(con, course_id),
            notation=tuple(
                NotationRule(e["concept"], e["preferred"], tuple(e["avoid"]), e.get("note"), e["scope"] == DEFAULT_SCOPE)
                for e in notation.sheet(con, course_id)
            ),
            acronyms=frozenset(catalog.acronyms(con, course_id)),
        ),
    }


def validate(con: sqlite3.Connection, course_id: str, lesson: dict[str, Any]) -> list[Finding]:
    """`validate_lesson` for a lesson of this course."""
    return validate_lesson(lesson, **_context(con, course_id))


def try_publish(con: sqlite3.Connection, course_id: str, lesson: dict[str, Any], card_id: str) -> PublishResult:
    """`publish_card` for a card of a lesson of this course. Nothing is stored."""
    return publish_card(lesson, card_id, **_context(con, course_id))
