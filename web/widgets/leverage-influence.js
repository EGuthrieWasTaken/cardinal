// Leverage and influence: Twelve points and their least-squares line. Drag one point (or move it with the arrow keys) and watch its leverage, deleted t and Cook's D against their cutoffs.
// Ported as is from the statistics prototype ("Regression you can push"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, keyDrag, fmt, L, Rm, axisX, gridY, tq, fq } from './_lib.js';

export const name = 'leverage-influence';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
const BASE=[[1,3.1],[2,4.4],[2.8,4.9],[3.5,6.2],[4.1,6.0],[4.9,7.4],[5.6,7.9],[6.2,8.8],[7,9.1],[7.7,10.4],[8.5,10.8],[9.2,12.1]];
const fit1=P=>{const n=P.length,mx=P.reduce((s,p)=>s+p[0],0)/n,my=P.reduce((s,p)=>s+p[1],0)/n,sxx=P.reduce((s,p)=>s+(p[0]-mx)**2,0),b1=P.reduce((s,p)=>s+(p[0]-mx)*(p[1]-my),0)/sxx;return{b0:my-b1*mx,b1,mx,sxx}};
function mountDiag(el,o,onC){const S={pts:BASE.map(p=>[...p]),sel:o.sel};if(o.move)S.pts[o.sel]=[...o.move];
 el.innerHTML=`<svg id="ds" height="250"></svg><div class="pt">Cook's D, one bar per case (dashed: cutoff)</div><svg id="dc" height="80"></svg><div class="read" id="dr"></div>`;
 const n=12,p=2,hcut=2*p/n,tcut=tq(1-.05/(2*n),n-p-1),dcut=fq(.5,p,n-p);Object.assign(S,{hcut,tcut,dcut});
 const draw=()=>{const P=S.pts,F=fit1(P),e=P.map(q=>q[1]-F.b0-F.b1*q[0]),SSE=e.reduce((s,v)=>s+v*v,0),MSE=SSE/(n-p),h=P.map(q=>1/n+(q[0]-F.mx)**2/F.sxx),t=e.map((v,i)=>v*Math.sqrt((n-p-1)/(SSE*(1-h[i])-v*v))),D=e.map((v,i)=>v*v/(p*MSE)*h[i]/(1-h[i])**2);
  const Fm=fit1(P.filter((_,i)=>i!==S.sel)),sv=el.querySelector('#ds'),W=sv.clientWidth||360,xl=0,xh=18,yl=-2,yh=22,X=x=>L+(x-xl)/(xh-xl)*(W-L-Rm),Y=y=>225-(y-yl)/(yh-yl)*218;
  let s=gridY(W,Y,yl,yh,5)+`<line x1="${X(xl)}" x2="${X(xh)}" y1="${Y(Fm.b0)}" y2="${Y(Fm.b0+Fm.b1*xh)}" style="stroke:var(--mute);stroke-width:2;stroke-dasharray:6 5"/><line x1="${X(xl)}" x2="${X(xh)}" y1="${Y(F.b0)}" y2="${Y(F.b0+F.b1*xh)}" style="stroke:var(--blue);stroke-width:3"/>`;
  s+=P.map((q,i)=>{const red=D[i]>dcut,me=i===S.sel;return `<circle cx="${X(q[0])}" cy="${Y(q[1])}" r="${5+h[i]*22}" style="fill:${red?'var(--red)':'var(--blue)'};fill-opacity:${me?.55:.25};stroke:${me?'var(--ink)':red?'var(--red)':'var(--blue)'};stroke-width:${me?3:1.2}"/>`}).join('')+axisX(W,X,xl,xh,225,6);
  const q=P[S.sel];s+=`<text x="${X(q[0])}" y="${Y(q[1])-12-h[S.sel]*22}" text-anchor="middle" style="fill:var(--ink);font-weight:700">drag me</text>`;sv.innerHTML=s;
  const cb=el.querySelector('#dc'),Wc=cb.clientWidth||360,dm=Math.max(dcut*1.4,...D),bw=(Wc-L-Rm)/n,Yc=v=>68-Math.min(v,dm)/dm*62;
  cb.innerHTML=D.map((v,i)=>`<rect x="${L+i*bw+2}" y="${Yc(v)}" width="${bw-4}" height="${68-Yc(v)}" style="fill:${v>dcut?'var(--red)':'var(--bluep)'};stroke:${i===S.sel?'var(--ink)':'none'};stroke-width:2"/>`).join('')+`<line x1="${L}" x2="${Wc-RM}" y1="${Yc(dcut)}" y2="${Yc(dcut)}" style="stroke:var(--red);stroke-dasharray:4 3"/><line class="ax" x1="${L}" x2="${Wc-Rm}" y1="68" y2="68"/>`;
  const i=S.sel;Object.assign(S,{h:h[i],t:t[i],D:D[i],e:e[i],x:q[0],y:q[1],slope:F.b1,slopeWithout:Fm.b1});const fl=(c,v)=>c?`<b style="color:var(--red)">${v}</b>`:`<b>${v}</b>`;
  el.querySelector('#dr').innerHTML=`<span>leverage h ${fl(h[i]>hcut,fmt(h[i],3))} (cut ${fmt(hcut,3)})</span><span>deleted t ${fl(Math.abs(t[i])>tcut,fmt(t[i],2))} (cut ${fmt(tcut,2)})</span><span>Cook's D ${fl(D[i]>dcut,fmt(D[i],3))} (cut ${fmt(dcut,3)})</span><span>slope ${fmt(F.b1,3)}; without it ${fmt(Fm.b1,3)}</span>`;onC&&onC(S)};
 const sv=el.querySelector('#ds');let dn=false;const at=e=>{const r=sv.getBoundingClientRect();S.pts[S.sel]=[Math.max(.2,Math.min(17.8,(e.clientX-r.left-L)/(r.width-L-Rm)*18)),Math.max(-2,Math.min(22,-2+(225-(e.clientY-r.top))/218*24))];draw()};
 sv.addEventListener('pointerdown',e=>{dn=true;sv.setPointerCapture(e.pointerId);at(e)});sv.addEventListener('pointermove',e=>{if(dn)at(e)});sv.addEventListener('pointerup',()=>dn=false);
 S.nudge=(dx,dy)=>{const q=S.pts[S.sel];S.pts[S.sel]=[Math.max(.2,Math.min(17.8,q[0]+dx)),Math.max(-2,Math.min(22,q[1]+dy))];draw()};
 S.redraw=draw;draw();return S}
const RM=Rm;
/* ---- end prototype code ---- */

const readout = (S) => readoutOf({
  x: S.x, y: S.y, leverage: S.h, deleted_t: S.t, cooks_d: S.D, residual: S.e,
  slope: S.slope, slope_without: S.slopeWithout,
  leverage_vs_cutoff: S.h / S.hcut, t_vs_cutoff: Math.abs(S.t) / S.tcut, cooks_vs_cutoff: S.D / S.dcut,
});

export function mount(element, params, onReadout) {
  const S = mountDiag(element, { sel: params.point, move: params.start }, (s) => onReadout(readout(s)));
  keyDrag(element.querySelector('#ds'), 'Selected point: arrow keys move it (Shift for ten steps)',
    (dx, dy) => S.nudge(dx * 0.2, dy * 0.5), 'group');
  return { destroy() {} };
}
