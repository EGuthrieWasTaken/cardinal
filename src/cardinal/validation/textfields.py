"""Enumerating a card's text fields, and finding TeX inside text."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterator

# Reading order within a card, used for first-use judgements.
def card_text_fields(card: dict[str, Any]) -> Iterator[tuple[str, str]]:
    """Yield (field, text) for every text field, from title to explanation."""
    for key in ("title", "body", "prompt", "reveal"):
        if isinstance(card.get(key), str):
            yield key, card[key]
    if isinstance(card.get("stimulus"), str):
        yield "stimulus", card["stimulus"]
    for i, opt in enumerate(card.get("options") or []):
        if isinstance(opt, dict) and isinstance(opt.get("text"), str):
            yield f"options[{i}].text", opt["text"]
    if isinstance(card.get("explanation"), str):
        yield "explanation", card["explanation"]
    if isinstance(card.get("spoken_summary"), str):
        yield "spoken_summary", card["spoken_summary"]
    fc = card.get("flashcard")
    if isinstance(fc, dict):
        for key in ("term", "definition"):
            if isinstance(fc.get(key), str):
                yield f"flashcard.{key}", fc[key]


def is_printout(card: dict[str, Any], field: str) -> bool:
    return field == "stimulus" and card.get("stimulus_kind") == "printout"


@dataclass(frozen=True)
class TexSpan:
    start: int          # offset of the opening delimiter
    end: int            # offset just past the closing delimiter
    display: bool
    content: str


@dataclass(frozen=True)
class TexProblem:
    start: int
    message: str


_CLOSER = {"(": ")", "[": "]"}


def scan_tex(text: str) -> tuple[list[TexSpan], list[TexProblem]]:
    """Find `\\( \\)` and `\\[ \\]` expressions. `\\\\` is an escaped backslash."""
    spans: list[TexSpan] = []
    problems: list[TexProblem] = []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c != "\\" or i + 1 >= n:
            i += 1
            continue
        nxt = text[i + 1]
        if nxt == "\\":
            i += 2
            continue
        if nxt in "([":
            closer = _CLOSER[nxt]
            j = i + 2
            end = -1
            while j < n:
                if text[j] == "\\" and j + 1 < n:
                    if text[j + 1] == closer:
                        end = j
                        break
                    j += 2
                    continue
                j += 1
            if end < 0:
                problems.append(TexProblem(i, f"TeX expression opened with `\\{nxt}` is never closed with `\\{closer}`"))
                i += 2
                continue
            spans.append(TexSpan(i, end + 2, nxt == "[", text[i + 2:end]))
            i = end + 2
            continue
        if nxt in ")]":
            problems.append(TexProblem(i, f"`\\{nxt}` closes a TeX expression that was never opened"))
            i += 2
            continue
        i += 1 if nxt.isalpha() else 2
    return spans, problems


def strip_tex(text: str) -> str:
    """The text with every TeX expression replaced by a space."""
    spans, _ = scan_tex(text)
    out, pos = [], 0
    for s in spans:
        out.append(text[pos:s.start])
        out.append(" ")
        pos = s.end
    out.append(text[pos:])
    return "".join(out)
