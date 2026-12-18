"""Tools that show what happened to a card and undo it: `get_card_history` and `rollback_card`."""

from __future__ import annotations

from typing import Annotated, Callable, TypeVar

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import Field

from ..server import authoring, revisions
from .calls import Call, Problem, ToolFailure

T = TypeVar("T")

Course = Annotated[str, Field(description="The course id, as `list_courses` shows it.")]
CardId = Annotated[str, Field(description="The card id.")]


def need_course(call: Call, course: str) -> None:
    if call.con.execute("SELECT 1 FROM courses WHERE id = ?", (course,)).fetchone() is None:
        raise ToolFailure(Problem("no such course", where=f"course `{course}`", fix="call `list_courses` for the course ids"))


def explain(card: str, work: Callable[[], T]) -> T:
    """Run `work`, turning a revision problem into a failure about `card`."""
    try:
        return work()
    except revisions.RevisionError as err:
        raise ToolFailure(Problem(err.problem, card=card, field=err.field, fix=err.fix)) from err


def register(server) -> None:
    box = server.cardinal

    @server.tool()
    def get_card_history(ctx: Context, course: Course, card: CardId) -> CallToolResult:
        """Show every revision of a card, newest first, so you can see what changed, when and who changed it.

        Each revision has its number, time, the client that made it, the kind of change (`op`), where the
        card sat, its status, whether learners are shown it now (`published`), and `diff`: a JSON Patch
        (RFC 6902) from the revision before it, or null for the first. It also works for a deleted
        card, whose history ends with its deletion. Pass a revision number to `rollback_card` to go back to it.
        """

        def work(call: Call):
            need_course(call, course)
            return {"card": card, "revisions": explain(card, lambda: revisions.history(call.con, course, card))}

        return box.read(ctx, work)

    @server.tool()
    def rollback_card(
        ctx: Context,
        course: Course,
        card: CardId,
        rev: Annotated[
            int | None,
            Field(description="The revision to go back to, from `get_card_history`. Leave out to undo the last edit."),
        ] = None,
    ) -> CallToolResult:
        """Put a card back to an earlier revision, or restore a deleted card, in one call.

        The old content is written as a new revision, so nothing is lost and the rollback can itself be
        undone. A card still in its lesson stays where it is; a deleted card returns to its lesson,
        chapter and position with its id, and the answers learners gave to it count again. The content is
        published again only if it was published and passes validation today; otherwise it is stored as a
        draft, learners keep seeing the last published version, and `findings` says why.
        """

        def work(call: Call):
            need_course(call, course)
            done = explain(card, lambda: authoring.rollback(call.con, course, card, rev, client=call.client))
            return {
                "card": done.card,
                "rev": done.rev,
                "published": done.published,
                "findings": [f.to_dict() for f in done.findings],
            }

        return box.write(ctx, work)
