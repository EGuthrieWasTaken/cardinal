"""Task 2.1: every card change is a revision, learners see the last published one, and an M1 database migrates."""

from __future__ import annotations

import json
import sqlite3

import pytest

import helpers
from cardinal.server import catalog, progress, revisions
from cardinal.server.db import Database, _statements, migration_files, now
from serverkit import make_lesson

COURSE, LESSON = "a-course", "a-lesson"


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


def rows(db, sql, *args):
    with db.connect() as con:
        return [dict(r) for r in con.execute(sql, args)]


def store(db, *lessons, **kw):
    with db.write() as con:
        for lesson in lessons:
            catalog.import_lesson(con, lesson, **kw)


def revs_of(db, card, course=COURSE):
    return rows(db, "SELECT rev, op, client, lesson_id, chapter_id, deleted FROM card_revisions "
                    "WHERE course_id = ? AND card_id = ? ORDER BY rev", course, card)


def two_chapters(**cards):
    """A lesson of two chapters; published cards unless a card asks for `status="draft"`."""
    lesson = helpers.lesson(chapters=[
        {"id": "ch-one", "title": "One", "cards": [helpers.concept("c-one", status="published"),
                                                    helpers.mc("q-one", status="published"),
                                                    helpers.concept("c-draft", status="draft")]},
        {"id": "ch-two", "title": "Two", "cards": [helpers.numeric("q-num", status="published")]},
    ])
    return lesson


# -- the M1 database ---------------------------------------------------------------------------

def build_m1_database(data_dir):
    """What an M1 server left behind: migration 001 only, with a lesson, answers and a place in it."""
    database = Database(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    version, name, sql = migration_files()[0]
    assert version == 1
    with database.connect() as con:
        con.execute("PRAGMA journal_mode = WAL")
        con.execute("CREATE TABLE schema_migrations (version INTEGER PRIMARY KEY, name TEXT NOT NULL, applied_at TEXT NOT NULL)")
        for statement in _statements(sql):
            con.execute(statement)
        con.execute("INSERT INTO schema_migrations VALUES (1, ?, ?)", (name, "2026-12-10T00:00:00.000000Z"))
        lesson = two_chapters()
        con.execute("INSERT INTO courses (id, code, title) VALUES (?, 'X 1', 'A course')", (COURSE,))
        con.execute("INSERT INTO lessons VALUES (?, ?, 'A lesson', 0, 1, ?, '2026-12-10T08:00:00.000000Z')",
                    (COURSE, LESSON, json.dumps(lesson["course"])))
        for ci, ch in enumerate(lesson["chapters"]):
            con.execute("INSERT INTO chapters VALUES (?, ?, ?, ?, ?)", (COURSE, LESSON, ch["id"], ch["title"], ci))
            for pi, card in enumerate(ch["cards"]):
                con.execute("INSERT INTO cards VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (COURSE, card["id"], LESSON, ch["id"], pi, card["type"], card["status"],
                             int(catalog.is_quiz_only(card)), catalog.fingerprint(card), json.dumps(card)))
        fp = lambda cid: catalog.fingerprint(next(c for ch in lesson["chapters"] for c in ch["cards"] if c["id"] == cid))
        attempt = ("INSERT INTO attempts (course_id, lesson_id, card_id, fingerprint, mode, answer_index, answer_number, "
                   "answer_raw, correct, misconception, device_id, device_label, source, at) "
                   "VALUES (?, ?, ?, ?, 'lesson', ?, ?, ?, ?, NULL, 'dev', 'phone', 'player', ?)")
        con.execute(attempt, (COURSE, LESSON, "q-one", fp("q-one"), 0, None, None, 1, "2026-12-11T09:00:00.000000Z"))
        con.execute(attempt, (COURSE, LESSON, "q-num", "0" * 16, None, 0.5, "0.5", 0, "2026-12-11T09:05:00.000000Z"))  # answered under an older key
        con.execute(attempt, (COURSE, LESSON, "gone", "f" * 16, 1, None, None, 0, "2026-12-11T09:10:00.000000Z"))  # a card since removed
        con.execute("INSERT INTO seen VALUES (?, 'c-one', ?, '2026-12-11T08:59:00.000000Z')", (COURSE, LESSON))
    return database


@pytest.fixture
def m1(tmp_path):
    return build_m1_database(tmp_path / "m1-data")


def test_the_migration_applies_to_an_m1_database_and_nothing_else_is_lost(m1):
    before = rows(m1, "SELECT id, lesson_id, chapter_id, position, status, fingerprint, data FROM cards ORDER BY id")
    assert m1.prepare() == [v for v, _, _ in migration_files() if v > 1]
    after = rows(m1, "SELECT id, lesson_id, chapter_id, position, status, fingerprint, data FROM cards ORDER BY id")
    assert after == before
    assert len(rows(m1, "SELECT * FROM attempts")) == 3
    assert len(rows(m1, "SELECT * FROM seen")) == 1


def test_every_m1_card_gets_a_first_revision_that_says_it_came_from_the_migration(m1):
    m1.prepare()
    firsts = rows(m1, "SELECT card_id, rev, op, client, time, deleted, content_json FROM card_revisions ORDER BY card_id")
    assert [r["card_id"] for r in firsts] == ["c-draft", "c-one", "q-num", "q-one"]
    assert {(r["rev"], r["op"], r["client"], r["deleted"]) for r in firsts} == {(1, "import", "migration", 0)}
    assert {r["time"] for r in firsts} == {"2026-12-10T08:00:00.000000Z"}  # when the lesson was imported
    cards = {r["id"]: r["data"] for r in rows(m1, "SELECT id, data FROM cards")}
    assert {r["card_id"]: r["content_json"] for r in firsts} == cards


def test_published_m1_cards_point_at_their_first_revision_and_drafts_at_none(m1):
    m1.prepare()
    pointers = {r["id"]: (r["latest_rev"], r["published_rev"]) for r in rows(m1, "SELECT id, latest_rev, published_rev FROM cards")}
    assert pointers == {"c-one": (1, 1), "q-one": (1, 1), "q-num": (1, 1), "c-draft": (1, None)}


def test_an_m1_attempt_gets_the_revision_it_was_made_against_when_that_is_known(m1):
    m1.prepare()
    revs = {r["card_id"]: r["rev"] for r in rows(m1, "SELECT card_id, rev FROM attempts")}
    assert revs["q-one"] == 1          # same answer key as revision 1
    assert revs["q-num"] is None       # answered under a key no revision holds
    assert revs["gone"] is None        # the card no longer exists


def test_the_study_state_of_an_m1_database_is_the_same_after_migrating(m1):
    m1.prepare()
    with m1.connect() as con:
        state = progress.lesson_state(con, COURSE, LESSON)
    assert state["stale"] == ["q-num"]
    assert set(state["answers"]) == {"q-one"} and state["answers"]["q-one"]["correct"] is True
    assert state["seen"] == {"c-one": True}
    total = state["summary"]["lesson"]
    assert (total["published"], total["correct"], total["wrong"]) == (3, 1, 0)  # the draft card is not counted


def test_a_second_start_applies_nothing_more(m1):
    m1.prepare()
    assert m1.prepare() == []
    assert len(rows(m1, "SELECT * FROM card_revisions")) == 4


# -- append-only --------------------------------------------------------------------------------

def test_a_revision_cannot_be_changed(db):
    store(db, two_chapters())
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        with db.write() as con:
            con.execute("UPDATE card_revisions SET client = 'someone else' WHERE card_id = 'q-one'")


def test_a_revision_cannot_be_removed(db):
    store(db, two_chapters())
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        with db.write() as con:
            con.execute("DELETE FROM card_revisions WHERE card_id = 'q-one'")
    assert revs_of(db, "q-one")


# -- importing records revisions ---------------------------------------------------------------

def test_importing_a_lesson_records_one_revision_per_card(db):
    store(db, two_chapters(), client="a test")
    for card in ("c-one", "q-one", "c-draft", "q-num"):
        [first] = revs_of(db, card)
        assert (first["rev"], first["op"], first["client"], first["deleted"]) == (1, "import", "a test", 0)


def test_the_pointers_follow_the_status_of_the_revisions(db):
    store(db, two_chapters())
    pointers = {r["id"]: (r["latest_rev"], r["published_rev"]) for r in rows(db, "SELECT id, latest_rev, published_rev FROM cards")}
    assert pointers == {"c-one": (1, 1), "q-one": (1, 1), "q-num": (1, 1), "c-draft": (1, None)}


def test_importing_the_same_lesson_again_records_nothing_and_changes_nothing(db):
    store(db, two_chapters())
    before = rows(db, "SELECT * FROM card_revisions ORDER BY card_id, rev")
    store(db, two_chapters())
    assert rows(db, "SELECT * FROM card_revisions ORDER BY card_id, rev") == before


def test_importing_a_changed_card_records_one_revision_for_that_card_alone(db):
    store(db, two_chapters())
    changed = two_chapters()
    changed["chapters"][0]["cards"][1]["explanation"] = "A better reason."
    store(db, changed, client="a later import")
    assert [r["rev"] for r in revs_of(db, "q-one")] == [1, 2]
    assert revs_of(db, "q-one")[1]["client"] == "a later import"
    for untouched in ("c-one", "c-draft", "q-num"):
        assert len(revs_of(db, untouched)) == 1


def test_a_card_that_changes_chapter_in_an_import_records_a_move(db):
    store(db, two_chapters())
    changed = two_chapters()
    card = changed["chapters"][0]["cards"].pop(0)  # c-one
    changed["chapters"][1]["cards"].append(card)
    store(db, changed)
    last = revs_of(db, "c-one")[-1]
    assert (last["rev"], last["op"], last["chapter_id"]) == (2, "import", "ch-two")


def test_a_card_that_only_shifts_position_records_nothing(db):
    store(db, two_chapters())
    changed = two_chapters()
    changed["chapters"][0]["cards"].insert(0, helpers.concept("c-new", status="published"))
    store(db, changed)
    assert [len(revs_of(db, c)) for c in ("c-one", "q-one", "c-draft")] == [1, 1, 1]
    assert len(revs_of(db, "c-new")) == 1


def test_a_card_left_out_of_an_import_is_deleted_with_a_revision_that_keeps_its_content(db):
    store(db, two_chapters())
    changed = two_chapters()
    changed["chapters"][0]["cards"].pop(2)  # c-draft
    store(db, changed, client="a pruning import")
    last = revs_of(db, "c-draft")[-1]
    assert (last["rev"], last["op"], last["deleted"], last["client"]) == (2, "delete", 1, "a pruning import")
    assert rows(db, "SELECT * FROM cards WHERE id = 'c-draft'") == []
    kept = rows(db, "SELECT content_json FROM card_revisions WHERE card_id = 'c-draft' AND rev = 2")[0]["content_json"]
    assert json.loads(kept)["id"] == "c-draft"


def test_a_lesson_imported_with_no_cards_at_all_deletes_every_card_it_held(db):
    store(db, two_chapters())
    empty = two_chapters()
    for chapter in empty["chapters"]:
        chapter["cards"] = []
    store(db, empty, client="an emptying import")
    assert rows(db, "SELECT id FROM cards") == []
    for card in ("c-one", "q-one", "c-draft", "q-num"):
        last = revs_of(db, card)[-1]
        assert (last["op"], last["deleted"]) == ("delete", 1)
    with db.connect() as con:
        assert revisions.is_reserved(con, COURSE, "q-one")


def test_a_card_moved_to_another_lesson_in_one_batch_is_a_move_and_not_a_delete(db, tmp_path):
    first = make_lesson({"ch": [helpers.concept("c-a"), helpers.concept("c-b")]}, lesson_id="first")
    second = make_lesson({"ch": [helpers.concept("c-c")]}, lesson_id="second")
    with db.write() as con:
        catalog.import_lesson(con, first)
        catalog.import_lesson(con, second)
    moved_first = make_lesson({"ch": [helpers.concept("c-a")]}, lesson_id="first")
    moved_second = make_lesson({"ch": [helpers.concept("c-c"), helpers.concept("c-b")]}, lesson_id="second")
    batch = frozenset({(COURSE, "first"), (COURSE, "second")})
    with db.write() as con:
        catalog.import_lesson(con, moved_first, batch=batch)
        catalog.import_lesson(con, moved_second, batch=batch)
    history = revs_of(db, "c-b")
    assert [(r["rev"], r["op"], r["lesson_id"], r["deleted"]) for r in history] == [(1, "import", "first", 0), (2, "import", "second", 0)]


# -- what learners see -------------------------------------------------------------------------

def test_learners_see_only_published_cards(db):
    store(db, two_chapters())
    seen = [r["id"] for r in rows(db, "SELECT id FROM learner_cards ORDER BY position, id")]
    assert sorted(seen) == ["c-one", "q-num", "q-one"]


def test_an_attempt_records_the_revision_the_learner_saw(db):
    store(db, two_chapters())
    changed = two_chapters()
    changed["chapters"][0]["cards"][1]["explanation"] = "Reworded."  # q-one: revision 2, published
    store(db, changed)
    with db.write() as con:
        progress.record_attempt(con, COURSE, "q-one", mode="lesson", answer={"choice": 0}, correct=True,
                                misconception=None, device=progress.Device())
    [attempt] = rows(db, "SELECT card_id, rev FROM attempts")
    assert attempt == {"card_id": "q-one", "rev": 2}


def test_an_attempt_on_a_card_nobody_has_published_is_refused(db):
    store(db, two_chapters())
    with pytest.raises(progress.NotFound):
        with db.write() as con:
            progress.record_attempt(con, COURSE, "c-draft", mode="lesson", answer={}, correct=True,
                                    misconception=None, device=progress.Device())


def test_the_export_holds_every_card_and_the_published_view_only_the_published_ones(db):
    store(db, two_chapters())
    with db.connect() as con:
        everything = catalog.export_lesson(con, COURSE, LESSON)
        published = catalog.export_lesson(con, COURSE, LESSON, published=True)
    ids = lambda doc: [c["id"] for ch in doc["chapters"] for c in ch["cards"]]
    assert ids(everything) == ["c-one", "q-one", "c-draft", "q-num"]
    assert ids(published) == ["c-one", "q-one", "q-num"]
    assert [ch["id"] for ch in published["chapters"]] == ["ch-one", "ch-two"]


def test_the_working_copy_of_a_card_is_its_latest_revision(db):
    store(db, two_chapters())
    [row] = rows(db, "SELECT c.data, r.content_json FROM cards c JOIN card_revisions r "
                     "ON r.course_id = c.course_id AND r.card_id = c.id AND r.rev = c.latest_rev WHERE c.id = 'q-one'")
    assert row["data"] == row["content_json"]


def test_helpers_report_whether_an_id_is_reserved(db):
    store(db, two_chapters())
    with db.connect() as con:
        assert revisions.is_reserved(con, COURSE, "q-one") is False  # in use, not reserved
        assert revisions.is_reserved(con, COURSE, "never-existed") is False
    changed = two_chapters()
    changed["chapters"][0]["cards"].pop(2)
    store(db, changed)
    with db.connect() as con:
        assert revisions.is_reserved(con, COURSE, "c-draft") is True
