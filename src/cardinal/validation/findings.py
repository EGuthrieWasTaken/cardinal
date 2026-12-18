"""Validation findings: machine-readable and printable."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

ERROR = "error"
WARNING = "warning"


@dataclass(frozen=True)
class Finding:
    severity: str          # "error" or "warning"
    card_id: str | None    # None for findings about the lesson itself
    field: str | None      # e.g. "explanation", "tolerance", "options[1].text"
    message: str
    fix: str | None = None  # suggested fix, where one exists
    file: str | None = None  # set when validating a folder
    #: An error on a draft card that an import lets through (see `validate_path`), reported as a warning.
    draft: bool = False

    def to_dict(self) -> dict[str, Any]:
        out = {k: v for k, v in asdict(self).items() if v is not None or k in ("card_id", "field", "fix")}
        if not self.draft:
            del out["draft"]
        return out

    def with_file(self, file: str) -> "Finding":
        return Finding(self.severity, self.card_id, self.field, self.message, self.fix, file, self.draft)

    def text(self) -> str:
        where = self.card_id or "(lesson)"
        if self.field:
            where += f" · {self.field}"
        if self.file:
            where = f"{self.file}: {where}"
        line = f"{self.severity.upper():7} {where}: {self.message}"
        if self.fix:
            line += f"\n        fix: {self.fix}"
        return line


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == ERROR]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == WARNING]
