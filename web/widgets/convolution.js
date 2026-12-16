// Convolution: The density of X + Y at a, as the overlap of f_X(x) and f_Y(a − x), traced as a slides.
// Ported as is from the statistics prototype ("Joint, sums and limits"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, fmt, range, ticks, L, Rm, axisX } from './_lib.js';

export const name = 'convolution';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
const U=(a,b)=>x=>x>=a&&x<=b?1/(b-a):0,E1=x=>x<0?0:Math.exp(-x);
const CP={uu:{fx:U(0,1),fy:U(0,1),r:[-1.2,3.2],a:[-.3,2.3],a0:.3},u14:{fx:U(0,1),fy:U(-2,2),r:[-3.5,4.5],a:[-2.5,3.5],a0:-2},ee:{fx:E1,fy:E1,r:[-1,8],a:[0,7],a0:3}};
function mountConv(el,key,onC){const p=CP[key],S={a:p.a0};
 el.innerHTML=`<div class="sl"><label>a<span id="av"></span><input type="range" id="ca" min="${p.a[0]}" max="${p.a[1]}" step="${(p.a[1]-p.a[0])/300}" value="${p.a0}"></label></div><div class="pt">f<sub>X</sub>(x) blue · f<sub>Y</sub>(a − x) red · product green</div><svg id="ct" height="160"></svg><div class="pt">f<sub>X+Y</sub>(a): the green area, traced as a moves</div><svg id="cb" height="160"></svg><div class="read" id="cr"></div>`;
 const M=500,[lo,hi]=p.r,dx=(hi-lo)/M,xs=[];for(let i=0;i<=M;i++)xs.push(lo+i*dx);const fx=xs.map(p.fx);
 const K=200,as=[],fs=[];for(let k=0;k<=K;k++){const a=p.a[0]+(p.a[1]-p.a[0])*k/K;as.push(a);let s=0;for(let i=0;i<=M;i++)s+=fx[i]*p.fy(a-xs[i]);fs.push(s*dx)}
 const draw=()=>{const fy=xs.map(x=>p.fy(S.a-x)),pr=fx.map((v,i)=>v*fy[i]),area=pr.reduce((s,v)=>s+v,0)*dx;S.area=area;
  const sv=el.querySelector('#ct'),W=sv.clientWidth||360,X=x=>L+(x-lo)/(hi-lo)*(W-L-Rm),ym=Math.max(...fx,...xs.map(x=>p.fy(x)))*1.15,Y=y=>130-Math.min(y,ym)/ym*122,P=a=>a.map((v,i)=>(i?'L':'M')+X(xs[i])+','+Y(v)).join('');
  sv.innerHTML=`<path d="${P(pr)}L${X(hi)},130L${X(lo)},130Z" style="fill:var(--green);opacity:.6"/><path class="curve" d="${P(fx)}"/><path d="${P(fy)}" style="fill:none;stroke:var(--red);stroke-width:2.5"/>`+axisX(W,X,lo,hi,130,6)+`<line class="cur" x1="${X(S.a)}" x2="${X(S.a)}" y1="6" y2="130"/>`;
  const sb=el.querySelector('#cb'),W2=sb.clientWidth||360,[a0,a1]=p.a,X2=x=>L+(x-a0)/(a1-a0)*(W2-L-Rm),ym2=Math.max(...fs)*1.2,Y2=y=>130-y/ym2*122;let full='',done='';as.forEach((a,k)=>{const pt=X2(a)+','+Y2(fs[k]);full+=(k?'L':'M')+pt;if(a<=S.a)done+=(done?'L':'M')+pt});
  sb.innerHTML=ticks(0,ym2,3).map(t=>`<line class="grid" x1="${L}" x2="${W2-Rm}" y1="${Y2(t)}" y2="${Y2(t)}"/><text x="${L-6}" y="${Y2(t)+4}" text-anchor="end">${fmt(t,2)}</text>`).join('')+`<path d="${full}" style="fill:none;stroke:var(--line);stroke-width:2"/><path d="${done}" style="fill:none;stroke:var(--green);stroke-width:3"/>`+axisX(W2,X2,a0,a1,130,6)+`<circle cx="${X2(S.a)}" cy="${Y2(area)}" r="6" style="fill:var(--green)"/>`;
  el.querySelector('#av').textContent=fmt(S.a,2);el.querySelector('#cr').innerHTML=`<span>f<sub>X+Y</sub>(${fmt(S.a,2)}) = green area <b>${fmt(area,4)}</b></span>`;onC&&onC(S)};
 el.querySelector('#ca').oninput=e=>{S.a=+e.target.value;draw()};S.redraw=draw;draw();return S}
/* ---- end prototype code ---- */

const CASES = {"uniform-plus-uniform": "uu", "uniform-plus-wide-uniform": "u14", "exponential-plus-exponential": "ee"};

const readout = (S) => readoutOf({ a: S.a, area: S.area });

export function mount(element, params, onReadout) {
  mountConv(element, CASES[params.case], (S) => onReadout(readout(S)));
  return { destroy() {} };
}
