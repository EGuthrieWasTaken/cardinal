"""Browser tests: a static server for the repository and headless Chromium."""

from __future__ import annotations

import functools
import http.server
import mimetypes
import os
import threading
from pathlib import Path
from urllib.parse import quote

import pytest

ROOT = Path(__file__).resolve().parents[2]

mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("font/woff2", ".woff2")
mimetypes.add_type("application/json", ".json")


class _Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):  # keep test output quiet
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


@pytest.fixture(scope="session")
def site():
    handler = functools.partial(_Handler, directory=str(ROOT))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def chromium_path() -> str | None:
    env = os.environ.get("CARDINAL_CHROMIUM")
    if env:
        return env
    pre = Path("/opt/pw-browsers/chromium")
    return str(pre) if pre.exists() else None


@pytest.fixture(scope="session")
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        kwargs = {"args": ["--no-sandbox"]}
        exe = chromium_path()
        if exe:
            kwargs["executable_path"] = exe
        b = p.chromium.launch(**kwargs)
        yield b
        b.close()


@pytest.fixture
def new_page(browser, site):
    """Make pages in fresh contexts (fresh localStorage); closes them afterwards."""
    contexts = []

    def make(**context_kwargs):
        ctx = browser.new_context(**context_kwargs)
        contexts.append(ctx)
        ctx.on("dialog", lambda d: d.accept())
        page = ctx.new_page()
        page.set_default_timeout(5000)
        page.errors = []
        page.on("pageerror", lambda e: page.errors.append(str(e)))
        return page

    yield make
    for c in contexts:
        c.close()


@pytest.fixture
def live_server(tmp_path):
    """Start the real cardinal service on a free port. Call it with Settings overrides."""
    from serverkit import LiveServer

    started: list[LiveServer] = []

    def make(**settings) -> LiveServer:
        server = LiveServer(tmp_path / f"data{len(started)}", **settings).start()
        started.append(server)
        return server

    yield make
    for server in started:
        server.stop()


PHONE_UA = ("Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/130.0.0.0 Mobile Safari/537.36")
LAPTOP_UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
             "Chrome/130.0.0.0 Safari/537.36")
PHONE = dict(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True, user_agent=PHONE_UA)
LAPTOP = dict(viewport={"width": 1280, "height": 800}, user_agent=LAPTOP_UA)


def server_lesson_url(server, course: str = "study-course", lesson: str = "study-lesson", query: str = "?test=1") -> str:
    return f"{server.url}/{query}#/lesson/{course}/{lesson}"


def lesson_url(site: str, name: str = "main", widgets: bool = True) -> str:
    path = quote(f"/tests/fixtures/player/{name}.json", safe="")
    q = "?test=1" + ("&widgets=/tests/browser/widgets/" if widgets else "")
    return f"{site}/web/index.html{q}#/file/{path}"


def open_lesson(page, site: str, name: str = "main"):
    page.goto(lesson_url(site, name))
    page.wait_for_selector(".card-inner")
    return page


def pytest_collection_modifyitems(items):
    for item in items:
        if "tests/browser" in str(item.fspath).replace("\\", "/"):
            item.add_marker(pytest.mark.browser)
