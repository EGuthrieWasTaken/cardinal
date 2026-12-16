import test from 'node:test';
import assert from 'node:assert/strict';
import { parseNumber, withinTolerance, gradeNumeric, gradeOption, formatNumber } from '../../web/js/grading.js';

test('parseNumber: decimals', () => {
  assert.equal(parseNumber('0.25'), 0.25);
  assert.equal(parseNumber('-1.5'), -1.5);
  assert.equal(parseNumber('+2'), 2);
  assert.equal(parseNumber('.5'), 0.5);
  assert.equal(parseNumber('5.'), 5);
  assert.equal(parseNumber('  7  '), 7);
  assert.equal(parseNumber('−1.5'), -1.5); // unicode minus
});

test('parseNumber: scientific notation', () => {
  assert.equal(parseNumber('2e-3'), 0.002);
  assert.equal(parseNumber('1.5E3'), 1500);
  assert.equal(parseNumber('-4e+2'), -400);
  assert.equal(parseNumber('.5e1'), 5);
});

test('parseNumber: simple fractions', () => {
  assert.equal(parseNumber('3/8'), 0.375);
  assert.equal(parseNumber('-3/8'), -0.375);
  assert.equal(parseNumber(' 1 / 4 '), 0.25);
  assert.equal(parseNumber('1.5/3'), 0.5);
});

test('parseNumber: junk is null', () => {
  for (const s of ['', '   ', 'abc', '1/0', '1/2/3', '1,000', '0x10', 'NaN', 'Infinity', '1e', '--1', '3/', '/3', '1 2', '1e999', '$5', '12abc', null, undefined, 5]) {
    assert.equal(parseNumber(s), null, JSON.stringify(s));
  }
});

test('absolute and relative tolerance, boundaries included', () => {
  assert.ok(withinTolerance(0.023, 0.0228, { value: 0.0005, kind: 'absolute' }));
  assert.ok(withinTolerance(0.0233, 0.0228, { value: 0.0005, kind: 'absolute' })); // the boundary
  assert.ok(!withinTolerance(0.0234, 0.0228, { value: 0.0005, kind: 'absolute' }));
  assert.ok(withinTolerance(101, 100, { value: 0.01, kind: 'relative' }));
  assert.ok(!withinTolerance(101.1, 100, { value: 0.01, kind: 'relative' }));
  assert.ok(withinTolerance(-99.5, -100, { value: 0.01, kind: 'relative' }));
});

const card = {
  answer: 0.0228,
  tolerance: { value: 0.0005, kind: 'absolute' },
  wrong_values: [
    { value: 0.0456, tolerance: { value: 0.0005, kind: 'absolute' }, misconception: 'one-tail-for-two' },
    { value: 0.0228, tolerance: { value: 0.01, kind: 'absolute' }, misconception: 'must-not-apply-to-correct' },
  ],
};

test('gradeNumeric: within tolerance is correct, with no misconception', () => {
  assert.deepEqual(gradeNumeric(card, 0.023), { correct: true, misconception: null });
});

test('gradeNumeric: a listed wrong value carries its tag', () => {
  assert.deepEqual(gradeNumeric(card, 0.0456), { correct: false, misconception: 'one-tail-for-two' });
});

test('gradeNumeric: the correct answer is checked before wrong values', () => {
  // 0.0228 also falls inside the second wrong value's wide tolerance.
  assert.deepEqual(gradeNumeric(card, 0.0228), { correct: true, misconception: null });
});

test('gradeNumeric: unlisted wrong value has no tag', () => {
  assert.deepEqual(gradeNumeric(card, 0.5), { correct: false, misconception: null });
});

test('gradeNumeric: a fraction is graded like its decimal', () => {
  assert.equal(gradeNumeric({ answer: 0.375, tolerance: { value: 0.001, kind: 'absolute' } }, parseNumber('3/8')).correct, true);
});

test('gradeOption grades by written index and returns the tag', () => {
  const c = { correct: 0, options: [{ text: 'a' }, { text: 'b', misconception: 'm1' }, { text: 'c' }] };
  assert.deepEqual(gradeOption(c, 0), { correct: true, misconception: null });
  assert.deepEqual(gradeOption(c, 1), { correct: false, misconception: 'm1' });
  assert.deepEqual(gradeOption(c, 2), { correct: false, misconception: null });
});

test('formatNumber', () => {
  assert.equal(formatNumber(0.0228), '0.0228');
  assert.equal(formatNumber(0.375), '0.375');
  assert.equal(formatNumber(1e-6), '1e-6');
  assert.equal(formatNumber(1234567), '1.235e+6');
});
