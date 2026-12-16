# Tasks

## 1. Exam rules

- [ ] 1.1 Add the exams table, `set_exam`, and exams in `get_course`; verify with tool tests
- [ ] 1.2 Add the shared rule filter with upcoming-exam selection and calculator-aid hiding; verify with tests over past, upcoming and named exams
- [ ] 1.3 Apply the filter in the player and in progress counts; verify calculator-aid cards disappear and reappear with the applicable exam's rules

## 2. Crib sheet

- [ ] 2.1 Add the restricted Markdown-to-LaTeX converter and a validation warning for unsupported Markdown on formula cards; verify with fixtures
- [ ] 2.2 Add the default template (black title bars, two sides, two columns, Carlito and DejaVu Math, dagger footnote); verify a rendered sample against the reference sheet by eye and record the comparison
- [ ] 2.3 Add `export_crib_sheet` with topic grouping, rule filtering, fit checking and the download link; verify the overflow report with an oversized fixture
- [ ] 2.4 Add the `-tex` image tag; verify an export inside it and the helpful error in the slim image

## 3. Flashcard export

- [ ] 3.1 Add the TeX-to-text converter with the mapping table (statistics notation first); verify with fixtures, including the unconverted-items report
- [ ] 3.2 Add `export_quizlet` with configurable separators; verify that the output imports into Quizlet with the documented settings

## 4. Exam quiz

- [ ] 4.1 Add deterministic weighted selection; verify reproducibility and that it favors weak topics
- [ ] 4.2 Add `build_exam_quiz`, the player's exam-quiz screen reached from the lesson home, and quiz-mode attempts; verify with browser tests

## 5. Gate

- [ ] 5.1 Produce the crib sheet for a real upcoming exam in one call; verify the M4 gate: it fits the allowed size and follows the exam's rules
