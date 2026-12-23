"""`cardinal mcp --remote <url>`: serve a remote cardinal's tools over stdio.

A laptop agent (Claude Code, Claude Desktop) speaks stdio to this process, which forwards every
request to the home server's `/mcp` endpoint over HTTP. The remote server holds the tools, the
database and the access check; the relay holds nothing but the credentials it was given.

Each forwarded request opens its own short session. That costs a round trip or two, and it means
a remote restart, an expired session or a changed token never leaves the relay in a stale state.
"""

from __future__ import annotations

import os
import sys
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator, Awaitable, Callable, Mapping, TypeVar

import anyio
import httpx2
import mcp_types as types
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.shared.exceptions import MCPError

from .. import server as _service
from .server import INSTRUCTIONS, MCP_PATH, NAME

T = TypeVar("T")

TOKEN_VARIABLE = "CARDINAL_TOKEN"
SERVICE_TOKEN_ID = "CARDINAL_ACCESS_CLIENT_ID"
SERVICE_TOKEN_SECRET = "CARDINAL_ACCESS_CLIENT_SECRET"


class RelayError(ValueError):
    """The relay cannot start with what it was given; the message says what to change."""


def endpoint_url(address: str) -> str:
    """The MCP endpoint for a server's address, given with or without its `/mcp` path."""
    address = address.strip()
    if not address.lower().startswith(("http://", "https://")):
        raise RelayError(f"--remote needs the server's http:// or https:// address, not {address!r}")
    address = address.rstrip("/")
    return address if address.endswith(MCP_PATH) else address + MCP_PATH


def remote_headers(env: Mapping[str, str]) -> dict[str, str]:
    """The credentials to send to the remote server, from the environment.

    `CARDINAL_TOKEN` is the bearer token of a server in token mode. A server behind an access proxy
    wants the proxy's service token instead: a client id and a secret, sent as the proxy's two headers.
    """
    headers: dict[str, str] = {}
    token = (env.get(TOKEN_VARIABLE) or "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    client_id = (env.get(SERVICE_TOKEN_ID) or "").strip()
    secret = (env.get(SERVICE_TOKEN_SECRET) or "").strip()
    if bool(client_id) != bool(secret):
        raise RelayError(f"a proxy service token needs both {SERVICE_TOKEN_ID} and {SERVICE_TOKEN_SECRET}")
    if client_id:
        headers["CF-Access-Client-Id"] = client_id
        headers["CF-Access-Client-Secret"] = secret
    return headers


class HttpStatus:
    """The HTTP status of the last failed response, which the SDK's own error does not carry."""

    def __init__(self) -> None:
        self.code: int | None = None

    async def record(self, response: httpx2.Response) -> None:
        if response.status_code >= 400:
            self.code = response.status_code

    @property
    def refused(self) -> bool:
        return self.code in (401, 403)


def _refusal_hint(url: str, headers: Mapping[str, str], status: int | None) -> str:
    refused = f"The cardinal server at {url} refused the request (HTTP {status})."
    if headers:
        return (f"{refused} It did not accept the credentials in {TOKEN_VARIABLE} or "
                f"{SERVICE_TOKEN_ID}/{SERVICE_TOKEN_SECRET}. Check them against the server's settings (docs/mcp.md).")
    return (f"{refused} It needs credentials: set {TOKEN_VARIABLE} to its bearer token, or "
            f"{SERVICE_TOKEN_ID} and {SERVICE_TOKEN_SECRET} to its access proxy's service token (docs/mcp.md).")


def _unwrap(exc: BaseException) -> list[BaseException]:
    """The leaf exceptions of an exception group, or the exception itself."""
    if isinstance(exc, BaseExceptionGroup):
        return [leaf for inner in exc.exceptions for leaf in _unwrap(inner)]
    return [exc]


def _explain(exc: BaseException, url: str, headers: Mapping[str, str], status: HttpStatus) -> MCPError:
    """An MCP error that says what is wrong with the remote, instead of a transport traceback."""
    if status.refused:
        return MCPError(code=types.INTERNAL_ERROR, message=_refusal_hint(url, headers, status.code))
    leaves = _unwrap(exc)
    for leaf in leaves:
        if isinstance(leaf, MCPError):
            return leaf
    text = " ".join(f"{type(leaf).__name__}: {leaf}" for leaf in leaves)
    return MCPError(code=types.INTERNAL_ERROR, message=f"Could not reach the cardinal server at {url} ({text[:300]}).")


class Upstream:
    """Short sessions with the remote server, each presented as the agent that made the request."""

    def __init__(self, url: str, headers: Mapping[str, str]):
        self.url = url
        self.headers = dict(headers)

    @asynccontextmanager
    async def session(self, agent: str | None, status: HttpStatus) -> AsyncIterator[Client]:
        name = f"{agent or 'an agent'} via stdio" if not (agent or "").endswith(" via stdio") else agent
        http = httpx2.AsyncClient(headers=self.headers, timeout=60, event_hooks={"response": [status.record]})
        client = Client(
            streamable_http_client(self.url, http_client=http),
            client_info=types.Implementation(name=name, version=_service.version()),
        )
        try:
            async with client:
                yield client
        finally:
            await http.aclose()

    async def forward(self, ctx: Any, fn: Callable[[Client], Awaitable[T]]) -> T:
        status = HttpStatus()
        try:
            async with self.session(_agent_name(ctx), status) as client:
                return await fn(client)
        except BaseException as exc:  # noqa: BLE001 - re-raised as a readable MCP error
            if isinstance(exc, (KeyboardInterrupt, SystemExit, anyio.get_cancelled_exc_class())):
                raise
            raise _explain(exc, self.url, self.headers, status) from exc


def _agent_name(ctx: Any) -> str | None:
    params = getattr(ctx.session, "client_params", None)
    info = getattr(params, "client_info", None)
    return getattr(info, "name", None)


def build_relay(address: str, env: Mapping[str, str]) -> Server:
    """A stdio-ready server whose every request is answered by the remote cardinal."""
    url = endpoint_url(address)
    upstream = Upstream(url, remote_headers(env))

    async def list_tools(ctx, params):
        return await upstream.forward(ctx, lambda c: c.list_tools(cursor=getattr(params, "cursor", None)))

    async def call_tool(ctx, params):
        return await upstream.forward(ctx, lambda c: c.call_tool(params.name, params.arguments or {}))

    async def list_prompts(ctx, params):
        return await upstream.forward(ctx, lambda c: c.list_prompts(cursor=getattr(params, "cursor", None)))

    async def get_prompt(ctx, params):
        return await upstream.forward(ctx, lambda c: c.get_prompt(params.name, params.arguments))

    async def list_resources(ctx, params):
        return await upstream.forward(ctx, lambda c: c.list_resources(cursor=getattr(params, "cursor", None)))

    async def list_resource_templates(ctx, params):
        return await upstream.forward(ctx, lambda c: c.list_resource_templates(cursor=getattr(params, "cursor", None)))

    async def read_resource(ctx, params):
        return await upstream.forward(ctx, lambda c: c.read_resource(str(params.uri)))

    return Server(
        NAME,
        version=_service.version(),
        instructions=INSTRUCTIONS,
        on_list_tools=list_tools,
        on_call_tool=call_tool,
        on_list_prompts=list_prompts,
        on_get_prompt=get_prompt,
        on_list_resources=list_resources,
        on_list_resource_templates=list_resource_templates,
        on_read_resource=read_resource,
    )


async def serve_stdio(server: Server) -> None:
    async with stdio_server() as (read_stream, write_stream):
        await server.run(read_stream, write_stream, server.create_initialization_options())


def run(address: str, env: Mapping[str, str] | None = None) -> int:
    """Relay stdio to the remote server until the agent closes the pipe."""
    try:
        server = build_relay(address, os.environ if env is None else env)
    except RelayError as exc:
        print(f"cardinal: {exc}", file=sys.stderr)
        return 2
    anyio.run(serve_stdio, server)
    return 0
