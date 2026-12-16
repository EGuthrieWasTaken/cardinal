// Two-way ANOVA means: Cell means of a 2 × 3 layout as dots on lines; drag a dot (or move it with the up and down arrow keys) to make the lines parallel.
// Ported as is from the statistics prototype ("Regression you can push"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, fmt, L, Rm, gridY } from './_lib.js';

export const name = 'anova-means';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
function mountAnova(el,onC){const S={m:[[10,14,18],[12,16,26]]};el.innerHTML=`<svg id="as" height="250"></svg><div class="read" id="ar"></div>`;
 const draw=()=>{const m=S.m,g=(m[0].reduce((a,b)=>a+b)+m[1].reduce((a,b)=>a+b))/6,ai=m.map(r=>r.reduce((a,b)=>a+b)/3-g),bj=[0,1,2].map(j=>(m[0][j]+m[1][j])/2-g),ab=m.map((r,i)=>r.map((v,j)=>v-g-ai[i]-bj[j]));
  const sv=el.querySelector('#as'),W=sv.clientWidth||360,yl=0,yh=32,X=j=>L+30+j*(W-L-Rm-70)/2,Y=y=>225-(y-yl)/(yh-yl)*215,col=['var(--blue)','var(--red)'];
  let s=gridY(W,Y,yl,yh,4);m.forEach((r,i)=>{s+=`<path d="${r.map((v,j)=>(j?'L':'M')+X(j)+','+Y(v)).join('')}" style="fill:none;stroke:${col[i]};stroke-width:3"/>`+r.map((v,j)=>`<circle data-i="${i}" data-j="${j}" cx="${X(j)}" cy="${Y(v)}" r="13" style="fill:${col[i]};stroke:var(--bg);stroke-width:2;cursor:ns-resize" tabindex="0" role="slider" data-keys aria-label="A${i+1} at B${j+1}, mean ${v}" aria-valuenow="${v}" aria-valuemin="0" aria-valuemax="32"/>`).join('')+`<text x="${X(2)+18}" y="${Y(r[2])+4}" style="fill:${col[i]};font-weight:700">A${i+1}</text>`});
  s+=`<line class="ax" x1="${L}" x2="${W-Rm}" y1="225" y2="225"/>`+[0,1,2].map(j=>`<text x="${X(j)}" y="243" text-anchor="middle">B${j+1}</text>`).join('');sv.innerHTML=s;
  S.maxab=Math.max(...ab.flat().map(Math.abs));const gaps=[0,1,2].map(j=>m[1][j]-m[0][j]);
  el.querySelector('#ar').innerHTML=`<span>A2 − A1 at B1, B2, B3 <b>${gaps.map(v=>fmt(v,1)).join(', ')}</b></span><span>largest |(αβ)ᵢⱼ| <b>${fmt(S.maxab,2)}</b></span>`;onC&&onC(S)};
 const sv=el.querySelector('#as');let dn=null;sv.addEventListener('pointerdown',e=>{const c=e.target.closest('circle');if(!c)return;dn=[+c.dataset.i,+c.dataset.j];sv.setPointerCapture(e.pointerId)});
 sv.addEventListener('pointermove',e=>{if(!dn)return;const r=sv.getBoundingClientRect();S.m[dn[0]][dn[1]]=Math.max(0,Math.min(32,Math.round((225-(e.clientY-r.top))/215*32*2)/2));draw()});sv.addEventListener('pointerup',()=>dn=null);
 S.redraw=draw;draw();return S}
/* ---- end prototype code ---- */

const readout = (S) => readoutOf({
  max_interaction: S.maxab,
  gap_b1: S.m[1][0] - S.m[0][0], gap_b2: S.m[1][1] - S.m[0][1], gap_b3: S.m[1][2] - S.m[0][2],
});

export function mount(element, params, onReadout) {
  const S = mountAnova(element, (s) => onReadout(readout(s)));
  const svg = element.querySelector('#as');
  svg.addEventListener('keydown', (e) => {
    const circle = e.target.closest('circle');
    const d = { ArrowUp: 0.5, ArrowDown: -0.5, PageUp: 5, PageDown: -5 }[e.key];
    if (!circle || !d) return;
    e.preventDefault();
    const i = +circle.dataset.i, j = +circle.dataset.j;
    S.m[i][j] = Math.max(0, Math.min(32, S.m[i][j] + d));
    S.redraw();                                                   // redrawn: keep the focus on the same dot
    svg.querySelector(`circle[data-i="${i}"][data-j="${j}"]`)?.focus();
  });
  return { destroy() {} };
}
