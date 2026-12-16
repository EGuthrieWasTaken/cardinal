"""Task 6.1: every card of the shipped lessons renders and grades its own answer in the real player."""

from pathlib import Path

import pytest
from test_walkthrough import walk_file

LESSONS = Path(__file__).resolve().parents[2] / "web" / "lessons"


@pytest.fixture(autouse=True)
def real_widgets(monkeypatch):
    monkeypatch.setenv("CARDINAL_WIDGETS_DIR", str(Path(__file__).resolve().parents[2] / "web" / "widgets"))


def test_the_walkthrough_over_the_shipped_lessons_finds_nothing():
    assert walk_file(LESSONS) == []


@pytest.mark.parametrize("rel", sorted(p.relative_to(LESSONS).as_posix() for p in LESSONS.glob("*/*.json")))
def test_a_shipped_lesson_renders_with_the_network_limited_to_the_apps_origin(new_page, site, rel):
    # Task 3.1 on the real lessons: KaTeX, the fonts and every widget come from the app's own origin.
    from urllib.parse import quote

    page = new_page()
    outside = []
    page.on("request", lambda r: outside.append(r.url) if not (r.url.startswith(site) or r.url.startswith("data:")) else None)
    page.goto(f"{site}/web/index.html?test=1#/file/{quote('/web/lessons/' + rel, safe='')}")
    page.wait_for_function("window.__cardinal && window.__cardinal.player")
    results = page.evaluate("window.__cardinal.walk()")
    assert len(results) > 20
    assert [r["id"] for r in results if r["tex"] or r["widget"] or r["page"]] == []
    assert outside == []
