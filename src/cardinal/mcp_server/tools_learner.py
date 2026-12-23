"""Tools that show an agent what the learner has done: `get_progress`."""

from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import Field

from ..server import insight
from .calls import Call
from .tools_common import Course, explain, need_course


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

    @server.tool()
    def get_mistakes(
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
            int, Field(description=f"The most cards listed in each group (up to {insight.MAX_LIMIT}); counts always cover them all.")
        ] = insight.DEFAULT_CARDS,
    ) -> CallToolResult:
        """Show the learner's wrong answers grouped two ways, so you can see what to teach again.

        `by_misconception` groups them by the misconception tag the chosen option carried (a group named
        null holds wrong answers that carried none). `by_tag` groups them by the tags of their cards, such
        as `topic:rates` or `exam:midterm` (null holds cards with no tag); a card with two tags counts under
        both, and the layout flag `quiz` is not a group. Each group has its `count` of wrong answers,
        the `cards` involved (most-missed first, the most recently missed among equals, each with its wrong
        answers newest first: the answer given, its mode and time) and `more_cards`, how many cards `limit` left out of the list.

        An answer that was graded under an answer key the card no longer has is left out, because it may
        not be wrong today; `summary.left_out_stale` counts them (`get_progress` shows them). An answer
        given before the learner reset the card stays, marked `before_reset`.
        """

        def work(call: Call):
            if course is not None:
                need_course(call, course)
            return explain(
                lambda: insight.mistakes(
                    call.con, course=course, lesson=lesson, since=since, until=until, days=days, limit=limit
                )
            )

        return box.read(ctx, work)

    @server.tool()
    def start_review(
        ctx: Context,
        course: Course,
        count: Annotated[
            int, Field(description=f"How many cards, at most (1 to {insight.MAX_REVIEW}).")
        ] = insight.DEFAULT_REVIEW,
        exam: Annotated[
            str | None,
            Field(description="An exam to review for, by the name after `exam:` in the cards' tags (`midterm` for `exam:midterm`)."),
        ] = None,
        days: Annotated[
            int, Field(description="How far back a mistake counts as recent, in days.")
        ] = insight.RECENT_DAYS,
    ) -> CallToolResult:
        """Pick a short set of published cards for a voice or chat review with the learner.

        Up to `count` cards (ten by default), weighted toward the learner's recent mistakes: a card's weight
        is its wrong answers from the past `days`, each worth half as much for every week since it was
        given, and answers graded under an answer key the card no longer has do not count. Name an `exam`
        and about 70% of the places go to those mistakes and the rest to the cards tagged `exam:<name>`
        that the learner practised longest ago; either side takes any places the other leaves empty.

        Each card has its `title`, `type`, `lesson`, `reason` (its recent `mistakes`, with the
        misconceptions they showed, and the `exam`) and its `spoken_summary`: plain words meant to be read
        aloud. A card with none has `spoken_summary` null and `spoken_summary_missing` true, so you can
        write one or call `get_card` for its full content. Only what learners are shown is picked, so a
        card nobody has published, or a newer draft of one, is not reviewed. Nothing is recorded: the
        learner's spoken answers are not attempts.
        """

        def work(call: Call):
            need_course(call, course)
            return explain(lambda: insight.review(call.con, course=course, count=count, exam=exam, days=days))

        return box.read(ctx, work)
