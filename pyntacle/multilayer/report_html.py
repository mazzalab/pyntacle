"""Interactive HTML page of a `pyntacle multilayer` run, in the style of the other
Pyntacle reports (top bar with the logo, panels, teal accent). One self-contained
file: no external script, the data embedded as JSON."""
import json
import math

import numpy as np
import pandas as pd

from pyntacle.utility import report_logo

# networks above this many nodes are listed in tables only
MAX_DRAWN = 2000

TITLES = {"describe": "Layers and coupling", "versatility": "Versatility", "keyplayer": "Key players",
          "communities": "Communities", "percolation": "Percolation"}


def _clean(x):
    """JSON-safe copy: DataFrames become {columns, rows}, NaN/inf become null."""
    if isinstance(x, pd.DataFrame):
        return {"columns": [str(c) for c in x.columns], "rows": [[_clean(v) for v in r] for r in x.itertuples(index=False)]}
    if isinstance(x, dict):
        return {str(k): _clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_clean(v) for v in x]
    if isinstance(x, np.ndarray):
        return [_clean(v) for v in x.tolist()]
    if isinstance(x, (np.bool_, bool)):
        return bool(x)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        x = float(x)
        return None if not math.isfinite(x) else x
    return x


def _json(payload):
    # "</" would close the <script> block early whatever the node names contain
    return json.dumps(_clean(payload), separators=(",", ":")).replace("</", "<\\/")


CSS = """
:root{
  --bg:#f4f6f8; --surface:#ffffff; --border:#e0e4e8;
  --accent:#00796b; --accent-soft:#e0f2f1; --text:#1f2937; --text-soft:#5f6b7a;
  --radius:12px; --shadow:0 2px 8px rgba(15,23,42,.08);
}
*{box-sizing:border-box;}
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;background:var(--bg);color:var(--text);}
.topbar{display:flex;align-items:center;gap:.75rem;padding:.75rem 1.25rem;background:var(--surface);border-bottom:1px solid var(--border);box-shadow:var(--shadow);}
.topbar img{height:48px;}
.topbar .brand{font-size:1.15rem;font-weight:700;color:var(--text);padding-right:.75rem;border-right:1px solid var(--border);}
.topbar h1{font-size:1.05rem;margin:0;font-weight:600;color:var(--accent);}
.app-shell{display:grid;grid-template-columns:minmax(0,1fr) 360px;gap:1rem;padding:1rem;align-items:start;}
@media (max-width:900px){.app-shell{grid-template-columns:1fr;}}
.panel{background:var(--surface);border:1px solid var(--border);border-radius:var(--radius);box-shadow:var(--shadow);padding:1rem;margin-bottom:1rem;min-width:0;}
.panel h2{font-size:.85rem;text-transform:uppercase;letter-spacing:.04em;color:var(--accent);margin:0 0 .75rem 0;font-weight:700;}
.panel p{font-size:.85rem;color:var(--text-soft);margin:.3rem 0 .6rem;}
.btn-modern{border:none;border-radius:8px;padding:.4rem .9rem;font-size:.85rem;font-weight:600;background:var(--accent);color:#fff;cursor:pointer;}
.btn-modern:hover{background:#00695c;}
.field-row{display:flex;gap:.6rem;margin-bottom:.6rem;align-items:center;flex-wrap:wrap;font-size:.82rem;color:var(--text-soft);}
select,input[type=text]{border:1px solid var(--border);border-radius:6px;padding:.35rem .5rem;font-size:.85rem;background:var(--surface);color:var(--text);}
ul.overview-list{list-style:none;margin:0;padding:0;font-size:.85rem;color:var(--text-soft);}
ul.overview-list li{padding:.15rem 0;}
ul.overview-list b{color:var(--text);font-weight:600;}
.warning-banner{background:#fff8e1;border:1px solid #ffe082;color:#8d6e00;border-radius:var(--radius);padding:.85rem 1rem;margin-bottom:1rem;font-size:.9rem;}
.table-wrap{overflow:auto;max-height:520px;}
table.metrics-table{width:100%;border-collapse:collapse;font-size:.82rem;font-variant-numeric:tabular-nums;}
table.metrics-table th,table.metrics-table td{padding:.4rem .5rem;border-bottom:1px solid var(--border);text-align:left;white-space:nowrap;}
table.metrics-table th{cursor:pointer;color:var(--accent);position:sticky;top:0;background:var(--surface);}
table.metrics-table tr.picked td{background:var(--accent-soft);}
svg.network,svg.chart{width:100%;height:auto;display:block;background:var(--surface);border-radius:var(--radius);}
svg .edge{stroke:#9aa5b1;stroke-opacity:.45;}
svg .node{stroke:#fff;stroke-width:1px;}
svg text{font-size:11px;fill:var(--text-soft);}
.legend{display:flex;flex-wrap:wrap;gap:.3rem 1rem;font-size:.8rem;color:var(--text-soft);margin-top:.4rem;}
.sw{display:inline-block;width:.75em;height:.75em;border-radius:2px;margin-right:.3em;vertical-align:baseline;}
.tooltip{position:fixed;pointer-events:none;background:var(--surface);border:1px solid var(--border);border-radius:8px;box-shadow:0 8px 24px rgba(15,23,42,.18);padding:.4rem .6rem;font-size:.8rem;display:none;z-index:10;}
"""

JS = r"""
const D = JSON.parse(document.getElementById("data").textContent);
const PAL = ["#00796b","#3f7cac","#de5246","#e08a00","#7b4fa8","#2e7d32","#c2185b","#5d4037","#0097a7","#827717","#455a64","#ad1457"];
const $ = id => document.getElementById(id);
const fmt = v => v === null || v === undefined ? "–" : typeof v === "number" ? (Number.isInteger(v) ? String(v) : (Math.abs(v) >= 0.1 || v === 0 ? v.toFixed(3) : v.toPrecision(3))) : String(v);
const esc = s => String(s).replace(/[&<>"]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const tip = $("tooltip");
function showTip(e, html){ tip.innerHTML = html; tip.style.display = "block"; tip.style.left = (e.clientX + 12) + "px"; tip.style.top = (e.clientY + 12) + "px"; }
function hideTip(){ tip.style.display = "none"; }

// sortable table with optional filter box and row click
function table(el, T, opt = {}){
  let key = opt.sort ?? null, dir = opt.dir ?? -1, filter = "";
  function draw(){
    let rows = T.rows.map((r, i) => [r, i]);
    if (filter) rows = rows.filter(([r]) => r.some(v => String(v).toLowerCase().includes(filter)));
    if (key !== null) rows.sort((a, b) => { const x = a[0][key], y = b[0][key]; return (x > y ? 1 : x < y ? -1 : 0) * dir; });
    el.innerHTML = "<thead><tr>" + T.columns.map((c, k) => `<th data-k="${k}">${esc(c)}${k === key ? (dir < 0 ? " ▾" : " ▴") : ""}</th>`).join("") + "</tr></thead><tbody>" +
      rows.map(([r, i]) => `<tr data-i="${i}"${opt.picked === i ? ' class="picked"' : ""}>` + r.map(v => `<td>${esc(fmt(v))}</td>`).join("") + "</tr>").join("") + "</tbody>";
    el.querySelectorAll("th").forEach(th => th.onclick = () => { const k = +th.dataset.k; dir = k === key ? -dir : (typeof T.rows[0]?.[k] === "number" ? -1 : 1); key = k; draw(); });
    if (opt.onRow) el.querySelectorAll("tbody tr").forEach(tr => tr.onclick = () => { opt.picked = +tr.dataset.i; opt.onRow(+tr.dataset.i); draw(); });
  }
  if (opt.search) opt.search.oninput = () => { filter = opt.search.value.toLowerCase(); draw(); };
  draw();
}

// line chart in an SVG; series: {pts:[[x,y]], color, dash, width, label}
function chart(svg, series, o){
  const W = 640, H = 330, m = {l: 50, r: 16, t: 14, b: 42}, iw = W - m.l - m.r, ih = H - m.t - m.b;
  const lx = v => Math.log10(v);
  const sx = o.logx ? v => m.l + (lx(v) - lx(o.x[0])) / (lx(o.x[1]) - lx(o.x[0])) * iw : v => m.l + (v - o.x[0]) / (o.x[1] - o.x[0]) * iw;
  const sy = v => m.t + ih - (v - o.y[0]) / (o.y[1] - o.y[0]) * ih;
  let s = `<line x1="${m.l}" y1="${m.t + ih}" x2="${m.l + iw}" y2="${m.t + ih}" stroke="var(--border)"/>`;
  o.xt.forEach(v => s += `<line x1="${sx(v)}" y1="${m.t}" x2="${sx(v)}" y2="${m.t + ih}" stroke="var(--border)" stroke-opacity=".6"/><text x="${sx(v)}" y="${m.t + ih + 16}" text-anchor="middle">${v}</text>`);
  o.yt.forEach(v => s += `<line x1="${m.l}" y1="${sy(v)}" x2="${m.l + iw}" y2="${sy(v)}" stroke="var(--border)" stroke-opacity=".6"/><text x="${m.l - 6}" y="${sy(v) + 4}" text-anchor="end">${+v.toFixed(3)}</text>`);
  s += `<text x="${m.l + iw / 2}" y="${H - 6}" text-anchor="middle">${o.xl}</text><text x="12" y="${m.t + ih / 2}" text-anchor="middle" transform="rotate(-90 12 ${m.t + ih / 2})">${o.yl}</text>`;
  (o.vlines || []).forEach(([v, lab]) => { if (v !== null && v > o.x[0] && v < o.x[1]) s += `<line x1="${sx(v)}" y1="${m.t}" x2="${sx(v)}" y2="${m.t + ih}" stroke="var(--text-soft)" stroke-dasharray="4 3"/><text x="${sx(v) + 4}" y="${m.t + 12}">${lab}</text>`; });
  series.forEach(se => {
    const pts = se.pts.filter(p => p[1] !== null && (!o.logx || p[0] > 0) && p[0] >= o.x[0] && p[0] <= o.x[1]);
    s += `<polyline fill="none" stroke="${se.color}" stroke-width="${se.width || 2}" ${se.dash ? `stroke-dasharray="${se.dash}"` : ""} points="${pts.map(p => sx(p[0]).toFixed(1) + "," + sy(Math.min(Math.max(p[1], o.y[0]), o.y[1])).toFixed(1)).join(" ")}"/>`;
  });
  svg.innerHTML = s;
}
function niceTicks(max){
  const raw = max / 4, mag = Math.pow(10, Math.floor(Math.log10(raw))), f = raw / mag;
  const step = (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * mag, out = [];
  for (let v = 0; v < max + step * 0.999; v += step) out.push(+v.toPrecision(6));
  return out;
}
function legend(el, items){ el.innerHTML = items.map(([c, l, dash]) => `<span><span class="sw" style="background:${c}${dash ? ";opacity:.6" : ""}"></span>${esc(l)}</span>`).join(""); }

// network drawn on the shared layout; layer: index or "agg"
function network(svg, opt){
  if (!D.layout) { svg.outerHTML = `<p>The network has ${D.n} nodes: above ${D.max_drawn} it is listed in the tables only.</p>`; return; }
  const W = 900, H = 640, pad = 28, xy = D.layout.map(([x, y]) => [pad + x * (W - 2 * pad), pad + y * (H - 2 * pad)]);
  const L = opt.layer, E = L === "agg" ? D.edges.flat() : D.edges[L];
  let s = E.map(([a, b]) => `<line class="edge" x1="${xy[a][0].toFixed(1)}" y1="${xy[a][1].toFixed(1)}" x2="${xy[b][0].toFixed(1)}" y2="${xy[b][1].toFixed(1)}"/>`).join("");
  const order = D.names.map((_, i) => i).sort((a, b) => (opt.z ? opt.z(a) - opt.z(b) : 0));
  s += order.map(i => `<circle class="node" data-i="${i}" cx="${xy[i][0].toFixed(1)}" cy="${xy[i][1].toFixed(1)}" r="${opt.r(i).toFixed(1)}" fill="${opt.fill(i)}"${opt.stroke ? ` style="stroke:${opt.stroke(i)};stroke-width:${opt.strokeW ? opt.strokeW(i) : 1}px"` : ""}/>`).join("");
  if (opt.labels) s += D.names.map((nm, i) => opt.labels(i) ? `<text x="${xy[i][0] + 7}" y="${xy[i][1] - 7}" style="font-weight:600;fill:var(--text)">${esc(nm)}</text>` : "").join("");
  svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
  svg.innerHTML = s;
  svg.querySelectorAll("circle").forEach(c => { c.onmousemove = e => showTip(e, opt.tip(+c.dataset.i)); c.onmouseleave = hideTip; });
}
function layerSelect(sel, withAgg = true){
  sel.innerHTML = (withAgg ? `<option value="agg">All layers (aggregate)</option>` : "") + D.layers.map((l, i) => `<option value="${i}">${esc(l)}</option>`).join("");
}
function exportSVG(svg, name){
  const blob = new Blob([new XMLSerializer().serializeToString(svg)], {type: "image/svg+xml"});
  const a = document.createElement("a"); a.href = URL.createObjectURL(blob); a.download = name; a.click();
}

// ---------------------------------------------------------------- overview
$("overview").innerHTML = D.layers.map((l, i) => `<li><b>${esc(l)}</b>: ${esc(D.files[i])} · ${D.layer_table.rows[i][3]} edges${D.missing[l] ? ` · ${D.missing[l]} nodes absent` : ""}</li>`).join("") +
  `<li><b>Nodes</b>: ${D.n}</li><li><b>Edge weights</b>: ${esc(D.weights)}</li><li><b>ω</b>: ${fmt(D.omega)} · <b>ω*</b>: ${fmt(D.omega_star)}</li><li><b>Switch cost c</b>: ${esc(D.c)} · <b>normalization</b>: ${esc(D.normalize)}</li>`;
$("coupling").textContent = D.omega_star === null
  ? (D.omega_star_note ? `ω* is not defined: ${D.omega_star_note}; the structural transition exists only when every layer is connected.` : "")
  : (D.omega > D.omega_star
  ? `ω = ${fmt(D.omega)} is above ω* = ${fmt(D.omega_star)}: the layers behave as one network.`
  : `ω = ${fmt(D.omega)} is below ω* = ${fmt(D.omega_star)}: the layers behave as separate networks.`);

const SUB = {
describe(){
  table($("t-layers"), D.layer_table);
  table($("t-pairs"), D.pairs);
  table($("t-red"), D.reducibility);
  const C = D.curve.rows;
  const top = Math.max(...C.map(r => r[1]), D.lambda2_mean || 0) * 1.08, yt = niceTicks(top), ymax = yt[yt.length - 1];
  chart($("c-lam"), [
    {pts: C.map(r => [r[0], r[2]]), color: "var(--text-soft)", dash: "4 3", width: 1.2},
    {pts: [[C[0][0], D.lambda2_mean], [C[C.length - 1][0], D.lambda2_mean]], color: "var(--text-soft)", dash: "1 3", width: 1.2},
    {pts: C.map(r => [r[0], r[1]]), color: "var(--accent)", width: 2.4}],
    {logx: true, x: [C[0][0], C[C.length - 1][0]], y: [0, ymax], xt: [0.001, 0.01, 0.1, 1, 10, 100], yt, xl: "ω (log scale)", yl: "λ₂ of the supra-Laplacian",
     vlines: [[D.omega_star, "ω*"], [D.omega, "ω"]]});
  legend($("l-lam"), [["var(--accent)", "λ₂(ω)"], ["var(--text-soft)", "L·ω and λ₂ of the mean Laplacian", 1]]);
},
versatility(){
  const T = D.nodes, col = n => T.columns.indexOf(n);
  const byName = {}; T.rows.forEach(r => byName[r[0]] = r);
  const metrics = T.columns.filter((c, k) => k > 0 && typeof T.rows[0][k] === "number");
  $("metric").innerHTML = metrics.map(m => `<option${m === "Eigenvector versatility" ? " selected" : ""}>${esc(m)}</option>`).join("");
  layerSelect($("layer"));
  const draw = () => {
    const k = col($("metric").value), vals = D.names.map(nm => byName[nm][k] ?? 0), mx = Math.max(...vals) || 1;
    const L = $("layer").value === "agg" ? "agg" : +$("layer").value;
    network($("net"), {layer: L, r: i => 3 + 11 * Math.sqrt(vals[i] / mx), fill: i => "#3f7cac", z: i => vals[i],
      labels: i => vals[i] >= mx * 0.999,
      tip: i => `<b>${esc(D.names[i])}</b><br>${esc($("metric").value)}: ${fmt(vals[i])}<br>` + D.layers.map((l, j) => `degree ${esc(l)}: ${byName[D.names[i]][col("Degree " + l)]}`).join("<br>")});
  };
  $("metric").onchange = draw; $("layer").onchange = draw; draw();
  table($("t-nodes"), T, {sort: col("Eigenvector versatility"), dir: -1, search: $("search")});
  $("dominance").innerHTML = Object.entries(D.dominance).map(([k, v]) => `<li><b>${esc(k)}</b>: ${fmt(v)}</li>`).join("");
  const top = Object.entries(D.dominance).filter(([k]) => k !== "Aggregate").sort((a, b) => (b[1] ?? -2) - (a[1] ?? -2))[0];
  if (D.normalize === "none" && top && top[1] > 0.9) $("dom-warn").innerHTML = `<div class="warning-banner">Eigenvector versatility follows layer <b>${esc(top[0])}</b> (Spearman ${fmt(top[1])} with its eigenvector): that layer has the largest leading eigenvalue. Run with <code>--normalize lmax</code> to give every layer the same weight.</div>`;
},
keyplayer(){
  const S = D.sets.rows, pick = i => {
    const set = new Set(String(S[i][1]).split(","));
    const L = $("layer").value === "agg" ? "agg" : +$("layer").value;
    network($("net"), {layer: L, r: i2 => set.has(D.names[i2]) ? 11 : 5, fill: i2 => set.has(D.names[i2]) ? "#ffce44" : "#3f7cac",
      stroke: i2 => set.has(D.names[i2]) ? "#de5246" : "#fff", strokeW: i2 => set.has(D.names[i2]) ? 2 : 1, z: i2 => set.has(D.names[i2]) ? 1 : 0,
      labels: i2 => set.has(D.names[i2]), tip: i2 => `<b>${esc(D.names[i2])}</b>${set.has(D.names[i2]) ? "<br>in the key-player set" : ""}`});
    const per = {columns: D.per_layer.columns.slice(1), rows: D.per_layer.rows.filter(r => r[0] === S[i][0]).map(r => r.slice(1))};
    table($("t-per"), per);
  };
  let cur = 0;
  layerSelect($("layer")); $("layer").onchange = () => pick(cur);
  table($("t-sets"), D.sets, {onRow: i => { cur = i; pick(i); }, picked: 0});
  $("n-opt").textContent = D.mode === "brute_force" ? `${D.sets.rows.length} set(s) listed; click one to show it.` : "";
  pick(0);
},
communities(){
  const T = D.communities, nL = D.layers.length;
  layerSelect($("layer"), false);
  const draw = () => {
    const l = +$("layer").value;
    network($("net"), {layer: l, r: () => 6, fill: i => PAL[(T.rows[i][1 + l] - 1) % PAL.length],
      stroke: i => T.rows[i][1 + nL] ? "#fff" : "#1f2937", strokeW: i => T.rows[i][1 + nL] ? 1 : 2,
      tip: i => `<b>${esc(D.names[i])}</b><br>` + D.layers.map((ly, j) => `${esc(ly)}: community ${T.rows[i][1 + j]}`).join("<br>") + (T.rows[i][1 + nL] ? "" : "<br>replicas in different communities")});
    const ids = [...new Set(T.rows.map(r => r[1 + l]))].sort((a, b) => a - b);
    legend($("l-comm"), ids.slice(0, 12).map(c => [PAL[(c - 1) % PAL.length], `community ${c}`]).concat([["#1f2937", "dark outline: node whose replicas split"]]));
  };
  $("layer").onchange = draw; draw();
  table($("t-comm"), T, {search: $("search")});
  if (D.scan) {
    $("scan-panel").hidden = false;
    table($("t-scan"), D.scan);
    const R = D.scan.rows, mx = Math.max(...R.map(r => r[1]));
    chart($("c-scan"), [{pts: R.map(r => [r[0], r[2]]), color: "var(--accent)", width: 2.4}, {pts: R.map(r => [r[0], r[1] / mx]), color: "#e08a00", width: 1.6, dash: "5 3"}],
      {logx: true, x: [R[0][0], R[R.length - 1][0]], y: [0, 1], xt: [0.01, 0.1, 1, 10], yt: [0, .25, .5, .75, 1], xl: "ω (log scale)", yl: "share", vlines: [[D.omega_star, "ω*"]]});
    legend($("l-scan"), [["var(--accent)", "coherent nodes"], ["#e08a00", `communities / ${mx}`, 1]]);
  }
},
percolation(){
  const orders = Object.keys(D.curves);
  $("order").innerHTML = orders.map(o => `<option>${esc(o)}</option>`).join("");
  const keys = Object.keys(D.curves[orders[0]]);
  const colors = {LVC: "var(--accent)", Aggregate: "#1f2937"}; D.layers.forEach((l, i) => colors[l] = PAL[(i + 1) % PAL.length]);
  const draw = () => {
    const c = D.curves[$("order").value], n = D.n;
    chart($("c-perc"), keys.map(k => ({pts: c[k].map((v, t) => [t / n, v]), color: colors[k], width: k === "LVC" ? 2.6 : 1.6, dash: k === "Aggregate" ? "5 3" : null})),
      {x: [0, 1], y: [0, 1], xt: [0, .25, .5, .75, 1], yt: [0, .25, .5, .75, 1], xl: "fraction of nodes removed", yl: "largest cluster / n"});
    legend($("l-perc"), keys.map(k => [colors[k], k === "LVC" ? "largest viable cluster (connected in every layer)" : k === "Aggregate" ? "aggregate network" : "layer " + k]));
    const ord = D.orders[$("order").value];
    $("first").textContent = ord ? "First removed: " + ord.slice(0, 10).join(", ") + (ord.length > 10 ? ", …" : "") : "Random orders: mean of the curves.";
  };
  $("order").onchange = draw; draw();
  table($("t-fc"), D.fc);
}};
SUB[D.sub]();
document.querySelectorAll("[data-export]").forEach(b => b.onclick = () => exportSVG($(b.dataset.export), b.dataset.name));
"""

BODY = {
    "describe": """
<div class="panel"><h2>Layers</h2><div class="table-wrap"><table class="metrics-table" id="t-layers"></table></div></div>
<div class="panel"><h2>Layer pairs</h2><p>How alike two layers are: share of edges in common (Jaccard), correlation of node degrees, spectral distance (square root of the Jensen-Shannon divergence of the density matrices) and rank correlation of the node-to-node distances.</p><div class="table-wrap"><table class="metrics-table" id="t-pairs"></table></div></div>
<div class="panel"><h2>Structural reducibility</h2><p>q compares the mean entropy of the layers with the entropy of their aggregate: the number of layers with the highest q is the most informative way to group them (De Domenico et al. 2015, Nat Commun 6:6864).</p><div class="table-wrap"><table class="metrics-table" id="t-red"></table></div></div>
<div class="panel"><h2>Coupling and structural transition</h2><p>Below ω*, λ₂ of the supra-Laplacian equals L·ω and the layers behave as separate networks; above it, λ₂ approaches that of the mean Laplacian and the layers behave as one (Radicchi &amp; Arenas 2013, Nat Phys 9:717).</p>
<div class="field-row"><button class="btn-modern" data-export="c-lam" data-name="lambda2.svg">Export SVG</button></div>
<svg class="chart" id="c-lam" viewBox="0 0 640 330" xmlns="http://www.w3.org/2000/svg"></svg><div class="legend" id="l-lam"></div></div>
""",
    "versatility": """
<div id="dom-warn"></div>
<div class="panel"><h2>Network</h2><div class="field-row">Edges <select id="layer"></select> Node size <select id="metric"></select>
<button class="btn-modern" data-export="net" data-name="versatility.svg">Export SVG</button></div>
<svg class="network" id="net" viewBox="0 0 900 640" xmlns="http://www.w3.org/2000/svg"></svg></div>
<div class="panel"><h2>Nodes</h2><div class="field-row">Search <input type="text" id="search" placeholder="node name"></div>
<div class="table-wrap"><table class="metrics-table" id="t-nodes"></table></div></div>
""",
    "keyplayer": """
<div class="panel"><h2>Network</h2><div class="field-row">Edges <select id="layer"></select>
<button class="btn-modern" data-export="net" data-name="keyplayers.svg">Export SVG</button></div>
<svg class="network" id="net" viewBox="0 0 900 640" xmlns="http://www.w3.org/2000/svg"></svg></div>
<div class="panel"><h2>Key-player sets</h2><p id="n-opt"></p><div class="table-wrap"><table class="metrics-table" id="t-sets"></table></div></div>
<div class="panel"><h2>dF of each layer, before and after removing the set</h2><div class="table-wrap"><table class="metrics-table" id="t-per"></table></div></div>
""",
    "communities": """
<div class="panel"><h2>Network</h2><div class="field-row">Layer <select id="layer"></select>
<button class="btn-modern" data-export="net" data-name="communities.svg">Export SVG</button></div>
<svg class="network" id="net" viewBox="0 0 900 640" xmlns="http://www.w3.org/2000/svg"></svg><div class="legend" id="l-comm"></div></div>
<div class="panel"><h2>Community of every replica</h2><div class="field-row">Search <input type="text" id="search" placeholder="node name"></div>
<div class="table-wrap"><table class="metrics-table" id="t-comm"></table></div></div>
<div class="panel" id="scan-panel" hidden><h2>Omega scan</h2><svg class="chart" id="c-scan" viewBox="0 0 640 330" xmlns="http://www.w3.org/2000/svg"></svg><div class="legend" id="l-scan"></div>
<div class="table-wrap"><table class="metrics-table" id="t-scan"></table></div></div>
""",
    "percolation": """
<div class="panel"><h2>Removal curves</h2><div class="field-row">Removal order <select id="order"></select>
<button class="btn-modern" data-export="c-perc" data-name="percolation.svg">Export SVG</button></div>
<svg class="chart" id="c-perc" viewBox="0 0 640 330" xmlns="http://www.w3.org/2000/svg"></svg><div class="legend" id="l-perc"></div><p id="first"></p></div>
<div class="panel"><h2>Critical fractions</h2><p>fc: first fraction of removed nodes at which the cluster holds less than half of the nodes still present. The largest viable cluster is the largest set of nodes connected to each other in every layer at once (Baxter et al. 2012, Phys Rev Lett 109:248701). A dash means the cluster never fell below that threshold.</p>
<div class="table-wrap"><table class="metrics-table" id="t-fc"></table></div></div>
""",
}

SIDE = {
    "versatility": """<div class="panel"><h2>Versatility and single layers</h2><p>Spearman correlation of eigenvector versatility with the eigenvector centrality of each layer and of the aggregate.</p><ul class="overview-list" id="dominance"></ul></div>""",
}


def write_html(sub, payload, ml, outpath):
    data = dict(payload)
    data["sub"] = sub
    data["names"] = ml.names
    data["max_drawn"] = MAX_DRAWN
    if ml.n > MAX_DRAWN:
        data.pop("layout", None)
        data.pop("edges", None)
    stem = payload["files"][0].rsplit(".", 1)[0]
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Multilayer {TITLES[sub]} Report</title>
<style>{CSS}</style>
</head>
<body>
<div class="topbar">{report_logo()}<h1>Multilayer {TITLES[sub]} Report &mdash; {stem}</h1></div>
<div class="app-shell">
<div>{BODY[sub]}</div>
<div>
<div class="panel"><h2>Network Overview</h2><ul class="overview-list" id="overview"></ul><p id="coupling"></p></div>
{SIDE.get(sub, "")}
</div>
</div>
<div class="tooltip" id="tooltip"></div>
<script type="application/json" id="data">{_json(data)}</script>
<script>{JS}</script>
</body>
</html>
"""
    with open(outpath, "w", encoding="utf-8") as fh:
        fh.write(html)
    return outpath
