"""Tools that set a course up and register its source files: `put_course` and `ingest_files`."""

from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import BaseModel, Field

from ..server import catalog, courses, naming, sources
from .calls import Call
from .tools_common import Course, explain, need_course


_DEFAULT_PRIORITIES = ", ".join(f"{kind} {level}" for kind, level in sources.PRIORITIES.items())


class SourceFile(BaseModel):
    location: str = Field(
        description="Where you can find the file again: its path in your file store, or its URL. Cardinal never opens it.")
    sha256: str = Field(description="The SHA-256 hash of the file's bytes, as 64 hexadecimal digits.")
    kind: str = Field(description="What the file is.", json_schema_extra={"enum": list(sources.KINDS)})
    lecture: int | None = Field(
        default=None,
        description="The lecture it belongs to, counted from 1. Leave out if it belongs to none or is not known. For a file that "
                    "covers several lectures, give the first; the pages that `put_course_map` cites count it for the others.")
    date: str | None = Field(default=None, description="The lecture's date, as YYYY-MM-DD, when known.")
    title: str | None = Field(
        default=None,
        description="What tells this file from others of its kind, such as `Homework 3`. It goes into the file's canonical "
                    "name, in place of the course's title.")
    exam_marked: bool | None = Field(
        default=None,
        description="True if the instructor said that this is exam material, which gives it the priority of a review sheet.")
    priority: int | None = Field(
        default=None,
        description="How much weight the file carries, 0 to 100. Leave out for the default: "
                    f"{_DEFAULT_PRIORITIES}, anything else {sources.OTHER_PRIORITY}.")
    moved: bool = Field(
        default=False,
        description="True if this file is already registered and you moved or renamed it, so that this is where it is now. "
                    "Leave out for a second copy of a file.")
    replaces: bool = Field(
        default=False,
        description="True if you saved this file over the one registered at this location, which is gone. This file becomes "
                    "its new version, and what cites the old one now cites this one.")


def register(server) -> None:
    box = server.cardinal

    @server.tool()
    def put_course(
        ctx: Context,
        course: Annotated[str, Field(description="The course id: kebab-case, such as `linear-models`. A new id creates the course.")],
        title: Annotated[str | None, Field(description="The course's title. Required when creating a course.")] = None,
        code: Annotated[str | None, Field(description="The course's code, such as a catalogue number, if it has one.")] = None,
        naming_scheme: Annotated[
            str | None,
            Field(description="How the course's files are to be named, from the fields "
                              f"{', '.join('`{' + f + '}`' for f in naming.FIELDS)}. The default is `{naming.DEFAULT_SCHEME}`."),
        ] = None,
        expected_kinds: Annotated[
            list[str] | None,
            Field(description="The kinds of material every lecture should have, which is what `get_gaps` looks for. The default is "
                              f"{' and '.join(courses.DEFAULT_EXPECTED_KINDS)}.",
                  json_schema_extra={"items": {"type": "string", "enum": list(sources.KINDS)}}),
        ] = None,
        lecture_count: Annotated[
            int | None, Field(description="How many lectures the course has, when the syllabus says. 0 means it is not known.")
        ] = None,
        acronyms: Annotated[
            list[str] | None,
            Field(description="The whole list of acronyms that need no expansion in this course's cards, such as `ANOVA`."),
        ] = None,
    ) -> CallToolResult:
        """Create a course, or change its title, code or settings. Send only what changes.

        Do this first for a new course, before `ingest_files`: a course needs no lesson yet. The settings say
        how its files are named, what material each lecture should come with, how many lectures there are and
        which acronyms its cards may use without spelling them out.
        """

        def work(call: Call):
            created = explain(lambda: courses.put(
                call.con, course, title=title, code=code, naming_scheme=naming_scheme, expected_kinds=expected_kinds,
                lecture_count=lecture_count, acronyms=acronyms,
            ))
            outline = catalog.course_outline(call.con, course)
            return {
                "created": created,
                **{k: outline[k] for k in ("id", "code", "title", "acronyms")},
                **courses.settings(call.con, course),
            }

        return box.write(ctx, work)

    @server.tool()
    def ingest_files(
        ctx: Context, course: Course, files: Annotated[list[SourceFile], Field(description="The files to register, in any order.")]
    ) -> CallToolResult:
        """Register a course's source files (slides, notes, homework, ...) so that cards can cite them.

        Send each file's location, hash and what it is. Cardinal keeps only that: it never opens, fetches or
        copies a file, so a location may be anywhere you can read. `get_course_map` lists the register.

        Each file comes back with a `status` and its register entry in `source`. `registered` is new. `duplicate`
        means the course already has this file, whatever it is called here, and nothing changed. `moved` records
        a new location for a file you moved (send `moved`). Sending a file again from its registered location
        updates what is known about it (`updated`), or says that its content changed (`replaced`). If you save a file
        that is already registered over another registered one, send `replaces`: one entry is left, for the new version.
        Read each `note`: it names cards whose citations now point at another file.

        `canonical_name` is the name the course's naming scheme gives the file. When `follows_scheme` is false,
        file it under that name with your own tools, then ingest it again from there with `moved`. A file is
        registered whatever its name.
        """

        def work(call: Call):
            need_course(call, course)
            return {"files": explain(lambda: sources.ingest(call.con, course, [f.model_dump() for f in files], client=call.client))}

        return box.write(ctx, work)
