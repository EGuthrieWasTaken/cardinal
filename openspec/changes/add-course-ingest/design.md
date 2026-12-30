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

A source row is `(course, location, sha256, kind, lecture, date, priority, title)`. `location` is an opaque string, such as a path in the source store or a URL, that the agent can resolve. The server never dereferences it. A card's source reference points to a source row id plus a page, slide or timestamp. The M0 field, a free-form location, is resolved to a row by the register, which knows each file's current location and every earlier one, so a card keeps resolving after its file moves and the card format does not change. A reference that resolves to nothing is a validation error, also in a course that has no register yet. A location that one file left may later be another's. The citation then goes to the file that is there now, because the card holds only the location, so ingest names the cards that cite it for the agent to check.

### Naming scheme as a template

The scheme is a template string with fields `{COURSE}`, `{Title}`, `{NN}`, `{Kind}` and `{ext}`, defaulting to `{COURSE} {Title} Lec{NN} {Kind}.{ext}`. Ingest renders it for each file. A field with nothing to fill it, such as `{NN}` for a syllabus, is left out with its label (the word right before it, as in `Lec {NN}`) and the separator before them. Renaming and filing stay with the agent, using its file tools. Cardinal reports mismatches but never blocks registration over them.

### Priority as ordered levels

Priorities are integer levels with named defaults: `review` 50, `exam-marked` 50, `homework` 40, `slides` 30, `notes` 25, `transcript` 20, `other` 10. Slides sit above notes because the spec orders them. Topic priority is the maximum over its sources' priorities, plus 10 for each recorded remark. The same remark recorded under two lectures counts once. It is computed when the map is read, so registering a file or changing its priority needs no update of the map, and the map lists the reasons, which add up to the number. M4's exam quiz weighting reads these levels.

### The map is replaced a lecture at a time

`put_course_map` replaces each lecture it is sent, whole, and leaves the others alone. An agent that rereads a lecture sends what it now knows, and the result lists the topics and remarks that this removed, so a loss is visible. Every topic needs at least one registered source, because a topic without one is a topic from memory. A `topic:` tag that is not on the map gets a warning, also in a course that has no map yet, so that skipping the map shows.

### Gap rules

A course stores the material kinds it expects per lecture, defaulting to slides and notes, and its lecture count when the syllabus gives one. Gaps are computed on request from the register and the map:

- missing lecture numbers up to the known count;
- an expected kind missing for a lecture;
- an expected kind whose last occurrence is followed by lectures without it, reported as "<kind> after Lec N" or "after <date>";
- homework without matching output or solutions.

Output is a list of short strings plus structured entries.

Some files carry only a date. They are matched to a lecture by a date that lecture is known to have, then by their order between neighbours that are known. Those that still have no number form a lecture known by its date. Only slides, notes, transcripts and the kinds a course expects say when a lecture was, and homework and its answers never do, because homework carries its due date. Homework is matched to solutions or output by the homework that their titles or file names give, usually a number, and by lecture when the names do not settle it. A file has one lecture number, but a deck may do for two lectures: it also counts for a lecture whose record cites it for a topic or page that its own lecture's record does not. A record that only repeats its citations is looking back, and the lecture's own material may still be missing. A file with neither a lecture nor a date is listed as unplaced and not guessed at, and a course with nothing to compare gets a note saying so, because an empty report would read as "nothing is missing". Lecture numbers stop at 500, so a mistyped one cannot produce thousands of gaps.

### Notation entries

An entry is `(course | default, concept, preferred_tex, avoid_tex[], source, note)`. Checks look for `avoid_tex` patterns as TeX token sequences, not raw substrings, so `\alpha_i` does not match `\alpha_{ij}`. The learner's defaults live under a reserved `default` scope, so no course can be called `default`.

A course entry replaces the default for the same concept. A form the course prefers is never flagged by a default for another concept, because the instructor's notation comes first. An entry whose avoided form is part of its own preferred form is refused, because every correct card would be flagged. The vector default lists the common bold forms one by one, because an avoided form is matched as written and has no wildcard. A bold letter that is not listed is not flagged. Only TeX in a card's text is checked: a printout shows what the software printed, and a spoken summary has no TeX.

### Acronyms belong to the whole course

Each lesson file carries its course's acronym list, so imported lessons can hold different ones. `get_course` shows every acronym that the course or any of its lessons lists, validation accepts all of them in every lesson, and `put_course` writes the list it is given to the course and all its lessons. An agent that adds one to the list it was shown therefore loses none.

## Risks / Trade-offs

- [Notation checks give false positives on legitimately different contexts] → they are warnings, never errors, and an entry can carry a scope note that agents read.
- [Locations go stale when files move in the source store] → sources are keyed by hash. The server cannot tell a moved file from a second copy (the same slides in a new zip), so a known hash at a new location is reported as a duplicate and changes nothing, unless the agent sends `moved`, which updates the location. A new hash at a registered location is a new version of that file and keeps its row. A known file that was saved over another registered one does the same when the agent sends `replaces`: the older row takes over the hash and the citations of the newer one, which goes. Without `replaces` such a move is refused, because in a renumbering the other file still exists.
- [Agents skip the map and write cards directly] → the authoring guide puts the map first, and off-map topic warnings make skipping visible.
