"""API tests: the real FastAPI app, driven in process, on a fresh data directory."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import helpers  # noqa: E402
from cardinal.server import catalog  # noqa: E402
from cardinal.server.app import create_app  # noqa: E402
from cardinal.server.db import Database  # noqa: E402
from cardinal.server.settings import Settings  # noqa: E402


def pytest_collection_modifyitems(items):
    for item in items:
        if "tests/api/" in str(item.fspath).replace("\\", "/"):
            item.add_marker(pytest.mark.api)


@pytest.fixture
def data_dir(tmp_path):
    return tmp_path / "data"


@pytest.fixture
def make_app(data_dir):
    """Build an app with the given settings overrides on this test's data directory."""

    def make(**overrides):
        return create_app(Settings(data_dir=data_dir, **overrides))

    return make


@pytest.fixture
def make_client(make_app):
    clients: list[TestClient] = []

    def make(**overrides):
        client = TestClient(make_app(**overrides))
        client.__enter__()
        clients.append(client)
        return client

    yield make
    for c in clients:
        c.__exit__(None, None, None)


@pytest.fixture
def client(make_client):
    return make_client()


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


@pytest.fixture
def load(data_dir):
    """Import lessons into the data directory (before or while the app runs)."""

    def do(*lessons: dict) -> None:
        db = Database(data_dir)
        db.prepare()
        with db.write() as con:
            for lesson in lessons:
                catalog.import_lesson(con, lesson)

    return do


# -- signed access assertions for trusted-proxy tests ---------------------------------------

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


@pytest.fixture(scope="session")
def signer():
    return Signer()
