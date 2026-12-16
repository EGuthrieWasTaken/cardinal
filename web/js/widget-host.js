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

const NAME = /^[a-z0-9]+(-[a-z0-9]+)*$/;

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

/**
 * Mount a card's widget. Resolves to `{ destroy }`. On failure, shows a short
 * message in place and reports the error; the rest of the card still works.
 */
export async function mountWidget(element, widget, { onReadout, onError, base } = {}) {
  let handle = null;
  let destroyed = false;
  try {
    const mod = await loadWidget(widget.name, base);
    if (destroyed) return { destroy() {} };
    const params = withDefaults(mod.schema, widget.params ?? {});
    handle = mod.mount(element, params, (readout) => onReadout?.(readout));
  } catch (err) {
    element.textContent = '';
    const p = document.createElement('p');
    p.className = 'widget-error';
    p.textContent = `This interactive part could not load (${widget.name}).`;
    element.append(p);
    onError?.(err);
  }
  return {
    destroy() {
      destroyed = true;
      try { handle?.destroy?.(); } catch { /* ignore */ }
      element.textContent = '';
    },
  };
}
