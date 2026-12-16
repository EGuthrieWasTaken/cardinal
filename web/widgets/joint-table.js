// Joint table: A joint pmf of coffee drunk (X) and sleep (Y): tap a row to see the conditional distribution of X against the marginal.
// Ported as is from the statistics prototype ("Joint, sums and limits"): the code between the markers is the
// prototype's own, plus a keyboard hook. The adapter below maps card parameters, the readout and
// keyboard control onto it.
import { schemaFor } from './_schema.js';
import { readoutOf, fmt, L, Rm } from './_lib.js';

export const name = 'joint-table';
export const schema = await schemaFor(import.meta.url);

/* ---- prototype code ---- */
const TB={P:[[.10,.20,.20],[.30,.15,.05]],rows:['Slept badly (Y = 0)','Slept well (Y = 1)'],short:['Slept badly','Slept well']};
function mountTable(el,onC){const S={sel:'all',seen:{0:false,1:false}};const P=TB.P,pX=[0,1,2].map(j=>P[0][j]+P[1][j]);
 el.innerHTML=`<div style="overflow-x:auto"><table style="border-collapse:collapse;width:100%;font-size:15px;text-align:center"><thead><tr><th style="text-align:left;padding:6px">tap a row</th><th>X=0</th><th>X=1</th><th>X=2</th><th>total</th></tr></thead><tbody id="tbb"></tbody></table></div><div class="pt" id="tlab"></div><svg id="tsv" height="170"></svg><div class="read" id="trd"></div>`;
 const draw=()=>{const rowsel=S.sel;
  el.querySelector('#tbb').innerHTML=P.map((r,i)=>`<tr data-r="${i}" tabindex="0" role="button" style="cursor:pointer;border-top:1px solid var(--line);background:${rowsel===i?'var(--bluep)':'transparent'}"><td style="text-align:left;padding:8px 6px;font-weight:700">${TB.short[i]}</td>${r.map(v=>`<td>${v.toFixed(2)}</td>`).join('')}<td><b>${(r[0]+r[1]+r[2]).toFixed(2)}</b></td></tr>`).join('')+`<tr data-r="all" tabindex="0" role="button" style="cursor:pointer;border-top:2px solid var(--ink);background:${rowsel==='all'?'var(--bluep)':'transparent'}"><td style="text-align:left;padding:8px 6px;font-weight:700">Everyone</td>${pX.map(v=>`<td><b>${v.toFixed(2)}</b></td>`).join('')}<td><b>1.00</b></td></tr>`;
  el.querySelectorAll('#tbb tr').forEach(tr=>tr.onclick=()=>{const r=tr.dataset.r;S.sel=r==='all'?'all':+r;if(S.sel!=='all')S.seen[S.sel]=true;draw()});
  const dist=rowsel==='all'?pX:P[rowsel].map(v=>v/(P[rowsel][0]+P[rowsel][1]+P[rowsel][2]));
  const sv=el.querySelector('#tsv'),W=sv.clientWidth||360,X=k=>L+(k+.5)/3*(W-L-Rm),Y=y=>140-y/0.7*130,bw=Math.min(70,(W-L-Rm)/3*.55);
  sv.innerHTML=[0,.2,.4,.6].map(t=>`<line class="grid" x1="${L}" x2="${W-Rm}" y1="${Y(t)}" y2="${Y(t)}"/><text x="${L-6}" y="${Y(t)+4}" text-anchor="end">${t}</text>`).join('')+dist.map((v,k)=>`<rect class="bar" x="${X(k)-bw/2}" y="${Y(v)}" width="${bw}" height="${140-Y(v)}"/><text x="${X(k)}" y="${Y(v)-6}" text-anchor="middle" style="fill:var(--ink);font-weight:700">${fmt(v,2)}</text>`).join('')+(rowsel==='all'?'':pX.map((v,k)=>`<rect x="${X(k)-bw/2}" y="${Y(v)}" width="${bw}" height="${140-Y(v)}" style="fill:none;stroke:var(--ink);stroke-width:2;stroke-dasharray:5 4"/>`).join(''))+`<line class="ax" x1="${L}" x2="${W-Rm}" y1="140" y2="140"/>`+[0,1,2].map(k=>`<text x="${X(k)}" y="158" text-anchor="middle">X = ${k}</text>`).join('');
  el.querySelector('#tlab').textContent=rowsel==='all'?'Distribution of X for everyone: the marginal (column totals)':`Distribution of X given ${TB.rows[rowsel]}: the row divided by its total. Dashed: everyone, for comparison`;
  const e=dist.reduce((s,v,k)=>s+k*v,0);el.querySelector('#trd').innerHTML=`<span>${rowsel==='all'?'E[X]':`E[X | Y = ${rowsel}]`} <b>${fmt(e,3)}</b></span>`;S.e=e;onC&&onC(S)};
 S.redraw=draw;draw();return S}
/* ---- end prototype code ---- */

const readout = (S) => readoutOf({
  selected: S.sel === 'all' ? -1 : S.sel, seen_row_0: S.seen[0] ? 1 : 0, seen_row_1: S.seen[1] ? 1 : 0, mean: S.e,
});

export function mount(element, params, onReadout) {
  const S = mountTable(element, (s) => onReadout(readout(s)));
  const body = element.querySelector('#tbb');
  body.addEventListener('keydown', (e) => {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const row = e.target.closest('tr[data-r]');
    if (!row) return;
    e.preventDefault();
    const r = row.dataset.r;
    row.click();
    body.querySelector(`tr[data-r="${r}"]`)?.focus();   // the rows are redrawn: keep the focus on the same row
  });
  return { destroy() {} };
}
