"""Tools that check content and put it in front of the learner: `validate` and `publish`."""

from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import Field

from ..server import authoring
from .calls import Call
from .tools_common import Course, LessonId, explain, need_course

Chapter = Annotated[str | None, Field(description="With `lesson`: only this chapter's cards.")]


def register(server) -> None:
    box = server.cardinal

    @server.tool()
    def validate(
        ctx: Context,
        course: Course,
        card: Annotated[str | None, Field(description="Validate this one card. Give this, or `lesson`.")] = None,
        lesson: Annotated[str | None, Field(description="Validate this whole lesson, or one chapter of it with `chapter`.")] = None,
        chapter: Chapter = None,
    ) -> CallToolResult:
        """Run content validation and return the findings: what is wrong, where, and how to fix it.

        It checks every card as last saved, published or not, and changes nothing. `errors` block publishing;
        `warnings` do not. `ok` is true when there are no errors.
        """

        def work(call: Call):
            need_course(call, course)
            return explain(lambda: authoring.validate(call.con, course, card=card, lesson=lesson, chapter=chapter), card=card)

        return box.read(ctx, work)

    @server.tool()
    def publish(
        ctx: Context,
        course: Course,
        cards: Annotated[list[str] | None, Field(description="Publish these cards. Give this, or `lesson`.")] = None,
        lesson: Annotated[
            str | None, Field(description="Publish every draft in this lesson, or in one chapter of it with `chapter`.")
        ] = None,
        chapter: Chapter = None,
    ) -> CallToolResult:
        """Publish the drafts in scope that pass validation, and report the ones that do not.

        This is partial by design: ten drafts with one error publish nine, and the tenth comes back in `held_back`
        with its errors, still a draft. Published cards are shown to learners at once. Cards that were already
        published come back in `unchanged`. Warnings do not hold a card back; they are listed in `warnings`.
        """

        def work(call: Call):
            need_course(call, course)
            done = explain(
                lambda: authoring.publish(call.con, course, cards=cards, lesson=lesson, chapter=chapter, client=call.client)
            )
            return {
                "published": done.published,
                "held_back": [{"card": c, "errors": [f.to_dict() for f in errs]} for c, errs in done.held_back],
                "unchanged": done.unchanged,
                "warnings": [f.to_dict() for f in done.warnings],
            }

        return box.write(ctx, work)
