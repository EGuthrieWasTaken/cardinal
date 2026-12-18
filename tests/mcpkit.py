"""Shared by the MCP tests: a client for a running cardinal, and helpers to read tool results."""

from __future__ import annotations

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Awaitable, Callable, TypeVar

import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

T = TypeVar("T")

MCP_ACCEPT = {"Accept": "application/json, text/event-stream"}


def http_client(url: str, headers: dict[str, str] | None = None) -> Client:
    """An MCP client for `<server>/mcp`, sending `headers` (a bearer token, an access assertion) on every request."""
    transport = streamable_http_client(url, http_client=httpx2.AsyncClient(headers=headers or {}, timeout=30))
    return Client(transport)


def run(fn: Callable[[], Awaitable[T]]) -> T:
    """Run one async test body to completion (the suite has no async plugin)."""
    return asyncio.run(fn())


def text_of(result: Any) -> str:
    return "".join(c.text for c in result.content if getattr(c, "type", "") == "text")


def data_of(result: Any) -> Any:
    """A tool's JSON result, whichever way the server delivered it."""
    if getattr(result, "structured_content", None) is not None:
        return result.structured_content
    return json.loads(text_of(result))


async def call(client: Client, tool: str, **arguments: Any) -> Any:
    return await client.call_tool(tool, arguments)


# -- in-process tools: the same server, without a transport -----------------------------------

def tool(db, name: str, /, *, client: str = "claude-code", transport: str = "http", export_dir=None, widget_verifier=None,
         **arguments: Any) -> Any:
    """Call one tool on a fresh server over `db`, as `client` would, and return its result.

    Results come back as the SDK delivers them: `is_error`, `structured_content` and `content`. Use
    `data_of` for the data and `text_of` for the text. `export_dir` is where `export_now` writes and `widget_verifier` is the browser check for custom widgets (none: unavailable).
    """
    from mcp_types import Implementation

    from cardinal.mcp_server import build_server

    async def go():
        server = build_server(db, transport=transport, export_dir=export_dir, widget_verifier=widget_verifier)
        async with Client(server, client_info=Implementation(name=client, version="1.0"), mode="legacy") as c:
            return await c.call_tool(name, arguments)

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(go())
    # A sync browser test has a loop running in its thread; the call gets a thread of its own.
    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, go()).result()
