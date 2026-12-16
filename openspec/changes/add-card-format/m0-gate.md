# M0 gate: the four finals lessons against the prototype pages

The gate (README roadmap, `add-card-format` proposal): **every card renders and grades the same as in the
prototype.** This records how that was checked for the four lessons imported by `tools/import_prototype.py`
(task 6.1) and what is intentionally different. The checks run in CI, so the record cannot go stale: a change
to the player, a widget or a lesson that breaks parity fails a test.

Imported: **286 cards** in 2 courses and 4 lessons, 222 in the lesson flow and 64 quiz questions asked only
in the lesson-end quiz. By type: 69 concept, 40 try-it, 41 multiple-choice, 72 numeric, 64 quiz.

| Lesson | Concept | Try-it | Multiple choice | Numeric | Quiz |
|---|---|---|---|---|---|
| Seeing distributions | 19 | 17 | 18 | 18 | 24 |
| Joint, sums and limits | 21 | 13 | 7 | 21 | 14 |
| Conditioning, layer by layer | 11 | 4 | 2 | 12 | 10 |
| Regression you can push | 18 | 6 | 14 | 21 | 16 |

## How it was checked

The prototype page itself is the reference. `tests/browser/test_import_parity.py` opens each page in headless
Chromium (its own code, unmodified apart from exposing its names) and compares it with the imported lesson
in the real player. `tests/browser/test_import_solutions.py` drives every try-it card with the controls its
widget offers. `cardinal validate web/lessons --walkthrough` opens every card in the real player and answers
it with its stored answer (`tests/test_shipped_lessons.py`, `tests/browser/test_shipped_walkthrough.py`).

## Checklist

- [x] **Same cards, same order.** Every prototype card became one lesson card, in the prototype's order,
  with the same kind (concept, try-it, multiple choice, numeric), in chapters of the same names and sizes.
  The 64 quiz questions match the prototype's `QZ` list and its quiz cards one for one.
  (`test_cards_chapters_and_quiz_questions_are_the_same_in_the_same_order`)
- [x] **Same answers.** Every correct option index, option count and numeric answer is the prototype's.
  Each numeric card's tolerance is the prototype's rule applied to that card (`tol`, else the larger of
  0.006 and 0.5% of the answer), stored as an absolute value. (`test_answers_options_and_tolerances_are_the_same`)
- [x] **Same words.** For every title, body, goal, reveal text, question, option and explanation the rendered
  words, the TeX sources and delimiters, and the lists, tables, emphasis, code, breaks and example boxes are
  the same as the prototype's markup. (`test_every_text_field_says_the_same_thing`)
- [x] **Every card renders.** All 286 cards open in the real player with no TeX error, no widget error and no
  page error, and each question grades its own stored answer correct. (walk-through)
- [x] **Network limited to the app's origin.** Each lesson renders with KaTeX, fonts and widgets from the
  app's own files and no other request. (`test_a_shipped_lesson_renders_with_the_network_limited_to_the_apps_origin`)
- [x] **Same widgets, same start.** All 43 widget cards (the 40 try-it cards and 3 mixed-CDF concept cards) start with the same text, TeX,
  sliders (range, step, value), buttons and drawn shapes as the prototype's, with the prototype's random
  samples seeded identically. (`test_every_widget_starts_as_the_prototypes_does`)
- [x] **Same goals.** The goal is not met on arrival in either. For the 30 cards reached with sliders, buttons
  or table rows, the prototype's own `check` accepts the same controls the card accepts, and for the 24 of
  them reached with sliders alone, the prototype's `check` and the card's target agree at every position of
  every slider. For the 9 reached by pointing (the distribution cursor, the density slice, the leverage
  point, the ANOVA dot) the two agree at every mouse position tried, and each sweep both meets and misses the
  goal. The last card, *Balance it*, is the prototype's `g.ok` flag, which is the card's `balanced` readout;
  it is reached by guessing the mean, as in the prototype. (`test_the_prototype_also_calls_the_same_controls_a_success`,
  `test_along_every_slider_the_prototypes_check_and_the_cards_target_agree`,
  `test_pointing_at_the_widget_the_prototypes_check_and_the_cards_target_agree`)
- [x] **Every goal can be reached with the widget's own controls.** Each of the 40 try-it cards is solved
  through the player, by slider, button, table row, arrow keys or pointer. (`test_import_solutions.py`)

## Intended differences

These are decisions, not drift.

- **Every card carries the dagger.** The prototype recorded no source for any card, so every imported card
  has `added: true` and no `sources`, and the player marks it as added by the agent rather than drawn from
  course material. Sources are attached later through the MCP server; nothing else changes when they are.
- **The quiz is held back and not retried.** The prototype showed feedback after each quiz answer and offered
  "Retry the N I missed". The player follows the spec: feedback after the whole quiz, then a score review.
  The prototype's quiz introduction card (it promised the retry) is not imported; the player introduces
  the quiz itself, and its results card is the player's score review.
- **Option order.** The shuffle is seeded by card id (spec), where the prototype's was seeded by position, so
  the options of a question appear in a different, stable order. Grading is by written index and unaffected.
- **Formula panels.** The prototype typesets a distribution family's formula inline in a panel. The format's
  formula panel is display TeX alone in a paragraph, so the same TeX is set in display style.
- **Goal wording of the chrome.** The prototype's "✓ Done" label is the player's "✓ You got there."
- **Targets instead of code.** A prototype `check` is code; a card stores a predicate over the widget's
  readout (the table below). The sweeps above show the two agree.
- **Course and lesson identity.** `probability` (three lessons) and `regression` (one) are new, with no course
  code. Card ids come from the chapter and the title once and never change.
- **Format additions made for this import:** a try-it `reveal` text, pipe tables, hard line breaks, `\*` and
  `\|` escapes, and quiz-only cards (tag `quiz`).

## Prototype `check` against the card's target


#### Seeing distributions

| Card | Prototype `check` | Card target |
|---|---|---|
| `reading-a-distribution-bars-are-probabilities` | `s=>{const sp=DIST.bin.sup(s.q),ps=sp.map(k=>DIST.bin.f(k,s.q));return sp[ps.indexOf(Math.max(...ps))]>=4}` | `{"mode":{"gte":4}}` |
| `reading-a-distribution-match-a-bar-to-its-jump` | `s=>s.x0===3` | `{"cursor":{"eq":3}}` |
| `reading-a-distribution-densities-can-go-above-1` | `s=>s.q.l>1` | `{"l":{"gt":1}}` |
| `mean-and-variance-balance-it` | `g=>g.ok` | `{"balanced":{"eq":1}}` |
| `mean-and-variance-see-where-the-variance-comes-from` | `s=>Math.abs(s.q.p-.5)<.015` | `{"p":{"gte":0.485,"lte":0.515}}` |
| `discrete-families-bernoulli-variance` | `s=>Math.abs(s.q.p*(1-s.q.p)-.16)<.004` | `{"variance":{"eq":0.16,"tol":0.004}}` |
| `discrete-families-aim-the-mean` | `s=>s.q.n===15&&Math.abs(s.q.n*s.q.p-6)<.08` | `{"mean":{"eq":6,"tol":0.08},"n":{"eq":15}}` |
| `discrete-families-a-quiet-week` | `s=>Math.abs(Math.exp(-s.q.l)-.05)<.0055` | `{"p_zero":{"eq":0.05,"tol":0.0055}}` |
| `discrete-families-average-wait` | `s=>Math.abs(1/s.q.p-4)<.06` | `{"mean":{"eq":4,"tol":0.06}}` |
| `discrete-families-waiting-for-r-successes` | `s=>s.q.r===3` | `{"r":{"eq":3}}` |
| `discrete-families-sampling-without-replacement` | `s=>s.q.n===20` | `{"n":{"eq":20}}` |
| `continuous-families-spread-depends-on-length-only` | `s=>Math.abs((s.q.b-s.q.a)-6)<.12` | `{"width":{"eq":6,"tol":0.12}}` |
| `continuous-families-the-97-5th-percentile` | `s=>Math.abs(Phi((s.x0-s.q.mu)/s.q.s)-.975)<.0025` | `{"cdf_at_cursor":{"eq":0.975,"tol":0.0025}}` |
| `continuous-families-why-the-12` | `a=>a.toggled>=2` | `{"toggled":{"gte":2}}` |
| `continuous-families-mean-wait` | `s=>Math.abs(1/s.q.l-2)<.05` | `{"mean":{"eq":2,"tol":0.05}}` |
| `continuous-families-sums-of-waits-look-normal` | `s=>s.q.a>=10` | `{"a":{"gte":10}}` |
| `continuous-families-shape-a-proportion` | `s=>Math.abs(s.q.a-6)<.05&&Math.abs(s.q.b-2)<.05` | `{"a":{"eq":6,"tol":0.05},"b":{"eq":2,"tol":0.05}}` |

#### Joint, sums and limits

| Card | Prototype `check` | Card target |
|---|---|---|
| `two-variables-at-once-rows-tell-different-stories` | `s=>s.seen[0]&&s.seen[1]` | `{"seen_row_0":{"eq":1},"seen_row_1":{"eq":1}}` |
| `two-variables-at-once-slice-the-density` | `s=>s.vis.lo&&s.vis.hi` | `{"visited_high":{"eq":1},"visited_low":{"eq":1}}` |
| `two-variables-at-once-collapse-then-balance` | `s=>s.seen[1]&&s.seen[2]&&s.seen[3]` | `{"seen_1":{"eq":1},"seen_2":{"eq":1},"seen_3":{"eq":1}}` |
| `two-variables-at-once-a-formula-that-factors-a-support-that` | `s=>s.y>=.5` | `{"y":{"gte":0.5}}` |
| `two-variables-at-once-uncorrelated-yet-dependent` | `s=>s.y>.85` | `{"y":{"gt":0.85}}` |
| `conditional-read-off-e-x-y-y` | `s=>Math.abs(s.y-2)<.08` | `{"y":{"eq":2,"tol":0.08}}` |
| `conditional-regression-line-of-a-bivariate-normal` | `s=>Math.abs(s.rho-.8)<.01` | `{"rho":{"eq":0.8,"tol":0.01}}` |
| `sums-convolution-two-uniforms-make-a-triangle` | `s=>Math.abs(s.a-1)<.03` | `{"a":{"eq":1,"tol":0.03}}` |
| `sums-convolution-a-trapezoid` | `s=>Math.abs(s.a+1)<.05` | `{"a":{"eq":-1,"tol":0.05}}` |
| `sums-convolution-exp-exp` | `s=>Math.abs(s.a-1)<.05` | `{"a":{"eq":1,"tol":0.05}}` |
| `covariance-and-signed-votes` | `s=>s.k==='sq'` | `{"shape":{"eq":"sq"}}` |
| `total-variance-the-train-example` | `s=>s.ve>s.ev` | `{"lambda_t":{"gt":6}}` |
| `moment-generating-watch-the-central-limit-theorem-work` | `s=>s.i===2&&s.n>=60` | `{"n":{"gte":60},"population":{"eq":2}}` |

#### Conditioning, layer by layer

| Card | Prototype `check` | Card target |
|---|---|---|
| `the-tower-property-weights-pull-the-average` | `s=>s.w[2]>=.6-1e-9` | `{"w3":{"gte":0.6}}` |
| `the-tower-property-build-e-xy-step-by-step` | `s=>s.seen[1]&&s.seen[2]&&s.seen[3]&&s.moved` | `{"moved":{"eq":1},"seen_1":{"eq":1},"seen_2":{"eq":1},"seen_3":{"eq":1}}` |
| `within-and-between-kill-the-between-part` | `s=>s.VE<.01` | `{"between_var":{"lt":0.01}}` |
| `within-and-between-kill-the-within-part` | `s=>s.EV<.001` | `{"within_var":{"lt":0.001}}` |

#### Regression you can push

| Card | Prototype `check` | Card target |
|---|---|---|
| `leverage-and-influence-high-leverage-alone-isn-t-influence` | `s=>s.D>s.dcut` | `{"cooks_vs_cutoff":{"gt":1}}` |
| `leverage-and-influence-an-outlier-that-doesn-t-matter` | `s=>Math.abs(s.t)>s.tcut&&s.D<s.dcut` | `{"cooks_vs_cutoff":{"lt":1},"t_vs_cutoff":{"gt":1}}` |
| `extra-sums-of-squares-overlapping-predictors` | `s=>s.VIF>10` | `{"vif":{"gt":10}}` |
| `anova-and-ancova-make-it-additive` | `s=>s.maxab<=.25` | `{"max_interaction":{"lte":0.25}}` |
| `anova-and-ancova-raw-means-point-the-wrong-way` | `s=>Math.sign(s.rd)!==Math.sign(s.ad)&&Math.abs(s.ad)>.3` | `{"abs_adjusted_difference":{"gt":0.3},"signs_differ":{"eq":1}}` |
| `logistic-and-nonlinear-where-does-a-step-matter-most` | `s=>s.dpmax-s.dp<.0008` | `{"gap_to_steepest":{"lt":0.0008}}` |

## Left open

- Progress saved by the prototype pages in a browser is not carried over (it keys on card position, not ids).
- Showing a card with a pending edit as it was last published needs revision storage, which arrives with the
  MCP tools. The requirement and its scenario moved to M2 (`add-mcp-server`, task 2.4), so it is not part of this gate.
