// Progress kept in the browser: what the player uses when no cardinal server is behind it
// (a static folder, the test pages). With a server, server-store.js has the same methods.
// Everything keys on stable card ids, never on a card's position.

const VERSION = 1;

function memoryBackend() {
  const m = new Map();
  return {
    getItem: (k) => (m.has(k) ? m.get(k) : null),
    setItem: (k, v) => void m.set(k, String(v)),
    removeItem: (k) => void m.delete(k),
  };
}

export function defaultBackend() {
  try {
    const ls = globalThis.localStorage;
    ls.setItem('cardinal:probe', '1');
    ls.removeItem('cardinal:probe');
    return ls;
  } catch {
    return memoryBackend();
  }
}

export function storeKey(courseId, lessonId) {
  return `cardinal:v${VERSION}:${courseId}/${lessonId}`;
}

const empty = () => ({ v: VERSION, position: null, seen: {}, answers: {}, quiz: { answers: {}, done: false } });

export class Store {
  constructor(courseId, lessonId, backend = defaultBackend()) {
    this.key = storeKey(courseId, lessonId);
    this.backend = backend;
    this.data = this.#load();
  }

  #load() {
    try {
      const raw = this.backend.getItem(this.key);
      if (raw) {
        const d = JSON.parse(raw);
        if (d && d.v === VERSION) return { ...empty(), ...d, quiz: { ...empty().quiz, ...(d.quiz ?? {}) } };
      }
    } catch {
      /* corrupt or unavailable: start fresh */
    }
    return empty();
  }

  #save() {
    try {
      this.backend.setItem(this.key, JSON.stringify(this.data));
    } catch {
      /* storage full or blocked: keep working in memory */
    }
  }

  getAnswer(cardId) {
    return this.data.answers[cardId] ?? null;
  }

  /** The first answer counts: a second answer to the same card is ignored. */
  setAnswer(cardId, answer) {
    if (this.data.answers[cardId]) return false;
    this.data.answers[cardId] = answer;
    this.#save();
    return true;
  }

  markSeen(cardId) {
    if (!this.data.seen[cardId]) {
      this.data.seen[cardId] = true;
      this.#save();
    }
  }

  isSeen(cardId) {
    return !!this.data.seen[cardId];
  }

  getPosition() {
    return this.data.position;
  }

  setPosition(position) {
    this.data.position = position;
    this.#save();
  }

  getQuizAnswer(cardId) {
    return this.data.quiz.answers[cardId] ?? null;
  }

  setQuizAnswer(cardId, answer) {
    if (this.data.quiz.answers[cardId]) return false;
    this.data.quiz.answers[cardId] = answer;
    this.#save();
    return true;
  }

  isQuizDone() {
    return !!this.data.quiz.done;
  }

  setQuizDone(done) {
    this.data.quiz.done = !!done;
    this.#save();
  }

  /** Clear the shown answers (and "seen" marks) of the given cards. */
  resetCards(cardIds) {
    for (const id of cardIds) {
      delete this.data.answers[id];
      delete this.data.seen[id];
    }
    this.#save();
  }

  /** Clear one chapter's cards (the server store also needs the chapter's id). */
  resetChapter(_chapterId, cardIds) {
    this.resetCards(cardIds);
  }

  /** Clear everything for the lesson, including the quiz and the resume position. */
  resetLesson() {
    this.data = empty();
    this.#save();
  }

  /** Always null here: the browser store has no server to fall behind. */
  get problem() {
    return null;
  }
}
