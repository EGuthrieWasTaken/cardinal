# mcp-server Specification

## Purpose

The interface agents use to write and fix lessons, check them, and read the learner's progress and mistakes. Agents do all authoring; the server validates, stores and renders.

## Requirements

### Requirement: Transports
Cardinal SHALL offer its MCP server over streamable HTTP at a path on the main service and over stdio from the command-line package. Both SHALL expose the same tools.

#### Scenario: Same tools on both transports
- **WHEN** an agent lists tools over HTTP and over stdio
- **THEN** both lists hold the same tools with the same input schemas

### Requirement: Access control
The HTTP MCP endpoint SHALL follow the service's access mode and reject calls that do not meet it, before running any tool.

#### Scenario: Unauthenticated call
- **WHEN** token mode is on and an MCP request arrives without the token
- **THEN** the request is rejected with 401 and no tool runs

### Requirement: Orientation
`list_courses` SHALL return every course with its lessons. `get_course` SHALL return one course with its lessons, chapters, card counts by status, and the course's notation sheet and exam rules when they exist.

#### Scenario: Start of a session
- **WHEN** an agent calls `get_course` for a course with two lessons
- **THEN** it receives both lessons with their chapters and the number of draft and published cards in each

### Requirement: Lesson structure
`put_lesson` SHALL create a lesson, or update its title and chapter list (chapter ids, titles and order), in one call.

#### Scenario: Add a chapter
- **WHEN** an agent calls `put_lesson` with the existing chapters plus a new one at the end
- **THEN** the lesson has the new chapter and the existing chapters and cards are unchanged

### Requirement: Create cards
`create_cards` SHALL add one or more cards to a chapter at a given position in one call and return their ids. New cards SHALL be drafts.

#### Scenario: Batch create
- **WHEN** an agent creates five cards at the end of a chapter
- **THEN** the call returns five ids, all five cards are drafts, and the earlier cards keep their order

### Requirement: One-call edits
`update_card` SHALL change any subset of a card's fields in one call, without resending the rest of the card. It SHALL also replace a unique piece of text inside a text field (old text to new text).

#### Scenario: Add a worked step
- **WHEN** an agent calls `update_card` replacing one line of a card's body with that line plus a worked step
- **THEN** the card's body holds the new step and every other field is unchanged

#### Scenario: Ambiguous replacement
- **WHEN** the old text appears twice in the field
- **THEN** the call fails, says the text is not unique, and changes nothing

### Requirement: Edited cards return to draft
Any content change to a published card SHALL return it to `draft` until it passes validation again and is republished. A card that passes validation in the same call that changes it SHALL be republished automatically.

#### Scenario: Valid fix stays visible
- **WHEN** an agent fixes a typo in a published card's explanation and the card still passes validation
- **THEN** the card is published with the fix

#### Scenario: Broken fix is held back
- **WHEN** an agent's edit leaves a published card with a TeX error
- **THEN** the learner keeps seeing the last published revision, and the call returns the error

### Requirement: Move and delete
`move_card` SHALL move a card to another position or chapter without changing its id. `delete_card` SHALL remove a card from its lesson while keeping its revisions and attempts.

#### Scenario: Move keeps progress
- **WHEN** an agent moves an answered card into another chapter
- **THEN** the card keeps its id and still shows as answered

### Requirement: Read a card
`get_card` SHALL return a card by id, or by lesson and the card number the player shows, with its status and its current validation findings.

#### Scenario: Card by screen number
- **WHEN** the learner asks what is on card 21 and the agent calls `get_card` with the lesson and number 21
- **THEN** it receives the card the player currently shows as card 21

### Requirement: Validate and publish
`validate` SHALL run content validation on a card, a chapter or a lesson and return the findings. `publish` SHALL publish the given drafts that have no errors and report the ones held back, with their errors.

#### Scenario: Partial publish
- **WHEN** an agent publishes a chapter of ten drafts, one of which has an error
- **THEN** nine cards are published and the response lists the tenth with its error

### Requirement: Progress for agents
`get_progress` SHALL return the cards seen, answered correctly and answered wrong, with the answers given. It SHALL filter by course, lesson and date range.

#### Scenario: Last week's progress
- **WHEN** an agent requests progress for one course over the past seven days
- **THEN** it receives only that course's attempts from those days

### Requirement: Mistakes for agents
`get_mistakes` SHALL return wrong answers grouped by tag and misconception, with counts, the cards involved and the answers given.

#### Scenario: Recurring misconception
- **WHEN** the learner has answered four cards wrong with the misconception `rate-vs-mean`
- **THEN** `get_mistakes` returns a `rate-vs-mean` group with a count of 4 and those cards

### Requirement: Review sets
`start_review` SHALL return a short set of published cards, ten by default, drawn from recent mistakes and the topics of an upcoming exam, each with its spoken summary, for a voice or chat review. Cards without a spoken summary SHALL be marked as such.

#### Scenario: Voice run-through
- **WHEN** an agent calls `start_review` for a course with recent mistakes
- **THEN** it receives up to ten cards weighted toward those mistakes, each with its spoken summary or a marker that it has none

### Requirement: Widget catalog for agents
`list_widgets` SHALL return every available widget with its parameter schema, its readout values and a one-line description.

#### Scenario: Choosing a widget
- **WHEN** an agent calls `list_widgets`
- **THEN** each entry carries enough schema to write valid parameters without reading code

### Requirement: Authoring guide
The server SHALL publish an authoring guide as an MCP prompt and an MCP resource. It covers card types, one idea per card, worked examples on concept cards, sourcing and the `added` flag, acronym and notation rules, spoken summaries and misconception tags.

#### Scenario: New agent learns the house style
- **WHEN** an agent that has never used cardinal reads the authoring guide
- **THEN** it has the rules validation enforces and the conventions validation cannot check

### Requirement: Actionable, atomic errors
Every tool error SHALL name the card id or field at fault and say how to fix it. A failed call SHALL change nothing.

#### Scenario: Failed batch changes nothing
- **WHEN** `create_cards` is called with five cards and the fourth has a duplicate id
- **THEN** no card is created and the error names the fourth card's id
