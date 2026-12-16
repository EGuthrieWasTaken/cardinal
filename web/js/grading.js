// Grading: numeric parsing, tolerance checks and option grading.

const NUM = String.raw`(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?`;
const DECIMAL = new RegExp(String.raw`^([+-]?)(${NUM})$`);
const FRACTION = new RegExp(String.raw`^([+-]?)(${NUM})\s*/\s*(${NUM})$`);

/**
 * Parse what the learner typed: decimals (`-1.5`, `.5`), scientific notation
 * (`2e-3`) and simple fractions (`3/8`). Returns a finite number, or null when
 * the text is not a number (including a zero denominator).
 */
export function parseNumber(text) {
  if (typeof text !== 'string') return null;
  const s = text.trim().replace(/−/g, '-');
  if (!s) return null;
  let m = DECIMAL.exec(s);
  if (m) {
    const v = Number(m[2]);
    return Number.isFinite(v) ? (m[1] === '-' ? -v : v) : null;
  }
  m = FRACTION.exec(s);
  if (m) {
    const num = Number(m[2]);
    const den = Number(m[3]);
    if (!Number.isFinite(num) || !Number.isFinite(den) || den === 0) return null;
    const v = num / den;
    return m[1] === '-' ? -v : v;
  }
  return null;
}

/** Is `x` within a tolerance `{value, kind}` of `target`? */
export function withinTolerance(x, target, tolerance) {
  const tol = tolerance?.value ?? 0;
  const allowed = tolerance?.kind === 'relative' ? tol * Math.abs(target) : tol;
  // A hair of slack so 0.0228 + 0.0005 is not lost to binary floating point.
  const slack = 1e-12 * Math.max(1, Math.abs(target));
  return Math.abs(x - target) <= allowed + slack;
}

/**
 * Grade a numeric answer. The correct answer is checked first, so a
 * misconception tag never applies to a correct answer. Then each listed wrong
 * value is checked with its own tolerance.
 * @returns {{correct: boolean, misconception: string|null}}
 */
export function gradeNumeric(card, x) {
  if (withinTolerance(x, card.answer, card.tolerance)) return { correct: true, misconception: null };
  for (const w of card.wrong_values ?? []) {
    if (withinTolerance(x, w.value, w.tolerance)) return { correct: false, misconception: w.misconception ?? null };
  }
  return { correct: false, misconception: null };
}

/** Grade a chosen option by its written index. */
export function gradeOption(card, writtenIndex) {
  const correct = writtenIndex === card.correct;
  return { correct, misconception: correct ? null : card.options[writtenIndex]?.misconception ?? null };
}

/** Format a number for display in feedback. */
export function formatNumber(v) {
  if (!Number.isFinite(v)) return String(v);
  const a = Math.abs(v);
  if (a !== 0 && (a < 1e-4 || a >= 1e6)) return v.toExponential(3).replace(/\.?0+e/, 'e');
  return String(+v.toPrecision(10));
}
