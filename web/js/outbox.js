// A queue of writes to the server. The study screen never waits for the network: answers,
// "seen" marks and positions are applied locally at once and sent from here, in order. If the
// server cannot be reached the queue keeps them (also across a page reload) and retries.

import { ApiError, SignInRequired } from './api.js';

const KEY = 'cardinal:v1:outbox';

function memoryStorage() {
  const m = new Map();
  return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, String(v)), removeItem: (k) => void m.delete(k) };
}

export class Outbox {
  /**
   * @param {{send: (op: object) => Promise<any>, storage?: Storage, onChange?: () => void,
   *          retryMs?: number[]}} opts  `send` performs one queued request
   */
  constructor({ send, storage, onChange = () => {}, retryMs = [1000, 3000, 10000, 30000] }) {
    this.send = send;
    this.storage = storage ?? (() => { try { return globalThis.localStorage ?? memoryStorage(); } catch { return memoryStorage(); } })();
    this.onChange = onChange;
    this.retryMs = retryMs;
    this.problem = null; // null | 'offline' | 'signin'
    this.running = false;
    this.attempt = 0;
    this.timer = null;
    this.ops = this.#load();
    if (globalThis.addEventListener) {
      globalThis.addEventListener('online', () => this.retryNow());
      globalThis.document?.addEventListener?.('visibilitychange', () => {
        if (globalThis.document.visibilityState === 'visible') this.retryNow();
      });
    }
  }

  get pending() {
    return this.ops.length;
  }

  #load() {
    try {
      const v = JSON.parse(this.storage.getItem(KEY) ?? '[]');
      return Array.isArray(v) ? v.map((op) => ({ ...op, inflight: false })) : [];
    } catch {
      return [];
    }
  }

  #save() {
    try {
      this.storage.setItem(KEY, JSON.stringify(this.ops.map(({ inflight, ...op }) => op)));
    } catch {
      /* storage full or blocked: the queue still works in memory */
    }
  }

  #setProblem(problem) {
    if (this.problem !== problem) {
      this.problem = problem;
      this.onChange();
    }
  }

  /**
   * Queue a request: `{method, path, body, key?}`. An op whose `key` matches one still waiting
   * replaces it (the resume position only needs its latest value).
   */
  push(op) {
    if (op.key) {
      const i = this.ops.findIndex((o) => o.key === op.key && !o.inflight);
      if (i >= 0) {
        this.ops[i] = op;
        this.#save();
        this.flush();
        return;
      }
    }
    this.ops.push(op);
    this.#save();
    this.flush();
  }

  retryNow() {
    clearTimeout(this.timer);
    this.timer = null;
    if (this.ops.length) this.flush();
  }

  /** Send queued requests in order until the queue is empty or one cannot be sent. */
  async flush() {
    if (this.running) return;
    this.running = true;
    try {
      while (this.ops.length) {
        const op = this.ops[0];
        op.inflight = true;
        try {
          await this.send(op);
        } catch (err) {
          op.inflight = false;
          if (err instanceof ApiError && err.status < 500) {
            this.ops.shift(); // the server refused this request for good (for example the card was removed)
            this.#save();
            continue;
          }
          this.#setProblem(err instanceof SignInRequired ? 'signin' : 'offline');
          this.#scheduleRetry(); // after a sign-in in another tab the next try succeeds
          return;
        }
        this.ops.shift();
        this.attempt = 0;
        this.#save();
        this.#setProblem(null);
      }
      this.#setProblem(null);
    } finally {
      this.running = false;
    }
  }

  #scheduleRetry() {
    if (this.timer) return;
    const wait = this.retryMs[Math.min(this.attempt, this.retryMs.length - 1)];
    this.attempt += 1;
    this.timer = setTimeout(() => {
      this.timer = null;
      this.flush();
    }, wait);
    this.timer.unref?.();
  }
}
