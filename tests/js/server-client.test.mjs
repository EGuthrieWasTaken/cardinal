import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiError, SignInRequired, Unreachable, call } from '../../web/js/api.js';
import { deviceInfo, deviceLabel } from '../../web/js/device.js';
import { Outbox } from '../../web/js/outbox.js';
import { ServerStore } from '../../web/js/server-store.js';

const memory = () => {
  const m = new Map();
  return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, String(v)), removeItem: (k) => void m.delete(k) };
};

// ---- device labels ----------------------------------------------------------------------------

test('device labels are coarse and carry no versions', () => {
  const cases = [
    ['Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 Chrome/130.0 Mobile Safari/537.36', 'Android phone'],
    ['Mozilla/5.0 (Linux; Android 14; SM-X900) AppleWebKit/537.36 Chrome/130.0 Safari/537.36', 'Android tablet'],
    ['Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15', 'iPhone'],
    ['Mozilla/5.0 (iPad; CPU OS 17_5 like Mac OS X) AppleWebKit/605.1.15', 'iPad'],
    ['Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15', 'Mac desktop'],
    ['Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36', 'Windows desktop'],
    ['Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36', 'Linux desktop'],
    ['Mozilla/5.0 (X11; CrOS x86_64 14541.0.0) AppleWebKit/537.36', 'Chromebook'],
    ['curl/8.0', 'Browser'],
  ];
  for (const [ua, label] of cases) assert.equal(deviceLabel(ua), label, ua);
  assert.equal(deviceLabel('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)', { maxTouchPoints: 5 }), 'iPad', 'iPadOS poses as a Mac');
});

test('the device id is made once and kept', () => {
  const storage = memory();
  const a = deviceInfo({ storage, nav: { userAgent: 'Mozilla/5.0 (Macintosh)' } });
  const b = deviceInfo({ storage, nav: { userAgent: 'Mozilla/5.0 (Macintosh)' } });
  assert.ok(a.id.length >= 16);
  assert.equal(a.id, b.id);
  assert.equal(a.label, 'Mac desktop');
  assert.notEqual(deviceInfo({ storage: memory(), nav: {} }).id, a.id);
});

// ---- the API client -----------------------------------------------------------------------------

const fakeFetch = (response) => async () => (typeof response === 'function' ? response() : response);
const json = (data, init = {}) => new Response(JSON.stringify(data), { status: 200, headers: { 'content-type': 'application/json' }, ...init });
const opts = (f) => ({ fetchImpl: f, base: 'http://x.test/' });

test('a JSON answer is parsed and a 204 is null', async () => {
  assert.deepEqual(await call('api/x', opts(fakeFetch(json({ a: 1 })))), { a: 1 });
  assert.equal(await call('api/x', opts(fakeFetch(new Response(null, { status: 204 })))), null);
});

test('a network failure is Unreachable', async () => {
  await assert.rejects(call('api/x', opts(async () => { throw new TypeError('Failed to fetch'); })), Unreachable);
});

test('a sign-in redirect, a 401 and HTML where JSON was expected are all SignInRequired', async () => {
  const redirect = { type: 'opaqueredirect', status: 0, headers: new Headers(), ok: false };
  await assert.rejects(call('api/x', opts(fakeFetch(redirect))), SignInRequired);
  await assert.rejects(call('api/x', opts(fakeFetch(new Response('no', { status: 401 })))), SignInRequired);
  await assert.rejects(call('api/x', opts(fakeFetch(new Response('no', { status: 403 })))), SignInRequired);
  await assert.rejects(call('api/x', opts(fakeFetch(new Response('<html>sign in</html>', { status: 200, headers: { 'content-type': 'text/html' } })))), SignInRequired);
});

test('other error statuses are ApiError with the status and the server\'s detail', async () => {
  const e = await call('api/x', opts(fakeFetch(json({ detail: 'no such card' }, { status: 404 })))).catch((x) => x);
  assert.ok(e instanceof ApiError);
  assert.equal(e.status, 404);
  assert.equal(e.message, 'no such card');
  const plain = await call('api/x', opts(fakeFetch(new Response('Not Found', { status: 404, headers: { 'content-type': 'text/plain' } })))).catch((x) => x);
  assert.ok(plain instanceof ApiError && plain.status === 404);
});

test('requests do not follow redirects and carry credentials from the same origin', async () => {
  let seen;
  await call('api/x', { ...opts(async (url, init) => { seen = { url: String(url), init }; return json({}); }), method: 'POST', body: { a: 1 } });
  assert.equal(seen.url, 'http://x.test/api/x');
  assert.equal(seen.init.redirect, 'manual');
  assert.equal(seen.init.credentials, 'same-origin');
  assert.equal(seen.init.body, '{"a":1}');
});

// ---- the outbox -----------------------------------------------------------------------------------

const tick = () => new Promise((r) => setTimeout(r, 0));

test('writes are sent in order, and the queue empties', async () => {
  const sent = [];
  const box = new Outbox({ send: async (op) => void sent.push(op.body), storage: memory() });
  box.push({ method: 'POST', path: 'a', body: 1 });
  box.push({ method: 'POST', path: 'a', body: 2 });
  box.push({ method: 'POST', path: 'a', body: 3 });
  await tick(); await tick();
  assert.deepEqual(sent, [1, 2, 3]);
  assert.equal(box.pending, 0);
  assert.equal(box.problem, null);
});

test('a waiting write with the same key is replaced, not queued twice', async () => {
  const sent = [];
  let release;
  const gate = new Promise((r) => (release = r));
  const box = new Outbox({ send: async (op) => { await gate; sent.push(op.body); }, storage: memory() });
  box.push({ method: 'PUT', path: 'p', body: 'first', key: 'pos' }); // goes in flight at once
  box.push({ method: 'PUT', path: 'p', body: 'second', key: 'pos' });
  box.push({ method: 'PUT', path: 'p', body: 'third', key: 'pos' });
  release();
  await tick(); await tick(); await tick();
  assert.deepEqual(sent, ['first', 'third']);
});

test('when the server cannot be reached the writes stay queued, and go out on retry', async () => {
  let up = false;
  const sent = [];
  const changes = [];
  const box = new Outbox({
    send: async (op) => { if (!up) throw new Unreachable(); sent.push(op.body); },
    storage: memory(), retryMs: [5], onChange: () => changes.push(box.problem),
  });
  box.push({ method: 'POST', path: 'a', body: 'x' });
  box.push({ method: 'POST', path: 'a', body: 'y' });
  await tick();
  assert.equal(box.problem, 'offline');
  assert.equal(box.pending, 2);
  up = true;
  box.retryNow();
  await new Promise((r) => setTimeout(r, 20));
  assert.deepEqual(sent, ['x', 'y']);
  assert.equal(box.problem, null);
  assert.deepEqual(changes, ['offline', null]);
});

test('an expired sign-in is reported as such and keeps the writes', async () => {
  const box = new Outbox({ send: async () => { throw new SignInRequired(); }, storage: memory(), retryMs: [60000] });
  box.push({ method: 'POST', path: 'a', body: 1 });
  await tick();
  assert.equal(box.problem, 'signin');
  assert.equal(box.pending, 1);
  clearTimeout(box.timer);
});

test('a write the server refuses for good is dropped so it cannot block the rest', async () => {
  const sent = [];
  const box = new Outbox({
    send: async (op) => { if (op.body === 'bad') throw new ApiError(404, 'no such card'); sent.push(op.body); },
    storage: memory(),
  });
  box.push({ method: 'POST', path: 'a', body: 'bad' });
  box.push({ method: 'POST', path: 'a', body: 'good' });
  await tick(); await tick();
  assert.deepEqual(sent, ['good']);
  assert.equal(box.pending, 0);
});

test('unsent writes are kept across a page reload', async () => {
  const storage = memory();
  const first = new Outbox({ send: async () => { throw new Unreachable(); }, storage, retryMs: [60000] });
  first.push({ method: 'POST', path: 'api/attempts', body: { card: 'q-one' } });
  await tick();
  clearTimeout(first.timer);
  const sent = [];
  const reloaded = new Outbox({ send: async (op) => void sent.push(op.body), storage });
  assert.equal(reloaded.pending, 1);
  reloaded.retryNow();
  await tick(); await tick();
  assert.deepEqual(sent, [{ card: 'q-one' }]);
  assert.equal(new Outbox({ send: async () => {}, storage }).pending, 0);
});

// ---- the server-backed store ----------------------------------------------------------------------

function store(state = {}) {
  const sent = [];
  const outbox = new Outbox({ send: async (op) => void sent.push(op), storage: memory() });
  const s = new ServerStore('c', 'l', state, { outbox, device: { id: 'dev', label: 'Mac desktop' } });
  return { s, sent, flush: async () => { await tick(); await tick(); } };
}

test('the server store starts from the server\'s state and answers like the M0 store', () => {
  const { s } = store({ position: 'q2', seen: { a: true }, answers: { q1: { choice: 1, correct: false } }, quiz: { answers: {}, done: true } });
  assert.equal(s.getPosition(), 'q2');
  assert.equal(s.isSeen('a'), true);
  assert.equal(s.getAnswer('q1').choice, 1);
  assert.equal(s.getAnswer('q9'), null);
  assert.equal(s.isQuizDone(), true);
});

test('an answer is shown at once, sent as an attempt, and the first answer counts', async () => {
  const { s, sent, flush } = store();
  assert.equal(s.setAnswer('q1', { kind: 'option', choice: 2, correct: true, misconception: null }), true);
  assert.equal(s.setAnswer('q1', { kind: 'option', choice: 0, correct: false }), false);
  assert.equal(s.getAnswer('q1').choice, 2);
  s.setAnswer('q2', { kind: 'number', raw: '1/4', value: 0.25, correct: false, misconception: 'x' });
  s.setQuizAnswer('q3', { kind: 'option', choice: 1, correct: true });
  await flush();
  assert.deepEqual(sent.map((o) => o.path), ['api/attempts', 'api/attempts', 'api/attempts']);
  assert.deepEqual(sent[0].body, { course: 'c', card: 'q1', mode: 'lesson', answer: { choice: 2 }, correct: true, misconception: null, device: { id: 'dev', label: 'Mac desktop' } });
  assert.deepEqual(sent[1].body.answer, { value: 0.25, raw: '1/4' });
  assert.equal(sent[1].body.misconception, 'x');
  assert.equal(sent[2].body.mode, 'quiz');
});

test('seen and position are sent only when they change', async () => {
  const { s, sent, flush } = store({ seen: { a: true }, position: 'a' });
  s.markSeen('a');
  s.setPosition('a');
  s.markSeen('b');
  s.setPosition('b');
  await flush();
  assert.deepEqual(sent.map((o) => [o.method, o.path.split('/').pop(), o.body]), [['POST', 'seen', { card: 'b' }], ['PUT', 'position', { value: 'b' }]]);
});

test('resets clear the shown answers locally and tell the server which chapter or lesson', async () => {
  const { s, sent, flush } = store({ seen: { a: true, b: true }, answers: { a: { choice: 0, correct: true }, z: { choice: 1, correct: true } }, position: 'a' });
  s.resetChapter('ch-1', ['a', 'b']);
  assert.equal(s.getAnswer('a'), null);
  assert.equal(s.isSeen('b'), false);
  assert.equal(s.getAnswer('z').choice, 1);
  s.resetLesson();
  assert.equal(s.getAnswer('z'), null);
  assert.equal(s.getPosition(), null);
  assert.equal(s.isQuizDone(), false);
  await flush();
  assert.deepEqual(sent.map((o) => o.body.scope), ['chapter', 'lesson']);
  assert.equal(sent[0].body.chapter, 'ch-1');
});
