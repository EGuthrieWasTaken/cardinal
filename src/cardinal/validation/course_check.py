"""Checks of a card against its course: what only the server knows, because a lesson file does not hold it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .findings import ERROR, Finding


@dataclass(frozen=True)
class CourseRecord:
    """What validation needs to know about a card's course, as the server holds it."""

    #: Every location a registered source has or had.
    locations: frozenset[str] = frozenset()


def check_course(card: dict[str, Any], course: CourseRecord) -> list[Finding]:
    return _check_sources(card, course)


def _check_sources(card: dict[str, Any], course: CourseRecord) -> list[Finding]:
    """Each source must point at a registered file. A source of the wrong shape is the schema's to report."""
    sources = card.get("sources")
    return [
        Finding(
            ERROR, card.get("id"), f"sources[{i}].location",
            f"the source `{source['location']}` is not in the course's register",
            fix="register the file with `ingest_files`, or cite it by a location that `get_course_map` lists",
        )
        for i, source in enumerate(sources if isinstance(sources, list) else [])
        if isinstance(source, dict) and isinstance(source.get("location"), str) and source["location"] not in course.locations
    ]
