"""What can be told about a card from its JSON alone: whether it is a question and its answer key."""

from __future__ import annotations

import hashlib
import json
import re
from functools import lru_cache
from typing import Any

from ..paths import schema_path

QUESTION_TYPES = ("multiple-choice", "numeric", "drill")
#: Where the learner's own notation is kept (see `notation`), so it cannot be the id of a course.
DEFAULT_SCOPE = "default"
RESERVED_COURSE = f"no course can be called `{DEFAULT_SCOPE}`, which stands for the learner's default notation"


def is_question(card: dict) -> bool:
    return card.get("type") in QUESTION_TYPES


def is_quiz_only(card: dict) -> bool:
    """Question cards tagged `quiz` are asked in the lesson-end quiz, not in the chapter flow."""
    return is_question(card) and "quiz" in (card.get("tags") or [])


def fingerprint(card: dict) -> str:
    """A short hash of what makes an answer right or wrong, so an edit to it can be detected.

    Only the type-specific answer key counts: option text, option misconception tags and the
    correct index for option cards; the answer, tolerance and wrong values for numeric cards.
    Titles, explanations, widgets and other edits never change it.
    """
    kind = card.get("type")
    if kind in ("multiple-choice", "drill"):
        options = card.get("options")
        key: Any = {
            "t": kind,
            "options": [
                {"text": o.get("text"), "misconception": o.get("misconception")} if isinstance(o, dict) else {"raw": o}
                for o in (options if isinstance(options, list) else [])
            ],
            "correct": card.get("correct"),
        }
    elif kind == "numeric":
        key = {
            "t": kind,
            "answer": card.get("answer"),
            "tolerance": card.get("tolerance"),
            "wrong_values": card.get("wrong_values") or [],
        }
    else:
        key = {"t": kind}
    blob = json.dumps(key, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def player_order(lesson: dict) -> tuple[list[dict], list[dict]]:
    """The cards of a lesson in the order and numbering the player shows them.

    Returns (flow, quiz). Only published cards count. The flow is every published card that is not
    asked in the quiz, chapter by chapter, and its position in the list is the "n" of "n of N". The quiz
    is the published quiz-tagged question cards, in chapter order, numbered on their own.
    Mirrors `publishedCards` in `web/js/player.js`; a browser test holds the two together.
    """
    flow: list[dict] = []
    quiz: list[dict] = []
    for chapter in lesson["chapters"]:
        for card in chapter["cards"]:
            if card.get("status") != "published":
                continue
            (quiz if is_quiz_only(card) else flow).append(card)
    return flow, quiz


@lru_cache(maxsize=1)
def _defs() -> dict[str, Any]:
    return json.loads(schema_path().read_text(encoding="utf-8"))["$defs"]


def is_slug(value: Any) -> bool:
    """Whether `value` is a legal id: what the lesson schema accepts for a card, chapter, lesson or course id."""
    slug = _defs()["slug"]
    return isinstance(value, str) and len(value) <= slug["maxLength"] and re.fullmatch(slug["pattern"], value) is not None


def course_acronym_pattern() -> str:
    """What an entry of a course's acronym list looks like, as a regular expression."""
    return _defs()["course"]["properties"]["acronyms"]["items"]["pattern"]


def card_types() -> tuple[str, ...]:
    return tuple(_defs()["card"]["properties"]["type"]["enum"])
