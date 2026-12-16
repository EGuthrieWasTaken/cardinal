// A random device id and a coarse label ("Android phone", "Mac desktop") sent with every
// attempt. They give the learner and agents context ("wrong on the phone, right on the
// laptop"); they are never used for access.

const KEY = 'cardinal:v1:device';

/** A coarse, human label from the user agent. No browser version, no model number. */
export function deviceLabel(ua = '', { maxTouchPoints = 0 } = {}) {
  if (/Android/i.test(ua)) return /Mobile/i.test(ua) ? 'Android phone' : 'Android tablet';
  if (/iPhone|iPod/i.test(ua)) return 'iPhone';
  if (/iPad/i.test(ua)) return 'iPad';
  if (/Macintosh|Mac OS X/i.test(ua)) return maxTouchPoints > 1 ? 'iPad' : 'Mac desktop';
  if (/CrOS/i.test(ua)) return 'Chromebook';
  if (/Windows/i.test(ua)) return 'Windows desktop';
  if (/Linux|X11/i.test(ua)) return 'Linux desktop';
  return 'Browser';
}

function randomId() {
  const c = globalThis.crypto;
  if (c?.randomUUID) return c.randomUUID();
  const bytes = new Uint8Array(16);
  c?.getRandomValues ? c.getRandomValues(bytes) : bytes.forEach((_, i) => (bytes[i] = Math.floor(Math.random() * 256)));
  return Array.from(bytes, (b) => b.toString(16).padStart(2, '0')).join('');
}

let cached = null;

/** `{id, label}`: the id is made on first use and kept in localStorage. */
export function deviceInfo({ storage = globalThis.localStorage, nav = globalThis.navigator } = {}) {
  if (cached && storage === globalThis.localStorage) return cached;
  let id = null;
  try {
    id = storage?.getItem(KEY) || null;
    if (!id) {
      id = randomId();
      storage?.setItem(KEY, id);
    }
  } catch {
    id = id || randomId(); // storage blocked: the id lasts for this page only
  }
  const info = { id, label: deviceLabel(nav?.userAgent ?? '', { maxTouchPoints: nav?.maxTouchPoints ?? 0 }) };
  if (storage === globalThis.localStorage) cached = info;
  return info;
}
