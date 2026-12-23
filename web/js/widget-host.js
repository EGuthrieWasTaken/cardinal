// Widget host: loads a widget module, mounts it in an element and reports its
// readout.
//
// Contract. A widget module (`widgets/<name>.js`) exports:
//   name    the widget's name (the file name without `.js`)
//   schema  the JSON Schema of its parameters (`widgets/<name>.schema.json`)
//   mount(element, params, onReadout) -> { destroy() }
// `onReadout` receives a flat object of named numbers and strings, and is
// called whenever the widget's state changes (and once on mount). A try-it
// target is a predicate over those names; see targets.js.
// Widgets load nothing from other origins and keep no state beyond their
// readout.
//
// A card may also name a custom widget, `custom:<course>/<name>`. Its code comes from the
// server (`api/widgets/<course>/<name>`) and runs in a sandboxed frame instead of the page:
// see widget-sandbox.js. It is mounted through the same call and reports readouts the same way.
// Once such a widget is promoted into the library, a row in `aliases.json` makes the same card
// mount the library widget instead (see `loadAliases`), with no edit to the card.

import { call } from './api.js';
import { mountSandboxed } from './widget-sandbox.js';

const NAME = /^[a-z0-9]+(-[a-z0-9]+)*$/;
const CUSTOM = /^custom:([a-z0-9]+(?:-[a-z0-9]+)*)\/([a-z0-9]+(?:-[a-z0-9]+)*)$/;

/** Fill in schema defaults for parameters the card left out. */
export function withDefaults(schema, params = {}) {
  const out = { ...params };
  for (const [key, def] of Object.entries(schema?.properties ?? {})) {
    if (!(key in out) && 'default' in def) out[key] = structuredClone(def.default);
  }
  return out;
}

/** Resolve the folder widget modules load from (a same-origin URL). */
export function widgetBase(override) {
  const base = new URL(override ?? '../widgets/', override ? location.href : import.meta.url);
  if (base.origin !== location.origin) throw new Error('widgets must load from the app origin');
  return base;
}

export async function loadWidget(name, base) {
  if (!NAME.test(name)) throw new Error(`bad widget name: ${name}`);
  const folder = base instanceof URL ? base : widgetBase(base);
  const mod = await import(new URL(`${name}.js`, folder).href);
  for (const key of ['name', 'schema', 'mount']) {
    if (!(key in mod)) throw new Error(`widget ${name} does not export ${key}`);
  }
  return mod;
}

const aliases = new Map();

/**
 * The widgets promoted into the library: `custom:<course>/<name>` -> the library widget that replaced it, from the
 * library folder's `aliases.json`. A card that named a custom widget keeps its name, and is mounted as the library
 * widget once a row says so. Anything that is not a well-formed row, a missing file, or a failed fetch means
 * "nothing promoted": the card's widget is then fetched from the server as before.
 */
export async function loadAliases(base) {
  const folder = base instanceof URL ? base : widgetBase(base);
  const known = aliases.get(folder.href);
  if (known) return known;
  let rows = {};
  try {
    const res = await fetch(new URL('aliases.json', folder));
    const body = res.ok ? await res.json() : null;
    if (res.ok || res.status === 404) {
      if (body && typeof body === 'object' && !Array.isArray(body)) {
        rows = Object.fromEntries(Object.entries(body).filter(([name, to]) => CUSTOM.test(name) && typeof to === 'string' && NAME.test(to)));
      }
      aliases.set(folder.href, rows); // an answer is kept for the page's life; a failed fetch is asked again
    }
  } catch { /* offline or unreadable: nothing promoted */ }
  return rows;
}

/** What the server holds for a course's custom widget: its code, parameter schema, readouts and height. */
export function fetchCustomWidget(course, name) {
  return call(`api/widgets/${course}/${name}`);
}

/**
 * Mount a card's widget. Resolves to `{ destroy, setParams, ready }`. On failure, shows a short
 * message in place and reports the error; the rest of the card still works.
 *
 * `onReadout(values)` hears the widget's readout. `onError(err)` hears every failure, and
 * `onViolation({ directive, blocked })` hears what a custom widget's sandbox refused. `fetchWidget`
 * replaces how a custom widget's record is fetched (`(course, name) => record`), and `startTimeout` is
 * how long its code may take to start, in milliseconds.
 */
export async function mountWidget(element, widget, { onReadout, onError, onViolation, base, fetchWidget, startTimeout } = {}) {
  let handle = null;
  let destroyed = false;
  let schema = null;
  const showFailure = () => {
    element.textContent = '';
    const p = document.createElement('p');
    p.className = 'widget-error';
    p.textContent = `This interactive part could not load (${widget.name}).`;
    element.append(p);
  };
  try {
    const custom = CUSTOM.exec(widget.name);
    const promoted = custom ? (await loadAliases(base))[widget.name] : undefined;
    if (custom && !promoted) {
      const record = await (fetchWidget ?? fetchCustomWidget)(custom[1], custom[2]);
      if (destroyed) return { destroy() {}, setParams() {}, ready: Promise.resolve(false) };
      schema = record.params;
      const params = withDefaults(schema, widget.params ?? {});
      handle = await mountSandboxed(element, record, params, {
        onReadout: (readout) => onReadout?.(readout), onError, onViolation, onFailed: showFailure, startTimeout,
      });
    } else {
      const mod = await loadWidget(promoted ?? widget.name, base);
      if (destroyed) return { destroy() {}, setParams() {}, ready: Promise.resolve(false) };
      const params = withDefaults(mod.schema, widget.params ?? {});
      handle = mod.mount(element, params, (readout) => onReadout?.(readout));
    }
  } catch (err) {
    showFailure();
    onError?.(err);
  }
  return {
    ready: handle?.ready ?? Promise.resolve(handle !== null),
    setParams(next) { handle?.setParams?.(withDefaults(schema, next ?? {})); },
    destroy() {
      destroyed = true;
      try { handle?.destroy?.(); } catch { /* ignore */ }
      element.textContent = '';
    },
  };
}
