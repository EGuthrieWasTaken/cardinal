// Shared helpers for the widgets: number formatting, axis ticks, special functions,
// a few plot helpers and the keyboard-drag helper. Ported from the statistics
// prototype's shared library; the code is the prototype's, only exported.
import katex from '../vendor/katex/katex.mjs';
import { scanTex } from '../js/text.js';

export const R = String.raw;

/** Render the TeX in `\( \)` and `\[ \]` found in the text of `el` and its children. */
export const tex = (el) => {
  const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const node of nodes) {
    const text = node.nodeValue;
    const spans = scanTex(text);
    if (!spans.length) continue;
    const frag = document.createDocumentFragment();
    let at = 0;
    for (const s of spans) {
      if (s.start > at) frag.append(text.slice(at, s.start));
      const span = document.createElement('span');
      try {
        span.innerHTML = katex.renderToString(s.content, { displayMode: s.display, throwOnError: false });
      } catch {
        span.textContent = text.slice(s.start, s.end);
      }
      frag.append(span);
      at = s.end;
    }
    if (at < text.length) frag.append(text.slice(at));
    node.replaceWith(frag);
  }
};

/** Keep numbers that are finite and strings; widgets report these as their readout. */
export const readoutOf = (obj) => {
  const out = {};
  for (const [k, v] of Object.entries(obj)) {
    if (typeof v === 'number' ? Number.isFinite(v) : typeof v === 'string') out[k] = v;
  }
  return out;
};

/**
 * Make a plot element operable from the keyboard: focusable, announced as `role`,
 * and its arrow keys (Shift or Page Up/Down for ten steps) call `move(dx, dy)`.
 * `data-keys` keeps the card-to-card arrow keys out of the way while it has focus.
 */
export const keyDrag = (node, label, move, role = 'slider') => {
  node.setAttribute('tabindex', '0');
  node.setAttribute('role', role);
  node.setAttribute('aria-label', label);
  node.setAttribute('data-keys', '');
  node.addEventListener('keydown', (e) => {
    const big = e.shiftKey ? 10 : 1;
    const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1],
               PageUp: [0, 10], PageDown: [0, -10] }[e.key];
    if (!d) return;
    e.preventDefault();
    move(d[0] * (d[0] ? big : 1), d[1] * (Math.abs(d[1]) === 10 ? 1 : big));
  });
};

const fmt=(v,d=4)=>{if(!isFinite(v))return '—';const a=Math.abs(v);if(a!==0&&(a<1e-4||a>=1e5))return v.toExponential(2);return (+v.toFixed(d)).toString()};
const range=(a,b)=>{const r=[];for(let i=a;i<=b;i++)r.push(i);return r};
const ticks=(lo,hi,n=6)=>{const span=hi-lo,st=Math.pow(10,Math.floor(Math.log10(span/n)));const err=n/span*st;const m=err<=.15?10:err<=.35?5:err<=.75?2:1;const s=st*m;const r=[];for(let v=Math.ceil(lo/s)*s;v<=hi+1e-9;v+=s)r.push(+v.toFixed(10));return r};
const L=40,Rm=14;

/* ---------- special functions ---------- */
const LC=[0.99999999999980993,676.5203681218851,-1259.1392167224028,771.32342877765313,-176.61502916214059,12.507343278686905,-0.13857109526572012,9.9843695780195716e-6,1.5056327351493116e-7];
const lg=x=>{if(x<0.5)return Math.log(Math.PI/Math.abs(Math.sin(Math.PI*x)))-lg(1-x);x-=1;let a=LC[0];const t=x+7.5;for(let i=1;i<9;i++)a+=LC[i]/(x+i);return 0.5*Math.log(2*Math.PI)+(x+0.5)*Math.log(t)-t+Math.log(a)};
const lC=(n,k)=>lg(n+1)-lg(k+1)-lg(n-k+1);
const erf=x=>{const s=Math.sign(x);x=Math.abs(x);const t=1/(1+0.3275911*x);return s*(1-(((((1.061405429*t-1.453152027)*t)+1.421413741)*t-0.284496736)*t+0.254829592)*t*Math.exp(-x*x))};
const Phi=z=>0.5*(1+erf(z/Math.SQRT2));
const T=1e-300;
const gammp=(a,x)=>{if(x<=0)return 0;const ln=-x+a*Math.log(x)-lg(a);if(x<a+1){let ap=a,s=1/a,d=s;for(let n=0;n<600;n++){ap++;d*=x/ap;s+=d;if(Math.abs(d)<Math.abs(s)*1e-13)break}return s*Math.exp(ln)}let b=x+1-a,c=1/T,d=1/b,h=d;for(let i=1;i<600;i++){const an=-i*(i-a);b+=2;d=an*d+b;if(Math.abs(d)<T)d=T;c=b+an/c;if(Math.abs(c)<T)c=T;d=1/d;const del=d*c;h*=del;if(Math.abs(del-1)<1e-13)break}return 1-Math.exp(ln)*h};
const bcf=(a,b,x)=>{const qab=a+b,qap=a+1,qam=a-1;let c=1,d=1-qab*x/qap;if(Math.abs(d)<T)d=T;d=1/d;let h=d;for(let m=1;m<=400;m++){const m2=2*m;let aa=m*(b-m)*x/((qam+m2)*(a+m2));d=1+aa*d;if(Math.abs(d)<T)d=T;c=1+aa/c;if(Math.abs(c)<T)c=T;d=1/d;h*=d*c;aa=-(a+m)*(qab+m)*x/((a+m2)*(qap+m2));d=1+aa*d;if(Math.abs(d)<T)d=T;c=1+aa/c;if(Math.abs(c)<T)c=T;d=1/d;const del=d*c;h*=del;if(Math.abs(del-1)<1e-13)break}return h};
const ibeta=(a,b,x)=>{if(x<=0)return 0;if(x>=1)return 1;const bt=Math.exp(lg(a+b)-lg(a)-lg(b)+a*Math.log(x)+b*Math.log(1-x));return x<(a+1)/(a+b+2)?bt*bcf(a,b,x)/a:1-bt*bcf(b,a,1-x)/b};

/* ---------- plot helpers ---------- */
const isDark=()=>{const t=document.documentElement.dataset.theme;return t==='dark'||(t!=='light'&&matchMedia('(prefers-color-scheme: dark)').matches)};
const axisX=(W,X,lo,hi,y,n)=>`<line class="ax" x1="${L}" x2="${W-Rm}" y1="${y}" y2="${y}"/>`+ticks(lo,hi,n).map(t=>`<text x="${X(t)}" y="${y+16}" text-anchor="middle">${fmt(t,2)}</text>`).join('');
const gridY=(W,Y,lo,hi,n)=>ticks(lo,hi,n).map(v=>`<line class="grid" x1="${L}" x2="${W-Rm}" y1="${Y(v)}" y2="${Y(v)}"/><text x="${L-6}" y="${Y(v)+4}" text-anchor="end">${fmt(v,2)}</text>`).join('');
const barsH=rows=>{const mx=Math.max(...rows.map(r=>r[1]))||1;return `<div style="display:grid;gap:6px;margin:8px 0">`+rows.map(r=>`<div style="display:grid;grid-template-columns:130px minmax(0,1fr) 56px;gap:8px;align-items:center;font-size:14px"><span>${r[0]}</span><i style="display:block;height:14px;border-radius:4px;width:${Math.max(0,r[1])/mx*100}%;background:${r[2]}"></i><b>${fmt(r[1],3)}</b></div>`).join('')+`</div>`};
const rn=()=>{let u=0,v=0;while(!u)u=Math.random();while(!v)v=Math.random();return Math.sqrt(-2*Math.log(u))*Math.cos(2*Math.PI*v)};
const pois=m=>{if(m>40)return Math.max(0,Math.round(m+Math.sqrt(m)*rn()));const Lm=Math.exp(-m);let k=0,p=1;do{k++;p*=Math.random()}while(p>Lm);return k-1};

/* ---------- regression helpers ---------- */
const tcdf=(t,v)=>{const x=v/(v+t*t),p=.5*ibeta(v/2,.5,x);return t>0?1-p:p};
const fcdf=(f,a,b)=>f<=0?0:ibeta(a/2,b/2,a*f/(a*f+b));
const inv=(cdf,p,lo,hi)=>{for(let i=0;i<80;i++){const m=(lo+hi)/2;cdf(m)<p?lo=m:hi=m}return(lo+hi)/2};
const tq=(p,v)=>inv(t=>tcdf(t,v),p,-60,60),fq=(p,a,b)=>inv(f=>fcdf(f,a,b),p,0,200);
const rng=s=>()=>{s|=0;s=s+0x6D2B79F5|0;let t=Math.imul(s^s>>>15,1|s);t=t+Math.imul(t^t>>>7,61|t)^t;return((t^t>>>14)>>>0)/4294967296};
const gauss=r=>{let u=0;while(!u)u=r();return Math.sqrt(-2*Math.log(u))*Math.cos(2*Math.PI*r())};
const solve=(A,b)=>{const n=A.length,M=A.map((r,i)=>[...r,...A.map((_,j)=>i===j?1:0)]);for(let c=0;c<n;c++){let p=c;for(let r=c+1;r<n;r++)if(Math.abs(M[r][c])>Math.abs(M[p][c]))p=r;[M[c],M[p]]=[M[p],M[c]];const d=M[c][c];for(let k=0;k<2*n;k++)M[c][k]/=d;for(let r=0;r<n;r++)if(r!==c){const f=M[r][c];for(let k=0;k<2*n;k++)M[r][k]-=f*M[c][k]}}const Inv=M.map(r=>r.slice(n));return{inv:Inv,x:Inv.map(r=>r.reduce((s,v,j)=>s+v*b[j],0))}};
const ols=(X,y)=>{const k=X[0].length,XtX=[...Array(k)].map((_,i)=>[...Array(k)].map((_,j)=>X.reduce((s,r)=>s+r[i]*r[j],0))),Xty=[...Array(k)].map((_,i)=>X.reduce((s,r,n)=>s+r[i]*y[n],0));const{inv,x}=solve(XtX,Xty);const fit=X.map(r=>r.reduce((s,v,j)=>s+v*x[j],0));return{b:x,inv,sse:y.reduce((s,v,i)=>s+(v-fit[i])**2,0),df:y.length-k}};

export { fmt, range, ticks, L, Rm, lg, lC, erf, Phi, gammp, bcf, ibeta, isDark, axisX, gridY, barsH, rn, pois,
         tcdf, fcdf, inv, tq, fq, rng, gauss, solve, ols };
