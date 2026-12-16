"""Task 2.4: every configuration `docs/deploy.md` shows starts, and behaves as the page says.

The page's fenced `env` blocks are read straight out of it, so the page cannot drift from the
code: change a variable name in one and this fails until the other agrees. Only the
`<placeholders>` are filled in, and the port is set to 0 so a test never fights for 8765.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from cardinal import server
from serverkit import AUDIENCE, ROOT, TEAM, Signer, clean_env, spawn_serve, wait_for_address

DOC = ROOT / "docs" / "deploy.md"
TOKEN = "t0ken-" + "x" * 30

MODES = ["loopback", "token", "proxy", "proxy with pinned keys"]


def documented_configs() -> dict[str, dict[str, str]]:
    """`# mode: <name>` -> its variables, from the page's ```env blocks."""
    out: dict[str, dict[str, str]] = {}
    for block in re.findall(r"```env\n(.*?)```", DOC.read_text(encoding="utf-8"), re.S):
        lines = [ln for ln in block.splitlines() if ln.strip()]
        m = re.fullmatch(r"# mode: (.+)", lines[0])
        assert m, f"an env block must start with '# mode: <name>', not {lines[0]!r}"
        env = dict(ln.split("=", 1) for ln in lines[1:])
        assert m.group(1) not in out, f"two env blocks for mode {m.group(1)!r}"
        out[m.group(1)] = env
    return out


def fill(env: dict[str, str], tmp_path: Path, signer: Signer) -> dict[str, str]:
    """Replace each placeholder with a real value; an unknown placeholder fails the test."""
    keys = tmp_path / "keys.json"
    keys.write_text(json.dumps(signer.jwks), encoding="utf-8")
    values = {
        "CARDINAL_DATA_DIR": str(tmp_path / "data"),
        "CARDINAL_TOKEN": TOKEN,
        "CARDINAL_ACCESS_TEAM_DOMAIN": TEAM,
        "CARDINAL_ACCESS_AUDIENCE": AUDIENCE,
        "CARDINAL_ACCESS_KEYS": str(keys),
    }
    filled = {}
    for name, value in env.items():
        if "<" in value:
            assert name in values, f"{name} has a placeholder the test does not know how to fill: {value}"
            value = values[name]
        filled[name] = value
    filled["CARDINAL_PORT"] = "0"  # the page says 8765; any port behaves the same
    return filled


def get(url: str, headers: dict[str, str] | None = None) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class Running:
    def __init__(self, env: dict[str, str]):
        self.proc = spawn_serve([], env)
        try:
            self.address, self.output = wait_for_address(self.proc)
            # Then the data directory, and the access mode's own line (loopback has none).
            for _ in range(2 if "CARDINAL_TOKEN" in env or "CARDINAL_TRUST_PROXY" in env else 1):
                self.output.append(self.proc.stdout.readline())
        except AssertionError:
            self.stop()
            raise
        # The page quotes `0.0.0.0`; reach it as loopback from here.
        self.url = re.sub(r"//[^:/]+:", "//127.0.0.1:", self.address)

    def stop(self) -> str:
        self.proc.terminate()
        try:
            out, _ = self.proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            out, _ = self.proc.communicate()
        return out or ""


@pytest.fixture
def signer():
    return Signer()


@pytest.fixture
def start(tmp_path, signer):
    running: list[Running] = []

    def _start(mode: str) -> Running:
        env = fill(documented_configs()[mode], tmp_path, signer)
        r = Running(env)
        running.append(r)
        return r

    yield _start
    for r in running:
        r.stop()


# -- the page itself --------------------------------------------------------------------------

def test_the_page_documents_all_three_modes():
    assert list(documented_configs()) == MODES
    text = DOC.read_text(encoding="utf-8")
    for heading in ("Mode 1: loopback", "Mode 2: bearer token", "Mode 3: trusted proxy"):
        assert heading in text


def test_the_page_names_every_setting_cardinal_reads():
    text = DOC.read_text(encoding="utf-8")
    source = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "src" / "cardinal").rglob("*.py"))
    developer_only = {"CARDINAL_ROOT", "CARDINAL_WIDGETS_DIR", "CARDINAL_CHROMIUM"}  # the validator's own knobs
    read = set(re.findall(r'"(CARDINAL_[A-Z_]+)"', source)) - developer_only
    assert read, "found no settings in the source"
    missing = sorted(name for name in read if f"`{name}`" not in text)
    assert missing == [], f"settings read by cardinal but missing from docs/deploy.md: {missing}"


# -- mode 1: loopback ---------------------------------------------------------------------------

def test_loopback_configuration_starts_and_asks_for_no_credentials(start, tmp_path):
    r = start("loopback")
    assert re.match(rf"http://(localhost|127\.0\.0\.1):\d+/$", r.address)
    running = next(i for i, line in enumerate(r.output) if " is running at " in line)
    assert r.output[running].startswith(f"cardinal {server.version()} is running at ")
    assert r.output[running + 1].startswith("data directory: ")
    assert get(r.url + "healthz")[0] == 200
    status, body = get(r.url + "api/lessons")
    assert status == 200 and json.loads(body) == {"lessons": []}
    assert get(r.url)[0] == 200
    assert (tmp_path / "data" / "cardinal.db").is_file()


def test_the_startup_lines_quoted_on_the_page_have_the_shape_cardinal_prints():
    quoted = re.search(r"```text\n(cardinal [\d.]+ is running at .*?)```", DOC.read_text(encoding="utf-8"), re.S)
    assert quoted
    first, second = quoted.group(1).splitlines()[:2]
    assert re.fullmatch(r"cardinal \d+\.\d+\.\d+ is running at http://localhost:8765/", first)
    assert second.startswith("data directory: ")


# -- mode 2: token ----------------------------------------------------------------------------

def test_token_configuration_listens_on_all_interfaces_and_wants_the_token(start):
    r = start("token")
    assert r.address.startswith("http://0.0.0.0:")
    assert any("pair each browser once by opening" in line and "/pair#" in line for line in r.output)
    # health and the pairing page are open; nothing else is
    assert get(r.url + "healthz")[0] == 200
    assert get(r.url + "pair")[0] == 200
    for path in ("", "api/lessons", "api/progress"):
        status, body = get(r.url + path)
        assert status == 401, path
        assert b"cards" not in body
    # bearer header, as the page says for scripts
    assert get(r.url + "api/lessons", {"Authorization": f"Bearer {TOKEN}"})[0] == 200
    assert get(r.url + "api/lessons", {"Authorization": "Bearer not-the-token-not-the-token"})[0] == 401


def test_pairing_as_the_page_describes_it_sets_a_cookie_that_is_not_the_token(start):
    r = start("token")
    req = urllib.request.Request(
        r.url + "api/pair", data=json.dumps({"token": TOKEN}).encode(), method="POST",
        headers={"content-type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        cookie = resp.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "samesite=strict" in cookie.lower() and f"Max-Age={400 * 24 * 3600}" in cookie
    assert TOKEN not in cookie
    assert "Secure" not in cookie  # plain HTTP here; the page says Secure follows HTTPS
    value = cookie.split(";")[0]
    assert get(r.url + "api/lessons", {"Cookie": value})[0] == 200


# -- mode 3: trusted proxy --------------------------------------------------------------------

def test_proxy_configuration_starts_and_refuses_requests_without_an_assertion(start):
    # Keys are fetched from the team's domain when they are not pinned. Nothing here reaches the
    # network: a request with no assertion is refused before any key is needed.
    r = start("proxy")
    assert any("trusted-proxy mode" in line and "cloudflare-access" in line for line in r.output)
    assert get(r.url + "healthz")[0] == 200
    for path in ("", "api/lessons"):
        assert get(r.url + path)[0] == 401, path
    assert get(r.url + "pair")[0] == 401  # the pairing page belongs to token mode only
    assert get(r.url + "api/lessons", {"Cf-Access-Jwt-Assertion": "not.a.jwt"})[0] == 401


def test_proxy_with_pinned_keys_accepts_a_valid_assertion_and_nothing_else(start, signer):
    r = start("proxy with pinned keys")
    ok = {"Cf-Access-Jwt-Assertion": signer.token()}
    assert get(r.url + "api/lessons", ok)[0] == 200
    assert get(r.url, ok)[0] == 200
    assert get(r.url + "api/lessons", {"Cf-Access-Jwt-Assertion": signer.token(aud="b" * 32)})[0] == 401
    assert get(r.url + "api/lessons", {"Cf-Access-Jwt-Assertion": signer.token(exp_in=-3600)})[0] == 401
    assert get(r.url + "api/lessons", {"Cf-Access-Jwt-Assertion": signer.token(iss="https://other.example")})[0] == 401
    assert get(r.url + "api/lessons", {"Cf-Access-Jwt-Assertion": signer.token(key=Signer("other").private)})[0] == 401
    assert get(r.url + "api/lessons")[0] == 401


# -- safe by default --------------------------------------------------------------------------

def cardinal_serve(env: dict[str, str]) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "cardinal.cli", "serve"], capture_output=True, text=True,
                          cwd=ROOT, env=clean_env(env), timeout=30)


def test_listening_beyond_loopback_without_an_access_mode_exits_2_with_the_message_on_the_page(tmp_path):
    done = cardinal_serve({"CARDINAL_HOST": "0.0.0.0", "CARDINAL_PORT": "0", "CARDINAL_DATA_DIR": str(tmp_path / "d")})
    assert done.returncode == 2
    quoted = re.search(r"```text\n(cardinal: Refusing to listen.*?)```", DOC.read_text(encoding="utf-8"), re.S)
    assert quoted, "the page should quote the refusal"
    assert done.stderr.strip() == quoted.group(1).strip()
    assert not (tmp_path / "d").exists()  # nothing was created


@pytest.mark.parametrize(
    "env, says",
    [
        ({"CARDINAL_HOST": "0.0.0.0", "CARDINAL_TOKEN": "short"}, "at least 16 characters"),
        ({"CARDINAL_HOST": "0.0.0.0", "CARDINAL_TRUST_PROXY": "cloudflare-access"}, "CARDINAL_ACCESS_TEAM_DOMAIN"),
        ({"CARDINAL_HOST": "0.0.0.0", "CARDINAL_TOKEN": TOKEN, "CARDINAL_TRUST_PROXY": "cloudflare-access"}, "Choose one access mode"),
    ],
)
def test_the_other_refusals_the_page_lists_exit_2_and_say_why(env, says, tmp_path):
    done = cardinal_serve({"CARDINAL_PORT": "0", "CARDINAL_DATA_DIR": str(tmp_path / "d"), **env})
    assert done.returncode == 2 and says in done.stderr
    text = DOC.read_text(encoding="utf-8")
    assert "shorter than 16 characters" in text and "both modes set at once" in text
