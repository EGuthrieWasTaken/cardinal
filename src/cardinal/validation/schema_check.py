"""Schema checks: the lesson schema, widget parameter schemas, and the
cross-field rules a JSON Schema cannot express."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Mapping

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from ..paths import schema_path, widgets_dir
from .findings import ERROR, Finding

#: What a card's `widget.name` starts with when it names a custom widget (`custom:<course>/<name>`).
CUSTOM_PREFIX = "custom:"


@dataclass(frozen=True)
class CustomWidget:
    """What validation needs to know about a course's custom widget, as the server holds it.

    `schema` has the shape of a library widget's schema (its `x-readouts` name the readouts); `rev` is the
    newest revision and `check` how it stands: `passed`, `failed` (with `findings`) or `unverified`.
    """

    schema: dict[str, Any]
    rev: int
    check: str
    findings: tuple[str, ...] = ()


@lru_cache(maxsize=1)
def _lesson_validator() -> Draft202012Validator:
    return Draft202012Validator(json.loads(schema_path().read_text(encoding="utf-8")))


def widget_schemas() -> dict[str, dict[str, Any]]:
    """Widget name -> parameter schema, from `web/widgets/<name>.schema.json`."""
    out: dict[str, dict[str, Any]] = {}
    d = widgets_dir()
    if d.is_dir():
        for p in sorted(d.glob("*.schema.json")):
            out[p.name[: -len(".schema.json")]] = json.loads(p.read_text(encoding="utf-8"))
    return out


#: A custom widget's name as a card writes it: `custom:<course>/<name>`.
_CUSTOM_NAME = re.compile(r"custom:[a-z0-9]+(?:-[a-z0-9]+)*/[a-z0-9]+(?:-[a-z0-9]+)*")


def widget_aliases(schemas: Mapping[str, Any] | None = None) -> dict[str, str]:
    """Promoted custom widgets: `custom:<course>/<name>` -> the library widget that replaced it.

    Promoting a custom widget adds it to `web/widgets/` and a row to `web/widgets/aliases.json`. The player and
    the validator both read the row first, so cards that named the custom widget need no edit. A row that cannot
    apply (a name that is not a custom widget's, a target the library does not have) is ignored, as is a file
    that is missing or is not a JSON object; a test holds the shipped file to the rules.
    """
    path = widgets_dir() / "aliases.json"
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(rows, dict):
        return {}
    library = widget_schemas() if schemas is None else schemas
    return {
        name: target for name, target in rows.items()
        if isinstance(target, str) and target in library and _CUSTOM_NAME.fullmatch(name)
    }


def _walk(lesson: dict[str, Any], path: tuple) -> tuple[str | None, str | None]:
    """Map an error path to (card id, field)."""
    if len(path) >= 4 and path[0] == "chapters" and path[2] == "cards":
        try:
            card = lesson["chapters"][path[1]]["cards"][path[3]]
        except (KeyError, IndexError, TypeError):
            return None, None
        cid = card.get("id") if isinstance(card, dict) else None
        rest = path[4:]
        field = None
        for part in rest:
            if isinstance(part, int):
                field = f"{field}[{part}]" if field else f"[{part}]"
            else:
                field = f"{field}.{part}" if field else str(part)
        return cid, field
    return None, ".".join(str(p) for p in path) or None


def _describe(err: ValidationError) -> tuple[str, str | None]:
    """(message, extra field) for one schema error."""
    if err.validator == "required":
        missing = [m for m in err.validator_value if m not in err.instance]
        name = missing[0] if missing else "?"
        return f"missing required field `{name}`", name
    if err.validator == "propertyNames":
        return err.message.replace("is not one of", "is not allowed on this card type; allowed:"), None
    if err.validator in ("minItems", "maxItems"):
        return err.message, None
    return err.message, None


def check_schema(lesson: dict[str, Any]) -> list[Finding]:
    out: list[Finding] = []
    for err in sorted(_lesson_validator().iter_errors(lesson), key=lambda e: list(map(str, e.absolute_path))):
        cid, field = _walk(lesson, tuple(err.absolute_path))
        message, extra = _describe(err)
        if extra:
            field = f"{field}.{extra}" if field else extra
        if err.validator == "enum" and field == "type":
            message = f"unknown card type {err.instance!r}; allowed types: " + ", ".join(err.validator_value)
        if err.validator in ("minItems", "maxItems") and field == "options":
            message = f"a card needs between 2 and 5 options, found {len(err.instance)}"
        out.append(Finding(ERROR, cid, field, message))
    return _dedupe(out)


def _dedupe(findings: list[Finding]) -> list[Finding]:
    seen: set[tuple] = set()
    out = []
    for f in findings:
        key = (f.card_id, f.field, f.message)
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out


def check_card_structure(lesson: dict[str, Any], custom: Mapping[str, CustomWidget] | None = None) -> list[Finding]:
    """Rules across fields: ids, answer indices, widgets and targets.

    `custom` holds the custom widgets of the lesson's course, by `custom:<course>/<name>`. Without it a custom
    widget's name is accepted unjudged: a lesson file alone cannot say what a course holds.
    """
    out: list[Finding] = []
    schemas = widget_schemas()
    seen_ids: dict[str, int] = {}
    for ch in lesson.get("chapters", []) if isinstance(lesson.get("chapters"), list) else []:
        for card in ch.get("cards", []) if isinstance(ch, dict) and isinstance(ch.get("cards"), list) else []:
            if not isinstance(card, dict):
                continue
            cid = card.get("id")
            if isinstance(cid, str):
                seen_ids[cid] = seen_ids.get(cid, 0) + 1
                if seen_ids[cid] == 2:
                    out.append(Finding(ERROR, cid, "id", f"duplicate card id `{cid}` in this lesson"))
            opts = card.get("options")
            correct = card.get("correct")
            if isinstance(opts, list) and isinstance(correct, int) and not isinstance(correct, bool):
                if correct >= len(opts):
                    out.append(Finding(ERROR, cid, "correct",
                                       f"`correct` is {correct} but the card has {len(opts)} options (indices 0 to {len(opts) - 1})"))
            out.extend(_check_widget(cid, card, schemas, custom))
    return out


def _check_widget(
    cid: str | None, card: dict[str, Any], schemas: dict[str, dict[str, Any]], custom: Mapping[str, CustomWidget] | None = None,
) -> list[Finding]:
    widget = card.get("widget")
    if not isinstance(widget, dict) or not isinstance(widget.get("name"), str):
        return []
    name = widget["name"]
    if name.startswith(CUSTOM_PREFIX):
        name = widget_aliases(schemas).get(name, name)  # a promoted widget is the library widget now
    schema = schemas.get(name)
    held: CustomWidget | None = None
    if schema is None and name.startswith(CUSTOM_PREFIX):
        if custom is None:
            return []  # a custom widget belongs to a course: only the server knows its schema
        held = custom.get(name)
        if held is None:
            known = ", ".join(f"`{n}`" for n in sorted(custom)) or "none"
            return [Finding(ERROR, cid, "widget.name", f"unknown custom widget `{name}`; this course's custom widgets: {known}",
                            fix="add it with `add_widget`, or use a library widget (`list_widgets` lists both)")]
        schema = held.schema
    if schema is None:
        known = ", ".join(sorted(schemas)) or "(none)"
        return [Finding(ERROR, cid, "widget.name", f"unknown widget `{name}`; available widgets: {known}")]
    out: list[Finding] = []
    params = widget.get("params", {})
    validator = Draft202012Validator(schema)
    for err in sorted(validator.iter_errors(params), key=lambda e: list(map(str, e.absolute_path))):
        path = ".".join(str(p) for p in err.absolute_path)
        if err.validator == "required":
            missing = [m for m in err.validator_value if m not in err.instance]
            for m in missing:
                full = f"{path}.{m}" if path else m
                out.append(Finding(ERROR, cid, f"widget.params.{full}", f"parameter `{full}` is required by widget `{name}`"))
            continue
        if err.validator == "enum":
            allowed = ", ".join(repr(v) for v in err.validator_value)
            msg = f"parameter `{path}` is {err.instance!r}; allowed values: {allowed}"
        elif err.validator == "additionalProperties":
            known = set(err.schema.get("properties", {}))
            extra = ", ".join(f"`{k}`" for k in err.instance if k not in known)
            where = f" in `{path}`" if path else ""
            msg = f"widget `{name}` has no parameter {extra}{where}"
        else:
            msg = f"parameter `{path or '(params)'}`: {err.message}"
        out.append(Finding(ERROR, cid, f"widget.params.{path}" if path else "widget.params", msg))
    # A try-it target may only name readouts the widget reports.
    readouts = schema.get("x-readouts")
    target = card.get("target")
    if isinstance(readouts, list) and isinstance(target, dict):
        for key in target:
            if key not in readouts:
                out.append(Finding(ERROR, cid, f"target.{key}",
                                   f"widget `{name}` has no readout `{key}`; its readouts: {', '.join(readouts)}"))
    if held is not None and held.check != "passed":
        out.append(_unchecked(cid, name, held))
    return out


def _unchecked(cid: str | None, name: str, held: CustomWidget) -> Finding:
    """A card cannot be published while the newest revision of its custom widget has not passed its check."""
    if held.check == "failed":
        why = f" ({'; '.join(held.findings)})" if held.findings else ""
        message = f"custom widget `{name}` has not passed its checks: revision {held.rev} failed{why}"
    else:
        message = f"custom widget `{name}` has not been checked: revision {held.rev} has no passing check yet"
    return Finding(ERROR, cid, "widget.name", message,
                   fix="`get_widget` shows what is wrong; fix it with `update_widget` (or undo with `rollback_widget`), "
                       "and `verify_widget` checks it again")
