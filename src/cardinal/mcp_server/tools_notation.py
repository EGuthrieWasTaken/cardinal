"""The tool that keeps notation sheets: `put_notation`."""

from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import Field

from ..server import notation
from ..server.cards import DEFAULT_SCOPE
from .calls import Call
from .tools_common import explain, need_course
from .tools_map import Cited


def register(server) -> None:
    box = server.cardinal

    @server.tool()
    def put_notation(
        ctx: Context,
        course: Annotated[str, Field(description=f"The course whose notation this is, or `{DEFAULT_SCOPE}` for the learner's own, "
                                                 "which applies in every course that has no entry for the concept.")],
        concept: Annotated[str, Field(description="What the notation is for, in kebab-case, such as `ancova-model`. To replace a "
                                                  "default for this course, use the default's concept, such as `vector`.")],
        preferred: Annotated[
            str | None, Field(description="The form to use, in TeX without delimiters, such as `\\nu + \\alpha_i`. Required for a new entry.")
        ] = None,
        avoid: Annotated[
            list[str] | None,
            Field(description="The whole list of forms not to use, in TeX, such as the textbook's. A card that uses one gets a warning."),
        ] = None,
        note: Annotated[
            str | None, Field(description="What the forms do not say, such as `p counts the intercept`. An empty string removes it.")
        ] = None,
        source: Annotated[
            Cited | None, Field(description="Where the instructor writes it this way. Required for a new entry of a course.")
        ] = None,
    ) -> CallToolResult:
        """Add one entry to a course's notation sheet, or change one. Send only what changes.

        Record the instructor's form whenever it differs from the textbook's or from the learner's defaults, before
        writing cards. `get_course` returns the sheet, and `validate` warns about cards that use a form to avoid.
        """

        def work(call: Call):
            if course != DEFAULT_SCOPE:
                need_course(call, course)
            created = explain(lambda: notation.put(
                call.con, course, concept, preferred=preferred, avoid=avoid, note=note,
                source=None if source is None else source.model_dump(), client=call.client,
            ))
            return {"created": created, "entry": notation.entry(call.con, course, concept)}

        return box.write(ctx, work)
