# Content format

A lesson is one JSON file. It holds the lesson's metadata, its course record, and its chapters and cards. The same file is read by the player, the validator (`cardinal validate`) and, from M1, the server. The schema is [`schema/lesson.schema.json`](../schema/lesson.schema.json) (JSON Schema, draft 2020-12).

A "course" is any subject of study: a class, a textbook, a certification or a topic you teach yourself. Nothing in the format is specific to one subject.

## Shape of a lesson

```json
{
  "schema_version": 1,
  "id": "first-steps",
  "title": "First steps",
  "course": {
    "id": "intro-demo",
    "code": "DEMO 101",
    "title": "A demonstration course",
    "acronyms": ["PDF"]
  },
  "chapters": [
    {
      "id": "basics",
      "title": "Basics",
      "cards": [
        {
          "id": "basics-what-is-a-mean",
          "type": "concept",
          "status": "published",
          "title": "What is a mean?",
          "body": "The **mean** of \\(n\\) numbers is their sum divided by \\(n\\): \\[\\bar{x} = \\tfrac{1}{n}\\sum_i x_i.\\]",
          "sources": [{ "location": "notes/week-1.pdf", "page": 3 }]
        }
      ]
    }
  ]
}
```

- `course.code` is optional. `course.acronyms` lists acronyms that need no expansion in this course's lessons.
- Ids (`id` on a lesson, chapter or card) are kebab-case slugs of at most 64 characters. A card id is unique within its **course** and never changes: it does not depend on the card's position or chapter, and progress keys on it. Convention: prefix a card id with its chapter, as in `basics-what-is-a-mean`.
- `status` is `draft` or `published`. New and changed cards start as `draft`; the player shows only published content, and the validator holds back a card that has an error.
- Text fields are Markdown with TeX between `\(` and `\)` (inline) or `\[` and `\]` (display). In JSON every backslash is doubled, so write `\\tfrac`. The validator reports control characters, which are the trace of a command like `\tfrac` that lost its backslash.
- Use `\lt` for "less than" inside TeX; a bare `<` can be swallowed by HTML.
- Every card needs either `sources` (a `location` plus a `page`, slide or timestamp) or `"added": true`, which says no course material backs it. The player marks added cards with a dagger. On the server, a `location` must be that of a file in the course's register (see `ingest_files`), or the card cannot be published; a file validated on its own cannot check that.
- Optional on every card: `tags` (`topic:…`, `exam:…`, `misconception:…`, and the flags `formula` and `quiz`), `spoken_summary` (plain words, no symbols), `flashcard` (`term` and `definition`) and `widget`. The server warns about a `topic:` tag that is not on the course's map, and about TeX that uses a form the course's notation says to avoid.
- Keys are written in a fixed order, so the same content always serializes to the same bytes. Use `cardinal`'s writer rather than hand-formatting.

## Card types

There are five. Multiple-choice, numeric and drill cards are **question cards**: they need an `explanation`, and answers are graded.

### concept

An idea with its worked example. It has no question. It may show a widget that illustrates it.

```json
{
  "id": "basics-what-is-a-mean",
  "type": "concept",
  "status": "published",
  "title": "What is a mean?",
  "body": "The **mean** of \\(n\\) numbers is their sum divided by \\(n\\).\n\n**Worked example.** For \\(2, 4, 9\\): \\[\\bar{x} = \\frac{2+4+9}{3} = 5.\\]",
  "sources": [{ "location": "notes/week-1.pdf", "page": 3 }],
  "tags": ["formula", "topic:descriptive-statistics"],
  "spoken_summary": "The mean is the sum of the numbers divided by how many there are."
}
```

### try-it

Something to poke. It needs a `widget` (a library widget name plus its `params`, or `custom:<course>/<name>` for a custom widget the course holds) and a `prompt`. The optional `target` maps the widget's readout names to predicates (`gte`, `gt`, `lte`, `lt`, `eq` with optional `tol`); when every one holds, the card shows the target was reached. The optional `reveal` is text that appears once the target is reached (at once when the card has no target): the place for what the learner should have noticed. Try-it cards never block Next.

```json
{
  "id": "basics-poke-the-mean",
  "type": "try-it",
  "status": "published",
  "title": "Drag the mean",
  "body": "Drag the points and watch the balance point.",
  "widget": { "name": "distribution-explorer", "params": { "family": "normal" } },
  "prompt": "Make the mean larger than 2.",
  "target": { "mean": { "gt": 2 } },
  "reveal": "The balance point moves with the mean, whatever the spread.",
  "added": true
}
```

**Custom widgets.** When no library widget fits, an agent can add a one-off widget to a course with `add_widget` and name it as `custom:<course>/<name>`. The code is stored on the server, not in the lesson file, so an exported lesson only names it. It runs in a sandboxed frame: no network, no storage, no access to the app or the learner's data. It exchanges only parameters and readout values with the player. A file validated on its own accepts the name without judging it; the server checks it against the course's widgets.

A widget is checked in a headless browser before any card can use it: the server opens a one-card lesson that uses the widget in the real player, and the widget passes when it mounts, reports at least one of the readouts it declares and breaks no rule of its sandbox. A widget that passes is *published*, and learners get its newest passing revision. One that fails stays a *draft*, with what failed in its `verification`, and a card that names a draft widget cannot be published (a validation error names the widget and says what failed), nor can an edit to an already-published card while the widget's newest revision has not passed; learners keep seeing the card as it was, with the last revision that passed. Where the server has no headless browser (it needs Playwright and Chromium, the `walkthrough` extra), nothing can be checked, so widgets stay drafts. `cardinal validate --walkthrough` on a lesson file cannot see a widget's code, so it only warns that the server holds the widget.

**Promoting a custom widget into the library.** A custom widget worth keeping can join the widget library, and the cards that name it keep working without an edit. Promotion is a change to this repository, made through a pull request: add the widget as a library module and schema (`web/widgets/<name>.js` and `<name>.schema.json`, following the library's widget contract, with the same parameters and readouts the cards already use), and add one row to `web/widgets/aliases.json` that maps the custom name to the library name:

```text
{ "custom:study-course/sample-mean": "sample-mean" }
```

The player and the validator both read that row first. A card that names `custom:study-course/sample-mean` is then mounted as the library widget (in the page, not in a sandboxed frame), its `params` and `target` are checked against the library widget's schema and readouts, and the server's copy of the custom widget no longer matters, whatever became of its checks. A row is ignored when it cannot apply: a name that is not a custom widget's, or a target the library does not have. `list_widgets` and `get_widget` show a promoted custom widget's `promoted_to`; an edit to it says it no longer reaches learners. A test holds `aliases.json` to these rules.

### multiple-choice

Two to five `options` and the index of the correct one, `correct`, **in the order the options were written**. The player shows them in a seeded shuffle, but answers and grading use the written index. A wrong option may carry a `misconception` tag, which is recorded when the learner picks it.

```json
{
  "id": "basics-mean-of-three",
  "type": "multiple-choice",
  "status": "published",
  "title": "Mean of three",
  "body": "What is the mean of \\(2, 4, 9\\)?",
  "options": [
    { "text": "\\(5\\)" },
    { "text": "\\(4\\)", "misconception": "median-for-mean" },
    { "text": "\\(15\\)", "misconception": "sum-for-mean" }
  ],
  "correct": 0,
  "explanation": "The sum is \\(15\\) and \\(15 / 3 = 5\\).",
  "sources": [{ "location": "notes/week-1.pdf", "page": 3 }],
  "tags": ["quiz"]
}
```

### numeric

The learner types a number: a decimal, scientific notation (`2e-3`) or a simple fraction (`3/8`). The `answer` is graded against its `tolerance`, which is `absolute` or `relative`. `wrong_values` list particular wrong answers, each with its own tolerance and a `misconception` tag. The optional `computation` is an expression the validator evaluates in code and compares with `answer`; it may use arithmetic, standard math functions and `scipy.stats` distribution methods, and nothing else.

```json
{
  "id": "basics-normal-tail",
  "type": "numeric",
  "status": "published",
  "title": "A normal tail",
  "body": "If \\(Z\\) is standard normal, find \\(P(Z \\gt 2)\\).",
  "answer": 0.0228,
  "tolerance": { "value": 0.0005, "kind": "absolute" },
  "wrong_values": [
    { "value": 0.0456, "tolerance": { "value": 0.0005, "kind": "absolute" }, "misconception": "one-tail-for-two" }
  ],
  "computation": "1 - norm.cdf(2)",
  "explanation": "\\(P(Z \\gt 2) = 1 - \\Phi(2) \\approx 0.0228\\).",
  "added": true,
  "tags": ["quiz", "formula"]
}
```

### drill

"Name that thing": a `stimulus` (a short story, or a preformatted printout when `stimulus_kind` is `printout`) and options that each name a model, test, distribution or other named thing, plus the index of the correct one. A printout is kept verbatim, spacing and line breaks included.

```json
{
  "id": "basics-which-test",
  "type": "drill",
  "status": "published",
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
  "explanation": "Two separate groups of different sizes: an independent two-sample comparison of means.",
  "added": true
}
```

## Card text

Text fields use a small Markdown subset: paragraphs, `**bold**`, `*italic*`, `` `code` ``, bullet and numbered lists, `###` headings, fenced code and pipe tables (a header row, a `|---|---|` row that may carry `:` for alignment, then the rows). A line ending in a single backslash breaks the line; inside a list item, an indented line continues the item. A literal asterisk is written `\*` (in JSON `\\*`) and a literal pipe inside a table cell `\|`. A line starting with `>` makes an **example box** (use it for a worked example). Display TeX alone in a paragraph becomes a formula block. Raw HTML is shown as text, never run. A TeX expression that fails to render shows its source in place and the rest of the card still works.

## Lesson folders

The player's home reads `lessons/index.json`, `{ "lessons": ["path/to/lesson.json", ...] }`, with paths relative to that file. `index.json` is a catalog, not a lesson, so `cardinal validate` skips it.

## The lesson-end quiz

Question cards tagged `quiz` form the quiz at the end of the lesson. They are asked there only: in the file they stay in their chapter (which says what they cover), but the chapter-by-chapter flow skips them. A lesson with no `quiz` cards ends without one.
