// Grouping picture: Three groups of X values, side by side, column width = P(Y = group): the picture behind E[X], E[X | Y] and the split of the variance into within and between parts.
// Ported as is from the statistics prototype ("Conditioning, layer by layer"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, fmt, range, L, Rm } from './_lib.js';

export const name = 'conditioning-groups';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
const ZQ=[-1.73,-1.28,-1.0,-.76,-.55,-.36,-.18,0,.18,.36,.55,.76,1.0,1.28,1.73];
const GC=['var(--blue)','var(--red)','#0a9b6a'];
function mountGroups(el,cfg,onC){
 const S={w:[1/3,1/3,1/3],m:[...(cfg.m||[6,10,16])],s:[...(cfg.s||[1.5,2,1])]};if(cfg.w3!=null){S.w=[(1-cfg.w3)/2,(1-cfg.w3)/2,cfg.w3]}
 const ctl=cfg.controls||[];let h='<div class="sl">';
 if(ctl.includes('means'))h+=[0,1,2].map(k=>`<label>group ${k+1} mean<span id="mv${k}"></span><input type="range" data-t="m" data-k="${k}" min="0" max="20" step="0.5" value="${S.m[k]}"></label>`).join('');
 if(ctl.includes('spreads'))h+=[0,1,2].map(k=>`<label>group ${k+1} spread (SD)<span id="sv${k}"></span><input type="range" data-t="s" data-k="${k}" min="0" max="4" step="0.25" value="${S.s[k]}"></label>`).join('');
 if(ctl.includes('w3'))h+=`<label>P(group 3)<span id="wv"></span><input type="range" data-t="w3" min="0.05" max="0.9" step="0.05" value="${S.w[2]}"></label>`;
 h+='</div><div class="pt">X values in each group (column width = P(Y = group))</div><svg id="gs" height="250"></svg><div id="gt" style="overflow-x:auto"></div><div id="gb"></div>';
 el.innerHTML=h;
 const draw=()=>{const{w,m,s}=S,mu=w.reduce((a,v,k)=>a+v*m[k],0),EV=w.reduce((a,v,k)=>a+v*s[k]**2,0),VE=w.reduce((a,v,k)=>a+v*(m[k]-mu)**2,0);Object.assign(S,{mu,EV,VE});
  const sv=el.querySelector('#gs'),W=sv.clientWidth||360,Y=y=>225-y/24*215,inner=W-L-Rm;let x0=L,s2=[0,5,10,15,20].map(t=>`<line class="grid" x1="${L}" x2="${W-Rm}" y1="${Y(t)}" y2="${Y(t)}"/><text x="${L-6}" y="${Y(t)+4}" text-anchor="end">${t}</text>`).join('');
  w.forEach((wk,k)=>{const cw=inner*wk,cx=x0+cw/2;s2+=`<rect x="${x0+2}" y="${Y(Math.min(24,m[k]+s[k]))}" width="${Math.max(2,cw-4)}" height="${Math.max(1,Y(Math.max(0,m[k]-s[k]))-Y(Math.min(24,m[k]+s[k])))}" style="fill:${GC[k]};opacity:.12"/>`;
   ZQ.forEach((z,i)=>{const jx=x0+cw*(.15+.7*((i*7)%15)/14);s2+=`<circle cx="${jx}" cy="${Y(Math.max(0,Math.min(24,m[k]+z*s[k])))}" r="3.2" style="fill:${GC[k]};opacity:.75"/>`});
   s2+=`<line x1="${x0+4}" x2="${x0+cw-4}" y1="${Y(m[k])}" y2="${Y(m[k])}" style="stroke:var(--amber);stroke-width:4"/><text x="${cx}" y="243" text-anchor="middle" style="fill:${GC[k]};font-weight:700">Y = ${k+1}</text>`;
   if(k<2)s2+=`<line x1="${x0+cw}" x2="${x0+cw}" y1="8" y2="225" style="stroke:var(--line)"/>`;x0+=cw});
  s2+=`<line x1="${L}" x2="${W-Rm}" y1="${Y(mu)}" y2="${Y(mu)}" style="stroke:var(--ink);stroke-width:1.5;stroke-dasharray:6 4"/><text x="${W-Rm}" y="${Y(mu)-5}" text-anchor="end" style="fill:var(--ink)">E[X] = ${fmt(mu,2)}</text>`;
  sv.innerHTML=s2+`<line class="ax" x1="${L}" x2="${W-Rm}" y1="225" y2="225"/>`;
  el.querySelector('#gt').innerHTML=`<table style="border-collapse:collapse;width:100%;font-size:14px;text-align:center;margin-top:6px"><tr><th style="text-align:left;padding:4px">Y</th><th>P(Y = y)</th><th>E[X | Y = y] <span style="color:#b57f00">(amber)</span></th><th>Var(X | Y = y)</th></tr>${[0,1,2].map(k=>`<tr style="border-top:1px solid var(--line)"><td style="text-align:left;padding:4px;color:${GC[k]};font-weight:700">${k+1}</td><td>${fmt(w[k],3)}</td><td>${fmt(m[k],2)}</td><td>${fmt(s[k]**2,3)}</td></tr>`).join('')}</table>`;
  const mx=Math.max(EV+VE,.01),bar=(lab,v,c)=>`<div style="display:grid;grid-template-columns:150px minmax(0,1fr) 54px;gap:8px;align-items:center;font-size:14px;margin:5px 0"><span>${lab}</span><i style="display:block;height:14px;border-radius:4px;width:${v/mx*100}%;background:${c}"></i><b>${fmt(v,2)}</b></div>`;
  el.querySelector('#gb').innerHTML=`<div style="margin-top:8px">`+bar('within: E[Var(X | Y)]',EV,'var(--blue)')+bar('between: Var(E[X | Y])',VE,'var(--amber)')+bar('total: Var(X)',EV+VE,'var(--ink)')+`</div>`;
  [0,1,2].forEach(k=>{const a=el.querySelector('#mv'+k),b=el.querySelector('#sv'+k);if(a)a.textContent=m[k];if(b)b.textContent=s[k]});const wv=el.querySelector('#wv');if(wv)wv.textContent=fmt(w[2],2);onC&&onC(S)};
 el.querySelectorAll('input[type=range]').forEach(i=>i.addEventListener('input',e=>{const t=e.target.dataset.t,v=+e.target.value;if(t==='m')S.m[+e.target.dataset.k]=v;else if(t==='s')S.s[+e.target.dataset.k]=v;else{S.w=[(1-v)/2,(1-v)/2,v]}draw()}));
 S.redraw=draw;draw();return S}
/* ---- end prototype code ---- */

const CONTROLS = { means: 'means', spreads: 'spreads', 'weight-group-3': 'w3' };

const readout = (S) => readoutOf({
  w1: S.w[0], w2: S.w[1], w3: S.w[2],
  mean1: S.m[0], mean2: S.m[1], mean3: S.m[2],
  sd1: S.s[0], sd2: S.s[1], sd3: S.s[2],
  mean: S.mu, within_var: S.EV, between_var: S.VE, total_var: S.EV + S.VE,
});

export function mount(element, params, onReadout) {
  const cfg = { controls: params.controls.map((c) => CONTROLS[c]), m: params.means, s: params.spreads };
  if (params.weight_group_3 != null) cfg.w3 = params.weight_group_3;
  mountGroups(element, cfg, (S) => onReadout(readout(S)));
  return { destroy() {} };
}
