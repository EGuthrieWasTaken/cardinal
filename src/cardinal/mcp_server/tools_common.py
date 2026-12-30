"""What the tool modules share: parameter types, lookups and turning a refusal into a tool failure."""

from __future__ import annotations

from typing import Annotated, Callable, TypeVar

from pydantic import Field

from ..server.refusal import Refused
from .calls import Call, Problem, ToolFailure

T = TypeVar("T")

Course = Annotated[str, Field(description="The course id, as `list_courses` shows it.")]
CardId = Annotated[str, Field(description="The card id.")]
LessonId = Annotated[str, Field(description="The lesson id, as `get_course` shows it.")]


def need_course(call: Call, course: str) -> None:
    if call.con.execute("SELECT 1 FROM courses WHERE id = ?", (course,)).fetchone() is None:
        raise ToolFailure(Problem("no such course", where=f"course `{course}`", fix="call `list_courses` for the course ids, or create the course with `put_course`"))


def explain(work: Callable[[], T], *, card: str | None = None) -> T:
    """Run `work`, turning a refusal into a tool failure about `card` (unless the refusal names its own subject)."""
    try:
        return work()
    except Refused as err:
        problems = [
            Problem(e.problem, card=e.card or card, field=e.field, where=e.where, fix=e.fix) for e in (err, *err.also)
        ]
        raise ToolFailure(*problems) from err
