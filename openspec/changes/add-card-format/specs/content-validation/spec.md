# Spec Delta

## Purpose

The checks that keep lesson content correct and renderable before the learner sees it. Content that fails a check stays a draft.

## ADDED Requirements

### Requirement: Machine-readable findings
Validation SHALL return its findings as a list. Each finding has a severity (`error` or `warning`), the card id, the field, a message, and a suggested fix where one exists.

#### Scenario: Finding names its card
- **WHEN** validation finds a problem in a card's explanation
- **THEN** the finding gives the card id, the field `explanation`, a severity and a message

### Requirement: Schema check
Validation SHALL check every card against the content schema and the widget parameter schemas, and report each mismatch as an error.

#### Scenario: Missing tolerance
- **WHEN** a numeric card has no tolerance
- **THEN** validation reports an error for that card's `tolerance` field

### Requirement: Control-character check
Validation SHALL report an error for any control character other than a line break in a text field. Such characters are the trace of TeX commands such as `\tfrac` or `\big` lost to string escapes.

#### Scenario: Escaped tab caught
- **WHEN** a card body contains a tab character followed by `frac`
- **THEN** validation reports an error naming the card and suggesting `\tfrac`

### Requirement: TeX check
Validation SHALL parse every TeX expression and report each one that fails as an error. It SHALL report a bare `<` inside TeX as a warning and suggest `\lt`.

#### Scenario: Unbalanced braces
- **WHEN** a card contains `\(\frac{1}{2\)`
- **THEN** validation reports an error with the expression and the card id

#### Scenario: Less-than in TeX
- **WHEN** a card contains `\(p < 0.05\)`
- **THEN** validation reports a warning suggesting `\lt`

### Requirement: Acronym check
Validation SHALL warn when an acronym appears in a lesson before it is spelled out, unless the acronym is on the course's list of acronyms that need no expansion. First use is judged in chapter order, card order, and within a card from body to explanation.

#### Scenario: Unexpanded acronym
- **WHEN** the first card that mentions MGF does not spell out "moment generating function"
- **THEN** validation warns on that card and names the acronym

#### Scenario: Expanded acronym
- **WHEN** a card says "moment generating function (MGF)" before any other card uses MGF
- **THEN** validation reports nothing about MGF

### Requirement: Source check
Validation SHALL report an error for a card that has neither a source reference nor the `added` flag.

#### Scenario: Unsourced card
- **WHEN** a card has no sources and is not flagged `added`
- **THEN** validation reports an error for that card

### Requirement: Recomputed numeric answers
A numeric card SHALL accept a computation: an expression over standard math and probability-distribution functions. Validation SHALL evaluate it in code and report an error when the result differs from the stored answer by more than the tolerance.

#### Scenario: Hand arithmetic caught
- **WHEN** a card stores 0.0228 but its computation evaluates to 0.0250 with tolerance 0.0005
- **THEN** validation reports an error showing both values

#### Scenario: Computation cannot run code
- **WHEN** a computation calls a function outside the allowed set
- **THEN** validation reports an error and runs nothing

### Requirement: Spoken summary check
Validation SHALL warn when a spoken summary contains TeX, math symbols or Greek letters.

#### Scenario: Symbol in spoken summary
- **WHEN** a spoken summary contains "σ²"
- **THEN** validation warns and suggests spelling it out, such as "sigma squared"

### Requirement: Render walk-through
Validation SHALL open every card in a headless browser and render it. It SHALL answer each question card with its stored correct answer, and report an error for any card that throws, fails to render math, or does not grade its own answer as correct.

#### Scenario: Card fails its own answer
- **WHEN** a multiple-choice card's stored index points to a wrong option because the options were reordered by hand
- **THEN** the walk-through reports an error for that card

### Requirement: Draft gate
A card SHALL NOT move from `draft` to `published` while validation reports an error for it. Warnings SHALL NOT block publishing.

#### Scenario: Error blocks publishing
- **WHEN** a draft card with one validation error is published
- **THEN** it stays a draft and the error is returned

#### Scenario: Warning does not block
- **WHEN** a draft card with only an acronym warning is published
- **THEN** it becomes published and the warning is returned
