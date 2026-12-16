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
