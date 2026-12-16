"""Shared by the API and browser tests: small lessons, signed assertions, a live server."""

from __future__ import annotations

import socket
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
