"""Task 1.2: `cardinal mcp` over stdio, on a local database and relayed to a remote cardinal."""

from __future__ import annotations

import sys

import pytest
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters

from cardinal.mcp_server import relay
from serverkit import ROOT, LiveServer, clean_env
from mcpkit import http_client, run, text_of

TOKEN = "t0ken-" + "x" * 30


def stdio_client(*args: str, env: dict[str, str] | None = None) -> Client:
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "cardinal.cli", "mcp", *args], env=clean_env(env), cwd=str(ROOT),
    )
    return Client(params)


def leaves(exc: BaseException) -> list[BaseException]:
    """The exceptions inside nested exception groups (the SDK's task groups wrap what a call raised)."""
    if isinstance(exc, BaseExceptionGroup):
        return [leaf for inner in exc.exceptions for leaf in leaves(inner)]
    return [exc]


def listing(tools) -> dict[str, dict]:
    """Every tool with its input schema, keyed by name: what two transports must agree on."""
    return {t.name: t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in tools}


@pytest.fixture
def started(tmp_path):
    servers: list[LiveServer] = []

    def make(name="data", **settings):
        server = LiveServer(tmp_path / name, **settings).start()
        servers.append(server)
        return server

    yield make
    for s in servers:
        s.stop()


# -- local stdio ------------------------------------------------------------------------------

def test_the_stdio_command_serves_the_same_tools_as_the_http_endpoint(tmp_path, started):
    http = started("http-data")

    async def both():
        async with http_client(f"{http.url}/mcp") as over_http:
            http_tools = listing((await over_http.list_tools()).tools)
            http_name, http_instructions = over_http.server_info.name, over_http.instructions
            http_guide = (await over_http.read_resource("cardinal://guide/authoring")).contents[0].text
            http_prompts = [p.name for p in (await over_http.list_prompts()).prompts]
        async with stdio_client("--data-dir", str(tmp_path / "stdio-data")) as over_stdio:
            stdio_tools = listing((await over_stdio.list_tools()).tools)
            stdio_guide = (await over_stdio.read_resource("cardinal://guide/authoring")).contents[0].text
            stdio_prompts = [p.name for p in (await over_stdio.list_prompts()).prompts]
            return (http_tools, stdio_tools, (http_name, http_instructions), (over_stdio.server_info.name, over_stdio.instructions),
                    (http_guide, http_prompts), (stdio_guide, stdio_prompts))

    http_tools, stdio_tools, http_info, stdio_info, http_guide, stdio_guide = run(both)
    assert {"get_card_history", "rollback_card"} <= set(http_tools)  # not two empty lists that happen to match
    assert stdio_tools == http_tools
    assert stdio_info == http_info
    assert stdio_guide == http_guide and http_guide[1] == ["authoring-guide"] and http_guide[0].startswith("# Cardinal authoring guide")


def test_the_stdio_command_creates_its_database_in_the_data_directory(tmp_path):
    data = tmp_path / "fresh"

    async def connect():
        async with stdio_client("--data-dir", str(data)) as client:
            await client.list_tools()

    run(connect)
    assert (data / "cardinal.db").is_file()


# -- relayed to a remote cardinal -------------------------------------------------------------

@pytest.fixture
def remote(started):
    """A token-protected cardinal with a probe tool, as a home server would be."""
    server = started("remote-data", token=TOKEN)
    runs: list[int] = []

    def probe() -> str:
        """Count this run."""
        runs.append(1)
        return "probed remotely"

    server.app.state.mcp.add_tool(probe, name="probe")
    return server, runs


def test_the_relay_lists_and_runs_the_remote_servers_tools(remote):
    server, runs = remote

    async def go():
        async with stdio_client("--remote", server.url, env={"CARDINAL_TOKEN": TOKEN}) as client:
            names = [t.name for t in (await client.list_tools()).tools]
            result = await client.call_tool("probe", {})
            return names, text_of(result)

    names, text = run(go)
    assert "probe" in names
    assert text == "probed remotely" and runs == [1]


def test_the_relay_lists_exactly_what_the_remote_lists(remote):
    server, _ = remote

    async def go():
        async with http_client(f"{server.url}/mcp", {"Authorization": f"Bearer {TOKEN}"}) as direct:
            direct_tools = listing((await direct.list_tools()).tools)
        async with stdio_client("--remote", f"{server.url}/mcp", env={"CARDINAL_TOKEN": TOKEN}) as relayed:
            return direct_tools, listing((await relayed.list_tools()).tools)

    direct_tools, relayed_tools = run(go)
    assert relayed_tools == direct_tools


def test_the_relay_says_which_setting_is_missing_when_the_remote_refuses_it(remote):
    server, runs = remote

    async def go():
        async with stdio_client("--remote", server.url) as client:  # no CARDINAL_TOKEN
            await client.call_tool("probe", {})

    with pytest.raises(BaseException) as err:
        run(go)
    message = " ".join(str(e) for e in leaves(err.value))
    assert "HTTP 401" in message and "CARDINAL_TOKEN" in message
    assert "CARDINAL_ACCESS_CLIENT_ID" in message
    assert runs == []


# -- how the relay presents itself ------------------------------------------------------------

def test_the_relay_sends_the_bearer_token_from_the_environment():
    assert relay.remote_headers({"CARDINAL_TOKEN": TOKEN}) == {"Authorization": f"Bearer {TOKEN}"}


def test_the_relay_sends_a_proxy_service_token_from_the_environment():
    env = {"CARDINAL_ACCESS_CLIENT_ID": "an-id.access", "CARDINAL_ACCESS_CLIENT_SECRET": "a-secret"}
    assert relay.remote_headers(env) == {"CF-Access-Client-Id": "an-id.access", "CF-Access-Client-Secret": "a-secret"}


def test_the_relay_sends_no_credentials_when_none_are_set():
    assert relay.remote_headers({}) == {}


def test_a_half_set_service_token_is_refused_with_both_names():
    with pytest.raises(relay.RelayError, match="CARDINAL_ACCESS_CLIENT_ID.*CARDINAL_ACCESS_CLIENT_SECRET"):
        relay.remote_headers({"CARDINAL_ACCESS_CLIENT_ID": "an-id.access"})


@pytest.mark.parametrize("given, endpoint", [
    ("https://cardinal.example.test", "https://cardinal.example.test/mcp"),
    ("https://cardinal.example.test/", "https://cardinal.example.test/mcp"),
    ("https://cardinal.example.test/mcp", "https://cardinal.example.test/mcp"),
    ("http://127.0.0.1:8765", "http://127.0.0.1:8765/mcp"),
])
def test_the_relay_accepts_the_servers_address_with_or_without_the_mcp_path(given, endpoint):
    assert relay.endpoint_url(given) == endpoint


def test_the_relay_refuses_an_address_that_is_not_http():
    with pytest.raises(relay.RelayError, match="http"):
        relay.endpoint_url("ftp://cardinal.example.test")
