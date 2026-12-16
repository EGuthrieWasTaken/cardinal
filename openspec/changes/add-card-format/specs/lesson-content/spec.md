# Spec Delta

## Purpose

Defines how cardinal stores course content (courses, lessons, chapters and cards) for any subject: a "course" is any subject of study, whether a class, a textbook or a self-taught topic. The model assumes no subject so that an agent can change any card in one call and the learner's progress survives every edit.

## ADDED Requirements

### Requirement: Content hierarchy
The system SHALL organize content as courses that hold ordered lessons, lessons that hold ordered chapters, and chapters that hold ordered cards. A lesson is what the learner opens and studies; "deck" is an informal synonym for a lesson.

#### Scenario: Lesson loads in stored order
- **WHEN** a lesson is loaded
- **THEN** its chapters, and the cards within each chapter, are returned in their stored order

### Requirement: Course record
Every course SHALL store an id, a title and a list of acronyms that need no expansion in its lessons. A course MAY store a course code, which a self-taught subject does not have.

#### Scenario: Course with acronym list
- **WHEN** a course is saved with a code, a title and the acronyms `SAS` and `ANOVA` listed as needing no expansion
- **THEN** reading the course returns its code, title and both acronyms

#### Scenario: Course without a code
- **WHEN** a course is saved with a title and no course code
- **THEN** the save succeeds and reading the course returns no code

### Requirement: Stable card ids
Every card SHALL have an id that is a kebab-case slug, unique within its course, set when the card is created and never derived from or changed by the card's position.

#### Scenario: Inserting a card does not renumber others
- **WHEN** a card is inserted before existing cards in a chapter
- **THEN** every existing card keeps its id

#### Scenario: Duplicate id rejected
- **WHEN** content is saved with two cards in the same course sharing one id
- **THEN** the save fails and the error names the duplicated id

### Requirement: Card types
Every card SHALL have exactly one type: `concept`, `try-it`, `multiple-choice`, `numeric` or `drill`. Multiple-choice, numeric and drill cards are question cards.

#### Scenario: Unknown type rejected
- **WHEN** a card is saved with the type `essay`
- **THEN** the save fails and the error lists the allowed types

### Requirement: Card body and explanation
Every card SHALL store a body in Markdown with inline TeX between `\(` and `\)` and display TeX between `\[` and `\]`. Every question card SHALL also store an explanation, shown after the learner answers.

#### Scenario: Concept card with worked example
- **WHEN** a concept card is saved with a body holding an explanation and a full worked example in TeX
- **THEN** reading the card returns the body exactly as saved

#### Scenario: Question card without explanation rejected
- **WHEN** a numeric card is saved with no explanation
- **THEN** the save fails and the error names the card id and the missing field

### Requirement: Multiple-choice answers
A multiple-choice card SHALL store between two and five options and the index of the correct option in the order the options were written.

#### Scenario: Too many options rejected
- **WHEN** a multiple-choice card is saved with six options
- **THEN** the save fails and the error states the allowed range of 2 to 5

### Requirement: Numeric answers
A numeric card SHALL store an answer value and a tolerance, marked as either absolute or relative.

#### Scenario: Relative tolerance stored
- **WHEN** a numeric card is saved with answer 0.0228 and a relative tolerance of 1%
- **THEN** reading the card returns the answer, the tolerance and its kind

### Requirement: Misconception tags on wrong answers
The format SHALL let each wrong option of a multiple-choice or drill card, and each listed wrong value of a numeric card, carry a misconception tag. A listed wrong value also carries its own tolerance. When a learner gives that answer, the tag records why they missed.

#### Scenario: Tagged wrong option
- **WHEN** a multiple-choice card is saved with a wrong option tagged `plug-in-mean-nonlinear`
- **THEN** reading the card returns that tag with that option

#### Scenario: Tagged wrong numeric value
- **WHEN** a numeric card lists the wrong value 2.5 with tolerance 0.01 and the tag `rate-vs-mean`
- **THEN** reading the card returns the wrong value, its tolerance and its tag

### Requirement: Drill stimulus
A drill card SHALL store a stimulus and options that each name a model, test, distribution or other named thing the learner must identify, plus the index of the correct option. The stimulus is a short story or a preformatted printout such as statistical software output.

#### Scenario: Printout kept verbatim
- **WHEN** a drill card is saved with a software printout as its stimulus
- **THEN** reading the card returns the printout with its spacing and line breaks unchanged

### Requirement: Widgets on cards
Every card SHALL accept an optional widget reference: a widget name and its parameters. A try-it card SHALL have one, together with a prompt and, optionally, a target state for the widget's readout and a reveal, the text to show once that target is reached.

#### Scenario: Try-it card without widget rejected
- **WHEN** a try-it card is saved with no widget
- **THEN** the save fails and the error names the card id

#### Scenario: Concept card with illustrating widget
- **WHEN** a concept card is saved with a distribution explorer widget and its parameters
- **THEN** reading the card returns the widget name and parameters

### Requirement: Sources or added flag
Every card SHALL carry either one or more source references or the flag `added`, which states that no course material backs the card. A source reference gives a source file's location and a page, slide or timestamp.

#### Scenario: Card citing a slide
- **WHEN** a card is saved with a source reference to a lecture's slides, page 14
- **THEN** reading the card returns the source location and page

#### Scenario: Card flagged added
- **WHEN** a card is saved with the `added` flag and no sources
- **THEN** reading the card returns `added` as true

### Requirement: Card tags
Every card SHALL accept tags. The format SHALL recognize the namespaced tags `topic:`, `exam:` and `misconception:`, and the flags `formula`, which feeds crib sheets, and `quiz`, which puts a question card in the lesson-end quiz.

#### Scenario: Filter by tag
- **WHEN** a lesson's cards are filtered by the tag `formula`
- **THEN** only the cards carrying `formula` are returned

### Requirement: Spoken summary
Every card SHALL accept an optional spoken summary: a short plain-language version with no symbols, for voice review.

#### Scenario: Spoken summary stored
- **WHEN** a card is saved with a spoken summary
- **THEN** reading the card returns the summary unchanged

### Requirement: Flashcard pair
Every card SHALL accept an optional flashcard pair, a term and a definition, for flashcard exports.

#### Scenario: Flashcard pair stored
- **WHEN** a card is saved with the term "Cook's distance" and a one-line definition
- **THEN** reading the card returns both

### Requirement: Card status
Every card SHALL have a status of `draft` or `published`. New and changed cards start as `draft`.

#### Scenario: New card is a draft
- **WHEN** a card is created
- **THEN** its status is `draft`

### Requirement: JSON interchange format
The system SHALL read and write each lesson as one JSON document holding its chapters and cards. Keys and cards SHALL be written in a fixed order, so the same content always serializes to the same bytes.

#### Scenario: Round trip is lossless
- **WHEN** a lesson is written to JSON, read back and written again
- **THEN** the two JSON documents are byte-identical

#### Scenario: TeX survives storage
- **WHEN** a card body containing `\tfrac`, `\big` and `\beta` is written to JSON and read back
- **THEN** each command still begins with a backslash and no control characters appear
