"""The gap report: what a course should have by now and does not, worked out from its register, map and settings.

Nothing is stored. Lectures are known by number, by date or by both. Numbers run to the course's lecture
count, or to the highest lecture seen if that is higher. A file that only carries a date belongs to the
lecture of that day; if the day is new, it is the first lecture whose date is not known and that fits
between its neighbours, or else a lecture of its own that is known by its date alone. A file has one lecture
number, but it may cover more than one lecture; the map says which (see `_covered`).
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from typing import Any

from . import courses, homework, naming

_ANSWERS = ("solutions", "output")
#: Kinds made in class, whose date is that of their lecture whether or not the course expects them.
_IN_CLASS = ("slides", "notes", "transcript")
#: Kinds whose date may be another day than their lecture's, such as the day homework is due.
_OTHER_DAYS = ("homework", *_ANSWERS)


@dataclass
class _Lecture:
    number: int | None
    date: str | None = None
    recorded: bool = False
    #: The number and the date were matched by order: nothing says that they belong together.
    guessed: bool = False

    def has(self, file: sqlite3.Row, covered: dict[int, set[int]]) -> bool:
        if file["lecture"] is not None:
            return self.number is not None and self.number in covered[file["id"]]
        return file["date"] is not None and file["date"] == self.date


def report(con: sqlite3.Connection, course_id: str) -> dict[str, Any]:
    """The gaps, as short strings in `missing` and as data in `gaps`, in the same order."""
    settings = courses.settings(con, course_id)
    files = con.execute("SELECT * FROM sources WHERE course_id = ? ORDER BY id", (course_id,)).fetchall()
    dates = {r["number"]: r["date"] for r in con.execute("SELECT number, date FROM course_lectures WHERE course_id = ?", (course_id,))}
    material = [f for f in files if f["kind"] in settings["expected_kinds"]]
    lectures = _lectures(dates, files, material, settings["lecture_count"])
    covered = _covered(con, course_id, material)

    found = _without_record(lectures)
    for kind in settings["expected_kinds"]:
        found += _missing_kind(kind, [f for f in material if f["kind"] == kind], lectures, covered)
    course = con.execute("SELECT id, code, title FROM courses WHERE id = ?", (course_id,)).fetchone()
    found += _unanswered_homework(files, course)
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
    dated = {*_IN_CLASS, *(f["kind"] for f in material)} - set(_OTHER_DAYS)
    known: dict[int, str] = {}
    for f in files:
        if f["lecture"] is not None and f["date"] is not None and f["kind"] in dated:
            known.setdefault(f["lecture"], f["date"])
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


def _covered(con: sqlite3.Connection, course_id: str, files: list[sqlite3.Row]) -> dict[int, set[int]]:
    """The lectures that each numbered file covers: its own, and others whose record cites it for something new.

    One deck may do for two lectures. A lecture that only looks back cites what the deck's own lecture cites
    already, and its own material may still be missing.
    """
    cited: dict[int, dict[int, set[tuple[str, str]]]] = {}
    for r in con.execute("SELECT source_id, lecture, topic, page_json FROM topic_sources WHERE course_id = ?", (course_id,)):
        cited.setdefault(r["source_id"], {}).setdefault(r["lecture"], set()).add((r["topic"], r["page_json"]))
    out = {}
    for f in files:
        if f["lecture"] is not None:
            by_lecture = cited.get(f["id"], {})
            own = by_lecture.get(f["lecture"], set())
            out[f["id"]] = {f["lecture"], *(n for n, places in by_lecture.items() if places - own)}
    return out


def _without_record(lectures: list[_Lecture]) -> list[tuple[str, dict[str, Any]]]:
    absent = [x for x in lectures if not x.recorded]
    if not absent:
        return []
    where = _where(absent, by_number=True)
    return [(f"map records for {_said(where)}", {"gap": "no-record", **where})]


def _missing_kind(
    kind: str, files: list[sqlite3.Row], lectures: list[_Lecture], covered: dict[int, set[int]]
) -> list[tuple[str, dict[str, Any]]]:
    if not lectures:
        return []
    by_number = any(f["lecture"] is not None for f in files)
    held = [[f for f in files if lecture.has(f, covered)] for lecture in lectures]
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


def _unanswered_homework(files: list[sqlite3.Row], course: sqlite3.Row) -> list[tuple[str, dict[str, Any]]]:
    answers = [f for f in files if f["kind"] in _ANSWERS]
    open_ = [f for f in files if f["kind"] == "homework" and not any(homework.answers(f, a, course) for a in answers)]
    if not open_:
        return []
    names = ", ".join(f["title"] or naming.file_name(f["location"]) for f in open_)
    listed = [{"source": f["id"], "location": f["location"], **{k: f[k] for k in ("title", "lecture") if f[k] is not None}} for f in open_]
    return [(f"solutions or output for {names}", {"gap": "homework-unanswered", "homework": listed})]

