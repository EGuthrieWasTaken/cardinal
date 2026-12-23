"""Task 6.1: the nightly and on-demand export writes lesson JSON, and an unchanged export writes nothing."""

from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime, time
from pathlib import Path

import pytest

import helpers
from authoringkit import COURSE, LESSON, lesson_doc, pub, put
from cardinal import cli, content
from cardinal.server import catalog, exporter
from cardinal.server.app import create_app
from cardinal.server.db import Database
from cardinal.server.settings import Settings, SettingsError

LONG_AGO = 1_000_000_000  # an old mtime: any rewrite of a file shows as a newer one


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


@pytest.fixture
def out(tmp_path):
    return tmp_path / "export"


def add(db, lesson: str = LESSON, *cards, course: str = COURSE, acronyms=()):
    cards = cards or (pub(helpers.concept(f"c-{lesson}")), helpers.mc(f"q-{lesson}"))
    put(db, lesson_doc(("ch-one", list(cards)), lesson_id=lesson, course_id=course, acronyms=acronyms))


def export(db, out):
    with db.connect() as con:
        return exporter.export_all(con, out)


def text_in_db(db, course: str, lesson: str) -> str:
    with db.connect() as con:
        return catalog.export_text(con, course, lesson)


def files_under(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def freeze(root: Path) -> dict[str, int]:
    """Give every file an old mtime, and return the mtimes, so a later rewrite can be told from a skip."""
    for p in root.rglob("*"):
        if p.is_file():
            os.utime(p, (LONG_AGO, LONG_AGO))
    return {k: (root / k).stat().st_mtime_ns for k in files_under(root)}


# -- the layout and the bytes -------------------------------------------------------------------

def test_each_lesson_is_written_to_its_course_folder_in_the_fixed_serializer(db, out):
    add(db, "first")
    add(db, "second")
    add(db, "third", course="b-course")
    result = export(db, out)
    for course, lesson in [(COURSE, "first"), (COURSE, "second"), ("b-course", "third")]:
        assert (out / course / f"{lesson}.json").read_bytes() == text_in_db(db, course, lesson).encode("utf-8")
    assert sorted(result.written) == sorted(
        [f"{COURSE}/first.json", f"{COURSE}/second.json", f"{COURSE}/course.json",
         "b-course/third.json", "b-course/course.json"]
    )
    assert result.lessons == 3 and result.unchanged == 0 and result.problems == []


def test_the_serializer_is_the_one_import_reads_back(db, out):
    add(db, "first")
    export(db, out)
    text = (out / COURSE / "first.json").read_text(encoding="utf-8")
    assert text == content.dumps(json.loads(text)) and text.endswith("}\n") and "\r" not in text


def test_a_course_record_sits_beside_its_lessons(db, out):
    add(db, "first", acronyms=("PDF",))
    export(db, out)
    text = (out / COURSE / "course.json").read_text(encoding="utf-8")
    record = json.loads(text)
    assert record == {"id": COURSE, "code": "X 1", "title": "A course", "acronyms": ["PDF"]}
    assert list(record) == ["id", "code", "title", "acronyms"]
    assert text == json.dumps(record, indent=2, ensure_ascii=False) + "\n"


def test_the_course_record_follows_the_latest_import_of_the_course(db, out):
    add(db, "first")
    doc = lesson_doc(("ch-one", [pub(helpers.concept("c-new"))]), lesson_id="second")
    doc["course"] = {"id": COURSE, "code": "X 2", "title": "Renamed", "acronyms": ["EMF"]}
    put(db, doc)
    export(db, out)
    record = json.loads((out / COURSE / "course.json").read_text(encoding="utf-8"))
    assert (record["code"], record["title"]) == ("X 2", "Renamed")


def test_drafts_and_held_back_edits_are_exported_as_last_saved(db, out):
    add(db, "first", pub(helpers.concept("c-live")), helpers.mc("q-draft"))
    export(db, out)
    cards = {c["id"]: c for ch in json.loads((out / COURSE / "first.json").read_text())["chapters"] for c in ch["cards"]}
    assert (cards["c-live"]["status"], cards["q-draft"]["status"]) == ("published", "draft")


def test_the_directory_is_created_with_its_parents(db, tmp_path):
    add(db)
    deep = tmp_path / "a" / "b" / "export"
    export(db, deep)
    assert (deep / COURSE / f"{LESSON}.json").is_file()


def test_an_empty_database_exports_nothing(db, out):
    result = export(db, out)
    assert (result.written, result.lessons, result.unchanged, result.problems) == ([], 0, 0, [])
    assert not out.exists() or files_under(out) == {}


def test_the_connection_is_left_free_so_a_second_export_sees_later_writes(db, out):
    add(db, "first")
    with db.connect() as con:
        exporter.export_all(con, out)
        assert not con.in_transaction
        add(db, "first", pub(helpers.concept("c-first")), helpers.numeric("n-later"))
        assert exporter.export_all(con, out).written == [f"{COURSE}/first.json"]


# -- an unchanged export writes nothing ---------------------------------------------------------

def test_an_unchanged_export_writes_no_file(db, out):
    add(db, "first")
    add(db, "second")
    export(db, out)
    before = freeze(out)
    contents = files_under(out)
    again = export(db, out)
    assert again.written == [] and again.unchanged == len(before) == 3
    assert {k: (out / k).stat().st_mtime_ns for k in before} == before
    assert files_under(out) == contents


def test_only_the_lessons_that_changed_are_rewritten(db, out):
    add(db, "first")
    add(db, "second")
    export(db, out)
    before = freeze(out)
    add(db, "first", pub(helpers.concept("c-first")), helpers.mc("q-first"), helpers.numeric("n-new"))
    result = export(db, out)
    assert result.written == [f"{COURSE}/first.json"]
    assert result.unchanged == 2  # the other lesson and the course record
    after = {k: (out / k).stat().st_mtime_ns for k in before}
    assert {k for k in before if after[k] != before[k]} == {f"{COURSE}/first.json"}
    assert "n-new" in (out / COURSE / "first.json").read_text(encoding="utf-8")
    assert (out / COURSE / "first.json").read_text(encoding="utf-8") == text_in_db(db, COURSE, "first")


def test_a_file_edited_by_hand_is_put_back_from_the_database(db, out):
    add(db, "first")
    export(db, out)
    path = out / COURSE / "first.json"
    path.write_text("{}\n", encoding="utf-8")
    result = export(db, out)
    assert result.written == [f"{COURSE}/first.json"]
    assert path.read_text(encoding="utf-8") == text_in_db(db, COURSE, "first")


def test_a_file_that_was_removed_is_written_again(db, out):
    add(db, "first")
    export(db, out)
    (out / COURSE / "first.json").unlink()
    assert export(db, out).written == [f"{COURSE}/first.json"]


def test_writing_leaves_no_temporary_files_behind(db, out):
    add(db, "first")
    export(db, out)
    assert sorted(files_under(out)) == [f"{COURSE}/course.json", f"{COURSE}/first.json"]
    assert sorted(p.name for p in (out / COURSE).iterdir()) == ["course.json", "first.json"]


# -- what an export must leave alone ------------------------------------------------------------

def test_files_cardinal_did_not_write_are_never_deleted(db, out):
    add(db, "first")
    export(db, out)
    foreign = {
        "README.md": "notes\n",
        f"{COURSE}/notes.txt": "mine\n",
        f"{COURSE}/gone-from-the-database.json": "{}\n",
        "other-course/lesson.json": "{}\n",
        ".gitignore": "*.tmp\n",
    }
    for rel, text in foreign.items():
        target = out / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    add(db, "first", pub(helpers.concept("c-first")), helpers.numeric("n-new"))
    export(db, out)
    for rel, text in foreign.items():
        assert (out / rel).read_text(encoding="utf-8") == text


def test_a_lesson_named_course_is_reported_and_does_not_overwrite_the_course_record(db, out):
    add(db, "first")
    add(db, "course")
    result = export(db, out)
    record = json.loads((out / COURSE / "course.json").read_text(encoding="utf-8"))
    assert record["id"] == COURSE and "chapters" not in record
    assert (out / COURSE / "first.json").is_file()
    assert len(result.problems) == 1
    assert f"{COURSE}/course" in result.problems[0] and "course.json" in result.problems[0]
    assert result.lessons == 1


def test_a_lesson_named_index_is_reported_because_import_would_skip_its_file(db, out):
    add(db, "first")
    add(db, "index")
    result = export(db, out)
    assert not (out / COURSE / "index.json").exists()
    assert (out / COURSE / "first.json").is_file()
    assert len(result.problems) == 1 and f"{COURSE}/index" in result.problems[0] and "index.json" in result.problems[0]
    assert result.lessons == 1


def test_an_export_is_one_snapshot_even_if_a_write_lands_while_it_reads(db, out, monkeypatch):
    add(db, "first")
    add(db, "second")
    real = catalog.export_text
    landed = []

    def export_text(con, course, lesson):
        text = real(con, course, lesson)
        if not landed:  # another writer edits the next lesson while this export is reading
            landed.append(lesson)
            add(db, "second", pub(helpers.concept("c-second")), helpers.numeric("n-late"))
        return text

    monkeypatch.setattr(catalog, "export_text", export_text)
    export(db, out)
    assert landed == ["first"]
    assert "n-late" not in (out / COURSE / "second.json").read_text(encoding="utf-8")
    monkeypatch.setattr(catalog, "export_text", real)
    assert export(db, out).written == [f"{COURSE}/second.json"]
    assert "n-late" in (out / COURSE / "second.json").read_text(encoding="utf-8")


def test_a_path_that_is_a_file_is_refused_with_the_reason(db, tmp_path):
    add(db)
    target = tmp_path / "a-file"
    target.write_text("x", encoding="utf-8")
    with pytest.raises(exporter.ExportError, match="not a directory"):
        export(db, target)
    assert target.read_text(encoding="utf-8") == "x"


def test_two_exports_never_run_at_once(db, out):
    add(db)
    finished = threading.Event()

    def run():
        export(db, out)
        finished.set()

    with exporter.LOCK:
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        assert not finished.wait(0.3)  # waiting for the export that is running
    assert finished.wait(5)
    worker.join(timeout=5)


# -- the nightly schedule -----------------------------------------------------------------------

@pytest.mark.parametrize("now, due", [
    (datetime(2026, 1, 1, 2, 59), datetime(2026, 1, 1, 3, 0)),
    (datetime(2026, 1, 1, 3, 0), datetime(2026, 1, 2, 3, 0)),
    (datetime(2026, 1, 1, 3, 0, 1), datetime(2026, 1, 2, 3, 0)),
    (datetime(2026, 1, 1, 12, 0), datetime(2026, 1, 2, 3, 0)),
    (datetime(2026, 12, 31, 23, 59), datetime(2027, 1, 1, 3, 0)),
    (datetime(2028, 2, 28, 23, 0), datetime(2028, 2, 29, 3, 0)),
])
def test_the_next_run_is_the_first_time_after_now(now, due):
    assert exporter.next_run(now, time(3, 0)) == due


def test_the_next_run_keeps_the_minutes():
    assert exporter.next_run(datetime(2026, 1, 1, 4, 0), time(4, 30)) == datetime(2026, 1, 1, 4, 30)


def test_the_nightly_export_runs_once_when_its_time_comes():
    ran = []
    nightly = exporter.Nightly(lambda: ran.append(1), time(3, 0), now=lambda: datetime(2026, 1, 1, 12, 0))
    assert nightly.due == datetime(2026, 1, 2, 3, 0)
    assert nightly.tick(datetime(2026, 1, 2, 2, 59, 59)) is False and ran == []
    assert nightly.tick(datetime(2026, 1, 2, 3, 0)) is True and ran == [1]
    assert nightly.tick(datetime(2026, 1, 2, 3, 0, 30)) is False and ran == [1]
    assert nightly.due == datetime(2026, 1, 3, 3, 0)
    assert nightly.tick(datetime(2026, 1, 3, 3, 0, 5)) is True and ran == [1, 1]


def test_a_night_slept_through_is_made_up_once_on_waking():
    ran = []
    nightly = exporter.Nightly(lambda: ran.append(1), time(3, 0), now=lambda: datetime(2026, 1, 1, 12, 0))
    assert nightly.tick(datetime(2026, 1, 5, 9, 0)) is True and ran == [1]
    assert nightly.due == datetime(2026, 1, 6, 3, 0)
    assert nightly.tick(datetime(2026, 1, 5, 9, 1)) is False


def test_a_failed_export_is_logged_and_tomorrows_still_runs(caplog):
    attempts = []

    def run():
        attempts.append(1)
        raise exporter.ExportError("the disk is full")

    nightly = exporter.Nightly(run, time(3, 0), now=lambda: datetime(2026, 1, 1, 12, 0))
    with caplog.at_level(logging.ERROR, logger="cardinal.export"):
        assert nightly.tick(datetime(2026, 1, 2, 3, 0)) is True
    assert "the disk is full" in caplog.text
    assert nightly.due == datetime(2026, 1, 3, 3, 0)
    assert nightly.tick(datetime(2026, 1, 3, 3, 0)) is True and attempts == [1, 1]


def test_the_background_thread_runs_the_export_when_the_clock_passes_the_time():
    ran = threading.Event()
    now = [datetime(2026, 1, 1, 12, 0)]
    nightly = exporter.Nightly(ran.set, time(3, 0), now=lambda: now[0], poll=0.01)
    nightly.start()
    try:
        assert nightly.running and not ran.wait(0.15)
        now[0] = datetime(2026, 1, 2, 3, 0, 1)
        assert ran.wait(5)
    finally:
        nightly.stop()
    assert not nightly.running


def test_stopping_a_nightly_that_never_started_is_harmless():
    exporter.Nightly(lambda: None, time(3, 0)).stop()


# -- settings -----------------------------------------------------------------------------------

def test_export_is_off_unless_a_directory_is_set():
    s = Settings()
    assert s.export_dir is None and s.export_at == "03:00"
    s.validate()


def test_export_settings_come_from_the_environment():
    s = Settings.from_env({"CARDINAL_EXPORT_DIR": "/srv/export", "CARDINAL_EXPORT_AT": "04:30"})
    assert s.export_dir == Path("/srv/export") and s.export_at == "04:30" and s.export_time == time(4, 30)
    assert Settings.from_env({"CARDINAL_EXPORT_DIR": "/srv/export"}).export_at == "03:00"
    assert Settings.from_env({}).export_dir is None


@pytest.mark.parametrize("bad", ["3am", "25:00", "03:60", "3:00:00", "03-00", "0300", "24:00"])
def test_a_time_that_is_not_hh_mm_is_refused(bad):
    with pytest.raises(SettingsError, match="CARDINAL_EXPORT_AT"):
        Settings(export_dir=Path("/srv/export"), export_at=bad).validate()


@pytest.mark.parametrize("good, parsed", [("00:00", time(0, 0)), ("03:00", time(3, 0)), ("23:59", time(23, 59))])
def test_the_edges_of_the_day_are_valid(good, parsed):
    s = Settings(export_dir=Path("/srv/export"), export_at=good)
    s.validate()
    assert s.export_time == parsed


def test_an_export_directory_that_is_a_file_is_refused(tmp_path):
    target = tmp_path / "a-file"
    target.write_text("x", encoding="utf-8")
    with pytest.raises(SettingsError, match="CARDINAL_EXPORT_DIR"):
        Settings(export_dir=target).validate()


def test_serve_takes_the_export_flags(monkeypatch, tmp_path):
    seen: list[Settings] = []
    monkeypatch.setattr("cardinal.server.runner.run", lambda s: seen.append(s) or 0)
    monkeypatch.delenv("CARDINAL_EXPORT_DIR", raising=False)
    monkeypatch.delenv("CARDINAL_EXPORT_AT", raising=False)
    assert cli.main(["serve", "--export-dir", str(tmp_path / "x"), "--export-at", "04:15"]) == 0
    assert (seen[0].export_dir, seen[0].export_at) == (tmp_path / "x", "04:15")


def test_serve_flags_win_over_the_environment(monkeypatch, tmp_path):
    seen: list[Settings] = []
    monkeypatch.setattr("cardinal.server.runner.run", lambda s: seen.append(s) or 0)
    monkeypatch.setenv("CARDINAL_EXPORT_DIR", str(tmp_path / "env"))
    monkeypatch.setenv("CARDINAL_EXPORT_AT", "01:00")
    cli.main(["serve", "--export-dir", str(tmp_path / "flag")])
    assert (seen[0].export_dir, seen[0].export_at) == (tmp_path / "flag", "01:00")


# -- the service ---------------------------------------------------------------------------------

def test_the_service_runs_the_nightly_export_while_it_is_up(tmp_path):
    from fastapi.testclient import TestClient

    app = create_app(Settings(data_dir=tmp_path / "data", export_dir=tmp_path / "export", export_at="04:00"))
    assert app.state.nightly.due.time() == time(4, 0) and not app.state.nightly.running
    with TestClient(app):
        assert app.state.nightly.running
    assert not app.state.nightly.running


def test_the_service_has_no_nightly_export_without_a_directory(tmp_path):
    from fastapi.testclient import TestClient

    app = create_app(Settings(data_dir=tmp_path / "data"))
    assert app.state.nightly is None
    with TestClient(app):
        pass


def test_the_nightly_export_exports_the_services_own_database(tmp_path):
    from fastapi.testclient import TestClient

    settings = Settings(data_dir=tmp_path / "data", export_dir=tmp_path / "export")
    app = create_app(settings)
    with TestClient(app):
        put(app.state.db, lesson_doc(("ch-one", [pub(helpers.concept("c-one"))])))
        app.state.nightly.tick(datetime(2999, 1, 1, 12, 0))
    assert (tmp_path / "export" / COURSE / f"{LESSON}.json").is_file()
