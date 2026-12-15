# Spec Delta

## Purpose

Produces a printable crib sheet in the learner's established format from the course's formula cards, ready the night before an exam.

## ADDED Requirements

### Requirement: Built from formula cards
`export_crib_sheet` SHALL build a PDF from the published cards tagged `formula` within the exam's scope, grouped by topic in course order, after applying the exam's rules.

#### Scenario: Sheet for an exam
- **WHEN** an agent exports a crib sheet for the final
- **THEN** the PDF holds the in-scope formula cards grouped by topic, and nothing out of scope

### Requirement: Saved template
The layout SHALL come from a saved template, chosen per course or per exam. The default template SHALL reproduce the established sheet: black title bars on topic headings, two sides and two columns per side.

#### Scenario: Default layout
- **WHEN** a crib sheet is exported with no template chosen
- **THEN** it uses two columns per side with black title bars over each topic

### Requirement: Fits the allowed size
The sheet SHALL fit the exam's allowed pages and sides without shrinking text below a minimum readable size. When content does not fit, the export SHALL fail with how much overflows and the lowest-priority topics that could be dropped.

#### Scenario: Too much content
- **WHEN** the in-scope formula cards need more than the allowed two sides
- **THEN** no PDF is produced, and the response gives the overflow and the lowest-priority topics

### Requirement: Added content marked
Items from cards flagged `added` SHALL carry a dagger, and the sheet SHALL carry a footnote that explains the mark.

#### Scenario: Dagger and footnote
- **WHEN** one formula on the sheet comes from an `added` card
- **THEN** that formula carries a dagger and the footnote explains it

### Requirement: Delivery
The PDF SHALL be downloadable from the app, and the export tool SHALL return a link to it with its page count.

#### Scenario: Agent gets a link
- **WHEN** a crib sheet export succeeds
- **THEN** the tool returns a download link and the page count
