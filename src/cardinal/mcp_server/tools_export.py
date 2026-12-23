"""The export tool: `export_now`."""

from __future__ import annotations

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult

from ..server import exporter
from .calls import Call, Problem, ToolFailure


def register(server) -> None:
    box = server.cardinal

    @server.tool()
    def export_now(ctx: Context) -> CallToolResult:
        """Export every lesson to the server's export directory now, as the nightly export does.

        Each lesson is written as lesson JSON to `<course>/<lesson>.json`, with the course's own record in
        `<course>/course.json`, and a file whose content is unchanged is left alone. If the directory is a
        git working tree, an export that changed anything git does not yet hold is committed. Returns
        `written` (the files that changed), `unchanged` (how many files already held exactly what they
        should), `lessons`, `commit` (the git commit made, if any) and `problems` (anything that needs
        attention: a lesson that could not be exported, a commit git refused, each with why). It needs an
        export directory, which whoever runs cardinal sets with `CARDINAL_EXPORT_DIR`.
        """

        def work(call: Call):
            directory = server.export_dir
            if directory is None:
                raise ToolFailure(Problem(
                    "this cardinal has no export directory",
                    where="export",
                    fix="ask whoever runs cardinal to set CARDINAL_EXPORT_DIR (or start it with --export-dir) and restart it",
                ))
            try:
                return exporter.export_all(call.con, directory).to_dict()
            except exporter.ExportError as exc:
                raise ToolFailure(Problem(
                    str(exc), where="export",
                    fix="check that CARDINAL_EXPORT_DIR names a folder cardinal can write to, then call export_now again",
                )) from exc

        return box.read(ctx, work)
