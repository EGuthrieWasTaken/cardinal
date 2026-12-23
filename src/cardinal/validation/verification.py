"""The outcome of checking a custom widget in a browser: it passed, it failed (and why), or it could not be checked."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

PASSED, FAILED, UNAVAILABLE = "passed", "failed", "unavailable"


@dataclass(frozen=True)
class Verification:
    """`state` is `passed`, `failed` or `unavailable` (no browser to check with). `findings` say what failed."""

    state: str
    findings: tuple[str, ...] = ()
    message: str = ""

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"state": self.state, "findings": list(self.findings)}
        if self.message:
            out["message"] = self.message
        return out
