"""Task 6.1: the lessons that ship in `web/lessons` stay valid (no errors, no warnings)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from cardinal import content
from cardinal.validation import validate_path

LESSONS = Path(__file__).resolve().parents[1] / "web" / "lessons"
WIDGETS = Path(__file__).resolve().parents[1] / "web" / "widgets"


@pytest.fixture(autouse=True)
def real_widgets(monkeypatch):
    monkeypatch.setenv("CARDINAL_WIDGETS_DIR", str(WIDGETS))


def listed():
    return json.loads((LESSONS / "index.json").read_text(encoding="utf-8"))["lessons"]


def test_the_index_lists_every_lesson_file_once():
    files = sorted(p.relative_to(LESSONS).as_posix() for p in LESSONS.glob("*/*.json"))
    assert sorted(listed()) == files and len(set(listed())) == len(listed())


def test_every_shipped_lesson_validates_with_no_findings():
    assert validate_path(LESSONS).findings == []


def test_lessons_are_stored_in_the_canonical_form():
    for rel in listed():
        path = LESSONS / rel
        assert path.read_bytes() == content.dumps(content.read_lesson(path)).encode("utf-8"), rel


def test_every_imported_card_is_marked_added_until_sources_are_registered():
    # The prototype recorded no sources, so the importer marks every card (the dagger in the player).
    for rel in listed():
        for _ch, card in content.iter_cards(content.read_lesson(LESSONS / rel)):
            assert card.get("added") is True or card.get("sources"), (rel, card["id"])
