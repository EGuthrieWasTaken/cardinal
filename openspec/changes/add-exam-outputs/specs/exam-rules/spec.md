# Spec Delta

## Purpose

Records each exam's date, scope and rules, so that study material and every export follow the rules of the exam the learner is preparing for.

## ADDED Requirements

### Requirement: Exams
`set_exam` SHALL create or update an exam on a course. An exam has a name, a date, a scope given as lessons, lectures or topics, the aids allowed (calculator, crib sheet), and the crib-sheet size in pages and sides.

#### Scenario: Final exam set
- **WHEN** an agent sets a final exam with its date, lectures 1 to 28 in scope, no calculator, and one two-sided letter sheet
- **THEN** `get_course` returns the exam with those rules

### Requirement: Upcoming exam
For each course, the exam with the nearest date that has not yet passed SHALL be the upcoming exam. Its rules SHALL apply to the player and to exports unless a request names another exam.

#### Scenario: Next exam applies
- **WHEN** a course has a midterm that has passed and a final still to come
- **THEN** the final's rules apply

### Requirement: Calculator-aid cards
Cards tagged `aid:calculator` SHALL be hidden in the player and left out of exports while the applicable exam bans calculators. They SHALL show again when the applicable exam allows calculators.

#### Scenario: Calculator banned
- **WHEN** the upcoming exam bans calculators
- **THEN** the player skips calculator-aid cards, and they do not count toward progress

### Requirement: Exports report what rules removed
Every export SHALL apply its exam's rules and report what was left out, and why.

#### Scenario: Export report
- **WHEN** a crib sheet is exported for an exam that bans calculators
- **THEN** the response lists the calculator-aid items left out and names the rule
