"""Checks of a card against its course: what only the server knows, because a lesson file does not hold it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .findings import ERROR, WARNING, Finding

_TOPIC = "topic:"


@dataclass(frozen=True)
class CourseRecord:
    """What validation needs to know about a card's course, as the server holds it."""

    #: Every location a registered source has or had.
    locations: frozenset[str] = frozenset()
    #: Every topic on the course's map.
    topics: frozenset[str] = frozenset()


def check_course(card: dict[str, Any], course: CourseRecord) -> list[Finding]:
    return [*_check_sources(card, course), *_check_topics(card, course)]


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


def _check_topics(card: dict[str, Any], course: CourseRecord) -> list[Finding]:
    """A topic that no lecture record has may be one the instructor never covered. A course without a map has none."""
    tags = card.get("tags")
    return [
        Finding(
            WARNING, card.get("id"), f"tags[{i}]",
            f"the topic `{tag.removeprefix(_TOPIC)}` is in no lecture of the course's map, so the instructor may never have covered it",
            fix="tag the card with a topic that `get_course_map` lists, or, if a lecture covered this one, add it to that "
                "lecture's record with `put_course_map`",
        )
        for i, tag in enumerate(tags if isinstance(tags, list) else [])
        if isinstance(tag, str) and tag.startswith(_TOPIC) and tag.removeprefix(_TOPIC) not in course.topics
    ]
