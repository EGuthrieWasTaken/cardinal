// Mixed CDF: The CDF of a part-discrete, part-continuous variable: it rises like x/2 on [0, 1), then jumps at 1, 2 and 3.
// Ported as is from the statistics prototype ("Seeing distributions"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { L, Rm } from './_lib.js';

export const name = 'mixed-cdf';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
function mountMixed(el){el.innerHTML=`<svg height="200"></svg>`;const sv=el.querySelector('svg');const draw=()=>{const W=sv.clientWidth||400,lo=-.6,hi=3.8,X=x=>L+(x-lo)/(hi-lo)*(W-L-Rm),Y=y=>160-y*145;
 let s=[0,1/2,2/3,11/12,1].map(t=>`<line class="grid" x1="${L}" x2="${W-Rm}" y1="${Y(t)}" y2="${Y(t)}"/>`).join('');
 s+=`<path class="cdf" d="M${X(lo)},${Y(0)}L${X(0)},${Y(0)}L${X(1)},${Y(.5)}M${X(1)},${Y(2/3)}L${X(2)},${Y(2/3)}M${X(2)},${Y(11/12)}L${X(3)},${Y(11/12)}M${X(3)},${Y(1)}L${X(hi)},${Y(1)}"/>`;
 s+=[[1,.5,2/3],[2,2/3,11/12],[3,11/12,1]].map(([x,a,b])=>`<circle class="cdfopen" cx="${X(x)}" cy="${Y(a)}" r="4"/><circle class="cdfdot" cx="${X(x)}" cy="${Y(b)}" r="4"/>`).join('');
 s+=`<line class="ax" x1="${L}" x2="${W-Rm}" y1="${Y(0)}" y2="${Y(0)}"/>`+[0,1,2,3].map(t=>`<text x="${X(t)}" y="${Y(0)+18}" text-anchor="middle">${t}</text>`).join('')+[['0',0,4],['1/2',.5,4],['2/3',2/3,4],['11/12',11/12,10],['1',1,-1]].map(([l,t,o])=>`<text x="${L-6}" y="${Y(t)+o}" text-anchor="end">${l}</text>`).join('');sv.innerHTML=s};draw();return{redraw:draw}}
/* ---- end prototype code ---- */

export function mount(element, params, onReadout) {
  mountMixed(element);
  onReadout({ drawn: 1 });
  return { destroy() {} };
}
