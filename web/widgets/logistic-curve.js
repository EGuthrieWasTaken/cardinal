// Logistic curve: π(x) with β₀ = −3 and β₁ = 0.4: the change in π for a one-unit step in x, and the odds ratio.
// Ported as is from the statistics prototype ("Regression you can push"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, fmt, range, L, Rm, axisX } from './_lib.js';

export const name = 'logistic-curve';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
const sig=z=>1/(1+Math.exp(-z));
function mountLogit(el,onC){const S={b0:-3,b1:.4,x:0};
 el.innerHTML=`<div class="sl"><label>x<span id="xv"></span><input type="range" id="lx" min="-5" max="19" step="0.1" value="0"></label></div><svg id="lp" height="220"></svg><div class="read" id="lr"></div>`;
 const draw=()=>{const{b0,b1,x}=S,lo=-5,hi=20,sv=el.querySelector('#lp'),W=sv.clientWidth||360,X=v=>L+(v-lo)/(hi-lo)*(W-L-Rm),Y=p=>190-p*182;
  let c='';for(let k=0;k<=200;k++){const v=lo+(hi-lo)*k/200;c+=(k?'L':'M')+X(v)+','+Y(sig(b0+b1*v))}
  const p0=sig(b0+b1*x),p1=sig(b0+b1*(x+1));
  sv.innerHTML=[0,.25,.5,.75,1].map(t=>`<line class="grid" x1="${L}" x2="${W-Rm}" y1="${Y(t)}" y2="${Y(t)}"/><text x="${L-6}" y="${Y(t)+4}" text-anchor="end">${t}</text>`).join('')+`<path d="${c}" style="fill:none;stroke:var(--red);stroke-width:3"/><rect x="${X(x)}" y="${Y(p1)}" width="${X(x+1)-X(x)}" height="${Y(p0)-Y(p1)}" style="fill:var(--amber);opacity:.65"/><circle cx="${X(x)}" cy="${Y(p0)}" r="6" style="fill:var(--ink)"/>`+axisX(W,X,lo,hi,190,6)+`<text x="${L+4}" y="12">π(x), with β₀ = −3 and β₁ = 0.4</text>`;
  S.dp=p1-p0;S.dpmax=sig(b1/2)-sig(-b1/2);const o0=p0/(1-p0),o1=p1/(1-p1);el.querySelector('#xv').textContent=x;
  el.querySelector('#lr').innerHTML=`<span>π(x) <b>${fmt(p0,3)}</b></span><span>Δπ for x → x + 1 <b>${fmt(S.dp,4)}</b></span><span>odds ratio <b>${fmt(o1/o0,4)}</b> = e<sup>β₁</sup></span>`;onC&&onC(S)};
 el.querySelector('#lx').oninput=e=>{S.x=+e.target.value;draw()};S.redraw=draw;draw();return S}
/* ---- end prototype code ---- */

const readout = (S) => readoutOf({
  x: S.x, pi: sig(S.b0 + S.b1 * S.x), delta_pi: S.dp, delta_pi_max: S.dpmax, gap_to_steepest: S.dpmax - S.dp,
  odds_ratio: Math.exp(S.b1),
});

export function mount(element, params, onReadout) {
  mountLogit(element, (S) => onReadout(readout(S)));
  return { destroy() {} };
}
