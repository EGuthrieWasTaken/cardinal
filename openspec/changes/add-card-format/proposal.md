# Proposal: Card format, static player and validator (M0)

## Why

The December 2026 finals prototype was four hand-built lessons (about 290 cards), each a single-page artifact. The content is locked inside HTML, and progress was keyed on a card's position, so inserting a card scrambled saved answers twice. Before there is any server, cardinal needs a content format that is easy to edit, safe to render and stable under edits, and proof that the prototype's lessons fit it.

## What Changes

- Define the lesson content format: course, lesson, chapter and card, stored as JSON, with a stable slug id on every card.
- Define five card types (concept, try-it, multiple choice, numeric, drill) and the lesson-end quiz built from question cards tagged `quiz`.
- Port the prototype's plain-JS card engine into a player that renders lessons from that JSON with no server.
- Extract the prototype's interactive widgets into a library configured by JSON parameters.
- Add a validator: schema, TeX safety, acronyms, sources, numeric answers recomputed in code, and a headless walk through every card.
- Import the four finals lessons into the format.

The format, player and validator assume no subject. Statistics is the first domain: the prototype's lessons, its widget catalog and its allowed recomputation functions are the starting set, and other subjects extend them (custom widgets arrive in M2).

**Milestone:** M0. **Gate:** every imported card renders and grades the same as it did in the prototype.

**Out of scope:** the server, progress shared between devices, MCP, ingest, exam exports and offline sync. Those come in M1 to M5. Until M1, the player keeps progress in the browser, keyed by card id.

## Capabilities

### New Capabilities

- `lesson-content`: the content model and its JSON interchange format. Covers courses, lessons, chapters, cards, card types, stable ids, sources, tags, spoken summaries and status.
- `card-player`: the study screen. One card per screen, grading, the Contents drawer, resets and the lesson-end quiz.
- `widget-library`: reusable interactive widgets ("pokeable systems"), each set up by JSON parameters and reporting its state as a readout.
- `content-validation`: the checks that hold content back as a draft until it is correct and renderable.

### Modified Capabilities

None.

## Impact

- New: the content JSON schema, the player's web assets, widget modules, a validator command, and the four imported lessons as fixtures.
- Dependencies: a TeX math renderer and the Figtree font, both served from the app's own origin, and a headless browser for the walk-through.
- No existing code is affected; the repository has none yet.
