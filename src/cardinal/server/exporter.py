"""Export every lesson as lesson JSON into a directory, nightly and on demand.

The files are the interchange format, written with the fixed serializer, so a file changes only when
its content does and a diff shows exactly what was edited. Each course gets a folder:

    <directory>/<course-id>/<lesson-id>.json
    <directory>/<course-id>/course.json        the course's own record: id, code, title, acronyms

A file whose bytes would not change is not touched (so its modification time stays put), and nothing
cardinal did not write is ever deleted. If the directory is a git working tree the export is committed
when it differs from what git holds (see `gitexport`). Re-importing an export changes nothing (see `catalog`).
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any, Callable

from .. import content
from . import catalog
from . import gitexport
from .db import Database

log = logging.getLogger("cardinal.export")

COURSE_RECORD = content.COURSE_RECORD
#: Lesson ids whose file would be taken for something else: the course record, or the catalog that
#: import and validation skip. Such a lesson is reported, not written.
RESERVED_LESSON_IDS = {
    COURSE_RECORD.removesuffix(".json"): COURSE_RECORD,
    content.CATALOG_NAME.removesuffix(".json"): content.CATALOG_NAME,
}

#: Held while an export writes, so the nightly run and an agent's call never interleave.
LOCK = threading.Lock()


class ExportError(RuntimeError):
    """The export cannot be done; the message says why."""


@dataclass
class ExportResult:
    #: The files written, relative to the export directory (`<course>/<lesson>.json`, `<course>/course.json`).
    written: list[str] = field(default_factory=list)
    #: How many files already held exactly what they should.
    unchanged: int = 0
    #: Lessons exported (written or not).
    lessons: int = 0
    #: Anything that needs attention: a lesson that could not be exported, a commit git refused. Each says why.
    problems: list[str] = field(default_factory=list)
    #: The git commit that recorded this export (twelve characters of its id), when the directory is a
    #: working tree and the export changed something it had not yet committed.
    commit: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"written": self.written, "unchanged": self.unchanged, "lessons": self.lessons,
                "problems": self.problems, "commit": self.commit}


def _course_record(con: sqlite3.Connection, course: sqlite3.Row) -> str | None:
    first = con.execute(
        "SELECT course_json FROM lessons WHERE course_id = ? ORDER BY position, id LIMIT 1", (course["id"],)
    ).fetchone()
    if first is None:
        return None
    record = {
        "id": course["id"],
        "code": course["code"],
        "title": course["title"],
        "acronyms": json.loads(first["course_json"]).get("acronyms", []),
    }
    ordered = {k: record[k] for k in content.COURSE_KEYS if k in record}
    return json.dumps(ordered, indent=2, ensure_ascii=False) + "\n"


def _plan(con: sqlite3.Connection) -> tuple[list[tuple[str, str]], int, list[str]]:
    """Every file the database calls for as (relative path, text), the lessons among them and the problems.

    Read in one transaction, so a write that lands meanwhile cannot leave a card in two lessons or in none.
    """
    started = not con.in_transaction
    if started:
        con.execute("BEGIN")
    try:
        files: list[tuple[str, str]] = []
        problems: list[str] = []
        lessons = 0
        for course in con.execute("SELECT id, code, title FROM courses ORDER BY id").fetchall():
            record = _course_record(con, course)
            if record is None:
                continue
            files.append((f"{course['id']}/{COURSE_RECORD}", record))
            for row in con.execute(
                "SELECT id FROM lessons WHERE course_id = ? ORDER BY position, id", (course["id"],)
            ).fetchall():
                lesson = row["id"]
                if lesson in RESERVED_LESSON_IDS:
                    taken = RESERVED_LESSON_IDS[lesson]
                    problems.append(
                        f"lesson `{course['id']}/{lesson}` was not exported: its file `{course['id']}/{lesson}.json` "
                        f"would be taken for `{taken}`, which cardinal reads differently; rename the lesson"
                    )
                    continue
                files.append((f"{course['id']}/{lesson}.json", catalog.export_text(con, course["id"], lesson)))
                lessons += 1
        return files, lessons, problems
    finally:
        if started:
            con.execute("ROLLBACK")


def _write_if_changed(directory: Path, rel: str, text: str) -> bool:
    """Write `text` to `directory/rel` unless the file already holds exactly it. True if it was written."""
    path = directory / rel
    data = text.encode("utf-8")
    try:
        if path.read_bytes() == data:
            return False
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise ExportError(f"cannot read {path}: {exc.strerror or exc}") from exc
    temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp.write_bytes(data)
        os.replace(temp, path)
    except OSError as exc:
        temp.unlink(missing_ok=True)
        raise ExportError(f"cannot write {path}: {exc.strerror or exc}") from exc
    return True


def export_all(con: sqlite3.Connection, directory: Path | str) -> ExportResult:
    """Write every lesson and course record that differs from what `directory` holds."""
    directory = Path(directory)
    if directory.exists() and not directory.is_dir():
        raise ExportError(f"{directory} is not a directory")
    with LOCK:
        files, lessons, problems = _plan(con)
        result = ExportResult(lessons=lessons, problems=problems)
        for rel, text in files:
            if _write_if_changed(directory, rel, text):
                result.written.append(rel)
            else:
                result.unchanged += 1
        committed = gitexport.commit_export(directory, dict(files))
        result.commit = committed.commit
        if committed.problem:
            result.problems.append(committed.problem)
    return result


def run_export(db: Database, directory: Path | str) -> ExportResult:
    """`export_all` on a connection of its own."""
    with db.connect() as con:
        return export_all(con, directory)


# -- the nightly schedule -----------------------------------------------------------------------

def next_run(now: datetime, at: time) -> datetime:
    """The first moment after `now` that the clock reads `at`."""
    due = now.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
    return due if due > now else due + timedelta(days=1)


class Nightly:
    """Runs `run` once a day at `at` (server local time) on a background thread.

    `tick` is the whole decision and takes the clock as an argument, so it can be tested without waiting.
    A run that was due while the computer slept happens once when it wakes, not once per missed night; a
    run that fails is logged, and the next one still happens.
    """

    def __init__(self, run: Callable[[], object], at: time, *, now: Callable[[], datetime] = datetime.now,
                 poll: float = 30.0):
        self._run, self._at, self._now, self._poll = run, at, now, poll
        self.due = next_run(now(), at)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def tick(self, now: datetime | None = None) -> bool:
        """Run if the time has come. True if it ran."""
        now = self._now() if now is None else now
        if now < self.due:
            return False
        self.due = next_run(now, self._at)
        try:
            self._run()
        except Exception as exc:  # the thread must outlive one bad night
            log.exception("the scheduled export failed (%s); the next one is due %s", exc, self.due)
        return True

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="cardinal-nightly-export", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.wait(self._poll):
            self.tick()

    def stop(self) -> None:
        self._stop.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout=60)


def nightly(db: Database, directory: Path | str, at: time, **options: Any) -> Nightly:
    """The nightly export of `db` into `directory`, logging what each run did."""

    def run() -> None:
        result = run_export(db, directory)
        log.info("export to %s: %d file(s) written, %d unchanged%s", directory, len(result.written), result.unchanged,
                 f", committed {result.commit}" if result.commit else "")
        for problem in result.problems:
            log.warning("%s", problem)

    return Nightly(run, at, **options)
