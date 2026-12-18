// The study screen: one card at a time, Next as the only main control.

import { displayOrder } from './shuffle.js';
import { formatNumber, gradeNumeric, gradeOption, parseNumber } from './grading.js';
import { targetMet } from './targets.js';
import { escapeHtml, renderText } from './text.js';
import { mountWidget } from './widget-host.js';

const QUESTION_TYPES = new Set(['multiple-choice', 'numeric', 'drill']);
export const isQuestion = (card) => QUESTION_TYPES.has(card.type);
const KIND = {
  concept: ['Concept', ''],
  'try-it': ['Try it', 'poke'],
  'multiple-choice': ['Question', 'q'],
  numeric: ['Number', 'q'],
  drill: ['Name it', 'q'],
};
const QUIZ = '@quiz';
const REVIEW = '@review';

const h = (tag, attrs = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') el.className = v;
    else if (k === 'html') el.innerHTML = v;
    else if (k === 'text') el.textContent = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (v === true) el.setAttribute(k, '');
    else if (v !== false && v != null) el.setAttribute(k, v);
  }
  for (const kid of kids.flat()) if (kid != null) el.append(kid);
  return el;
};

/** Only published content is shown; never-published cards are hidden and not counted. */
export const isQuizCard = (card) => isQuestion(card) && (card.tags ?? []).includes('quiz');

/**
 * The published cards of a lesson. Question cards tagged `quiz` are asked in the lesson-end quiz
 * only: they stay in their chapter in the file but are not part of the chapter-by-chapter flow.
 */
export function publishedCards(lesson) {
  const chapters = [];
  const cards = [];
  const quizCards = [];
  for (const ch of lesson.chapters) {
    const mine = ch.cards.filter((c) => c.status === 'published');
    quizCards.push(...mine.filter(isQuizCard));
    const flow = mine.filter((c) => !isQuizCard(c));
    if (!flow.length) continue;
    const entry = { id: ch.id, title: ch.title, indices: [] };
    for (const card of flow) {
      entry.indices.push(cards.length);
      cards.push({ card, chapter: entry });
    }
    chapters.push(entry);
  }
  return { cards, chapters, quizCards };
}

export class Player {
  /**
   * @param {HTMLElement} root
   * @param {object} lesson a lesson document
   * @param {{store: import('./store.js').Store, widgetBase?: string, onHome?: () => void,
   *          confirm?: (msg: string) => boolean, saveNote?: string, signInUrl?: string,
   *          notices?: () => Node[]}} opts
   *   `saveNote` says where progress is kept; `notices` are extra drawer notices (the app adds
   *   "Update ready"); `signInUrl` is where the "Sign in again" link goes.
   */
  constructor(root, lesson, opts) {
    this.root = root;
    this.lesson = lesson;
    this.store = opts.store;
    this.widgetBase = opts.widgetBase;
    this.onHome = opts.onHome ?? (() => {});
    this.confirm = opts.confirm ?? ((m) => window.confirm(m));
    this.saveNote = opts.saveNote ?? 'Your place is saved in this browser.';
    this.signInUrl = opts.signInUrl ?? './';
    this.extraNotices = opts.notices ?? (() => []);
    const { cards, chapters, quizCards } = publishedCards(lesson);
    this.cards = cards;
    this.chapters = chapters;
    this.quizCards = quizCards;
    this.mode = 'card';
    this.index = 0;
    this.quizIndex = 0;
    this.widget = null;
    this.texErrors = [];
    this.widgetErrors = [];
    this.targetReached = false;
    this.#build();
    document.addEventListener('keydown', this.#onKey);
    this.#resume();
  }

  destroy() {
    document.removeEventListener('keydown', this.#onKey);
    this.widget?.destroy();
    this.root.replaceChildren();
  }

  // ---- chrome -----------------------------------------------------------------

  #build() {
    this.chapEl = h('span', { class: 'ch', id: 'chap' });
    this.cntEl = h('span', { class: 'n', id: 'cnt' });
    this.barEl = h('i', { id: 'bar' });
    this.menuBtn = h('button', { id: 'menuBtn', 'aria-haspopup': 'dialog', onclick: () => this.openDrawer() }, '☰ Contents');
    this.cardEl = h('div', { class: 'card', id: 'card' });
    this.backBtn = h('button', { id: 'back', 'aria-label': 'Back', onclick: () => this.back() }, '←');
    this.nextBtn = h('button', { id: 'next', onclick: () => this.next() }, 'Next');
    this.drawerEl = h('div', { class: 'drawer', id: 'drawer', hidden: true, onclick: (e) => { if (e.target === this.drawerEl) this.closeDrawer(); } });
    this.root.replaceChildren(
      h('div', { class: 'top' },
        h('div', { class: 'row' }, this.menuBtn, this.chapEl, this.cntEl),
        h('div', { class: 'prog', role: 'progressbar', 'aria-label': 'Lesson progress' }, this.barEl)),
      h('main', {}, this.cardEl),
      h('div', { class: 'foot' }, h('div', { class: 'row' }, this.backBtn, this.nextBtn)),
      this.drawerEl,
    );
  }

  #resume() {
    const pos = this.store.getPosition();
    if (pos === QUIZ && this.quizCards.length) return void this.showQuiz(this.#firstUnansweredQuiz());
    if (pos === REVIEW && this.quizCards.length && this.store.isQuizDone()) return void this.showReview();
    const i = this.cards.findIndex((c) => c.card.id === pos);
    this.show(i >= 0 ? i : 0);
  }

  // ---- progress helpers ------------------------------------------------------------

  isDone(card) {
    return isQuestion(card) ? !!this.store.getAnswer(card.id) : this.store.isSeen(card.id);
  }

  chapterDone(chapter) {
    return chapter.indices.filter((i) => this.isDone(this.cards[i].card)).length;
  }

  totalDone() {
    return this.cards.filter((c) => this.isDone(c.card)).length;
  }

  #firstUnansweredQuiz() {
    const i = this.quizCards.findIndex((c) => !this.store.getQuizAnswer(c.id));
    return i < 0 ? this.quizCards.length - 1 : i;
  }

  #updateChrome(title, count) {
    this.chapEl.replaceChildren(document.createTextNode(title));
    this.cntEl.textContent = count;
    const pct = this.cards.length ? Math.round((100 * this.totalDone()) / this.cards.length) : 0;
    this.barEl.style.width = `${pct}%`;
    this.barEl.parentElement.setAttribute('aria-valuenow', String(pct));
  }

  // ---- navigation -------------------------------------------------------------------

  show(i) {
    this.mode = 'card';
    this.widget?.destroy();
    this.widget = null;
    this.texErrors = [];
    this.targetReached = false;
    if (!this.cards.length) {
      this.#updateChrome(this.lesson.title, '');
      this.cardEl.replaceChildren(h('h1', { text: 'Nothing here yet' }), h('p', { text: 'This lesson has no published cards.' }));
      this.nextBtn.disabled = true;
      this.backBtn.disabled = true;
      return;
    }
    this.index = Math.max(0, Math.min(i, this.cards.length - 1));
    const { card, chapter } = this.cards[this.index];
    this.store.markSeen(card.id);
    this.store.setPosition(card.id);
    this.#updateChrome(chapter.title, `${this.index + 1} of ${this.cards.length}`);
    if (card.added) this.chapEl.append(h('span', { class: 'dagger', title: 'Added: not from the course material', 'aria-label': 'added content' }, ' †'));
    this.cardEl.replaceChildren(this.#renderCard(card, false));
    this.#syncNav();
    window.scrollTo?.(0, 0);
  }

  showQuiz(k) {
    this.mode = 'quiz';
    this.widget?.destroy();
    this.widget = null;
    this.texErrors = [];
    this.quizIndex = Math.max(0, Math.min(k, this.quizCards.length - 1));
    const card = this.quizCards[this.quizIndex];
    this.store.setPosition(QUIZ);
    this.#updateChrome('Quiz', `${this.quizIndex + 1} of ${this.quizCards.length}`);
    this.cardEl.replaceChildren(this.#renderCard(card, true));
    this.#syncNav();
    window.scrollTo?.(0, 0);
  }

  showReview() {
    this.mode = 'review';
    this.widget?.destroy();
    this.widget = null;
    this.texErrors = [];
    this.store.setPosition(REVIEW);
    this.#updateChrome('Quiz', 'Results');
    const rows = this.quizCards.map((card) => ({ card, rec: this.store.getQuizAnswer(card.id) }));
    const right = rows.filter((r) => r.rec?.correct).length;
    const total = rows.length;
    const box = h('div', { class: 'card-inner' },
      h('div', { class: 'kind quiz', text: 'Quiz' }),
      h('h1', { text: `${right} of ${total} correct` }),
      h('div', { class: 'res' },
        h('div', {}, h('b', { text: String(right) }), h('span', { text: 'right' })),
        h('div', {}, h('b', { text: String(total - right) }), h('span', { text: 'missed' })),
        h('div', {}, h('b', { text: `${total ? Math.round((100 * right) / total) : 0}%` }), h('span', { text: 'score' }))),
      ...rows.map(({ card, rec }) => this.#reviewRow(card, rec)));
    this.cardEl.replaceChildren(box);
    this.#syncNav();
    window.scrollTo?.(0, 0);
  }

  #reviewRow(card, rec) {
    const correctText = this.#correctAnswerText(card);
    const yours = rec ? this.#yourAnswerText(card, rec) : 'no answer';
    return h('div', { class: 'miss', 'data-card': card.id },
      h('div', { class: 'tagline', text: rec?.correct ? '✓ Correct' : '✗ Missed' }),
      h('div', { html: renderText(card.title, { inlineOnly: true, onTexError: (e) => this.texErrors.push(e) }), class: 'miss-title' }),
      h('div', { class: 'body', html: `<p><b>Your answer:</b> ${yours}</p><p><b>Correct answer:</b> ${correctText}</p>` }),
      h('div', { class: 'body', html: renderText(card.explanation, { onTexError: (e) => this.texErrors.push(e) }) }));
  }

  #correctAnswerText(card) {
    const opt = (i) => renderText(card.options[i].text, { inlineOnly: true, onTexError: (e) => this.texErrors.push(e) });
    return card.type === 'numeric' ? escapeHtml(formatNumber(card.answer)) : opt(card.correct);
  }

  #yourAnswerText(card, rec) {
    if (rec.kind === 'number') return escapeHtml(rec.raw ?? String(rec.value));
    return renderText(card.options[rec.choice].text, { inlineOnly: true, onTexError: (e) => this.texErrors.push(e) });
  }

  #canAdvance() {
    if (this.mode === 'review') return true;
    const card = this.mode === 'quiz' ? this.quizCards[this.quizIndex] : this.cards[this.index]?.card;
    if (!card) return false;
    if (!isQuestion(card)) return true; // concept and try-it never block Next
    return this.mode === 'quiz' ? !!this.store.getQuizAnswer(card.id) : !!this.store.getAnswer(card.id);
  }

  #syncNav() {
    this.nextBtn.disabled = !this.#canAdvance();
    this.backBtn.disabled = this.mode === 'card' && this.index === 0;
    let label = 'Next';
    if (this.mode === 'card' && this.index === this.cards.length - 1) label = this.quizCards.length ? 'Start quiz' : 'Finish';
    if (this.mode === 'quiz' && this.quizIndex === this.quizCards.length - 1) label = 'See score';
    if (this.mode === 'review') label = 'Finish';
    this.nextBtn.textContent = label;
  }

  next() {
    if (this.nextBtn.disabled) return;
    if (this.mode === 'card') {
      if (this.index < this.cards.length - 1) return void this.show(this.index + 1);
      if (this.quizCards.length) return void this.showQuiz(this.#firstUnansweredQuiz());
      return void this.onHome();
    }
    if (this.mode === 'quiz') {
      if (this.quizIndex < this.quizCards.length - 1) return void this.showQuiz(this.quizIndex + 1);
      this.store.setQuizDone(true);
      return void this.showReview();
    }
    this.onHome();
  }

  back() {
    if (this.backBtn.disabled) return;
    if (this.mode === 'card') return void this.show(this.index - 1);
    if (this.mode === 'quiz') {
      if (this.quizIndex > 0) return void this.showQuiz(this.quizIndex - 1);
      return void this.show(this.cards.length - 1);
    }
    this.showQuiz(this.quizCards.length - 1);
  }

  goToCard(cardId) {
    const i = this.cards.findIndex((c) => c.card.id === cardId);
    if (i >= 0) this.show(i);
    return i >= 0;
  }

  // ---- keyboard ----------------------------------------------------------------------------

  #onKey = (e) => {
    if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return;
    if (!this.drawerEl.hidden) {
      if (e.key === 'Escape') this.closeDrawer();
      return;
    }
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    // Arrow keys belong to sliders, text fields and draggable points when they have focus.
    const t = e.target;
    if (t instanceof Element && t.closest('input, textarea, select, [role="slider"], [contenteditable="true"], [data-keys]')) return;
    e.preventDefault();
    if (e.key === 'ArrowRight') this.next();
    else this.back();
  };

  // ---- drawer ------------------------------------------------------------------------------------

  openDrawer() {
    this.#renderDrawer();
    this.drawerEl.hidden = false;
    this.drawerEl.querySelector('button')?.focus();
  }

  closeDrawer() {
    this.drawerEl.hidden = true;
    this.menuBtn.focus();
  }

  #renderDrawer() {
    const toc = h('div', { id: 'toc' });
    this.chapters.forEach((ch) => {
      const done = this.chapterDone(ch);
      toc.append(h('div', { class: 'tr' },
        h('button', { class: 'jump', 'data-chapter': ch.id, onclick: () => { this.closeDrawer(); this.show(ch.indices[0]); } },
          ch.title, h('small', { text: `${done} of ${ch.indices.length} done` })),
        h('button', { class: 'rs', 'data-reset': ch.id, 'aria-label': `Reset ${ch.title}`, disabled: done === 0, onclick: () => this.resetChapter(ch) }, '↺ Reset')));
    });
    if (this.quizCards.length) {
      toc.append(h('div', { class: 'tr' },
        h('button', { class: 'jump', 'data-chapter': '@quiz', onclick: () => { this.closeDrawer(); this.showQuiz(this.#firstUnansweredQuiz()); } },
          'Quiz', h('small', { text: this.store.isQuizDone() ? 'finished' : `${this.quizCards.filter((c) => this.store.getQuizAnswer(c.id)).length} of ${this.quizCards.length} answered` }))));
    }
    this.drawerEl.replaceChildren(h('div', { class: 'in', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Contents' },
      h('h2', { text: 'Contents' }),
      toc,
      ...this.#notices(),
      h('p', { class: 'tagline', text: `${this.saveNote} Reset clears answers so you can redo them. Arrow keys work too: → next, ← back.` }),
      h('button', { id: 'resetLesson', onclick: () => this.resetLesson() }, 'Reset lesson'),
      h('button', { id: 'homeBtn', onclick: () => this.onHome() }, 'All lessons')));
  }

  /** Things the learner should know, shown in the drawer only (never on the card screen). */
  #notices() {
    const out = [];
    const problem = this.store.problem;
    if (problem === 'offline') {
      out.push(h('p', { class: 'notice', role: 'status', 'data-notice': 'offline',
        text: 'Cannot reach the cardinal server. Your latest answers are kept here and will be saved when it is back.' }));
    } else if (problem === 'signin') {
      out.push(h('p', { class: 'notice', role: 'status', 'data-notice': 'signin' },
        'Your sign-in has expired, so your latest answers are not saved yet. ',
        h('a', { href: this.signInUrl, text: 'Sign in again' })));
    }
    out.push(...this.extraNotices());
    return out;
  }

  resetChapter(chapter) {
    if (!this.confirm(`Reset “${chapter.title}”? Your answers in this chapter will be cleared.`)) return;
    this.store.resetChapter(chapter.id, chapter.indices.map((i) => this.cards[i].card.id));
    this.closeDrawer();
    this.show(chapter.indices[0]);
  }

  resetLesson() {
    if (!this.confirm('Reset the whole lesson? All answers and the quiz will be cleared.')) return;
    this.store.resetLesson();
    this.closeDrawer();
    this.show(0);
  }

  // ---- cards ---------------------------------------------------------------------------------------------

  #text(s, opts = {}) {
    return renderText(s, { ...opts, onTexError: (e) => this.texErrors.push(e) });
  }

  #renderCard(card, quiz) {
    const [label, cls] = quiz ? ['Quiz', 'quiz'] : KIND[card.type];
    const root = h('div', { class: 'card-inner', 'data-card': card.id, 'data-type': card.type },
      h('div', { class: `kind ${cls}`, text: label }),
      h('h1', { html: this.#text(card.title, { inlineOnly: true }) }));
    if (card.type === 'drill' && card.stimulus) {
      root.append(card.stimulus_kind === 'printout'
        ? h('pre', { class: 'printout', text: card.stimulus })
        : h('div', { class: 'body stimulus', html: this.#text(card.stimulus) }));
    }
    root.append(h('div', { class: 'body', html: this.#text(card.body) }));
    this.goalEl = null;
    if (card.type === 'try-it' && card.prompt) {
      this.goalEl = h('div', { class: 'goal', id: 'goal' },
        h('b', { text: 'Try it' }), h('span', { class: 'goal-text', html: this.#text(card.prompt, { inlineOnly: true }) }));
      root.append(this.goalEl);
    }
    this.revealEl = null;
    if (card.type === 'try-it' && card.reveal) {
      // Shown once the target is met, or at once when the card has none.
      this.revealEl = h('div', { class: 'after', id: 'reveal', html: this.#text(card.reveal), ...(card.target ? { hidden: '' } : {}) });
    }
    if (card.widget && !quiz) {
      const host = h('div', { class: 'widget', 'data-widget': card.widget.name });
      root.append(host);
      mountWidget(host, card.widget, {
        base: this.widgetBase,
        onReadout: (readout) => this.#onReadout(card, readout),
        onError: (err) => this.widgetErrors.push({ card: card.id, message: String(err?.message ?? err) }),
        onViolation: (v) => this.widgetErrors.push({
          card: card.id, kind: 'violation', message: `the widget's sandbox refused something (${v.directive}: ${v.blocked})`,
        }),
      }).then((handle) => {
        if (this.cardEl.contains(host)) this.widget = handle;
        else handle.destroy();
      });
    }
    this.reachedEl = null;
    if (card.type === 'try-it' && card.target) {
      // Confirmation that the target was met. It sits under the widget, not in the goal box above it: text added up
      // there can wrap and push the widget away mid-drag. It starts empty (a live region, so the text is announced)
      // and takes no room until it has text, so appearing only moves what is below the widget.
      this.reachedEl = h('div', { class: 'reached', id: 'reached', role: 'status' });
      root.append(this.reachedEl);
    }
    if (this.revealEl) root.append(this.revealEl);
    if (isQuestion(card)) root.append(this.#renderQuestion(card, quiz));
    return root;
  }

  #onReadout(card, readout) {
    this.lastReadout = readout;
    if (card.type !== 'try-it' || !card.target || this.targetReached) return;
    if (targetMet(readout, card.target)) {
      this.targetReached = true;
      this.goalEl?.classList.add('hit');
      if (this.reachedEl) this.reachedEl.textContent = '✓ You got there.';
      if (this.revealEl) this.revealEl.hidden = false;
    }
  }

  #renderQuestion(card, quiz) {
    const wrap = h('div', { class: 'question' });
    const rec = quiz ? this.store.getQuizAnswer(card.id) : this.store.getAnswer(card.id);
    if (card.type === 'numeric') {
      const input = h('input', { type: 'text', id: 'numIn', inputmode: 'decimal', autocomplete: 'off', 'aria-label': 'Your answer', placeholder: 'Type a number' });
      const msg = h('p', { class: 'tagline', id: 'numMsg', role: 'alert' });
      const check = h('button', { id: 'numGo', class: 'check' }, 'Check');
      const submit = () => {
        const x = parseNumber(input.value);
        if (x === null) { msg.textContent = 'Please enter a number, such as 0.25, 2e-3 or 3/8.'; return; }
        msg.textContent = '';
        const g = gradeNumeric(card, x);
        this.#record(card, quiz, { kind: 'number', raw: input.value.trim(), value: x, correct: g.correct, misconception: g.misconception });
      };
      check.addEventListener('click', submit);
      input.addEventListener('keydown', (e) => { if (e.key === 'Enter') { e.preventDefault(); submit(); } });
      wrap.append(h('div', { class: 'numrow' }, input, check), msg);
    } else {
      const order = displayOrder(card.id, card.options.length);
      const list = h('div', { class: 'opts', role: 'group', 'aria-label': 'Answer choices' });
      order.forEach((written) => {
        list.append(h('button', {
          class: 'opt', 'data-written': String(written),
          html: this.#text(card.options[written].text, { inlineOnly: true }),
          onclick: () => {
            if (this.#answered(card, quiz)) return;
            const g = gradeOption(card, written);
            this.#record(card, quiz, { kind: 'option', choice: written, correct: g.correct, misconception: g.misconception });
          },
        }));
      });
      wrap.append(list);
    }
    this.fbEl = h('div', { id: 'fb' });
    wrap.append(this.fbEl);
    if (rec) this.#paintAnswer(card, quiz, rec, wrap);
    return wrap;
  }

  #answered(card, quiz) {
    return quiz ? !!this.store.getQuizAnswer(card.id) : !!this.store.getAnswer(card.id);
  }

  #record(card, quiz, rec) {
    const stored = quiz ? this.store.setQuizAnswer(card.id, rec) : this.store.setAnswer(card.id, rec);
    if (!stored) return;
    this.#paintAnswer(card, quiz, rec, this.cardEl.querySelector('.question'));
    this.#updateChrome(this.chapEl.firstChild?.textContent ?? '', this.cntEl.textContent);
    if (card.added && !quiz) this.chapEl.append(h('span', { class: 'dagger', 'aria-label': 'added content' }, ' †'));
    this.#syncNav();
    document.activeElement?.blur?.();
  }

  /** Show a locked answer. In the quiz there is no feedback until the review. */
  #paintAnswer(card, quiz, rec, wrap) {
    const fb = wrap.querySelector('#fb');
    if (card.type === 'numeric') {
      const input = wrap.querySelector('#numIn');
      input.value = rec.raw ?? String(rec.value);
      input.disabled = true;
      wrap.querySelector('#numGo').disabled = true;
    } else {
      wrap.querySelectorAll('.opt').forEach((b) => {
        const written = Number(b.dataset.written);
        b.disabled = true;
        if (quiz) { if (written === rec.choice) b.classList.add('picked'); return; }
        if (written === card.correct) b.classList.add('right');
        else if (written === rec.choice) b.classList.add('wrong');
      });
    }
    if (quiz) {
      fb.replaceChildren(h('p', { class: 'tagline', text: 'Answer saved.' }));
      return;
    }
    const extra = card.type === 'numeric' && !rec.correct
      ? `<p>The answer is <strong>${escapeHtml(formatNumber(card.answer))}</strong>.</p>` : '';
    fb.replaceChildren(h('div', { class: `fb ${rec.correct ? 'ok' : 'no'}`, 'data-result': rec.correct ? 'correct' : 'wrong', html:
      `<b>${rec.correct ? 'Correct.' : 'Not quite.'}</b>${extra}${this.#text(card.explanation)}` }));
  }

  // ---- test hooks (used by the browser tests and the render walk-through) --------------------------------

  /** Answer the current question with its stored correct answer, through the real UI. */
  answerCurrentCorrectly() {
    const card = this.mode === 'quiz' ? this.quizCards[this.quizIndex] : this.cards[this.index]?.card;
    if (!card || !isQuestion(card)) return null;
    if (card.type === 'numeric') {
      this.cardEl.querySelector('#numIn').value = String(card.answer);
      this.cardEl.querySelector('#numGo').click();
    } else {
      this.cardEl.querySelector(`.opt[data-written="${card.correct}"]`).click();
    }
    return this.mode === 'quiz' ? this.store.getQuizAnswer(card.id) : this.store.getAnswer(card.id);
  }
}
