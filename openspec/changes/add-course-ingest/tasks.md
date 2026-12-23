# Tasks

## 1. Source register

- [x] 1.1 Add the sources table, the `put_course` settings (naming scheme, expected kinds, lecture count, acronym list) and the `ingest_files` tool; verify registration with tool tests
- [x] 1.2 Add hash-based duplicate detection and location updates for known hashes; verify both with tool tests
- [x] 1.3 Add naming-scheme rendering and mismatch flags; verify canonical names for each kind
- [x] 1.4 Add default priorities and priority changes; verify the review-sheet-over-slides ordering
- [x] 1.5 Resolve card sources to registered sources and add the validation error for unresolved ones; verify with a fixture citing an unregistered location

## 2. Course map

- [x] 2.1 Add lecture, topic and topic-source tables with `put_course_map` per-lecture upserts and `get_course_map`; verify a single-lecture update leaves the others unchanged
- [x] 2.2 Add topic priority with recorded remarks; verify a remark raises priority and is returned with its source
- [x] 2.3 Add per-topic coverage counts; verify with seeded cards
- [x] 2.4 Add `get_gaps` with the four gap rules and per-course expected kinds; verify the "slides after Lec 16; notes after 10/22" fixture
- [x] 2.5 Add the off-map topic warning to validation; verify with a fixture

## 3. Notation

- [x] 3.1 Add notation entries with course and default scopes, `put_notation`, and notation in `get_course`; verify with tool tests
- [x] 3.2 Add token-aware notation checks with course-over-default precedence; verify the ANCOVA fixture and the vector-default fixture

## 4. Guide and gate

- [x] 4.1 Add the ingest workflow to the authoring guide; verify each tool it names exists
- [ ] 4.2 Run a new course's first lectures through the pipeline with an agent; verify the M3 gate: a draft lesson with sourced cards and a gap report in one evening
