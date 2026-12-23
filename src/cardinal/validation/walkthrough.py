"""The render walk-through: open every card in the real player.

Each lesson is loaded in headless Chromium through Playwright. Every card is
opened, every question is answered with its stored correct answer through the
player's own UI, and a card is reported when it throws, fails to render math or
a widget, or does not grade its own answer as correct. Drafts are walked too: a
copy of the lesson with every card marked published is served from memory.
"""

from __future__ import annotations

import copy
import json
import os
import re
import signal
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator, TypeVar
from urllib.parse import quote

from ..content import iter_cards, read_lesson
from ..devserver import serve
from ..paths import repo_root, widgets_dir
from .findings import ERROR, WARNING, Finding
from .runner import lesson_files
from .schema_check import widget_aliases
from .textfields import card_text_fields
from .verification import FAILED, PASSED, UNAVAILABLE, Verification

T = TypeVar("T")

#: The pattern of a card's `widget.name` for a one-off widget of a course, as the server and the player have it.
CUSTOM = re.compile(r"^custom:([a-z0-9]+(?:-[a-z0-9]+)*)/([a-z0-9]+(?:-[a-z0-9]+)*)$")


#: How long one widget check may take, in seconds, before its browser is killed and the widget fails. It is longer than
#: every wait inside the page together, and the only thing that ends a check if a looping widget has frozen the page.
CHECK_DEADLINE = 60


class WalkthroughUnavailable(RuntimeError):
    """Playwright or Chromium is not installed."""


class WalkthroughTimedOut(RuntimeError):
    """The walk was still running at its time limit, and its browser was killed."""


def _chromium() -> str | None:
    env = os.environ.get("CARDINAL_CHROMIUM")
    if env:
        return env
    pre = Path("/opt/pw-browsers/chromium")
    return str(pre) if pre.exists() else None


def _field_containing(card: dict, source: str) -> str | None:
    for field, text in card_text_fields(card):
        if source in text:
            return field
    return None


def _publish_all(lesson: dict) -> dict:
    doc = copy.deepcopy(lesson)
    for _ch, card in iter_cards(doc):
        if isinstance(card, dict):
            card["status"] = "published"
    return doc


def walk_lesson(page, base: str, lesson: dict, rel: str, custom: dict[str, dict[str, Any]] | None = None) -> list[Finding]:
    """Walk one lesson in `page`. `custom` maps `custom:<course>/<name>` to the widget record the server would send
    (code, parameter schema, readouts, height); a custom widget not in it does not load, which is reported."""
    cards = {c.get("id"): c for _ch, c in iter_cards(lesson) if isinstance(c, dict)}
    page.route(re.compile(r"^[^?#]*/__lesson__\.json$"), lambda r: r.fulfill(
        status=200, content_type="application/json", body=json.dumps(_publish_all(lesson))))

    def widget_route(route):
        name = route.request.url.split("/__widgets__/", 1)[1].split("?", 1)[0].split("#", 1)[0]
        f = widgets_dir() / name
        if name and "/" not in name and f.is_file():
            ctype = "application/json" if name.endswith(".json") else "text/javascript"
            route.fulfill(status=200, content_type=ctype, body=f.read_bytes())
        else:
            route.fulfill(status=404, body="not found")

    page.route(re.compile(r"^[^?#]*/__widgets__/[^/?#]+$"), widget_route)

    def custom_route(route):
        course, name = re.search(r"/api/widgets/([^/?#]+)/([^/?#]+)$", route.request.url.split("?", 1)[0]).groups()
        record = (custom or {}).get(f"custom:{course}/{name}")
        if record is None:
            route.fulfill(status=404, content_type="application/json", body=json.dumps({"detail": f"no custom widget {course}/{name}"}))
        else:
            route.fulfill(status=200, content_type="application/json", body=json.dumps(record))

    page.route(re.compile(r"^[^?#]*/api/widgets/[^/?#]+/[^/?#]+$"), custom_route)
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    # The widgets are served from beside the player's own files (`/web/__widgets__/`), so that a widget's
    # `../js/text.js` imports resolve exactly as they do from `web/widgets/`.
    url = f"{base}/web/index.html?test=1&widgets=/web/__widgets__/#/file/{quote('/__lesson__.json', safe='')}"
    page.goto(url)
    page.wait_for_function("window.__cardinal && window.__cardinal.player", timeout=15000)
    results = page.evaluate("window.__cardinal.walk()")

    findings: list[Finding] = []
    for r in results:
        cid = r["id"]
        card = cards.get(cid, {})
        for t in r["tex"]:
            findings.append(Finding(
                ERROR, cid, _field_containing(card, t["source"]),
                f"TeX expression `{t['source']}` failed to render: {t['message']}", file=rel))
        for w in r["widget"]:
            # A sandbox refusal and a silent widget already say what happened; anything else failed to load or mount.
            said = w["message"] if w.get("kind") in ("violation", "silent") else f"widget failed to load or mount: {w['message']}"
            findings.append(Finding(ERROR, cid, "widget", said, file=rel))
        for p in r["page"]:
            findings.append(Finding(ERROR, cid, None, f"the card threw an error: {p.splitlines()[0]}", file=rel))
        a = r["answer"]
        if a is not None and not a["ok"]:
            field = "answer" if card.get("type") == "numeric" else "correct"
            findings.append(Finding(ERROR, cid, field, f"the card does not grade its own answer as correct: {a['reason']}", file=rel))
    for e in errors:
        findings.append(Finding(ERROR, None, None, f"page error during the walk-through: {e}", file=rel))
    return findings


# -- custom widgets ---------------------------------------------------------------------------------------------------

#: What stands in for a custom widget the command line cannot reach: it mounts, reports one value and does nothing else.
_HELD = {
    "title": "Held by the server", "code": "readout({ held: 1 });", "height": 120,
    "params": {"type": "object", "properties": {}}, "readouts": [{"name": "held", "note": "stands in for the widget"}],
}


def held_custom(lesson: dict, rel: str) -> tuple[list[Finding], dict[str, dict[str, Any]]]:
    """For a lesson read from a file: a warning for each card that names a custom widget, and a stand-in for each.
    A widget the library has promoted (see `widget_aliases`) is not one of them: the player walks the library's.

    A custom widget's code lives on the server, not in the lesson file, so the command line cannot walk it. The
    server checks it when it is added, and does not publish a card that uses one that failed.
    """
    findings, stand_ins = [], {}
    promoted = widget_aliases()  # a promoted widget is the library's now, and is walked as such
    for _ch, card in iter_cards(lesson):
        widget = card.get("widget") if isinstance(card, dict) else None
        name = widget.get("name") if isinstance(widget, dict) else None
        if isinstance(name, str) and CUSTOM.match(name) and name not in promoted:
            stand_ins[name] = {**_HELD, "widget": name, "rev": 0}
            findings.append(Finding(
                WARNING, card.get("id"), "widget.name",
                f"custom widget `{name}` is held by the server, not walked here: it is checked when it is added or changed, "
                "and a card that uses it cannot be published until it passes", file=rel))
    return findings, stand_ins


def _in_thread(work: Callable[[], T]) -> T:
    """Run `work` on a thread of its own and return what it returns (or raise what it raised).

    Playwright's sync API refuses to start on a thread that already runs an event loop or another Playwright, so the
    browser check never uses the caller's thread.
    """
    box: dict[str, Any] = {}

    def run() -> None:
        try:
            box["value"] = work()
        except BaseException as err:  # re-raised on the caller's thread
            box["error"] = err

    thread = threading.Thread(target=run, name="widget-check", daemon=True)
    thread.start()
    thread.join()
    if "error" in box:
        raise box["error"]
    return box["value"]


def _probe_lesson(widget: str) -> dict:
    """A lesson of one card that uses the widget with no params of its own (so the widget's defaults apply)."""
    card = {"id": "widget-check", "type": "try-it", "status": "published", "title": "Widget check", "body": "Checking the widget.",
            "prompt": "Checking the widget.", "widget": {"name": widget, "params": {}}}
    return {"schema_version": 1, "id": "widget-check", "title": "Widget check",
            "course": {"id": "widget-check", "code": "CHECK", "title": "Widget check", "acronyms": []},
            "chapters": [{"id": "check", "title": "Check", "cards": [card]}]}


def verify_custom_widget(course: str, name: str, record: dict[str, Any]) -> Verification:
    """Run a custom widget in the real player, in headless Chromium, and say whether it works.

    It passes when the widget mounts, reports at least one of the readouts it declares, and breaks no rule of its
    sandbox. The widget runs exactly as a learner's card would run it (the same player, the same sandboxed frame), on
    a one-card lesson that gives it no params, so the schema's defaults apply. `unavailable` when this machine has no
    Playwright or Chromium: that is no verdict on the widget.
    """
    widget = f"custom:{course}/{name}"
    try:
        findings = walk_in_browser(_probe_lesson(widget), {widget: record})
    except WalkthroughUnavailable as exc:
        return Verification(UNAVAILABLE, message=str(exc))
    except WalkthroughTimedOut as exc:
        return Verification(FAILED, (str(exc),))
    problems = tuple(dict.fromkeys(f.message for f in findings if f.severity == ERROR))
    return Verification(FAILED, problems) if problems else Verification(PASSED)


def walk_in_browser(lesson: dict, custom: dict[str, dict[str, Any]] | None = None, rel: str = "") -> list[Finding]:
    """Walk one lesson held in memory in a headless Chromium of its own (see `walk_lesson` for `custom`).

    Raises `WalkthroughUnavailable` where there is no Playwright or Chromium, and `WalkthroughTimedOut` when the walk
    takes longer than `CHECK_DEADLINE`.
    """
    return _in_thread(lambda: _walk_in_browser(lesson, custom, rel))


def _walk_in_browser(lesson: dict, custom: dict[str, dict[str, Any]] | None, rel: str) -> list[Finding]:
    with serve(repo_root()) as base, _playwright() as p, _browser(p) as browser:
        limit = CHECK_DEADLINE
        overdue = threading.Event()
        try:
            with _time_limit(browser, limit, overdue):
                page = browser.new_context().new_page()
                page.set_default_timeout(15000)
                findings = walk_lesson(page, base, lesson, rel, custom=custom)
        except Exception:
            if not overdue.is_set():
                raise
        if overdue.is_set():
            raise WalkthroughTimedOut(f"the check did not finish within {limit} s, so its browser was stopped; "
                                      "code that loops forever does this")
        return findings


@contextmanager
def _time_limit(browser, seconds: float, overdue: threading.Event) -> Iterator[None]:
    """Kill `browser`, and set `overdue`, if the body is still running after `seconds`.

    A widget that loops in a browser which shares a process between the page and its frames blocks every call made into
    the page, and those calls have no timeout of their own. Killing the browser is what makes them return.
    """
    processes = browser.new_browser_cdp_session().send("SystemInfo.getProcessInfo")["processInfo"]
    pid = next(entry["id"] for entry in processes if entry["type"] == "browser")

    def kill() -> None:
        overdue.set()
        try:
            if hasattr(os, "killpg") and os.getpgid(pid) == pid:  # Playwright gives the browser a group of its own
                os.killpg(pid, signal.SIGKILL)  # its frame processes too
            else:
                os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass

    timer = threading.Timer(seconds, kill)
    timer.daemon = True
    timer.start()
    try:
        yield
    finally:
        timer.cancel()


def _playwright():
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        raise WalkthroughUnavailable("the walk-through needs Playwright: pip install 'cardinal[walkthrough]' && playwright install chromium") from exc
    return sync_playwright()


@contextmanager
def _browser(p) -> Iterator[Any]:
    """A Chromium with a home of its own, both gone afterwards."""
    with tempfile.TemporaryDirectory(prefix="cardinal-browser-", ignore_cleanup_errors=True) as home:
        browser = _launch(p, home)
        try:
            yield browser
        finally:
            browser.close()


def _launch(p, home: str):
    # A service user often has no home, and the full Chromium dies at start when it cannot make a folder for its crash
    # reports there (`chrome_crashpad_handler: --database is required`), so it is given one.
    env = {**os.environ, "HOME": home, "XDG_CONFIG_HOME": os.path.join(home, ".config"),
           "XDG_CACHE_HOME": os.path.join(home, ".cache")}
    kwargs: dict = {"args": ["--no-sandbox"], "env": env}
    exe = _chromium()
    if exe:
        kwargs["executable_path"] = exe
    else:
        # Not Playwright's default, the headless shell: it runs a sandboxed frame in the page's own process, so a widget
        # that loops freezes the page. The full Chromium gives the frame its own, as a learner's desktop browser does.
        kwargs["channel"] = "chromium"
    try:
        return p.chromium.launch(**kwargs)
    except Exception as exc:
        reason = str(exc).splitlines()[0] if str(exc) else type(exc).__name__
        raise WalkthroughUnavailable(f"could not start headless Chromium ({reason}); try `playwright install chromium`") from exc


def walk_path(path: str | Path) -> list[Finding]:
    """Walk every lesson file under `path`. Lessons that fail the schema are skipped
    (the static checks already report them). A custom widget is left to the server, with a warning."""
    from .runner import validate_lesson

    path = Path(path)
    findings: list[Finding] = []
    with serve(repo_root()) as base, _playwright() as p, _browser(p) as browser:
        for f in lesson_files(path):
            rel = str(f.relative_to(path)) if path.is_dir() else f.name
            try:
                lesson = read_lesson(f)
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            if not isinstance(lesson, dict) or not isinstance(lesson.get("chapters"), list):
                continue
            if any(x.card_id is None and x.severity == ERROR for x in validate_lesson(lesson)
                   if x.field in ("chapters", "course", "schema_version", "id", "title")):
                continue  # not a lesson the player can open
            held, stand_ins = held_custom(lesson, rel)
            findings.extend(held)
            ctx = browser.new_context()
            page = ctx.new_page()
            page.set_default_timeout(15000)
            try:
                findings.extend(walk_lesson(page, base, lesson, rel, custom=stand_ins))
            finally:
                ctx.close()
    return findings
