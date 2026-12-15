# Spec Delta

## Purpose

Keeps cards in the instructor's notation rather than the textbook's, and in the learner's own conventions wherever the course sets none.

## ADDED Requirements

### Requirement: Course notation sheet
Each course SHALL store a notation sheet. Each entry names a concept, gives the instructor's form in TeX with its source, and lists forms to avoid. `put_notation` SHALL add or change entries one at a time.

#### Scenario: Instructor's model form
- **WHEN** an agent records that the course writes the ANCOVA model with `\nu + \alpha_i` and counts the intercept in p, citing the lecture slides
- **THEN** `get_course` returns that entry with its source

### Requirement: Learner default notation
The system SHALL keep a learner-wide default notation, used wherever a course's sheet has no entry. Its first entries are capital letters for matrices, and `\vec` for vectors, including the ones vector.

#### Scenario: Default applies
- **WHEN** a course's notation sheet says nothing about vectors
- **THEN** agents receive the default rule for vectors with the course's notation

### Requirement: Notation check
Validation SHALL warn when a card uses a form the course sheet lists to avoid. Where the course sheet has no entry, it SHALL warn on forms the default notation lists to avoid.

#### Scenario: Textbook form used
- **WHEN** a card writes the ANCOVA model in a form the course sheet lists to avoid
- **THEN** validation warns on that card and shows the course's form

#### Scenario: Course rule overrides default
- **WHEN** the course sheet sets a vector form that differs from the default
- **THEN** validation applies the course's rule and does not warn on the default
