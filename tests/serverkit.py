"""Shared by the API and browser tests: small lessons, signed assertions, a live server."""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import json
from pathlib import Path
from typing import Any

import helpers
from cardinal.server import catalog
from cardinal.server.app import create_app
from cardinal.server.db import Database
from cardinal.server.settings import Settings

ROOT = Path(__file__).resolve().parents[1]


def make_lesson(cards_by_chapter: dict[str, list[dict]], *, lesson_id="a-lesson", course_id="a-course") -> dict:
    """A lesson with the given chapters; every card is published."""
    chapters = [
        {"id": cid, "title": cid.replace("-", " ").title(),
         "cards": [{**c, "status": "published"} for c in cards]}
        for cid, cards in cards_by_chapter.items()
    ]
    lesson = helpers.lesson(chapters=chapters)
    lesson["id"] = lesson_id
    lesson["course"]["id"] = course_id
    return lesson


TEAM = "example-team.cloudflareaccess.com"
AUDIENCE = "a" * 32


class Signer:
    """Makes signed assertions the way the proxy does, with a key pair generated for the test."""

    def __init__(self, kid: str = "key-1"):
        import jwt
        from cryptography.hazmat.primitives.asymmetric import rsa

        self.kid = kid
        self.private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        jwk = jwt.algorithms.RSAAlgorithm.to_jwk(self.private.public_key(), as_dict=True)
        self.jwks = {"keys": [{**jwk, "kid": kid, "use": "sig", "alg": "RS256"}]}

    def token(self, *, aud=AUDIENCE, iss=f"https://{TEAM}", exp_in: int = 3600, kid: str | None = None,
              key=None, extra: dict | None = None) -> str:
        import time

        import jwt

        now = int(time.time())
        claims = {"aud": [aud] if isinstance(aud, str) else aud, "iss": iss, "iat": now, "exp": now + exp_in,
                  "sub": "someone", "type": "app", **(extra or {})}
        return jwt.encode(claims, key or self.private, algorithm="RS256", headers={"kid": kid or self.kid})


class LiveServer:
    """The real service on a free loopback port, in a thread, on its own data directory."""

    def __init__(self, data_dir: Path, **settings: Any):
        import uvicorn

        self.data_dir = Path(data_dir)
        self.settings = Settings(data_dir=self.data_dir, **settings)
        self.db = Database(self.data_dir)
        self._sock = socket.socket()
        self._sock.bind(("127.0.0.1", 0))
        self.url = f"http://127.0.0.1:{self._sock.getsockname()[1]}"
        app = create_app(self.settings)
        self.app = app
        self._server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
        self._thread = threading.Thread(target=self._server.run, kwargs={"sockets": [self._sock]}, daemon=True)

    def start(self) -> "LiveServer":
        self._thread.start()
        deadline = time.time() + 15
        while not self._server.started:
            if time.time() > deadline or not self._thread.is_alive():
                raise RuntimeError("the test server did not start")
            time.sleep(0.02)
        return self

    def stop(self) -> None:
        self._server.should_exit = True
        self._thread.join(timeout=10)
        self._sock.close()

    # -- helpers for tests ----------------------------------------------------------------

    def load(self, *lessons: dict) -> None:
        self.db.prepare()
        with self.db.write() as con:
            for lesson in lessons:
                catalog.import_lesson(con, lesson)

    def get(self, path: str, headers: dict | None = None) -> Any:
        req = urllib.request.Request(self.url + path, headers=headers or {})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)

    def attempts(self, course: str, **params: str) -> list[dict]:
        query = "&".join(f"{k}={v}" for k, v in {"course": course, **params}.items())
        return self.get(f"/api/attempts?{query}")["attempts"]

    def state(self, course: str, lesson: str) -> dict:
        return self.get(f"/api/progress/{course}/{lesson}")


def server_lesson(lesson_id: str = "study-lesson", course_id: str = "study-course") -> dict:
    """A small published lesson with every kind of answerable card and no widgets."""
    options = [{"text": "first"}, {"text": "second", "misconception": "picks-the-second"}, {"text": "third"}]
    return make_lesson(
        {
            "chapter-one": [
                helpers.concept("c-one", title="Concept one", body="The first idea."),
                helpers.mc("q-one", title="Question one", options=options, correct=0),
                helpers.numeric("q-num", title="A number"),
            ],
            "chapter-two": [
                helpers.concept("c-two", title="Concept two", body="The second idea."),
                helpers.drill("q-drill", title="Name it"),
                helpers.mc("q-two", title="Question two", options=options, correct=2),
                helpers.mc("q-quiz", title="Quiz question", options=options, correct=1, tags=["quiz"]),
            ],
        },
        lesson_id=lesson_id,
        course_id=course_id,
    )


class AccessProxy:
    """A stand-in for an authenticating reverse proxy such as Cloudflare Access.

    It forwards to the real service, but only for requests that carry its session cookie.
    Anything else is redirected to a sign-in page on a *different origin* (a different port), as
    a real proxy redirects to its identity provider. Signing in sends the browser back through
    `/__proxy/callback` on the proxy's own origin, which sets the cookie there.

    `sessions` holds the valid session ids; `expire()` empties it, which is what "the proxy's
    sign-in has expired" looks like to the app.
    """

    COOKIE = "proxy_session"

    def __init__(self, upstream: str):
        import http.server
        import secrets

        self.upstream = upstream
        self.sessions: set[str] = set()
        self.log: list[dict] = []  # one entry per request: method, path, cookie sent?, session valid?
        proxy = self

        class App(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def _session(self) -> str | None:
                for part in self.headers.get("Cookie", "").split(";"):
                    name, _, value = part.strip().partition("=")
                    if name == proxy.COOKIE:
                        return value
                return None

            def _redirect(self, location: str, cookie: str | None = None):
                self.send_response(302)
                self.send_header("Location", location)
                if cookie:
                    self.send_header("Set-Cookie", cookie)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def _handle(self):
                import http.client
                import urllib.parse

                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length else None  # always, or the next request on this connection breaks
                url = urllib.parse.urlsplit(self.path)
                query = urllib.parse.parse_qs(url.query)
                if url.path == "/__proxy/callback":
                    sid = secrets.token_hex(8)
                    proxy.sessions.add(sid)
                    return self._redirect(query.get("return", ["/"])[0], f"{proxy.COOKIE}={sid}; Path=/; HttpOnly")
                sid = self._session()
                proxy.log.append({"method": self.command, "path": self.path, "cookie": sid is not None, "valid": sid in proxy.sessions,
                                  "mode": self.headers.get("Sec-Fetch-Mode"), "dest": self.headers.get("Sec-Fetch-Dest")})
                if sid not in proxy.sessions:
                    back = f"{proxy.url}{self.path}"
                    return self._redirect(f"{proxy.signin_url}/login?return={urllib.parse.quote(back, safe='')}")
                host, port = proxy.upstream.removeprefix("http://").split(":")
                conn = http.client.HTTPConnection(host, int(port), timeout=30)
                headers = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "connection", "accept-encoding")}
                conn.request(self.command, self.path, body=body, headers=headers)
                r = conn.getresponse()
                data = r.read()
                self.send_response(r.status)
                for k, v in r.getheaders():
                    if k.lower() not in ("transfer-encoding", "connection", "content-length", "date", "server"):
                        self.send_header(k, v)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(data)
                conn.close()

            do_GET = do_POST = do_PUT = do_HEAD = _handle

        class SignIn(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                import urllib.parse

                if self.headers.get("Sec-Fetch-Dest", "document") != "document":
                    # Signing in needs the learner at a page; an icon or an API call cannot do it.
                    self.send_response(403)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
                back = query.get("return", ["/"])[0]
                origin = "/".join(back.split("/", 3)[:3])
                self.send_response(302)  # "signed in": hand the browser back to the proxy to set its cookie
                self.send_header("Location", f"{origin}/__proxy/callback?return={urllib.parse.quote(back, safe='')}")
                self.send_header("Content-Length", "0")
                self.end_headers()

        class Quiet(http.server.ThreadingHTTPServer):
            daemon_threads = True

            def handle_error(self, request, client_address):  # a browser hanging up mid-request is not news
                pass

        self._app = Quiet(("127.0.0.1", 0), App)
        self._signin = Quiet(("127.0.0.1", 0), SignIn)
        self.url = f"http://127.0.0.1:{self._app.server_address[1]}"
        self.signin_url = f"http://127.0.0.1:{self._signin.server_address[1]}"
        self._threads = [threading.Thread(target=s.serve_forever, daemon=True) for s in (self._app, self._signin)]

    def start(self) -> "AccessProxy":
        for t in self._threads:
            t.start()
        return self

    def stop(self) -> None:
        for s in (self._app, self._signin):
            s.shutdown()
            s.server_close()

    def expire(self) -> None:
        """The proxy's sign-in has expired: every session cookie stops working."""
        self.sessions.clear()

    def sign_in(self, context) -> None:
        """Do what the learner does at the proxy's sign-in page, for a Playwright context."""
        page = context.new_page()
        page.goto(f"{self.url}/__proxy/callback?return={self.url}/healthz")
        page.close()


# -- `cardinal serve` as a real process ----------------------------------------------------------

def clean_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """The environment for a `cardinal` subprocess: no CARDINAL_* settings except those given."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("CARDINAL_")}
    env.update(extra or {})
    return env


def spawn_serve(args: list[str], env_extra: dict[str, str] | None = None) -> subprocess.Popen:
    return subprocess.Popen(
        [sys.executable, "-m", "cardinal.cli", "serve", *args],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=clean_env(env_extra), cwd=ROOT,
    )


def wait_for_address(proc: subprocess.Popen, timeout: float = 20.0) -> tuple[str, list[str]]:
    """The address `cardinal serve` prints, and every line it printed up to then."""
    deadline = time.time() + timeout
    seen: list[str] = []
    while time.time() < deadline:
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                break
            continue
        seen.append(line)
        m = re.search(r"is running at (http://\S+)", line)
        if m:
            return m.group(1), seen
    raise AssertionError("cardinal serve did not print its address:\n" + "".join(seen))
