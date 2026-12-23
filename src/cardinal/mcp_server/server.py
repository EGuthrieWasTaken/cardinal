"""Build the MCP server and its HTTP transport settings."""

from __future__ import annotations

from pathlib import Path

from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from .. import server as _service  # `cardinal.server`: for the version only
from ..server.custom_widgets import Verifier
from ..server.db import Database
from . import (
    guide, tools_cards, tools_custom_widgets, tools_export, tools_history, tools_ingest, tools_learner, tools_map,
    tools_notation, tools_orientation, tools_publish, tools_widgets,
)
from .calls import Toolbox

NAME = "cardinal"
MCP_PATH = "/mcp"

INSTRUCTIONS = (
    "Cardinal turns course material into short, interactive card lessons. "
    "You write and fix the lessons through these tools; the server validates, stores and renders them. "
    f"New to cardinal? Read the authoring guide first: the `{guide.PROMPT}` prompt, or the `{guide.URI}` resource."
)


class CardinalServer(MCPServer):
    """The MCP server, with the toolbox that runs its tools against the database."""

    cardinal: Toolbox
    #: Where `export_now` writes; None when this server was started with no export directory.
    export_dir: Path | None
    #: The browser check for custom widgets; None when this server has no browser to check with.
    widget_verifier: Verifier | None


def build_server(
    db: Database, *, transport: str, export_dir: Path | None = None, widget_verifier: Verifier | None = None
) -> CardinalServer:
    """The server for one transport (`http` or `stdio`) on one database."""
    server = CardinalServer(NAME, instructions=INSTRUCTIONS, version=_service.version())
    server.cardinal = Toolbox(db, transport)
    server.export_dir = export_dir
    server.widget_verifier = widget_verifier
    tools_orientation.register(server)
    tools_ingest.register(server)
    tools_map.register(server)
    tools_notation.register(server)
    tools_cards.register(server)
    tools_publish.register(server)
    tools_history.register(server)
    tools_learner.register(server)
    tools_widgets.register(server)
    tools_custom_widgets.register(server)
    tools_export.register(server)
    guide.register(server)
    return server


def run_stdio(db: Database, *, export_dir: Path | None = None, widget_verifier: Verifier | None = None) -> None:
    """Serve the tools over stdin and stdout on a local database, until the agent closes the pipe.

    Nothing but protocol messages may be written to stdout, so any message goes to stderr.
    """
    db.prepare()
    build_server(db, transport="stdio", export_dir=export_dir, widget_verifier=widget_verifier).run("stdio")


def transport_security(*, loopback_only: bool) -> TransportSecuritySettings:
    """Host and Origin checks for the HTTP endpoint.

    With no access mode (loopback) the only protection against a hostile web page that points its own
    name at 127.0.0.1 is to accept loopback names alone. Behind a token or a verified proxy the access
    check is the guard, and the Host header is whatever public name the tunnel uses.
    """
    if loopback_only:
        return TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=["127.0.0.1:*", "localhost:*", "[::1]:*"],
            allowed_origins=["http://127.0.0.1:*", "http://localhost:*", "http://[::1]:*"],
        )
    return TransportSecuritySettings(enable_dns_rebinding_protection=False)
