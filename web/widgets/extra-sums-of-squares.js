// Extra sums of squares: Y = 5 + 2X₁ + 2X₂ + ε: Type I (either order) and Type III sums of squares as bars, as the correlation of X₁ and X₂ grows.
// Ported as is from the statistics prototype ("Regression you can push"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, fmt, range, tcdf, fcdf, rng, gauss, ols } from './_lib.js';

export const name = 'extra-sums-of-squares';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
function mountESS(el,onC){const S={r:.2};
 el.innerHTML=`<div class="sl"><label>corr(X₁, X₂)<span id="ev"></span><input type="range" id="er" min="0" max="0.98" step="0.01" value="0.2"></label></div><div id="eb"></div><div class="read" id="ek"></div>`;
 const draw=()=>{const r0=rng(7),n=40,z1=[],z2=[],ep=[];for(let i=0;i<n;i++){z1.push(gauss(r0));z2.push(gauss(r0));ep.push(gauss(r0))}
  const x1=z1,x2=z1.map((v,i)=>S.r*v+Math.sqrt(1-S.r*S.r)*z2[i]),y=x1.map((v,i)=>5+2*v+2*x2[i]+3*ep[i]),my=y.reduce((a,b)=>a+b)/n,SSTO=y.reduce((s,v)=>s+(v-my)**2,0);
  const F12=ols(x1.map((v,i)=>[1,v,x2[i]]),y),F1=ols(x1.map(v=>[1,v]),y),F2=ols(x2.map(v=>[1,v]),y),SSR=SSTO-F12.sse,a=SSTO-F1.sse,b2g1=F1.sse-F12.sse,b=SSTO-F2.sse,a1g2=F2.sse-F12.sse,MSE=F12.sse/F12.df;
  const m1=x1.reduce((a,b)=>a+b)/n,m2=x2.reduce((a,b)=>a+b)/n,r12=x1.reduce((s,v,i)=>s+(v-m1)*(x2[i]-m2),0)/Math.sqrt(x1.reduce((s,v)=>s+(v-m1)**2,0)*x2.reduce((s,v)=>s+(v-m2)**2,0));S.VIF=1/(1-r12*r12);
  const se1=Math.sqrt(MSE*F12.inv[1][1]),se2=Math.sqrt(MSE*F12.inv[2][2]),p1=2*(1-tcdf(Math.abs(F12.b[1]/se1),n-3)),p2=2*(1-tcdf(Math.abs(F12.b[2]/se2),n-3)),Fo=(SSR/2)/MSE,po=1-fcdf(Fo,2,n-3),shared=Math.max(0,SSR-a1g2-b2g1);
  const seg=(v,c,l)=>`<span style="display:flex;align-items:center;justify-content:center;width:${v/SSTO*100}%;background:${c};color:#fff;font-size:12px;font-weight:700;white-space:nowrap;overflow:hidden">${v/SSTO>.12?l:''}</span>`,row=(lab,inner)=>`<div style="margin:8px 0"><div style="font-size:14px;font-weight:700">${lab}</div><div style="display:flex;height:28px;border-radius:6px;overflow:hidden;background:var(--panel)">${inner}</div></div>`;
  el.querySelector('#eb').innerHTML=`<div style="font-size:14px;color:var(--mute)"><span style="color:var(--blue);font-weight:700">■ X₁</span> &nbsp; <span style="color:#d39500;font-weight:700">■ X₂</span> &nbsp; <span style="font-weight:700">■ shared</span> &nbsp; each bar = SSTO; grey = SSE</div>`+row('Type I, X₁ entered first',seg(a,'var(--blue)','X₁ '+fmt(a,0))+seg(b2g1,'#d39500','X₂|X₁ '+fmt(b2g1,0)))+row('Type I, X₂ entered first',seg(b,'#d39500','X₂ '+fmt(b,0))+seg(a1g2,'var(--blue)','X₁|X₂ '+fmt(a1g2,0)))+row('Type III (each given the other)',seg(a1g2,'var(--blue)','X₁|X₂')+seg(b2g1,'#d39500','X₂|X₁')+seg(shared,'#5a6270','shared'));
  const pf=v=>v<.0001?'<0.0001':fmt(v,4);el.querySelector('#ev').textContent=S.r;
  el.querySelector('#ek').innerHTML=`<span>VIF <b style="${S.VIF>10?'color:var(--red)':''}">${fmt(S.VIF,2)}</b></span><span>p(β₁ | X₂) <b>${pf(p1)}</b></span><span>p(β₂ | X₁) <b>${pf(p2)}</b></span><span>overall F <b>${fmt(Fo,1)}</b>, p <b>${pf(po)}</b></span>`;onC&&onC(S)};
 el.querySelector('#er').oninput=e=>{S.r=+e.target.value;draw()};S.redraw=draw;draw();return S}
/* ---- end prototype code ---- */

const readout = (S) => readoutOf({ correlation: S.r, vif: S.VIF });

export function mount(element, params, onReadout) {
  mountESS(element, (S) => onReadout(readout(S)));
  return { destroy() {} };
}
