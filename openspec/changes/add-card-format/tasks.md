# Tasks

## 1. Content format

- [x] 1.1 Write `schema/lesson.schema.json` covering courses, lessons, chapters, all five card types, widgets, sources, `added`, tags, spoken summary, flashcard pair and status; verify with schema tests over valid and invalid fixtures
- [x] 1.2 Add the fixed-order JSON writer and reader in the Python package; verify that a round-trip test produces byte-identical output and that TeX backslashes survive
- [x] 1.3 Document the format with one example per card type in `docs/content-format.md`; verify every example passes the schema test
- [x] 1.4 Add a `python` job to `.github/workflows/ci.yml` that runs the package's tests, and add it to the `ci` gate's `needs`; verify the job runs and passes on the pull request

## 2. Validator

- [x] 2.1 Create the Python package and the `cardinal validate <path>` command that prints findings as JSON or text; verify with a fixture that has one error and one warning
- [x] 2.2 Add schema, control-character, TeX parse and `<` checks; verify each with a failing and a passing fixture
- [x] 2.3 Add acronym and source checks; verify first-use order across chapters with a fixture
- [x] 2.4 Add the restricted computation evaluator; verify that correct, wrong and disallowed-function computations each produce the expected finding
- [x] 2.5 Add the spoken-summary symbol check and the draft gate; verify that publishing a card with an error is refused and one with only warnings is allowed

## 3. Player

- [x] 3.1 Split the prototype engine into ES modules and vendor KaTeX and Figtree; verify a lesson renders with the network limited to the app's origin
- [x] 3.2 Implement card types, answer locking, explanations and the seeded shuffle; verify with browser tests that option order is the same across two page loads and that grading uses written indices
- [x] 3.3 Implement numeric parsing and tolerance grading, including listed wrong values and their misconception tags; verify with unit tests over decimals, scientific notation, fractions and junk input
- [x] 3.4 Implement the Contents drawer, chapter and lesson reset, keyboard navigation, resume position and the lesson home; verify with browser tests
- [x] 3.5 Implement the lesson-end quiz with held-back feedback and the score review; verify with a browser test
- [x] 3.6 Implement the dagger marker, published-only filtering, themes, reduced motion and touch targets; verify with browser tests at 320 px and in dark mode (showing a card with a pending edit as last published needs revisions, so it moved to M2, `add-mcp-server` task 2.4)
- [x] 3.7 Add a `browser` CI job that runs the player's browser tests in headless Chromium, and add it to the `ci` gate's `needs`; verify the job runs and passes on the pull request

## 4. Widgets

- [x] 4.1 Define the widget module contract and readout target predicates; verify with a test widget
- [x] 4.2 Port the catalog widgets from the prototype with parameter schemas and keyboard support; verify each mounts with its defaults and updates its readout when driven by keyboard
- [x] 4.3 Port any further widgets the four lessons use; verify the importer reports no unknown widget

## 5. Render walk-through

- [x] 5.1 Add the player's test mode and the Playwright walk-through to `cardinal validate`, and run it over the fixtures in the `browser` CI job; verify it reports a card whose stored answer grades wrong

## 6. Import the finals lessons

- [x] 6.1 Write the importer in `tools/` and import the four finals lessons; verify the output passes `cardinal validate` with no errors
- [x] 6.2 Review the imported cards against the prototype pages; verify the M0 gate: every card renders and grades the same as in the prototype, recorded as a checklist in the change folder
