# Design: Course ingest, course map and notation (M3)

## Context

After M2, agents can write and fix cards through MCP, but nothing ties cards to a course's actual material. Source files live in the learner's own source store. In the reference setup that is a git-backed folder that agents reach through a file-server MCP. Lecture audio becomes transcripts through a transcription service the agent can call. Slides are often scans with handwriting, so agents read rendered pages with vision. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**

- The six-step pipeline (collect, read, map, report gaps, write, check) runs through MCP, with cardinal storing each step's results.
- Gaps are found the evening material arrives, not the night before an exam.

**Non-Goals:**

- Cardinal reading, rendering or storing source files. That stays with the agent, which has vision and the file tools.
- Automatic topic extraction inside cardinal.

## Decisions

### Sources are references, not copies

A source row is `(course, location, sha256, kind, lecture, date, priority, title)`. `location` is an opaque string, such as a path in the source store or a URL, that the agent can resolve. The server never dereferences it. A card's source reference points to a source row id plus a page, slide or timestamp. The M0 field, a free-form location, is resolved to a row by the register, which knows each file's current location and every earlier one, so a card keeps resolving after its file moves and the card format does not change. A reference that resolves to nothing is a validation error, also in a course that has no register yet.

### Naming scheme as a template

The scheme is a template string with fields `{COURSE}`, `{Title}`, `{NN}`, `{Kind}` and `{ext}`, defaulting to `{COURSE} {Title} Lec{NN} {Kind}.{ext}`. Ingest renders it for each file. Renaming and filing stay with the agent, using its file tools. Cardinal reports mismatches but never blocks registration over them.

### Priority as ordered levels

Priorities are integer levels with named defaults: `review` 50, `exam-marked` 50, `homework` 40, `slides` 30, `notes` 25, `transcript` 20, `other` 10. Slides sit above notes because the spec orders them. Topic priority is the maximum over its sources' priorities, plus a bump for each recorded remark. M4's exam quiz weighting reads these levels.

### Gap rules

A course stores the material kinds it expects per lecture, defaulting to slides and notes, and its lecture count when the syllabus gives one. Gaps are computed on request from the register and the map:

- missing lecture numbers up to the known count;
- an expected kind missing for a lecture;
- an expected kind whose last occurrence is followed by lectures without it, reported as "<kind> after Lec N" or "after <date>";
- homework without matching output or solutions.

Output is a list of short strings plus structured entries.

### Notation entries

An entry is `(course | default, concept, preferred_tex, avoid_tex[], source, note)`. Checks look for `avoid_tex` patterns as TeX token sequences, not raw substrings, so `\alpha_i` does not match `\alpha_{ij}`. The learner's defaults live under a reserved `default` scope.

## Risks / Trade-offs

- [Notation checks give false positives on legitimately different contexts] → they are warnings, never errors, and an entry can carry a scope note that agents read.
- [Locations go stale when files move in the source store] → sources are keyed by hash. The server cannot tell a moved file from a second copy (the same slides in a new zip), so a known hash at a new location is reported as a duplicate and changes nothing, unless the agent sends `moved`, which updates the location. A new hash at a registered location is a new version of that file and keeps its row.
- [Agents skip the map and write cards directly] → the authoring guide puts the map first, and off-map topic warnings make skipping visible.
