"""Checks of a card against its course: what only the server knows, because a lesson file does not hold it."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .findings import ERROR, WARNING, Finding
from .tex_tokens import contains
from .textfields import card_text_fields, is_printout, scan_tex

_TOPIC = "topic:"


@dataclass(frozen=True)
class NotationRule:
    """One entry of the notation that applies to the course, as `notation.sheet` gives it."""

    concept: str
    preferred: str
    avoid: tuple[str, ...]
    note: str | None = None
    #: From the learner's default notation, because the course's sheet has no entry for the concept.
    default: bool = False


@dataclass(frozen=True)
class CourseRecord:
    """What validation needs to know about a card's course, as the server holds it."""

    #: Every location a registered source has or had.
    locations: frozenset[str] = frozenset()
    #: Every topic on the course's map.
    topics: frozenset[str] = frozenset()
    notation: tuple[NotationRule, ...] = ()
    #: Acronyms that need no expansion in any lesson of the course, besides those the lesson itself lists.
    acronyms: frozenset[str] = frozenset()


def check_course(card: dict[str, Any], course: CourseRecord) -> list[Finding]:
    return [*_check_sources(card, course), *_check_topics(card, course), *_check_notation(card, course)]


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


def _check_notation(card: dict[str, Any], course: CourseRecord) -> list[Finding]:
    """Warn about TeX that uses a form the notation says to avoid, once per field and entry.

    A spoken summary has no symbols, and a printout shows what the software wrote.
    """
    out = []
    for field, text in card_text_fields(card):
        if field == "spoken_summary" or is_printout(card, field):
            continue
        spans = [s.content for s in scan_tex(text)[0]]
        for rule in course.notation:
            used = [form for form in rule.avoid if any(contains(tex, form) for tex in spans)]
            if not used:
                continue
            whose, use = ("the learner's default notation", "use") if rule.default else ("the course's notation sheet", "the course writes")
            out.append(Finding(
                WARNING, card.get("id"), field,
                f"{', '.join(f'`{form}`' for form in used)}: {whose} says to avoid this for `{rule.concept}`",
                fix=f"{use} `{rule.preferred}`" + (f" ({rule.note})" if rule.note else ""),
            ))
    return out
