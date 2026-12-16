"""Builders for small lessons used across the tests."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SRC = {"sources": [{"location": "notes/week-1.pdf", "page": 1}]}


def concept(id="c-one", **kw) -> dict[str, Any]:
    return {"id": id, "type": "concept", "status": "draft", "title": "A concept",
            "body": "Plain text.", **SRC, **kw}


def mc(id="q-mc", **kw) -> dict[str, Any]:
    return {"id": id, "type": "multiple-choice", "status": "draft", "title": "A question",
            "body": "Pick one.", "options": [{"text": "yes"}, {"text": "no"}], "correct": 0,
            "explanation": "Because.", **SRC, **kw}


def numeric(id="q-num", **kw) -> dict[str, Any]:
    return {"id": id, "type": "numeric", "status": "draft", "title": "A number",
            "body": "Enter it.", "answer": 0.0228,
            "tolerance": {"value": 0.0005, "kind": "absolute"},
            "explanation": "Because.", **SRC, **kw}


def try_it(id="t-one", **kw) -> dict[str, Any]:
    return {"id": id, "type": "try-it", "status": "draft", "title": "Poke it", "body": "Go.",
            "widget": {"name": "test-widget", "params": {"family": "normal"}},
            "prompt": "Make it big.", **SRC, **kw}


def drill(id="q-drill", **kw) -> dict[str, Any]:
    return {"id": id, "type": "drill", "status": "draft", "title": "Name it", "body": "Which?",
            "stimulus": "A short story.", "options": [{"text": "A"}, {"text": "B"}], "correct": 1,
            "explanation": "Because.", **SRC, **kw}


def lesson(*cards: dict[str, Any], acronyms: tuple[str, ...] = (), chapters: list | None = None) -> dict[str, Any]:
    if chapters is None:
        chapters = [{"id": "ch-one", "title": "Chapter one", "cards": list(cards)}]
    return {
        "schema_version": 1, "id": "a-lesson", "title": "A lesson",
        "course": {"id": "a-course", "code": "X 1", "title": "A course", "acronyms": list(acronyms)},
        "chapters": chapters,
    }


def docs_examples() -> list[dict[str, Any]]:
    """Every JSON block in docs/content-format.md, parsed."""
    text = (ROOT / "docs" / "content-format.md").read_text(encoding="utf-8")
    return [json.loads(b) for b in re.findall(r"```json\n(.*?)\n```", text, re.S)]


def where(findings, **match):
    """Findings whose attributes equal the given values."""
    return [f for f in findings if all(getattr(f, k) == v for k, v in match.items())]


def clone(x):
    return copy.deepcopy(x)
