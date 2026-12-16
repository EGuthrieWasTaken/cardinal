// Covariance votes: Each point votes (x − x̄)(y − ȳ): blue for positive, red for negative. Three relationships to switch between.
// Ported as is from the statistics prototype ("Joint, sums and limits"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, fmt, range, L, Rm, axisX, barsH, rn } from './_lib.js';

export const name = 'covariance-votes';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
function mountCov(el,onC){const S={k:'bvn',r:.5,pts:[]};const OPT=[['bvn','Correlated normal'],['sq','Y = X²'],['lin','Y = 3 − 2X + noise']];
 el.innerHTML=`<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">${OPT.map(([k,n],i)=>`<button data-k="${k}" style="${i?'':'background:var(--ink);color:var(--bg)'}">${n}</button>`).join('')}</div><div class="sl" id="rrw"><label>ρ<span id="rv"></span><input type="range" id="cr" min="-0.95" max="0.95" step="0.05" value="0.5"></label></div><svg id="cs" height="250"></svg><div id="cbars"></div>`;
 const sim=()=>{S.pts=[];for(let i=0;i<250;i++){const x=rn();let y;if(S.k==='bvn')y=S.r*x+Math.sqrt(1-S.r*S.r)*rn();else if(S.k==='sq')y=x*x+.15*rn();else y=3-2*x+.7*rn();S.pts.push([x,y])}};
 const draw=()=>{const P=S.pts,n=P.length,mx=P.reduce((a,p)=>a+p[0],0)/n,my=P.reduce((a,p)=>a+p[1],0)/n,xs=P.map(p=>p[0]),ys=P.map(p=>p[1]),xl=Math.min(...xs)-.3,xh=Math.max(...xs)+.3,yl=Math.min(...ys)-.3,yh=Math.max(...ys)+.3,sv=el.querySelector('#cs'),W=sv.clientWidth||360,X=x=>L+(x-xl)/(xh-xl)*(W-L-Rm),Y=y=>225-(y-yl)/(yh-yl)*218;
  let pos=0,neg=0,sx=0,sy=0,s='';P.forEach(p=>{const v=(p[0]-mx)*(p[1]-my);v>0?pos+=v:neg-=v;sx+=(p[0]-mx)**2;sy+=(p[1]-my)**2;s+=`<circle cx="${X(p[0])}" cy="${Y(p[1])}" r="3" style="fill:${v>0?'var(--blue)':'var(--red)'};opacity:.75"/>`});
  sv.innerHTML=s+`<line x1="${X(mx)}" x2="${X(mx)}" y1="4" y2="225" class="cur"/><line x1="${L}" x2="${W-Rm}" y1="${Y(my)}" y2="${Y(my)}" class="cur"/>`+axisX(W,X,xl,xh,225,6);
  S.cov=(pos-neg)/(n-1);S.rh=(pos-neg)/Math.sqrt(sx*sy);el.querySelector('#rrw').hidden=S.k!=='bvn';el.querySelector('#rv').textContent=S.r;
  el.querySelector('#cbars').innerHTML=barsH([['positive votes',pos/(n-1),'var(--blue)'],['negative votes',neg/(n-1),'var(--red)']])+`<div class="read"><span>sample Cov <b>${fmt(S.cov,3)}</b></span><span>sample ρ <b>${fmt(S.rh,3)}</b></span></div>`;onC&&onC(S)};
 el.querySelectorAll('[data-k]').forEach(b=>b.onclick=()=>{S.k=b.dataset.k;el.querySelectorAll('[data-k]').forEach(x=>x.style.cssText=x===b?'background:var(--ink);color:var(--bg)':'');sim();draw()});
 el.querySelector('#cr').oninput=e=>{S.r=+e.target.value;sim();draw()};sim();S.redraw=draw;draw();return S}
/* ---- end prototype code ---- */

const readout = (S) => readoutOf({ shape: S.k, rho: S.r, cov: S.cov, sample_rho: S.rh });

export function mount(element, params, onReadout) {
  mountCov(element, (S) => onReadout(readout(S)));
  return { destroy() {} };
}
