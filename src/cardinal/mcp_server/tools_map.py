"""Tools for a course's map: `put_course_map`, `get_course_map` and `get_gaps`."""

from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import BaseModel, Field

from ..server import coursemap, gaps, sources
from .calls import Call
from .tools_common import Course, explain, need_course


class Cited(BaseModel):
    location: str = Field(description="The location of a registered file, as `get_course_map` lists it.")
    page: int | str = Field(description="The page, slide or timestamp within the file.")


class Remark(Cited):
    text: str = Field(description="What the instructor said, in their words, such as `this will be on the exam`.")


class Topic(BaseModel):
    topic: str = Field(description="The topic's name in kebab-case, such as `least-squares`. Cards on it are tagged `topic:<name>`.")
    title: str | None = Field(default=None, description="What the lecture calls the topic.")
    sources: list[Cited] = Field(description="Every place in the sources where this lecture covers the topic.")
    remarks: list[Remark] = Field(
        default_factory=list,
        description="What the instructor said that makes the topic matter more, each with where they said it. "
                    "Each one raises the topic's priority.")


class Lecture(BaseModel):
    number: int = Field(description="The lecture's number, counted from 1.")
    date: str | None = Field(default=None, description="The lecture's date, as YYYY-MM-DD, when known.")
    topics: list[Topic] = Field(description="What the lecture covered, in order.")
    notation: list[str] = Field(default_factory=list, description="Notation the lecture introduced, in TeX.")


def register(server) -> None:
    box = server.cardinal

    @server.tool()
    def put_course_map(
        ctx: Context, course: Course,
        lectures: Annotated[list[Lecture], Field(description="The records to add or replace, one per lecture.")],
    ) -> CallToolResult:
        """Record what lectures covered: their topics, the pages each topic is on and what the instructor stressed.

        Read the lecture's files first and register them with `ingest_files`; only registered files can be cited.
        Send one lecture or many. The lectures you do not send stay as they are. A lecture you send again is
        replaced whole, so send its full record; the result lists any topics and remarks that dropped out.
        """

        def work(call: Call):
            need_course(call, course)
            done = explain(lambda: coursemap.put(call.con, course, [x.model_dump() for x in lectures], client=call.client))
            return {"course": course, "lectures": done}

        return box.write(ctx, work)

    @server.tool()
    def get_course_map(ctx: Context, course: Course) -> CallToolResult:
        """Show what a course covers and what it is built from.

        `lectures` has each lecture's record: its topics with the pages they are on, the instructor's remarks and
        the notation it introduced. `topics` lists each topic once. Its `priority` is that of the weightiest source
        that covers it, plus 10 for each remark, and `reasons` says where the points come from. Its `cards` counts the
        cards tagged `topic:<name>`, so a topic with none is still to be written. `sources` is the register of the
        course's files.
        """

        def work(call: Call):
            need_course(call, course)
            lectures, register = coursemap.records(call.con, course), sources.register(call.con, course)
            return {"course": course, "lectures": lectures, "topics": coursemap.topics(call.con, course, lectures, register),
                    "sources": register}

        return box.read(ctx, work)

    @server.tool()
    def get_gaps(ctx: Context, course: Course) -> CallToolResult:
        """List what is missing from a course's material, in short strings to pass on to the learner.

        `missing` names lectures with no map record, lectures without a kind of material that the course expects
        (`slides for Lec 5`), a kind that stops (`slides after Lec 16`, `notes after 10/22`) and homework with no
        matching solutions or output. `gaps` has the same as data. The course's expected kinds and lecture count
        are set with `put_course`. `unplaced` lists files that were registered with neither lecture nor date, so
        they could not be counted for any lecture: ingest them again with one of the two.
        """

        def work(call: Call):
            need_course(call, course)
            return {"course": course, **gaps.report(call.con, course)}

        return box.read(ctx, work)
