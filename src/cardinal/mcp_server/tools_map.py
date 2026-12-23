"""Tools for a course's map: `get_course_map`."""

from __future__ import annotations

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult

from ..server import sources
from .calls import Call
from .tools_common import Course, need_course


def register(server) -> None:
    box = server.cardinal

    @server.tool()
    def get_course_map(ctx: Context, course: Course) -> CallToolResult:
        """Show what a course is built from: the register of its source files."""

        def work(call: Call):
            need_course(call, course)
            return {"course": course, "sources": sources.register(call.con, course)}

        return box.read(ctx, work)
