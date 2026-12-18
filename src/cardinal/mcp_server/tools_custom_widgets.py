"""Tools that write the one-off widgets of a course: `add_widget`, `update_widget`, `get_widget` and `rollback_widget`."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import BaseModel, Field

from ..server import custom_widgets
from .calls import Call
from .tools_common import Course, explain, need_course

WidgetName = Annotated[
    str,
    Field(description="The widget's name within the course, as `list_widgets` shows it after `custom:<course>/`."),
]


class Readout(BaseModel):
    name: str = Field(description="What the widget calls the value: lowercase letters, digits and underscores, such as `sample_mean`.")
    note: str = Field(description="What the value means, for the agent that writes the card that uses it.")


class Replacement(BaseModel):
    field: str = Field(description="The text field to edit: `code`, `description` or `title`.")
    old: str = Field(description="The exact text to replace. It must appear in the field exactly once.")
    new: str = Field(description="What to put there instead.")


def register(server) -> None:
    box = server.cardinal

    @server.tool()
    def add_widget(
        ctx: Context,
        course: Course,
        name: Annotated[str, Field(description="A new name within the course: lowercase words joined by hyphens, such as `sample-mean`.")],
        title: Annotated[str, Field(description="A short title for the widget.")],
        description: Annotated[str, Field(description="One or two sentences on what the widget shows and what a learner does with it.")],
        code: Annotated[
            str,
            Field(description="The widget's JavaScript, run as a plain script (not a module) in a sandboxed frame: no network, "
                              "storage, imports, `eval` or access to the app. It gets `root` (the element to draw in), "
                              "`onParams(fn)` (fn is called with the card's `widget.params`, defaults filled in, and again if they "
                              "change), `readout(values)` (report an object of numbers and short strings named in `readouts`) "
                              "and `stats` (read-only statistics helpers: `Phi`, `erf`, `lg`, `ibeta`, `tq`, `rng`, `ols`, ...)."),
        ],
        params: Annotated[
            dict[str, Any],
            Field(description="A JSON Schema (draft 2020-12, `type: object`) for the card's `widget.params`. Give each "
                              "property a `default` so the widget has something to show before the card sets it."),
        ],
        readouts: Annotated[list[Readout], Field(description="The values the widget reports, each with a note. At least one.")],
        height: Annotated[int, Field(description="The frame's height in pixels, 120 to 800.")] = custom_widgets.DEFAULT_HEIGHT,
    ) -> CallToolResult:
        """Add a one-off interactive widget to a course, for when no library widget fits (see `list_widgets`).

        The widget is stored as a draft. A card uses it by naming it as `widget.name`, as `custom:<course>/<name>`
        (the `widget` this call returns), with `widget.params` that fit `params`. Use a library widget when one
        does the job: a custom widget is code the learner's browser runs, in a sandbox, and it is checked before
        any card that uses it can be published. Change it later with `update_widget`.
        """

        def work(call: Call):
            need_course(call, course)
            content = {
                "title": title, "description": description, "code": code, "params": params,
                "readouts": [r.model_dump() for r in readouts], "height": height,
            }
            rev = explain(lambda: custom_widgets.add(call.con, course, name, content, client=call.client))
            return {
                "widget": custom_widgets.widget_id(course, name),
                "rev": rev,
                "status": custom_widgets.status(call.con, course, name, rev),
                "message": "stored as a draft: name it as a card's `widget.name` once it passes its checks",
            }

        return box.write(ctx, work)

    @server.tool()
    def update_widget(
        ctx: Context,
        course: Course,
        name: WidgetName,
        set: Annotated[
            dict[str, Any] | None,
            Field(description="Fields to change, as a JSON merge patch: send only what changes. The fields are `title`, "
                              "`description`, `code`, `params` (objects merge, `null` removes a key), `readouts` (a list, "
                              "replaced whole) and `height`."),
        ] = None,
        replace: Annotated[
            list[Replacement] | None,
            Field(description="Text swaps, applied in order after `set`. Each `old` must appear exactly once in its field, "
                              "so a line of the code can be fixed without resending the rest."),
        ] = None,
    ) -> CallToolResult:
        """Change a custom widget in one call, without sending the rest of it.

        The result is checked like a new widget. Every change is a revision, so `rollback_widget` undoes it, and
        setting what is already there changes nothing.
        """

        def work(call: Call):
            need_course(call, course)
            changed, rev = explain(
                lambda: custom_widgets.update(
                    call.con, course, name, set_=set,
                    replace=None if replace is None else [r.model_dump() for r in replace], client=call.client,
                )
            )
            return {
                "widget": custom_widgets.widget_id(course, name),
                "changed": changed,
                "rev": rev,
                "status": custom_widgets.status(call.con, course, name, rev),
                "message": "saved as a new revision" if changed else "nothing changed: the widget already says this",
            }

        return box.write(ctx, work)

    @server.tool()
    def get_widget(
        ctx: Context,
        course: Course,
        name: WidgetName,
        rev: Annotated[int | None, Field(description="A revision number from the widget's `revisions`. Leave out for the newest.")] = None,
    ) -> CallToolResult:
        """Show a custom widget: its code, parameter schema and readouts, and every revision of it.

        `revisions` is newest first, each with its time, the client that made it, the kind of change (`op`), its
        `status` and `diff`: a JSON Patch (RFC 6902) from the revision before it, or null for the first.
        `current` says whether what you see is the newest revision.
        """

        def work(call: Call):
            need_course(call, course)
            return explain(lambda: custom_widgets.get(call.con, course, name, rev))

        return box.read(ctx, work)

    @server.tool()
    def rollback_widget(
        ctx: Context,
        course: Course,
        name: WidgetName,
        rev: Annotated[
            int | None,
            Field(description="The revision to go back to, from `get_widget`. Leave out to undo the last edit."),
        ] = None,
    ) -> CallToolResult:
        """Put a custom widget back to an earlier revision, in one call.

        The old content is written as a new revision, so nothing is lost and the rollback can itself be undone.
        """

        def work(call: Call):
            need_course(call, course)
            new, restored = explain(lambda: custom_widgets.rollback(call.con, course, name, rev, client=call.client))
            return {
                "widget": custom_widgets.widget_id(course, name),
                "rev": new,
                "restored": restored,
                "status": custom_widgets.status(call.con, course, name, new),
            }

        return box.write(ctx, work)
