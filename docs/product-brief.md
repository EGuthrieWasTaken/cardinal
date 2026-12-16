# Cardinal product brief

Cardinal turns course material into short, interactive card lessons for any subject where poking at something helps you learn it. Agents write and fix the lessons through MCP. The learner studies them in a browser or as an installed app on a laptop or phone.

This brief carries the intent, the boundaries and the roadmap. The behavior itself is specified in [`openspec/`](../openspec), one change per milestone.

## Intent

Cardinal is a self-hosted tool for one learner. Its first use is graduate statistics and mathematics courses, but it is meant for learning in general: any subject where "pokeable" cards (something to drag, slide, step through or label) make an idea easier to grasp, which in principle is nearly any subject. Brilliant has the right feel, but its catalog is fixed and it cannot use the learner's own courses. Course material means syllabi, slides, notes, lecture transcripts, textbook chapters, homework and software output.

In this brief a "course" is any subject of study: a class, a textbook, a certification, a topic the learner teaches themselves. Statistics is the first domain, not a limit. Subject-specific parts (widgets, notation sheets, the TeX-to-text mapping, the allowed functions in recomputed answers) are data and library entries that grow per subject. The core, the card format and the player stay subject-neutral.

The December 2026 finals were a working prototype: four hand-built card lessons (about 290 cards), two crib sheets and a Quizlet export, all made in a chat with Claude. Cardinal turns what worked there into one tool, so the next exam starts from a library instead of a blank page.

**Success:** material for a new course (in any subject) goes in, and within an evening there is a lesson set that follows the instructor's notation and emphasis. It tracks what the learner gets wrong and prints a crib sheet in their format on demand.

## Goals

- Turn a course's material into card lessons (concept, then something to poke, then a question) that follow the instructor's notation and emphasis.
- Let agents create, edit and extend lessons through MCP, including in the middle of a study session ("add that to the card").
- Keep progress and wrong answers on the server, so every device shares one state.
- Produce exam outputs from the same content: crib sheet PDFs, Quizlet exports and exam quizzes.
- Install from the browser as an app on desktop and phone (PWA), with no app store.
- Run as one self-hosted service: in a container on a home server, or locally on the learner's computer.

## Non-goals

- Other learners, accounts, sharing or a public catalog.
- An in-app model that writes lessons. Agents do the authoring through MCP.
- Video, audio lectures or a slide viewer. Source files stay in the learner's own source store.
- A general flashcard app. Spaced repetition may come later, but it doesn't drive the design.

## Anti-goals

Cardinal fails at any of these even if it works:

- Content that drifts from the course: wrong notation, topics the instructor never covered, or a cutoff or formula stated without the course's source.
- A cluttered study screen. Every toggle or menu on the card screen is a cost.
- Lessons that are hard to change once written. If a fix takes more than one MCP call, the format is wrong.
- Losing progress when cards are added, reordered or edited.
- A tool that only works for statistics. Subject-specific logic belongs in widgets, notation sheets and mapping tables, not in the card format, the player or the server.

## What the finals prototype taught us

Every row is a preference stated or a correction made during the prototype, and each maps to the capability that keeps it.

| Preference | Where it came from | What cardinal does | Capability |
|---|---|---|---|
| One idea per screen: concept, then something to poke, then a question | A request to redesign a lesson as an interleaved loop with less to juggle at once | One card at a time; Next is the only main control | `card-player` |
| Few menus or toggles on the study screen | Same request | Contents and resets live in a side drawer; nothing else is on the card | `card-player` |
| A longer quiz per lesson | A request for a quiz after the cards | Each lesson ends in a quiz built from tagged cards | `card-player` |
| Reset a chapter's answers | A request for per-section reset | Reset per chapter and per lesson, in the drawer | `card-player`, `progress-tracking` |
| Progress survives edits | Inserted cards scrambled position-keyed progress twice | Cards have stable ids; progress keys on id, never position | `lesson-content`, `progress-tracking` |
| Answer choices in random order | Correct answers clustered in one slot | Seeded shuffle per card | `card-player` |
| Numeric answers with a tolerance | Many questions asked for a computed number | Numeric cards carry an answer and a tolerance | `lesson-content`, `card-player` |
| Acronyms spelled out on first use | A request to expand acronyms on the MGF cards | Authoring rule, plus a validation check | `content-validation` |
| Worked steps on the card, not just the result | "How was E[X²] computed?", then "add it to the card" | Concept cards hold the full worked example; edits take one MCP call | `lesson-content`, `mcp-server` |
| Visual, pokeable widgets | Drag-the-point leverage, distribution explorers, grouping pictures | A widget library, parameterized per card | `widget-library`, `custom-widgets` |
| Identification drills | "Name that distribution" | A drill card type: given a story or printout, pick the model | `lesson-content` |
| The instructor's notation, not the textbook's | The course's ANCOVA form, and p counting the intercept | Each course stores a notation sheet that cards must follow | `course-notation` |
| The learner's own notation preference | Capital matrices; vectors with `\vec`, especially the ones vector | Default notation where the course has no rule | `course-notation` |
| The instructor's emphasis first | "Focus on the review questions" | Sources carry a priority; review sheets outrank slides | `course-sources`, `course-map` |
| Say what came from the course and what was added | Dagger marks on an earlier crib sheet | Every card stores its source or an `added` flag | `lesson-content`, `crib-sheet` |
| Say what material is missing | Notes stopped mid-semester; later slides were missing | Ingest reports gaps by lecture number and date | `course-map` |
| A crib sheet in the existing format | "Mimic the midterm crib sheet" | PDF from formula cards, using a saved template | `crib-sheet` |
| Exam rules shape the outputs | Calculators not allowed, so the calculator section came out | Each exam has rules (calculator, sheet size) that exports obey | `exam-rules` |
| Quizlet export | "A format I can copy into Quizlet" | Export as `term;;definition` text | `flashcard-export` |
| Calculator workflows where allowed | Calculator walkthroughs for one course | Optional aid cards, hidden when the exam bans calculators | `exam-rules` |
| Fixes for the learner's recurring mistakes | Plugging E[Y] into a nonlinear formula; mixing up rate and mean | Wrong answers are logged and tagged by misconception; agents add targeted cards | `progress-tracking`, `mcp-server` |
| Voice review works for concepts, not notation | "A lot of notation in prose is hard to follow" over voice | Each card can carry a short spoken summary with no symbols | `lesson-content`, `mcp-server` |
| Material archived in one place | "Archive the materials" | Ingest returns canonical names under the course naming scheme | `course-sources` |

## Platform direction

- **Installable web app.** The player is a PWA: install it from the browser on a laptop (Chromium browsers) or a phone (Android, and iOS through Add to Home Screen). Native wrappers such as Tauri or Capacitor stay possible later, around the same web assets.
- **MCP built in.** The same service exposes an MCP endpoint (streamable HTTP), and the command-line package offers stdio for local agents. Claude in claude.ai, Claude Code and voice sessions are the primary clients, but any MCP-capable agent can author.
- **Self-hosted.** One service, one port, one data directory. It runs as a container on a home server behind a tunnel and access proxy, or as `cardinal serve` on a laptop.
- **Sources stay outside.** Agents read course files with their own tools (a file store, a transcription service, vision for scanned slides) and send cardinal what they learn, plus each file's location and hash. Cardinal never stores copies.

## Roadmap

Six phases, each ending in a check the learner can run themselves. M2 is the core: once agents can edit cards through MCP, cardinal already beats building artifacts by hand.

| Milestone | OpenSpec change | Delivers | Gate |
|---|---|---|---|
| M0 | `add-card-format` | Card JSON format, static player, widget library, validator; the four finals lessons imported | Every imported card renders and grades the same as in the prototype |
| M1 | `add-study-server` | Server, server-side progress, installable PWA, container image and local install | One lesson studied on phone and laptop shows one progress state |
| M2 | `add-mcp-server` | MCP tools, revisions and rollback, nightly JSON export to git, custom widgets | An agent fixes a card mid-session in one call |
| M3 | `add-course-ingest` | Source register, course map, gap report, notation sheets | A new course's first lectures become a draft lesson in one evening |
| M4 | `add-exam-outputs` | Exam rules, crib sheet PDF, Quizlet export, exam quiz | A crib sheet for a real exam comes out of one call and follows that exam's rules |
| M5 | `add-offline-study` | Offline lessons and queued answers in the installed app | A lesson studied in airplane mode syncs with no lost answers |

M0 needs no server: it reuses the four finals lessons. Spring 2027 courses are the target for M3, so that the first spring exam can use M4. M5 depends only on M1 and can move earlier if phone use calls for it.

## Decisions

**Decided by the owner (2026-12-15):**

- Authoring: agents via MCP only; no in-app generator.
- Content of record: the database, with a nightly JSON export to git.
- Spaced repetition: later, after M4. Attempts are stored so it can be added.
- Custom widgets: yes, sandboxed, and promotable into the library.
- Name: Cardinal.
- Platform: an installable browser app (PWA) with a built-in MCP server.
- License: GNU GPL v3.

**Builder's calls (open to change):**

- Python with FastAPI, SQLite and the official MCP Python SDK, in one service.
- The player is the prototype's plain-JS card engine, ported as is. No front-end framework until it hurts.
- Single user. The deployment's access proxy or a bearer token is the only gate; there are no accounts in the app.
- Math is rendered with KaTeX. Crib sheets use XeLaTeX with Carlito and DejaVu Math, as on the finals sheets.
- Source files stay in the learner's source store; cardinal stores locations and hashes, not copies.

**Approaches considered:**

| Approach | How it works | Gains | Costs |
|---|---|---|---|
| A. Static lessons in git | Card JSON in a repository, a single-page player, progress in browser storage | Almost no server; content is diffable text | Progress differs per device; no mistake log for agents; edits need a git commit |
| **B. Web app + MCP, agents author (chosen)** | One service with player, API, SQLite and MCP endpoint; agents write cards through MCP | One progress state everywhere; agents read mistakes and fix cards in one call; the prototype's engine carries over | A server to maintain; content lives in a database (mitigated by the JSON export to git) |
| C. Web app with a built-in generator | B, plus an in-app pipeline on a small local model | Works without an agent session | Graduate-level technical material needs correct derivations and arithmetic; a small local model is weak at both, and checking its output costs more than writing it |

C may return later in a narrow role: a local model could take bulk, checkable jobs such as reformatting or acronym lint. It should not write explanations.

## Glossary

- **Course:** a subject of study (a class, a textbook, a self-taught topic) with its sources, course map, notation sheet, exams and lessons.
- **Lesson (deck):** what the learner opens and studies; an ordered list of chapters.
- **Chapter:** an ordered list of cards within a lesson.
- **Card:** one screen of a lesson: concept, try-it, multiple choice, numeric or drill.
- **Try-it:** a card with a widget the learner pokes until the readout matches a prompt.
- **Widget:** a reusable interactive component configured by JSON parameters; it reports a readout.
- **Attempt:** one recorded answer to a question card.
- **Source:** a registered course file (location, hash, kind, lecture, priority).
- **Course map:** lecture-by-lecture topics, their source pages, priorities and notation.
- **`added`:** the flag on a card that no course material backs.
