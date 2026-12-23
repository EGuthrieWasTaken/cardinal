"""JSON patches: a diff between two documents (RFC 6902) and a merge patch applied to one (RFC 7386).

Card history shows what each revision changed as a patch. Only `add`, `remove` and `replace` are
produced, which is all a diff needs; a list is compared place by place, so a card whose options were
reordered shows the options that changed rather than a `move`. `update_card` applies its `set`
argument as a merge patch.
"""

from __future__ import annotations

import copy
from typing import Any

Patch = list[dict[str, Any]]


def diff(old: Any, new: Any) -> Patch:
    """The operations that turn `old` into `new`, in an order that is valid to apply one after another."""
    ops: Patch = []
    _diff(old, new, "", ops)
    return ops


def _pointer(path: str, key: str | int) -> str:
    return f"{path}/{str(key).replace('~', '~0').replace('/', '~1')}"


def _same_kind(a: Any, b: Any) -> bool:
    """True when two values are the same sort of JSON value (`True` is not the number 1)."""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return True
    return type(a) is type(b)


def _diff(old: Any, new: Any, path: str, ops: Patch) -> None:
    if not _same_kind(old, new):
        ops.append({"op": "replace", "path": path, "value": new})
    elif isinstance(old, dict):
        for key in old:
            if key not in new:
                ops.append({"op": "remove", "path": _pointer(path, key)})
        for key, value in new.items():
            if key not in old:
                ops.append({"op": "add", "path": _pointer(path, key), "value": value})
            else:
                _diff(old[key], value, _pointer(path, key), ops)
    elif isinstance(old, list):
        common = min(len(old), len(new))
        for i in range(common):
            _diff(old[i], new[i], _pointer(path, i), ops)
        for i in range(len(old) - 1, common - 1, -1):
            ops.append({"op": "remove", "path": _pointer(path, i)})
        for i in range(common, len(new)):
            ops.append({"op": "add", "path": _pointer(path, i), "value": new[i]})
    elif old != new:
        ops.append({"op": "replace", "path": path, "value": new})


def merge(target: Any, patch: Any) -> Any:
    """`target` with the merge patch `patch` applied; neither argument is changed.

    Objects merge key by key, a `null` removes a key, and anything else (a string, a number, a list)
    replaces what was there, so a list is always sent whole.
    """
    if not isinstance(patch, dict):
        return copy.deepcopy(patch)
    out = copy.deepcopy(target) if isinstance(target, dict) else {}
    for key, value in patch.items():
        if value is None:
            out.pop(key, None)
        else:
            out[key] = merge(out.get(key), value)
    return out
