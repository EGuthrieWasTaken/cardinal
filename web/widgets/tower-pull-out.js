// Pull out what is known: Three steps to E[XY] = E[Y · E[X | Y]] when E[X | Y = y] = 3y and Y ~ U(0, 2).
// Ported as is from the statistics prototype ("Conditioning, layer by layer"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { R, tex, readoutOf, fmt, range, L, Rm } from './_lib.js';

export const name = 'tower-pull-out';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
function mountPull(el,onC){const S={stage:1,y:1.2,moved:false,seen:{}};const g=y=>3*y,h=y=>3*y*y;
 el.innerHTML=`<div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">${['1 · Use what\'s given','2 · Freeze Y = y','3 · Average over Y'].map((t,i)=>`<button data-s="${i+1}">${t}</button>`).join('')}</div><div class="sl" id="pyw"><label>y<span id="pyv"></span><input type="range" id="py" min="0.05" max="2" step="0.05" value="1.2"></label></div><svg id="ps" height="230"></svg><div class="eg" id="pcap" style="font-size:16px"></div>`;
 const draw=()=>{S.seen[S.stage]=true;el.querySelectorAll('[data-s]').forEach(b=>b.style.cssText=+b.dataset.s===S.stage?'background:var(--ink);color:var(--bg);border-color:var(--ink)':'');
  el.querySelector('#pyw').hidden=S.stage===3;el.querySelector('#pyv').textContent=S.y;
  const sv=el.querySelector('#ps'),W=sv.clientWidth||360,X=y=>L+y/2*(W-L-Rm),Y=v=>200-v/12.5*190;let s=[0,4,8,12].map(t=>`<line class="grid" x1="${L}" x2="${W-Rm}" y1="${Y(t)}" y2="${Y(t)}"/><text x="${L-6}" y="${Y(t)+4}" text-anchor="end">${t}</text>`).join('');
  const path=(f)=>{let d='';for(let k=0;k<=80;k++){const y=2*k/80;d+=(k?'L':'M')+X(y)+','+Y(f(y))}return d};
  if(S.stage===3){let a=`M${X(0)},200`;for(let k=0;k<=80;k++){const y=2*k/80;a+=`L${X(y)},${Y(h(y)/2)}`}s+=`<path d="${a}L${X(2)},200Z" style="fill:var(--blue);opacity:.25"/><path d="${path(y=>h(y)/2)}" style="fill:none;stroke:var(--blue);stroke-width:2;stroke-dasharray:6 4"/>`}
  s+=`<path d="${path(g)}" style="fill:none;stroke:var(--amber);stroke-width:3"/><text x="${X(2)-4}" y="${Y(6)-6}" text-anchor="end" style="fill:#b57f00;font-weight:700">E[X | Y=y] = 3y</text>`;
  if(S.stage>=2)s+=`<path d="${path(h)}" style="fill:none;stroke:var(--blue);stroke-width:3"/><text x="${X(1.75)}" y="${Y(h(1.75))-8}" text-anchor="end" style="fill:var(--blue);font-weight:700">E[XY | Y=y] = y·3y</text>`;
  if(S.stage<3){s+=`<line class="cur" x1="${X(S.y)}" x2="${X(S.y)}" y1="8" y2="200"/><circle cx="${X(S.y)}" cy="${Y(g(S.y))}" r="6" style="fill:var(--amber);stroke:var(--ink)"/>`;if(S.stage===2)s+=`<circle cx="${X(S.y)}" cy="${Y(h(S.y))}" r="6" style="fill:var(--blue)"/>`}
  s+=`<line class="ax" x1="${L}" x2="${W-Rm}" y1="200" y2="200"/>`+[0,.5,1,1.5,2].map(t=>`<text x="${X(t)}" y="216" text-anchor="middle">${t}</text>`).join('')+`<text x="${W-Rm}" y="229" text-anchor="end">y  (Y ~ U(0, 2), density ½)</text>`;sv.innerHTML=s;
  const cap=el.querySelector('#pcap'),y=S.y;
  cap.innerHTML=S.stage===1?R`<b>What the problem gives you:</b> the group average \(E[X\mid Y=y]=3y\), the amber line. <b>What it asks:</b> \(E[XY]\). There's no joint density, so you can't integrate \(xy\,f(x,y)\). You need a way to turn "E[XY]" into something built from the amber line.`
   :S.stage===2?R`<b>Freeze Y at y = ${y}.</b> Inside that group, Y isn't random any more: it's the number ${y}. So the average of XY in that group is ${y} × (average of X in that group) \(= ${y}\times3(${y}) = ${fmt(h(y),3)}\), the blue point. Slide y: the blue curve \(y\cdot3y=3y^2\) is the amber line multiplied by y. That's \(E[XY\mid Y=y]=y\cdot E[X\mid Y=y]\), and it uses only the given formula.`
   :R`<b>Average the blue curve over Y</b> (the tower property). Weight it by Y's density ½: the shaded area is \(\int_0^2 3y^2\cdot\tfrac12\,dy=4\). In symbols, \(E[XY]=E\big[Y\cdot E[X\mid Y]\big]=E[3Y^2]=3E[Y^2]=3\cdot\tfrac43=4\).`;
  tex(cap);onC&&onC(S)};
 el.querySelectorAll('[data-s]').forEach(b=>b.onclick=()=>{S.stage=+b.dataset.s;draw()});el.querySelector('#py').oninput=e=>{S.y=+e.target.value;if(S.stage===2)S.moved=true;draw()};
 S.redraw=draw;draw();return S}
/* ---- end prototype code ---- */

const readout = (S) => readoutOf({
  stage: S.stage, y: S.y, moved: S.moved ? 1 : 0,
  seen_1: S.seen[1] ? 1 : 0, seen_2: S.seen[2] ? 1 : 0, seen_3: S.seen[3] ? 1 : 0,
});

export function mount(element, params, onReadout) {
  mountPull(element, (S) => onReadout(readout(S)));
  return { destroy() {} };
}
