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
from pathlib import Path
from urllib.parse import quote

from ..content import iter_cards, read_lesson
from ..devserver import serve
from ..paths import repo_root, widgets_dir
from .findings import ERROR, Finding
from .runner import lesson_files
from .textfields import card_text_fields


class WalkthroughUnavailable(RuntimeError):
    """Playwright or Chromium is not installed."""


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


def walk_lesson(page, base: str, lesson: dict, rel: str) -> list[Finding]:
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
            findings.append(Finding(ERROR, cid, "widget", f"widget failed to load or mount: {w['message']}", file=rel))
        for p in r["page"]:
            findings.append(Finding(ERROR, cid, None, f"the card threw an error: {p.splitlines()[0]}", file=rel))
        a = r["answer"]
        if a is not None and not a["ok"]:
            field = "answer" if card.get("type") == "numeric" else "correct"
            findings.append(Finding(ERROR, cid, field, f"the card does not grade its own answer as correct: {a['reason']}", file=rel))
    for e in errors:
        findings.append(Finding(ERROR, None, None, f"page error during the walk-through: {e}", file=rel))
    return findings


def walk_path(path: str | Path) -> list[Finding]:
    """Walk every lesson file under `path`. Lessons that fail the schema are skipped
    (the static checks already report them)."""
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:  # pragma: no cover
        raise WalkthroughUnavailable("the walk-through needs Playwright: pip install 'cardinal[walkthrough]' && playwright install chromium") from exc

    from .runner import validate_lesson

    path = Path(path)
    findings: list[Finding] = []
    with serve(repo_root()) as base, sync_playwright() as p:
        kwargs: dict = {"args": ["--no-sandbox"]}
        exe = _chromium()
        if exe:
            kwargs["executable_path"] = exe
        try:
            browser = p.chromium.launch(**kwargs)
        except Exception as exc:  # pragma: no cover
            raise WalkthroughUnavailable(f"could not start headless Chromium ({exc}); try `playwright install chromium`") from exc
        try:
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
                ctx = browser.new_context()
                page = ctx.new_page()
                page.set_default_timeout(15000)
                try:
                    findings.extend(walk_lesson(page, base, lesson, rel))
                finally:
                    ctx.close()
        finally:
            browser.close()
    return findings
