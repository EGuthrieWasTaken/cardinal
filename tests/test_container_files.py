"""Task 5.2, the parts that need no container runtime: what the Dockerfile promises.

The image itself is built, started and restarted by the `container` job in CI
(`tools/check_container.sh`). These tests keep the Dockerfile honest between those runs: the
user it drops to, the volume, the settings it bakes in, that every file it copies exists and
is not hidden by `.dockerignore`, and that its health check really succeeds against a healthy
service and fails against anything else.
"""

from __future__ import annotations

import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest

from serverkit import AUDIENCE, ROOT, TEAM, LiveServer, Signer

DOCKERFILE = (ROOT / "Dockerfile").read_text(encoding="utf-8")


def instructions() -> list[tuple[str, str]]:
    """(INSTRUCTION, arguments) with line continuations joined and comments dropped."""
    joined = re.sub(r"\\\n", " ", DOCKERFILE)
    out = []
    for line in joined.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            keyword, _, rest = line.partition(" ")
            out.append((keyword.upper(), rest.strip()))
    return out


def final_stage() -> list[tuple[str, str]]:
    ins = instructions()
    last_from = max(i for i, (k, _) in enumerate(ins) if k == "FROM")
    return ins[last_from:]


def test_the_base_image_is_a_pinned_python_tag_that_can_be_overridden():
    arg = next(v for k, v in instructions() if k == "ARG")
    assert re.fullmatch(r"PYTHON_IMAGE=python:3\.\d+-slim", arg), arg
    assert all(v.startswith("${PYTHON_IMAGE}") for k, v in instructions() if k == "FROM")


def test_the_service_runs_as_a_numeric_non_root_user():
    users = [v for k, v in final_stage() if k == "USER"]
    assert users == ["cardinal"]
    created = " ".join(v for k, v in final_stage() if k == "RUN")
    assert re.search(r"useradd .*--uid (\d+)", created) and int(re.search(r"--uid (\d+)", created).group(1)) > 0


def test_state_lives_in_a_data_volume_the_service_user_owns():
    stage = final_stage()
    assert ("VOLUME", "/data") in stage
    run = " ".join(v for k, v in stage if k == "RUN")
    assert "mkdir /data" in run and "chown cardinal:cardinal /data" in run
    env = " ".join(v for k, v in stage if k == "ENV")
    assert "CARDINAL_DATA_DIR=/data" in env
    # Listening on all interfaces is what a container needs, so an access mode is mandatory.
    assert "CARDINAL_HOST=0.0.0.0" in env and "CARDINAL_TOKEN" not in env and "CARDINAL_TRUST_PROXY" not in env


def test_the_image_starts_cardinal_serve_on_the_documented_port():
    stage = final_stage()
    assert ("CMD", '["cardinal", "serve"]') in stage
    assert ("EXPOSE", "8765") in stage
    assert "CARDINAL_PORT=8765" in " ".join(v for k, v in stage if k == "ENV")


def test_every_copied_path_exists_and_is_not_dockerignored():
    ignore = [ln.strip().rstrip("/") for ln in (ROOT / ".dockerignore").read_text().splitlines()
              if ln.strip() and not ln.startswith("#")]
    copied = []
    for keyword, rest in instructions():
        if keyword == "COPY" and "--from" not in rest:
            *sources, _dest = shlex.split(rest)
            copied += sources
    assert copied and "." not in copied  # explicit paths only, never the whole context
    for source in copied:
        assert (ROOT / source).exists(), f"the Dockerfile copies {source}, which does not exist"
        assert source not in ignore, f".dockerignore hides {source}, which the Dockerfile copies"


def test_the_dockerignore_keeps_learner_data_and_secrets_out_of_the_build_context():
    ignore = (ROOT / ".dockerignore").read_text()
    for pattern in ("*.db", "data", ".git"):
        assert pattern in ignore.splitlines(), pattern


# -- the health check -----------------------------------------------------------------------

def healthcheck_command() -> str:
    [rest] = [v for k, v in final_stage() if k == "HEALTHCHECK"]
    command = rest.split(" CMD ", 1)[1]
    assert command.startswith("python -c ") and "/healthz" in command
    return command


def run_healthcheck(port: int | str) -> int:
    """The image's health check as `sh` would run it, with this interpreter standing in for `python`."""
    command = healthcheck_command().replace("python ", f"{shlex.quote(sys.executable)} ", 1)
    return subprocess.run(["sh", "-c", command], env={"CARDINAL_PORT": str(port), "PATH": "/usr/bin:/bin"},
                          capture_output=True, timeout=30).returncode


@pytest.fixture
def live(tmp_path):
    server = LiveServer(tmp_path / "d").start()
    yield server
    server.stop()


def test_the_health_check_passes_while_the_service_is_healthy(live):
    assert run_healthcheck(live.url.rsplit(":", 1)[1]) == 0


def test_the_health_check_works_in_every_access_mode_without_credentials(tmp_path):
    proxy = {"trust_proxy": "cloudflare-access", "access_team_domain": TEAM, "access_audience": AUDIENCE,
             "access_keys": json.dumps(Signer().jwks)}
    for name, settings in (("token", {"token": "t" * 24}), ("proxy", proxy)):
        server = LiveServer(tmp_path / name, **settings).start()
        try:
            assert run_healthcheck(server.url.rsplit(":", 1)[1]) == 0
        finally:
            server.stop()


def test_the_health_check_fails_when_nothing_is_listening():
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]  # closed again on leaving the block: nothing listens here
    assert run_healthcheck(port) != 0


def test_the_health_check_fails_when_the_database_is_unreachable(live):
    live.db.path.unlink()
    live.db.path.mkdir()  # a directory where the database file should be
    assert run_healthcheck(live.url.rsplit(":", 1)[1]) != 0
