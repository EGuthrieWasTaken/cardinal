"""Files, courses and tool calls for the course-ingest tests."""

from __future__ import annotations

import hashlib
from typing import Any

from mcpkit import data_of, text_of, tool

COURSE = "a-course"


def sha(content: str) -> str:
    """The hash of a made-up file, by its content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def file(location: str, kind: str = "slides", content: str | None = None, **fields: Any) -> dict[str, Any]:
    """One entry for `ingest_files`. Files at different locations differ unless `content` says otherwise."""
    return {"location": location, "sha256": sha(location if content is None else content), "kind": kind, **fields}


def ok(result: Any) -> Any:
    assert not result.is_error, text_of(result)
    return data_of(result)


def new_course(db, course: str = COURSE, **settings: Any) -> dict[str, Any]:
    return ok(tool(db, "put_course", course=course, **{"title": "Applied Regression", "code": "STAT 512", **settings}))


def ingest(db, *files: dict[str, Any], course: str = COURSE) -> list[dict[str, Any]]:
    """What `ingest_files` reports for each file, in order."""
    return ok(tool(db, "ingest_files", course=course, files=list(files)))["files"]


def register_of(db, course: str = COURSE) -> list[dict[str, Any]]:
    """The course's register, as an agent reads it."""
    return ok(tool(db, "get_course_map", course=course))["sources"]


def topic(slug: str, *sources: tuple[str, Any], **fields: Any) -> dict[str, Any]:
    """One topic of a lecture for `put_course_map`, from (location, page) pairs."""
    return {"topic": slug, "sources": [{"location": loc, "page": page} for loc, page in sources], **fields}


def lecture(number: int, *topics: dict[str, Any], **fields: Any) -> dict[str, Any]:
    return {"number": number, "topics": list(topics), **fields}


def put_map(db, *lectures: dict[str, Any], course: str = COURSE) -> dict[str, Any]:
    return ok(tool(db, "put_course_map", course=course, lectures=list(lectures)))


def map_of(db, course: str = COURSE) -> dict[str, Any]:
    return ok(tool(db, "get_course_map", course=course))
