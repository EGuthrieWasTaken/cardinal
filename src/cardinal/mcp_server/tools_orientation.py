"""The tools an agent starts a session with: what courses exist, what is in them, and how a lesson is laid out."""

from __future__ import annotations

from typing import Annotated

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult
from pydantic import BaseModel, Field

from ..server import authoring, catalog, courses, notation
from .calls import Call, Problem, ToolFailure
from .tools_common import Course, LessonId, explain, need_course


class ChapterSpec(BaseModel):
    id: str = Field(description="Kebab-case chapter id, unique in the lesson. It never changes: cards belong to it.")
    title: str = Field(description="The chapter's title as the learner sees it.")


def register(server) -> None:
    box = server.cardinal

    @server.tool()
    def list_courses(ctx: Context) -> CallToolResult:
        """List every course with its lessons: ids, titles, and how many cards are drafts and published.

        Start here to find the ids the other tools take. Use `get_course` for one course's chapters.
        """

        def work(call: Call):
            courses = []
            for row in call.con.execute("SELECT id FROM courses ORDER BY id").fetchall():
                course = catalog.course_outline(call.con, row["id"])
                courses.append({
                    "id": course["id"],
                    "code": course["code"],
                    "title": course["title"],
                    "lessons": [{"id": l["id"], "title": l["title"], "cards": l["cards"]} for l in course["lessons"]],
                })
            return {"courses": courses}

        return box.read(ctx, work)

    @server.tool()
    def get_course(ctx: Context, course: Course) -> CallToolResult:
        """Show one course: its lessons in order, each lesson's chapters, and card counts by status.

        `draft` counts every card whose latest save is a draft; `held_back` is the part of those that
        learners still see as last published, because an edit to them is waiting for a fix or for
        `publish`. Also gives the course's settings, which `put_course` changes: the acronyms that need no
        expansion in its cards, how its files are named, the kinds of material expected for every lecture and
        the lecture count.

        `notation` is how this course's cards are to write things, in TeX, with the forms to avoid: the course's own
        entries, then the learner's defaults (`scope` is `default`) for the concepts the course has no entry for.
        """

        def work(call: Call):
            outline = catalog.course_outline(call.con, course)
            if outline is None:
                need_course(call, course)
            return {**outline, **courses.settings(call.con, course), "notation": notation.sheet(call.con, course)}

        return box.read(ctx, work)

    @server.tool()
    def put_lesson(
        ctx: Context,
        course: Course,
        lesson: LessonId,
        title: Annotated[str | None, Field(description="The lesson's title. Required when creating a lesson.")] = None,
        chapters: Annotated[
            list[ChapterSpec] | None,
            Field(
                description="The lesson's whole chapter list in order. Chapters you keep keep their cards; one you "
                "leave out must be empty. Required when creating a lesson; leave out to keep the chapters as they are."
            ),
        ] = None,
        course_title: Annotated[
            str | None, Field(description="Only to create a new course along with its first lesson.")
        ] = None,
        course_code: Annotated[
            str | None, Field(description="The new course's code, such as a catalogue number. Only with `course_title`.")
        ] = None,
    ) -> CallToolResult:
        """Create a lesson, or change an existing lesson's title and chapters, in one call.

        Adding a chapter means sending the existing chapters plus the new one; the cards in them do not
        change. Cards are added with `create_cards`. A new course is created by naming it here with
        `course_title` the first time.
        """

        def work(call: Call):
            created, outline = explain(
                lambda: authoring.put_lesson(
                    call.con, course, lesson, title=title,
                    chapters=None if chapters is None else [c.model_dump() for c in chapters],
                    course_title=course_title, course_code=course_code, client=call.client,
                )
            )
            return {"course": course, "created": created, **outline}

        return box.write(ctx, work)
