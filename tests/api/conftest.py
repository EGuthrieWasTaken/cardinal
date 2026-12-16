"""API tests: the real FastAPI app, driven in process, on a fresh data directory."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cardinal.server import catalog  # noqa: E402
from cardinal.server.app import create_app  # noqa: E402
from cardinal.server.db import Database  # noqa: E402
from cardinal.server.settings import Settings  # noqa: E402
from serverkit import Signer  # noqa: E402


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


@pytest.fixture(scope="session")
def signer():
    return Signer()
