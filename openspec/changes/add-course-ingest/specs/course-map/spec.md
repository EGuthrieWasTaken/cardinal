# Spec Delta

## Purpose

A lecture-by-lecture map of each course that agents build from its sources and write cards from. It records the instructor's emphasis and shows plainly what material is missing and what is not yet covered.

## ADDED Requirements

### Requirement: Lecture records
`put_course_map` SHALL store one record per lecture: number, date, topics, the source pages for each topic, and notation introduced. An agent SHALL be able to add or replace single lecture records without resending the rest of the map. `get_course_map` SHALL return the map.

#### Scenario: Add one lecture
- **WHEN** an agent puts the record for lecture 18 into a map that already holds lectures 1 to 17
- **THEN** the map holds lectures 1 to 18 and lectures 1 to 17 are unchanged

### Requirement: Topic priority
Each topic SHALL carry a priority. A review sheet that covers a topic, or an instructor remark such as "this will be on the exam", SHALL raise the topic's priority. The reason and its source SHALL be recorded.

#### Scenario: Remark raises priority
- **WHEN** an agent records that the instructor said a topic will be on the exam, citing the transcript and timestamp
- **THEN** the topic's priority rises and the map shows the remark and its source as the reason

### Requirement: Gap report
`get_gaps` SHALL report missing material by lecture number and date, in a short list. It covers lecture numbers with no record, lectures missing an expected kind of material, a kind of material that stops after a date, and homework with no matching output or solutions.

#### Scenario: Slides and notes stop early
- **WHEN** slides are registered for lectures 1 to 16 of 24 and notes stop after October 22
- **THEN** the gap report says "slides after Lec 16" and "notes after 10/22"

#### Scenario: Expected kinds per course
- **WHEN** a course is set to expect slides and transcripts but not notes
- **THEN** the gap report never lists missing notes for that course

### Requirement: Coverage
The course map SHALL show, for each topic, the number of published and draft cards tagged with it, so agents can see what is left to write.

#### Scenario: Uncovered topic
- **WHEN** a mapped topic has no cards
- **THEN** the map shows it with zero cards

### Requirement: Off-map topics
Validation SHALL warn when a card's topic tag is not on its course's map, because the topic may be one the instructor never covered.

#### Scenario: Topic not in the course
- **WHEN** a card is tagged with a topic that appears in no lecture record
- **THEN** validation warns on that card and names the topic
