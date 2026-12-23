"""The widget library as an agent needs it: what each widget is, how to configure it and what it reports."""

from __future__ import annotations

from typing import Any

from ..validation.schema_check import widget_schemas

#: Keys of a widget schema that describe the widget; the rest is the schema its parameters are checked against.
_ABOUT = ("$schema", "title", "description", "x-readouts", "x-readout-notes")


def _notes(schema: dict[str, Any]) -> dict[str, str]:
    """Readout name -> note. A note can speak for several readouts at once: `"gap_b1, gap_b2": "..."`."""
    raw = schema.get("x-readout-notes")
    if not isinstance(raw, dict):
        return {}
    return {name.strip(): note for key, note in raw.items() for name in str(key).split(",")}


def catalog() -> list[dict[str, Any]]:
    """Every widget, by name: its title, a one-line description, its parameter schema and its readouts.

    `params` is a JSON Schema, the same one the validator checks a card's `widget.params` against.
    A readout is a value the widget reports while a learner uses it; a `try-it` card's target is
    written in them.
    """
    out = []
    for name, schema in sorted(widget_schemas().items()):
        notes = _notes(schema)
        title, description = schema.get("title"), schema.get("description")
        out.append({
            "name": name,
            "custom": False,
            "title": title if isinstance(title, str) and title else name,
            "description": " ".join(description.split()) if isinstance(description, str) and description.strip() else None,
            "params": {k: v for k, v in schema.items() if k not in _ABOUT},
            "readouts": [{"name": r, "note": notes.get(r)} for r in schema.get("x-readouts") or []],
        })
    return out
