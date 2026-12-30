# Cardinal authoring guide

Cardinal turns course material into short card lessons that one learner studies. You write every card; the server checks, stores and shows them. This guide has the rules the server enforces (so you can get them right the first time) and the conventions it cannot check (so you can write cards worth studying).

## How the work goes

1. `list_courses` and `get_course` show what exists: courses, lessons, chapters and the cards in them. `put_lesson` adds a lesson or reshapes its chapters.
2. `create_cards` adds **drafts**, many at a time, to a chapter. Drafts are invisible to the learner.
3. `validate` checks drafts and tells you what to fix. `update_card` fixes a card with a small patch, so you send only what changes.
4. `publish` makes cards visible. Valid cards go live and the others are held back with their errors, so one bad card never blocks the rest.
5. Later, `get_progress`, `get_mistakes` and `start_review` show what the learner did, so you can fix a confusing card or write a better one. `get_card` finds a card by the number the learner saw. `get_card_history` and `rollback_card` undo an edit.

A published card keeps showing its last published version while you work on a newer draft of it. Use `list_widgets` before writing a `try-it` card, because it lists the widgets and their parameters. If no library widget fits, `add_widget` adds a one-off widget to the course: it is code that runs in a sandboxed frame, so reach for it only when you must, and expect to fix it until its check passes.

## From course material to cards

When a course has files (slides, notes, homework, recordings), do these six steps in order. Each one stores its result, so a later session can carry on from it. Do them again for the lectures that are new whenever material arrives, so a gap is found the same evening and not the night before an exam.

1. **Collect.** Create the course with `put_course`, with the kinds of material each lecture should have and the number of lectures if the syllabus gives it. Then register every file with `ingest_files`: where it is, its SHA-256 hash and what it is, with its lecture and date when you know them. Cardinal never opens a file. File each one under the canonical name you get back, with your own tools, and register it again from there, saying that it moved, or that it replaces the older version you saved it over.
2. **Read.** Open the files yourself. Read scans and handwriting as rendered pages, not as extracted text, and get a transcript of a recording before you register it. Note the page, slide or timestamp of everything you will use.
3. **Map.** Record each lecture with `put_course_map`: its topics, the pages each is on, and what the instructor said about them. Quote a remark such as "this will be on the exam" with its timestamp, because it raises the topic's priority. Where the instructor writes something differently from the textbook, add it to the notation sheet with `put_notation`.
4. **Report gaps.** Call `get_gaps` and tell the learner what is missing, in its own short strings, before you write. They may have the file. Do not fill a gap from memory.
5. **Write.** `get_course_map` shows each topic's priority and how many cards it has. Start with the topics that matter most and have none. Add the lesson with `put_lesson` and its cards with `create_cards`, each citing its pages and tagged with its topic.
6. **Check.** Run `validate`, fix what it finds with `update_card`, and compare each card with the pages it cites. Then `publish`. If the learner asked to see cards before that, show them in the conversation with `get_card`, because the player never shows a draft.

## Card types

There are five. Pick the one that fits the idea, not the one you have used most.

- **concept**: one idea explained, with a worked example. No question.
- **try-it**: something to poke. A widget plus a `prompt` that says what to do, an optional `target` and a `reveal` that says what to notice.
- **multiple-choice**: two to five options and the index of the correct one.
- **numeric**: the learner types a number; it is graded against a tolerance.
- **drill**: "name that thing": a short story or a printout, and options that name a model, test or distribution.

Multiple-choice, numeric and drill cards are **question cards**: they need an `explanation` and their answers are graded. Send cards to `create_cards` without `status`; here is one of each type.

```json
{
  "id": "rates-what-is-a-mean",
  "type": "concept",
  "title": "What is a mean?",
  "body": "The **mean** of \\(n\\) numbers is their sum divided by \\(n\\).\n\n> **Worked example.** For \\(2, 4, 9\\) the sum is \\(15\\) and there are three numbers, so the mean is \\(15 / 3 = 5\\).",
  "sources": [{ "location": "notes/week-1.pdf", "page": 3 }],
  "tags": ["formula", "topic:averages"],
  "spoken_summary": "The mean is the sum of the numbers divided by how many there are."
}
```

```json
{
  "id": "rates-poke-the-mean",
  "type": "try-it",
  "title": "Drag the mean",
  "body": "Move the slider and watch where the balance point goes.",
  "widget": { "name": "distribution-explorer", "params": { "family": "normal" } },
  "prompt": "Make the mean larger than 2.",
  "target": { "mean": { "gt": 2 } },
  "reveal": "The balance point follows the mean, whatever the spread.",
  "added": true
}
```

```json
{
  "id": "rates-mean-of-three",
  "type": "multiple-choice",
  "title": "Mean of three",
  "body": "What is the mean of \\(2, 4, 9\\)?",
  "options": [
    { "text": "\\(5\\)" },
    { "text": "\\(4\\)", "misconception": "median-for-mean" },
    { "text": "\\(15\\)", "misconception": "sum-for-mean" }
  ],
  "correct": 0,
  "explanation": "The sum is \\(15\\) and \\(15 / 3 = 5\\). Four is the middle number, the median. Fifteen is the sum, not yet divided by three.",
  "sources": [{ "location": "notes/week-1.pdf", "page": 3 }]
}
```

```json
{
  "id": "rates-normal-tail",
  "type": "numeric",
  "title": "A normal tail",
  "body": "If \\(Z\\) is standard normal, find \\(P(Z \\gt 2)\\).",
  "answer": 0.0228,
  "tolerance": { "value": 0.0005, "kind": "absolute" },
  "wrong_values": [
    { "value": 0.0456, "tolerance": { "value": 0.0005, "kind": "absolute" }, "misconception": "one-tail-for-two" }
  ],
  "computation": "1 - norm.cdf(2)",
  "explanation": "\\(P(Z \\gt 2) = 1 - \\Phi(2) \\approx 0.0228\\). Doubling it to \\(0.0456\\) answers a two-sided question.",
  "added": true
}
```

```json
{
  "id": "rates-which-test",
  "type": "drill",
  "title": "Which test?",
  "body": "Which test fits this printout?",
  "stimulus_kind": "printout",
  "stimulus": "Variable   N   Mean   StdDev\ngroup A   12  4.10   0.82\ngroup B   11  5.02   0.77",
  "options": [
    { "text": "Two-sample t test" },
    { "text": "Paired t test", "misconception": "paired-vs-independent" },
    { "text": "Chi-square test of independence" }
  ],
  "correct": 0,
  "explanation": "Two separate groups of different sizes call for an independent two-sample comparison of means.",
  "added": true
}
```

Text fields are Markdown with TeX between `\(` and `\)` (inline) or `\[` and `\]` (display). In JSON every backslash is doubled: write `\\tfrac`. A line starting with `>` makes an example box.

## Rules validation enforces

`validate` and `publish` check every rule below. An **error** keeps a card from being published, and a **warning** does not. Each rule has an id that names it here.

### Errors

- `id-slug` — Lesson, chapter and card ids, and misconception names, are kebab-case slugs: lowercase letters and digits joined by single hyphens, at most 64 characters.
- `unique-card-id` — A card id appears once in a lesson.
- `required-fields` — Every card has an `id`, `type`, `status`, `title` and `body`, and no text field is empty.
- `known-type-and-status` — `type` is `concept`, `try-it`, `multiple-choice`, `numeric` or `drill`, and `status` is `draft` or `published`.
- `try-it-fields` — A try-it card has a `widget` and a `prompt`.
- `question-fields` — A multiple-choice card has `options`, `correct` and `explanation`; a numeric card has `answer`, `tolerance` and `explanation`; a drill has `stimulus`, `options`, `correct` and `explanation`.
- `own-fields-only` — A card carries only the fields its type uses: `options` on a concept card, or `answer` on a multiple-choice card, is an error.
- `option-count` — A question card with options has between two and five of them.
- `correct-in-range` — `correct` is the index of the right option in the order the options are written, from 0, and it points at an option that exists.
- `sources-or-added` — Every card has `sources` or sets `added: true`, which says no course material backs it.
- `source-shape` — Each source has a `location` and a `page` (a page, slide or timestamp).
- `registered-source` — Each source's `location` is that of a file in the course's register, which `get_course_map` lists. Register a file with `ingest_files` before you cite it.
- `known-widget` — A card's `widget.name` is a widget `list_widgets` shows.
- `widget-params` — A card's `widget.params` fit the widget's parameter schema: known names, allowed values, no extras.
- `target-readouts` — A try-it `target` names only readouts its widget reports.
- `tex-well-formed` — Every TeX expression is closed and balanced: each `\(` has its `\)`, braces pair up, and `\left`, `\right`, `\begin` and `\end` match.
- `no-control-characters` — Text holds no control characters. A TeX command written with one backslash in JSON, such as `\tfrac`, turns into a tab and is reported with the fix.
- `numeric-computation` — A numeric card's `computation`, if it has one, uses only arithmetic, math functions and `scipy.stats` methods, and its value matches `answer` within `tolerance`.
- `tags-shape` — Each tag is a flag such as `formula` or `quiz`, or a `namespace:name` such as `topic:averages`, and no tag repeats.

### Warnings

- `acronym-first-use` — Spell an acronym out where it first appears in the lesson, as in "probability density function (PDF)", unless it is in the course's list of acronyms that need no expansion.
- `tex-less-than` — Write `\lt` instead of a bare `<` inside TeX, because HTML can swallow the `<`.
- `topic-on-the-map` — A `topic:` tag names a topic of the course's map, because a topic that no lecture has may be one the instructor never covered. If a lecture did cover it, add it with `put_course_map`.
- `notation-to-avoid` — TeX uses none of the forms that the course's notation lists to avoid. `get_course` returns that notation: the course's own sheet, and the learner's defaults for whatever the sheet leaves out.
- `spoken-summary-symbols` — A spoken summary has no TeX, Greek letters or symbols such as `²`, `≤` or `=`; spell them out so they read aloud.

## Rules the tools enforce

- `course-unique-id` — A card id is unique in the whole course, not only in its lesson. `create_cards` refuses an id another lesson uses and creates nothing, and says which id.
- `reserved-id` — The id of a deleted card stays reserved. A new card cannot take it; `rollback_card` brings the old card back with its history and answers.
- `new-cards-are-drafts` — `create_cards` makes drafts. It refuses `status: "published"`, and a card goes live only through `publish`.
- `errors-hold-back` — `publish` publishes every valid card you name and lists the others as held back with their errors, so the learner never sees a card that fails these rules.
- `warnings-do-not-block` — A card with only warnings is published and the warnings come back with the result. Read them anyway.
- `register-before-citing` — `put_course_map` and `put_notation` take only registered files as sources, and store nothing if one is not.
- `custom-widget-passes` — A card that names a custom widget (`custom:<course>/<name>`) is published only while the newest revision of that widget has passed its browser check. `add_widget`, `update_widget` and `rollback_widget` run the check and return what failed in `verification`; fix it with `update_widget`, or call `verify_widget` to check again.

## Conventions validation cannot check

Nothing below is checked, so it is yours to get right. These are what make a card good rather than merely valid.

**One idea per card.** If a title needs "and", write two cards. A learner who gets one card wrong should know exactly which idea to revisit.

**Teach with a worked example.** A concept card pairs the idea with numbers worked through, in a `>` example box. A rule with no worked example is half a card. Put the idea before the question that uses it, and the cards in the order a learner should meet them.

**Questions test understanding.** The wrong options are mistakes a real learner makes, not filler. The `explanation` says why the right answer is right and what each tempting wrong answer got wrong. Tag the quiz questions that should be asked at the end of the lesson with `quiz`; they are skipped in the chapter flow.

**Misconception tags are how mistakes become patterns.** Name the error in thinking, not the card: `median-for-mean`, `one-tail-for-two`. Reuse a name for the same error on every card where it can happen, because `get_mistakes` groups by it. Tag a wrong option only when it comes from a real, recurring error, and leave random wrong options untagged. The server records the tag when the learner picks that option.

**Sourcing.** Cite the file and the page, slide or timestamp where the course material says it, and check you have the right one. Use `added: true` for anything you bring in yourself, such as an extra example or a check question; the player marks added cards with a dagger so the learner can tell. Never cite a source that does not say it. Validation knows only that the file is registered, not what is on the page.

**Topics.** Tag every card with the topic it teaches or asks about, `topic:` and the name the map uses, because the map counts a topic's cards by that tag and `get_mistakes` groups by it. Use the map's name even if you would have chosen another.

**Acronyms and notation.** Follow the instructor's notation, then the learner's defaults, and the textbook's last. The notation sheet lists only the forms someone thought to write down, so look at how the slides write a thing even when validation is content. Spell out an acronym the first time a lesson uses it, and use it consistently afterwards. Give each quantity one symbol across the course and say what it stands for when you first use it; do not let `n` mean the sample size in one card and the number of groups in the next. Write every math symbol as TeX (`\(\mu\)`), never as a loose Unicode character, and `\lt` for "less than".

**Spoken summaries.** Write one or two plain sentences as you would say the idea aloud, with the numbers in words where that reads better: "mu" not the Greek letter, "x squared" not `x²`. `start_review` hands these to a voice or chat review, and it marks every card that has none, so write one for any card worth reviewing.

**Ids.** Prefix a card id with its chapter, as in `rates-what-is-a-mean`. A card id never changes: progress, attempts and history follow the id, so use `move_card` to reorder and never delete a card to recreate it.

**Before you publish.** Run `validate`, fix every error, read every warning, and look at the card the way the learner will. When a learner is confused by a card, change it with `update_card` and `publish`; the next time they open it they see the fix.
