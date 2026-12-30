# M3 gate: a new course's first lectures become a draft lesson

The gate (README roadmap, `add-course-ingest` proposal): **a new course's first lectures become a draft lesson,
with sourced cards and a gap report, in one evening.** This records one run of the whole pipeline on 23 December
2026, what it produced, and what it does not show.

**Result: passed on a public course.** It has not been run on the learner's own course, whose material is what
M3 is for. The steps for that are at the end.

## The course

*Statistical Rethinking 2023*, whose materials its author publishes in a
[public repository](https://github.com/rmcelreath/stat_rethinking_2023) under CC0. It was new to cardinal, and it
has real gaps: 20 lectures, slides only for the second half, code for most lectures, nine homeworks with
solutions, and nothing at all for Lecture 1 beyond its line in the syllabus. None of its files are in this
repository, and neither is the lesson.

## How it was run

An agent did the six steps of the authoring guide against a real `cardinal serve` over MCP, with an empty data
directory and no other access to the database. The agent was the one that built M3, so this does not show how well
an agent that knows only the guide would do.

| Step | Tools | What came of it | Minutes from the start |
|---|---|---|---|
| Collect | `put_course`, `ingest_files` | 68 files registered in one call, by URL and hash | 0.3 |
| Read | none | Two homeworks and their solutions, and scripts for Lectures 2 to 4 | |
| Map | `put_notation`, `put_course_map` | 3 lectures, 11 topics, 2 remarks by the instructor, 2 notation entries | 1.0 |
| Report gaps | `get_gaps` | the list below | 1.0 |
| Write | `put_lesson`, `create_cards` | 1 lesson, 6 chapters, 26 drafts | 3.9 |
| Check | `validate`, `update_card` | No errors or warnings; 1 citation widened and 1 formula split for phones | 7.5 |

Finding the course and downloading it came before the start. A person who reads every page and card along the way
will need far longer than an agent does, but there is an evening for it.

### The gap report

```
map records for Lec 1, 5–20
slides for Lec 1–10
code for Lec 1
code after Lec 19
```

Each line is true of the repository. No homework is reported, because all nine have solutions.

### The lesson

26 drafts: 11 concept, 9 multiple-choice, 4 numeric, 1 drill and 1 try-it, 8 of them for the end quiz.

- **Sources.** 15 cards cite a page or a range of lines in 8 registered files, and these include every concept
  card. The other 11 are practice questions the agent added, and are marked `added`.
- **Topics.** Every card carries a topic on the map and every topic has two or three cards. The topic with the
  highest priority, 50, is one that is in the homework and that the instructor stressed.
- **Numbers.** Every number that can be worked out from the card was recomputed. The exact answer to homework 1,
  question 3 is 0.1816, and the instructor's simulation gave 0.18. Results that need the course's data, such as
  the estimated effect of age, were copied from the solutions and not recomputed.

## How it was checked

- **The checks were on.** An edit that cited an unregistered file, used a topic that is not on the map and wrote a
  normal distribution in a form the notation sheet avoids gave one error and two warnings, and `publish` held the
  card back. `rollback_card` undid the edit.
- **The cards work in the player.** The lesson was published in a *copy* of the database. All 26 cards opened in
  Chromium with no page or TeX error and accepted their stored answers, and the try-it card reached its target by
  arrow keys. In the gate's own database all 26 are still drafts.
- **The cards say what the pages say.** Each sourced card was compared with the pages it cites.

## What the run found

Fixed:

- The guide told agents to leave drafts "for the learner to look at first", but the player never shows a draft. It
  now says to show them in the conversation with `get_card`.
  (`test_the_ingest_workflow_does_not_promise_the_learner_a_look_at_drafts_the_player_never_shows`)

Not fixed, because they are outside this change:

- The Beta distribution widget stops at 8 for both parameters, so it cannot show this homework's own posterior,
  Beta(5, 12). The try-it card uses the lecture's other example.
- A numeric card's `computation` has no beta-binomial distribution. The card uses the same formula written with
  gamma functions.
- Validation does not notice a formula that is too wide for a phone. One had to be found by looking.

## What this does not show

- **The learner's own material**: scanned slides with handwriting, recordings that need a transcript, and a source
  store where the agent renames and moves files. This run used URLs, so no file was renamed or moved.
- **Lecture 1**, which has no material to make cards from.

## To run it on your own course

- [ ] Point an agent that is connected to cardinal at the course's folder, and ask it to follow the authoring guide
  from "From course material to cards".
- [ ] Compare the gap report with what you know is missing.
- [ ] Ask the agent to show you the drafts, and compare a few with the pages they cite.

Record the result here, without the course's name or anything from its files:

- Date and time taken:
- Kinds of material:
- Files, topics and drafts:
- Anything that behaved differently from this page:
