"""The MCP server: how agents write lessons and read the learner's progress.

One set of tools, offered over streamable HTTP by the service (`/mcp`) and over stdio by
`cardinal mcp`. The tools are thin: they call the same functions the rest of the server uses,
so an agent can never do something the service itself would refuse.
"""

from __future__ import annotations

from .server import build_server, run_stdio

__all__ = ["build_server", "run_stdio"]
