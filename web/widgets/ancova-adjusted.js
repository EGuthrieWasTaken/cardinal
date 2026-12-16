// ANCOVA adjusted means: Two groups with different x ranges: the raw difference in means against the difference adjusted to the same x.
// Ported as is from the statistics prototype ("Regression you can push"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, fmt, range, L, Rm, axisX, gridY, rng, gauss, ols } from './_lib.js';

export const name = 'ancova-adjusted';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
function mountAncova(el,onC){const S={t:2,g:0};
 el.innerHTML=`<div class="sl"><label>true effect τ (A − B at equal x)<span id="tv"></span><input type="range" id="ct" min="-4" max="6" step="0.5" value="2"></label><label>how much larger B's x values are<span id="gv"></span><input type="range" id="cg" min="0" max="4" step="0.25" value="0"></label></div><svg id="cs" height="240"></svg><div class="read" id="cr"></div>`;
 const draw=()=>{const r0=rng(11),n=30,pts=[];for(let k=0;k<2;k++)for(let i=0;i<n;i++){const x=(k?5+S.g/2:5-S.g/2)+gauss(r0)*.8;pts.push([x,10+2*x+(k?0:S.t)+gauss(r0)*1.1,k])}
  const F=ols(pts.map(p=>[1,p[0],p[2]?0:1]),pts.map(p=>p[1])),xb=pts.reduce((s,p)=>s+p[0],0)/pts.length,raw=[0,1].map(k=>{const q=pts.filter(p=>p[2]===k);return[q.reduce((s,p)=>s+p[0],0)/q.length,q.reduce((s,p)=>s+p[1],0)/q.length]}),adj=[F.b[0]+F.b[1]*xb+F.b[2],F.b[0]+F.b[1]*xb];
  const sv=el.querySelector('#cs'),W=sv.clientWidth||360,xl=1,xh=9,yl=10,yh=34,X=x=>L+(x-xl)/(xh-xl)*(W-L-Rm),Y=y=>215-(y-yl)/(yh-yl)*208,col=['var(--blue)','var(--red)'];
  let s=gridY(W,Y,yl,yh,4)+pts.map(p=>`<circle cx="${X(p[0])}" cy="${Y(p[1])}" r="3" style="fill:${col[p[2]]};opacity:.5"/>`).join('');
  [0,1].forEach(k=>{const b0=F.b[0]+(k?0:F.b[2]);s+=`<line x1="${X(xl)}" x2="${X(xh)}" y1="${Y(b0+F.b[1]*xl)}" y2="${Y(b0+F.b[1]*xh)}" style="stroke:${col[k]};stroke-width:2.5"/><rect x="${X(raw[k][0])-7}" y="${Y(raw[k][1])-7}" width="14" height="14" style="fill:var(--bg);stroke:${col[k]};stroke-width:3"/>`});
  s+=`<line x1="${X(xb)}" x2="${X(xb)}" y1="4" y2="215" class="cur"/>`+adj.map((v,k)=>`<circle cx="${X(xb)}" cy="${Y(v)}" r="7" style="fill:var(--amber);stroke:${col[k]};stroke-width:3"/>`).join('')+axisX(W,X,xl,xh,215,6)+`<text x="${L+4}" y="14"><tspan style="fill:var(--blue);font-weight:700">A</tspan> · <tspan style="fill:var(--red);font-weight:700">B</tspan> · squares = raw means · amber = adjusted at x̄</text>`;sv.innerHTML=s;
  S.rd=raw[0][1]-raw[1][1];S.ad=adj[0]-adj[1];el.querySelector('#tv').textContent=S.t;el.querySelector('#gv').textContent=S.g;
  el.querySelector('#cr').innerHTML=`<span>raw difference A − B <b>${fmt(S.rd,2)}</b></span><span>adjusted difference <b>${fmt(S.ad,2)}</b></span>`;onC&&onC(S)};
 el.querySelector('#ct').oninput=e=>{S.t=+e.target.value;draw()};el.querySelector('#cg').oninput=e=>{S.g=+e.target.value;draw()};S.redraw=draw;draw();return S}
/* ---- end prototype code ---- */

const readout = (S) => readoutOf({
  tau: S.t, x_gap: S.g, raw_difference: S.rd, adjusted_difference: S.ad,
  signs_differ: Math.sign(S.rd) !== Math.sign(S.ad) ? 1 : 0, abs_adjusted_difference: Math.abs(S.ad),
});

export function mount(element, params, onReadout) {
  mountAncova(element, (S) => onReadout(readout(S)));
  return { destroy() {} };
}
