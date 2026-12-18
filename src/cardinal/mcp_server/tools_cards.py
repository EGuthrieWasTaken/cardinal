"""Tools that add, move, remove and read cards: `create_cards`, `move_card`, `delete_card` and `get_card`."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import Field

from ..server import authoring, lookup
from .calls import Call
from .tools_common import CardId, Course, LessonId, explain, need_course


def register(server) -> None:
    box = server.cardinal

    @server.tool()
    def create_cards(
        ctx: Context,
        course: Course,
        lesson: LessonId,
        chapter: Annotated[str, Field(description="The id of the chapter to add the cards to.")],
        cards: Annotated[
            list[Any],
            Field(
                description="The new cards, each a card object with at least `id`, `type`, `title` and `body`, plus the "
                "fields its type needs (see the authoring guide). Leave out `status`: new cards are drafts.",
                json_schema_extra={"items": {"type": "object"}},
            ),
        ],
        position: Annotated[
            int | None,
            Field(description="Where the first new card goes in the chapter: 0 is the start. Leave out to add at the end."),
        ] = None,
    ) -> CallToolResult:
        """Add one or more draft cards to a chapter in one call and get their ids back.

        The call is all or nothing: if any card has a bad or taken id, nothing is created and every problem is
        listed. A draft with other errors is stored, and `findings` says what to fix before `publish`. The id of a
        deleted card cannot be reused; restore that card with `rollback_card` instead.
        """

        def work(call: Call):
            need_course(call, course)
            ids, findings = explain(
                lambda: authoring.create_cards(call.con, course, lesson, chapter, cards, position, client=call.client)
            )
            return {"ids": ids, "status": "draft", "findings": [f.to_dict() for f in findings]}

        return box.write(ctx, work)

    @server.tool()
    def move_card(
        ctx: Context,
        course: Course,
        card: CardId,
        chapter: Annotated[
            str | None, Field(description="The chapter, in the same lesson, to move the card to. Leave out to stay in its chapter.")
        ] = None,
        position: Annotated[
            int | None,
            Field(description="Where it goes in the chapter: 0 is the start. Leave out to put it at the end of the chapter."),
        ] = None,
    ) -> CallToolResult:
        """Move a card to another position, another chapter of its lesson, or both, keeping its id.

        Answers and progress follow the id, so a moved card still shows as answered. The move is a revision in the
        card's history; the card's content and status are unchanged.
        """

        def work(call: Call):
            need_course(call, course)
            return explain(
                lambda: authoring.move_card(call.con, course, card, chapter=chapter, position=position, client=call.client),
                card=card,
            )

        return box.write(ctx, work)

    @server.tool()
    def delete_card(ctx: Context, course: Course, card: CardId) -> CallToolResult:
        """Remove a card from its lesson. Its history and the answers given to it are kept.

        The card's id stays reserved. Bring it back, with its answers, by calling `rollback_card` for it.
        """

        def work(call: Call):
            need_course(call, course)
            rev = explain(lambda: authoring.delete_card(call.con, course, card, client=call.client), card=card)
            return {
                "card": card,
                "rev": rev,
                "restore": f"call `rollback_card` with course `{course}` and card `{card}` to bring it back, answers included",
            }

        return box.write(ctx, work)

    @server.tool()
    def get_card(
        ctx: Context,
        course: Course,
        card: Annotated[str | None, Field(description="The card id. Give this, or `lesson` with `number`.")] = None,
        lesson: Annotated[
            str | None, Field(description="With `number`: the lesson whose card to find, by the number the player shows.")
        ] = None,
        number: Annotated[
            int | None,
            Field(description="The number on the learner's screen, the 21 of \"21 of 40\". Counts published cards in lesson order."),
        ] = None,
        quiz: Annotated[bool, Field(description="With `number`: the number shown in the end-of-lesson quiz, \"Quiz 3 of 8\".")] = False,
    ) -> CallToolResult:
        """Read one card, by id or by the number the learner sees, with its status, revisions and validation findings.

        `card` is the content as last saved, which is what `update_card` changes. If an edit is waiting to be
        published, `learner_sees` holds what learners are shown instead. `number` is the player's number for the
        card (null if it is not published). A learner who says "card 21" is found with `lesson` and `number`.
        """

        def work(call: Call):
            need_course(call, course)
            return explain(lambda: lookup.find(call.con, course, card, lesson, number, quiz), card=card)

        return box.read(ctx, work)
