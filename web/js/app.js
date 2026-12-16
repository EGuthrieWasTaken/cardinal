// Lesson home and routing. Routes (hash):
//   #/                          the lesson home
//   #/lesson/<course>/<lesson>  a lesson listed in lessons/index.json
//   #/file/<encoded url>        a lesson JSON file at a same-origin URL

import { Player, publishedCards, isQuestion } from './player.js';
import { Store } from './store.js';

const root = document.getElementById('app');
const params = new URLSearchParams(location.search);
const TEST = params.get('test') === '1';
const WIDGETS = params.get('widgets') || undefined;
const INDEX_URL = new URL(params.get('index') || 'lessons/index.json', location.href);

let player = null;
let catalog = null; // [{path, lesson}]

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

async function loadCatalog() {
  if (catalog) return catalog;
  const index = await fetchJson(INDEX_URL);
  const base = new URL('./', INDEX_URL);
  catalog = await Promise.all(index.lessons.map(async (path) => ({ path, lesson: await fetchJson(new URL(path, base)) })));
  return catalog;
}

function progressOf(lesson) {
  const store = new Store(lesson.course.id, lesson.id);
  const { cards } = publishedCards(lesson);
  const done = cards.filter(({ card }) => (isQuestion(card) ? store.getAnswer(card.id) : store.isSeen(card.id))).length;
  return { done, total: cards.length };
}

function setTitle(t) { document.title = t ? `${t} · Cardinal` : 'Cardinal'; }

async function showHome() {
  player?.destroy();
  player = null;
  setTitle('');
  root.replaceChildren(h('main', { class: 'home' }, h('p', { class: 'tagline', text: 'Loading…' })));
  let items;
  try {
    items = await loadCatalog();
  } catch (err) {
    root.replaceChildren(h('main', { class: 'home' }, h('h1', { text: 'Cardinal' }), h('p', { text: 'No lessons found.' }), h('p', { class: 'tagline', text: String(err.message) })));
    return;
  }
  const byCourse = new Map();
  for (const it of items) {
    const key = it.lesson.course.id;
    if (!byCourse.has(key)) byCourse.set(key, { course: it.lesson.course, lessons: [] });
    byCourse.get(key).lessons.push(it.lesson);
  }
  const main = h('main', { class: 'home' }, h('h1', { text: 'Cardinal' }));
  for (const { course, lessons } of byCourse.values()) {
    const sec = h('section', { class: 'course', 'data-course': course.id },
      h('h2', {}, course.title, course.code ? h('small', { text: ` ${course.code}` }) : null));
    for (const lesson of lessons) {
      const { done, total } = progressOf(lesson);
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

async function openLesson(lesson) {
  player?.destroy();
  setTitle(lesson.title);
  player = new Player(root, lesson, {
    store: new Store(lesson.course.id, lesson.id),
    widgetBase: WIDGETS,
    onHome: () => { location.hash = '#/'; },
  });
  if (TEST) window.__cardinal.player = player;
}

async function route() {
  const hash = location.hash.replace(/^#/, '') || '/';
  let m;
  try {
    if ((m = /^\/lesson\/([^/]+)\/([^/]+)$/.exec(hash))) {
      const items = await loadCatalog();
      const it = items.find((x) => x.lesson.course.id === m[1] && x.lesson.id === m[2]);
      if (!it) throw new Error('That lesson was not found.');
      return await openLesson(it.lesson);
    }
    if ((m = /^\/file\/(.+)$/.exec(hash))) {
      const url = new URL(decodeURIComponent(m[1]), location.href);
      if (url.origin !== location.origin) throw new Error('Lessons must come from this site.');
      return await openLesson(await fetchJson(url));
    }
    return await showHome();
  } catch (err) {
    player?.destroy();
    player = null;
    root.replaceChildren(h('main', { class: 'home' }, h('h1', { text: 'Something went wrong' }), h('p', { text: String(err.message) }), h('p', {}, h('a', { href: '#/', text: 'Back to all lessons' }))));
  }
}

if (TEST) {
  window.__cardinal = { player: null, errors: [], walk: async () => (await import('./walkthrough.js')).walkAll(window.__cardinal.player) };
  window.addEventListener('error', (e) => window.__cardinal.errors.push(String(e.message)));
  window.addEventListener('unhandledrejection', (e) => window.__cardinal.errors.push(String(e.reason?.message ?? e.reason)));
}
window.addEventListener('hashchange', route);
route();
