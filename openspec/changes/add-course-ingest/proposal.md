# Proposal: Course ingest, course map and notation (M3)

## Why

The goal is for a new course's material to become a lesson set in one evening, following the instructor's notation and emphasis. During the finals, that work happened in chat. Files were renamed by hand, gaps such as missing slides or notes that stopped mid-semester were found by accident, and the instructor's notation was corrected card by card. Cardinal needs a record of each course's sources, a lecture-by-lecture map built from them, and a notation sheet that cards must follow.

## What Changes

- Add a source register. Agents register course files (syllabi, slides, notes, transcripts, homework, review sheets, code and output, data) by location and hash, with kind, lecture number, date and priority. The server never reads the files.
- Add a course file-naming scheme. Ingest returns each file's canonical name, and duplicates are caught by hash.
- Add a course map: one record per lecture, with topics, the source pages for each topic, notation, and topic priority raised by review sheets and "on the exam" remarks.
- Add a gap report naming missing material by lecture number and date.
- Add a notation sheet per course and a learner-wide default notation, and check cards against both.
- Check that card sources and topics resolve to registered sources and mapped topics.
- Add MCP tools: `ingest_files`, `put_course`, `put_course_map`, `get_course_map`, `get_gaps` and `put_notation`.

**Milestone:** M3, targeted at the start of the spring 2027 semester. **Gate:** a new course's first lectures become a draft lesson in one evening.

**Out of scope:** reading or storing source files in cardinal, transcription, and exam rules (M4).

## Capabilities

### New Capabilities

- `course-sources`: the register of a course's source files (location, hash, kind, lecture, priority), the naming scheme and duplicate detection.
- `course-map`: lecture records, topics and their sources, topic priority, coverage and the gap report.
- `course-notation`: per-course notation sheets, the learner's default notation, and notation checks on cards.

### Modified Capabilities

None.

## Impact

- New tables for sources, lectures, topics and notation entries. A `course` record gains a naming scheme, expected material kinds and an acronym allowlist.
- The validator gains source-resolution, topic and notation checks, which run with the existing checks.
- The authoring guide gains the ingest workflow: collect, read, map, report gaps, write, check.
