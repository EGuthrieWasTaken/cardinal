// Lesson home and routing. Routes (hash):
//   #/                          the lesson home
//   #/lesson/<course>/<lesson>  a lesson
//   #/file/<encoded url>        a lesson JSON file at a same-origin URL (kept in this browser)
//
// With a cardinal server behind the page, lessons and progress come from its API and one
// progress state is shared by every device. Without one (a static folder, the test pages) the
// lessons come from lessons/index.json and progress stays in this browser (store.js).

import { ApiError, SignInRequired, Unreachable, call } from './api.js';
import { deviceInfo } from './device.js';
import { findM0Progress, offerAnswered, rememberOffer, uploadM0 } from './m0-upload.js';
import { Outbox } from './outbox.js';
import { Player, isQuestion, publishedCards } from './player.js';
import { ServerStore, sendOp } from './server-store.js';
import { Store } from './store.js';
import { startUpdates, updates } from './updates.js';

const root = document.getElementById('app');
const params = new URLSearchParams(location.search);
const TEST = params.get('test') === '1';
const WIDGETS = params.get('widgets') || undefined;
const INDEX_URL = new URL(params.get('index') || 'lessons/index.json', location.href);
const FORCE_STATIC = params.has('index') || params.get('static') === '1';
const enc = encodeURIComponent;

let player = null;
let mode = null; // 'server' | 'static'
let catalog = null; // static mode: [{path, lesson}]
let lessonList = null; // server mode: the rows of GET api/lessons
const outbox = new Outbox({ send: sendOp });

/** "Update ready": shown on the lesson home and in the Contents drawer, never on a card. */
function updateNotice() {
  return h('p', { class: 'notice', role: 'status', 'data-notice': 'update' },
    'An update is ready. ',
    h('button', { id: 'apply-update', onclick: () => updates.apply() }, 'Update now'));
}
const hooks = { notices: () => (updates.ready ? [updateNotice()] : []) };

const h = (tag, attrs = {}, ...kids) => {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') el.className = v;
    else if (k === 'text') el.textContent = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (v != null && v !== false) el.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat()) if (kid != null) el.append(kid);
  return el;
};

async function fetchJson(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${res.status} ${url}`);
  return res.json();
}

/** A link that opens the start page as a top-level navigation, which lets a proxy run its sign-in. */
function signInUrl() {
  const url = new URL('./', location.href);
  url.searchParams.set('signin', String(Date.now()));
  return url.href;
}

// ---- which kind of page this is ------------------------------------------------------------

async function detectMode() {
  if (mode) return mode;
  if (FORCE_STATIC) return (mode = 'static');
  try {
    lessonList = (await call('api/lessons')).lessons;
    return (mode = 'server');
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) return (mode = 'static'); // no server behind this page
    throw err;
  }
}

async function loadCatalog() {
  if (catalog) return catalog;
  const index = await fetchJson(INDEX_URL);
  const base = new URL('./', INDEX_URL);
  catalog = await Promise.all(index.lessons.map(async (path) => ({ path, lesson: await fetchJson(new URL(path, base)) })));
  return catalog;
}

// ---- the lesson home ------------------------------------------------------------------------

/** Rows for the home: `{course: {id, title, code}, lesson: {id, title}, done, total}`. */
async function homeRows() {
  if (mode === 'server') {
    const [{ lessons }, { lessons: progress }] = await Promise.all([call('api/lessons'), call('api/progress')]);
    lessonList = lessons;
    const byKey = new Map(progress.map((p) => [`${p.course}/${p.lesson}`, p.summary.lesson]));
    return lessons.map((l) => {
      const s = byKey.get(`${l.course}/${l.lesson}`) ?? { done: 0, published: 0 };
      return {
        course: { id: l.course, title: l.course_title, code: l.course_code },
        lesson: { id: l.lesson, title: l.title },
        done: s.done,
        total: s.published,
      };
    });
  }
  return (await loadCatalog()).map(({ lesson }) => {
    const store = new Store(lesson.course.id, lesson.id);
    const { cards } = publishedCards(lesson);
    const done = cards.filter(({ card }) => (isQuestion(card) ? store.getAnswer(card.id) : store.isSeen(card.id))).length;
    return { course: lesson.course, lesson, done, total: cards.length };
  });
}

function setTitle(t) { document.title = t ? `${t} · Cardinal` : 'Cardinal'; }

/** Offer once to upload progress this browser kept before the server existed. */
function m0Offer(rows, rerender) {
  if (mode !== 'server' || offerAnswered()) return null;
  const found = findM0Progress(rows.map((r) => ({ course: r.course.id, lesson: r.lesson.id })));
  if (!found.length) return null;
  const msg = h('p', { text: `This browser holds progress from before Cardinal had a server, for ${found.length} lesson${found.length === 1 ? '' : 's'}. Upload it so every device shows it?` });
  const status = h('p', { class: 'tagline', role: 'status' });
  const box = h('section', { class: 'notice offer', id: 'm0-offer' }, msg,
    h('div', { class: 'row' },
      h('button', {
        id: 'm0-upload',
        onclick: async (e) => {
          e.target.disabled = true;
          try {
            await uploadM0(found, deviceInfo());
            rememberOffer('uploaded');
            rerender();
          } catch (err) {
            e.target.disabled = false;
            status.textContent = err instanceof SignInRequired ? 'Your sign-in has expired; sign in again and retry.' : 'Could not upload just now. Try again in a moment.';
          }
        },
      }, 'Upload it'),
      h('button', { id: 'm0-decline', onclick: () => { rememberOffer('declined'); box.remove(); } }, 'No thanks')),
    status);
  return box;
}

async function showHome() {
  player?.destroy();
  player = null;
  setTitle('');
  root.replaceChildren(h('main', { class: 'home' }, h('p', { class: 'tagline', text: 'Loading…' })));
  let rows;
  try {
    await detectMode();
    rows = await homeRows();
  } catch (err) {
    if (err instanceof Unreachable || err instanceof SignInRequired) return showProblem(err);
    root.replaceChildren(h('main', { class: 'home' }, h('h1', { text: 'Cardinal' }), h('p', { text: 'No lessons found.' }), h('p', { class: 'tagline', text: String(err.message) })));
    return;
  }
  const byCourse = new Map();
  for (const row of rows) {
    if (!byCourse.has(row.course.id)) byCourse.set(row.course.id, { course: row.course, rows: [] });
    byCourse.get(row.course.id).rows.push(row);
  }
  const main = h('main', { class: 'home' }, h('h1', { text: 'Cardinal' }));
  const offer = m0Offer(rows, () => { showHome(); });
  if (offer) main.append(offer);
  for (const n of hooks.notices()) main.append(n);
  if (!rows.length) {
    main.append(h('p', { class: 'tagline', text: mode === 'server' ? 'No lessons yet. Import some with `cardinal import <folder>`.' : 'No lessons found.' }));
  }
  for (const { course, rows: lessons } of byCourse.values()) {
    const sec = h('section', { class: 'course', 'data-course': course.id },
      h('h2', {}, course.title, course.code ? h('small', { text: ` ${course.code}` }) : null));
    for (const { lesson, done, total } of lessons) {
      const pct = total ? Math.round((100 * done) / total) : 0;
      sec.append(h('a', { class: 'lesson-link', href: `#/lesson/${course.id}/${lesson.id}`, 'data-lesson': lesson.id },
        h('span', { class: 'lt', text: lesson.title }),
        h('small', { text: total ? `${done} of ${total} done` : 'nothing published yet' }),
        h('span', { class: 'prog' }, h('i', { style: `width:${pct}%` }))));
    }
    main.append(sec);
  }
  root.replaceChildren(main);
}

// ---- when the server cannot be used -------------------------------------------------------------

/** Plain statements for the two ways the server can be out of reach. */
function showProblem(err) {
  player?.destroy();
  player = null;
  setTitle('');
  if (err instanceof SignInRequired) {
    root.replaceChildren(h('main', { class: 'home', 'data-state': 'signin' },
      h('h1', { text: 'Sign in again' }),
      h('p', { text: 'Your sign-in has expired, so Cardinal cannot load your lessons. Nothing is lost; your progress is saved on the server.' }),
      h('p', {}, h('a', { id: 'signin', class: 'button', href: signInUrl(), text: 'Sign in again' }))));
    return;
  }
  root.replaceChildren(h('main', { class: 'home', 'data-state': 'unreachable' },
    h('h1', { text: 'Cannot reach the cardinal server' }),
    h('p', { text: 'Check that it is running and that this device is online. Your progress is saved on the server, so nothing is lost.' }),
    h('p', {}, h('button', { id: 'retry', onclick: () => route() }, 'Try again'))));
}

// ---- a lesson ----------------------------------------------------------------------------------

async function openLesson(lesson, store, extra = {}) {
  player?.destroy();
  setTitle(lesson.title);
  player = new Player(root, lesson, {
    store,
    widgetBase: WIDGETS,
    onHome: () => { location.hash = '#/'; },
    notices: hooks.notices,
    signInUrl: signInUrl(),
    ...extra,
  });
  if (TEST) window.__cardinal.player = player;
}

const SERVER_NOTE = 'Your place and answers are saved on the server, so any device picks up where you stopped.';

async function route() {
  const hash = location.hash.replace(/^#/, '') || '/';
  let m;
  try {
    await detectMode();
    if ((m = /^\/lesson\/([^/]+)\/([^/]+)$/.exec(hash))) {
      if (mode === 'server') {
        const [course, id] = [decodeURIComponent(m[1]), decodeURIComponent(m[2])];
        const [lesson, store] = await Promise.all([
          call(`api/lessons/${enc(course)}/${enc(id)}`),
          ServerStore.open(course, id, { outbox, device: deviceInfo() }),
        ]);
        return await openLesson(lesson, store, { saveNote: SERVER_NOTE });
      }
      const items = await loadCatalog();
      const it = items.find((x) => x.lesson.course.id === m[1] && x.lesson.id === m[2]);
      if (!it) throw new Error('That lesson was not found.');
      return await openLesson(it.lesson, new Store(it.lesson.course.id, it.lesson.id));
    }
    if ((m = /^\/file\/(.+)$/.exec(hash))) {
      const url = new URL(decodeURIComponent(m[1]), location.href);
      if (url.origin !== location.origin) throw new Error('Lessons must come from this site.');
      const lesson = await fetchJson(url);
      return await openLesson(lesson, new Store(lesson.course.id, lesson.id));
    }
    return await showHome();
  } catch (err) {
    if (err instanceof Unreachable || err instanceof SignInRequired) return showProblem(err);
    player?.destroy();
    player = null;
    const missing = err instanceof ApiError && err.status === 404;
    root.replaceChildren(h('main', { class: 'home' }, h('h1', { text: 'Something went wrong' }),
      h('p', { text: missing ? 'That lesson was not found.' : String(err.message) }),
      h('p', {}, h('a', { href: '#/', text: 'Back to all lessons' }))));
  }
}

if (TEST) {
  window.__cardinal = {
    player: null,
    errors: [],
    outbox,
    updates,
    get mode() { return mode; },
    walk: async () => (await import('./walkthrough.js')).walkAll(window.__cardinal.player),
  };
  window.addEventListener('error', (e) => window.__cardinal.errors.push(String(e.message)));
  window.addEventListener('unhandledrejection', (e) => window.__cardinal.errors.push(String(e.reason?.message ?? e.reason)));
}
window.addEventListener('hashchange', route);

// An update that arrives while the lesson home is showing appears there; mid-lesson it waits in the drawer.
updates.onChange(() => {
  const home = document.querySelector('main.home .lesson-link') && document.querySelector('main.home');
  if (home && !home.querySelector('[data-notice="update"]')) home.querySelector('h1')?.after(...hooks.notices());
});

/** Start up. The service worker is only used when a cardinal server is behind the page. */
async function boot() {
  try {
    await detectMode();
    if (mode === 'server' && 'serviceWorker' in navigator && (!TEST || params.get('sw') === '1')) await startUpdates();
  } catch {
    /* route() shows the unreachable or sign-in state */
  }
  route();
}
boot();
