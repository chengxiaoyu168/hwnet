// Draws an exam board from its parts list, and lets a person probe it.
import { html, t } from './lib.js';

const RAIL = 78, GROUND = 418;
export const FAULT = { open: 'Open circuit', short: 'Short circuit', wrong_value: 'Wrong value', reversed: 'Fitted backwards', dead: 'No output' };
export const ohms = r => (r >= 1e6 ? +(r / 1e6).toFixed(2) + ' MΩ' : r >= 1000 ? +(r / 1000).toFixed(2) + ' kΩ' : +r.toFixed(r < 10 ? 2 : 1) + ' Ω');
export function reading(h) {
  const r = h.reading, v = x => (x == null ? 'OL' : x.toFixed(2));
  return 'volts' in r ? r.volts.toFixed(3) + ' V' : 'ohms' in r ? (r.ohms == null ? 'OL' : ohms(r.ohms)) : r.forward == null && r.reverse == null ? 'OL / OL' : `${v(r.forward)} / ${v(r.reverse)}`;
}

// Every board is a fuse, a regulator and up to five branches to ground, plus at most one resistor between two branches.
export function layout(parts) {
  const blocks = [], at = {}, spot = {};
  let bridge = null, open = null;
  for (const p of parts.slice(2)) {
    if (open) open.push(p); else if (p.a.startsWith('N')) { bridge = p; continue; } else blocks.push(open = [p]);
    if (p.b === 'GND') open = null;
  }
  const owns = (b, n) => b.some(p => p.a === n || p.b === n);
  const from = bridge && blocks.find(b => owns(b, bridge.a)), to = bridge && blocks.find(b => owns(b, bridge.b));
  const tied = b => b === from || b === to;
  const five = blocks.filter(b => b[0].a === 'V5').sort((a, b) => tied(a) - tied(b)), three = blocks.filter(b => b[0].a === 'V3V3').sort((a, b) => tied(b) - tied(a));
  let x = 196;
  const wires = [], place = list => list.forEach((b, i) => {
    x += i ? 142 : 84;
    if (i && bridge && (from === to ? list[i - 1] === from : tied(b) && tied(list[i - 1]))) x += 100;
    const ys = b.length === 3 ? [134, 248, 362] : [162, 334];
    b.forEach((p, k) => { spot[p.id] = { x, y: ys[k] }; if (p.b !== 'GND') at[p.b] = { x, y: (ys[k] + ys[k + 1]) / 2 }; });
    wires.push(`M${x} ${RAIL}V${GROUND}`);
  });
  at.VIN = { x: 44, y: RAIL }; at.V5 = { x: 196, y: RAIL }; spot.F1 = { x: 120, y: RAIL, flat: true };
  place(five);
  x += from === to && from === five.at(-1) && from ? 176 : 124; spot.U1 = { x, y: RAIL };
  x += 112; at.V3V3 = { x, y: RAIL };
  if (three.length) place(three);
  const width = x + (from === to && from && from === (three.at(-1) || five.at(-1)) ? 180 : 124), cols = blocks.map(b => spot[b[0].id].x);
  if (bridge) {
    let a = at[bridge.a], b = at[bridge.b];
    if (a.x > b.x) [a, b] = [b, a];
    if (a.x === b.x) {
      if (a.y > b.y) [a, b] = [b, a];
      const mx = a.x + 104; spot[bridge.id] = { x: mx, y: (a.y + b.y) / 2 }; wires.push(`M${a.x} ${a.y}H${mx}V${b.y}H${b.x}`);
    } else if (a.y === b.y) { spot[bridge.id] = { x: (a.x + b.x) / 2 + 14, y: a.y, flat: true }; wires.push(`M${a.x} ${a.y}H${b.x}`); }
    else { const mx = (a.x + b.x) / 2 - 2; spot[bridge.id] = { x: mx, y: (a.y + b.y) / 2 }; wires.push(`M${a.x} ${a.y}H${mx}V${b.y}H${b.x}`); }
  }
  wires.push(`M${at.VIN.x} ${RAIL}H${Math.max(at.V3V3.x, ...cols)}`, `M${Math.min(...cols)} ${GROUND}H${Math.max(...cols)}`);
  return { at, spot, wires, width, left: Math.min(...cols), bridge: bridge?.id };
}

const press = f => (f ? { role: 'button', tabindex: 0, onClick: f, onKeyDown: e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); f(); } } } : {});

export function Schematic({ task, onProbe }) {
  const g = layout(task.parts), seen = Object.fromEntries(task.history.map(h => [h.key, reading(h)])), bad = task.result?.part;
  const probe = (key, label) => ({ ...press(!task.result && onProbe && (() => onProbe(key))), 'aria-label': seen[key] ? `${label}: ${seen[key]}` : label });
  const last = task.history.at(-1)?.key;
  return html`<div class="boardbox"><svg class="schema" viewBox=${`0 0 ${g.width} 470`} style=${{ minWidth: Math.round(g.width * 0.82) + 'px', maxWidth: Math.round(g.width * 1.3) + 'px' }} role="group" aria-label=${t('Schematic of the board')}>
    <defs><pattern id="grid" width="18" height="18" patternUnits="userSpaceOnUse"><circle cx="9" cy="9" r=".9"/></pattern></defs><rect class="mat" width=${g.width} height="470" fill="url(#grid)"/>
    ${g.wires.map(d => html`<path class="wire" d=${d}/>`)}
    <path class="wire" d=${`M${g.left} ${GROUND}v14m-15 0h30m-24 6h18m-12 6h6`}/><text class="node" x=${g.left + 22} y=${GROUND + 25}>GND</text>
    <text class="node" x="44" y=${RAIL + 32} text-anchor="middle">5 V</text>
    ${task.parts.map(p => {
      const s = g.spot[p.id], key = { resistor: 'r', fuse: 'r', led: 'd' }[p.kind] + p.id, value = seen[key], cls = `part ${p.kind}${bad === p.id ? ' bad' : ''}${last === key && !bad ? ' last' : ''}`;
      if (p.kind === 'regulator') return html`<g class=${cls}><path class="wire" d=${`M${s.x} ${s.y}v66m-11 0h22m-17 5h12m-8 5h4`}/><rect x=${s.x - 48} y=${s.y - 27} width="96" height="54" rx="7"/><text x=${s.x} y=${s.y - 3} text-anchor="middle">${p.id}</text><text class="val" x=${s.x} y=${s.y + 15} text-anchor="middle">3.3 V</text></g>`;
      const what = p.kind === 'led' ? t('{part}, diode test', { part: p.id }) : t('{part}, resistance', { part: p.id });
      const tx = s.x + (p.kind === 'led' ? 27 : 20), hit = s.flat ? [s.x - 38, s.y - 40, 76, 74] : [s.x - 24, s.y - 27, 92, 54];
      const names = s.flat ? html`<text x=${s.x} y=${s.y - 20} text-anchor="middle">${p.id}${p.ohms ? html`<tspan class="val" dx="7">${ohms(p.ohms)}</tspan>` : ''}</text><text class="read" x=${s.x} y=${s.y + 29} text-anchor="middle">${value}</text>`
        : html`<text x=${tx} y=${s.y - (value ? 9 : 2)}>${p.id}</text>${p.ohms && html`<text class="val" x=${tx} y=${s.y + (value ? 7 : 15)}>${ohms(p.ohms)}</text>`}<text class="read" x=${tx} y=${s.y + (p.ohms ? 24 : 12)}>${value}</text>`;
      const lit = p.kind === 'led' && task.leds_lit[p.id];
      return html`<g class=${cls + (lit ? ' lit' : '')} ...${probe(key, what)}><rect class="hit" x=${hit[0]} y=${hit[1]} width=${hit[2]} height=${hit[3]} rx="8"/>
        ${p.kind === 'led' ? html`${lit && html`<circle class="glow" cx=${s.x} cy=${s.y} r="30"/>`}<path class="gap" d=${`M${s.x} ${s.y - 13}v26`}/><path class="body" d=${`M${s.x - 14} ${s.y - 12}h28l-14 24zM${s.x - 14} ${s.y + 12}h28`}/>`
          : s.flat ? html`<rect class="body" x=${s.x - 24} y=${s.y - 10} width="48" height="20" rx="2"/>${p.kind === 'fuse' && html`<path class="wire" d=${`M${s.x - 24} ${s.y}h48`}/>`}`
            : html`<rect class="body" x=${s.x - 10} y=${s.y - 23} width="20" height="46" rx="2"/>`}${names}</g>`;
    })}
    ${Object.entries(g.at).map(([n, p]) => { const key = 'v' + n, rail = p.y === RAIL; return html`<g class=${'pad' + (seen[key] ? ' seen' : '') + (last === key && !bad ? ' last' : '')} ...${probe(key, t('Voltage at {node}', { node: n }))}><circle class="hit" cx=${p.x} cy=${p.y} r="21"/><circle class="ringp" cx=${p.x} cy=${p.y} r="8"/>
      <text class="node" x=${rail ? p.x : p.x - 15} y=${rail ? p.y - 20 : p.y - 9} text-anchor=${rail ? 'middle' : 'end'}>${n === 'V3V3' ? '3V3' : n}</text><text class="read" x=${rail ? p.x : p.x + 15} y=${rail ? p.y - 38 : p.y - 9} text-anchor=${rail ? 'middle' : 'start'}>${seen[key]}</text></g>`; })}
  </svg></div>`;
}
