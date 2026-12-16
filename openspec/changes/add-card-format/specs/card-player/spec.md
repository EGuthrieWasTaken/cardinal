# Spec Delta

## Purpose

The study screen: it shows a lesson one idea at a time (concept, then something to poke, then a question), grades answers, and ends each lesson with a quiz, with as little on screen as possible.

## ADDED Requirements

### Requirement: One card per screen
The player SHALL show exactly one card at a time. Next SHALL be the only main control, with a smaller Back control that returns to the previous card.

#### Scenario: Next advances
- **WHEN** the learner presses Next on a card they have finished
- **THEN** the player shows the following card in the lesson

#### Scenario: Back returns
- **WHEN** the learner presses Back
- **THEN** the player shows the previous card with any answer they gave

### Requirement: Minimal card screen
The card screen SHALL show only the card, the current chapter's title, the card's number in the lesson (n of N), a progress bar, Back, Next and one button that opens the Contents drawer.

#### Scenario: No other controls
- **WHEN** any card is on screen
- **THEN** no menus, toggles or settings appear outside the Contents drawer

### Requirement: Keyboard navigation
The player SHALL move to the next card on the right arrow key when Next is enabled, and to the previous card on the left arrow key.

#### Scenario: Arrow keys
- **WHEN** the learner presses the right arrow key on an answered question card
- **THEN** the player advances as if Next were pressed

### Requirement: Contents drawer
A side drawer SHALL list the lesson's chapters with how much of each is done, and SHALL hold the reset actions. Choosing a chapter SHALL jump to its first card.

#### Scenario: Jump to chapter
- **WHEN** the learner opens the drawer and chooses the third chapter
- **THEN** the drawer closes and the player shows that chapter's first card

### Requirement: Chapter and lesson reset
The drawer SHALL offer a reset for each chapter and one for the whole lesson. A reset SHALL clear the shown answers of the affected cards so they can be answered again.

#### Scenario: Reset one chapter
- **WHEN** the learner resets the second chapter
- **THEN** that chapter's question cards show as unanswered and other chapters keep their answers

### Requirement: Math rendering
The player SHALL render inline and display TeX in card bodies, options, stimuli and explanations. An expression that fails to render SHALL show its TeX source in place, and the rest of the card SHALL still work.

#### Scenario: Bad expression degrades in place
- **WHEN** a card body contains one malformed TeX expression
- **THEN** that expression shows as source text and the rest of the card renders normally

### Requirement: Answering gates Next
On a question card, Next SHALL stay disabled until the learner answers. Answering SHALL show whether the answer was correct and then the card's explanation. The first answer counts and stays until the card's chapter or lesson is reset.

#### Scenario: Answer reveals explanation
- **WHEN** the learner picks an option on a multiple-choice card
- **THEN** the card marks the choice correct or wrong, shows the explanation and enables Next

#### Scenario: Answer is locked
- **WHEN** the learner returns to a card they already answered
- **THEN** the card shows their first answer and does not accept a new one

### Requirement: Seeded option order
The player SHALL show the options of multiple-choice and drill cards in an order shuffled with a seed derived from the card id. The order is then the same on every device and every visit. Recorded answers SHALL refer to an option's written position, not its shown one.

#### Scenario: Same order everywhere
- **WHEN** the same card is opened on two devices
- **THEN** its options appear in the same order on both

#### Scenario: Correct answers spread across positions
- **WHEN** a lesson whose authors always wrote the correct option first is shown
- **THEN** the correct option appears in varying positions across its cards

### Requirement: Numeric input and grading
The player SHALL accept decimal numbers, scientific notation and simple fractions such as `3/8` on numeric cards. An answer within the card's tolerance SHALL count as correct.

#### Scenario: Within tolerance
- **WHEN** the stored answer is 0.0228 with absolute tolerance 0.0005 and the learner enters 0.023
- **THEN** the answer is marked correct

#### Scenario: Fraction accepted
- **WHEN** the stored answer is 0.375 and the learner enters `3/8`
- **THEN** the answer is marked correct

#### Scenario: Unreadable input not recorded
- **WHEN** the learner enters text that is not a number
- **THEN** the player asks for a number and records nothing

### Requirement: Try-it cards
A try-it card SHALL show its widget and prompt. When the card sets a target, the player SHALL show a confirmation once the widget's readout meets it. The card MAY also carry a reveal, shown once the target is met (at once when the card has no target). Try-it cards SHALL never disable Next.

#### Scenario: Target reached
- **WHEN** the learner drags a point until the widget's leverage readout passes the card's target
- **THEN** the card shows that the target was reached

#### Scenario: Reveal after the target
- **WHEN** a try-it card has a target and a reveal, and the learner has not reached the target
- **THEN** the reveal is hidden, and it appears once the widget's readout meets the target

#### Scenario: Skipping is allowed
- **WHEN** the learner presses Next before reaching the target
- **THEN** the player advances

### Requirement: Lesson-end quiz
Each lesson SHALL end with a quiz made of its question cards tagged `quiz`. Those cards SHALL be asked in the quiz only, not in the chapter-by-chapter flow. The learner answers them in a row with no feedback, then sees a score and a review that shows each explanation. A lesson with no `quiz` cards SHALL end without a quiz.

#### Scenario: Quiz cards are not in the flow
- **WHEN** the learner steps through a lesson's chapters
- **THEN** question cards tagged `quiz` do not appear until the quiz begins

#### Scenario: Quiz holds back feedback
- **WHEN** the learner answers quiz questions
- **THEN** no correctness or explanation is shown until the last question is answered

#### Scenario: Score and review
- **WHEN** the learner answers the last quiz question
- **THEN** the player shows the score and each question's correct answer and explanation

### Requirement: Added-content marker
Cards flagged `added` SHALL show a small dagger mark, so the learner can tell content the course did not cover. No other source information appears on the card screen.

#### Scenario: Dagger on added card
- **WHEN** a card flagged `added` is shown
- **THEN** a dagger mark appears beside its chapter title

### Requirement: Resume position
The player SHALL reopen a lesson at the last card the learner viewed.

#### Scenario: Resume
- **WHEN** the learner leaves a lesson on card 37 and opens it again later
- **THEN** the player shows card 37

### Requirement: Lesson home
The player SHALL offer a home screen that lists courses and their lessons, each with its progress, and opens a lesson when chosen.

#### Scenario: Open a lesson
- **WHEN** the learner chooses a lesson on the home screen
- **THEN** the player opens it at its resume position

### Requirement: Published content only
The player SHALL show only published content. A card with unpublished changes SHALL show as last published. A card that was never published SHALL be hidden and SHALL NOT count toward progress.

#### Scenario: Never-published card hidden
- **WHEN** a chapter holds four published cards and one card that was never published
- **THEN** the player shows four cards for that chapter

#### Scenario: Pending edit not shown
- **WHEN** a published card has a draft edit that has not been published
- **THEN** the player shows the card as it was last published

### Requirement: Comfortable on any device
The player SHALL follow the system's light or dark preference, honor reduced-motion settings, keep touch targets at least 44 CSS pixels, and work from a 320-pixel-wide phone screen to a desktop.

#### Scenario: Dark mode
- **WHEN** the device prefers a dark color scheme
- **THEN** the player uses its dark theme

#### Scenario: Narrow phone
- **WHEN** the player is shown 320 CSS pixels wide
- **THEN** no card content or control needs horizontal scrolling
