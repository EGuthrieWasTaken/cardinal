# Design: Card format, static player and validator (M0)

## Context

The finals prototype is four single-page HTML lessons, also kept as claude.ai artifacts ("Seeing distributions", "Joint, sums and limits", "Conditioning, layer by layer" and "Regression you can push"). Each page holds its cards as a JavaScript array next to a plain-JS engine, plus a set of widget functions and statistics helpers such as the log-gamma function, `erf`, and the incomplete gamma and beta functions. Progress lives in `localStorage` and is keyed by card position. Math is rendered with KaTeX's auto-render using `\( \)` and `\[ \]` delimiters. Figtree and KaTeX load from public CDNs.

M0 turns that into a format, an engine and a validator that later milestones build on. No server exists yet. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**

- One JSON schema that the player (JavaScript), the validator and the later server (Python) all read.
- Port the prototype's engine and widgets with as little change as possible: "ported as is" was the decision.
- A validator that runs from the command line and in CI against a folder of lesson JSON files.

**Non-Goals:**

- No server, database or API. The M0 player reads JSON files served statically.
- No front-end framework or build step.
- No migration of prototype progress. It was keyed by position and lived in one browser.

## Decisions

### Content schema in JSON Schema, checked into the repo

`schema/lesson.schema.json` (JSON Schema draft 2020-12) defines a lesson document. Each widget ships its own parameter schema. Both the JavaScript player and the Python validator load the same files.
*Alternative:* Pydantic models as the source of truth, exporting the schema. That is rejected for M0 because the player has to validate without Python. In M1 the Python models can be generated from, or tested against, the schema.

### One file per lesson; ids are course-scoped slugs

A lesson file holds lesson metadata, chapters and cards. Card ids are kebab-case, at most 64 characters, unique within a course, and conventionally prefixed by chapter (for example `leverage-hat-diagonal`). The prefix is a convention only: moving a card to another chapter keeps its id. The importer derives ids from card titles once, and they never change after that.
*Alternative:* UUIDs. Rejected because agents and diffs both benefit from readable ids, and a slug is just as stable.

### Fixed serialization

The JSON writer sorts object keys by a fixed per-type order (`id`, `type`, `status`, `body`, and so on), keeps arrays in content order, uses two-space indentation and ends with a newline. This keeps byte-identical round trips and readable git diffs, which matters again for the M2 export.

### Plain-JS engine as ES modules

Split the prototype's inline script into ES modules: `player.js`, `grading.js`, `shuffle.js`, `stats.js` (the special functions) and `widgets/*.js`. They load with `<script type="module">` and need no bundler. KaTeX and Figtree are vendored under `web/vendor/` and served from the app's origin. That removes the CDN dependency the installable app (M1) cannot have.

### Widget module contract

Each widget module exports `name`, `schema` and `mount(element, params, onReadout)`. `mount` returns an object with `destroy()`. `onReadout` receives a flat object of named numbers and strings. A try-it target is a small predicate over readout names, such as `{"leverage": {"gte": 0.5}}`, so no code is stored in cards.

### Seeded shuffle

seed = 32-bit hash of the card id (cyrb53, truncated), fed to a small PRNG (mulberry32), then a Fisher–Yates shuffle. The answer key and recorded answers use written indices; only the display is permuted.

### Numeric input

The parser accepts `-1.5`, `2e-3`, `3/8`, and a leading `.5`. The tolerance check is `|x - a| <= tol` for absolute tolerance and `|x - a| <= tol * |a|` for relative. Listed wrong values are checked after the correct answer, so a misconception tag never applies to a correct answer.

### Validator in Python, walk-through with Playwright

The `cardinal validate <path>` command is the start of the Python package the server grows from in M1. Static checks run in Python. The render walk-through drives the real player in headless Chromium through Playwright and reads findings the player reports in a test mode. Recomputed answers are evaluated by a restricted evaluator: Python `ast` parsing with an allowlist of math functions and `scipy.stats` distribution methods (`norm.cdf`, `t.ppf`, `binom.pmf` and so on). There is no attribute access beyond that allowlist and no calls to anything else.
*Alternative:* evaluate in JavaScript with the prototype's `stats.js`. Rejected: an independent implementation is a better check on the engine's own math.

### M0 progress stays in the browser

Until M1, the player stores answers and the resume position in `localStorage` keyed by `course/lesson` and card id. M1 replaces this store behind the same internal interface.

### Importing the prototype

A one-off importer reads each prototype page's card array (a JavaScript object literal) by evaluating it in a headless browser. It maps the prototype's fields to the schema, derives ids, marks provenance (sources, or `added` where the prototype marked additions), and writes lesson JSON. A person reviews the output. The importer is kept in `tools/` for reference but is not part of the product.

## Risks / Trade-offs

- [Some prototype cards inline one-off drawing code that fits no general widget] → give such a widget parameters or a narrow library entry. If it is truly unique, keep it as a library widget for now; custom sandboxed widgets arrive in M2.
- [Recomputation needs SciPy, a heavy dependency] → it is needed on the server side only, and the container image carries it anyway.
- [Source pages for prototype cards are not recorded everywhere] → import such cards with sources where the prototype has them and `added` elsewhere, then fix them up when the course's sources are registered in M3.
- [Vendored KaTeX goes stale] → pin the version and record it in `web/vendor/README.md`.

## Open Questions

- Should card ids be unique per course or across the whole library? Per course is the decision. Lessons copied between courses would then need new ids, which can wait until that happens.
