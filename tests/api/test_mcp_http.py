"""Task 1.1: the MCP server is mounted at /mcp behind the service's access mode."""

from __future__ import annotations

import json

import httpx
import pytest

from cardinal.server import access
from serverkit import AUDIENCE, TEAM, LiveServer
from mcpkit import MCP_ACCEPT, http_client, run, text_of

TOKEN = "t0ken-" + "x" * 30
INITIALIZE = {
    "jsonrpc": "2.0", "id": 1, "method": "initialize",
    "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "raw-test", "version": "0"}},
}
CALL_PROBE = {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "probe", "arguments": {}}}


class Probe:
    """A tool that records every run, so a test can prove that a refused request ran nothing."""

    def __init__(self):
        self.runs = 0

        def probe() -> str:
            """Count this run."""
            self.runs += 1
            return "probed"

        self.tool = probe


@pytest.fixture
def start(tmp_path):
    started: list[LiveServer] = []

    def make(**settings):
        server = LiveServer(tmp_path / "data", **settings)
        probe = Probe()
        server.app.state.mcp.add_tool(probe.tool, name="probe")
        server.start()
        started.append(server)
        return server, probe

    yield make
    for s in started:
        s.stop()


def raw_post(server: LiveServer, body: dict, headers: dict[str, str] | None = None) -> httpx.Response:
    return httpx.post(f"{server.url}/mcp", json=body, headers={**MCP_ACCEPT, **(headers or {})}, timeout=10)


async def use_probe(url: str, headers: dict[str, str] | None = None) -> str:
    async with http_client(url, headers) as client:
        return text_of(await client.call_tool("probe", {}))


# -- loopback ---------------------------------------------------------------------------------

def test_an_agent_can_connect_and_run_a_tool_in_loopback_mode(start):
    server, probe = start()
    assert run(lambda: use_probe(f"{server.url}/mcp")) == "probed"
    assert probe.runs == 1


def test_the_server_names_itself_cardinal(start):
    server, _ = start()

    async def name():
        async with http_client(f"{server.url}/mcp") as client:
            return client.server_info.name

    assert run(name) == "cardinal"


def test_a_page_on_another_host_name_cannot_reach_a_loopback_server(start):
    """DNS rebinding: a hostile page that resolves its own name to 127.0.0.1 must not drive the tools."""
    server, probe = start()
    r = raw_post(server, INITIALIZE, {"Host": "evil.example"})
    assert r.status_code in (400, 403, 421)
    assert probe.runs == 0


# -- token mode -------------------------------------------------------------------------------

def test_token_mode_refuses_an_mcp_call_without_the_token(start):
    server, probe = start(token=TOKEN)
    for body in (INITIALIZE, CALL_PROBE):
        r = raw_post(server, body)
        assert r.status_code == 401
        assert r.headers["www-authenticate"].startswith("Bearer")
    assert httpx.get(f"{server.url}/mcp", headers=MCP_ACCEPT, timeout=10).status_code == 401
    assert probe.runs == 0


def test_token_mode_refuses_a_wrong_token(start):
    server, probe = start(token=TOKEN)
    r = raw_post(server, CALL_PROBE, {"Authorization": "Bearer " + "wrong-" + "x" * 30})
    assert r.status_code == 401
    assert probe.runs == 0


def test_token_mode_lets_an_agent_in_with_the_bearer_token(start):
    server, probe = start(token=TOKEN)
    assert run(lambda: use_probe(f"{server.url}/mcp", {"Authorization": f"Bearer {TOKEN}"})) == "probed"
    assert probe.runs == 1


def test_token_mode_does_not_take_the_pairing_cookie_as_a_substitute_for_nothing(start):
    server, probe = start(token=TOKEN)
    r = raw_post(server, CALL_PROBE, {"Cookie": f"{access.COOKIE_NAME}=" + "0" * 64})
    assert r.status_code == 401 and probe.runs == 0


# -- trusted-proxy mode -----------------------------------------------------------------------

@pytest.fixture
def proxy_server(start, signer):
    return start(trust_proxy="cloudflare-access", access_team_domain=TEAM, access_audience=AUDIENCE,
                 access_keys=json.dumps(signer.jwks), host="127.0.0.1")


def test_proxy_mode_refuses_an_mcp_call_without_an_assertion(proxy_server):
    server, probe = proxy_server
    assert raw_post(server, INITIALIZE).status_code == 401
    assert raw_post(server, CALL_PROBE).status_code == 401
    assert probe.runs == 0


def test_proxy_mode_refuses_an_expired_assertion(proxy_server, signer):
    server, probe = proxy_server
    r = raw_post(server, CALL_PROBE, {access.ASSERTION_HEADER: signer.token(exp_in=-3600)})
    assert r.status_code == 401 and probe.runs == 0


def test_proxy_mode_lets_an_agent_in_with_a_valid_assertion(proxy_server, signer):
    server, probe = proxy_server
    headers = {access.ASSERTION_HEADER: signer.token()}
    assert run(lambda: use_probe(f"{server.url}/mcp", headers)) == "probed"
    assert probe.runs == 1


def test_proxy_mode_serves_mcp_under_the_proxys_own_host_name(start, signer):
    """Behind a tunnel the Host header is the public name; the access check is the guard there."""
    server, probe = start(trust_proxy="cloudflare-access", access_team_domain=TEAM, access_audience=AUDIENCE,
                          access_keys=json.dumps(signer.jwks))
    headers = {access.ASSERTION_HEADER: signer.token(), "Host": "cardinal.example.test"}
    r = raw_post(server, INITIALIZE, headers)
    assert r.status_code == 200, r.text
