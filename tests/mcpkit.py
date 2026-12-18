"""Shared by the MCP tests: a client for a running cardinal, and helpers to read tool results."""

from __future__ import annotations

import asyncio
import json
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
