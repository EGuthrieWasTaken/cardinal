"""Notation sheets: how a course writes each concept, over the learner's own default notation."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from ..validation.tex_tokens import contains, tokens
from ..validation.text_checks import tex_problem
from . import sources
from .cards import DEFAULT_SCOPE, is_slug
from .db import now
from .refusal import Refused, raise_all


def _form_problem(form: str) -> str | None:
    """What is wrong with a TeX form an agent gave, or None."""
    if any(mark in form for mark in ("\\(", "\\)", "\\[", "\\]", "$")):
        return f"`{form}` has delimiters"
    if problem := tex_problem(form):
        return f"`{form}` {problem}"
    return None if tokens(form) else "the form is empty"


def put(
    con: sqlite3.Connection, scope: str, concept: str, *, preferred: str | None = None, avoid: list[str] | None = None,
    note: str | None = None, source: dict[str, Any] | None = None, client: str,
) -> bool:
    """Add one entry, or change the parts of it that are given. Returns whether it was added."""
    row = con.execute("SELECT * FROM notation WHERE scope = ? AND concept = ?", (scope, concept)).fetchone()
    known = sources.locations(con, scope)
    problems = _problems(row, scope, concept, preferred, avoid, source, known)
    raise_all(problems)
    entry = dict(row) if row is not None else {"scope": scope, "concept": concept, "avoid_json": "[]", "note": None,
                                               "source_id": None, "page_json": None}
    if preferred is not None:
        entry["preferred"] = preferred.strip()
    if avoid is not None:
        entry["avoid_json"] = json.dumps(list(dict.fromkeys(form.strip() for form in avoid)), ensure_ascii=False)
    if note is not None:
        entry["note"] = note.strip() or None
    if source is not None:
        entry["source_id"], entry["page_json"] = known[source["location"]], json.dumps(source["page"], ensure_ascii=False)
    for i, form in enumerate(json.loads(entry["avoid_json"])):
        if contains(entry["preferred"], form):
            raise Refused(
                f"`{form}` is part of the preferred form `{entry['preferred']}`, so a card that follows the entry would be warned about",
                field=f"avoid[{i}]", fix="list the whole form to avoid, with enough around it to tell it from the preferred one",
            )
    entry.update(updated_at=now(), client=client)
    con.execute(f"INSERT OR REPLACE INTO notation ({', '.join(entry)}) VALUES ({', '.join('?' * len(entry))})", tuple(entry.values()))
    return row is None


def _problems(
    row: sqlite3.Row | None, scope: str, concept: str, preferred: str | None, avoid: list[str] | None,
    source: dict[str, Any] | None, known: dict[str, int],
) -> list[Refused]:
    out = []
    write = "write the form in TeX, on its own, such as `\\nu + \\alpha_i`"
    if not is_slug(concept):
        out.append(Refused(f"`{concept}` cannot name a concept", field="concept", fix="use a kebab-case name, such as `ancova-model`"))
    if preferred is None and row is None:
        out.append(Refused("a new entry needs the preferred form", field="preferred", fix=write))
    if preferred is not None and (problem := _form_problem(preferred)):
        out.append(Refused(problem, field="preferred", fix=write))
    out += [Refused(problem, field=f"avoid[{i}]", fix=write) for i, form in enumerate(avoid or []) if (problem := _form_problem(form))]
    if source is not None and scope == DEFAULT_SCOPE:
        out.append(Refused("the default notation is the learner's own and has no source", field="source",
                           fix="leave out `source`, or give the course whose instructor writes it this way"))
    elif source is not None:
        out += sources.citation_problems(source, known, "source")
    elif row is None and scope != DEFAULT_SCOPE:
        out.append(Refused("a new entry of a course needs its source", field="source",
                           fix="say where the instructor writes it this way: a registered file and the page, slide or timestamp"))
    return out


def sheet(con: sqlite3.Connection, course_id: str) -> list[dict[str, Any]]:
    """The notation that applies to a course: its own entries, then the learner's defaults for every other concept.

    A default does not list a form to avoid that one of the course's own entries prefers.
    """
    entries = {scope: [_entry(r) for r in con.execute(
        "SELECT n.*, s.location FROM notation n LEFT JOIN sources s ON s.id = n.source_id WHERE n.scope = ? ORDER BY n.concept", (scope,)
    )] for scope in (course_id, DEFAULT_SCOPE)}
    own = entries[course_id]
    concepts = {e["concept"] for e in own}
    defaults = [
        {**e, "avoid": [form for form in e["avoid"] if not any(contains(o["preferred"], form) for o in own)]}
        for e in entries[DEFAULT_SCOPE] if e["concept"] not in concepts
    ]
    return own + defaults


def entry(con: sqlite3.Connection, scope: str, concept: str) -> dict[str, Any]:
    return _entry(con.execute(
        "SELECT n.*, s.location FROM notation n LEFT JOIN sources s ON s.id = n.source_id WHERE n.scope = ? AND n.concept = ?",
        (scope, concept),
    ).fetchone())


def _entry(row: sqlite3.Row) -> dict[str, Any]:
    out = {"concept": row["concept"], "scope": row["scope"], "preferred": row["preferred"], "avoid": json.loads(row["avoid_json"])}
    if row["note"]:
        out["note"] = row["note"]
    if row["source_id"] is not None:
        out["source"] = {"source": row["source_id"], "location": row["location"], "page": json.loads(row["page_json"])}
    return out
