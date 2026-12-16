# Cardinal

**Interactive card lessons for learning anything that is easier to grasp by poking at it, written by agents through MCP and studied in a browser or as an installed app.**

Cardinal turns learning material (syllabi, slides, notes, lecture transcripts, textbook chapters, homework, software output, or whatever the subject runs on) into short lessons, one idea per screen: a concept, then something to poke, then a question. It tracks every answer, so agents can see what the learner keeps getting wrong and write cards that target it. When there is an exam, it prints a crib sheet from the same content.

**Not just statistics.** Cardinal began with graduate statistics and mathematics, and that is its first domain, but nothing in the format or the player is limited to it. It suits any subject where an interactive card helps: a curve to drag, a circuit to rewire, a sorting algorithm to step through, a map to label. Math (TeX) is one thing a card can show, not a requirement. What changes from subject to subject is the widget library, the notation and the sources, never the core. "Course" in this repository means any subject of study: a class, a textbook, a certification or a topic you teach yourself.

> **Status: pre-alpha, specification only.** There is no code yet. The behavior is specified in [`openspec/`](openspec) as six changes, one per milestone. See the [roadmap](#roadmap).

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
| M2: MCP server (the core) | [`add-mcp-server`](openspec/changes/add-mcp-server) | An agent fixes a card mid-session in one call |
| M3: course ingest, map and notation | [`add-course-ingest`](openspec/changes/add-course-ingest) | A new course's first lectures become a draft lesson in one evening |
| M4: exam rules and outputs | [`add-exam-outputs`](openspec/changes/add-exam-outputs) | A crib sheet for a real exam comes out of one call and follows its rules |
| M5: offline study | [`add-offline-study`](openspec/changes/add-offline-study) | A lesson studied in airplane mode syncs with no lost answers |

The full intent, goals, anti-goals, decisions and the preferences learned from the prototype are in [`docs/product-brief.md`](docs/product-brief.md).

## Planned stack

Python with FastAPI, SQLite and the official MCP Python SDK in one service; the prototype's plain-JS card engine with KaTeX for math; a hand-written service worker for the PWA; XeLaTeX for crib sheets. These are the builder's calls recorded in each change's `design.md`, and they are open to change.

## Repository layout

```text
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
| `ci` | The gate: fails if any job above failed or was cancelled |

`ci` is the only required status check on `main`. Each milestone adds its own jobs (Python tests in M0, browser tests and the render walk-through in M0, API tests and the container build in M1) to the workflow and to the gate's `needs` list, so the merge rule never has to change.

## License

Cardinal is free software, licensed under the [GNU General Public License v3.0](LICENSE).
