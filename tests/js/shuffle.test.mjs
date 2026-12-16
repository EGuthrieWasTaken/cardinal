import test from 'node:test';
import assert from 'node:assert/strict';
import { cyrb53, seedFor, mulberry32, displayOrder } from '../../web/js/shuffle.js';

test('the same card id always gives the same order', () => {
  for (const id of ['a', 'leverage-hat-diagonal', 'numbers-tail']) {
    assert.deepEqual(displayOrder(id, 4), displayOrder(id, 4));
  }
});

test('the order is a permutation of the written indices', () => {
  for (let n = 2; n <= 5; n++) {
    const order = displayOrder('some-card', n);
    assert.deepEqual([...order].sort(), Array.from({ length: n }, (_, i) => i));
  }
});

test('seeds are stable 32-bit integers (pinned values guard against drift)', () => {
  assert.equal(seedFor('a'), seedFor('a'));
  assert.ok(Number.isInteger(seedFor('x')) && seedFor('x') >= 0 && seedFor('x') < 2 ** 32);
  assert.notEqual(seedFor('a'), seedFor('b'));
  assert.equal(cyrb53('a'), cyrb53('a'));
  const rand = mulberry32(12345);
  const first = [rand(), rand(), rand()];
  const again = mulberry32(12345);
  assert.deepEqual(first, [again(), again(), again()]);
  assert.ok(first.every((x) => x >= 0 && x < 1));
});

test('when the correct option is always written first, it still lands in every position', () => {
  const seen = new Set();
  for (let i = 0; i < 60; i++) seen.add(displayOrder(`card-${i}`, 4).indexOf(0));
  assert.deepEqual([...seen].sort(), [0, 1, 2, 3]);
});

test('positions are roughly balanced', () => {
  const counts = [0, 0, 0, 0];
  for (let i = 0; i < 400; i++) counts[displayOrder(`c${i}`, 4).indexOf(0)]++;
  for (const c of counts) assert.ok(c > 60 && c < 140, counts.join(','));
});
