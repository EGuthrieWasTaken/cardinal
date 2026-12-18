"""Tools that show an agent what the learner has done: `get_progress`."""

from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import Field

from ..server import insight
from .calls import Call
from .tools_common import explain, need_course


def register(server) -> None:
    box = server.cardinal

    @server.tool()
    def get_progress(
        ctx: Context,
        course: Annotated[str | None, Field(description="Only this course (an id from `list_courses`). Leave out for every course.")] = None,
        lesson: Annotated[str | None, Field(description="Only this lesson (an id from `get_course`). Needs `course`.")] = None,
        since: Annotated[
            str | None,
            Field(description="Start of the range, inclusive: `YYYY-MM-DD` (the start of that UTC day) or an ISO 8601 timestamp."),
        ] = None,
        until: Annotated[
            str | None,
            Field(description="End of the range, inclusive: `YYYY-MM-DD` (the end of that UTC day) or an ISO 8601 timestamp."),
        ] = None,
        days: Annotated[
            int | None, Field(description="The past N days up to now, such as 7 for last week. Use this or `since`, not both.")
        ] = None,
        limit: Annotated[
            int, Field(description=f"The most entries in each list, newest first (up to {insight.MAX_LIMIT}).")
        ] = insight.DEFAULT_LIMIT,
    ) -> CallToolResult:
        """Show what the learner has seen and answered: cards seen, answers right and answers wrong.

        Each list is newest first. `seen` has one entry per card, from when it was last opened (an
        earlier opening is not kept). `correct` and `wrong` have one entry per attempt, with the card, its
        title, the quiz or lesson `mode`, the `answer` given (the option's text for a choice, the value
        and what was typed for a number) and, for a wrong answer, the `misconception` the option was
        tagged with. The answer is the one the learner saw: later edits to the card do not change it.

        History is kept, so check two flags before counting an attempt as the learner's current standing:
        `before_reset` (the learner reset that card's progress afterwards) and `stale` (the card's answer
        key has changed since). `summary` counts every match; when a list was cut to `limit`,
        `truncated` is true. Results are for the range asked: `since`/`until` or the past `days`.
        """

        def work(call: Call):
            if course is not None:
                need_course(call, course)
            return explain(
                lambda: insight.progress(
                    call.con, course=course, lesson=lesson, since=since, until=until, days=days, limit=limit
                )
            )

        return box.read(ctx, work)
