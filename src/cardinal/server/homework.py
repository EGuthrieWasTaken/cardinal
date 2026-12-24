"""Which homework a file belongs to, going by what it is called: `HW03 Solutions` and `Homework 3` are the same one."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any, Mapping, Sequence

from . import naming

_HOMEWORK = {"hw", "hwk", "homework", "homeworks", "assignment", "assignments", "pset", "psets", "ps", "set"}
#: What a homework consists of. Their number names the homework only where nothing else does.
_PROBLEMS = {"problem", "problems", "exercise", "exercises", "ex", "question", "questions"}
_SOLUTIONS = {"solution", "solutions", "sol", "sols", "soln", "solns", "answer", "answers", "ans", "key"}
_OUTPUT = {"output", "outputs"}
_FILLER = {"a", "an", "and", "for", "from", "in", "no", "number", "of", "on", "the", "to", "with",
           "final", "full", "model", "my", "official", "sample", "worked"}
#: Words whose number says when or where, not which homework, with the word each is compared by.
_PLACES = {"lec": "lecture", "lecture": "lecture", "lectures": "lecture", "week": "week", "wk": "week", "chapter": "chapter",
           "ch": "chapter", "unit": "unit", "module": "module", "section": "section", "sec": "section", "part": "part",
           "page": "page", "version": "version", "v": "version"}
#: Words that do not say what a homework is about.
_PLAIN = _HOMEWORK | _PROBLEMS | _SOLUTIONS | _OUTPUT | _FILLER
_DATE = re.compile(r"(?<!\d)(?:(?:19|20)\d\d([-_. ]?)[01]\d\1[0-3]\d|\d{1,2}/\d{1,2}(?:/\d{2,4})?)(?!\d)")
#: A word, or a number with what belongs to it: `3`, `2.4`, `3a`.
_TOKEN = re.compile(r"[^\W\d_]+|\d+(?:\.\d+)*(?:[a-h](?![^\W\d_]))?")


@dataclass(frozen=True)
class _Number:
    """A number in a file's name. `label` is the word that says what it counts, or None if it may be any homework's."""

    label: str | None
    #: `(3, "a")` for `3a`.
    parts: tuple[int | str, ...]
    #: False if it may count something else, like the one in `scan0012.pdf`: it can show that two files belong
    #: together, but not that they do not.
    sure: bool = True


@dataclass(frozen=True)
class _Name:
    numbers: tuple[_Number, ...]
    #: The numbers of lectures, weeks and the like.
    places: tuple[_Number, ...]
    #: The words that say what the homework is about.
    words: frozenset[str]
    #: The whole name but for the words that say that the file is an answer.
    rest: tuple[str, ...]


def answers(homework: Mapping[str, Any], answer: Mapping[str, Any], course: Mapping[str, Any]) -> bool:
    """Whether a file with solutions or output belongs to a homework file.

    Their names settle it when they name the same homework or different ones, and their lecture does otherwise.
    `course` is the course's record: names often hold its code or title, which say nothing here.
    """
    prefixes = [_tokens(course[k] or "") for k in ("code", "id", "title")]
    one, other = _name(homework, prefixes), _name(answer, prefixes)
    same = _same_number(one.numbers, other.numbers)
    if same is None and one.rest and one.rest == other.rest:
        same = True
    if same is None:
        weeks = [(a, b) for a in one.places for b in other.places if a.label == b.label]
        same = _same_number([a for a, _ in weeks], [b for _, b in weeks])
    if same is not None:
        return same
    if homework["title"] and answer["title"] and one.words - other.words and other.words - one.words:
        return False
    return homework["lecture"] is not None and homework["lecture"] == answer["lecture"]


def _same_number(ours: Sequence[_Number], theirs: Sequence[_Number]) -> bool | None:
    """Whether two files give the same number to the same thing, or None if that cannot be told. `3` includes `3a`."""
    pairs = [(a, b) for a in ours for b in theirs]
    if any((a.label == b.label or None in (a.label, b.label)) and all(x == y for x, y in zip(a.parts, b.parts)) for a, b in pairs):
        return True
    return False if any(a.sure and b.sure for a, b in pairs) else None


def _tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFC", text).lower()
    return _TOKEN.findall(re.sub(r"[&+]", " and ", _DATE.sub(" ", text)))


def _is_number(token: str) -> bool:
    return token[0].isdecimal()


def _name(file: Mapping[str, Any], prefixes: list[list[str]]) -> _Name:
    """What a file's title says, and which homework its file name says it is if the title does not."""
    stem = _read(_without(_tokens(PurePosixPath(naming.file_name(file["location"])).stem), prefixes), titled=False)
    if file["title"] is None:
        return stem
    title = _read(_without(_tokens(file["title"]), prefixes), titled=True)
    return _Name(title.numbers or tuple(n for n in stem.numbers if n.sure), title.places, title.words, title.rest)


def _without(tokens: list[str], prefixes: list[list[str]]) -> list[str]:
    """A name without the course's code, id and title, unless that is all it is."""
    for prefix in prefixes:
        n = len(prefix)
        if n < len(tokens) and not all(map(_is_number, prefix)):
            at = next((i for i in range(len(tokens) - n + 1) if tokens[i:i + n] == prefix), None)
            if at is not None:
                tokens = tokens[:at] + tokens[at + n:]
    return tokens


def _read(tokens: list[str], titled: bool) -> _Name:
    words = {t for t in tokens if not _is_number(t)}
    homework, problems, other, places = [], [], [], []
    label, counted = None, False  # the word the next number belongs to, and whether it has one already
    for i, token in enumerate(tokens):
        if not _is_number(token):
            if token not in _FILLER:
                label, counted = token, False
            elif token == "and" and i and _is_number(tokens[i - 1]):
                counted = False  # `Homework 3 and 4`
            continue
        parts = tuple(int(p) if p.isdecimal() else p for p in re.findall(r"\d+|[a-h]", token))
        if counted or parts[0] > 99:  # `Homework 3 (10 problems)`, a year
            continue
        counted = True
        if label in _PLACES:
            places.append(_Number(_PLACES[label], parts, titled))
        elif label in _HOMEWORK:
            homework.append(_Number("homework", parts))
        elif label in _PROBLEMS:
            problems.append(_Number("homework", parts))
        elif label in _SOLUTIONS or (label in _OUTPUT and titled):
            other.append(_Number(None, parts))
        else:
            # In a title, a number tells the file from others of its kind. In a file name it may count scans or the
            # output files of one homework, unless the name has nothing else, like `3-solutions.pdf`.
            other.append(_Number(label, parts, titled or (label is None and words <= _PLAIN)))
    return _Name(
        tuple(homework or problems or other), tuple(places), frozenset(words - _PLAIN - _PLACES.keys()),
        tuple("homework" if t in _HOMEWORK else t.lstrip("0") or "0" for t in tokens if t not in _SOLUTIONS | _OUTPUT | _FILLER),
    )
