"""The register of a course's source files: where each one is, what it is and how much weight it carries.

Cardinal stores what an agent tells it about a file and never opens, fetches or copies the file. A
location is an opaque string that means something to the agent.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import date
from typing import Any

from . import naming
from .db import now
from .refusal import Refused, raise_all

KINDS = (
    "syllabus", "slides", "notes", "transcript", "homework", "solutions", "review-sheet", "code", "output", "data",
)
#: How much weight a file carries unless an agent says otherwise. Topics take theirs from their sources.
PRIORITIES = {"review-sheet": 50, "homework": 40, "slides": 30, "notes": 25, "transcript": 20}
EXAM_PRIORITY = 50
OTHER_PRIORITY = 10
MAX_PRIORITY = 100
#: A higher lecture number is a slip, such as a date in its place. The gap report counts up to the highest.
MAX_LECTURE = 500
_SHA256 = re.compile(r"[0-9a-f]{64}")


def date_problem(value: str) -> str | None:
    """What is wrong with a date an agent gave, or None if it is a real day written YYYY-MM-DD."""
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            date.fromisoformat(value)
            return None
    except ValueError:
        pass
    return f"`{value}` is not a date"


def _problems(index: int, entry: dict[str, Any]) -> list[Refused]:
    out: list[Refused] = []

    def bad(field: str, problem: str, fix: str) -> None:
        out.append(Refused(problem, field=f"files[{index}].{field}", fix=fix))

    if not entry["location"].strip():
        bad("location", "the location is empty", "say where you can find the file again: its path in your file store, or its URL")
    if not _SHA256.fullmatch(entry["sha256"].lower()):
        bad("sha256", f"`{entry['sha256']}` is not a SHA-256 hash", "send the hash of the file's bytes as 64 hexadecimal digits")
    if entry["kind"] not in KINDS:
        bad("kind", f"unknown kind of material `{entry['kind']}`", f"use one of: {', '.join(KINDS)}")
    if entry["lecture"] is not None and not 1 <= entry["lecture"] <= MAX_LECTURE:
        bad("lecture", f"there is no lecture {entry['lecture']}",
            f"number lectures from 1, up to {MAX_LECTURE}, or leave `lecture` out if it is not known")
    if entry["date"] is not None and (problem := date_problem(entry["date"])):
        bad("date", problem, "write the date as YYYY-MM-DD, or leave `date` out if it is not known")
    if entry["title"] is not None and not entry["title"].strip():
        bad("title", "the title is empty", "give the file's title, or leave `title` out")
    if entry["priority"] is not None and not 0 <= entry["priority"] <= MAX_PRIORITY:
        bad("priority", f"a priority cannot be {entry['priority']}",
            f"use a whole number from 0 to {MAX_PRIORITY}, or leave `priority` out for the default")
    return out


def priority_of(row: sqlite3.Row) -> int:
    """A file's priority: what an agent set, else the level of exam material, else its kind's default."""
    if row["priority"] is not None:
        return row["priority"]
    return EXAM_PRIORITY if row["exam_marked"] else PRIORITIES.get(row["kind"], OTHER_PRIORITY)


def register(con: sqlite3.Connection, course_id: str) -> list[dict[str, Any]]:
    """Every file registered for the course, in the order they were registered, with the name its scheme gives it."""
    course = con.execute("SELECT id, code, title, naming_scheme FROM courses WHERE id = ?", (course_id,)).fetchone()
    out = []
    for row in con.execute("SELECT * FROM sources WHERE course_id = ? ORDER BY id", (course_id,)):
        name = naming.canonical_name(
            course["naming_scheme"] or naming.DEFAULT_SCHEME, course=course["code"] or course["id"],
            title=row["title"] or course["title"], kind=row["kind"], lecture=row["lecture"], location=row["location"],
        )
        out.append({**{k: row[k] for k in ("id", "location", "sha256", "kind", "lecture", "date", "title")},
                    "exam_marked": bool(row["exam_marked"]), "priority": priority_of(row),
                    "canonical_name": name, "follows_scheme": naming.file_name(row["location"]) == name})
    return out


def locations(con: sqlite3.Connection, course_id: str) -> dict[str, int]:
    """Every location that points at a registered file, with the file's id: where each is, and where each used to be.

    A location that one file left and another now has belongs to the one that is there now.
    """
    past = con.execute(
        "SELECT location, source_id FROM source_past_locations WHERE course_id = ? ORDER BY moved_at", (course_id,)
    )
    out = {r["location"]: r["source_id"] for r in past}
    out.update({r["location"]: r["id"] for r in con.execute("SELECT id, location FROM sources WHERE course_id = ?", (course_id,))})
    return out


def citation_problems(cited: dict[str, Any], known: dict[str, int], where: str) -> list[Refused]:
    """What is wrong with a place in a source, given as a `location` and a `page`; `known` is `locations` of the course."""
    out = []
    location, page = cited["location"], cited["page"]
    if location not in known:
        out.append(Refused(f"`{location}` is not in the course's register", field=f"{where}.location",
                           fix="register the file with `ingest_files` first, or use a location that `get_course_map` lists"))
    if isinstance(page, str) and not page.strip():
        out.append(Refused("the page is empty", field=f"{where}.page", fix="give the page, slide or timestamp in the file"))
    if isinstance(page, int) and page < 0:
        out.append(Refused(f"there is no page {page}", field=f"{where}.page", fix="give the page, slide or timestamp in the file"))
    return out


def _cards_citing(con: sqlite3.Connection, course_id: str, location: str) -> list[str]:
    """The cards that cite a location, as last saved or as learners see them."""
    found = {}
    for table in ("cards", "learner_cards"):
        for row in con.execute(f"SELECT id, data FROM {table} WHERE course_id = ? ORDER BY lesson_id, chapter_id, position", (course_id,)):
            cited = json.loads(row["data"]).get("sources")
            if any(isinstance(c, dict) and c.get("location") == location for c in (cited if isinstance(cited, list) else [])):
                found[row["id"]] = True
    return list(found)


def _repointed(con: sqlite3.Connection, course_id: str, location: str, owner: int | None, source_id: int) -> str | None:
    """What to say when a location that `owner` left behind has come to stand for another file, if any card cites it.

    A card holds only a location, so its citation goes to the new file. The map and the notation hold the file itself.
    """
    if owner is None or owner == source_id:
        return None
    cards = _cards_citing(con, course_id, location)
    if not cards:
        return None
    now_at = con.execute("SELECT location FROM sources WHERE id = ?", (owner,)).fetchone()["location"]
    return (
        f"`{location}` used to be the location of source {owner}, which is now at `{now_at}`, and these cards cite it: "
        f"{', '.join(f'`{c}`' for c in cards)}. They now cite this file; if they mean the other one, change their "
        f"`sources` to `{now_at}` with `update_card`"
    )


def ingest(con: sqlite3.Connection, course_id: str, files: list[dict[str, Any]], *, client: str) -> list[dict[str, Any]]:
    """Register files and say what became of each, in order.

    A file is known by its hash. A known hash is never registered again: from another location it is a
    `duplicate` and nothing changes, unless the agent says the file `moved`; from the entry's own location
    it describes the entry anew (`updated`, or `duplicate` if it says nothing new). A new hash at a
    registered location is a new version of that file (`replaced`), and so is a known file that the agent
    says `replaces` the one registered there. Every field of the call is checked before anything is
    stored, and the caller's transaction undoes a call that is refused later.
    """
    if not files:
        raise Refused("no files were given", field="files", fix="pass at least one file")
    raise_all([p for i, entry in enumerate(files) for p in _problems(i, entry)])
    merged: dict[int, int] = {}
    done = [_ingest_one(con, course_id, i, {**e, "sha256": e["sha256"].lower()}, merged, client) for i, e in enumerate(files)]
    held = {e["id"]: e for e in register(con, course_id)}
    out = []
    for entry, (status, source_id, note) in zip(files, done):
        while source_id in merged:
            source_id = merged[source_id]
        source = held[source_id]
        notes = [note] if note else []
        twins = [str(e["id"]) for e in held.values() if e["canonical_name"] == source["canonical_name"] and e["id"] != source_id]
        if twins:
            notes.append(f"its canonical name is also that of source {', '.join(twins)}; give one of them its own `title`")
        out.append({"location": entry["location"], "status": status, "source": source, **({"note": ". ".join(notes)} if notes else {})})
    return out


_CHANGED = "the file at this location has changed since it was registered; check that the pages cards cite in it are still right"


def _ingest_one(
    con: sqlite3.Connection, course_id: str, index: int, entry: dict[str, Any], merged: dict[int, int], client: str
) -> tuple[str, int, str | None]:
    """Store one checked file; returns what became of it, the register entry's id and anything the agent should know.

    `merged` is told which entry went into which, for the files of the call that were already stored.
    """
    known = con.execute(
        "SELECT * FROM sources WHERE course_id = ? AND sha256 = ?", (course_id, entry["sha256"])
    ).fetchone()
    at_location = con.execute(
        "SELECT * FROM sources WHERE course_id = ? AND location = ?", (course_id, entry["location"])
    ).fetchone()
    owner = locations(con, course_id).get(entry["location"])
    if known is None and at_location is None:
        source_id = _insert(con, course_id, entry, client)
        return "registered", source_id, _repointed(con, course_id, entry["location"], owner, source_id)
    if known is None:
        _describe(con, at_location, entry)
        con.execute("UPDATE sources SET sha256 = ? WHERE id = ?", (entry["sha256"], at_location["id"]))
        return "replaced", at_location["id"], _CHANGED
    if at_location is not None and at_location["id"] == known["id"]:
        return ("updated" if _describe(con, known, entry) else "duplicate"), known["id"], None
    if at_location is not None and entry["replaces"]:
        _take_over(con, course_id, known, at_location, entry)
        merged[known["id"]] = at_location["id"]
        return "replaced", at_location["id"], _CHANGED
    if not entry["moved"]:
        return "duplicate", known["id"], (
            f"this file is already registered, at `{known['location']}`, and the register is unchanged; if this is where "
            "you moved it, ingest it again with `moved` set to true"
        )
    if at_location is not None:
        raise Refused(
            f"another file is registered at `{entry['location']}` (source {at_location['id']})",
            field=f"files[{index}].location",
            fix="if you saved this file over that one, ingest it again with `replaces` set to true; otherwise move that file "
                "somewhere else first and ingest it with `moved`, or give this one another location",
        )
    con.execute(
        "INSERT OR REPLACE INTO source_past_locations (course_id, location, source_id, moved_at) VALUES (?, ?, ?, ?)",
        (course_id, known["location"], known["id"], now()),
    )
    con.execute("UPDATE sources SET location = ? WHERE id = ?", (entry["location"], known["id"]))
    _describe(con, known, entry)
    return "moved", known["id"], _repointed(con, course_id, entry["location"], owner, known["id"])


def _take_over(con: sqlite3.Connection, course_id: str, new: sqlite3.Row, old: sqlite3.Row, entry: dict[str, Any]) -> None:
    """Make the registered file `new` the new version of `old`, which it was saved over: one entry is left, the old one.

    That entry keeps its id and location, so what cites it now cites the new version. It gets the new file's hash,
    everything that cited that file and the locations it had, and is described by what was sent (`entry`), then by what
    the register knew about the new file, then by what it knew about the old one.
    """
    for table in ("topic_sources", "topic_remarks", "notation"):
        con.execute(f"UPDATE {table} SET source_id = ? WHERE source_id = ?", (old["id"], new["id"]))
    con.execute("UPDATE OR REPLACE source_past_locations SET source_id = ? WHERE source_id = ?", (old["id"], new["id"]))
    con.execute(
        "INSERT OR REPLACE INTO source_past_locations (course_id, location, source_id, moved_at) VALUES (?, ?, ?, ?)",
        (course_id, new["location"], old["id"], now()),
    )
    con.execute("DELETE FROM sources WHERE id = ?", (new["id"],))
    con.execute("UPDATE sources SET sha256 = ? WHERE id = ?", (new["sha256"], old["id"]))
    # Not being marked as exam material is the default and says nothing, so it does not undo a mark.
    said = {**new, "exam_marked": new["exam_marked"] or None}
    _describe(con, old, {k: said[k] if entry[k] is None else entry[k] for k in _TOLD})


def _insert(con: sqlite3.Connection, course_id: str, entry: dict[str, Any], client: str) -> int:
    return con.execute(
        "INSERT INTO sources (course_id, location, sha256, kind, lecture, date, title, exam_marked, priority, "
        "registered_at, client) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (course_id, entry["location"], entry["sha256"], entry["kind"], entry["lecture"], entry["date"], entry["title"],
         bool(entry["exam_marked"]), entry["priority"], now(), client),
    ).lastrowid


#: What an agent tells the register about a file, besides its location and hash.
_TOLD = ("kind", "lecture", "date", "title", "exam_marked", "priority")


def _describe(con: sqlite3.Connection, row: sqlite3.Row, entry: dict[str, Any]) -> bool:
    """Bring what the register says about a file up to date with what was sent; what was left out is kept."""
    changes = {k: entry[k] for k in _TOLD if entry[k] is not None and entry[k] != row[k]}
    if changes:
        con.execute(f"UPDATE sources SET {', '.join(f'{k} = ?' for k in changes)} WHERE id = ?", (*changes.values(), row["id"]))
    return bool(changes)
