"""Task 6.1: `export_now` runs the export on demand, over either transport."""

from __future__ import annotations

import subprocess
import sys

import pytest
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters

import helpers
from authoringkit import COURSE, LESSON, lesson_doc, pub, put
from cardinal.mcp_server import build_server
from cardinal.server import catalog
from cardinal.server.db import Database
from mcpkit import data_of, run, text_of, tool
from serverkit import ROOT, clean_env


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


@pytest.fixture
def out(tmp_path):
    return tmp_path / "export"


def add(db, lesson: str = LESSON):
    put(db, lesson_doc(("ch-one", [pub(helpers.concept(f"c-{lesson}")), helpers.mc(f"q-{lesson}")]), lesson_id=lesson))


@pytest.mark.parametrize("transport", ["http", "stdio"])
def test_export_now_writes_the_lessons_and_says_what_it_wrote(db, out, transport):
    add(db, "first")
    add(db, "second")
    result = tool(db, "export_now", export_dir=out, transport=transport)
    assert not result.is_error, text_of(result)
    data = data_of(result)
    assert sorted(data["written"]) == [f"{COURSE}/course.json", f"{COURSE}/first.json", f"{COURSE}/second.json"]
    assert (data["lessons"], data["unchanged"], data["problems"], data["commit"]) == (2, 0, [], None)
    with db.connect() as con:
        assert (out / COURSE / "first.json").read_text(encoding="utf-8") == catalog.export_text(con, COURSE, "first")


def test_export_now_again_writes_nothing(db, out):
    add(db)
    tool(db, "export_now", export_dir=out)
    data = data_of(tool(db, "export_now", export_dir=out))
    assert data["written"] == [] and data["unchanged"] == 2 and data["lessons"] == 1


def test_export_now_sees_an_edit_made_since_the_last_export(db, out):
    add(db)
    tool(db, "export_now", export_dir=out)
    tool(db, "update_card", course=COURSE, card=f"q-{LESSON}", set={"title": "A new title"})
    data = data_of(tool(db, "export_now", export_dir=out))
    assert data["written"] == [f"{COURSE}/{LESSON}.json"]
    assert "A new title" in (out / COURSE / f"{LESSON}.json").read_text(encoding="utf-8")


def test_export_now_commits_when_the_directory_is_a_git_working_tree(db, out):
    out.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=out, check=True)
    add(db)
    first = data_of(tool(db, "export_now", export_dir=out))
    assert first["commit"] and first["problems"] == []
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=out, capture_output=True, text=True, check=True).stdout
    assert head.startswith(first["commit"])
    second = data_of(tool(db, "export_now", export_dir=out))
    assert second["written"] == [] and second["commit"] is None


def test_export_now_without_a_directory_says_how_to_set_one(db):
    result = tool(db, "export_now")
    assert result.is_error
    text = text_of(result)
    assert "CARDINAL_EXPORT_DIR" in text and "fix:" in text


def test_export_now_reports_a_lesson_it_cannot_write(db, out):
    add(db, "first")
    add(db, "course")
    data = data_of(tool(db, "export_now", export_dir=out))
    assert data["lessons"] == 1 and len(data["problems"]) == 1 and "course.json" in data["problems"][0]


def test_export_now_refuses_a_directory_that_is_a_file(db, tmp_path):
    add(db)
    target = tmp_path / "a-file"
    target.write_text("x", encoding="utf-8")
    result = tool(db, "export_now", export_dir=target)
    assert result.is_error and "not a directory" in text_of(result) and "fix:" in text_of(result)


def test_export_now_is_listed_with_what_it_does(db):
    import asyncio

    from mcp.client import Client

    async def listed():
        async with Client(build_server(db, transport="http"), mode="legacy") as c:
            return {t.name: t for t in (await c.list_tools()).tools}

    entry = asyncio.run(listed())["export_now"]
    assert "export" in entry.description.lower() and "unchanged" in entry.description.lower()


# -- `cardinal mcp` finds its export directory from a flag or the environment --------------------

def over_stdio(data_dir, tool_name, *args, env=None):
    """Call a tool on `cardinal mcp` started as an agent's client would start it."""
    params = StdioServerParameters(
        command=sys.executable, args=["-m", "cardinal.cli", "mcp", "--data-dir", str(data_dir), *args],
        env=clean_env(env), cwd=str(ROOT),
    )

    async def go():
        async with Client(params) as client:
            return await client.call_tool(tool_name, {})

    return run(go)


def test_cardinal_mcp_exports_to_the_directory_named_by_a_flag(db, out, tmp_path):
    add(db)
    result = over_stdio(tmp_path / "data", "export_now", "--export-dir", str(out))
    assert not result.is_error, text_of(result)
    assert (out / COURSE / f"{LESSON}.json").is_file()
    assert data_of(result)["lessons"] == 1


def test_cardinal_mcp_exports_to_the_directory_named_by_the_environment(db, out, tmp_path):
    add(db)
    result = over_stdio(tmp_path / "data", "export_now", env={"CARDINAL_EXPORT_DIR": str(out)})
    assert not result.is_error, text_of(result)
    assert (out / COURSE / f"{LESSON}.json").is_file()


def test_cardinal_mcp_without_a_directory_says_how_to_set_one(db, tmp_path):
    add(db)
    result = over_stdio(tmp_path / "data", "export_now")
    assert result.is_error and "CARDINAL_EXPORT_DIR" in text_of(result)
