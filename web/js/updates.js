// Registers the service worker and runs the update flow.
//
// A new version installs in the background and waits. It takes over
//   - on the next launch or reload: at startup, before any lesson is shown, a waiting worker
//     is activated and the page reloads once;
//   - when the learner accepts the "Update ready" notice (updates.apply());
// and never in the middle of a lesson.

const listeners = new Set();
const RELOAD_KEY = 'cardinal:sw-reload';

export const updates = {
  /** True when a newer version is installed and waiting for the learner to accept it. */
  ready: false,
  registration: null,
  onChange(fn) {
    listeners.add(fn);
    return () => listeners.delete(fn);
  },
  /** Take the waiting version now. The page reloads once it is active. */
  apply() {
    swapping = true;
    updates.registration?.waiting?.postMessage({ type: 'SKIP_WAITING' });
  },
};

let swapping = false;
const emit = () => listeners.forEach((fn) => fn());

function recentlyReloaded() {
  try {
    return Date.now() - Number(sessionStorage.getItem(RELOAD_KEY) ?? 0) < 30_000;
  } catch {
    return false;
  }
}

const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Ask the server for a newer worker and wait (up to `ms`) until it has finished installing. */
async function checkNow(reg, ms) {
  await Promise.race([reg.update().catch(() => {}), delay(ms)]);
  const worker = reg.installing;
  if (!worker) return;
  await Promise.race([
    new Promise((resolve) => {
      worker.addEventListener('statechange', () => {
        if (worker.state !== 'installing') resolve();
      });
    }),
    delay(ms),
  ]);
}

/**
 * Register the worker. Resolves when the app can go on starting; if a waiting version was found
 * and activated, the page reloads and this never resolves (nothing should render in between).
 */
export async function startUpdates({ reload = () => location.reload(), timeoutMs = 3000 } = {}) {
  if (!('serviceWorker' in navigator)) return;
  let reg;
  try {
    reg = await navigator.serviceWorker.register('sw.js', { scope: './', updateViaCache: 'none' });
  } catch {
    return; // the page is not a secure context, or the worker could not be installed: run without one
  }
  updates.registration = reg;

  navigator.serviceWorker.addEventListener('controllerchange', () => {
    if (!swapping) return; // the first install claims the page; only a swap we asked for reloads
    swapping = false;
    try { sessionStorage.setItem(RELOAD_KEY, String(Date.now())); } catch { /* ignore */ }
    reload();
  });

  const waiting = (worker) => {
    updates.ready = true;
    emit();
    return worker;
  };
  const watch = (worker) => {
    if (!worker) return;
    const check = () => { if (worker.state === 'installed' && navigator.serviceWorker.controller) waiting(worker); };
    worker.addEventListener('statechange', check);
    check();
  };
  reg.addEventListener('updatefound', () => watch(reg.installing));
  watch(reg.installing);

  // Look for a new version when the app comes back to the front (an installed app can stay open for days).
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') reg.update().catch(() => {});
  });

  // At launch, look for a version deployed while the app was closed, so that this launch (not the
  // next) runs it. The wait is capped: on a slow or absent network the app starts regardless.
  if (navigator.serviceWorker.controller && !recentlyReloaded()) await checkNow(reg, timeoutMs);

  if (reg.waiting && navigator.serviceWorker.controller && !recentlyReloaded()) {
    // Installed during an earlier session: this launch or reload takes it, before a card is shown.
    updates.apply();
    await new Promise((resolve) => setTimeout(resolve, timeoutMs)); // reload() normally ends the page first
    return;
  }
  if (reg.waiting && navigator.serviceWorker.controller) waiting(reg.waiting);
}
