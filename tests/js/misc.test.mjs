import test from 'node:test';
import assert from 'node:assert/strict';
import { targetMet } from '../../web/js/targets.js';
import { renderText, scanTex, textOf } from '../../web/js/text.js';
import { Store } from '../../web/js/store.js';
import { withDefaults } from '../../web/js/widget-host.js';

test('targetMet: predicates over readout names', () => {
  assert.ok(targetMet({ leverage: 0.6 }, { leverage: { gte: 0.5 } }));
  assert.ok(!targetMet({ leverage: 0.4 }, { leverage: { gte: 0.5 } }));
  assert.ok(targetMet({ a: 1, b: 5 }, { a: { lt: 2 }, b: { gt: 4, lte: 5 } }));
  assert.ok(!targetMet({ a: 1 }, { a: { lt: 2 }, b: { gt: 4 } }), 'a missing readout fails');
  assert.ok(targetMet({ n: 3.001 }, { n: { eq: 3, tol: 0.01 } }));
  assert.ok(targetMet({ shape: 'bell' }, { shape: { eq: 'bell' } }));
  assert.ok(!targetMet({}, {}) && !targetMet({ a: 1 }, null));
});

test('scanTex finds inline and display expressions and skips escaped backslashes', () => {
  const spans = scanTex('a \\(x\\) b \\[y\\] c \\\\(not tex\\\\)');
  assert.deepEqual(spans.map((s) => [s.content, s.display]), [['x', false], ['y', true]]);
});

test('renderText: markdown, math and escaping', () => {
  const html = renderText('**bold** and *it* with \\(x^2\\)\n\n- one\n- two\n\n<script>alert(1)</script>');
  assert.match(html, /<strong>bold<\/strong>/);
  assert.match(html, /<em>it<\/em>/);
  assert.match(html, /class="katex"/);
  assert.match(html, /<ul><li>one<\/li><li>two<\/li><\/ul>/);
  assert.ok(!html.includes('<script>'));
});

test('renderText: display math alone becomes a formula block; blockquote becomes an example box', () => {
  assert.match(renderText('\\[x = 1\\]'), /<div class="fml">/);
  assert.match(renderText('> an example'), /<div class="eg"><p>an example<\/p><\/div>/);
});

test('renderText: a malformed expression shows its source and the rest still renders', () => {
  const errors = [];
  const html = renderText('Good \\(x^2\\) bad \\(\\frac{1}{2\\) end', { onTexError: (e) => errors.push(e) });
  assert.equal(errors.length, 1);
  assert.equal(errors[0].source, '\\(\\frac{1}{2\\)');
  assert.match(html, /<span class="tex-error"[^>]*>\\\(\\frac\{1\}\{2\\\)<\/span>/);
  assert.match(html, /class="katex"/);
  assert.ok(textOf(html).includes('end'));
});

test('renderText: TeX is not mangled by markdown (asterisks and underscores)', () => {
  const html = renderText('\\(a_1 * b_2\\) and *real emphasis*');
  assert.match(html, /<em>real emphasis<\/em>/);
  assert.ok(!/<em>[^<]*katex/.test(html));
});

function memory() {
  const m = new Map();
  return { getItem: (k) => m.get(k) ?? null, setItem: (k, v) => void m.set(k, v), removeItem: (k) => void m.delete(k) };
}

test('store: the first answer counts, and answers key on card ids', () => {
  const b = memory();
  const s = new Store('course', 'lesson', b);
  assert.ok(s.setAnswer('card-a', { correct: true }));
  assert.ok(!s.setAnswer('card-a', { correct: false }));
  assert.deepEqual(s.getAnswer('card-a'), { correct: true });
  const again = new Store('course', 'lesson', b);
  assert.deepEqual(again.getAnswer('card-a'), { correct: true });
  assert.equal(new Store('course', 'other', b).getAnswer('card-a'), null);
});

test('store: resetting cards clears only those cards; resetting the lesson clears everything', () => {
  const s = new Store('c', 'l', memory());
  s.setAnswer('a', { correct: true }); s.setAnswer('b', { correct: false });
  s.markSeen('a'); s.setPosition('b'); s.setQuizAnswer('a', { correct: true }); s.setQuizDone(true);
  s.resetCards(['a']);
  assert.equal(s.getAnswer('a'), null);
  assert.ok(!s.isSeen('a'));
  assert.notEqual(s.getAnswer('b'), null);
  assert.ok(s.setAnswer('a', { correct: false }), 'can answer again after a reset');
  s.resetLesson();
  assert.equal(s.getAnswer('b'), null);
  assert.equal(s.getPosition(), null);
  assert.ok(!s.isQuizDone());
  assert.equal(s.getQuizAnswer('a'), null);
});

test('store: corrupt storage starts fresh', () => {
  const b = memory();
  b.setItem('cardinal:v1:c/l', '{not json');
  assert.equal(new Store('c', 'l', b).getPosition(), null);
});

test('withDefaults fills missing parameters only', () => {
  const schema = { properties: { family: { default: 'normal' }, n: { default: 5 }, other: {} } };
  assert.deepEqual(withDefaults(schema, { n: 9 }), { family: 'normal', n: 9 });
});

test('renderText: pipe tables', () => {
  const html = renderText('Before.\n\n| sleep | \\(P\\) | avg |\n|:---|:---:|---:|\n| bad | 0.5 | **1.2** |\n| good | 0.5 | 0.5 |\n\nAfter.');
  assert.match(html, /<div class="table"><table><thead><tr><th>sleep<\/th><th style="text-align:center">.*katex.*<\/th><th style="text-align:right">avg<\/th><\/tr><\/thead>/);
  assert.match(html, /<td style="text-align:right"><strong>1\.2<\/strong><\/td>/);
  assert.equal((html.match(/<tr>/g) || []).length, 3);
  assert.match(html, /<p>Before\.<\/p>.*<p>After\.<\/p>/);
  // pipes inside TeX do not split cells, and a lone pipe line is plain text
  assert.match(renderText('| a | b |\n|---|---|\n| \\(|x|\\) | 1 |'), /<td>.*katex.*<\/td><td>1<\/td>/);
  assert.match(renderText('| just a line |'), /^<p>\| just a line \|<\/p>$/);
});

test('renderText: a trailing backslash breaks the line, and indented lines continue a list item', () => {
  assert.match(renderText('one\\\ntwo\nthree'), /<p>one<br> ?two three<\/p>/);
  const html = renderText('- first\\\n  second\n- other');
  assert.match(html, /<ul><li>first<br>second<\/li><li>other<\/li><\/ul>/);
  // TeX that ends in a backslash command is not a break
  assert.doesNotMatch(renderText('a \\(x\\\\\\)'), /<br>/);
});

test('renderText: \\* is a literal asterisk, and \\| a literal pipe in a table cell', () => {
  assert.match(renderText('F\\* = 5 and g\\*h = 2'), /<p>F\* = 5 and g\*h = 2<\/p>/);
  assert.doesNotMatch(renderText('F\\* and G\\*'), /<em>/); // two of them are not emphasis
  assert.match(renderText('*real* and F\\*'), /<em>real<\/em> and F\*/);
  const html = renderText('| a | b |\n|:---|:---:|\n| E[X \\| Y] | 1 |');
  assert.match(html, /<td>E\[X \| Y\]<\/td><td style="text-align:center">1<\/td>/);
});
