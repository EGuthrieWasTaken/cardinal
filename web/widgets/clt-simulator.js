// Central limit theorem: Histograms of standardized sums of n draws from three populations, against the standard normal curve.
// Ported as is from the statistics prototype ("Joint, sums and limits"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, fmt, range, L, Rm, axisX } from './_lib.js';

export const name = 'clt-simulator';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
const POP=[['Exp(1)',()=>-Math.log(1-Math.random()),1,1],['Bernoulli(0.1)',()=>Math.random()<.1?1:0,.1,.3],['Exp(1)³, very skewed',()=>(-Math.log(1-Math.random()))**3,6,Math.sqrt(684)]];
function mountCLT(el,onC){const S={i:0,n:1};
 el.innerHTML=`<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px">${POP.map((p,i)=>`<button data-i="${i}" style="${i?'':'background:var(--ink);color:var(--bg)'}">${p[0]}</button>`).join('')}</div><div class="sl"><label>n<span id="nv"></span><input type="range" id="cn" min="1" max="100" step="1" value="1"></label></div><svg id="ch" height="210"></svg><div class="read" id="ck"></div>`;
 const draw=()=>{const[,g,mu,sd]=POP[S.i],n=S.n,K=2500,lo=-4,hi=4,B=40,bw=(hi-lo)/B,h=new Array(B).fill(0);let le1=0;for(let k=0;k<K;k++){let s=0;for(let i=0;i<n;i++)s+=g();const z=(s-n*mu)/(sd*Math.sqrt(n));if(z<=1)le1++;const b=Math.floor((z-lo)/bw);if(b>=0&&b<B)h[b]++}
  const d=h.map(c=>c/K/bw),sv=el.querySelector('#ch'),W=sv.clientWidth||360,X=x=>L+(x-lo)/(hi-lo)*(W-L-Rm),ym=Math.max(.5,...d)*1.08,Y=y=>180-Math.min(y,ym)/ym*172;
  let c='';for(let k=0;k<=160;k++){const x=lo+(hi-lo)*k/160;c+=(k?'L':'M')+X(x)+','+Y(Math.exp(-x*x/2)/Math.sqrt(2*Math.PI))}
  sv.innerHTML=d.map((v,b)=>`<rect x="${X(lo+b*bw)+.5}" y="${Y(v)}" width="${Math.max(1,X(bw)-X(0)-1)}" height="${180-Y(v)}" class="barp"/>`).join('')+`<path d="${c}" style="fill:none;stroke:var(--red);stroke-width:2.5"/>`+axisX(W,X,lo,hi,180,8);
  S.p1=le1/K;el.querySelector('#nv').textContent=n;el.querySelector('#ck').innerHTML=`<span>simulated P(Z ≤ 1) <b>${fmt(S.p1,3)}</b></span><span>Φ(1) <b>0.841</b></span>`;onC&&onC(S)};
 el.querySelectorAll('[data-i]').forEach(b=>b.onclick=()=>{S.i=+b.dataset.i;el.querySelectorAll('[data-i]').forEach(x=>x.style.cssText=x===b?'background:var(--ink);color:var(--bg)':'');draw()});
 el.querySelector('#cn').oninput=e=>{S.n=+e.target.value;draw()};S.redraw=draw;draw();return S}
/* ---- end prototype code ---- */

const readout = (S) => readoutOf({ population: S.i, n: S.n, p_le_1: S.p1 });

export function mount(element, params, onReadout) {
  mountCLT(element, (S) => onReadout(readout(S)));
  return { destroy() {} };
}
