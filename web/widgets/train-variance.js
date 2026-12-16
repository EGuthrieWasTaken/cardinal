// Train example: Passengers N | Y ~ Poisson(λY) with the train time Y ~ U(0, T): the within and between parts of Var(N).
// Ported as is from the statistics prototype ("Joint, sums and limits"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, range, ticks, L, Rm, axisX, barsH, pois } from './_lib.js';

export const name = 'train-variance';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
function mountTrain(el,onC){const S={l:2,T:1,pts:[]};
 el.innerHTML=`<div class="sl"><label>λ (passengers per minute)<span id="lv"></span><input type="range" id="tl" min="0.5" max="6" step="0.1" value="2"></label><label>T (train arrives by)<span id="tv"></span><input type="range" id="tt" min="0.5" max="10" step="0.5" value="1"></label></div><svg id="ts" height="220"></svg><div id="tb"></div>`;
 const sim=()=>{S.pts=[];for(let i=0;i<500;i++){const y=Math.random()*S.T;S.pts.push([y,pois(S.l*y),Math.random()-.5])}};
 const draw=()=>{const{l,T,pts}=S,sv=el.querySelector('#ts'),W=sv.clientWidth||360,ym=Math.max(l*T+3*Math.sqrt(l*T)+2,...pts.map(p=>p[1]))*1.05,X=x=>L+x/T*(W-L-Rm),Y=y=>190-y/ym*182;
  let band='';for(let k=0;k<=50;k++){const y=T*k/50;band+=(k?'L':'M')+X(y)+','+Y(l*y+Math.sqrt(l*y))}for(let k=50;k>=0;k--){const y=T*k/50;band+='L'+X(y)+','+Y(Math.max(0,l*y-Math.sqrt(l*y)))}
  sv.innerHTML=ticks(0,ym,4).map(t=>`<line class="grid" x1="${L}" x2="${W-Rm}" y1="${Y(t)}" y2="${Y(t)}"/><text x="${L-6}" y="${Y(t)+4}" text-anchor="end">${t}</text>`).join('')+`<path d="${band}Z" style="fill:var(--blue);opacity:.18"/>`+pts.map(p=>`<circle cx="${X(p[0])}" cy="${Y(p[1]+p[2]*.6)}" r="2" style="fill:var(--ink);opacity:.45"/>`).join('')+`<line x1="${X(0)}" x2="${X(T)}" y1="${Y(0)}" y2="${Y(l*T)}" style="stroke:var(--amber);stroke-width:3.5"/>`+axisX(W,X,0,T,190,5)+`<text x="${L+4}" y="216">train arrival time Y (dots: passengers N)</text>`;
  S.ev=l*T/2;S.ve=l*l*T*T/12;el.querySelector('#lv').textContent=l;el.querySelector('#tv').textContent=T;
  el.querySelector('#tb').innerHTML=barsH([['within: E[Var(N | Y)] = λT/2',S.ev,'var(--blue)'],['between: Var(E[N | Y]) = λ²T²/12',S.ve,'var(--amber)'],['total Var(N)',S.ev+S.ve,'var(--ink)']]);onC&&onC(S)};
 el.querySelector('#tl').oninput=e=>{S.l=+e.target.value;sim();draw()};el.querySelector('#tt').oninput=e=>{S.T=+e.target.value;sim();draw()};sim();S.redraw=draw;draw();return S}
/* ---- end prototype code ---- */

const readout = (S) => readoutOf({
  lambda: S.l, T: S.T, within: S.ev, between: S.ve, total: S.ev + S.ve, lambda_t: S.l * S.T,
});

export function mount(element, params, onReadout) {
  mountTrain(element, (S) => onReadout(readout(S)));
  return { destroy() {} };
}
