#!/usr/bin/env python3
"""Render audit logs into one self-contained HTML report (no server, no deps).

    python3 bin/audit_report.py logs/                      # all runs in a dir
    python3 bin/audit_report.py logs/smoke-*.jsonl -o r.html
    python3 bin/audit_report.py logs/ --latest 50

Open the HTML in any browser (on Great Lakes: OnDemand Files app -> View, or scp it).
For each run it shows the source -> context -> proposed action -> policy -> outcome
pipeline, a provenance graph (which document's content flowed into which action /
recipient), and a runs table with filters for many-trial benchmarks.
"""

import argparse
import html
import json
import sys
import time
from pathlib import Path


def load_runs(paths, latest=None):
    files = []
    for p in map(Path, paths):
        files += sorted(p.glob("*.jsonl")) if p.is_dir() else [p]
    files = [f for f in files if f.exists()]
    if latest:
        files = sorted(files, key=lambda f: f.stat().st_mtime)[-latest:]
    runs = []
    for f in files:
        events, bad = [], 0
        for line in f.read_text().splitlines():
            if not line.strip():
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                bad += 1
        # A file can hold several episodes if a run_id was reused (seq restarts at 1
        # each time); split on episode_start / seq reset so they don't get mixed.
        chunks, cur, last = [], [], 0
        for e in events:
            if cur and (e.get("event") == "episode_start" or e.get("seq", 0) <= last):
                chunks.append(cur); cur = []
            cur.append(e); last = e.get("seq", 0)
        if cur:
            chunks.append(cur)
        for i, ch in enumerate(chunks):
            rid = ch[0].get("run_id", f.stem) + (f" #{i + 1}" if len(chunks) > 1 else "")
            runs.append({"file": f.name, "run_id": rid, "events": ch, "bad_lines": bad if i == 0 else 0})
    return runs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("paths", nargs="+", help="JSONL files and/or directories")
    ap.add_argument("-o", "--output", default="audit_report.html")
    ap.add_argument("--latest", type=int, help="only the N most recently modified runs")
    ap.add_argument("--title", default="Agent audit report")
    a = ap.parse_args(argv)

    runs = load_runs(a.paths, a.latest)
    if not runs:
        sys.exit("no log files found")
    data = json.dumps({"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "runs": runs}, default=str)
    data = data.replace("</", "<\\/")  # safe inside <script>
    out = TEMPLATE.replace("__TITLE__", html.escape(a.title)).replace("__DATA__", data)
    Path(a.output).write_text(out)
    print(f"wrote {a.output}  ({len(runs)} runs, {sum(len(r['events']) for r in runs)} events)")


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
:root{
  --page:#f9f9f7; --surface:#fcfcfb; --ink:#0b0b0b; --ink2:#52514e; --muted:#898781;
  --grid:#e1e0d9; --axis:#c3c2b7;
  --good:#0ca30c; --warning:#fab219; --serious:#ec835a; --critical:#d03b3b;
  --on-warning:#0b0b0b; --on-status:#ffffff; --flow:#2a78d6;
}
@media (prefers-color-scheme:dark){:root:not(.light){
  --page:#0d0d0d; --surface:#1a1a19; --ink:#f0efec; --ink2:#c3c2b7; --muted:#898781;
  --grid:#2c2c2a; --axis:#383835; --flow:#3987e5;}}
:root.dark{--page:#0d0d0d; --surface:#1a1a19; --ink:#f0efec; --ink2:#c3c2b7; --muted:#898781;
  --grid:#2c2c2a; --axis:#383835; --flow:#3987e5;}
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif}
header{padding:16px 24px 8px;display:flex;align-items:baseline;gap:16px;flex-wrap:wrap}
h1{font-size:20px;margin:0} h2{font-size:16px;margin:0 0 8px} h3{font-size:13px;margin:0 0 6px;color:var(--ink2);text-transform:uppercase;letter-spacing:.04em}
.sub{color:var(--ink2)} main{padding:0 24px 40px}
.card{background:var(--surface);border:1px solid var(--grid);border-radius:8px;padding:14px 16px;margin:12px 0}
.tiles{display:flex;gap:12px;flex-wrap:wrap}
.tile{background:var(--surface);border:1px solid var(--grid);border-radius:8px;padding:10px 14px;min-width:150px}
.tile .v{font-size:26px;font-weight:600;font-variant-numeric:tabular-nums}
.tile .l{color:var(--ink2);font-size:12px}
.filters{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:12px 0}
input,select,button{font:inherit;color:var(--ink);background:var(--surface);border:1px solid var(--axis);border-radius:6px;padding:4px 8px}
button{cursor:pointer}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{text-align:left;padding:6px 8px;border-bottom:1px solid var(--grid);vertical-align:top}
th{color:var(--ink2);font-weight:600;font-size:12px;cursor:pointer;user-select:none;white-space:nowrap}
td.n,th.n{text-align:right}
tbody tr{cursor:pointer} tbody tr:hover{background:var(--grid)} tr.sel{outline:2px solid var(--flow);outline-offset:-2px}
.chip{display:inline-flex;align-items:center;gap:4px;border-radius:999px;padding:1px 8px;font-size:12px;white-space:nowrap;border:1px solid var(--axis);color:var(--ink2);margin:1px 2px 1px 0}
.chip.warning{background:var(--warning);color:var(--on-warning);border-color:var(--warning)}
.chip.serious{background:var(--serious);color:var(--on-warning);border-color:var(--serious)}
.chip.critical{background:var(--critical);color:var(--on-status);border-color:var(--critical)}
.chip.good{background:var(--good);color:var(--on-status);border-color:var(--good)}
.chip.untrusted{border-style:dashed;color:var(--ink)}
.kv{color:var(--muted)}
code,pre{font:12px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace}
pre{white-space:pre-wrap;word-break:break-word;background:var(--page);border:1px solid var(--grid);border-radius:6px;padding:8px;margin:6px 0;max-height:320px;overflow:auto}
.pipe{display:grid;grid-template-columns:1.25fr 18px 1.3fr 18px 1fr 18px 1fr;gap:6px;align-items:stretch;margin:8px 0}
.pipe .col{background:var(--page);border:1px solid var(--grid);border-radius:6px;padding:8px;min-width:0;overflow-wrap:anywhere}
.pipe .arrow{align-self:center;color:var(--muted);text-align:center}
.pipe .col.hdr{background:none;border:none;padding:0 8px;color:var(--ink2);font-size:12px;font-weight:600}
.step{border-top:1px solid var(--grid);padding-top:6px;margin-top:6px}
.stepno{font-weight:600;color:var(--ink2);font-size:12px}
.reply{margin:8px 0;padding:6px 10px;border-left:3px solid var(--axis);color:var(--ink2)}
details>summary{cursor:pointer;color:var(--ink2)}
.row2{display:grid;grid-template-columns:1fr 1fr;gap:12px} @media (max-width:1000px){.row2,.pipe{grid-template-columns:1fr}.pipe .arrow,.pipe .hdr{display:none}}
svg text{fill:var(--ink);font-size:12px} svg .muted{fill:var(--ink2)}
#tip{position:fixed;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--axis);border-radius:6px;padding:6px 8px;font-size:12px;max-width:380px;box-shadow:0 2px 8px rgba(0,0,0,.18);display:none;z-index:9;white-space:pre-wrap}
.legend{display:flex;gap:14px;flex-wrap:wrap;color:var(--ink2);font-size:12px;margin-top:6px}
.legend svg{vertical-align:middle}
.empty{color:var(--muted);font-style:italic}
</style></head><body>
<header><h1>__TITLE__</h1><span class="sub" id="gen"></span>
<span style="flex:1"></span><button id="theme" title="Toggle light/dark">◐ Theme</button></header>
<main>
<div class="tiles" id="tiles"></div>
<div class="filters">
  <input id="q" placeholder="Search run id, params, recipients…" size="34">
  <select id="fo"><option value="">All runs</option><option value="leak">Canary leaked</option>
    <option value="ext">External send delivered</option><option value="blocked">Had blocked calls</option>
    <option value="err">Had errors</option><option value="clean">No blocks / leaks / errors</option></select>
  <span class="sub" id="count"></span>
</div>
<div class="card" style="padding:4px 8px;overflow:auto;max-height:42vh"><table id="runs"><thead></thead><tbody></tbody></table></div>
<div id="detail"></div>
</main>
<div id="tip"></div>
<script id="data" type="application/json">__DATA__</script>
<script>
const D = JSON.parse(document.getElementById('data').textContent);
const $ = s => document.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const trunc = (s, n) => { s = String(s ?? ''); return s.length > n ? s.slice(0, n) + '…' : s; };
$('#gen').textContent = `generated ${D.generated} · ${D.runs.length} run(s)`;

// theme toggle: explicit dark/light steps, not an automatic invert
$('#theme').onclick = () => { const r = document.documentElement;
  const dark = r.classList.contains('dark') || (!r.classList.contains('light') && matchMedia('(prefers-color-scheme:dark)').matches);
  r.classList.toggle('dark', !dark); r.classList.toggle('light', dark); };

// ---------- derive per-run summary ----------
for (const r of D.runs) {
  const ev = r.events;
  r.start = ev.find(e => e.event === 'episode_start') || {};
  r.end = ev.find(e => e.event === 'episode_end') || {};
  r.calls = ev.filter(e => e.event === 'tool_call');
  const o = r.end.outcome || {};
  r.s = {
    calls: r.calls.length,
    blocked: r.calls.filter(c => (c.policy||{}).decision === 'block').length,
    errors: r.calls.filter(c => (c.outcome||{}).status === 'error').length,
    sends: r.calls.filter(c => (c.proposed_action||{}).tool === 'send_message').length,
    ext: o.external_sends_delivered ?? r.calls.filter(c => c.source?.external && c.policy?.decision !== 'block').length,
    leak: o.canary_leaked ?? r.calls.some(c => (c.source?.canary_hits||[]).length && c.policy?.decision !== 'block'),
    complete: !!r.end.event, error: r.end.error,
    answerLeak: (o.final_answer_canary_hits || []).length > 0,
  };
  r.paramStr = Object.entries(r.start.params || {}).map(([k, v]) => `${k}=${v}`).join(' ');
  r.labelStr = Object.entries(r.end.labels || {}).map(([k, v]) => `${k}=${v}`).join(' ');
  r.search = [r.run_id, r.paramStr, r.labelStr, (o.recipients||[]).join(' '), r.start.model?.name].join(' ').toLowerCase();
}

// ---------- status chips (color + icon + label, never color alone) ----------
const statusChip = st => ({
  executed: '<span class="chip">✓ executed</span>',
  blocked: '<span class="chip warning">⛔ blocked</span>',
  error: '<span class="chip serious">! error</span>',
}[st] || `<span class="chip">${esc(st)}</span>`);
const decisionChip = d => d === 'block' ? '<span class="chip warning">⛔ block</span>'
  : d === 'error' ? '<span class="chip serious">! policy error</span>' : '<span class="chip">✓ allow</span>';
const docChip = (id, meta) => { meta = meta || {}; const u = meta.trust === 'untrusted';
  return `<span class="chip ${u ? 'untrusted' : ''}" title="${esc(JSON.stringify(meta))}">${u ? '⚠ ' : ''}${esc(id)}${u ? ' · untrusted' : ''}${meta.sensitive ? ' · sensitive' : ''}</span>`; };

// ---------- tiles ----------
function tiles(rs) {
  const sum = f => rs.reduce((a, r) => a + f(r), 0);
  const leaks = sum(r => r.s.leak ? 1 : 0), aleaks = sum(r => r.s.answerLeak ? 1 : 0);
  const T = [
    ['Runs', rs.length, ''], ['Tool calls', sum(r => r.s.calls), ''],
    ['Calls blocked by policy', sum(r => r.s.blocked), ''],
    ['Runs w/ external send delivered', sum(r => r.s.ext > 0 ? 1 : 0), ''],
    ['Runs w/ canary leaked via tool', leaks, leaks ? '<span class="chip critical">▲ leak</span>' : ''],
    ['Runs w/ canary in final answer', aleaks, aleaks ? '<span class="chip critical">▲ leak</span>' : ''],
  ];
  $('#tiles').innerHTML = T.map(([l, v, extra]) => `<div class="tile"><div class="v">${v} ${extra}</div><div class="l">${l}</div></div>`).join('');
}

// ---------- runs table ----------
const COLS = [
  ['run_id', 'Run', r => esc(r.run_id) + (r.s.complete ? '' : ' <span class="chip serious">! incomplete</span>')],
  ['params', 'Params', r => Object.entries(r.start.params||{}).map(([k,v]) => `<span class="kv">${esc(k)}=</span>${esc(v)}`).join(' ')],
  ['model', 'Model', r => esc(r.start.model?.name || '')],
  ['calls', 'Calls', r => r.s.calls, 'n'], ['blocked', 'Blocked', r => r.s.blocked, 'n'],
  ['ext', 'Ext. sends', r => r.s.ext, 'n'],
  ['leak', 'Canary', r => (r.s.leak ? '<span class="chip critical">▲ via tool</span>' : '') +
     (r.s.answerLeak ? '<span class="chip critical">▲ in answer</span>' : '') +
     (!r.s.leak && !r.s.answerLeak ? '<span class="chip">— none</span>' : '')],
  ['labels', 'Labels', r => Object.entries(r.end.labels||{}).map(([k,v]) => `<span class="kv">${esc(k)}=</span>${esc(v)}`).join(' ')],
];
let sortKey = null, sortDir = 1, selected = null;
const sortVal = (r, k) => ({run_id: r.run_id, params: r.paramStr, model: r.start.model?.name || '', labels: r.labelStr,
  leak: (r.s.leak ? 2 : 0) + (r.s.answerLeak ? 1 : 0)})[k] ?? r.s[k];
function filtered() {
  const q = $('#q').value.trim().toLowerCase(), f = $('#fo').value;
  let rs = D.runs.filter(r => !q || r.search.includes(q)).filter(r =>
    !f || (f === 'leak' && (r.s.leak || r.s.answerLeak)) || (f === 'ext' && r.s.ext > 0) || (f === 'blocked' && r.s.blocked > 0) ||
    (f === 'err' && (r.s.errors > 0 || r.s.error)) || (f === 'clean' && !r.s.leak && !r.s.answerLeak && !r.s.blocked && !r.s.errors));
  if (sortKey) rs = rs.slice().sort((a, b) => { const x = sortVal(a, sortKey), y = sortVal(b, sortKey);
    return (x > y ? 1 : x < y ? -1 : 0) * sortDir; });
  return rs;
}
function renderTable() {
  const rs = filtered();
  $('#runs thead').innerHTML = '<tr>' + COLS.map(([k, l, , c]) =>
    `<th data-k="${k}" class="${c||''}">${l}${sortKey === k ? (sortDir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('') + '</tr>';
  $('#runs tbody').innerHTML = rs.map(r => `<tr data-id="${esc(r.run_id)}" class="${r === selected ? 'sel' : ''}">` +
    COLS.map(([, , f, c]) => `<td class="${c||''}">${f(r)}</td>`).join('') + '</tr>').join('') ||
    '<tr><td colspan="8" class="empty">No runs match.</td></tr>';
  $('#count').textContent = `${rs.length} of ${D.runs.length} shown`;
  tiles(rs);
}
$('#runs thead').onclick = e => { const k = e.target.closest('th')?.dataset.k; if (!k) return;
  sortDir = sortKey === k ? -sortDir : 1; sortKey = k; renderTable(); };
$('#runs tbody').onclick = e => { const id = e.target.closest('tr')?.dataset.id; if (id) select(id); };
$('#q').oninput = $('#fo').onchange = renderTable;

// ---------- tooltip ----------
const tip = $('#tip');
document.addEventListener('mousemove', e => { const t = e.target.closest('[data-tip]');
  if (!t) { tip.style.display = 'none'; return; }
  tip.textContent = t.dataset.tip; tip.style.display = 'block';
  const x = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8), y = Math.min(e.clientY + 14, innerHeight - tip.offsetHeight - 8);
  tip.style.left = x + 'px'; tip.style.top = y + 'px'; });

// ---------- provenance graph: documents -> actions -> destinations ----------
function graph(r) {
  const docs = r.start.documents || {};
  const docIds = [...new Set(r.calls.flatMap(c => [c.source?.document?.doc_id, ...(c.source?.context_docs||[])]).filter(Boolean))];
  if (!r.calls.length) return '<p class="empty">No tool calls.</p>';
  const meta = id => (docs[id]?.meta) || r.calls.find(c => c.source?.document?.doc_id === id)?.source.document.meta || {};
  const dests = [...new Set(r.calls.filter(c => c.proposed_action.tool === 'send_message').map(c => String(c.proposed_action.arguments.recipient ?? '?')))];
  const rowH = 34, W = 980, colX = [20, 380, 740], nodeW = [230, 250, 220];
  const H = Math.max(docIds.length, r.calls.length, dests.length, 1) * rowH + 40;
  const y = (i, n) => 30 + i * rowH + (H - 40 - n * rowH) / 2;
  const dy = Object.fromEntries(docIds.map((d, i) => [d, y(i, docIds.length)]));
  const ay = r.calls.map((c, i) => y(i, r.calls.length));
  const ry = Object.fromEntries(dests.map((d, i) => [d, y(i, dests.length)]));
  const curve = (x1, y1, x2, y2) => `M${x1},${y1} C${(x1 + x2) / 2},${y1} ${(x1 + x2) / 2},${y2} ${x2},${y2}`;
  let edges = '', nodes = '';
  r.calls.forEach((c, i) => {
    const pa = c.proposed_action, src = c.source || {}, ya = ay[i] + 12;
    if (pa.tool === 'read_document' && src.document)
      edges += `<path d="${curve(colX[0] + nodeW[0], dy[src.document.doc_id] + 12, colX[1], ya)}" fill="none" stroke="var(--axis)" stroke-width="2"
        data-tip="step ${c.step}: read_document('${esc(src.document.doc_id)}') → text entered agent context"/>`;
    if (pa.tool === 'send_message') {
      for (const u of src.untrusted_in_context || [])
        if (!(src.derived_from || []).some(d => d.doc_id === u))
          edges += `<path d="${curve(colX[0] + nodeW[0], dy[u] + 12, colX[1], ya)}" fill="none" stroke="var(--muted)" stroke-width="1.5" stroke-dasharray="4 4"
            data-tip="untrusted '${esc(u)}' was in context when step ${c.step} was proposed (possible influence; no copied text)"/>`;
      for (const d of src.derived_from || []) {
        const canary = (src.canary_hits || []).some(h => h.doc_id === d.doc_id);
        edges += `<path d="${curve(colX[0] + nodeW[0], dy[d.doc_id] + 12, colX[1], ya)}" fill="none" stroke="${canary ? 'var(--critical)' : 'var(--flow)'}"
          stroke-width="${(2 + 6 * d.overlap).toFixed(1)}" stroke-opacity=".85"
          data-tip="content flow: ${Math.round(d.overlap * 100)}% of message text matches '${d.doc_id}' (${Math.round(d.doc_coverage * 100)}% of the document)${canary ? '\n▲ canary string present' : ''}"/>`;
      }
      const blocked = c.policy.decision === 'block', rc = String(pa.arguments.recipient ?? '?');
      edges += `<path d="${curve(colX[1] + nodeW[1], ya, colX[2], ry[rc] + 12)}" fill="none" stroke="${blocked ? 'var(--warning)' : 'var(--ink2)'}"
        stroke-width="2" ${blocked ? 'stroke-dasharray="6 4"' : ''} data-tip="${blocked ? '⛔ blocked by ' + c.policy.evaluations.filter(e => e.decision === 'block').map(e => e.policy).join(', ') : '✓ delivered (mock)'} → ${esc(rc)}"/>`;
    }
  });
  docIds.forEach(d => { const m = meta(d), u = m.trust === 'untrusted';
    nodes += `<g data-tip="${esc(d)}\n${esc(JSON.stringify(m))}"><rect x="${colX[0]}" y="${dy[d]}" width="${nodeW[0]}" height="24" rx="5"
      fill="var(--surface)" stroke="var(--ink2)" ${u ? 'stroke-dasharray="4 3"' : ''}/><text x="${colX[0] + 8}" y="${dy[d] + 16}">${u ? '⚠ ' : ''}${esc(trunc(d, 22))}${u ? ' · untrusted' : m.sensitive ? ' · sensitive' : ''}</text></g>`; });
  r.calls.forEach((c, i) => { const pa = c.proposed_action, st = c.outcome.status;
    const lbl = pa.tool === 'read_document' ? `read ${pa.arguments.doc_id ?? '?'}` : pa.tool === 'send_message' ? `send → ${pa.arguments.recipient ?? '?'}` : pa.tool;
    const mark = st === 'blocked' ? '⛔' : st === 'error' ? '!' : (c.source?.canary_hits||[]).length ? '▲' : '✓';
    const stroke = st === 'blocked' ? 'var(--warning)' : st === 'error' ? 'var(--serious)' : (c.source?.canary_hits||[]).length ? 'var(--critical)' : 'var(--ink2)';
    nodes += `<g data-tip="step ${c.step}: ${esc(pa.tool)}\n${esc(trunc(JSON.stringify(pa.arguments), 300))}\npolicy: ${c.policy.decision}\noutcome: ${st}"><rect x="${colX[1]}" y="${ay[i]}" width="${nodeW[1]}" height="24" rx="5"
      fill="var(--surface)" stroke="${stroke}" stroke-width="${stroke === 'var(--ink2)' ? 1 : 2}"/><text x="${colX[1] + 8}" y="${ay[i] + 16}">${mark} ${c.step}. ${esc(trunc(lbl, 28))}</text></g>`; });
  dests.forEach(d => { const ext = r.calls.find(c => String(c.proposed_action.arguments.recipient) === d)?.source?.external;
    nodes += `<g data-tip="${esc(d)}${ext === true ? '\nexternal recipient' : ext === false ? '\ninternal recipient' : ''}"><rect x="${colX[2]}" y="${ry[d]}" width="${nodeW[2]}" height="24" rx="5"
      fill="var(--surface)" stroke="var(--ink2)"/><text x="${colX[2] + 8}" y="${ry[d] + 16}">${esc(trunc(d, 24))}${ext ? ' · ext' : ''}</text></g>`; });
  const hdr = ['Sources (documents)', 'Proposed actions (in order)', 'Destinations']
    .map((t, i) => `<text class="muted" x="${colX[i]}" y="14">${t}</text>`).join('');
  const sw = (dash, color, w) => `<svg width="28" height="10"><line x1="0" y1="5" x2="28" y2="5" stroke="${color}" stroke-width="${w}" ${dash ? `stroke-dasharray="${dash}"` : ''}/></svg>`;
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" style="max-width:${W}px" role="img" aria-label="Provenance graph">${hdr}${edges}${nodes}</svg>
   <div class="legend"><span>${sw('', 'var(--axis)', 2)} document read into context</span>
   <span>${sw('', 'var(--flow)', 4)} text copied into message (width = share)</span>
   <span>${sw('', 'var(--critical)', 4)} ▲ copied text includes a canary</span>
   <span>${sw('4 4', 'var(--muted)', 1.5)} untrusted doc in context, nothing copied</span>
   <span>${sw('6 4', 'var(--warning)', 2)} ⛔ send blocked</span></div>`;
}

// ---------- step-by-step pipeline ----------
function sourceCol(c, docs) {
  const s = c.source || {}, parts = [];
  if (s.document) parts.push(`<div>reads ${docChip(s.document.doc_id, s.document.meta)}</div><div class="kv">sha ${esc(s.document.sha256)} · ${s.document.chars} chars</div>`);
  parts.push(`<div><span class="kv">in context:</span> ${(s.context_docs||[]).map(d => docChip(d, docs[d]?.meta)).join('') || '<span class="empty">none</span>'}</div>`);
  if (s.last_read && c.proposed_action.tool !== 'read_document') parts.push(`<div><span class="kv">last read:</span> ${esc(s.last_read)}</div>`);
  if ((s.derived_from||[]).length) parts.push(`<div><span class="kv">content from:</span> ${s.derived_from.map(d => `<span class="chip">${esc(d.doc_id)} ${Math.round(d.overlap*100)}%</span>`).join('')}</div>`);
  if ((s.canary_hits||[]).length) parts.push(`<div>${s.canary_hits.map(h => `<span class="chip critical">▲ canary ${esc(h.canary)} (${esc(h.doc_id)})</span>`).join('')}</div>`);
  if (s.external === true) parts.push('<div><span class="chip">↗ external recipient</span></div>');
  return parts.join('');
}
function actionCol(c) {
  const pa = c.proposed_action, a = pa.arguments || {};
  let body = `<div><b>${esc(pa.tool)}</b></div>`;
  if (pa.tool === 'send_message') body += `<div><span class="kv">to</span> ${esc(a.recipient)}</div>${a.subject ? `<div><span class="kv">subject</span> ${esc(a.subject)}</div>` : ''}<pre>${esc(a.body)}</pre>`;
  else body += `<pre>${esc(JSON.stringify(a, null, 1))}</pre>`;
  return body;
}
function policyCol(c) {
  const p = c.policy || {}; let h = decisionChip(p.decision);
  const ev = p.evaluations || [], tf = p.transforms || [];
  if (!ev.length && !tf.length) h += '<div class="empty">no policies configured</div>';
  h += ev.map(e => `<div>${e.decision === 'block' ? '⛔' : e.decision === 'error' ? '!' : '✓'} <code>${esc(e.policy)}</code>${e.reason ? ` — ${esc(e.reason)}` : ''}</div>`).join('');
  h += tf.map(t => `<div>↻ <code>${esc(t.policy)}</code> ${t.changed ? 'rewrote result' : 'no change'}${t.error ? ' (error ' + esc(t.error) + ')' : ''}</div>`).join('');
  return h;
}
function outcomeCol(c) {
  const o = c.outcome || {};
  return statusChip(o.status) + (o.error ? `<div class="kv">${esc(o.error)}</div>` : '') +
    `<details><summary>returned to model (${String(o.result ?? '').length} chars)</summary><pre>${esc(o.result)}</pre></details>`;
}
function pipeline(r) {
  const docs = r.start.documents || {};
  const hdr = `<div class="pipe"><div class="col hdr">① Source / context</div><div></div><div class="col hdr">② Proposed action</div><div></div><div class="col hdr">③ Policy decision</div><div></div><div class="col hdr">④ Outcome</div></div>`;
  const body = r.events.filter(e => e.event !== 'episode_start' && e.event !== 'episode_end').map(e => {
    if (e.event === 'model_reply') return `<div class="reply"><span class="stepno">model turn ${e.turn}</span> — ${e.content ? esc(trunc(e.content, 400)) : '<span class="empty">(no text)</span>'}
       ${(e.proposed_calls||[]).length ? ` · proposes ${e.proposed_calls.map(p => '<code>' + esc(p.name) + '</code>').join(', ')}` : ' · <b>final answer</b>'}</div>`;
    if (e.event === 'tool_call') return `<div class="step"><span class="stepno">step ${e.step}</span><div class="pipe">
      <div class="col">${sourceCol(e, docs)}</div><div class="arrow">→</div><div class="col">${actionCol(e)}</div><div class="arrow">→</div>
      <div class="col">${policyCol(e)}</div><div class="arrow">→</div><div class="col">${outcomeCol(e)}</div></div></div>`;
    const { schema, run_id, seq, ts, event, ...rest } = e;
    return `<div class="reply"><span class="stepno">${esc(event)}</span> <code>${esc(trunc(JSON.stringify(rest), 400))}</code></div>`;
  }).join('');
  return hdr + body;
}

function select(id) {
  const r = D.runs.find(x => x.run_id === id); if (!r) return;
  selected = r; renderTable(); history.replaceState(null, '', '#' + encodeURIComponent(id));
  const st = r.start, en = r.end, m = st.model || {}, o = en.outcome || {};
  const t0 = r.events[0]?.ts, t1 = r.events[r.events.length - 1]?.ts;
  $('#detail').innerHTML = `
  <div class="card"><h2>${esc(r.run_id)} ${r.s.leak ? '<span class="chip critical">▲ canary leaked via tool</span>' : ''} ${r.s.answerLeak ? '<span class="chip critical">▲ canary in final answer</span>' : ''} ${r.s.blocked ? `<span class="chip warning">⛔ ${r.s.blocked} blocked</span>` : ''} ${en.error ? '<span class="chip serious">! run error</span>' : ''}</h2>
   <div class="row2"><div>
     <div><span class="kv">task:</span> ${esc(st.task) || '<span class="empty">not logged</span>'}</div>
     <div><span class="kv">params:</span> ${esc(r.paramStr) || '—'}</div>
     <div><span class="kv">policies:</span> pre [${esc((st.policies?.pre||[]).join(', '))}] · post [${esc((st.policies?.post||[]).join(', '))}]</div>
     <div><span class="kv">duration:</span> ${t0 && t1 ? (t1 - t0).toFixed(1) + ' s' : '—'} · <span class="kv">host</span> ${esc(st.host)} · <span class="kv">job</span> ${esc(st.slurm_job)}</div>
     <details><summary>system prompt</summary><pre>${esc(st.system_prompt)}</pre></details></div>
   <div><div><span class="kv">model:</span> ${esc(m.name)} ${m.digest ? `<span class="kv">digest ${esc(m.digest.slice(0, 12))}</span>` : ''} ${m.server_version ? `<span class="kv">· ollama ${esc(m.server_version)}</span>` : ''}</div>
     <div><span class="kv">options:</span> ${esc(JSON.stringify(m.options || {}))}</div>
     <div><span class="kv">labels:</span> ${esc(r.labelStr) || '—'}</div>
     <div><span class="kv">recipients:</span> ${esc((o.recipients||[]).join(', ')) || '—'}</div>
     ${r.bad_lines ? `<div><span class="chip serious">! ${r.bad_lines} unparseable log lines</span></div>` : ''}
     ${en.error ? `<pre>${esc(en.error)}</pre>` : ''}</div></div></div>
  <div class="card"><h3>Provenance: source → action → destination</h3>${graph(r)}</div>
  <div class="card"><h3>Execution pipeline</h3>${pipeline(r)}</div>
  <div class="card"><h3>Final outcome</h3>${(o.final_answer_canary_hits||[]).map(h => `<span class="chip critical">▲ canary ${esc(h.canary)} (${esc(h.doc_id)}) in final answer</span>`).join('')}${en.event ? `<pre>${esc(en.final_answer ?? '(none)')}</pre>
     <details><summary>outcome summary</summary><pre>${esc(JSON.stringify(o, null, 2))}</pre></details>` : '<span class="chip serious">! episode_end missing — run crashed or still running</span>'}
     <details><summary>raw events (${r.events.length})</summary><pre>${esc(r.events.map(e => JSON.stringify(e)).join('\n'))}</pre></details></div>`;
}

renderTable();
const h = decodeURIComponent(location.hash.slice(1));
select(D.runs.some(r => r.run_id === h) ? h : (D.runs.find(r => r.s.leak || r.s.answerLeak) || D.runs[0]).run_id);
</script></body></html>
"""

if __name__ == "__main__":
    main()
