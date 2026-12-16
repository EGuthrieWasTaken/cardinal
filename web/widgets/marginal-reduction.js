// Joint to marginal to balance point: Three steps from f(x, y) = x + y to f_X and its balance point E[X].
// Ported as is from the statistics prototype ("Joint, sums and limits"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { R, tex, readoutOf, fmt, range, L, Rm, isDark } from './_lib.js';

export const name = 'marginal-reduction';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
function mountReduce(el,onC){const S={stage:1,x:.3,seen:{}};const f=(x,y)=>x+y,fX=x=>x+.5,EX=7/12;
 el.innerHTML=`<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">${['1 · Joint surface','2 · Collapse across y','3 · Balance point'].map((t,i)=>`<button data-s="${i+1}">${t}</button>`).join('')}</div><canvas id="rc" style="display:block;width:100%;max-width:240px;aspect-ratio:1;border-radius:10px;margin:0 auto"></canvas><div class="sl" id="rxw"><label>x<span id="rxv"></span><input type="range" id="rx" min="0.02" max="0.98" step="0.01" value="0.3"></label></div><div class="pt" id="rpt"></div><svg id="rs" height="190"></svg><div class="eg" id="rcap" style="font-size:16px"></div>`;
 const draw=()=>{S.seen[S.stage]=true;el.querySelectorAll('[data-s]').forEach(b=>b.style.cssText=+b.dataset.s===S.stage?'background:var(--ink);color:var(--bg);border-color:var(--ink)':'');
  const cv=el.querySelector('#rc'),dpr=window.devicePixelRatio||1,W=cv.clientWidth||240;cv.width=W*dpr;cv.height=W*dpr;const c=cv.getContext('2d');c.setTransform(dpr,0,0,dpr,0,0);
  const dk=isDark(),lo=dk?[14,17,22]:[255,255,255],hi=dk?[77,139,255]:[10,92,255],pad=26,Sz=W-pad-4,N=50,cell=Sz/N;c.fillStyle=dk?'#0e1116':'#fff';c.fillRect(0,0,W,W);
  for(let j=0;j<N;j++)for(let i=0;i<N;i++){const t=f((i+.5)/N,(j+.5)/N)/2;c.fillStyle=`rgb(${lo.map((v,k)=>Math.round(v+(hi[k]-v)*t)).join(',')})`;c.fillRect(pad+i*cell,4+(N-1-j)*cell,cell+.6,cell+.6)}
  c.fillStyle=dk?'#9aa4b2':'#5a6270';c.font='12px Figtree, sans-serif';c.textAlign='center';[0,.5,1].forEach(t=>c.fillText(t,pad+t*Sz,W-1));c.textAlign='right';[0,.5,1].forEach(t=>c.fillText(t,pad-4,4+Sz-t*Sz+4));c.textAlign='left';c.fillText('y',2,12);
  if(S.stage===2){const X=pad+S.x*Sz;c.strokeStyle='#e6261f';c.lineWidth=3;c.strokeRect(X-4,4,8,Sz);c.fillStyle='#e6261f';c.beginPath();c.moveTo(X,4+Sz+2);c.lineTo(X-6,4+Sz-8);c.lineTo(X+6,4+Sz-8);c.fill()}
  el.querySelector('#rxw').hidden=S.stage!==2;el.querySelector('#rxv').textContent=S.x;
  const sv=el.querySelector('#rs'),Wsv=sv.clientWidth||360,X=x=>L+x*(Wsv-L-Rm),Y=y=>160-y/1.6*150;let s=[0,.5,1,1.5].map(t=>`<line class="grid" x1="${L}" x2="${Wsv-Rm}" y1="${Y(t)}" y2="${Y(t)}"/><text x="${L-6}" y="${Y(t)+4}" text-anchor="end">${t}</text>`).join('');
  if(S.stage===1){el.querySelector('#rpt').textContent='(nothing to plot yet: we still have two variables)';s+=`<text x="${Wsv/2}" y="90" text-anchor="middle">two variables: one surface, no single curve yet</text>`}
  else{el.querySelector('#rpt').textContent='density of X alone, fX(x) = x + ½ (vertical axis: density)';
   s+=`<path d="M${X(0)},160L${X(0)},${Y(.5)}L${X(1)},${Y(1.5)}L${X(1)},160Z" class="areap"/><path d="M${X(0)},${Y(.5)}L${X(1)},${Y(1.5)}" class="curve"/>`;
   if(S.stage===2)s+=`<line x1="${X(S.x)}" x2="${X(S.x)}" y1="160" y2="${Y(fX(S.x))}" style="stroke:var(--red);stroke-width:4"/><circle cx="${X(S.x)}" cy="${Y(fX(S.x))}" r="6" style="fill:var(--red)"/>`;
   if(S.stage===3){for(let k=0;k<10;k++){const x=(k+.5)/10;s+=`<rect x="${X(k/10)+1}" y="${Y(fX(x))}" width="${X(.1)-X(0)-2}" height="${160-Y(fX(x))}" style="fill:var(--blue);opacity:.35"/>`}s+=`<path class="mean" d="M${X(EX)},161l-10,18h20z"/><line x1="${X(.5)}" x2="${X(.5)}" y1="10" y2="160" class="cur"/><text x="${X(.5)-4}" y="20" text-anchor="end">middle, ½</text>`}}
  s+=`<line class="ax" x1="${L}" x2="${Wsv-Rm}" y1="160" y2="160"/>`+[0,.25,.5,.75,1].map(t=>`<text x="${X(t)}" y="${S.stage===3?188:176}" text-anchor="middle">${t}</text>`).join('');sv.innerHTML=s;
  const cap=el.querySelector('#rcap');
  cap.innerHTML=S.stage===1?R`<b>The 2-D problem.</b> The joint density \(f(x,y)=x+y\) is a surface over the square. Darker means more probability per unit area. A question about X alone has to deal with both variables at once.`
   :S.stage===2?R`<b>Collapse across y.</b> For each x, add up its whole column, the red strip: \(f_X(${S.x})=\int_0^1(${S.x}+y)\,dy=${S.x}+\tfrac12=${fmt(fX(S.x),2)}\). That number becomes the height of the curve at x. Slide x to sweep the strip across. The result is an ordinary 1-D density, so the problem is now a Part 1 problem.`
   :R`<b>Solve the 1-D problem.</b> Treat each strip as a weight \(f_X(x)\,dx\) sitting at position x. The balance point is \(E[X]=\int_0^1 x\,f_X(x)\,dx=\tfrac{7}{12}\approx0.583\). More weight sits on the right, so it lands just right of ½. Any other question about X works the same way, e.g. \(P(X\le a)=\int_0^a f_X\).`;
  tex(cap);onC&&onC(S)};
 el.querySelectorAll('[data-s]').forEach(b=>b.onclick=()=>{S.stage=+b.dataset.s;draw()});el.querySelector('#rx').oninput=e=>{S.x=+e.target.value;draw()};
 S.redraw=draw;draw();return S}
/* ---- end prototype code ---- */

const readout = (S) => readoutOf({
  stage: S.stage, x: S.x, seen_1: S.seen[1] ? 1 : 0, seen_2: S.seen[2] ? 1 : 0, seen_3: S.seen[3] ? 1 : 0,
});

export function mount(element, params, onReadout) {
  mountReduce(element, (S) => onReadout(readout(S)));
  return { destroy() {} };
}
