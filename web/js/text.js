// Card text: a small Markdown subset with TeX between \( \) and \[ \].
// A TeX expression that fails to render shows its source in place; the rest
// of the card still works.

import katex from '../vendor/katex/katex.mjs';

const CLOSER = { '(': ')', '[': ']' };

/** Find TeX expressions. `\\` is an escaped backslash. Mirrors the validator's scanner. */
export function scanTex(text) {
  const spans = [];
  let i = 0;
  const n = text.length;
  while (i < n) {
    if (text[i] !== '\\' || i + 1 >= n) { i++; continue; }
    const nxt = text[i + 1];
    if (nxt === '\\') { i += 2; continue; }
    if (nxt === '(' || nxt === '[') {
      const closer = CLOSER[nxt];
      let j = i + 2;
      let end = -1;
      while (j < n) {
        if (text[j] === '\\' && j + 1 < n) {
          if (text[j + 1] === closer) { end = j; break; }
          j += 2;
          continue;
        }
        j++;
      }
      if (end < 0) { i += 2; continue; }
      spans.push({ start: i, end: end + 2, display: nxt === '[', content: text.slice(i + 2, end) });
      i = end + 2;
      continue;
    }
    i += /[A-Za-z]/.test(nxt) ? 1 : 2;
  }
  return spans;
}

export function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

const OPEN = '';
const CLOSE = '';

function renderMath(span, source, report) {
  try {
    return katex.renderToString(span.content, {
      displayMode: span.display,
      throwOnError: true,
      strict: 'ignore',
      trust: false,
    });
  } catch (err) {
    report?.({ source, message: String(err?.message ?? err) });
    return `<span class="tex-error" title="${escapeHtml(String(err?.message ?? err))}">${escapeHtml(source)}</span>`;
  }
}

const STAR = '\ue002'; // a literal asterisk (written \*) while emphasis is matched

function inline(s) {
  return s
    .replace(/\\\*/g, STAR)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/(^|[^*])\*([^*\s][^*]*)\*(?!\*)/g, '$1<em>$2</em>')
    .replace(new RegExp(STAR, 'g'), '*');
}

// A line that ends in one backslash breaks the line (the placeholders hold all TeX, so none is TeX's).
const hardBreak = (t) => (/(^|[^\\])\\$/.test(t) ? `${t.slice(0, -1)}<br>` : t);

/** Markdown blocks over text that already has TeX replaced by placeholders and HTML escaped. */
function blocks(text) {
  const lines = text.split('\n');
  const out = [];
  let para = [];
  let list = null; // {tag, items}
  let quote = [];
  let fence = null;
  let table = []; // pipe-table rows, as written

  const flushPara = () => { if (para.length) { out.push(`<p>${inline(para.join(' '))}</p>`); para = []; } };
  const flushList = () => { if (list) { out.push(`<${list.tag}>${list.items.map((x) => `<li>${inline(x)}</li>`).join('')}</${list.tag}>`); list = null; } };
  const flushQuote = () => { if (quote.length) { out.push(`<div class="eg">${blocks(quote.join('\n'))}</div>`); quote = []; } };
  const flushTable = () => {
    if (!table.length) return;
    // A cell may hold a literal pipe, written \|.
    const cells = (row) => row.replace(/^\||(?<!\\)\|$/g, '').split(/(?<!\\)\|/).map((c) => c.replace(/\\\|/g, '|').trim());
    const sep = table.length >= 2 ? cells(table[1]) : null;
    if (sep && sep.every((c) => /^:?-{3,}:?$/.test(c))) {
      const align = sep.map((c) => (c.startsWith(':') && c.endsWith(':') ? 'center' : c.endsWith(':') ? 'right' : ''));
      const row = (r, tag) => `<tr>${cells(r).map((c, i) => `<${tag}${align[i] ? ` style="text-align:${align[i]}"` : ''}>${inline(c)}</${tag}>`).join('')}</tr>`;
      out.push(`<div class="table"><table><thead>${row(table[0], 'th')}</thead><tbody>${table.slice(2).map((r) => row(r, 'td')).join('')}</tbody></table></div>`);
    } else {
      out.push(`<p>${inline(table.join(' '))}</p>`); // not a table after all
    }
    table = [];
  };
  const flushAll = () => { flushPara(); flushList(); flushQuote(); flushTable(); };

  for (const raw of lines) {
    if (fence !== null) {
      if (raw.trim().startsWith('```')) { out.push(`<pre>${fence.join('\n')}</pre>`); fence = null; } else fence.push(raw);
      continue;
    }
    if (raw.trim().startsWith('```')) { flushAll(); fence = []; continue; }
    const line = raw.replace(/\s+$/, '');
    if (!line.trim()) { flushAll(); continue; }
    let m;
    if (list && /^\s{2,}\S/.test(raw) && !/^\s*(?:[-*]\s|\d+[.)]\s)/.test(raw)) {
      // An indented line continues the list item above it.
      const last = list.items.length - 1;
      list.items[last] += (list.items[last].endsWith('<br>') ? '' : ' ') + hardBreak(line.trim());
      continue;
    }
    if (/^\|.*\|$/.test(line.trim())) { flushPara(); flushList(); flushQuote(); table.push(line.trim()); continue; }
    flushTable();
    if ((m = /^&gt;\s?(.*)$/.exec(line))) { flushPara(); flushList(); quote.push(m[1]); continue; }
    flushQuote();
    if ((m = /^(?:[-*])\s+(.*)$/.exec(line))) {
      flushPara();
      if (!list || list.tag !== 'ul') { flushList(); list = { tag: 'ul', items: [] }; }
      list.items.push(hardBreak(m[1]));
    } else if ((m = /^\d+[.)]\s+(.*)$/.exec(line))) {
      flushPara();
      if (!list || list.tag !== 'ol') { flushList(); list = { tag: 'ol', items: [] }; }
      list.items.push(hardBreak(m[1]));
    } else if ((m = /^###\s+(.*)$/.exec(line))) {
      flushAll();
      out.push(`<h3>${inline(m[1])}</h3>`);
    } else {
      flushList();
      para.push(hardBreak(line));
    }
  }
  if (fence !== null) out.push(`<pre>${fence.join('\n')}</pre>`);
  flushAll();
  return out.join('');
}

/**
 * Render card text to an HTML string.
 * @param {string} text
 * @param {{onTexError?: (e: {source: string, message: string}) => void, inlineOnly?: boolean}} [opts]
 */
export function renderText(text, opts = {}) {
  const spans = scanTex(text);
  const rendered = [];
  let withHolders = '';
  let pos = 0;
  spans.forEach((span, i) => {
    withHolders += text.slice(pos, span.start) + OPEN + i + CLOSE;
    rendered.push(renderMath(span, text.slice(span.start, span.end), opts.onTexError));
    pos = span.end;
  });
  withHolders += text.slice(pos);
  let html = escapeHtml(withHolders);
  html = opts.inlineOnly ? inline(html.replace(/\n/g, ' ')) : blocks(html);
  // A display expression alone in a paragraph does not need the <p> around it.
  html = html.replace(new RegExp(`<p>(${OPEN}\\d+${CLOSE})</p>`, 'g'), (_, h) => {
    const idx = Number(h.slice(1, -1));
    return spans[idx].display ? `<div class="fml">${h}</div>` : `<p>${h}</p>`;
  });
  return html.replace(new RegExp(`${OPEN}(\\d+)${CLOSE}`, 'g'), (_, i) => rendered[Number(i)]);
}

/** Plain text of a rendered string (for tests and accessible labels). */
export function textOf(html) {
  return html.replace(/<[^>]+>/g, '');
}
