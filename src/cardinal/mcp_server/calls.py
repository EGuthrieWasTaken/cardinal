"""How a tool call runs: one transaction, one error convention, one name for who made it.

Every tool is a function of a `Call` (an open database connection and the client's name) that
returns plain data or raises `ToolFailure`. `Toolbox.write` runs it in one write transaction that is
rolled back on any failure, so a call either does everything it was asked or nothing. Failures the
agent can act on come back as tool results (`isError`) in one form: the card or field at fault, what
is wrong, and how to fix it.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass
from typing import Any, Callable

from mcp.server.mcpserver import Context
from mcp_types import CallToolResult, TextContent

from ..server.db import Database

MAX_CLIENT_LABEL = 80
_VIA = re.compile(r" via (stdio|http)$")


@dataclass(frozen=True)
class Problem:
    """One thing wrong with a call: where it is, what it is and, where there is one, the fix."""

    problem: str
    card: str | None = None
    field: str | None = None
    #: A place that is neither a card nor a field, such as "lesson `a-course/a-lesson`"; a field can be named with it.
    where: str | None = None
    fix: str | None = None

    def subject(self) -> str:
        parts = [self.where] if self.where else []
        if self.card:
            parts.append(f"card `{self.card}`")
        if self.field:
            parts.append(f"field `{self.field}`")
        return ", ".join(parts)

    def text(self) -> str:
        subject = self.subject()
        line = f"{subject}: {self.problem}" if subject else self.problem
        return f"{line}; fix: {self.fix}" if self.fix else line

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"card": self.card, "field": self.field, "problem": self.problem, "fix": self.fix}
        if self.where:
            out["where"] = self.where
        return out


class ToolFailure(Exception):
    """A call that cannot be done as asked. Nothing it did is kept."""

    def __init__(self, *problems: Problem):
        if not problems:
            raise ValueError("a ToolFailure needs at least one Problem")
        super().__init__("; ".join(p.text() for p in problems))
        self.problems = problems


@dataclass(frozen=True)
class Call:
    """What a tool body gets: the connection (inside the call's transaction) and who is calling."""

    con: sqlite3.Connection
    client: str


def client_label(ctx: Context, transport: str) -> str:
    """"claude-code via stdio": the client's own name and how it reached us.

    A relay already adds its transport, and the name is stored in history, so it is tidied and clipped.
    """
    params = getattr(ctx.session, "client_params", None)
    info = getattr(params, "client_info", None)
    name = " ".join(str(getattr(info, "name", "") or "").split()) or "unknown client"
    if _VIA.search(name):
        return name[:MAX_CLIENT_LABEL]
    return f"{name[:MAX_CLIENT_LABEL - len(transport) - 5]} via {transport}"


def ok(data: Any) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(data, ensure_ascii=False, separators=(",", ":")))],
        structured_content=data if isinstance(data, dict) else {"result": data},
    )


def failed(failure: ToolFailure) -> CallToolResult:
    return CallToolResult(
        content=[TextContent(type="text", text="\n".join(p.text() for p in failure.problems))],
        structured_content={"errors": [p.to_dict() for p in failure.problems]},
        is_error=True,
    )


class Toolbox:
    """Runs tool bodies against the database for one server."""

    def __init__(self, db: Database, transport: str):
        self.db = db
        self.transport = transport

    def write(self, ctx: Context, work: Callable[[Call], Any], *, after: Callable[[Any], Any] | None = None) -> CallToolResult:
        """Run `work` in one write transaction: committed if it returns, rolled back if it raises.

        `after`, when given, runs once the transaction has committed and is not part of it: it gets what `work`
        returned and returns what the caller is told. Slow follow-up work (a browser check) goes there, so
        it does not hold the database's one writer.
        """
        client = client_label(ctx, self.transport)
        try:
            with self.db.write() as con:
                data = work(Call(con, client))
            return ok(data if after is None else after(data))
        except ToolFailure as failure:
            return failed(failure)

    def read(self, ctx: Context, work: Callable[[Call], Any]) -> CallToolResult:
        """Run `work` on a connection that cannot write, in one transaction.

        All its queries see the database as it was at one moment, whatever another client saves meanwhile.
        """
        client = client_label(ctx, self.transport)
        try:
            with self.db.connect() as con:
                con.execute("PRAGMA query_only = ON")
                con.execute("BEGIN")
                return ok(work(Call(con, client)))
        except ToolFailure as failure:
            return failed(failure)
