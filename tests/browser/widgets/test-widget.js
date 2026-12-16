// A tiny widget used only by the tests: one slider; readout {value, leverage}.
import { schemaFor } from '/web/widgets/_schema.js';

export const name = 'test-widget';
export const schema = await schemaFor(import.meta.url);

export function mount(element, params, onReadout) {
  const wrap = document.createElement('div');
  const label = document.createElement('label');
  label.textContent = 'Value ';
  const input = document.createElement('input');
  input.type = 'range';
  input.min = '0';
  input.max = '10';
  input.step = '1';
  input.value = String(params.n ?? 3);
  input.id = 'tw-slider';
  const out = document.createElement('output');
  out.id = 'tw-out';
  label.append(input);
  wrap.append(label, out);
  element.append(wrap);
  const emit = () => {
    const value = Number(input.value);
    out.textContent = String(value);
    onReadout({ value, leverage: value / 10 });
  };
  input.addEventListener('input', emit);
  emit();
  return { destroy() { input.removeEventListener('input', emit); wrap.remove(); } };
}
