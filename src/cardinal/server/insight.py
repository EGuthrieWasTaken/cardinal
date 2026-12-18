"""What the learner has done, shaped for an agent: progress, mistakes and review sets.

Everything here reads. The player and the learner API write attempts and views; an agent only looks,
to decide what to write next. Attempts are never edited, so each is shown as it was recorded, marked
`before_reset` when the learner has since reset it away and `stale` when the card's answer key has
changed since.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from typing import Any

from .refusal import Refused

STAMP = "%Y-%m-%dT%H:%M:%S.%fZ"
DEFAULT_LIMIT = 100
MAX_LIMIT = 1000
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_LAST_MOMENT = timedelta(days=1) - timedelta(microseconds=1)
_FORMATS = "YYYY-MM-DD (the whole day, UTC) or an ISO 8601 timestamp such as 2026-12-10T09:30:00Z"


def _stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime(STAMP)


def _moment(value: str, field: str, *, end: bool) -> str:
    """A stored-format timestamp for a date or timestamp. A bare date means its whole UTC day: the start, or the end if `end`."""
    text = value.strip()
    try:
        if _DATE.fullmatch(text):
            day = datetime.combine(date.fromisoformat(text), datetime.min.time(), tzinfo=timezone.utc)
            return _stamp(day + _LAST_MOMENT if end else day)
        moment = datetime.fromisoformat(text)
    except ValueError:
        raise Refused(f"`{field}` is not a date or timestamp: {value!r}", field=field, fix=f"use {_FORMATS}") from None
    return _stamp(moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc))


def _range(since: str | None, until: str | None, days: int | None, now: datetime) -> tuple[str | None, str | None]:
    """The first and last moment (inclusive, in stored form) a request covers; None is open."""
    if days is not None:
        if since is not None:
            raise Refused("`days` and `since` both set where the range starts", field="days", fix="pass one of them")
        if isinstance(days, bool) or days < 1:
            raise Refused("`days` must be at least 1", field="days", fix="pass a whole number of days, such as 7")
    first = _stamp(now - timedelta(days=days)) if days is not None else None
    if since is not None:
        first = _moment(since, "since", end=False)
    last = _moment(until, "until", end=True) if until is not None else None
    if first and last and last < first:
        raise Refused("`until` is before `since`", field="until", fix="swap them, or widen the range")
    return first, last


def _limit(limit: int) -> int:
    if isinstance(limit, bool) or not 1 <= limit <= MAX_LIMIT:
        raise Refused(f"`limit` must be between 1 and {MAX_LIMIT}", field="limit", fix=f"pass a number from 1 to {MAX_LIMIT}")
    return limit


def _check_scope(con: sqlite3.Connection, course: str | None, lesson: str | None) -> None:
    if lesson is not None and course is None:
        raise Refused("`lesson` needs a `course`", field="lesson", fix="also pass `course`; lesson ids repeat between courses")
    if lesson is not None and con.execute(
        "SELECT 1 FROM lessons WHERE course_id = ? AND id = ?", (course, lesson)
    ).fetchone() is None:
        raise Refused("no such lesson", where=f"lesson `{lesson}`", fix="call `get_course` for the lesson ids")


# -- shared lookups -------------------------------------------------------------------------

class _Cards:
    """How the cards named by attempts and views look now: the title and answer key learners are shown."""

    def __init__(self, con: sqlite3.Connection, course: str | None):
        where, args = ("WHERE course_id = ?", (course,)) if course else ("", ())
        self.learner = {
            (r["course_id"], r["id"]): r
            for r in con.execute(f"SELECT course_id, id, fingerprint, data FROM learner_cards {where}", args)
        }
        self.working = {
            (r["course_id"], r["id"]): r["data"]
            for r in con.execute(f"SELECT course_id, id, data FROM cards {where}", args)
        }
        self.resets: dict[tuple[str, str], str] = {
            (r["course_id"], r["card_id"]): r["at"]
            for r in con.execute(f"SELECT course_id, card_id, MAX(at) AS at FROM reset_cards {where} GROUP BY course_id, card_id", args)
        }

    def _content(self, course: str, card: str, seen_as: dict | None) -> dict:
        """The card as it is now (as learners see it, else as authored), else the revision the learner answered."""
        found = self.learner.get((course, card))
        raw = found["data"] if found else self.working.get((course, card))
        return (_json(raw) if raw else seen_as) or {}

    def title(self, course: str, card: str, seen_as: dict | None = None) -> str | None:
        title = self._content(course, card, seen_as).get("title")
        return title if isinstance(title, str) else None

    def tags(self, course: str, card: str, seen_as: dict | None = None) -> list[str]:
        value = self._content(course, card, seen_as).get("tags")
        return [t for t in value if isinstance(t, str)] if isinstance(value, list) else []

    def fingerprint(self, course: str, card: str) -> str | None:
        found = self.learner.get((course, card))
        return found["fingerprint"] if found else None


def _json(text: str | None) -> dict | None:
    try:
        value = json.loads(text) if text else None
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def _answer(attempt: sqlite3.Row, content: dict | None) -> dict[str, Any]:
    """What the learner answered, with the option's text when the revision they answered is known."""
    if attempt["answer_index"] is None:
        return {"value": attempt["answer_number"], "raw": attempt["answer_raw"]}
    index = attempt["answer_index"]
    out: dict[str, Any] = {"choice": index}
    options = (content or {}).get("options")
    if isinstance(options, list) and 0 <= index < len(options) and isinstance(options[index], dict):
        text = options[index].get("text")
        if isinstance(text, str):
            out["text"] = text
    return out


_EFFECTIVE_LESSON = "COALESCE(c.lesson_id, {t}.lesson_id)"
# Attempts with the card as it is now (`c`) and the revision the learner answered (`r`, null if none holds it).
_FROM_ATTEMPTS = (
    "FROM attempts a LEFT JOIN cards c ON c.course_id = a.course_id AND c.id = a.card_id "
    "LEFT JOIN card_revisions r ON r.course_id = a.course_id AND r.card_id = a.card_id AND r.rev = a.rev"
)
#: Tags that say how a card is laid out, not what it is about.
LAYOUT_TAGS = frozenset({"quiz"})
DEFAULT_CARDS = 20


def _scope_sql(table: str, course: str | None, lesson: str | None, first: str | None, last: str | None) -> tuple[str, list]:
    """WHERE clauses for attempts (`a`) or views (`s`). A card counts with the lesson it is in now, else the one it was in."""
    where: list[str] = []
    args: list = []
    if course is not None:
        where.append(f"{table}.course_id = ?")
        args.append(course)
    if lesson is not None:
        where.append(f"{_EFFECTIVE_LESSON.format(t=table)} = ?")
        args.append(lesson)
    if first is not None:
        where.append(f"{table}.at >= ?")
        args.append(first)
    if last is not None:
        where.append(f"{table}.at <= ?")
        args.append(last)
    return (" AND ".join(where) or "1"), args


# -- progress -------------------------------------------------------------------------------

def progress(
    con: sqlite3.Connection,
    *,
    course: str | None = None,
    lesson: str | None = None,
    since: str | None = None,
    until: str | None = None,
    days: int | None = None,
    limit: int = DEFAULT_LIMIT,
    now: datetime | None = None,
) -> dict[str, Any]:
    """The cards seen and the answers given, newest first, within the course, lesson and dates asked for."""
    _check_scope(con, course, lesson)
    first, last = _range(since, until, days, now or datetime.now(timezone.utc))
    limit = _limit(limit)
    cards = _Cards(con, course)

    a_where, a_args = _scope_sql("a", course, lesson, first, last)
    s_where, s_args = _scope_sql("s", course, lesson, first, last)
    from_attempts = _FROM_ATTEMPTS
    from_seen = "FROM seen s LEFT JOIN cards c ON c.course_id = s.course_id AND c.id = s.card_id"

    def count(sql: str, args: list) -> int:
        return con.execute(f"SELECT COUNT(*) {sql}", args).fetchone()[0]

    def attempts(correct: bool) -> list[dict[str, Any]]:
        rows = con.execute(
            f"SELECT a.*, {_EFFECTIVE_LESSON.format(t='a')} AS lesson_now, r.content_json AS seen_as {from_attempts} "
            f"WHERE {a_where} AND a.correct = ? ORDER BY a.at DESC, a.id DESC LIMIT ?",
            [*a_args, int(correct), limit],
        ).fetchall()
        out = []
        for a in rows:
            key = (a["course_id"], a["card_id"])
            current = cards.fingerprint(*key)
            reset = cards.resets.get(key)
            content = _json(a["seen_as"])
            entry: dict[str, Any] = {
                "course": a["course_id"],
                "lesson": a["lesson_now"],
                "card": a["card_id"],
                "title": cards.title(*key, seen_as=content),
                "mode": a["mode"],
                "at": a["at"],
                "answer": _answer(a, content),
            }
            if a["misconception"]:
                entry["misconception"] = a["misconception"]
            entry["before_reset"] = reset is not None and reset > a["at"]
            entry["stale"] = current is not None and current != a["fingerprint"]
            out.append(entry)
        return out

    correct_sql, wrong_sql = f"{from_attempts} WHERE {a_where} AND a.correct = 1", f"{from_attempts} WHERE {a_where} AND a.correct = 0"
    totals = {
        "seen": count(f"{from_seen} WHERE {s_where}", s_args),
        "correct": count(correct_sql, a_args),
        "wrong": count(wrong_sql, a_args),
    }

    seen = []
    for s in con.execute(
        f"SELECT s.*, {_EFFECTIVE_LESSON.format(t='s')} AS lesson_now {from_seen} "
        f"WHERE {s_where} ORDER BY s.at DESC LIMIT ?",
        [*s_args, limit],
    ):
        key = (s["course_id"], s["card_id"])
        reset = cards.resets.get(key)
        seen.append({
            "course": s["course_id"],
            "lesson": s["lesson_now"],
            "card": s["card_id"],
            "title": cards.title(*key),
            "at": s["at"],
            "before_reset": reset is not None and s["at"] <= reset,
        })

    return {
        "range": {"since": first, "until": last},
        "summary": {
            "seen": totals["seen"],
            "attempts": totals["correct"] + totals["wrong"],
            "correct": totals["correct"],
            "wrong": totals["wrong"],
        },
        "seen": seen,
        "correct": attempts(True),
        "wrong": attempts(False),
        "truncated": any(n > limit for n in totals.values()),
    }


# -- mistakes -------------------------------------------------------------------------------

def _groups(wrongs: list[dict[str, Any]], label: str, names_of, limit: int) -> list[dict[str, Any]]:
    """Group wrong answers by each name `names_of` gives for them; a name of None is the group of those with none."""
    groups: dict[str | None, dict[tuple[str, str], dict[str, Any]]] = {}
    for w in wrongs:
        for name in names_of(w):
            card = groups.setdefault(name, {}).setdefault(w["key"], {**w["card"], "count": 0, "answers": []})
            card["count"] += 1
            card["answers"].append(w["answer"])
    out = []
    for name, by_card in groups.items():
        # Newest first, then (stably) the card with the most wrong answers first.
        ordered = sorted(sorted(by_card.values(), key=lambda c: c["answers"][0]["at"], reverse=True), key=lambda c: -c["count"])
        out.append({
            label: name,
            "count": sum(c["count"] for c in ordered),
            "cards": ordered[:limit],
            "more_cards": max(0, len(ordered) - limit),
        })
    out.sort(key=lambda g: (-g["count"], g[label] is None, g[label] or ""))
    return out


def mistakes(
    con: sqlite3.Connection,
    *,
    course: str | None = None,
    lesson: str | None = None,
    since: str | None = None,
    until: str | None = None,
    days: int | None = None,
    limit: int = DEFAULT_CARDS,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Wrong answers grouped by the misconception recorded with them and by the tags of their cards.

    An answer graded under an answer key the card no longer has is left out (and counted), because it may
    not be wrong today. One answered before a reset stays, marked `before_reset`.
    """
    _check_scope(con, course, lesson)
    first, last = _range(since, until, days, now or datetime.now(timezone.utc))
    limit = _limit(limit)
    cards = _Cards(con, course)
    where, args = _scope_sql("a", course, lesson, first, last)

    wrongs: list[dict[str, Any]] = []
    left_out = 0
    for a in con.execute(
        f"SELECT a.*, {_EFFECTIVE_LESSON.format(t='a')} AS lesson_now, r.content_json AS seen_as {_FROM_ATTEMPTS} "
        f"WHERE {where} AND a.correct = 0 ORDER BY a.at DESC, a.id DESC",
        args,
    ):
        key = (a["course_id"], a["card_id"])
        current = cards.fingerprint(*key)
        if current is not None and current != a["fingerprint"]:
            left_out += 1
            continue
        content = _json(a["seen_as"])
        reset = cards.resets.get(key)
        answer: dict[str, Any] = {"answer": _answer(a, content), "mode": a["mode"], "at": a["at"]}
        if a["misconception"]:
            answer["misconception"] = a["misconception"]
        answer["before_reset"] = reset is not None and reset > a["at"]
        wrongs.append({
            "key": key,
            "card": {
                "course": a["course_id"], "lesson": a["lesson_now"], "card": a["card_id"],
                "title": cards.title(*key, seen_as=content),
            },
            "tags": [t for t in cards.tags(*key, seen_as=content) if t not in LAYOUT_TAGS] or [None],
            "misconception": a["misconception"] or None,
            "answer": answer,
        })

    return {
        "range": {"since": first, "until": last},
        "summary": {"wrong": len(wrongs), "cards": len({w["key"] for w in wrongs}), "left_out_stale": left_out},
        "by_misconception": _groups(wrongs, "misconception", lambda w: [w["misconception"]], limit),
        "by_tag": _groups(wrongs, "tag", lambda w: w["tags"], limit),
    }
