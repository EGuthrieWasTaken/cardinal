// Cardinal's service worker. It keeps the app shell (the player's code, styles, fonts and math
// renderer) in a cache named for the app version, so the installed app starts without fetching
// its own code, and it says nothing about content: lessons and progress always go to the server.
//
// The server serves this file with the two placeholders below filled in: a version that changes
// whenever any shell file changes, and the list of shell files. Because the file's bytes change
// with each version, the browser installs the new worker in the background. It then WAITS: it
// takes over on the next launch or reload, or when the learner accepts the "Update ready"
// notice (the page sends SKIP_WAITING). It never swaps code in the middle of a lesson.

const VERSION = '__CARDINAL_VERSION__';
const SHELL = ['__CARDINAL_SHELL__'];

const PREFIX = 'cardinal-shell-';
const CACHE = PREFIX + VERSION;
const SCOPE = new URL(self.registration.scope);

const urlOf = (path) => new URL(path, SCOPE).href;

self.addEventListener('install', (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE);
      // `reload` skips the HTTP cache, so the shell is exactly this version's files. The
      // requests carry the page's cookies, which an access proxy needs. If any file cannot be
      // fetched (a proxy sign-in redirect, the server down) the install fails and the old
      // version keeps running.
      await cache.addAll(SHELL.map((path) => new Request(urlOf(path), { cache: 'reload' })));
    })(),
  );
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    (async () => {
      for (const name of await caches.keys()) {
        if (name.startsWith(PREFIX) && name !== CACHE) await caches.delete(name);
      }
      await self.clients.claim();
    })(),
  );
});

self.addEventListener('message', (event) => {
  if (event.data && event.data.type === 'SKIP_WAITING') self.skipWaiting();
});

// What the worker never answers from the cache: the API, health check and pairing page, the
// worker itself, and the "Sign in again" link (it must reach the access proxy).
const NETWORK_ONLY = /^(api\/|healthz$|pair$|sw\.js$)/;

self.addEventListener('fetch', (event) => {
  const request = event.request;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin !== SCOPE.origin || !url.pathname.startsWith(SCOPE.pathname)) return;
  if (url.searchParams.has('signin')) return;
  const path = url.pathname.slice(SCOPE.pathname.length);
  if (NETWORK_ONLY.test(path)) return;
  if (request.mode === 'navigate') {
    // The start page, whatever its query or hash. Any other page is the server's to answer.
    if (path === '' || path === 'index.html') event.respondWith(fromShell('index.html', request));
    return;
  }
  event.respondWith(fromShell(path, request));
});

async function fromShell(path, request) {
  const cache = await caches.open(CACHE);
  const hit = await cache.match(urlOf(path));
  return hit || fetch(request);
}
