# Spec Delta

## Purpose

A longer quiz over an exam's whole scope, weighted toward what the learner has gotten wrong, for the last stretch before the exam.

## ADDED Requirements

### Requirement: Weighted assembly
`build_exam_quiz` SHALL assemble a quiz from published question cards tagged `quiz` within the exam's scope, after applying its rules. Selection SHALL favor cards whose topics or misconceptions the learner has answered wrong more often, and topics with higher priority.

#### Scenario: Weak topics favored
- **WHEN** the learner has many wrong answers on one topic and none on another, with equal priority
- **THEN** the quiz holds more cards from the first topic than from the second

### Requirement: Quiz size
An exam quiz SHALL hold twenty questions by default, or a requested number. It SHALL hold fewer only when the scope has fewer eligible cards, and say so.

#### Scenario: Small scope
- **WHEN** a quiz of twenty is requested and the scope has twelve eligible cards
- **THEN** the quiz holds twelve cards and the response says why

### Requirement: Played like a lesson-end quiz
The exam quiz SHALL be playable in the player with the same behavior as a lesson-end quiz: no feedback until the end, then a score and a review. Its answers SHALL be recorded as quiz attempts.

#### Scenario: Take the exam quiz
- **WHEN** the learner opens an exam quiz from the lesson home and answers every question
- **THEN** the player shows the score and review, and the attempts are recorded in `quiz` mode

### Requirement: Agent access
`build_exam_quiz` SHALL return the selected card ids and a link that opens the quiz in the player.

#### Scenario: Agent builds a quiz
- **WHEN** an agent builds an exam quiz for the final
- **THEN** it receives the card ids and a link the learner can open
