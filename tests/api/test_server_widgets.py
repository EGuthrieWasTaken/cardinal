"""Task 7.2: what the player fetches to run a course's custom widget."""

from __future__ import annotations

import pytest

import helpers
from cardinal.server import custom_widgets
from cardinal.server.db import Database
from cardinal.validation.verification import Verification
from serverkit import make_lesson

COURSE = "a-course"
CODE = "onParams((p) => readout({ n: p.n }));"
SCHEMA = {"type": "object", "properties": {"n": {"type": "integer", "default": 3}}}
READOUTS = [{"name": "n", "note": "the parameter"}]


@pytest.fixture
def widgets(data_dir, load):
    """Add custom widgets to the course the way an agent would, and give the server a course to hold them."""
    load(make_lesson({"ch-one": [helpers.concept("c-one")]}))
    db = Database(data_dir)

    def add(name="doubler", *, check="passed", **over):
        """A new widget. Learners are served only a revision that passed its browser check, so by default it has."""
        content = dict(title="Doubler", description="Shows n.", code=CODE, params=SCHEMA, readouts=READOUTS, height=300)
        with db.write() as con:
            rev = custom_widgets.add(con, COURSE, name, {**content, **over}, client="test")
            if check:
                custom_widgets.record_check(con, COURSE, name, rev, Verification(check, ("it broke",) if check == "failed" else ()))
            return rev

    def update(name="doubler", *, check="passed", **fields):
        with db.write() as con:
            _, rev = custom_widgets.update(con, COURSE, name, set_=fields, replace=None, client="test")
            if check:
                custom_widgets.record_check(con, COURSE, name, rev, Verification(check, ("it broke",) if check == "failed" else ()))
            return rev

    add.update = update
    return add


def test_the_player_gets_what_it_needs_to_run_a_widget(client, widgets):
    widgets()
    r = client.get(f"/api/widgets/{COURSE}/doubler")
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    assert r.json() == {
        "widget": f"custom:{COURSE}/doubler", "rev": 1, "title": "Doubler", "code": CODE, "params": SCHEMA,
        "readouts": READOUTS, "height": 300,
    }


def test_a_change_to_the_widget_reaches_the_next_fetch(client, widgets):
    widgets()
    widgets.update(code="onParams(() => readout({ n: 9 }));")
    body = client.get(f"/api/widgets/{COURSE}/doubler").json()
    assert body["rev"] == 2 and "n: 9" in body["code"]


@pytest.mark.parametrize("path", [f"/api/widgets/{COURSE}/nothing", "/api/widgets/no-course/doubler", f"/api/widgets/{COURSE}/Not-A-Slug"])
def test_a_widget_that_does_not_exist_is_not_found(client, widgets, path):
    widgets()
    r = client.get(path)
    assert r.status_code == 404 and r.headers["cache-control"] == "no-store"
    assert "no custom widget" in r.json()["detail"]


def test_a_widget_belongs_to_one_course(client, widgets, load):
    widgets()
    load(make_lesson({"ch-one": [helpers.concept("c-b")]}, lesson_id="b-lesson", course_id="b-course"))
    assert client.get("/api/widgets/b-course/doubler").status_code == 404


# -- only a revision that passed its browser check is served -------------------------------------------------------

@pytest.mark.parametrize("check", [None, "failed"])
def test_a_widget_whose_check_has_not_passed_is_not_served(client, widgets, check):
    widgets(check=check)
    assert client.get(f"/api/widgets/{COURSE}/doubler").status_code == 404


def test_a_revision_that_has_not_passed_leaves_learners_the_last_one_that_did(client, widgets):
    widgets()
    widgets.update(code="throw new Error('boom');", check="failed")
    body = client.get(f"/api/widgets/{COURSE}/doubler").json()
    assert body["rev"] == 1 and body["code"] == CODE


def test_a_later_revision_is_served_as_soon_as_it_passes(client, widgets):
    widgets()
    widgets.update(code="onParams(() => readout({ n: 9 }));", check="failed")
    widgets.update(code="onParams(() => readout({ n: 8 }));")
    assert client.get(f"/api/widgets/{COURSE}/doubler").json()["rev"] == 3
