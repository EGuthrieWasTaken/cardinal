"""Run every static check over a lesson, a file or a folder of lessons."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from ..content import is_lesson_file, iter_cards, read_lesson
from .computation import ComputationError, evaluate, within_tolerance
from .course_check import CourseRecord, check_course
from .findings import ERROR, WARNING, Finding, Report
from .schema_check import CustomWidget, check_card_structure, check_schema
from .text_checks import check_acronyms, check_card_text


def check_computation(card: dict[str, Any]) -> list[Finding]:
    expr = card.get("computation")
    if card.get("type") != "numeric" or not isinstance(expr, str):
        return []
    cid = card.get("id")
    try:
        computed = evaluate(expr)
    except ComputationError as exc:
        if exc.disallowed:
            return [Finding(ERROR, cid, "computation", f"computation uses something that is not allowed ({exc}); nothing was run",
                            fix="use only arithmetic, standard math functions and scipy.stats distribution methods")]
        return [Finding(ERROR, cid, "computation", f"computation {exc}")]
    stored, tol = card.get("answer"), card.get("tolerance")
    if isinstance(stored, (int, float)) and not isinstance(stored, bool) and isinstance(tol, dict):
        if not within_tolerance(float(stored), computed, tol):
            return [Finding(ERROR, cid, "answer",
                            f"stored answer {stored:g} differs from the computed value {computed:.4g} by more than the tolerance ({tol.get('value')} {tol.get('kind')})",
                            fix=f"store {computed:.4g}, or correct the computation")]
    return []


def validate_lesson(
    lesson: Any, *, custom: Mapping[str, CustomWidget] | None = None, course: CourseRecord | None = None
) -> list[Finding]:
    """All static findings for one lesson document, in lesson order.

    `custom` is the course's custom widgets (see `check_card_structure`) and `course` the rest of what the server
    holds about the course (see `check_course`). The server passes both, a file check neither.
    """
    if not isinstance(lesson, dict):
        return [Finding(ERROR, None, None, "lesson must be a JSON object")]
    findings = check_schema(lesson)
    if not isinstance(lesson.get("chapters"), list):
        return findings
    findings += check_card_structure(lesson, custom)
    cards = list(iter_cards(lesson)) if isinstance(lesson.get("chapters"), list) else []
    cards = [(ch, c) for ch, c in cards if isinstance(c, dict)]
    for _ch, card in cards:
        findings += check_card_text(card)
        findings += check_computation(card)
        if course is not None:
            findings += check_course(card, course)
    findings += check_acronyms(lesson, cards, course.acronyms if course is not None else ())
    return _dedupe(findings)


def _dedupe(findings: list[Finding]) -> list[Finding]:
    seen, out = set(), []
    for f in findings:
        key = (f.severity, f.card_id, f.field, f.message)
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out


def lesson_files(path: Path) -> list[Path]:
    """A lesson file, or the lesson files under a folder (not its catalog, nor an export's course records)."""
    if path.is_file():
        return [path]
    return sorted(p for p in path.rglob("*.json") if p.is_file() and is_lesson_file(p))


def _draft_ids(lesson: Any) -> set[str]:
    """The ids of the cards of `lesson` that are not published."""
    if not isinstance(lesson, dict) or not isinstance(lesson.get("chapters"), list):
        return set()
    return {
        card["id"]
        for _ch, card in iter_cards(lesson)
        if isinstance(card, dict) and isinstance(card.get("id"), str) and card.get("status") != "published"
    }


def _let_through(finding: Finding) -> Finding:
    return Finding(
        WARNING, finding.card_id, finding.field,
        f"{finding.message} (this card is a draft: it is imported as one and cannot be published until this is fixed)",
        finding.fix, finding.file, draft=True,
    )


def validate_path(path: str | Path, *, drafts_may_fail: bool = False) -> Report:
    """Validate a lesson file or every lesson file under a folder.

    A card id must also be unique across all lessons of the same course. With `drafts_may_fail`, an error
    on a card that is not published is reported as a warning (marked `draft`) instead: an import takes
    such a card in as the draft it is, which is what an export holds after an edit that validation held back.
    """
    path = Path(path)
    report = Report()
    if not path.exists():
        report.findings.append(Finding(ERROR, None, None, f"no such file or folder: {path}"))
        return report
    ids_by_course: dict[str, dict[str, str]] = {}
    for f in lesson_files(path):
        rel = str(f.relative_to(path)) if path.is_dir() else f.name
        try:
            lesson = read_lesson(f)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            report.findings.append(Finding(ERROR, None, None, f"not valid JSON: {exc}", file=rel))
            continue
        drafts = _draft_ids(lesson) if drafts_may_fail else set()
        for fnd in validate_lesson(lesson):
            if fnd.severity == ERROR and fnd.card_id in drafts:
                fnd = _let_through(fnd)
            report.findings.append(fnd.with_file(rel))
        course = lesson.get("course", {}).get("id") if isinstance(lesson, dict) and isinstance(lesson.get("course"), dict) else None
        if course and isinstance(lesson.get("chapters"), list):
            seen = ids_by_course.setdefault(course, {})
            for _ch, card in iter_cards(lesson):
                cid = card.get("id") if isinstance(card, dict) else None
                if isinstance(cid, str):
                    if cid in seen and seen[cid] != rel:
                        report.findings.append(Finding(
                            ERROR, cid, "id",
                            f"card id `{cid}` is already used in {seen[cid]}; ids are unique within a course", file=rel))
                    else:
                        seen.setdefault(cid, rel)
    return report
