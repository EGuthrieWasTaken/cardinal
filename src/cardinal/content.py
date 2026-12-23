"""Reading and writing lesson documents with a fixed serialization.

The same content always serializes to the same bytes: object keys follow a
fixed per-type order, arrays keep content order, indentation is two spaces and
the file ends with a newline. TeX backslashes are escaped by the JSON encoder
and restored by the decoder, so `\\tfrac` survives a round trip.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

LESSON_KEYS = ["schema_version", "id", "title", "course", "chapters"]
COURSE_KEYS = ["id", "code", "title", "acronyms"]
#: The M0 player's list of lessons, which sits in a folder of lessons but is not one.
CATALOG_NAME = "index.json"
#: A course's own record, which an export writes beside the course's lessons. It is not a lesson either.
COURSE_RECORD = "course.json"
CHAPTER_KEYS = ["id", "title", "cards"]
CARD_KEYS = [
    "id", "type", "status", "title", "body",
    "widget", "prompt", "target", "reveal",
    "stimulus_kind", "stimulus", "options", "correct",
    "answer", "tolerance", "wrong_values", "computation",
    "explanation", "sources", "added", "tags", "spoken_summary", "flashcard",
]
WIDGET_KEYS = ["name", "params"]
OPTION_KEYS = ["text", "misconception"]
WRONG_VALUE_KEYS = ["value", "tolerance", "misconception"]
TOLERANCE_KEYS = ["value", "kind"]
SOURCE_KEYS = ["location", "page"]
FLASHCARD_KEYS = ["term", "definition"]


def _ordered(obj: dict[str, Any], keys: list[str]) -> dict[str, Any]:
    """Known keys in fixed order, then any others sorted (so nothing is lost)."""
    out = {k: obj[k] for k in keys if k in obj}
    for k in sorted(k for k in obj if k not in out):
        out[k] = obj[k]
    return out


def _sorted_deep(value: Any) -> Any:
    """Free-form objects (widget params, targets) get alphabetical keys."""
    if isinstance(value, dict):
        return {k: _sorted_deep(value[k]) for k in sorted(value)}
    if isinstance(value, list):
        return [_sorted_deep(v) for v in value]
    return value


def _list(items: list[Any], fn) -> list[Any]:
    return [fn(i) for i in items]


def _card(card: dict[str, Any]) -> dict[str, Any]:
    out = _ordered(card, CARD_KEYS)
    if isinstance(out.get("widget"), dict):
        w = _ordered(out["widget"], WIDGET_KEYS)
        if "params" in w:
            w["params"] = _sorted_deep(w["params"])
        out["widget"] = w
    if isinstance(out.get("target"), dict):
        out["target"] = _sorted_deep(out["target"])
    if isinstance(out.get("options"), list):
        out["options"] = _list(out["options"], lambda o: _ordered(o, OPTION_KEYS) if isinstance(o, dict) else o)
    if isinstance(out.get("tolerance"), dict):
        out["tolerance"] = _ordered(out["tolerance"], TOLERANCE_KEYS)
    if isinstance(out.get("wrong_values"), list):
        def wv(v):
            if not isinstance(v, dict):
                return v
            v = _ordered(v, WRONG_VALUE_KEYS)
            if isinstance(v.get("tolerance"), dict):
                v["tolerance"] = _ordered(v["tolerance"], TOLERANCE_KEYS)
            return v
        out["wrong_values"] = _list(out["wrong_values"], wv)
    if isinstance(out.get("sources"), list):
        out["sources"] = _list(out["sources"], lambda s: _ordered(s, SOURCE_KEYS) if isinstance(s, dict) else s)
    if isinstance(out.get("flashcard"), dict):
        out["flashcard"] = _ordered(out["flashcard"], FLASHCARD_KEYS)
    return out


def canonical_card(card: dict[str, Any]) -> dict[str, Any]:
    """The card with every object's keys in the fixed order."""
    return _card(card)


def canonical(lesson: dict[str, Any]) -> dict[str, Any]:
    """The lesson with every object's keys in the fixed order."""
    out = _ordered(lesson, LESSON_KEYS)
    if isinstance(out.get("course"), dict):
        out["course"] = _ordered(out["course"], COURSE_KEYS)
    if isinstance(out.get("chapters"), list):
        chapters = []
        for ch in out["chapters"]:
            if not isinstance(ch, dict):
                chapters.append(ch)
                continue
            ch = _ordered(ch, CHAPTER_KEYS)
            if isinstance(ch.get("cards"), list):
                ch["cards"] = _list(ch["cards"], lambda c: _card(c) if isinstance(c, dict) else c)
            chapters.append(ch)
        out["chapters"] = chapters
    return out


def dumps(lesson: dict[str, Any]) -> str:
    """Serialize a lesson to its canonical JSON text."""
    return json.dumps(canonical(lesson), indent=2, ensure_ascii=False) + "\n"


def loads(text: str) -> dict[str, Any]:
    return json.loads(text)


def is_lesson_file(path: Path) -> bool:
    """Whether a `.json` file found in a folder of lessons is to be read as a lesson.

    Not the catalog, and not a course record. A `course.json` is taken for a course record unless it has
    chapters (then it is a lesson that happens to be named so) or cannot be read as JSON (then validation
    is left to say what is wrong with it).
    """
    if path.name == CATALOG_NAME:
        return False
    if path.name != COURSE_RECORD:
        return True
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return True
    return not isinstance(doc, dict) or "chapters" in doc


def read_lesson(path: str | Path) -> dict[str, Any]:
    return loads(Path(path).read_text(encoding="utf-8"))


def write_lesson(path: str | Path, lesson: dict[str, Any]) -> None:
    Path(path).write_text(dumps(lesson), encoding="utf-8", newline="\n")


def iter_cards(lesson: dict[str, Any]):
    """Yield (chapter, card) in chapter order, then card order."""
    for ch in lesson.get("chapters", []):
        for card in ch.get("cards", []):
            yield ch, card
