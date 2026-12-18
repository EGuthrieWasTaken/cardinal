"""Commit an export to git when its directory is a working tree.

Cardinal commits only the files it wrote, with its own identity, with the repository's hooks running
as they always do, and never forces anything: a commit git refuses (a hook, a merge in progress, a
locked index) is reported and left for the next export, which finds the same files differing from
`HEAD` and tries again. Pushing is the host's business; no credentials pass through cardinal.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

IDENTITY = ["-c", "user.name=cardinal", "-c", "user.email=cardinal@localhost", "-c", "commit.gpgsign=false"]
#: Variables that would point git at some other repository than the one the directory belongs to.
REDIRECTING = (
    "GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR", "GIT_PREFIX", "GIT_NAMESPACE",
)
TIMEOUT = 60
#: Cards named in a commit message before the rest are summed up as "and N more".
LISTED = 8


class GitError(RuntimeError):
    """A git command failed; the message is git's own."""


@dataclass
class Committed:
    #: The commit made (twelve characters of its id), or None if there was nothing to commit or it failed.
    commit: str | None = None
    #: Why the export could not be committed, when that is so.
    problem: str | None = None


def _env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k not in REDIRECTING}


def _git(directory: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    """Run git in `directory`. A missing git raises `FileNotFoundError`; a failure raises `GitError` if `check`."""
    try:
        done = subprocess.run(
            ["git", "--literal-pathspecs", "-C", str(directory), *args],
            capture_output=True, text=True, encoding="utf-8", errors="replace", env=_env(), timeout=TIMEOUT,
        )
    except subprocess.TimeoutExpired as exc:
        raise GitError(f"git {args[0]} took longer than {TIMEOUT} seconds") from exc
    if check and done.returncode:
        raise GitError((done.stderr + done.stdout).strip()[:600] or f"git {args[0]} failed")
    return done


def _marked_as_repository(directory: Path) -> bool:
    return any((p / ".git").exists() for p in (directory, *directory.parents))


def _is_working_tree(directory: Path) -> bool:
    done = _git(directory, "rev-parse", "--is-inside-work-tree", check=False)
    return done.returncode == 0 and done.stdout.strip() == "true"


# -- what changed -----------------------------------------------------------------------------------

@dataclass
class Change:
    """How one lesson file differs from the version git holds."""

    added: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    changed: list[str] = field(default_factory=list)
    moved: list[str] = field(default_factory=list)
    #: The lesson or its chapters changed in some way that is not a card (a title, the chapter order).
    details: bool = False

    @property
    def cards(self) -> int:
        """Cards that changed in any way, each counted once."""
        return len({*self.added, *self.removed, *self.changed, *self.moved})


def _lesson(text: str | None) -> dict[str, Any] | None:
    try:
        doc = json.loads(text) if text else None
    except ValueError:
        return None
    return doc if isinstance(doc, dict) and isinstance(doc.get("chapters"), list) else None


def _cards(doc: dict[str, Any] | None) -> dict[str, tuple[Any, Any]]:
    """card id -> (chapter id, card), in lesson order."""
    out: dict[str, tuple[Any, Any]] = {}
    for chapter in (doc or {}).get("chapters", []):
        if not isinstance(chapter, dict) or not isinstance(chapter.get("cards"), list):
            continue
        for card in chapter["cards"]:
            if isinstance(card, dict) and isinstance(card.get("id"), str):
                out[card["id"]] = (chapter.get("id"), card)
    return out


def _without_cards(doc: dict[str, Any] | None) -> Any:
    if doc is None:
        return None
    chapters = [
        {k: v for k, v in c.items() if k != "cards"} if isinstance(c, dict) else c for c in doc.get("chapters", [])
    ]
    return {**{k: v for k, v in doc.items() if k != "chapters"}, "chapters": chapters}


def _out_of_place(ids: list[str], rank: dict[str, int]) -> list[str]:
    """The fewest of `ids` (in their old order) that must move to give the new order `rank`."""
    seq = [rank[i] for i in ids]
    best = [1] * len(seq)
    back = [-1] * len(seq)
    for i in range(len(seq)):
        for j in range(i):
            if seq[j] < seq[i] and best[j] + 1 > best[i]:
                best[i], back[i] = best[j] + 1, j
    keep: set[int] = set()
    end = max(range(len(seq)), key=best.__getitem__) if seq else -1
    while end != -1:
        keep.add(end)
        end = back[end]
    return [ids[i] for i in range(len(seq)) if i not in keep]


def summarize(old: str | None, new: str) -> Change:
    """How the lesson file `new` differs from `old` (None, or anything that is not a lesson, for a new file)."""
    new_doc, old_doc = _lesson(new), _lesson(old)
    new_cards, old_cards = _cards(new_doc), _cards(old_doc)
    common = [i for i in old_cards if i in new_cards]
    # A card that changed chapter is moved already; the order is judged among the cards that stayed put.
    stayed = [i for i in common if old_cards[i][0] == new_cards[i][0]]
    rank = {cid: n for n, cid in enumerate(new_cards)}
    out_of_order = set(_out_of_place(stayed, rank))
    return Change(
        added=[i for i in new_cards if i not in old_cards],
        removed=[i for i in old_cards if i not in new_cards],
        changed=[i for i in common if old_cards[i][1] != new_cards[i][1]],
        moved=[i for i in common if old_cards[i][0] != new_cards[i][0] or i in out_of_order],
        details=_without_cards(old_doc) != _without_cards(new_doc),
    )


def _names(label: str, ids: list[str]) -> str:
    shown = ", ".join(ids[:LISTED])
    more = len(ids) - LISTED
    return f"{label} {shown}" + (f" and {more} more" if more > 0 else "")


def describe(name: str, change: Change) -> str:
    """One line of a commit message: the lesson and what happened to its cards."""
    parts = [
        _names(label, ids)
        for label, ids in (("added", change.added), ("changed", change.changed),
                           ("removed", change.removed), ("moved", change.moved))
        if ids
    ]
    if change.details:
        parts.append("lesson details changed")
    return f"{name}: " + ("; ".join(parts) or "rewritten with the same content")


def message(changes: dict[str, Change], course_records: list[str]) -> tuple[str, str]:
    """The commit's subject and body. `changes` is keyed by lesson file (`<course>/<lesson>.json`)."""
    subject = f"cardinal export: {sum(c.cards for c in changes.values())} cards changed in {len(changes)} lessons"
    lines = [describe(path.removesuffix(".json"), change) for path, change in changes.items()]
    lines += [f"{path.rsplit('/', 1)[0]}: course record changed" for path in course_records]
    return subject, "\n".join(lines)


# -- committing -------------------------------------------------------------------------------------

def _changed_paths(directory: Path, prefix: str, rels: list[str]) -> list[str]:
    """Those of `rels` that differ from `HEAD` (or are new to git), relative to `directory`.

    `prefix` is where `directory` sits in the repository (git reports paths from its root).
    """
    status = _git(directory, "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all", "--", *rels)
    changed = set()
    for entry in status.stdout.split("\0"):
        path = entry[3:]
        if path.startswith(prefix):
            changed.add(path[len(prefix):])
    return [rel for rel in rels if rel in changed]


def _committed_text(directory: Path, prefix: str, rel: str) -> str | None:
    done = _git(directory, "cat-file", "blob", f"HEAD:{prefix}{rel}", check=False)
    return done.stdout if done.returncode == 0 else None


def commit_export(directory: Path, texts: dict[str, str]) -> Committed:
    """Commit the files of `texts` (relative path -> content) that differ from `HEAD`, if `directory` is a working tree.

    Never raises: a commit that cannot be made comes back as `problem`.
    """
    if not directory.is_dir():
        return Committed()
    try:
        if not _is_working_tree(directory):
            return Committed()
    except FileNotFoundError:
        if _marked_as_repository(directory):
            return Committed(problem="the export is in a git working tree but git is not installed on this computer, "
                                     "so it was not committed")
        return Committed()
    try:
        prefix = _git(directory, "rev-parse", "--show-prefix").stdout.strip()
        rels = _changed_paths(directory, prefix, list(texts))
        if not rels:
            return Committed()
        lessons = [r for r in rels if not r.endswith("/course.json")]
        changes = {r: summarize(_committed_text(directory, prefix, r), texts[r]) for r in lessons}
        subject, body = message(changes, [r for r in rels if r.endswith("/course.json")])
        _git(directory, "add", "--", *rels)
        _git(directory, *IDENTITY, "commit", "--quiet", "-m", subject, "-m", body, "--", *rels)
        return Committed(commit=_git(directory, "rev-parse", "HEAD").stdout.strip()[:12])
    except (GitError, OSError) as exc:
        return Committed(problem=f"the export is written but could not be committed: {exc}; "
                                 "the next export will try again")
