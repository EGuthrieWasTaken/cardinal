"""Task 5.2: the authoring guide is served as an MCP prompt and resource, and every rule it states holds.

The guide says which rules validation enforces (errors and warnings), which the tools enforce, and
which conventions nothing can check. Each enforced rule has an id in the guide, and `ERRORS`,
`WARNINGS` and the tool tests below must cover exactly those ids: a rule added to the guide without a
test fails here, and so does a test for a rule the guide no longer states.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

import helpers
from authoringkit import COURSE, LESSON, lesson_doc, pub, put, rows, without_status
from cardinal.mcp_server import guide
from cardinal.mcp_server.server import INSTRUCTIONS
from cardinal.server import checking
from cardinal.server.db import Database
from ingestkit import file, ingest, lecture, new_course, put_map, topic
from mcpkit import data_of, http_client, run, text_of, tool
from serverkit import LiveServer

WIDGETS = Path(__file__).resolve().parents[2] / "web" / "widgets"
SCHEMA = json.loads((Path(__file__).resolve().parents[2] / "schema" / "lesson.schema.json").read_text(encoding="utf-8"))
PROMPT, URI = "authoring-guide", "cardinal://guide/authoring"


@pytest.fixture(autouse=True)
def real_widgets(monkeypatch):
    monkeypatch.setenv("CARDINAL_WIDGETS_DIR", str(WIDGETS))


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "data")
    database.prepare()
    return database


TEXT = guide.text()


# -- served as a prompt and a resource -------------------------------------------------------------------

def with_client(db, fn):
    """Run `fn(client)` against a fresh in-process server over `db`."""
    from mcp.client import Client
    from mcp_types import Implementation

    from cardinal.mcp_server import build_server

    async def go():
        async with Client(build_server(db, transport="http"), client_info=Implementation(name="guide", version="1"), mode="legacy") as c:
            return await fn(c)

    return run(go)


def test_the_guide_is_a_prompt_named_authoring_guide_whose_message_is_the_guide(db):
    async def look(c):
        listed = [p.name for p in (await c.list_prompts()).prompts]
        got = await c.get_prompt(PROMPT)
        return listed, got

    listed, got = with_client(db, look)

    assert PROMPT in listed
    [message] = got.messages
    assert message.role == "user" and message.content.text == TEXT


def test_the_guide_is_a_markdown_resource_at_a_fixed_address_with_the_same_text(db):
    async def look(c):
        listed = {str(r.uri): r for r in (await c.list_resources()).resources}
        got = await c.read_resource(URI)
        return listed, got

    listed, got = with_client(db, look)

    assert URI in listed and listed[URI].mime_type == "text/markdown"
    [part] = got.contents
    assert part.text == TEXT and part.mime_type == "text/markdown"


def test_the_prompt_and_the_resource_have_descriptions_that_say_what_they_are_for(db):
    async def look(c):
        return (await c.list_prompts()).prompts, (await c.list_resources()).resources

    prompts, resources = with_client(db, look)

    [p] = [p for p in prompts if p.name == PROMPT]
    [r] = [r for r in resources if str(r.uri) == URI]
    assert "authoring" in p.description.lower() and "authoring" in r.description.lower()


def test_the_servers_instructions_send_a_new_agent_to_the_guide():
    assert PROMPT in INSTRUCTIONS and URI in INSTRUCTIONS


def test_the_guide_is_served_over_http_too(tmp_path):
    server = LiveServer(tmp_path / "live").start()
    try:
        async def look():
            async with http_client(f"{server.url}/mcp") as c:
                return (await c.read_resource(URI)).contents[0].text, (await c.get_prompt(PROMPT)).messages[0].content.text

        resource, prompt = run(look)
    finally:
        server.stop()

    assert resource == prompt == TEXT


def test_the_guide_file_is_package_data_so_an_installed_cardinal_serves_it():
    import fnmatch
    import tomllib
    from importlib import resources

    assert resources.files("cardinal.mcp_server").joinpath("authoring_guide.md").read_text(encoding="utf-8") == TEXT
    pyproject = tomllib.loads((Path(__file__).resolve().parents[2] / "pyproject.toml").read_text(encoding="utf-8"))
    patterns = pyproject["tool"]["setuptools"]["package-data"]["cardinal.mcp_server"]
    assert any(fnmatch.fnmatch("authoring_guide.md", pattern) for pattern in patterns)


# -- the rules the guide states ------------------------------------------------------------------------

def sections() -> dict[str, dict[str, str]]:
    """Rule id -> its text, by section: `errors`, `warnings` and `tools`."""
    heading, found = None, {"errors": {}, "warnings": {}, "tools": {}}
    names = {"### Errors": "errors", "### Warnings": "warnings", "## Rules the tools enforce": "tools"}
    for line in TEXT.splitlines():
        if line.startswith("#"):
            heading = names.get(line.strip())
            continue
        m = re.match(r"- `([a-z0-9-]+)`\s+[—-]\s+(.*)", line)
        if m and heading:
            found[heading][m.group(1)] = m.group(2)
    return found


RULES = sections()


@dataclass
class Case:
    """One way to break a rule: the lesson that does, the lesson that fixes it, and the finding expected."""

    bad: Callable[[], dict]
    good: Callable[[], dict]
    field: str | None
    says: str
    card: str | None = "c-one"


def concept(**kw):
    return helpers.concept(**kw)


def without(card, *keys):
    return {k: v for k, v in card.items() if k not in keys}


def card_case(bad, good, field, says, card="c-one"):
    return Case(lambda: helpers.lesson(bad()), lambda: helpers.lesson(good()), field, says, card)


def explorer(**params):
    return {"name": "distribution-explorer", "params": {"family": "normal", **params}}


def try_it(**kw):
    return helpers.try_it(widget=explorer(), **kw)


def duplicated():
    return helpers.lesson(helpers.concept("c-one"), helpers.concept("c-one"))


ERRORS: dict[str, list[Case]] = {
    "id-slug": [
        card_case(lambda: concept(id="Bad_ID"), concept, "id", "does not match", card="Bad_ID"),
        card_case(lambda: concept(id="a" * 65), concept, "id", "too long", card="a" * 65),
        card_case(
            lambda: helpers.mc(options=[{"text": "a"}, {"text": "b", "misconception": "Not A Slug"}], correct=0),
            lambda: helpers.mc(options=[{"text": "a"}, {"text": "b", "misconception": "not-a-slug"}], correct=0),
            "options[1].misconception", "does not match", card="q-mc"),
    ],
    "unique-card-id": [Case(duplicated, lambda: helpers.lesson(helpers.concept("c-one"), helpers.concept("c-two")), "id", "duplicate card id")],
    "required-fields": [
        card_case(lambda: without(concept(), "body"), concept, "body", "missing required field `body`"),
        card_case(lambda: without(concept(), "title"), concept, "title", "missing required field `title`"),
        card_case(lambda: concept(title=""), concept, "title", "non-empty"),
    ],
    "known-type-and-status": [
        card_case(lambda: concept(type="essay"), concept, "type", "unknown card type"),
        card_case(lambda: concept(status="done"), concept, "status", "is not one of"),
    ],
    "try-it-fields": [
        card_case(lambda: without(try_it(), "prompt"), try_it, "prompt", "missing required field `prompt`", card="t-one"),
        card_case(lambda: without(try_it(), "widget"), try_it, "widget", "missing required field `widget`", card="t-one"),
    ],
    "question-fields": [
        card_case(lambda: without(helpers.mc(), "explanation"), helpers.mc, "explanation", "missing required field", card="q-mc"),
        card_case(lambda: without(helpers.mc(), "correct"), helpers.mc, "correct", "missing required field", card="q-mc"),
        card_case(lambda: without(helpers.numeric(), "tolerance"), helpers.numeric, "tolerance", "missing required field", card="q-num"),
        card_case(lambda: without(helpers.numeric(), "answer"), helpers.numeric, "answer", "missing required field", card="q-num"),
        card_case(lambda: without(helpers.drill(), "stimulus"), helpers.drill, "stimulus", "missing required field", card="q-drill"),
        card_case(lambda: without(helpers.drill(), "options"), helpers.drill, "options", "missing required field", card="q-drill"),
    ],
    "own-fields-only": [
        card_case(lambda: concept(options=[{"text": "a"}, {"text": "b"}]), concept, None, "'options' is not one of"),
        card_case(lambda: helpers.mc(answer=3), helpers.mc, None, "'answer' is not one of", card="q-mc"),
    ],
    "option-count": [
        card_case(lambda: helpers.mc(options=[{"text": "a"}], correct=0), helpers.mc, "options", "between 2 and 5", card="q-mc"),
        card_case(lambda: helpers.mc(options=[{"text": str(i)} for i in range(6)], correct=0), helpers.mc, "options",
                  "between 2 and 5", card="q-mc"),
    ],
    "correct-in-range": [
        card_case(lambda: helpers.mc(correct=2), helpers.mc, "correct", "indices 0 to 1", card="q-mc"),
        card_case(lambda: helpers.mc(correct=-1), helpers.mc, "correct", "minimum of 0", card="q-mc"),
    ],
    "sources-or-added": [
        card_case(lambda: without(concept(), "sources"), concept, "sources", "no source and is not flagged `added`"),
        card_case(lambda: without(concept(), "sources"), lambda: {**without(concept(), "sources"), "added": True},
                  "sources", "no source and is not flagged `added`"),
    ],
    "source-shape": [
        card_case(lambda: concept(sources=[{"location": "a.pdf"}]), concept, "sources[0].page", "missing required field `page`"),
    ],
    "registered-source": [
        card_case(lambda: concept(sources=[{"location": "a.pdf", "page": 1}]), concept, "sources[0].location",
                  "`a.pdf` is not in the course's register"),
    ],
    "known-widget": [
        card_case(lambda: helpers.try_it(widget={"name": "nope", "params": {}}), try_it, "widget.name", "unknown widget `nope`",
                  card="t-one"),
    ],
    "widget-params": [
        card_case(lambda: helpers.try_it(widget=explorer(family="cauchy")), try_it, "widget.params.family", "allowed values",
                  card="t-one"),
        card_case(lambda: helpers.try_it(widget=explorer(nonsense=1)), try_it, "widget.params", "has no parameter `nonsense`",
                  card="t-one"),
    ],
    "target-readouts": [
        card_case(lambda: try_it(target={"nope": {"gt": 1}}), lambda: try_it(target={"mean": {"gt": 1}}), "target.nope",
                  "has no readout `nope`", card="t-one"),
    ],
    "tex-well-formed": [
        card_case(lambda: concept(body="Value \\(x + 1."), lambda: concept(body="Value \\(x + 1\\)."), "body", "never closed"),
        card_case(lambda: concept(body="Value \\(\\frac{1}{2\\)."), lambda: concept(body="Value \\(\\frac{1}{2}\\)."), "body",
                  "unclosed brace"),
        card_case(lambda: concept(body="Value \\(\\left( x\\)."), lambda: concept(body="Value \\(\\left( x\\right)\\)."), "body",
                  "without a matching `\\right`"),
    ],
    "no-control-characters": [
        card_case(lambda: concept(body="Value \\(\tfrac{1}{2}\\)."), lambda: concept(body="Value \\(\\tfrac{1}{2}\\)."), "body",
                  "contains a tab character"),
    ],
    "numeric-computation": [
        card_case(lambda: helpers.numeric(computation="1 - norm.cdf(2)", answer=0.5),
                  lambda: helpers.numeric(computation="1 - norm.cdf(2)", answer=0.0228), "answer", "differs from the computed value",
                  card="q-num"),
        card_case(lambda: helpers.numeric(computation="__import__('os').system('x')"), helpers.numeric, "computation",
                  "not allowed", card="q-num"),
    ],
    "tags-shape": [
        card_case(lambda: concept(tags=["Bad Tag"]), lambda: concept(tags=["topic:rates"]), "tags[0]", "does not match"),
        card_case(lambda: concept(tags=["formula", "formula"]), lambda: concept(tags=["formula"]), "tags", "non-unique"),
    ],
}

WARNINGS: dict[str, list[Case]] = {
    "acronym-first-use": [
        card_case(lambda: concept(body="We use ANOVA here."),
                  lambda: concept(body="A probability density function (PDF) is nonnegative. The PDF integrates to one."),
                  "body", "acronym ANOVA is used before it is spelled out"),
    ],
    "tex-less-than": [
        card_case(lambda: concept(body="Value \\(x < 1\\)."), lambda: concept(body="Value \\(x \\lt 1\\)."), "body",
                  "bare `<`"),
    ],
    "topic-on-the-map": [
        card_case(lambda: concept(tags=["topic:bootstrap"]), lambda: concept(tags=["topic:rates"]), "tags[0]",
                  "`bootstrap` is in no lecture"),
    ],
    "notation-to-avoid": [
        card_case(lambda: concept(body="Sum with \\(\\mathbf{1}\\)."), lambda: concept(body="Sum with \\(\\vec{1}\\)."), "body",
                  "says to avoid"),
    ],
    "spoken-summary-symbols": [
        card_case(lambda: concept(spoken_summary="The mean μ is large."), lambda: concept(spoken_summary="The mean mu is large."),
                  "spoken_summary", "symbols that do not read aloud"),
        card_case(lambda: concept(spoken_summary="The mean is \\(x\\)."), lambda: concept(spoken_summary="The mean is x."),
                  "spoken_summary", "TeX"),
    ],
}


def cases(table):
    return [pytest.param(rule, case, id=f"{rule}-{n}") for rule, found in table.items() for n, case in enumerate(found, start=1)]


@pytest.fixture(scope="module")
def reported(tmp_path_factory):
    """What the server's validation finds in a lesson of a course whose register and map have what the cases cite."""
    database = Database(tmp_path_factory.mktemp("guide") / "data")
    database.prepare()
    new_course(database, COURSE)
    [source] = helpers.SRC["sources"]
    ingest(database, file(source["location"], "notes"), course=COURSE)
    put_map(database, lecture(1, *(topic(name, (source["location"], 1)) for name in ("averages", "rates"))), course=COURSE)

    def findings(lesson):
        with database.connect() as con:
            return [(f.severity, f.card_id, f.field, f.message) for f in checking.validate(con, COURSE, lesson)]

    return findings


def test_the_guide_states_exactly_the_error_rules_these_tests_cover():
    assert set(RULES["errors"]) == set(ERRORS)


def test_the_guide_states_exactly_the_warning_rules_these_tests_cover():
    assert set(RULES["warnings"]) == set(WARNINGS)


@pytest.mark.parametrize("rule, case", cases(ERRORS))
def test_breaking_an_error_rule_is_reported_as_an_error_on_the_card_and_field_and_fixing_it_clears_it(rule, case, reported):
    found = reported(case.bad())

    assert any(s == "error" and c == case.card and f == case.field and case.says in m for s, c, f, m in found), found
    assert reported(case.good()) == []


@pytest.mark.parametrize("rule, case", cases(WARNINGS))
def test_breaking_a_warning_rule_is_reported_as_a_warning_not_an_error_and_fixing_it_clears_it(rule, case, reported):
    found = reported(case.bad())

    assert any(s == "warning" and c == case.card and f == case.field and case.says in m for s, c, f, m in found), found
    assert not [x for x in found if x[0] == "error"], found
    assert reported(case.good()) == []


def test_every_rule_the_guide_states_has_a_sentence_that_says_what_it_is():
    for section in RULES.values():
        for rule, text in section.items():
            assert len(text.split()) >= 5, rule


def test_the_rule_ids_are_unique_across_the_guide():
    ids = re.findall(r"^- `([a-z0-9-]+)`\s+[—-]\s", TEXT, re.M)

    assert len(ids) == len(set(ids)) == sum(len(s) for s in RULES.values())


# -- rules the tools enforce ---------------------------------------------------------------------------

TOOL_RULES = {"course-unique-id", "reserved-id", "new-cards-are-drafts", "errors-hold-back", "warnings-do-not-block", "custom-widget-passes",
              "register-before-citing"}


def test_the_guide_states_exactly_the_tool_rules_these_tests_cover():
    assert set(RULES["tools"]) == TOOL_RULES


@pytest.fixture
def lesson(db):
    put(db, lesson_doc(("ch-one", [pub(helpers.concept("c-1"))])))
    put(db, lesson_doc(("ch-a", [pub(helpers.concept("c-2"))]), lesson_id="second-lesson"))
    return db


def new(card_id, **kw):
    return without_status(helpers.concept(card_id, **kw))


def create(db, cards, lesson="a-lesson", chapter="ch-one"):
    return tool(db, "create_cards", course=COURSE, lesson=lesson, chapter=chapter, cards=cards)


def test_course_unique_id_a_card_id_another_lesson_uses_is_refused_and_nothing_is_created(lesson):
    result = create(lesson, [new("c-new"), new("c-2")])

    assert result.is_error and "c-2" in text_of(result)
    assert [r["id"] for r in rows(lesson, "SELECT id FROM cards ORDER BY id")] == ["c-1", "c-2"]


def test_reserved_id_the_id_of_a_deleted_card_cannot_be_used_for_a_new_card(lesson):
    assert not tool(lesson, "delete_card", course=COURSE, card="c-1").is_error

    result = create(lesson, [new("c-1")])

    assert result.is_error and "rollback_card" in text_of(result)


def test_new_cards_are_drafts_a_published_one_is_refused_and_an_omitted_status_is_a_draft(lesson):
    refused = create(lesson, [{**new("c-new"), "status": "published"}])
    made = create(lesson, [new("c-new")])

    assert refused.is_error and "published" in text_of(refused)
    assert not made.is_error
    assert rows(lesson, "SELECT status FROM cards WHERE id = 'c-new'") == [{"status": "draft"}]


def test_errors_hold_back_a_card_is_not_published_while_the_valid_ones_in_the_call_are(lesson):
    create(lesson, [new("c-good"), without(new("c-bad"), "sources")])

    got = data_of(tool(lesson, "publish", course=COURSE, lesson=LESSON))

    assert got["published"] == ["c-good"]
    assert [h["card"] for h in got["held_back"]] == ["c-bad"]


def test_warnings_do_not_block_a_card_with_only_a_warning_is_published_and_the_warning_is_reported(lesson):
    create(lesson, [new("c-warn", body="Value \\(x < 1\\).")])

    got = data_of(tool(lesson, "publish", course=COURSE, lesson=LESSON))

    assert got["published"] == ["c-warn"] and got["held_back"] == []
    assert any(w["card_id"] == "c-warn" and w["severity"] == "warning" for w in got["warnings"])


def test_custom_widget_passes_a_card_waits_for_its_widget_to_pass_the_browser_check_and_is_then_published(lesson):
    from cardinal.validation.verification import Verification

    outcomes = [Verification("failed", ("the widget threw on mount: boom",)), Verification("passed")]
    widget = dict(course=COURSE, name="w", title="W", description="Shows n.", code="readout({ n: 1 });",
                  params={"type": "object", "properties": {}}, readouts=[{"name": "n", "note": "a number"}])
    verifier = lambda course, name, record: outcomes.pop(0)  # noqa: E731
    tool(lesson, "add_widget", widget_verifier=verifier, **widget)
    create(lesson, [{**new("c-use"), "type": "try-it", "prompt": "Look.", "widget": {"name": f"custom:{COURSE}/w", "params": {}}}])

    held = data_of(tool(lesson, "publish", course=COURSE, lesson=LESSON))
    assert held["published"] == [] and [h["card"] for h in held["held_back"]] == ["c-use"]

    tool(lesson, "update_widget", widget_verifier=verifier, course=COURSE, name="w", set={"description": "Shows a number."})
    assert data_of(tool(lesson, "publish", course=COURSE, lesson=LESSON))["published"] == ["c-use"]


def test_register_before_citing_the_map_and_the_notation_sheet_take_only_registered_files(db):
    new_course(db, COURSE)
    cite = {"location": "slides/1.pdf", "page": 1}

    def attempts():
        return (tool(db, "put_course_map", course=COURSE, lectures=[lecture(1, topic("rates", ("slides/1.pdf", 1)))]),
                tool(db, "put_notation", course=COURSE, concept="rate", preferred="r", source=cite))

    assert all(r.is_error and "ingest_files" in text_of(r) for r in attempts())
    ingest(db, file("slides/1.pdf"), course=COURSE)
    assert not any(r.is_error for r in attempts())


# -- the guide's own examples --------------------------------------------------------------------------

def examples():
    return [json.loads(block) for block in re.findall(r"```json\n(.*?)\n```", TEXT, re.S)]


def test_the_guide_shows_one_example_of_each_card_type():
    assert sorted(e["type"] for e in examples()) == sorted(["concept", "try-it", "multiple-choice", "numeric", "drill"])


@pytest.mark.parametrize("example", examples(), ids=lambda e: e["type"])
def test_each_example_follows_every_rule_in_the_guide_so_validation_finds_nothing(example, reported):
    assert reported(helpers.lesson({**example, "status": "draft"})) == []


@pytest.mark.parametrize("example", examples(), ids=lambda e: e["type"])
def test_each_example_can_be_sent_to_create_cards_as_it_is(lesson, example):
    result = create(lesson, [example])

    assert not result.is_error, text_of(result)
    assert not [f for f in data_of(result).get("findings", []) if f["severity"] == "error"]


# -- what the guide covers -----------------------------------------------------------------------------

@pytest.mark.parametrize("topic", [
    "concept", "try-it", "multiple-choice", "numeric", "drill",
    "one idea per card", "worked example", "`added: true`", "acronym", "notation", "spoken summar", "misconception",
])
def test_the_guide_covers_every_topic_the_spec_names(topic):
    assert topic in TEXT.lower()


def test_the_guide_separates_what_validation_enforces_from_what_only_the_author_can_judge():
    headings = [line for line in TEXT.splitlines() if line.startswith("## ")]

    assert any("validation enforces" in h.lower() for h in headings)
    assert any("cannot check" in h.lower() for h in headings)


def test_every_tool_the_guide_names_exists_and_every_field_it_names_is_a_card_field(db):
    async def names(c):
        return {t.name for t in (await c.list_tools()).tools}

    tools = with_client(db, names)
    fields = set(SCHEMA["$defs"]["card"]["properties"])
    named = set(re.findall(r"`([a-z]+(?:_[a-z]+)+)`", TEXT))

    assert named, "the guide names no tools or fields with an underscore"
    assert named <= tools | fields, sorted(named - tools - fields)


def test_the_how_the_work_goes_section_names_only_real_tools_and_names_the_main_ones(db):
    async def names(c):
        return {t.name for t in (await c.list_tools()).tools}

    tools = with_client(db, names)
    section = TEXT.split("## How the work goes")[1].split("\n## ")[0]
    named = set(re.findall(r"`([a-z]+(?:_[a-z]+)*)`", section))

    assert named <= tools, sorted(named - tools)
    assert {"list_courses", "get_course", "create_cards", "update_card", "validate", "publish", "list_widgets",
            "get_progress", "get_mistakes", "start_review", "get_card", "get_card_history", "rollback_card"} <= named


def test_the_ingest_workflow_goes_from_collecting_files_to_checking_cards_and_names_only_real_tools(db):
    async def names(c):
        return {t.name for t in (await c.list_tools()).tools}

    tools = with_client(db, names)
    section = TEXT.split("## From course material to cards")[1].split("\n## ")[0]
    steps = re.findall(r"^\d+\. \*\*(.+?)\*\*(.*)$", section, re.M)
    named = [set(re.findall(r"`([a-z]+(?:_[a-z]+)*)`", text)) for _, text in steps]

    assert [title.rstrip(".") for title, _ in steps] == ["Collect", "Read", "Map", "Report gaps", "Write", "Check"]
    assert set().union(*named) <= tools, sorted(set().union(*named) - tools)
    assert {"put_course", "ingest_files"} <= named[0]
    assert {"put_course_map", "put_notation"} <= named[2]
    assert "get_gaps" in named[3] and {"get_course_map", "create_cards"} <= named[4] and {"validate", "publish"} <= named[5]


def test_the_ingest_workflow_does_not_promise_the_learner_a_look_at_drafts_the_player_never_shows(lesson):
    from cardinal.server import catalog

    create(lesson, [new("c-new")])
    with lesson.connect() as con:
        shown = [c["id"] for ch in catalog.export_lesson(con, COURSE, LESSON, published=True)["chapters"] for c in ch["cards"]]
    check = re.search(r"^6\. .*$", TEXT, re.M)[0]

    assert "c-new" not in shown
    assert "for the learner to look at" not in check
    assert "the player never shows a draft" in check and "`get_card`" in check, "it says how a learner can read one instead"
