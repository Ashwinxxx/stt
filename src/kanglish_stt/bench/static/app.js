// STT Benchmark dashboard. Every number comes from /api (computed from single-response rows). DOM is built with
// textContent only. Drill-down everywhere: number -> components -> list of responses -> full response card.

// ------------------------------------------------------------------ helpers
const $ = (s, r = document) => r.querySelector(s);
function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') e.className = v;
    else if (k === 'text') e.textContent = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'style') e.style.cssText = v;   // CSSOM: allowed by the page's CSP (style attributes are not)
    else e.setAttribute(k, v === true ? '' : v);
  }
  for (const k of kids.flat()) if (k != null && k !== false) e.append(k instanceof Node ? k : document.createTextNode(String(k)));
  return e;
}
const NS = 'http://www.w3.org/2000/svg';
function s(tag, attrs = {}, ...kids) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) e.setAttribute(k, v);
  for (const k of kids.flat()) if (k != null) e.append(k instanceof Node ? k : document.createTextNode(String(k)));
  return e;
}
async function api(path, params = {}) {
  const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== '' && v != null));
  const r = await fetch(path + (q.toString() ? '?' + q : ''));
  if (!r.ok) throw new Error(`${r.status} ${await r.text()}`);
  return r.json();
}
const pct = (v, d = 1) => v == null ? '–' : (100 * v).toFixed(d) + '%';
const ms = v => v == null ? '–' : Math.round(v) + ' ms';
const num = v => v == null ? '–' : Number(v).toLocaleString('en-IN');
const mib = v => v == null ? '–' : (v >= 1024 ? (v / 1024).toFixed(2) + ' GB' : Math.round(v) + ' MB');
const bytes = b => b == null ? '–' : b >= 2 ** 30 ? (b / 2 ** 30).toFixed(2) + ' GB' : b >= 2 ** 20 ? (b / 2 ** 20).toFixed(1) + ' MB' : Math.round(b / 1024) + ' KB';
const SERIES = ['var(--s1)', 'var(--s2)', 'var(--s3)', 'var(--s4)'];
const SEQ = ['var(--q100)', 'var(--q200)', 'var(--q300)', 'var(--q400)', 'var(--q500)', 'var(--q600)', 'var(--q700)'];

const tip = $('#tooltip');
function showTip(ev, lines) {
  tip.replaceChildren(...lines.map((l, i) => i === 0 ? el('strong', { text: l }) : el('div', { text: l })));
  tip.hidden = false;
  const x = Math.min(ev.clientX + 14, innerWidth - 330), y = Math.min(ev.clientY + 14, innerHeight - 80);
  tip.style.left = x + 'px'; tip.style.top = y + 'px';
}
const hideTip = () => { tip.hidden = true; };

// every table.t, wherever and whenever it is added, goes into a .tw wrapper that scrolls inside its card
function wrapTables(root) {
  for (const tb of root.querySelectorAll ? root.querySelectorAll('table.t') : []) {
    if (!tb.parentElement || tb.parentElement.classList.contains('tw')) continue;
    const w = document.createElement('div'); w.className = 'tw';
    tb.replaceWith(w); w.append(tb);
  }
}
new MutationObserver(ms => { for (const m of ms) for (const n of m.addedNodes) if (n.nodeType === 1) {
  if (n.matches?.('table.t') && !n.parentElement?.classList.contains('tw')) wrapTables(n.parentElement); else wrapTables(n); } })
  .observe(document.body, { childList: true, subtree: true });

// ------------------------------------------------------------------ state
const state = { runs: [], run: null, shown: [], tab: 'accuracy', filters: { test_set: '', side: '' }, targets: {} };
const runById = id => state.runs.find(r => r.id === +id);
const runName = r => r ? `#${r.id} ${r.model}${r.label ? ' · ' + r.label : ''}` : '–';
const colorOf = id => SERIES[Math.max(0, state.shown.indexOf(+id))] || SERIES[0];

// ------------------------------------------------------------------ metrics
const METRICS = {
  wer: { label: 'WER', lower: true, f: r => r.wer, sort: 'wer',
         formula: s => [['WER = (S + D + I) / N'], [`= (${num(s.subs)} + ${num(s.dels)} + ${num(s.ins)}) / ${num(s.n_words)}`]],
         comps: [['S · substitutions', 'subs'], ['D · deletions', 'dels'], ['I · insertions', 'ins'], ['N · reference words', 'n_words'], ['H · hits', 'hits']] },
  cer: { label: 'CER', lower: true, f: r => r.cer, sort: 'cer',
         formula: s => [['CER = (S + D + I) / N  (characters)'], [`= (${num(s.c_subs)} + ${num(s.c_dels)} + ${num(s.c_ins)}) / ${num(s.n_chars)}`]],
         comps: [['S · substituted chars', 'c_subs'], ['D · deleted chars', 'c_dels'], ['I · inserted chars', 'c_ins'], ['N · reference chars', 'n_chars'], ['H · correct chars', 'c_hits']] },
  mer: { label: 'MER', lower: true, f: r => r.mer, sort: 'wer',
         formula: s => [['MER = (S + D + I) / (H + S + D + I)  (match error rate)'], [`= ${num(s.subs + s.dels + s.ins)} / ${num(s.hits + s.subs + s.dels + s.ins)}`]],
         comps: [['S', 'subs'], ['D', 'dels'], ['I', 'ins'], ['H · hits', 'hits']] },
  cer_names_either: { label: 'CER, names either script', lower: true, f: r => r.cer_names_either, sort: 'cer',
         formula: s => [['gate headline CER: a name counts in either script'], [`= ${num(s.cer_ne_err)} / ${num(s.cer_ne_n)}`]], comps: [['char errors', 'cer_ne_err'], ['reference chars', 'cer_ne_n']] },
  kannada_kept: { label: 'Kannada kept', f: r => r.kannada_kept, sort: 'kn_wer',
         formula: s => [['Kannada reference words still in Kannada script'], [`= ${num(s.kn_kept)} / ${num(s.kn_ref)}`]], comps: [['kept', 'kn_kept'], ['written in Latin', 'kn_latinised'], ['Kannada words', 'kn_ref']] },
  english_latin: { label: 'English in Latin', f: r => r.english_latin, sort: 'en_wer',
         formula: s => [['English reference words written in Latin'], [`= ${num(s.en_latin)} / ${num(s.en_ref)}`]], comps: [['in Latin', 'en_latin'], ['English words', 'en_ref']] },
  kn_wer: { label: 'WER, Kannada words', lower: true, f: r => r.kn_wer, sort: 'kn_wer',
         formula: s => [['(S + D + I) / N over Kannada-script words (S, D by reference word; I by output word)'], [`= (${num(s.kn_subs)} + ${num(s.kn_dels)} + ${num(s.kn_ins)}) / ${num(s.kn_n)}`]],
         comps: [['S', 'kn_subs'], ['D', 'kn_dels'], ['I', 'kn_ins'], ['N', 'kn_n']] },
  en_wer: { label: 'WER, English words', lower: true, f: r => r.en_wer, sort: 'en_wer',
         formula: s => [['(S + D + I) / N over Latin-script words'], [`= (${num(s.en_subs)} + ${num(s.en_dels)} + ${num(s.en_ins)}) / ${num(s.en_n)}`]],
         comps: [['S', 'en_subs'], ['D', 'en_dels'], ['I', 'en_ins'], ['N', 'en_n']] },
  hallucination: { label: 'Hallucination, silence / noise', lower: true, f: r => r.hallucination, sort: 'id', only: 'hallucination',
         formula: s => [['clips without speech that produced any text'], [`= ${num(s.halluc_n)} / ${num(s.nospeech_n)}`]], comps: [['with text', 'halluc_n'], ['no-speech clips', 'nospeech_n']] },
};
const SLOTS = [['amount', 'Amount'], ['loan_type', 'Loan type'], ['want', "Want / don't want"], ['place', 'Place'], ['phone', 'Phone']];
for (const [k, lab] of SLOTS) METRICS['slot_' + k] = { label: lab, f: r => r['slot_' + k], slot: k, sort: 'id',
  formula: s => [['correct / (correct + wrong + missed)'], [`= ${num(s[k + '__correct'])} / ${num(s[k + '__correct'] + s[k + '__wrong'] + s[k + '__missed'])}`]],
  comps: [['correct', k + '__correct'], ['wrong', k + '__wrong'], ['missed', k + '__missed'], ['extra (not in reference)', k + '__extra']] };

function targetFor(metric) {
  const t = state.targets;
  const map = { english_latin: 'english_latin', kannada_kept: 'kannada_kept', hallucination: 'hallucination', wer: 'wer_clean' };
  const key = map[metric] || (metric.startsWith('slot_') ? metric : null);
  return key && t[key] ? t[key] : null;
}
function passBadge(v, t) {
  if (!t || v == null) return null;
  const ok = t.max != null ? v <= t.max : v >= t.min;
  const lim = t.max != null ? `≤ ${t.max > 1 ? t.max : pct(t.max, 0)}` : `≥ ${pct(t.min, 0)}`;
  return el('span', { class: 'status ' + (ok ? 'ok' : 'bad'), title: t.label }, ok ? '✓ pass' : '✗ fail', ' ', lim);
}

// ------------------------------------------------------------------ charts
function barList(rows, { fmt = pct, max = null, height = 22, width = 560, labelW = 170 } = {}) {
  if (!rows.length) return el('div', { class: 'empty', text: 'No data' });
  const mx = max ?? Math.max(...rows.map(r => r.value ?? 0), 1e-9);
  const H = rows.length * (height + 8) + 4, plotW = width - labelW - 70;
  const svg = s('svg', { class: 'chart', viewBox: `0 0 ${width} ${H}`, role: 'img' }); svg.style.maxWidth = width + 'px';
  rows.forEach((r, i) => {
    const y = i * (height + 8) + 2, w = r.value == null ? 0 : Math.max(2, plotW * r.value / mx);
    svg.append(s('text', { x: labelW - 8, y: y + height / 2 + 4, 'text-anchor': 'end' }, String(r.label).slice(0, 28)));
    svg.append(s('rect', { x: labelW, y, width: w, height, rx: 4, fill: r.color || 'var(--s1)' }));
    svg.append(s('text', { x: labelW + w + 6, y: y + height / 2 + 4, class: 'val' }, r.value == null ? '–' : fmt(r.value)));
    const hit = s('rect', { x: 0, y: y - 3, width, height: height + 6, class: 'hit', tabindex: 0 });
    hit.addEventListener('pointermove', ev => showTip(ev, [r.value == null ? '–' : fmt(r.value), String(r.label), ...(r.tip || [])]));
    hit.addEventListener('pointerleave', hideTip);
    if (r.onClick) { hit.addEventListener('click', () => { hideTip(); r.onClick(); }); hit.addEventListener('keydown', e => e.key === 'Enter' && r.onClick()); }
    svg.append(hit);
  });
  return svg;
}
function groupedBars(cats, series, { fmt = pct, width = 640, labelW = 150, bar = 12 } = {}) {
  // cats: [{key,label}], series: [{name,color,values:{key:v}, onClick(key)}]
  const all = series.flatMap(sr => cats.map(c => sr.values[c.key])).filter(v => v != null);
  if (!all.length) return el('div', { class: 'empty', text: 'No data' });
  const mx = Math.max(...all, 1e-9), plotW = width - labelW - 70, gH = series.length * (bar + 2) + 12;
  const svg = s('svg', { class: 'chart', viewBox: `0 0 ${width} ${cats.length * gH + 4}`, role: 'img' }); svg.style.maxWidth = width + 'px';
  cats.forEach((c, i) => {
    const y0 = i * gH + 2;
    svg.append(s('text', { x: labelW - 8, y: y0 + (series.length * (bar + 2)) / 2 + 4, 'text-anchor': 'end' }, String(c.label).slice(0, 26)));
    series.forEach((sr, j) => {
      const v = sr.values[c.key], y = y0 + j * (bar + 2), w = v == null ? 0 : Math.max(2, plotW * v / mx);
      svg.append(s('rect', { x: labelW, y, width: w, height: bar, rx: 3, fill: sr.color }));
      svg.append(s('text', { x: labelW + w + 6, y: y + bar - 2, class: 'val' }, v == null ? '–' : fmt(v)));
      const hit = s('rect', { x: labelW, y: y - 1, width: plotW + 60, height: bar + 2, class: 'hit' });
      hit.addEventListener('pointermove', ev => showTip(ev, [v == null ? '–' : fmt(v), `${sr.name}`, String(c.label)]));
      hit.addEventListener('pointerleave', hideTip);
      if (sr.onClick) hit.addEventListener('click', () => { hideTip(); sr.onClick(c.key); });
      svg.append(hit);
    });
  });
  return svg;
}
function legend(series) {
  return el('div', { class: 'legend' }, series.map(sr => el('span', {}, el('span', { class: 'sw', style: `background:${sr.color}` }), sr.name)));
}
function heatTable(rows, cols, get, { fmt = pct, lowerBetter = true, onClick } = {}) {
  const vals = rows.flatMap(r => cols.map(c => get(r, c))).filter(v => v != null);
  const lo = Math.min(...vals), hi = Math.max(...vals);
  const t = el('table', { class: 't heat' });
  t.append(el('tr', {}, el('th', {}), cols.map(c => el('th', { class: 'num', text: c.label }))));
  for (const r of rows) {
    const tr = el('tr', {}, el('th', { text: r.label }));
    for (const c of cols) {
      const v = get(r, c);
      let k = v == null || hi === lo ? 0 : Math.round(6 * (v - lo) / (hi - lo));
      if (!lowerBetter) k = 6 - k;            // darker = worse either way
      const td = el('td', { class: 'cell', text: v == null ? '–' : fmt(v),
                            style: v == null ? '' : `background:${SEQ[k]};color:${k >= 4 ? '#fff' : 'var(--text)'}` });
      td.addEventListener('pointermove', ev => showTip(ev, [v == null ? '–' : fmt(v), `${r.label} · ${c.label}`, 'darker = worse; click for the responses']));
      td.addEventListener('pointerleave', hideTip);
      if (onClick && v != null) td.addEventListener('click', () => { hideTip(); onClick(r, c); });
      tr.append(td);
    }
    t.append(tr);
  }
  return el('div', {}, t, el('div', { class: 'note' }, 'One blue scale, light = better, dark = worse within this table. Values are printed in every cell.'));
}
function lineChart(points, { fmt = v => v, width = 640, height = 170, label = '' } = {}) {
  // points: [{x: Date|number, y, tip: []}]
  const p = points.filter(d => d.y != null);
  if (p.length < 2) return el('div', { class: 'empty', text: 'Not enough samples' });
  const xs = p.map(d => +d.x), ys = p.map(d => d.y);
  const x0 = Math.min(...xs), x1 = Math.max(...xs), y1 = Math.max(...ys) * 1.1 || 1;
  const L = 48, B = 22, W = width - L - 8, Hh = height - B - 8;
  const X = v => L + W * (v - x0) / (x1 - x0 || 1), Y = v => 8 + Hh * (1 - v / y1);
  const svg = s('svg', { class: 'chart', viewBox: `0 0 ${width} ${height}`, role: 'img', 'aria-label': label }); svg.style.maxWidth = width + 'px';
  for (let i = 0; i <= 3; i++) {
    const v = y1 * i / 3;
    svg.append(s('line', { x1: L, x2: L + W, y1: Y(v), y2: Y(v), class: 'gridline' }));
    svg.append(s('text', { x: L - 6, y: Y(v) + 4, 'text-anchor': 'end' }, fmt(v)));
  }
  svg.append(s('line', { x1: L, x2: L + W, y1: Y(0), y2: Y(0), class: 'axisline' }));
  svg.append(s('path', { d: p.map((d, i) => `${i ? 'L' : 'M'}${X(+d.x).toFixed(1)},${Y(d.y).toFixed(1)}`).join(''),
                         fill: 'none', stroke: 'var(--s1)', 'stroke-width': 2, 'stroke-linejoin': 'round' }));
  const cross = s('line', { y1: 8, y2: 8 + Hh, stroke: 'var(--muted)', 'stroke-width': 1, visibility: 'hidden' });
  const dot = s('circle', { r: 4, fill: 'var(--s1)', stroke: '#fff', 'stroke-width': 2, visibility: 'hidden' });
  svg.append(cross, dot);
  const hit = s('rect', { x: L, y: 0, width: W, height: Hh + 8, class: 'hit' });
  hit.addEventListener('pointermove', ev => {
    const r = svg.getBoundingClientRect(), vx = x0 + (x1 - x0) * ((ev.clientX - r.left) * width / r.width - L) / W;
    let best = p[0]; for (const d of p) if (Math.abs(+d.x - vx) < Math.abs(+best.x - vx)) best = d;
    cross.setAttribute('x1', X(+best.x)); cross.setAttribute('x2', X(+best.x)); cross.setAttribute('visibility', 'visible');
    dot.setAttribute('cx', X(+best.x)); dot.setAttribute('cy', Y(best.y)); dot.setAttribute('visibility', 'visible');
    showTip(ev, [fmt(best.y), ...(best.tip || [])]);
  });
  hit.addEventListener('pointerleave', () => { hideTip(); cross.setAttribute('visibility', 'hidden'); dot.setAttribute('visibility', 'hidden'); });
  svg.append(hit);
  return svg;
}
function histogram(h, { width = 640, height = 160, target = 150 } = {}) {
  const n = h.counts.length, mx = Math.max(...h.counts, 1), L = 40, B = 22, W = width - L - 8, Hh = height - B - 8, bw = W / n;
  const svg = s('svg', { class: 'chart', viewBox: `0 0 ${width} ${height}`, role: 'img' }); svg.style.maxWidth = width + 'px';
  h.counts.forEach((c, i) => {
    const hh = Hh * c / mx, x = L + i * bw;
    svg.append(s('rect', { x: x + 1, y: 8 + Hh - hh, width: bw - 2, height: Math.max(hh, c ? 2 : 0), rx: 2, fill: 'var(--s1)' }));
    const hit = s('rect', { x, y: 8, width: bw, height: Hh, class: 'hit' });
    hit.addEventListener('pointermove', ev => showTip(ev, [`${num(c)} turns`, `${h.edges[i]}–${h.edges[i + 1]} ms${i === n - 1 ? ' and over' : ''}`]));
    hit.addEventListener('pointerleave', hideTip);
    svg.append(hit);
    if (i % 5 === 0) svg.append(s('text', { x, y: height - 6 }, h.edges[i] + ' ms'));
  });
  svg.append(s('line', { x1: L, x2: L + W, y1: 8 + Hh, y2: 8 + Hh, class: 'axisline' }));
  const tx = L + W * target / h.edges[n];
  svg.append(s('line', { x1: tx, x2: tx, y1: 4, y2: 8 + Hh, stroke: 'var(--text)', 'stroke-dasharray': '4 3' }));
  svg.append(s('text', { x: tx + 4, y: 14, class: 'val' }, `target ${target} ms`));
  return svg;
}

// ------------------------------------------------------------------ drawer (drill-down stack)
const drawer = { stack: [] };
function openView(title, render, reset = false) {
  if (reset) drawer.stack = [];
  drawer.stack.push({ title, render });
  paintDrawer();
}
function paintDrawer() {
  const d = $('#drawer'); d.hidden = drawer.stack.length === 0;
  const crumbs = $('#crumbs'); crumbs.replaceChildren();
  drawer.stack.forEach((v, i) => {
    if (i) crumbs.append(el('span', { class: 'sep', text: '›' }));
    crumbs.append(i === drawer.stack.length - 1 ? el('strong', { text: v.title })
      : el('a', { text: v.title, onclick: () => { drawer.stack = drawer.stack.slice(0, i + 1); paintDrawer(); } }));
  });
  const body = $('#drawer-body'); body.replaceChildren(el('div', { class: 'muted', text: 'Loading…' }));
  const top = drawer.stack.at(-1);
  if (top) Promise.resolve(top.render(body)).catch(e => body.replaceChildren(el('div', { class: 'empty', text: 'Could not load: ' + e.message })));
}
$('#drawer-close').addEventListener('click', () => { drawer.stack = []; paintDrawer(); });
addEventListener('keydown', e => { if (e.key === 'Escape' && drawer.stack.length) { drawer.stack.pop(); paintDrawer(); } });

function filterText(f) {
  return Object.entries(f).filter(([k, v]) => v !== '' && v != null && k !== 'run' && k !== 'scored').map(([k, v]) => `${k}: ${v}`).join(' · ');
}

// metric view: number -> components -> breakdowns -> worst list
function metricView(key, filters, title) {
  const m = METRICS[key];
  openView(title || m.label, async body => {
    const f = { ...filters };
    if (key !== 'hallucination') f.scored = '1';
    const a = await api('/api/agg', f);
    const v = m.f(a.rates), sm = a.sums;
    const [l1, l2] = m.formula(sm);
    body.replaceChildren(
      el('div', { class: 'card' },
        el('div', { class: 'card-head' }, el('h2', { text: `${m.label} = ${key.startsWith('slot_') || ['kannada_kept', 'english_latin'].includes(key) ? pct(v) : pct(v, 2)}` }),
          passBadge(v, targetFor(key)), el('span', { class: 'muted small', text: `${runName(runById(f.run))} · ${filterText(f) || 'all'} · ${num(sm.scored || sm.responses)} responses` })),
        el('div', { class: 'formula' }, el('b', { text: l1[0] }), el('br'), l2[0]),
        el('div', { class: 'tiles' }, m.comps.map(([lab, k]) => el('div', { class: 'tile static' }, el('span', { class: 'lab', text: lab }), el('span', { class: 'val mono', text: num(sm[k]) }))))));
    if (key === 'wer' || key === 'mer') {
      body.append(el('div', { class: 'card' }, el('h3', { text: 'Kannada vs English words' }),
        el('div', { class: 'tiles' }, ['kn_wer', 'en_wer'].map(k => tileFor(k, a.rates[k], f, METRICS[k].formula(sm)[1][0])))));
    }
    const groups = [['test_set', 'By test set'], ['speaker', 'By speaker'], ['side', 'By side (A agent, C customer)'], ['condition', 'By condition']];
    const grid = el('div', { class: 'grid2' });
    body.append(grid);
    for (const [g, lab] of groups) {
      const res = await api('/api/agg', { ...f, group_by: g });
      const rows = res.groups.filter(x => x.key != null && (m.f(x.rates) != null)).map(x => ({
        label: x.key, value: m.f(x.rates), tip: [`${num(x.sums.scored || x.sums.responses)} responses`, 'click: the responses'],
        onClick: () => listView(`${m.label} · ${g} ${x.key}`, { ...f, [g === 'test_set' ? 'test_set' : g]: x.key }, m)
      }));
      if (rows.length > 1 || g === 'test_set') grid.append(el('div', { class: 'card' }, el('h3', { text: lab }), barList(rows.slice(0, 30), { fmt: v => pct(v), width: 460, labelW: 150 })));
    }
    if (m.slot) {
      body.append(el('div', { class: 'card' }, el('h3', { text: 'Responses by outcome' }), el('div', { class: 'row' },
        ['wrong', 'missed', 'extra', 'correct'].map(o => el('button', { class: 'btn', text: `${o} (${num(sm[m.slot + '__' + o])})`,
          onclick: () => listView(`${m.label} · ${o}`, { ...f, slot: m.slot, outcome: o }, m) })))));
    }
    body.append(el('div', { class: 'row' }, el('button', { class: 'btn primary', text: m.only === 'hallucination' ? 'Show the clips with text' : 'Worst responses first',
      onclick: () => listView(`${m.label} · worst`, { ...f, only: m.only || 'errors', min_words: m.only ? '' : 1 }, m) })));
  });
}
function tileFor(key, v, filters, detail) {
  const m = METRICS[key];
  const fmtv = ['wer', 'cer', 'mer', 'cer_names_either', 'kn_wer', 'en_wer'].includes(key) ? pct(v, 2) : pct(v);
  return el('button', { class: 'tile', onclick: () => metricView(key, filters) },
    el('span', { class: 'lab', text: m.label }), el('span', { class: 'val mono', text: fmtv }),
    el('span', { class: 'det' }, detail || '', ' ', passBadge(v, targetFor(key))));
}

// list of single responses
function listView(title, filters, m) {
  openView(title, async body => {
    let offset = 0;
    const sort = filters.sort || m?.sort || 'wer';
    const box = el('div', { class: 'card' });
    body.replaceChildren(box);
    async function page() {
      const res = await api('/api/responses', { ...filters, sort, offset, limit: 50 });
      const t = el('table', { class: 't' }, el('tr', {}, ['#', 'clip', 'condition', 'reference', 'output', 'S/D/I/N', 'WER', 'STT'].map(h => el('th', { text: h, class: ['S/D/I/N', 'WER', 'STT'].includes(h) ? 'num' : '' }))));
      for (const r of res.rows) {
        const w = r.n_words ? (r.subs + r.dels + r.ins) / r.n_words : null;
        t.append(el('tr', { class: 'click', onclick: () => cardView(r.id) },
          el('td', { class: 'mono muted', text: r.id }), el('td', { class: 'small', text: r.clip_id }), el('td', { class: 'small', text: r.condition }),
          el('td', { text: (r.reference ?? '(no reference)').slice(0, 90) }), el('td', { text: (r.cleaned_output || '∅').slice(0, 90) }),
          el('td', { class: 'num mono', text: r.n_words != null ? `${r.subs}/${r.dels}/${r.ins}/${r.n_words}` : '–' }),
          el('td', { class: 'num mono', text: w == null ? (r.hallucination ? 'text!' : '–') : pct(w, 0) }), el('td', { class: 'num mono', text: ms(r.stt_ms) })));
      }
      box.replaceChildren(el('div', { class: 'card-head' }, el('h2', { text: `${num(res.total)} responses` }),
        el('span', { class: 'muted small', text: `${filterText(filters)} · sorted by ${sort}, worst first · click a row for the full response` })), t,
        el('div', { class: 'row', style: 'margin-top:12px' },
          el('button', { class: 'btn', text: '‹ previous', disabled: offset === 0, onclick: () => { offset = Math.max(0, offset - 50); page(); } }),
          el('span', { class: 'muted small', text: `${offset + 1}–${Math.min(offset + 50, res.total)} of ${num(res.total)}` }),
          el('button', { class: 'btn', text: 'next ›', disabled: offset + 50 >= res.total, onclick: () => { offset += 50; page(); } })));
    }
    await page();
  });
}

// ------------------------------------------------------------------ the full response card
function cardView(id) { openView(`response #${id}`, body => renderCard(id, body)); }
async function renderCard(id, body) {
  const r = await api(`/api/response/${id}`);
  const w = r.n_words ? (r.subs + r.dels + r.ins) / r.n_words : null;
  const head = el('div', { class: 'card' },
    el('div', { class: 'card-head' }, el('h2', { text: `${r.clip_id} · ${r.condition}` }),
      el('span', { class: 'muted small', text: `run #${r.run_id} · ${r.model} ${r.model_version || ''} · ${r.test_set}${r.sets?.length ? ' (' + r.sets.join(', ') + ')' : ''}` })),
    el('audio', { controls: true, preload: 'none', src: `/api/audio/${id}` }),
    el('div', { class: 'note' }, r.audio?.length ? `Saved audio (${r.audio[0].reason}).` : 'Audio re-created from the source clip and the variant seed (not stored).'));
  const diff = el('div', { class: 'card' }, el('h3', { text: 'Reference vs output' }));
  if (r.alignment) {
    const d = el('div', { class: 'diff' });
    for (const [op, a, b] of r.alignment) {
      if (op === '=') d.append(el('span', { class: 'w', text: a }), ' ');
      else if (op === 'S') d.append(el('span', { class: 'diffpair' }, el('span', { class: 'w S', text: b, title: `substituted: reference "${a}"` }), el('span', { class: 'ref', text: a })), ' ');
      else if (op === 'D') d.append(el('span', { class: 'w D', text: a, title: 'deleted (missing in output)' }), ' ');
      else d.append(el('span', { class: 'w I', text: '+' + b, title: 'inserted (not in reference)' }), ' ');
    }
    diff.append(el('div', { class: 'legend' }, el('span', {}, el('span', { class: 'sw', style: 'background:var(--warn-soft);border:1px solid var(--warn)' }), 'substitution (reference below)'),
      el('span', {}, el('span', { class: 'sw', style: 'background:var(--bad-soft);border:1px solid var(--bad)' }), 'deletion'),
      el('span', {}, el('span', { class: 'sw', style: 'background:#e8f0fd;border:1px solid var(--s1)' }), 'insertion')), d);
  }
  diff.append(el('dl', { class: 'kv' }, el('dt', { text: 'reference' }), el('dd', { text: r.reference ?? '(none: not scored)' }),
    el('dt', { text: 'output (cleaned)' }), el('dd', { text: r.cleaned_output || '∅ (no text)' }),
    el('dt', { text: 'raw model output' }), el('dd', { text: r.raw_output || '∅' })));
  const mets = el('div', { class: 'card' }, el('h3', { text: 'Metrics' }), el('div', { class: 'tiles' },
    tileStatic('WER', w == null ? '–' : pct(w, 1), r.n_words != null ? `(${r.subs}+${r.dels}+${r.ins})/${r.n_words}` : ''),
    tileStatic('CER', r.n_chars ? pct((r.c_subs + r.c_dels + r.c_ins) / r.n_chars, 1) : '–', r.n_chars ? `(${r.c_subs}+${r.c_dels}+${r.c_ins})/${r.n_chars}` : ''),
    tileStatic('MER', r.n_words ? pct((r.subs + r.dels + r.ins) / (r.hits + r.subs + r.dels + r.ins), 1) : '–', ''),
    tileStatic('Kannada words S/D/I/N', r.kn_n != null ? `${r.kn_subs}/${r.kn_dels}/${r.kn_ins}/${r.kn_n}` : '–', ''),
    tileStatic('English words S/D/I/N', r.en_n != null ? `${r.en_subs}/${r.en_dels}/${r.en_ins}/${r.en_n}` : '–', ''),
    tileStatic('Kannada kept', r.kn_ref ? `${r.kn_kept}/${r.kn_ref}` : '–', ''),
    tileStatic('English in Latin', r.en_ref ? `${r.en_latin}/${r.en_ref}` : '–', ''),
    tileStatic('Confidence', r.confidence ?? '–', r.low_conf_words?.length ? 'low: ' + r.low_conf_words.join(', ') : ''),
    tileStatic('RTF', r.rtf ?? '–', r.model_calls != null ? `${r.model_calls} model calls, ${ms(r.model_ms_total)}` : ''),
    r.hallucination != null ? tileStatic('Hallucination', r.hallucination ? 'yes' : 'no', 'no-speech clip') : null));
  const slots = el('div', { class: 'card' }, el('h3', { text: 'Slots: expected vs got' }), el('table', { class: 't' },
    el('tr', {}, ['slot', 'expected', 'got', 'outcome'].map(h => el('th', { text: h }))),
    Object.entries(r.slots || {}).map(([k, v]) => el('tr', {}, el('td', { text: k }), el('td', { text: JSON.stringify(v.expected) }), el('td', { text: JSON.stringify(v.got) }),
      el('td', {}, el('span', { class: 'status ' + (v.outcome === 'correct' ? 'ok' : ['wrong', 'missed', 'extra'].includes(v.outcome) ? 'bad' : 'na'),
        text: { correct: '✓ correct', wrong: '✗ wrong', missed: '✗ missed', extra: '! extra', none: '– none', unscored: '– unscored' }[v.outcome] || v.outcome }))))));
  const tl = el('div', { class: 'card' }, el('h3', { text: 'Timeline (stream time)' }), timeline(r),
    el('table', { class: 't' }, el('tr', {}, ['turn', 'speech', 'final_candidate', 'end_of_turn', 'VAD', 'model', 'clean-up', 'slots', 'wait', ''].map(h => el('th', { text: h }))),
      r.timings.map(t => el('tr', {}, el('td', { text: t.turn_idx }), el('td', { class: 'mono', text: `${t.speech_start_s?.toFixed?.(2)}–${t.speech_end_s?.toFixed?.(2)} s` }),
        el('td', { class: 'mono', text: ms(t.final_candidate_ms) }), el('td', { class: 'mono', text: ms(t.end_of_turn_ms) }), el('td', { class: 'mono', text: t.vad_ms == null ? '–' : t.vad_ms.toFixed(1) + ' ms' }),
        el('td', { class: 'mono', text: ms(t.model_ms) }), el('td', { class: 'mono', text: t.cleanup_ms == null ? '–' : t.cleanup_ms.toFixed(1) + ' ms' }),
        el('td', { class: 'mono', text: t.slots_ms == null ? '–' : t.slots_ms.toFixed(1) + ' ms' }), el('td', { class: 'mono', text: ms(t.endpoint_wait_ms) }),
        el('td', { class: 'small muted', text: [t.first_turn ? 'first turn (cold)' : 'warm', t.realtime ? `real time, ${t.streams} stream(s)` : '', t.reason || '', t.candidate_cancelled ? `${t.candidate_cancelled} cancelled` : ''].filter(Boolean).join(' · ') })))),
    r.events.length ? el('table', { class: 't', style: 'margin-top:12px' }, el('tr', {}, ['event', 'at', 'duration', 'recovery', 'detail'].map(h => el('th', { text: h }))),
      r.events.map(e => el('tr', {}, el('td', { text: e.kind }), el('td', { class: 'mono', text: e.at_s == null ? '–' : e.at_s.toFixed(2) + ' s' }), el('td', { class: 'mono', text: ms(e.duration_ms) }),
        el('td', { class: 'mono', text: e.recovery_ms == null ? (['gap', 'barge_in', 'reconnect'].includes(e.kind) ? 'not recovered' : '–') : ms(e.recovery_ms) }), el('td', { class: 'small', text: JSON.stringify(e.detail) })))) : null);
  const other = el('div', { class: 'card' }, el('h3', { text: 'Settings of this response' }),
    el('dl', { class: 'kv' }, ['family', 'speaker', 'side', 'gender', 'duration_s', 'pitch_hz', 'pitch_band', 'noise_type', 'snr_db', 'codec', 'pitch_shift', 'gain_db'].filter(k => r[k] != null)
      .flatMap(k => [el('dt', { text: k }), el('dd', { text: String(r[k]) })])),
    el('pre', { class: 'json', text: JSON.stringify(r.variant, null, 1) }),
    r.flags?.length ? el('div', {}, 'Review flags: ', r.flags.map(f => el('span', { class: 'pill', text: f }))) : null,
    r.same_clip?.length ? el('div', { style: 'margin-top:8px' }, el('h3', { text: 'Same clip and condition in other runs' }),
      el('div', { class: 'row' }, r.same_clip.map(o => el('button', { class: 'btn', text: `#${o.id} ${o.model}`, onclick: () => compareResponses(id, o.id) })))) : null);
  body.replaceChildren(head, diff, mets, slots, tl, other);
}
function tileStatic(lab, val, det) {
  return el('div', { class: 'tile static' }, el('span', { class: 'lab', text: lab }), el('span', { class: 'val mono', style: 'font-size:20px', text: String(val) }), el('span', { class: 'det', text: det }));
}
function timeline(r) {
  const dur = Math.max(r.duration_s || 0, ...r.timings.map(t => (t.speech_end_s || 0) + ((t.end_of_turn_ms || 0) / 1000)),
    ...r.events.map(e => (e.at_s || 0) + (e.duration_ms || 0) / 1000), 0.5);
  const W = 860, H = 92, L = 10, X = v => L + (W - 2 * L) * v / dur;
  const svg = s('svg', { class: 'chart', viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': 'timeline' });
  svg.append(s('line', { x1: L, x2: W - L, y1: 60, y2: 60, class: 'axisline' }));
  for (let t = 0; t <= dur; t += dur > 8 ? 2 : 1) svg.append(s('text', { x: X(t), y: 80, 'text-anchor': 'middle' }, t + ' s'));
  for (const e of r.events) {
    if (e.at_s == null) continue;
    const x = X(e.at_s), w = Math.max(2, X(e.at_s + (e.duration_ms || 0) / 1000) - x);
    const m = s('rect', { x, y: 6, width: w, height: 10, rx: 2, fill: 'var(--s2)' });
    m.addEventListener('pointermove', ev => showTip(ev, [e.kind, `at ${e.at_s.toFixed(2)} s`, e.duration_ms ? ms(e.duration_ms) : '']));
    m.addEventListener('pointerleave', hideTip); svg.append(m);
  }
  for (const t of r.timings) {
    if (t.speech_start_s == null) continue;
    const a = X(t.speech_start_s), b = X(t.speech_end_s);
    const bar = s('rect', { x: a, y: 24, width: Math.max(2, b - a), height: 22, rx: 4, fill: 'var(--s1)' });
    bar.addEventListener('pointermove', ev => showTip(ev, [`turn ${t.turn_idx}: speech`, `${t.speech_start_s.toFixed(2)}–${t.speech_end_s.toFixed(2)} s`]));
    bar.addEventListener('pointerleave', hideTip); svg.append(bar);
    for (const [k, col, lab] of [['final_candidate_ms', 'var(--s3)', 'final_candidate (usable text)'], ['end_of_turn_ms', 'var(--text)', 'end_of_turn']]) {
      if (t[k] == null) continue;
      const x = X(t.speech_end_s + t[k] / 1000);
      const mk = s('line', { x1: x, x2: x, y1: 20, y2: 52, stroke: col, 'stroke-width': 2 });
      const hit = s('rect', { x: x - 5, y: 18, width: 10, height: 36, class: 'hit' });
      hit.addEventListener('pointermove', ev => showTip(ev, [ms(t[k]) + ' after end of speech', lab]));
      hit.addEventListener('pointerleave', hideTip); svg.append(mk, hit);
    }
  }
  return el('div', {}, el('div', { class: 'legend' }, el('span', {}, el('span', { class: 'sw', style: 'background:var(--s1)' }), 'speech (VAD)'),
    el('span', {}, el('span', { class: 'sw', style: 'background:var(--s3)' }), 'final_candidate'), el('span', {}, el('span', { class: 'sw', style: 'background:var(--text)' }), 'end_of_turn'),
    el('span', {}, el('span', { class: 'sw', style: 'background:var(--s2)' }), 'dropouts / gaps / barge-in / reconnect')), svg);
}
function compareResponses(a, b) {
  openView(`#${a} vs #${b}`, async body => {
    const L = el('div'), R = el('div');
    body.replaceChildren(el('div', { class: 'grid2' }, L, R));
    await Promise.all([renderCard(a, L), renderCard(b, R)]);
  });
}

// ------------------------------------------------------------------ toolbar
async function loadRuns() {
  state.runs = (await api('/api/runs')).runs;
  state.targets = await api('/api/targets');
  const full = state.runs.filter(r => r.type === 'full');
  const sel = $('#run-select'); sel.replaceChildren();
  for (const r of state.runs) sel.append(el('option', { value: r.id, text: `${runName(r)} · ${r.type} · ${r.status} · ${num(r.responses)} responses` }));
  const latest = {};
  for (const r of full) if (!latest[r.model] && r.status === 'done') latest[r.model] = r.id;
  state.run = state.run || latest['sv1_D'] || full[0]?.id || state.runs[0]?.id;
  sel.value = state.run;
  if (!state.shown.length) state.shown = Object.values(latest).sort((a, b) => a - b).slice(0, 4);  // oldest first: colours stay fixed per run
  const checks = $('#run-checks'); checks.replaceChildren();
  for (const r of full.slice(0, 12)) {
    const cb = el('input', { type: 'checkbox', checked: state.shown.includes(r.id) });
    cb.addEventListener('change', () => {
      if (cb.checked) { if (state.shown.length >= 4) { cb.checked = false; return; } state.shown.push(r.id); }
      else state.shown = state.shown.filter(x => x !== r.id);
      loadRuns().then(render);
    });
    const lab = el('label', {}, cb, el('span', { class: 'sw', style: `background:${state.shown.includes(r.id) ? colorOf(r.id) : 'var(--border-strong)'}` }), `#${r.id} ${r.model}`);
    checks.append(lab);
  }
  const d = await api('/api/disk');
  $('#chip-disk').replaceChildren('Disk ', el('strong', { text: bytes(d.total) }), ` (files ${bytes(d.files_total)}, tables ${bytes(d.tables_total)})`);
  const e = await api('/api/engine');
  $('#chip-engine').textContent = e.loaded.length ? `Loaded: ${e.loaded.join(', ')}` : 'No model loaded';
}
$('#run-select').addEventListener('change', e => { state.run = +e.target.value; render(); });
$('#csv-btn').addEventListener('click', () => {
  const k = $('#csv-kind').value;
  location.href = `/api/export.csv?kind=${k}&run=${state.tab === 'compare' ? state.shown.join(',') : state.run}`;
});
$('#pdf-btn').addEventListener('click', () => print());
function selectTab(name) {
  if (/^response=/.test(name)) return;
  state.tab = TABS[name] ? name : 'accuracy';
  for (const x of document.querySelectorAll('#tabs button')) x.setAttribute('aria-selected', x.dataset.tab === state.tab ? 'true' : 'false');
  if (location.hash !== '#' + state.tab) history.replaceState(null, '', '#' + state.tab);
}
for (const b of document.querySelectorAll('#tabs button')) b.addEventListener('click', () => { selectTab(b.dataset.tab); render(); });
addEventListener('hashchange', () => { selectTab(location.hash.slice(1)); render(); });

// ------------------------------------------------------------------ tabs
async function render() {
  const main = $('#main');
  main.replaceChildren(el('div', { class: 'muted', text: 'Loading…' }));
  if (!state.runs.length) { main.replaceChildren(el('div', { class: 'card empty', text: 'No runs yet. Start one with scripts\\bench\\bench.py run --model sv1_D.' })); if (state.tab !== 'single') return; }
  try { await TABS[state.tab](main); } catch (e) { main.replaceChildren(el('div', { class: 'card empty', text: 'Could not load: ' + e.message })); }
}
function runHeader(extra) {
  const r = runById(state.run);
  return el('div', { class: 'card' }, el('div', { class: 'card-head' }, el('h2', { text: runName(r) }),
    el('span', { class: 'muted small', text: r ? `${r.type} run · ${r.status} · ${new Date(r.created_at).toLocaleString()} · ${r.model_version || ''} · model sha ${String(r.model_sha256 || '').slice(0, 12)} · git ${String(r.git_commit || '').slice(0, 8)}${r.git_dirty ? ' (uncommitted changes)' : ''} · ${r.hardware?.gpu || ''}` : '' })), extra || null);
}
function filterRow(onChange) {
  const ts = el('select', {}, [['', 'All scored test sets'], ['test_new_speakers', 'test_new_speakers'], ['test_v2_meta', 'test_v2_meta'], ['test_v2_script', 'test_v2_script'], ['test_v2', 'test_v2 (scored only via meta / script)'], ['test_v2_core', 'test_v2_core (scored only via meta / script)']]
    .map(([v, t]) => el('option', { value: v, text: t })));
  ts.value = state.filters.test_set;
  const sd = el('select', {}, [['', 'Both sides'], ['C', 'Customer'], ['A', 'Agent']].map(([v, t]) => el('option', { value: v, text: t })));
  sd.value = state.filters.side;
  ts.addEventListener('change', () => { state.filters.test_set = ts.value; onChange(); });
  sd.addEventListener('change', () => { state.filters.side = sd.value; onChange(); });
  return el('div', { class: 'row no-print' }, el('label', { class: 'field' }, 'Test set', ts), el('label', { class: 'field' }, 'Side', sd));
}

const TABS = {
  async accuracy(main) {
    const base = { run: state.run, family: 'clean', ...state.filters };
    const [a, ns, byKind] = await Promise.all([api('/api/agg', { ...base, scored: '1' }), api('/api/agg', { run: state.run, family: 'nospeech', headline_nospeech: '1' }),
      api('/api/agg', { run: state.run, family: 'nospeech', group_by: 'condition' })]);
    const R = a.rates;
    const tiles = el('div', { class: 'tiles' },
      ['wer', 'cer', 'mer', 'cer_names_either', 'kannada_kept', 'english_latin', 'kn_wer', 'en_wer'].map(k => tileFor(k, R[k], { ...base })),
      SLOTS.map(([k]) => tileFor('slot_' + k, R['slot_' + k], { ...base })),
      tileFor('hallucination', ns.rates.hallucination, { run: state.run, family: 'nospeech', headline_nospeech: '1' }, 'silence + non-speech noise'));
    main.replaceChildren(runHeader(el('div', {}, filterRow(render), el('div', { class: 'note', text: `${num(a.sums.scored)} scored responses (clean audio, 8 kHz telephone copies through the full service pipeline). Click any number to drill down.` }))),
      el('div', { class: 'card' }, el('h2', { text: 'Headline (clean test sets)' }), el('div', { style: 'margin-top:12px' }, tiles)));
    // models side by side
    if (state.shown.length) {
      const per = await Promise.all(state.shown.map(id => api('/api/agg', { ...base, run: id, scored: '1' })));
      const series = state.shown.map((id, i) => ({ name: runName(runById(id)), color: colorOf(id), values: per[i].rates,
        onClick: k => metricView(k, { ...base, run: id }) }));
      main.append(el('div', { class: 'grid2' },
        el('div', { class: 'card' }, el('h2', { text: 'Error rates by model' }), legend(series),
          groupedBars([{ key: 'wer', label: 'WER' }, { key: 'cer', label: 'CER' }, { key: 'mer', label: 'MER' }, { key: 'cer_names_either', label: 'CER names either' }, { key: 'kn_wer', label: 'WER Kannada words' }, { key: 'en_wer', label: 'WER English words' }], series, { fmt: v => pct(v, 1) })),
        el('div', { class: 'card' }, el('h2', { text: 'Slots and script by model' }), legend(series),
          groupedBars([...SLOTS.map(([k, l]) => ({ key: 'slot_' + k, label: l })), { key: 'english_latin', label: 'English in Latin' }, { key: 'kannada_kept', label: 'Kannada kept' }], series, { fmt: v => pct(v, 1) }))));
    }
    // breakdowns of the selected run
    const [bySet, bySpk] = await Promise.all([api('/api/agg', { ...base, scored: '1', group_by: 'test_set' }), api('/api/agg', { ...base, scored: '1', group_by: 'speaker' })]);
    const toRows = (gs, k = 'wer') => gs.filter(g => g.rates[k] != null).map(g => ({ label: g.key, value: g.rates[k], tip: [`${num(g.sums.scored)} responses`, `S ${g.sums.subs} · D ${g.sums.dels} · I ${g.sums.ins} · N ${g.sums.n_words}`],
      onClick: () => metricView('wer', { ...base, ...(g.key && bySet.groups.includes(g) ? { test_set: g.key } : { speaker: g.key }) }) }));
    const slotT = el('table', { class: 't' }, el('tr', {}, ['slot', 'correct', 'wrong', 'missed', 'extra', 'accuracy'].map((h, i) => el('th', { class: i ? 'num' : '', text: h }))),
      SLOTS.map(([k, l]) => el('tr', { class: 'click', onclick: () => metricView('slot_' + k, base) }, el('td', { text: l }),
        ['correct', 'wrong', 'missed', 'extra'].map(o => el('td', { class: 'num mono', text: num(a.sums[k + '__' + o]) })), el('td', { class: 'num mono', text: pct(R['slot_' + k]) }))));
    main.append(el('div', { class: 'grid2' },
      el('div', { class: 'card' }, el('h2', { text: 'WER by test set' }), barList(toRows(bySet.groups), { fmt: v => pct(v, 1), width: 520 })),
      el('div', { class: 'card' }, el('h2', { text: 'Slots: correct / wrong / missed' }), slotT, el('div', { class: 'note', text: 'correct + wrong + missed = clips whose reference has the slot; extra = found in the output but not in the reference.' }))),
      el('div', { class: 'grid2' },
        el('div', { class: 'card' }, el('h2', { text: 'WER by speaker' }), barList(toRows(bySpk.groups).sort((x, y) => y.value - x.value).slice(0, 25), { fmt: v => pct(v, 1), width: 520 })),
        el('div', { class: 'card' }, el('h2', { text: 'Hallucination by kind (clips without speech)' }),
          barList(byKind.groups.map(g => ({ label: g.key.replace('nospeech:', ''), value: g.rates.hallucination, tip: [`${g.sums.halluc_n} of ${g.sums.nospeech_n} clips gave text`],
            onClick: () => metricView('hallucination', { run: state.run, family: 'nospeech', condition: g.key }) })), { fmt: v => pct(v, 0), max: 1, width: 520 }),
          el('div', { class: 'note', text: 'Headline = silence, street, office, home, fan, music. Cafe, TV and Kannada babble contain real background speech; text there is shown separately.' }))));
  },

  async latency(main) {
    const L = await api('/api/latency', { run: state.run, family: 'clean' });
    const a = L.all, t = state.targets.stt_p90_ms?.max ?? 150;
    const stt = a.final_candidate_ms, eot = a.end_of_turn_ms;
    const T = (lab, v, det, onClick, target) => el('button', { class: 'tile', onclick: onClick }, el('span', { class: 'lab', text: lab }), el('span', { class: 'val mono', text: ms(v) }),
      el('span', { class: 'det' }, det || '', ' ', target ? passBadge(v, { max: target, label: `≤ ${target} ms` }) : null));
    const slow = (k, title) => () => listView(title, { run: state.run, family: 'clean', sort: 'stt' }, { sort: 'stt' });
    main.replaceChildren(runHeader(el('div', { class: 'note', text: `${num(a.turns)} turns, clean test sets, offline stream time (silence actually waited + measured decode). Real-time numbers under load are on the Resources tab.` })),
      el('div', { class: 'card' }, el('h2', { text: 'End of speech → usable text' }), el('div', { class: 'tiles', style: 'margin-top:12px' },
        T('STT p50 (final_candidate)', stt.p50, '', slow()), T('STT p90', stt.p90, '', slow(), t), T('STT p99', stt.p99, '', slow()),
        T('End of turn p50', eot.p50, '', slow()), T('End of turn p90', eot.p90, '', slow(), state.targets.end_of_turn_p90_ms?.max), T('End of turn p99', eot.p99, '', slow()))));
    // pipeline strip
    const part = (k) => a[k]?.p50;
    const strip = el('div', { class: 'tiles' },
      tileStatic('Speech ends', '0 ms', 'reference point'),
      tileStatic('final_candidate', ms(stt.p50), 'p50 · usable text'),
      tileStatic('end_of_turn', ms(eot.p50), 'p50 · turn closed'),
      el('div', { class: 'tile static next' }, el('span', { class: 'lab', text: 'LLM first token' }), el('span', { class: 'val', style: 'font-size:18px', text: 'coming next' }), el('span', { class: 'det', text: 'not connected yet' })),
      el('div', { class: 'tile static next' }, el('span', { class: 'lab', text: 'TTS first audio' }), el('span', { class: 'val', style: 'font-size:18px', text: 'coming next' }), el('span', { class: 'det', text: 'not connected yet' })),
      el('div', { class: 'tile static next' }, el('span', { class: 'lab', text: 'Full response time' }), el('span', { class: 'val', style: 'font-size:14px;font-weight:600', text: 'STT + LLM first token + TTS first audio' }), el('span', { class: 'det', text: 'added when LLM and TTS exist' })));
    const parts = [['vad_ms', 'VAD (endpointer CPU)'], ['model_ms', 'Model (decode)'], ['cleanup_ms', 'Clean-up'], ['slots_ms', 'Slots'], ['endpoint_wait_ms', 'Silence waited (end of turn)']];
    const tbl = (sets) => el('table', { class: 't' }, el('tr', {}, el('th', { text: 'part' }), sets.flatMap(([, lab]) => ['p50', 'p90', 'p99'].map(p => el('th', { class: 'num', text: `${lab} ${p}` })))),
      [['final_candidate_ms', 'STT (final_candidate)'], ['end_of_turn_ms', 'End of turn'], ...parts].map(([k, lab]) => el('tr', {}, el('td', { text: lab }),
        sets.flatMap(([key]) => ['p50', 'p90', 'p99'].map(p => el('td', { class: 'num mono', text: L[key]?.[k]?.[p] == null ? '–' : (L[key][k][p] < 10 ? L[key][k][p].toFixed(1) + ' ms' : ms(L[key][k][p])) }))))));
    main.append(el('div', { class: 'card' }, el('h2', { text: 'Pipeline: speech end → final_candidate → end_of_turn → (LLM → TTS)' }), el('div', { style: 'margin-top:12px' }, strip)),
      el('div', { class: 'grid2' },
        el('div', { class: 'card' }, el('h2', { text: 'Parts per turn (median)' }), barList(parts.map(([k, lab]) => ({ label: lab, value: part(k), tip: [`p90 ${ms(a[k]?.p90)}`, `p99 ${ms(a[k]?.p99)}`] })), { fmt: v => v < 10 ? v.toFixed(1) + ' ms' : ms(v), width: 520 }),
          el('div', { class: 'note', text: 'STT latency = the speculative decode starting inside the pause; the silence waited for the end of turn (450 ms fallback) is a setting, not compute.' })),
        el('div', { class: 'card' }, el('h2', { text: 'STT latency distribution' }), L.histogram ? histogram(L.histogram, { target: t }) : el('div', { class: 'empty', text: 'No turns' }))),
      el('div', { class: 'card' }, el('h2', { text: 'p50 / p90 / p99: all turns, first turn of a session (cold) vs later turns (warm)' }), tbl([['all', 'all'], ['cold', 'cold'], ['warm', 'warm']]),
        el('div', { class: 'note', text: `First turn after the model loaded (service warm-up done): STT ${ms(L.run_cold?.final_candidate_ms?.p50)}. First decode with NO warm-up: ${ms(runById(state.run)?.cold_ms)} (load ${runById(state.run)?.load_s ?? '–'} s).` })));
    const lv = Object.keys(L).filter(k => /^streams_\d+$/.test(k));
    if (lv.length) {
      main.append(el('div', { class: 'card' }, el('h2', { text: 'Under load: real-time streams (wall clock)' }), tbl(lv.map(k => [k, k.replace('streams_', '') + ' stream' + (k.endsWith('_1') ? '' : 's')]))));
    }
    if (state.shown.length) {
      const per = await Promise.all(state.shown.map(id => api('/api/latency', { run: id, family: 'clean' })));
      const series = state.shown.map((id, i) => ({ name: runName(runById(id)), color: colorOf(id), values: { p50: per[i].all.final_candidate_ms.p50, p90: per[i].all.final_candidate_ms.p90, p99: per[i].all.final_candidate_ms.p99, model: per[i].all.model_ms.p90 } }));
      main.append(el('div', { class: 'card' }, el('h2', { text: 'STT latency by model' }), legend(series),
        groupedBars([{ key: 'p50', label: 'STT p50' }, { key: 'p90', label: 'STT p90' }, { key: 'p99', label: 'STT p99' }, { key: 'model', label: 'model decode p90' }], series, { fmt: ms })));
    }
  },

  async resources(main) {
    const R = await api('/api/resources', { run: state.run });
    const L = await api('/api/latency', { run: state.run, family: 'streams' });
    const hw = R.hardware?.hardware || {};
    const pts = k => R.samples.map(x => ({ x: new Date(x.t), y: x[k], tip: [x.phase + (x.streams ? ` (${x.streams} streams)` : ''), new Date(x.t).toLocaleTimeString()] }));
    const ph = Object.entries(R.summary);
    main.replaceChildren(runHeader(el('dl', { class: 'kv' }, [['GPU', `${hw.gpu || '–'} · ${mib(hw.vram_total_mib)} · driver ${hw.driver || '–'}`], ['CPU', `${hw.cpu || '–'} · ${hw.cpu_threads || '–'} threads`],
      ['RAM', mib(hw.ram_total_mib)], ['Model load', `${R.hardware?.load_s ?? '–'} s · first decode without warm-up ${ms(R.hardware?.cold_ms)}`]].flatMap(([k, v]) => [el('dt', { text: k }), el('dd', { text: v })]))),
      el('div', { class: 'card' }, el('h2', { text: 'Per phase (mean / max)' }), el('table', { class: 't' },
        el('tr', {}, ['phase', 'samples', 'VRAM card', 'VRAM this run', 'GPU %', 'CPU %', 'RAM machine', 'RAM process'].map((h, i) => el('th', { class: i > 1 ? 'num' : '', text: h }))),
        ph.map(([p, v]) => el('tr', {}, el('td', { text: p }), el('td', { class: 'num', text: v.samples }),
          ...[['vram_used_mib', mib], ['vram_proc_mib', mib], ['gpu_util', x => Math.round(x) + '%'], ['cpu_pct', x => Math.round(x) + '%'], ['ram_used_mib', mib], ['proc_rss_mib', mib]]
            .map(([k, f]) => el('td', { class: 'num mono', text: v[k] ? `${f(v[k].mean)} / ${f(v[k].max)}` : '–' }))))),
        el('div', { class: 'note', text: '"VRAM this run" = dedicated GPU memory of the benchmark process, from Windows performance counters. "VRAM card" includes the desktop and other programs.' })),
      el('div', { class: 'grid2' },
        el('div', { class: 'card' }, el('h3', { text: 'VRAM used by this run (MB)' }), lineChart(pts('vram_proc_mib'), { fmt: v => Math.round(v) + '' })),
        el('div', { class: 'card' }, el('h3', { text: 'GPU utilisation (%)' }), lineChart(pts('gpu_util'), { fmt: v => Math.round(v) + '%' })),
        el('div', { class: 'card' }, el('h3', { text: 'CPU, whole machine (%)' }), lineChart(pts('cpu_pct'), { fmt: v => Math.round(v) + '%' })),
        el('div', { class: 'card' }, el('h3', { text: 'RAM used by the benchmark process (MB)' }), lineChart(pts('proc_rss_mib'), { fmt: v => Math.round(v) + '' }))),
      el('div', { class: 'grid2' },
        el('div', { class: 'card' }, el('h2', { text: 'RTF (model compute ÷ audio length)' }), el('table', { class: 't' }, el('tr', {}, ['audio', 'responses', 'RTF mean', 'RTF p90'].map((h, i) => el('th', { class: i ? 'num' : '', text: h }))),
          R.rtf.map(x => el('tr', {}, el('td', { text: x.family }), el('td', { class: 'num', text: num(x.n) }), el('td', { class: 'num mono', text: Number(x.rtf).toFixed(4) }), el('td', { class: 'num mono', text: Number(x.rtf_p90).toFixed(4) })))),
          el('div', { class: 'note', text: 'Includes every decode the streaming pipeline makes (speculative decodes at pauses), not one decode per clip.' })),
        el('div', { class: 'card' }, el('h2', { text: '1 / 2 / 4 concurrent real-time streams' }), streamsTable(L, R.summary))));
  },

  async robustness(main) {
    const run = state.run;
    const [g, clean, pitchReal] = await Promise.all([api('/api/agg', { run, group_by: 'condition', scored: '1' }), api('/api/agg', { run, family: 'clean', scored: '1', test_set: 'test_new_speakers' }),
      api('/api/agg', { run, family: 'clean', scored: '1', group_by: 'pitch_band' })]);
    const by = Object.fromEntries(g.groups.map(x => [x.key, x]));
    const mSel = el('select', {}, [['wer', 'WER'], ['cer', 'CER'], ['slot_amount', 'Amount slot'], ['slot_want', "Want / don't want"], ['english_latin', 'English in Latin'], ['kannada_kept', 'Kannada kept']].map(([v, t]) => el('option', { value: v, text: t })));
    mSel.value = state.robMetric || 'wer';
    mSel.addEventListener('change', () => { state.robMetric = mSel.value; render(); });
    const mk = mSel.value, M = METRICS[mk], lower = !!M.lower;
    const fmt = v => pct(v, 1);
    const types = [...new Set(g.groups.filter(x => x.key.startsWith('noise:')).map(x => x.key.slice(6).split('@')[0]))];
    const snrs = [...new Set(g.groups.filter(x => x.key.startsWith('noise:')).map(x => +x.key.split('@')[1]))].sort((a, b) => b - a);
    const cols = [{ key: 'clean', label: 'clean' }, ...snrs.map(v => ({ key: v, label: `${v} dB` }))];
    const heat = types.length ? heatTable(types.map(t => ({ key: t, label: t })), cols,
      (r, c) => c.key === 'clean' ? M.f(clean.rates) : by[`noise:${r.key}@${c.key}`] ? M.f(by[`noise:${r.key}@${c.key}`].rates) : null,
      { fmt, lowerBetter: lower, onClick: (r, c) => metricView(mk, c.key === 'clean' ? { run, family: 'clean', test_set: 'test_new_speakers' } : { run, condition: `noise:${r.key}@${c.key}` }) }) : el('div', { class: 'empty', text: 'No noise conditions in this run' });
    main.replaceChildren(runHeader(el('div', { class: 'row' }, el('label', { class: 'field' }, 'Metric', mSel),
      el('div', { class: 'note', text: 'bench_noisy_v1: 100 locked test_new_speakers clips (60 customer, 40 agent). "clean" = the same speakers\' clean test set. Every cell opens its responses.' }))),
      el('div', { class: 'card' }, el('h2', { text: `${M.label}: background sound × SNR` }), heat));
    const condBars = (prefix, title) => {
      const keys = g.groups.map(x => x.key).filter(k => k.startsWith(prefix));
      if (!keys.length) return null;
      return el('div', { class: 'card' }, el('h2', { text: title }), barList([{ label: 'clean (same speakers)', value: M.f(clean.rates), color: 'var(--faint)' },
        ...keys.map(k => ({ label: k.slice(prefix.length), value: M.f(by[k].rates), tip: [`${num(by[k].sums.scored)} responses`], onClick: () => metricView(mk, { run, condition: k }) }))], { fmt, width: 400, labelW: 120 }));
    };
    main.append(el('div', { class: 'grid3' }, condBars('codec:', 'Phone / VoIP / streaming codecs'), condBars('pitch:', 'Pitch-shifted voices (±4 semitones)'), condBars('gain:', 'Soft (−20 dB) / loud (+12 dB, clipped)')),
      el('div', { class: 'card' }, el('h2', { text: 'Real voices by pitch band (clean audio, median F0)' }),
        barList(pitchReal.groups.filter(x => x.key).map(x => ({ label: `${x.key} (${x.key === 'low' ? '< 140' : x.key === 'high' ? '≥ 200' : '140–200'} Hz)`, value: M.f(x.rates), tip: [`${num(x.sums.scored)} responses`],
          onClick: () => metricView(mk, { run, family: 'clean', pitch_band: x.key }) })), { fmt, width: 640 })));
    if (state.shown.length > 1) {
      const per = await Promise.all(state.shown.map(id => api('/api/agg', { run: id, group_by: 'condition', scored: '1' })));
      const keys = ['noise:street@5', 'noise:office@5', 'noise:fan@5', 'noise:music@5', 'noise:tv@5', 'noise:babble_kn@5', 'codec:amr_nb', 'codec:gsm', 'codec:opus', 'pitch:low', 'pitch:high', 'gain:soft'];
      const series = state.shown.map((id, i) => ({ name: runName(runById(id)), color: colorOf(id), values: Object.fromEntries(per[i].groups.map(x => [x.key, M.f(x.rates)])), onClick: k => metricView(mk, { run: id, condition: k }) }));
      main.append(el('div', { class: 'card' }, el('h2', { text: `${M.label} by model (5 dB SNR, codecs, pitch, gain)` }), legend(series), groupedBars(keys.map(k => ({ key: k, label: k })), series, { fmt })));
    }
  },

  async reliability(main) {
    const run = state.run;
    const [g, ev] = await Promise.all([api('/api/agg', { run, family: 'reliability', group_by: 'condition', scored: '1' }), api('/api/events', { run, family: 'reliability' })]);
    const base = await api('/api/agg', { run, family: 'clean', scored: '1', test_set: 'test_new_speakers' });
    const t = el('table', { class: 't' }, el('tr', {}, ['condition', 'responses', 'WER', 'CER', 'Amount', "Want / don't want", 'English in Latin'].map((h, i) => el('th', { class: i ? 'num' : '', text: h }))),
      el('tr', {}, el('td', { class: 'muted', text: 'clean (same speakers)' }), el('td', { class: 'num', text: num(base.sums.scored) }),
        ['wer', 'cer', 'slot_amount', 'slot_want', 'english_latin'].map(k => el('td', { class: 'num mono muted', text: pct(base.rates[k], 1) }))),
      g.groups.map(x => el('tr', { class: 'click', onclick: () => metricView('wer', { run, condition: x.key }) }, el('td', { text: x.key }), el('td', { class: 'num', text: num(x.sums.scored) }),
        ['wer', 'cer', 'slot_amount', 'slot_want', 'english_latin'].map(k => el('td', { class: 'num mono', text: pct(x.rates[k], 1) })))));
    const et = el('table', { class: 't' }, el('tr', {}, ['event', 'condition', 'count', 'mean length', 'recovery p50', 'recovery p90', 'not recovered', 'merged with echo', 'turn lost at drop'].map((h, i) => el('th', { class: i > 1 ? 'num' : '', text: h }))),
      ev.events.filter(e => e.kind !== 'candidate_cancelled').map(e => el('tr', { class: 'click', onclick: () => listView(`${e.kind} · ${e.condition}`, { run, condition: e.condition }, METRICS.wer) },
        el('td', { text: e.kind }), el('td', { text: e.condition }), el('td', { class: 'num', text: num(e.n) }), el('td', { class: 'num mono', text: ms(e.duration_ms) }),
        el('td', { class: 'num mono', text: ms(e.recovery_p50) }), el('td', { class: 'num mono', text: ms(e.recovery_p90) }), el('td', { class: 'num', text: num(e.not_recovered) }),
        el('td', { class: 'num', text: e.kind === 'barge_in' ? num(e.merged_with_echo) : '–' }), el('td', { class: 'num', text: e.kind === 'reconnect' ? num(e.turn_lost_at_drop) : '–' }))));
    main.replaceChildren(runHeader(el('div', { class: 'note', text: 'Packet loss: random 20 ms frames lost, no concealment. Jitter: frames later than a 60 ms jitter buffer are dropped. Gap: one 600 ms outage mid-speech. Barge-in: the agent\'s voice as line echo at −18 dB, the customer starts 0.6 s into it. Reconnect: a real WebSocket dropped mid-speech and reopened.' })),
      el('div', { class: 'card' }, el('h2', { text: 'Accuracy under network and call faults' }), t),
      el('div', { class: 'card' }, el('h2', { text: 'Events and recovery' }), et,
        el('div', { class: 'note', text: 'Gap recovery: 0 when the turn simply continued; otherwise the time from the gap\'s end until speech was detected again. Barge-in recovery: 0 when the echo had already opened a turn (merged: echo words may be inserted). Reconnect: duration = drop → new connection ready; recovery = ready → first event.' })));
    const loss = g.groups.filter(x => x.key.startsWith('loss:'));
    if (state.shown.length && loss.length) {
      const per = await Promise.all(state.shown.map(id => api('/api/agg', { run: id, family: 'reliability', group_by: 'condition', scored: '1' })));
      const series = state.shown.map((id, i) => ({ name: runName(runById(id)), color: colorOf(id), values: Object.fromEntries(per[i].groups.map(x => [x.key, x.rates.wer])), onClick: k => metricView('wer', { run: id, condition: k }) }));
      main.append(el('div', { class: 'card' }, el('h2', { text: 'WER by model under faults' }), legend(series), groupedBars(g.groups.map(x => ({ key: x.key, label: x.key })), series, { fmt: v => pct(v, 1) })));
    }
  },

  async compare(main) {
    const ids = state.shown.length ? state.shown : [state.run];
    const rows = [['wer', 'WER (clean)', 'clean'], ['cer', 'CER (clean)', 'clean'], ['mer', 'MER (clean)', 'clean'], ['cer_names_either', 'CER names either (clean)', 'clean'],
      ['english_latin', 'English in Latin', 'clean'], ['kannada_kept', 'Kannada kept', 'clean'], ...SLOTS.map(([k, l]) => ['slot_' + k, l, 'clean']),
      ['hallucination', 'Hallucination (silence / noise)', 'nospeech'], ['wer', 'WER, noise at 5 dB (all types)', 'noise5'], ['wer', 'WER, codecs', 'codec'], ['wer', 'WER, packet loss 5%', 'loss5']];
    const data = await Promise.all(ids.map(async id => {
      const [c, n, z, k, l, lat] = await Promise.all([api('/api/agg', { run: id, family: 'clean', scored: '1' }), api('/api/agg', { run: id, family: 'nospeech', headline_nospeech: '1' }),
        api('/api/agg', { run: id, family: 'noise', scored: '1', snr_db: 5 }), api('/api/agg', { run: id, family: 'codec', scored: '1' }), api('/api/agg', { run: id, condition: 'loss:5', scored: '1' }),
        api('/api/latency', { run: id, family: 'clean' })]);
      return { clean: c.rates, nospeech: n.rates, noise5: z.rates, codec: k.rates, loss5: l.rates, lat };
    }));
    const t = el('table', { class: 't' }, el('tr', {}, el('th', { text: 'metric' }), ids.map(id => el('th', { class: 'num' }, el('span', { class: 'sw', style: `background:${colorOf(id)};margin-right:6px` }), runName(runById(id)))), el('th', { text: 'target' })));
    const fmtOf = k => ['wer', 'cer', 'mer', 'cer_names_either'].includes(k) ? (v => pct(v, 2)) : (v => pct(v, 1));
    for (const [k, lab, src] of rows) {
      const tg = src === 'clean' || src === 'nospeech' ? targetFor(k) : null;
      t.append(el('tr', {}, el('td', { text: lab }), data.map((d, i) => {
        const v = d[src][k];
        const delta = i > 0 && data[0][src][k] != null && v != null ? v - data[0][src][k] : null;
        return el('td', { class: 'num mono' }, fmtOf(k)(v), delta != null ? el('span', { class: 'muted small', text: ` (${delta >= 0 ? '+' : ''}${(100 * delta).toFixed(1)} pt)` }) : null, ' ', passBadge(v, tg));
      }), el('td', { class: 'small muted', text: tg ? (tg.max != null ? `≤ ${pct(tg.max, 0)}` : `≥ ${pct(tg.min, 0)}`) : '' })));
    }
    for (const [k, lab, tgt] of [['final_candidate_ms', 'STT latency p90', state.targets.stt_p90_ms], ['end_of_turn_ms', 'End of turn p90', state.targets.end_of_turn_p90_ms]]) {
      t.append(el('tr', {}, el('td', { text: lab }), data.map(d => el('td', { class: 'num mono' }, ms(d.lat.all[k].p90), ' ', passBadge(d.lat.all[k].p90, tgt))), el('td', { class: 'small muted', text: tgt ? `≤ ${tgt.max} ms` : '' })));
    }
    const ia = el('input', { type: 'text', placeholder: 'response id', size: 10 }), ib = el('input', { type: 'text', placeholder: 'response id', size: 10 });
    main.replaceChildren(el('div', { class: 'card' }, el('div', { class: 'card-head' }, el('h2', { text: 'Runs side by side' }),
      el('span', { class: 'muted small', text: 'Pick up to 4 full runs under "Models shown together". Deltas are against the first column. Pass / fail against configs/bench.yaml targets.' })), t),
      el('div', { class: 'card' }, el('h2', { text: 'Two responses side by side' }), el('div', { class: 'row', style: 'margin-top:8px' }, ia, ib,
        el('button', { class: 'btn primary', text: 'Compare', onclick: () => ia.value && ib.value && compareResponses(+ia.value, +ib.value) }),
        el('span', { class: 'muted small', text: 'Or open any response and use "Same clip and condition in other runs".' }))));
  },

  async single(main) {
    const model = el('select', {}, ['sv1_D', 'sravaani1'].map(m => el('option', { value: m, text: m })));
    const ref = el('textarea', { rows: 2, placeholder: 'Reference text (optional): what was said, for WER / CER / slots', style: 'width:100%' });
    const file = el('input', { type: 'file', accept: 'audio/*' });
    const drop = el('div', { class: 'drop' }, 'Drop an audio file here, choose one, or record. ', file);
    const status = el('div', { class: 'muted small' });
    const out = el('div', { class: 'drawer-body', style: 'padding:0' });
    let blob = null, fname = 'recording.webm';
    const go = el('button', { class: 'btn primary', text: 'Benchmark this response', disabled: true });
    const rec = el('button', { class: 'btn', text: '● Record' });
    let mr = null, chunks = [];
    rec.addEventListener('click', async () => {
      if (mr) { mr.stop(); return; }
      const st = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } });
      mr = new MediaRecorder(st); chunks = [];
      mr.ondataavailable = e => chunks.push(e.data);
      mr.onstop = () => { st.getTracks().forEach(t => t.stop()); blob = new Blob(chunks, { type: mr.mimeType }); fname = 'recording.webm'; mr = null; rec.textContent = '● Record'; status.textContent = `Recorded ${(blob.size / 1024).toFixed(0)} KB.`; go.disabled = false; };
      mr.start(); rec.textContent = '■ Stop'; status.textContent = 'Recording… (your own test speech only)';
    });
    const pick = f => { blob = f; fname = f.name; status.textContent = `${f.name} · ${(f.size / 1024).toFixed(0)} KB`; go.disabled = false; };
    file.addEventListener('change', () => file.files[0] && pick(file.files[0]));
    drop.addEventListener('dragover', e => { e.preventDefault(); drop.classList.add('over'); });
    drop.addEventListener('dragleave', () => drop.classList.remove('over'));
    drop.addEventListener('drop', e => { e.preventDefault(); drop.classList.remove('over'); e.dataTransfer.files[0] && pick(e.dataTransfer.files[0]); });
    go.addEventListener('click', async () => {
      go.disabled = true; status.textContent = `Running ${model.value}… (first use loads the model, ~30 s)`;
      try {
        const r = await fetch(`/api/single?model=${encodeURIComponent(model.value)}&filename=${encodeURIComponent(fname)}`, { method: 'POST', body: blob, headers: { 'X-Reference': encodeURIComponent(ref.value) } });
        if (!r.ok) throw new Error(await r.text());
        const { response_id } = await r.json();
        status.textContent = `Saved as response #${response_id} (a "single" run).`;
        await renderCard(response_id, out); loadRuns();
      } catch (e) { status.textContent = 'Failed: ' + e.message; }
      go.disabled = false;
    });
    main.replaceChildren(el('div', { class: 'card' }, el('div', { class: 'card-head' }, el('h2', { text: 'Benchmark one response' }),
      el('span', { class: 'muted small', text: 'Upload or record one clip; the full pipeline runs on it and the response is saved (audio + record) as its own run. Model loading uses the GPU: close this before a full benchmark run.' })),
      el('div', { style: 'display:flex;flex-direction:column;gap:12px' }, el('label', { class: 'field' }, 'Model', model), drop, el('div', { class: 'row' }, rec, go, status), ref)), out);
  },
};

function streamsTable(L, summary) {
  const lv = Object.keys(L).filter(k => /^streams_\d+$/.test(k));
  if (!lv.length) return el('div', { class: 'empty', text: 'No stream test in this run' });
  return el('div', {}, el('table', { class: 't' }, el('tr', {}, ['streams', 'turns', 'STT p50', 'STT p90', 'STT p99', 'EoT p90', 'model p90', 'GPU %', 'CPU %', 'VRAM max'].map((h, i) => el('th', { class: i ? 'num' : '', text: h }))),
    lv.map(k => { const x = L[k], sm = summary[k] || {}; return el('tr', { class: 'click', onclick: () => listView(k.replace('_', ': '), { run: state.run, condition: k.replace('_', ':'), sort: 'stt' }, { sort: 'stt' }) },
      el('td', { text: k.replace('streams_', '') }), el('td', { class: 'num', text: num(x.turns) }), ...['p50', 'p90', 'p99'].map(p => el('td', { class: 'num mono', text: ms(x.final_candidate_ms[p]) })),
      el('td', { class: 'num mono', text: ms(x.end_of_turn_ms.p90) }), el('td', { class: 'num mono', text: ms(x.model_ms.p90) }),
      el('td', { class: 'num mono', text: sm.gpu_util ? Math.round(sm.gpu_util.mean) + '%' : '–' }), el('td', { class: 'num mono', text: sm.cpu_pct ? Math.round(sm.cpu_pct.mean) + '%' : '–' }),
      el('td', { class: 'num mono', text: sm.vram_proc_mib ? mib(sm.vram_proc_mib.max) : '–' })); })),
    el('div', { class: 'note', text: 'EoT = end of turn. GPU % and CPU % = mean over the level; VRAM max = the benchmark processes (peak). Wall clock: the frame that ended the speech was sent → the final_candidate came back, with all streams sharing one model (calls serialised, like the service). Partials on (every 0.2 s).' }));
}

const deep = location.hash.match(/^#response=(\d+)$/);   // #response=<id>: open that response card
selectTab(deep ? 'accuracy' : (location.hash.slice(1) || 'accuracy'));
if (deep) cardView(+deep[1]);
loadRuns().then(render).catch(e => $('#main').replaceChildren(el('div', { class: 'card empty', text: 'Could not load: ' + e.message })));
