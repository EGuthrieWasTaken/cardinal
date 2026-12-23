"""SQLite in WAL mode, with numbered SQL migrations applied at startup."""

from __future__ import annotations

import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from importlib import resources
from pathlib import Path
from typing import Iterator

DB_NAME = "cardinal.db"
_MIGRATION = re.compile(r"^(\d{3})_([a-z0-9_]+)\.sql$")

_clock_lock = threading.Lock()
_last_us = 0
_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def now() -> str:
    """A UTC timestamp with microseconds that never repeats or goes backwards in this process.

    Resets, attempts and views are ordered by these stamps, so two events must never share one.
    """
    global _last_us
    with _clock_lock:
        us = (datetime.now(timezone.utc) - _EPOCH) // timedelta(microseconds=1)
        _last_us = us if us > _last_us else _last_us + 1
        return (_EPOCH + timedelta(microseconds=_last_us)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class MigrationError(RuntimeError):
    pass


def migration_files() -> list[tuple[int, str, str]]:
    """(version, name, sql) for every shipped migration, in order."""
    out: list[tuple[int, str, str]] = []
    for entry in resources.files("cardinal.server").joinpath("migrations").iterdir():
        m = _MIGRATION.match(entry.name)
        if m:
            out.append((int(m.group(1)), m.group(2), entry.read_text(encoding="utf-8")))
    out.sort()
    versions = [v for v, _, _ in out]
    if versions != list(range(1, len(versions) + 1)):
        raise MigrationError(f"migrations must be numbered 001, 002, … without gaps (found {versions})")
    return out


class Database:
    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.path = self.data_dir / DB_NAME

    # -- connections -----------------------------------------------------------------

    def _open(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=15, isolation_level=None, check_same_thread=False)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys = ON")
        con.execute("PRAGMA busy_timeout = 15000")
        con.execute("PRAGMA synchronous = NORMAL")
        return con

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        con = self._open()
        try:
            yield con
        finally:
            con.close()

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        """One write transaction: committed on success, rolled back on any error."""
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            try:
                yield con
            except BaseException:
                con.execute("ROLLBACK")
                raise
            else:
                con.execute("COMMIT")

    # -- startup ----------------------------------------------------------------------

    def prepare(self) -> list[int]:
        """Create the data directory, switch on WAL and apply any migrations not yet applied.

        Returns the versions applied by this call (empty when the database is up to date).
        """
        self.data_dir.mkdir(parents=True, exist_ok=True)
        with self.connect() as con:
            mode = con.execute("PRAGMA journal_mode = WAL").fetchone()[0]
            if str(mode).lower() != "wal":
                raise MigrationError(
                    f"SQLite would not switch {self.path} to WAL mode (got {mode!r}); "
                    "the data directory must be on a local disk, not a network share."
                )
            con.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                " version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)"
            )
            have = {r[0] for r in con.execute("SELECT version FROM schema_migrations")}
            files = migration_files()
            newest = files[-1][0] if files else 0
            unknown = sorted(v for v in have if v > newest)
            if unknown:
                raise MigrationError(
                    f"{self.path} was written by a newer cardinal (migration {unknown[-1]}); "
                    "refusing to open it with this older version."
                )
            applied: list[int] = []
            for version, name, sql in files:
                if version in have:
                    continue
                con.execute("BEGIN IMMEDIATE")
                try:
                    # executescript commits implicitly, so run statements one by one inside BEGIN.
                    for statement in _statements(sql):
                        con.execute(statement)
                    con.execute(
                        "INSERT INTO schema_migrations (version, name, applied_at) VALUES (?, ?, ?)",
                        (version, name, now()),
                    )
                except BaseException:
                    con.execute("ROLLBACK")
                    raise
                con.execute("COMMIT")
                applied.append(version)
            return applied

    def ping(self) -> bool:
        try:
            with self.connect() as con:
                con.execute("SELECT 1 FROM schema_migrations LIMIT 1").fetchone()
            return True
        except sqlite3.Error:
            return False


def _statements(sql: str) -> list[str]:
    """Split a migration into statements. A trigger's body holds semicolons, so it runs to its END.

    Migrations use no `--` or `;` inside string literals.
    """
    out: list[str] = []
    pending: list[str] = []
    for chunk in re.sub(r"--[^\n]*", "", sql).split(";"):
        pending.append(chunk)
        statement = ";".join(pending).strip()
        if not statement:
            pending = []
            continue
        if re.match(r"CREATE\s+(TEMP\s+|TEMPORARY\s+)?TRIGGER\b", statement, re.I) and not re.search(r"\bEND$", statement, re.I):
            continue  # still inside the trigger's body
        out.append(statement)
        pending = []
    return out
