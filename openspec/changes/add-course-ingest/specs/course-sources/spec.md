# Spec Delta

## Purpose

Keeps a register of each course's source files (where they live, what they are and how much weight they carry), so that cards can cite them, without cardinal storing or reading the files itself.

## ADDED Requirements

### Requirement: Register source files
`ingest_files` SHALL register source files against a course by location and content hash, with a kind, and with the lecture number and date when known. Kinds are syllabus, slides, notes, transcript, homework, solutions, review sheet, code, output and data.

#### Scenario: Register a lecture's slides
- **WHEN** an agent registers a slides file for lecture 17 with its location and hash
- **THEN** the course's register lists it with kind `slides`, lecture 17 and its date

### Requirement: Metadata only
Registering a source SHALL need only its location, hash and metadata. Cardinal SHALL NOT fetch, copy or parse source files; agents read them with their own tools.

#### Scenario: Location the server cannot reach
- **WHEN** an agent registers a file whose location is in a store only the agent can read
- **THEN** registration succeeds and cardinal makes no attempt to open the file

### Requirement: Duplicate detection
A file whose hash is already registered for the course SHALL NOT be registered again. Ingest SHALL report it as a duplicate together with the existing entry, even when the name differs.

#### Scenario: Same file from a new zip
- **WHEN** an agent registers a file whose hash matches an already registered file under another name
- **THEN** ingest reports it as a duplicate of the existing entry and the register is unchanged

### Requirement: Naming scheme
Each course SHALL have a file naming scheme, by default `<COURSE> <Title> Lec<NN> <Kind>.<ext>`. Ingest SHALL return the canonical name for each registered file, so the agent can file it under that name, and flag registered names that do not follow the scheme.

#### Scenario: Canonical name returned
- **WHEN** an agent registers `lecture17.pdf` as slides for lecture 17 of a course with the default scheme
- **THEN** ingest returns the canonical name with the course code, title, `Lec17` and `Slides`

### Requirement: Source priority
Each source SHALL carry a priority. Review sheets, and material the instructor marked as exam material, SHALL default to the highest priority, above homework, slides, notes and transcripts in that order. Agents SHALL be able to change a source's priority.

#### Scenario: Review sheet outranks slides
- **WHEN** a review sheet and slides covering the same lecture are registered
- **THEN** the review sheet has the higher priority

### Requirement: Card sources resolve
Validation SHALL report an error for a card source that does not point to a registered source of the card's course.

#### Scenario: Unregistered source
- **WHEN** a card cites a file location that is not in the course's register
- **THEN** validation reports an error naming the card and the location
