# Cardinal

**Interactive card lessons for learning anything that is easier to grasp by poking at it, written by agents through MCP and studied in a browser or as an installed app.**

Cardinal turns learning material (syllabi, slides, notes, lecture transcripts, textbook chapters, homework, software output, or whatever the subject runs on) into short lessons, one idea per screen: a concept, then something to poke, then a question. It tracks every answer, so agents can see what the learner keeps getting wrong and write cards that target it. When there is an exam, it prints a crib sheet from the same content.

**Not just statistics.** Cardinal began with graduate statistics and mathematics, and that is its first domain, but nothing in the format or the player is limited to it. It suits any subject where an interactive card helps: a curve to drag, a circuit to rewire, a sorting algorithm to step through, a map to label. Math (TeX) is one thing a card can show, not a requirement. What changes from subject to subject is the widget library, the notation and the sources, never the core. "Course" in this repository means any subject of study: a class, a textbook, a certification or a topic you teach yourself.

> **Status: pre-alpha.** M0 (card format, static player, validator) is built and tested: the format, the validator with its render walk-through, the player, an 18-widget library and the four finals lessons imported from the prototype (286 cards, checked against the prototype pages in [the M0 gate](openspec/changes/add-card-format/m0-gate.md)). Showing a card with a pending edit as last published needs revision storage, so it moved to M2 with the MCP tools. M1 (the study server) is built and tested: `cardinal serve` runs the player, the API and the health check on one port with shared progress in SQLite, three access modes, an installable app that updates at its next launch, a wheel and a container image. One task remains: the gate, a manual check on a phone and a laptop ([the M1 gate](openspec/changes/add-study-server/m1-gate.md)). The behavior is specified in [`openspec/`](openspec) as six changes, one per milestone; progress is in each change's `tasks.md`. See the [roadmap](#roadmap).

## What it does

- **Card lessons with "pokeable" widgets.** Concept cards with worked examples, try-it cards with draggable and sliding widgets (the first widget set is statistical: distribution explorers, leverage and influence, ANOVA means, logistic curves; other subjects add their own), and multiple-choice, numeric and "name that model" drill questions. Each lesson ends in a quiz.
- **One progress state everywhere.** Answers live on the server, so a phone and a laptop always agree. Progress keys on stable card ids, so edits never scramble it.
- **Built for agents.** A built-in [MCP](https://modelcontextprotocol.io) server lets agents such as Claude register course sources, map the course lecture by lecture, write and fix cards in one call, validate them, and read the learner's mistakes.
- **Faithful to the course.** Every card cites its source or is flagged as added. Notation follows the instructor's notation sheet. Ingest reports missing material ("slides after Lec 16").
- **Exam outputs.** Crib sheet PDFs in an established two-column layout, Quizlet flashcard text, and exam quizzes weighted toward weak topics, all following each exam's rules.
- **Install it like an app.** Cardinal is a PWA: install it from the browser on desktop or phone, no app store needed. Self-host it in a container, or run it on your own computer.

## How it fits together

```mermaid
flowchart LR
    learner["Learner<br/>phone or laptop<br/>(installed PWA)"]
    agent["Agent<br/>claude.ai, Claude Code,<br/>voice sessions, other MCP clients"]
    proxy["Access proxy or<br/>bearer token"]
    subgraph svc["cardinal service (one container or one local process)"]
        player["Card player<br/>plain-JS engine"]
        api["HTTP API"]
        mcp["MCP endpoint<br/>streamable HTTP / stdio"]
        db[("SQLite<br/>cards, revisions,<br/>attempts, exams")]
        exporter["Exporter<br/>crib sheet PDF, Quizlet,<br/>nightly JSON"]
    end
    sources["Learner's source store<br/>(course files)"]
    git[("Git repo<br/>JSON export")]

    learner --> proxy --> player --> api --> db
    agent --> proxy --> mcp --> db
    agent -. reads files with its own tools .-> sources
    db --> exporter --> git
```

Agents read course files with their own tools (file stores, transcription, vision for scanned slides) and send cardinal what they learn. Cardinal stores locations and hashes, never copies of the files.

## Roadmap

| Milestone | OpenSpec change | Gate |
|---|---|---|
| M0: card format and static player | [`add-card-format`](openspec/changes/add-card-format) | Every imported card renders and grades the same as in the prototype |
| M1: server, shared progress, installable app | [`add-study-server`](openspec/changes/add-study-server) | One lesson studied on phone and laptop shows one progress state |
| M2: MCP server (the core) | [`add-mcp-server`](openspec/changes/archive/2026-12-23-add-mcp-server) | An agent fixes a card mid-session in one call |
| M3: course ingest, map and notation | [`add-course-ingest`](openspec/changes/add-course-ingest) | A new course's first lectures become a draft lesson in one evening |
| M4: exam rules and outputs | [`add-exam-outputs`](openspec/changes/add-exam-outputs) | A crib sheet for a real exam comes out of one call and follows its rules |
| M5: offline study | [`add-offline-study`](openspec/changes/add-offline-study) | A lesson studied in airplane mode syncs with no lost answers |

The full intent, goals, anti-goals, decisions and the preferences learned from the prototype are in [`docs/product-brief.md`](docs/product-brief.md).

## Planned stack

Python with FastAPI, SQLite and the official MCP Python SDK in one service; the prototype's plain-JS card engine with KaTeX for math; a hand-written service worker for the PWA; XeLaTeX for crib sheets. These are the builder's calls recorded in each change's `design.md`, and they are open to change.

## Try it

From a checkout of this repository, run the study server on your computer (needs Python 3.11 or newer and [uv](https://docs.astral.sh/uv/)):

```bash
uv tool install .
cardinal import --bundled
cardinal serve
```

Then open the address it prints. Putting it on a home server, behind a tunnel or in a container is covered in [`docs/deploy.md`](docs/deploy.md). Connecting Claude (claude.ai, Claude Code, Claude Desktop) or another MCP client, so an agent can write and fix the lessons, is covered in [`docs/mcp.md`](docs/mcp.md).

For development, install the package with its test tools and run the checks:

```bash
pip install -e ".[dev]"
```

```bash
python -m pytest -m "not browser"
```

The study server's tests (access modes, progress, the deployment guide) are marked `api`; the packaging and container-file tests run with the rest:

```bash
python -m pytest -m api
```

The browser tests and the render walk-through need headless Chromium (`playwright install chromium`):

```bash
python -m pytest -m browser
```

```bash
node --test 'tests/js/*.test.mjs'
```

Validate lesson JSON (a file or a folder), optionally rendering every card in a headless browser:

```bash
cardinal validate web/lessons --walkthrough
```

Without the server, the imported lessons also open in the static player, which keeps progress in the browser only: serve the repository root and open the lesson home. The format is described in [`docs/content-format.md`](docs/content-format.md).

```bash
python -m http.server 8000
```

Then open `http://localhost:8000/web/index.html`. Any other lesson file opens with `#/file/<encoded path>`.

## Repository layout

```text
schema/
  lesson.schema.json     the lesson JSON Schema, read by the player and the validator
src/cardinal/            Python package: JSON reader/writer, validator, `cardinal` command
src/cardinal/server/     the study server: API, access modes, SQLite store, service worker shell
web/                     the player (ES modules, vendored KaTeX and Figtree), manifest, icons, service worker
tests/                   Python, Node and browser tests, plus fixtures
tools/                   the prototype importer, the icon generator, the container check
Dockerfile               the container image (one service, one /data volume)
openspec/
  config.yaml            project constraints every spec and change follows
  specs/                 the current truth (filled as changes are archived)
  changes/<change>/      one change per milestone:
    proposal.md          why and what
    design.md            how, with alternatives considered
    tasks.md             implementation checklist with verification
    specs/<capability>/  requirements and scenarios this change adds
docs/
  product-brief.md       intent, boundaries, roadmap and decisions
  content-format.md      the lesson JSON format
  deploy.md              running cardinal: install, access modes, container, phone install
  mcp.md                 connecting an agent over MCP: claude.ai, Claude Code, Claude Desktop, others
.github/workflows/
  ci.yml                 CI: spec validation, workflow lint and the `ci` gate
.agents/skills/          OpenSpec workflow skills (linked into .claude/skills/)
```

## Working with the specs

Cardinal uses [OpenSpec](https://github.com/Fission-AI/OpenSpec) for spec-driven development. Specs describe observable behavior as requirements with WHEN/THEN scenarios. Each change moves into `openspec/specs/` when it is archived after implementation.

List the changes and their task progress:

```bash
npx @fission-ai/openspec list
```

Read one change, or validate all of them:

```bash
npx @fission-ai/openspec show add-card-format
```

```bash
npx @fission-ai/openspec validate --all --strict
```

In Claude Code, the OpenSpec skills are available in this repository: `/openspec-propose` to plan a new change, `/openspec-apply-change` to implement one, and `/openspec-archive-change` to fold a finished change into `openspec/specs/`.

## Continuous integration

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs on every pull request and every push to `main`:

| Job | Checks |
|---|---|
| OpenSpec validation | `openspec validate --all --strict` over every spec and change |
| Workflow lint | `actionlint` over the GitHub Actions workflows |
| Python tests | `pytest` over the validator, schema, writer and packaging (no browser, no server) |
| API tests | `pytest -m api`: access modes, progress, the deployment guide's configurations |
| Container image | builds the image, runs it, checks a custom widget in its Chromium, removes and recreates it on the same volume (`tools/check_container.py`) |
| Browser tests | Node unit tests, then the player's tests and the render walk-through in headless Chromium |
| `ci` | The gate: fails if any job above failed or was cancelled |

`ci` is the only required status check on `main`. Each milestone adds its own jobs (the API tests and the container image in M1, and so on) to the workflow and to the gate's `needs` list, so the merge rule never has to change.

## License

Cardinal is free software, licensed under the [GNU General Public License v3.0](LICENSE).
