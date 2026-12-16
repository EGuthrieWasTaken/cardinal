// Balance game: Drag a fulcrum to where a skewed density balances, then check against the true mean.
// Ported as is from the statistics prototype ("Seeing distributions"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, keyDrag, fmt, ticks, L, Rm } from './_lib.js';
import { DIST } from './_dist.js';

export const name = 'balance-game';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
const GS=[['gam',{a:1.4,l:1}],['beta',{a:2,b:6}],['beta',{a:5,b:1.6}],['gam',{a:3,l:.8}],['expo',{l:.7}]];
function mountBalance(el,onChange){const G={i:0,guess:null,shown:false,ok:false};
 el.innerHTML=`<svg height="200"></svg><div style="display:flex;gap:8px;margin-top:8px;flex-wrap:wrap"><button id="gChk" style="background:var(--amber);border-color:var(--amber);color:#111">Check</button><button id="gNew">New shape</button></div><div id="gMsg" style="margin-top:8px"></div>`;
 const sv=el.querySelector('svg');
 const dom=()=>{const[k,q]=GS[G.i],D=DIST[k];if(k==='beta')return[0,1];const v=D.dom(q);return[0,Math.min(v[1],D.m(q)+4*Math.sqrt(D.v(q)))]};
 const draw=()=>{const[k,q]=GS[G.i],D=DIST[k],[lo,hi]=dom(),W=sv.clientWidth||400,X=x=>L+(x-lo)/(hi-lo)*(W-L-Rm);const xs=[],fs=[];for(let i=0;i<=300;i++){const x=lo+(hi-lo)*i/300;xs.push(x);fs.push(D.f(x,q))}const ym=Math.max(...fs.slice(1,-1).filter(isFinite))*1.1,Y=y=>150-Math.min(y,ym)/ym*140;
  let p=`M${X(lo)},150`;xs.forEach((x,i)=>p+=`L${X(x)},${Y(fs[i])}`);p+=`L${X(hi)},150Z`;
  let s=`<path class="areap" d="${p}"/><path class="curve" d="${p.replace(/Z$/,'')}"/><line class="ax" x1="${L}" x2="${W-Rm}" y1="150" y2="150"/>`+ticks(lo,hi,5).map(t=>`<text x="${X(t)}" y="192" text-anchor="middle">${fmt(t,2)}</text>`).join('');
  if(G.guess!==null)s+=`<path class="mean" d="M${X(G.guess)},151l-12,22h24z"/>`;else s+=`<text x="${W-Rm}" y="16" text-anchor="end">tap or drag along the axis</text>`;
  if(G.shown){const m=D.m(q);s+=`<line x1="${X(m)}" x2="${X(m)}" y1="5" y2="150" style="stroke:var(--amber);stroke-width:3"/><text x="${X(m)+5}" y="18" style="fill:var(--ink);font-weight:700">true mean</text>`}
  sv.innerHTML=s;onChange&&onChange(G)};
 let dn=false;const at=e=>{if(G.shown)return;const[lo,hi]=dom(),r=sv.getBoundingClientRect();G.guess=Math.max(lo,Math.min(hi,lo+(e.clientX-r.left-L)/(r.width-L-Rm)*(hi-lo)));draw()};
 sv.addEventListener('pointerdown',e=>{dn=true;sv.setPointerCapture(e.pointerId);at(e)});sv.addEventListener('pointermove',e=>{if(dn)at(e)});sv.addEventListener('pointerup',()=>dn=false);
 el.querySelector('#gChk').onclick=()=>{if(G.guess===null||G.shown)return;const[k,q]=GS[G.i],D=DIST[k],m=D.m(q),sd=Math.sqrt(D.v(q)),err=Math.abs(G.guess-m)/sd;G.shown=true;if(err<.2)G.ok=true;
  el.querySelector('#gMsg').innerHTML=`<b>${err<.2?'Balanced!':'Tips over.'}</b> You were ${fmt(err,2)} SD from the mean (${fmt(m,3)}). `+(err<.2?'':'Tap "New shape" to try another.');draw();onChange&&onChange(G)};
 el.querySelector('#gNew').onclick=()=>{G.i=(G.i+1)%GS.length;G.guess=null;G.shown=false;el.querySelector('#gMsg').textContent='';draw()};
 G.nudge=d=>{if(G.shown)return;const[lo,hi]=dom();G.guess=Math.max(lo,Math.min(hi,(G.guess===null?(lo+hi)/2:G.guess)+d*(hi-lo)/50));draw()};
 G.redraw=draw;draw();return G}
/* ---- end prototype code ---- */

const readout = (G) => readoutOf({ balanced: G.ok ? 1 : 0, checked: G.shown ? 1 : 0, shape: G.i, guess: G.guess ?? NaN });

export function mount(element, params, onReadout) {
  const G = mountBalance(element, (g) => onReadout(readout(g)));
  keyDrag(element.querySelector('svg'), 'Fulcrum position: arrow keys move it', (dx) => G.nudge(dx));
  return { destroy() {} };
}
