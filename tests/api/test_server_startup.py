"""Tasks 1.1–1.4: settings, `cardinal serve`, migrations, import and export, health."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

import helpers
from cardinal import content
from cardinal.server import catalog
from cardinal.server.db import Database, migration_files
from cardinal.server.settings import Settings

ROOT = Path(__file__).resolve().parents[2]
SHIPPED = ROOT / "web" / "lessons"


# -- 1.1 serve ------------------------------------------------------------------------------

def clean_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    """The environment for a `cardinal` subprocess: no CARDINAL_* settings except those given."""
    import os

    env = {k: v for k, v in os.environ.items() if not k.startswith("CARDINAL_")}
    env.update(extra or {})
    return env


def cardinal(*args: str, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "cardinal.cli", *args], capture_output=True, text=True,
                          cwd=ROOT, env=clean_env(extra_env))


def _spawn(args: list[str], env_extra: dict[str, str] | None = None):
    return subprocess.Popen(
        [sys.executable, "-m", "cardinal.cli", "serve", *args],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=clean_env(env_extra), cwd=ROOT,
    )


def _wait_for_address(proc: subprocess.Popen, timeout: float = 20.0) -> str:
    deadline = time.time() + timeout
    seen = []
    while time.time() < deadline:
        line = proc.stdout.readline()
        if not line:
            if proc.poll() is not None:
                break
            continue
        seen.append(line)
        m = re.search(r"is running at (http://\S+)", line)
        if m:
            return m.group(1)
    raise AssertionError("cardinal serve did not print its address:\n" + "".join(seen))


def test_serve_answers_on_loopback_and_prints_its_address(tmp_path):
    proc = _spawn(["--port", "0", "--data-dir", str(tmp_path / "d")])
    try:
        url = _wait_for_address(proc)
        assert re.match(r"http://(localhost|127\.0\.0\.1):\d+/$", url)
        body = json.load(urllib.request.urlopen(url + "healthz", timeout=5))
        assert body["status"] == "ok"
        # the player, the API and the health check share the one port
        assert b"<title>" in urllib.request.urlopen(url, timeout=5).read()
        assert json.load(urllib.request.urlopen(url + "api/lessons", timeout=5)) == {"lessons": []}
    finally:
        proc.terminate()
        proc.wait(timeout=10)


def test_default_settings_listen_on_loopback_only():
    s = Settings()
    assert s.host == "127.0.0.1" and s.access_mode == "loopback"
    s.validate()


def test_settings_come_from_the_environment():
    s = Settings.from_env({"CARDINAL_PORT": "9001", "CARDINAL_DATA_DIR": "/srv/c", "CARDINAL_HOST": "0.0.0.0",
                           "CARDINAL_TOKEN": "x" * 24})
    assert (s.port, str(s.data_dir), s.host, s.access_mode) == (9001, "/srv/c", "0.0.0.0", "token")


def test_data_directory_is_created_on_first_start(make_client, data_dir):
    assert not data_dir.exists()
    make_client()
    assert (data_dir / "cardinal.db").is_file()


# -- 1.2 database ---------------------------------------------------------------------------

def test_migrations_apply_to_an_empty_data_directory(tmp_path):
    db = Database(tmp_path / "fresh")
    applied = db.prepare()
    assert applied == [v for v, _, _ in migration_files()] and applied
    with db.connect() as con:
        tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert {"courses", "lessons", "chapters", "cards", "attempts", "schema_migrations"} <= tables
        assert con.execute("PRAGMA journal_mode").fetchone()[0] == "wal"


def test_migrations_are_idempotent_on_restart(tmp_path):
    db = Database(tmp_path / "d")
    db.prepare()
    db.prepare()
    again = Database(tmp_path / "d")
    assert again.prepare() == []
    with again.connect() as con:
        rows = con.execute("SELECT version FROM schema_migrations").fetchall()
        assert [r[0] for r in rows] == [v for v, _, _ in migration_files()]


def test_restart_keeps_what_was_stored(tmp_path):
    db = Database(tmp_path / "d")
    db.prepare()
    with db.write() as con:
        catalog.import_lesson(con, helpers.lesson(helpers.mc(status="published")))
    Database(tmp_path / "d").prepare()
    with Database(tmp_path / "d").connect() as con:
        assert [x["lesson"] for x in catalog.list_lessons(con)] == ["a-lesson"]


def test_a_database_from_a_newer_cardinal_is_refused(tmp_path):
    db = Database(tmp_path / "d")
    db.prepare()
    with db.write() as con:
        con.execute("INSERT INTO schema_migrations (version, name, applied_at) VALUES (999, 'future', 'x')")
    with pytest.raises(Exception, match="newer cardinal"):
        Database(tmp_path / "d").prepare()


def test_a_failed_migration_leaves_no_partial_change(tmp_path, monkeypatch):
    from cardinal.server import db as dbmod

    real = dbmod.migration_files()
    broken = real + [(len(real) + 1, "broken", "CREATE TABLE half (a); SELECT * FROM nowhere;")]
    monkeypatch.setattr(dbmod, "migration_files", lambda: broken)
    d = Database(tmp_path / "d")
    with pytest.raises(Exception):
        d.prepare()
    with d.connect() as con:
        assert con.execute("SELECT name FROM sqlite_master WHERE name = 'half'").fetchone() is None
        assert con.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0] == len(real)


# -- 1.3 import and export ------------------------------------------------------------------

def test_importing_the_four_finals_lessons_and_exporting_them_is_byte_identical(tmp_path):
    files = catalog.lesson_files(SHIPPED)
    assert len(files) == 4
    db = Database(tmp_path / "d")
    db.prepare()
    catalog.import_files(db, files)
    with db.connect() as con:
        for f in files:
            lesson = content.read_lesson(f)
            exported = catalog.export_text(con, lesson["course"]["id"], lesson["id"])
            assert exported == f.read_text(encoding="utf-8"), f.name


def test_the_import_command_and_the_export_command_round_trip(tmp_path):
    out = tmp_path / "out"
    data = tmp_path / "data"
    run = cardinal
    r = run("import", str(SHIPPED), "--data-dir", str(data))
    assert r.returncode == 0, r.stderr + r.stdout
    assert "4 lesson(s) imported" in r.stdout
    r = run("export", str(out), "--data-dir", str(data))
    assert r.returncode == 0, r.stderr
    for f in catalog.lesson_files(SHIPPED):
        rel = f.relative_to(SHIPPED)
        assert (out / rel).read_text(encoding="utf-8") == f.read_text(encoding="utf-8")


def test_importing_again_updates_in_place(tmp_path):
    db = Database(tmp_path / "d")
    db.prepare()
    lesson = helpers.lesson(helpers.mc("q-a", status="published"))
    with db.write() as con:
        assert catalog.import_lesson(con, lesson).created is True
    lesson["chapters"][0]["cards"].append(helpers.mc("q-b", status="published"))
    with db.write() as con:
        result = catalog.import_lesson(con, lesson)
    assert result.created is False and result.cards == 2


def test_import_refuses_invalid_lessons_and_imports_nothing(tmp_path):
    bad = helpers.lesson(helpers.mc(correct=7))
    path = tmp_path / "bad.json"
    content.write_lesson(path, bad)
    r = cardinal("import", str(path), "--data-dir", str(tmp_path / "d"))
    assert r.returncode == 1 and "nothing was imported" in r.stderr
    assert not (tmp_path / "d" / "cardinal.db").exists()


def test_a_card_id_held_by_another_lesson_is_refused_unless_both_are_imported_together(tmp_path):
    db = Database(tmp_path / "d")
    db.prepare()
    a = helpers.lesson(helpers.mc("q-x", status="published"))
    b = helpers.lesson(helpers.mc("q-y", status="published"))
    b["id"] = "other-lesson"
    with db.write() as con:
        catalog.import_lesson(con, a)
        catalog.import_lesson(con, b)
    stolen = helpers.lesson(helpers.mc("q-x", status="published"))
    stolen["id"] = "other-lesson"
    stolen["chapters"][0]["cards"].append(helpers.mc("q-y", status="published"))
    with pytest.raises(catalog.CatalogError, match="q-x"):
        with db.write() as con:
            catalog.import_lesson(con, stolen)
    # moving the card is fine when its old lesson is imported in the same batch
    a["chapters"][0]["cards"] = [helpers.mc("q-z", status="published")]
    p1, p2 = tmp_path / "a.json", tmp_path / "b.json"
    content.write_lesson(p1, a)
    content.write_lesson(p2, stolen)
    catalog.import_files(db, [p1, p2])
    with db.connect() as con:
        assert [c["id"] for ch in catalog.export_lesson(con, "a-course", "other-lesson")["chapters"] for c in ch["cards"]] == ["q-x", "q-y"]


# -- 1.4 health -----------------------------------------------------------------------------

def test_healthz_reports_status_and_version_and_nothing_else(client, load):
    load(helpers.lesson(helpers.mc(status="published")))
    r = client.get("/healthz")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"status", "version"} and body["status"] == "ok" and body["version"]
    text = r.text.lower()
    assert "a-lesson" not in text and "lesson" not in text


def test_healthz_says_so_when_the_database_is_unreachable(client, monkeypatch):
    monkeypatch.setattr(client.app.state.db, "ping", lambda: False)
    r = client.get("/healthz")
    assert r.status_code == 503 and r.json()["status"] == "unavailable"
