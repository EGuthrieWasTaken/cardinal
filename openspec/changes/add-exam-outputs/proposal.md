# Proposal: Exam rules and exam outputs (M4)

## Why

Exams are where the content pays off. During the finals, the learner asked for a crib sheet that mimicked the midterm sheet, a format to paste into Quizlet, and a longer quiz after the cards. Exam rules shaped all of them: calculators were banned, so the calculator section had to come out. Cardinal should produce all of these from the same cards, on demand, following each exam's rules.

## What Changes

- Add exams on a course with date, scope, allowed aids and crib-sheet size (`set_exam`). The next upcoming exam's rules apply to the player and to exports.
- Hide calculator-aid cards while the upcoming exam bans calculators.
- Export a crib sheet PDF (`export_crib_sheet`) from cards tagged `formula`, through a saved template that defaults to the midterm sheet's layout: black title bars, two sides, two columns. Added content carries daggers.
- Export flashcards as Quizlet-importable text (`export_quizlet`), one `term;;definition` line per card, with math turned into plain text.
- Build an exam quiz (`build_exam_quiz`) from `quiz` cards in the exam's scope, weighted toward what the learner has missed, and play it in the player.

**Milestone:** M4. **Gate:** a crib sheet for a real exam comes out of one call and follows that exam's rules.

**Out of scope:** spaced repetition, which comes after M4 using the stored attempts; printing services; other flashcard formats.

## Capabilities

### New Capabilities

- `exam-rules`: exams, their scope and allowed aids, and how those rules filter the player and exports.
- `crib-sheet`: the crib sheet PDF built from formula cards, its template, fitting and daggers.
- `flashcard-export`: Quizlet-importable flashcard text from cards' flashcard pairs.
- `exam-quiz`: a longer quiz over an exam's scope, weighted toward mistakes, played in the player.

### Modified Capabilities

None.

## Impact

- New: an exams table, a LaTeX export pipeline and templates, a TeX-to-plain-text converter, exam-quiz assembly, and the related MCP tools and player screens.
- The container image grows to include a XeLaTeX toolchain and fonts. It is offered as a separate image tag so the slim image stays small.
