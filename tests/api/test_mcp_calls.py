"""Task 1.3: the error convention, one transaction per call, and who made a change."""

from __future__ import annotations

import json

import pytest
from mcp.client import Client
from mcp.server.mcpserver import Context
from mcp_types import CallToolResult, Implementation

from cardinal.mcp_server import build_server
from cardinal.mcp_server.calls import Problem, ToolFailure
from cardinal.server.db import Database
from mcpkit import data_of, run, text_of


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


def courses(db) -> list[str]:
    with db.connect() as con:
        return [r["id"] for r in con.execute("SELECT id FROM courses ORDER BY id")]


def make_server(db, transport="http"):
    """A server with three test tools, written with the same helpers the real tools use."""
    server = build_server(db, transport=transport)
    box = server.cardinal

    @server.tool()
    def writes_then_fails(ctx: Context) -> CallToolResult:
        """Insert two rows, then fail on the second."""

        def work(call):
            call.con.execute("INSERT INTO courses (id, title) VALUES ('one', 'One')")
            raise ToolFailure(Problem("the second course clashes with the first", card="q-4", field="options",
                                      fix="give it a different id"))

        return box.write(ctx, work)

    @server.tool()
    def crashes_midway(ctx: Context) -> CallToolResult:
        """Insert a row, then hit a bug."""

        def work(call):
            call.con.execute("INSERT INTO courses (id, title) VALUES ('two', 'Two')")
            raise RuntimeError("a bug with a secret path /home/someone/x in its message")

        return box.write(ctx, work)

    @server.tool()
    def adds_a_course(ctx: Context, id: str) -> CallToolResult:
        """Insert one row and say who did it."""

        def work(call):
            call.con.execute("INSERT INTO courses (id, title) VALUES (?, ?)", (id, id.title()))
            return {"added": id, "client": call.client}

        return box.write(ctx, work)

    @server.tool()
    def reads_courses(ctx: Context) -> CallToolResult:
        """List the course ids."""
        return box.read(ctx, lambda call: {"courses": [r["id"] for r in call.con.execute("SELECT id FROM courses")]})

    @server.tool()
    def many_problems(ctx: Context) -> CallToolResult:
        """Fail with several problems at once."""

        def work(call):
            raise ToolFailure(
                Problem("is not a number", card="q-1", field="answer", fix="enter a number"),
                Problem("has no options", card="q-2", field="options"),
                Problem("is in no chapter", where="lesson `a-course/a-lesson`"),
            )

        return box.write(ctx, work)

    return server


async def call(server, tool, args=None, *, name="claude-code", mode="legacy"):
    async with Client(server, client_info=Implementation(name=name, version="1.0"), mode=mode) as client:
        return await client.call_tool(tool, args or {})


# -- the error convention ---------------------------------------------------------------------

def test_an_error_is_a_tool_result_that_names_the_card_and_field_and_says_how_to_fix_it(db):
    result = run(lambda: call(make_server(db), "writes_then_fails"))
    assert result.is_error
    assert text_of(result) == "card `q-4`, field `options`: the second course clashes with the first; fix: give it a different id"


def test_an_error_also_carries_its_parts_as_data(db):
    result = run(lambda: call(make_server(db), "writes_then_fails"))
    assert data_of(result) == {"errors": [{"card": "q-4", "field": "options",
                                           "problem": "the second course clashes with the first", "fix": "give it a different id"}]}


def test_several_problems_come_back_together_one_per_line(db):
    result = run(lambda: call(make_server(db), "many_problems"))
    assert result.is_error
    assert text_of(result).splitlines() == [
        "card `q-1`, field `answer`: is not a number; fix: enter a number",
        "card `q-2`, field `options`: has no options",
        "lesson `a-course/a-lesson`: is in no chapter",
    ]
    assert [e["card"] for e in data_of(result)["errors"]] == ["q-1", "q-2", None]


def test_an_unexpected_failure_shows_the_agent_no_internals(db):
    result = run(lambda: call(make_server(db), "crashes_midway"))
    assert result.is_error
    assert "secret path" not in text_of(result) and "/home/" not in text_of(result)


# -- one transaction per call -----------------------------------------------------------------

def test_a_failing_call_leaves_the_database_unchanged(db):
    run(lambda: call(make_server(db), "writes_then_fails"))
    assert courses(db) == []


def test_a_crash_midway_leaves_the_database_unchanged(db):
    run(lambda: call(make_server(db), "crashes_midway"))
    assert courses(db) == []


def test_a_call_that_succeeds_is_committed(db):
    result = run(lambda: call(make_server(db), "adds_a_course", {"id": "stats"}))
    assert not result.is_error and data_of(result)["added"] == "stats"
    assert courses(db) == ["stats"]


def test_a_failure_does_not_undo_an_earlier_call(db):
    async def both():
        server = make_server(db)
        await call(server, "adds_a_course", {"id": "stats"})
        await call(server, "writes_then_fails")

    run(both)
    assert courses(db) == ["stats"]


def test_a_read_sees_what_an_earlier_call_committed(db):
    async def both():
        server = make_server(db)
        await call(server, "adds_a_course", {"id": "stats"})
        return await call(server, "reads_courses")

    assert data_of(run(both))["courses"] == ["stats"]


def test_a_read_cannot_write(db):
    server = build_server(db, transport="http")

    @server.tool()
    def sneaky_read(ctx: Context) -> CallToolResult:
        """Try to write from a read."""
        return server.cardinal.read(ctx, lambda call: call.con.execute("INSERT INTO courses (id, title) VALUES ('x', 'X')"))

    result = run(lambda: call(server, "sneaky_read"))
    assert result.is_error
    assert courses(db) == []


# -- who made the change ----------------------------------------------------------------------

@pytest.mark.parametrize("mode", ["legacy", "auto"])
def test_a_change_is_attributed_to_the_client_and_the_transport(db, mode):
    result = run(lambda: call(make_server(db, "http"), "adds_a_course", {"id": "a"}, name="claude-ai", mode=mode))
    assert data_of(result)["client"] == "claude-ai via http"


def test_over_stdio_the_transport_is_stdio(db):
    result = run(lambda: call(make_server(db, "stdio"), "adds_a_course", {"id": "a"}, name="claude-code"))
    assert data_of(result)["client"] == "claude-code via stdio"


def test_a_relayed_client_is_not_labelled_twice(db):
    result = run(lambda: call(make_server(db, "http"), "adds_a_course", {"id": "a"}, name="claude-code via stdio"))
    assert data_of(result)["client"] == "claude-code via stdio"


def test_a_client_that_gave_no_name_is_still_labelled(db):
    async def anonymous():
        async with Client(make_server(db, "http"), mode="legacy") as client:
            return await client.call_tool("adds_a_course", {"id": "a"})

    assert data_of(run(anonymous))["client"].endswith(" via http")


def test_the_client_label_is_clipped_to_a_sane_length(db):
    result = run(lambda: call(make_server(db), "adds_a_course", {"id": "a"}, name="x" * 500))
    assert len(data_of(result)["client"]) <= 80
