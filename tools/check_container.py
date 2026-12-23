#!/usr/bin/env python3
"""Check a built cardinal image the way a deployment uses it (run by the `container` CI job).

    python3 tools/check_container.py <image>

It starts the image with a volume and a token, waits for its health check to pass, imports the
bundled lessons, records an answer and a place in a lesson, then removes the container, starts a
new one on the same volume and checks that all of it is still there. It also checks that the
service runs as a non-root user, that it refuses to start without an access mode, that it
answers 401 without the token, and that a custom widget added through its MCP endpoint is run in
the image's own Chromium (a working widget passes; a broken one and one that loops forever fail).
Needs only Python's standard library and the `docker` command.
"""

from __future__ import annotations

import json
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

DOCKER = "docker"
PORT = 8765


def docker(*args: str, check: bool = True, timeout: int = 120, stdin: str | None = None) -> subprocess.CompletedProcess:
    done = subprocess.run([DOCKER, *args], capture_output=True, text=True, timeout=timeout, input=stdin)
    if check and done.returncode != 0:
        raise Failure(f"docker {' '.join(args)} failed ({done.returncode}):\n{done.stdout}{done.stderr}")
    return done


class Failure(Exception):
    pass


# Run inside the container, as the service user, against the service itself: what an agent does
# to add a widget, over the endpoint a client would use. Prints each call's `verification` as JSON.
WIDGET_SCRIPT = """
import asyncio, json, os, sys
import httpx2
from mcp.client import Client
from mcp.client.streamable_http import streamable_http_client

course = sys.argv[1]
schema = {"type": "object", "additionalProperties": False, "properties": {"n": {"type": "integer", "default": 3}}}
widgets = {
    "container-check": "onParams((p) => readout({ n: p.n }));",
    "container-broken": "throw new Error('broken on purpose');",
    "container-loops": "while (true) {}",
}

async def main():
    headers = {"Authorization": "Bearer " + os.environ["CARDINAL_TOKEN"]}
    url = "http://127.0.0.1:%s/mcp" % os.environ["CARDINAL_PORT"]
    transport = streamable_http_client(url, http_client=httpx2.AsyncClient(headers=headers, timeout=120))
    out = {}
    async with Client(transport) as client:
        for name, code in widgets.items():
            result = await client.call_tool("add_widget", {
                "course": course, "name": name, "title": name, "description": "A check.", "code": code,
                "params": schema, "readouts": [{"name": "n", "note": "n"}]})
            data = result.structured_content or json.loads("".join(c.text for c in result.content))
            out[name] = {"status": data.get("status"), "verification": data.get("verification")}
    print(json.dumps(out))

asyncio.run(main())
"""


def expect(condition: bool, what: str) -> None:
    if not condition:
        raise Failure(what)
    print(f"ok   {what}", flush=True)


class Container:
    def __init__(self, image: str, name: str, volume: str, token: str):
        self.image, self.name, self.volume, self.token = image, name, volume, token
        self.base = ""

    def start(self) -> None:
        docker("run", "-d", "--name", self.name, "-v", f"{self.volume}:/data", "-e", f"CARDINAL_TOKEN={self.token}",
               "-p", f"127.0.0.1::{PORT}", self.image)
        mapped = docker("port", self.name, str(PORT)).stdout.split()[0]  # 127.0.0.1:49153
        self.base = f"http://127.0.0.1:{mapped.rsplit(':', 1)[1]}"

    def wait_healthy(self, seconds: int = 120) -> None:
        deadline = time.time() + seconds
        status = ""
        while time.time() < deadline:
            status = docker("inspect", "-f", "{{.State.Health.Status}}", self.name).stdout.strip()
            if status == "healthy":
                return
            if docker("inspect", "-f", "{{.State.Running}}", self.name).stdout.strip() != "true":
                raise Failure(f"{self.name} stopped before it became healthy:\n{self.logs()}")
            time.sleep(1)
        raise Failure(f"{self.name} was still {status!r} after {seconds}s:\n{self.logs()}")

    def logs(self) -> str:
        done = docker("logs", self.name, check=False)
        return done.stdout + done.stderr

    def request(self, method: str, path: str, body: dict | None = None, *, token: bool = True) -> tuple[int, object]:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {self.token}"
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as e:
            raw = e.read()
            try:
                return e.code, json.loads(raw)
            except ValueError:
                return e.code, raw.decode("utf-8", "replace")

    def remove(self) -> None:
        docker("rm", "-f", self.name, check=False)


# Run inside the container when a working widget does not pass, to show what the browser said: the tool's
# own message keeps only the first line of a launch error, and the reason is usually further down.
LAUNCH_PROBE = """
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    p.chromium.launch(channel="chromium", args=["--no-sandbox"]).close()
print("the launch itself works")
"""


def main(image: str) -> int:
    suffix = secrets.token_hex(4)
    volume, token = f"cardinal-check-{suffix}", secrets.token_urlsafe(32)
    first = Container(image, f"cardinal-check-{suffix}-a", volume, token)
    second = Container(image, f"cardinal-check-{suffix}-b", volume, token)
    failed = False
    try:
        # Refuses to start on a network address without an access mode.
        bare = docker("run", "--rm", "--name", f"cardinal-check-{suffix}-bare", image, check=False)
        expect(bare.returncode == 2 and "CARDINAL_TOKEN" in bare.stderr,
               "starting without an access mode exits 2 and names the settings that would allow it")

        first.start()
        first.wait_healthy()
        expect(True, "the health check reports the container healthy")
        who = docker("exec", first.name, "id", "-u").stdout.strip()
        expect(who.isdigit() and int(who) != 0, f"the service runs as a non-root user (uid {who})")
        status, body = first.request("GET", "/healthz", token=False)
        expect(status == 200 and body.get("status") == "ok" and "version" in body, "/healthz answers without the token")
        expect(first.request("GET", "/api/lessons", token=False)[0] == 401, "the API answers 401 without the token")
        expect(first.request("GET", "/api/lessons")[0] == 200, "the API answers with the token")

        docker("exec", first.name, "cardinal", "import", "--bundled")
        status, listing = first.request("GET", "/api/lessons")
        lessons = listing["lessons"]
        expect(status == 200 and len(lessons) == 4, f"the bundled lessons are imported ({len(lessons)})")
        course, lesson = lessons[0]["course"], lessons[0]["lesson"]
        status, content = first.request("GET", f"/api/lessons/{course}/{lesson}")
        card = next(c for ch in content["chapters"] for c in ch["cards"] if c["type"] == "multiple-choice")
        status, saved = first.request("POST", "/api/attempts", {
            "course": course, "card": card["id"], "answer": {"choice": card["correct"]}, "correct": True,
            "device": {"id": "container-check", "label": "container check"}})
        expect(status in (200, 201), "an answer is recorded")
        status, _ = first.request("PUT", f"/api/progress/{course}/{lesson}/position", {"value": card["id"]})
        expect(status in (200, 204), "a place in the lesson is recorded")

        done = docker("exec", "-i", first.name, "python", "-", course, timeout=300, stdin=WIDGET_SCRIPT)
        checked = json.loads(done.stdout.strip().splitlines()[-1])
        good, bad = checked["container-check"], checked["container-broken"]
        if good["verification"]["state"] != "passed":
            probe = docker("exec", first.name, "python", "-c", LAUNCH_PROBE, check=False)
            print(f"a launch of the image's Chromium says:\n{probe.stdout}{probe.stderr[-6000:]}", file=sys.stderr, flush=True)
        expect(good["verification"]["state"] == "passed" and good["status"] == "published",
               f"a working custom widget passes its check in the image's Chromium and is published ({good['verification']})")
        expect(bad["verification"]["state"] == "failed" and bad["status"] == "draft"
               and any("broken on purpose" in f for f in bad["verification"]["findings"]),
               "a broken custom widget fails it, stays a draft, and the finding says why")
        loops = checked["container-loops"]
        expect(loops["verification"]["state"] == "failed" and loops["status"] == "draft",
               f"a widget that loops forever fails it instead of hanging ({loops['verification']['findings']})")

        first.remove()
        expect(docker("ps", "-a", "--filter", f"name={first.name}", "-q").stdout.strip() == "", "the first container is removed")

        second.start()
        second.wait_healthy()
        status, listing = second.request("GET", "/api/lessons")
        expect(status == 200 and len(listing["lessons"]) == 4, "a new container on the same volume still has the lessons")
        status, progress = second.request("GET", f"/api/progress/{course}/{lesson}")
        expect(status == 200 and progress["position"] == card["id"], "the place in the lesson survived")
        expect(progress["answers"].get(card["id"], {}).get("choice") == card["correct"], "the answer survived")
        status, attempts = second.request("GET", f"/api/attempts?course={course}")
        expect(status == 200 and len(attempts["attempts"]) == 1, "the attempt history survived")
    except Failure as exc:
        failed = True
        print(f"FAIL {exc}", file=sys.stderr)
    finally:
        first.remove()
        second.remove()
        docker("volume", "rm", "-f", volume, check=False)
    if not failed:
        print("the container behaves as deployed")
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
