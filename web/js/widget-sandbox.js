// Sandboxed custom widgets.
//
// A custom widget is code an agent wrote for one course, so it is never run in the app's own page.
// It runs in an <iframe sandbox="allow-scripts"> with no `allow-same-origin`, so the frame has an
// opaque origin: it cannot read the app's cookies, storage or page, and the app cannot be reached
// through `parent`. Its document carries a Content-Security-Policy of
//   default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'
// so it cannot fetch, open a socket, load an image, script or frame, or evaluate strings as code.
// Sandboxing without `allow-top-navigation`, `allow-popups` and `allow-forms` also keeps it from
// taking over the app's page, opening a window or submitting a form. Nothing can stop a script
// pointing its own frame at an address and the browser asking for it; what the app guarantees is
// that the frame then shows nothing of it (the `csp` attribute makes Chromium refuse the page),
// that the frame is removed, and that the attempt is reported.
//
// The frame and the app exchange two kinds of message and nothing else:
//   app → frame   { type: 'params', params }      the card's parameters, sent once the frame is
//                                                  ready and again when they change
//   frame → app   { type: 'ready' }                the widget's code ran
//                 { type: 'readout', values }      named numbers and strings; the app keeps only
//                                                  the names the widget declared, with finite
//                                                  numbers and short strings as values
//                 { type: 'error', phase, message } the code threw (`phase` is 'start' or 'run')
//                 { type: 'violation', directive, blocked }  the sandbox refused something
// The app checks every message came from this widget's own frame.
//
// What the widget's code can use, as globals in its frame:
//   root          the element to draw in
//   onParams(fn)  fn(params) now and whenever the parameters change
//   readout(obj)  report values, named as the widget's record declares them
//   stats         the statistics helpers of `widgets/_stats.js`, read-only

/** The widget's own limit on one readout string. */
const MAX_STRING = 200;
/** How long a widget's code may take to start, in milliseconds. */
export const START_TIMEOUT = 8000;
const STATS_URL = new URL('../widgets/_stats.js', import.meta.url);

export const POLICY = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'";

let statsText = null;

/** The source of `stats`: `_stats.js` as a script that sets one frozen global. Fetched once. */
async function statsScript() {
  if (!statsText) {
    statsText = (async () => {
      const res = await fetch(STATS_URL, { credentials: 'same-origin' });
      if (!res.ok) throw new Error(`cannot load the statistics helpers (${res.status})`);
      const source = await res.text();
      const exported = /export\s*\{([^}]*)\}\s*;?/.exec(source);
      if (!exported) throw new Error('the statistics helpers have no export list');
      const names = exported[1].split(',').map((n) => n.trim()).filter(Boolean);
      const body = source.replace(exported[0], '');
      return `window.stats = (() => {\n${body}\nreturn Object.freeze({ ${names.join(', ')} });\n})();`;
    })();
    statsText.catch(() => { statsText = null; });
  }
  return statsText;
}

// The first script of the frame. It runs before the widget's code, and reports to the app.
const BOOTSTRAP = `
(() => {
  'use strict';
  const app = window.parent;
  const send = (message) => app.postMessage(message, '*');
  const heard = [];
  let params;
  let started = false;
  const text = (e) => String((e && e.message) || e || 'error').slice(0, 300);
  window.addEventListener('error', (e) => {
    send({ type: 'error', phase: started ? 'run' : 'start', message: text(e.error || e.message) });
    e.preventDefault();
  });
  window.addEventListener('unhandledrejection', (e) => {
    send({ type: 'error', phase: started ? 'run' : 'start', message: text(e.reason) });
    e.preventDefault();
  });
  window.addEventListener('securitypolicyviolation', (e) => {
    send({ type: 'violation', directive: String(e.violatedDirective), blocked: String(e.blockedURI).slice(0, 200) });
  });
  window.addEventListener('message', (e) => {
    const m = e.data;
    if (e.source !== app || !m || m.type !== 'params') return;
    params = m.params;
    for (const fn of heard.slice()) fn(params);
  });
  window.root = document.getElementById('root');
  window.onParams = (fn) => {
    if (typeof fn !== 'function') throw new TypeError('onParams needs a function');
    heard.push(fn);
    if (params !== undefined) fn(params);
  };
  window.readout = (values) => send({ type: 'readout', values });
  window.addEventListener('load', () => {
    started = true;
    send({ type: 'ready' });
  });
})();
`;

const PAGE_STYLE = 'html,body{margin:0;padding:0}body{font:15px/1.4 system-ui,sans-serif;color:CanvasText;background:transparent}'
  + '#root{box-sizing:border-box;width:100%;min-height:100vh}';

/** Make `code` safe to put in a <script> element: it must not be able to close it or open a comment. */
export function inScript(code) {
  return code.replace(/<\/(script)/gi, '<\\/$1').replace(/<!--/g, '<\\!--');
}

/** The frame's document. */
export function frameDocument({ code, stats }) {
  return `<!doctype html>
<html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="${POLICY}">
<style>${PAGE_STYLE}</style>
</head><body><div id="root"></div>
<script>${BOOTSTRAP}</script>
<script>${stats}</script>
<script>${inScript(code)}</script>
</body></html>`;
}

/**
 * The readout the app accepts from a frame: only the names the widget declared, only finite numbers
 * and short strings as values. Null when nothing is left.
 */
export function cleanReadout(values, declared) {
  if (values === null || typeof values !== 'object' || Array.isArray(values)) return null;
  const out = {};
  for (const name of declared) {
    const v = Object.hasOwn(values, name) ? values[name] : undefined;
    if (typeof v === 'number' ? Number.isFinite(v) : typeof v === 'string' && v.length <= MAX_STRING) out[name] = v;
  }
  return Object.keys(out).length ? out : null;
}

/**
 * Run a widget record in a sandboxed frame inside `element`. `record` is what the server gives
 * (`code`, `readouts`, `height`, `title`); `params` are the card's parameters with defaults filled.
 * Resolves to `{ destroy, setParams, ready }`; `ready` resolves true once the widget's code ran, or
 * false when it could not start (the frame is then replaced by `onFailed`).
 */
export async function mountSandboxed(
  element, record, params, { onReadout, onError, onViolation, onFailed, startTimeout = START_TIMEOUT } = {},
) {
  const stats = await statsScript();
  const declared = (record.readouts ?? []).map((r) => r.name);
  const frame = document.createElement('iframe');
  frame.setAttribute('sandbox', 'allow-scripts');
  frame.setAttribute('referrerpolicy', 'no-referrer');
  frame.setAttribute('csp', POLICY); // Chromium: whatever the frame is sent to must carry this policy or is refused
  frame.className = 'widget-frame';
  frame.title = record.title ?? 'Interactive';
  frame.style.cssText = `display:block;width:100%;border:0;height:${Number(record.height) || 360}px`;
  frame.srcdoc = frameDocument({ code: record.code, stats });

  let alive = true;
  let loads = 0;
  let timer;
  let settle;
  const ready = new Promise((resolve) => { settle = resolve; });
  let current = params;
  const post = (message) => frame.contentWindow?.postMessage(message, '*');

  const leave = () => {
    alive = false;
    clearTimeout(timer);
    window.removeEventListener('message', onMessage);
    frame.remove();
    settle(false);
  };
  const fail = (err) => {
    leave();
    onFailed?.(err);
  };

  function onMessage(event) {
    if (!alive || event.source !== frame.contentWindow) return;
    const m = event.data ?? {};
    if (m.type === 'ready') {
      clearTimeout(timer);
      post({ type: 'params', params: current });
      settle(true);
    } else if (m.type === 'readout') {
      const clean = cleanReadout(m.values, declared);
      if (clean) onReadout?.(clean);
    } else if (m.type === 'error') {
      const err = new Error(String(m.message ?? 'the widget failed').slice(0, 300));
      onError?.(err);
      if (m.phase === 'start') fail(err);
    } else if (m.type === 'violation') {
      onViolation?.({ directive: String(m.directive ?? '').slice(0, 60), blocked: String(m.blocked ?? '').slice(0, 200) });
    }
  }

  // A second document load is the frame having gone to another address.
  frame.addEventListener('load', () => {
    loads += 1;
    if (alive && loads > 1) {
      onViolation?.({ directive: 'navigate', blocked: 'the frame left its page' });
      fail(new Error('the widget left its frame'));
    }
  });

  window.addEventListener('message', onMessage);
  element.append(frame);
  // Code that never finishes starting (a loop, or a frame sent elsewhere before it loaded) never says so.
  timer = setTimeout(() => {
    if (!alive) return;
    const err = new Error(`the widget did not start within ${Math.round(startTimeout / 1000) || 1} s`);
    onError?.(err);
    fail(err);
  }, startTimeout);

  return {
    ready,
    setParams(next) {
      current = next;
      if (alive) post({ type: 'params', params: next });
    },
    destroy() {
      leave();
    },
  };
}
