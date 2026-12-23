"""The gap report: what a course should have by now and does not, worked out from its register, map and settings.

Nothing is stored. Lectures are known by number, by date or by both. Numbers run to the course's lecture
count, or to the highest lecture seen if that is higher. A file that only carries a date belongs to the
lecture of that day; if the day is new, it is the first lecture whose date is not known and that fits
between its neighbours, or else a lecture of its own that is known by its date alone.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import date
from pathlib import PurePosixPath
from typing import Any

from . import courses, naming

_ANSWERS = ("solutions", "output")
#: Words in a file's title that say what the file is, not which homework it belongs to.
_ANSWER_WORDS = {"solution", "solutions", "output", "outputs", "answer", "answers", "key"}


@dataclass
class _Lecture:
    number: int | None
    date: str | None = None
    recorded: bool = False
    #: The number and the date were matched by order: nothing says that they belong together.
    guessed: bool = False

    def has(self, file: sqlite3.Row) -> bool:
        if file["lecture"] is not None:
            return file["lecture"] == self.number
        return file["date"] is not None and file["date"] == self.date


def report(con: sqlite3.Connection, course_id: str) -> dict[str, Any]:
    """The gaps, as short strings in `missing` and as data in `gaps`, in the same order."""
    settings = courses.settings(con, course_id)
    files = con.execute("SELECT * FROM sources WHERE course_id = ? ORDER BY id", (course_id,)).fetchall()
    dates = {r["number"]: r["date"] for r in con.execute("SELECT number, date FROM course_lectures WHERE course_id = ?", (course_id,))}
    material = [f for f in files if f["kind"] in settings["expected_kinds"]]
    lectures = _lectures(dates, files, material, settings["lecture_count"])

    found = _without_record(lectures)
    for kind in settings["expected_kinds"]:
        found += _missing_kind(kind, [f for f in material if f["kind"] == kind], lectures)
    found += _unanswered_homework(files)
    out: dict[str, Any] = {"missing": [text for text, _ in found], "gaps": [gap for _, gap in found]}
    unplaced = [f for f in material if f["lecture"] is None and f["date"] is None]
    if unplaced:
        out["unplaced"] = [{"source": f["id"], "location": f["location"], "kind": f["kind"]} for f in unplaced]
    if not lectures:
        out["note"] = (
            "nothing says which lectures there are, so their material could not be checked: register files with their lecture "
            "or date (`ingest_files`), record lectures (`put_course_map`) or set `lecture_count` (`put_course`)"
        )
    return out


def _lectures(
    recorded: dict[int, str | None], files: list[sqlite3.Row], material: list[sqlite3.Row], count: int | None
) -> list[_Lecture]:
    """Every lecture there should be something for, in order."""
    known = {f["lecture"]: f["date"] for f in files if f["lecture"] is not None and f["date"] is not None}
    known.update({n: d for n, d in recorded.items() if d is not None})
    last = max([count or 0, *recorded, *(f["lecture"] for f in files if f["lecture"] is not None)])
    numbered = [_Lecture(n, known.get(n), recorded=n in recorded) for n in range(1, last + 1)]
    extra = []
    for day in sorted({f["date"] for f in material if f["lecture"] is None and f["date"] is not None}):
        if any(x.date == day for x in numbered):
            continue
        before = max((x.number for x in numbered if x.date is not None and x.date < day), default=0)
        after = min((x.number for x in numbered if x.date is not None and x.date > day), default=last + 1)
        home = next((x for x in numbered[before:after - 1] if x.date is None), None)
        if home is None:
            extra.append((before, _Lecture(None, day)))
        else:
            home.date, home.guessed = day, True
    order = sorted([*((x.number, "", x) for x in numbered), *((n, x.date, x) for n, x in extra)], key=lambda e: e[:2])
    return [x for _, _, x in order]


def _without_record(lectures: list[_Lecture]) -> list[tuple[str, dict[str, Any]]]:
    absent = [x for x in lectures if not x.recorded]
    if not absent:
        return []
    where = _where(absent, by_number=True)
    return [(f"map records for {_said(where)}", {"gap": "no-record", **where})]


def _missing_kind(kind: str, files: list[sqlite3.Row], lectures: list[_Lecture]) -> list[tuple[str, dict[str, Any]]]:
    if not lectures:
        return []
    by_number = any(f["lecture"] is not None for f in files)
    held = [[f for f in files if lecture.has(f)] for lecture in lectures]
    last = max((i for i, got in enumerate(held) if got), default=None)
    if last is None:
        return [(f"{kind} for every lecture", {"gap": "missing-kind", "kind": kind, **_where(lectures, by_number=True)})]
    out = []
    between = [lecture for lecture, got in zip(lectures[:last], held) if not got]
    if between:
        where = _where(between, by_number)
        out.append((f"{kind} for {_said(where)}", {"gap": "missing-kind", "kind": kind, **where}))
    if lectures[last + 1:]:
        numbered = any(f["lecture"] is not None for f in held[last])
        after = {"lecture": lectures[last].number} if numbered else {"date": lectures[last].date}
        said = f"Lec {after['lecture']}" if numbered else _day(after["date"])
        out.append((f"{kind} after {said}",
                    {"gap": "kind-stops", "kind": kind, "after": after, **_where(lectures[last + 1:], by_number)}))
    return out


def _where(lectures: list[_Lecture], by_number: bool) -> dict[str, list[Any]]:
    """Lectures by number where the number is known, and by date otherwise. `by_number` settles the guessed ones."""
    numbers = [x.number for x in lectures if x.number is not None and (by_number or not x.guessed)]
    dates = [x.date for x in lectures if x.number is None or (x.guessed and not by_number)]
    return {**({"lectures": numbers} if numbers else {}), **({"dates": dates} if dates else {})}


def _said(where: dict[str, list[Any]]) -> str:
    """`Lec 2, 4–6, 9/3`"""
    runs: list[list[int]] = []
    for n in where.get("lectures", []):
        if runs and runs[-1][-1] == n - 1:
            runs[-1].append(n)
        else:
            runs.append([n])
    parts = [str(r[0]) if len(r) == 1 else f"{r[0]}–{r[-1]}" for r in runs]
    return ("Lec " if parts else "") + ", ".join([*parts, *(_day(d) for d in where.get("dates", []))])


def _day(iso: str) -> str:
    day = date.fromisoformat(iso)
    return f"{day.month}/{day.day}"


def _unanswered_homework(files: list[sqlite3.Row]) -> list[tuple[str, dict[str, Any]]]:
    answers = [f for f in files if f["kind"] in _ANSWERS]
    open_ = [f for f in files if f["kind"] == "homework" and not any(_answers(f, a) for a in answers)]
    if not open_:
        return []
    names = ", ".join(f["title"] or naming.file_name(f["location"]) for f in open_)
    listed = [{"source": f["id"], "location": f["location"], **{k: f[k] for k in ("title", "lecture") if f[k] is not None}} for f in open_]
    return [(f"solutions or output for {names}", {"gap": "homework-unanswered", "homework": listed})]


def _answers(homework: sqlite3.Row, answer: sqlite3.Row) -> bool:
    """Whether the two are called the same, or belong to the same lecture and their titles do not say otherwise."""
    name = _assignment(homework)
    if name and name == _assignment(answer):
        return True
    titled = homework["title"] is not None and answer["title"] is not None
    return not titled and homework["lecture"] is not None and homework["lecture"] == answer["lecture"]


def _assignment(file: sqlite3.Row) -> list[str]:
    """Which homework a file is about, from its title or its file name: `HW03 Solutions` and `Homework 3` agree."""
    name = file["title"] or PurePosixPath(naming.file_name(file["location"])).stem
    words = re.findall(r"[a-z]+|\d+", name.lower())
    return ["homework" if w == "hw" else w.lstrip("0") or "0" for w in words if w not in _ANSWER_WORDS]
