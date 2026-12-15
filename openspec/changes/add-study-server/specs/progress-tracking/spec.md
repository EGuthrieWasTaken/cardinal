# Spec Delta

## Purpose

Records every answer on the server, so that every device shows one progress state and agents have a history of wrong answers to work from.

## ADDED Requirements

### Requirement: Attempts stored on the server
Each answer SHALL be stored on the server as an attempt. An attempt records the card id, the version of the card's answer key it was answered under, the answer given, whether it was correct, the misconception tag if the answer carries one, the mode (`lesson` or `quiz`), the time and a device label. The answer given is a written option index or the number entered.

#### Scenario: Wrong option recorded with misconception
- **WHEN** the learner picks a wrong option tagged `plug-in-mean-nonlinear`
- **THEN** the server stores an attempt marked wrong with that tag, the card id and the time

### Requirement: One progress state across devices
Every device SHALL show the progress the server holds. An answer given on one device SHALL appear on another the next time that device loads the lesson.

#### Scenario: Phone then laptop
- **WHEN** the learner answers ten cards on a phone and then opens the same lesson on a laptop
- **THEN** the laptop shows those ten cards answered, with the same answers

### Requirement: Progress keyed by card id
Progress SHALL be keyed by card id. Inserting, moving or editing cards SHALL never change which cards show as answered.

#### Scenario: Card inserted before answered cards
- **WHEN** an agent inserts a card at the start of a chapter whose cards are all answered
- **THEN** the existing cards still show as answered and the new card shows as unanswered

#### Scenario: Card moved to another chapter
- **WHEN** an answered card is moved to a different chapter
- **THEN** it still shows as answered in its new place

### Requirement: Reset keeps history
Resetting a chapter or a lesson SHALL clear the shown answers of its cards. It SHALL keep the earlier attempts in the history, marked as made before that reset.

#### Scenario: History survives reset
- **WHEN** the learner resets a chapter in which they answered three cards wrong
- **THEN** the chapter shows as unanswered and the three wrong attempts are still in the history

### Requirement: Resume position on the server
The server SHALL store the last card viewed in each lesson, so the lesson resumes there on any device.

#### Scenario: Resume on another device
- **WHEN** the learner stops on card 37 on a laptop and opens the lesson on a phone
- **THEN** the phone opens the lesson at card 37

### Requirement: Progress summary
The system SHALL report, for each lesson and chapter, the number of published cards and how many were seen, answered correctly and answered wrong since the last reset.

#### Scenario: Chapter summary
- **WHEN** a chapter has twelve published cards, nine seen, five answered correctly and two wrong
- **THEN** the summary for that chapter reports 12, 9, 5 and 2

### Requirement: Answers checked against changed cards
When a card's answer key changes after the learner answered it, the card SHALL show as needing a new answer. The old attempt stays in the history with the answer-key version it was answered under.

#### Scenario: Corrected answer key
- **WHEN** an agent fixes the stored answer of a card the learner had answered under the old key
- **THEN** the card shows as unanswered and the old attempt keeps its original answer-key version and result
