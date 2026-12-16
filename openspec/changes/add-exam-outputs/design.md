# Design: Exam rules and exam outputs (M4)

## Context

After M3, cards cite registered sources, carry topic tags tied to the course map, and topics carry priorities. The finals crib sheets were built with XeLaTeX using Carlito for text and DejaVu Math for math, with black title bars, two sides and two columns. That sheet is the template to reproduce. See proposal.md for the motivation.

## Goals / Non-Goals

**Goals:**

- One call per output, with the exam's rules applied the same way everywhere.
- Output that matches the learner's established crib-sheet look closely enough to replace hand-made sheets.

**Non-Goals:**

- A general document designer. Templates are LaTeX files kept in the repository or the data directory.
- Spaced repetition scheduling. It is planned after M4, and the attempts M1 stores are its input.

## Decisions

### One rule filter, used by every consumer

A single function maps `(course, exam?)` to a card filter: scope, `aid:calculator` visibility and published status. The player, the crib sheet, the flashcard export and the exam quiz all call it, so the outputs cannot disagree about what is in scope.

### Crib sheets through XeLaTeX templates

Card bodies are Markdown with TeX. The exporter converts each `formula` card into a LaTeX fragment: TeX passes through, and Markdown is converted with a small, restricted converter covering emphasis, lists and inline code. Fragments are grouped by topic into a Jinja2 LaTeX template, and `xelatex` compiles the result in a temporary directory with no shell escape. The default template sets letter paper, two columns, Carlito and DejaVu Math TeX Gyre, black title bars as `\colorbox` headings, and a dagger footnote.

### Fitting by compiling

The exporter compiles once and reads the page count from the log. If the sheet is over budget, it reports the overflow in pages and lists the lowest-priority topics. It does not trim silently. A minimum font size (7 pt) is part of the template, and the exporter never scales below it.

### TeX to plain text for flashcards

`pylatexenc`'s LaTeX-to-text conversion plus a small mapping table, starting with statistics notation and extended per subject (`\bar{x}` → x̄, `\hat` → combining circumflex, `\sim`, `\le`, `\ge`, `\pm`). Anything left with a backslash after conversion is reported as unconverted.

### Deterministic weighted quiz selection

Each eligible card gets a weight, `topic_priority_level × (1 + wrong_count(topic) + wrong_count(misconceptions on card))`. Slots are shared out across topics by largest remainder in proportion to the summed weights, then filled within each topic by card weight, with ties broken by card id. With the same inputs, the selection is reproducible, which makes it testable.

### Two image tags

`cardinal:<version>` stays slim. `cardinal:<version>-tex` adds TeX Live's XeLaTeX subset and the two fonts. When no XeLaTeX is available, `export_crib_sheet` says the TeX image is needed.

## Risks / Trade-offs

- [TeX Live makes the image large] → separate tag, and only the packages the template needs are installed.
- [Markdown-to-LaTeX conversion edge cases break compiles] → the converter supports a small subset, and validation warns on formula cards that use Markdown outside it. Compile errors are returned with the card id that produced the failing fragment.
- [Quizlet's import format changes] → the separators are configurable in the export call, with `;;` and newline as defaults.
