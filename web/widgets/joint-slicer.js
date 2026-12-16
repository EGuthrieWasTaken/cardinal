// Joint density slicer: A joint density as a heat map; drag the red slice to see f(x | y), the marginal f(x) and E[X | Y = y].
// Ported as is from the statistics prototype ("Joint, sums and limits"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, keyDrag, fmt, range, ticks, L, Rm, isDark, axisX } from './_lib.js';

export const name = 'joint-slicer';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
const J={
 xy:{x:[0,1],y:[0,1],f:(x,y)=>x+y},
 tri:{x:[0,1],y:[0,1],f:(x,y)=>y<x?8*x*y:0},
 ross:{x:[0,10],y:[0.02,4],f:(x,y)=>Math.exp(-x/y-y)/y},
 bvn:{x:[-3.6,3.6],y:[-3.6,3.6],f:(x,y,r)=>Math.exp(-(x*x-2*r*x*y+y*y)/(2*(1-r*r)))},
 disk:{x:[-1.05,1.05],y:[-1.05,1.05],f:(x,y)=>x*x+y*y<=1?1:0}};
const NJ=110;
function mountJoint(el,o,onC){const S={k:o.k,rho:o.rho??.5,j:Math.floor(NJ*(o.j0??.5)),vis:{lo:false,hi:false},G:null};
 el.innerHTML=(o.rhoSlider?`<div class="sl"><label>ρ<span id="rv"></span><input type="range" id="rr" min="-0.95" max="0.95" step="0.05" value="${S.rho}"></label></div>`:'')+`<canvas id="hc" style="display:block;width:100%;max-width:290px;aspect-ratio:1;border-radius:10px;touch-action:none;cursor:ns-resize;margin:4px auto 0"></canvas><div class="pt">conditional f(x | y), red · marginal f(x), blue dashed</div><svg id="cd" height="170"></svg><div class="read" id="jr"></div>`;
 const comp=()=>{const g=J[S.k],[x0,x1]=g.x,[y0,y1]=g.y,dx=(x1-x0)/NJ,dy=(y1-y0)/NJ,xs=[],ys=[];for(let i=0;i<NJ;i++){xs.push(x0+(i+.5)*dx);ys.push(y0+(i+.5)*dy)}
  const f=[];let tot=0;for(let j=0;j<NJ;j++){const r=[];for(let i=0;i<NJ;i++){const v=g.f(xs[i],ys[j],S.rho);r.push(v);tot+=v}f.push(r)}tot*=dx*dy;f.forEach(r=>r.forEach((v,i)=>r[i]=v/tot));
  const fX=xs.map((_,i)=>f.reduce((s,r)=>s+r[i],0)*dy),fY=f.map(r=>r.reduce((s,v)=>s+v,0)*dx);
  const EX=xs.reduce((s,x,i)=>s+x*fX[i],0)*dx,VX=xs.reduce((s,x,i)=>s+(x-EX)**2*fX[i],0)*dx,EY=ys.reduce((s,y,j)=>s+y*fY[j],0)*dy,VY=ys.reduce((s,y,j)=>s+(y-EY)**2*fY[j],0)*dy;
  let C=0;f.forEach((r,j)=>r.forEach((v,i)=>C+=(xs[i]-EX)*(ys[j]-EY)*v));C*=dx*dy;
  const cE=[],cV=[];f.forEach(r=>{const m=r.reduce((s,v)=>s+v,0);if(m<=0){cE.push(NaN);cV.push(NaN);return}const e=r.reduce((s,v,i)=>s+xs[i]*v,0)/m;cE.push(e);cV.push(r.reduce((s,v,i)=>s+(xs[i]-e)**2*v,0)/m)});
  S.G={g,xs,ys,dx,dy,f,fX,fY,rho:C/Math.sqrt(VX*VY),cE,cV,mx:Math.max(...f.flat())}};
 const draw=()=>{const G=S.G,cv=el.querySelector('#hc'),dpr=window.devicePixelRatio||1,W=cv.clientWidth||320;cv.width=W*dpr;cv.height=W*dpr;const c=cv.getContext('2d');c.setTransform(dpr,0,0,dpr,0,0);
  const dk=isDark(),lo=dk?[14,17,22]:[255,255,255],hi=dk?[77,139,255]:[10,92,255],pad=30,Sz=W-pad-6,cell=Sz/NJ;c.fillStyle=dk?'#0e1116':'#fff';c.fillRect(0,0,W,W);
  for(let j=0;j<NJ;j++)for(let i=0;i<NJ;i++){const t=Math.pow(G.f[j][i]/G.mx,.6);c.fillStyle=`rgb(${lo.map((v,k)=>Math.round(v+(hi[k]-v)*t)).join(',')})`;c.fillRect(pad+i*cell,6+(NJ-1-j)*cell,cell+.6,cell+.6)}
  const[x0,x1]=G.g.x,[y0,y1]=G.g.y,PX=x=>pad+(x-x0)/(x1-x0)*Sz,PY=y=>6+Sz-(y-y0)/(y1-y0)*Sz;
  c.strokeStyle='#ffb400';c.lineWidth=3;c.beginPath();let st=false;G.cE.forEach((e,j)=>{if(!isFinite(e)||G.fY[j]*G.dy<.0008){st=false;return}const X=PX(e),Y=PY(G.ys[j]);st?c.lineTo(X,Y):c.moveTo(X,Y);st=true});c.stroke();
  const yy=G.ys[S.j];c.strokeStyle=dk?'#ff5a52':'#e6261f';c.lineWidth=3;c.beginPath();c.moveTo(pad,PY(yy));c.lineTo(pad+Sz,PY(yy));c.stroke();
  c.fillStyle=dk?'#9aa4b2':'#5a6270';c.font='12px Figtree, sans-serif';c.textAlign='center';ticks(x0,x1,4).forEach(t=>c.fillText(fmt(t,2),PX(t),W-2));c.textAlign='right';ticks(y0,y1,4).forEach(t=>c.fillText(fmt(t,2),pad-4,PY(t)+4));c.textAlign='left';c.fillText('y',3,14);
  const sv=el.querySelector('#cd'),Wc=sv.clientWidth||360,X=x=>L+(x-x0)/(x1-x0)*(Wc-L-Rm),row=G.f[S.j],m=G.fY[S.j],cond=row.map(v=>m>0?v/m:0),ym=Math.max(...cond,...G.fX)*1.1||1,Y=y=>140-Math.min(y,ym)/ym*132,P=a=>a.map((v,i)=>(i?'L':'M')+X(G.xs[i])+','+Y(v)).join('');
  let s=`<path d="${P(cond)}L${X(G.xs[NJ-1])},140L${X(G.xs[0])},140Z" style="fill:var(--red);opacity:.2"/><path d="${P(cond)}" style="fill:none;stroke:var(--red);stroke-width:2.5"/><path d="${P(G.fX)}" style="fill:none;stroke:var(--blue);stroke-width:2;stroke-dasharray:6 4"/>`+axisX(Wc,X,x0,x1,140,5);
  const ce=G.cE[S.j];if(isFinite(ce))s+=`<path d="M${X(ce)},141l-8,14h16z" class="mean"/>`;sv.innerHTML=s;
  S.y=yy;S.ce=ce;S.cv=G.cV[S.j];if((S.j)/NJ<.15)S.vis.lo=true;if(S.j/NJ>.85)S.vis.hi=true;
  el.querySelector('#jr').innerHTML=`<span>slice y <b>${fmt(yy,2)}</b></span><span>E[X | Y = y] <b>${fmt(ce,3)}</b></span><span>Var(X | Y = y) <b>${fmt(S.cv,3)}</b></span><span>ρ(X, Y) <b>${fmt(G.rho,3)}</b></span>`;
  if(o.rhoSlider)el.querySelector('#rv').textContent=S.rho;onC&&onC(S)};
 const cv=el.querySelector('#hc');let dn=false;const at=e=>{const r=cv.getBoundingClientRect(),Sz=r.width-36;S.j=Math.max(0,Math.min(NJ-1,Math.floor((1-(e.clientY-r.top-6)/Sz)*NJ)));draw()};
 cv.addEventListener('pointerdown',e=>{dn=true;cv.setPointerCapture(e.pointerId);at(e)});cv.addEventListener('pointermove',e=>{if(dn)at(e)});cv.addEventListener('pointerup',()=>dn=false);
 if(o.rhoSlider)el.querySelector('#rr').oninput=e=>{S.rho=+e.target.value;comp();draw()};
 S.nudge=d=>{S.j=Math.max(0,Math.min(NJ-1,S.j+d));draw()};
 comp();S.redraw=draw;draw();return S}
/* ---- end prototype code ---- */

const SHAPES = {"x-plus-y": "xy", "triangle": "tri", "exponential-given-y": "ross", "bivariate-normal": "bvn", "disk": "disk"};

const readout = (S) => readoutOf({
  y: S.y, visited_low: S.vis.lo ? 1 : 0, visited_high: S.vis.hi ? 1 : 0,
  cond_mean: S.ce, cond_var: S.cv, rho: S.rho, correlation: S.G.rho,
});

export function mount(element, params, onReadout) {
  const o = { k: SHAPES[params.shape], rho: params.rho, rhoSlider: params.rho_slider, j0: params.slice };
  const S = mountJoint(element, o, (s) => onReadout(readout(s)));
  keyDrag(element.querySelector('canvas'), 'Slice height y: up and down arrow keys move it (Shift for ten steps)', (dx, dy) => S.nudge(dy));
  return { destroy() {} };
}
