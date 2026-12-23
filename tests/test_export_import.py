"""Task 6.3: importing an export creates no revisions, and only a card that differs gets one."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import helpers
from authoringkit import COURSE, LESSON, lesson_doc, pub, put
from cardinal import cli, content
from cardinal.server import catalog, exporter
from cardinal.server.db import Database
from cardinal.validation.runner import lesson_files as validated_files, validate_path
from mcpkit import tool


def make_db(path) -> Database:
    database = Database(path)
    database.prepare()
    return database


@pytest.fixture
def db(tmp_path):
    return make_db(tmp_path / "data")


@pytest.fixture
def out(tmp_path):
    return tmp_path / "export"


def rows(db, sql, *args):
    with db.connect() as con:
        return [dict(r) for r in con.execute(sql, args)]


def snapshot(db) -> dict[str, list[dict]]:
    """Every card and every revision, as stored. (A lesson's `imported_at` moves on each import, by design.)"""
    return {
        "cards": rows(db, "SELECT * FROM cards ORDER BY course_id, id"),
        "revisions": rows(db, "SELECT * FROM card_revisions ORDER BY course_id, card_id, rev"),
        "chapters": rows(db, "SELECT * FROM chapters ORDER BY course_id, lesson_id, position"),
    }


def export(db, out):
    with db.connect() as con:
        return exporter.export_all(con, out)


def reimport(db, folder: Path):
    return catalog.import_files(db, catalog.lesson_files(folder))


def populate(db):
    """Published cards, drafts, a held-back edit, a card in another chapter and a deleted card, in three lessons."""

    def first(*extra):
        return lesson_doc(
            ("ch-one", [pub(helpers.concept("c-live")), pub(helpers.mc("q-live")), helpers.concept("c-draft"),
                        pub(helpers.concept("c-held")), *extra]),
            ("ch-two", [pub(helpers.numeric("n-live"))]),
            lesson_id="first", acronyms=("PDF",),
        )

    put(db, first(pub(helpers.concept("c-gone"))))
    put(db, first())  # c-gone is deleted; its id stays reserved
    put(db, lesson_doc(("ch-a", [pub(helpers.concept("c-other"))]), lesson_id="second"))
    put(db, lesson_doc(("ch-x", [pub(helpers.concept("c-b-one"))]), lesson_id="third", course_id="b-course"))
    # c-held is published and then edited into something validation refuses: it is saved as a draft while
    # learners keep the text they were shown (a held-back edit).
    tool(db, "update_card", course=COURSE, card="c-held", set={"title": ""})


@pytest.fixture
def populated(db, out):
    populate(db)
    export(db, out)
    return db


# -- the course records are not lessons ------------------------------------------------------------

def test_importing_a_folder_that_holds_an_export_reads_only_the_lesson_files(populated, out):
    names = sorted(p.relative_to(out).as_posix() for p in catalog.lesson_files(out))
    assert names == [f"{COURSE}/first.json", f"{COURSE}/second.json", "b-course/third.json"]


def test_validating_an_export_folder_checks_only_the_lesson_files(populated, out):
    assert sorted(p.relative_to(out).as_posix() for p in validated_files(out)) == [
        f"{COURSE}/first.json", f"{COURSE}/second.json", "b-course/third.json"]
    report = validate_path(out)
    assert [(f.file, f.card_id) for f in report.errors] == [(f"{COURSE}/first.json", "c-held")]  # the held-back draft, below


def test_a_file_named_course_json_that_is_a_lesson_is_still_a_lesson(tmp_path):
    folder = tmp_path / "lessons"
    folder.mkdir()
    doc = lesson_doc(("ch-one", [pub(helpers.concept("c-one"))]), lesson_id="course")
    (folder / "course.json").write_text(content.dumps(doc), encoding="utf-8")
    assert [p.name for p in catalog.lesson_files(folder)] == ["course.json"]
    assert [p.name for p in validated_files(folder)] == ["course.json"]


def test_a_course_json_that_is_not_json_is_left_for_validation_to_report(tmp_path):
    folder = tmp_path / "lessons"
    folder.mkdir()
    (folder / "course.json").write_text("{not json", encoding="utf-8")
    assert [p.name for p in validated_files(folder)] == ["course.json"]
    assert any("not valid JSON" in f.message for f in validate_path(folder).errors)


def test_a_broken_file_with_any_other_name_is_still_a_lesson_file_so_validation_can_report_it(tmp_path):
    folder = tmp_path / "lessons"
    folder.mkdir()
    (folder / "other.json").write_text('{"id": "x"}', encoding="utf-8")
    assert [p.name for p in catalog.lesson_files(folder)] == ["other.json"]
    assert [p.name for p in validated_files(folder)] == ["other.json"]
    assert validate_path(folder).errors


def test_a_course_json_that_is_a_list_is_left_for_validation_to_report(tmp_path):
    folder = tmp_path / "lessons"
    folder.mkdir()
    (folder / "course.json").write_text("[]", encoding="utf-8")
    assert [p.name for p in validated_files(folder)] == ["course.json"]
    assert validate_path(folder).errors


def test_naming_a_file_imports_it_whatever_it_is_called(tmp_path):
    path = tmp_path / "course.json"
    path.write_text(content.dumps(lesson_doc(("ch-one", [pub(helpers.concept("c-one"))]))), encoding="utf-8")
    assert catalog.lesson_files(path) == [path]


def test_the_m0_catalog_is_still_not_a_lesson(tmp_path):
    folder = tmp_path / "lessons"
    folder.mkdir()
    (folder / "index.json").write_text(json.dumps({"lessons": []}), encoding="utf-8")
    (folder / "one.json").write_text(content.dumps(lesson_doc(("ch-one", [pub(helpers.concept("c-one"))]))), encoding="utf-8")
    assert [p.name for p in catalog.lesson_files(folder)] == ["one.json"]
    assert [p.name for p in validated_files(folder)] == ["one.json"]


def test_a_course_record_is_for_reference_and_changing_it_changes_nothing_on_import(populated, out):
    path = out / COURSE / "course.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    path.write_text(json.dumps({**record, "title": "Edited in the record"}), encoding="utf-8")
    before = snapshot(populated)
    reimport(populated, out)
    assert snapshot(populated) == before
    assert rows(populated, "SELECT title FROM courses WHERE id = ?", COURSE) == [{"title": "A course"}]


# -- re-importing an export is a no-op --------------------------------------------------------------

def test_the_fixture_has_the_cases_that_could_go_wrong(populated):
    states = {r["card_id"]: r for r in rows(populated, "SELECT card_id, MAX(rev) AS latest FROM card_revisions GROUP BY card_id")}
    held = rows(populated, "SELECT latest_rev, published_rev FROM cards WHERE id = 'c-held'")[0]
    assert held["latest_rev"] > held["published_rev"] > 0, "a held-back edit"
    assert rows(populated, "SELECT published_rev FROM cards WHERE id = 'c-draft'") == [{"published_rev": None}]
    assert rows(populated, "SELECT id FROM cards WHERE id = 'c-gone'") == []
    assert any(r["deleted"] for r in rows(populated, "SELECT deleted FROM card_revisions WHERE card_id = 'c-gone'"))
    assert states["c-gone"]["latest"] >= 2


def test_reimporting_the_latest_export_creates_no_revisions(populated, out):
    before = snapshot(populated)
    results = reimport(populated, out)
    assert len(results) == 3
    after = snapshot(populated)
    assert after["revisions"] == before["revisions"]
    assert after == before


def test_a_second_export_after_a_reimport_is_identical(populated, out, tmp_path):
    reimport(populated, out)
    again = tmp_path / "again"
    export(populated, again)
    assert {p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*.json")} == {
        p.relative_to(again).as_posix(): p.read_bytes() for p in again.rglob("*.json")}


def test_the_cli_import_of_an_export_folder_creates_no_revisions(populated, out, tmp_path, capsys):
    before = snapshot(populated)
    assert cli.main(["import", str(out), "--data-dir", str(tmp_path / "data")]) == 0
    assert "3 lesson(s) imported" in capsys.readouterr().out
    assert snapshot(populated) == before


def test_the_cli_validate_reports_the_held_back_draft_as_the_error_it_is(populated, out, capsys):
    assert cli.main(["validate", str(out)]) == 1
    text = capsys.readouterr().out
    assert "c-held" in text and "course.json" not in text


# -- an export can hold drafts that validation refuses, and must still come back in --------------

def test_an_export_with_a_held_back_draft_is_imported_by_the_cli_and_the_draft_is_named(populated, out, tmp_path, capsys):
    before = snapshot(populated)
    assert cli.main(["import", str(out), "--data-dir", str(tmp_path / "data")]) == 0
    seen = capsys.readouterr()
    assert "3 lesson(s) imported" in seen.out
    assert "c-held" in seen.out and "WARNING" in seen.out and "cannot be published until" in seen.out
    assert snapshot(populated) == before


def test_such_an_export_restores_into_an_empty_database(populated, out, tmp_path, capsys):
    fresh = tmp_path / "fresh"
    assert cli.main(["import", str(out), "--data-dir", str(fresh)]) == 0
    restored = make_db(fresh)
    assert rows(restored, "SELECT status FROM cards WHERE id = 'c-held'") == [{"status": "draft"}]
    assert rows(restored, "SELECT data FROM cards WHERE id = 'c-held'") == rows(populated, "SELECT data FROM cards WHERE id = 'c-held'")


def test_an_error_in_a_published_card_still_stops_the_import(populated, out, tmp_path, capsys):
    before = snapshot(populated)
    edit_file(out / COURSE / "first.json", lambda d: card_in(d, "q-live").update(title=""))
    assert cli.main(["import", str(out), "--data-dir", str(tmp_path / "data")]) == 1
    seen = capsys.readouterr()
    assert "q-live" in seen.out and "nothing was imported" in seen.err
    assert snapshot(populated) == before


def test_an_error_on_the_lesson_itself_still_stops_the_import(populated, out, tmp_path, capsys):
    edit_file(out / COURSE / "second.json", lambda d: d.pop("title"))
    assert cli.main(["import", str(out), "--data-dir", str(tmp_path / "data")]) == 1
    assert "nothing was imported" in capsys.readouterr().err


def test_a_card_id_used_in_two_files_still_stops_the_import_even_for_drafts(populated, out, tmp_path, capsys):
    edit_file(out / COURSE / "second.json", lambda d: d["chapters"][0]["cards"].append(
        {**card_in(json.loads((out / COURSE / "first.json").read_text(encoding="utf-8")), "c-draft")}))
    assert cli.main(["import", str(out), "--data-dir", str(tmp_path / "data")]) == 1


def test_validate_path_can_let_drafts_fail_and_says_what_it_let_through(populated, out):
    strict = validate_path(out)
    lenient = validate_path(out, drafts_may_fail=True)
    assert [f.card_id for f in strict.errors] == ["c-held"] and lenient.errors == []
    [note] = [f for f in lenient.warnings if f.card_id == "c-held" and "published until" in f.message]
    assert note.file == f"{COURSE}/first.json" and "non-empty" in note.message


def test_importing_an_export_into_a_new_database_makes_one_revision_per_card_and_the_same_content(populated, out, tmp_path):
    fresh = make_db(tmp_path / "fresh")
    reimport(fresh, out)
    for table_card in ("c-live", "c-draft", "c-held", "q-live", "n-live", "c-other", "c-b-one"):
        mine = rows(populated, "SELECT data, lesson_id, chapter_id FROM cards WHERE id = ?", table_card)
        theirs = rows(fresh, "SELECT data, lesson_id, chapter_id FROM cards WHERE id = ?", table_card)
        assert mine == theirs, table_card
    revisions = rows(fresh, "SELECT card_id, COUNT(*) AS n, MIN(op) AS op FROM card_revisions GROUP BY card_id")
    assert {r["card_id"]: (r["n"], r["op"]) for r in revisions} == {
        c: (1, "import") for c in ("c-live", "c-draft", "c-held", "q-live", "n-live", "c-other", "c-b-one")}


# -- only a card that differs gets a revision -------------------------------------------------------

def edit_file(path: Path, mutate) -> None:
    doc = json.loads(path.read_text(encoding="utf-8"))
    mutate(doc)
    path.write_text(content.dumps(doc), encoding="utf-8")


def card_in(doc, card_id):
    return next(c for ch in doc["chapters"] for c in ch["cards"] if c["id"] == card_id)


def test_editing_one_card_in_an_exported_file_makes_exactly_one_revision(populated, out):
    before = snapshot(populated)
    edit_file(out / COURSE / "first.json", lambda d: card_in(d, "q-live").update(title="Edited in the file"))
    reimport(populated, out)
    after = snapshot(populated)
    new = [r for r in after["revisions"] if r not in before["revisions"]]
    assert [(r["card_id"], r["op"], r["rev"]) for r in new] == [("q-live", "import", 2)]
    assert json.loads(new[0]["content_json"])["title"] == "Edited in the file"
    unchanged = [c for c in after["cards"] if c["id"] != "q-live"]
    assert unchanged == [c for c in before["cards"] if c["id"] != "q-live"]


def test_moving_one_card_to_another_chapter_in_a_file_makes_one_revision_that_says_where(populated, out):
    before = snapshot(populated)

    def move(doc):
        card = card_in(doc, "c-live")
        doc["chapters"][0]["cards"].remove(card)
        doc["chapters"][1]["cards"].append(card)

    edit_file(out / COURSE / "first.json", move)
    reimport(populated, out)
    new = [r for r in snapshot(populated)["revisions"] if r not in before["revisions"]]
    assert [(r["card_id"], r["chapter_id"]) for r in new] == [("c-live", "ch-two")]


def test_a_card_removed_from_a_file_is_deleted_with_one_revision_and_the_others_are_untouched(populated, out):
    before = snapshot(populated)
    edit_file(out / COURSE / "second.json", lambda d: d["chapters"][0]["cards"].clear())
    reimport(populated, out)
    new = [r for r in snapshot(populated)["revisions"] if r not in before["revisions"]]
    assert [(r["card_id"], r["deleted"]) for r in new] == [("c-other", 1)]


def test_reordering_cards_in_a_file_makes_no_revisions(populated, out):
    before = snapshot(populated)
    edit_file(out / COURSE / "first.json", lambda d: d["chapters"][0]["cards"].reverse())
    reimport(populated, out)
    assert snapshot(populated)["revisions"] == before["revisions"]


def test_the_held_back_edit_stays_held_back_after_a_reimport(populated, out):
    before = rows(populated, "SELECT latest_rev, published_rev FROM cards WHERE id = 'c-held'")
    reimport(populated, out)
    assert rows(populated, "SELECT latest_rev, published_rev FROM cards WHERE id = 'c-held'") == before


def test_a_warning_on_a_draft_stays_an_ordinary_warning(tmp_path):
    folder = tmp_path / "lessons"
    folder.mkdir()
    doc = lesson_doc(("ch-one", [helpers.concept("c-draft", body="The PDF is a function.")]))
    (folder / "one.json").write_text(content.dumps(doc), encoding="utf-8")
    report = validate_path(folder, drafts_may_fail=True)
    assert report.errors == [] and [f.card_id for f in report.warnings] == ["c-draft"]
    assert not report.warnings[0].draft and "published until" not in report.warnings[0].message


def test_only_a_let_through_finding_says_so_in_json():
    from cardinal.validation.findings import ERROR, Finding

    finding = Finding(ERROR, "c-1", "title", "bad")
    assert "draft" not in finding.to_dict()
    assert Finding(ERROR, "c-1", "title", "bad", draft=True).to_dict()["draft"] is True
    assert finding.with_file("a.json").file == "a.json"
    assert Finding(ERROR, "c-1", "title", "bad", draft=True).with_file("a.json").draft is True
