"""Tools for the one-off widgets of a course: `add_widget`, `update_widget`, `get_widget`, `rollback_widget` and `verify_widget`.

A write that changes a widget is followed by a browser check of the new revision, run after the write has
committed (it takes seconds, and the database has one writer). A revision that passes is what learners get;
one that fails stays a draft, and so do the cards that use it."""

from __future__ import annotations

from typing import Annotated, Any

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import BaseModel, Field

from ..server import custom_widgets
from ..validation.verification import FAILED, PASSED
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


def _advice(state: str, status: str, name: str) -> str:
    if state == PASSED:
        return "passed its checks: a card can name it as `widget.name`"
    if state == FAILED:
        return (f"kept as a draft because it failed its checks: read what failed in `verification`, change `{name}` with "
                "`update_widget` (or go back with `rollback_widget`), and it is checked again")
    return "kept as a draft: it has not been checked (see `verification`), and cards that use it cannot be published"


def _promoted_note(library_name: str | None) -> str:
    if library_name is None:
        return ""
    return (f". Note: this widget has been promoted into the library as `{library_name}`, which is what cards that name it "
            "use now, so changes here no longer reach learners")


def register(server) -> None:
    box = server.cardinal

    def checked(data: dict[str, Any], course: str, name: str, record: dict[str, Any], lead: str) -> dict[str, Any]:
        """Run the browser check on a revision just committed, keep its result and say where the widget stands."""
        result = custom_widgets.run_check(server.widget_verifier, course, name, record)
        with box.db.write() as con:
            custom_widgets.record_check(con, course, name, record["rev"], result)
            status = custom_widgets.status(con, course, name, record["rev"])
        promoted = custom_widgets.promoted_to(course, name)
        return {**data, "status": status, "verification": result.to_dict(), "promoted_to": promoted,
                "message": f"{lead}; {_advice(result.state, status, name)}{_promoted_note(promoted)}"}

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

        A card uses it by naming it as `widget.name`, as `custom:<course>/<name>` (the `widget` this call returns),
        with `widget.params` that fit `params`. Use a library widget when one does the job: a custom widget is code
        the learner's browser runs, in a sandbox. It is run in a headless browser first, and only a widget that
        mounts, reports one of its `readouts` and breaks no sandbox rule is published (`status`), so the cards that
        use it can be. What the check found is in `verification`. Change the widget later with `update_widget`.
        """

        def work(call: Call):
            need_course(call, course)
            content = {
                "title": title, "description": description, "code": code, "params": params,
                "readouts": [r.model_dump() for r in readouts], "height": height,
            }
            rev = explain(lambda: custom_widgets.add(call.con, course, name, content, client=call.client))
            return {"widget": custom_widgets.widget_id(course, name), "rev": rev}, custom_widgets.record_of(call.con, course, name, rev)

        return box.write(ctx, work, after=lambda out: checked(out[0], course, name, out[1], "the widget is stored"))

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

        The new revision is checked like a new widget (see `add_widget`); learners keep the newest revision that
        passed until it does. Every change is a revision, so `rollback_widget` undoes it, and setting what is
        already there changes nothing (and is not checked again).
        """

        def work(call: Call):
            need_course(call, course)
            changed, rev = explain(
                lambda: custom_widgets.update(
                    call.con, course, name, set_=set,
                    replace=None if replace is None else [r.model_dump() for r in replace], client=call.client,
                )
            )
            data = {"widget": custom_widgets.widget_id(course, name), "changed": changed, "rev": rev}
            if not changed:  # nothing new to check: say where the widget stands
                check = custom_widgets.stored_check(call.con, course, name, rev)
                promoted = custom_widgets.promoted_to(course, name)
                return data, None, {**data, "status": custom_widgets.status(call.con, course, name, rev),
                                    "verification": check, "promoted_to": promoted,
                                    "message": f"nothing changed: the widget already says this{_promoted_note(promoted)}"}
            return data, custom_widgets.record_of(call.con, course, name, rev), None

        def after(out):
            data, record, unchanged = out
            if unchanged is not None:
                return unchanged
            return checked(data, course, name, record, "saved as a new revision")

        return box.write(ctx, work, after=after)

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
        `current` says whether what you see is the newest revision. `promoted_to` names the library widget that
        replaced this one once it was promoted (cards that name it then use that, and edits here no longer reach learners).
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
            data = {"widget": custom_widgets.widget_id(course, name), "rev": new, "restored": restored}
            return data, custom_widgets.record_of(call.con, course, name, new)

        return box.write(ctx, work, after=lambda out: checked(out[0], course, name, out[1], "rolled back as a new revision"))

    @server.tool()
    def verify_widget(ctx: Context, course: Course, name: WidgetName) -> CallToolResult:
        """Check a custom widget's newest revision in the headless browser again, and say where it stands.

        Use it when the check could not run before (`verification.state` is `unavailable`: there was no browser),
        or to see a widget's problems again. `add_widget`, `update_widget` and `rollback_widget` already check.
        """

        def work(call: Call):
            need_course(call, course)
            latest = explain(lambda: custom_widgets.get(call.con, course, name))["rev"]
            data = {"widget": custom_widgets.widget_id(course, name), "rev": latest}
            return data, custom_widgets.record_of(call.con, course, name, latest)

        return box.write(ctx, work, after=lambda out: checked(out[0], course, name, out[1], "checked again"))
