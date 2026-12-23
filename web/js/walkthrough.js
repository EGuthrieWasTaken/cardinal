// Render walk-through, used by `cardinal validate --walkthrough` (test mode only).
// Opens every card in the real player, answers each question with its stored
// correct answer, and reports what went wrong. Drafts are walked too: the
// validator serves a copy of the lesson with every card published.

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function widgetSettled(player, card) {
  if (!card.widget) return;
  for (let i = 0; i < 100; i++) {
    const host = player.cardEl.querySelector('.widget');
    if (host && (host.children.length > 0 || player.widgetErrors.some((e) => e.card === card.id))) return;
    await sleep(30);
  }
}

// A custom widget runs in a sandboxed frame and reports through messages, so it settles later than a library
// widget does. It passes when it reports a declared readout (a card can only use a widget that does) and nothing
// refuses it. How long to wait for the first readout, and how long to listen for a refusal after it.
const READOUT_WAIT = 6000;
const GRACE = 300;

async function customSettled(player, card) {
  if (!card.widget?.name?.startsWith('custom:')) return;
  const failed = () => player.widgetErrors.some((e) => e.card === card.id);
  for (let waited = 0; waited < READOUT_WAIT && !player.lastReadout && !failed(); waited += 30) await sleep(30);
  await sleep(GRACE); // a request the sandbox refuses is reported a moment after the code that made it
  if (!player.lastReadout && !failed()) {
    player.widgetErrors.push({
      card: card.id, kind: 'silent',
      message: 'the widget reported no readout within 6 seconds: it must call readout({...}) with a name it declares, and must not block while it starts',
    });
  }
}

export async function walkAll(player) {
  const results = [];
  const pageErrors = window.__cardinal.errors;
  // The chapter flow first, then the quiz questions, each in the view the learner meets it in.
  const walkList = [
    ...player.cards.map(({ card }) => ({ card, quiz: -1 })),
    ...player.quizCards.map((card, quiz) => ({ card, quiz })),
  ];
  for (const { card, quiz } of walkList) {
    const startErrors = pageErrors.length;
    const r = { id: card.id, tex: [], widget: [], page: [], answer: null };
    try {
      player.widgetErrors.length = 0;
      player.lastReadout = null;
      if (quiz >= 0) player.showQuiz(quiz);
      else {
        player.goToCard(card.id);
        await widgetSettled(player, card);
        await customSettled(player, card);
      }
      if (['multiple-choice', 'numeric', 'drill'].includes(card.type)) {
        r.answer = { ok: false, reason: '' };
        if (card.type === 'numeric') {
          if (typeof card.answer !== 'number') r.answer.reason = 'the stored answer is not a number';
        } else if (!player.cardEl.querySelector(`.opt[data-written="${card.correct}"]`)) {
          r.answer.reason = `the stored correct index ${card.correct} matches none of the ${card.options.length} options`;
        } else if (card.options[card.correct]?.misconception) {
          r.answer.reason = `option ${card.correct} is stored as the correct answer but is tagged as the misconception "${card.options[card.correct].misconception}"; the options were probably reordered without updating \`correct\``;
        }
        if (!r.answer.reason) {
          const rec = player.answerCurrentCorrectly();
          if (!rec) r.answer.reason = 'the player recorded no answer';
          else if (!rec.correct) r.answer.reason = 'the player graded the stored correct answer as wrong';
          else r.answer.ok = true;
        }
      }
      r.tex = player.texErrors.map((e) => ({ source: e.source, message: e.message }));
      r.widget = [...player.widgetErrors];
    } catch (err) {
      r.page.push(String(err?.stack ?? err));
    }
    r.page.push(...pageErrors.slice(startErrors));
    results.push(r);
  }
  return results;
}
