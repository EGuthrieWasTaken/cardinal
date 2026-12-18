// Shared helpers for the widgets: the statistics helpers (from `_stats.js`, re-exported here),
// a few plot helpers and the keyboard-drag helper. Ported from the statistics prototype's
// shared library; the code is the prototype's, only exported.
import katex from '../vendor/katex/katex.mjs';
import { scanTex } from '../js/text.js';
import { fmt, range, ticks, lg, lC, erf, Phi, gammp, bcf, ibeta, rn, pois, tcdf, fcdf, inv, tq, fq, rng, gauss, solve, ols } from './_stats.js';

export const R = String.raw;

/** Render the TeX in `\( \)` and `\[ \]` found in the text of `el` and its children. */
export const tex = (el) => {
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const node of nodes) {
    const text = node.nodeValue;
    const spans = scanTex(text);
    if (!spans.length) continue;
    const frag = document.createDocumentFragment();
    let at = 0;
    for (const s of spans) {
      if (s.start > at) frag.append(text.slice(at, s.start));
      const span = document.createElement('span');
      try {
        span.innerHTML = katex.renderToString(s.content, { displayMode: s.display, throwOnError: false });
      } catch {
        span.textContent = text.slice(s.start, s.end);
      }
      frag.append(span);
      at = s.end;
    }
    if (at < text.length) frag.append(text.slice(at));
    node.replaceWith(frag);
  }
};

/** Keep numbers that are finite and strings; widgets report these as their readout. */
export const readoutOf = (obj) => {
  const out = {};
  for (const [k, v] of Object.entries(obj)) {
    if (typeof v === 'number' ? Number.isFinite(v) : typeof v === 'string') out[k] = v;
  }
  return out;
};

/**
 * Make a plot element operable from the keyboard: focusable, announced as `role`,
 * and its arrow keys (Shift or Page Up/Down for ten steps) call `move(dx, dy)`.
 * `data-keys` keeps the card-to-card arrow keys out of the way while it has focus.
 */
export const keyDrag = (node, label, move, role = 'slider') => {
  node.setAttribute('tabindex', '0');
  node.setAttribute('role', role);
  node.setAttribute('aria-label', label);
  node.setAttribute('data-keys', '');
  node.addEventListener('keydown', (e) => {
    const big = e.shiftKey ? 10 : 1;
    const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1],
               PageUp: [0, 10], PageDown: [0, -10] }[e.key];
    if (!d) return;
    e.preventDefault();
    move(d[0] * (d[0] ? big : 1), d[1] * (Math.abs(d[1]) === 10 ? 1 : big));
  });
};

const L=40,Rm=14;

/* ---------- plot helpers ---------- */
const isDark=()=>{const t=document.documentElement.dataset.theme;return t==='dark'||(t!=='light'&&matchMedia('(prefers-color-scheme: dark)').matches)};
const axisX=(W,X,lo,hi,y,n)=>`<line class="ax" x1="${L}" x2="${W-Rm}" y1="${y}" y2="${y}"/>`+ticks(lo,hi,n).map(t=>`<text x="${X(t)}" y="${y+16}" text-anchor="middle">${fmt(t,2)}</text>`).join('');
const gridY=(W,Y,lo,hi,n)=>ticks(lo,hi,n).map(v=>`<line class="grid" x1="${L}" x2="${W-Rm}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${L-6}" y="${Y(v)+4}" text-anchor="end">${fmt(v,2)}</text>`).join('');
const barsH=rows=>{const mx=Math.max(...rows.map(r=>r[1]))||1;return `<div style="display:grid;gap:6px;margin:8px 0">`+rows.map(r=>`<div style="display:grid;grid-template-columns:130px minmax(0,1fr) 56px;gap:8px;align-items:center;font-size:14px"><span>${r[0]}</span><i style="display:block;height:14px;border-radius:4px;width:${Math.max(0,r[1])/mx*100}%;background:${r[2]}"></i><b>${fmt(r[1],3)}</b></div>`).join('')+`</div>`};

export { fmt, range, ticks, L, Rm, lg, lC, erf, Phi, gammp, bcf, ibeta, isDark, axisX, gridY, barsH, rn, pois,
         tcdf, fcdf, inv, tq, fq, rng, gauss, solve, ols };