// Try-it targets: predicates over a widget's readout. No code is stored in cards.

const OPS = {
  gte: (v, c) => v >= c,
  gt: (v, c) => v > c,
  lte: (v, c) => v <= c,
  lt: (v, c) => v < c,
};

function holds(value, pred) {
  for (const [op, c] of Object.entries(pred)) {
    if (op === 'tol') continue;
    if (op === 'eq') {
      if (typeof c === 'number') {
        if (typeof value !== 'number' || !(Math.abs(value - c) <= (pred.tol ?? 0) + 1e-12)) return false;
      } else if (value !== c) return false;
    } else if (op in OPS) {
      if (typeof value !== 'number' || !OPS[op](value, c)) return false;
    } else {
      return false;
    }
  }
  return true;
}

/** True when every named readout value satisfies its predicate. A missing readout fails. */
export function targetMet(readout, target) {
  if (!target || typeof target !== 'object') return false;
  const names = Object.keys(target);
  if (names.length === 0) return false;
  return names.every((name) => name in readout && holds(readout[name], target[name]));
}
