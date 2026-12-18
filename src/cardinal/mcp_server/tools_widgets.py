"""Tools for the widgets a card can embed: `list_widgets`."""

from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import Field

from ..server import custom_widgets, widgets
from .calls import Call
from .tools_common import need_course


def register(server) -> None:
    box = server.cardinal

    @server.tool()
    def list_widgets(
        ctx: Context,
        course: Annotated[
            str | None,
            Field(description="A course id, as `list_courses` shows it: its custom widgets are listed too. "
                              "Leave out for the library alone."),
        ] = None,
    ) -> CallToolResult:
        """List every widget a `try-it` or concept card can embed, with what you need to configure it.

        Each entry has the widget's `name` (what a card's `widget.name` says), its `title`, a one-line
        `description`, `params` (a JSON Schema for the card's `widget.params`: the same one validation
        checks them against, so a set of parameters that fits it is valid) and `readouts` (the values the
        widget reports as a learner uses it, each with a note on what it means). A `try-it` card's
        `target` is written in readouts, so use only the names listed here.

        `custom` is false for a library widget. Give a `course` to see its custom widgets as well: each
        has `custom: true`, a `name` like `custom:<course>/<name>`, and its `status` and `rev`. Add one
        with `add_widget` when no library widget fits.
        """

        def work(call: Call):
            entries = widgets.catalog()
            if course is not None:
                need_course(call, course)
                entries = entries + custom_widgets.catalog(call.con, course)
            return {"widgets": entries}

        return box.read(ctx, work)
