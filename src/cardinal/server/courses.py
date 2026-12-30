"""A course's own record: its title and code, and the settings that ingest and the gap report follow."""

from __future__ import annotations

import json
import re
import sqlite3
from typing import Any

from .. import content
from . import naming, sources
from .cards import DEFAULT_SCOPE, RESERVED_COURSE, course_acronym_pattern, is_slug
from .refusal import Refused, raise_all

DEFAULT_EXPECTED_KINDS = ("slides", "notes")


def settings(con: sqlite3.Connection, course_id: str) -> dict[str, Any]:
    """The naming scheme, the kinds of material expected for every lecture and the lecture count (None: not known)."""
    row = con.execute(
        "SELECT naming_scheme, expected_kinds_json, lecture_count FROM courses WHERE id = ?", (course_id,)
    ).fetchone()
    expected = row["expected_kinds_json"]
    return {
        "naming_scheme": row["naming_scheme"] or naming.DEFAULT_SCHEME,
        "expected_kinds": list(DEFAULT_EXPECTED_KINDS) if expected is None else json.loads(expected),
        "lecture_count": row["lecture_count"],
    }


def _problems(
    title: str | None, code: str | None, naming_scheme: str | None, expected_kinds: list[str] | None,
    lecture_count: int | None, acronyms: list[str] | None,
) -> list[Refused]:
    out = [
        Refused(f"`{field}` is empty", field=field, fix=f"give the course's {field}, or leave `{field}` out to keep it")
        for field, value in (("title", title), ("code", code)) if value is not None and not value.strip()
    ]
    if naming_scheme is not None and (bad := naming.check_scheme(naming_scheme)):
        out.append(bad)
    unknown = [k for k in expected_kinds or [] if k not in sources.KINDS]
    if unknown:
        out.append(Refused(
            f"unknown kind of material: {', '.join(f'`{k}`' for k in unknown)}", field="expected_kinds",
            fix=f"use kinds from: {', '.join(sources.KINDS)}",
        ))
    if lecture_count is not None and not 0 <= lecture_count <= sources.MAX_LECTURE:
        out.append(Refused(f"a course cannot have {lecture_count} lectures", field="lecture_count",
                           fix=f"give the number of lectures, up to {sources.MAX_LECTURE}, or 0 if it is not known"))
    odd = [a for a in acronyms or [] if not re.fullmatch(course_acronym_pattern(), a)]
    if odd:
        out.append(Refused(
            f"not an acronym: {', '.join(f'`{a}`' for a in odd)}", field="acronyms",
            fix="list each acronym on its own, starting with a capital letter, letters and digits only, such as `ANOVA`",
        ))
    return out


def put(
    con: sqlite3.Connection, course_id: str, *, title: str | None = None, code: str | None = None,
    naming_scheme: str | None = None, expected_kinds: list[str] | None = None, lecture_count: int | None = None,
    acronyms: list[str] | None = None,
) -> bool:
    """Create a course, or change the parts of its record that are given. Returns whether it was created.

    A lesson carries its course's title, code and acronyms, so those are changed in the course's lessons
    too. No card changes, so no card gets a revision.
    """
    exists = con.execute("SELECT 1 FROM courses WHERE id = ?", (course_id,)).fetchone() is not None
    problems = _problems(title, code, naming_scheme, expected_kinds, lecture_count, acronyms)
    if not exists:
        if not is_slug(course_id):
            problems.append(Refused(f"`{course_id}` cannot be a course id", field="course",
                                    fix="use kebab-case letters and digits, at most 64 characters, such as `linear-models`"))
        if course_id == DEFAULT_SCOPE:
            problems.append(Refused(RESERVED_COURSE, field="course", fix="give the course another id"))
        if title is None:
            problems.append(Refused("there is no such course, and a new course needs a title", field="title",
                                    fix="pass `title`, or check the course id with `list_courses`"))
    raise_all(problems)
    if not exists:
        con.execute("INSERT INTO courses (id, title) VALUES (?, ?)", (course_id, title))
    acronyms = None if acronyms is None else list(dict.fromkeys(acronyms))
    columns = {
        "title": title,
        "code": code,
        "naming_scheme": naming_scheme,
        "expected_kinds_json": None if expected_kinds is None else json.dumps(list(dict.fromkeys(expected_kinds))),
        "acronyms_json": None if acronyms is None else json.dumps(acronyms),
    }
    given: dict[str, Any] = {k: v for k, v in columns.items() if v is not None}
    if lecture_count is not None:
        given["lecture_count"] = lecture_count or None
    if given:
        con.execute(f"UPDATE courses SET {', '.join(f'{k} = ?' for k in given)} WHERE id = ?", (*given.values(), course_id))
    _carry_to_lessons(con, course_id, {k: v for k, v in (("title", title), ("code", code), ("acronyms", acronyms)) if v is not None})
    return not exists


def _carry_to_lessons(con: sqlite3.Connection, course_id: str, changes: dict[str, Any]) -> None:
    if not changes:
        return
    for row in con.execute("SELECT id, course_json FROM lessons WHERE course_id = ?", (course_id,)).fetchall():
        block = content.canonical({"course": {**json.loads(row["course_json"]), **changes}})["course"]
        con.execute("UPDATE lessons SET course_json = ? WHERE course_id = ? AND id = ?",
                    (json.dumps(block, ensure_ascii=False), course_id, row["id"]))
