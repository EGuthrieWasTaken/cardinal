"""Tools for the widgets a card can embed: `list_widgets`."""

from __future__ import annotations

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult

from ..server import widgets
from .calls import Call


def register(server) -> None:
    box = server.cardinal

    @server.tool()
    def list_widgets(ctx: Context) -> CallToolResult:
        """List every widget a `try-it` or concept card can embed, with what you need to configure it.

        Each entry has the widget's `name` (what a card's `widget.name` says), its `title`, a one-line
        `description`, `params` (a JSON Schema for the card's `widget.params`: the same one validation
        checks them against, so a set of parameters that fits it is valid) and `readouts` (the values the
        widget reports as a learner uses it, each with a note on what it means). A `try-it` card's
        `target` is written in readouts, so use only the names listed here.
        """

        def work(call: Call):
            return {"widgets": widgets.catalog()}

        return box.read(ctx, work)
