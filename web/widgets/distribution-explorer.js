// Distribution explorer: The mass or density, the CDF and the variance lens of one named distribution, with sliders for its parameters and an optional draggable cursor.
// Ported as is from the statistics prototype ("Seeing distributions"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, keyDrag, fmt, range, ticks, L, Rm, pois } from './_lib.js';
import { DIST, Fv } from './_dist.js';

export const name = 'distribution-explorer';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
function view(D,q){if(D.d){const s=D.sup(q);return[s[0]-.8,s[s.length-1]+.8]}return D.dom(q)}
function drawDist(box,st){
 const D=DIST[st.k],q=st.q,[lo,hi]=view(D,q),mu=D.m(q),sd=Math.sqrt(D.v(q));const P=st.panels;
 const sv=box.querySelector('svg'),W=sv.clientWidth||600,X=x=>L+(x-lo)/(hi-lo)*(W-L-Rm);
 const xt=ticks(lo,hi,W<450?5:8),xaxis=y=>`<line class="ax" x1="${L}" x2="${W-Rm}" y1="${y}" y2="${y}"/>`+xt.map(t=>`<text x="${X(t)}" y="${y+16}" text-anchor="middle">${fmt(t,3)}</text>`).join('');
 const has=x=>st.x0!=null,inR=x=>st.x0==null||x<=st.x0+1e-9;
 const out={};
 if(P.includes('pmf')){let s='';const b1=180;let ymax;
  if(D.d){const sup=D.sup(q),ps=sup.map(k=>D.f(k,q));ymax=Math.max(...ps)*1.15;const Y=y=>b1-y/ymax*170,bw=Math.max(2,Math.min(30,(X(1)-X(0))*.7));
   s+=ticks(0,ymax,4).map(t=>`<line class="grid" x1="${L}" x2="${W-Rm}" y1="${Y(t)}" y2="${Y(t)}"/><text x="${L-6}" y="${Y(t)+4}" text-anchor="end">${fmt(t,3)}</text>`).join('');
   s+=sup.map((k,i)=>`<rect class="${inR(k)?'bar':'barp'}" x="${X(k)-bw/2}" y="${Y(ps[i])}" width="${bw}" height="${b1-Y(ps[i])}"/>`).join('');}
  else{const N=Math.max(240,Math.round(W)),xs=[],fs=[];for(let i=0;i<=N;i++){const x=lo+(hi-lo)*i/N;xs.push(x);fs.push(D.f(x,q))}
   ymax=Math.max(...fs.slice(2,-2).filter(isFinite))*1.12;if(st.k==='beta'&&(q.a<1||q.b<1))ymax=Math.min(ymax,Math.max(4,D.f(mu,q)*2.5));const Y=y=>b1-Math.min(y,ymax*1.05)/ymax*170;
   s+=ticks(0,ymax,4).map(t=>`<line class="grid" x1="${L}" x2="${W-Rm}" y1="${Y(t)}" y2="${Y(t)}"/><text x="${L-6}" y="${Y(t)+4}" text-anchor="end">${fmt(t,3)}</text>`).join('');
   const seg=(a,b)=>{let d='';xs.forEach((x,i)=>{if(x>=a&&x<=b)d+=(d?'L':'M')+X(x)+','+Y(fs[i])});return d};
   if(st.x0!=null){const sh=seg(lo,st.x0);if(sh)s+=`<path class="area" d="${sh}L${X(Math.min(st.x0,hi))},${b1}L${X(lo)},${b1}Z"/>`}
   else{const sh=seg(lo,hi);s+=`<path class="areap" d="${sh}L${X(hi)},${b1}L${X(lo)},${b1}Z"/>`}
   s+=`<path class="curve" d="${seg(lo,hi)}"/>`;}
  if(st.mean!==false){s+=`<line class="sd" x1="${X(Math.max(lo,mu-sd))}" x2="${X(Math.min(hi,mu+sd))}" y1="${b1+30}" y2="${b1+30}"/>`}
  s+=xaxis(b1);if(st.mean!==false)s+=`<path class="mean" d="M${X(mu)},${b1+1}l-9,16h18z"/>`;
  if(st.x0!=null)s+=`<line class="cur" x1="${X(st.x0)}" x2="${X(st.x0)}" y1="8" y2="${b1}"/>`;
  box.querySelector('.s-pmf').innerHTML=s;out.ymax=ymax}
 if(P.includes('cdf')){const Y2=y=>140-y*130;let s=[0,.25,.5,.75,1].map(t=>`<line class="grid" x1="${L}" x2="${W-Rm}" y1="${Y2(t)}" y2="${Y2(t)}"/><text x="${L-6}" y="${Y2(t)+4}" text-anchor="end">${t}</text>`).join('')+xaxis(140);
  if(D.d){const sup=D.sup(q);let F=0,p=`M${L},${Y2(0)}`,dots='';sup.forEach(k=>{p+=`L${X(k)},${Y2(F)}`;dots+=`<circle class="cdfopen" cx="${X(k)}" cy="${Y2(F)}" r="4"/>`;F+=D.f(k,q);p+=`M${X(k)},${Y2(F)}`;dots+=`<circle class="cdfdot" cx="${X(k)}" cy="${Y2(F)}" r="4"/>`});p+=`L${W-Rm},${Y2(Math.min(1,F))}`;s+=`<path class="cdf" d="${p}"/>`+dots}
  else{const N=300;let p='';for(let i=0;i<=N;i++){const x=lo+(hi-lo)*i/N;p+=(i?'L':'M')+X(x)+','+Y2(D.F(x,q))}s+=`<path class="cdf" d="${p}"/>`}
  if(st.x0!=null){const F=Fv(D,q,st.x0);s+=`<line class="cur" x1="${X(st.x0)}" x2="${X(st.x0)}" y1="10" y2="140"/><line class="gd" x1="${L}" x2="${X(st.x0)}" y1="${Y2(F)}" y2="${Y2(F)}"/><circle cx="${X(st.x0)}" cy="${Y2(F)}" r="5" fill="none" stroke="currentColor" stroke-width="2"/>`}
  box.querySelector('.s-cdf').innerHTML=s}
 if(P.includes('lens')){let s='';if(D.d){const sup=D.sup(q),bw=Math.max(2,Math.min(30,(X(1)-X(0))*.7)),g=sup.map(k=>(k-mu)**2*D.f(k,q)),gm=Math.max(...g)*1.15||1,Y=y=>95-y/gm*85;s+=sup.map((k,i)=>`<rect class="lens" x="${X(k)-bw/2}" y="${Y(g[i])}" width="${bw}" height="${95-Y(g[i])}"/>`).join('')}
  else{const N=300,xs=[],g=[];for(let i=0;i<=N;i++){const x=lo+(hi-lo)*i/N;xs.push(x);g.push((x-mu)**2*D.f(x,q))}const gm=Math.max(...g.slice(2,-2).filter(isFinite))*1.15||1,Y=y=>95-Math.min(y,gm)/gm*85;let p=`M${X(lo)},95`;xs.forEach((x,i)=>p+=`L${X(x)},${Y(g[i])}`);s+=`<path class="lens" d="${p}L${X(hi)},95Z"/>`}
  s+=[mu-sd,mu+sd].filter(v=>v>lo&&v<hi).map(v=>`<line x1="${X(v)}" x2="${X(v)}" y1="6" y2="95" class="cur"/>`).join('')+`<line class="ax" x1="${L}" x2="${W-Rm}" y1="95" y2="95"/><path class="mean" d="M${X(mu)},96l-7,12h14z"/>`;
  box.querySelector('.s-lens').innerHTML=s}
 return out}
function mountDist(el,cfg,onChange){
 const st={k:cfg.k,q:{...cfg.q},x0:cfg.x0??null,panels:cfg.panels||['pmf'],mean:cfg.mean};const D=DIST[st.k];
 const lab={pmf:DIST[cfg.k].d?'p(x) = P(X = x)':'density f(x)',cdf:'CDF  F(x) = P(X ≤ x)',lens:'variance lens  (x − μ)² · p(x)'};
 el.innerHTML=`<div class="sl">${(cfg.sliders||[]).map(k=>{const p=D.P.find(z=>z[1]===k);return `<label>${p[0]}<span id="v_${k}"></span><input type="range" data-k="${k}" min="${p[2]}" max="${p[3]}" step="${p[4]}" value="${st.q[k]}"></label>`}).join('')}</div>`+st.panels.map(p=>`<div class="pt">${lab[p]}</div><svg class="s-${p}" height="${p==='pmf'?(st.mean===false?195:222):p==='cdf'?160:112}"></svg>`).join('')+`<div class="read" id="rd"></div>`;
 const upd=()=>{D.fix&&D.fix(st.q);(cfg.sliders||[]).forEach(k=>{el.querySelector('#v_'+k).textContent=st.q[k];el.querySelector(`[data-k="${k}"]`).value=st.q[k]});if(st.x0!=null){const[lo,hi]=view(D,st.q);st.x0=Math.max(lo,Math.min(hi,st.x0))}const o=drawDist(el,st);st.ymax=o.ymax;
  const mu=D.m(st.q),va=D.v(st.q);let r=`<span>E[X] <b>${fmt(mu,3)}</b></span><span>SD <b>${fmt(Math.sqrt(va),3)}</b></span><span>Var <b>${fmt(va,3)}</b></span>`;
  if(st.x0!=null){const F=Fv(D,st.q,st.x0);r+=`<span>P(X ≤ ${fmt(st.x0,2)}) <b>${fmt(F)}</b></span>`;if(D.d){const k=Math.round(st.x0),pk=Math.abs(st.x0-k)<1e-9&&D.sup(st.q).includes(k)?D.f(k,st.q):0;r+=`<span>P(X &lt; ${fmt(st.x0,2)}) <b>${fmt(F-pk)}</b></span>`}}
  if(cfg.live)r+=cfg.live(st);el.querySelector('#rd').innerHTML=r;onChange&&onChange(st)};
 el.querySelectorAll('input[type=range]').forEach(i=>i.addEventListener('input',e=>{st.q[e.target.dataset.k]=+e.target.value;upd()}));
 if(cfg.x0!=null)el.querySelectorAll('svg').forEach(sv=>{let dn=false;const at=e=>{const[lo,hi]=view(D,st.q),r=sv.getBoundingClientRect();let x=lo+(e.clientX-r.left-L)/(r.width-L-Rm)*(hi-lo);x=Math.max(lo,Math.min(hi,x));if(D.d){const k=Math.round(x);if(Math.abs(x-k)<.3)x=k}st.x0=x;upd()};
  sv.addEventListener('pointerdown',e=>{dn=true;sv.setPointerCapture(e.pointerId);at(e)});sv.addEventListener('pointermove',e=>{if(dn)at(e)});sv.addEventListener('pointerup',()=>dn=false);sv.addEventListener('pointercancel',()=>dn=false)});
 st.nudge=d=>{if(st.x0==null)return;const[lo,hi]=view(D,st.q);st.x0=D.d?Math.round(st.x0)+d:st.x0+d*(hi-lo)/100;upd()};
 st.redraw=upd;upd();return st}
/* ---- end prototype code ---- */

const FAMILY = {"bernoulli": "bern", "binomial": "bin", "poisson": "pois", "geometric": "geom", "negative-binomial": "nbin", "hypergeometric": "hyp", "uniform": "unif", "normal": "norm", "exponential": "expo", "gamma": "gam", "beta": "beta"};

const readout = (st) => {
  const D = DIST[st.k], q = st.q, variance = D.v(q);
  const r = { ...q, mean: D.m(q), variance, sd: Math.sqrt(variance) };
  if (D.d) {
    const sup = D.sup(q), ps = sup.map((k) => D.f(k, q));
    r.mode = sup[ps.indexOf(Math.max(...ps))];
    if (sup.includes(0)) r.p_zero = D.f(0, q);
  }
  if (st.k === 'unif') r.width = q.b - q.a;
  if (st.x0 != null) {
    r.cursor = st.x0;
    r.cdf_at_cursor = Fv(D, q, st.x0);
    if (D.d) {
      const k = Math.round(st.x0);
      r.p_below_cursor = r.cdf_at_cursor - (Math.abs(st.x0 - k) < 1e-9 && D.sup(q).includes(k) ? D.f(k, q) : 0);
    }
  }
  return readoutOf(r);
};

export function mount(element, params, onReadout) {
  const key = FAMILY[params.family];
  const D = DIST[key];
  const q = Object.fromEntries(D.P.map((p) => [p[1], p[5]]));
  Object.assign(q, params.values);
  const cfg = { k: key, q, sliders: params.sliders, panels: params.panels, mean: params.show_mean };
  if (params.cursor != null) cfg.x0 = params.cursor;
  if (params.show_p_zero) {
    cfg.live = (s) => `<span>P(X = 0)${key === 'pois' ? ' = e<sup>−λ</sup>' : ''} <b>${fmt(D.f(0, s.q))}</b></span>`;
  }
  let emitted = false;
  const st = mountDist(element, cfg, (s) => { emitted = true; onReadout(readout(s)); });
  if (params.cursor != null) {
    element.querySelectorAll('svg').forEach((svg) =>
      keyDrag(svg, 'Cursor position x: arrow keys move it', (dx) => st.nudge(dx)));
  }
  if (!emitted) onReadout(readout(st));
  return { destroy() {} };
}
