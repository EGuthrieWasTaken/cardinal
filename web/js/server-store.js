// The progress store backed by the cardinal server. It has exactly the methods of the M0
// `Store` (store.js), all synchronous, so the player does not change: reads come from a copy of
// the lesson's server state loaded before the lesson opens, and writes update that copy at once
// and go to the server through the outbox. Everything keys on card ids, never on positions.

import { call } from './api.js';

const enc = encodeURIComponent;

const emptyData = () => ({ position: null, seen: {}, answers: {}, quiz: { answers: {}, done: false } });

/** The answer the server wants for a stored answer record (the player's own record shape). */
function answerBody(rec) {
  return rec.kind === 'number' ? { value: rec.value, raw: rec.raw } : { choice: rec.choice };
}

export class ServerStore {
  /** Load a lesson's progress from the server, then return a store the player can use. */
  static async open(courseId, lessonId, { outbox, device }) {
    const state = await call(`api/progress/${enc(courseId)}/${enc(lessonId)}`);
    return new ServerStore(courseId, lessonId, state, { outbox, device });
  }

  constructor(courseId, lessonId, state, { outbox, device }) {
    this.courseId = courseId;
    this.lessonId = lessonId;
    this.outbox = outbox;
    this.device = device;
    this.data = {
      position: state?.position ?? null,
      seen: { ...(state?.seen ?? {}) },
      answers: { ...(state?.answers ?? {}) },
      quiz: { answers: { ...(state?.quiz?.answers ?? {}) }, done: !!state?.quiz?.done },
    };
    this.stale = state?.stale ?? [];
    this.summary = state?.summary ?? null;
  }

  /** null, 'offline' or 'signin': why recent changes have not reached the server yet. */
  get problem() {
    return this.outbox.problem;
  }

  get pending() {
    return this.outbox.pending;
  }

  #path(tail) {
    return `api/progress/${enc(this.courseId)}/${enc(this.lessonId)}/${tail}`;
  }

  #attempt(cardId, rec, mode) {
    this.outbox.push({
      method: 'POST',
      path: 'api/attempts',
      body: {
        course: this.courseId,
        card: cardId,
        mode,
        answer: answerBody(rec),
        correct: !!rec.correct,
        misconception: rec.misconception ?? null,
        device: this.device,
      },
    });
  }

  getAnswer(cardId) {
    return this.data.answers[cardId] ?? null;
  }

  /** The first answer counts: a second answer to the same card is ignored. */
  setAnswer(cardId, answer) {
    if (this.data.answers[cardId]) return false;
    this.data.answers[cardId] = answer;
    this.#attempt(cardId, answer, 'lesson');
    return true;
  }

  markSeen(cardId) {
    if (this.data.seen[cardId]) return;
    this.data.seen[cardId] = true;
    this.outbox.push({ method: 'POST', path: this.#path('seen'), body: { card: cardId } });
  }

  isSeen(cardId) {
    return !!this.data.seen[cardId];
  }

  getPosition() {
    return this.data.position;
  }

  setPosition(position) {
    if (this.data.position === position) return;
    this.data.position = position;
    this.outbox.push({
      method: 'PUT',
      path: this.#path('position'),
      body: { value: position },
      key: `position:${this.courseId}/${this.lessonId}`,
    });
  }

  getQuizAnswer(cardId) {
    return this.data.quiz.answers[cardId] ?? null;
  }

  setQuizAnswer(cardId, answer) {
    if (this.data.quiz.answers[cardId]) return false;
    this.data.quiz.answers[cardId] = answer;
    this.#attempt(cardId, answer, 'quiz');
    return true;
  }

  isQuizDone() {
    return !!this.data.quiz.done;
  }

  setQuizDone(done) {
    this.data.quiz.done = !!done;
    this.outbox.push({ method: 'PUT', path: this.#path('quiz-done'), body: { done: !!done } });
  }

  /** Clear the shown answers (and "seen" marks) of one chapter's cards. History stays on the server. */
  resetChapter(chapterId, cardIds) {
    for (const id of cardIds) {
      delete this.data.answers[id];
      delete this.data.seen[id];
    }
    this.outbox.push({ method: 'POST', path: this.#path('reset'), body: { scope: 'chapter', chapter: chapterId, device: this.device } });
  }

  /** Clear everything for the lesson, including the quiz and the resume position. */
  resetLesson() {
    this.data = emptyData();
    this.outbox.push({ method: 'POST', path: this.#path('reset'), body: { scope: 'lesson', device: this.device } });
  }
}

/** Send one queued request. Used by the outbox. */
export const sendOp = (op) => call(op.path, { method: op.method, body: op.body });
