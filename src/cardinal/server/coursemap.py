"""The course map: what each lecture covered, where in the sources it is, and what the instructor stressed."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from . import catalog, sources
from .cards import is_slug
from .db import now
from .refusal import Refused, raise_all

#: How much each remark of the instructor's adds to a topic's priority.
REMARK_POINTS = 10


def _topic_problems(topic: dict[str, Any], known: dict[str, int], where: str) -> list[Refused]:
    out = []
    if not is_slug(topic["topic"]):
        out.append(Refused(f"`{topic['topic']}` cannot be a topic", field=f"{where}.topic",
                           fix="use the name cards are tagged with after `topic:`: kebab-case, such as `least-squares`"))
    if topic["title"] is not None and not topic["title"].strip():
        out.append(Refused("the title is empty", field=f"{where}.title", fix="give the topic's title, or leave `title` out"))
    if not topic["sources"]:
        out.append(Refused(f"the topic `{topic['topic']}` cites no source", field=f"{where}.sources",
                           fix="say where the topic is covered: a registered file and the page, slide or timestamp"))
    for i, cited in enumerate(topic["sources"]):
        out += sources.citation_problems(cited, known, f"{where}.sources[{i}]")
    for i, remark in enumerate(topic["remarks"]):
        if not remark["text"].strip():
            out.append(Refused("the remark is empty", field=f"{where}.remarks[{i}].text", fix="quote what the instructor said"))
        out += sources.citation_problems(remark, known, f"{where}.remarks[{i}]")
    return out


def _problems(lectures: list[dict[str, Any]], known: dict[str, int]) -> list[Refused]:
    out, numbers = [], set()
    for i, lecture in enumerate(lectures):
        where, number = f"lectures[{i}]", lecture["number"]
        if not 1 <= number <= sources.MAX_LECTURE:
            out.append(Refused(f"there is no lecture {number}", field=f"{where}.number",
                               fix=f"number lectures from 1, up to {sources.MAX_LECTURE}"))
        elif number in numbers:
            out.append(Refused(f"lecture {number} is in this call twice", field=f"{where}.number", fix="send one record per lecture"))
        numbers.add(number)
        if lecture["date"] is not None and (problem := sources.date_problem(lecture["date"])):
            out.append(Refused(problem, field=f"{where}.date",
                               fix="write the date as YYYY-MM-DD, or leave `date` out if it is not known"))
        for j, form in enumerate(lecture["notation"]):
            if not form.strip():
                out.append(Refused("the notation is empty", field=f"{where}.notation[{j}]", fix="write the notation in TeX"))
        seen = set()
        for j, topic in enumerate(lecture["topics"]):
            if topic["topic"] in seen:
                out.append(Refused(f"the topic `{topic['topic']}` is listed twice in lecture {number}",
                                   field=f"{where}.topics[{j}].topic", fix="list it once, with all its sources"))
            seen.add(topic["topic"])
            out += _topic_problems(topic, known, f"{where}.topics[{j}]")
    return out


def put(con: sqlite3.Connection, course_id: str, lectures: list[dict[str, Any]], *, client: str) -> list[dict[str, Any]]:
    """Add lecture records, or replace the ones whose number the map already has; the other lectures are not touched.

    A record is replaced whole, so each result says which topics and remarks the new one no longer has.
    """
    if not lectures:
        raise Refused("no lectures were given", field="lectures", fix="pass at least one lecture record")
    known = sources.locations(con, course_id)
    raise_all(_problems(lectures, known))
    before = {r["number"]: r for r in records(con, course_id)}
    for lecture in lectures:
        _store(con, course_id, lecture, known, client)
    after = {r["number"]: r for r in records(con, course_id)}
    out = []
    for lecture in lectures:
        number = lecture["number"]
        old, new = before.get(number), after[number]
        dropped = {}
        if old is not None:
            topics = {t["topic"] for t in new["topics"]}
            remarks = _remarks(new)
            dropped = {"removed_topics": [t["topic"] for t in old["topics"] if t["topic"] not in topics],
                       "removed_remarks": [r for r in _remarks(old) if r not in remarks]}
        out.append({"number": number, "status": "added" if old is None else "replaced", **{k: v for k, v in dropped.items() if v}})
    return out


def _remarks(record: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"topic": t["topic"], **r} for t in record["topics"] for r in t.get("remarks", [])]


def _store(con: sqlite3.Connection, course_id: str, lecture: dict[str, Any], known: dict[str, int], client: str) -> None:
    number = lecture["number"]
    con.execute("DELETE FROM course_lectures WHERE course_id = ? AND number = ?", (course_id, number))
    con.execute(
        "INSERT INTO course_lectures (course_id, number, date, notation_json, recorded_at, client) VALUES (?, ?, ?, ?, ?, ?)",
        (course_id, number, lecture["date"], json.dumps(lecture["notation"], ensure_ascii=False), now(), client),
    )
    for i, topic in enumerate(lecture["topics"]):
        key = (course_id, number, topic["topic"])
        con.execute("INSERT INTO lecture_topics (course_id, lecture, topic, title, position) VALUES (?, ?, ?, ?, ?)",
                    (*key, topic["title"], i))
        con.executemany(
            "INSERT INTO topic_sources (course_id, lecture, topic, position, source_id, page_json) VALUES (?, ?, ?, ?, ?, ?)",
            [(*key, j, known[c["location"]], json.dumps(c["page"], ensure_ascii=False)) for j, c in enumerate(topic["sources"])],
        )
        con.executemany(
            "INSERT INTO topic_remarks (course_id, lecture, topic, position, text, source_id, page_json) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(*key, j, r["text"], known[r["location"]], json.dumps(r["page"], ensure_ascii=False))
             for j, r in enumerate(topic["remarks"])],
        )


def records(con: sqlite3.Connection, course_id: str) -> list[dict[str, Any]]:
    """The map's lecture records in order of number, each with its topics in the order they were given.

    What a record does not have (a date, a topic's title or remarks) is left out. A source is given by its
    register id and the location it has now.
    """
    out = {
        r["number"]: {"number": r["number"], **({"date": r["date"]} if r["date"] else {}),
                      "topics": [], "notation": json.loads(r["notation_json"])}
        for r in con.execute("SELECT * FROM course_lectures WHERE course_id = ? ORDER BY number", (course_id,))
    }
    topics = {}
    for r in con.execute("SELECT * FROM lecture_topics WHERE course_id = ? ORDER BY lecture, position", (course_id,)):
        topic = {"topic": r["topic"], **({"title": r["title"]} if r["title"] else {}), "sources": []}
        topics[r["lecture"], r["topic"]] = topic
        out[r["lecture"]]["topics"].append(topic)
    for table, field, extra in (("topic_sources", "sources", ()), ("topic_remarks", "remarks", ("text",))):
        for r in con.execute(
            f"SELECT t.*, s.location FROM {table} t JOIN sources s ON s.id = t.source_id "
            "WHERE t.course_id = ? ORDER BY t.lecture, t.topic, t.position", (course_id,)
        ):
            topics[r["lecture"], r["topic"]].setdefault(field, []).append(
                {**{k: r[k] for k in extra}, "source": r["source_id"], "location": r["location"], "page": json.loads(r["page_json"])}
            )
    return list(out.values())


def topic_names(con: sqlite3.Connection, course_id: str) -> frozenset[str]:
    return frozenset(r["topic"] for r in con.execute("SELECT DISTINCT topic FROM lecture_topics WHERE course_id = ?", (course_id,)))


def topics(con: sqlite3.Connection, course_id: str, lectures: list[dict[str, Any]], register: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Every topic of the map once, in the order the lectures bring them up: where it comes up, how much it matters
    and why, and how many cards are tagged with it.

    `lectures` is `records` of the course and `register` its source register. Priority is worked out from them
    on every call, so it follows a source whose priority changes. The reasons' points add up to it.
    """
    held = {s["id"]: s for s in register}
    counts = _cards_by_topic(con, course_id)
    found: dict[str, dict[str, Any]] = {}
    for record in lectures:
        for topic in record["topics"]:
            entry = found.setdefault(topic["topic"], {"topic": topic["topic"], "lectures": [], "cited": [], "remarks": {}})
            entry["lectures"].append(record["number"])
            entry["title"] = topic.get("title") or entry.get("title")
            entry["cited"] += [{"lecture": record["number"], **c} for c in topic["sources"]]
            for remark in topic.get("remarks", []):
                # The same remark noted under two lectures is still one remark.
                entry["remarks"].setdefault((remark["text"], remark["source"], remark["page"]), {"lecture": record["number"], **remark})
    out = []
    for entry in found.values():
        reasons = _reasons(entry["cited"], list(entry["remarks"].values()), held)
        out.append({
            "topic": entry["topic"], **({"title": entry["title"]} if entry["title"] else {}), "lectures": entry["lectures"],
            "priority": sum(r["points"] for r in reasons), "reasons": reasons,
            "cards": counts.get(entry["topic"], catalog.no_cards()),
        })
    return out


def _reasons(cited: list[dict[str, Any]], remarks: list[dict[str, Any]], held: dict[int, dict[str, Any]]) -> list[dict[str, Any]]:
    """The weightiest source that covers the topic, then each remark, with the points each one gives."""
    top = max(cited, key=lambda c: held[c["source"]]["priority"])
    source = held[top["source"]]
    return [
        {"points": source["priority"], "kind": source["kind"], **({"exam_marked": True} if source["exam_marked"] else {}), **top},
        *({"points": REMARK_POINTS, "remark": r["text"], **{k: v for k, v in r.items() if k != "text"}} for r in remarks),
    ]


def _cards_by_topic(con: sqlite3.Connection, course_id: str) -> dict[str, dict[str, int]]:
    """How many cards are tagged with each topic, counted by the card as last saved (see `catalog.lesson_outline`)."""
    out: dict[str, dict[str, int]] = {}
    for r in con.execute(
        "SELECT t.value AS tag, c.status, c.published_rev IS NOT NULL AS live, COUNT(DISTINCT c.id) AS n "
        "FROM cards c, json_each(c.data, '$.tags') t WHERE c.course_id = ? AND t.value LIKE 'topic:%' "
        "GROUP BY tag, c.status, live", (course_id,)
    ):
        catalog.tally(out.setdefault(r["tag"].removeprefix("topic:"), catalog.no_cards()), r["status"], bool(r["live"]), r["n"])
    return out
