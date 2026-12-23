"""Custom widgets: one-off interactive widgets an agent writes for a course when no library widget fits.

A widget is named within its course and a card refers to it as `custom:<course>/<name>`. Its content is
a title, a description, its code, a JSON Schema for the card's `widget.params`, the readouts it reports
and the height of its frame. Every change is a new row of the append-only `custom_widget_revisions`,
like a card's, so a rollback writes the old content as a new revision.

Nothing here runs the code. The sandbox frame (in the browser) does that, and the walk-through checks
that a widget renders before a card that uses it can be published.
"""

from __future__ import annotations

import copy
import json
import re
import sqlite3
from typing import Any, Callable

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from ..jsonpatch import diff, merge
from ..validation.findings import Finding
from ..validation.runner import validate_lesson
from ..validation.schema_check import CustomWidget, widget_aliases
from ..validation.verification import FAILED, PASSED, UNAVAILABLE, Verification
from .db import now
from .refusal import Refused, clip, raise_all

__all__ = ["Verification"]  # the browser check's outcome, re-exported for the callers of `verify`

#: A browser check: `(course, name, record) -> Verification`, where `record` is what `served` returns.
Verifier = Callable[[str, str, dict[str, Any]], Verification]

#: What a card's `widget.name` starts with when it names a custom widget.
PREFIX = "custom:"
#: A widget's name within its course: the same shape as a library widget's name.
NAME = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
READOUT_NAME = re.compile(r"[a-z][a-z0-9_]*")
MAX_NAME = 64
MAX_TITLE = 80
MAX_DESCRIPTION = 500
#: The longest code a widget may have, in bytes.
MAX_CODE = 64 * 1024
MIN_HEIGHT, MAX_HEIGHT, DEFAULT_HEIGHT = 120, 800, 360
#: The fields of a widget that an edit may set.
FIELDS = ("title", "description", "code", "params", "readouts", "height")
#: The text fields a `replace` may edit.
TEXT_FIELDS = ("code", "description", "title")


def widget_id(course_id: str, name: str) -> str:
    """What a card's `widget.name` says to use this widget."""
    return f"{PREFIX}{course_id}/{name}"


def _listed(names) -> str:
    return ", ".join(f"`{n}`" for n in names)


def _field_problem(field: str, problem: str, fix: str, name: str) -> Refused:
    return Refused(problem, field=field, fix=fix, where=f"custom widget `{name}`")


def _external_refs(schema: Any) -> list[str]:
    """Every `$ref` in a schema that points outside it: a schema must stand alone."""
    found: list[str] = []
    if isinstance(schema, dict):
        ref = schema.get("$ref")
        if isinstance(ref, str) and not ref.startswith("#"):
            found.append(ref)
        for value in schema.values():
            found += _external_refs(value)
    elif isinstance(schema, list):
        for value in schema:
            found += _external_refs(value)
    return found


def check_content(name: str, content: dict[str, Any]) -> list[Refused]:
    """Every way `content` is not a widget that can be stored; empty when it is fine."""
    out: list[Refused] = []

    def bad(field: str, problem: str, fix: str) -> None:
        out.append(_field_problem(field, problem, fix, name))

    if not NAME.fullmatch(name) or len(name) > MAX_NAME:
        bad("name", "a widget's name is lowercase words joined by hyphens, such as `sample-mean`, at most "
                    f"{MAX_NAME} characters",
            "pick a name like `sample-mean`: letters and digits in lowercase, with single hyphens between words")

    for field, limit in (("title", MAX_TITLE), ("description", MAX_DESCRIPTION)):
        value = content.get(field)
        if not isinstance(value, str) or not value.strip():
            bad(field, f"`{field}` is missing or empty", f"say in a few words what the widget is (`{field}`)")
        elif len(value) > limit:
            bad(field, f"`{field}` is {len(value)} characters; the limit is {limit}", f"shorten `{field}` to {limit} characters")

    code = content.get("code")
    if not isinstance(code, str) or not code.strip():
        bad("code", "`code` is missing or empty", "send the widget's JavaScript as `code`")
    elif len(code.encode("utf-8")) > MAX_CODE:
        bad("code", f"`code` is over {MAX_CODE // 1024} KiB", "make the widget smaller, or split it into a simpler widget")

    params = content.get("params")
    if not isinstance(params, dict):
        bad("params", "`params` is missing or not a JSON Schema object",
            "send a JSON Schema with `type: object` for the card's `widget.params`")
    else:
        try:
            Draft202012Validator.check_schema(params)
        except SchemaError as err:
            bad("params", f"`params` is not a valid JSON Schema: {clip(err.message, 100)}",
                "fix the schema (JSON Schema draft 2020-12)")
        else:
            if params.get("type") != "object":
                bad("params", "the schema's top-level `type` must be `object`: it describes the card's `widget.params`",
                    'start the schema with `{"type": "object", "properties": {...}}`')
            for ref in _external_refs(params):
                bad("params", f"the schema refers to `{clip(ref)}`, which is outside it",
                    "write the schema out in full, or refer only to its own `#/$defs`")

    readouts = content.get("readouts")
    if not isinstance(readouts, list):
        bad("readouts", "`readouts` is missing or not a list", "send a list of `{name, note}` objects")
    elif not readouts:
        bad("readouts", "a widget must report at least one readout",
            "list the values the widget reports, each as `{name, note}`: a `try-it` card's target is written in them")
    else:
        seen: set[str] = set()
        for i, r in enumerate(readouts):
            if not isinstance(r, dict):
                bad(f"readouts[{i}]", "a readout is an object with a `name` and a `note`", "send `{name, note}`")
                continue
            rname, note = r.get("name"), r.get("note")
            if not isinstance(rname, str) or not READOUT_NAME.fullmatch(rname):
                bad(f"readouts[{i}].name", f"the readout name {clip(str(rname))!r} is not a name",
                    "use lowercase letters, digits and underscores, starting with a letter, such as `sample_mean`")
            elif rname in seen:
                bad(f"readouts[{i}].name", f"the readout `{rname}` is listed twice", "give each readout one entry")
            else:
                seen.add(rname)
            if not isinstance(note, str) or not note.strip():
                bad(f"readouts[{i}].note", "a readout needs a note saying what its value means",
                    "explain the value in a few words, for the agent that writes the card")

    height = content.get("height")
    if not isinstance(height, int) or not MIN_HEIGHT <= height <= MAX_HEIGHT:
        bad("height", f"`height` must be a whole number of pixels from {MIN_HEIGHT} to {MAX_HEIGHT}",
            f"use a height between {MIN_HEIGHT} and {MAX_HEIGHT} (default {DEFAULT_HEIGHT})")
    return out


# -- reading -----------------------------------------------------------------------------------------

def _content(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "title": row["title"],
        "description": row["description"],
        "code": row["code"],
        "params": json.loads(row["params_json"]),
        "readouts": json.loads(row["readouts_json"]),
        "height": row["height"],
    }


def names(con: sqlite3.Connection, course_id: str) -> list[str]:
    return [r[0] for r in con.execute("SELECT name FROM custom_widgets WHERE course_id = ? ORDER BY name", (course_id,))]


def _latest(con: sqlite3.Connection, course_id: str, name: str) -> sqlite3.Row:
    row = con.execute(
        "SELECT r.* FROM custom_widgets w JOIN custom_widget_revisions r "
        "ON r.course_id = w.course_id AND r.name = w.name AND r.rev = w.latest_rev "
        "WHERE w.course_id = ? AND w.name = ?",
        (course_id, name),
    ).fetchone()
    if row is None:
        have = names(con, course_id)
        raise Refused(
            "no custom widget with this name in the course", where=f"custom widget `{name}`",
            fix=(f"the course's custom widgets are {_listed(have)}; " if have else "the course has no custom widgets yet; ")
            + "add one with `add_widget`",
        )
    return row


def promoted_to(course_id: str, name: str) -> str | None:
    """The library widget that replaced this custom widget (see `widget_aliases`), or None while it is still custom."""
    return widget_aliases().get(widget_id(course_id, name))


def stored_check(con: sqlite3.Connection, course_id: str, name: str, rev: int) -> dict[str, Any]:
    """How a revision stands: `passed`, `failed` (with what failed) or `unverified` (never checked)."""
    row = con.execute(
        "SELECT ok, findings_json, time FROM custom_widget_checks WHERE course_id = ? AND name = ? AND rev = ?",
        (course_id, name, rev),
    ).fetchone()
    if row is None:
        return {"state": "unverified", "findings": []}
    return {"state": PASSED if row["ok"] else FAILED, "findings": json.loads(row["findings_json"]), "time": row["time"]}


def status(con: sqlite3.Connection, course_id: str, name: str, rev: int) -> str:
    """`published` when the revision passed its check (learners get the newest such revision), else `draft`."""
    return "published" if stored_check(con, course_id, name, rev)["state"] == PASSED else "draft"


def live_rev(con: sqlite3.Connection, course_id: str, name: str) -> int | None:
    """The revision learners get: the newest that passed its check, or None."""
    row = con.execute(
        "SELECT MAX(rev) FROM custom_widget_checks WHERE course_id = ? AND name = ? AND ok = 1", (course_id, name)
    ).fetchone()
    return row[0]


def record_check(con: sqlite3.Connection, course_id: str, name: str, rev: int, result: Verification) -> None:
    """Keep what a check found for a revision, replacing an earlier result. A check that could not run keeps nothing."""
    if result.state == UNAVAILABLE:
        return
    con.execute(
        "INSERT OR REPLACE INTO custom_widget_checks (course_id, name, rev, time, ok, findings_json) VALUES (?, ?, ?, ?, ?, ?)",
        (course_id, name, rev, now(), 1 if result.state == PASSED else 0, json.dumps(list(result.findings), ensure_ascii=False)),
    )


NO_BROWSER = (
    "this cardinal has no headless browser to check widgets with. Install the walkthrough extra where it runs "
    "(`pip install 'cardinal[walkthrough]'`, then `playwright install chromium`), then call `verify_widget`; "
    "until a widget passes, it stays a draft and cards that use it cannot be published"
)


def run_check(verifier: Verifier | None, course_id: str, name: str, record: dict[str, Any]) -> Verification:
    """Run the browser check on a widget record. It never raises: a check that breaks is a failed check."""
    if verifier is None:
        return Verification(UNAVAILABLE, message=NO_BROWSER)
    try:
        result = verifier(course_id, name, record)
    except Exception as err:  # the check itself broke: fail closed, and say so
        return Verification(FAILED, (f"the check could not be completed: {clip(str(err) or type(err).__name__, 200)}",))
    if result.state == UNAVAILABLE and not result.message:
        return Verification(UNAVAILABLE, message=NO_BROWSER)
    return result


def get(con: sqlite3.Connection, course_id: str, name: str, rev: int | None = None) -> dict[str, Any]:
    """A widget as of `rev` (the newest by default) with its history, newest first."""
    latest = _latest(con, course_id, name)
    row = latest
    if rev is not None and rev != latest["rev"]:
        row = con.execute(
            "SELECT * FROM custom_widget_revisions WHERE course_id = ? AND name = ? AND rev = ?", (course_id, name, rev)
        ).fetchone()
        if row is None:
            raise Refused(
                f"the widget has no revision {rev}", where=f"custom widget `{name}`",
                fix=f"its revisions are 1 to {latest['rev']}: call `get_widget` without `rev` for the newest",
            )
    return {
        "widget": widget_id(course_id, name),
        "rev": row["rev"],
        "current": row["rev"] == latest["rev"],
        "status": status(con, course_id, name, row["rev"]),
        "verification": stored_check(con, course_id, name, row["rev"]),
        "live_rev": live_rev(con, course_id, name),
        "promoted_to": promoted_to(course_id, name),
        **_content(row),
        "revisions": history(con, course_id, name),
    }


def history(con: sqlite3.Connection, course_id: str, name: str) -> list[dict[str, Any]]:
    """The widget's revisions, newest first, each with how its check went and a JSON Patch from the revision before it."""
    out, before = [], None
    for r in con.execute(
        "SELECT * FROM custom_widget_revisions WHERE course_id = ? AND name = ? ORDER BY rev", (course_id, name)
    ):
        content = _content(r)
        state = stored_check(con, course_id, name, r["rev"])["state"]
        out.append({
            "rev": r["rev"], "time": r["time"], "client": r["client"], "op": r["op"],
            "verification": None if state == "unverified" else state,
            "diff": None if before is None else diff(before, content),
        })
        before = content
    return out[::-1]


def record_of(con: sqlite3.Connection, course_id: str, name: str, rev: int) -> dict[str, Any]:
    """A revision as the player and the browser check need it: its code, parameter schema, readouts and height."""
    row = con.execute(
        "SELECT * FROM custom_widget_revisions WHERE course_id = ? AND name = ? AND rev = ?", (course_id, name, rev)
    ).fetchone()
    content = _content(row)
    return {"widget": widget_id(course_id, name), "rev": rev, "title": content["title"], "code": content["code"],
            "params": content["params"], "readouts": content["readouts"], "height": content["height"]}


def served(con: sqlite3.Connection, course_id: str, name: str) -> dict[str, Any] | None:
    """What the player runs: the newest revision that passed its check; None when none has."""
    rev = live_rev(con, course_id, name)
    return None if rev is None else record_of(con, course_id, name, rev)


def catalog(con: sqlite3.Connection, course_id: str) -> list[dict[str, Any]]:
    """The course's custom widgets in the shape `list_widgets` gives library widgets, marked `custom`."""
    out = []
    for name in names(con, course_id):
        row = _latest(con, course_id, name)
        content = _content(row)
        out.append({
            "name": widget_id(course_id, name),
            "custom": True,
            "title": content["title"],
            "description": content["description"],
            "params": content["params"],
            "readouts": content["readouts"],
            "height": content["height"],
            "status": status(con, course_id, name, row["rev"]),
            "rev": row["rev"],
            "live_rev": live_rev(con, course_id, name),
            "promoted_to": promoted_to(course_id, name),
        })
    return out


# -- what validation needs ---------------------------------------------------------------------------

def checks(con: sqlite3.Connection, course_id: str) -> dict[str, CustomWidget]:
    """The course's custom widgets as validation sees them, by `custom:<course>/<name>`: newest revision and its check."""
    out = {}
    for name in names(con, course_id):
        row = _latest(con, course_id, name)
        content = _content(row)
        notes = {r["name"]: r["note"] for r in content["readouts"]}
        schema = {**content["params"], "x-readouts": list(notes), "x-readout-notes": notes}
        check = stored_check(con, course_id, name, row["rev"])
        out[widget_id(course_id, name)] = CustomWidget(schema, row["rev"], check["state"], tuple(check["findings"]))
    return out


def validate(con: sqlite3.Connection, course_id: str, lesson: dict[str, Any]) -> list[Finding]:
    """`validate_lesson` for a lesson of this course, with the course's custom widgets in view."""
    return validate_lesson(lesson, custom=checks(con, course_id))


# -- changing ----------------------------------------------------------------------------------------

def _store(con: sqlite3.Connection, course_id: str, name: str, rev: int, content: dict[str, Any], *, op: str, client: str) -> None:
    con.execute(
        "INSERT INTO custom_widget_revisions (course_id, name, rev, time, client, op, title, description, code, "
        "params_json, readouts_json, height) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (course_id, name, rev, now(), client, op, content["title"], content["description"], content["code"],
         json.dumps(content["params"], ensure_ascii=False), json.dumps(content["readouts"], ensure_ascii=False),
         content["height"]),
    )


def add(con: sqlite3.Connection, course_id: str, name: str, content: dict[str, Any], *, client: str) -> int:
    """Store a new widget as revision 1."""
    raise_all(check_content(name, content))
    if con.execute("SELECT 1 FROM custom_widgets WHERE course_id = ? AND name = ?", (course_id, name)).fetchone():
        raise Refused(
            "a custom widget with this name already exists in the course", field="name", where=f"custom widget `{name}`",
            fix="change it with `update_widget` (`get_widget` shows it), or choose another name",
        )
    con.execute("INSERT INTO custom_widgets (course_id, name, latest_rev) VALUES (?, ?, 1)", (course_id, name))
    _store(con, course_id, name, 1, content, op="create", client=client)
    return 1


def _replace_text(content: dict[str, Any], name: str, replacements: list[dict[str, str]]) -> list[Refused]:
    problems: list[Refused] = []
    for r in replacements:
        field, old, new = r["field"], r["old"], r["new"]
        if field not in TEXT_FIELDS:
            problems.append(_field_problem(
                field, f"`{field}` is not a text field of a widget",
                f"text can be swapped in {_listed(TEXT_FIELDS)}; send `{field}` in `set` instead", name))
        elif not old:
            problems.append(_field_problem(field, "`old` is empty", "give the exact text to replace", name))
        else:
            text = content.get(field)
            n = text.count(old) if isinstance(text, str) else 0
            if n == 0:
                problems.append(_field_problem(
                    field, f"the text `{clip(old)}` does not appear in the field",
                    "copy the exact text, spacing and punctuation included, from `get_widget`", name))
            elif n > 1:
                problems.append(_field_problem(
                    field, f"the text `{clip(old)}` is not unique: it appears {n} times",
                    "include more of the text around it in `old`, so that it appears exactly once", name))
            else:
                content[field] = text.replace(old, new, 1)
    return problems


def update(
    con: sqlite3.Connection, course_id: str, name: str, *,
    set_: dict[str, Any] | None, replace: list[dict[str, str]] | None, client: str,
) -> tuple[bool, int]:
    """Change a widget with a merge patch (`set_`) and then unique-text replacements, in one revision.

    Returns whether anything changed and the newest revision. Setting what is already there stores nothing.
    """
    row = _latest(con, course_id, name)
    if not set_ and not replace:
        raise Refused("nothing to change", where=f"custom widget `{name}`",
                      fix="pass `set` (fields to change) or `replace` (text to swap)")
    current = _content(row)
    problems = [
        _field_problem(key, f"`{key}` cannot be set",
                       ("the name never changes, so add a new widget instead; " if key == "name" else "")
                       + f"the fields you can set are {_listed(FIELDS)}", name)
        for key in (set_ or {}) if key not in FIELDS
    ]
    new = merge(current, {k: v for k, v in (set_ or {}).items() if k in FIELDS}) if set_ else copy.deepcopy(current)
    problems += _replace_text(new, name, replace or [])
    raise_all(problems)
    raise_all(check_content(name, new))
    if new == current:
        return False, row["rev"]
    rev = row["rev"] + 1
    con.execute("UPDATE custom_widgets SET latest_rev = ? WHERE course_id = ? AND name = ?", (rev, course_id, name))
    _store(con, course_id, name, rev, new, op="update", client=client)
    return True, rev


def rollback(con: sqlite3.Connection, course_id: str, name: str, rev: int | None, *, client: str) -> tuple[int, int]:
    """Write an old revision's content as a new revision; returns (new revision, the one restored).

    Without `rev` the last edit is undone: the revision before the newest is restored.
    """
    latest = _latest(con, course_id, name)
    where = f"custom widget `{name}`"
    if rev is None:
        if latest["rev"] == 1:
            raise Refused("there is nothing to go back to: the widget has only its first revision", where=where,
                          fix="change it with `update_widget`, or leave it as it is")
        rev = latest["rev"] - 1
    old = con.execute(
        "SELECT * FROM custom_widget_revisions WHERE course_id = ? AND name = ? AND rev = ?", (course_id, name, rev)
    ).fetchone()
    if old is None:
        raise Refused(f"the widget has no revision {rev}", where=where,
                      fix=f"its revisions are 1 to {latest['rev']}: `get_widget` shows what each one changed")
    if _content(old) == _content(latest):
        raise Refused(f"revision {rev} already is what the widget says now", where=where,
                      fix="pick an older revision: `get_widget` lists them")
    new = latest["rev"] + 1
    con.execute("UPDATE custom_widgets SET latest_rev = ? WHERE course_id = ? AND name = ?", (new, course_id, name))
    _store(con, course_id, name, new, _content(old), op="rollback", client=client)
    return new, rev
