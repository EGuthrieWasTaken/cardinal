"""Tools that add, move, remove and read cards: `create_cards`, `move_card`, `delete_card` and `get_card`."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import BaseModel, Field

from ..server import authoring, lookup
from .calls import Call
from .tools_common import CardId, Course, LessonId, explain, need_course


class Replacement(BaseModel):
    field: str = Field(description="The text field to edit: `title`, `body`, `explanation`, `prompt`, `reveal`, `stimulus`, "
                                   "`spoken_summary`, `options[1].text` (the second option), `flashcard.term`, ...")
    old: str = Field(description="The exact text to replace. It must appear in the field exactly once.")
    new: str = Field(description="What to put there instead.")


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

    @server.tool()
    def update_card(
        ctx: Context,
        course: Course,
        card: CardId,
        set: Annotated[
            dict[str, Any] | None,
            Field(description="Fields to change, as a JSON merge patch: send only what changes. Objects merge, `null` "
                              "removes a field, a list (such as `options`) is replaced whole. `id` and `status` cannot be set."),
        ] = None,
        replace: Annotated[
            list[Replacement] | None,
            Field(description="Text swaps, applied in order after `set`. Each `old` must appear exactly once in its field, "
                              "so a sentence can be extended without resending the rest of the card."),
        ] = None,
    ) -> CallToolResult:
        """Change a card in one call, without sending the rest of it.

        The edit is checked in the same call. A card learners can see that still passes validation is published
        again at once, so a good fix is visible straight away. One that fails is saved as a draft: learners keep
        the last published version and `findings` says what to fix. A card nobody has published stays a draft.
        Every call is a revision; `rollback_card` undoes it.
        """

        def work(call: Call):
            need_course(call, course)
            done = explain(
                lambda: authoring.update_card(
                    call.con, course, card, set_=set,
                    replace=None if replace is None else [r.model_dump() for r in replace], client=call.client,
                ),
                card=card,
            )
            if not done.changed:
                message = "nothing changed: the card already says this"
            elif done.published:
                message = "published: learners see the new version"
            elif done.held_back:
                message = ("saved as a draft because of the errors in findings: learners still see the last published "
                           "version. Fix them with another `update_card`, or undo with `rollback_card`")
            else:
                message = "saved as a draft: it is not shown to learners until it is published with `publish`"
            return {
                "card": done.card,
                "changed": done.changed,
                "rev": done.rev,
                "status": done.status,
                "published": done.published,
                "held_back": done.held_back,
                "message": message,
                "findings": [f.to_dict() for f in done.findings],
            }

        return box.write(ctx, work)
