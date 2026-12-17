"""Build the self-contained interactive HTML dashboard.

No external CDN, fonts or images: CSS/JS are inline and the (synthetic)
clean dataset is embedded as JSON, so ``report/dashboard.html`` works
offline by double-clicking it. Role / work-mode / experience-band filters
recompute every KPI and SVG chart in the browser.
"""
from __future__ import annotations

import json

_CSS = """
:root{--bg:#0f172a;--card:#1e293b;--ink:#e2e8f0;--muted:#94a3b8;
--accent:#38bdf8;--accent2:#f472b6;--border:#334155}
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,
'Segoe UI',Arial,sans-serif;background:var(--bg);color:var(--ink)}
header{padding:28px 32px 8px}h1{margin:0 0 6px;font-size:26px}
.sub{color:var(--muted);max-width:900px;line-height:1.5}
.badge{display:inline-block;background:#7c2d12;color:#fed7aa;border-radius:999px;
padding:2px 10px;font-size:12px;font-weight:600;margin-left:8px;vertical-align:middle}
.filters{display:flex;flex-wrap:wrap;gap:14px;padding:16px 32px;align-items:end}
.filters label{display:flex;flex-direction:column;gap:5px;font-size:12px;
text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
select{background:var(--card);color:var(--ink);border:1px solid var(--border);
border-radius:8px;padding:8px 10px;font-size:14px;min-width:190px}
button{background:var(--accent);border:0;border-radius:8px;padding:9px 16px;
font-weight:600;cursor:pointer}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));
gap:14px;padding:8px 32px}
.kpi,.card{background:var(--card);border:1px solid var(--border);
border-radius:14px;padding:16px}
.kpi .label{color:var(--muted);font-size:12px;text-transform:uppercase;
letter-spacing:.06em}.kpi .value{font-size:28px;font-weight:700;margin-top:4px}
.kpi .note{color:var(--muted);font-size:12px;margin-top:2px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));
gap:14px;padding:14px 32px 32px}
.card h2{margin:0 0 4px;font-size:16px}.card p{color:var(--muted);
font-size:13px;margin:0 0 10px}svg{width:100%;height:auto;display:block}
footer{padding:0 32px 28px;color:var(--muted);font-size:13px;line-height:1.6}
@media(max-width:560px){.grid{grid-template-columns:1fr}
header,.filters,.kpis,.grid,footer{padding-left:16px;padding-right:16px}}
"""

_JS = r"""
const DATA = JSON.parse(document.getElementById('data').textContent);
const $ = id => document.getElementById(id);
const BANDS = ['0-1 years (Entry)','2-3 years','4-5 years','6-8 years','9+ years'];
function pct(values, p){ if(!values.length) return null;
  const xs=[...values].sort((a,b)=>a-b), r=(p/100)*(xs.length-1),
  lo=Math.floor(r), hi=Math.ceil(r);
  return lo===hi ? xs[lo] : xs[lo]+(xs[hi]-xs[lo])*(r-lo); }
const mean = xs => xs.length ? xs.reduce((a,b)=>a+b,0)/xs.length : null;
const fmt = (v,d=1) => v===null||v===undefined||isNaN(v) ? '—' : v.toFixed(d);
function fillOptions(id, values){ const sel=$(id);
  sel.innerHTML='<option value="">All</option>'+
    values.map(v=>`<option>${v}</option>`).join(''); }
function filtered(){ const role=$('f-role').value, mode=$('f-mode').value,
  band=$('f-band').value;
  return DATA.filter(r=>(!role||r.role===role)&&(!mode||r.work_mode===mode)
    &&(!band||r.experience_band===band)); }
function barChart(el, items, unit){ // items: [label, value]
  if(!items.length){ el.innerHTML='<p>No data for this filter.</p>'; return; }
  const W=640,rowH=30,labelW=210,max=Math.max(...items.map(i=>i[1]))||1,
        H=14+rowH*items.length;
  el.innerHTML=`<svg viewBox="0 0 ${W} ${H}" role="img">`+items.map(([label,v],i)=>{
    const y=8+i*rowH, w=(W-labelW-80)*(v/max);
    return `<text x="${labelW-8}" y="${y+15}" text-anchor="end" font-size="12"
      fill="#cbd5e1">${label}</text>
      <rect x="${labelW}" y="${y}" width="${w}" height="19" rx="4" fill="#38bdf8"/>
      <text x="${labelW+w+7}" y="${y+15}" font-size="12" fill="#e2e8f0">
      ${fmt(v, unit===' LPA'?1:0)}${unit}</text>`;}).join('')+'</svg>'; }
function lineChart(el, labels, values, unit){
  if(values.length<2){ el.innerHTML='<p>Not enough months for this filter.</p>';
    return; }
  const W=640,H=260,L=48,R=16,T=16,B=34;
  let lo=Math.min(...values), hi=Math.max(...values);
  const pad=(hi-lo)*0.15||1; lo-=pad; hi+=pad;
  const X=i=>L+(W-L-R)*i/(values.length-1),
        Y=v=>T+(H-T-B)*(1-(v-lo)/(hi-lo));
  const pts=values.map((v,i)=>`${X(i)},${Y(v)}`).join(' ');
  // least-squares trend line
  const n=values.length, mx=(n-1)/2, my=mean(values);
  const slope=values.reduce((s,v,i)=>s+(i-mx)*(v-my),0)/
              values.reduce((s,v,i)=>s+(i-mx)**2,0);
  const trend=[0,n-1].map(i=>`${X(i)},${Y(my+slope*(i-mx))}`).join(' ');
  el.innerHTML=`<svg viewBox="0 0 ${W} ${H}" role="img">
    <text x="${L-6}" y="${T+4}" text-anchor="end" font-size="11" fill="#94a3b8">${fmt(hi,0)}${unit}</text>
    <text x="${L-6}" y="${H-B}" text-anchor="end" font-size="11" fill="#94a3b8">${fmt(lo,0)}${unit}</text>
    <polyline points="${trend}" fill="none" stroke="#f472b6" stroke-width="2" stroke-dasharray="6 4"/>
    <polyline points="${pts}" fill="none" stroke="#38bdf8" stroke-width="2.5"/>
    ${values.map((v,i)=>`<circle cx="${X(i)}" cy="${Y(v)}" r="3.5" fill="#38bdf8"><title>${labels[i]}: ${fmt(v)}${unit}</title></circle>`).join('')}
    ${labels.map((l,i)=>`<text x="${X(i)}" y="${H-12}" text-anchor="middle" font-size="10" fill="#94a3b8">${l.slice(2)}</text>`).join('')}
    </svg>`; }
function groupMedian(rows, key, order){
  const groups={}; rows.forEach(r=>{ if(r.salary_lpa!==null)
    (groups[r[key]]=groups[r[key]]||[]).push(r.salary_lpa); });
  let items=Object.entries(groups).map(([k,v])=>[k,pct(v,50)]);
  if(order) items.sort((a,b)=>order.indexOf(a[0])-order.indexOf(b[0]));
  else items.sort((a,b)=>b[1]-a[1]);
  return items; }
function render(){
  const rows=filtered(), salaries=rows.map(r=>r.salary_lpa).filter(v=>v!==null);
  $('k-postings').textContent=rows.length.toLocaleString('en-IN');
  $('k-postings-note').textContent=
    `${fmt(100*rows.length/DATA.length)}% of ${DATA.length.toLocaleString('en-IN')} postings`;
  $('k-median').textContent=fmt(pct(salaries,50))+' LPA';
  $('k-iqr').textContent=`IQR ${fmt(pct(salaries,25))}–${fmt(pct(salaries,75))} · p90 ${fmt(pct(salaries,90))}`;
  $('k-remote').textContent=fmt(100*mean(rows.map(r=>r.work_mode==='Remote')))+'%';
  $('k-entry').textContent=fmt(100*mean(rows.map(r=>r.experience_years<=1)))+'%';
  $('k-applicants').textContent=fmt(mean(rows.map(r=>r.applicants)),0);
  barChart($('c-role'), groupMedian(rows,'role'), ' LPA');
  barChart($('c-band'), groupMedian(rows,'experience_band',BANDS), ' LPA');
  barChart($('c-city'), groupMedian(rows,'city'), ' LPA');
  const skills={}; rows.forEach(r=>r.skills.split(';').map(s=>s.trim())
    .filter(Boolean).forEach(s=>skills[s]=(skills[s]||0)+1));
  barChart($('c-skills'), Object.entries(skills).sort((a,b)=>b[1]-a[1]).slice(0,10), '');
  const months=[...new Set(DATA.map(r=>r.posted_date.slice(0,7)))].sort();
  const share=months.map(m=>{ const mr=rows.filter(r=>r.posted_date.startsWith(m));
    return mr.length?100*mean(mr.map(r=>r.work_mode==='Remote')):null; });
  const keep=months.map((m,i)=>[m,share[i]]).filter(x=>x[1]!==null);
  lineChart($('c-remote'), keep.map(x=>x[0]), keep.map(x=>x[1]), '%');
  const counts=months.map(m=>rows.filter(r=>r.posted_date.startsWith(m)).length);
  lineChart($('c-volume'), months, counts, '');
}
fillOptions('f-role', [...new Set(DATA.map(r=>r.role))].sort());
fillOptions('f-mode', [...new Set(DATA.map(r=>r.work_mode))].sort());
fillOptions('f-band', BANDS.filter(b=>DATA.some(r=>r.experience_band===b)));
['f-role','f-mode','f-band'].forEach(id=>$(id).addEventListener('change',render));
$('reset').addEventListener('click',()=>{
  ['f-role','f-mode','f-band'].forEach(id=>$(id).value=''); render(); });
render();
"""


def build_dashboard(rows: list[dict], summary: dict) -> str:
    """Return a complete, self-contained dashboard HTML document."""
    payload = json.dumps(rows, separators=(",", ":")).replace("</", "<\\/")
    total = summary["total_postings"]
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>India Remote Jobs Analysis — Interactive Dashboard (Synthetic Data)</title>
<style>{_CSS}</style>
</head>
<body>
<header>
  <h1>India Remote Jobs Analysis<span class="badge">SYNTHETIC DATA</span></h1>
  <p class="sub">Interactive dashboard over {total:,} simulated job postings
  (Jan–Dec 2026), generated by a seeded script for a portfolio analytics
  project. Companies are placeholders and no figure describes the real
  labour market. Use the filters — every KPI and chart recomputes instantly
  in your browser from the embedded dataset. No network needed.</p>
</header>

<section class="filters" aria-label="Filters">
  <label>Role<select id="f-role"></select></label>
  <label>Work mode<select id="f-mode"></select></label>
  <label>Experience band<select id="f-band"></select></label>
  <button id="reset" type="button">Reset filters</button>
</section>

<section class="kpis">
  <div class="kpi"><div class="label">Postings</div>
    <div class="value" id="k-postings">—</div>
    <div class="note" id="k-postings-note"></div></div>
  <div class="kpi"><div class="label">Median salary</div>
    <div class="value" id="k-median">—</div>
    <div class="note" id="k-iqr"></div></div>
  <div class="kpi"><div class="label">Fully remote</div>
    <div class="value" id="k-remote">—</div>
    <div class="note">share of filtered postings</div></div>
  <div class="kpi"><div class="label">Entry-level (0–1 yrs)</div>
    <div class="value" id="k-entry">—</div>
    <div class="note">share of filtered postings</div></div>
  <div class="kpi"><div class="label">Avg applicants</div>
    <div class="value" id="k-applicants">—</div>
    <div class="note">per posting (simulated)</div></div>
</section>

<main class="grid">
  <section class="card"><h2>Median salary by role</h2>
    <p>LPA; percentiles resist the right-skew that distorts averages.</p>
    <div id="c-role"></div></section>
  <section class="card"><h2>Median salary by experience band</h2>
    <p>LPA across seniority bands.</p><div id="c-band"></div></section>
  <section class="card"><h2>Remote share by month</h2>
    <p>% fully remote; dashed line = least-squares trend.</p>
    <div id="c-remote"></div></section>
  <section class="card"><h2>Posting volume by month</h2>
    <p>Postings per month; dashed line = trend.</p>
    <div id="c-volume"></div></section>
  <section class="card"><h2>Top skills</h2>
    <p>Mentions across filtered postings.</p><div id="c-skills"></div></section>
  <section class="card"><h2>Median salary by city</h2>
    <p>LPA; “Remote - India” = location-agnostic postings.</p>
    <div id="c-city"></div></section>
</main>

<footer>
  Built with Python 3 standard library only (data cleaning, statistics,
  chart/dashboard generation) + vanilla JS/SVG. See <code>REPORT.md</code>
  for methodology and findings, <code>DATA_QUALITY.md</code> for the
  cleaning audit, and <code>../queries.sql</code> for the equivalent
  advanced SQL. Synthetic/sample data throughout.
</footer>

<script type="application/json" id="data">{payload}</script>
<script>{_JS}</script>
</body>
</html>
"""
