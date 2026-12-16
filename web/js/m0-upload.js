// One-time hand-over of the progress M0 kept in this browser (store.js) to the server.
// The learner is asked once; either answer is remembered, so the offer never comes back.

import { call } from './api.js';
import { storeKey } from './store.js';

export const OFFER_KEY = 'cardinal:v1:m0-offer'; // absent, 'uploaded' or 'declined'

const size = (o) => Object.keys(o ?? {}).length;

function hasProgress(d) {
  return !!d && d.v === 1 && (size(d.answers) || size(d.seen) || size(d.quiz?.answers) || d.position || d.quiz?.done);
}

export function offerAnswered(storage = globalThis.localStorage) {
  try {
    return !!storage.getItem(OFFER_KEY);
  } catch {
    return true; // storage blocked: there cannot be any M0 progress to offer either
  }
}

export function rememberOffer(answer, storage = globalThis.localStorage) {
  try {
    storage.setItem(OFFER_KEY, answer);
  } catch {
    /* blocked storage: the offer may repeat, which is harmless */
  }
}

/** M0 progress found in this browser for lessons the server has: `[{course, lesson, data}]`. */
export function findM0Progress(lessons, storage = globalThis.localStorage) {
  const found = [];
  for (const { course, lesson } of lessons) {
    try {
      const raw = storage.getItem(storeKey(course, lesson));
      const data = raw ? JSON.parse(raw) : null;
      if (hasProgress(data)) found.push({ course, lesson, data });
    } catch {
      /* unreadable entry: skip it */
    }
  }
  return found;
}

/** Upload each lesson's M0 progress, labelled with this device. Returns the summed counts. */
export async function uploadM0(found, device) {
  const total = { attempts: 0, seen: 0, skipped: 0 };
  for (const { course, lesson, data } of found) {
    const counts = await call(`api/progress/${encodeURIComponent(course)}/${encodeURIComponent(lesson)}/upload`, {
      method: 'POST',
      body: { data, device },
    });
    for (const k of Object.keys(total)) total[k] += counts[k] ?? 0;
  }
  return total;
}
