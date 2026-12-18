"""Changes to a card that need validation: rolling a card back, and what learners are shown after it.

`revisions` stores what it is given and never judges it. Here content is checked first, in the
context of its lesson (some rules look at the whole lesson), and a card is only published if it
passes. What fails is stored as a draft and the findings come back, so learners never see it.
"""

from __future__ import annotations

import copy
import json
import re
import sqlite3
from dataclasses import dataclass
from typing import Any

from ..jsonpatch import merge
from ..validation.findings import ERROR, Finding
from ..validation.gate import publish_card
from ..validation.runner import validate_lesson
from ..validation.textfields import card_text_fields
from . import catalog, revisions
from .cards import card_types, is_slug
from .lookup import own_card
from .refusal import Refused
from .revisions import Place, RevisionError


@dataclass(frozen=True)
class Outcome:
    """What a change did to one card."""

    card: str
    rev: int
    published: bool
    findings: tuple[Finding, ...]


def judge(
    con: sqlite3.Connection, course_id: str, lesson_id: str, chapter_id: str, position: int | None, card: dict[str, Any]
) -> tuple[str, tuple[Finding, ...]]:
    """The status `card` may be stored with, and its findings, if it were put in the lesson as a draft.

    A card that asks to be published gets `published` only if validation finds no error; anything else
    is a draft. `position` is where it goes in the chapter, or None to replace the card of that id.
    """
    doc = catalog.export_lesson(con, course_id, lesson_id)
    assert doc is not None
    draft = {**card, "status": "draft"}
    for chapter in doc["chapters"]:
        if chapter["id"] != chapter_id:
            continue
        here = [i for i, c in enumerate(chapter["cards"]) if c["id"] == card["id"]]
        if here and position is None:
            chapter["cards"][here[0]] = draft
        else:
            chapter["cards"].insert(len(chapter["cards"]) if position is None else position, draft)
    result = publish_card(doc, card["id"])
    wants = card.get("status") == "published"
    return ("published" if wants and result.published else "draft"), tuple(result.findings)


def rollback(
    con: sqlite3.Connection, course_id: str, card_id: str, rev: int | None, *, client: str
) -> Outcome:
    """Write an earlier revision's content as the card's newest revision. History is never rewritten.

    A card still in its lesson keeps its place and gets back the content (`rollback`). A deleted card
    goes back into the chapter and position it left (`restore`), so its attempts count again. With no
    `rev`, a card goes back to its newest revision whose content differs from now, and a deleted card
    to what it was when deleted. The old content is published again only if it was published and
    passes validation today.
    """
    revs = revisions.history(con, course_id, card_id)  # newest first; raises for an unknown card
    newest = revs[0]
    deleted = newest["deleted"]
    row = None if deleted else con.execute(
        "SELECT * FROM cards WHERE course_id = ? AND id = ?", (course_id, card_id)
    ).fetchone()
    current = None if row is None else json.loads(row["data"])

    def content_of(n: int) -> dict[str, Any]:
        return json.loads(revisions.get(con, course_id, card_id, n)["content_json"])

    if rev is None:
        if deleted:
            rev = newest["rev"]
        else:
            rev = next((r["rev"] for r in revs if content_of(r["rev"]) != current), None)
            if rev is None:
                raise RevisionError(
                    "there is no earlier revision to roll back to; every revision says what the card says now",
                    fix="the card has only ever had this content",
                )
    target = revisions.get(con, course_id, card_id, rev)
    if target is None:
        raise RevisionError(
            f"there is no revision {rev}; the card has revisions 1 to {newest['rev']}",
            fix="call `get_card_history` to see them",
        )
    old = content_of(rev)
    if current is not None and old == current:
        raise RevisionError(
            f"revision {rev} says what the card says now, so there is nothing to roll back",
            fix="pick an earlier revision from `get_card_history`",
        )
    if deleted:
        place = Place(newest["lesson"], newest["chapter"], newest["position"])
        _check_place(con, course_id, card_id, place)
        op = "restore"
    else:
        place = Place(row["lesson_id"], row["chapter_id"], row["position"])
        op = "rollback"
    status, findings = judge(con, course_id, place.lesson, place.chapter, place.position if deleted else None, old)
    if deleted:
        place = _make_room(con, course_id, place)
    new = revisions.store_card(con, course_id, {**old, "status": status}, place, op=op, client=client)
    return Outcome(card_id, new, status == "published", findings)


def _check_place(con: sqlite3.Connection, course_id: str, card_id: str, place: Place) -> None:
    if con.execute("SELECT 1 FROM lessons WHERE course_id = ? AND id = ?", (course_id, place.lesson)).fetchone() is None:
        raise RevisionError(
            f"it was in lesson `{place.lesson}`, which does not exist now",
            fix=f"create lesson `{place.lesson}` with `put_lesson`, with chapter `{place.chapter}`, then restore the card",
        )
    if con.execute(
        "SELECT 1 FROM chapters WHERE course_id = ? AND lesson_id = ? AND id = ?", (course_id, place.lesson, place.chapter)
    ).fetchone() is None:
        raise RevisionError(
            f"it was in chapter `{place.chapter}` of lesson `{place.lesson}`, which does not exist now",
            fix=f"add chapter `{place.chapter}` to the lesson with `put_lesson`, then restore the card",
        )


def _make_room(con: sqlite3.Connection, course_id: str, place: Place, count: int = 1) -> Place:
    """Open `count` slots at `place` (or at the end of the chapter if it has fewer cards) and return the first."""
    held = con.execute(
        "SELECT COUNT(*) FROM cards WHERE course_id = ? AND lesson_id = ? AND chapter_id = ?",
        (course_id, place.lesson, place.chapter),
    ).fetchone()[0]
    position = min(place.position, held)
    con.execute(
        "UPDATE cards SET position = position + ? WHERE course_id = ? AND lesson_id = ? AND chapter_id = ? AND position >= ?",
        (count, course_id, place.lesson, place.chapter, position),
    )
    return Place(place.lesson, place.chapter, position)


def _course_block(con: sqlite3.Connection, course_id: str) -> dict[str, Any] | None:
    """The course record the lessons of an existing course carry, or None if there is no such course."""
    if con.execute("SELECT 1 FROM courses WHERE id = ?", (course_id,)).fetchone() is None:
        return None
    first = con.execute(
        "SELECT id FROM lessons WHERE course_id = ? ORDER BY position, id LIMIT 1", (course_id,)
    ).fetchone()
    doc = catalog.export_lesson(con, course_id, first["id"])
    assert doc is not None
    return doc["course"]


def put_lesson(
    con: sqlite3.Connection,
    course_id: str,
    lesson_id: str,
    *,
    title: str | None,
    chapters: list[dict[str, str]] | None,
    course_title: str | None,
    course_code: str | None,
    client: str,
) -> tuple[bool, dict[str, Any]]:
    """Create a lesson, or change an existing lesson's title and chapters, without touching its cards.

    `chapters` is the whole list wanted: chapter ids and titles, in order. A chapter that is kept keeps
    its cards; one that is left out may only go if it holds none. A new lesson needs a title and a
    chapter, and in a new course also `course_title`. Returns (created, the lesson's outline).
    """
    where = f"lesson `{course_id}/{lesson_id}`"
    doc = catalog.export_lesson(con, course_id, lesson_id)
    course = _course_block(con, course_id)
    created = doc is None
    if course is None:
        if not course_title:
            raise Refused(
                "there is no such course, and a new course needs a title",
                where=f"course `{course_id}`",
                field="course_title",
                fix="pass `course_title` (and `course_code`, if it has one) to create the course with this lesson, "
                    "or check the course id with `list_courses`",
            )
        course = {"id": course_id, "title": course_title, "acronyms": []}
        if course_code:
            course["code"] = course_code
    else:
        for field, given, held in (("course_title", course_title, course["title"]), ("course_code", course_code, course.get("code"))):
            if given is not None and given != held:
                raise Refused(
                    f"the course already exists, as `{held}`; a lesson call cannot rename it",
                    where=f"course `{course_id}`",
                    field=field,
                    fix=f"leave out `{field}` (it only applies when the call creates the course)",
                )
    if created:
        problems = []
        if not title:
            problems.append(Refused("a new lesson needs a title", where=where, field="title", fix="pass `title`"))
        if not chapters:
            problems.append(Refused(
                "a new lesson needs at least one chapter", where=where, field="chapters",
                fix="pass `chapters`: a list of {id, title}, in lesson order",
            ))
        if problems:
            raise Refused(problems[0].problem, where=where, field=problems[0].field, fix=problems[0].fix, also=tuple(problems[1:]))
        doc = {"schema_version": 1, "id": lesson_id, "title": title, "course": course, "chapters": []}
    elif title:
        doc["title"] = title
    problems: list[Refused] = []
    if chapters is not None:
        doc["chapters"], problems = _chapters(doc["chapters"], chapters, where)
    problems += [
        Refused(f.message, where=where, field=f.field, fix=f.fix)
        for f in validate_lesson(doc)
        if f.severity == ERROR and f.card_id is None
    ]
    if problems:
        raise Refused(problems[0].problem, where=where, field=problems[0].field, fix=problems[0].fix, also=tuple(problems[1:]))
    catalog.import_lesson(con, doc, client=client)
    return created, catalog.lesson_outline(con, course_id, lesson_id)


def _chapters(
    held: list[dict[str, Any]], wanted: list[dict[str, str]], where: str
) -> tuple[list[dict[str, Any]], list[Refused]]:
    """The chapters of a lesson after a change, `wanted` in order with the cards each holds now, and what is wrong.

    A chapter that is left out but holds cards stays in the result, so the rest can still be checked.
    """
    ids = [c["id"] for c in wanted]
    problems = [
        Refused(f"chapter id `{i}` is used more than once", where=where, field="chapters", fix="give every chapter its own id")
        for i in sorted({i for i in ids if ids.count(i) > 1})
    ]
    cards = {c["id"]: c["cards"] for c in held}
    out = [{"id": c["id"], "title": c["title"], "cards": cards.get(c["id"], [])} for c in wanted]
    for c in held:
        if c["id"] not in ids and c["cards"]:
            n = len(c["cards"])
            problems.append(Refused(
                f"chapter `{c['id']}` holds {n} card{'s' if n != 1 else ''} ({', '.join(x['id'] for x in c['cards'])}) "
                "and cannot be dropped",
                where=where, field="chapters",
                fix=f"keep chapter `{c['id']}` in the list, or first move its cards to another chapter with `move_card` "
                    "or remove them with `delete_card`",
            ))
    return out, problems


def _chapter_ids(con: sqlite3.Connection, course_id: str, lesson_id: str) -> list[str]:
    return [
        r["id"]
        for r in con.execute(
            "SELECT id FROM chapters WHERE course_id = ? AND lesson_id = ? ORDER BY position", (course_id, lesson_id)
        )
    ]


def _check_chapter(con: sqlite3.Connection, course_id: str, lesson_id: str, chapter_id: str) -> None:
    where = f"lesson `{course_id}/{lesson_id}`"
    _check_lesson(con, course_id, lesson_id)
    chapters = _chapter_ids(con, course_id, lesson_id)
    if chapter_id not in chapters:
        raise Refused(
            "no such chapter",
            where=f"chapter `{chapter_id}` of {where}",
            fix=f"the lesson has chapters {', '.join(f'`{c}`' for c in chapters)}; add another with `put_lesson`",
        )


def _problems_with_new_card(con: sqlite3.Connection, course_id: str, index: int, card: Any, used: set[str]) -> list[Refused]:
    if not isinstance(card, dict):
        return [Refused("a card must be a JSON object", where=f"cards[{index}]", fix="pass each card as an object with `id`, `type`, `title` and `body`")]
    card_id = card.get("id")
    if not is_slug(card_id):
        return [Refused(
            "the card needs an `id`: kebab-case letters and digits, at most 64 characters"
            + ("" if card_id is None else f" (got `{card_id}`)"),
            where=f"cards[{index}]", field="id", fix="give the card a short, lasting id such as `q-normal-tail`",
        )]
    problems: list[Refused] = []
    if card.get("type") not in card_types():
        problems.append(Refused(
            f"unknown card type `{card.get('type')}`" if "type" in card else "the card needs a `type`",
            card=card_id, field="type", fix=f"use one of: {', '.join(card_types())}",
        ))
    if card.get("status", "draft") != "draft":
        problems.append(Refused(
            f"a new card is a draft, so its status cannot be `{card.get('status')}`", card=card_id, field="status",
            fix="leave out `status` and publish the card with `publish` once it passes validation",
        ))
    if card_id in used:
        problems.append(Refused("this id is used twice in the call", card=card_id, field="id", fix="give every new card its own id"))
    used.add(card_id)
    owner = con.execute("SELECT lesson_id FROM cards WHERE course_id = ? AND id = ?", (course_id, card_id)).fetchone()
    if owner is not None:
        problems.append(Refused(
            f"a card with this id already exists, in lesson `{owner['lesson_id']}`", card=card_id, field="id",
            fix="change that card with `update_card`, or choose another id",
        ))
    else:
        try:
            revisions.require_unreserved(con, course_id, card_id)
        except RevisionError as err:
            problems.append(Refused(err.problem, card=card_id, field="id", fix=err.fix))
    return problems


def _raise_all(problems: list[Refused]) -> None:
    if problems:
        raise Refused(
            problems[0].problem, fix=problems[0].fix, card=problems[0].card, field=problems[0].field,
            where=problems[0].where, also=tuple(problems[1:]),
        )


def create_cards(
    con: sqlite3.Connection,
    course_id: str,
    lesson_id: str,
    chapter_id: str,
    cards: list[Any],
    position: int | None,
    *,
    client: str,
) -> tuple[list[str], list[Finding]]:
    """Add new draft cards to a chapter, at `position` (0 is first; None or past the end is last).

    Everything is checked before anything is written. The cards need a usable id and type, but a draft
    may otherwise be incomplete or wrong: validation findings come back with the ids and block only
    publishing. Returns the ids in order and the findings for the new cards.
    """
    _check_chapter(con, course_id, lesson_id, chapter_id)
    where = f"lesson `{course_id}/{lesson_id}`"
    if not cards:
        raise Refused("no cards were given", where=where, field="cards", fix="pass at least one card")
    if position is not None and position < 0:
        raise Refused(
            f"position {position} is before the first card", where=where, field="position",
            fix="use 0 for the start of the chapter, or leave `position` out to add at the end",
        )
    used: set[str] = set()
    _raise_all([p for i, card in enumerate(cards) for p in _problems_with_new_card(con, course_id, i, card, used)])
    first = _make_room(con, course_id, Place(lesson_id, chapter_id, position if position is not None else 10**9), len(cards))
    for i, card in enumerate(cards):
        revisions.store_card(
            con, course_id, {**card, "status": "draft"}, Place(lesson_id, chapter_id, first.position + i), op="create", client=client
        )
    ids = [card["id"] for card in cards]
    doc = catalog.export_lesson(con, course_id, lesson_id)
    return ids, [f for f in validate_lesson(doc) if f.card_id in ids]


def delete_card(con: sqlite3.Connection, course_id: str, card_id: str, *, client: str) -> int:
    """Take a card out of its lesson. Its revisions and the answers given to it stay, and its id stays reserved."""
    row = own_card(con, course_id, card_id)
    rev = revisions.drop_card(con, course_id, card_id, client=client)
    con.execute(
        "UPDATE cards SET position = position - 1 WHERE course_id = ? AND lesson_id = ? AND chapter_id = ? AND position > ?",
        (course_id, row["lesson_id"], row["chapter_id"], row["position"]),
    )
    return rev


def move_card(
    con: sqlite3.Connection, course_id: str, card_id: str, *, chapter: str | None, position: int | None, client: str
) -> dict[str, Any]:
    """Move a card to another place in its lesson: a position, a chapter (at the end unless `position` says), or both."""
    row = own_card(con, course_id, card_id)
    lesson_id = row["lesson_id"]
    if chapter is None and position is None:
        raise Refused("say where to move the card", card=card_id, fix="pass `chapter`, `position` or both")
    if position is not None and position < 0:
        raise Refused(f"position {position} is before the first card", card=card_id, field="position",
                      fix="use 0 for the start of the chapter, or leave `position` out to move to its end")
    target = chapter or row["chapter_id"]
    _check_chapter(con, course_id, lesson_id, target)
    others = con.execute(
        "SELECT COUNT(*) FROM cards WHERE course_id = ? AND lesson_id = ? AND chapter_id = ? AND id != ?",
        (course_id, lesson_id, target, card_id),
    ).fetchone()[0]
    new_position = others if position is None else min(position, others)
    if (target, new_position) == (row["chapter_id"], row["position"]):
        return {"card": card_id, "moved": False, "chapter": target, "position": new_position, "rev": row["latest_rev"]}
    con.execute(
        "UPDATE cards SET position = position - 1 WHERE course_id = ? AND lesson_id = ? AND chapter_id = ? AND position > ?",
        (course_id, lesson_id, row["chapter_id"], row["position"]),
    )
    con.execute(
        "UPDATE cards SET position = position + 1 WHERE course_id = ? AND lesson_id = ? AND chapter_id = ? AND position >= ? AND id != ?",
        (course_id, lesson_id, target, new_position, card_id),
    )
    rev = revisions.store_card(
        con, course_id, json.loads(row["data"]), Place(lesson_id, target, new_position), op="move", client=client
    )
    return {"card": card_id, "moved": True, "chapter": target, "position": new_position, "rev": rev}


@dataclass(frozen=True)
class Updated:
    card: str
    changed: bool
    rev: int
    status: str
    #: Learners are shown this revision of the card.
    published: bool
    #: Saved as a draft while learners keep seeing an older published revision.
    held_back: bool
    findings: tuple[Finding, ...]


_TEXT_PATH = re.compile(r"(?P<key>[a-z_]+)(?:\[(?P<i>\d+)\])?(?:\.(?P<sub>[a-z_]+))?")


def _set_text(card: dict[str, Any], field: str, value: str) -> None:
    m = _TEXT_PATH.fullmatch(field)
    key, i, sub = m.group("key"), m.group("i"), m.group("sub")
    if i is not None:
        card[key][int(i)][sub] = value
    elif sub:
        card[key][sub] = value
    else:
        card[key] = value


def _clip(text: str, n: int = 60) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _replace_text(card: dict[str, Any], card_id: str, replacements: list[dict[str, str]]) -> list[Refused]:
    """Apply each replacement in turn to `card`; returns the problems (the card is only partly changed then)."""
    problems: list[Refused] = []
    for r in replacements:
        field, old, new = r["field"], r["old"], r["new"]
        fields = dict(card_text_fields(card))
        if field not in fields:
            problems.append(Refused(
                f"`{field}` is not a text field of this card", card=card_id, field=field,
                fix=f"the text fields of this card are {', '.join(f'`{f}`' for f in fields)}",
            ))
        elif not old:
            problems.append(Refused("`old` is empty", card=card_id, field=field, fix="give the exact text to replace"))
        else:
            n = fields[field].count(old)
            if n == 0:
                problems.append(Refused(
                    f"the text `{_clip(old)}` does not appear in the field", card=card_id, field=field,
                    fix="copy the exact text, spacing and punctuation included, from `get_card`",
                ))
            elif n > 1:
                problems.append(Refused(
                    f"the text `{_clip(old)}` is not unique: it appears {n} times", card=card_id, field=field,
                    fix="include more of the text around it in `old`, so that it appears exactly once",
                ))
            else:
                _set_text(card, field, fields[field].replace(old, new, 1))
    return problems


def update_card(
    con: sqlite3.Connection,
    course_id: str,
    card_id: str,
    *,
    set_: dict[str, Any] | None,
    replace: list[dict[str, str]] | None,
    client: str,
) -> Updated:
    """Change a card with a merge patch (`set_`) and then unique-text replacements, in one revision.

    A card learners can see is checked in the same call: if it passes validation it is published
    again at once, and if not the edit is saved as a draft while learners keep the last published
    revision. A card nobody has published stays a draft.
    """
    row = own_card(con, course_id, card_id)
    if not set_ and not replace:
        raise Refused("nothing to change", card=card_id, fix="pass `set` (fields to change) or `replace` (text to swap)")
    current = json.loads(row["data"])
    problems = [
        Refused(f"`{key}` cannot be set by hand", card=card_id, field=key,
                fix="the id never changes" if key == "id" else "leave it out: a card is published by validation or by `publish`")
        for key in ("id", "status")
        if key in (set_ or {}) and set_[key] != current.get(key)
    ]
    new = merge(current, {k: v for k, v in (set_ or {}).items() if k not in ("id", "status")}) if set_ else copy.deepcopy(current)
    problems += _replace_text(new, card_id, replace or [])
    _raise_all(problems)
    place = Place(row["lesson_id"], row["chapter_id"], row["position"])
    live = row["published_rev"] is not None
    wish = {**new, "status": "published" if live else "draft"}
    if new == current:
        _status, findings = judge(con, course_id, place.lesson, place.chapter, None, wish)
        return Updated(card_id, False, row["latest_rev"], row["status"], row["status"] == "published",
                       live and row["status"] != "published", findings)
    status, findings = judge(con, course_id, place.lesson, place.chapter, None, wish)
    rev = revisions.store_card(con, course_id, {**new, "status": status}, place, op="update", client=client)
    return Updated(card_id, True, rev, status, status == "published", live and status != "published", findings)


@dataclass(frozen=True)
class Published:
    published: list[str]
    #: (card id, its errors) for each card that has an error and so was not published.
    held_back: list[tuple[str, list[Finding]]]
    #: Cards in scope that were already published.
    unchanged: list[str]
    warnings: list[Finding]


def _lesson_ids(con: sqlite3.Connection, course_id: str, lesson_id: str, chapter_id: str | None) -> list[str]:
    """The card ids of a lesson, or of one of its chapters, in order."""
    if chapter_id is None:
        _check_lesson(con, course_id, lesson_id)
    else:
        _check_chapter(con, course_id, lesson_id, chapter_id)
    where, args = ("", ())
    if chapter_id is not None:
        where, args = (" AND c.chapter_id = ?", (chapter_id,))
    return [
        r["id"]
        for r in con.execute(
            "SELECT c.id FROM cards c JOIN chapters h ON h.course_id = c.course_id AND h.lesson_id = c.lesson_id AND h.id = c.chapter_id "
            f"WHERE c.course_id = ? AND c.lesson_id = ?{where} ORDER BY h.position, c.position",
            (course_id, lesson_id, *args),
        )
    ]


def _check_lesson(con: sqlite3.Connection, course_id: str, lesson_id: str) -> None:
    if con.execute("SELECT 1 FROM lessons WHERE course_id = ? AND id = ?", (course_id, lesson_id)).fetchone() is None:
        raise Refused(
            "no such lesson", where=f"lesson `{course_id}/{lesson_id}`",
            fix="call `get_course` for the lesson ids, or create it with `put_lesson`",
        )


def _findings_by_card(con: sqlite3.Connection, course_id: str, lesson_id: str) -> tuple[dict[str, list[Finding]], list[Finding]]:
    """Every finding for a lesson as last saved: by card id, and those about the lesson itself."""
    doc = catalog.export_lesson(con, course_id, lesson_id)
    by_card: dict[str, list[Finding]] = {}
    lesson_level: list[Finding] = []
    for f in validate_lesson(doc):
        if f.card_id is None:
            lesson_level.append(f)
        else:
            by_card.setdefault(f.card_id, []).append(f)
    return by_card, lesson_level


def validate(
    con: sqlite3.Connection, course_id: str, *, card: str | None, lesson: str | None, chapter: str | None
) -> dict[str, Any]:
    """Validation findings for a card, a chapter or a lesson, as last saved (drafts and published cards alike)."""
    if card is not None and (lesson is not None or chapter is not None):
        raise Refused("give a card, or a lesson (with a chapter if you like), not both", fix="drop `lesson` and `chapter`, or drop `card`")
    if card is None and lesson is None:
        raise Refused(
            "say what to validate" + (": `chapter` needs `lesson` too" if chapter is not None else ""),
            fix="pass `card`, or `lesson` (and `chapter` for one chapter of it)",
        )
    if card is not None:
        row = own_card(con, course_id, card)
        lesson, ids, scope = row["lesson_id"], [card], {"card": card}
    else:
        ids = _lesson_ids(con, course_id, lesson, chapter)
        scope = {"lesson": lesson} if chapter is None else {"lesson": lesson, "chapter": chapter}
    by_card, lesson_level = _findings_by_card(con, course_id, lesson)
    findings = [f for i in ids for f in by_card.get(i, [])]
    if card is None and chapter is None:
        findings = lesson_level + findings
    errors = sum(f.severity == ERROR for f in findings)
    return {
        "scope": scope,
        "ok": errors == 0,
        "errors": errors,
        "warnings": len(findings) - errors,
        "findings": [f.to_dict() for f in findings],
    }


def publish(
    con: sqlite3.Connection,
    course_id: str,
    *,
    cards: list[str] | None,
    lesson: str | None,
    chapter: str | None,
    client: str,
) -> Published:
    """Publish the drafts in scope that have no validation errors; report the ones that do.

    The scope is the named `cards`, or every card of a lesson or of one chapter. A card with errors is
    left as it is, so learners keep whatever they were shown. Warnings never hold a card back.
    """
    if cards is not None and (lesson is not None or chapter is not None):
        raise Refused("give `cards`, or a lesson (with a chapter if you like), not both", fix="drop `lesson` and `chapter`, or drop `cards`")
    if cards is None and lesson is None:
        raise Refused(
            "say what to publish" + (": `chapter` needs `lesson` too" if chapter is not None else ""),
            fix="pass `cards` (a list of ids), or `lesson` (and `chapter` for one chapter of it)",
        )
    if cards is not None:
        if not cards:
            raise Refused("`cards` is empty", field="cards", fix="name the cards to publish, or publish a whole lesson or chapter")
        ids = list(dict.fromkeys(cards))
        problems: list[Refused] = []
        rows = {}
        for card_id in ids:
            try:
                rows[card_id] = own_card(con, course_id, card_id)
            except Refused as err:
                problems.append(err)
        _raise_all(problems)
    else:
        ids = _lesson_ids(con, course_id, lesson, chapter)
        rows = {i: con.execute("SELECT * FROM cards WHERE course_id = ? AND id = ?", (course_id, i)).fetchone() for i in ids}
    findings: dict[str, dict[str, list[Finding]]] = {}
    for lesson_id in dict.fromkeys(r["lesson_id"] for r in rows.values()):
        findings[lesson_id] = _findings_by_card(con, course_id, lesson_id)[0]
    done = Published([], [], [], [])
    for card_id in ids:
        row = rows[card_id]
        mine = findings[row["lesson_id"]].get(card_id, [])
        if row["status"] == "published":
            done.unchanged.append(card_id)
            continue
        errors = [f for f in mine if f.severity == ERROR]
        if errors:
            done.held_back.append((card_id, errors))
            continue
        revisions.store_card(
            con, course_id, {**json.loads(row["data"]), "status": "published"},
            Place(row["lesson_id"], row["chapter_id"], row["position"]), op="publish", client=client,
        )
        done.published.append(card_id)
        done.warnings.extend(f for f in mine if f.severity != ERROR)
    return done
