// Normal approximation: A binomial with p = 0.3 against its normal approximation, with the continuity correction switched on and off.
// Ported as is from the statistics prototype ("Seeing distributions"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, fmt, range, ticks, L, Rm, Phi } from './_lib.js';
import { DIST } from './_dist.js';

export const name = 'normal-approximation';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
function mountApprox(el,onChange){const A={n:40,p:.3,a:10,b:14,cc:true,toggled:0};
 el.innerHTML=`<div class="sl"><label>n<span id="aNv"></span><input type="range" id="aN" min="10" max="200" step="1" value="40"></label></div><button id="aCC" style="margin:4px 0 8px">Continuity correction: ON</button><svg height="240"></svg><div class="read" id="ard"></div>`;
 const sv=el.querySelector('svg');
 const draw=()=>{const{n,p}=A,mu=n*p,sd=Math.sqrt(n*p*(1-p));A.a=Math.round(mu-1.2*sd);A.b=Math.round(mu+.6*sd);const lo=Math.max(0,Math.floor(mu-4*sd)),hi=Math.min(n,Math.ceil(mu+4*sd)),W=sv.clientWidth||600,X=x=>L+(x-(lo-1))/((hi+1)-(lo-1))*(W-L-Rm);
  const ks=range(lo,hi),ps=ks.map(k=>DIST.bin.f(k,{n,p})),ym=Math.max(...ps)*1.15,Y=y=>205-y/ym*195,bw=X(1)-X(0);const a1=A.cc?A.a-.5:A.a,b1=A.cc?A.b+.5:A.b;
  let s=ks.map((k,i)=>`<rect class="barp" style="opacity:${k>=A.a&&k<=A.b?1:.4}" x="${X(k-.5)+.5}" y="${Y(ps[i])}" width="${Math.max(1,bw-1)}" height="${205-Y(ps[i])}"/>`).join('');
  let area='',c='';for(let i=0;i<=400;i++){const x=(lo-1)+(hi-lo+2)*i/400,y=Math.exp(-((x-mu)**2)/(2*sd*sd))/(sd*Math.sqrt(2*Math.PI));c+=(i?'L':'M')+X(x)+','+Y(y);if(x>=a1&&x<=b1)area+=(area?'L':'M')+X(x)+','+Y(y)}
  if(area)s+=`<path d="${area}L${X(b1)},205L${X(a1)},205Z" style="fill:var(--blue);opacity:.35"/>`;s+=`<path class="curve" d="${c}"/>`+[a1,b1].map(v=>`<line class="cur" x1="${X(v)}" x2="${X(v)}" y1="8" y2="205"/>`).join('')+`<line class="ax" x1="${L}" x2="${W-Rm}" y1="205" y2="205"/>`+ticks(lo-1,hi+1,W<450?5:9).map(t=>`<text x="${X(t)}" y="222" text-anchor="middle">${t}</text>`).join('');sv.innerHTML=s;
  let ex=0;for(let k=A.a;k<=A.b;k++)ex+=DIST.bin.f(k,{n,p});const wc=Phi((A.b+.5-mu)/sd)-Phi((A.a-.5-mu)/sd),nc=Phi((A.b-mu)/sd)-Phi((A.a-mu)/sd);
  el.querySelector('#aNv').textContent=n;el.querySelector('#ard').innerHTML=`<span>P(${A.a} ≤ X ≤ ${A.b}), X ~ Bin(${n}, 0.3)</span><span>exact <b>${fmt(ex)}</b></span><span>normal ${A.cc?'with':'without'} correction <b style="color:var(--blue)">${fmt(A.cc?wc:nc)}</b></span>`};
 el.querySelector('#aN').oninput=e=>{A.n=+e.target.value;draw();onChange&&onChange(A)};
 el.querySelector('#aCC').onclick=e=>{A.cc=!A.cc;A.toggled++;e.target.textContent='Continuity correction: '+(A.cc?'ON':'OFF');draw();onChange&&onChange(A)};
 A.redraw=draw;draw();return A}
/* ---- end prototype code ---- */

const readout = (A) => {
  const { n, p } = A, mu = n * p, sd = Math.sqrt(n * p * (1 - p));
  let exact = 0;
  for (let k = A.a; k <= A.b; k++) exact += DIST.bin.f(k, { n, p });
  const withCorrection = Phi((A.b + 0.5 - mu) / sd) - Phi((A.a - 0.5 - mu) / sd);
  const without = Phi((A.b - mu) / sd) - Phi((A.a - mu) / sd);
  return readoutOf({ n, correction: A.cc ? 1 : 0, toggled: A.toggled, exact, normal: A.cc ? withCorrection : without });
};

export function mount(element, params, onReadout) {
  const A = mountApprox(element, (a) => onReadout(readout(a)));
  onReadout(readout(A));
  return { destroy() {} };
}
