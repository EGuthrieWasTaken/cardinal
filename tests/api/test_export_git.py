"""Task 6.2: when the export directory is a git working tree, a changed export is committed, once.

Every test here runs real git on a temporary repository, with no git configuration of the machine
(no identity, no signing, no hooks) unless a test adds some.
"""

from __future__ import annotations

import json
import os
import re
import stat
import subprocess
from pathlib import Path

import pytest

import helpers
from authoringkit import COURSE, LESSON, lesson_doc, pub, put
from cardinal.server import catalog, exporter, gitexport
from cardinal.server.db import Database

SUBJECT = re.compile(r"cardinal export: (\d+) cards changed in (\d+) lessons")


@pytest.fixture(autouse=True)
def hermetic_git(monkeypatch, tmp_path):
    """No identity, no signing and no hooks from the machine running the tests."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for name in ("GIT_AUTHOR_NAME", "GIT_AUTHOR_EMAIL", "GIT_COMMITTER_NAME", "GIT_COMMITTER_EMAIL", "EMAIL"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    return path


def git(where: Path, *args: str, check: bool = True) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=someone", "-c", "user.email=someone@example.invalid", *args],
        cwd=where, capture_output=True, text=True,
    )
    if check and done.returncode:
        raise AssertionError(f"git {' '.join(args)}: {done.stderr}")
    return done.stdout.rstrip("\n")


def commits(repo: Path) -> int:
    done = subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=repo, capture_output=True, text=True)
    return int(done.stdout) if done.returncode == 0 else 0


def last_message(repo: Path) -> tuple[str, str]:
    return git(repo, "log", "-1", "--format=%s"), git(repo, "log", "-1", "--format=%b")


def files_in_last_commit(repo: Path) -> list[str]:
    return sorted(git(repo, "show", "--name-only", "--format=", "HEAD").splitlines())


def add(db, lesson: str = LESSON, *cards, course: str = COURSE):
    cards = cards or (pub(helpers.concept(f"c-{lesson}")), helpers.mc(f"q-{lesson}"))
    put(db, lesson_doc(("ch-one", list(cards)), lesson_id=lesson, course_id=course))


def export(db, out):
    with db.connect() as con:
        return exporter.export_all(con, out)


# -- one commit for a changed export, none for an unchanged one ------------------------------------

def test_the_first_export_into_a_working_tree_is_one_commit_of_everything(db, repo):
    add(db, "first")
    add(db, "second")
    result = export(db, repo)
    assert commits(repo) == 1
    subject, _ = last_message(repo)
    assert SUBJECT.fullmatch(subject) and SUBJECT.fullmatch(subject).groups() == ("4", "2")
    assert files_in_last_commit(repo) == [f"{COURSE}/course.json", f"{COURSE}/first.json", f"{COURSE}/second.json"]
    assert git(repo, "status", "--porcelain") == ""
    assert result.commit and git(repo, "rev-parse", "HEAD").startswith(result.commit)
    assert result.problems == []


def test_an_export_that_changed_nothing_makes_no_commit(db, repo):
    add(db, "first")
    export(db, repo)
    head = git(repo, "rev-parse", "HEAD")
    again = export(db, repo)
    assert again.written == [] and again.commit is None and again.problems == []
    assert commits(repo) == 1 and git(repo, "rev-parse", "HEAD") == head


def test_edits_are_one_commit_with_a_summary_and_only_the_changed_files(db, repo):
    add(db, "first", pub(helpers.concept("c-keep")), pub(helpers.concept("c-edit")), pub(helpers.concept("c-gone")))
    add(db, "second")
    export(db, repo)
    add(db, "first", pub(helpers.concept("c-keep")), pub({**helpers.concept("c-edit"), "title": "Edited"}),
        pub(helpers.concept("c-new")))
    result = export(db, repo)
    assert commits(repo) == 2 and result.commit
    subject, body = last_message(repo)
    assert SUBJECT.fullmatch(subject).groups() == ("3", "1")  # c-new, c-edit and c-gone, in one lesson
    assert files_in_last_commit(repo) == [f"{COURSE}/first.json"]
    assert f"{COURSE}/first: added c-new; changed c-edit; removed c-gone" in body


def test_the_commit_is_authored_by_cardinal_whatever_the_machine_has_configured(db, repo):
    add(db)
    git(repo, "config", "user.name", "Somebody Else")
    git(repo, "config", "user.email", "somebody@example.invalid")
    export(db, repo)
    assert git(repo, "log", "-1", "--format=%an <%ae>|%cn <%ce>") == "cardinal <cardinal@localhost>|cardinal <cardinal@localhost>"


def test_a_signing_setup_cannot_hold_the_export_back(db, repo):
    add(db)
    git(repo, "config", "commit.gpgsign", "true")
    git(repo, "config", "gpg.program", "/nonexistent/gpg")
    assert export(db, repo).commit
    assert commits(repo) == 1


def test_other_work_in_the_repository_is_not_swept_into_the_commit(db, repo):
    (repo / "notes.txt").write_text("keep\n", encoding="utf-8")
    (repo / "staged.txt").write_text("staged\n", encoding="utf-8")
    git(repo, "add", "notes.txt")
    git(repo, "commit", "-q", "-m", "mine")
    (repo / "notes.txt").write_text("keep, edited\n", encoding="utf-8")
    git(repo, "add", "staged.txt")
    add(db)
    export(db, repo)
    assert files_in_last_commit(repo) == sorted([f"{COURSE}/course.json", f"{COURSE}/{LESSON}.json"])
    status = git(repo, "status", "--porcelain").splitlines()
    assert sorted(status) == [" M notes.txt", "A  staged.txt"]


def test_a_folder_inside_a_larger_repository_is_committed_with_its_own_files_only(db, repo):
    (repo / "elsewhere.txt").write_text("x\n", encoding="utf-8")
    add(db)
    export(db, repo / "export")
    assert files_in_last_commit(repo) == sorted([f"export/{COURSE}/course.json", f"export/{COURSE}/{LESSON}.json"])
    assert git(repo, "status", "--porcelain") == "?? elsewhere.txt"
    assert export(db, repo / "export").commit is None


def test_the_summary_of_a_folder_inside_a_larger_repository_is_against_its_own_earlier_files(db, repo):
    add(db, "first", pub(helpers.concept("c-keep")), pub(helpers.concept("c-edit")))
    export(db, repo / "export")
    add(db, "first", pub(helpers.concept("c-keep")), pub({**helpers.concept("c-edit"), "title": "Edited"}))
    export(db, repo / "export")
    subject, body = last_message(repo)
    assert SUBJECT.fullmatch(subject).groups() == ("1", "1")
    assert f"{COURSE}/first: changed c-edit" in body and "added" not in body


def test_a_folder_inside_the_git_directory_itself_is_not_a_working_tree(db, repo):
    add(db)
    result = export(db, repo / ".git" / "export")
    assert result.written and result.commit is None and result.problems == []


def test_git_variables_in_the_environment_cannot_redirect_the_commit(db, repo, tmp_path, monkeypatch):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    git(elsewhere, "init", "-q", "-b", "main")
    monkeypatch.setenv("GIT_DIR", str(elsewhere / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(elsewhere))
    monkeypatch.setenv("GIT_INDEX_FILE", str(elsewhere / "index-file"))
    add(db)
    assert export(db, repo).commit
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name)
    assert commits(repo) == 1 and not (elsewhere / ".git" / "refs" / "heads" / "main").exists()


def test_a_folder_that_is_not_a_working_tree_is_only_written(db, tmp_path):
    add(db)
    result = export(db, tmp_path / "plain")
    assert result.commit is None and result.problems == [] and result.written


def test_files_git_ignores_are_left_uncommitted_without_an_error(db, repo):
    (repo / ".gitignore").write_text(f"{COURSE}/\n", encoding="utf-8")
    git(repo, "add", ".gitignore")
    git(repo, "commit", "-q", "-m", "ignore")
    add(db)
    result = export(db, repo)
    assert result.commit is None and result.problems == [] and commits(repo) == 1


# -- when the commit cannot be made: reported, retried, never forced -------------------------------

def hook(repo: Path, name: str, script: str) -> Path:
    path = repo / ".git" / "hooks" / name
    path.parent.mkdir(exist_ok=True)
    path.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def test_a_refused_commit_is_reported_and_the_files_stay_written(db, repo):
    hook(repo, "pre-commit", "echo 'no commits today' >&2; exit 1")
    add(db)
    result = export(db, repo)
    assert commits(repo) == 0 and result.commit is None
    assert sorted(result.written) == sorted([f"{COURSE}/course.json", f"{COURSE}/{LESSON}.json"])
    assert len(result.problems) == 1
    assert "could not be committed" in result.problems[0] and "no commits today" in result.problems[0]
    assert "next export" in result.problems[0]


def test_the_next_export_commits_what_the_refused_one_left(db, repo):
    refuse = hook(repo, "pre-commit", "exit 1")
    add(db, "first")
    export(db, repo)
    refuse.unlink()
    add(db, "first", pub(helpers.concept("c-first")), helpers.numeric("n-later"))
    later = export(db, repo)
    assert later.commit and commits(repo) == 1 and later.problems == []
    subject, _ = last_message(repo)
    assert SUBJECT.fullmatch(subject).groups() == ("2", "1")  # c-first and n-later: both new to git
    assert files_in_last_commit(repo) == [f"{COURSE}/course.json", f"{COURSE}/first.json"]
    assert git(repo, "status", "--porcelain") == ""


def test_a_retry_that_finds_the_files_already_written_still_commits(db, repo):
    refuse = hook(repo, "pre-commit", "exit 1")
    add(db)
    export(db, repo)
    refuse.unlink()
    retry = export(db, repo)
    assert retry.written == [] and retry.commit and commits(repo) == 1


def test_a_hook_is_never_skipped(db, repo):
    marker = repo / "hook-ran"
    hook(repo, "pre-commit", f"touch {marker}")
    add(db)
    assert export(db, repo).commit
    assert marker.exists()


def test_a_commit_in_the_middle_of_a_merge_is_refused_not_forced(db, repo):
    add(db, "first")
    export(db, repo)
    head = git(repo, "rev-parse", "HEAD")
    (repo / ".git" / "MERGE_HEAD").write_text(head + "\n", encoding="utf-8")
    add(db, "first", pub(helpers.concept("c-first")), helpers.numeric("n-new"))
    result = export(db, repo)
    assert result.commit is None and commits(repo) == 1 and len(result.problems) == 1
    assert "could not be committed" in result.problems[0]


def test_a_machine_without_git_still_writes_and_says_why_nothing_was_committed(db, repo, monkeypatch):
    add(db)
    monkeypatch.setenv("PATH", str(repo / "no-such-bin"))
    result = export(db, repo)
    assert result.written and result.commit is None
    assert len(result.problems) == 1 and "git" in result.problems[0] and "not installed" in result.problems[0]


def test_a_machine_without_git_says_nothing_about_a_plain_folder(db, tmp_path, monkeypatch):
    add(db)
    monkeypatch.setenv("PATH", str(tmp_path / "no-such-bin"))
    assert export(db, tmp_path / "plain").problems == []


# -- what the summary counts -----------------------------------------------------------------------

def doc(*chapters, title="A lesson", course_title="A course"):
    """A lesson file's text from (chapter id, [cards]) pairs."""
    return json.dumps({
        "id": "l", "title": title, "course": {"id": "c", "title": course_title},
        "chapters": [{"id": cid, "title": cid, "cards": cards} for cid, cards in chapters],
    })


def card(cid, **extra):
    return {"id": cid, "type": "concept", "title": cid, **extra}


def test_a_new_file_counts_every_card_as_added():
    change = gitexport.summarize(None, doc(("a", [card("c-1"), card("c-2")]), ("b", [card("c-3")])))
    assert (change.added, change.removed, change.changed, change.moved) == (["c-1", "c-2", "c-3"], [], [], [])
    assert change.cards == 3


def test_added_removed_and_changed_cards_are_told_apart():
    old = doc(("a", [card("c-keep"), card("c-edit"), card("c-gone")]))
    new = doc(("a", [card("c-keep"), card("c-edit", title="new"), card("c-new")]))
    change = gitexport.summarize(old, new)
    assert (change.added, change.removed, change.changed, change.moved) == (["c-new"], ["c-gone"], ["c-edit"], [])
    assert change.cards == 3


def test_a_card_moved_to_another_chapter_is_moved():
    old = doc(("a", [card("c-1"), card("c-2")]), ("b", [card("c-3")]))
    new = doc(("a", [card("c-1")]), ("b", [card("c-3"), card("c-2")]))
    change = gitexport.summarize(old, new)
    assert (change.moved, change.changed, change.added, change.removed) == (["c-2"], [], [], [])


def test_a_reorder_counts_the_cards_that_had_to_move_not_the_ones_it_displaced():
    old = doc(("a", [card("c-1"), card("c-2"), card("c-3"), card("c-4")]))
    new = doc(("a", [card("c-4"), card("c-1"), card("c-2"), card("c-3")]))
    change = gitexport.summarize(old, new)
    assert change.moved == ["c-4"] and change.cards == 1


def test_a_card_that_is_both_edited_and_moved_counts_once():
    old = doc(("a", [card("c-1"), card("c-2"), card("c-3")]))
    new = doc(("a", [card("c-2", title="new"), card("c-3"), card("c-1")]))
    change = gitexport.summarize(old, new)
    assert change.changed == ["c-2"] and change.moved == ["c-1"] and change.cards == 2


def test_one_card_edited_and_moved_is_one_card():
    old = doc(("a", [card("c-1"), card("c-2"), card("c-3")]))
    new = doc(("a", [card("c-2"), card("c-3"), card("c-1", title="x")]))
    change = gitexport.summarize(old, new)
    assert change.changed == ["c-1"] and change.moved == ["c-1"] and change.cards == 1


def test_a_title_only_change_is_a_lesson_change_with_no_cards():
    cards = [card("c-1")]
    change = gitexport.summarize(doc(("a", cards)), doc(("a", cards), title="Renamed"))
    assert change.cards == 0 and change.details is True
    assert gitexport.summarize(doc(("a", cards)), doc(("a", cards))).details is False


def test_a_chapter_title_change_is_a_lesson_change_too():
    old = doc(("a", [card("c-1")]))
    new = old.replace('"title": "a"', '"title": "Renamed chapter"')
    assert new != old
    assert gitexport.summarize(old, new).details is True


def test_an_old_version_that_is_not_a_lesson_counts_everything_as_added():
    new = doc(("a", [card("c-1")]))
    for old in ("not json", "[]", '{"id": "x"}', '{"chapters": 5}', ""):
        assert gitexport.summarize(old, new).added == ["c-1"], old


def test_a_file_that_differs_only_in_formatting_says_so():
    new = doc(("a", [card("c-1")]))
    reformatted = json.dumps(json.loads(new), indent=1)
    change = gitexport.summarize(reformatted, new)
    assert change.cards == 0 and change.details is False
    assert gitexport.describe("x/one", change) == "x/one: rewritten with the same content"


def test_a_long_list_of_cards_is_cut_short_in_the_message():
    ids = [f"c-{n:02d}" for n in range(30)]
    change = gitexport.summarize(None, doc(("a", [card(i) for i in ids])))
    line = gitexport.describe("a-course/first", change)
    assert "c-00" in line and "c-29" not in line and "and 22 more" in line


def test_the_message_counts_cards_and_lessons_and_names_course_records():
    one = gitexport.summarize(None, doc(("a", [card("c-1"), card("c-2")])))
    two = gitexport.summarize(doc(("a", [card("c-1")])), doc(("a", [card("c-1")]), title="Renamed"))
    subject, body = gitexport.message({"x/one.json": one, "x/two.json": two}, ["x/course.json"])
    assert subject == "cardinal export: 2 cards changed in 2 lessons"
    assert "x/one: added c-1, c-2" in body
    assert "x/two: lesson details changed" in body
    assert "x: course record changed" in body


def test_a_course_record_alone_is_a_commit_with_no_cards(db, repo):
    add(db)
    export(db, repo)
    doc_ = lesson_doc(("ch-one", [pub(helpers.concept(f"c-{LESSON}")), helpers.mc(f"q-{LESSON}")]))
    doc_["course"] = {"id": COURSE, "code": "X 2", "title": "Renamed", "acronyms": []}
    put(db, doc_)
    export(db, repo)
    subject, body = last_message(repo)
    assert SUBJECT.fullmatch(subject)
    assert f"{COURSE}: course record changed" in body


def test_what_the_commit_records_is_what_catalog_exports(db, repo):
    add(db, "first")
    export(db, repo)
    with db.connect() as con:
        assert git(repo, "show", f"HEAD:{COURSE}/first.json") == catalog.export_text(con, COURSE, "first").strip()
