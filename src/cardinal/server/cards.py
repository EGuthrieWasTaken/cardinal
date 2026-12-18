"""What can be told about a card from its JSON alone: whether it is a question and its answer key."""

from __future__ import annotations

import hashlib
import json
from typing import Any

QUESTION_TYPES = ("multiple-choice", "numeric", "drill")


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
        key: Any = {
            "t": kind,
            "options": [
                {"text": o.get("text"), "misconception": o.get("misconception")}
                for o in card.get("options") or []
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
