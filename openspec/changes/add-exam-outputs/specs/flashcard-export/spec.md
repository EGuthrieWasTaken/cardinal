# Spec Delta

## Purpose

Exports flashcards as text that Quizlet can import, so the learner can drill terms and formulas on a phone with the tools they already use.

## ADDED Requirements

### Requirement: Quizlet text format
`export_quizlet` SHALL output one card per line, with the term and definition separated by `;;`. Line breaks inside a term or definition SHALL become spaces.

#### Scenario: One line per card
- **WHEN** three cards with flashcard pairs are exported
- **THEN** the output has three lines, each a term, `;;` and a definition

### Requirement: Which cards are exported
The export SHALL include published cards that have a flashcard pair, within a given lesson or the scope of a given exam, after applying the exam's rules.

#### Scenario: Cards without pairs skipped
- **WHEN** a lesson has twenty cards and eight have flashcard pairs
- **THEN** the export has eight lines

### Requirement: Readable math
TeX in terms and definitions SHALL be converted to readable plain text with Unicode symbols. Items that cannot be converted cleanly SHALL be listed in the response.

#### Scenario: Greek letters
- **WHEN** a definition contains `\(\mu \pm 2\sigma\)`
- **THEN** the exported text reads `μ ± 2σ`
