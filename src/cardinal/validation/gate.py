"""The draft gate: a card with a validation error cannot be published."""

from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Mapping

from ..content import iter_cards
from .course_check import CourseRecord
from .findings import ERROR, Finding
from .runner import validate_lesson
from .schema_check import CustomWidget


@dataclass
class PublishResult:
    published: bool
    lesson: dict[str, Any]
    findings: list[Finding] = field(default_factory=list)  # findings for the card


def publish_card(
    lesson: dict[str, Any], card_id: str, *, custom: Mapping[str, CustomWidget] | None = None,
    course: CourseRecord | None = None,
) -> PublishResult:
    """Move one card from draft to published unless it has an error.

    Warnings never block. The returned lesson is a copy; the input is unchanged.
    """
    updated = copy.deepcopy(lesson)
    target = next((c for _ch, c in iter_cards(updated) if c.get("id") == card_id), None)
    if target is None:
        return PublishResult(False, updated, [Finding(ERROR, card_id, "id", f"no card with id `{card_id}`")])
    findings = [f for f in validate_lesson(updated, custom=custom, course=course) if f.card_id == card_id]
    if any(f.severity == ERROR for f in findings):
        return PublishResult(False, updated, findings)
    target["status"] = "published"
    return PublishResult(True, updated, findings)
